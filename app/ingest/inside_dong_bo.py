"""Đồng bộ thẳng từ inside.fpt.net (báo cáo "Chi tiết PTTB") thay cho việc tải Excel rồi nạp lại.

Tiện ích trình duyệt (xem `tien_ich_zip`) gọi đúng dịch vụ mà trang MasterReportNew của inside gọi,
gom hết dữ liệu một lần (dịch vụ trả MỘT lần cả danh sách, phân trang trên trang là phân trang ở trình duyệt),
rồi gửi lên đây. Ở đây chỉ đổi tên trường JSON sang đúng TÊN CỘT của file Excel và đưa vào `loader.load_bang`
+ `commit_result`: cùng một cách nhận cột, đổi kiểu, kiểm dòng, gán phòng, upsert như nạp file; KHÔNG có công thức riêng.

Hai lớp bảo vệ riêng của đường này:
- Mã đồng bộ = HMAC theo tài khoản (như đồng bộ map.fpt.net); tài khoản phải đang hoạt động và được nạp đúng loại file đó.
- `kiem_trung_khop`: dữ liệu gửi lên phải trùng phần lớn hợp đồng đã có cùng khoảng ngày tạo; lệch hẳn (chọn nhầm
  "Loại dịch vụ", nhầm chi nhánh...) thì từ chối, không ghi gì. Số "Tồn" dựa vào lần nạp đầy đủ mới nhất nên một lần
  nạp sai phạm vi sẽ làm sai số tồn.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import re
import zipfile
from datetime import date, datetime, timedelta

import pandas as pd
from sqlalchemy import select

from app.bo_nho import ghi
from app.config import SECRET_KEY, rules_config
from app.db import session_scope
from app.ingest.commit import FACT_MODELS, commit_result
from app.ingest.loader import load_bang
from app.ingest.normalize import norm_text
from app.thoi_gian import LECH_GIO_VN

TIEN_TO_FILE = "inside-"
LOAI = ("internet", "fptplay", "camera")
TEN_LOAI = {"internet": "Internet", "fptplay": "Truyền hình", "camera": "Camera"}
TOI_DA_DONG = 60_000
NGUONG_TRUNG_KHOP = 0.8            # tỉ lệ hợp đồng gửi lên đã có sẵn thì mới coi là cùng phạm vi
MAU_TOI_THIEU = 200                # có ít hợp đồng cũ hơn mức này thì không đủ để so

# Trường JSON của inside -> tên cột Excel (đúng tên trong config/columns.yml). Lấy từ chính cấu hình cột
# của trang MasterReportNew (Scripts/Contract/MasterReportNew), nên một bảng gửi lên giống hệt file Excel của trang.
_CHUNG = {
    "Contract": "Hợp đồng", "ObjBranchName": "CN Quản lý", "IBBBranchName": "CN Bán", "PKD": "Phòng kinh doanh",
    "LTClassDetail": "Gói dịch vụ", "StatusName": "Tình trạng", "FullName": "Tên khách hàng",
    "Date": "Ngày tạo HĐ", "SuspendDate": "Ngày hủy dịch vụ", "IBBPSID": "Mã Nhân viên",
    "SaleName": "Acc nhân viên bán", "ObjectTypeNameVN": "Đối tượng KH",
}
TRUONG = {
    "internet": {**_CHUNG, "SubCompanyName": "Vùng miền", "SaleType": "Nguồn bán", "FirstAccess": "Ngày Online",
                 "DistrictName": "Quận/ Huyện", "WardName": "Xã/ Phường", "POP": "Thông số tập điểm",
                 "CLBH": "CLBH Net Thời điểm hiện tại", "ConnectionFee": "Tiền hòa mạng",
                 "PrepaidTime": "Số tháng trả trước", "PaymentType": "Hình thức thanh toán",
                 "RealPrepaid": "Số tiền trả trước", "ARPUTT": "ARPU Trả trước", "ARPUTS": "ARPU Trả sau"},
    "fptplay": {**_CHUNG, "SaleType": "Nguồn bán", "FirstAccess": "Ngày Online", "POP": "Thông số tập điểm",
                "Package": "Gói dịch vụ FPT Play", "TypeBox": "Loại Box Truyền hình",
                "TVCLKMSale": "CLBH truyền hình thời điểm hiện tại", "TVPriceBox": "Giá box",
                "TVSoThangTT": "Số Tháng Trả Trước", "TVDateSale": "Ngày bán", "TVStatus": "Tình trạng FPT Play"},
    "camera": {**_CHUNG, "SaleType": "Kênh bán", "ActiveDate": "Ngày online (Ngày hoàn tất triển khai/ giao TB)",
               "PackageCam": "Số lượng Gói cloud", "CountCam": "Giá cước gói Cloud", "NameCloud": "Tên gói Cloud",
               "TypeSource": "Kỳ TT", "PretaxPrice": "Thông tin đơn giá", "Quantity": "Số lượng",
               "Total": "Tổng tiền", "CMRService": "Phân loại"},
}
CAC_NGAY = {"Date", "FirstAccess", "SuspendDate", "TVDateSale", "ActiveDate"}
CAC_SO = {"ConnectionFee", "PrepaidTime", "RealPrepaid", "ARPUTT", "ARPUTS", "TVPriceBox", "TVSoThangTT",
          "PackageCam", "CountCam", "TypeSource", "PretaxPrice", "Quantity", "Total"}
_RE_NGAY = re.compile(r"/Date\((-?\d+)")


class LoiDongBo(Exception):
    """Lỗi đã được viết thành câu tiếng Việt, hiển thị thẳng cho người dùng."""


# ------------------------------------------------------------------ cấu hình
def cau_hinh() -> dict:
    """Cấu hình trong `config/rules.yml` → `inside_dong_bo` (có mặc định để thiếu khoá vẫn chạy)."""
    c = dict(rules_config().get("inside_dong_bo") or {})
    c.setdefault("bat", True)
    c.setdefault("thang_lui", 2)
    c.setdefault("huy_truoc_su_dung", 0)
    c.setdefault("loai_dich_vu", {"internet": [1], "fptplay": [9], "camera": [4]})
    return c


# ------------------------------------------------------------------ đổi kiểu từ JSON
def _ngay(v) -> str:
    """"/Date(ms)/" (UTC) -> yyyy-mm-dd theo giờ Việt Nam; rỗng nếu không có."""
    m = _RE_NGAY.match(str(v or ""))
    if not m:
        return ""
    return (datetime(1970, 1, 1) + timedelta(milliseconds=int(m.group(1))) + LECH_GIO_VN).date().isoformat()


def _so(v) -> str:
    """Số dạng chữ không gây nhập nhằng dấu chấm nghìn / thập phân: số nguyên không có phần lẻ, còn lại 2 số lẻ."""
    if v is None or v == "":
        return ""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return ""
    return str(int(x)) if x == int(x) else f"{x:.2f}"


def _chu(v) -> str:
    return norm_text(v).replace("d?nh", "định")      # dịch vụ của inside làm hỏng chữ "định" ở vài ô địa chỉ


def chuyen_bang(loai: str, dong: list[dict]) -> pd.DataFrame:
    """Danh sách dòng JSON -> bảng thô như file Excel (dòng đầu là tên cột, mọi ô là chuỗi)."""
    if loai not in TRUONG:
        raise LoiDongBo("Loại dữ liệu không đúng.")
    mau = TRUONG[loai]
    cot = list(mau)
    out = [[mau[k] for k in cot]]
    for d in dong:
        if not isinstance(d, dict):
            continue
        hang = []
        for k in cot:
            v = d.get(k)
            hang.append(_ngay(v) if k in CAC_NGAY else _so(v) if k in CAC_SO else _chu(v))
        out.append(hang)
    return pd.DataFrame(out, dtype=str)


# ------------------------------------------------------------------ kiểm phạm vi
def kiem_trung_khop(loai: str, hop_dong: list[str], tu: date, den: date) -> dict:
    """So hợp đồng gửi lên với hợp đồng đã lưu trong CÙNG khoảng ngày tạo.

    Trả `{"mau": số hợp đồng đã lưu, "khop": số trùng, "ti_le": 0-1 hoặc None nếu chưa đủ để so}`.
    """
    model = FACT_MODELS[loai]
    with session_scope() as s:
        co = {r[0] for r in s.execute(select(model.hop_dong).where(
            model.ngay_tao_hd >= tu, model.ngay_tao_hd <= den).distinct())}
    gui = set(hop_dong)
    khop = len(gui & co)
    ti_le = khop / len(gui) if gui and len(co) >= MAU_TOI_THIEU else None
    return {"mau": len(co), "khop": khop, "ti_le": ti_le}


# ------------------------------------------------------------------ nhận dữ liệu
def chuan_bi(loai: str, dong: list[dict]):
    """Đọc dữ liệu gửi lên bằng đúng bộ đọc của file Excel. Trả (kết quả đọc, bảng thô)."""
    if not isinstance(dong, list) or not dong:
        raise LoiDongBo(f"Không nhận được dòng {TEN_LOAI.get(loai, loai)} nào từ inside.")
    if len(dong) > TOI_DA_DONG:
        raise LoiDongBo(f"Dữ liệu quá lớn ({len(dong):,} dòng). Thu hẹp khoảng ngày rồi đồng bộ lại.".replace(",", "."))
    raw = chuyen_bang(loai, dong)
    kq = [r for r in load_bang(raw, f"{TIEN_TO_FILE}{loai}") if r.dataset == loai]
    if not kq or not kq[0].ok:
        ly_do = "; ".join(kq[0].canh_bao) if kq else "không nhận ra đúng loại dữ liệu"
        raise LoiDongBo(f"Dữ liệu {TEN_LOAI[loai]} từ inside không đọc được ({ly_do}).")
    return kq[0], raw


def _khoang_ngay(res) -> tuple[date, date]:
    ngay = [d for d in res.df["ngay_tao_hd"] if d]
    if not ngay:
        raise LoiDongBo("Không có dòng nào có ngày tạo hợp đồng.")
    return min(ngay), max(ngay)


def _mo_ta(res, guard: dict, tu: date, den: date) -> dict:
    return {"dong": res.rows_valid, "loi": res.rows_invalid, "tu": tu.isoformat(), "den": den.isoformat(),
            "trung_khop": guard["ti_le"], "mau_da_luu": guard["mau"]}


def thu(loai: str, dong: list[dict]) -> dict:
    """Kiểm tra không ghi gì: số dòng, khoảng ngày, mức trùng với dữ liệu đã có."""
    res, _ = chuan_bi(loai, dong)
    tu, den = _khoang_ngay(res)
    guard = kiem_trung_khop(loai, [str(h) for h in res.df["hop_dong"]], tu, den)
    return _mo_ta(res, guard, tu, den)


@ghi("so_lieu")
def luu(loai: str, dong: list[dict], nguoi: str, ep: bool = False) -> dict:
    """Ghi một loại dữ liệu vào database như một lần nạp file. Trả thống kê để hiển thị."""
    res, raw = chuan_bi(loai, dong)
    tu, den = _khoang_ngay(res)
    guard = kiem_trung_khop(loai, [str(h) for h in res.df["hop_dong"]], tu, den)
    if guard["ti_le"] is not None and guard["ti_le"] < NGUONG_TRUNG_KHOP and not ep:
        raise LoiDongBo(
            f"{TEN_LOAI[loai]}: chỉ {guard['ti_le']:.0%} hợp đồng gửi lên đã có trong hệ thống cùng khoảng "
            f"{tu:%d/%m} - {den:%d/%m}. Có thể chọn nhầm \"Loại dịch vụ\" hoặc chi nhánh trên inside nên chưa lưu gì. "
            "Kiểm tra lại bằng nút \"Kiểm tra\" của tiện ích.")
    gio = datetime.utcnow() + LECH_GIO_VN
    ten = f"{TIEN_TO_FILE}{loai}-{gio:%Y%m%d-%H%M}"
    h = hashlib.sha1(raw.to_csv(index=False).encode("utf-8")).hexdigest()[:32]
    with session_scope() as s:
        st = commit_result(s, res, nguon_file=ten, hash_file=h, user=nguoi)
    return {**_mo_ta(res, guard, tu, den), "them_moi": st.get("them_moi", 0), "cap_nhat": st.get("cap_nhat", 0),
            "trung_trong_file": st.get("trung_trong_file", 0), "batch": st.get("batch_id")}


def thong_bao(loai: str, kq: dict) -> str:
    chu = (f"{TEN_LOAI[loai]}: {kq['dong']:,} dòng ({kq['tu'][8:]}/{kq['tu'][5:7]} - {kq['den'][8:]}/{kq['den'][5:7]}), "
           f"thêm mới {kq['them_moi']:,}, cập nhật {kq['cap_nhat']:,}")
    return chu.replace(",", ".")


# ------------------------------------------------------------------ mã đồng bộ (như đồng bộ map.fpt.net)
def _ky(username: str) -> str:
    khoa = hmac.new(SECRET_KEY.encode(), b"inside-dong-bo", hashlib.sha256).digest()
    return hmac.new(khoa, username.encode(), hashlib.sha256).hexdigest()[:32]


def tao_ma(username: str) -> str:
    return f"{username}:{_ky(username)}"


def kiem_ma(ma: str, loai: str | None = None) -> str | None:
    """Trả `username` nếu mã đúng và tài khoản đang hoạt động, được nạp loại file đó (hoặc cả ba loại nếu bỏ trống)."""
    from app.auth import SessionUser
    from app.models import User
    try:
        ten, ky = str(ma or "").split(":", 1)
    except ValueError:
        return None
    if not ten or not hmac.compare_digest(ky.encode(), _ky(ten).encode()):
        return None
    with session_scope() as s:
        u = s.execute(select(User).where(User.username == ten, User.active.is_(True))).scalar_one_or_none()
        if u is None:
            return None
        su = SessionUser(u)
        can = (loai,) if loai else LOAI
        return u.username if all(su.duoc_nap(x) for x in can) else None


# ------------------------------------------------------------------ gói tiện ích Chrome / Edge
def _cau_hinh_tien_ich(ma: str, goc_url: str) -> dict:
    c = cau_hinh()
    return {"api": f"{goc_url.rstrip('/')}/api/inside/dong-bo", "ma": ma, "thang_lui": int(c["thang_lui"]),
            "huy_truoc_su_dung": int(c["huy_truoc_su_dung"]),
            "loai_dich_vu": {k: [int(x) for x in v] for k, v in c["loai_dich_vu"].items() if k in LOAI},
            "truong": {k: list(v) for k, v in TRUONG.items()}}


def tien_ich_zip(ma: str, goc_url: str) -> bytes:
    """Gói tiện ích Manifest V3: thêm nút "Đồng bộ lên App FTEL" ngay trên trang báo cáo của inside."""
    goc = goc_url.rstrip("/")
    manifest = {
        "manifest_version": 3,
        "name": "FTEL - Đồng bộ từ inside.fpt.net",
        "version": "1.0",
        "description": "Thêm nút một chạm trên trang Báo cáo PTTB của inside để đẩy dữ liệu Internet, Truyền hình, Camera lên App báo cáo FTEL.",
        "permissions": ["scripting"],
        "host_permissions": ["http://mvc.inside.fpt.net/*", "https://mvc.inside.fpt.net/*", f"{goc}/*"],
        "background": {"service_worker": "background.js"},
        "content_scripts": [
            {"matches": [f"{goc}/*"], "js": ["app.js"], "run_at": "document_idle"},
            {"matches": ["http://mvc.inside.fpt.net/Contract/MasterReportNew*",
                         "https://mvc.inside.fpt.net/Contract/MasterReportNew*"],
             "js": ["content.js"], "run_at": "document_idle"},
        ],
    }
    cfg = "const CFG = " + json.dumps(_cau_hinh_tien_ich(ma, goc), ensure_ascii=False) + ";\n"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        zf.writestr("background.js", cfg + _BACKGROUND_JS)
        zf.writestr("content.js", _CONTENT_JS)
        zf.writestr("app.js", _APP_JS)
    return buf.getvalue()


_CONTENT_JS = r"""(function () {
  if (document.getElementById("ftel-dong-bo")) return;
  var hop = document.createElement("div");
  hop.id = "ftel-dong-bo";
  hop.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:2147483000;width:330px;font:13px/1.45 Arial,sans-serif;" +
    "background:#fff;color:#1d2939;border:1px solid #d0d5dd;border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.18);padding:12px";
  hop.innerHTML = '<div style="font-weight:bold;margin-bottom:6px">Đồng bộ lên App FTEL</div>' +
    '<div id="ftel-dong-bo-tb" style="min-height:18px;color:#475467;margin-bottom:8px">Bấm Đồng bộ để lấy Internet, Truyền hình, Camera từ trang này.</div>' +
    '<button id="ftel-dong-bo-chay" style="background:#F26522;color:#fff;border:0;border-radius:6px;padding:8px 12px;cursor:pointer;font-weight:bold">Đồng bộ</button> ' +
    '<button id="ftel-dong-bo-thu" style="background:#fff;color:#344054;border:1px solid #d0d5dd;border-radius:6px;padding:8px 12px;cursor:pointer">Kiểm tra (không lưu)</button>';
  document.body.appendChild(hop);
  var tb = hop.querySelector("#ftel-dong-bo-tb");
  var nut = hop.querySelectorAll("button");
  function chay(thu) {
    nut.forEach(function (n) { n.disabled = true; });
    tb.style.color = "#475467";
    tb.textContent = "Đang bắt đầu...";
    var port = chrome.runtime.connect({ name: "ftel-dong-bo" });
    port.onMessage.addListener(function (m) {
      tb.innerHTML = "";
      (m.dong || [m.chu || ""]).forEach(function (c) { var d = document.createElement("div"); d.textContent = c; tb.appendChild(d); });
      tb.style.color = m.loi ? "#B42318" : m.xong ? "#027A48" : "#475467";
      if (m.xong || m.loi) nut.forEach(function (n) { n.disabled = false; });
    });
    port.onDisconnect.addListener(function () { nut.forEach(function (n) { n.disabled = false; }); });
    port.postMessage({ type: "chay", thu: !!thu });
  }
  hop.querySelector("#ftel-dong-bo-chay").onclick = function () { chay(false); };
  hop.querySelector("#ftel-dong-bo-thu").onclick = function () { chay(true); };
})();
"""

_APP_JS = r"""(function () {
  window.addEventListener("message", function (ev) {
    if (ev.source !== window || !ev.data || ev.data.type !== "FTEL_INSIDE_DONG_BO") return;
    window.postMessage({ type: "FTEL_INSIDE_ACK" }, window.location.origin);
    var port = chrome.runtime.connect({ name: "ftel-dong-bo" });
    port.onMessage.addListener(function (m) { window.postMessage(Object.assign({ type: "FTEL_INSIDE_TIEN_DO" }, m), window.location.origin); });
    port.onDisconnect.addListener(function () { window.postMessage({ type: "FTEL_INSIDE_NGAT" }, window.location.origin); });
    port.postMessage({ type: "chay", thu: !!ev.data.thu });
  });
})();
"""

_BACKGROUND_JS = r"""
const TEN = { internet: "Internet", fptplay: "Truyền hình", camera: "Camera" };
const GOC_INSIDE = "http://mvc.inside.fpt.net";

function ngayInside(d) { return d.getFullYear() + "." + String(d.getMonth() + 1).padStart(2, "0") + "." + String(d.getDate()).padStart(2, "0"); }

function thanTruyVan(loaiDV, tu, den, chiNhanh) {
  var cn = chiNhanh.map(function (x) { return "'" + x + "'"; }).join(",");
  return new URLSearchParams({
    SubCompanyID: "", BranchID: cn, SaleDept: "", DateFrom: tu, DateTo: den, CusTypeObject: "", StatusObject: "",
    StatusOnline: "-1", StatusSuspend: String(CFG.huy_truoc_su_dung), MainService: "1", ServiceType: String(loaiDV),
    SaleType: "0", ReportType: "10", ViewType: "20", DeviceType: "", TimeType: "1", LocalType: "", CusTypeObjectFull: "",
    DateType: "1", Type: "11", LTKind: "-1", LTClassDetail: "", DeptID: "-1", SalesID: "-1"
  }).toString();
}

async function goiInside(duong, body) {
  var url = GOC_INSIDE + duong;
  var hdr = { "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8", "X-Requested-With": "XMLHttpRequest" };
  try {
    var r = await fetch(url, { method: "POST", credentials: "include", headers: hdr, body: body });
    var t = await r.text();
    if (r.ok && t.trim().charAt(0) !== "<") return t;
  } catch (e) { /* chuyển sang cách dùng thẻ inside đang mở */ }
  var tabs = await chrome.tabs.query({ url: ["http://mvc.inside.fpt.net/*", "https://mvc.inside.fpt.net/*"] });
  if (!tabs.length) throw new Error("Chưa thấy inside. Mở inside ở một thẻ khác của trình duyệt này và đăng nhập, rồi bấm lại.");
  var kq = await chrome.scripting.executeScript({
    target: { tabId: tabs[0].id },
    func: async function (u, h, b) {
      var r = await fetch(u, { method: "POST", credentials: "include", headers: h, body: b });
      return { ok: r.ok, status: r.status, text: await r.text() };
    },
    args: [url, hdr, body]
  });
  var v = kq && kq[0] && kq[0].result;
  if (!v) throw new Error("Không đọc được dữ liệu từ thẻ inside.");
  if (!v.ok) throw new Error("inside trả lỗi " + v.status + ".");
  return v.text;
}

async function docJson(duong, body) {
  var txt = await goiInside(duong, body);
  if (txt.trim().charAt(0) === "<") throw new Error("Bạn chưa đăng nhập inside (hoặc phiên đã hết). Đăng nhập lại rồi bấm lại.");
  var j = JSON.parse(txt);
  if (typeof j === "string") j = JSON.parse(j);
  return j;
}

/* Chi nhánh mà tài khoản inside ĐANG đăng nhập được thấy (cũng là danh sách trang chọn khi "Bạn đã chọn hết").
   Đổi sang tài khoản inside khác thì dữ liệu lấy về đổi theo: tài khoản DNG ra DNG, tài khoản QNM ra QNM. */
async function layChiNhanh() {
  var ds = await docJson("/Contract/MasterReportNew/LoadListLocation", "UserName=&INSID=-1&Type=2&SubCompanyID=");
  var ten = (Array.isArray(ds) ? ds : []).map(function (x) { return x && x.BranchName; }).filter(Boolean);
  if (!ten.length) throw new Error("Tài khoản inside này chưa có chi nhánh nào để xem.");
  return ten;
}

async function layMotLoai(loaiDV, tu, den, chiNhanh) {
  var j = await docJson("/Contract/MasterReportNew/LoadReportDetailSubsdev", thanTruyVan(loaiDV, tu, den, chiNhanh));
  if (!Array.isArray(j)) throw new Error("inside trả dữ liệu không đúng dạng danh sách.");
  return j;
}

function rutGon(loai, dong) {
  var cot = CFG.truong[loai], da = {}, out = [];
  dong.forEach(function (d) {
    if (!d || !d.Contract) return;
    var khoa = [d.Contract, d.ActiveDate || "", d.NameCloud || "", d.Package || "", d.TVDateSale || ""].join("|");
    if (da[khoa]) return;
    da[khoa] = 1;
    var o = {};
    cot.forEach(function (k) { if (d[k] !== undefined && d[k] !== null) o[k] = d[k]; });
    out.push(o);
  });
  return out;
}

async function guiLen(loai, dong, tu, den, thu) {
  var p = await fetch(CFG.api, {
    method: "POST",
    headers: { "Content-Type": "application/json", "Authorization": "Bearer " + CFG.ma },
    body: JSON.stringify({ loai: loai, thu: !!thu, tu: tu, den: den, dong: dong })
  });
  var res;
  try { res = await p.json(); } catch (e) { throw new Error("App trả lỗi " + p.status); }
  if (!res.ok) throw new Error(res.loi || ("App trả lỗi " + p.status));
  return res;
}

async function chay(port, thu) {
  var dong = [];
  var hn = new Date();
  var batDau = new Date(hn.getFullYear(), hn.getMonth() - CFG.thang_lui, 1);
  var tu = ngayInside(batDau), den = ngayInside(hn);
  var coLoi = false, chiNhanh;
  try {
    chiNhanh = await layChiNhanh();
    dong.push("Chi nhánh của tài khoản inside: " + chiNhanh.join(", "));
  } catch (e) {
    port.postMessage({ dong: ["✗ " + (e.message || e)], loi: true });
    return;
  }
  for (var loai of ["internet", "fptplay", "camera"]) {
    var ds = CFG.loai_dich_vu[loai] || [];
    if (!ds.length) continue;
    try {
      var gop = [];
      for (var l of ds) {
        port.postMessage({ dong: dong.concat([TEN[loai] + ": đang lấy từ inside (loại dịch vụ " + l + ")..."]) });
        gop = gop.concat(await layMotLoai(l, tu, den, chiNhanh));
      }
      var rg = rutGon(loai, gop);
      port.postMessage({ dong: dong.concat([TEN[loai] + ": đã lấy " + rg.length + " dòng, đang " + (thu ? "kiểm tra" : "lưu") + " lên App..."]) });
      var kq = await guiLen(loai, rg, tu, den, thu);
      dong.push("✓ " + kq.thong_bao);
    } catch (e) {
      coLoi = true;
      dong.push("✗ " + TEN[loai] + ": " + (e.message || e));
    }
  }
  port.postMessage({ dong: dong, xong: !coLoi, loi: coLoi });
}

chrome.runtime.onConnect.addListener(function (port) {
  port.onMessage.addListener(function (m) {
    if (m && m.type === "chay") chay(port, m.thu).catch(function (e) { port.postMessage({ chu: String(e.message || e), loi: true }); });
  });
});
"""
