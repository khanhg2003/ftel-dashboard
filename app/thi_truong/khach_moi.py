"""Khai thác file bán hàng hằng ngày cho việc KIẾM KHÁCH MỚI ở một POP (CEO 11/12/2026): phường nào trong POP đang bán, đà gần đây,
khách mới trả tiền kiểu nào, lấy combo nào, tự đăng ký online bao nhiêu.

File không có địa chỉ nhà: cột "Quận/ Huyện" chỉ ghi tên phường và "Thông số tập điểm" chỉ ghi mã POP, nên chi tiết nhất là tới phường.
Đầu vào luôn là hợp đồng của `ho_so_pop.hop_dong` (cột tao, phuong, play, cam...); hợp đồng huỷ trước khi lắp không tính là bán.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

from app.thi_truong import dia_ban as db

NGAY_DA = 30                 # đà gần đây: so ngần này ngày với ngần này ngày liền trước
THANG_XEM = 6                # số tháng gần nhất (kể cả tháng đang chạy)
PHUONG_TOI_THIEU = 10        # phường bán ít hơn ngần này trong 90 ngày thì không tách riêng
PHUONG_TOI_DA = 4
DKOL = "ĐKOL"                # nguồn bán: khách tự đăng ký online
TRA_TIEN = (("Trả từng tháng", 0), ("Trả trước 3 tháng", 3), ("Trả trước 6 tháng", 6), ("Trả trước từ 12 tháng", 12))   # (nhãn, từ mấy tháng)
COMBO = {(False, False): "Chỉ Internet", (True, False): "Internet + truyền hình", (False, True): "Internet + camera", (True, True): "Internet + truyền hình + camera"}


def _pct(tu: int, mau: int) -> int | None:
    return None if not mau else round(tu * 100 / mau)


def _trong(x: pd.DataFrame, den: date, tu: int, toi: int = 0) -> pd.DataFrame:
    """Hợp đồng bán được trong khoảng (den - tu ngày, den - toi ngày]."""
    d = pd.Timestamp(den)
    return x[~x.huy_lap & (x.tao > d - pd.Timedelta(days=tu)) & (x.tao <= d - pd.Timedelta(days=toi))]


def da_ban(x: pd.DataFrame, den: date) -> tuple[int, int]:
    """(bán 30 ngày gần nhất, bán 30 ngày liền trước)."""
    return len(_trong(x, den, NGAY_DA)), len(_trong(x, den, 2 * NGAY_DA, NGAY_DA))


def theo_thang(x: pd.DataFrame, den: date) -> list[tuple[str, int]]:
    """[(“T7”, số bán)] của `THANG_XEM` tháng gần nhất; tháng đang chạy ghi rõ tính tới ngày nào."""
    ban = x[~x.huy_lap & (x.tao <= pd.Timestamp(den))]
    so = ban.groupby(ban.tao.dt.to_period("M")).size()
    cuoi = pd.Timestamp(den).to_period("M")
    dau = so.index.min() if len(so) else cuoi                                          # tháng trước khi có số đầu tiên: bỏ, đừng ghi 0
    ra = [(f"T{m.month}", int(so.get(m, 0))) for m in (cuoi - i for i in range(THANG_XEM - 1, -1, -1)) if m >= dau]
    if den < (cuoi.end_time.date()):
        ra[-1] = (f"{ra[-1][0]} đến {den:%d/%m}", ra[-1][1])
    return ra


def tra_tien(gan: pd.DataFrame) -> list[tuple[str, int]]:
    """[(cách trả, %)] của khách mới; không ghi số tháng hoặc dưới 3 tháng coi là trả từng tháng."""
    thang = gan.so_thang_tra_truoc.fillna(0)
    nhan = pd.Series(TRA_TIEN[0][0], index=gan.index)
    for ten, tu in TRA_TIEN[1:]:
        nhan[thang >= tu] = ten
    dem = nhan.value_counts()
    return [(ten, _pct(int(dem[ten]), len(gan))) for ten, _ in TRA_TIEN if ten in dem]


def combo(gan: pd.DataFrame) -> list[tuple[str, int]]:
    """[(combo, %)] khách mới chọn, nhiều trước."""
    dem = pd.Series([COMBO[(bool(p), bool(c))] for p, c in zip(gan.play, gan.cam)], dtype=object).value_counts()
    return [(str(k), _pct(int(v), len(gan))) for k, v in dem.items()]


def theo_phuong(x: pd.DataFrame, den: date) -> list[dict]:
    """Các phường trong POP đủ số để đi riêng, phường đang bán nhiều trong 30 ngày gần nhất xếp trước."""
    ra = []
    for phuong, g in x[x.phuong != ""].groupby("phuong"):
        gan = _trong(g, den, 90)
        if len(gan) < PHUONG_TOI_THIEU:
            continue
        nay, truoc = da_ban(g, den)
        goi = gan.goi_dich_vu.fillna("").replace("", pd.NA).dropna().value_counts()
        ra.append({"phuong": db.ten_dep(str(phuong)), "ban_90": len(gan), "ban_30": nay, "ban_30_truoc": truoc,
                   "play_pct": _pct(int(gan.play.sum()), len(gan)), "cam_pct": _pct(int(gan.cam.sum()), len(gan)),
                   "goi": str(goi.index[0]) if len(goi) else "", "thang_pct": dict(tra_tien(gan)).get(TRA_TIEN[0][0], 0)})
    return sorted(ra, key=lambda r: (-r["ban_30"], -r["ban_90"]))[:PHUONG_TOI_DA]


def cua(x: pd.DataFrame, den: date) -> dict:
    """Các số khách mới của một POP (`x` là mọi hợp đồng của POP đó)."""
    gan = _trong(x, den, 90)
    nay, truoc = da_ban(x, den)
    return {"ban_30": nay, "ban_30_truoc": truoc, "theo_thang": theo_thang(x, den), "tra_tien": tra_tien(gan), "combo": combo(gan),
            "cac_phuong": theo_phuong(x, den), "dkol_pct": _pct(int(gan.nguon_ban.fillna("").str.upper().eq(DKOL).sum()), len(gan))}
