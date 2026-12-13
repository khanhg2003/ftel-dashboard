"""Tổng hợp toàn cảnh các POP của chi nhánh Đà Nẵng (DNG_01, DNG_02) cho màn hình bản đồ chính.

Lọc hợp đồng Internet có `cn_quan_ly` là DNG (theo yêu cầu chỉ lấy DNG), ghép với:
- Hạ tầng từ map.fpt.net (.har): tọa độ chính xác, port trống, top hộp cáp còn nhiều port nhất.
- Rời mạng theo POP (Excel/CSV DVKH): xu hướng tháng gần nhất, lý do rời mạng chính.
- Năng lực kỹ thuật & lịch sử đi thực địa: tránh bán ở nơi kỹ thuật quá tải / vừa có đội đi.
- Phân tích 2 chiều cho từng POP: Vì sao nên đi vs Điểm cản / Rủi ro & dữ liệu còn thiếu.
"""
from __future__ import annotations

from datetime import date, datetime

import pandas as pd

from app.bo_nho import nho
from app.thi_truong import ban_do_nhiet, ha_tang, nang_luc, roi_pop, ty_le_phu, vi_tri_pop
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
    ("chuyển viettel", "giu", "Giữ khách & phản công Viettel"),
    ("người thuê nhà", "tro", "Đón khách thuê trọ mới"),
    ("chất lượng", "kt", "Kiểm tuyến trước khi bán"),
    ("cước cao", "gia", "Chào gói tối ưu chi phí"),
)


def _so(n) -> str:
    return f"{int(n or 0):,}".replace(",", ".")


def _nhom_roi(ly_do_list: list[tuple[str, int, float]]) -> tuple[str, str]:
    if not ly_do_list:
        return "", ""
    top_ten, top_so, top_pct = ly_do_list[0]
    thap = top_ten.lower()
    nhom = next((ma for tu, ma, _ in CHUC_NANG_THEO_LY_DO if tu in thap), "khac")
    ten_ngan = top_ten.split(" - ", 1)[-1].strip()
    return nhom, f"{ten_ngan} ({_so(top_so)} ca, {round(top_pct)}%)"


def _danh_gia_pop(r: dict, phu_chung: float | None) -> tuple[str, int, str, str, list[str], list[str], list[str]]:
    """Trả về (muc, diem, nhiem_vu, ly_do_tom_tat, ly_do_nen, ly_do_can, thieu_so)."""
    nen, can, thieu = [], [], []
    diem = 0

    # 1. Các lý do NÊN ĐI (dựa trên sức bán thật, độ phủ, port, lâu chưa đi, khu trọ)
    if r["ban_90"] >= 60:
        diem += 3
        nen.append(f"Nhu cầu thị trường rất tốt: {_so(r['ban_90'])} hợp đồng trong 90 ngày (30 ngày gần nhất {_so(r['ban_30'])} ca).")
    elif r["ban_90"] >= 25:
        diem += 2
        nen.append(f"Có sức mua ổn định: {_so(r['ban_90'])} hợp đồng trong 90 ngày.")
    elif r["ban_90"] > 0:
        can.append(f"Sức bán 90 ngày còn mỏng ({_so(r['ban_90'])} hợp đồng).")
    else:
        can.append("Chưa phát sinh hợp đồng mới nào trong 90 ngày.")

    if r["phu_phuong"] is not None and phu_chung is not None:
        if r["phu_phuong"] < phu_chung:
            diem += 2
            nen.append(f"Dư địa còn rộng: tỷ lệ phủ ở {r['phuong']} mới đạt {r['phu_phuong']:.1f}% (thấp hơn mức chung Đà Nẵng {phu_chung:.1f}%).")
        else:
            can.append(f"Tỷ lệ phủ ở {r['phuong']} đã cao ({r['phu_phuong']:.1f}%, chung ĐN {phu_chung:.1f}%): khó tìm khách chưa dùng FPT hơn.")

    if r["port_tong"]:
        if r["port_pct"] >= 20 and r["port_trong"] >= 100:
            diem += 2
            nen.append(f"Hạ tầng thoải mái: còn trống {_so(r['port_trong'])}/{_so(r['port_tong'])} port ({r['port_pct']:.0f}%).")
        elif r["port_pct"] < 10:
            can.append(f"Port sắp chạm ngưỡng: chỉ còn {_so(r['port_trong'])}/{_so(r['port_tong'])} port ({r['port_pct']:.0f}%).")

    if r["so_ngay_di"] is None:
        diem += 1
        nen.append("Chưa ghi nhận đội thị trường nào xuống phường này.")
    elif r["so_ngay_di"] >= 21:
        diem += 1
        nen.append(f"Đã {r['so_ngay_di']} ngày chưa có đội nào đi lại khu này.")

    if r["nhom_roi"] == "tro":
        diem += 1
        nen.append(f"Đặc thù khu nhà trọ thay người liên tục ({r['roi_ly_do']}): phù hợp đi đón khách thuê mới.")

    # 2. Các điểm CẢN / KHÔNG NÊN ĐI
    if r["qua_tai"]:
        can.insert(0, "Kỹ thuật đang báo QUÁ TẢI tại POP này, bán thêm dễ bị kẹt tồn không lắp được.")
        return "tam_tranh", -50, "Tạm tránh · Kỹ thuật quá tải", can[0], nen, can, thieu
    if r["het_port"]:
        msg = f"Gần hết chỗ lắp: chỉ còn {_so(r['port_trong'])}/{_so(r['port_tong'])} port."
        can.insert(0, msg)
        return "tam_tranh", -40, "Tạm tránh · Gần hết port", msg, nen, can, thieu
    if r["so_ngay_di"] is not None and r["so_ngay_di"] <= 7:
        who = ", ".join(r["phong_di"]) or "một đội"
        msg = f"{who} vừa đi khu {r['phuong']} cách đây {r['so_ngay_di']} ngày (tránh giẫm chân)."
        can.insert(0, msg)
        return "tam_tranh", -30, "Tạm tránh · Vừa có đội đi", msg, nen, can, thieu

    if r["ton_qua_7"] >= 8:
        diem -= 1
        can.append(f"Đang có {_so(r['ton_qua_7'])} hợp đồng chờ lắp quá 7 ngày chưa online.")
    if r["ngoai_so"] >= 3 and (r["ngoai_pct"] or 0) >= 15:
        can.append(f"Đơn vị/tỉnh khác đang bán vào {_so(r['ngoai_so'])} ca ({r['ngoai_pct']:.0f}%): cần chú ý phủ lại thông tin sale địa bàn.")

    roi_tang = r["roi_thang_gan"] >= 15 and r["roi_thang_gan"] >= r["roi_thang_truoc"] + 5
    if r["nhom_roi"] == "giu" or roi_tang:
        can.append(f"Rời mạng tháng gần nhất {_so(r['roi_thang_gan'])} ca" + (f" (nhiều nhất: {r['roi_ly_do']})" if r["roi_ly_do"] else "") + ": cần ưu tiên giữ chân khách.")
    elif r["nhom_roi"] == "kt":
        can.append(f"Có phản ánh chất lượng ({r['roi_ly_do']}): nên kiểm tra tuyến trước khi chào mới.")
    elif r["roi_tong"]:
        can.append(f"DVKH ghi nhận {_so(r['roi_tong'])} ca rời mạng từ đầu năm (tháng gần nhất {_so(r['roi_thang_gan'])} ca"
                   + (f", chủ yếu: {r['roi_ly_do']}" if r["roi_ly_do"] else "") + ").")

    # 3. Dữ liệu còn thiếu khiến nhận định chưa chắc tuyệt đối
    if not r["port_tong"]:
        thieu.append("Chưa có số port/hộp cáp (cần nạp file .har DNG1/DNG2)")
    if not r["roi_tong"]:
        thieu.append("Chưa có số rời mạng theo POP")
    if not r["co_ky_thuat"]:
        thieu.append("Chưa nạp báo cáo quá tải Kỹ thuật")
    if not r["co_nhat_ky"]:
        thieu.append("Chưa có nhật ký thị trường ở phường này (giá đối thủ, lý do khách từ chối)")

    if r["nhom_roi"] in ("giu", "kt") or roi_tang:
        muc = "giu_khach"
        nv = "Giữ khách & phản công đối thủ" if r["nhom_roi"] == "giu" else "Kiểm chất lượng & giữ khách"
    elif diem >= 5:
        muc = "uu_tien"
        if r["nhom_roi"] == "tro":
            nv = "Đón khách thuê trọ mới"
        elif r["phu_phuong"] is not None and phu_chung is not None and r["phu_phuong"] < phu_chung:
            nv = "Khai thác khu độ phủ thấp"
        else:
            nv = "Đẩy mạnh phủ bán mới"
    else:
        muc = "can_nhac"
        nv = "Khảo sát & bán bổ sung"

    tom_tat = nen[0] if nen else (can[0] if can else "Có dữ liệu theo dõi tại DNG.")
    return muc, diem, nv, tom_tat, nen, can, thieu


def _roi_theo_pop() -> dict[str, dict]:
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
    """Danh sách tất cả POP ở Đà Nẵng (`cn_quan_ly` là DNG_01 / DNG_02), kèm lập luận 2 chiều & dữ liệu còn thiếu."""
    den = date.fromisoformat(den_iso)
    df_all = hs.hop_dong(den_iso)
    df = df_all[df_all["cn_quan_ly"].fillna("").str.startswith("DNG")].copy()
    if chi_nhanh in ("DNG_01", "DNG_02"):
        df = df[df["cn_quan_ly"] == chi_nhanh]

    hop_df = ha_tang.doc_hop()
    ht_map = ha_tang.tom_tat_theo_pop(hop_df)
    nl_bang = nang_luc.bang(den, den, "pop")
    co_kt = not nang_luc.doc_viec().empty
    port_tay = nang_luc.doc_port_moi()
    port_tay_map = {str(r.pop): {"tong": int(r.tong), "trong": int(r.trong)} for r in port_tay.itertuples()} if len(port_tay) else {}
    roi_map = _roi_theo_pop()
    ranh = ban_do_nhiet.doc_ranh()
    now_iso = datetime.combine(den, datetime.min.time()).isoformat()
    diem_phuong = hs._diem_phuong(now_iso)
    lan_di_map = {dv.khoa(db.ten_dep(p["phuong"])): {"so_ngay": p["so_ngay"], "phong": p["phong_cuoi"], "co_nk": bool(p.get("ho"))}
                  for p in diem_phuong}
    phu_data = ty_le_phu.tinh(dv.bang(den))
    phu_chung = phu_data.get("chung") if phu_data else None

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
        phu_p = ty_le_phu.cua(phu_data, phuong_chinh) if phuong_chinh else None

        item = {
            "pop": pop, "cn": cn_pop, "phuong": phuong_chinh or "Chưa rõ phường",
            "lat": lat, "lon": lon, "chac": chac, "phu_phuong": phu_p, "phu_chung": phu_chung,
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
            "co_ky_thuat": co_kt, "co_nhat_ky": bool(lan and lan.get("co_nk")) or so_ngay_di is not None,
        }
        muc, diem, nhiem_vu, tom_tat, nen, can, thieu = _danh_gia_pop(item, phu_chung)
        item.update({
            "muc": muc, "nhan_muc": NHAN_MUC[muc], "diem": diem, "nhiem_vu": nhiem_vu,
            "ly_do": tom_tat, "ly_do_nen": nen, "ly_do_can": can, "thieu_so": thieu,
        })
        ra.append(item)

    ra.sort(key=lambda x: (MUC_THU_TU[x["muc"]], -x["diem"], -x["ban_90"], -x["port_trong"]))
    for idx, item in enumerate(ra, 1):
        item["hang"] = idx
    return ra
