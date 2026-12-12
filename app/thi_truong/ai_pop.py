"""AI phân tích một POP (CEO 10/12/2026: AI phải quét khu vực rồi nói đi để làm gì) và phần gọi AI dùng chung với `ai_chon.py` (AI tự chọn POP).

AI chỉ nhận số đã gộp theo POP (không tên khách, không tên nhân viên, không số hợp đồng), tên mục bằng tiếng Việt, và chỉ số phục vụ việc KIẾM KHÁCH MỚI. Kết luận nên đi / không do luật (`ket_luan_pop.py`) quyết; AI giải thích
và lập kế hoạch. Câu nào có con số không nằm trong số đã gửi thì bỏ câu đó; phần tóm tắt sai số thì bỏ cả bài. Kết quả nhớ theo bộ số đã gửi nên cùng số liệu
chỉ tốn tiền một lần; trần `TOI_DA_NGAY` lượt gọi một ngày.
"""
from __future__ import annotations

import hashlib
import json
import time

from sqlalchemy import func, select

from app import tro_ly
from app import tro_ly_dieu_hanh_nd as nd
from app.db import session_scope
from app.models import AiNhanXet, AiSuDung
from app.thi_truong import doi_ai_nao as nao
from app.thi_truong import goi_y_pop as gy
from app.thoi_gian import gio_viet_nam

PHIEN = 8                    # đổi lời dặn thì tăng để bài cũ hết hiệu lực
TOI_DA_NGAY = 60
HAN_GIAY = 80
KHI = ("Trước khi đi", "Hôm đi", "Sau khi đi")

LOI_CHUNG = ("Bạn là chuyên gia thị trường của chi nhánh viễn thông FPT, viết cho trưởng phòng kinh doanh đọc trên điện thoại. "
             "Đi thị trường là cử đội tới tận khu để KIẾM KHÁCH MỚI (gõ cửa, phát tờ rơi, chào lắp mới). Chăm khách cũ, gia hạn trả trước, xử lý hợp đồng chờ lắp hay huỷ, "
             "thu nợ KHÔNG phải việc đi thị trường: không lấy làm lý do, không đưa vào việc cần làm. Chỉ dùng số có trong du_lieu: chép đúng, không tính thêm, "
             "không làm tròn lại. Không bịa nguyên nhân, không bịa khuyến mãi, không tự nêu giá. Nói về hợp đồng đã lắp thì dùng chữ 'online'. "
             "Viết như người nói chuyện: tiếng Việt thường, câu ngắn, có chính kiến, không chữ tiếng Anh, không viết tên mục dữ liệu có dấu gạch dưới. Trả về MỘT đối tượng JSON. ")
KIEM_LAI = ("Chi nhánh đã kiểm lại trên số cũ của chính mình: sức bán 90 ngày và 30 ngày đoán tốt nơi tháng sau còn bán nhiều, phường đang bán nhiều thì tháng sau vẫn bán nhiều. "
            "Đà 30 ngày tăng hay giảm, phần nơi khác bán vào, tỷ lệ kèm truyền hình, cách trả tiền, tự đăng ký online KHÔNG đoán được nơi sẽ bán thêm: "
            "đừng nêu chúng làm lý do khu này đáng đi, chỉ dùng để gợi cách chào. Tỷ lệ phủ (phần trăm dân số đang dùng FPT) thấp nghĩa là còn nhiều người chưa dùng. ")
HE_THONG_POP = LOI_CHUNG + KIEM_LAI + (
    "Quy tắc suy luận chân dung khu vực từ số liệu (viết bằng chữ tự nhiên): "
    "- Phí hòa mạng 300.000 đ nhiều nghĩa là khách ký gói một thiết bị nhiều (nhà cấp bốn, phòng trọ, diện tích nhỏ); "
    "500.000 đ nhiều là gói hai thiết bị (nhà hai tầng, nhà ống rộng); 700.000 đ nhiều là gói ba thiết bị (nhà ba tầng trở lên, biệt thự, quán hoặc văn phòng lớn). "
    "- Trả từng tháng cao là khu nhiều khách ở trọ hoặc thuê ngắn hạn, ngại đóng cục tiền lớn; trả trước 3, 6, 12 tháng cao là dân cư ổn định hoặc văn phòng sẵn sàng chi dài hạn. "
    "- Lý do rời mạng 'Chuyển đến nơi có sẵn đường truyền' cao chứng tỏ nhiều người ở trọ hủy ở chỗ cũ chuyển sang trọ mới; "
    "'Người thuê nhà không sử dụng' cao là khu nhiều dãy trọ, nhà cho thuê biến động; 'Ngưng kinh doanh' cao là tuyến mặt bằng buôn bán. "
    "Kết hợp thêm số khách đang dùng, kỹ thuật, hạ tầng và các phòng đang bán để viết nhận định để sale đọc qua là nắm ngay khu này. "
    "Khuôn: {\"tom_tat\": 2-3 câu nói khu này kiếm được khách mới nhờ đâu và khó ở đâu, "
    "\"chan_dung_khu\": 2-3 câu nhận định chân dung dân cư & đặc điểm khu vực (kiểu nhà, trọ hay dân ổn định, khả năng chi trả, cạnh tranh) để sale đọc là hiểu ngay, "
    "\"co_hoi\": tối đa 4 câu, \"rui_ro\": tối đa 3 câu, "
    "\"ke_hoach\": 4-7 mục {\"khi\": một trong 'Trước khi đi' | 'Hôm đi' | 'Sau khi đi', \"viec\": việc cụ thể, đi đâu, làm gì, mang gì}, "
    "\"loi_chao\": lời mở đầu khi gõ cửa một hộ chưa dùng FPT, hợp với khu này, tối đa 2 câu, không nêu giá}. Phải nối số của nhiều khối với nhau, không đọc lại từng số. "
    "co_hoi và rui_ro là MẢNG các câu. Không tự chỉ định hay nhắc tên phòng kinh doanh nào (như IBB1, IBB2...) phải đi hay chia bao nhiêu nhóm, việc đăng ký đi là do từng phòng tự chủ động.")


def _gon(d: dict) -> dict:
    return {k: v for k, v in d.items() if v is not None and v != "" and v != {} and v != []}


def _phong_di(doi: dict | None) -> dict | None:
    return doi and {"tên": doi["ten"], "số người đang bán": doi["so_nguoi"], "số nhóm": doi["so_nhom"], "phòng bán mới ở đây 90 ngày": doi["ban_90_cua_phong"],
                    "chia nhóm": [{"nơi đi": p["khu"], "nhóm số": p["nhom"]} for p in doi["phan_cong"]]}


def du_lieu_pop(h: dict, kl: dict) -> dict:
    """Bảng số gửi cho AI: tên mục tiếng Việt, chỉ số phục vụ việc tìm khách mới."""
    kd, port, roi, dt, lap = h["kd"], h["port"], h["roi"], h["doi_thu"], h["lap"]
    ban = _gon({"bán mới": kd.get("ban_90"), "90 ngày trước đó": kd.get("ban_truoc"), "tăng giảm phần trăm": kd.get("doi_pct"),
                "phần trăm kèm FPT Play": kd.get("play_pct"), "FPT Play toàn chi nhánh": kd.get("play_chung"),
                "phần trăm kèm Camera": kd.get("cam_pct"), "Camera toàn chi nhánh": kd.get("cam_chung"),
                "gói khách hay chọn (phần trăm)": dict(kd.get("goi") or []), "mức giá khách đang mua (phần trăm)": dict(kd.get("gia") or []),
                "phí hòa mạng khách đã đóng (phần trăm)": dict(kd.get("phi") or []), "cách khách mới trả tiền (phần trăm)": dict(kd.get("tra_tien") or []),
                "combo khách mới chọn (phần trăm)": dict(kd.get("combo") or []), "phần trăm tự đăng ký online": kd.get("dkol_pct"),
                "bán 30 ngày gần nhất": kd.get("ban_30"), "30 ngày trước đó": kd.get("ban_30_truoc"), "bán theo tháng": dict(kd.get("theo_thang") or [])})
    return _gon({
        "pop": h["pop"], "phường": h["phuong"], "tỉnh": h["khu"],
        "điều cần lưu ý": kl["can"],
        "tỷ lệ phủ của phường": h.get("phu_phuong"), "tỷ lệ phủ chung của Đà Nẵng": (h.get("phu") or {}).get("chung"),
        "bán 90 ngày của cả POP": ban,
        "các phường trong POP": [{"phường": p["phuong"], "bán 90 ngày": p["ban_90"], "bán 30 ngày": p["ban_30"], "30 ngày trước đó": p["ban_30_truoc"],
                                 "gói chọn nhiều nhất": p["goi"], "phần trăm kèm truyền hình": p["play_pct"], "phần trăm trả từng tháng": p["thang_pct"], **({"tỷ lệ phủ": p["phu_pct"]} if p.get("phu_pct") is not None else {})}
                                for p in kd.get("cac_phuong") or []],
        "lắp đặt": _gon({"số ngày thường lắp xong": lap.get("trung_vi"), "phần trăm lắp chậm": lap.get("cham_pct"), "hợp đồng đang chờ lắp": lap.get("cho")}),
        "kỹ thuật": h.get("ky_thuat"),
        "khách đang dùng": _gon({"đã lắp 13 tháng": (h.get("trang_thai") or {}).get("da_lap"),
                                 "sắp hết hạn trả trước 60 ngày": (h.get("het_han") or {}).get("so"),
                                 "tình trạng": [(r[0], r[1]) for r in ((h.get("trang_thai") or {}).get("dong") or [])[:3]]}),
        "ai đang bán ở POP": _gon({"phòng bán 90 ngày": dict(kd.get("phong") or []),
                                    "nơi khác bán vào": kd.get("ngoai_so"),
                                    "phần trăm nơi khác bán vào": kd.get("ngoai_pct")}),
        "port": port and {"tổng": port["tong"], "còn trống": port["trong"], "số hộp": port["so_hop"], "hộp đã hết chỗ": port["het"],
                          "hộp còn nhiều chỗ": [{"hộp": c["hop"], "port trống": c["trong"]} for c in port["cum"]]},
        "rời mạng năm nay": roi and {"số lượt": roi["tong"], "trên 100 port": roi["tren_100"], "mức giữa các POP": roi["tren_100_giua"],
                                     "lý do": [{"lý do": gy.ly_do_ngan(n), "số lượt": s, "phần trăm": round(p)} for n, s, p in roi["ly_do"]]},
        "đối thủ ở phường": dt and {"số hộ đã hỏi": dt["ho"], "thị phần phần trăm": dict(dt["phan"])},
        "còn thiếu số": h["thieu"], "việc theo số liệu": [{"việc": v["viec"], "cơ sở": v["co_so"]} for v in gy.viec_can_lam(h)]})


def bang_so(du_lieu) -> list:
    """Mọi thứ câu chữ được phép nhắc số (tỷ lệ cho thêm bản làm tròn để "24%" khớp với 23,6)."""
    tron: list = []

    def quet(x):
        if isinstance(x, float):
            tron.extend([round(x), round(x, 1), abs(x)])
        elif isinstance(x, int) and not isinstance(x, bool):
            tron.append(abs(x))
        elif isinstance(x, dict):
            for v in x.values():
                quet(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                quet(v)

    quet(du_lieu)
    return [json.loads(json.dumps(du_lieu, default=str)), tron, nao.KHUNG_SO]


def dung(chu: str, bang: list, ke_hoach: bool = False) -> bool:
    if not chu or "_" in chu or nao._CAM.search(chu):          # "_" = AI chép tên biến, không đưa lên màn hình
        return False
    bo = nao._KE_HOACH if ke_hoach else nd._THOI_HAN
    return not nao.so_sai(bo.sub("", chu), bang)


def cat(x, n: int) -> str:
    return " ".join(str(x or "").split())[:n]


def mang(x) -> list:
    """AI có lúc trả một câu liền thay vì mảng: coi là mảng một câu (đừng tách ra từng chữ)."""
    return x if isinstance(x, list) else [x] if isinstance(x, str) and x.strip() else []


def kiem_pop(j: dict | None, bang: list) -> dict | None:
    if not isinstance(j, dict) or not dung(cat(j.get("tom_tat"), 600), bang):
        return None
    cau = {k: [cat(x, 260) for x in mang(j.get(k)) if isinstance(x, str)] for k in ("co_hoi", "rui_ro")}
    loc = lambda k, n: [c for c in cau[k] if dung(c, bang)][:n]                                                              # noqa: E731
    ke = [{"khi": m.get("khi") if m.get("khi") in KHI else KHI[1], "viec": cat(m.get("viec"), 280)} for m in mang(j.get("ke_hoach")) if isinstance(m, dict)]
    bo = sum(not dung(c, bang) for ds in cau.values() for c in ds) + sum(not dung(m["viec"], bang, ke_hoach=True) for m in ke)
    ke = sorted((m for m in ke if dung(m["viec"], bang, ke_hoach=True)), key=lambda m: KHI.index(m["khi"]))[:7]
    chao = cat(j.get("loi_chao"), 360)
    chan_dung = cat(j.get("chan_dung_khu"), 600)
    return {"tom_tat": cat(j["tom_tat"], 600), "chan_dung_khu": chan_dung if dung(chan_dung, bang) else "",
            "co_hoi": loc("co_hoi", 4), "rui_ro": loc("rui_ro", 3), "ke_hoach": ke, "loi_chao": chao if dung(chao, bang) else "", "bo": bo}


def khoa_nho(*phan) -> str:
    return hashlib.sha256("|".join(str(p) for p in (PHIEN, *phan)).encode()).hexdigest()[:64]


def da_nho(khoa: str) -> dict | None:
    tro_ly._dam_bao_bang()
    with session_scope() as s:
        r = s.get(AiNhanXet, khoa)
        return json.loads(r.noi_dung) if r else None


def _het_luot() -> bool:
    with session_scope() as s:
        n = s.execute(select(func.count()).select_from(AiSuDung).where(AiSuDung.loai.like("tt_pop%"), AiSuDung.ts >= tro_ly._dau_ngay_utc())).scalar()
    return int(n or 0) >= TOI_DA_NGAY


def hoi_ai(user, khoa: str, he_thong: str, du_lieu, kiem, han: int = HAN_GIAY, toi_da: int = 9000) -> dict:
    """{"kq": bài đã kiểm | None, "loi": vì sao không có, "cu": lấy bài đã nhớ, "giay": thời gian gọi}."""
    cu = da_nho(khoa)
    if cu:
        return {"kq": cu, "loi": "", "cu": True}
    bat_dau = time.monotonic()
    try:
        ch = tro_ly.kiem_tra(user)
        if _het_luot():
            return {"kq": None, "loi": f"Hôm nay AI đã phân tích đủ {TOI_DA_NGAY} lượt, mai chạy tiếp."}
        tin = [{"role": "system", "content": he_thong}, {"role": "user", "content": json.dumps({"du_lieu": du_lieu}, ensure_ascii=False, default=str)}]
        msg = tro_ly.hoi(tin, ch["model_nhan_xet"], ch["key"], user.username, "tt_pop", han=han, toi_da=toi_da, suy_nghi="low", dinh_dang={"type": "json_object"})
    except tro_ly.LoiAI as e:
        return {"kq": None, "loi": str(e)}
    kq = kiem(nd.doc_json(msg.get("content") or ""), bang_so(du_lieu))
    if kq is None:
        return {"kq": None, "loi": "AI trả lời có con số không khớp số liệu nên đã bỏ. Bấm chạy lại để thử lần nữa."}
    kq["luc"] = f"{gio_viet_nam():%H:%M %d/%m}"
    with session_scope() as s:
        s.merge(AiNhanXet(khoa=khoa, loai="tt_pop", noi_dung=json.dumps(kq, ensure_ascii=False), username=user.username))
    return {"kq": kq, "loi": "", "cu": False, "giay": int(time.monotonic() - bat_dau)}


def phan_tich_pop(h: dict, kl: dict, user) -> dict:
    khoa = khoa_nho("pop", h["pop"], h["den"], "an" if h.get("an_dvkh") else "du", kl["muc"], (h.get("doi") or {}).get("phong"))
    return hoi_ai(user, khoa, HE_THONG_POP, du_lieu_pop(h, kl), kiem_pop)
