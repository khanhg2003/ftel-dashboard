"""Tác nhân "Quản trị rủi ro" của Đội AI thị trường: chấm mỗi phương án đã qua phản biện và nói việc phải làm TRƯỚC khi đi.

Luật cố định, không dùng AI. Không loại phương án (việc của Phản biện), chỉ báo mức: Cao khi có một rủi ro nặng hoặc từ ba rủi ro vừa; Vừa khi có ít nhất
một rủi ro vừa; còn lại Thấp.
"""
from __future__ import annotations

from datetime import timedelta

MOI_DI_NGAY = 14
IT_HOP_DONG = 30
MUC = {"cao": "Rủi ro cao", "vua": "Rủi ro vừa", "thap": "Rủi ro thấp"}


def _phong_chua_ban(kho: dict, phong: str, ma: str) -> bool:
    import pandas as pd
    df = kho["hop_dong"]
    khu, phuong = ma.split("|", 1)
    d = df[(df.khu == khu) & (df.phuong == phuong) & (df.phong == phong)]
    return not (d.ngay_tao > pd.Timestamp(kho["den"] - timedelta(days=90))).any()


def _dia_ban(kho: dict, p: dict, x: dict) -> list[tuple]:
    """Rủi ro về nơi đi: trùng phòng khác, vừa đi, phòng lạ địa bàn, năng lực, khách đang khó chịu."""
    ra = []
    khac = [d for d in x["da_dang_ky"] if d.split()[0] != p["phong"]]
    if khac:
        ra.append(("cao", f"Trùng địa bàn: {', '.join(khac[:3])} đã đăng ký.", "Chia tuyến với phòng đó trước khi đi."))
    if x["so_ngay_chua_di"] is not None and x["so_ngay_chua_di"] < MOI_DI_NGAY:
        ra.append(("vua", f"Mới có đội đi {x['so_ngay_chua_di']} ngày trước.", "Đi tuyến khác, tránh làm phiền hộ vừa được hỏi."))
    if _phong_chua_ban(kho, p["phong"], p["ma"]):
        ra.append(("vua", "Phòng chưa bán ở phường này 90 ngày qua.", "Đi thử một nhóm nhỏ trước."))
    if x["tt_nang_luc"] in ("het_port", "qua_tai"):
        ra.append(("vua", f"{x['nang_luc']}.", "Chỉ chăm sóc hoặc khảo sát, không hứa lắp ngay."))
    elif not x["port"] and p["loai"] == "ban_moi":
        ra.append(("vua", "Chưa rõ còn port hay không.", "Hỏi Kỹ thuật trước khi hứa ngày lắp."))
    if (x["dvkh"] or {}).get("can_giu"):
        ra.append(("vua", "Khách trong phường đang dễ phàn nàn, rời mạng.", "Thống nhất kênh chuyển khiếu nại cho Dịch vụ khách hàng."))
    return ra


def _do_tin(kho: dict, p: dict, x: dict) -> list[tuple]:
    """Rủi ro vì căn cứ yếu."""
    ra = []
    if p["ma"] in kho["nghi"] or kho.get("so_ban_nghi"):
        ra.append(("cao", "Số liệu dùng để chọn đang bị nghi thiếu hoặc sai.", "Kiểm file đã nạp trước khi giao việc."))
    if p.get("phan_bien"):
        ra.append(("vua", "Phản biện còn ý kiến chưa giải quyết.", "Đọc ý kiến đó trước khi duyệt."))
    if any(b["ma"] == p["ma"] and b["loai"] == "kem" for b in kho.get("bai_hoc", [])):
        ra.append(("vua", "Lần đi trước ở phường này kết quả kém đà chung.", "Đổi cách làm, giờ đi so với lần trước."))
    if (x["hd_6_thang"] or 0) < IT_HOP_DONG:
        ra.append(("nhe", f"Phường ít hợp đồng ({x['hd_6_thang'] or 0} trong 6 tháng), số dễ dao động.", "Đừng đặt mục tiêu bán cao."))
    return ra


def cham(kho: dict, p: dict) -> tuple[str, list[str]]:
    """(cao | vua | thap, ["rủi ro Việc cần làm trước."]) của một phương án."""
    x = kho["phuong"][p["ma"]]
    ds = _dia_ban(kho, p, x) + _do_tin(kho, p, x)
    ds.sort(key=lambda r: ("cao", "vua", "nhe").index(r[0]))
    vua = sum(1 for r in ds if r[0] == "vua")
    muc = "cao" if any(r[0] == "cao" for r in ds) or vua >= 3 else "vua" if vua else "thap"
    return muc, [f"{chu} {viec}" for _, chu, viec in ds]


def chay_buoc(kho: dict, ds: list[dict], ghi, trang_thai) -> list[dict]:
    """Thêm `rui_ro_muc`, `rui_ro_ds` vào từng phương án."""
    trang_thai(7, "dang", "Đang chấm rủi ro")
    ghi(7, f"Chấm {len(ds)} phương án: trùng địa bàn, năng lực, khách đang khó chịu, độ tin của số liệu.")
    ra = []
    for p in ds:
        muc, rui_ro = cham(kho, p)
        ra.append({**p, "rui_ro_muc": muc, "rui_ro_ds": rui_ro})
        if muc != "thap":
            ghi(7, f"{MUC[muc]}: {p['phong']} - {p['phuong']}. {rui_ro[0]}", "canh" if muc == "cao" else "")
    cao = sum(1 for p in ra if p["rui_ro_muc"] == "cao")
    vua = sum(1 for p in ra if p["rui_ro_muc"] == "vua")
    ghi(7, f"Chấm xong: {cao} cao, {vua} vừa, {len(ra) - cao - vua} thấp.", "dat")
    ghi(7, f"Giao {len(ra)} phương án cho Điều phối.", "chuyen")
    trang_thai(7, "xong", f"{cao} cao, {vua} vừa")
    return ra
