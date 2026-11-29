"""Lưới ô vuông cạnh ~200 m. Mã ô "hàng:cột" tính thẳng từ toạ độ bằng hai bước cố định, nên không cần dữ liệu ranh giới nào.

Trình duyệt (`assets/thi_truong.js`, `app/thi_truong/web/sale.js`) dùng đúng hai bước này do máy chủ gửi xuống, KHÔNG tự tính lại hằng số.
"""
from __future__ import annotations

import math

CANH_M = 200.0
VI_DO_GOC = 16.05                                   # vĩ độ giữa Đà Nẵng: chiều ngang của ô quy đổi theo vĩ độ này
BUOC_VI = CANH_M / 111_320.0
BUOC_KINH = CANH_M / (111_320.0 * math.cos(math.radians(VI_DO_GOC)))
# Khung hợp lệ quanh Đà Nẵng - Quảng Nam: toạ độ ngoài khung là lỗi máy (hoặc giả) nên không nhận.
KHUNG = {"vi": (14.8, 16.8), "kinh": (106.8, 109.2)}


def trong_khung(lat: float, lon: float) -> bool:
    return KHUNG["vi"][0] <= lat <= KHUNG["vi"][1] and KHUNG["kinh"][0] <= lon <= KHUNG["kinh"][1]


def o_cua(lat: float, lon: float) -> str:
    return f"{math.floor(lat / BUOC_VI)}:{math.floor(lon / BUOC_KINH)}"


def tach_o(o: str) -> tuple[int, int]:
    h, c = str(o).split(":")
    return int(h), int(c)


def tam_o(o: str) -> tuple[float, float]:
    h, c = tach_o(o)
    return (h + 0.5) * BUOC_VI, (c + 0.5) * BUOC_KINH


def o_hop_le(o) -> bool:
    """Chuỗi "hàng:cột" nằm trong khung (chặn dữ liệu rác gửi từ trình duyệt)."""
    try:
        return trong_khung(*tam_o(o))
    except (ValueError, TypeError, AttributeError):
        return False


def khoang_cach_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Haversine (mét)."""
    f1, f2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((f2 - f1) / 2) ** 2) + math.cos(f1) * math.cos(f2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(a))


def hang_so() -> dict:
    """Hai bước lưới gửi cho trình duyệt."""
    return {"buoc_vi": BUOC_VI, "buoc_kinh": BUOC_KINH}
