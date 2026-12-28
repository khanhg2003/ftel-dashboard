"""Cất và đọc số gộp của các file nạp cho trang Tổng quan 4 khối (một khoá trong bảng `cai_dat`, không lưu file)."""
from __future__ import annotations

import json

from sqlalchemy import select

from app.db import session_scope
from app.models import AuditLog, CaiDat
from app.thoi_gian import gio_viet_nam


class LoiFile(ValueError):
    """File không đúng mẫu: câu báo hiện thẳng cho người dùng."""


def luu(khoa: str, du_lieu: dict, ten_file: str, nguoi: str, viec: str) -> None:
    goi = {**du_lieu, "nap_luc": gio_viet_nam().strftime("%d/%m/%Y %H:%M"), "nap_boi": nguoi}
    with session_scope() as s:
        r = s.get(CaiDat, khoa)
        if r is None:
            r = CaiDat(khoa=khoa)
            s.add(r)
        r.gia_tri, r.updated_by = json.dumps(goi, ensure_ascii=False), nguoi
        s.add(AuditLog(username=nguoi, action=viec, detail=ten_file[:150]))


def doc(khoa: str) -> dict | None:
    with session_scope() as s:
        v = s.execute(select(CaiDat.gia_tri).where(CaiDat.khoa == khoa)).scalar_one_or_none()
    return json.loads(v) if v else None
