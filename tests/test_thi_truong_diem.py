"""Điểm phường (Đợt 2 của Đi thị trường): công thức 40/30/30, cách đọc hợp đồng, lần đi theo phường và quyền xem."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest
from sqlalchemy import delete

from tests.test_thi_truong import NAY, _bat, _di, _o, _phong, _tk, pytestmark, sach  # noqa: F401  (sach: dọn bảng tt_* trước và sau mỗi test)

DEN = date(2026, 11, 28)
NOI_BO = ("DNG", "QNM")


def _dong(phuong: str, cn: str, so: int, cach: int = 0, nguon: str = "IBB") -> dict:
    """`so` hợp đồng tạo cách ngày cuối kỳ `cach` ngày."""
    return {"quan_huyen": phuong, "cn_ban": cn, "nguon_ban": nguon, "ngay_tao_hd": DEN - timedelta(days=cach), "so": so}


def _tinh(dong: list[dict], lan: dict | None = None) -> dict:
    from app.thi_truong import diem_phuong as dp
    kq = dp.tinh(pd.DataFrame(dong), lan or {}, DEN, DEN + timedelta(days=1), NOI_BO)
    return {**kq, "theo": {x["phuong"]: x for x in kq["phuong"]}}


def test_cong_thuc_ba_tin_hieu_va_khach_dang_ky_online_khong_tinh_la_ben_ngoai():
    dong = [
        # A: 100 hợp đồng, 20 đơn vị ngoài bán (20%), 10 khách đăng ký online đứng tên ECOM; mình bán 40 -> 20 (giảm 50%)
        _dong("Phuong A", "HCM_03", 15, 70), _dong("Phuong A", "HCM_ECOM", 5, 5), _dong("Phuong A", "HNI_ECOM", 10, 5, "ĐKOL"),
        _dong("Phuong A", "DNG_01", 40, 45), _dong("Phuong A", "QNM", 20, 3), _dong("Phuong A", "DNG_02", 10, 75),
        # B: 200 hợp đồng, 20 bên ngoài (10%), mình bán tăng
        _dong("Phuong B", "HUE", 20, 10), _dong("Phuong B", "DNG_01", 80, 40), _dong("Phuong B", "DNG_01", 100, 2),
        # C: 10 hợp đồng, toàn bên ngoài: ít dữ liệu, không được làm mốc "cao nhất"
        _dong("Phuong C", "HUE", 10, 1),
        _dong("Không xác định", "DNG_01", 7, 1),
    ]
    kq = _tinh(dong, {"Phường B": {"ngay": DEN + timedelta(days=1) - timedelta(days=15), "phong": ["IBB2"]}})
    a, b, c = kq["theo"]["Phường A"], kq["theo"]["Phường B"], kq["theo"]["Phường C"]
    assert (a["so_hd"], a["ngoai"], a["dkol"], a["minh_moi"], a["minh_truoc"]) == (100, 20, 10, 20, 40)
    assert (a["d_ngoai"], a["d_giam"], a["d_lau"], a["diem"]) == (40, 30, 30, 100) and a["thay_doi"] == -50.0
    assert (b["d_ngoai"], b["d_giam"], b["d_lau"], b["diem"]) == (20, 0, 15, 35) and b["so_ngay"] == 15 and b["phong_cuoi"] == ["IBB2"]
    assert c["it_du_lieu"] and c["diem"] is None and c["hang"] is None and c["ty_le_ngoai"] == 100.0
    assert [x["phuong"] for x in kq["phuong"]] == ["Phường A", "Phường B", "Phường C"] and [a["hang"], b["hang"]] == [1, 2]
    assert kq["khong_ro"] == 7 and kq["cao_nhat"] == 20.0
    assert a["don_vi_ngoai"] == [("HCM_03", 15), ("HCM_ECOM", 5)]
    assert all(x["diem"] == x["d_ngoai"] + x["d_giam"] + x["d_lau"] for x in kq["phuong"] if not x["it_du_lieu"])


@pytest.mark.parametrize("cach,o_cot", [(0, "moi"), (29, "moi"), (30, "truoc"), (59, "truoc"), (60, None)])
def test_ranh_gioi_hai_cua_so_30_ngay(cach, o_cot):
    x = _tinh([_dong("Phuong A", "DNG_01", 50, cach)])["theo"]["Phường A"]
    assert (x["minh_moi"], x["minh_truoc"]) == ((50, 0) if o_cot == "moi" else (0, 50) if o_cot == "truoc" else (0, 0))


def test_giam_mot_phan_khong_co_ky_truoc_va_khong_co_ben_ngoai():
    kq = _tinh([_dong("Phuong A", "DNG_01", 40, 40), _dong("Phuong A", "DNG_01", 30, 2), _dong("Phuong B", "DNG_01", 60, 2)])
    a, b = kq["theo"]["Phường A"], kq["theo"]["Phường B"]
    assert a["d_giam"] == 15 and a["thay_doi"] == -25.0            # giảm 25% = nửa mốc 50%
    assert b["d_giam"] == 0 and b["thay_doi"] is None and a["d_ngoai"] == b["d_ngoai"] == 0 and kq["cao_nhat"] == 0.0
    assert _tinh([_dong("Phuong A", "DNG_01", 30, 2)], {"Phường A": {"ngay": DEN - timedelta(days=100), "phong": ["IBB1"]}})["theo"]["Phường A"]["d_lau"] == 30


def test_doc_database_bo_hop_dong_huy_hom_nay_va_chi_nhanh_khac():
    from app.bo_nho import xoa
    from app.db import session_scope
    from app.models import FactInternet
    from app.thi_truong import diem_phuong as dp
    nay = date(2031, 3, 10)
    hom_qua = nay - timedelta(days=1)

    def hd(ma, ql="DNG_01", tao=hom_qua, huy=None):
        return FactInternet(hop_dong=f"TT-DIEM-{ma}", cn_quan_ly=ql, cn_ban="DNG_01", nguon_ban="IBB", quan_huyen="Phuong Thu Diem", ngay_tao_hd=tao, ngay_huy=huy)

    def don():
        with session_scope() as s:
            s.execute(delete(FactInternet).where(FactInternet.hop_dong.like("TT-DIEM-%")))
        xoa("so_lieu")

    don()
    try:
        with session_scope() as s:
            s.add_all([hd(1), hd(2, "DNG_02"), hd(3, "QNM"), hd(4, huy=hom_qua), hd(5, tao=nay), hd(6, tao=hom_qua - timedelta(days=89)), hd(7, tao=hom_qua - timedelta(days=90))])
        assert dp.ngay_cuoi(nay) == hom_qua                          # bỏ hợp đồng tạo hôm nay
        assert int(dp.doc_hop_dong(hom_qua).so.sum()) == 3           # 1, 2, 6
    finally:
        don()


def test_lan_di_theo_phuong_lay_lan_gan_nhat_va_chi_tinh_o_da_du_diem():
    from app.phan_tich import ten_xa
    from app.thi_truong import danh_muc, diem_phuong as dp
    ten = ten_xa(danh_muc.ds_phuong()[0]["gia_tri"])
    p0, p1 = _phong(0), _phong(1)
    _di(p0, _o(), NAY - timedelta(days=9))
    _di(p1, _o(0, 3), NAY - timedelta(days=2), so_diem=2, goc=100)     # mới 2 điểm: chưa tính là đã đi
    assert dp.lan_di_theo_phuong(NAY.date()) == {ten: {"ngay": NAY.date() - timedelta(days=9), "phong": [p0]}}
    _di(p1, _o(0, 6), NAY, goc=200)
    assert dp.lan_di_theo_phuong(NAY.date())[ten] == {"ngay": NAY.date(), "phong": [p1]}


def test_tab_diem_phuong_ve_bang_cua_so_chi_tiet_va_quyen(monkeypatch):
    from dash.exceptions import PreventUpdate

    from app.thi_truong import diem_phuong as dp
    from app.ui.app import app
    from app.ui.pages import thitruong_diem as trang
    kq = _tinh([_dong("Phuong A", "HCM_03", 20, 5), _dong("Phuong A", "DNG_01", 30, 40), _dong("Phuong B", "DNG_01", 5, 2)])
    gia = {**{k: kq[k] for k in ("phuong", "khong_ro", "cao_nhat")}, "den": DEN, "tu": DEN - timedelta(days=89), "moi_tu": DEN - timedelta(days=29),
           "truoc_tu": DEN - timedelta(days=59), "truoc_den": DEN - timedelta(days=30), "co_lich_su": False}
    monkeypatch.setattr(dp, "bang_diem", lambda _now: gia)
    moc, dong = trang.du_lieu_bang()
    assert "đến 28/11/2026" in moc and "Chưa có lần đi nào" in moc
    assert [d["phuong"] for d in dong] == ["Phường A", "Phường B"] and dong[0]["lan_di"] == "Chưa ghi nhận" and dong[1]["diem"] is None
    assert set(dong[0]) == {c["field"] for c in trang.COT}
    tieu_de, than = trang.chi_tiet("Phường A")
    chu = repr(than)
    assert "100 / 100 điểm" in tieu_de and "20 trong 50 hợp đồng" in chu and "HCM_03 20" in chu and "giảm 100,0%" in chu
    assert "ít dữ liệu" in trang.chi_tiet("Phường B")[0]
    assert "Không còn số liệu" in repr(trang.chi_tiet("Phường lạ")[1])
    with pytest.raises(PreventUpdate):
        trang.cb_diem("dk")
    with pytest.raises(PreventUpdate):
        trang.cb_chi_tiet([])
    with app.server.test_request_context():
        from flask_login import login_user

        from app.ui.pages import thitruong
        _bat()
        login_user(_tk("phong", [_phong(0)]))
        assert "dtt-dp-bang" in repr(thitruong.layout()) and "Điểm phường" in repr(thitruong.layout())
