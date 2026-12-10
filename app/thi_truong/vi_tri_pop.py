"""POP nằm ở đâu, để vẽ bản đồ (CEO 10/12/2026: bấm vào POP phải thấy vị trí cụ thể).

File Internet không có toạ độ. POP đã nạp hộp cáp thì vị trí là giữa các hộp của nó (chính xác); chưa nạp thì chỉ ước theo giữa ranh phường có nhiều hợp đồng nhất
(đánh dấu `chac = False` để bản đồ nói rõ). Ranh phường lấy từ `assets/ranh_phuong.json`.
"""
from __future__ import annotations

from datetime import date

import numpy as np

from app.thi_truong import ban_do_nhiet, ha_tang, nang_luc
from app.thi_truong import dia_ban as db
from app.thi_truong import ho_so_pop as hs
from app.thi_truong import nguon_dvkh as dv

HOP_TOI_DA = 1500            # một POP hiếm khi quá ngần này hộp; chặn để trang không nặng


def _giua_phuong(vong: list) -> tuple[float, float]:
    v = np.asarray(max(vong, key=len), dtype=float)
    return float(v[:, 0].mean()), float(v[:, 1].mean())


def _phuong_cua_pop(pop: str, den: date) -> list[tuple[str, int]]:
    """[(khoá phường, số hợp đồng)] của POP, nhiều trước."""
    df = hs.hop_dong(den.isoformat())
    x = df[(df["pop"] == pop) & (df.phuong != "")]
    return [(dv.khoa(db.ten_dep(str(p))), int(n)) for p, n in x.phuong.value_counts().items()]


def vi_tri(pop: str, den: date, hop=None) -> dict | None:
    """{"pop", "lat", "lon", "chac", "phuong": {tên ranh: tỷ lệ 0-1}, "hop": [[lat, lon, trống, tổng, mức, tên]]}; None khi không đặt được lên bản đồ."""
    hop = ha_tang.doc_hop() if hop is None else hop
    h = hop[hop["pop"] == pop] if len(hop) else hop
    ranh = ban_do_nhiet.doc_ranh()
    ds = [(k, n) for k, n in _phuong_cua_pop(pop, den) if k in ranh]
    tong = sum(n for _, n in ds)
    phuong = {ranh[k]["ten"]: round(n / tong, 2) for k, n in ds if n / tong >= 0.05}
    if len(h):
        c = nang_luc.cai()
        cac = [[round(r.lat, 6), round(r.lon, 6), int(r.trong), int(r.tong), nang_luc.xet_port(r.tong, r.trong, c)["muc"], r.ten] for r in h.head(HOP_TOI_DA).itertuples()]
        return {"pop": pop, "lat": float(h.lat.median()), "lon": float(h.lon.median()), "chac": True, "phuong": phuong, "hop": cac}
    if not ds:
        return None
    lat, lon = _giua_phuong(ranh[ds[0][0]]["vong"])
    return {"pop": pop, "lat": lat, "lon": lon, "chac": False, "phuong": phuong, "hop": []}
