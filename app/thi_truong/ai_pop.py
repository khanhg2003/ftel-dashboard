"""AI phân tích một POP và so các POP để chọn (CEO 10/12/2026: AI phải quét khu vực rồi nói đi để làm gì).

AI chỉ nhận số đã gộp theo POP (không tên khách, không tên nhân viên, không số hợp đồng). Kết luận nên đi / không do luật (`ket_luan_pop.py`) quyết; AI giải thích
và lập kế hoạch. Câu nào có con số không nằm trong số đã gửi thì bỏ câu đó; phần tóm tắt sai số thì bỏ cả bài. Kết quả nhớ theo (POP, ngày số) nên mỗi POP
chỉ tốn tiền một lần mỗi ngày số; trần `TOI_DA_NGAY` lượt gọi một ngày.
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

PHIEN = 2                    # đổi lời dặn thì tăng để bài cũ hết hiệu lực
TOI_DA_NGAY = 60
HAN_GIAY = 80
KHI = ("Trước khi đi", "Hôm đi", "Sau khi đi")

_CHUNG = ("Bạn là chuyên gia thị trường của chi nhánh viễn thông FPT, viết cho trưởng phòng kinh doanh đọc trên điện thoại. Chỉ dùng số có trong du_lieu: chép đúng, "
          "không tính thêm, không làm tròn lại. Không bịa nguyên nhân, không bịa khuyến mãi, không tự nêu giá. Nói về hợp đồng đã lắp thì dùng chữ 'online'. "
          "Tiếng Việt thường, câu ngắn, có chính kiến, không dùng tên cột hay chữ tiếng Anh. Trả về MỘT đối tượng JSON. ")
HE_THONG_POP = _CHUNG + ("Khuôn: {\"tom_tat\": 2-3 câu nói khu này là khu thế nào và đi thì được gì, bám theo ket_luan; \"co_hoi\": tối đa 4 câu, \"rui_ro\": tối đa 3 câu, "
                         "\"ke_hoach\": 4-7 mục {\"khi\": một trong 'Trước khi đi' | 'Hôm đi' | 'Sau khi đi', \"viec\": việc cụ thể, đi đâu, ai làm, mang gì}, "
                         "\"loi_chao\": lời mở đầu khi gõ cửa, hợp với khu này, tối đa 2 câu, không nêu giá}. Phải nối số của nhiều khối với nhau, không đọc lại từng số. "
                         "co_hoi và rui_ro là MẢNG các câu. Kế hoạch là của CẢ MỘT PHÒNG KINH DOANH nhiều người do trưởng phòng điều hành (du_lieu.phong_di), không phải của một người: mỗi việc ghi rõ ai làm "
                         "(trưởng phòng, nhóm số mấy theo phan_cong, hay cả phòng) và làm ở đâu. Chỉ giao cho phòng phần việc của phòng (cho_lap_cua_phong, sap_het_cua_phong). Mọi số của cả POP là của nhiều phòng cộng lại: "
                         "chỉ dùng để hiểu khu này, KHÔNG bảo phòng gọi lại hay xử lý.")
HE_THONG_CHON = _CHUNG + ("du_lieu là vài POP phòng có thể đi. Khuôn: {\"tom_tat\": 2-3 câu nói nên đi đâu trước và vì sao hơn các POP còn lại, "
                          "\"thu_tu\": [{\"pop\": mã POP trong du_lieu, \"vi_sao\": 1 câu}] xếp từ nên đi nhất, tối đa 3 mục}. Không xếp POP 'CHƯA NÊN ĐI' lên đầu.")


def du_lieu_pop(h: dict, kl: dict) -> dict:
    """Bảng số gửi cho AI: bỏ những gì không cần (toạ độ, ngày), giữ số đã gộp."""
    kd = {k: v for k, v in h["kd"].items() if k not in ("thang", "sale")}
    port = None if not h["port"] else {"tong": h["port"]["tong"], "trong": h["port"]["trong"], "so_hop": h["port"]["so_hop"], "hop_het_cho": h["port"]["het"],
                                       "hop_con_nhieu": [{"hop": c["hop"], "port_trong": c["trong"]} for c in h["port"]["cum"]]}
    roi = None if not h["roi"] else {"tong_luot": h["roi"]["tong"], "tren_100_port": h["roi"]["tren_100"], "muc_giua": h["roi"]["tren_100_giua"],
                                     "ly_do": [{"ly_do": gy.ly_do_ngan(n), "so": s, "phan_tram": round(p)} for n, s, p in h["roi"]["ly_do"]]}
    return {"pop": h["pop"], "phuong": h["phuong"], "tinh": h["khu"], "ket_luan": {k: kl[k] for k in ("ten", "ung_ho", "can", "muc_dich", "thay_vao", "chac")},
            "phong_di": h.get("doi"), "kinh_doanh_ca_pop_90_ngay": kd, "lap_dat": {k: v for k, v in h["lap"].items() if k != "cho"}, "ha_tang_port": port, "roi_mang_nam_nay": roi,
            "khach_da_lap": h["trang_thai"], "canh_bao_dvkh": h.get("canh_bao"), "phuong_dvkh": h.get("dvkh_phuong"), "doi_thu_o_phuong": h["doi_thu"],
            "con_thieu_so": h["thieu"], "viec_theo_luat": gy.viec_can_lam(h)}


def _bang(du_lieu) -> list:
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


def _dung(chu: str, bang: list, ke_hoach: bool = False) -> bool:
    if not chu or nao._CAM.search(chu):
        return False
    bo = nao._KE_HOACH if ke_hoach else nd._THOI_HAN
    return not nao.so_sai(bo.sub("", chu), bang)


def _cau(x, n: int) -> str:
    return " ".join(str(x or "").split())[:n]


def _ds(x) -> list:
    """AI có lúc trả một câu liền thay vì mảng: coi là mảng một câu (đừng tách ra từng chữ)."""
    return x if isinstance(x, list) else [x] if isinstance(x, str) and x.strip() else []


def kiem_pop(j: dict | None, bang: list) -> dict | None:
    if not isinstance(j, dict) or not _dung(_cau(j.get("tom_tat"), 600), bang):
        return None
    cau = {k: [_cau(x, 260) for x in _ds(j.get(k)) if isinstance(x, str)] for k in ("co_hoi", "rui_ro")}
    loc = lambda k, n: [c for c in cau[k] if _dung(c, bang)][:n]                                                              # noqa: E731
    ke = [{"khi": m.get("khi") if m.get("khi") in KHI else KHI[1], "viec": _cau(m.get("viec"), 280)} for m in _ds(j.get("ke_hoach")) if isinstance(m, dict)]
    bo = sum(not _dung(c, bang) for ds in cau.values() for c in ds) + sum(not _dung(m["viec"], bang, ke_hoach=True) for m in ke)
    ke = sorted((m for m in ke if _dung(m["viec"], bang, ke_hoach=True)), key=lambda m: KHI.index(m["khi"]))[:7]
    chao = _cau(j.get("loi_chao"), 360)
    return {"tom_tat": _cau(j["tom_tat"], 600), "co_hoi": loc("co_hoi", 4), "rui_ro": loc("rui_ro", 3), "ke_hoach": ke, "loi_chao": chao if _dung(chao, bang) else "", "bo": bo}


def kiem_chon(j: dict | None, bang: list, pops: set) -> dict | None:
    if not isinstance(j, dict) or not _dung(_cau(j.get("tom_tat"), 600), bang):
        return None
    ds = [{"pop": str(m.get("pop") or "").strip().upper(), "vi_sao": _cau(m.get("vi_sao"), 260)} for m in (j.get("thu_tu") or []) if isinstance(m, dict)]
    ds = [m for m in ds if m["pop"] in pops and _dung(m["vi_sao"], bang)][:3]
    return {"tom_tat": _cau(j["tom_tat"], 600), "thu_tu": ds} if ds else None


def _khoa(*phan) -> str:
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


def _hoi(user, khoa: str, he_thong: str, du_lieu, kiem) -> dict:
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
        msg = tro_ly.hoi(tin, ch["model_nhan_xet"], ch["key"], user.username, "tt_pop", han=HAN_GIAY, toi_da=9000, suy_nghi="low", dinh_dang={"type": "json_object"})
    except tro_ly.LoiAI as e:
        return {"kq": None, "loi": str(e)}
    kq = kiem(nd.doc_json(msg.get("content") or ""), _bang(du_lieu))
    if kq is None:
        return {"kq": None, "loi": "AI trả lời có con số không khớp số liệu nên đã bỏ. Bấm chạy lại để thử lần nữa."}
    with session_scope() as s:
        s.merge(AiNhanXet(khoa=khoa, loai="tt_pop", noi_dung=json.dumps(kq, ensure_ascii=False), username=user.username))
    return {"kq": kq, "loi": "", "cu": False, "giay": int(time.monotonic() - bat_dau)}


def phan_tich_pop(h: dict, kl: dict, user) -> dict:
    khoa = _khoa("pop", h["pop"], h["den"], "an" if h.get("an_dvkh") else "du", kl["muc"], (h.get("doi") or {}).get("phong"))
    return _hoi(user, khoa, HE_THONG_POP, du_lieu_pop(h, kl), kiem_pop)


def so_va_chon(phong: str, ds: list[tuple[dict, dict]], user) -> dict:
    """`ds` = [(hồ sơ, kết luận)] của các POP đang được gợi ý."""
    if not ds:
        return {"kq": None, "loi": ""}
    gon = [{"pop": h["pop"], "phuong": h["phuong"], "ket_luan": kl["ten"], "nen_di_vi": kl["ung_ho"], "dieu_can": kl["can"], "di_de": kl["muc_dich"]} for h, kl in ds]
    khoa = _khoa("chon", phong, ds[0][0]["den"], "an" if ds[0][0].get("an_dvkh") else "du", ",".join(f"{h['pop']}:{kl['muc']}" for h, kl in ds))
    return _hoi(user, khoa, HE_THONG_CHON, gon, lambda j, bang: kiem_chon(j, bang, {h["pop"] for h, _ in ds}))
