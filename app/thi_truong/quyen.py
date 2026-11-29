"""Ai được dùng "Đi thị trường" và phòng nào áp dụng.

- BGĐ (role admin, KHÔNG gồm tài khoản kỹ thuật `ADMIN_USERNAME`, CEO yêu cầu ẩn 29/11/2026): xem mọi phòng, duyệt ô đỏ, tạo chiến dịch, chỉnh cài đặt.
- Trưởng phòng (role phong) có phòng bán hàng DNG trong phạm vi: chỉ khi BGĐ bật "mở"; đăng ký và quản lý link cho phòng mình.
- Sale không đăng nhập: dùng link cá nhân (`link.py`). Vai trò khác không vào.
"""
from __future__ import annotations

from app.org import phong_all
from app.thi_truong import cai_dat

CHI_NHANH = "DNG"                   # áp dụng trước cho chi nhánh DNG (CEO chốt 29/11/2026)
LOAI_BAN_HANG = ("IBB", "DIABAN")


def phong_ap_dung() -> list[str]:
    """Mã các phòng bán hàng thuộc chi nhánh DNG."""
    ds = [p for p in phong_all() if p["chi_nhanh"] == CHI_NHANH and p["loai"] in LOAI_BAN_HANG and p.get("active", True)]
    return [p["code"] for p in sorted(ds, key=lambda p: p["code"])]


def la_bgd(user) -> bool:
    return getattr(user, "role", None) == "admin" and not getattr(user, "la_superadmin", False)


def phong_cua(user) -> list[str]:
    """Phòng tài khoản này được ĐĂNG KÝ và xem chi tiết sale."""
    ap_dung = phong_ap_dung()
    if la_bgd(user):
        return ap_dung
    if getattr(user, "role", None) == "phong":
        pham_vi = set(getattr(user, "scope", []) or [])
        return [p for p in ap_dung if p in pham_vi]
    return []


def duoc_vao(user) -> bool:
    if la_bgd(user):
        return True
    return bool(phong_cua(user)) and cai_dat.doc()["mo"]
