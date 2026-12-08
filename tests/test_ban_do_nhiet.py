"""Bản đồ theo POP ở Tổng quan: vùng suy từ hộp cáp, màu theo chỉ số, nói rõ POP không vẽ được, bấm vùng mở chi tiết. Hộp cáp trong test là tự bịa."""
from __future__ import annotations

import pandas as pd
import pytest

from tests.test_ha_tang import _dong, _har
from tests.test_thi_truong import NAY, _bat, _phong, _tk, pytestmark, sach  # noqa: F401

from app.thi_truong import ban_do_nhiet as nhiet
from app.thi_truong import ha_tang, o_luoi

CHUNG = (16.0601, 108.2145)                      # một ô có hộp của hai POP


def _nap():
    dong = [_dong("DNGP001.0001/HW", 16, 8, *CHUNG), _dong("DNGP001.0002/HW", 16, 8, *CHUNG), _dong("DNGP002.0001/HW", 16, 0, *CHUNG),
            _dong("DNGP002.0002/HW", 16, 0, 16.09, 108.15), _dong("DNGP009.0001/HW", 16, 16, 16.12, 108.12)]
    ha_tang.luu(_har(dong), "map.har", "kiemthu", NAY)


def _r(pop, tao=100, online=90, ty_le=90.0, da_tang=0.0, diem=50):
    return {"ten": pop, "khu": "DNG", "tao": tao, "online": online, "ty_le": ty_le, "da_tang": da_tang, "diem": diem, "doi_ung": "Phường A", "phong_chinh": "IBB1"}


KHONG_PORT = pd.DataFrame(columns=["pop", "ngay", "tong", "dung", "trong"])


def test_vung_cua_pop_lay_theo_o_co_nhieu_hop_nhat():
    assert nhiet.o_cua_pop() == {}
    _nap()
    o = nhiet.o_cua_pop()
    chung = o_luoi.o_cua(*CHUNG)
    assert o["DNGP001"] == [chung] and chung not in o["DNGP002"] and len(o["DNGP002"]) == 1 and len(o["DNGP009"]) == 1


def test_mau_theo_chi_so_va_noi_ro_pop_khong_ve_duoc():
    _nap()
    rows = [_r("DNGP001", online=10, da_tang=20.0), _r("DNGP002", online=500, da_tang=-30.0, tao=300), _r("DNGP555", tao=100)]
    kq = nhiet.tinh(rows, KHONG_PORT, "online")
    assert set(kq["pop"]) == {"DNGP001", "DNGP002"} and kq["thieu"] == 1 and kq["phu"] == 80 and len(kq["o"]) == 2
    assert kq["pop"]["DNGP001"]["mau"] != kq["pop"]["DNGP002"]["mau"] and all(m in nhiet.XANH for m, _, _ in kq["giai"])
    tang = nhiet.tinh(rows, KHONG_PORT, "da_tang")["pop"]
    assert tang["DNGP001"]["mau"] == nhiet.TOT and tang["DNGP002"]["mau"] == nhiet.XAU
    assert nhiet.tinh([_r("DNGP001", da_tang=5.0)], KHONG_PORT, "da_tang")["pop"]["DNGP001"]["mau"] == nhiet.GIUA
    port = pd.DataFrame([{"pop": "DNGP001", "ngay": NAY, "tong": 32, "dung": 16, "trong": 16}, {"pop": "DNGP002", "ngay": NAY, "tong": 32, "dung": 32, "trong": 0}])
    kq = nhiet.tinh(rows, port, "port", "DNG")
    assert kq["pop"]["DNGP001"]["mau"] in nhiet.XANH and kq["pop"]["DNGP002"]["mau"] == nhiet.XAU and kq["pop"]["DNGP009"]["mau"] == nhiet.KHONG
    assert kq["giai"][0][1:] == (50.0, 50.0) and kq["giai"][-1] == (nhiet.XAU, "Hết port")
    assert kq["pop"]["DNGP009"]["dong"] is None, "POP có hạ tầng mà chưa có hợp đồng vẫn vẽ khi không lọc phường, POP"
    assert "DNGP009" not in nhiet.tinh(rows, port, "port", "QNM")["pop"] and "DNGP009" not in nhiet.tinh(rows, port, "port")["pop"]
    assert nhiet.tinh(rows, port, "bay")["pop"]["DNGP001"]["mau"] in nhiet.XANH, "chỉ số lạ gửi từ trình duyệt thì quay về mặc định"


def test_trang_tong_quan_ve_ban_do_va_bam_vung_mo_chi_tiet_theo_quyen(monkeypatch):
    from dash.exceptions import PreventUpdate
    from flask_login import login_user

    from app.ui.app import app
    from app.ui.pages import thitruong_tong_quan as tab
    den, df = tab.tab_db._du_lieu()
    pops = df[df["pop"].str.startswith("DNGP")]["pop"].value_counts().index[:3]
    ha_tang.luu(_har([_dong(f"{p}.0001/HW", 16, 4, 16.05 + i / 100, 108.20) for i, p in enumerate(pops)]), "map.har", "kiemthu", NAY)
    with app.server.test_request_context():
        _bat()
        login_user(_tk("phong", [_phong(0)]))
        du_lieu, giai, phu = tab.cb_ban_do("tq", "DNG", "", None, None, "online")
        assert set(du_lieu["pop"]) == set(pops) and giai and "Tô được 3 POP" in phu and "chưa có vị trí hộp cáp" in phu
        p = pops[0]
        assert du_lieu["pop"][p]["khoa"] == f"DNG|{p}" and any("Port trống 4 / 16" == c for c in du_lieu["pop"][p]["chu"])
        lop, tieu_de, than = tab.cb_mo_pop({"khoa": f"DNG|{p}", "lan": 1})
        assert lop == "modal mo" and p in tieu_de and "Dịch vụ khách hàng" not in repr(than) and "Cần giữ" not in repr(than)
        loc = tab.cb_ban_do("tq", "DNG", "", None, p, "port")
        assert set(loc[0]["pop"]) == {p} and "không đổi theo ô Kỳ" in loc[2] and loc[0]["vua"] == f"DNG||{p}"
        phuong, _ = tab.cb_loc_phuong("tq", "DNG", "QNM|Xã lạ")
        assert phuong and tab.cb_loc_phuong("tq", "DNG", "QNM|Xã lạ")[1] is None
        chon = phuong[0]["value"]
        hep = tab.tong_quan("DNG", "", chon)
        assert hep[1] and hep[3] == tab.tong_quan("DNG", "")[3], "bảng xếp hạng phường không thu theo ô Phường"
        assert len(tab.cb_loc_pop("tq", "DNG", chon, None)[0]) <= len(tab.cb_loc_pop("tq", "DNG", None, None)[0])
        for ham, tham in ((tab.cb_tong_quan, ("px", "", "", None, None)), (tab.cb_ban_do, ("dk", "", "", None, None, "online")), (tab.cb_mo_pop, (None,))):
            with pytest.raises(PreventUpdate):
                ham(*tham)


def test_chua_co_hop_cap_thi_noi_ro():
    from app.ui.pages import thitruong_tong_quan as tab
    du_lieu, giai, phu = tab.ban_do("", "", "", "", "online")
    assert du_lieu["o"] == [] and giai == [] and "Chưa nạp hộp cáp" in phu
