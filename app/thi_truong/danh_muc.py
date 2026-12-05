"""Danh sách sale của một phòng và các phường / xã của chi nhánh DNG (chỉ đọc dữ liệu có sẵn của app)."""
from __future__ import annotations

from datetime import date

import pandas as pd
from sqlalchemy import text

from app.bo_nho import nho
from app.db import engine
from app.phan_tich import ten_xa
from app.thi_truong.dia_ban import ten_dep

CN_QUAN_LY = ("DNG_01", "DNG_02")        # "chi nhánh DNG" = hợp đồng có CN quản lý một trong hai mã này (CEO chốt 29/11/2026)


def ds_sale(phong: str, ngay: date) -> list[dict]:
    """Sale đang làm của phòng (cùng danh sách với Báo cáo ngày: bỏ người đã nghỉ và trưởng phòng), xếp theo tên."""
    from app.bao_cao_ngay import _nhan_su_dang_lam
    staff = _nhan_su_dang_lam([phong], ngay, ngay)
    if staff.empty:
        return []
    ten = pd.read_sql_query(text("SELECT acc_norm, ho_ten FROM dim_employee WHERE acc_norm IS NOT NULL"), engine).drop_duplicates("acc_norm").set_index("acc_norm").ho_ten
    ra = []
    for r in staff.drop_duplicates("acc_norm").itertuples():
        ho_ten = ten.get(r.acc_norm) or (r.ten_hien_thi if isinstance(r.ten_hien_thi, str) and r.ten_hien_thi else r.acc)
        ra.append({"acc_norm": r.acc_norm, "ho_ten": str(ho_ten)})
    return sorted(ra, key=lambda x: x["ho_ten"].split()[-1] + x["ho_ten"])


@nho("so_lieu")
def ds_phuong() -> list[dict]:
    """[{gia_tri: chữ trong file, nhan: tên có dấu}] của hợp đồng Internet chi nhánh DNG, nơi nhiều hợp đồng đứng trước."""
    sql = text("""SELECT quan_huyen, COUNT(*) AS so FROM fact_internet WHERE cn_quan_ly IN (:a, :b) AND quan_huyen IS NOT NULL AND quan_huyen <> ''
                  GROUP BY quan_huyen ORDER BY so DESC""")
    df = pd.read_sql_query(sql, engine, params={"a": CN_QUAN_LY[0], "b": CN_QUAN_LY[1]})
    return [{"gia_tri": r.quan_huyen, "nhan": ten_dep(ten_xa(r.quan_huyen))} for r in df.itertuples() if ten_xa(r.quan_huyen) != "Không rõ"]
