"""Đề xuất chuyến đi hằng tuần cho Ban Giám đốc (giai đoạn 4 "Đi thị trường"), ghi quyết định và đo hiệu quả sau chuyến đi.

Thứ tự xét (CEO: "không cộng hết vào một điểm"): NĂNG LỰC trước, rồi khu đó CẦN GÌ, rồi mới xếp ưu tiên. Mỗi phường nhận nhiều nhất MỘT loại chuyến:
1. Kỹ thuật quá tải mà khu vẫn đáng quan tâm -> chưa đẩy bán, xử lý chất lượng (Kỹ thuật + DVKH).
2. Cần giữ khách -> chăm sóc, giữ khách (DVKH + Sale).
3. Tiềm năng cao nhưng hết port -> đề xuất nâng cấp hạ tầng (Trưởng phòng).
4. Tiềm năng cao -> đẩy bán mới (Sale).
5. Đà Nẵng, lâu chưa ai đi, số online không tăng -> phủ thương hiệu (Sale).
Chuyến có đi bán (4, 5) mà chưa đủ số năng lực thì độ tin cậy ghi "Khảo sát trước".
Con số do code tính, không dùng AI. Ngưỡng ở `config/rules.yml` → `dia_ban.de_xuat`. Đề xuất tính lại mỗi lần mở; quyết định lưu kèm ảnh chụp số lúc quyết.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta

import pandas as pd

from app.config import rules_config
from app.db import session_scope
from app.models import AuditLog
from app.phan_tich import ten_xa
from app.thi_truong import buoi, diem_den, models, nang_luc, tu_van
from app.thi_truong import dia_ban as db
from app.thi_truong import diem_phuong as dp
from app.thi_truong import nguon_dvkh as dv

MAC_DINH = {"so_moi_loai": 3, "tiem_nang": 60, "tiem_nang_chat_luong": 40, "lau_ngay": 30, "do_sau_ngay": 14, "chenh_dang_ke": 5}
LOAI = {"giu_khach": ("Chăm sóc, giữ khách", "Dịch vụ khách hàng cùng Sale"), "chat_luong": ("Chưa đẩy bán: xử lý chất lượng", "Kỹ thuật cùng Dịch vụ khách hàng"),
        "ban_moi": ("Đẩy bán mới", "Sale"), "ha_tang": ("Đề xuất nâng cấp hạ tầng", "Trưởng phòng"), "thuong_hieu": ("Phủ thương hiệu", "Sale")}
MUC_TIEU = {"ban_moi": "Tăng hợp đồng tạo của phường trong {n} ngày sau chuyến đi so {n} ngày trước (đối chiếu với mức tăng giảm chung của tỉnh).",
            "thuong_hieu": "Giữ hoặc tăng hợp đồng tạo của phường trong {n} ngày sau chuyến đi so {n} ngày trước.",
            "giu_khach": "Giảm tỷ lệ rời mạng và khiếu nại của phường. Đo lại khi có file Dịch vụ khách hàng chốt sau ngày quyết ít nhất {n} ngày.",
            "chat_luong": "Giảm sự cố và hợp đồng tồn triển khai của phường. Đo lại khi có file Kỹ thuật tới sau ngày quyết ít nhất {n} ngày.",
            "ha_tang": "Bổ sung port cho phường. Đo lại khi có bảng port chốt sau ngày quyết."}
QUYET = {"dong_y": "Đồng ý", "bo_qua": "Không làm"}


def cai() -> dict:
    return {**MAC_DINH, **((rules_config().get("dia_ban") or {}).get("de_xuat") or {})}


def dau_tuan(nay: date) -> date:
    return nay - timedelta(days=nay.weekday())


def _le(v, n: int = 2) -> str:
    return "–" if v is None else f"{v:,.{n}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


# ------------------------------------------------------------------ chọn loại chuyến
def chon_loai(x: dict, c: dict) -> str | None:
    """`x` = {"kd": dòng địa bàn, "dv": phường DVKH | None, "nl": năng lực | None, "can": dòng Cần đi | None}."""
    kd, d, nl, can = x["kd"], x.get("dv"), x.get("nl"), x.get("can")
    tiem = kd["diem"] or 0
    tt = nl["tt"] if nl else "chua_du"
    giu = bool(d and d["can_giu"])
    if tt == "qua_tai" and (giu or tiem >= c["tiem_nang_chat_luong"]):
        return "chat_luong"
    if giu:
        return "giu_khach"
    if tiem >= c["tiem_nang"] and tt != "qua_tai":
        return "ha_tang" if tt == "het_port" else "ban_moi"
    lau = can is not None and (can["so_ngay"] is None or can["so_ngay"] >= c["lau_ngay"])
    if lau and kd["diem"] is not None and tt not in ("qua_tai", "het_port") and (kd["da_tang"] is None or kd["da_tang"] <= 0):
        return "thuong_hieu"
    return None


def _uu_tien(loai: str, x: dict) -> tuple:
    kd, d, nl, can = x["kd"], x.get("dv"), x.get("nl"), x.get("can")
    if loai == "giu_khach":
        return (-d["diem"], -d["kh"])
    if loai == "chat_luong":
        kt = (nl or {}).get("kt") or {}
        return (-(kt.get("su_co_ty") or 0), -(kd["diem"] or 0))
    if loai == "thuong_hieu":
        return (-(can["so_ngay"] if can["so_ngay"] is not None else 9999), -kd["tao"])
    return (-(kd["diem"] or 0), -kd["tao"])


def ly_do(x: dict, tb: dict | None) -> list[str]:
    """Các câu lý do kèm số, theo thứ tự Kinh doanh, Dịch vụ khách hàng, năng lực, lịch sử đi."""
    kd, d, nl, can = x["kd"], x.get("dv"), x.get("nl"), x.get("can")
    ra = [f"Kinh doanh: {kd['tao']} hợp đồng tạo trong {db.SO_THANG} tháng, {kd['online_lua']} hợp đồng trong số đó đã online (tỷ lệ {_le(kd['ty_le'], 1)}%)."
          + (f" Tiềm năng {kd['diem']} / 100, hạng {kd['hang']}." if kd["diem"] is not None else " Chưa đủ mẫu để chấm tiềm năng.")
          + ("" if kd["da_tang"] is None else f" Online 2 tháng gần nhất {'tăng' if kd['da_tang'] >= 0 else 'giảm'} {_le(abs(kd['da_tang']), 1)}%.")]
    if d and d["diem"] is not None:
        ra.append(f"Dịch vụ khách hàng: cần giữ {d['diem']} / 100. Rời mạng {_le(d['roi_pct'])}% (chung {_le((tb or {}).get('roi_pct'))}%), khiếu nại {_le(d['kn_1000'])} "
                  f"trên 1.000 khách (chung {_le((tb or {}).get('kn_1000'))}).")
    else:
        ra.append("Dịch vụ khách hàng: chưa có số cho phường này.")
    kt, port = (nl or {}).get("kt"), (nl or {}).get("port")
    ra.append(f"Năng lực: {nl['nhan'] if nl else 'chưa có số Kỹ thuật và port'}." + (" " + " ".join(kt["ly_do"]) if kt and kt["ly_do"] else "")
              + (f" Port còn {port['trong']} / {port['tong']} ({_le(port['ty'], 0)}%)." if port else ""))
    if can is not None:
        ra.append("Đi thị trường: chưa ghi nhận lần đi nào." if can["so_ngay"] is None else
                  f"Đi thị trường: lần gần nhất cách {can['so_ngay']} ngày ({', '.join(can['phong_cuoi'])}).")
    return ra


def _tin_cay(loai: str, x: dict, cu_dv: bool, cu_kt: bool, cu_port: bool) -> str:
    tt = x["nl"]["tt"] if x.get("nl") else "chua_du"
    if loai == "giu_khach" and cu_dv:
        return "Số DVKH cũ"
    if loai == "chat_luong" and cu_kt:
        return "Số Kỹ thuật cũ"
    if loai == "ha_tang" and cu_port:
        return "Số port cũ"
    if loai in ("ban_moi", "thuong_hieu") and tt != "du":
        return "Port còn ít" if tt == "port_it" else "Khảo sát trước"
    return "Đủ số"


def _moc_so(x: dict, den: date, dvkh: dict | None, nl_kq: dict | None) -> dict:
    """Ảnh chụp số lúc đề xuất, để sau này đo lại bằng cùng cách tính."""
    iso = lambda v: v.isoformat() if v else None                                                  # noqa: E731
    d, nl = x.get("dv"), x.get("nl")
    kt, port = (nl or {}).get("kt") or {}, (nl or {}).get("port") or {}
    return {"ngay_so": iso(den), "dvkh": {k: d.get(k) for k in ("diem", "roi_pct", "kn_1000")} if d else None, "dvkh_den": iso((dvkh or {}).get("moc", {}).get("roi_mang")),
            "kt": {k: kt.get(k) for k in ("su_co", "su_co_ty", "ton")} if kt else None, "kt_den": iso((nl_kq or {}).get("kt_den")),
            "port": {k: port.get(k) for k in ("tong", "trong")} if port else None, "port_den": iso((nl_kq or {}).get("port_den"))}


def phong_phu_trach(df: pd.DataFrame, den: date) -> dict:
    """{(khu, phường): phòng bán hàng có nhiều hợp đồng nhất ở đó trong 90 ngày}."""
    d = df[(df.ngay_tao > pd.Timestamp(den - timedelta(days=90))) & df.phong.isin(tu_van.phong_ban_hang()) & (df.phuong != "")]
    if d.empty:
        return {}
    dem = d.groupby(["khu", "phuong", "phong"]).size().sort_values(ascending=False).reset_index()
    return {(r.khu, r.phuong): r.phong for r in dem.drop_duplicates(["khu", "phuong"]).itertuples()}


def xep(rows: list[dict], dvkh: dict | None, nl_kq: dict | None, can: dict, phong: dict, den: date, c: dict, ctx: dict | None = None) -> list[dict]:
    """Hàm thuần: ghép bốn nguồn theo phường rồi chọn tối đa `so_moi_loai` phường cho mỗi loại chuyến. Có `ctx` (`diem_den.chuan_bi`) thì mỗi đề xuất kèm
    các POP nên đi trước trong phường đó (`diem_den`)."""
    ung: dict[str, list] = {k: [] for k in LOAI}
    for kd in rows:
        dnang = kd["khu"] == "DNG"
        x = {"kd": kd, "dv": dv.cua_phuong(dvkh, kd["ten"]) if dnang else None, "nl": nang_luc.cua(nl_kq, "phuong", kd["ten"]), "can": can.get(kd["ten"]) if dnang else None}
        loai = chon_loai(x, c)
        if loai:
            ung[loai].append(x)
    cu = (bool(dvkh and dvkh["cu"]), bool(nl_kq and nl_kq["kt_cu"]), bool(nl_kq and nl_kq["port_cu"]))
    ten_phong = db.ten_phong()
    ra = []
    for loai, ds in ung.items():
        for x in sorted(ds, key=lambda x: (*_uu_tien(loai, x), x["kd"]["ten"]))[:c["so_moi_loai"]]:
            kd = x["kd"]
            ma = phong.get((kd["khu"], kd["ten"]), "")
            ra.append({"khoa": f"{loai}|{kd['khu']}|{kd['ten']}", "loai": loai, "loai_ten": LOAI[loai][0], "ai_di": LOAI[loai][1], "khu": kd["khu"], "khu_ten": kd["khu_ten"],
                       "phuong": kd["ten"], "phuong_nhan": kd["nhan"], "phong": ma, "phong_ten": ten_phong.get(ma, ma) or "–", "tin_cay": _tin_cay(loai, x, *cu),
                       "diem_den": diem_den.chon(ctx, kd["khu"], kd["ten"], loai) if ctx else [],
                       "ly_do": ly_do(x, (dvkh or {}).get("tb")), "muc_tieu": MUC_TIEU[loai].format(n=c["do_sau_ngay"]), "moc": _moc_so(x, den, dvkh, nl_kq)})
    return ra


def _nguon(now: datetime):
    """(ngày số, hợp đồng, DVKH, năng lực phường, Cần đi theo phường) — một lần đọc cho cả trang."""
    den = db.ngay_cuoi(now.date())
    if den is None:
        return None, None, None, None, {}
    can = {x["phuong"]: x for x in (dp.bang_diem(now) or {}).get("phuong", [])}
    return den, db.doc(den), dv.bang(now.date()), nang_luc.bang(den, now.date(), "phuong"), can


def ctx_diem_den(df: pd.DataFrame, den: date, now: datetime) -> dict:
    """Năng lực POP, rời mạng POP và hộp cáp có khoá phường, đọc một lần cho cả tuần."""
    from app.thi_truong import ban_do_nhiet, roi_pop
    thang = [str(m) for m in pd.period_range(db.tu_ngay(den), den, freq="M")]
    return diem_den.chuan_bi(df, den, nang_luc.bang(den, now.date(), "pop"), roi_pop.theo_pop(thang), ban_do_nhiet.hop_theo_phuong())


def tuan_nay(now: datetime) -> dict:
    """{"tuan", "moc": câu ghi ngày số, "dong": đề xuất kèm quyết định đã ghi trong tuần}."""
    tuan = dau_tuan(now.date())
    den, df, dvkh, nl_kq, can = _nguon(now)
    if den is None:
        return {"tuan": tuan, "moc": "Chưa có hợp đồng nào để đề xuất.", "dong": []}
    dong = xep(db.bang(df, "phuong", "", "", den), dvkh, nl_kq, can, phong_phu_trach(df, den), den, cai(), ctx_diem_den(df, den, now))
    for r in dong:
        r["diem_den_chu"] = diem_den.chu_tom_tat(r["diem_den"])
    da = {(q["loai"], q["khu"], q["phuong"]): q for q in ds_quyet() if q["tuan"] == tuan}
    for r in dong:
        q = da.get((r["loai"], r["khu"], r["phuong"]))
        r["quyet"], r["ghi_chu"] = (QUYET[q["quyet"]], q["ghi_chu"]) if q else ("Chờ quyết", "")
    moc = (f"Tuần {tuan:%d/%m} đến {tuan + timedelta(days=6):%d/%m/%Y}. Hợp đồng tới {den:%d/%m}. "
           + (dv.chu_moc(dvkh) if dvkh else "Chưa có số Dịch vụ khách hàng.") + " " + nang_luc.chu_moc(nl_kq))
    return {"tuan": tuan, "moc": moc, "dong": dong}


# ------------------------------------------------------------------ quyết định
def ds_quyet() -> list[dict]:
    models.dam_bao_bang()
    T = models.TtQuyet
    with session_scope() as s:
        return [{"id": q.id, "tuan": q.tuan, "loai": q.loai, "khu": q.khu, "phuong": q.phuong, "quyet": q.quyet, "ghi_chu": q.ghi_chu or "", "nguoi": q.nguoi, "luc": q.luc,
                 "du_lieu": json.loads(q.du_lieu or "{}")} for q in s.query(T).order_by(T.luc.desc()).limit(200)]


def quyet(khoa: str, chon: str, ghi_chu: str, nguoi: str, now: datetime) -> str:
    """Ghi quyết định cho một đề xuất của tuần này. Máy chủ tính lại đề xuất, không nhận số từ trình duyệt."""
    if chon not in QUYET:
        raise ValueError("Lựa chọn không hợp lệ.")
    kq = tuan_nay(now)
    r = next((x for x in kq["dong"] if x["khoa"] == khoa), None)
    if r is None:
        raise ValueError("Đề xuất này không còn (số liệu vừa đổi). Tải lại trang rồi chọn lại.")
    models.dam_bao_bang()
    T = models.TtQuyet
    with session_scope() as s:
        q = s.query(T).filter(T.tuan == kq["tuan"], T.loai == r["loai"], T.khu == r["khu"], T.phuong == r["phuong"]).one_or_none()
        if q is None:
            q = T(tuan=kq["tuan"], loai=r["loai"], khu=r["khu"], phuong=r["phuong"])
            s.add(q)
        q.quyet, q.ghi_chu, q.nguoi, q.luc = chon, (ghi_chu or "").strip()[:300], nguoi, now
        q.du_lieu = json.dumps({k: r[k] for k in ("phuong_nhan", "khu_ten", "phong", "phong_ten", "ly_do", "muc_tieu", "moc", "diem_den")}, ensure_ascii=False)
        s.add(AuditLog(username=nguoi, action="di_thi_truong_quyet", detail=f"{QUYET[chon]}: {r['loai_ten']} - {r['phuong_nhan']}"))
    return f"Đã ghi “{QUYET[chon]}” cho {r['loai_ten'].lower()} tại {r['phuong_nhan']}."


# ------------------------------------------------------------------ đo hiệu quả
def _doi(truoc: float, sau: float) -> float | None:
    return (sau - truoc) * 100 / truoc if truoc else None


def do_ban(df: pd.DataFrame, den: date, q: dict, c: dict) -> tuple[str, str]:
    """(câu kết quả, đánh giá) cho chuyến đẩy bán / phủ thương hiệu: HĐ tạo n ngày sau so n ngày trước, đối chiếu cả tỉnh."""
    n, d0 = c["do_sau_ngay"], q["luc"].date()
    if den < d0 + timedelta(days=n - 1):
        return f"Mới có {max(0, (den - d0).days + 1)} / {n} ngày số sau ngày quyết.", "Chờ số"
    khu = df[df.khu == q["khu"]]
    ky = lambda x, tu: int(((x.ngay_tao >= pd.Timestamp(tu)) & (x.ngay_tao < pd.Timestamp(tu + timedelta(days=n)))).sum())          # noqa: E731
    o = khu[khu.phuong == q["phuong"]]
    truoc, sau = ky(o, d0 - timedelta(days=n)), ky(o, d0)
    doi, chung = _doi(truoc, sau), _doi(ky(khu, d0 - timedelta(days=n)), ky(khu, d0))
    chu = f"Hợp đồng tạo {n} ngày sau: {sau}, trước: {truoc}" + (f" ({_le(doi, 0)}%)" if doi is not None else "") + (f". Cả tỉnh cùng kỳ: {_le(chung, 0)}%." if chung is not None else ".")
    if doi is None or chung is None:
        return chu, "Ít dữ liệu"
    lech = doi - chung
    return chu, "Tốt hơn mức chung" if lech >= c["chenh_dang_ke"] else "Kém mức chung" if lech <= -c["chenh_dang_ke"] else "Như mức chung"


def _so_sanh(truoc, sau, giam_la_tot: bool) -> str:
    if truoc is None or sau is None:
        return "Ít dữ liệu"
    if sau == truoc:
        return "Chưa đổi"
    return "Tốt lên" if (sau < truoc) == giam_la_tot else "Xấu đi"


def do_moi_nguon(q: dict, dvkh: dict | None, nl_kq: dict | None, c: dict) -> tuple[str, str]:
    """Chuyến giữ khách / chất lượng / hạ tầng: so ảnh chụp lúc quyết với số của file mới hơn."""
    moc, d0 = q["du_lieu"].get("moc") or {}, q["luc"].date()
    moi = lambda cu, ngay, cach: ngay is not None and ngay >= d0 + timedelta(days=cach) and (cu is None or ngay.isoformat() > cu)      # noqa: E731
    if q["loai"] == "giu_khach":
        ngay = (dvkh or {}).get("moc", {}).get("roi_mang")
        x = dv.cua_phuong(dvkh, q["phuong"])
        if not moi(moc.get("dvkh_den"), ngay, c["do_sau_ngay"]) or x is None or not moc.get("dvkh"):
            return "Chờ file Dịch vụ khách hàng mới.", "Chờ số"
        cu = moc["dvkh"]
        return (f"Rời mạng {_le(cu.get('roi_pct'))}% → {_le(x['roi_pct'])}%. Khiếu nại trên 1.000 khách {_le(cu.get('kn_1000'))} → {_le(x['kn_1000'])}.",
                _so_sanh(cu.get("diem"), x["diem"], True))
    x = nang_luc.cua(nl_kq, "phuong", q["phuong"]) or {}
    if q["loai"] == "chat_luong":
        if not moi(moc.get("kt_den"), (nl_kq or {}).get("kt_den"), c["do_sau_ngay"]) or not x.get("kt") or not moc.get("kt"):
            return "Chờ file Kỹ thuật mới.", "Chờ số"
        cu, kt = moc["kt"], x["kt"]
        return f"Sự cố {cu.get('su_co')} → {kt['su_co']}, tồn triển khai {cu.get('ton')} → {kt['ton']}.", _so_sanh(cu.get("su_co_ty"), kt["su_co_ty"], True)
    if not moi(moc.get("port_den"), (nl_kq or {}).get("port_den"), 0) or not x.get("port"):
        return "Chờ bảng port mới.", "Chờ số"
    cu = (moc.get("port") or {}).get("trong")
    return f"Port trống {_le(cu, 0)} → {x['port']['trong']}.", _so_sanh(cu, x["port"]["trong"], False)


def _da_di(q: dict, ds: list[dict]) -> tuple[str, bool]:
    """(câu "đã đi chưa", có nên chấm kết quả không). Khu bị từ chối hoặc tự nhả không tính là có buổi."""
    if q["khu"] != "DNG":
        return "Không theo dõi được (bản đồ chỉ Đà Nẵng)", True
    khu = [[k for k in b["khu"] if ten_xa(k.get("phuong")) == q["phuong"] and k["hieu_luc"] not in ("tu_choi", "tu_nha")] for b in ds if b["ngay"] >= q["luc"].date()]
    co = [x for x in khu if x]
    if not co:
        return "Chưa đăng ký buổi nào", False
    di = sum(1 for x in co if any(k["hieu_luc"] == "da_di" for k in x))
    return f"{len(co)} buổi đăng ký, {di} buổi đã đi", di > 0


def hieu_qua(now: datetime) -> list[dict]:
    """Mỗi quyết định một dòng: đã đi chưa, số thay đổi ra sao."""
    ds = ds_quyet()
    if not ds:
        return []
    den, df, dvkh, nl_kq, _ = _nguon(now)
    if den is None:
        return []
    c = cai()
    buoi_ds = buoi.ds_buoi(min(q["luc"].date() for q in ds), now.date() + timedelta(days=14), now)
    ra = []
    for q in ds:
        if q["quyet"] != "dong_y":
            kq, dg, di = "", "–", "–"
        elif q["loai"] in ("ban_moi", "thuong_hieu"):
            di, co_di = _da_di(q, buoi_ds)
            kq, dg = do_ban(df, den, q, c)
            if not co_di and dg != "Chờ số":
                dg = "Chưa đi, không tính cho chuyến"
        else:
            di = _da_di(q, buoi_ds)[0] if q["loai"] == "giu_khach" else "–"
            kq, dg = do_moi_nguon(q, dvkh, nl_kq, c)
        ra.append({"id": q["id"], "tuan": f"{q['tuan']:%d/%m}", "loai_ten": LOAI.get(q["loai"], (q["loai"],))[0], "phuong_nhan": q["du_lieu"].get("phuong_nhan", q["phuong"]),
                   "quyet": QUYET.get(q["quyet"], q["quyet"]), "da_di": di, "ket_qua": kq, "danh_gia": dg, "ghi_chu": q["ghi_chu"], "nguoi": q["nguoi"]})
    return ra
