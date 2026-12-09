"""Điểm đến cụ thể trong một phường được đề xuất (CEO 09/12/2026: "phường quá to"): các POP của phường, rồi cụm hộp cáp còn nhiều port trong POP đó.

Chỉ GỢI Ý nơi đi trước, không đổi loại chuyến, khoá đề xuất hay cách đo hiệu quả (vẫn ở cấp phường). Số lấy từ hợp đồng của chính phường đó
(không phải số cả POP), rời mạng và năng lực của cả POP, hộp cáp NẰM TRONG ranh phường (`ban_do_nhiet.hop_theo_phuong`). Dữ liệu không có tên đường hay địa chỉ:
nơi đi nhỏ nhất là cụm hộp cáp trong ô ~200 m (`o_luoi`), nên chỉ nói "quanh hộp cáp X" kèm toạ độ, không bịa tên đường. Không đọc tên khách hàng.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

from app.thi_truong import dia_ban as db
from app.thi_truong import nang_luc, o_luoi
from app.thi_truong import nguon_dvkh as dv

SO_DIEM_DEN = 3             # nhiều nhất bấy nhiêu POP cho mỗi đề xuất
SO_CUM = 2                  # nhiều nhất bấy nhiêu cụm hộp cáp cho mỗi POP
MAU_TOI_THIEU = 15          # POP có dưới ngần này hợp đồng trong phường (6 tháng) thì không đủ căn cứ nêu


def chuan_bi(df: pd.DataFrame, den: date, nl_pop: dict | None, roi: dict | None, hop: pd.DataFrame | None) -> dict:
    """Gom một lần cho cả tuần: số hợp đồng theo (khu, phường, POP), năng lực POP, rời mạng POP, hộp cáp có khoá phường. Hàm `chon` chỉ tra lại."""
    x = df[(df.phuong != "") & (df["pop"] != "")]
    theo: dict[tuple, list[dict]] = {}
    if len(x):
        gan, truoc = db._hai_cap_thang(x, "", den)
        k = ["khu", "phuong", "pop"]
        g = pd.DataFrame({"tao": x.groupby(k).size(), "online_lua": x.groupby(k).online.sum(),
                          "gan": x[x.thang_online.isin(gan)].groupby(k).size(), "truoc": x[x.thang_online.isin(truoc)].groupby(k).size()}).fillna(0).astype(int)
        co_hai = len(gan) == 2 and len(truoc) == 2
        for (khu, phuong, pop), r in g.iterrows():
            tang = (r.gan - r.truoc) * 100 / r.truoc if co_hai and r.truoc >= db.DA_TANG_TOI_THIEU else None
            theo.setdefault((khu, phuong), []).append({"pop": pop, "tao": int(r.tao), "ty_le": round(r.online_lua * 100 / r.tao, 1) if r.tao else None,
                                                       "da_tang": None if tang is None else round(tang, 1)})
    return {"theo": theo, "nl": nl_pop, "roi": (roi or {}).get("so") or {}, "hop": hop if hop is not None else pd.DataFrame(), "c": nang_luc.cai()}


def cum_hop(hop: pd.DataFrame, khoa_phuong: str, pop: str, toi_da: int = SO_CUM) -> list[dict]:
    """Các ô ~200 m có nhiều port trống nhất của POP, trong ranh phường: {lat, lon, so_hop, trong, tong, hop (tên hộp trống nhiều nhất)}."""
    if hop is None or hop.empty or (khoa_phuong and "ph" not in hop.columns):
        return []
    h = hop[(hop["pop"] == pop) & (hop.trong > 0)]
    if khoa_phuong:
        h = h[h.ph == khoa_phuong]
    if h.empty:
        return []
    o = [o_luoi.o_cua(a, b) for a, b in zip(h.lat, h.lon)]
    ra = []
    for _, g in h.groupby(pd.Series(o, index=h.index)):
        gan = g.sort_values("trong", ascending=False).iloc[0]
        ra.append({"lat": round(float(g.lat.mean()), 5), "lon": round(float(g.lon.mean()), 5), "so_hop": int(len(g)), "trong": int(g.trong.sum()), "tong": int(g.tong.sum()),
                   "hop": str(gan.ten)})
    ra.sort(key=lambda r: (-r["trong"], -r["so_hop"], r["hop"]))
    return ra[:toi_da]


def _dong(ctx: dict, khu: str, phuong: str, p: dict) -> dict:
    nl = (ctx["nl"] or {}).get("o", {}).get(p["pop"])
    port = (nl or {}).get("port")
    return {"pop": p["pop"], "tao": p["tao"], "ty_le": p["ty_le"], "da_tang": p["da_tang"], "roi_so": ctx["roi"].get(p["pop"]), "tt": nl["tt"] if nl else "chua_du",
            "nang_luc": nl["nhan"] if nl else "Khảo sát trước", "port": port, "cum": cum_hop(ctx["hop"], dv.khoa(phuong), p["pop"])}


def _luu_y(d: dict, loai: str) -> str:
    """Một câu ngắn nói vì sao POP này đứng đây (hoặc vì sao không nên bán vào)."""
    ra = []
    if d["tt"] == "het_port":
        ra.append("hết port")
    elif d["tt"] == "qua_tai":
        ra.append("kỹ thuật đang quá tải")
    elif d["tt"] == "port_it":
        ra.append("port còn ít")
    if loai == "giu_khach" and d["roi_so"]:
        ra.append(f"{d['roi_so']} lượt rời mạng")
    if d["da_tang"] is not None and d["da_tang"] <= -10:
        ra.append(f"online giảm {abs(d['da_tang']):.0f}%")
    return ", ".join(ra)


def chon(ctx: dict, khu: str, phuong: str, loai: str, toi_da: int = SO_DIEM_DEN) -> list[dict]:
    """Các POP nên đi trước trong phường theo loại chuyến. Bán: bỏ POP hết port / quá tải; hạ tầng: chỉ POP hết port; chất lượng: POP quá tải trước;
    giữ khách: POP rời mạng nhiều trước. POP quá ít hợp đồng trong phường thì bỏ (không đủ căn cứ)."""
    ds = [_dong(ctx, khu, phuong, p) for p in ctx["theo"].get((khu, phuong), []) if p["tao"] >= MAU_TOI_THIEU]
    if loai in ("ban_moi", "thuong_hieu"):
        ds = [d for d in ds if d["tt"] not in ("het_port", "qua_tai")]
        ds.sort(key=lambda d: (-d["tao"], d["pop"]))
    elif loai == "ha_tang":
        ds = [d for d in ds if d["tt"] == "het_port"]
        ds.sort(key=lambda d: (-d["tao"], d["pop"]))
    elif loai == "chat_luong":
        ds.sort(key=lambda d: (d["tt"] != "qua_tai", -d["tao"], d["pop"]))
    else:
        ds.sort(key=lambda d: (-(d["roi_so"] or 0), -d["tao"], d["pop"]))
    ra = ds[:toi_da]
    for d in ra:
        d["luu_y"] = _luu_y(d, loai)
    return ra


def cho_ho_so(ctx: dict, khu: str, phuong: str, toi_da: int = 6) -> list[dict]:
    """Các POP của phường cho hồ sơ của Đội AI (nhiều hợp đồng trước), kèm số để AI chọn một POP và để code kiểm lại."""
    ds = sorted((_dong(ctx, khu, phuong, p) for p in ctx["theo"].get((khu, phuong), []) if p["tao"] >= MAU_TOI_THIEU), key=lambda d: (-d["tao"], d["pop"]))[:toi_da]
    return [{"ma_pop": d["pop"], "hd_6_thang": d["tao"], "ty_le_online_pct": d["ty_le"], "doi_online_2_thang_pct": d["da_tang"], "roi_mang_luot": d["roi_so"],
             "port": None if not d["port"] else {"trong": d["port"]["trong"], "tong": d["port"]["tong"], "trong_pct": round(d["port"]["ty"])},
             "nang_luc": d["nang_luc"], "tt_nang_luc": d["tt"], "cum_hop": [{"hop": c["hop"], "so_hop": c["so_hop"], "trong": c["trong"]} for c in d["cum"]]} for d in ds]


def chu_tom_tat(ds: list[dict]) -> str:
    """Ô trong bảng đề xuất: "DNGP133 (440 hợp đồng), DNGP141 (409)"; trống thì ghi chưa có căn cứ."""
    if not ds:
        return "Chưa đủ căn cứ để chỉ POP"
    return ", ".join(f"{d['pop']} ({d['tao']})" for d in ds)
