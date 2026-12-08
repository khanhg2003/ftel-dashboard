"""Điểm "Cần giữ" khách theo phường (giai đoạn 2 Đi thị trường): cách tính, ghép tên phường, số cũ, và chỉ Ban Giám đốc được thấy."""
from __future__ import annotations

from datetime import date

import pandas as pd

from tests.test_thi_truong import _bat, _phong, _tk, pytestmark, sach  # noqa: F401

from app.thi_truong import nguon_dvkh as dv

C = {**dv.MAC_DINH}


def _rm() -> pd.DataFrame:
    dong = [("quan", "Phuong Hai Chau", 1000, 20, 2.0, 1), ("quan", "Phuong Thanh Khe", 1000, 0, 0.0, 0), ("quan", "Xa Hoa Vang", 100, 9, 9.0, 0),
            ("quan", "Quan Thanh Khe", 5000, 5, 0.1, 0), ("phong", "DNG1", 9000, 90, 1.0, 0)]
    return pd.DataFrame([{"cap": c, "ten": t, "kh_active": kh, "kh_roi_mang": r, "ty_le_roi_active": p, "cho_thanh_ly": tl, "ngay_chot": pd.Timestamp("2026-10-21")}
                         for c, t, kh, r, p, tl in dong])


def _bd() -> pd.DataFrame:
    dong = [("Phường Hải Châu", "Khiếu nại, phàn nàn", "Đang xử lý", "2026-10-07")] * 6 + [("Phường Thanh Khê", "Khiếu nại, phàn nàn", "Đã hoàn tất", "2026-10-07")] * 2 + \
           [("Phường Hải Châu", "Thanh lý", "Đã hoàn tất", "2026-10-01"), ("Phường Hải Châu", "Khiếu nại, phàn nàn", "Đã hoàn tất", "2026-08-01")]
    return pd.DataFrame([{"quan": q, "loai_yc": loai, "tinh_trang": tt, "ngay_yc": pd.Timestamp(n)} for q, loai, tt, n in dong])


def _cd() -> pd.DataFrame:
    dong = [("Phường Hải Châu", "Nguy cơ rời mạng (SOS)")] * 30 + [("Phường Thanh Khê", "Nguy cơ rời mạng (SOS)")] * 10 + [("Phường Thanh Khê", "Chất lượng hạ tầng")] * 3
    return pd.DataFrame([{"quan": q, "nhom_ct": n, "ngay_do": pd.Timestamp("2026-10-08")} for q, n in dong])


def _cn() -> pd.DataFrame:
    dong = [("Phuong Hai Chau", "DNG_1", 600, 90), ("Phuong Hai Chau", "DNG_2", 400, 110), ("Phuong Thanh Khe", "DNG_1", 1000, 0)]
    return pd.DataFrame([{"cap": "quan", "ten": t, "chi_nhanh": cn, "so_hd": h, "hd_con_no": n, "ngay_chot": pd.Timestamp("2026-10-21")} for t, cn, h, n in dong])


def test_diem_can_giu_theo_ty_le_so_voi_muc_chung():
    kq = dv.tinh(_bd(), _cd(), _rm(), _cn(), date(2026, 10, 25), C)
    a, b, nho = (dv.cua_phuong(kq, t) for t in ("Phường Hai Chau", "Phường Thanh Khe", "Xã Hoa Vang"))
    assert set(kq["phuong"]) == {"phuong hai chau", "phuong thanh khe", "xa hoa vang"}, "bỏ quận cũ và dòng cấp phòng"
    assert (a["khieu_nai"], a["thanh_ly"], a["ton"], a["nguy_co"]) == (6, 1, 6, 30), "yêu cầu quá 30 ngày không tính"
    assert a["kn_1000"] == 6 and a["no_pct"] == 20 and (b["nguy_co"], b["ha_tang"]) == (10, 3)
    assert kq["tb"] == {"roi_pct": 1.0, "kn_1000": 4.0, "nc_1000": 20.0, "no_pct": 10.0}, "mức chung tính trên tổng, bỏ phường dưới 500 khách"
    # Hải Châu: rời mạng 2 lần mức chung (40/40), khiếu nại 1,5 lần (22,5/30), nguy cơ 1,5 lần (11,25/15), nợ gấp đôi (15/15)
    assert a["diem"] == 89 and a["can_giu"] and a["hang"] == 1
    assert b["diem"] == 11 and not b["can_giu"], "khiếu nại nửa mức chung 7,5 + nguy cơ 3,75"
    assert nho["diem"] is None and not nho["can_giu"], "phường dưới số khách tối thiểu không chấm"
    assert not kq["cu"] and kq["tuoi"] == 18 and kq["moc"]["sr_bd"] == (date(2026, 10, 1), date(2026, 10, 7))


def test_trong_so_trong_file_cau_hinh_khop_du_bon_chi_so():
    """Từng đặt khoá là `no`: YAML đọc thành False nên chỉ số nợ không bao giờ được chấm."""
    assert set(dv.cai()["trong_so"]) == set(dv.CHI_SO) and sum(dv.cai()["trong_so"].values()) == 100


def test_so_cu_va_thieu_nguon():
    kq = dv.tinh(_bd().iloc[0:0], _cd().iloc[0:0], _rm(), _cn(), date(2026, 12, 5), C)
    a = dv.cua_phuong(kq, "Phường Hải Châu")
    assert a["khieu_nai"] is None and a["kn_1000"] is None and a["diem"] == 100, "thiếu yêu cầu khách: quy đổi từ rời mạng và nợ"
    assert kq["cu"] and "đã cũ" in dv.chu_moc(kq) and "chưa có" in dv.chu_moc(kq)
    chi_rm = dv.tinh(_bd().iloc[0:0], _cd().iloc[0:0], _rm(), _cn().iloc[0:0], date(2026, 10, 25), C)
    assert dv.cua_phuong(chi_rm, "Phường Hải Châu")["diem"] is None, "chỉ một chỉ số thì không chấm"


def test_so_dich_vu_khach_hang_chi_ban_giam_doc(monkeypatch):
    from flask_login import login_user

    from app.ui.app import app
    from app.ui.pages import thitruong_dia_ban as tab_db, thitruong_tu_van as tab_tv
    kq = dv.tinh(_bd(), _cd(), _rm(), _cn(), date(2026, 10, 25), C)
    monkeypatch.setattr(dv, "bang", lambda nay: kq)
    monkeypatch.setattr(tab_db.db, "doc", lambda den: tab_db.db.chuan_hoa(pd.DataFrame(
        [{"cn_quan_ly": "DNG_01", "quan_huyen": "Phuong Hai Chau", "tap_diem": "DNGP001", "phong_code": "IBB1", "ngay_tao_hd": "2026-09-05", "ngay_online": "2026-09-07", "ngay_huy": None}] * 25),
        date(2026, 4, 1), date(2026, 9, 11)))
    monkeypatch.setattr(tab_db.db, "ngay_cuoi", lambda nay: date(2026, 9, 11))
    with app.server.test_request_context():
        _bat()
        login_user(_tk("phong", [_phong(0)]))
        _, cot, rows, _ = tab_db.cb_bang("px", "DNG", "")
        assert all(c["field"] != "can_giu" for c in cot) and "can_giu" not in rows[0]
        assert "Cần giữ" not in repr(tab_db.cb_chi_tiet([{"khoa": rows[0]["khoa"]}], "phuong"))
    with app.server.test_request_context():
        login_user(_tk("admin"))
        moc, cot, rows, _ = tab_db.cb_bang("px", "DNG", "")
        assert any(c["field"] == "can_giu" for c in cot) and rows[0]["can_giu"] == 89 and "rời mạng chốt 21/10/2026" in moc
        assert "Cần giữ khách: 89 / 100" in repr(tab_db.cb_chi_tiet([{"khoa": rows[0]["khoa"]}], "phuong"))
        from app.ui.pages import thitruong_tong_quan as tab_tq
        ra = tab_tq.tong_quan("", "", bgd=True)
        assert ra[6][0]["nhan"] == "Phường Hải Châu" and tab_tq.tong_quan("QNM", "", bgd=True)[6] == [] and tab_tq.tong_quan("", "")[6] == []
        dong = tab_tv.them_luu_y([{"khu": "Đà Nẵng", "phuong": "Phường Hai Chau", "ly_do": []}, {"khu": "Quảng Nam", "phuong": "Phường Hai Chau", "ly_do": []}], kq)
        assert dong[0]["luu_y"].startswith("Cần giữ khách") and dong[0]["ly_do"] and dong[1]["luu_y"] == ""
