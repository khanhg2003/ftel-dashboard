"""Tác nhân 2 "Lập phương án" và 3 "Phản biện" của Đội AI thị trường.

AI tự chọn cần tra gì (công cụ ở `doi_ai_so_lieu`), soạn mỗi phòng một phương án; tác nhân Phản biện gồm LUẬT CỐ ĐỊNH (`kiem`) rồi một AI khác soát lại,
trả về cho tác nhân lập sửa, tối đa `VONG_SUA` vòng. Máy chủ giữ sự thật: mã phòng / phường / ngày / cách làm phải có thật, khu hết port hoặc kỹ thuật quá tải
không được đẩy bán, mọi con số trong câu của AI phải có trong hồ sơ đã tra. Độ tin cậy, "còn thiếu" và cách đo do code tính, không để AI tự chấm.
Không dùng được AI thì lập theo luật (`theo_luat`). Test bằng AI giả: truyền `hoi_ai(messages, tools, vai) -> message`.
"""
from __future__ import annotations

import json
import re

from app import tro_ly_dieu_hanh_nd as nd
from app.thi_truong import de_xuat
from app.thi_truong import doi_ai_so_lieu as sl
from app.thi_truong import nhat_ky_mau as mau

VONG_SUA = 2
VONG_TRA = 10                 # số lượt AI được gọi công cụ trong một lần lập
LOAI = {"ban_moi": "Đẩy bán mới", "thuong_hieu": "Phủ thương hiệu", "giu_khach": "Chăm sóc, giữ khách", "khao_sat": "Khảo sát thị trường"}
CHAN_BAN = ("ban_moi", "thuong_hieu")
CACH = mau.CHON["cach_lam"][1]
THU = ("thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật")
_CAM = re.compile(r"đấu\s*nối", re.I)
KHUNG_SO = "Khung đo: 6 tháng, 90 ngày, 30 ngày, 14 ngày, 2 tháng, 1.000 khách, 100 hộ."

LOI_DAN_LAP = (
    "Bạn là tác nhân LẬP PHƯƠNG ÁN đi thị trường của FPT Telecom Đà Nẵng, Quảng Nam. Sale đi gõ cửa, phát tờ rơi, bán tại chỗ theo phường.\n"
    "Việc của bạn: soạn cho MỖI phòng bán hàng một phương án đi trong tuần, tốt nhất dựa trên số liệu tra được. Tự chọn cần tra gì: xem danh sách phường theo nhiều góc nhìn, "
    "xem tình hình phòng, rồi mở hồ sơ các phường định chọn TRƯỚC khi quyết.\n"
    "Quy tắc:\n"
    "- Mỗi phòng đúng một phương án, hai phòng không cùng một phường. Ưu tiên phường phòng đó đang bán; đi sang phường mới phải nêu lý do.\n"
    "- Phường hết port hoặc kỹ thuật quá tải: không chọn đẩy bán mới hay phủ thương hiệu. Phường chưa rõ năng lực: được chọn nhưng ghi rủi ro.\n"
    "- Chỉ dùng số có trong dữ liệu tra được, chép đúng, không tự cộng trừ chia, không ước đoán. Không nêu nguyên nhân ngoài số liệu.\n"
    "- cn_ban_30_ngay, cn_ban_30_truoc là số hợp đồng CẢ CHI NHÁNH bán ở phường đó, không phải của riêng phòng; số của phòng nằm ở phong_ban_90_ngay.\n"
    "- Viết tiếng Việt dễ hiểu, ngắn. Luôn viết 'online', không dùng từ khác. Không dùng tên cột kỹ thuật.\n"
    "Khi đã đủ, trả về CHỈ một JSON, không kèm chữ nào khác:\n"
    '{"phuong_an": [{"phong": "mã phòng", "ma": "mã phường", "ngay": "yyyy-mm-dd", "loai": "ban_moi|thuong_hieu|giu_khach|khao_sat", '
    '"cach_lam": ["mã cách làm"], "vi_sao": "tối đa 250 ký tự, 1-2 con số làm bằng chứng", "viec": "việc cụ thể cần làm tại chỗ, tối đa 200 ký tự", '
    '"rui_ro": "điều có thể làm phương án không hiệu quả, tối đa 150 ký tự"}]}')

LOI_DAN_SOAT = (
    "Bạn là tác nhân PHẢN BIỆN. Soát từng phương án đi thị trường dựa trên hồ sơ phường kèm theo. Chỉ trả lại khi có lỗi THẬT: lý do trái với số liệu, chọn phường "
    "yếu rõ rệt trong khi hồ sơ cho thấy phòng có chỗ tốt hơn hẳn, việc cần làm không hợp với dân cư hay phản hồi trong nhật ký, hoặc bỏ qua rủi ro lớn. "
    "Không trả lại chỉ vì câu chữ. Trả về CHỈ một JSON: {\"nhan_xet\": [{\"stt\": 1, \"dat\": true, \"ly_do\": \"để trống nếu đạt, tối đa 200 ký tự nếu không đạt\"}]}")


def _ngay_chu(d) -> str:
    return f"{THU[d.weekday()]} {d:%d/%m}"


def yeu_cau(kho: dict) -> str:
    ngay = ", ".join(f"{d.isoformat()} ({THU[d.weekday()]})" for d in kho["ngay"])
    cach = ", ".join(f"{k} = {v}" for k, v in CACH.items())
    return (f"Lập kế hoạch cho các ngày: {ngay}.\nCác phòng cần phương án: {', '.join(kho['phong'])}.\nMã cách làm: {cach}.\n"
            f"Mốc số liệu: {' '.join(kho['moc'])}\nCòn thiếu: {' '.join(kho['thieu'])}\n{KHUNG_SO}")


def lap_bang_ai(kho: dict, messages: list[dict], hoi_ai, ghi) -> list[dict]:
    """Vòng AI gọi công cụ cho tới khi trả JSON. `messages` được nối thêm để lần sửa sau vẫn nhớ những gì đã tra."""
    for vong in range(VONG_TRA):
        ghi(2, f"Gửi cho AI, chờ trả lời (lượt {vong + 1}).", "ai")
        msg = hoi_ai(messages, sl.CONG_CU if vong < VONG_TRA - 1 else None, "lap")
        goi = msg.get("tool_calls") or []
        if not goi:
            messages.append({"role": "assistant", "content": msg.get("content") or ""})
            ds = (nd.doc_json(msg.get("content") or "") or {}).get("phuong_an")
            if not isinstance(ds, list) or not ds:
                raise ValueError("AI không trả về danh sách phương án.")
            return [x for x in ds if isinstance(x, dict)]
        messages.append({"role": "assistant", "content": msg.get("content"), "tool_calls": goi})
        for g in goi:
            try:
                kq, chu = sl.chay_cong_cu(kho, g["function"]["name"], json.loads(g["function"].get("arguments") or "{}"))
            except (ValueError, TypeError, KeyError, AttributeError):
                kq, chu = "Tham số sai.", "Gọi công cụ với tham số sai, tra lại."
            ghi(2, chu, "tra")
            messages.append({"role": "tool", "tool_call_id": g["id"], "content": json.dumps(kq, ensure_ascii=False, default=str)[:20000]})
    raise ValueError("AI tra quá nhiều mà chưa chốt được phương án.")


# ------------------------------------------------------------------ phản biện bằng luật
def chuan(p: dict) -> dict:
    cach = p.get("cach_lam")
    chu = lambda k, n: " ".join(str(p.get(k) or "").split())[:n]                                       # noqa: E731
    return {"phong": str(p.get("phong") or "").strip(), "ma": str(p.get("ma") or "").strip(), "ngay": str(p.get("ngay") or "")[:10], "loai": str(p.get("loai") or "").strip(),
            "cach_lam": [c for c in (cach if isinstance(cach, list) else []) if c in CACH][:3], "vi_sao": chu("vi_sao", 400), "viec": chu("viec", 300), "rui_ro": chu("rui_ro", 220)}


def _su_that(kho: dict, p: dict) -> list:
    """Những gì câu chữ của một phương án được phép nhắc số: hồ sơ phường đó, phòng đó, ngày đi, khung đo."""
    return [kho["phuong"].get(p["ma"]), kho["phong"].get(p["phong"]), [f"{d:%d/%m}" for d in kho["ngay"]], KHUNG_SO, kho["thieu"], kho["moc"]]


def _loi(kho: dict, p: dict, phong_da: set, ma_da: set) -> list[str]:
    ra = []
    if p["phong"] not in kho["phong"]:
        ra.append(f"Mã phòng “{p['phong']}” không có.")
    elif p["phong"] in phong_da:
        ra.append("Phòng này đã có một phương án khác.")
    x = kho["phuong"].get(p["ma"])
    if x is None:
        ra.append(f"Mã phường “{p['ma']}” không có trong dữ liệu.")
    elif p["ma"] in ma_da:
        ra.append(f"{x['phuong']} đã giao cho phòng khác.")
    elif p["loai"] in CHAN_BAN and x["tt_nang_luc"] in ("het_port", "qua_tai"):
        ra.append(f"{x['phuong']}: {x['nang_luc'].lower()}, không được đẩy bán.")
    if p["ngay"] not in {d.isoformat() for d in kho["ngay"]}:
        ra.append("Ngày đi nằm ngoài tuần kế hoạch.")
    if p["loai"] not in LOAI:
        ra.append("Loại chuyến không hợp lệ.")
    if not p["cach_lam"]:
        ra.append("Chưa có cách làm hợp lệ.")
    if not p["vi_sao"] or not p["viec"]:
        ra.append("Thiếu lý do hoặc việc cần làm.")
    chu = f"{p['vi_sao']} {p['viec']} {p['rui_ro']}"
    if _CAM.search(chu):
        ra.append("Dùng chữ không được phép; viết là 'online'.")
    if not nd.kiem_so(nd._THOI_HAN.sub("", chu), _su_that(kho, p)):
        ra.append("Có con số không khớp với hồ sơ phường và phòng.")
    return ra


def kiem(kho: dict, ds: list[dict]) -> list[list[str]]:
    """Lỗi theo luật của từng phương án (đã `chuan`). Phương án trước giữ chỗ phòng và phường trước phương án sau."""
    phong_da, ma_da, ra = set(), set(), []
    for p in ds:
        loi = _loi(kho, p, phong_da, ma_da)
        ra.append(loi)
        if not loi:
            phong_da.add(p["phong"])
            ma_da.add(p["ma"])
    return ra


def soat_bang_ai(kho: dict, ds: list[dict], hoi_ai) -> dict[int, str]:
    """{vị trí: lý do không đạt} theo tác nhân Phản biện. Trả lời hỏng thì coi như không có ý kiến."""
    ho_so = {p["ma"]: kho["phuong"].get(p["ma"]) for p in ds}
    phong = {p["phong"]: kho["phong"].get(p["phong"]) for p in ds}
    gui = {"phuong_an": [{"stt": i + 1, **p} for i, p in enumerate(ds)], "ho_so_phuong": ho_so, "phong": phong, "cach_lam": CACH}
    msg = hoi_ai([{"role": "system", "content": LOI_DAN_SOAT}, {"role": "user", "content": json.dumps(gui, ensure_ascii=False, default=str)[:60000]}], None, "soat")
    ra = {}
    for x in (nd.doc_json(msg.get("content") or "") or {}).get("nhan_xet") or []:
        try:
            i = int(x["stt"]) - 1
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= i < len(ds) and x.get("dat") is False and x.get("ly_do"):
            ra[i] = " ".join(str(x["ly_do"]).split())[:220]
    return ra


def _ten(kho: dict, p: dict) -> str:
    x = kho["phuong"].get(p["ma"])
    return f"{p['phong']} - {x['phuong'] if x else p['ma']}"


def mo_ta(kho: dict, p: dict) -> str:
    """Một phương án thành một dòng nhật ký (chịu được mã, ngày sai do AI trả về)."""
    ngay = next((_ngay_chu(d) for d in kho["ngay"] if d.isoformat() == p["ngay"]), p["ngay"] or "chưa có ngày")
    x = kho["phuong"].get(p["ma"])
    return f"{p['phong']} → {x['phuong'] if x else p['ma']} · {ngay} · {LOAI.get(p['loai'], p['loai'])}"


def _ghi_soan(kho: dict, ds: list[dict], ghi, dau: str) -> None:
    for p in ds:
        ghi(2, f"{dau}: {mo_ta(kho, p)}")
    ghi(2, f"Chuyển {len(ds)} phương án cho Phản biện.", "chuyen")


def lap_va_soat(kho: dict, hoi_ai, ghi, trang_thai) -> list[dict]:
    """Lập, soát, sửa. Trả các phương án đạt luật; ý kiến AI chưa được giải quyết thì giữ kèm `phan_bien`."""
    messages = [{"role": "system", "content": LOI_DAN_LAP}, {"role": "user", "content": yeu_cau(kho)}]
    trang_thai(2, "dang", "AI đang tra số và soạn")
    ds = [chuan(p) for p in lap_bang_ai(kho, messages, hoi_ai, ghi)]
    _ghi_soan(kho, ds, ghi, "Soạn")
    tra_lai, vong = 0, 0
    while True:
        trang_thai(3, "dang", "Đang soát")
        ghi(3, f"Soát luật {len(ds)} phương án: mã phòng, phường, ngày, năng lực, con số.")
        loi = kiem(kho, ds)
        ghi(3, "Gửi AI phản biện soát lại, chờ trả lời.", "ai")
        y_kien = soat_bang_ai(kho, ds, hoi_ai)
        sai = {i: "; ".join(loi[i]) or y_kien.get(i, "") for i in range(len(ds)) if loi[i] or i in y_kien}
        for i, ly_do in sai.items():
            ghi(3, f"Trả lại phương án {_ten(kho, ds[i])}: {ly_do}", "canh")
        if not sai or vong >= VONG_SUA:
            break
        vong, tra_lai = vong + 1, tra_lai + len(sai)
        trang_thai(2, "dang", f"Sửa lần {vong}")
        ghi(3, f"Trả {len(sai)} phương án về cho Lập phương án sửa.", "chuyen")
        messages.append({"role": "user", "content": "Phản biện trả lại:\n" + "\n".join(f"- Phương án {_ten(kho, ds[i])}: {s}" for i, s in sai.items())
                         + "\nSửa các phương án đó (tra thêm nếu cần) rồi trả lại TOÀN BỘ danh sách dưới dạng JSON như trước."})
        ds = [chuan(p) for p in lap_bang_ai(kho, messages, hoi_ai, ghi)]
        _ghi_soan(kho, ds, ghi, "Sau khi sửa")
    dat = []
    for i, p in enumerate(ds):
        if loi[i]:
            ghi(3, f"Bỏ phương án {_ten(kho, p)} vì vẫn sai: {'; '.join(loi[i])}", "canh")
        else:
            dat.append({**p, "phan_bien": y_kien.get(i, "")})
            if i not in y_kien:
                ghi(3, f"Đạt: {_ten(kho, p)}", "dat")
    ghi(3, f"Soát xong: {len(dat)} phương án đạt luật." + (f" Còn {sum(1 for p in dat if p['phan_bien'])} ý kiến chưa giải quyết." if any(p["phan_bien"] for p in dat) else ""))
    trang_thai(2, "xong", f"{len(ds)} phương án, sửa {vong} lần")
    trang_thai(3, "xong", f"Trả lại {tra_lai} lượt" if tra_lai else "Không trả lại")
    return dat


# ------------------------------------------------------------------ phương án theo luật (khi không dùng được AI)
def _loai_theo_luat(x: dict) -> str | None:
    if (x["dvkh"] or {}).get("can_giu"):
        return "giu_khach"
    if x["tt_nang_luc"] in ("het_port", "qua_tai"):
        return None
    if x["tiem_nang"] is not None and x["tiem_nang"] >= de_xuat.cai()["tiem_nang"]:
        return "ban_moi"
    return "thuong_hieu" if x["tiem_nang"] is not None else "khao_sat"


def theo_luat(kho: dict) -> list[dict]:
    """Mỗi phòng: trong các phường phòng đang bán, chọn phường điểm Cần đi (không có thì Tiềm năng) cao nhất còn trống và đủ điều kiện."""
    da, ra = set(), []
    for i, (ma_phong, ph) in enumerate(sorted(kho["phong"].items())):
        ung = [kho["phuong"][y["ma"]] for y in ph["phuong_ban_nhieu"] if y["ma"] not in da]
        ung = [x for x in ung if _loai_theo_luat(x)]
        if not ung:
            continue
        x = max(ung, key=lambda x: (x["diem_can_di"] if x["diem_can_di"] is not None else -1, x["tiem_nang"] or -1))
        da.add(x["ma"])
        ban = next(y["so_hd"] for y in ph["phuong_ban_nhieu"] if y["ma"] == x["ma"])
        loai = _loai_theo_luat(x)
        ly_do = f"{ma_phong} bán {ban} hợp đồng ở đây trong 90 ngày."
        if loai == "giu_khach":
            ly_do += f" Phường đang cần giữ khách: điểm {x['dvkh']['diem_can_giu']} trên 100 theo số Dịch vụ khách hàng."
        if x["cn_ban_30_ngay"] is not None:
            ly_do += f" Cả chi nhánh bán ở phường: 30 ngày gần nhất {x['cn_ban_30_ngay']}, 30 ngày trước đó {x['cn_ban_30_truoc']}."
        hay = ((x["nhat_ky"] or {}).get("cach_lam") or [{}])[0].get("cach")
        cach = next((k for k, v in CACH.items() if v == hay), "go_cua")
        ra.append({"phong": ma_phong, "ma": x["ma"], "ngay": kho["ngay"][i % 5].isoformat(), "loai": loai, "cach_lam": [cach], "vi_sao": ly_do,
                   "viec": "Làm theo cách nêu trên, ghi nhật ký sau buổi: nhà mạng đang dùng, lý do chưa chọn FPT, tháng hết hạn.", "rui_ro": "", "phan_bien": ""})
    return ra


# ------------------------------------------------------------------ phần code gắn thêm
def tin_cay(x: dict, thieu_chung: list[str]) -> tuple[str, list[str]]:
    """(Thấp | Trung bình | Khá, còn thiếu gì) của một phường, theo số nguồn đang có."""
    thieu = []
    nk = x["nhat_ky"]
    if not nk:
        thieu.append("chưa có nhật ký ở phường này")
    elif nk["it_mau"]:
        thieu.append("nhật ký còn ít hộ")
    if not x["port"]:
        thieu.append("chưa rõ port")
    if x["dvkh"] is None:
        thieu.append("chưa có số rời mạng")
    elif any("Dịch vụ khách hàng đã cũ" in t for t in thieu_chung):
        thieu.append("số rời mạng đã cũ")
    return ("Khá" if not thieu else "Trung bình" if len(thieu) == 1 else "Thấp"), thieu


def hoan_chinh(kho: dict, ds: list[dict]) -> list[dict]:
    """Phương án để lưu và hiện: thêm tên hiển thị, ngày chữ, độ tin cậy, còn thiếu, cách đo. Xếp theo ngày đi rồi phòng."""
    n = de_xuat.cai()["do_sau_ngay"]
    ngay = {d.isoformat(): _ngay_chu(d) for d in kho["ngay"]}
    ra = []
    for p in sorted(ds, key=lambda p: (p["ngay"], p["phong"])):
        x = kho["phuong"][p["ma"]]
        tc, thieu = tin_cay(x, kho["thieu"])
        do = de_xuat.MUC_TIEU.get(p["loai"], "Ghi đủ nhật ký của buổi đi: hộ gặp, nhà mạng đang dùng, lý do chưa chọn FPT.").format(n=n)
        ra.append({**p, "phong_ten": kho["phong"][p["phong"]]["ten"], "phuong": x["phuong"], "khu": x["khu"], "ngay_chu": ngay[p["ngay"]], "loai_ten": LOAI[p["loai"]],
                   "cach_ten": [CACH[c] for c in p["cach_lam"]], "tin_cay": tc, "thieu": thieu, "do_bang": do})
    return ra
