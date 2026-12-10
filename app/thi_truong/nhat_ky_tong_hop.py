"""Cộng gộp Nhật ký thị trường thành bức tranh đối thủ và khách hàng. Chỉ dùng nhật ký đã HOÀN TẤT, chỉ cộng bằng luật cố định (không gọi AI).

Thị phần là theo SỐ HỘ SALE ĐÃ HỎI, không phải số liệu chính thức; dưới `MAU_IT` hộ thì giao diện ghi "ít mẫu".
"""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

import pandas as pd

from app.phan_tich import ten_xa
from app.thi_truong import dia_ban as db
from app.thi_truong import nguon_dvkh as dv
from app.thi_truong import nhat_ky_mau as mau

MAU_IT = 30                 # dưới chừng này hộ đã hỏi thì thị phần chỉ để tham khảo
NGAY_SAU = (14, 30)         # đo lại số bán của phòng ở phường đó sau buổi đi


def ten_phuong(phuong: str) -> str:
    """Chữ trong file -> tên hiển thị có dấu."""
    return db.ten_dep(ten_xa(phuong))


def loc(ds: list[dict], phuong: str = "", phong: str = "") -> list[dict]:
    """`phuong` so theo khoá bỏ dấu để hai cách viết cùng một phường gộp lại."""
    k = dv.khoa(ten_phuong(phuong)) if phuong else ""
    return [x for x in ds if (not k or dv.khoa(ten_phuong(x["phuong"])) == k) and (not phong or x["phong_code"] == phong)]


def cong(ds: list[dict], ma: str) -> int | None:
    """Tổng một ô kết quả. Ô không bắt buộc: không bản nào ghi thì là None (hiện "–"), không phải 0."""
    co = [x[ma] for x in ds if x[ma] is not None]
    return sum(co) if co or not ds else None


def ty_le(ds: list[dict], tu: str, tren: str, he_so: int = 100) -> float | None:
    """`tu` trên `he_so` `tren`, chỉ tính những bản ghi đủ CẢ HAI số."""
    cap = [x for x in ds if x[tu] is not None and x[tren] is not None]
    mau_so = sum(x[tren] for x in cap)
    return sum(x[tu] for x in cap) * he_so / mau_so if mau_so else None


def tong(ds: list[dict]) -> dict:
    so = {k: cong(ds, k) for k in mau.KET_QUA}
    tp = {k: sum(x[k] or 0 for x in ds) for k in mau.NHA_MANG}
    return {**so, "so_nhat_ky": len(ds), "thi_phan": tp, "da_hoi": sum(tp.values()), "tiep_can": Counter(x["tiep_can"] for x in ds if x["tiep_can"])}


def theo_phuong(ds: list[dict]) -> list[dict]:
    """Mỗi phường một dòng: số nhật ký, hộ đã hỏi, % từng nhà mạng, ký nóng, data; nhiều hộ đã hỏi đứng trước."""
    nhom: dict[str, list] = {}
    for x in ds:
        nhom.setdefault(ten_phuong(x["phuong"]), []).append(x)
    ra = []
    for ten, cac in nhom.items():
        t = tong(cac)
        n = t["da_hoi"]
        ra.append({"phuong": ten, "so_nhat_ky": t["so_nhat_ky"], "da_hoi": n, "ky_nong": t["ky_nong"], "data_khtn": t["data_khtn"], "ho_gap": t["ho_gap"],
                   **{k: (round(v * 100 / n) if n else None) for k, v in t["thi_phan"].items()}, "it_mau": n < MAU_IT, "ngay_cuoi": max(x["ngay"] for x in cac)})
    return sorted(ra, key=lambda r: (-r["da_hoi"], r["phuong"]))


def dem_chon(ds: list[dict], khoa: str) -> list[tuple[str, int]]:
    """[(chữ, số nhật ký có chọn)] của một ô chọn nhiều, nhiều trước."""
    nhan = mau.CHON[khoa][1]
    dem = Counter(m for x in ds for m in x["them"].get(khoa, []) if m in nhan)
    return [(nhan[m], n) for m, n in dem.most_common()]


def bang_gia(ds: list[dict]) -> list[dict]:
    """Các dòng giá đối thủ đã ghi, mới nhất trước; trùng hệt (cùng phường, cùng gói) chỉ giữ lần mới nhất."""
    ra, co = [], set()
    for x in sorted(ds, key=lambda x: x["ngay"], reverse=True):
        for g in x["them"].get("gia", []):
            khoa = (ten_phuong(x["phuong"]), g.get("mang"), g.get("toc_do"), g.get("gia"), g.get("tra_truoc"), g.get("tang"))
            if khoa in co:
                continue
            co.add(khoa)
            ra.append({"ngay": f"{x['ngay']:%d/%m}", "phuong": ten_phuong(x["phuong"]), "phong": x["phong_code"], **{k: g.get(k) for k in ("mang", *mau.O_GIA)},
                       "qua": g.get("qua", "")})
    return ra


def het_han(ds: list[dict], tu: date, so_thang: int = 12) -> list[dict]:
    """[{thang, so, phuong: [(tên, số)]}] số hộ dùng mạng khác sẽ hết hạn theo từng tháng, kể từ tháng của `tu`."""
    dau = tu.year * 12 + tu.month - 1
    ra = []
    for i in range(so_thang):
        thang = f"{(dau + i) // 12}-{(dau + i) % 12 + 1:02d}"
        o: Counter = Counter()
        for x in ds:
            n = x["them"].get("het_han", {}).get(thang)
            if n:
                o[ten_phuong(x["phuong"])] += n
        ra.append({"thang": thang, "so": sum(o.values()), "phuong": o.most_common()})
    return ra


def theo_cach_lam(ds: list[dict]) -> list[dict]:
    """Mỗi cách tiếp cận: số buổi, ký nóng và data trên 100 hộ gặp. Một buổi dùng nhiều cách thì được tính cho từng cách."""
    ra = []
    for ma, nhan in mau.CHON["cach_lam"][1].items():
        cac = [x for x in ds if ma in x["them"].get("cach_lam", [])]
        if cac:
            ky, data = ty_le(cac, "ky_nong", "ho_gap"), ty_le(cac, "data_khtn", "ho_gap")
            ra.append({"cach": nhan, "so": len(cac), "ho_gap": cong(cac, "ho_gap"), "ky_100": None if ky is None else round(ky, 1), "data_100": None if data is None else round(data, 1)})
    return sorted(ra, key=lambda r: (-(r["ky_100"] or 0), -r["so"]))


def ghi_chu(ds: list[dict], toi_da: int = 12) -> list[dict]:
    """Ghi chú, ưu đãi đã chào, chỗ bị giữ, đề nghị quay lại: mới nhất trước."""
    ra = []
    for x in sorted(ds, key=lambda x: x["ngay"], reverse=True):
        t = x["them"]
        dong = [(nhan, t[k]) for k, nhan in (("ghi_chu", "Ghi chú"), ("doc_quyen", "Chỗ bị giữ"), ("da_chao", "Đã chào")) if t.get(k)]
        if t.get("quay_lai") == "co":
            thang = t.get("quay_lai_thang")
            dong.append(("Đề nghị", "Nên quay lại" + (f" vào tháng {int(thang[5:])}/{thang[:4]}" if thang else "")))
        if dong:
            ra.append({"ngay": x["ngay"], "phong": x["phong_code"], "phuong": ten_phuong(x["phuong"]), "khu": x["khu_ten"], "dong": dong})
    return ra[:toi_da]


def sau_buoi(x: dict, df, den: date | None) -> dict[int, int | None]:
    """Số hợp đồng phòng đó tạo ở phường đó trong 14 / 30 ngày kể từ ngày đi (None = chưa đủ ngày)."""
    ra: dict[int, int | None] = {n: None for n in NGAY_SAU}
    if den is None or df is None or not len(df):
        return ra
    cung = df[(df.phong == x["phong_code"]) & (df.phuong.map(dv.khoa) == dv.khoa(ten_phuong(x["phuong"])))]
    for n in NGAY_SAU:
        cuoi = x["ngay"] + timedelta(days=n - 1)
        if cuoi <= den:
            ra[n] = int(cung.ngay_tao.between(pd.Timestamp(x["ngay"]), pd.Timestamp(cuoi)).sum())
    return ra
