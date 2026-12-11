"""Đội đi là CẢ MỘT PHÒNG, không phải một người (CEO 10/12/2026).

Số của một POP (chờ lắp, sắp hết trả trước...) là của mọi phòng cộng lại, nên không giao nguyên cho phòng đi: ở đây tách phần RIÊNG của phòng, đếm số người đang bán
và chia nhóm theo khu (cụm hộp cáp còn port, chưa có hộp thì theo phường).
"""
from __future__ import annotations

import math

import pandas as pd

from app.canh_bao import acc_truong_phong
from app.thi_truong import dia_ban as db
from app.thi_truong import ho_so_pop as hs

NGUOI_MOT_NHOM = 3
NGAY_SALE = 30           # người của phòng có hợp đồng trong ngần này ngày là đang bán


def _khu_di(h: dict) -> list[str]:
    if h["port"] and h["port"]["cum"]:
        return [f"quanh hộp {c['hop']}" for c in h["port"]["cum"]]
    return [p for p in (h["phuong"], *h["phuong_khac"]) if p]


def chia_nhom(so_nhom: int, khu: list[str]) -> list[dict]:
    """[{"khu", "nhom": [số nhóm]}]: nhóm nhiều hơn khu thì một khu có vài nhóm, ít hơn thì chỉ đi các khu đầu."""
    if not khu:
        return []
    ra = [{"khu": k, "nhom": [i + 1 for i in range(so_nhom) if i % len(khu) == j]} for j, k in enumerate(khu)]
    return [x for x in ra if x["nhom"]]


def nguoi_dang_ban(tat: pd.DataFrame, phong: str, den) -> set[str]:
    """Acc của phòng có hợp đồng trong `NGAY_SALE` ngày tới `den`, không tính trưởng phòng."""
    d = pd.Timestamp(den)
    moi = hs.ban_that(tat[(tat.phong_code == phong) & (tat.tao > d - pd.Timedelta(days=NGAY_SALE)) & (tat.tao <= d)])
    sale = set(moi.acc_norm.dropna()) - {""}
    return sale - acc_truong_phong(sale)


def doi_di(h: dict, phong: str) -> dict | None:
    """Phòng đi POP này (`phong` rỗng: gợi ý phòng bán nhiều nhất ở đây) và phần việc của riêng phòng. None khi không phòng nào bán ở POP."""
    tat = hs.hop_dong(h["den"].isoformat())
    ten, x = db.ten_phong(), tat[tat["pop"] == h["pop"]]
    goi_y = not phong
    if goi_y:
        gan = hs.ban_that(hs.khung(x[x.phong_code.isin(set(ten))], h["den"])[0])
        if gan.empty:
            return None
        phong = str(gan.phong_code.value_counts().index[0])
    cua = x[x.phong_code == phong]
    sale = nguoi_dang_ban(tat, phong, h["den"])
    so_nhom = math.ceil(len(sale) / NGUOI_MOT_NHOM)
    return {"phong": phong, "ten": ten.get(phong, phong), "goi_y": goi_y, "ban_90_cua_phong": len(hs.ban_that(hs.khung(cua, h["den"])[0])),
            "so_nguoi": len(sale), "so_nhom": so_nhom, "phan_cong": chia_nhom(so_nhom, _khu_di(h)),
            "cho_lap_cua_phong": hs.trien_khai(cua, tat, h["den"])["cho"], "sap_het_cua_phong": hs.sap_het_han(cua, h["den"])["so"]}
