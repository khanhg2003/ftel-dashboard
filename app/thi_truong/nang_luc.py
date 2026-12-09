"""Năng lực triển khai theo phường / xã và POP (giai đoạn 3 "Đi thị trường"): lưu file Kỹ thuật, port hạ tầng và xét khu nào ĐỦ SỨC để đẩy bán.

Xét năng lực TRƯỚC khi nói chuyện bán (CEO: "khu đó checklist sự cố nhiều, đi thị trường bán vào thì không có năng lực triển khai"):
- Kỹ thuật quá tải khi một trong ba: sự cố (checklist lặp + sau triển khai) trên 1.000 khách gấp từ 1,5 lần mức chung; hợp đồng tồn triển khai trên 1.000 khách gấp
  từ 1,5 lần mức chung; tỷ lệ đúng hẹn dưới 80%. Mẫu quá nhỏ thì không kết luận.
- Port: còn trống dưới 10% là hết, dưới 25% là còn ít. Port của phường cộng từ hộp cáp NẰM TRONG ranh phường, cùng số với bản đồ (`ban_do_nhiet.port_phuong`).
Mẫu số "khách": khách đang dùng của phường (file rời mạng DVKH, chỉ phường Đà Nẵng); nơi không có thì lấy số hợp đồng online 6 tháng. Chỉ so với mức chung của nhóm
cùng loại mẫu số. Ngưỡng ở `config/rules.yml` → `dia_ban.nang_luc`. Không đọc tên khách hàng.
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
from sqlalchemy import delete, insert, select, text

from app.bo_nho import ghi, nho
from app.config import rules_config
from app.db import engine, session_scope
from app.models import AuditLog
from app.thi_truong import dia_ban as db
from app.thi_truong import doc_nguon, models
from app.thi_truong import nguon_dvkh as dv

NHOM = "thi_truong"
MAC_DINH = {"ngay": 30, "su_co_toi_thieu": 5, "gap_muc_chung": 1.5, "dung_hen_toi_thieu": 80, "viec_toi_thieu": 10, "port_het": 10, "port_it": 25, "cu_sau_ngay": 35, "phu_hop_cap": 80}
SU_CO = ("checklist", "checklist_sau_tk")
MAU_KHACH = "khách đang dùng"      # mẫu số lấy từ file DVKH: tỷ lệ trên mẫu số này chỉ Ban Giám đốc được thấy (suy ngược ra được số khách)
# trạng thái năng lực -> chữ hiển thị
NHAN = {"qua_tai": "Kỹ thuật quá tải", "het_port": "Hết port", "port_it": "Port còn ít", "du": "Đủ điều kiện", "chua_du": "Khảo sát trước"}


def cai() -> dict:
    return {**MAC_DINH, **((rules_config().get("dia_ban") or {}).get("nang_luc") or {})}


# ------------------------------------------------------------------ lưu file
def _bo_lan_nap_rong(s, loai: str, bang_dong) -> None:
    """Lần nạp bị file mới thay hết dòng thì bỏ khỏi lịch sử (không còn gì để gỡ; nhật ký vẫn giữ)."""
    nap = models.TtNguonNap
    s.execute(delete(nap).where(nap.loai == loai, nap.id.not_in(select(bang_dong.nap_id).distinct())))


def _noi_hd(so_hd: list[str]) -> dict:
    """{mã hợp đồng: (khoá phường, POP)} lấy từ file Internet, thiếu thì lấy phường ở file SR của DVKH."""
    ra: dict = {}
    cau = {"fact_internet": "SELECT hop_dong, quan_huyen, tap_diem FROM fact_internet WHERE hop_dong IN ({})",
           "dv_sr_bi_dong": "SELECT so_hd, quan, '' FROM dv_sr_bi_dong WHERE so_hd IN ({})", "dv_sr_chu_dong": "SELECT so_hd, quan, '' FROM dv_sr_chu_dong WHERE so_hd IN ({})"}
    for sql in cau.values():
        thieu = [h for h in so_hd if h not in ra]
        for i in range(0, len(thieu), 800):
            lo = thieu[i:i + 800]
            tham = {f"h{j}": h for j, h in enumerate(lo)}
            try:
                with engine.connect() as c:
                    dong = c.execute(text(sql.format(",".join(":" + k for k in tham))), tham).fetchall()
            except Exception:                                          # noqa: BLE001 - máy chưa có bảng đó
                break
            for hd, phuong, tap in dong:
                p = db.ten_xa(phuong)
                if p != "Không rõ":
                    ra[str(hd).upper()] = (dv.khoa(p), db.ma_pop(tap))
    return ra


def ghep_dia_ban(viec: pd.DataFrame) -> pd.DataFrame:
    """Điền phường / POP cho việc kỹ thuật: ưu tiên cột có trong file, còn lại ghép theo mã hợp đồng."""
    viec = viec.copy()
    viec["phuong"] = [dv.khoa(db.ten_xa(p)) if str(p).strip() else "" for p in viec.phuong]
    noi = _noi_hd(sorted(set(viec.so_hd)))
    viec["phuong"] = [p or noi.get(h, ("", ""))[0] for p, h in zip(viec.phuong, viec.so_hd)]
    viec["pop"] = [p or noi.get(h, ("", ""))[1] for p, h in zip(viec["pop"], viec.so_hd)]
    return viec


@ghi(NHOM)
def luu_ky_thuat(du_lieu: bytes, ten_file: str, nguoi: str, now) -> str:
    """Đọc một báo cáo kỹ thuật rồi lưu. Tồn triển khai là ảnh chụp hiện trạng (thay hết); loại khác thay phần trùng khoảng ngày của file mới."""
    models.dam_bao_bang()
    loai, viec = doc_nguon.doc_ky_thuat(doc_nguon.doc_bang(du_lieu, ten_file), ten_file)
    viec = ghep_dia_ban(viec)
    tu, den = viec.ngay.min().date(), viec.ngay.max().date()
    khop = int((viec.phuong != "").sum())
    T = models.TtKtViec
    with session_scope() as s:
        dk = [T.loai == loai] + ([] if loai == "ton" else [T.ngay >= tu, T.ngay <= den])
        s.execute(delete(T).where(*dk))
        _bo_lan_nap_rong(s, loai, T)
        nap = models.TtNguonNap(loai=loai, ten_file=ten_file[:200], nap_luc=now, nap_boi=nguoi, so_dong=len(viec), so_khop=khop, tu=tu, den=den)
        s.add(nap)
        s.flush()
        s.execute(insert(T), [{"nap_id": nap.id, "loai": loai, "so_hd": r.so_hd[:30], "ngay": r.ngay.date(), "phuong": r.phuong[:80], "pop": r.pop,
                               "ktv": str(r.ktv)[:60], "dung_hen": None if pd.isna(r.dung_hen) else int(r.dung_hen)} for r in viec.itertuples()])
        s.add(AuditLog(username=nguoi, action="di_thi_truong_nap", detail=f"{ten_file}: {doc_nguon.TEN_LOAI[loai]}, {len(viec)} việc"))
    so = f"{len(viec):,}".replace(",", ".")
    return f"{doc_nguon.TEN_LOAI[loai]}: lưu {so} việc từ {tu:%d/%m} đến {den:%d/%m/%Y}, ghép được địa bàn {khop * 100 // len(viec)}%."


@ghi(NHOM)
def luu_port(du_lieu: bytes, ten_file: str, ngay_chon: date, nguoi: str, now) -> str:
    models.dam_bao_bang()
    port, bo = doc_nguon.doc_port(doc_nguon.doc_bang(du_lieu, ten_file), ngay_chon)
    ngay = port.ngay.iloc[0].date()
    if ngay > now.date():
        raise doc_nguon.LoiNguon("Ngày chốt port nằm ở tương lai, kiểm tra lại cột ngày hoặc ô chọn ngày.")
    T = models.TtPort
    with session_scope() as s:
        s.execute(delete(T).where(T.ngay == ngay))
        _bo_lan_nap_rong(s, "port", T)
        nap = models.TtNguonNap(loai="port", ten_file=ten_file[:200], nap_luc=now, nap_boi=nguoi, so_dong=len(port), so_khop=len(port), tu=ngay, den=ngay)
        s.add(nap)
        s.flush()
        s.execute(insert(T), [{"nap_id": nap.id, "ngay": ngay, "pop": r["pop"], **{k: int(r[k]) for k in ("tong", "dung", "trong")}} for r in port.to_dict("records")])
        s.add(AuditLog(username=nguoi, action="di_thi_truong_nap", detail=f"{ten_file}: port {len(port)} POP ngày {ngay}"))
    return f"Port hạ tầng: lưu {len(port)} POP, chốt ngày {ngay:%d/%m/%Y}." + (f" Bỏ {bo} dòng không có mã POP hoặc số sai." if bo else "")


@ghi(NHOM)
def go_lan_nap(nap_id: int, nguoi: str) -> str:
    """Gỡ một lần nạp (chỉ các dòng của lần đó)."""
    models.dam_bao_bang()
    with session_scope() as s:
        nap = s.get(models.TtNguonNap, int(nap_id))
        if nap is None:
            return "Không còn lần nạp này."
        T = {"port": models.TtPort, "ha_tang": models.TtHaTang, "roi_pop": models.TtRoiPop}.get(nap.loai, models.TtKtViec)
        s.execute(delete(T).where(T.nap_id == nap.id))
        s.add(AuditLog(username=nguoi, action="di_thi_truong_go", detail=f"{nap.ten_file} ({nap.loai})"))
        s.delete(nap)
    return "Đã gỡ lần nạp."


# ------------------------------------------------------------------ đọc
@nho(NHOM, 300)
def doc_viec() -> pd.DataFrame:
    models.dam_bao_bang()
    return pd.read_sql_query(text("SELECT loai, so_hd, ngay, phuong, pop, ktv, dung_hen FROM tt_kt_viec"), engine, parse_dates=["ngay"])


@nho(NHOM, 300)
def doc_port_moi() -> pd.DataFrame:
    """Port ở lần chốt mới nhất của từng POP, từ bảng port nạp tay và hộp cáp map.fpt.net (`ha_tang`). Cùng ngày thì lấy số hộp cáp."""
    models.dam_bao_bang()
    sql = """SELECT pop, ngay, tong, dung, trong, 0 AS thu_tu FROM tt_port
             UNION ALL SELECT pop, MAX(ngay), SUM(tong), SUM(dung), SUM(trong), 1 FROM tt_ha_tang GROUP BY pop ORDER BY 2, 6"""
    df = pd.read_sql_query(text(sql), engine, parse_dates=["ngay"])
    return df.drop_duplicates("pop", keep="last").drop(columns="thu_tu").reset_index(drop=True)


@nho(NHOM, 60)
def lich_su_nap() -> list[dict]:
    models.dam_bao_bang()
    df = pd.read_sql_query(text("SELECT id, loai, ten_file, nap_luc, nap_boi, so_dong, so_khop, tu, den FROM tt_nguon_nap ORDER BY id DESC LIMIT 60"), engine)
    return df.to_dict("records")


# ------------------------------------------------------------------ xét năng lực
def _viec_theo(viec: pd.DataFrame, cot: str, c: dict) -> tuple[dict, date | None]:
    """{địa bàn: số việc kỹ thuật trong cửa sổ} và ngày số kỹ thuật. Mỗi loại báo cáo lấy cửa sổ theo ngày mới nhất của CHÍNH nó (nạp riêng nên lệch ngày);
    ngày số là của loại CŨ NHẤT, để một file mới không làm file cũ trông như còn mới."""
    if viec.empty:
        return {}, None
    cuoi = viec.groupby("loai").ngay.transform("max")
    gan = viec[(viec.loai == "ton") | (viec.ngay > cuoi - timedelta(days=c["ngay"]))]
    gan = gan[gan[cot] != ""]
    ra = {}
    for k, g in gan.groupby(cot):
        tk = g[(g.loai == "trien_khai") & g.dung_hen.notna()]
        ra[k] = {"su_co": int(g.loai.isin(SU_CO).sum()), "ton": int((g.loai == "ton").sum()), "viec": len(tk),
                 "dung_hen": tk.dung_hen.mean() * 100 if len(tk) >= c["viec_toi_thieu"] else None, "ktv": int(g.ktv[(g.loai != "ton") & (g.ktv != "")].nunique())}
    return ra, viec.groupby("loai").ngay.max().min().date()


def _khu_co_so(df: pd.DataFrame, theo: dict, cap: str, c: dict) -> tuple[dict, set]:
    """({địa bàn: khu}, các khu mà báo cáo kỹ thuật có phủ tới). Khu gần như không có việc nào (file chỉ xuất tỉnh kia) thì coi là CHƯA CÓ SỐ, không phải "không có sự cố"."""
    cot = df.phuong.map(dv.khoa) if cap == "phuong" else df["pop"]
    khu_cua = dict(zip(cot, df.khu))
    dem: dict = {}
    for k, x in theo.items():
        if k in khu_cua:
            dem[khu_cua[k]] = dem.get(khu_cua[k], 0) + x["su_co"] + x["ton"] + x["viec"]
    return khu_cua, {k for k, n in dem.items() if n >= c["viec_toi_thieu"]}


def _co_loai(viec: pd.DataFrame) -> set:
    return set(viec.loai.unique()) if len(viec) else set()


def mau_so(df: pd.DataFrame, dvkh: dict | None, cap: str) -> dict:
    """{địa bàn: (số khách, loại mẫu số "kh" | "hd")}. `df` = `dia_ban.doc`; khoá phường theo `nguon_dvkh.khoa`."""
    cot = df.phuong.map(dv.khoa) if cap == "phuong" else df["pop"]
    online = cot[df.online & (cot != "")].value_counts()
    ra = {k: (int(v), "hd") for k, v in online.items()}
    if cap == "phuong":
        for k, x in (dvkh or {}).get("phuong", {}).items():
            if x["kh"]:
                ra[k] = (int(x["kh"]), "kh")
    return ra


def _muc_chung(ds: dict, mau: dict, cot: str) -> dict:
    """Mức trên 1.000 khách của từng nhóm mẫu số, tính trên tổng mọi địa bàn có khách (nơi không có việc nào tính 0)."""
    tong = {"kh": [0, 0], "hd": [0, 0]}
    for k, (n, kieu) in mau.items():
        tong[kieu][0] += ds.get(k, {}).get(cot, 0)
        tong[kieu][1] += n
    return {kieu: (t * 1000 / n if n else None) for kieu, (t, n) in tong.items()}


def _le(v: float) -> str:
    return f"{v:.1f}".replace(".", ",")


def xet_ky_thuat(x: dict | None, n: int | None, tb_su_co: float | None, tb_ton: float | None, c: dict) -> dict:
    """{qua_tai: bool, ly_do: [..], su_co, ton, dung_hen, ktv, su_co_ty, ton_ty} của một địa bàn."""
    x = x or {"su_co": 0, "ton": 0, "viec": 0, "dung_hen": None, "ktv": 0}
    ra = {**x, "su_co_ty": x["su_co"] * 1000 / n if n else None, "ton_ty": x["ton"] * 1000 / n if n else None, "ly_do": []}
    for cot, tb, nhan in (("su_co", tb_su_co, "Sự cố"), ("ton", tb_ton, "Hợp đồng tồn triển khai")):
        ty = ra[f"{cot}_ty"]
        if x[cot] >= c["su_co_toi_thieu"] and ty and tb and ty >= c["gap_muc_chung"] * tb:
            ra["ly_do"].append(f"{nhan} {x[cot]} việc, gấp {_le(ty / tb)} lần mức chung.")          # không ghi tỷ lệ: câu này Trưởng phòng cũng đọc
    if x["dung_hen"] is not None and x["dung_hen"] < c["dung_hen_toi_thieu"]:
        ra["ly_do"].append(f"Đúng hẹn triển khai {x['dung_hen']:.0f}% ({x['viec']} việc), dưới {c['dung_hen_toi_thieu']}%.")
    ra["qua_tai"] = bool(ra["ly_do"])
    return ra


def xet_port(tong: int | None, trong: int | None, c: dict) -> dict | None:
    if not tong:
        return None
    ty = trong * 100 / tong
    muc = "het" if ty < c["port_het"] else "it" if ty < c["port_it"] else "con"
    return {"tong": int(tong), "trong": int(trong), "ty": ty, "muc": muc}


def _trang_thai(kt: dict | None, port: dict | None, kt_moi: bool, port_moi: bool) -> str:
    if kt and kt["qua_tai"]:
        return "qua_tai"
    if port and port["muc"] == "het":
        return "het_port"
    if port and port["muc"] == "it":
        return "port_it"
    return "du" if kt and port and kt_moi and port_moi else "chua_du"


def port_theo(port: pd.DataFrame, df: pd.DataFrame, cap: str) -> dict:
    """{địa bàn: (tổng, trống)} gộp theo POP. Phường nhận port của các POP mà phần lớn hợp đồng của POP nằm trong phường đó."""
    if port.empty:
        return {}
    p = port.copy()
    if cap == "phuong":
        x = df[(df["pop"] != "") & (df.phuong != "")]
        chinh = x.assign(k=x.phuong.map(dv.khoa)).groupby("pop").k.agg(lambda s: s.value_counts().index[0]) if len(x) else {}
        p["pop"] = p["pop"].map(chinh)
        p = p.dropna(subset=["pop"])
    g = p.groupby("pop")[["tong", "trong"]].sum()
    return {k: (int(r.tong), int(r.trong)) for k, r in g.iterrows()}


def tinh(df: pd.DataFrame, viec: pd.DataFrame, port: pd.DataFrame, dvkh: dict | None, cap: str, nay: date, c: dict, ranh: dict | None = None) -> dict:
    """Hàm thuần. {"o": {địa bàn: {kt, port, tt, nhan}}, "kt_den", "port_den", "kt_cu", "port_cu", "loai"}; khoá phường theo `nguon_dvkh.khoa`, POP theo mã.
    `ranh` = `ban_do_nhiet.port_phuong` (cấp phường): chỉ nơi đủ số mới có port."""
    theo, kt_den = _viec_theo(viec, cap, c)
    mau = mau_so(df, dvkh, cap)
    tb_sc, tb_ton = _muc_chung(theo, mau, "su_co"), _muc_chung(theo, mau, "ton")
    pt = port_theo(port, df, cap) if ranh is None else {k: (x["tong"], x["trong"]) for k, x in ranh.items() if x["du"]}
    port_den = port.ngay.max().date() if len(port) else None
    moi = lambda d: d is not None and (nay - d).days <= c["cu_sau_ngay"]                    # noqa: E731
    khu_cua, phu = _khu_co_so(df, theo, cap, c)
    co_su_co = bool(_co_loai(viec) & set(SU_CO))                                            # chưa có báo cáo sự cố thì chưa được ghi "Đủ điều kiện"
    o = {}
    for k in set(mau) | set(theo) | set(pt):
        n, kieu = mau.get(k, (None, "hd"))
        kt = xet_ky_thuat(theo.get(k), n, tb_sc.get(kieu), tb_ton.get(kieu), c) if k in theo or khu_cua.get(k) in phu else None
        if kt:
            kt["mau"] = MAU_KHACH if kieu == "kh" else "hợp đồng online 6 tháng"
        p = xet_port(*pt.get(k, (None, None)), c)
        tt = _trang_thai(kt, p, moi(kt_den) and co_su_co, moi(port_den))
        o[k] = {"kt": kt, "port": p, "tt": tt, "nhan": NHAN[tt]}
    return {"o": o, "kt_den": kt_den, "port_den": port_den, "kt_cu": kt_den is not None and not moi(kt_den), "port_cu": port_den is not None and not moi(port_den),
            "loai": _co_loai(viec)}


@nho(NHOM, 120)
def bang(den: date, nay: date, cap: str) -> dict | None:
    """Năng lực của mọi địa bàn cấp `cap`; None khi chưa nạp file nào của Kỹ thuật lẫn port."""
    viec, port = doc_viec(), doc_port_moi()
    if viec.empty and port.empty:
        return None
    df, ranh = db.doc(den), None
    if cap == "phuong":
        from app.thi_truong import ban_do_nhiet as nhiet          # nạp trong hàm: module đó dùng nang_luc
        ranh = nhiet.port_phuong(df)
    return tinh(df, viec, port, dv.bang(nay), cap, nay, cai(), ranh)


def cua(kq: dict | None, cap: str, ten: str) -> dict | None:
    return (kq or {}).get("o", {}).get(dv.khoa(ten) if cap == "phuong" else ten)


def chu_moc(kq: dict | None) -> str:
    if kq is None:
        return "Chưa nạp file Kỹ thuật và port hạ tầng."
    ngay = lambda d, cu: "chưa có" if d is None else f"tới {d:%d/%m/%Y}" + (" (số cũ)" if cu else "")        # noqa: E731
    thieu = [doc_nguon.TEN_LOAI[k].lower() for k in doc_nguon.TEN_LOAI if k not in kq["loai"]] if kq["loai"] else []
    return f"Kỹ thuật: {ngay(kq['kt_den'], kq['kt_cu'])}" + (f", chưa có {', '.join(thieu)}" if thieu else "") + f". Port: {ngay(kq['port_den'], kq['port_cu'])}."
