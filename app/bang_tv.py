"""Bảng thi đua chiếu TV (CEO chốt 28/12/2026): xếp hạng 8 phòng kinh doanh, top 10 trên 12 tháng và top 10 từ 12 tháng trở xuống.

Quy tắc đã chốt:
- 8 phòng = IBB1..IBB7 và IBB8 (Phòng Online). IBB8 nằm trong IBB2 ở mọi trang khác, riêng bảng này TÁCH ra và trừ khỏi IBB2
  cả số online lẫn mục tiêu để không đếm hai lần (`rules.yml` -> `bang_tv`).
- Phòng xếp theo % đạt mục tiêu (online / mục tiêu tháng). Cá nhân xếp theo số online. Trưởng phòng, người đã nghỉ và acc tạm
  không vào top (số của họ vẫn nằm trong số phòng).
- Không viết lại công thức: số phòng lấy từ Báo cáo Tổng, số từng người từ Báo cáo phòng.
"""
from __future__ import annotations

import hashlib
import hmac
import re

import pandas as pd
from sqlalchemy import select

from app import bao_cao_ngay as bc
from app import bao_cao_phong as bp
from app import overview
from app import phan_tich as pt
from app import phong_online as po
from app.bo_nho import nho
from app.config import SECRET_KEY, rules_config
from app.db import session_scope
from app.metrics import month_range, ngay_moi_nhat
from app.models import AuditLog, CaiDat

KHOA_PHIEN = "tv.lien_ket"          # số phiên của link ở bảng cai_dat: tăng lên là link cũ hết hiệu lực
PHONG_MAC_DINH = ("IBB1", "IBB2", "IBB3", "IBB4", "IBB5", "IBB6", "IBB7")


def _cfg() -> dict:
    return rules_config().get("bang_tv") or {}


def phong_thi() -> list[str]:
    return list(_cfg().get("phong") or PHONG_MAC_DINH)


def top() -> int:
    return int(_cfg().get("top") or 10)


def giay_dien_lai() -> int:
    return int(_cfg().get("giay_dien_lai") or 45)


# ------------------------------------------------------------------ link chỉ để xem
def _phien() -> int:
    with session_scope() as s:
        r = s.execute(select(CaiDat.gia_tri).where(CaiDat.khoa == KHOA_PHIEN)).scalar_one_or_none()
    return int(r) if r and r.isdigit() else 1


def ma_link() -> str:
    khoa = hmac.new(SECRET_KEY.encode(), b"bang-tv-link", hashlib.sha256).digest()
    return hmac.new(khoa, str(_phien()).encode(), hashlib.sha256).hexdigest()[:24]


def dung_ma(ma: str | None) -> bool:
    return hmac.compare_digest((ma or "").encode(), ma_link().encode())


def cap_link_moi(nguoi: str) -> str:
    """Đổi link: TV đang mở link cũ sẽ ngừng nhận số."""
    moi = _phien() + 1
    with session_scope() as s:
        r = s.get(CaiDat, KHOA_PHIEN)
        if r is None:
            r = CaiDat(khoa=KHOA_PHIEN)
            s.add(r)
        r.gia_tri, r.updated_by = str(moi), nguoi
        s.add(AuditLog(username=nguoi, action="bang_tv_link_moi", detail=f"phiên {moi}"))
    return ma_link()


# ------------------------------------------------------------------ số liệu
def _hang(gia_tri: dict) -> dict:
    """{khoá: hạng}, bằng điểm thì cùng hạng (1, 2, 2, 4). Điểm so bằng tuple, lớn hơn đứng trên."""
    return {k: 1 + sum(1 for x in gia_tri.values() if x > v) for k, v in gia_tri.items()}


def _hd_thang(thang: str, den: str) -> pd.DataFrame:
    """Hợp đồng online của các phòng thi từ đầu tháng, kèm `acc`, `ngay` (số ngày trong tháng) và `phong` (đã tách IBB8)."""
    hd = pt.hop_dong_online(f"{thang}-01", den, phong_thi())
    hd["acc"] = hd.acc_norm.fillna(hd.acc_nhan_vien.str.lower())
    hd["ngay"] = hd.ngay_online.dt.day
    hd["phong"] = hd.phong_code
    hd.loc[(hd.phong_code == po.phong_goc()) & hd.acc.isin(po.acc_nhom()), "phong"] = po.MA
    return hd


def _bang_phong(thang: str, ngay: int, hd) -> list[dict]:
    codes = phong_thi()
    tq, _ = overview.bang_tong_quan(thang, ngay)
    tq = tq[(tq.loai_dong == "data") & tq.phong_code.isin(codes)].set_index("phong_code")
    ten = {c: tq.phong.get(c, c) for c in codes} | {po.MA: po.TEN}
    mt = {c: float(tq.mt_internet.get(c, 0) or 0) for c in codes}
    mt[po.MA] = float(bc.muc_tieu_thang(thang, [po.MA]))
    if thang >= po.chi_tieu_rieng_tu() and mt.get(po.phong_goc()):
        mt[po.phong_goc()] -= bc.muc_tieu_thang_dat(thang, po.MA) or 0   # Báo cáo Tổng cộng IBB8 vào IBB2, bảng này tách ra
    online = hd.groupby("phong").size().to_dict()
    theo_ngay = hd.groupby(["phong", "ngay"]).size().to_dict()
    moi, cu = {}, {}
    for c in ten:
        o = int(online.get(c, 0))
        o_cu = o - int(theo_ngay.get((c, ngay), 0))
        moi[c] = (o / mt[c] if mt[c] else -1.0, o)
        cu[c] = (o_cu / mt[c] if mt[c] else -1.0, o_cu)
    hang, hang_cu = _hang(moi), _hang(cu) if ngay > 1 else {}
    ra = [{"ten": ten[c], "mt": int(mt[c]), "online": moi[c][1], "ht": round(moi[c][0] * 100) if mt[c] else None,
           "hang": hang[c], "hang_truoc": hang_cu.get(c)} for c in sorted(ten, key=lambda c: (-moi[c][0], -moi[c][1], ten[c]))]
    return ra


def _nhan_su(thang: str, ngay: int) -> dict[str, dict]:
    """{acc: tên, thâm niên, phòng, số online} của người được xếp hạng ở 8 phòng (bỏ trưởng phòng, đã nghỉ, acc tạm)."""
    nguoi: dict[str, dict] = {}
    ibb8 = set(po.acc_nhom())
    ten_phong = {c: c for c in phong_thi()}
    for code in phong_thi():
        df = bp.bang_nhan_su(thang, ngay, code)
        for r in df[df.loai_dong == "data"].itertuples():
            if r.khong_xet or not r.online:
                continue
            phong = po.TEN if code == po.phong_goc() and r.acc_norm in ibb8 else ten_phong[code]
            cu = nguoi.get(r.acc_norm)
            if cu is None:
                nguoi[r.acc_norm] = {"ten": str(r.acc or r.acc_norm).split(".")[-1].upper(), "phong": phong, "online": int(r.online),
                                     "tham_nien": r.tham_nien_bucket, "_lon": int(r.online)}
                continue
            cu["online"] += int(r.online)          # người có hợp đồng ở hai phòng: cộng lại, ghi phòng có nhiều số hơn
            if r.online > cu["_lon"]:
                cu["phong"], cu["_lon"] = phong, int(r.online)
    return nguoi


def tren_12_thang(bucket) -> bool:
    """Nhóm thâm niên trên 12 tháng là "13+" ở file NSLĐ. Chưa có trong NSLĐ thì tính là người mới."""
    m = re.match(r"\s*(\d+)", str(bucket or ""))
    return bool(m) and int(m.group(1)) > 12


def _bang_nguoi(nhom: dict[str, dict], ngay: int, theo_ngay: dict) -> list[dict]:
    """Top theo số online; tên hiện là mã account bỏ tiền tố (đúng mẫu CEO đưa)."""
    def khoa(a):
        return (nhom[a]["online"], theo_ngay.get((a, ngay), 0))

    hang = _hang({a: (v["online"],) for a, v in nhom.items()})
    truoc = {a: (v["online"] - theo_ngay.get((a, ngay), 0),) for a, v in nhom.items()}
    hang_cu = _hang({a: v for a, v in truoc.items() if v[0] > 0}) if ngay > 1 else {}
    xep = sorted(nhom, key=lambda a: (-khoa(a)[0], -khoa(a)[1], nhom[a]["ten"]))[:top()]
    return [{"ten": nhom[a]["ten"], "online": nhom[a]["online"], "hang": hang[a], "hang_truoc": hang_cu.get(a),
             "moi_vao": ngay > 1 and a not in hang_cu} for a in xep]


@nho("so_lieu", 120)
def _du_lieu_ngay(ngay_iso: str, dang: bool) -> dict:
    thang, ngay = ngay_iso[:7], int(ngay_iso[8:10])
    hd = _hd_thang(thang, ngay_iso)
    nguoi = _nhan_su(thang, ngay)
    theo_ngay = hd.groupby(["acc", "ngay"]).size().to_dict()
    lau = {a: v for a, v in nguoi.items() if tren_12_thang(v["tham_nien"])}
    moi = {a: v for a, v in nguoi.items() if a not in lau}
    return {"thang": int(thang[5:7]), "nam": int(thang[:4]), "ngay": ngay, "so_ngay": month_range(thang)[2],
            "dang_cap_nhat": dang, "giay": giay_dien_lai(),
            "dia_danh": _cfg().get("dia_danh") or "ĐÀ NẴNG",
            "thong_diep": [_cfg().get("thong_diep") or "", _cfg().get("thong_diep_phu") or ""],
            "phong": _bang_phong(thang, ngay, hd),
            "tren_12": _bang_nguoi(lau, ngay, theo_ngay), "duoi_12": _bang_nguoi(moi, ngay, theo_ngay)}


def du_lieu() -> dict | None:
    """Toàn bộ số cho màn hình TV, tính tới ngày mới nhất đã nạp. None khi chưa có dữ liệu."""
    ngay_iso = ngay_moi_nhat()
    if not ngay_iso:
        return None
    dang, luc = overview.trang_thai_ngay(ngay_iso)
    kq = _du_lieu_ngay(ngay_iso, dang)
    kq["nap_luc"] = f"{luc:%H:%M %d/%m}" if luc else ""
    return kq
