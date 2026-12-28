"""Số cho trang Tổng quan 4 khối (chỉ Ban Giám đốc): Kinh doanh, Dịch vụ khách hàng, Kỹ thuật, Hành chính nhân sự.

Không có công thức mới cho Kinh doanh và DVKH: gọi lại đúng hàm của Báo cáo Tổng, dự báo, bản tin và khối DVKH. Nhân sự đọc số
gộp đã nạp (`bgd_nhan_su`), Kỹ thuật đọc số ngày đã nạp (`bgd_ky_thuat`). Mỗi khối trả `so` (4 ô số chính), `canh_bao`
(tối đa 3 câu, đỏ trước) và phần bảng / biểu đồ riêng.
"""
from __future__ import annotations

from datetime import date

from app import ban_tin as bt
from app import ban_tin_nd, bgd_ky_thuat, bgd_nhan_su, du_bao, metrics, org, overview, phan_tich
from app.config import rules_config
from app.dvkh import insight, so_lieu as sl, tong_quan as tq_dvkh
from app.thoi_gian import gio_viet_nam

DO, VANG, XANH = "do", "vang", "xanh"
TOR_DO, TOR_VANG = 50.0, 35.0          # ngưỡng tỷ lệ nghỉ việc: cùng mức trang nhân sự đang dùng
NGHI_MOI_DO = 50.0                     # % người nghỉ làm chưa tới 3 tháng
SO_CU_SAU_NGAY = 7
TOI_DA_CANH_BAO = 3
LOAI_BAN = ("IBB", "KT", "CUS", "ECOM")     # đơn vị có bán hàng trong ô Kinh doanh
MAU_DU_BAO = {du_bao.AN_TOAN: XANH, du_bao.TANG_TOC: VANG, du_bao.RUI_RO: DO}


def _ngay(d: date | str | None) -> str:
    if not d:
        return ""
    d = date.fromisoformat(d[:10]) if isinstance(d, str) else d
    return f"{d:%d/%m/%Y}"


def _o(nhan: str, gia_tri: str, phu: str = "", muc: str = "") -> dict:
    return {"nhan": nhan, "gia_tri": gia_tri, "phu": phu, "muc": muc}


def _xep(canh_bao: list[tuple[str, str]]) -> list[dict]:
    thu_tu = {DO: 0, VANG: 1}
    return [{"muc": m, "chu": c} for m, c in sorted(canh_bao, key=lambda x: thu_tu.get(x[0], 2))][:TOI_DA_CANH_BAO]


def _pct(tu, mau) -> float | None:
    return float(tu) / float(mau) * 100 if mau else None


def _lech(hien, truoc) -> str:
    """Chênh % so số trước, "+4%" / "−5%"; rỗng khi không có số trước."""
    if not truoc:
        return ""
    d = (float(hien) - float(truoc)) / float(truoc) * 100
    return f"{'+' if d >= 0 else '−'}{insight._s(abs(d))}%"


# ------------------------------------------------------------------ Kinh doanh
def _bang_dng(thang: str, ngay: int, ma: list[str]):
    """Báo cáo Tổng lọc Đà Nẵng: (bảng, dòng tổng)."""
    tq, _ = overview.bang_tong_quan(thang, ngay, chi_phong=ma, chi_nhanh="DNG")
    return tq, tq[tq.loai_dong == "total"].iloc[0]


def _phong_dng(tq, db_phong, thang: str) -> list[dict]:
    """Mọi đơn vị bán hàng Đà Nẵng có mục tiêu (IBB, KT, CUS, ECOM), xếp theo % đã đạt."""
    loai = {p["code"]: p["loai"] for p in org.phong_order(thang)}
    du = db_phong.set_index("phong_code")
    bo = overview.phong_khong_cong_tong()
    ra = []
    for _, r in tq[tq.loai_dong == "data"].iterrows():
        ma = r["phong_code"]
        if not r["mt_internet"] or ma in bo or loai.get(ma) not in LOAI_BAN:
            continue
        ra.append({"ten": str(r["phong"]).removeprefix("Phòng "), "online": int(r["online"]), "mt": int(r["mt_internet"]),
                   "dat": float(r["htkh_internet"] or 0), "du_bao": du.at[ma, "pct_mt"], "muc": MAU_DU_BAO.get(du.at[ma, "danh_gia"], "")})
    return sorted(ra, key=lambda x: -x["dat"])


def kinh_doanh() -> dict | None:
    """Chỉ Đà Nẵng (chủ app 28/12/2026): số bằng đúng Báo cáo Tổng khi lọc Đà Nẵng."""
    moi = metrics.ngay_moi_nhat()
    if not moi:
        return None
    d = date.fromisoformat(str(moi)[:10])
    thang, ngay = f"{d:%Y-%m}", d.day
    ma = org.loc_chi_nhanh(None, "DNG", thang)
    tq, t = _bang_dng(thang, ngay, ma)
    du = du_bao.du_bao_thang(thang, ngay, ma)
    db = du[du.phong_code == "TOTAL"].iloc[0]
    pm = metrics.prev_month(thang)
    truoc = _bang_dng(pm, min(ngay, metrics.month_range(pm)[2]), ma)[1]
    truoc = truoc if float(truoc["online"] or 0) > 0 else None
    online, mt = int(t["online"] or 0), int(t["mt_internet"] or 0)
    muc_db = MAU_DU_BAO.get(db["danh_gia"], "")
    vvip, camera = t["vvip_ty_le"], _pct(t["camera"], t["online"])
    vvip_cu = None if truoc is None else truoc["vvip_ty_le"]
    camera_cu = None if truoc is None else _pct(truoc["camera"], truoc["online"])
    so = [
        _o("Online luỹ kế", bt._so(online), f"{insight._p(t['htkh_internet'], 0)} mục tiêu {bt._so(mt)} · cùng kỳ {_lech(online, t['ck_online']) or '–'}",
           DO if online < float(t["ck_online"] or 0) else XANH),
        _o("Dự báo cuối tháng", f"{bt._so(db['du_bao'])} ({bt._so(db['du_bao_nhip'])})",
           f"{insight._p(db['pct_mt'], 0)} mục tiêu · {db['danh_gia']}", muc_db),
        _o("Bán kèm V.VIP", insight._p(vvip, 0), f"tháng trước {insight._p(vvip_cu, 0)}" if vvip_cu is not None else ""),
        _o("Camera / online", insight._p(camera, 0), f"tháng trước {insight._p(camera_cu, 0)}" if camera_cu is not None else ""),
    ]
    phong = _phong_dng(tq, du[du.phong_code != "TOTAL"], thang)
    ton = phan_tich.hop_dong_ton()
    ton_lau = int((ton["phong_code"].isin(ma) & (ton["so_ngay_cho"] >= ban_tin_nd.TON_QUA_NGAY)).sum())
    canh_bao = []
    if mt and db["danh_gia"] != du_bao.AN_TOAN:
        canh_bao.append((muc_db, f"Cần {bt._so(db['can_moi_ngay'])} online mỗi ngày để đạt mục tiêu, đang {insight._s(db['tb_ngay'])}."))
    rui_ro = sorted((p for p in phong if p["muc"] == DO), key=lambda p: p["du_bao"] or 0)
    if rui_ro:
        thap = ", ".join(f"{p['ten']} {insight._p(p['du_bao'], 0)}" for p in rui_ro[:3])
        canh_bao.append((DO, f"{len(rui_ro)}/{len(phong)} phòng rủi ro theo dự báo. Thấp nhất: {thap}."))
    if ton_lau:
        canh_bao.append((VANG, f"{bt._so(ton_lau)} hợp đồng chờ online từ {ban_tin_nd.TON_QUA_NGAY} ngày (tổng tồn {bt._so(t['so_ton'])})."))
    return {"ngay": _ngay(moi), "so": so, "phong": phong, "khac": online - sum(p["online"] for p in phong), "canh_bao": _xep(canh_bao)}


# ------------------------------------------------------------------ Dịch vụ khách hàng
def _dv_dong(r: dict) -> list[dict]:
    """Bảng DNG1 / DNG2 / Tổng: mỗi dòng một chỉ số."""
    def lay(nguon: dict, p: str, khoa: str, ham):
        x = nguon.get(p)
        return "–" if not x or x.get(khoa) is None else ham(x[khoa])
    bd = {p: v["bd"] or {} for p, v in r["sr"].items()}
    cd = {p: v["cd"] or {} for p, v in r["sr"].items()}
    dong = [("Khách rời mạng", r["roi_mang"], "kh_roi_mang", bt._so), ("Tỷ lệ rời mạng", r["roi_mang"], "ty_le_roi_active", lambda v: insight._p(v, 2)),
            ("Thu cước (hoá đơn)", r["cong_no"], "bill", insight._p), ("SR bị động tồn", bd, "ton", bt._so),
            ("SR bị động quá hạn", bd, "ty_le_qua_han", insight._p), ("SR chủ động tồn", cd, "ton", bt._so),
            ("Không liên lạc được", cd, "ty_le_khong_lien_lac", insight._p)]
    return [{"ten": ten, "o": [lay(nguon, p, khoa, ham) for p in ("DNG1", "DNG2", "DNG")]} for ten, nguon, khoa, ham in dong]


def dich_vu() -> dict | None:
    if not sl.co_du_lieu():
        return None
    moc = sl.ngay_du_lieu()
    ngay = moc["nap"] or gio_viet_nam().date()
    r = tq_dvkh.tinh(ngay, "luy_ke")
    rm, cn, cn_cu = r["roi_mang"].get("DNG") or {}, r["cong_no"].get("DNG") or {}, r["cong_no_truoc"].get("DNG") or {}
    bd, cd = r["sr"]["DNG"]["bd"] or {}, r["sr"]["DNG"]["cd"] or {}
    thu, thu_cu = cn.get("bill"), cn_cu.get("bill")
    so = [
        _o("Khách rời mạng", bt._so(rm["kh_roi_mang"]) if rm else "–", f"{insight._p(rm['ty_le_roi_active'], 2)} khách đang dùng · net {bt._so(rm['net_pttb'])}" if rm else ""),
        _o("Thu cước", insight._p(thu), f"kỳ trước cùng ngày {insight._p(thu_cu)}" if thu_cu is not None else "",
           "" if thu is None or thu_cu is None else (XANH if thu >= thu_cu else DO)),
        _o("SR bị động tồn", bt._so(bd["ton"]) if bd else "–", f"xử lý xong {insight._p(bd['ty_le_xu_ly'])}" if bd else ""),
        _o("SR chủ động tồn", bt._so(cd["ton"]) if cd else "–", f"{insight._p(cd['ty_le_ton'])} số SR đổ về" if cd else ""),
    ]
    canh_bao = []
    cu = (gio_viet_nam().date() - ngay).days
    if cu > SO_CU_SAU_NGAY:
        canh_bao.append((DO, f"Số DVKH đã cũ {cu} ngày. Cần nạp file mới ở khối DVKH."))
    muc = {insight.NGHIEM_TRONG: DO, insight.CAN_CHU_Y: VANG}
    canh_bao += [(muc[x["muc"]], x["tieu_de"] + ".") for x in insight.tao_nhan_dinh() if x["muc"] in muc][:TOI_DA_CANH_BAO]
    moc_chu = " · ".join(f"{ten} {moc[k]:%d/%m}" for k, ten in (("sr_bd", "SR tới"), ("roi_mang", "rời mạng"), ("cong_no", "thu cước")) if moc.get(k))
    return {"ngay": _ngay(ngay), "moc": moc_chu, "so": so, "bang": _dv_dong(r), "canh_bao": _xep(canh_bao)}


# ------------------------------------------------------------------ Kỹ thuật
def _ten_doi(ten: str) -> str:
    return ten.replace("TIN DNG-0", "DNG").replace("TIN QNM-0", "QNM")


def ky_thuat() -> dict | None:
    d = bgd_ky_thuat.doc()
    if not d:
        return None
    mt = (rules_config().get("bgd") or {}).get("muc_tieu_ky_thuat") or {}
    mt_cll2, mt_hen = float(mt.get("cll2", 10)), float(mt.get("dung_hen", 95))
    mt_rp_tk, mt_rp_bt = float(mt.get("rp_tk", 60)), float(mt.get("rp_bt", 20))
    cn, doi = d["chi_nhanh"], sorted(d["doi"], key=lambda x: (x["hang"] or 99, x["ten"]))
    tong = {k: sum(x[k] or 0 for x in cn) for k in ("ns", "tk", "bt", "cll2", "csat")}
    cll2 = _pct(tong["cll2"], tong["bt"])
    ten_cn = " · ".join(_ten_doi(x["ten"]) for x in cn)

    def hai(khoa: str, ham=insight._p) -> str:
        return " · ".join(ham(x[khoa]) for x in cn)
    hut_hen = [x for x in cn if x["dung_hen"] is not None and x["dung_hen"] < mt_hen]
    so = [
        _o("Lỗi lặp CLL2", insight._p(cll2), f"{bt._so(tong['cll2'])}/{bt._so(tong['bt'])} ca bảo trì · mục tiêu dưới {mt_cll2:g}%",
           "" if cll2 is None else (DO if cll2 > mt_cll2 else XANH)),
        _o("Đúng hẹn", hai("dung_hen"), f"{ten_cn} · mục tiêu {mt_hen:g}%", DO if hut_hen else XANH),
        _o("Triển khai / bảo trì", f"{bt._so(tong['tk'])} / {bt._so(tong['bt'])}", f"ca trong ngày · {bt._so(tong['ns'])} nhân sự"),
        _o("Khách chấm 1–2 sao", bt._so(tong["csat"]), "CSAT 1,2 trong ngày", DO if tong["csat"] else XANH),
    ]

    def o(v, xau: bool, ham=insight._p) -> dict:
        return {"chu": "–" if v is None else ham(v), "muc": DO if v is not None and xau else ""}

    def dong(x: dict) -> dict:
        v = x.get
        return {"ten": _ten_doi(x["ten"]), "o": [
            o(v("bt"), False, bt._so), o(v("ty_cll2"), (v("ty_cll2") or 0) > mt_cll2), o(v("dung_hen"), (v("dung_hen") or 100) < mt_hen),
            o(v("rp_tk"), (v("rp_tk") or 0) > mt_rp_tk, lambda n: insight._s(n, 1)),
            o(v("rp_bt"), (v("rp_bt") or 0) > mt_rp_bt, lambda n: insight._s(n, 1)), o(v("loi_7n"), False)]}
    canh_bao = []
    vuot = sorted((x for x in doi if (x["ty_cll2"] or 0) > mt_cll2), key=lambda x: -x["ty_cll2"])
    if vuot:
        canh_bao.append((DO, f"{len(vuot)}/{len(doi)} đội vượt mục tiêu CLL2. Cao nhất: {vuot[0]['ten']} {insight._p(vuot[0]['ty_cll2'])}."))
    tre = sorted((x for x in doi if x["dung_hen"] is not None and x["dung_hen"] < mt_hen), key=lambda x: x["dung_hen"])
    if tre:
        canh_bao.append((VANG, f"{len(tre)}/{len(doi)} đội đúng hẹn dưới {mt_hen:g}%. Thấp nhất: {tre[0]['ten']} {insight._p(tre[0]['dung_hen'])}."))
    nap = date(int(d["nap_luc"][6:10]), int(d["nap_luc"][3:5]), int(d["nap_luc"][:2]))
    cu = (gio_viet_nam().date() - nap).days
    if cu > SO_CU_SAU_NGAY:
        canh_bao.append((DO, f"Số kỹ thuật nạp cách đây {cu} ngày. Cần nạp file mới."))
    return {"nap": f"số trong ngày · nạp {d['nap_luc']}", "so": so, "chi_nhanh": [dong(x) for x in cn], "doi": [dong(x) for x in doi],
            "canh_bao": _xep(canh_bao)}


# ------------------------------------------------------------------ Hành chính nhân sự
def _muc_tor(v: float) -> str:
    return DO if v >= TOR_DO else VANG if v >= TOR_VANG else ""


def nhan_su() -> dict | None:
    d = bgd_nhan_su.doc()
    if not d:
        return None
    db, tong, moi = d["dinh_bien"], d["tong"], d["nghi_moi"]
    thieu = db["phe_duyet"] - db["hien_tai"]
    ty_moi = _pct(moi["duoi_3t"], moi["nghi"])
    so = [
        _o("Quân số / định biên", f"{bt._so(db['hien_tai'])}/{bt._so(db['phe_duyet'])}",
           f"{'thiếu' if thieu > 0 else 'thừa'} {abs(thieu)} · năm sau {bt._so(db['nam_sau'])}" if thieu else f"đủ · năm sau {bt._so(db['nam_sau'])}",
           VANG if thieu > 0 else XANH),
        _o(f"Tỷ lệ nghỉ việc {d['nam']}", insight._p(tong["tor"]), f"{bt._so(tong['nghi'])} nghỉ · {bt._so(tong['vao'])} vào", _muc_tor(tong["tor"])),
        _o("Nghỉ khi chưa đủ 3 tháng", insight._p(ty_moi, 0), f"{bt._so(moi['duoi_3t'])}/{bt._so(moi['nghi'])} người nghỉ",
           DO if ty_moi is not None and ty_moi >= NGHI_MOI_DO else ""),
        _o("Đang học việc", bt._so(db["hoc_viec"]), "chưa tính vào quân số"),
    ]
    canh_bao = []
    am = [f"{n['ten']} {-n['chenh']}" for n in db["nhom"] if n["chenh"] < 0]
    if am:
        canh_bao.append((VANG, f"Thiếu định biên: {', '.join(am)}."))
    cao = sorted((p for p in d["phong"] if p["hien_tai"] >= 5 and p["tor"] >= TOR_DO), key=lambda p: -p["tor"])
    if cao:
        canh_bao.append((DO, f"{len(cao)} bộ phận nghỉ từ {TOR_DO:.0f}%: " + ", ".join(f"{p['ten']} {insight._p(p['tor'], 0)}" for p in cao[:3]) + "."))
    if ty_moi is not None and ty_moi >= NGHI_MOI_DO:
        canh_bao.append((DO, "Người mới rời sớm là chính: cần xem lại tuyển chọn và kèm cặp 3 tháng đầu."))
    khoi = [{**k, "muc": _muc_tor(k["tor"])} for k in d["khoi"] if k["hien_tai"] >= 5]
    ngay = date.fromisoformat(d["ngay"]) if d.get("ngay") else None
    return {"ngay": _ngay(ngay), "nap": f"nạp {d['nap_luc']}", "so": so, "khoi": khoi, "tong": tong, "tham_nien": d["tham_nien"],
            "nghi_thang": d["nghi_thang"], "nam": d["nam"], "canh_bao": _xep(canh_bao)}
