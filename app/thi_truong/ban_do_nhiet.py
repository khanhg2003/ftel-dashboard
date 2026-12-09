"""Bản đồ nhiệt theo phường / xã ở tab Tổng quan "Đi thị trường" (CEO duyệt 08/12/2026; thay cách tô ô vuông quanh hộp cáp, trông lệch với thực tế).

Số lấy theo phường GHI TRÊN HỢP ĐỒNG (`dia_ban.bang(df, "phuong", ...)`, không tính lại), không cần toạ độ. Đường ranh: `assets/ranh_phuong.json`, lấy từ OpenStreetMap
(`scripts/ranh_phuong.py`), do cộng đồng vẽ nên chỉ để nhìn tổng quan. Ghép tên phường bỏ dấu (`nguon_dvkh.khoa`).
% port trống: cộng các hộp cáp (`ha_tang`) NẰM TRONG ranh; chỉ ghi khi ít nhất `phu_hop_cap` % hợp đồng của phường thuộc POP đã có hộp cáp, thiếu file hạ tầng thì để
"chưa đủ số" chứ không tô một con số thiếu. `port_phuong` cũng là số của cột Port trống ở bảng Phường / xã.
Số đếm và điểm tô thang xanh dương (năm nhóm gần đều nhau, không phải đánh giá tốt xấu); đà tăng chênh không quá 7% là đi ngang (cùng quy ước xu hướng của DVKH);
port đậm nhạt theo % còn trống, còn ít / hết theo ngưỡng của `nang_luc.xet_port`; phường dưới `dia_ban.MAU_TOI_THIEU` hợp đồng không tô tỷ lệ online.
"""
from __future__ import annotations

import json
from bisect import bisect_right
from functools import lru_cache

import numpy as np
import pandas as pd

from app.bo_nho import nho
from app.config import BASE_DIR
from app.thi_truong import dia_ban as db
from app.thi_truong import ha_tang, nang_luc
from app.thi_truong import nguon_dvkh as dv

FILE_RANH = BASE_DIR / "assets" / "ranh_phuong.json"
CHI_SO = (("online", "Online"), ("tao", "Hợp đồng tạo"), ("ty_le", "Tỷ lệ online"), ("da_tang", "Đà tăng"), ("diem", "Tiềm năng"), ("port", "% port trống"))
# Một quy tắc màu cho cả bản đồ (CEO 09/12/2026, như bản đồ nhiệt chứng khoán): thấp -> cao là tím, xanh, vàng, cam, đỏ. Vòng số hộp cáp để màu trung tính, không dùng thang này.
NHIET = ("#7C5CFC", "#16A34A", "#FACC15", "#F97316", "#DC2626")
PORT_CON = ("#16A34A", "#7C5CFC")                # chỉ số port: chỗ còn nhiều chỉ có hai mức (xanh, tím), vàng và đỏ dành cho còn ít / hết
TOT, GIUA, XAU, KHONG = "#04843F", "#E0A100", "#C8372D", "#9AA7B6"
DI_NGANG = 7
MUC_DA_TANG = ((TOT, f"Tăng trên {DI_NGANG}%"), (GIUA, "Đi ngang"), (XAU, f"Giảm trên {DI_NGANG}%"))
MUC_PORT = {"it": (GIUA, "Còn ít port"), "het": (XAU, "Hết port")}


@lru_cache(maxsize=1)
def doc_ranh() -> dict[str, dict]:
    """{khoá phường: {ten, vong}}; `vong` = các vòng khép kín [[vĩ độ, kinh độ], ...]."""
    with open(FILE_RANH, encoding="utf-8") as f:
        return {dv.khoa(p["ten"]): p for p in json.load(f)["phuong"]}


def phuong_cua(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Khoá phường chứa từng điểm ("" nếu nằm ngoài mọi ranh). Đếm số lần tia ngang cắt cạnh: lẻ là ở trong."""
    ra = np.full(len(lat), "", dtype=object)
    for khoa, p in doc_ranh().items():
        trong = np.zeros(len(lat), dtype=bool)
        for vong in p["vong"]:
            v = np.asarray(vong)
            gan = np.flatnonzero((lat >= v[:, 0].min()) & (lat <= v[:, 0].max()) & (lon >= v[:, 1].min()) & (lon <= v[:, 1].max()))
            if not len(gan):
                continue
            y, x = lat[gan, None], lon[gan, None]
            y1, x1, y2, x2 = v[:-1, 0], v[:-1, 1], v[1:, 0], v[1:, 1]
            cat = (y1 > y) != (y2 > y)
            with np.errstate(divide="ignore", invalid="ignore"):
                trong[gan] ^= (cat & (x < x1 + (y - y1) * (x2 - x1) / (y2 - y1))).sum(axis=1) % 2 == 1
        ra[trong] = khoa
    return ra


@nho(nang_luc.NHOM, 300)
def hop_theo_phuong() -> pd.DataFrame:
    """Hộp cáp đã nạp kèm khoá phường chứa nó (cột `ph`)."""
    df = ha_tang.doc_hop()
    if df.empty:
        return df.assign(ph=pd.Series(dtype=object))
    return df.assign(ph=phuong_cua(df.lat.to_numpy(float), df.lon.to_numpy(float)))


def port_phuong(df: pd.DataFrame, pop: str = "") -> dict[str, dict]:
    """{khoá phường: {tong, trong, phu, du}}: MỘT nguồn số port theo phường cho bản đồ, thẻ số và bảng Phường / xã. `df` = `dia_ban.doc` đủ 6 tháng.
    Phường có hộp cáp trong ranh: cộng các hộp đó; `phu` = % hợp đồng của phường thuộc POP đã có hộp cáp, dưới ngưỡng thì chưa đủ số.
    Bảng port nạp tay không có toạ độ: chỉ POP chưa có hộp cáp, ở phường không có hộp nào, gộp theo phường chiếm phần lớn hợp đồng của POP (thêm `tay`).
    Lọc một POP thì chỉ cộng số của POP đó và coi là đủ."""
    hop, moi = hop_theo_phuong(), nang_luc.doc_port_moi()
    co_hop = set(hop["pop"])
    tay = moi[~moi["pop"].isin(co_hop) & ((moi["pop"] == pop) if pop else True)]
    co_trong_ranh = set(hop["ph"])
    ra = {k: {"tong": t, "trong": r, "phu": 100.0, "du": True, "tay": True} for k, (t, r) in nang_luc.port_theo(tay, df, "phuong").items() if k not in co_trong_ranh}
    x = df[df.phuong != ""]
    phu = (x["pop"].isin(co_hop).groupby(x.phuong.map(dv.khoa)).mean() * 100).to_dict()
    if pop:
        hop = hop[hop["pop"] == pop]
    nguong = nang_luc.cai()["phu_hop_cap"]
    for k, r in hop[hop.ph != ""].groupby("ph")[["tong", "trong"]].sum().iterrows():
        ra[k] = {"tong": int(r.tong), "trong": int(r.trong), "phu": float(phu.get(k, 0)), "du": bool(pop) or phu.get(k, 0) >= nguong}
    return ra


def _mau_so(gia_tri: dict[str, float | None], bang: tuple = NHIET) -> tuple[dict[str, str], list[tuple]]:
    """Các nhóm gần đều nhau, thấp -> cao theo `bang`. Trả ({khoá: màu}, [(màu, thấp nhất, cao nhất)] của các nhóm có phường)."""
    n = len(bang)
    co = sorted(v for v in gia_tri.values() if v is not None)
    moc = [co[len(co) * k // n] for k in range(1, n)] if co else []
    nhom = {p: None if v is None else bisect_right(moc, v) for p, v in gia_tri.items()}
    giai = []
    for i, mau in enumerate(bang):
        trong = [gia_tri[p] for p, n in nhom.items() if n == i]
        if trong:
            giai.append((mau, min(trong), max(trong)))
    return {p: KHONG if n is None else bang[n] for p, n in nhom.items()}, giai


def _mau(chi_so: str, ds: list[str], dong: dict, port: dict) -> tuple[dict[str, str], list[tuple]]:
    """(màu từng phường, chú giải). Mục chú giải là (màu, nhãn) cho mức đánh giá, (màu, thấp, cao) cho thang đậm nhạt."""
    if chi_so == "da_tang":
        v = {p: dong[p]["da_tang"] for p in ds}
        return {p: KHONG if x is None else TOT if x > DI_NGANG else XAU if x < -DI_NGANG else GIUA for p, x in v.items()}, list(MUC_DA_TANG)
    if chi_so == "port":                                    # đậm nhạt theo % còn trống; chỗ còn ít / hết theo ngưỡng thì tô vàng / đỏ
        c = nang_luc.cai()
        xet = {p: nang_luc.xet_port(port[p]["tong"], port[p]["trong"], c) for p in ds if p in port and port[p]["du"]}
        du = {p: round(x["ty"], 1) for p, x in xet.items() if x and x["muc"] == "con"}
        mau, giai = _mau_so({p: du.get(p) for p in ds}, PORT_CON)
        mau.update({p: MUC_PORT[x["muc"]][0] for p, x in xet.items() if x and x["muc"] in MUC_PORT})
        return mau, [*giai, *MUC_PORT.values()]
    it_mau = chi_so == "ty_le"
    return _mau_so({p: None if it_mau and dong[p]["tao"] < db.MAU_TOI_THIEU else dong[p][chi_so] for p in ds})


def tinh(rows: list[dict], port: dict, chi_so: str) -> dict:
    """Số liệu để vẽ. `rows` = `dia_ban.bang(df, "phuong", ...)`, `port` = `port_phuong`.
    Trả {phuong: {tên trên bản đồ: {mau, dong, port}}, giai, so_ve, ngoai, phu}; `ngoai` = hợp đồng ghi tên không có trên bản đồ, `phu` = % hợp đồng tạo vẽ được."""
    if chi_so not in dict(CHI_SO):
        chi_so = CHI_SO[0][0]
    ranh = doc_ranh()
    dong: dict = {}
    for r in rows:                                          # cùng một phường có hợp đồng ở cả hai khu: giữ dòng nhiều hợp đồng hơn
        k = dv.khoa(r["ten"])
        if k not in dong or r["tao"] > dong[k]["tao"]:
            dong[k] = r
    ve = sorted(k for k in dong if k in ranh)
    mau, giai = _mau(chi_so, ve, dong, port)
    tong = sum(r["tao"] for r in rows)
    ngoai = sum(r["tao"] for r in rows if dv.khoa(r["ten"]) not in ranh)
    return {"phuong": {ranh[k]["ten"]: {"mau": mau[k], "dong": dong[k], "port": port.get(k)} for k in ve}, "giai": giai, "so_ve": len(ve), "ngoai": ngoai,
            "phu": (tong - ngoai) * 100 / tong if tong else None}
