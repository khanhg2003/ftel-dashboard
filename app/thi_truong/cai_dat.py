"""Cài đặt của "Đi thị trường": công tắc mở cho trưởng phòng + sale, công tắc chặn, công tắc nhắc ghi nhật ký qua Zalo, và các con số của luật. Lưu ở bảng `cai_dat` (khoá `tt.cau_hinh`, JSON),
BGĐ chỉnh ngay trên trang. MẶC ĐỊNH TẮT CẢ BA công tắc: `mo` tắt thì chỉ BGĐ thấy trang và link sale không ghi được điểm; `chan` tắt là giai đoạn ghi nhận (chỉ cảnh báo)."""
from __future__ import annotations

import json
from datetime import datetime

from app.db import engine, session_scope
from app.models import AuditLog, CaiDat

KHOA = "tt.cau_hinh"
MAC_DINH = {
    "mo": False, "chan": False, "nhac": False,
    "ngay_do": 14, "ngay_do_chung_cu": 30, "ngay_vang": 30, "ban_kinh_chung_cu": 100,
    "diem_toi_thieu": 3, "sai_so_toi_da": 100,
    "khu_toi_da": 2, "o_toi_da": 15, "dang_ky_truoc_ngay": 2, "gio_dang_ky": 14, "gio_tu_nha": 16,
}
# (nhỏ nhất, lớn nhất) cho từng con số BGĐ được chỉnh
GIOI_HAN = {"ngay_do": (1, 90), "ngay_do_chung_cu": (1, 180), "ngay_vang": (1, 180), "ban_kinh_chung_cu": (50, 300), "diem_toi_thieu": (1, 20), "sai_so_toi_da": (20, 500),
            "khu_toi_da": (1, 10), "o_toi_da": (1, 80), "dang_ky_truoc_ngay": (0, 14), "gio_dang_ky": (0, 24), "gio_tu_nha": (0, 24)}
BAN_KINH_CHUNG_CU_M = 80            # hai điểm chung cư cách nhau không quá chừng này là cùng một toà
SO_NGAY_GIU_TOA_DO = 183            # sau 6 tháng xoá toạ độ, giữ ô và ngày


def doc() -> dict:
    CaiDat.__table__.create(engine, checkfirst=True)
    with session_scope() as s:
        dong = s.get(CaiDat, KHOA)
        luu = json.loads(dong.gia_tri) if dong and dong.gia_tri else {}
    return {**MAC_DINH, **{k: v for k, v in luu.items() if k in MAC_DINH}}


def kiem(moi: dict) -> dict:
    """Chuẩn hoá giá trị người dùng nhập; ném ValueError (câu tiếng Việt) nếu ngoài giới hạn hoặc mâu thuẫn."""
    ra = {}
    for k, v in moi.items():
        if k not in MAC_DINH:
            continue
        if isinstance(MAC_DINH[k], bool):
            ra[k] = bool(v)
            continue
        try:
            so = int(v)
        except (TypeError, ValueError):
            raise ValueError("Mọi ô số phải điền số nguyên.") from None
        nho, lon = GIOI_HAN[k]
        if not nho <= so <= lon:
            raise ValueError(f"Có ô số nằm ngoài khoảng cho phép ({nho} đến {lon}).")
        ra[k] = so
    gop = {**doc(), **ra}
    if gop["ngay_vang"] < gop["ngay_do"]:
        raise ValueError("Mốc vàng phải lớn hơn hoặc bằng mốc đỏ.")
    return ra


def luu(moi: dict, nguoi: str) -> dict:
    gop = {**doc(), **kiem(moi)}
    with session_scope() as s:
        dong = s.get(CaiDat, KHOA)
        chu = json.dumps(gop, ensure_ascii=False)
        if dong is None:
            s.add(CaiDat(khoa=KHOA, gia_tri=chu, updated_by=nguoi))
        else:
            dong.gia_tri, dong.updated_by, dong.updated_at = chu, nguoi, datetime.utcnow()
        s.add(AuditLog(username=nguoi, action="di_thi_truong_cai_dat", detail=", ".join(f"{k}={v}" for k, v in moi.items())[:200]))
    return gop
