"""Tỷ lệ phủ theo phường (CEO 11/12/2026): khách đang dùng FPT chia dân số phường, để thấy nơi còn nhiều người chưa dùng.

Vì sao cần: kiểm lại trên số cũ thì số bán chỉ đoán được nơi sẽ tiếp tục bán nhiều, không chỉ ra nơi còn chỗ trống. Khách đang dùng lấy từ file Dịch vụ khách hàng
(phần rời mạng theo phường, mới có Đà Nẵng, chỉ Ban Giám đốc được xem); dân số ở `config/dan_so_phuong.yml`. Phường thiếu một trong hai thì không ghi tỷ lệ.
Một khách thường là một hộ nên con số này thấp hơn nhiều so với tỷ lệ hộ đã dùng. Tỷ lệ này CHƯA được kiểm trên số cũ (file chỉ có một mốc).
"""
from __future__ import annotations

from functools import lru_cache

from app.config import load_yaml
from app.thi_truong import nguon_dvkh as dv


@lru_cache(maxsize=1)
def dan_so() -> dict[str, int]:
    return {dv.khoa(ten): int(so) for ten, so in load_yaml("dan_so_phuong.yml")["phuong"].items()}


def tinh(dvkh: dict | None) -> dict | None:
    """{"phuong": {khoá phường: %}, "chung": % tính trên tổng, "ngay": ngày chốt số khách}; None khi chưa phường nào đủ hai số."""
    dan = dan_so()
    co = {k: (x["kh"], dan[k]) for k, x in (dvkh or {}).get("phuong", {}).items() if x.get("kh") and dan.get(k)}
    if not co:
        return None
    return {"phuong": {k: round(kh * 100 / so, 1) for k, (kh, so) in co.items()},
            "chung": round(sum(kh for kh, _ in co.values()) * 100 / sum(so for _, so in co.values()), 1), "ngay": dvkh["moc"]["roi_mang"]}


def cua(phu: dict | None, ten: str) -> float | None:
    return (phu or {}).get("phuong", {}).get(dv.khoa(ten))
