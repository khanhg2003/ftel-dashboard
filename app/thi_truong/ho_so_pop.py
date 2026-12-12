"""Hồ sơ một POP (CEO 10/12/2026: mỗi POP phải có số chi tiết nhất của các khối để biết khu đó thế nào và đi thì làm gì).

Gom số CÓ THẬT theo POP: Kinh doanh (hợp đồng Internet của Đà Nẵng + Quảng Nam), Chăm sóc khách (rời mạng theo POP kèm lý do, yêu cầu / khiếu nại ghép qua số hợp đồng),
Kỹ thuật (thời gian từ tạo hợp đồng tới online; phiếu Kỹ thuật nếu đã nạp), Hạ tầng (port theo hộp cáp), Đối thủ (nhật ký thị trường của phường chính).
Khối nào chưa có số thì ghi vào `thieu`, không đoán. Không đọc tên khách hàng. Việc cần làm rút từ hồ sơ nằm ở `goi_y_pop.py`.

"Bán" ở đây là hợp đồng tạo mới KHÔNG tính hợp đồng huỷ trước khi lắp: file chỉ giữ hợp đồng huỷ từ tháng 7/2026 (đủ từ tháng 9), nếu đếm cả thì 90 ngày gần đây
luôn "tăng" so với 90 ngày trước. Hợp đồng huỷ trước khi lắp được nêu thành một chỉ số riêng.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pandas as pd
from sqlalchemy import text

from app.bo_nho import nho
from app.db import engine
from app.phan_tich import ten_xa
from app.thi_truong import diem_den, ha_tang, khach_moi, nang_luc, nhat_ky, roi_pop, ty_le_phu
from app.thi_truong import diem_phuong as dp
from app.thi_truong import dia_ban as db
from app.thi_truong import nguon_dvkh as dv
from app.thi_truong.nhat_ky_mau import NHA_MANG

NGAY = 90                    # khung so sánh: 90 ngày gần nhất so với 90 ngày trước đó
NGAY_LICH_SU = 400           # đọc hợp đồng đủ 13 tháng
CHO_QUA_NGAY = 7             # chưa online sau ngần này ngày là đang chờ lắp
CHAM_NGAY = 3                # lắp quá ngần này ngày tính là chậm
NHAT_KY_NGAY = 180
SR_DU_NGAY = 300             # yêu cầu của khách ngắn hơn ngần này ngày thì ghi là còn thiếu
PHI_THEO_NGHIN = 10_000      # phí hòa mạng nhỏ hơn mức này là file ghi theo nghìn đồng
GIA_NGAY = 30                # giá và phí hòa mạng chỉ lấy hợp đồng gần nhất: gộp 90 ngày là trộn giá cũ với giá mới (đổi từ 11/2026)
GIA_HAN_NGAY = 60            # trả trước hết hạn trong ngần này ngày tới thì nên ghé gia hạn
GIA_HAN_TU_THANG = 3         # trả trước ngắn hơn ngần này tháng coi như trả theo tháng
TRANG_THAI = (("Đã chấm dứt hợp đồng", "Đã chấm dứt"), ("Ngưng vì lý do thanh toán", "Ngưng vì chưa thanh toán"), ("Chủ thuê bao đi vắng", "Chủ đi vắng"))


@nho("so_lieu", 300)
def hop_dong(den_iso: str) -> pd.DataFrame:
    """Hợp đồng Internet quản lý ở Đà Nẵng + Quảng Nam, 13 tháng tới `den`; thêm cột pop, phuong, khu, tao, online, play, cam, vvip, huy_lap."""
    den = date.fromisoformat(den_iso)
    sql = text("""SELECT hop_dong, cn_quan_ly, cn_ban, tap_diem, quan_huyen, phong_code, nguon_ban, goi_dich_vu, ngay_tao_hd, ngay_online, ngay_huy,
                         so_thang_tra_truoc, tien_hoa_mang, tinh_trang, chinh_sach_ban, acc_norm
                  FROM fact_internet WHERE cn_quan_ly IN ('DNG_01', 'DNG_02', 'QNM') AND ngay_tao_hd >= :tu AND ngay_tao_hd <= :den""")
    with engine.connect() as c:
        df = pd.read_sql_query(sql, c, params={"tu": (den - timedelta(days=NGAY_LICH_SU)).isoformat(), "den": den_iso})
        play = {r[0] for r in c.execute(text("SELECT DISTINCT hop_dong FROM fact_fptplay"))}
        cam = {r[0] for r in c.execute(text("SELECT DISTINCT hop_dong FROM fact_camera"))}
        vvip = {r[0] for r in c.execute(text("SELECT DISTINCT hop_dong FROM fact_fptplay WHERE la_vvip"))}
    df["pop"] = [db.ma_pop(x) for x in df.tap_diem]
    df["phuong"] = [ten_xa(x) for x in df.quan_huyen]
    df["khu"] = ["QNM" if x == "QNM" else "DNG" for x in df.cn_quan_ly]
    for cot, goc in (("tao", "ngay_tao_hd"), ("online", "ngay_online"), ("huy", "ngay_huy")):
        df[cot] = pd.to_datetime(df[goc], errors="coerce")
    df["play"], df["cam"], df["vvip"] = df.hop_dong.isin(play), df.hop_dong.isin(cam), df.hop_dong.isin(vvip)
    df["huy_lap"] = df.huy.notna() & df.online.isna()
    return df


def _pct(tu, mau) -> float | None:
    return None if not mau else round(tu * 100 / mau, 1)


def _phan(s: pd.Series, toi_da: int) -> list[tuple[str, float]]:
    s = s.fillna("").astype(str).str.strip()
    s = s[s != ""]
    return [(str(k), _pct(v, len(s))) for k, v in s.value_counts().head(toi_da).items()]


def khung(df: pd.DataFrame, den: date) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(hợp đồng tạo trong 90 ngày tới `den`, hợp đồng tạo trong 90 ngày trước đó)."""
    d = pd.Timestamp(den)
    gan = df[(df.tao > d - pd.Timedelta(days=NGAY)) & (df.tao <= d)]
    truoc = df[(df.tao > d - pd.Timedelta(days=2 * NGAY)) & (df.tao <= d - pd.Timedelta(days=NGAY))]
    return gan, truoc


def ban_that(df: pd.DataFrame) -> pd.DataFrame:
    """Bỏ hợp đồng huỷ trước khi lắp (xem đầu module)."""
    return df[~df.huy_lap]


def kinh_doanh(x: pd.DataFrame, tat: pd.DataFrame, den: date, ten_phong: dict) -> dict:
    tao, tao_truoc = khung(x, den)
    gan, truoc = ban_that(tao), ban_that(tao_truoc)
    tao_chung = khung(tat, den)[0]
    chung = ban_that(tao_chung)
    ngoai = gan[~gan.cn_ban.fillna("").str.match("^(DNG|QNM)")]
    trong_cn = gan[gan.phong_code.fillna("").isin(set(ten_phong))]
    nam = ban_that(x[x.tao.dt.year == den.year])
    thang = nam.groupby(nam.tao.dt.month).size()
    sale = int(gan.acc_norm.fillna("").replace("", pd.NA).nunique())
    return {"ban_90": len(gan), "ban_truoc": len(truoc), "doi_pct": round((len(gan) - len(truoc)) * 100 / len(truoc)) if len(truoc) >= db.DA_TANG_TOI_THIEU else None,
            "tao_90": len(tao), "online_90": int(tao.online.notna().sum()), "huy_lap": int(tao.huy_lap.sum()),
            "huy_lap_pct": _pct(int(tao.huy_lap.sum()), len(tao)), "huy_lap_chung": _pct(int(tao_chung.huy_lap.sum()), len(tao_chung)),
            "sale": sale, "vvip_pct": _pct(int(gan.vvip.sum()), len(gan)), "vvip_chung": _pct(int(chung.vvip.sum()), len(chung)),
            **gia_dang_mua(gan[gan.tao > pd.Timestamp(den) - pd.Timedelta(days=GIA_NGAY)]),
            "phong": [(ten_phong.get(p, p), int(n)) for p, n in trong_cn.phong_code.value_counts().head(5).items()],
            "ngoai_pct": _pct(len(ngoai), len(gan)), "ngoai_so": len(ngoai), "ecom_so": int(ngoai.cn_ban.fillna("").str.endswith("ECOM").sum()),
            "kenh": _phan(gan.nguon_ban, 4), "goi": _phan(gan.goi_dich_vu, 3),
            **khach_moi.cua(x, den),
            "play_pct": _pct(int(gan.play.sum()), len(gan)), "play_chung": _pct(int(chung.play.sum()), len(chung)),
            "cam_pct": _pct(int(gan.cam.sum()), len(gan)), "cam_chung": _pct(int(chung.cam.sum()), len(chung)),
            "thang": [(m, int(thang.get(m, 0))) for m in range(1, den.month + 1)]}


def gia_dang_mua(gan: pd.DataFrame) -> dict:
    """Giá khách thật sự mua, đọc từ TÊN chính sách bán ("... 1170k/6T ...") vì cột cước trong file đang lẫn hai cỡ số; phí hòa mạng lấy cột "Tiền hòa mạng"."""
    ten = gan.chinh_sach_ban.fillna("").astype(str)
    so = r"(\d+(?:\.\d{1,2})?)\s*k"                                       # số có thể lẻ: "92.4k/1T"
    goi = ten.str.extract(rf"(?i){so}\s*/\s*(\d+)\s*T\b")
    theo_thang = ten.str.extract(rf"(?i){so}\s*/\s*T\b")[0]
    gia = pd.to_numeric(goi[0], errors="coerce") / pd.to_numeric(goi[1], errors="coerce").where(lambda s: s > 0)
    gia = (gia.fillna(pd.to_numeric(theo_thang, errors="coerce")).dropna() * 10).round().astype(int) * 100        # đồng, làm tròn tới 100 đ
    gia = gia.where(gia.isin([195_000, 205_000]), gia + 88_000)                                                  # giữ 195k, 205k; các gói còn lại +88k cho đúng giá thực tế
    phi = pd.to_numeric(gan.tien_hoa_mang, errors="coerce").dropna()
    phi = phi.where(phi >= PHI_THEO_NGHIN, phi * 1000).round().astype(int)               # file cũ ghi 300, file mới ghi 300000

    def top(s: pd.Series, n: int, duoi: str) -> list[tuple[str, float]]:
        return [(f"{k:,}".replace(",", ".") + duoi, _pct(v, len(s))) for k, v in s.value_counts().head(n).items()]

    return {"gia": top(gia, 5, " đ/tháng"), "phi": top(phi, 3, " đ")}


def sap_het_han(x: pd.DataFrame, den: date) -> dict:
    """Khách đang dùng có gói trả trước hết hạn trong `GIA_HAN_NGAY` ngày tới (ngày online + số tháng đã trả; chưa biết ai đã gia hạn)."""
    d = pd.Timestamp(den)
    y = x[x.online.notna() & (x.tinh_trang == "Bình thường") & (x.so_thang_tra_truoc >= GIA_HAN_TU_THANG)]
    het = []
    for m, g in y.groupby("so_thang_tra_truoc"):
        han = g.online + pd.DateOffset(months=int(m))
        het.append(g[(han > d) & (han <= d + pd.Timedelta(days=GIA_HAN_NGAY))])
    h = pd.concat(het) if het else y
    return {"so": len(h), "thang": [(int(m), int(n)) for m, n in h.so_thang_tra_truoc.value_counts().sort_index().items()],
            "phuong": [(db.ten_dep(str(k)), int(v)) for k, v in _phuong_theo_so(h).head(4).items()]}


def tinh_trang_khach(x: pd.DataFrame, tat: pd.DataFrame) -> dict | None:
    """Khách ĐÃ LẮP (13 tháng) hiện ra sao, so với toàn chi nhánh."""
    a, b = x[x.online.notna()], tat[tat.online.notna()]
    if a.empty:
        return None
    dong = []
    for ma, nhan in TRANG_THAI:
        so = int((a.tinh_trang == ma).sum())
        dong.append((nhan, so, _pct(so, len(a)), _pct(int((b.tinh_trang == ma).sum()), len(b))))
    return {"da_lap": len(a), "dong": dong}


@nho("so_lieu", 300)
def _sr_cd() -> pd.DataFrame:
    try:
        return pd.read_sql_query(text("SELECT so_hd, nhom_ct, ly_do_mat_kn, ngay_do FROM dv_sr_chu_dong"), engine)
    except Exception:                                                  # noqa: BLE001 - máy chưa có bảng dv_*: coi như chưa có nguồn
        return pd.DataFrame(columns=["so_hd", "nhom_ct", "ly_do_mat_kn", "ngay_do"])


def canh_bao_khach(x: pd.DataFrame) -> dict | None:
    """Dịch vụ khách hàng đã dò ra gì ở khách của POP (nguy cơ rời mạng, lý do mất kết nối, hạ tầng)."""
    sr = _sr_cd()
    if sr.empty:
        return None
    ngay = pd.to_datetime(sr.ngay_do, errors="coerce").dropna()
    y = sr[sr.so_hd.isin(set(x.hop_dong))]
    nhom = y.nhom_ct.fillna("").astype(str)
    mat = y.ly_do_mat_kn.fillna("").astype(str).str.strip()
    return {"nguy_co": int(y[nhom.str.contains(dv.NHOM_NGUY_CO)].so_hd.nunique()), "ha_tang": int(y[nhom.str.contains(dv.NHOM_HA_TANG)].so_hd.nunique()),
            "mat_kn": [(str(k), int(v)) for k, v in mat[mat != ""].value_counts().head(4).items()],
            "tu": ngay.min().date() if len(ngay) else None, "den": ngay.max().date() if len(ngay) else None}


@nho("so_lieu", 300)
def _diem_phuong(gio_iso: str) -> list[dict]:
    return (dp.bang_diem(datetime.fromisoformat(gio_iso)) or {}).get("phuong", [])


def lan_di_cua(phuong: str, now: datetime) -> dict | None:
    """Lần gần nhất có đội đi thị trường ở phường chính (None: phường không nằm trong bảng điểm phường)."""
    k = dv.khoa(phuong)
    ds = _diem_phuong(now.replace(minute=0, second=0, microsecond=0).isoformat())
    return next(({"so_ngay": p["so_ngay"], "phong": p["phong_cuoi"]} for p in ds if dv.khoa(db.ten_dep(p["phuong"])) == k), None)


def trien_khai(x: pd.DataFrame, tat: pd.DataFrame, den: date) -> dict:
    """Suy từ ngày tạo tới ngày online (chưa có phiếu Kỹ thuật thì đây là số gần nhất về khả năng lắp)."""
    def do(df: pd.DataFrame) -> tuple[float | None, float | None]:
        g = khung(df, den)[0]
        so = (g.online - g.tao).dt.days.dropna()
        return (float(so.median()), _pct(int((so > CHAM_NGAY).sum()), len(so))) if len(so) else (None, None)

    trung_vi, cham = do(x)
    gan = khung(x, den)[0]
    cho = gan[gan.online.isna() & gan.huy.isna() & (gan.tao <= pd.Timestamp(den) - pd.Timedelta(days=CHO_QUA_NGAY))]
    return {"trung_vi": trung_vi, "cham_pct": cham, "cham_chung": do(tat)[1], "cho": len(cho)}


def roi_kem_muc(pop: str, hop: pd.DataFrame) -> dict | None:
    """Rời mạng của POP kèm mức so sánh: lượt rời trên 100 port đang dùng (ước tính, vì file không có số thuê bao của POP)."""
    r = roi_pop.cua_pop(pop)
    if not r:
        return None
    df = roi_pop.doc()
    tong = df[(df.kieu == "thang") & (df.nam == r["nam"])].groupby("pop").so.sum()
    dung = (hop.groupby("pop").tong.sum() - hop.groupby("pop").trong.sum()) if len(hop) else pd.Series(dtype=float)
    chung = (tong * 100 / dung[dung > 0]).dropna()
    r["tren_100"] = round(float(chung[pop]), 1) if pop in chung.index else None
    r["tren_100_giua"] = round(float(chung.median()), 1) if len(chung) >= 5 else None
    return r


def _port(pop: str, hop: pd.DataFrame) -> dict | None:
    h = hop[hop["pop"] == pop] if len(hop) else hop
    if h.empty:
        return None
    return {"so_hop": len(h), "tong": int(h.tong.sum()), "trong": int(h.trong.sum()), "het": int((h.trong <= 0).sum()),
            "ngay": h.ngay.max().date(), "cum": diem_den.cum_hop(hop, "", pop, 4)}


@nho("so_lieu", 300)
def _sr() -> pd.DataFrame:
    try:
        return pd.read_sql_query(text("SELECT so_hd, loai_yc, nguyen_nhan_1, ngay_yc FROM dv_sr_bi_dong"), engine)
    except Exception:                                                  # noqa: BLE001 - máy chưa có bảng dv_*: coi như chưa có nguồn
        return pd.DataFrame(columns=["so_hd", "loai_yc", "nguyen_nhan_1", "ngay_yc"])


def yeu_cau_khach(x: pd.DataFrame) -> dict | None:
    """Yêu cầu của khách ghép về POP qua số hợp đồng (chỉ khách có hợp đồng trong 13 tháng đã nạp mới ghép được)."""
    sr = _sr()
    if sr.empty:
        return None
    ngay = pd.to_datetime(sr.ngay_yc, errors="coerce").dropna()
    y = sr[sr.so_hd.isin(set(x.hop_dong))]
    kn = y[y.loai_yc.fillna("").str.startswith("Khiếu nại")]
    return {"tong": len(y), "loai": [(str(k), int(v)) for k, v in y.loai_yc.value_counts().head(5).items()],
            "khieu_nai": len(kn), "nguyen_nhan": [(str(k), int(v)) for k, v in kn.nguyen_nhan_1.value_counts().head(4).items()],
            "tu": ngay.min().date() if len(ngay) else None, "den": ngay.max().date() if len(ngay) else None}


def _doi_thu(phuong: str, nay: date) -> dict | None:
    """Thị phần hộ đã hỏi tại phường chính (từ Nhật ký thị trường 180 ngày)."""
    k = dv.khoa(db.ten_dep(phuong))
    ds = [r for r in nhat_ky.ds(nay - timedelta(days=NHAT_KY_NGAY)) if r["trang_thai"] == "xong" and dv.khoa(db.ten_dep(ten_xa(r["phuong"]))) == k]
    tp = {nhan: sum(r[ma] or 0 for r in ds) for ma, nhan in NHA_MANG.items()}
    tong = sum(tp.values())
    return {"so_nk": len(ds), "ho": tong, "phan": [(n, round(v * 100 / tong)) for n, v in tp.items() if v]} if tong else None


def _thieu(h: dict) -> list[str]:
    ra = []
    if h["roi"] is None:
        ra.append("Rời mạng và lý do của POP này.")
    if h["port"] is None:
        ra.append("Port, hộp cáp của POP này.")
    y = h["yeu_cau"]
    if y is None or not y["tu"] or (y["den"] - y["tu"]).days < SR_DU_NGAY:
        co = f"mới có {(y['den'] - y['tu']).days + 1} ngày" if y and y["tu"] else "chưa có"
        ra.append(f"Khiếu nại, yêu cầu của khách đủ 12 tháng (hiện {co}).")
    if h["ky_thuat"] is None:
        ra.append("Phiếu triển khai, bảo trì và lực lượng kỹ thuật.")
    if h["doi_thu"] is None:
        ra.append("Thị phần đối thủ: chưa có ai hỏi hộ dân và ghi nhật ký ở phường này.")
    if not h.get("phu_phuong"):
        ra.append("Số khách đang dùng theo phường này (để biết FPT đang phủ bao nhiêu).")
    return ra


def _gan_phu(h: dict, phu: dict | None) -> None:
    """Tỷ lệ phủ của phường chính và của từng phường trong POP."""
    h["phu"], h["phu_phuong"] = phu, ty_le_phu.cua(phu, h["phuong"])
    for p in h["kd"]["cac_phuong"]:
        p["phu_pct"] = ty_le_phu.cua(phu, p["phuong"])


def ds_pop(den: date) -> list[tuple[str, str]]:
    """[(mã POP, "DNGP131 · Phường Thanh Khê")] cho ô tra cứu, POP nhiều hợp đồng trước."""
    df = hop_dong(den.isoformat())
    x = df[df["pop"] != ""]
    chinh = x.groupby("pop").phuong.agg(lambda s: s.value_counts().index[0] if (s != "").any() else "")
    return [(p, f"{p} · {db.ten_dep(chinh[p])}" if chinh[p] else p) for p in x["pop"].value_counts().index]


def _phuong_theo_so(x: pd.DataFrame) -> pd.Series:
    """Phường có hợp đồng của POP, nhiều trước."""
    return x.phuong[x.phuong != ""].value_counts()


def phuong_chinh(pop: str, now: datetime) -> str:
    den = db.ngay_cuoi(now.date())
    if den is None:
        return ""
    df = hop_dong(den.isoformat())
    ds = _phuong_theo_so(df[df["pop"] == pop])
    return str(ds.index[0]) if len(ds) else ""


def ho_so(pop: str, now: datetime, xem_dvkh: bool = False) -> dict | None:
    """`xem_dvkh`: yêu cầu / khiếu nại của khách chỉ Ban Giám đốc được xem (rời mạng theo POP thì trưởng phòng cũng xem)."""
    den = db.ngay_cuoi(now.date())
    if den is None:
        return None
    tat = hop_dong(den.isoformat())
    x = tat[tat["pop"] == pop]
    if x.empty:
        return None
    phuong = _phuong_theo_so(x)
    chinh = str(phuong.index[0]) if len(phuong) else ""
    hop = ha_tang.doc_hop()
    dvkh = dv.bang(now.date())
    d = dv.cua_phuong(dvkh, db.ten_dep(chinh)) if chinh and x.khu.iloc[0] == "DNG" else None
    nl = nang_luc.cua(nang_luc.bang(den, now.date(), "pop"), "pop", pop)
    kt = (nl or {}).get("kt")
    h = {"pop": pop, "den": den, "khu": db.TEN_KHU[x.khu.mode().iloc[0]], "phuong": db.ten_dep(chinh),
         "phuong_khac": [db.ten_dep(str(p)) for p, n in phuong.iloc[1:4].items() if n >= 10],
         "kd": kinh_doanh(x, tat, den, db.ten_phong()), "lap": trien_khai(x, tat, den), "roi": roi_kem_muc(pop, hop), "port": _port(pop, hop),
         "yeu_cau": yeu_cau_khach(x), "dvkh_phuong": d, "dvkh_cu": dvkh["tuoi"] if dvkh and dvkh["cu"] else None,
         "ky_thuat": {"nhan": nl["nhan"], "ly_do": kt["ly_do"]} if kt else None, "nang_luc": nl["tt"] if nl else None, "doi_thu": _doi_thu(chinh, now.date()) if chinh else None,
         "het_han": sap_het_han(x, den), "trang_thai": tinh_trang_khach(x, tat), "canh_bao": canh_bao_khach(x), "dvkh_chung": dvkh["tb"] if dvkh else None,
         "lan_di": lan_di_cua(db.ten_dep(chinh), now) if chinh else None}
    _gan_phu(h, ty_le_phu.tinh(dvkh) if xem_dvkh else None)          # số khách đang dùng là số DVKH
    h["thieu"] = _thieu(h)
    if not xem_dvkh:
        h.update(yeu_cau=None, canh_bao=None, dvkh_phuong=None, an_dvkh=True)
    return h
