"""Tác nhân 2 "Lập phương án" và 3 "Phản biện" của Đội AI thị trường.

AI tự chọn cần tra gì (công cụ ở `doi_ai_so_lieu`), soạn mỗi phòng một phương án; tác nhân Phản biện gồm LUẬT CỐ ĐỊNH (`kiem`) rồi một AI khác soát lại,
trả về cho tác nhân lập sửa, tối đa `VONG_SUA` vòng. Máy chủ giữ sự thật: mã phòng / phường / ngày / cách làm phải có thật, khu hết port hoặc kỹ thuật quá tải
không được đẩy bán, phường Ban Giám đốc đã bác thì không giao lại, số trong phần lý do và rủi ro phải có trong hồ sơ (phần việc cần làm được đặt số kế hoạch
như giờ đi, số tờ rơi). Câu trả lại nói đúng con số nào sai. Độ tin cậy, "còn thiếu" và cách đo do code tính, không để AI tự chấm.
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
_KY_THUAT = re.compile(r"\b\w+_\w+\b|\bP\d{2}\b|\b(?:DNG|QNM)\|")        # tên cột, mã phường lọt vào câu chữ
_DON_VI = (r"giờ|phút|ngày|tuần|buổi|ca|lượt|người|sale|bạn|nhóm|đội|tờ|hộ|nhà|điểm|tuyến|cụm|hẻm|kiệt|cuộc|khách|phần quà|băng rôn")
_KE_HOACH = re.compile(rf"(?<![\d.,])(?:\d{{1,2}}(?:h(?![^\W\d_])\d{{0,2}}|:\d{{2}})"            # giờ: 17h, 17h30, 17:00
                       rf"|\d+(?:[.,]\d+)*(?:\s*[-–]\s*\d+)?\s*(?:{_DON_VI})\b)", re.I)                  # số kèm đơn vị: 3 người, 200 tờ
KHUNG_SO = "Khung đo: 6 tháng, 90 ngày, 30 ngày, 14 ngày, 2 tháng, 1.000 khách, 100 hộ."

LOI_DAN_LAP = (
    "Bạn là tác nhân LẬP PHƯƠNG ÁN đi thị trường của FPT Telecom Đà Nẵng, Quảng Nam. Sale đi gõ cửa, phát tờ rơi, bán tại chỗ theo phường.\n"
    "Việc của bạn: soạn cho MỖI phòng bán hàng một phương án đi trong tuần, tốt nhất dựa trên số liệu tra được. Tự chọn cần tra gì: xem danh sách phường theo nhiều góc nhìn, "
    "xem tình hình phòng, rồi mở hồ sơ các phường định chọn TRƯỚC khi quyết.\n"
    "Quy tắc:\n"
    "- Mỗi phòng đúng một phương án, hai phòng không cùng một phường. Ưu tiên phường phòng đó đang bán; đi sang phường mới phải nêu lý do.\n"
    "- Phường hết port hoặc kỹ thuật quá tải: không chọn đẩy bán mới hay phủ thương hiệu. Phường chưa rõ năng lực: được chọn nhưng ghi rủi ro.\n"
    "- Phường rất rộng nên phải chỉ rõ nơi đi: trong hồ sơ phường có mục 'các POP trong phường'. Mỗi phương án (trừ khảo sát) PHẢI chọn đúng MỘT POP trong mục đó "
    "và chép đúng mã vào trường pop (ví dụ DNGP133). Đẩy bán, phủ thương hiệu: chọn POP có nhiều hợp đồng và còn port, không chọn POP hết port hay kỹ thuật quá tải. "
    "Giữ khách: chọn POP có nhiều lượt rời mạng. Có 'cụm hộp cáp còn port' thì nhắc tên hộp trong việc cần làm. Hồ sơ không có tên đường: không tự nghĩ ra tên đường.\n"
    "- Mục 'bài học' là kết quả đo từ các buổi đi trước và ý kiến Ban Giám đốc: phải tính tới. Phường Ban Giám đốc đã bác cho phòng nào thì không giao lại cho phòng đó. "
    "Phường có 'số liệu bị nghi sai' thì không dựa vào đó để đẩy bán.\n"
    "- Trong vi_sao và rui_ro: chỉ dùng số có trong dữ liệu tra được, chép đúng, không tự cộng trừ chia, không ước đoán, không nêu nguyên nhân ngoài số liệu. "
    "Trong viec: được đặt số kế hoạch kèm đơn vị (giờ đi, số người, số hộ, số tờ rơi).\n"
    "- 'cả chi nhánh bán ...' là hợp đồng của MỌI phòng ở phường đó; số của riêng phòng nằm ở 'phòng bán ở đây 90 ngày'.\n"
    "- Viết tiếng Việt dễ hiểu, ngắn, như nói với trưởng phòng. Gọi phường bằng tên, không viết mã P01. Không chép tên mục dữ liệu thành mã.\n"
    "- Chữ 'online' CHỈ dùng để chỉ hợp đồng đã lắp xong và đang dùng (ví dụ 'đã online 40 hợp đồng'). Không ghép vào việc khác: không viết 'dịch vụ online', "
    "'khách online'. Không dùng chữ nào khác thay cho 'online'.\n"
    "Khi đã đủ, trả về CHỈ một JSON, không kèm chữ nào khác:\n"
    '{"phuong_an": [{"phong": "mã phòng", "ma": "mã phường dạng P01", "pop": "mã POP trong phường, để trống nếu khảo sát", "ngay": "yyyy-mm-dd", "loai": "ban_moi|thuong_hieu|giu_khach|khao_sat", '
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
    bac = "; ".join(f"{phong} - {kho['phuong'][ma]['phuong']} ({ly_do})" for (phong, ma), ly_do in kho["bac"].items())
    them = f"\nBan Giám đốc đã bác, không giao lại: {bac}." if bac else ""
    return (f"Lập kế hoạch cho các ngày: {ngay}.\nCác phòng cần phương án: {', '.join(kho['phong'])}.\nMã cách làm: {cach}.\n"
            f"Mốc số liệu: {' '.join(kho['moc'])}\nCòn thiếu: {' '.join(kho['thieu'])}\n{KHUNG_SO}{them}")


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
def chuan(p: dict, kho: dict | None = None) -> dict:
    """Phương án AI trả về -> đúng khuôn; mã phường ngắn đổi lại thành mã hồ sơ."""
    cach = p.get("cach_lam")
    chu = lambda k, n: " ".join(str(p.get(k) or "").split())[:n]                                       # noqa: E731
    ma = str(p.get("ma") or "").strip()
    return {"phong": str(p.get("phong") or "").strip(), "ma": sl.ma_that(kho, ma) if kho else ma, "pop": str(p.get("pop") or "").strip().upper(), "ngay": str(p.get("ngay") or "")[:10], "loai": str(p.get("loai") or "").strip(),
            "cach_lam": [c for c in (cach if isinstance(cach, list) else []) if c in CACH][:3], "vi_sao": chu("vi_sao", 400), "viec": chu("viec", 300), "rui_ro": chu("rui_ro", 220)}


def _su_that(kho: dict, p: dict) -> list:
    """Những gì câu chữ của một phương án được phép nhắc số: hồ sơ phường đó, phòng đó, ngày đi, khung đo."""
    return [kho["phuong"].get(p["ma"]), kho["phong"].get(p["phong"]), [f"{d:%d/%m}" for d in kho["ngay"]], KHUNG_SO, kho["thieu"], kho["moc"]]


def so_sai(chu: str, su_that) -> list[str]:
    """Các con số trong câu không có trong bảng sự thật (đọc được 1.234 và 5,4%)."""
    return [t for t in nd._SO.findall(chu or "") if not nd.kiem_so(t, su_that)]


def _loi_cau_chu(kho: dict, p: dict) -> list[str]:
    ra = []
    chu = f"{p['vi_sao']} {p['viec']} {p['rui_ro']}"
    if _CAM.search(chu):
        ra.append("Dùng chữ không được phép; viết là 'online'.")
    ky_thuat = _KY_THUAT.search(chu)
    if ky_thuat:
        ra.append(f"Câu còn tên kỹ thuật “{ky_thuat.group(0)}”; viết bằng tiếng Việt thường, gọi phường bằng tên.")
    su_that = _su_that(kho, p)
    for ten, phan, bo in (("lý do", p["vi_sao"], nd._THOI_HAN), ("việc cần làm", p["viec"], _KE_HOACH), ("rủi ro", p["rui_ro"], nd._THOI_HAN)):
        sai = so_sai(bo.sub("", phan), su_that)
        if sai:
            ra.append(f"Số {', '.join(sai[:3])} ở phần {ten} không có trong hồ sơ (câu: “{phan[:140]}”). Chép đúng số trong hồ sơ hoặc bỏ số đó.")
    return ra


def _loi_pop(p: dict, x: dict | None) -> list[str]:
    """POP phải là một POP có trong hồ sơ phường; bán thì POP không hết port / quá tải. Phường không có POP nào đủ căn cứ thì không bắt buộc."""
    pops = {d["ma_pop"]: d for d in (x or {}).get("pop") or []}
    if not pops:
        return []
    if p["pop"] and p["pop"] not in pops:
        return [f"POP “{p['pop']}” không nằm trong hồ sơ {x['phuong']}. Chọn một trong: {', '.join(pops)}."]
    if not p["pop"]:
        return [] if p["loai"] == "khao_sat" else [f"Chưa chọn POP trong {x['phuong']}. Chọn một trong: {', '.join(pops)}."]
    if p["loai"] in CHAN_BAN and pops[p["pop"]]["tt_nang_luc"] in ("het_port", "qua_tai"):
        return [f"POP {p['pop']}: {pops[p['pop']]['nang_luc'].lower()}, không được đẩy bán. Chọn POP khác."]
    return []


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
    elif (p["phong"], p["ma"]) in kho["bac"]:
        ra.append(f"Ban Giám đốc đã bác {x['phuong']} cho phòng này ({kho['bac'][(p['phong'], p['ma'])]}). Chọn phường khác.")
    elif p["loai"] in CHAN_BAN and x["tt_nang_luc"] in ("het_port", "qua_tai"):
        ra.append(f"{x['phuong']}: {x['nang_luc'].lower()}, không được đẩy bán.")
    elif p["loai"] in CHAN_BAN and p["ma"] in kho["nghi"]:
        ra.append(f"Số liệu {x['phuong']} đang bị nghi sai: chỉ được khảo sát hoặc chăm sóc.")
    ra += _loi_pop(p, x)
    if p["ngay"] not in {d.isoformat() for d in kho["ngay"]}:
        ra.append("Ngày đi nằm ngoài tuần kế hoạch.")
    if p["loai"] not in LOAI:
        ra.append("Loại chuyến không hợp lệ.")
    if not p["cach_lam"]:
        ra.append("Chưa có cách làm hợp lệ.")
    if not p["vi_sao"] or not p["viec"]:
        ra.append("Thiếu lý do hoặc việc cần làm.")
    return ra + _loi_cau_chu(kho, p)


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
    ho_so = [kho["phuong"][p["ma"]] for p in ds if p["ma"] in kho["phuong"]]
    phong = [kho["phong"][p["phong"]] for p in ds if p["phong"] in kho["phong"]]
    pa = [{"stt": i + 1, "phòng": p["phong"], "phường": (kho["phuong"].get(p["ma"]) or {}).get("phuong", p["ma"]), "ngày": p["ngay"], "loại": LOAI.get(p["loai"], p["loai"]), "POP": p["pop"],
           "cách làm": [CACH[c] for c in p["cach_lam"]], "vì sao": p["vi_sao"], "việc cần làm": p["viec"], "rủi ro": p["rui_ro"]} for i, p in enumerate(ds)]
    gui = {"phương án": pa, "hồ sơ phường": sl.cho_ai(kho, ho_so), "phòng": sl.cho_ai(kho, phong)}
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
    return f"{p['phong']} - {x['phuong'] if x else p['ma']}" + (f" ({p['pop']})" if p.get("pop") else "")


def mo_ta(kho: dict, p: dict) -> str:
    """Một phương án thành một dòng nhật ký (chịu được mã, ngày sai do AI trả về)."""
    ngay = next((_ngay_chu(d) for d in kho["ngay"] if d.isoformat() == p["ngay"]), p["ngay"] or "chưa có ngày")
    x = kho["phuong"].get(p["ma"])
    return f"{p['phong']} → {x['phuong'] if x else p['ma']}" + (f", POP {p['pop']}" if p.get("pop") else "") + f" · {ngay} · {LOAI.get(p['loai'], p['loai'])}"


def _ghi_soan(kho: dict, ds: list[dict], ghi, dau: str) -> None:
    for p in ds:
        ghi(2, f"{dau}: {mo_ta(kho, p)}")
    ghi(2, f"Chuyển {len(ds)} phương án cho Phản biện.", "chuyen")


def lap_va_soat(kho: dict, hoi_ai, ghi, trang_thai) -> list[dict]:
    """Lập, soát, sửa. Trả các phương án đạt luật; ý kiến AI chưa được giải quyết thì giữ kèm `phan_bien`."""
    messages = [{"role": "system", "content": LOI_DAN_LAP}, {"role": "user", "content": yeu_cau(kho)}]
    trang_thai(2, "dang", "AI đang tra số và soạn")
    ds = [chuan(p, kho) for p in lap_bang_ai(kho, messages, hoi_ai, ghi)]
    _ghi_soan(kho, ds, ghi, "Soạn")
    tra_lai, vong = 0, 0
    while True:
        trang_thai(2, "xong", "Đã chuyển Phản biện")          # mỗi lúc chỉ một bàn đang làm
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
        trang_thai(3, "cho", "Chờ bản sửa")
        trang_thai(2, "dang", f"Sửa lần {vong}")
        ghi(3, f"Trả {len(sai)} phương án về cho Lập phương án sửa.", "chuyen")
        messages.append({"role": "user", "content": "Phản biện trả lại:\n" + "\n".join(f"- Phương án {_ten(kho, ds[i])}: {s}" for i, s in sai.items())
                         + "\nSửa các phương án đó (tra thêm nếu cần) rồi trả lại TOÀN BỘ danh sách dưới dạng JSON như trước."})
        ds = [chuan(p, kho) for p in lap_bang_ai(kho, messages, hoi_ai, ghi)]
        _ghi_soan(kho, ds, ghi, "Sau khi sửa")
    dat = []
    for i, p in enumerate(ds):
        if loi[i]:
            ghi(3, f"Bỏ phương án {_ten(kho, p)} vì vẫn sai: {'; '.join(loi[i])}", "canh")
        else:
            dat.append({**p, "phan_bien": y_kien.get(i, ""), "nguon": "ai"})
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


def _pop_theo_luat(x: dict, loai: str) -> str:
    """POP nên đi trong phường khi lập theo luật: bán thì POP nhiều hợp đồng còn port; giữ khách thì POP rời mạng nhiều; không có POP đủ căn cứ thì để trống."""
    ds = x["pop"]
    if loai in CHAN_BAN:
        ds = [d for d in ds if d["tt_nang_luc"] not in ("het_port", "qua_tai")]
    if loai == "giu_khach":
        ds = sorted(ds, key=lambda d: -(d["roi_mang_luot"] or 0))
    return ds[0]["ma_pop"] if ds else ""


def theo_luat(kho: dict, chi_phong: set | None = None, da: set | None = None) -> list[dict]:
    """Mỗi phòng: trong các phường phòng đang bán, chọn phường điểm Cần đi (không có thì Tiềm năng) cao nhất còn trống, đủ điều kiện và chưa bị bác.
    `chi_phong` + `da` (phường đã giao): chỉ bù cho các phòng còn thiếu."""
    da, ra = set(da or ()), []
    for i, (ma_phong, ph) in enumerate(sorted(kho["phong"].items())):
        if chi_phong is not None and ma_phong not in chi_phong:
            continue
        ung = [kho["phuong"][y["ma"]] for y in ph["phuong_ban_nhieu"] if y["ma"] not in da and (ma_phong, y["ma"]) not in kho["bac"]]
        ung = [x for x in ung if _loai_theo_luat(x)]
        if not ung:
            continue
        x = max(ung, key=lambda x: (x["diem_can_di"] if x["diem_can_di"] is not None else -1, x["tiem_nang"] or -1))
        da.add(x["ma"])
        ban = next(y["so_hd"] for y in ph["phuong_ban_nhieu"] if y["ma"] == x["ma"])
        loai = _loai_theo_luat(x)
        if loai in CHAN_BAN and x["ma"] in kho["nghi"]:
            loai = "khao_sat"
        ly_do = f"{ma_phong} bán {ban} hợp đồng ở đây trong 90 ngày."
        if loai == "giu_khach":
            ly_do += f" Phường đang cần giữ khách: điểm {x['dvkh']['diem_can_giu']} trên 100 theo số Dịch vụ khách hàng."
        if x["cn_ban_30_ngay"] is not None:
            ly_do += f" Cả chi nhánh bán ở phường: 30 ngày gần nhất {x['cn_ban_30_ngay']}, 30 ngày trước đó {x['cn_ban_30_truoc']}."
        hay = ((x["nhat_ky"] or {}).get("cach_lam") or [{}])[0].get("cach")
        cach = next((k for k, v in CACH.items() if v == hay), "go_cua")
        ra.append({"phong": ma_phong, "ma": x["ma"], "ngay": kho["ngay"][i % 5].isoformat(), "pop": _pop_theo_luat(x, loai), "loai": loai, "cach_lam": [cach], "vi_sao": ly_do,
                   "viec": "Làm theo cách nêu trên, ghi nhật ký sau buổi: nhà mạng đang dùng, lý do chưa chọn FPT, tháng hết hạn.", "rui_ro": "", "phan_bien": "", "nguon": "luat"})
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
    if any("có thể thiếu hoặc sai" in t for t in thieu_chung):
        thieu.append("số bán có thể thiếu")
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
