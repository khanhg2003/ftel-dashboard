"""Rời mạng theo POP: đọc hai bảng pivot, kiểm tổng, thay theo năm, gỡ được; trưởng phòng xem được nhưng không nạp được. Dữ liệu trong test là tự bịa."""
from __future__ import annotations

import io
from datetime import date

import openpyxl
import pandas as pd
import pytest

from tests.test_thi_truong import NAY, _bat, _phong, _tk, pytestmark, sach  # noqa: F401

from app.thi_truong import doc_nguon, nang_luc, nguon, roi_pop

# tháng 1: đi vắng / chấm dứt, cột tổng; tháng 2: chấm dứt, cột tổng; nhóm tháng lỗi không tên tình trạng; Grand Total
THANG = [["Count of POP", "Thangs", "Tình trạng"],
         [None, 1, None, "1 Total", 2, "2 Total", "#VALUE!", "#VALUE! Total", "Grand Total"],
         ["POP", "Chủ thuê bao đi vắng", "Đã chấm dứt hợp đồng", None, "Đã chấm dứt hợp đồng"],
         [None, None, 1, 1, None, None, None, None, 1],
         ["DNGP001", 2, 3, 5, 4, 4, 1, 1, 10],
         ["DNGP002", None, None, None, 6, 6, None, None, 6],
         ["Grand Total", 2, 4, 6, 10, 10, 1, 1, 17]]
LY_DO = [["Count of POP", "Lý do B2"],
         ["POP", None, "Cước cao", "Chuyển 4G", "Grand Total"],
         [None, 1, None, None, 1],
         ["DNGP001", 4, 6, None, 10],
         ["DNGP002", None, 2, 4, 6],
         ["Grand Total", 5, 8, 4, 17]]


def _file(thang=THANG, ly_do=LY_DO) -> bytes:
    wb = openpyxl.Workbook()
    for dong in [*thang, [], [], *ly_do]:
        wb.active.append(dong)
    ra = io.BytesIO()
    wb.save(ra)
    return ra.getvalue()


def test_doc_hai_bang_dem_du_cot_khong_ten_va_khong_ro_pop():
    kq = roi_pop.doc_file(_file())
    t, ld = kq["thang"], kq["ly_do"]
    assert kq["tong"] == 17 and t.so.sum() == 17 and ld.so.sum() == 17, "cột tổng không được cộng lần hai"
    assert t.groupby("thang").so.sum().to_dict() == {0: 1, 1: 6, 2: 10}
    assert t[t.thang == 0].tinh_trang.tolist() == [roi_pop.KHONG_TINH_TRANG]
    assert ld[ld.ly_do == roi_pop.KHONG_LY_DO].so.sum() == 5 and t[t["pop"] == ""].so.sum() == 1
    assert roi_pop.nam_cua("Rơi mang POP 2026.xlsx", date(2027, 1, 5)) == 2026 and roi_pop.nam_cua("roi.xlsx", date(2027, 1, 5)) == 2027


def test_tu_choi_file_lech_tong_hoac_thieu_bang():
    lech = [list(r) for r in THANG]
    lech[-1][-1] = 99
    khac = [list(r) for r in LY_DO]
    khac[2][1] = khac[2][-1] = 2
    khac[-1][1], khac[-1][-1] = 6, 18
    for xau in (_file(thang=lech), _file(ly_do=khac), _file(ly_do=[]), b"khong phai excel"):
        with pytest.raises(doc_nguon.LoiNguon):
            roi_pop.doc_file(xau)


def test_luu_thay_ca_nam_tong_hop_theo_ky_va_go_duoc():
    assert roi_pop.theo_pop(["2026-01"]) == {"so": {}, "ly_do": {}, "ky": ""} and roi_pop.cua_pop("DNGP001") is None
    roi_pop.luu(_file(), "roi 2026.xlsx", "kiemthu", NAY)
    tin = roi_pop.luu(_file(), "Rơi mang POP 2026.xlsx", "kiemthu", NAY)
    assert "lưu 17 lượt của 2 POP, tháng 1 đến 2/2026. Trong đó 1 lượt không ghi mã POP" in tin
    assert roi_pop.doc().query("kieu == 'thang'").so.sum() == 17, "nạp lại cùng năm thì thay, không cộng dồn"
    kq = roi_pop.theo_pop(["2026-02", "2026-03"])
    assert kq["so"] == {"DNGP001": 4, "DNGP002": 6} and kq["ky"] == "tháng 02/2026"
    assert kq["ly_do"] == {"DNGP001": "Cước cao (60%)", "DNGP002": "Chuyển 4G (67%)"}, "bỏ 'không ghi lý do' khi chọn, tỷ lệ vẫn trên cả POP"
    assert roi_pop.theo_pop(["2026-01"])["so"] == {"DNGP001": 5, "DNGP002": 0}
    assert roi_pop.theo_pop(["2025-12"])["so"] == {}, "kỳ chưa có số thì để trống, không ghi 0"
    x = roi_pop.cua_pop("DNGP001")
    assert (x["tong"], x["cham_dut"], x["khong_ro_thang"]) == (10, 7, 1)
    assert x["thang"] == [{"thang": 1, "cham_dut": 3, "khac": 2}, {"thang": 2, "cham_dut": 4, "khac": 0}]
    assert x["ly_do"][0] == ("Cước cao", 6, 60.0)
    assert "17 lượt của 2 POP, tháng 01/2026 đến 02/2026" in nguon.nguon(NAY.date())[-1]["ghi_chu"]
    [ls] = [r for r in nang_luc.lich_su_nap() if r["loai"] == "roi_pop"]
    nang_luc.go_lan_nap(ls["id"], "kiemthu")
    assert roi_pop.doc().empty


def test_truong_phong_xem_duoc_roi_mang_pop_nhung_chi_ban_giam_doc_nap(monkeypatch):
    from flask_login import login_user

    from app.ui.app import app
    from app.ui.pages import thitruong_dia_ban as tab_db, thitruong_nguon as tab_nd
    from dash.exceptions import PreventUpdate

    roi_pop.luu(_file(), "roi 2026.xlsx", "kiemthu", NAY)
    monkeypatch.setattr(tab_db.db, "doc", lambda den: tab_db.db.chuan_hoa(pd.DataFrame(
        [{"cn_quan_ly": "DNG_01", "quan_huyen": "Phuong Hai Chau", "tap_diem": "DNGP001", "phong_code": "IBB1", "ngay_tao_hd": "2026-02-05", "ngay_online": "2026-02-07", "ngay_huy": None}] * 25),
        date(2025, 9, 1), date(2026, 2, 28)))
    monkeypatch.setattr(tab_db.db, "ngay_cuoi", lambda nay: date(2026, 2, 28))
    with app.server.test_request_context():
        _bat()
        login_user(_tk("phong", [_phong(0)]))
        moc, cot, rows, _ = tab_db.cb_bang("pop", "DNG", "")
        assert {"roi_so", "roi_ly_do"} <= {c["field"] for c in cot} and rows[0]["roi_so"] == 9 and "Rời mạng theo POP tháng 01/2026 đến 02/2026." in moc
        assert "Rời mạng của POP năm 2026: 10 lượt" in repr(tab_db.cb_chi_tiet([{"khoa": "DNG|DNGP001"}], "pop"))
        assert all(c["field"] != "can_giu" for c in tab_db.cb_bang("px", "DNG", "")[1]), "các số DVKH khác vẫn chỉ Ban Giám đốc"
        with pytest.raises(PreventUpdate):
            tab_nd.cb_nap_roi("data:x;base64,AAAA", "a.xlsx", 0)
    with app.server.test_request_context():
        login_user(_tk("admin"))
        moc, cot, rows, _ = tab_db.cb_bang("pop", "DNG", "")
        assert {"roi_so", "roi_ly_do"} <= {c["field"] for c in cot} and rows[0]["roi_so"] == 9 and "Rời mạng theo POP tháng 01/2026 đến 02/2026." in moc
        assert "Rời mạng của POP năm 2026: 10 lượt" in repr(tab_db.cb_chi_tiet([{"khoa": "DNG|DNGP001"}], "pop"))
        hai = [{"khu": "DNG", "ten": "DNGP001"}, {"khu": "QNM", "ten": "DNGP001"}]
        tab_db.them_roi_pop(hai, ["2026-01", "2026-02"])
        assert [r["roi_so"] for r in hai] == [9, None] and hai[1]["roi_ly_do"] == "", "POP hiện ở hai khu thì chỉ tính một dòng"
