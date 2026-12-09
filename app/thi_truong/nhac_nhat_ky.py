"""Nhắc ghi Nhật ký thị trường (CEO chốt 09/12/2026). Đồng hồ trên máy chủ gọi `scripts/nhac_nhat_ky.py` mỗi 15 phút, ở đây tự quyết gửi hay không.

Đối tượng nhắc là đúng danh sách "Cần ghi" ở tab Nhật ký (`nhat_ky.chua_ghi`: khu đã đăng ký, chưa Hoàn tất, chưa đánh dấu Không đi). Ba mốc, giờ Việt Nam:
- `chieu`: ngày đi, từ 18:00 tới trước 22:00, gửi trưởng phòng;
- `sang`: hôm sau, từ 08:00 tới trước 18:00, gửi trưởng phòng;
- `bgd`: đã qua đủ 2 ngày sau ngày đi (từ ngày đi + 3, tối đa + 7), 08:00 tới trước 18:00, gửi Ban Giám đốc một tin gộp.
Mỗi (khu, mốc, người nhận) chỉ gửi được một lần; gửi lỗi thì lượt sau thử lại, tối đa `TOI_DA_LAN`. Người nhận là danh sách Bản tin Zalo (Quản trị → Bản tin Zalo).
Chỉ gửi khi hai công tắc "mo" và "nhac" cùng bật. Tin không có tên hay số điện thoại khách.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import ban_tin, zalo_bot
from app.db import session_scope
from app.models import AuditLog
from app.thi_truong import cai_dat, quyen
from app.thi_truong import nhat_ky as nk
from app.thi_truong.models import TtNhac, dam_bao_bang
from app.thi_truong.nhat_ky_tong_hop import ten_phuong
from app.thoi_gian import gio_viet_nam, sang_gio_vn, utc_bay_gio

GIO_CHIEU = (18, 22)
GIO_NGAY = (8, 18)
NGAY_BAO_BGD = (3, 7)       # (từ, đến) số ngày sau ngày đi
TOI_DA_LAN = 3
CHO_THU_LAI = timedelta(minutes=10)
TOI_DA_DONG = 12


def _link() -> str:
    goc = (os.environ.get("APP_URL") or "").strip().rstrip("/")
    return f"\nMở app: {goc}/dithitruong" if goc else ""


def _bot(dong: list[str]) -> list[str]:
    return dong if len(dong) <= TOI_DA_DONG else [*dong[:TOI_DA_DONG], f"• và {len(dong) - TOI_DA_DONG} dòng nữa"]


def tin_phong(phong: str, ds: list[dict], moc: str) -> str:
    dau = "NHẮC GHI NHẬT KÝ THỊ TRƯỜNG" if moc == "chieu" else "NHẮC LẠI: NHẬT KÝ THỊ TRƯỜNG"
    khi = "hôm nay" if moc == "chieu" else "hôm qua"
    dong = [f"• {ten_phuong(x['phuong'])} · {x['khu_ten']}{' (đang ghi dở)' if x['nk_id'] else ''}" for x in ds]
    return "\n".join([f"{dau} - {phong}", f"{len(ds)} khu đi {khi} ({ds[0]['ngay']:%d/%m}) chưa ghi xong:", *_bot(dong), "",
                      "Ghi sớm thì nhớ chính xác. Khu không đi thì bấm “Không đi khu này”."]) + _link()


def tin_bgd(ds: list[dict], khong_nguoi_nhan: list[str]) -> str:
    theo: dict[str, list] = {}
    for x in ds:
        theo.setdefault(x["phong"], []).append(x["ngay"])
    dong = [f"• {p}: {len(n)} khu (đi ngày {', '.join(f'{d:%d/%m}' for d in sorted(set(n)))})" for p, n in sorted(theo.items())]
    thieu = sorted(set(theo) & set(khong_nguoi_nhan))
    them = [f"Chưa có người nhận Zalo nên không được nhắc trực tiếp: {', '.join(thieu)}."] if thieu else []
    return "\n".join(["NHẬT KÝ THỊ TRƯỜNG CÒN NỢ (đã qua hơn 2 ngày)", *_bot(dong), *them]) + _link()


def nguoi_nhan_phong() -> dict[str, list[dict]]:
    """{mã phòng: người nhận loại trưởng phòng đang bật}."""
    ra: dict[str, list] = {}
    for r in ban_tin.ds_nguoi_nhan("truong_phong", chi_bat=True):
        for p in r.get("phong") or []:
            ra.setdefault(p, []).append(r)
    return ra


def _viec(now: datetime) -> list[tuple[str, dict, list[dict], str]]:
    """Các tin tới lượt lúc `now`: (mốc, người nhận, khu, phòng hoặc ""). Chưa lọc những cái đã gửi."""
    nay, gio = now.date(), now.hour
    cho = nk.chua_ghi(set(quyen.phong_ap_dung()), now)
    nhan = nguoi_nhan_phong()
    ra = []
    for moc, (tu, den), lui in (("chieu", GIO_CHIEU, 0), ("sang", GIO_NGAY, 1)):
        if not tu <= gio < den:
            continue
        theo: dict[str, list] = {}
        for x in cho:
            if x["ngay"] == nay - timedelta(days=lui):
                theo.setdefault(x["phong"], []).append(x)
        ra += [(moc, r, ds, p) for p, ds in sorted(theo.items()) for r in nhan.get(p, [])]
    if GIO_NGAY[0] <= gio < GIO_NGAY[1]:
        tre = [x for x in cho if NGAY_BAO_BGD[0] <= (nay - x["ngay"]).days <= NGAY_BAO_BGD[1]]
        if tre:
            ra += [("bgd", r, tre, "") for r in ban_tin.ds_nguoi_nhan("bgd", chi_bat=True)]
    return ra


def _gianh(moc: str, nguoi: dict, ds: list[dict]) -> list[dict]:
    """Giữ chỗ trước khi gửi để hai lượt chạy không gửi trùng. Trả các khu lượt này được gửi."""
    ra, luc = [], utc_bay_gio()
    for x in ds:
        try:
            with session_scope() as s:
                r = s.execute(select(TtNhac).where(TtNhac.khu_id == x["khu_id"], TtNhac.moc == moc, TtNhac.nguoi_nhan_id == nguoi["id"])).scalar_one_or_none()
                if r is None:
                    s.add(TtNhac(khu_id=x["khu_id"], moc=moc, nguoi_nhan_id=nguoi["id"], ten_nguoi=nguoi["ten"][:120], luc=luc, ok=False, so_lan=1))
                elif r.ok or r.so_lan >= TOI_DA_LAN or luc - r.luc < CHO_THU_LAI:
                    continue
                else:
                    r.so_lan, r.luc = r.so_lan + 1, luc
            ra.append(x)
        except IntegrityError:
            continue
    return ra


def _ket_qua(moc: str, nguoi: dict, ds: list[dict], loi: str = "") -> None:
    with session_scope() as s:
        for r in s.execute(select(TtNhac).where(TtNhac.moc == moc, TtNhac.nguoi_nhan_id == nguoi["id"], TtNhac.khu_id.in_([x["khu_id"] for x in ds]))).scalars():
            r.ok, r.ly_do = not loi, loi[:200] or None


def chay(now: datetime | None = None, kho: bool = False) -> dict:
    """Một lượt nhắc. `kho` = chỉ dựng tin để xem: không gửi, không ghi, không cần công tắc."""
    now = now or gio_viet_nam()
    ch = cai_dat.doc()
    if not kho and not (ch["mo"] and ch["nhac"]):
        return {"bat": False, "gui": 0, "loi": 0, "tin": []}
    dam_bao_bang()
    thieu = [p for p in quyen.phong_ap_dung() if p not in nguoi_nhan_phong()]
    kq = {"bat": True, "gui": 0, "loi": 0, "tin": []}
    for moc, nguoi, ds, phong in _viec(now):
        if not kho:
            ds = _gianh(moc, nguoi, ds)
        if not ds:
            continue
        tin = tin_bgd(ds, thieu) if moc == "bgd" else tin_phong(phong, ds, moc)
        if kho:
            kq["tin"].append({"moc": moc, "nguoi": nguoi["ten"], "chu": tin})
            continue
        try:
            zalo_bot.gui_tin_du_phong(str(nguoi["chat_id"]), tin)
        except zalo_bot.LoiZalo as e:
            _ket_qua(moc, nguoi, ds, str(e))
            kq["loi"] += 1
            continue
        _ket_qua(moc, nguoi, ds)
        kq["gui"] += 1
    if kq["gui"] or kq["loi"]:
        with session_scope() as s:
            s.add(AuditLog(username="he_thong", action="di_thi_truong_nhac", detail=f"gui {kq['gui']} tin, loi {kq['loi']}"))
    return kq


def dem_menu(user) -> int:
    """Số khu phòng mình chưa ghi, cho số đỏ ở menu. Ban Giám đốc không bị nhắc. Lỗi đọc thì coi như 0 để menu vẫn hiện."""
    try:
        return 0 if quyen.la_bgd(user) else len(nk.can_ghi(user, gio_viet_nam()))
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("Không đếm được nhật ký chưa ghi cho menu")
        return 0


def tinh_trang() -> list[str]:
    """Hai câu cho tab Cài đặt: phòng nào nhận được tin, và lần nhắc gần nhất."""
    dam_bao_bang()
    nhan = nguoi_nhan_phong()
    co = [p for p in quyen.phong_ap_dung() if p in nhan]
    khong = [p for p in quyen.phong_ap_dung() if p not in nhan]
    cau = [f"Phòng đã có người nhận Zalo: {', '.join(co) or 'chưa phòng nào'}. Chưa có: {', '.join(khong) or 'không'}. "
           "Thêm ở Quản trị → Bản tin Zalo, người được thêm cũng nhận bản tin 8h của phòng."]
    with session_scope() as s:
        r = s.execute(select(TtNhac).order_by(TtNhac.luc.desc()).limit(1)).scalar_one_or_none()
        cau.append(f"Lần nhắc gần nhất: {sang_gio_vn(r.luc):%H:%M %d/%m} tới {r.ten_nguoi} ({'đã gửi' if r.ok else 'lỗi: ' + (r.ly_do or 'chưa rõ')})."
                   if r else "Chưa gửi tin nhắc nào.")
    return cau
