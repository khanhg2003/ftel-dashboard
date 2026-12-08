"""Tạm dừng / tiếp tục / dừng hẳn một lượt chạy của Đội AI thị trường (CEO yêu cầu 08/12/2026).

Lệnh nằm trong database; luồng chạy đọc ở các "điểm dừng" (trước mỗi lần gọi AI và mỗi lần giao việc). Lời gọi AI đang dở không cắt được (tiền của nó đã
tính), nên đội dừng ngay SAU bước đang làm. Tạm dừng quá `TAM_TOI_DA_PHUT` thì tự dừng hẳn để không giữ luồng mãi.
"""
from __future__ import annotations

import time

from app.db import session_scope
from app.models import AuditLog
from app.thi_truong import quyen
from app.thi_truong.models import TtDoiAi, TtDoiAiLenh, dam_bao_bang
from app.thoi_gian import gio_viet_nam

TAM_TOI_DA_PHUT = 30
LENH = {"tam_dung": "tạm dừng", "tiep": "tiếp tục", "dung": "dừng hẳn"}
DANG_SONG = ("chay", "tam_dung")


class DaDung(Exception):
    """Ban Giám đốc (hoặc hạn tạm dừng) kết thúc lượt chạy. Không phải lỗi, không được rơi vào nhánh "AI lỗi thì lập theo luật"."""


def doc(lan_id: int) -> dict:
    """{"lenh", "tam_giay" (tổng giây đã dừng, tính cả lần đang dừng)}."""
    dam_bao_bang()
    with session_scope() as s:
        r = s.get(TtDoiAiLenh, lan_id)
        if r is None:
            return {"lenh": "", "tam_giay": 0}
        dang = int((gio_viet_nam() - r.tam_tu).total_seconds()) if r.tam_tu else 0
        return {"lenh": r.lenh, "tam_giay": r.tam_giay + max(0, dang)}


def _dong(s, lan_id: int) -> TtDoiAiLenh:
    r = s.get(TtDoiAiLenh, lan_id)
    if r is None:
        r = TtDoiAiLenh(lan_id=lan_id, lenh="", nguoi="", tam_giay=0)
        s.add(r)
    return r


def ra_lenh(user, lan_id, lenh: str) -> str:
    """Ghi lệnh cho lượt đang chạy. Trả câu báo cho người bấm; lỗi là `ValueError` với câu tiếng Việt."""
    if not quyen.la_bgd(user):
        raise ValueError("Chỉ Ban Giám đốc điều khiển được đội AI.")
    if lenh not in LENH:
        raise ValueError("Lệnh không hợp lệ.")
    dam_bao_bang()
    with session_scope() as s:
        lan = s.get(TtDoiAi, int(lan_id or 0))
        if lan is None or lan.trang_thai not in DANG_SONG:
            raise ValueError("Lượt này đã kết thúc, không còn gì để điều khiển.")
        r = _dong(s, lan.id)
        if r.lenh == "dung":
            raise ValueError("Đội đang dừng hẳn, chờ một lát.")
        r.lenh, r.nguoi = "" if lenh == "tiep" else lenh, user.username
        s.add(AuditLog(username=user.username, action="di_thi_truong_ai_lenh", detail=f"{LENH[lenh]} lượt {lan.id}"))
    return {"tam_dung": "Đội sẽ tạm dừng sau bước đang làm.", "tiep": "Đội làm tiếp.", "dung": "Đội sẽ dừng hẳn sau bước đang làm."}[lenh]


def _doi_trang_thai(lan_id: int, trang_thai: str, dang_dung: bool) -> None:
    luc = gio_viet_nam()
    with session_scope() as s:
        lan, r = s.get(TtDoiAi, lan_id), _dong(s, lan_id)
        lan.trang_thai, lan.cap_nhat = trang_thai, luc
        if dang_dung and r.tam_tu is None:
            r.tam_tu = luc
        elif not dang_dung and r.tam_tu is not None:
            r.tam_giay, r.tam_tu = r.tam_giay + int((luc - r.tam_tu).total_seconds()), None


def diem_dung(lan_id: int, tac_nhan: int, ghi) -> None:
    """Gọi giữa hai bước. Có lệnh dừng hẳn thì ném `DaDung`; có lệnh tạm dừng thì đứng chờ tại đây tới khi được tiếp tục."""
    lenh = doc(lan_id)["lenh"]
    if lenh == "dung":
        raise DaDung("Ban Giám đốc dừng hẳn lượt chạy.")
    if lenh != "tam_dung":
        return
    _doi_trang_thai(lan_id, "tam_dung", True)
    ghi(lan_id, tac_nhan, "Đã tạm dừng. Bấm “Tiếp tục” để đội làm nốt.", "canh")
    for giay in range(TAM_TOI_DA_PHUT * 60):
        time.sleep(1)
        lenh = doc(lan_id)["lenh"]
        if lenh == "dung":
            _doi_trang_thai(lan_id, "chay", False)
            raise DaDung("Ban Giám đốc dừng hẳn lượt chạy.")
        if lenh == "":
            _doi_trang_thai(lan_id, "chay", False)
            ghi(lan_id, tac_nhan, "Tiếp tục làm việc.")
            return
        if giay % 20 == 19:                      # báo còn sống để không bị coi là lượt bị ngắt
            _doi_trang_thai(lan_id, "tam_dung", True)
    _doi_trang_thai(lan_id, "chay", False)
    raise DaDung(f"Tạm dừng quá {TAM_TOI_DA_PHUT} phút nên đội tự dừng hẳn.")
