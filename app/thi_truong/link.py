"""Link cá nhân của sale: `<id>.<phiên>.<chữ ký>`, chữ ký HMAC bằng khoá dẫn xuất từ APP_SECRET_KEY nên không phải lưu mã, vẫn xem / gửi lại được.
Link gắn với điện thoại ĐẦU TIÊN dùng nó; trưởng phòng "gỡ máy" khi sale đổi máy, "cấp link mới" khi lộ link (tăng `phien`, link cũ hết hiệu lực)."""
from __future__ import annotations

import hashlib
import hmac
from datetime import date, datetime

from sqlalchemy import select

from app.config import SECRET_KEY
from app.db import session_scope
from app.models import AuditLog
from app.thi_truong import danh_muc, quyen
from app.thi_truong.models import TtLink, dam_bao_bang

DAI_MAY_TOI_THIEU = 16


class LoiLink(ValueError):
    """Lỗi hiện thẳng cho người dùng."""


def _chu_ky(link_id: int, phien: int) -> str:
    khoa = hmac.new(SECRET_KEY.encode(), b"di-thi-truong-link", hashlib.sha256).digest()
    return hmac.new(khoa, f"{link_id}.{phien}".encode(), hashlib.sha256).hexdigest()[:32]


def ma_link(link_id: int, phien: int) -> str:
    return f"{link_id}.{phien}.{_chu_ky(link_id, phien)}"


def bam_may(may: str) -> str:
    return hashlib.sha256(str(may).encode()).hexdigest()


def doc_link(ma: str) -> dict | None:
    """Thông tin link nếu mã đúng chữ ký, đúng phiên và sale còn đang làm ở phòng đó; ngược lại None."""
    dam_bao_bang()
    try:
        phan = str(ma or "").split(".")
        link_id, phien, ky = int(phan[0]), int(phan[1]), phan[2]
        if len(phan) != 3 or not hmac.compare_digest(ky.encode(), _chu_ky(link_id, phien).encode()):
            return None
    except (ValueError, IndexError):
        return None
    with session_scope() as s:
        r = s.get(TtLink, link_id)
        if r is None or r.phien != phien:
            return None
        return {"id": r.id, "acc_norm": r.acc_norm, "ho_ten": r.ho_ten, "phong": r.phong_code, "may_bam": r.may_bam}


def gan_may(link_id: int, may: str, now: datetime) -> bool:
    """Gắn điện thoại đầu tiên dùng link; trả False nếu link đã gắn với máy khác."""
    if len(str(may or "")) < DAI_MAY_TOI_THIEU:
        return False
    with session_scope() as s:
        r = s.get(TtLink, link_id)
        if r is None:
            return False
        if r.may_bam is None:
            r.may_bam, r.may_luc = bam_may(may), now
            return True
        return hmac.compare_digest(r.may_bam, bam_may(may))


def _kiem_phong(user, phong: str) -> None:
    if phong not in quyen.phong_cua(user):
        raise LoiLink("Tài khoản này không quản lý được link của phòng đó.")


def ds_link(user, phong: str, ngay: date, now: datetime) -> list[dict]:
    """Mỗi sale của phòng một dòng {acc_norm, ho_ten, ma, may_luc}; sale chưa có link thì được tạo luôn (link chưa gắn máy nào)."""
    dam_bao_bang()
    _kiem_phong(user, phong)
    sale = danh_muc.ds_sale(phong, ngay)
    ra = []
    with session_scope() as s:
        co = {r.acc_norm: r for r in s.execute(select(TtLink).where(TtLink.acc_norm.in_([x["acc_norm"] for x in sale]))).scalars()}
        for x in sale:
            r = co.get(x["acc_norm"])
            if r is None:
                r = TtLink(acc_norm=x["acc_norm"], ho_ten=x["ho_ten"], phong_code=phong, phien=1, tao_boi=user.username, tao_luc=now)
                s.add(r)
                s.flush()
            elif r.phong_code != phong or r.ho_ten != x["ho_ten"]:
                if r.phong_code != phong:           # chuyển phòng: link cũ không còn hiệu lực
                    r.phien, r.may_bam, r.may_luc = r.phien + 1, None, None
                r.phong_code, r.ho_ten = phong, x["ho_ten"]
            ra.append({**x, "ma": ma_link(r.id, r.phien), "may_luc": r.may_luc})
    return ra


def doi_may(user, acc_norm: str, cap_moi: bool) -> None:
    """`cap_moi=False`: gỡ máy (link giữ nguyên, máy kế tiếp dùng sẽ được gắn). `True`: cấp link mới, link cũ hỏng."""
    dam_bao_bang()
    with session_scope() as s:
        r = s.execute(select(TtLink).where(TtLink.acc_norm == acc_norm)).scalar_one_or_none()
        if r is None:
            raise LoiLink("Sale này chưa có link.")
        _kiem_phong(user, r.phong_code)
        r.may_bam, r.may_luc = None, None
        if cap_moi:
            r.phien += 1
        s.add(AuditLog(username=user.username, action="di_thi_truong_link", detail=f"{'cap moi' if cap_moi else 'go may'} {r.phong_code} {acc_norm}"[:200]))
