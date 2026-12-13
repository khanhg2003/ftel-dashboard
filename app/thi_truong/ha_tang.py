"""Hạ tầng PON (hộp cáp, port) đọc từ file HAR xuất ở map.fpt.net. Ban Giám đốc đã cho phép đưa lên app (CEO xác nhận 08/12/2026); chỉ Ban Giám đốc và trưởng phòng xem.

App KHÔNG gọi map.fpt.net và không dùng tài khoản của ai: người có quyền tự mở hệ thống, xuất HAR rồi nạp. Chỉ đọc đúng phần TRẢ VỀ của danh sách thiết bị theo chi nhánh;
mọi thứ khác trong file bị bỏ qua và file không được lưu. Mỗi chi nhánh giữ MỘT ảnh chụp mới nhất. Port theo POP (cộng các hộp) được `nang_luc.doc_port_moi` dùng chung với bảng port nạp tay.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import re
import zipfile
from datetime import date, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import numpy as np
import pandas as pd
from sqlalchemy import delete, insert, select, text

from app.bo_nho import ghi, nho
from app.config import SECRET_KEY
from app.db import engine, session_scope
from app.models import AuditLog, User
from app.thi_truong import dia_ban as db
from app.thi_truong import models, nang_luc, o_luoi, quyen
from app.thi_truong.doc_nguon import LoiNguon
from app.thoi_gian import LECH_GIO_VN

MAY_CHU = "map.fpt.net"
DUONG = "/PON/LoadObjectPONByBranch"
HOP_CAP = "3"                       # "type" của hộp cáp; 1 và 2 là thiết bị cấp trên, không phải chỗ cắm khách
TEN_NHANH = {"12": "Đà Nẵng 1", "492": "Đà Nẵng 2"}     # mã chi nhánh của map.fpt.net đã gặp; mã khác hiện nguyên số
TOI_DA_VE = 3000                    # quá chừng này hộp trong khung đang xem thì yêu cầu phóng to
O_CUM = 112.5                       # cạnh ô gộp cụm (độ) = O_CUM / 2 ** mức phóng, tức khoảng 80 px trên màn hình
CUM_TU = 3                          # ô có từ chừng này hộp thì gộp thành một vòng có số, ít hơn thì hiện từng hộp
_TOA_DO = re.compile(r"-?\d+(?:\.\d+)?")


def _so(v: int) -> str:
    return f"{v:,}".replace(",", ".")


def ten_nhanh(ma: str) -> str:
    return TEN_NHANH.get(ma, f"chi nhánh mã {ma}")


def _mot_hop(r: dict) -> dict | None:
    """Một dòng của danh sách thiết bị -> hộp cáp dùng được, hoặc None (không phải hộp, thiếu mã POP, số port hoặc toạ độ sai)."""
    if str(r.get("type")) != HOP_CAP:
        return None
    ten = str(r.get("name") or "").strip().upper()
    xy = _TOA_DO.findall(str(r.get("latlng") or ""))
    try:
        tong, dung, trong = (int(r.get(k) or 0) for k in ("porttotal", "portused", "portfree"))
        lat, lon = float(xy[0]), float(xy[1])
    except (ValueError, TypeError, IndexError):
        return None
    if not db.ma_pop(ten) or tong <= 0 or dung < 0 or not 0 <= trong <= tong or not o_luoi.trong_khung(lat, lon):
        return None
    return {"ten": ten[:40], "pop": db.ma_pop(ten), "tong": tong, "dung": dung, "trong": trong, "lat": lat, "lon": lon}


def _danh_sach(entry: dict) -> list:
    noi_dung = entry["response"]["content"]
    chu = noi_dung.get("text") or ""
    if noi_dung.get("encoding") == "base64":
        chu = base64.b64decode(chu).decode("utf-8-sig")
    du_lieu = json.loads(chu)
    if isinstance(du_lieu, str):                       # hệ thống trả JSON bọc trong chuỗi
        du_lieu = json.loads(du_lieu)
    return du_lieu["table"]


def doc_har(du_lieu: bytes) -> list[dict]:
    """[{nhanh, ngay (giờ VN lúc lấy), hop: [..], bo: số dòng bỏ}], mỗi chi nhánh một mục (lượt tải mới nhất trong file)."""
    try:
        cac_luot = json.loads(du_lieu.decode("utf-8-sig"))["log"]["entries"]
    except (ValueError, KeyError, TypeError):
        raise LoiNguon("Không đọc được file. Cần file .har xuất từ tab Network của trình duyệt.") from None
    theo_nhanh: dict = {}
    for e in cac_luot:
        try:
            u = urlsplit(e["request"]["url"])
            if u.hostname != MAY_CHU or u.path != DUONG:
                continue
            nhanh = parse_qs(u.query)["branchId"][0]
            luc = datetime.fromisoformat(e["startedDateTime"].replace("Z", "+00:00")).replace(tzinfo=None) + LECH_GIO_VN
            dong = _danh_sach(e)
            hop = {h["ten"]: h for h in map(_mot_hop, dong) if h}
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if nhanh.isdigit() and len(nhanh) <= 6 and hop:
            theo_nhanh[nhanh] = {"nhanh": nhanh, "ngay": luc.date(), "hop": list(hop.values()), "bo": len(dong) - len(hop)}
    if not theo_nhanh:
        raise LoiNguon("File không có danh sách thiết bị PON theo chi nhánh. Mở map.fpt.net, bật F12 > Network trước, rồi cho hiện hạ tầng của chi nhánh và xuất lại.")
    return list(theo_nhanh.values())


def _luu_cac_nhanh(cac: list[dict], ten_nguon: str, nguoi: str, now) -> str:
    """Lưu danh sách [{nhanh, ngay, hop}] vào `tt_ha_tang`, xoá bản cũ cùng chi nhánh."""
    if any(c["ngay"] > now.date() + timedelta(days=1) for c in cac):
        raise LoiNguon("Ngày trong file nằm ở tương lai, kiểm tra lại giờ của máy đã xuất file.")
    T, cau = models.TtHaTang, []
    with session_scope() as s:
        for c in cac:
            s.execute(delete(T).where(T.nhanh == c["nhanh"]))
            nang_luc._bo_lan_nap_rong(s, "ha_tang", T)
            nap = models.TtNguonNap(loai="ha_tang", ten_file=f"{ten_nguon} ({ten_nhanh(c['nhanh'])})"[:200], nap_luc=now, nap_boi=nguoi, so_dong=len(c["hop"]),
                                    so_khop=len(c["hop"]), tu=c["ngay"], den=c["ngay"])
            s.add(nap)
            s.flush()
            s.execute(insert(T), [{"nap_id": nap.id, "nhanh": c["nhanh"], "ngay": c["ngay"], **h} for h in c["hop"]])
            so, trong, tong = len(c["hop"]), sum(h["trong"] for h in c["hop"]), sum(h["tong"] for h in c["hop"])
            s.add(AuditLog(username=nguoi, action="di_thi_truong_nap", detail=f"{ten_nguon}: hạ tầng {ten_nhanh(c['nhanh'])}, {so} hộp ngày {c['ngay']}"))
            cau.append(f"{ten_nhanh(c['nhanh'])}: {_so(so)} hộp cáp, còn trống {_so(trong)} / {_so(tong)} port, chụp ngày {c['ngay']:%d/%m/%Y}")
    return "Hạ tầng từ map.fpt.net. " + "; ".join(cau) + "."


@ghi(nang_luc.NHOM)
def luu(du_lieu: bytes, ten_file: str, nguoi: str, now) -> str:
    """Thay ảnh chụp của đúng những chi nhánh có trong file .har."""
    models.dam_bao_bang()
    return _luu_cac_nhanh(doc_har(du_lieu), ten_file, nguoi, now)


@ghi(nang_luc.NHOM)
def dong_bo_bang(theo_nhanh: dict, nguoi: str, now) -> str:
    """Nhận bảng thiết bị PON gửi thẳng từ trình duyệt đang mở map.fpt.net (`{nhanh: [row...]}`)."""
    models.dam_bao_bang()
    if not isinstance(theo_nhanh, dict) or not theo_nhanh:
        raise LoiNguon("Chưa nhận được dữ liệu chi nhánh nào từ map.fpt.net.")
    cac = []
    ngay = now.date()
    for nhanh, dong in theo_nhanh.items():
        ma = str(nhanh or "").strip()
        if not ma.isdigit() or len(ma) > 6 or not isinstance(dong, list):
            continue
        hop = {h["ten"]: h for h in map(_mot_hop, dong) if h}
        if hop:
            cac.append({"nhanh": ma, "ngay": ngay, "hop": list(hop.values()), "bo": len(dong) - len(hop)})
    if not cac:
        raise LoiNguon("Không có hộp cáp hợp lệ nào trong dữ liệu đồng bộ từ map.fpt.net.")
    return _luu_cac_nhanh(cac, "Đồng bộ trực tiếp map.fpt.net", nguoi, now)


def _ky_dong_bo(username: str) -> str:
    khoa = hmac.new(SECRET_KEY.encode(), b"di-thi-truong-ha-tang", hashlib.sha256).digest()
    return hmac.new(khoa, username.encode(), hashlib.sha256).hexdigest()[:32]


def tao_ma_dong_bo(username: str) -> str:
    """Mã xác thực HMAC để bookmarklet trên map.fpt.net gửi dữ liệu trực tiếp lên app."""
    return f"{username}:{_ky_dong_bo(username)}"


def kiem_ma_dong_bo(ma: str) -> str | None:
    """Trả `username` nếu mã đồng bộ hợp lệ và tài khoản là Ban Giám đốc đang hoạt động."""
    try:
        user_ten, ky = str(ma or "").split(":", 1)
    except ValueError:
        return None
    if not user_ten or not hmac.compare_digest(ky.encode(), _ky_dong_bo(user_ten).encode()):
        return None
    with session_scope() as s:
        u = s.execute(select(User).where(User.username == user_ten, User.active.is_(True))).scalar_one_or_none()
        if u is None or not quyen.la_bgd(u):
            return None
        return u.username


def ma_js_dong_bo(goc_url: str, token: str) -> str:
    """Mã JavaScript 1-chạm chạy trên trình duyệt đang mở http://map.fpt.net (kéo về DNG 1 + DNG 2 rồi đẩy lên app)."""
    api = json.dumps(f"{goc_url.rstrip('/')}/api/thi-truong/dong-bo-ha-tang")
    tok = json.dumps(token)
    js = (
        f"(async()=>{{if(location.hostname!=='map.fpt.net'){{alert('Hãy mở http://map.fpt.net và đăng nhập trước rồi bấm lại nút này.');return;}}"
        f"const id='ftel-sync-msg';let d=document.getElementById(id);if(!d){{d=document.createElement('div');d.id=id;"
        f"d.style.cssText='position:fixed;top:16px;right:16px;z-index:999999;background:#0F2742;color:#fff;padding:12px 16px;border-radius:10px;font:13px/1.45 sans-serif;max-width:360px;box-shadow:0 8px 24px rgba(0,0,0,.25)';document.body.appendChild(d);}}"
        f"d.textContent='Đang tải hạ tầng Đà Nẵng 1 & Đà Nẵng 2 từ map.fpt.net...';"
        f"try{{const out={{}};for(const b of ['12','492']){{"
        f"const r=await fetch('/PON/LoadObjectPONByBranch?branchId='+b+'&cabType=2',{{credentials:'include'}});"
        f"if(!r.ok)throw new Error('HTTP '+r.status+' khi tải chi nhánh '+b);"
        f"let j=await r.json();if(typeof j==='string')j=JSON.parse(j);"
        f"out[b]=(j.table||[]).filter(x=>String(x.type)==='3').map(x=>({{type:x.type,name:x.name,latlng:x.latlng,porttotal:x.porttotal,portused:x.portused,portfree:x.portfree}}));}}"
        f"d.textContent='Đang gửi dữ liệu lên App FTEL...';"
        f"const p=await fetch({api},{{method:'POST',headers:{{'Content-Type':'application/json','Authorization':'Bearer '+{tok}}},body:JSON.stringify({{nhanh:out}})}});"
        f"const res=await p.json();"
        f"d.style.background=res.ok?'#027A48':'#B42318';"
        f"d.textContent=res.ok?('✓ '+res.thong_bao):('Lỗi: '+(res.loi||p.status));"
        f"}}catch(e){{d.style.background='#B42318';d.textContent='Lỗi đồng bộ: '+e.message;}}}})()"
    )
    return "javascript:" + js


def dong_bo_extension_zip() -> bytes:
    """Đóng gói tiện ích Chrome (Manifest V3) để nút 'Đồng bộ ngay từ map.fpt.net' trên App chạy 1-chạm."""
    manifest = {
        "manifest_version": 3,
        "name": "FTEL - Cầu nối Đồng bộ map.fpt.net",
        "version": "1.0",
        "description": "Cho phép App Báo cáo FTEL đồng bộ dữ liệu hộp cáp từ map.fpt.net khi bấm 1 nút trên App.",
        "permissions": [],
        "host_permissions": [
            "http://map.fpt.net/*",
            "https://map.fpt.net/*",
            "https://ftel-dng.duckdns.org/*",
            "http://127.0.0.1/*",
            "http://localhost/*",
        ],
        "background": {"service_worker": "background.js"},
        "content_scripts": [{
            "matches": ["https://ftel-dng.duckdns.org/*", "http://127.0.0.1/*", "http://localhost/*"],
            "js": ["content.js"],
        }],
    }
    content_js = (
        'window.addEventListener("message", function (ev) {\n'
        '  if (ev.source !== window || !ev.data || ev.data.type !== "FTEL_DONG_BO_MAP") return;\n'
        '  window.postMessage({ type: "FTEL_DONG_BO_MAP_ACK" }, window.location.origin);\n'
        '  chrome.runtime.sendMessage(ev.data, function (resp) {\n'
        '    var err = chrome.runtime.lastError;\n'
        '    var kq = err ? { ok: false, loi: err.message } : (resp || { ok: false, loi: "Không nhận được phản hồi từ tiện ích." });\n'
        '    window.postMessage(Object.assign({ type: "FTEL_DONG_BO_MAP_KQ" }, kq), window.location.origin);\n'
        '  });\n'
        '});\n'
    )
    background_js = (
        'chrome.runtime.onMessage.addListener(function (msg, _sender, sendResponse) {\n'
        '  if (!msg || msg.type !== "FTEL_DONG_BO_MAP") return;\n'
        '  (async function () {\n'
        '    try {\n'
        '      var out = {};\n'
        '      for (var b of ["12", "492"]) {\n'
        '        var url = "http://map.fpt.net/PON/LoadObjectPONByBranch?branchId=" + b + "&cabType=2";\n'
        '        var r = await fetch(url, { credentials: "include" });\n'
        '        if (!r.ok) throw new Error("HTTP " + r.status + " khi gọi map.fpt.net");\n'
        '        var txt = await r.text();\n'
        '        if (txt.trim().startsWith("<")) throw new Error("Bạn chưa đăng nhập http://map.fpt.net hoặc chưa kết nối mạng nội bộ FPT.");\n'
        '        var j = JSON.parse(txt);\n'
        '        if (typeof j === "string") j = JSON.parse(j);\n'
        '        out[b] = (j.table || []).filter(function (x) { return String(x.type) === "3"; }).map(function (x) {\n'
        '          return { type: x.type, name: x.name, latlng: x.latlng, porttotal: x.porttotal, portused: x.portused, portfree: x.portfree };\n'
        '        });\n'
        '      }\n'
        '      var p = await fetch(msg.api, {\n'
        '        method: "POST",\n'
        '        headers: { "Content-Type": "application/json", "Authorization": "Bearer " + msg.token },\n'
        '        body: JSON.stringify({ nhanh: out }),\n'
        '      });\n'
        '      var res = await p.json();\n'
        '      sendResponse(res);\n'
        '    } catch (e) {\n'
        '      sendResponse({ ok: false, loi: e.message || String(e) });\n'
        '    }\n'
        '  })();\n'
        '  return true;\n'
        '});\n'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        zf.writestr("content.js", content_js)
        zf.writestr("background.js", background_js)
    return buf.getvalue()


@nho(nang_luc.NHOM, 300)
def doc_hop() -> pd.DataFrame:
    models.dam_bao_bang()
    return pd.read_sql_query(text("SELECT nhanh, ngay, ten, pop, tong, trong, lat, lon FROM tt_ha_tang"), engine, parse_dates=["ngay"])


def tom_tat() -> list[dict]:
    """[{ten, so_hop, ngay}] của từng chi nhánh đã nạp."""
    df = doc_hop()
    return [{"ten": ten_nhanh(str(k)), "so_hop": len(g), "ngay": g.ngay.max().date()} for k, g in df.groupby("nhanh")] if len(df) else []


def _gop(df: pd.DataFrame, khung: tuple, phong: int) -> tuple[pd.DataFrame, list, int]:
    """(hộp lẻ, cụm [[lat, lon, số hộp]], tổng số hộp) theo lưới cố định: đếm trọn ô dù ô chỉ lấn một phần vào khung, kéo bản đồ thì số không đổi."""
    nam, tay, bac, dong = khung
    canh = O_CUM / 2 ** min(max(phong, 9), 19)
    a, b = np.floor(df.lat / canh).rename("a"), np.floor(df.lon / canh).rename("b")
    trong = a.between(np.floor(nam / canh), np.floor(bac / canh)) & b.between(np.floor(tay / canh), np.floor(dong / canh))
    x, a, b = df[trong], a[trong], b[trong]
    dong_duc = x.groupby([a, b]).lat.transform("size") >= CUM_TU
    g = x[dong_duc].groupby([a[dong_duc], b[dong_duc]]).agg(lat=("lat", "mean"), lon=("lon", "mean"), so=("lat", "size"))
    cum: list = []
    for r in g.sort_values("so", ascending=False).itertuples():              # hai vòng sát nhau (dưới ~50 px) thì dồn vào vòng lớn, không để che số
        gan = next((c for c in cum if abs(c[0] - r.lat) < 0.6 * canh and abs(c[1] - r.lon) < 0.6 * canh), None)
        if gan:
            gan[2] += int(r.so)
        else:
            cum.append([round(r.lat, 6), round(r.lon, 6), int(r.so)])
    return x[~dong_duc], cum, len(x)


def trong_khung(nam: float, tay: float, bac: float, dong: float, phong: int | None = None) -> dict:
    """Hộp cáp trong khung bản đồ đang xem: {hop: [[lat, lon, trống, tổng, mức, tên]], nhieu: bool, den: ngày số cũ nhất đang hiện}. Mức theo cùng ngưỡng port của POP.
    Có `phong` (đang nhìn xa) thì gộp cụm như map.fpt.net: thêm `cum` [[lat, lon, số hộp]] và `so` = tổng số hộp; `hop` chỉ còn các hộp đứng lẻ."""
    df = doc_hop()
    if df.empty:
        return {"hop": [], "nhieu": False, "den": None}
    x = df[df.lat.between(nam, bac) & df.lon.between(tay, dong)]
    den: date = (x if len(x) else df).ngay.min().date()
    them = {}
    if phong is not None:
        x, cum, so = _gop(df, (nam, tay, bac, dong), phong)
        them = {"cum": cum, "so": so}
    elif len(x) > TOI_DA_VE:
        return {"hop": [], "nhieu": True, "den": f"{den:%d/%m/%Y}"}
    c = nang_luc.cai()
    hop = [[round(r.lat, 6), round(r.lon, 6), int(r.trong), int(r.tong), nang_luc.xet_port(r.tong, r.trong, c)["muc"], r.ten] for r in x.itertuples()]
    return {"hop": hop, "nhieu": False, "den": f"{den:%d/%m/%Y}", **them}


def tom_tat_theo_pop(df: pd.DataFrame | None = None) -> dict[str, dict]:
    """{mã POP: {tong, trong, so_hop, hop_het, lat, lon, nhanh}} từ bảng hộp cáp."""
    df = doc_hop() if df is None else df
    if df.empty:
        return {}
    g = df.groupby("pop").agg(tong=("tong", "sum"), trong=("trong", "sum"), so_hop=("ten", "size"),
                              hop_het=("trong", lambda s: int((s <= 0).sum())),
                              lat=("lat", "median"), lon=("lon", "median"), nhanh=("nhanh", "first"))
    return {str(pop): {"tong": int(r.tong), "trong": int(r.trong), "so_hop": int(r.so_hop), "hop_het": int(r.hop_het),
                       "lat": round(float(r.lat), 6), "lon": round(float(r.lon), 6), "nhanh": str(r.nhanh)}
            for pop, r in g.iterrows() if pop}


def top_hop_pop(pop: str, df: pd.DataFrame | None = None, top: int = 10) -> list[dict]:
    """Top hộp cáp con (tập điểm) còn nhiều port trống nhất của một POP, kèm mật độ cụm ~200m quanh hộp đó."""
    df = doc_hop() if df is None else df
    if df.empty or not pop:
        return []
    sub = df[(df["pop"] == pop) & (df["trong"] > 0)].copy()
    if sub.empty:
        return []
    sub["o"] = [o_luoi.o_cua(a, b) for a, b in zip(sub.lat, sub.lon)]
    cum = sub.groupby("o").agg(cum_hop=("ten", "size"), cum_trong=("trong", "sum"))
    sub = sub.join(cum, on="o")
    sub["pct_trong"] = (sub["trong"] * 100 / sub["tong"].where(sub["tong"] > 0, 1)).round().astype(int)
    sub = sub.sort_values(["trong", "pct_trong", "cum_trong", "ten"], ascending=[False, False, False, True]).head(top)
    return [{
        "ten": r.ten, "trong": int(r.trong), "tong": int(r.tong), "dung": int(r.tong) - int(r.trong),
        "pct_trong": int(r.pct_trong), "cum_hop": int(r.cum_hop), "cum_trong": int(r.cum_trong),
        "lat": round(float(r.lat), 6), "lon": round(float(r.lon), 6),
    } for r in sub.itertuples()]
