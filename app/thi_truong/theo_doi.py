"""Theo dõi trong ngày và đo đi trùng.

Tỷ lệ đi trùng (định nghĩa đã duyệt): trong các lần đi một ô trong khoảng ngày xem, bao nhiêu phần trăm mà PHÒNG KHÁC đã đi chính ô đó trong `ngay_do` (14) ngày trước đó
(cùng ngày thì buổi tạo sau tính là trùng). Cùng chiến dịch chi nhánh không tính. "Ô mới" = ô chưa từng có ai đi trước khoảng ngày xem.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select

from app.db import session_scope
from app.thi_truong import buoi as bm
from app.thi_truong import cai_dat, diem, luat, o_luoi
from app.thi_truong.models import TtDiem, dam_bao_bang

DAU_DU_LIEU = date(2026, 11, 1)             # tính năng bắt đầu từ cuối 11/2026, trước đó chưa có điểm nào


def _truoc(u: dict, v: dict) -> bool:
    return u["ngay"] < v["ngay"] or (u["ngay"] == v["ngay"] and u["buoi_id"] < v["buoi_id"])


def chi_so(tu: date, den: date) -> dict:
    """{so_lan, so_trung, pct, o_moi, phong: {mã: {so_lan, so_trung}}} trong [tu, den]."""
    ch = cai_dat.doc()
    tat_ca = luat.lan_di(DAU_DU_LIEU, den, ch)
    trong = [v for v in tat_ca if tu <= v["ngay"] <= den]
    phong: dict[str, dict] = {}
    so_trung = 0
    for v in trong:
        trung = any(u["phong"] != v["phong"] and _truoc(u, v) and (v["ngay"] - u["ngay"]).days <= ch["ngay_do"]
                    and not (v["chien_dich"] and u["chien_dich"] == v["chien_dich"]) and luat.cung_don_vi(u, v) for u in tat_ca)
        p = phong.setdefault(v["phong"], {"so_lan": 0, "so_trung": 0})
        p["so_lan"] += 1
        p["so_trung"] += trung
        so_trung += trung
    moi: list[dict] = []
    for v in trong:
        if not any(u["ngay"] < tu and luat.cung_don_vi(u, v) for u in tat_ca) and not any(luat.cung_don_vi(m, v) for m in moi):
            moi.append(v)
    return {"so_lan": len(trong), "so_trung": so_trung, "pct": (so_trung / len(trong) * 100) if trong else None, "o_moi": len(moi), "phong": phong}


def o_da_di(tu: date, den: date) -> list[dict]:
    """Mỗi chỗ đã đi trong [tu, den] một dòng: {loai, o, lat, lon, ten, phong: [mã], ngay_cuoi, trung}. Dùng để tô bản đồ (mọi phòng đều được thấy)."""
    ra: list[dict] = []
    for v in sorted(luat.lan_di(tu, den), key=lambda x: (x["ngay"], x["buoi_id"])):
        co = next((x for x in ra if luat.cung_don_vi(x, v)), None)
        if co is None:
            ra.append({"loai": v["loai"], "o": v["o"], "lat": v["lat"], "lon": v["lon"], "ten": v["ten"], "phong": [v["phong"]], "ngay_cuoi": v["ngay"]})
        else:
            if v["phong"] not in co["phong"]:
                co["phong"].append(v["phong"])
            co["ngay_cuoi"] = max(co["ngay_cuoi"], v["ngay"])
    for x in ra:
        x["trung"] = len(x["phong"]) > 1
    return ra


def _diem_ngay(ngay: date) -> list[TtDiem]:
    dam_bao_bang()
    with session_scope() as s:
        return list(s.execute(select(TtDiem).where(TtDiem.ngay == ngay).order_by(TtDiem.luc)).scalars())


def theo_ngay(ngay: date, phong_xem: list[str], now: datetime) -> dict:
    """Chi tiết sale và điểm của NHỮNG PHÒNG ĐƯỢC XEM trong ngày: {sale: [...], diem: [...], buoi: [...]}. Sale chưa ghi điểm nào vẫn có dòng."""
    buoi = [b for b in bm.ds_buoi(ngay, ngay, now) if b["phong"] in set(phong_xem)]
    theo_nguoi: dict[str, dict] = {}
    ten_buoi = {}
    for b in buoi:
        ten_buoi[b["id"]] = b
        for t in b["thanh_vien"]:
            theo_nguoi[t["acc_norm"]] = {"phong": b["phong"], "ho_ten": t["ho_ten"], "acc_norm": t["acc_norm"], "so_diem": 0, "khong_hop_le": 0, "canh_bao": 0,
                                         "quang_duong_km": 0.0, **{k: 0 for k in diem.HANH_DONG}, "gio_dau": None, "gio_cuoi": None}
    ds_diem, toa_do = [], {}
    for d in _diem_ngay(ngay):
        r = theo_nguoi.get(d.acc_norm)
        if r is None or d.buoi_id not in ten_buoi:
            continue
        r["so_diem"] += bool(d.hop_le)
        r["khong_hop_le"] += not d.hop_le
        r["canh_bao"] += bool(d.canh_bao)
        viec = d.hanh_dong.split(",") if d.hanh_dong else []
        if d.hop_le:
            for k in viec:
                r[k] = r.get(k, 0) + 1
        gio = f"{d.luc:%H:%M}"
        r["gio_dau"], r["gio_cuoi"] = r["gio_dau"] or gio, gio
        if d.lat is not None:
            if d.hop_le:
                toa_do.setdefault(d.acc_norm, []).append([round(d.lat, 6), round(d.lon, 6)])
            ds_diem.append({"lat": d.lat, "lon": d.lon, "ten": r["ho_ten"], "phong": r["phong"], "gio": gio, "hop_le": d.hop_le, "canh_bao": d.canh_bao,
                            "viec": ", ".join(diem.HANH_DONG[k] for k in viec if k in diem.HANH_DONG) + (f" ({d.doi_thu})" if d.doi_thu else ""), "ghi_chu": d.ghi_chu or ""})
    tuyen = []
    for acc, pts in toa_do.items():
        if len(pts) < 2:
            continue
        met = sum(o_luoi.khoang_cach_m(a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:]))
        km = round(met / 1000, 2)
        theo_nguoi[acc]["quang_duong_km"] = km
        tuyen.append({"ten": theo_nguoi[acc]["ho_ten"], "phong": theo_nguoi[acc]["phong"], "km": km, "so_diem": len(pts), "toa_do": pts})
    sale = sorted(theo_nguoi.values(), key=lambda r: (r["phong"], -r["so_diem"], r["ho_ten"]))
    return {"sale": sale, "diem": ds_diem, "tuyen": tuyen, "buoi": buoi}
