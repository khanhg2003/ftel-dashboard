"""Điểm phường / xã để gợi ý nơi nên đi (Đợt 2, đề án CEO duyệt 29/11/2026). Công thức cố định, không dùng AI.

Số liệu: hợp đồng Internet TẠO MỚI có CN quản lý DNG_01 / DNG_02, BỎ hợp đồng có "Ngày hủy dịch vụ"; phường lấy ở cột Quận/Huyện.
Vì vậy KHÔNG so được với "bán" của Báo cáo Tổng, và cố ý tính cả hợp đồng sale chi nhánh khác bán vào.
- Bên ngoài bán vào (40): tỷ lệ hợp đồng 90 ngày có CN bán ngoài đơn vị nội bộ (`org.yml` → `ngoai_chi_nhanh.tien_to_noi_bo`), chia cho tỷ lệ của phường cao nhất.
  Khách đăng ký online (nguồn bán ĐKOL, đứng tên đơn vị ngoài) KHÔNG tính vào đây, chỉ hiện cột riêng.
- Sale mình giảm (30): hợp đồng do đơn vị nội bộ bán, 30 ngày gần nhất so 30 ngày trước đó; giảm từ 50% được tối đa.
- Lâu chưa đi (30): số ngày từ lần ĐÃ ĐI gần nhất (`luat.lan_di`, ô nằm trong khu có ghi phường) chia 30; chưa đi được tối đa.
Phường dưới 30 hợp đồng trong 90 ngày: "ít dữ liệu", không chấm và không làm mốc "cao nhất".
Ngày cuối kỳ = ngày tạo hợp đồng mới nhất ĐÃ TRỌN NGÀY (bỏ hôm nay vì số còn đang vào).
"""
from __future__ import annotations

import unicodedata
from datetime import date, datetime, timedelta

import pandas as pd
from sqlalchemy import text

from app.bo_nho import nho
from app.db import engine
from app.org import ma_ngoai_chi_nhanh, org_config
from app.phan_tich import ten_xa
from app.thi_truong import cai_dat, luat
from app.thi_truong.danh_muc import CN_QUAN_LY

SO_NGAY = 90
SO_NGAY_SO = 30
IT_DU_LIEU = 30
TOI_DA = {"ngoai": 40, "giam": 30, "lau": 30}
GIAM_DUOC_TOI_DA = 0.5
NGAY_CHUA_DI_TOI_DA = 30
NHIN_LAI_NGAY = 365
NGUON_ONLINE = "ĐKOL"
SO_DON_VI = 5
NGOAI_CU_SAU_NGAY = 14

_DK = "cn_quan_ly IN (:a, :b)"


def _tham_so(**them) -> dict:
    return {"a": CN_QUAN_LY[0], "b": CN_QUAN_LY[1], **them}


def _tron(x: float) -> int:
    return int(x + 0.5)


@nho("so_lieu")
def ngay_cuoi(hom_nay: date) -> date | None:
    with engine.connect() as c:
        v = c.execute(text(f"SELECT MAX(ngay_tao_hd) FROM fact_internet WHERE {_DK} AND ngay_tao_hd < :nay"), _tham_so(nay=hom_nay.isoformat())).scalar()
    return pd.to_datetime(v).date() if v else None


@nho("so_lieu", 300)
def doc_hop_dong(den: date) -> pd.DataFrame:
    """Số hợp đồng chưa huỷ theo (phường trong file, CN bán, nguồn bán, ngày tạo) của `SO_NGAY` ngày tới `den`. Không có dữ liệu khách."""
    sql = text(f"""SELECT quan_huyen, cn_ban, nguon_ban, ngay_tao_hd, COUNT(*) AS so FROM fact_internet
                   WHERE {_DK} AND ngay_tao_hd >= :tu AND ngay_tao_hd <= :den AND ngay_huy IS NULL
                   GROUP BY quan_huyen, cn_ban, nguon_ban, ngay_tao_hd""")
    df = pd.read_sql_query(sql, engine, params=_tham_so(tu=(den - timedelta(days=SO_NGAY - 1)).isoformat(), den=den.isoformat()))
    df["ngay_tao_hd"] = pd.to_datetime(df.ngay_tao_hd).dt.date
    return df


def lan_di_theo_phuong(nay: date, ch: dict | None = None) -> dict[str, dict]:
    """{tên phường: {ngay: lần đã đi gần nhất, phong: [phòng đi hôm đó]}}. Ô đi ngoài khu đã đăng ký không biết thuộc phường nào nên không tính."""
    ra: dict[str, dict] = {}
    for v in luat.lan_di(nay - timedelta(days=NHIN_LAI_NGAY), nay, ch or cai_dat.doc()):
        if not v["phuong"]:
            continue
        ten = ten_xa(v["phuong"])
        cu = ra.get(ten)
        if cu is None or v["ngay"] > cu["ngay"]:
            ra[ten] = {"ngay": v["ngay"], "phong": [v["phong"]]}
        elif v["ngay"] == cu["ngay"] and v["phong"] not in cu["phong"]:
            cu["phong"].append(v["phong"])
    return ra


def _gom(df: pd.DataFrame, den: date, noi_bo: tuple[str, ...]) -> pd.DataFrame:
    """Thêm các cột đếm cho từng dòng gộp."""
    d = df.assign(phuong=[ten_xa(x) for x in df.quan_huyen])
    cn = d.cn_ban.fillna("").str.strip()
    online = d.nguon_ban.fillna("").map(lambda x: unicodedata.normalize("NFC", x).strip().upper()) == NGUON_ONLINE
    noi = cn.str.startswith(noi_bo)
    moi = d.ngay_tao_hd > den - timedelta(days=SO_NGAY_SO)
    truoc = ~moi & (d.ngay_tao_hd > den - timedelta(days=2 * SO_NGAY_SO))
    d["ngoai"] = d.so.where((cn != "") & ~noi & ~online, 0)
    d["dkol"] = d.so.where(online, 0)
    d["minh_moi"] = d.so.where(noi & moi, 0)
    d["minh_truoc"] = d.so.where(noi & truoc, 0)
    d["don_vi"] = cn
    return d


def tinh(df: pd.DataFrame, lan: dict[str, dict], den: date, nay: date, noi_bo: tuple[str, ...]) -> dict:
    """Chấm điểm (hàm thuần, không đọc database). Trả {phuong: [dòng đã xếp hạng], khong_ro: số hợp đồng không rõ phường, cao_nhat: tỷ lệ bên ngoài cao nhất}."""
    if df.empty:
        return {"phuong": [], "khong_ro": 0, "cao_nhat": 0.0}
    d = _gom(df, den, noi_bo)
    khong_ro = int(d.loc[d.phuong == "Không rõ", "so"].sum())
    d = d[d.phuong != "Không rõ"]
    tong = d.groupby("phuong")[["so", "ngoai", "dkol", "minh_moi", "minh_truoc"]].sum()
    don_vi = d[d.ngoai > 0].groupby(["phuong", "don_vi"]).ngoai.sum().sort_values(ascending=False)
    cao_nhat = max((r.ngoai / r.so for r in tong.itertuples() if r.so >= IT_DU_LIEU), default=0.0)
    ra = []
    for r in tong.itertuples():
        ty_le, it = r.ngoai / r.so, r.so < IT_DU_LIEU
        giam = (r.minh_truoc - r.minh_moi) / r.minh_truoc if r.minh_truoc else 0.0
        di = lan.get(r.Index)
        so_ngay = max((nay - di["ngay"]).days, 0) if di else None
        d_ngoai = _tron(TOI_DA["ngoai"] * ty_le / cao_nhat) if cao_nhat and not it else None
        d_giam = None if it else _tron(TOI_DA["giam"] * min(max(giam, 0.0) / GIAM_DUOC_TOI_DA, 1.0))
        d_lau = None if it else TOI_DA["lau"] if so_ngay is None else _tron(TOI_DA["lau"] * min(so_ngay / NGAY_CHUA_DI_TOI_DA, 1.0))
        ra.append({"phuong": r.Index, "it_du_lieu": bool(it), "diem": None if it else (d_ngoai or 0) + d_giam + d_lau,
                   "d_ngoai": None if it else d_ngoai or 0, "d_giam": d_giam, "d_lau": d_lau,
                   "so_hd": int(r.so), "ngoai": int(r.ngoai), "ty_le_ngoai": round(ty_le * 100, 1),
                   "dkol": int(r.dkol), "ty_le_dkol": round(r.dkol / r.so * 100, 1),
                   "minh_moi": int(r.minh_moi), "minh_truoc": int(r.minh_truoc),
                   "thay_doi": round((r.minh_moi - r.minh_truoc) / r.minh_truoc * 100, 1) if r.minh_truoc else None,
                   "lan_cuoi": di["ngay"].isoformat() if di else None, "phong_cuoi": sorted(di["phong"]) if di else [], "so_ngay": so_ngay,
                   "don_vi_ngoai": [(cn, int(so)) for cn, so in don_vi.loc[r.Index].head(SO_DON_VI).items()] if r.ngoai else []})
    ra.sort(key=lambda x: (x["it_du_lieu"], -(x["diem"] or 0), -x["so_hd"], x["phuong"]))
    for i, x in enumerate(ra):
        x["hang"] = None if x["it_du_lieu"] else i + 1
    return {"phuong": ra, "khong_ro": khong_ro, "cao_nhat": round(cao_nhat * 100, 1)}


@nho("so_lieu")
def ngoai_den(den: date) -> date | None:
    """Ngày tạo mới nhất của hợp đồng chi nhánh khác bán hộ. File hằng ngày không có loại này, chỉ vài file nạp riêng."""
    with engine.connect() as c:
        v = c.execute(text(f"SELECT MAX(ngay_tao_hd) FROM fact_internet WHERE {_DK} AND phong_code = :ma AND ngay_tao_hd <= :den"),
                      _tham_so(ma=ma_ngoai_chi_nhanh(), den=den.isoformat())).scalar()
    return pd.to_datetime(v).date() if v else None


def canh_bao_ngoai(den: date, moi: date | None) -> str:
    """Câu cảnh báo khi phần "Bên ngoài bán vào" đang thiếu hợp đồng gần đây; rỗng khi số còn mới hoặc chưa từng có."""
    if moi is None or (den - moi).days <= NGOAI_CU_SAU_NGAY:
        return ""
    return f"Hợp đồng chi nhánh khác bán vào mới có tới {moi:%d/%m}: điểm Cần đi phần “Bên ngoài bán vào” đang thấp hơn thật."


def bang_diem(now: datetime) -> dict | None:
    """Bảng điểm tại thời điểm `now`, kèm các mốc ngày để ghi lên màn hình. None khi chưa có hợp đồng nào."""
    nay = now.date()
    den = ngay_cuoi(nay)
    if den is None:
        return None
    lan = lan_di_theo_phuong(nay)
    kq = tinh(doc_hop_dong(den), lan, den, nay, tuple(org_config()["fallback"]["ngoai_chi_nhanh"]["tien_to_noi_bo"]))
    return {**kq, "den": den, "canh_bao": canh_bao_ngoai(den, ngoai_den(den)), "tu": den - timedelta(days=SO_NGAY - 1), "moi_tu": den - timedelta(days=SO_NGAY_SO - 1),
            "truoc_tu": den - timedelta(days=2 * SO_NGAY_SO - 1), "truoc_den": den - timedelta(days=SO_NGAY_SO), "co_lich_su": bool(lan)}
