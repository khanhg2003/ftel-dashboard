"""Tác nhân 1 "Thu số liệu" của Đội AI thị trường, kèm các công cụ để tác nhân "Lập phương án" tự tra.

Gom MỘT lần mọi số đã có (bán, rời mạng, năng lực, port, lịch đi, đăng ký, nhật ký, quyết định cũ) thành hồ sơ từng phường và từng phòng, bằng đúng hàm của các tab khác
(không tính lại công thức). Hồ sơ chỉ có số đếm và lựa chọn có sẵn: KHÔNG có tên khách, tên sale hay chữ gõ tự do của nhật ký, vì hồ sơ được gửi cho AI.
AI chỉ thấy bản `cho_ai` (tên mục tiếng Việt, phường mang mã ngắn P01...) để không chép tên cột kỹ thuật hay tên không dấu vào câu trả lời.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from app.phan_tich import ten_xa
from app.thi_truong import buoi, de_xuat, diem_den, nang_luc, nhat_ky, quyen
from app.thi_truong import dia_ban as db
from app.thi_truong import diem_phuong as dp
from app.thi_truong import nguon_dvkh as dv
from app.thi_truong import nhat_ky_mau as mau
from app.thi_truong import nhat_ky_tong_hop as th

NHAT_KY_NGAY = 90
SO_PHONG_MOI_PHUONG = 4
SAP = {"tiem_nang": ("Tiềm năng cao nhất", lambda x: -(x["tiem_nang"] or -1)),
       "ban_giam": ("Chi nhánh bán giảm nhiều nhất", lambda x: (x["cn_ban_30_ngay"] or 0) - (x["cn_ban_30_truoc"] or 0)),
       "lau_chua_di": ("Lâu chưa ai đi", lambda x: -(x["so_ngay_chua_di"] if x["so_ngay_chua_di"] is not None else 9999)),
       "noi_khac_ban_vao": ("Nơi khác bán vào nhiều", lambda x: -(x["noi_khac_ban_vao_pct"] or 0)),
       "roi_mang": ("Rời mạng cao", lambda x: -((x["dvkh"] or {}).get("roi_pct") or 0))}


def ngay_ke_hoach(nay: date) -> list[date]:
    """Bảy ngày của tuần được lập kế hoạch: thứ Hai thì lập cho tuần này, ngày khác lập cho tuần sau."""
    dau = nay if nay.weekday() == 0 else nay + timedelta(days=7 - nay.weekday())
    return [dau + timedelta(days=i) for i in range(7)]


def _lam_tron(v, n: int = 1):
    return None if v is None else round(float(v), n)


def _nhat_ky_phuong(ds: list[dict]) -> dict | None:
    """Cộng nhật ký của một phường: thị phần theo hộ đã hỏi, lựa chọn hay gặp, cách làm hiệu quả."""
    if not ds:
        return None
    t = th.tong(ds)
    n = t["da_hoi"]
    ra = {"so_nhat_ky": t["so_nhat_ky"], "ho_da_hoi": n, "ho_gap": t["ho_gap"], "ky_nong": t["ky_nong"],
          "thi_phan_pct": {mau.NHA_MANG[k]: round(v * 100 / n) for k, v in t["thi_phan"].items()} if n else {}, "it_mau": n < th.MAU_IT}
    for khoa in ("than_phien", "tu_choi", "chon_fpt", "dan_cu", "gio_de_gap", "doi_thu_lam", "co_hoi", "vuong"):
        ra[khoa] = [f"{chu} ({so})" for chu, so in th.dem_chon(ds, khoa)[:3]]
    ra["cach_lam"] = [{"cach": r["cach"], "so_buoi": r["so"], "ky_tren_100_ho_gap": r["ky_100"], "data_tren_100_ho_gap": r["data_100"]} for r in th.theo_cach_lam(ds)[:3]]
    return ra


def _ho_so(kd: dict, can: dict | None, dvkh: dict | None, nl: dict | None) -> dict:
    d = dv.cua_phuong(dvkh, kd["ten"]) if kd["khu"] == "DNG" else None
    port = (nl or {}).get("port")
    return {"ma": f"{kd['khu']}|{kd['ten']}", "phuong": kd["nhan"], "khu": kd["khu_ten"],
            "tiem_nang": kd["diem"], "hd_6_thang": kd["tao"], "da_online_6_thang": kd["online_lua"], "ty_le_online_pct": kd["ty_le"], "doi_online_2_thang_pct": kd["da_tang"],
            "diem_can_di": (can or {}).get("diem"), "cn_ban_30_ngay": (can or {}).get("minh_moi"), "cn_ban_30_truoc": (can or {}).get("minh_truoc"),
            "noi_khac_ban_vao_pct": (can or {}).get("ty_le_ngoai"), "so_ngay_chua_di": (can or {}).get("so_ngay"), "phong_di_gan_nhat": (can or {}).get("phong_cuoi") or [],
            "dvkh": None if d is None or d.get("diem") is None else {"diem_can_giu": d["diem"], "can_giu": d["can_giu"], "roi_mang_pct": _lam_tron(d["roi_pct"], 2),
                                                                     "khieu_nai_tren_1000": _lam_tron(d["kn_1000"], 2), "so_khach": d["kh"]},
            "port": None if not port else {"trong": port["trong"], "tong": port["tong"], "trong_pct": round(port["ty"])},
            "nang_luc": (nl or {}).get("nhan") or "Chưa có số Kỹ thuật và port", "tt_nang_luc": (nl or {}).get("tt") or "chua_du",
            "pop": [], "phong_ban_90_ngay": [], "da_dang_ky": [], "nhat_ky": None, "bgd_da_quyet": [], "bai_hoc": [], "canh_bao_du_lieu": []}


def _ban_theo_phong(df, den: date, ho_so: dict) -> dict:
    """Điền phòng bán nhiều ở mỗi phường (90 ngày) và trả {phòng: {phường: số hợp đồng}}."""
    import pandas as pd
    d = df[(df.ngay_tao > pd.Timestamp(den - timedelta(days=90))) & (df.phuong != "")]
    dem = d.groupby(["khu", "phuong", "phong"]).size()
    phong = set(quyen.phong_ap_dung())
    theo: dict[str, dict] = {p: {} for p in phong}
    for (khu, phuong, p), n in dem.sort_values(ascending=False).items():
        ma = f"{khu}|{phuong}"
        if p in phong and ma in ho_so:
            theo[p][ma] = int(n)
            if len(ho_so[ma]["phong_ban_90_ngay"]) < SO_PHONG_MOI_PHUONG:
                ho_so[ma]["phong_ban_90_ngay"].append({"phong": p, "so_hd": int(n)})
    return theo


def _khoa_ten(ho_so: dict) -> dict:
    """{khoá bỏ dấu của tên phường: mã hồ sơ} để ghép đăng ký, nhật ký (ghi tên theo danh mục) vào hồ sơ."""
    return {dv.khoa(x["phuong"]): ma for ma, x in ho_so.items()}


def _gan_lich_va_nhat_ky(ho_so: dict, phong: dict, ngay: list[date], now: datetime) -> list[dict]:
    """Điền lịch đăng ký, nhật ký, quyết định cũ vào hồ sơ. Trả danh sách nhật ký kèm mã phường (cho tác nhân Kiểm dữ liệu và Học bài học)."""
    theo_ten = _khoa_ten(ho_so)
    ma_cua = lambda ten: theo_ten.get(dv.khoa(db.ten_dep(ten_xa(ten or ""))))                    # noqa: E731
    for b in buoi.ds_buoi(now.date(), ngay[-1], now):
        for k in b["khu"]:
            if k["hieu_luc"] in ("tu_choi", "tu_nha"):
                continue
            ma = ma_cua(k.get("phuong"))
            if ma:
                ho_so[ma]["da_dang_ky"].append(f"{b['phong']} ngày {b['ngay']:%d/%m}")
            if b["phong"] in phong:
                phong[b["phong"]]["da_dang_ky"].append(f"{b['ngay']:%d/%m}")
    nk: dict[str, list] = {}
    tat_ca = []
    for x in nhat_ky.ds(now.date() - timedelta(days=NHAT_KY_NGAY)):
        ma = ma_cua(x["phuong"])
        if ma:
            nk.setdefault(ma, []).append(x)
            tat_ca.append({**x, "ma": ma})
        if x["phong_code"] in phong:
            phong[x["phong_code"]]["so_nhat_ky_90_ngay"] += 1
    for ma, ds in nk.items():
        ho_so[ma]["nhat_ky"] = _nhat_ky_phuong(ds)
    for q in de_xuat.ds_quyet():
        ma = f"{q['khu']}|{q['phuong']}"
        if ma in ho_so and len(ho_so[ma]["bgd_da_quyet"]) < 3:
            ho_so[ma]["bgd_da_quyet"].append(f"Tuần {q['tuan']:%d/%m}: {de_xuat.QUYET.get(q['quyet'], q['quyet'])} ({de_xuat.LOAI.get(q['loai'], (q['loai'],))[0]})")
    return tat_ca


def nhat_ky_phuong(ds: list[dict]) -> dict | None:
    return _nhat_ky_phuong(ds)


def thu(now: datetime) -> dict | None:
    """Toàn bộ số liệu cho một lượt chạy; None khi chưa có hợp đồng nào.

    {"den", "ngay": [date], "phuong": {mã: hồ sơ}, "phong": {mã phòng: tóm tắt}, "moc": [câu ghi ngày số], "thieu": [nguồn còn thiếu / cũ],
     "ma_ngan": {mã: "P01"}, "hop_dong": DataFrame (khu, phuong, phong, ngay_tao), "ds_nk": [nhật ký kèm "ma"], "bac": {}, "nghi": set()}
    """
    den = db.ngay_cuoi(now.date())
    if den is None:
        return None
    df, dvkh = db.doc(den), dv.bang(now.date())
    nl = nang_luc.bang(den, now.date(), "phuong")
    can = {x["phuong"]: x for x in (dp.bang_diem(now) or {}).get("phuong", [])}
    ho_so = {}
    for kd in db.bang(df, "phuong", "", "", den):
        x = _ho_so(kd, can.get(kd["ten"]) if kd["khu"] == "DNG" else None, dvkh, nang_luc.cua(nl, "phuong", kd["ten"]))
        ho_so[x["ma"]] = x
    ctx = de_xuat.ctx_diem_den(df, den, now)
    for x in ho_so.values():
        khu, ten = x["ma"].split("|", 1)
        x["pop"] = diem_den.cho_ho_so(ctx, khu, ten)
    ban = _ban_theo_phong(df, den, ho_so)
    ten = db.ten_phong()
    phong = {p: {"phong": p, "ten": ten.get(p, p), "hd_90_ngay": sum(ban[p].values()),
                 "phuong_ban_nhieu": [{"ma": ma, "phuong": ho_so[ma]["phuong"], "so_hd": n} for ma, n in sorted(ban[p].items(), key=lambda kv: -kv[1])[:5]],
                 "da_dang_ky": [], "so_nhat_ky_90_ngay": 0} for p in sorted(ban) if ban[p]}
    ngay = ngay_ke_hoach(now.date())
    ds_nk = _gan_lich_va_nhat_ky(ho_so, phong, ngay, now)
    thieu = []
    if dvkh is None:
        thieu.append("Chưa có số Dịch vụ khách hàng.")
    elif dvkh["cu"]:
        thieu.append(f"Số Dịch vụ khách hàng đã cũ {dvkh['tuoi']} ngày.")
    if nl is None:
        thieu.append("Chưa có số Kỹ thuật và port.")
    elif nl["kt_cu"] or nl["port_cu"]:
        thieu.append("Số Kỹ thuật hoặc port đã cũ.")
    co_port = sum(1 for x in ho_so.values() if x["port"])
    if co_port < len(ho_so):
        thieu.append(f"Chỉ {co_port} / {len(ho_so)} phường có số port.")
    so_nk = sum((x["nhat_ky"] or {}).get("so_nhat_ky", 0) for x in ho_so.values())
    thieu.append(f"Nhật ký thị trường {NHAT_KY_NGAY} ngày: {so_nk} bản.")
    moc = [f"Hợp đồng tới {den:%d/%m/%Y}.", dv.chu_moc(dvkh) if dvkh else "Chưa có số Dịch vụ khách hàng.", nang_luc.chu_moc(nl)]
    return {"den": den, "ngay": ngay, "phuong": ho_so, "phong": phong, "moc": moc, "thieu": thieu,
            "ma_ngan": {ma: f"P{i:02d}" for i, ma in enumerate(sorted(ho_so), 1)}, "hop_dong": df[["khu", "phuong", "phong", "ngay_tao"]], "ds_nk": ds_nk,
            "bac": {}, "nghi": set()}


# ------------------------------------------------------------------ bản gửi cho AI
TEN_MUC = {
    "ma": "mã", "phuong": "phường", "khu": "tỉnh", "tiem_nang": "điểm tiềm năng", "hd_6_thang": "hợp đồng 6 tháng", "da_online_6_thang": "đã online trong 6 tháng",
    "ty_le_online_pct": "tỷ lệ online %", "doi_online_2_thang_pct": "thay đổi online 2 tháng %", "diem_can_di": "điểm cần đi",
    "cn_ban_30_ngay": "cả chi nhánh bán 30 ngày gần nhất", "cn_ban_30_truoc": "cả chi nhánh bán 30 ngày trước đó", "noi_khac_ban_vao_pct": "nơi khác bán vào %",
    "so_ngay_chua_di": "số ngày chưa đội nào đi", "phong_di_gan_nhat": "phòng đi gần nhất", "dvkh": "chăm sóc khách hàng", "diem_can_giu": "điểm cần giữ khách",
    "can_giu": "đang cần giữ khách", "roi_mang_pct": "tỷ lệ rời mạng %", "khieu_nai_tren_1000": "khiếu nại trên 1.000 khách", "so_khach": "số khách",
    "trong": "trống", "tong": "tổng", "trong_pct": "trống %", "port_trong_pct": "port trống %", "nang_luc": "năng lực kỹ thuật và port",
    "phong_ban_90_ngay": "phòng bán ở đây 90 ngày", "phong": "phòng", "so_hd": "số hợp đồng", "da_dang_ky": "đã đăng ký đi", "nhat_ky": "nhật ký thị trường",
    "so_nhat_ky": "số bản nhật ký", "ho_da_hoi": "hộ đã hỏi", "ho_gap": "hộ gặp được", "ky_nong": "hợp đồng ký tại chỗ", "thi_phan_pct": "thị phần %",
    "it_mau": "còn ít hộ để kết luận", "than_phien": "than phiền hay gặp", "tu_choi": "lý do từ chối", "chon_fpt": "lý do chọn FPT", "dan_cu": "dân cư",
    "gio_de_gap": "giờ dễ gặp", "doi_thu_lam": "đối thủ đang làm", "co_hoi": "cơ hội", "vuong": "vướng mắc", "cach_lam": "cách làm", "cach": "cách",
    "so_buoi": "số buổi", "ky_tren_100_ho_gap": "ký trên 100 hộ gặp", "data_tren_100_ho_gap": "data trên 100 hộ gặp", "bgd_da_quyet": "Ban Giám đốc đã quyết",
    "bai_hoc": "bài học", "canh_bao_du_lieu": "số liệu bị nghi sai", "ten": "tên phòng", "hd_90_ngay": "hợp đồng 90 ngày", "phuong_ban_nhieu": "phường bán nhiều",
    "so_nhat_ky_90_ngay": "số nhật ký 90 ngày", "pop": "các POP trong phường", "ma_pop": "mã POP", "roi_mang_luot": "lượt rời mạng của cả POP",
    "cum_hop": "cụm hộp cáp còn port", "hop": "hộp cáp", "so_hop": "số hộp",
}


def cho_ai(kho: dict, x):
    """Đổi tên mục sang tiếng Việt và mã phường sang mã ngắn trước khi đưa cho AI. Mục trống thì bỏ."""
    if hasattr(x, "tolist"):                      # số và mảng numpy từ bảng pandas
        x = x.tolist()
    if isinstance(x, dict):
        ra = {}
        for k, v in x.items():
            if k == "tt_nang_luc":
                ra["được đẩy bán"] = v not in ("het_port", "qua_tai")
            elif k == "ma" and v in kho["ma_ngan"]:
                ra[TEN_MUC[k]] = kho["ma_ngan"][v]
            elif not (isinstance(v, (list, str)) and not v):
                ra[TEN_MUC.get(k, k)] = cho_ai(kho, v)
        return ra
    return [cho_ai(kho, v) for v in x] if isinstance(x, list) else x


def ma_that(kho: dict, ma: str) -> str:
    """Mã ngắn AI trả về -> mã hồ sơ; chữ lạ giữ nguyên để luật soát báo sai."""
    return next((that for that, ngan in kho["ma_ngan"].items() if ngan == ma), ma)


# ------------------------------------------------------------------ công cụ của tác nhân Lập phương án
def _cc(ten: str, mo_ta: str, thuoc_tinh: dict, bat_buoc: list[str]) -> dict:
    return {"type": "function", "function": {"name": ten, "description": mo_ta,
                                             "parameters": {"type": "object", "properties": thuoc_tinh, "required": bat_buoc, "additionalProperties": False}}}


CONG_CU = [
    _cc("danh_sach_phuong", "Danh sách phường / xã xếp theo một góc nhìn, kèm vài số chính. Dùng để chọn phường đáng xem kỹ.",
        {"sap_theo": {"type": "string", "enum": list(SAP)}, "khu": {"type": "string", "enum": ["", "Đà Nẵng", "Quảng Nam"]}, "so": {"type": "integer", "minimum": 5, "maximum": 20}},
        ["sap_theo"]),
    _cc("ho_so_phuong", "Hồ sơ đầy đủ của tối đa 5 phường: bán, rời mạng, port, lịch đi, đăng ký, nhật ký (đối thủ, khách), phòng bán nhiều, quyết định cũ, "
                        "các POP trong phường kèm cụm hộp cáp còn port.",
        {"ma": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 5}}, ["ma"]),
    _cc("thong_tin_phong", "Các phòng bán hàng: hợp đồng 90 ngày, phường bán nhiều, buổi đã đăng ký, số nhật ký đã ghi.", {}, []),
]


def dong_ngan(x: dict) -> dict:
    return {"ma": x["ma"], "phuong": x["phuong"], "tiem_nang": x["tiem_nang"], "cn_ban_30_ngay": x["cn_ban_30_ngay"], "cn_ban_30_truoc": x["cn_ban_30_truoc"],
            "so_ngay_chua_di": x["so_ngay_chua_di"], "noi_khac_ban_vao_pct": x["noi_khac_ban_vao_pct"], "roi_mang_pct": (x["dvkh"] or {}).get("roi_mang_pct"),
            "port_trong_pct": (x["port"] or {}).get("trong_pct"), "nang_luc": x["nang_luc"], "so_nhat_ky": (x["nhat_ky"] or {}).get("so_nhat_ky", 0)}


def chay_cong_cu(kho: dict, ten: str, tham_so: dict) -> tuple[object, str]:
    """(kết quả cho AI, câu ghi vào nhật ký làm việc)."""
    if ten == "danh_sach_phuong":
        sap = tham_so.get("sap_theo") if tham_so.get("sap_theo") in SAP else "tiem_nang"
        khu, so = tham_so.get("khu") or "", min(20, max(5, int(tham_so.get("so") or 12)))
        ds = sorted((x for x in kho["phuong"].values() if not khu or x["khu"] == khu), key=lambda x: (SAP[sap][1](x), x["phuong"]))[:so]
        return cho_ai(kho, [dong_ngan(x) for x in ds]), f"Tra danh sách {len(ds)} phường theo “{SAP[sap][0].lower()}”{' ở ' + khu if khu else ''}."
    if ten == "ho_so_phuong":
        ds = [kho["phuong"][m] for m in (ma_that(kho, str(v)) for v in (tham_so.get("ma") or [])[:5]) if m in kho["phuong"]]
        if not ds:
            return "Không có phường nào khớp mã. Lấy mã ở công cụ danh_sach_phuong.", "Tra hồ sơ phường: mã không khớp."
        return cho_ai(kho, ds), "Xem hồ sơ " + ", ".join(x["phuong"] for x in ds) + "."
    if ten == "thong_tin_phong":
        return cho_ai(kho, list(kho["phong"].values())), f"Xem tình hình {len(kho['phong'])} phòng bán hàng."
    return "Không có công cụ này.", f"Gọi công cụ lạ: {ten}."
