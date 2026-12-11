"""Tổng hợp toàn cảnh các POP của chi nhánh Đà Nẵng (DNG_01, DNG_02) cho màn hình bản đồ chính.

Lọc hợp đồng Internet có `cn_quan_ly` là DNG (theo yêu cầu chỉ lấy DNG), ghép với:
- Hạ tầng từ map.fpt.net (.har): tọa độ chính xác, port trống, top hộp cáp còn nhiều port nhất.
- Rời mạng theo POP (Excel/CSV DVKH): xu hướng tháng gần nhất, lý do rời mạng chính.
- Năng lực kỹ thuật & lịch sử đi thực địa: tránh bán ở nơi kỹ thuật quá tải / vừa có đội đi.
"""
from __future__ import annotations

from datetime import date, datetime

import pandas as pd

from app.bo_nho import nho
from app.thi_truong import ban_do_nhiet, ha_tang, nang_luc, roi_pop, vi_tri_pop
from app.thi_truong import dia_ban as db
from app.thi_truong import ho_so_pop as hs
from app.thi_truong import nguon_dvkh as dv

MUC_THU_TU = {"uu_tien": 0, "giu_khach": 1, "can_nhac": 2, "tam_tranh": 3}
NHAN_MUC = {
    "uu_tien": "Nên đi ngay",
    "giu_khach": "Đi giữ khách",
    "can_nhac": "Cân nhắc",
    "tam_tranh": "Tạm tránh",
}
CHUC_NANG_THEO_LY_DO = (
    ("chuyển viettel", "giu", "Giành lại khách từ Viettel"),
    ("người thuê nhà", "tro", "Đón khách thuê trọ mới"),
    ("chất lượng", "kt", "Kiểm tuyến trước khi bán"),
    ("cước cao", "gia", "Chào gói tối ưu chi phí"),
)


def _so(n) -> str:
    return f"{int(n or 0):,}".replace(",", ".")


def _nhom_roi(ly_do_list: list[tuple[str, int, float]]) -> tuple[str, str]:
    """(nhóm ngắn, tên lý do số 1 dễ hiểu) từ bảng lý do rời mạng."""
    if not ly_do_list:
        return "", ""
    top_ten, top_so, top_pct = ly_do_list[0]
    thap = top_ten.lower()
    nhom = next((ma for tu, ma, _ in CHUC_NANG_THEO_LY_DO if tu in thap), "khac")
    ten_ngan = top_ten.split(" - ", 1)[-1].strip()
    return nhom, f"{ten_ngan} ({_so(top_so)} ca, {round(top_pct)}%)"


def _danh_gia_pop(r: dict) -> tuple[str, int, str, str]:
    """Trả về (muc, diem, nhiem_vu, ly_do) bằng tiếng Việt dễ hiểu, có số liệu cụ thể."""
    ly_do, diem = [], 0
    if r["qua_tai"]:
        return "tam_tranh", -50, "Tạm tránh · Kỹ thuật quá tải", "Kỹ thuật đang báo quá tải tại POP này, tránh đẩy bán gây kẹt tồn."
    if r["het_port"]:
        return "tam_tranh", -40, "Tạm tránh · Gần hết port", f"Chỉ còn {_so(r['port_trong'])} / {_so(r['port_tong'])} port trống, cần đề xuất mở rộng hạ tầng."
    if r["so_ngay_di"] is not None and r["so_ngay_di"] <= 7:
        who = ", ".join(r["phong_di"]) or "một đội"
        return "tam_tranh", -30, "Tạm tránh · Vừa có đội đi", f"{who} vừa đi khu {r['phuong']} cách đây {r['so_ngay_di']} ngày."

    # Ưu tiên bán mới & giữ địa bàn
    if r["port_tong"] and r["port_pct"] >= 20 and r["port_trong"] >= 100:
        diem += 3
        ly_do.append(f"còn trống {_so(r['port_trong'])} port ({r['port_pct']:.0f}%)")
    if r["ngoai_so"] >= 3 and (r["ngoai_pct"] or 0) >= 10:
        diem += 3
        ly_do.append(f"tỉnh/CN khác đang bán vào {_so(r['ngoai_so'])} ca ({r['ngoai_pct']:.0f}%)")
    if r["ban_30"] > r["ban_30_truoc"] and r["ban_30"] >= 5:
        diem += 2
        ly_do.append(f"nhu cầu đang lên ({_so(r['ban_30'])} ca / 30 ngày)")
    elif r["ban_90"] >= 20:
        diem += 1
        ly_do.append(f"{_so(r['ban_90'])} ca bán trong 90 ngày")
    if r["so_ngay_di"] is None or r["so_ngay_di"] >= 21:
        diem += 2
        ly_do.append("chưa có đội đi gần đây" if r["so_ngay_di"] is None else f"{r['so_ngay_di']} ngày chưa đội nào xuống")

    # Tín hiệu rời mạng từ DVKH
    roi_tang = r["roi_thang_gan"] >= 15 and r["roi_thang_gan"] >= r["roi_thang_truoc"] + 5
    if r["nhom_roi"] == "tro":
        diem += 2
        ly_do.append(f"khu trọ biến động ({r['roi_ly_do']})")
    elif r["nhom_roi"] == "giu" or roi_tang:
        diem += 1
        ly_do.append(f"rời mạng tháng gần nhất {_so(r['roi_thang_gan'])} ca" + (f" · {r['roi_ly_do']}" if r["roi_ly_do"] else ""))

    if r["ton_qua_7"] >= 8:
        diem -= 1
        ly_do.append(f"lưu ý {_so(r['ton_qua_7'])} ca tồn chưa online >7 ngày")

    if r["nhom_roi"] in ("giu", "kt") or roi_tang:
        muc = "giu_khach"
        nv = "Phản công Viettel & giữ khách" if r["nhom_roi"] == "giu" else "Giữ khách & kiểm chất lượng"
    elif diem >= 5:
        muc = "uu_tien"
        if r["ngoai_so"] >= 3 and (r["ngoai_pct"] or 0) >= 10:
            nv = "Giành lại sân nhà từ tỉnh khác"
        elif r["nhom_roi"] == "tro":
            nv = "Đón khách thuê trọ mới"
        else:
            nv = "Cắm cờ phủ mới"
    else:
        muc = "can_nhac"
        nv = "Khảo sát & bán mở rộng"

    cau = ", ".join(ly_do[:3]).capitalize() + "." if ly_do else "Có dữ liệu theo dõi tại DNG."
    return muc, diem, nv, cau


def _roi_theo_pop() -> dict[str, dict]:
    """Tóm tắt rời mạng năm mới nhất theo từng POP từ `tt_roi_pop`."""
    df = roi_pop.doc()
    if df.empty:
        return {}
    nam = int(df.nam.max())
    sub = df[df.nam == nam]
    thang_df = sub[(sub.kieu == "thang") & (sub.thang > 0)]
    ly_do_df = sub[sub.kieu == "ly_do"]
    out: dict[str, dict] = {}
    if not thang_df.empty:
        max_m = int(thang_df.thang.max())
        prev_m = max(max_m - 1, 0)
        for pop, g in thang_df.groupby("pop"):
            if not pop:
                continue
            tong = int(g.so.sum())
            gan = int(g[g.thang == max_m].so.sum())
            truoc = int(g[g.thang == prev_m].so.sum()) if prev_m else 0
            out[str(pop)] = {"tong": tong, "gan": gan, "truoc": truoc, "ly_do": []}
    if not ly_do_df.empty:
        for pop, g in ly_do_df.groupby("pop"):
            if not pop or str(pop) not in out:
                continue
            tong = max(out[str(pop)]["tong"], 1)
            ds = [(str(r.nhan), int(r.so), int(r.so) * 100.0 / tong)
                  for r in g.sort_values("so", ascending=False).head(3).itertuples()]
            out[str(pop)]["ly_do"] = ds
    return out


@nho("so_lieu", 180)
def tat_ca_pop_dng(den_iso: str, chi_nhanh: str = "") -> list[dict]:
    """Danh sách tất cả POP ở Đà Nẵng (`cn_quan_ly` là DNG_01 / DNG_02), xếp hạng sẵn cho Bản đồ toàn cảnh & Xếp hạng."""
    den = date.fromisoformat(den_iso)
    df_all = hs.hop_dong(den_iso)
    df = df_all[df_all["cn_quan_ly"].fillna("").str.startswith("DNG")].copy()
    if chi_nhanh in ("DNG_01", "DNG_02"):
        df = df[df["cn_quan_ly"] == chi_nhanh]

    hop_df = ha_tang.doc_hop()
    ht_map = ha_tang.tom_tat_theo_pop(hop_df)
    nl_bang = nang_luc.bang(den, den, "pop")
    port_tay = nang_luc.doc_port_moi()
    port_tay_map = {str(r.pop): {"tong": int(r.tong), "trong": int(r.trong)} for r in port_tay.itertuples()} if len(port_tay) else {}
    roi_map = _roi_theo_pop()
    ranh = ban_do_nhiet.doc_ranh()
    now_iso = datetime.combine(den, datetime.min.time()).isoformat()
    lan_di_map = {dv.khoa(db.ten_dep(p["phuong"])): {"so_ngay": p["so_ngay"], "phong": p["phong_cuoi"]}
                  for p in hs._diem_phuong(now_iso)}

    pops = set(df.loc[df["pop"] != "", "pop"].unique())
    if not chi_nhanh:
        pops |= {p for p in ht_map if p.startswith("DNG")}
        pops |= {p for p in roi_map if p.startswith("DNG")}
    elif chi_nhanh == "DNG_02":
        pops |= {p for p, v in ht_map.items() if v["nhanh"] == "492"}
    elif chi_nhanh == "DNG_01":
        pops |= {p for p, v in ht_map.items() if v["nhanh"] == "12"}

    d_ts = pd.Timestamp(den)
    gan_df, truoc_df = hs.khung(df, den)
    gan_that, truoc_that = hs.ban_that(gan_df), hs.ban_that(truoc_df)
    b30_df = hs.ban_that(df[(df.tao > d_ts - pd.Timedelta(days=30)) & (df.tao <= d_ts)])
    b30_tr_df = hs.ban_that(df[(df.tao > d_ts - pd.Timedelta(days=60)) & (df.tao <= d_ts - pd.Timedelta(days=30))])

    ra: list[dict] = []
    for pop in sorted(pops):
        g_all = df[df["pop"] == pop]
        g90 = gan_that[gan_that["pop"] == pop]
        g90_tr = truoc_that[truoc_that["pop"] == pop]
        g30 = b30_df[b30_df["pop"] == pop]
        g30_tr = b30_tr_df[b30_tr_df["pop"] == pop]

        phuong_vc = g_all.phuong[g_all.phuong != ""].value_counts()
        phuong_chinh = db.ten_dep(str(phuong_vc.index[0])) if len(phuong_vc) else ""
        phuong_key = dv.khoa(phuong_chinh) if phuong_chinh else ""

        ht = ht_map.get(pop)
        pt = port_tay_map.get(pop)
        port_tong = ht["tong"] if ht else (pt["tong"] if pt else 0)
        port_trong = ht["trong"] if ht else (pt["trong"] if pt else 0)
        port_pct = round(port_trong * 100.0 / port_tong, 1) if port_tong else 0.0

        lat = ht["lat"] if ht else None
        lon = ht["lon"] if ht else None
        chac = bool(ht)
        if lat is None and phuong_key in ranh:
            lat, lon = vi_tri_pop._giua_phuong(ranh[phuong_key]["vong"])
        if lat is None:
            continue

        ngoai_so = int((~g90.cn_ban.fillna("").str.match("^(DNG|QNM)")).sum()) if len(g90) else 0
        ngoai_pct = round(ngoai_so * 100.0 / len(g90), 1) if len(g90) else 0.0
        ton_qua_7 = int((g_all.online.isna() & g_all.huy.isna() & (g_all.tao <= d_ts - pd.Timedelta(days=7))).sum()) if len(g_all) else 0
        cn_pop = str(g_all.cn_quan_ly.mode().iloc[0]) if len(g_all) and not g_all.cn_quan_ly.dropna().empty else ("DNG_02" if ht and ht["nhanh"] == "492" else "DNG_01")

        roi = roi_map.get(pop, {})
        nhom_roi, roi_ly_do = _nhom_roi(roi.get("ly_do", []))
        nl = nang_luc.cua(nl_bang, "pop", pop) or {}
        lan = lan_di_map.get(phuong_key) if phuong_key else None
        so_ngay_di = lan.get("so_ngay") if lan else None
        phong_di = lan.get("phong", []) if lan else []

        item = {
            "pop": pop, "cn": cn_pop, "phuong": phuong_chinh or "Chưa rõ phường",
            "lat": lat, "lon": lon, "chac": chac,
            "ban_30": len(g30), "ban_30_truoc": len(g30_tr), "ban_90": len(g90), "ban_truoc": len(g90_tr),
            "ngoai_so": ngoai_so, "ngoai_pct": ngoai_pct, "ton_qua_7": ton_qua_7,
            "vvip_pct": round(float(g90.vvip.mean()) * 100) if len(g90) else 0,
            "cam_pct": round(float(g90.cam.mean()) * 100) if len(g90) else 0,
            "port_tong": port_tong, "port_trong": port_trong, "port_pct": port_pct,
            "so_hop": ht["so_hop"] if ht else 0, "hop_het": ht["hop_het"] if ht else 0,
            "roi_tong": roi.get("tong", 0), "roi_thang_gan": roi.get("gan", 0), "roi_thang_truoc": roi.get("truoc", 0),
            "roi_ly_do": roi_ly_do, "nhom_roi": nhom_roi,
            "qua_tai": nl.get("tt") == "qua_tai",
            "het_port": (nl.get("tt") == "het_port") or (port_tong > 0 and (port_pct < 5 or port_trong < 20)),
            "so_ngay_di": so_ngay_di, "phong_di": phong_di,
        }
        muc, diem, nhiem_vu, ly_do = _danh_gia_pop(item)
        item.update({"muc": muc, "nhan_muc": NHAN_MUC[muc], "diem": diem, "nhiem_vu": nhiem_vu, "ly_do": ly_do})
        ra.append(item)

    ra.sort(key=lambda x: (MUC_THU_TU[x["muc"]], -x["diem"], -x["port_trong"], -x["ban_90"]))
    for idx, item in enumerate(ra, 1):
        item["hang"] = idx
    return ra
