"""Hồ sơ địa bàn và Tư vấn triển khai (giai đoạn 1 nâng cấp Đi thị trường): công thức Tiềm năng, cách chia POP mỗi ngày, quyền xem."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest

from tests.test_thi_truong import NAY, _bat, _phong, _tk, pytestmark, sach  # noqa: F401

from app.thi_truong import dia_ban as db, nguon, tu_van
from app.thi_truong import diem_phuong as dp

DEN = date(2026, 9, 30)


def _hd(phuong: str, tao: str, online: str | None = None, so: int = 1, cn: str = "DNG_01", pop: str = "DNGP001 - hộp 3", phong: str = "IBB1", huy: str | None = None) -> list[dict]:
    return [{"cn_quan_ly": cn, "quan_huyen": phuong, "tap_diem": pop, "phong_code": phong, "ngay_tao_hd": tao, "ngay_online": online, "ngay_huy": huy}] * so


def _bang_mau() -> pd.DataFrame:
    dong = []
    for thang, n_a in (("06", 5), ("07", 5), ("08", 10), ("09", 10)):
        dong += _hd("Phuong Hai Chau", f"2026-{thang}-05", f"2026-{thang}-20", n_a) + _hd("Phuong Hai Chau", f"2026-{thang}-05", None, 10 - n_a)
        dong += _hd("Phuong Thanh Khe", f"2026-{thang}-06", "2026-09-25", 5, pop="DNGP002", phong="IBB2") + _hd("Phuong Thanh Khe", f"2026-{thang}-06", None, 5, pop="DNGP002", phong="IBB2")
    dong += _hd("Xa Duy Xuyen", "2026-09-02", "2026-09-03", 10, cn="QNM", pop="QNMP044") + _hd("Không xác định", "2026-09-02", None, 1, pop="") + _hd("Phuong X", "2026-09-02", cn="HCM_03")
    return db.chuan_hoa(pd.DataFrame(dong), db.tu_ngay(DEN), DEN)


def test_chuan_hoa_khu_phuong_va_ma_pop():
    df = _bang_mau()
    assert set(df.khu) == {"DNG", "QNM"}, "chi nhánh khác không vào"
    assert db.ma_pop("dngp123 abc") == "DNGP123" and db.ma_pop("QNMP044/2") == "QNMP044" and db.ma_pop("HCMP123") == "" and db.ma_pop(None) == ""
    assert db.ten_dep("Phường Hai Chau") == "Phường Hải Châu" and db.ten_dep("Xã Duy Xuyen") == "Xã Duy Xuyên" and db.ten_dep("Phường Lạ Hoắc") == "Phường Lạ Hoắc"
    assert db.tu_ngay(DEN) == date(2026, 4, 1) and db.tu_ngay(date(2027, 2, 3)) == date(2026, 9, 1)


def test_hop_dong_ban_ho_khong_tinh_vao_dia_ban():
    dong = _hd("Phuong Hai Chau", "2026-09-05", "2026-09-06", 3) + _hd("Phuong Hai Chau", "2026-07-05", "2026-07-06", 5, phong="NGOAI_CN") + _hd("Phuong Hai Chau", "2026-09-05", None, 1, phong=None)
    assert len(db.chuan_hoa(pd.DataFrame(dong), db.tu_ngay(DEN), DEN)) == 4


def test_canh_bao_khi_thieu_hop_dong_ben_ngoai_gan_day():
    assert dp.canh_bao_ngoai(DEN, None) == "" and dp.canh_bao_ngoai(DEN, DEN - timedelta(days=14)) == ""
    assert "mới có tới 15/09" in dp.canh_bao_ngoai(DEN, date(2026, 9, 15))


def test_diem_tiem_nang_theo_san_luong_ty_le_va_da_tang():
    df = _bang_mau()
    theo = {r["ten"]: r for r in db.bang(df, "phuong", "", "", DEN)}
    a, b, c = theo["Phường Hai Chau"], theo["Phường Thanh Khe"], theo["Xã Duy Xuyen"]
    assert (a["tao"], a["online"], a["online_lua"], a["ty_le"], a["da_tang"]) == (40, 30, 30, 75.0, 100.0)
    assert a["diem"] == 94 and a["hang"] == 1                                       # 60 + 25*0,75 + 15
    assert (b["online_lua"], b["da_tang"], b["diem"]) == (20, None, 62)             # không đủ kỳ trước: (40 + 12,5) quy đổi về 100
    assert c["diem"] is None and c["hang"] is None and c["khu"] == "QNM", "dưới mẫu tối thiểu thì không chấm"
    assert a["nhan"] == "Phường Hải Châu" and a["so_doi_ung"] == 1 and a["phong_chinh"] == "IBB1"
    pop = {r["ten"]: r for r in db.bang(df, "pop", "DNG", "", DEN)}
    assert set(pop) == {"DNGP001", "DNGP002"} and pop["DNGP001"]["doi_ung"] == "Phường Hải Châu"
    thang9 = {r["ten"]: r for r in db.bang(df, "phuong", "DNG", "2026-09", DEN)}
    assert thang9["Phường Hai Chau"]["tao"] == 10 and thang9["Phường Thanh Khe"]["online"] == 20


def test_tong_quan_chi_tiet_va_so_sanh():
    df = _bang_mau()
    t = db.tom_tat(df, "DNG", "")
    assert (t["tao"], t["online"], t["so_pop"], t["so_phuong"]) == (81, 50, 2, 2) and t["co_pop"] < 100
    assert db.theo_thang(df, "DNG")[-1] == {"thang": "2026-09", "tao": 21, "online": 30}
    x = db.chi_tiet(df, "phuong", "DNG", "Phường Hai Chau", DEN)
    assert x["doi_ung"] == [("DNGP001", 30, 25)]
    assert x["phong"][0][0] == "IBB1" and db.chi_tiet(df, "phuong", "DNG", "Phường Lạ", DEN) is None
    rows = db.bang(df, "phuong", "DNG", "", DEN)
    ss = db.so_sanh(rows, "DNG|Phường Hai Chau", "DNG|Phường Thanh Khe")
    assert {d["chi_so"]: d["chenh"] for d in ss}["Online trong kỳ"] == 10 and db.so_sanh(rows, "DNG|Phường Hai Chau", "x") == []


def _c(phong: str, pop: str, diem: int) -> dict:
    return {"phong": phong, "khu": "DNG", "phuong": "Phường " + pop, "pop": pop, "diem": diem, "cung": (5, 4), "cau": 5, "cau_pop": 6, "tuan": 1, "tuan_truoc": 1,
            "o_phuong": (5, 4), "mang": (5, 4), "so_luot": None}


def test_moi_phong_mot_pop_chinh_mot_du_phong_va_xoay_vong():
    chon = [_c("A", "P1", 90), _c("B", "P1", 85), _c("A", "P2", 70), _c("B", "P3", 60), _c("A", "P4", 50), _c("B", "P5", 40)]
    n1 = date(2026, 12, 7)
    k1 = tu_van.xep_ngay(chon, ["A", "B", "C"], n1, {}, {"Phường P1": ["IBB9"]})
    d = {x["phong"]: x for x in k1["dong"]}
    assert (d["A"]["pop"], d["B"]["pop"]) == ("P1", "P3") and d["A"]["du_phong"].startswith("P2") and d["B"]["du_phong"].startswith("P5")
    assert k1["chua_xep"] == ["C"] and all(x["danh_gia"] == "Khảo sát trước" for x in k1["dong"]), "chưa có số cổng"
    assert any("IBB9" in s for s in d["A"]["ly_do"])
    k2 = tu_van.xep_ngay(chon, ["A", "B"], n1 + timedelta(days=1), {("DNG", "P1"): n1, ("DNG", "P3"): n1}, {})
    d2 = {x["phong"]: x["pop"] for x in k2["dong"]}
    assert d2 == {"A": "P2", "B": "P1"}, "POP vừa gợi ý bị hạ ưu tiên nên xoay vòng"


def test_lich_tren_database_khong_trung_pop_trong_ngay():
    den = date(2026, 9, 11)
    kq = tu_van.lap_lich(db.doc(den), den, den + timedelta(days=1), 3, "", NAY)
    assert kq["dong"] and len({x["ngay"] for x in kq["dong"]}) == 3
    for ngay in {x["ngay"] for x in kq["dong"]}:
        ds = [x for x in kq["dong"] if x["ngay"] == ngay]
        assert len({x["pop"] for x in ds}) == len(ds) == len({x["phong"] for x in ds})
    chi = tu_van.lap_lich(db.doc(den), den, den + timedelta(days=1), 1, "QNM", NAY)
    assert {x["khu"] for x in chi["dong"]} == {"Quảng Nam"}
    assert len(nguon.nguon(date(2026, 9, 12))) == 6


def test_tab_phan_tich_truong_phong_xem_so_ban_hang_con_tu_van_nguon_chi_ban_giam_doc(monkeypatch):
    from dash.exceptions import PreventUpdate
    from flask_login import login_user

    from app.phan_tich import ten_xa
    from app.thi_truong import cai_dat, danh_muc
    from app.ui.app import app
    from app.ui.pages import thitruong, thitruong_dia_ban as tab_db, thitruong_nguon as tab_nd, thitruong_tong_quan as tab_tq, thitruong_tu_van as tab_tv
    with app.server.test_request_context():
        _bat()
        login_user(_tk("phong", [_phong(0)]))
        for ham, tham in ((tab_tv.cb_goi_y, ("tv", "2026-09-12", 1, "", None)), (tab_nd.cb_bang, ("nd", 0)), (tab_tv.cb_mang, (1, {"phong": "x"}))):
            with pytest.raises(PreventUpdate):
                ham(*tham)
        assert "dtt-tq-kpi" in repr(thitruong.layout()) and "dtt-map-nhiet" in repr(thitruong.layout()) and "dtt-tv-bang" not in repr(thitruong.layout())
        assert [k for k, _ in thitruong._tab(False)] == ["cp", "dk", "nk", "td", "link", "tq", "px", "pop", "ss", "dt"]
        moc, the, _, tiem, _, moc_dv, giu = tab_tq.cb_tong_quan("tq", "", "", None, None)
        assert "Hợp đồng Internet" in moc and the and tiem and moc_dv is None and giu == [], "trưởng phòng xem được Tổng quan nhưng không có số Dịch vụ khách hàng"
    with app.server.test_request_context():
        login_user(_tk("admin"))
        ve = repr(thitruong.layout())
        assert all(i in ve for i in ("dtt-tq-kpi", "dtt-db-bang", "dtt-db-ss", "dtt-dx-bang", "dtt-tv-bang", "dtt-nd-bang", "Tư vấn triển khai"))
        assert [k for k, _ in thitruong._tab(True)] == ["cp", "dk", "nk", "td", "link", "tq", "px", "pop", "ss", "dt", "nd", "cd", "tv", "so"]
        from app.ui.pages import thitruong_theo_doi as td
        hien = lambda tab: {v for (v, _), s in zip(td.VUNG_THEO_TAB, td.cb_tab(tab)) if s == {}}          # noqa: E731
        assert hien("cp") == {"cp"} and hien("tv") == {"ai", "dx", "tv"} and hien("px") == hien("pop") == {"db"} and hien("dk") == {"dk", "ds"} and hien("tq") == {"tq"}
        assert tab_db.cb_bang("pop", "DNG", "")[3] == "pop" and tab_db.cb_bang("px", "DNG", "")[3] == "phuong"
        a, b = tab_db.cb_chon_so_sanh("ss", "DNG", "", "pop")
        assert a == b and a and "A hơn B" in repr(tab_db.cb_so_sanh(a[0]["value"], a[1]["value"], "DNG", "", "pop"))
        moc, the, hinh, tiem, can, _, _ = tab_tq.tong_quan("", "")
        assert "Hợp đồng Internet" in moc and len(the) == 5 and hinh.data and tiem
        _, cot, rows, chon = tab_db.bang_dia_ban("DNG", "", "phuong")
        assert any(c["field"] == "can_di" for c in cot) and rows and len(chon) == len(rows)
        tieu_de, than = tab_db.chi_tiet("phuong", rows[0]["khoa"])
        assert rows[0]["nhan"] in tieu_de and "Phòng bán ở đây" in repr(than)
        ch = cai_dat.doc()
        phong = _phong(0)
        from app.thoi_gian import gio_viet_nam
        goi_y = {"ngay": gio_viet_nam().date().isoformat(), "ngay_hien": "x", "phong": phong, "pop": "DNGP001", "phuong": "Phường Lạ"}
        dien, ly_do = tab_tv.mang_sang(goi_y, ch)
        assert dien["ten"] == "POP DNGP001" and dien["phong"] == phong and ly_do == ""
        assert tab_tv.mang_sang({**goi_y, "phong": "TAMKY"}, ch)[0] is None and tab_tv.mang_sang({**goi_y, "ngay": "2031-01-01"}, ch)[0] is None
        qnm = next(p for p in danh_muc.ds_phuong() if p["khu"] == "QNM")
        dien_qnm = tab_tv.mang_sang({**goi_y, "khu": "Quảng Nam", "phuong": ten_xa(qnm["gia_tri"])}, ch)[0]
        assert dien_qnm["phuong"] == qnm["gia_tri"], "phòng Đà Nẵng mang gợi ý ở Quảng Nam sang đăng ký được"
        _, dong = tab_tv.du_lieu("2026-09-12", 1, "", None)
        assert dong and all(x["phong_ten"] for x in dong) and [x["phong"] for x in dong][0].startswith("IBB"), "phòng xếp như Báo cáo Tổng"
