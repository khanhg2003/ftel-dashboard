"""Hồ sơ địa bàn (phường / xã và POP) từ hợp đồng Internet của Đà Nẵng và Quảng Nam, giai đoạn 1 nâng cấp "Đi thị trường" (CEO chốt 05/12/2026).

Khu vực theo CN QUẢN LÝ (DNG_01, DNG_02 = Đà Nẵng; QNM = Quảng Nam); phường lấy ở cột Quận/Huyện; POP là 7 ký tự đầu "Thông số tập điểm" (DNGP123, QNMP044).
Điểm "Tiềm năng" lấy theo bản "AI Thị trường 2027" CEO đưa: 60% số hợp đồng đã online trong lứa so với địa bàn dẫn đầu, 25% tỷ lệ online, 15% đà tăng
(online thực tế của 2 tháng đã khép gần nhất so 2 tháng trước đó; thiếu thì quy đổi hai phần kia về 100). Địa bàn dưới mẫu tối thiểu thì không chấm.
Điểm "Cần đi" là điểm phường đang có (`diem_phuong`, chỉ Đà Nẵng). Không đọc tên khách hàng.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import text

from app.bo_nho import nho
from app.db import engine
from app.org import phong_all
from app.phan_tich import ten_xa
from app.thi_truong import nguon_dvkh

KHU = {"DNG": ("DNG_01", "DNG_02"), "QNM": ("QNM",)}
TEN_KHU = {"DNG": "Đà Nẵng", "QNM": "Quảng Nam"}
CAP = {"phuong": "Phường / xã", "pop": "POP"}
SO_THANG = 6                     # tháng đang chạy và 5 tháng trước đó
MAU_TOI_THIEU, MAU_MOI_THANG = 20, 5
DA_TANG_TOI_THIEU = 10           # online của 2 tháng trước đó dưới chừng này thì không tính đà tăng
_POP = re.compile(r"^((?:DNG|QNM)[A-Z]\d{3})(?!\d)")
_CO_DAU = ("An Hải|An Khê|An Thắng|Bà Nà|Bàn Thạch|Cẩm Lệ|Chiên Đàn|Đại Lộc|Điện Bàn|Điện Bàn Bắc|Điện Bàn Đông|Điện Bàn Tây|Đồng Dương|Duy Nghĩa|Duy Xuyên|Gò Nổi|"
           "Hà Nha|Hải Châu|Hải Vân|Hòa Cường|Hòa Khánh|Hòa Tiến|Hòa Vang|Hòa Xuân|Hội An|Hội An Đông|Hội An Tây|Hoàng Sa|Hương Trà|Liên Chiểu|Nam Phước|Ngũ Hành Sơn|"
           "Núi Thành|Phú Ninh|Phú Thuận|Quảng Phú|Quế Phước|Quế Sơn|Quế Sơn Trung|Sơn Trà|Tam Anh|Tam Kỳ|Tam Mỹ|Tam Xuân|Tây Hồ|Thăng An|Thăng Bình|Thăng Điền|"
           "Thăng Phú|Thăng Trường|Thanh Khê|Thu Bồn|Thượng Đức|Tiên Phước|Việt An|Vu Gia|Xuân Phú")


def _bo_dau(s: str) -> str:
    s = s.replace("Đ", "D").replace("đ", "d")
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn").lower()


_TEN_DAU = {_bo_dau(t): t for t in _CO_DAU.split("|")}


def ten_dep(phuong: str) -> str:
    """"Phường Hai Chau" (file không dấu) -> "Phường Hải Châu"; tên lạ giữ nguyên. Chỉ để HIỂN THỊ, khoá vẫn là `ten_xa`."""
    for dau in ("Phường ", "Xã ", "Thị trấn ", "Đặc khu "):
        if phuong.startswith(dau):
            return dau + _TEN_DAU.get(_bo_dau(phuong[len(dau):]), phuong[len(dau):])
    return phuong


def ten_phong() -> dict[str, str]:
    """{mã phòng: tên hiển thị} (vd DAILOC -> Đại Lộc)."""
    return {p["code"]: p["ten"] for p in phong_all()}


def ma_pop(v) -> str:
    m = _POP.match(str(v or "").strip().upper())
    return m.group(1) if m else ""


# ------------------------------------------------------------------ đọc dữ liệu
def _tham_so(**them) -> dict:
    ma = [c for ds in KHU.values() for c in ds]
    return {**{f"c{i}": c for i, c in enumerate(ma)}, **them}


_DK = "cn_quan_ly IN (:c0, :c1, :c2)"


@nho("so_lieu")
def ngay_cuoi(hom_nay: date) -> date | None:
    """Ngày tạo hợp đồng mới nhất đã trọn ngày (bỏ hôm nay vì số còn đang vào)."""
    with engine.connect() as c:
        v = c.execute(text(f"SELECT MAX(ngay_tao_hd) FROM fact_internet WHERE {_DK} AND ngay_tao_hd < :nay"), _tham_so(nay=hom_nay.isoformat())).scalar()
    return pd.to_datetime(v).date() if v else None


def tu_ngay(den: date) -> date:
    """Ngày đầu của khung `SO_THANG` tháng kết thúc ở tháng của `den`."""
    thang = den.year * 12 + den.month - 1 - (SO_THANG - 1)
    return date(thang // 12, thang % 12 + 1, 1)


@nho("so_lieu", 300)
def doc(den: date) -> pd.DataFrame:
    """Mỗi dòng một hợp đồng của Đà Nẵng và Quảng Nam có ngày tạo hoặc ngày online trong khung: khu, phuong, pop, phong, ngay_tao, ngay_online, online (đã online tới `den`),
    huy (huỷ trước khi online). Không có dữ liệu khách."""
    tu = tu_ngay(den)
    sql = text(f"""SELECT cn_quan_ly, quan_huyen, tap_diem, phong_code, ngay_tao_hd, ngay_online, ngay_huy FROM fact_internet
                   WHERE {_DK} AND ((ngay_tao_hd >= :tu AND ngay_tao_hd <= :den) OR (ngay_online >= :tu AND ngay_online <= :den))""")
    df = pd.read_sql_query(sql, engine, params=_tham_so(tu=tu.isoformat(), den=den.isoformat()))
    return chuan_hoa(df, tu, den)


def chuan_hoa(df: pd.DataFrame, tu: date, den: date) -> pd.DataFrame:
    """Hàm thuần: dòng thô của file -> dòng địa bàn."""
    ve = {c: k for k, ds in KHU.items() for c in ds}
    ra = pd.DataFrame({"khu": df.cn_quan_ly.map(ve),
                       "phuong": [ten_xa(x) for x in df.quan_huyen], "pop": [ma_pop(x) for x in df.tap_diem], "phong": df.phong_code.fillna("")})
    tao, onl = pd.to_datetime(df.ngay_tao_hd, errors="coerce"), pd.to_datetime(df.ngay_online, errors="coerce")
    trong = lambda s: s.where((s >= pd.Timestamp(tu)) & (s <= pd.Timestamp(den)))          # noqa: E731
    ra["ngay_tao"], ra["ngay_online"] = trong(tao).values, trong(onl).values
    ra["online"] = ((onl.notna()) & (onl <= pd.Timestamp(den))).values
    ra["huy"] = (onl.isna() & pd.to_datetime(df.ngay_huy, errors="coerce").notna()).values
    ra["thang_tao"], ra["thang_online"] = ra.ngay_tao.dt.strftime("%Y-%m"), ra.ngay_online.dt.strftime("%Y-%m")
    ra.loc[ra.phuong == "Không rõ", "phuong"] = ""
    return ra[ra.khu.notna()].reset_index(drop=True)


# ------------------------------------------------------------------ tổng quan
def cac_thang(df: pd.DataFrame) -> list[str]:
    return sorted(set(df.thang_tao.dropna()) | set(df.thang_online.dropna()))


def _loc_khu(df: pd.DataFrame, khu: str) -> pd.DataFrame:
    return df[df.khu == khu] if khu else df


def _trong_ky(cot: pd.Series, thang: str) -> pd.Series:
    return cot == thang if thang else cot.notna()


def tom_tat(df: pd.DataFrame, khu: str, thang: str) -> dict:
    d = _loc_khu(df, khu)
    tao, onl = d[_trong_ky(d.thang_tao, thang)], d[_trong_ky(d.thang_online, thang)]
    n = len(tao)
    return {"tao": n, "online": len(onl), "online_lua": int(tao.online.sum()), "huy": int(tao.huy.sum()), "ty_le": tao.online.mean() * 100 if n else None,
            "co_pop": (tao["pop"] != "").mean() * 100 if n else None, "so_pop": tao.loc[tao["pop"] != "", "pop"].nunique(),
            "so_phuong": tao.loc[tao.phuong != "", ["khu", "phuong"]].drop_duplicates().shape[0]}


def theo_thang(df: pd.DataFrame, khu: str) -> list[dict]:
    d = _loc_khu(df, khu)
    tao, onl = d.thang_tao.value_counts(), d.thang_online.value_counts()
    return [{"thang": t, "tao": int(tao.get(t, 0)), "online": int(onl.get(t, 0))} for t in cac_thang(d)]


# ------------------------------------------------------------------ bảng xếp hạng địa bàn
def _hai_cap_thang(d: pd.DataFrame, thang: str, den: date) -> tuple[list[str], list[str]]:
    """(2 tháng đã khép gần nhất, 2 tháng trước đó); tháng đang chạy không tính."""
    dang_chay = f"{den:%Y-%m}" if (den + timedelta(days=1)).month == den.month else ""
    ds = [t for t in sorted(set(d.thang_online.dropna())) if t != dang_chay and (not thang or t <= thang)]
    return ds[-2:], ds[-4:-2]


def _pho_bien(d: pd.DataFrame, khoa: list[str], cot: str) -> dict:
    """Giá trị `cot` hay gặp nhất của mỗi nhóm."""
    x = d[d[cot] != ""]
    if x.empty:
        return {}
    dem = x.groupby(khoa + [cot]).size().sort_values(ascending=False).reset_index()
    return {tuple(r[:len(khoa)]): r[len(khoa)] for r in dem.drop_duplicates(khoa)[khoa + [cot]].itertuples(index=False, name=None)}


def bang(df: pd.DataFrame, cap: str, khu: str, thang: str, den: date) -> list[dict]:
    """Các địa bàn của cấp `cap` ("phuong" | "pop"), xếp theo điểm Tiềm năng rồi số hợp đồng."""
    d = _loc_khu(df, khu)
    d = d[d[cap] != ""]
    if d.empty:
        return []
    khoa = ["khu", cap]
    tao, onl = d[_trong_ky(d.thang_tao, thang)], d[_trong_ky(d.thang_online, thang)]
    gan, truoc = _hai_cap_thang(d, thang, den)
    g = pd.DataFrame({"tao": tao.groupby(khoa).size(), "online_lua": tao.groupby(khoa).online.sum(), "huy": tao.groupby(khoa).huy.sum(),
                      "online": onl.groupby(khoa).size(), "gan": d[d.thang_online.isin(gan)].groupby(khoa).size(),
                      "truoc": d[d.thang_online.isin(truoc)].groupby(khoa).size()}).fillna(0).astype(int)
    thang_co = pd.concat([tao[khoa + ["thang_tao"]].rename(columns={"thang_tao": "t"}), onl[khoa + ["thang_online"]].rename(columns={"thang_online": "t"})])
    g["so_thang"] = thang_co.drop_duplicates().groupby(khoa).size()
    g = g[(g.tao > 0) | (g.online > 0)]
    doi_ung = "pop" if cap == "phuong" else "phuong"
    chinh, so_du = _pho_bien(tao, khoa, doi_ung), tao[tao[doi_ung] != ""].groupby(khoa)[doi_ung].nunique()
    ten = ten_phong()
    phong = {k: ten.get(v, v) for k, v in _pho_bien(tao, khoa, "phong").items()}
    du_mau = (g.tao >= g.so_thang.fillna(0).map(lambda n: max(MAU_TOI_THIEU, MAU_MOI_THANG * n)))
    dan_dau = max(1, int(g.loc[du_mau, "online_lua"].max()) if du_mau.any() else 1)
    ra = [_dong(r, k, cap, bool(du_mau[k]), dan_dau, len(gan) == 2 and len(truoc) == 2, chinh.get(k, ""), int(so_du.get(k, 0)), phong.get(k, "")) for k, r in g.iterrows()]
    ra.sort(key=lambda x: (x["diem"] is None, -(x["diem"] or 0), -x["tao"], x["ten"]))
    for i, x in enumerate(ra):
        x["hang"] = i + 1 if x["diem"] is not None else None
    return ra


def _dong(r, k: tuple, cap: str, du_mau: bool, dan_dau: int, co_hai_cap: bool, chinh: str, so_du: int, phong: str) -> dict:
    khu, ten = k
    ty_le = r.online_lua / r.tao if r.tao else None
    da_tang = (r.gan - r.truoc) / r.truoc if co_hai_cap and r.truoc >= DA_TANG_TOI_THIEU else None
    diem = None
    if du_mau and ty_le is not None:
        da = None if da_tang is None else max(0.0, min(1.0, da_tang + 0.5))
        diem = int((60 * r.online_lua / dan_dau + 25 * ty_le + (0 if da is None else 15 * da)) * (100 / 85 if da is None else 1) + 0.5)
    return {"khoa": f"{khu}|{ten}", "khu": khu, "khu_ten": TEN_KHU[khu], "ten": ten, "nhan": ten_dep(ten) if cap == "phuong" else ten, "diem": diem,
            "tao": int(r.tao), "online": int(r.online), "online_lua": int(r.online_lua), "huy": int(r.huy),
            "ty_le": None if ty_le is None else round(ty_le * 100, 1), "da_tang": None if da_tang is None else round(da_tang * 100, 1),
            "doi_ung": ten_dep(chinh) if cap == "pop" else chinh, "so_doi_ung": so_du, "phong_chinh": phong}


def chi_tiet(df: pd.DataFrame, cap: str, khu: str, ten: str, den: date) -> dict | None:
    """Một địa bàn: dòng toàn kỳ, số từng tháng, địa bàn đối ứng (POP của phường hoặc phường của POP) và phòng bán trong 90 ngày."""
    dong = next((x for x in bang(df, cap, khu, "", den) if x["ten"] == ten), None)
    if dong is None:
        return None
    d = df[(df.khu == khu) & (df[cap] == ten)]
    gan = d[d.ngay_tao > pd.Timestamp(den - timedelta(days=90))]
    doi_ung = "pop" if cap == "phuong" else "phuong"
    nhom = lambda cot: [(ten_dep(k) if cot == "phuong" else k, int(r.tao), int(r.online))                          # noqa: E731
                        for k, r in gan[gan[cot] != ""].groupby(cot).online.agg(tao="size", online="sum").sort_values("tao", ascending=False).head(8).iterrows()]
    ten = ten_phong()
    return {"dong": dong, "thang": theo_thang(d, ""), "doi_ung": nhom(doi_ung), "phong": [(ten.get(p, p), tao, onl) for p, tao, onl in nhom("phong")]}


CHI_SO_SO_SANH = (("tao", "Hợp đồng tạo", ""), ("online", "Online trong kỳ", ""), ("online_lua", "Đã online trong số hợp đồng tạo", ""),
                  ("ty_le", "Tỷ lệ online", "%"), ("huy", "Huỷ trước khi online", ""), ("da_tang", "Đà tăng online", "%"), ("diem", "Điểm tiềm năng", ""))


def so_sanh(rows: list[dict], a: str, b: str) -> list[dict]:
    theo = {x["khoa"]: x for x in rows}
    x, y = theo.get(a), theo.get(b)
    if not x or not y:
        return []
    return [{"chi_so": nhan, "don_vi": dv, "a": x[k], "b": y[k], "chenh": None if x[k] is None or y[k] is None else round(x[k] - y[k], 1)} for k, nhan, dv in CHI_SO_SO_SANH]


# ------------------------------------------------------------------ nguồn dữ liệu
def _hoi(sql: str):
    try:
        with engine.connect() as c:
            return c.execute(text(sql)).first()
    except Exception:                                        # bảng chưa được tạo ở máy này
        return None


def _dong_dvkh(kq: dict | None) -> dict:
    ten = "Dịch vụ khách hàng: yêu cầu, rời mạng, công nợ"
    if kq is None:
        return {"nguon": ten, "trang_thai": "Chưa có", "den": "–", "ghi_chu": "Nạp file DVKH ở khối Dịch vụ khách hàng."}
    cuoi = max(v[1] if isinstance(v, tuple) else v for v in kq["moc"].values() if v)
    so = sum(1 for x in kq["phuong"].values() if x["diem"] is not None)
    return {"nguon": ten, "trang_thai": "Đang dùng, số cũ" if kq["cu"] else "Đang dùng", "den": f"{cuoi:%d/%m/%Y}", "ghi_chu": nguon_dvkh.chu_moc(kq) + f" Chấm được {so} phường."}


def nguon(nay: date) -> list[dict]:
    """Tình trạng từng nguồn của bức tranh địa bàn, kèm giai đoạn đưa vào đề xuất."""
    den = ngay_cuoi(nay)
    t = tom_tat(doc(den), "", "") if den else None
    di = _hoi("SELECT (SELECT COUNT(*) FROM tt_buoi), (SELECT COUNT(*) FROM tt_diem)")
    kq = nguon_dvkh.bang(nay)
    ngay = lambda v: f"{pd.to_datetime(v):%d/%m/%Y}" if v else "–"                      # noqa: E731
    return [
        {"nguon": "Kinh doanh: hợp đồng Internet", "trang_thai": "Đang dùng" if t else "Chưa có", "den": ngay(den),
         "ghi_chu": f"{t['tao']:,} hợp đồng tạo trong {SO_THANG} tháng, {t['co_pop']:.0f}% có mã POP.".replace(",", ".") if t else ""},
        {"nguon": "Lịch sử đi thị trường", "trang_thai": "Đang ghi trong app" if di and di[0] else "Chưa có", "den": "–",
         "ghi_chu": f"{di[0]} buổi đăng ký, {di[1]} điểm ghi. File lịch sử cũ: chờ nạp." if di else "Chờ file lịch sử."},
        _dong_dvkh(kq),
        {"nguon": "Kỹ thuật: sự cố, checklist, nhân lực", "trang_thai": "Giai đoạn 3", "den": "–", "ghi_chu": "Chưa có file của Đà Nẵng, Quảng Nam."},
        {"nguon": "Hạ tầng: port theo POP", "trang_thai": "Giai đoạn 3", "den": "–", "ghi_chu": "Chưa có. Cần báo cáo port, hoặc map.fpt.net sau khi được đơn vị quản lý cho phép."},
    ]
