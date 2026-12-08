"""Ghi điểm sale gửi từ điện thoại. Điện thoại có thể gửi lại nhiều lần (mất mạng) nên mỗi điểm mang một mã, ghi đúng một lần.

Điểm KHÔNG hợp lệ (không tính là đã đi): sai số vị trí trên mức cho phép, hoặc bấm lặp (cùng người, trong 60 giây, cách không quá 20 m).
Di chuyển nhanh bất thường chỉ gắn cảnh báo để trưởng phòng xem, vẫn tính. Không nhận tên / số điện thoại khách: chuỗi số dài trong ghi chú bị che.
"""
from __future__ import annotations

import math
import re
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.db import session_scope
from app.thi_truong import buoi as bm
from app.thi_truong import cai_dat, luat, o_luoi
from app.thi_truong.models import TtDiem, dam_bao_bang
from app.thoi_gian import LECH_GIO_VN

HANH_DONG = {"sticker": "Dán sticker", "gap_khach": "Gặp khách", "tiem_nang": "Khách tiềm năng", "doi_thu": "Thấy đối thủ"}
DOI_THU = ("Viettel", "VNPT", "Khác")
TOI_DA_MOI_NGAY = 300               # mỗi sale mỗi ngày
TOI_DA_MOI_LUOT = 50                # số điểm trong một lần gửi
LAP_GIAY, LAP_M = 60, 20
NHANH_M, NHANH_KMH = 500, 60
_SO_DAI = re.compile(r"(?:\d[\s.\-]?){7,}\d")
_ngay_da_don: date | None = None


def sach_ghi_chu(chu, toi_da: int = 200) -> str | None:
    s = _SO_DAI.sub("[số đã ẩn]", " ".join(str(chu or "").split()))
    return s[:toi_da] or None


def gio_may(ms, now: datetime) -> datetime | None:
    """Giờ bấm trên điện thoại (mili giây kể từ 1970) đổi ra giờ VN. Lệch tương lai quá 5 phút thì lấy giờ máy chủ; cũ hơn 24 giờ thì bỏ."""
    try:
        luc = datetime.fromtimestamp(float(ms) / 1000, tz=timezone.utc).replace(tzinfo=None) + LECH_GIO_VN
    except (TypeError, ValueError, OverflowError, OSError):
        return None
    if luc > now + timedelta(minutes=5):
        return now
    return None if luc < now - timedelta(hours=24) else luc


def _kiem_diem(d: dict, now: datetime) -> tuple[dict | None, str]:
    try:
        lat, lon, sai_so = float(d["lat"]), float(d["lon"]), float(d["sai_so"])
    except (KeyError, TypeError, ValueError):
        return None, "Thiếu vị trí."
    if not all(map(math.isfinite, (lat, lon, sai_so))) or sai_so < 0 or not o_luoi.trong_khung(lat, lon):
        return None, "Vị trí không nằm trong khu vực Đà Nẵng - Quảng Nam."
    luc = gio_may(d.get("luc"), now)
    if luc is None:
        return None, "Điểm đã quá 24 giờ nên không nhận."
    viec = [v for v in dict.fromkeys(d.get("hanh_dong") or []) if v in HANH_DONG]
    if not viec:
        return None, "Chưa chọn việc đã làm."
    doi_thu = d.get("doi_thu") if "doi_thu" in viec and d.get("doi_thu") in DOI_THU else ""
    return {"lat": lat, "lon": lon, "sai_so": sai_so, "luc": luc, "hanh_dong": ",".join(viec), "doi_thu": doi_thu, "ghi_chu": sach_ghi_chu(d.get("ghi_chu"))}, ""


def danh_gia_diem(moi: dict, truoc: list[dict], ch: dict) -> tuple[bool, str]:
    """(hợp lệ, cảnh báo) của điểm mới so với các điểm đã nhận cùng ngày của chính người đó."""
    if moi["sai_so"] > ch["sai_so_toi_da"]:
        return False, f"Vị trí kém chính xác (±{moi['sai_so']:.0f} m)"
    co_vi_tri = [p for p in truoc if p["lat"] is not None]
    for p in co_vi_tri:
        cach = o_luoi.khoang_cach_m(moi["lat"], moi["lon"], p["lat"], p["lon"])
        if abs((moi["luc"] - p["luc"]).total_seconds()) < LAP_GIAY and cach <= LAP_M and p["hop_le"]:
            return False, "Bấm lặp tại chỗ"
    gan_nhat = max((p for p in co_vi_tri if p["luc"] <= moi["luc"] and p["hop_le"]), key=lambda p: p["luc"], default=None)
    if gan_nhat:
        cach = o_luoi.khoang_cach_m(moi["lat"], moi["lon"], gan_nhat["lat"], gan_nhat["lon"])
        giay = max((moi["luc"] - gan_nhat["luc"]).total_seconds(), 1)
        if cach > NHANH_M and cach / giay * 3.6 > NHANH_KMH:
            return True, "Di chuyển nhanh bất thường"
    return True, ""


def _diem_trong_ngay(s, acc_norm: str, ngay: date) -> list[dict]:
    dong = s.execute(select(TtDiem.lat, TtDiem.lon, TtDiem.luc, TtDiem.hop_le).where(TtDiem.acc_norm == acc_norm, TtDiem.ngay == ngay)).all()
    return [{"lat": r.lat, "lon": r.lon, "luc": r.luc, "hop_le": r.hop_le} for r in dong]


def _ghi_mot(acc_norm: str, ma_may: str, sach: dict, buoi: dict, now: datetime, ch: dict) -> dict:
    o = o_luoi.o_cua(sach["lat"], sach["lon"])
    ngay = sach["luc"].date()
    with session_scope() as s:
        cu = s.execute(select(TtDiem).where(TtDiem.ma_may == ma_may)).scalar_one_or_none()
        if cu is not None:
            return {"ok": True, "hop_le": cu.hop_le, "canh_bao": cu.canh_bao, "o": cu.o}
        truoc = _diem_trong_ngay(s, acc_norm, ngay)
        if len(truoc) >= TOI_DA_MOI_NGAY:
            return {"ok": False, "loi": f"Đã đủ {TOI_DA_MOI_NGAY} điểm trong ngày."}
        hop_le, canh_bao = danh_gia_diem(sach, truoc, ch)
        s.add(TtDiem(ma_may=ma_may, buoi_id=buoi["id"], ngay=ngay, acc_norm=acc_norm, o=o, nhan_luc=now, hop_le=hop_le, canh_bao=canh_bao, **sach))
    khus = [k for k in buoi["khu"] if k["trang_thai"] != "tu_choi"]
    trong_khu = (luat.toa_cua_diem(khus, o, sach["lat"], sach["lon"], ch["ban_kinh_chung_cu"]) is not None
                 or any(o in k["o"] for k in khus if k["loai"] != "chung_cu"))
    return {"ok": True, "hop_le": hop_le, "canh_bao": canh_bao, "o": o, "trong_khu": trong_khu}


def ghi_diem(link: dict, ds: list, now: datetime) -> list[dict]:
    """Ghi các điểm của một sale (link đã kiểm). Trả một kết quả cho mỗi điểm: {ma, ok, loi | hop_le, canh_bao, o}."""
    dam_bao_bang()
    ch = cai_dat.doc()
    don_toa_do_cu(now)
    ra, buoi_ngay = [], {}
    hop_le_ds = [d for d in (ds or [])[:TOI_DA_MOI_LUOT] if isinstance(d, dict)]
    for d in sorted(hop_le_ds, key=lambda x: str(x.get("luc"))):
        ma = str(d.get("ma") or "")[:48]
        if len(ma) < 8:
            ra.append({"ma": ma, "ok": False, "loi": "Điểm thiếu mã."})
            continue
        sach, loi = _kiem_diem(d, now)
        if sach is None:
            ra.append({"ma": ma, "ok": False, "loi": loi})
            continue
        ngay = sach["luc"].date()
        if ngay not in buoi_ngay:
            buoi_ngay[ngay] = bm.buoi_cua_sale(link["acc_norm"], ngay, now)
        if buoi_ngay[ngay] is None:
            ra.append({"ma": ma, "ok": False, "loi": f"Ngày {ngay:%d/%m} bạn chưa có tên trong buổi nào. Nhờ trưởng phòng thêm."})
            continue
        try:
            kq = _ghi_mot(link["acc_norm"], f"{link['id']}:{ma}"[:48], sach, buoi_ngay[ngay], now, ch)
        except IntegrityError:                                  # hai lượt gửi cùng một điểm cùng lúc
            kq = {"ok": True}
        ra.append({"ma": ma, **kq})
    return ra


def so_diem_hom_nay(acc_norm: str, ngay: date) -> dict:
    dam_bao_bang()
    with session_scope() as s:
        dong = dict(s.execute(select(TtDiem.hop_le, func.count()).where(TtDiem.acc_norm == acc_norm, TtDiem.ngay == ngay).group_by(TtDiem.hop_le)).all())
    return {"hop_le": int(dong.get(True, 0)), "khong_hop_le": int(dong.get(False, 0))}


def don_toa_do_cu(now: datetime, ep: bool = False) -> int:
    """Xoá toạ độ của điểm cũ hơn 6 tháng (giữ ô, ngày). Mỗi tiến trình chạy tối đa một lần mỗi ngày."""
    global _ngay_da_don
    if not ep and _ngay_da_don == now.date():
        return 0
    _ngay_da_don = now.date()
    dam_bao_bang()
    han = now.date() - timedelta(days=cai_dat.SO_NGAY_GIU_TOA_DO)
    with session_scope() as s:
        return s.execute(update(TtDiem).where(TtDiem.ngay < han, TtDiem.lat.is_not(None)).values(lat=None, lon=None, sai_so=None)).rowcount or 0
