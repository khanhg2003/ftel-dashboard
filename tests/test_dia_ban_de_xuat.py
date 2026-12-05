"""Đề xuất tuần (giai đoạn 4 Đi thị trường): chọn loại chuyến, giới hạn số lượng, ghi quyết định, đo hiệu quả, chỉ Ban Giám đốc."""
from __future__ import annotations

from datetime import date, datetime

import pandas as pd
import pytest

from tests.test_thi_truong import NAY, _bat, _phong, _tk, pytestmark, sach  # noqa: F401

from app.thi_truong import de_xuat
from app.thi_truong import dia_ban as db
from app.thi_truong import nguon_dvkh as dv

C = {**de_xuat.MAC_DINH}


def _x(ten="Phường Hai Chau", diem=70, tt=None, can_giu=False, so_ngay=5, da_tang=10.0, khu="DNG") -> dict:
    kd = {"khu": khu, "khu_ten": db.TEN_KHU[khu], "ten": ten, "nhan": db.ten_dep(ten), "diem": diem, "hang": 1, "tao": 100, "online": 90, "online_lua": 90, "ty_le": 90.0,
          "da_tang": da_tang}
    d = {"ten": ten, "diem": 80 if can_giu else 20, "kh": 1000, "can_giu": can_giu, "roi_pct": 1.0, "kn_1000": 4.0}
    nl = {"tt": tt, "nhan": tt, "kt": None, "port": None} if tt else None
    return {"kd": kd, "dv": d, "nl": nl, "can": {"so_ngay": so_ngay, "phong_cuoi": ["IBB1"]}}


def test_chon_loai_xet_nang_luc_truoc():
    ca = [(_x(tt="du"), "ban_moi"), (_x(tt="het_port"), "ha_tang"), (_x(diem=45, tt="qua_tai"), "chat_luong"), (_x(diem=30, tt="qua_tai", can_giu=True), "chat_luong"),
          (_x(tt="du", can_giu=True), "giu_khach"), (_x(diem=30, so_ngay=None, da_tang=-5.0), "thuong_hieu"), (_x(diem=30, so_ngay=10, da_tang=-5.0), None),
          (_x(diem=30, so_ngay=None, da_tang=8.0), None), (_x(diem=30, tt="qua_tai", so_ngay=None, da_tang=None), None), (_x(diem=None, so_ngay=None, da_tang=None), None),
          (_x(), "ban_moi")]
    for x, mong in ca:
        assert de_xuat.chon_loai(x, C) == mong, (x["kd"]["diem"], x["nl"], x["dv"]["can_giu"])


def test_moi_loai_toi_da_va_moi_phuong_mot_loai():
    rows = [_x(f"Phường {i}", diem=60 + i)["kd"] for i in range(5)]
    ra = de_xuat.xep(rows, None, None, {}, {("DNG", "Phường 4"): "KHONG_TEN"}, date(2026, 12, 1), C)
    assert [r["phuong"] for r in ra] == ["Phường 4", "Phường 3", "Phường 2"] and {r["loai"] for r in ra} == {"ban_moi"}
    assert de_xuat._tin_cay("thuong_hieu", _x(), False, False, False) == "Khảo sát trước"
    assert ra[0]["tin_cay"] == "Khảo sát trước" and ra[0]["phong"] == "KHONG_TEN" and ra[1]["phong_ten"] == "–"
    assert "90 hợp đồng trong số đó đã online" in ra[0]["ly_do"][0] and "chưa có số" in ra[0]["ly_do"][1]


def _df(dong) -> pd.DataFrame:
    return pd.DataFrame([{"khu": "DNG", "phuong": p, "ngay_tao": pd.Timestamp(n)} for p, n, so in dong for _ in range(so)])


def test_do_ban_so_voi_muc_chung_cua_tinh():
    q = {"khu": "DNG", "phuong": "A", "luc": datetime(2026, 10, 1, 9)}
    df = _df([("A", "2026-09-25", 10), ("A", "2026-10-05", 20), ("B", "2026-09-25", 10), ("B", "2026-10-05", 10)])
    assert de_xuat.do_ban(df, date(2026, 10, 5), q, C)[1] == "Chờ số"
    chu, dg = de_xuat.do_ban(df, date(2026, 10, 20), q, C)
    assert dg == "Tốt hơn mức chung" and "sau: 20, trước: 10" in chu and "Cả tỉnh cùng kỳ: 50%" in chu
    assert de_xuat.do_ban(df, date(2026, 10, 20), {**q, "phuong": "B"}, C)[1] == "Kém mức chung"
    assert de_xuat.do_ban(df, date(2026, 10, 20), {**q, "phuong": "Không có"}, C)[1] == "Ít dữ liệu"


def test_do_giu_khach_cho_file_moi_du_ngay():
    q = {"loai": "giu_khach", "phuong": "Phường Hai Chau", "luc": datetime(2026, 10, 1), "du_lieu": {"moc": {"dvkh": {"diem": 80, "roi_pct": 2.0, "kn_1000": 6.0}, "dvkh_den": "2026-09-30"}}}
    kq = lambda ngay: {"moc": {"roi_mang": ngay}, "phuong": {dv.khoa("Phường Hải Châu"): {"diem": 60, "roi_pct": 1.0, "kn_1000": 3.0}}}          # noqa: E731
    assert de_xuat.do_moi_nguon(q, kq(date(2026, 10, 5)), None, C)[1] == "Chờ số"
    chu, dg = de_xuat.do_moi_nguon(q, kq(date(2026, 10, 21)), None, C)
    assert dg == "Tốt lên" and "2,00% → 1,00%" in chu
    assert de_xuat.do_moi_nguon({**q, "loai": "ha_tang"}, None, None, C) == ("Chờ bảng port mới.", "Chờ số")


def test_khu_bi_tu_choi_khong_tinh_la_da_di():
    q = {"khu": "DNG", "phuong": "Phường Hai Chau", "luc": datetime(2026, 12, 1)}
    buoi = lambda hieu_luc: {"ngay": date(2026, 12, 3), "khu": [{"phuong": "Phuong Hai Chau", "hieu_luc": hieu_luc}]}          # noqa: E731
    assert de_xuat._da_di(q, [buoi("tu_choi"), buoi("tu_nha")]) == ("Chưa đăng ký buổi nào", False)
    assert de_xuat._da_di(q, [buoi("giu"), buoi("da_di")]) == ("2 buổi đăng ký, 1 buổi đã đi", True)
    assert de_xuat._da_di({**q, "khu": "QNM"}, [])[1] is True


def _gia(monkeypatch):
    dong = [{"cn_quan_ly": "DNG_01", "quan_huyen": "Phuong Hai Chau", "tap_diem": "DNGP001", "phong_code": _phong(0), "ngay_tao_hd": "2026-11-01", "ngay_online": "2026-11-03",
             "ngay_huy": None}] * 30
    df = db.chuan_hoa(pd.DataFrame(dong), date(2026, 7, 1), date(2026, 12, 1))
    monkeypatch.setattr(de_xuat, "_nguon", lambda now: (date(2026, 12, 1), df, None, None, {}))


def test_ghi_quyet_dinh_mot_dong_moi_tuan(monkeypatch):
    from app.db import session_scope
    from app.models import AuditLog
    _gia(monkeypatch)
    kq = de_xuat.tuan_nay(NAY)
    r = kq["dong"][0]
    assert r["loai"] == "ban_moi" and r["quyet"] == "Chờ quyết" and r["phong"] == _phong(0)
    with pytest.raises(ValueError):
        de_xuat.quyet(r["khoa"], "xoa", "", "sep", NAY)
    with pytest.raises(ValueError):
        de_xuat.quyet("ban_moi|DNG|Phường Không Có", "dong_y", "", "sep", NAY)
    de_xuat.quyet(r["khoa"], "bo_qua", "chưa gấp", "sep", NAY)
    de_xuat.quyet(r["khoa"], "dong_y", "đi tuần này", "sep", NAY)
    ds = de_xuat.ds_quyet()
    assert len(ds) == 1 and ds[0]["quyet"] == "dong_y" and ds[0]["du_lieu"]["moc"]["ngay_so"] == "2026-12-01"
    assert de_xuat.tuan_nay(NAY)["dong"][0]["quyet"] == "Đồng ý"
    hq = de_xuat.hieu_qua(NAY)[0]
    assert hq["danh_gia"] == "Chờ số" and hq["da_di"] == "Chưa đăng ký buổi nào"
    with session_scope() as s:
        assert s.query(AuditLog).filter(AuditLog.action == "di_thi_truong_quyet", AuditLog.username == "sep").count() >= 2


def test_de_xuat_chi_ban_giam_doc(monkeypatch):
    from dash.exceptions import PreventUpdate
    from flask_login import login_user

    from app.ui.app import app
    from app.ui.pages import thitruong, thitruong_de_xuat as tab
    _gia(monkeypatch)
    with app.server.test_request_context():
        _bat()
        login_user(_tk("phong", [_phong(0)]))
        for ham, tham in ((tab.cb_bang, ("dx", 0)), (tab.cb_chon, ([{"loai": "ban_moi"}],)), (tab.cb_quyet, ("dong_y", {"khoa": "x"}, "", 0)),
                          (tab.cb_mang, (1, {"loai": "ban_moi"}))):
            with pytest.raises(PreventUpdate):
                ham(*tham)
        assert "dtt-dx-bang" not in repr(tab.vung()) and "dx" not in [k for k, _ in thitruong._tab(False)]
    with app.server.test_request_context():
        login_user(_tk("admin"))
        assert [k for k, _ in thitruong._tab(True)][:2] == ["tq", "dx"] and "dtt-dx-bang" in repr(tab.vung())
        moc, dong, hq, trong, khung, _ = tab.cb_bang("dx", 0)
        assert dong and hq == [] and trong == {} and khung == {"display": "none"} and "Tuần" in moc
        r, ly, nut, mang, _ = tab.cb_chon([dong[0]])
        assert r["khoa"] == dong[0]["khoa"] and nut == {} and mang == {} and "Mục tiêu và cách đo" in repr(ly)
        assert tab.cb_chon([{**dong[0], "loai": "ha_tang"}])[3] == {"display": "none"}
        tin, moi = tab.cb_quyet("dong_y", dong[0], "ok", 0)
        assert moi == 1 and "Đã ghi" in repr(tin)
        assert len(tab.cb_bang("dx", moi)[2]) == 1
