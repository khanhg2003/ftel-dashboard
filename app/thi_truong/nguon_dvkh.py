"""Số của khối Dịch vụ khách hàng theo phường / xã Đà Nẵng, ghép vào hồ sơ địa bàn của "Đi thị trường" (giai đoạn 2, 05/12/2026).

Điểm "Cần giữ" 0 đến 100 trả lời câu hỏi: phường nào đang mất khách / bị phàn nàn nhiều hơn mức chung. Bốn chỉ số, đều là TỶ LỆ trên khách của phường:
rời mạng, khiếu nại, SR chủ động nhóm "Nguy cơ rời mạng", hoá đơn chưa thu. Mỗi chỉ số bằng trung bình chung được nửa số điểm của nó, từ gấp đôi trung bình được
đủ; thiếu chỉ số nào thì quy đổi phần còn lại về 100. Phường dưới số khách tối thiểu không chấm. Ngưỡng ở `config/rules.yml` → `dia_ban.dvkh`.
Chỉ Ban Giám đốc được xem (khối Kinh doanh khác không có quyền xem số DVKH). Không đọc tên khách hàng.
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from app.bo_nho import nho
from app.config import rules_config
from app.dvkh import so_lieu as sl
from app.dvkh.doc_file import bo_dau

NHOM_NGUY_CO, NHOM_HA_TANG = "rời mạng", "hạ tầng"                      # chữ nhận ra nhóm chương trình SR chủ động
MAC_DINH = {"kh_toi_thieu": 500, "trong_so": {"roi": 40, "khieu_nai": 30, "nguy_co": 15, "no_cuoc": 15}, "nguong_can_giu": 60, "ngay_sr": 30, "cu_sau_ngay": 35}
# khoá điểm -> (cột giá trị, tên hiển thị, đơn vị)
CHI_SO = {"roi": ("roi_pct", "Rời mạng", "%"), "khieu_nai": ("kn_1000", "Khiếu nại trên 1.000 khách", ""),
          "nguy_co": ("nc_1000", "Nguy cơ rời mạng trên 1.000 khách", ""), "no_cuoc": ("no_pct", "Hoá đơn chưa thu", "%")}


def cai() -> dict:
    return {**MAC_DINH, **((rules_config().get("dia_ban") or {}).get("dvkh") or {})}


def khoa(ten) -> str:
    """"Phường Hoa Khanh" (file Kinh doanh) và "Phường Hòa Khánh" (file DVKH) -> cùng một khoá."""
    return bo_dau(ten)


def _cua_so(df: pd.DataFrame, cot: str, so_ngay: int) -> tuple[pd.DataFrame, tuple[date, date] | None]:
    """Dòng trong `so_ngay` ngày tính tới ngày mới nhất có trong bảng, kèm (ngày đầu thật, ngày cuối)."""
    if df.empty or df[cot].isna().all():
        return df.iloc[0:0], None
    den = df[cot].max()
    d = df[df[cot] > den - timedelta(days=so_ngay)]
    return d, (pd.Timestamp(d[cot].min()).date(), pd.Timestamp(den).date())


def _dem(df: pd.DataFrame, mat_na=None) -> dict:
    """{khoá phường: số SR}, chỉ các dòng thoả `mat_na`."""
    if df.empty:
        return {}
    return (df if mat_na is None else df[mat_na]).quan.map(khoa).value_counts().to_dict()


def _dem_sr(bd: pd.DataFrame, cd: pd.DataFrame) -> dict:
    nhom = cd.nhom_ct.fillna("") if len(cd) else pd.Series(dtype=str)
    return {"sr_bd": _dem(bd), "khieu_nai": _dem(bd, bd.loai_yc == "Khiếu nại, phàn nàn") if len(bd) else {},
            "thanh_ly": _dem(bd, bd.loai_yc == "Thanh lý") if len(bd) else {}, "ton": _dem(bd, bd.tinh_trang.isin(sl.TON_BD)) if len(bd) else {},
            "nguy_co": _dem(cd, nhom.str.contains(NHOM_NGUY_CO)) if len(cd) else {}, "ha_tang": _dem(cd, nhom.str.contains(NHOM_HA_TANG)) if len(cd) else {}}


def _nguon_roi_mang(rm: pd.DataFrame) -> tuple[dict, date | None]:
    if rm.empty:
        return {}, None
    x = rm[(rm.cap == "quan") & rm.ten.map(khoa).str.startswith(("phuong", "xa ", "dac khu"))]
    so = lambda v: None if pd.isna(v) else float(v)                                                           # noqa: E731
    ra = {khoa(r.ten): {"ten": sl.ten_phuong(r.ten), "kh": so(r.kh_active) or 0.0, "roi": so(r.kh_roi_mang), "roi_pct": so(r.ty_le_roi_active),
                        "cho_tl": so(r.cho_thanh_ly)} for r in x.itertuples()}
    return ra, pd.Timestamp(rm.ngay_chot.max()).date()


def _nguon_no(cn: pd.DataFrame) -> tuple[dict, date | None]:
    """{khoá phường: (hoá đơn, còn nợ)} ở ngày chốt mới nhất (cộng hai chi nhánh)."""
    if cn.empty:
        return {}, None
    moi = cn.ngay_chot.max()
    x = cn[(cn.ngay_chot == moi) & (cn.cap == "quan")]
    g = x.assign(k=x.ten.map(khoa)).groupby("k")[["so_hd", "hd_con_no"]].sum(min_count=1)
    return {k: (float(r.so_hd), float(r.hd_con_no)) for k, r in g.iterrows() if r.so_hd and not pd.isna(r.hd_con_no)}, pd.Timestamp(moi).date()


def _cham(x: dict, tb: dict, trong_so: dict) -> tuple[int | None, dict]:
    """(điểm Cần giữ, {chỉ số: (điểm được, điểm tối đa)}); dưới 2 chỉ số có số thì không chấm."""
    phan = {}
    for k, (cot, _, _) in CHI_SO.items():
        v, a, w = x.get(cot), tb.get(cot), float(trong_so.get(k, 0))
        if v is not None and a and w:
            phan[k] = (w * min(1.0, v / (2 * a)), w)
    if len(phan) < 2:
        return None, phan
    return int(sum(p for p, _ in phan.values()) * 100 / sum(w for _, w in phan.values()) + .5), phan


def _trung_binh(du: list[dict]) -> dict:
    """Mức chung của các phường đủ khách (tính trên TỔNG, không lấy trung bình các tỷ lệ)."""
    def ty(tu: str, mau: str, nhan: int):
        co = [x for x in du if x.get(tu) is not None and x.get(mau)]
        tong = sum(x[mau] for x in co)
        return sum(x[tu] for x in co) * nhan / tong if tong else None
    return {"roi_pct": ty("roi", "kh", 100), "kn_1000": ty("khieu_nai", "kh", 1000), "nc_1000": ty("nguy_co", "kh", 1000), "no_pct": ty("hd_con_no", "so_hd", 100)}


def tinh(bd: pd.DataFrame, cd: pd.DataFrame, rm: pd.DataFrame, cn: pd.DataFrame, nay: date, c: dict) -> dict:
    """Hàm thuần: bốn bảng DVKH -> hồ sơ từng phường kèm điểm Cần giữ, mức chung và ngày của từng nguồn."""
    phuong, ngay_rm = _nguon_roi_mang(rm)
    no, ngay_no = _nguon_no(cn)
    bd, ky_bd = _cua_so(bd, "ngay_yc", c["ngay_sr"])
    cd, ky_cd = _cua_so(cd, "ngay_do", c["ngay_sr"])
    dem = _dem_sr(bd, cd)
    for k, x in phuong.items():
        co_bd, co_cd, kh = ky_bd is not None, ky_cd is not None, x["kh"]
        x.update({t: (int(dem[t].get(k, 0)) if (co_cd if t in ("nguy_co", "ha_tang") else co_bd) else None) for t in dem})
        x["so_hd"], x["hd_con_no"] = no.get(k, (None, None))
        x["kn_1000"] = x["khieu_nai"] * 1000 / kh if co_bd and kh else None
        x["nc_1000"] = x["nguy_co"] * 1000 / kh if co_cd and kh else None
        x["no_pct"] = x["hd_con_no"] * 100 / x["so_hd"] if x["so_hd"] else None
        x["du_khach"] = kh >= c["kh_toi_thieu"]
    tb = _trung_binh([x for x in phuong.values() if x["du_khach"]])
    for x in phuong.values():
        x["diem"], x["phan"] = _cham(x, tb, c["trong_so"]) if x["du_khach"] else (None, {})
        x["can_giu"] = x["diem"] is not None and x["diem"] >= c["nguong_can_giu"]
    for i, x in enumerate(sorted((v for v in phuong.values() if v["diem"] is not None), key=lambda v: (-v["diem"], v["ten"]))):
        x["hang"] = i + 1
    moc = {"roi_mang": ngay_rm, "sr_bd": ky_bd, "sr_cd": ky_cd, "cong_no": ngay_no}
    cuoi = [v[1] if isinstance(v, tuple) else v for v in moc.values() if v]
    tuoi = (nay - min(cuoi)).days if cuoi else None
    return {"phuong": phuong, "tb": tb, "moc": moc, "tuoi": tuoi, "cu": tuoi is not None and tuoi > c["cu_sau_ngay"], "nguong": c["nguong_can_giu"]}


@nho("dvkh", sl.TTL)
def bang(nay: date) -> dict | None:
    """Hồ sơ DVKH theo phường; None khi chưa nạp file DVKH (hoặc file chưa có phần rời mạng theo phường)."""
    try:
        if not sl.co_du_lieu():
            return None
        kq = tinh(sl.sr_bi_dong(), sl.sr_chu_dong(), sl.roi_mang_moi_nhat(), sl.cong_no_chot(), nay, cai())
    except Exception:                                                  # noqa: BLE001 - máy chưa có bảng dv_*: coi như chưa có nguồn
        return None
    return kq if kq["phuong"] else None


def cua_phuong(kq: dict | None, ten: str) -> dict | None:
    return (kq or {}).get("phuong", {}).get(khoa(ten))


def chu_moc(kq: dict) -> str:
    """Câu ghi ngày của từng nguồn DVKH, kèm cảnh báo số cũ."""
    m = kq["moc"]
    ky = lambda v: f"{v[0]:%d/%m} đến {v[1]:%d/%m/%Y}" if v else "chưa có"                                    # noqa: E731
    ngay = lambda v: f"{v:%d/%m/%Y}" if v else "chưa có"                                                      # noqa: E731
    cu = f" Số đã cũ {kq['tuoi']} ngày: chỉ để tham khảo, nạp file DVKH mới ở khối DVKH." if kq["cu"] else ""
    return (f"Số Dịch vụ khách hàng: rời mạng chốt {ngay(m['roi_mang'])}, yêu cầu của khách {ky(m['sr_bd'])}, chăm sóc chủ động {ky(m['sr_cd'])}, "
            f"công nợ chốt {ngay(m['cong_no'])}. Chỉ có Đà Nẵng.{cu}")
