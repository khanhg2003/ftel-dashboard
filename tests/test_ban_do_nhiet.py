"""Bản đồ theo phường ở Tổng quan: ranh phường đúng chỗ, màu theo chỉ số, % port chỉ ghi khi đủ hộp cáp, bấm phường mở chi tiết. Hộp cáp trong test là tự bịa."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from tests.test_ha_tang import _dong, _har
from tests.test_thi_truong import NAY, _bat, _phong, _tk, pytestmark, sach  # noqa: F401

from app.thi_truong import ban_do_nhiet as nhiet
from app.thi_truong import dia_ban as db
from app.thi_truong import ha_tang, nang_luc
from app.thi_truong import nguon_dvkh as dv

HAI_CHAU, HOI_AN, BIEN = (16.0683, 108.2240), (15.8771, 108.3260), (16.10, 108.35)
HC, HA = dv.khoa("Phường Hải Châu"), dv.khoa("Phường Hội An")


def _r(ten, khu="DNG", tao=100, online=90, ty_le=90.0, da_tang=0.0, diem=50):
    return {"khoa": f"{khu}|{ten}", "ten": ten, "khu": khu, "tao": tao, "online": online, "ty_le": ty_le, "da_tang": da_tang, "diem": diem, "phong_chinh": "IBB1"}


def test_ranh_phuong_du_don_vi_va_dat_diem_dung_phuong():
    ranh = nhiet.doc_ranh()
    assert len(ranh) == 93 and all(v[0] == v[-1] and len(v) >= 4 for p in ranh.values() for v in p["vong"])
    thieu = [t for t in db._CO_DAU.split("|") if not any(dv.khoa(f"{x} {t}") in ranh for x in ("Phường", "Xã"))]
    assert thieu == ["Hoàng Sa"], "mọi phường, xã app biết tên đều phải có đường ranh (trừ đặc khu không có hợp đồng)"
    lat, lon = (np.array(x) for x in zip(HAI_CHAU, HOI_AN, BIEN))
    assert list(nhiet.phuong_cua(lat, lon)) == [HC, HA, ""]


def test_port_phuong_cong_hop_trong_ranh_va_chi_ghi_khi_du_hop_cap():
    df = pd.DataFrame([("Phường Hai Chau", "DNGP001")] * 9 + [("Phường Hai Chau", "DNGP777"), ("Phường Hội An", "DNGP002"), ("Phường Hội An", "DNGP888")], columns=["phuong", "pop"])
    assert nhiet.port_phuong(df) == {}
    ha_tang.luu(_har([_dong("DNGP001.0001/HW", 16, 8, *HAI_CHAU), _dong("DNGP001.0002/HW", 16, 8, *HAI_CHAU), _dong("DNGP002.0001/HW", 16, 0, *HOI_AN),
                      _dong("DNGP002.0002/HW", 16, 16, *BIEN)]), "map.har", "kiemthu", NAY)
    x = nhiet.port_phuong(df)
    assert set(x) == {HC, HA} and x[HC] == {"tong": 32, "trong": 16, "phu": 90.0, "du": True}
    assert x[HA] == {"tong": 16, "trong": 0, "phu": 50.0, "du": False}, "mới có hộp cho một nửa hợp đồng thì chưa đủ số; hộp ngoài mọi ranh không cộng vào đâu"
    mot = nhiet.port_phuong(df, "DNGP002")
    assert set(mot) == {HA} and mot[HA]["du"]


def test_mau_theo_chi_so_va_noi_ro_hop_dong_khong_ve_duoc():
    rows = [_r("Phường Hai Chau", online=10, da_tang=20.0), _r("Phường Hội An", khu="QNM", online=500, tao=300, da_tang=-30.0), _r("Quan Son Tra", tao=100)]
    kq = nhiet.tinh(rows, {}, "online")
    assert set(kq["phuong"]) == {"Phường Hải Châu", "Phường Hội An"} and kq["ngoai"] == 100 and kq["phu"] == 80
    assert kq["phuong"]["Phường Hải Châu"]["mau"] != kq["phuong"]["Phường Hội An"]["mau"] and all(m in nhiet.NHIET for m, _, _ in kq["giai"])
    tang = nhiet.tinh(rows, {}, "da_tang")["phuong"]
    assert tang["Phường Hải Châu"]["mau"] == nhiet.TOT and tang["Phường Hội An"]["mau"] == nhiet.XAU
    assert nhiet.tinh([_r("Phường Hải Châu", da_tang=5.0)], {}, "da_tang")["phuong"]["Phường Hải Châu"]["mau"] == nhiet.GIUA
    assert nhiet.tinh([_r("Phường Hải Châu", tao=db.MAU_TOI_THIEU - 1)], {}, "ty_le")["phuong"]["Phường Hải Châu"]["mau"] == nhiet.KHONG
    port = {HC: {"tong": 32, "trong": 16, "phu": 90.0, "du": True}, HA: {"tong": 32, "trong": 0, "phu": 100.0, "du": True}}
    kq = nhiet.tinh(rows, port, "port")
    assert kq["phuong"]["Phường Hải Châu"]["mau"] in nhiet.PORT_CON and kq["phuong"]["Phường Hội An"]["mau"] == nhiet.XAU
    assert kq["giai"][0][1:] == (50.0, 50.0) and kq["giai"][-1] == (nhiet.XAU, "Hết port")
    thieu = nhiet.tinh(rows, {HC: {**port[HC], "du": False}}, "port")["phuong"]
    assert thieu["Phường Hải Châu"]["mau"] == nhiet.KHONG and thieu["Phường Hội An"]["mau"] == nhiet.KHONG
    assert nhiet.tinh(rows, {}, "bay")["phuong"]["Phường Hải Châu"]["mau"] in nhiet.NHIET, "chỉ số lạ gửi từ trình duyệt thì quay về mặc định"


def test_trang_tong_quan_to_theo_phuong_va_bam_mo_chi_tiet_theo_quyen():
    from dash.exceptions import PreventUpdate
    from flask_login import login_user

    from app.ui.app import app
    from app.ui.pages import thitruong_tong_quan as tab
    _, df = tab.tab_db._du_lieu()
    cua = df[(df.khu == "DNG") & (df.phuong.map(dv.khoa) == HC)]
    pops = sorted(set(df[df.phuong.map(dv.khoa) == HC]["pop"]) - {""})
    ha_tang.luu(_har([_dong(f"{p}.0001/HW", 16, 4, *HAI_CHAU) for p in pops]), "map.har", "kiemthu", NAY)
    with app.server.test_request_context():
        _bat()
        login_user(_tk("phong", [_phong(0)]))
        du_lieu, giai, phu = tab.cb_ban_do("tq", "DNG", "", None, None, "online")
        x = du_lieu["phuong"]["Phường Hải Châu"]
        assert giai and "Tô theo phường" in phu and "OpenStreetMap" in phu and x["khoa"] == f"DNG|{cua.phuong.iloc[0]}"
        assert f"Port trống {4 * len(pops)} / {16 * len(pops)}" in x["chu"]
        assert "chưa đủ file hộp cáp" in tab.cb_ban_do("tq", "DNG", "", None, None, "port")[2]
        lop, tieu_de, than = tab.cb_mo_phuong({"khoa": x["khoa"], "lan": 1})
        assert lop == "modal mo" and "hai chau" in dv.khoa(tieu_de) and "Dịch vụ khách hàng" not in repr(than) and "Cần giữ" not in repr(than)
        loc = tab.cb_ban_do("tq", "DNG", "", x["khoa"], None, "online")[0]
        assert set(loc["phuong"]) == {"Phường Hải Châu"} and loc["vua"] == f"DNG|{x['khoa']}|"
        assert "trong ranh phường" in repr(tab.tong_quan("DNG", "", x["khoa"])[1])
        phuong, _ = tab.cb_loc_phuong("tq", "DNG", "QNM|Xã lạ")
        assert phuong and tab.cb_loc_phuong("tq", "DNG", "QNM|Xã lạ")[1] is None
        assert tab.tong_quan("DNG", "", x["khoa"])[3] == tab.tong_quan("DNG", "")[3], "bảng xếp hạng phường không thu theo ô Phường"
        assert len(tab.cb_loc_pop("tq", "DNG", x["khoa"], None)[0]) <= len(tab.cb_loc_pop("tq", "DNG", None, None)[0])
        for ham, tham in ((tab.cb_tong_quan, ("px", "", "", None, None)), (tab.cb_ban_do, ("dk", "", "", None, None, "online")), (tab.cb_mo_phuong, (None,))):
            with pytest.raises(PreventUpdate):
                ham(*tham)


def test_chua_co_hop_cap_thi_van_to_duoc_so_ban():
    from app.ui.pages import thitruong_tong_quan as tab
    du_lieu, giai, phu = tab.ban_do("", "", "", "", "online")
    assert du_lieu["phuong"] and giai
    assert all(x["mau"] == nhiet.KHONG for x in tab.ban_do("", "", "", "", "port")[0]["phuong"].values())


def test_cot_port_trong_cua_bang_phuong_trung_voi_ban_do():
    from app.ui.pages import thitruong_dia_ban as tab_db
    den, df = tab_db._du_lieu()
    pops = sorted(set(df[(df.phuong.map(dv.khoa) == HC)]["pop"]) - {""})
    ha_tang.luu(_har([_dong(f"{p}.0001/HW", 16, 4, *HAI_CHAU) for p in pops] + [_dong("DNGP999.0001/HW", 16, 16, *HOI_AN)]), "map.har", "kiemthu", NAY)
    ban_do, bang = nhiet.port_phuong(df), nang_luc.bang(den, NAY.date(), "phuong")["o"]
    assert ban_do[HC]["du"] and (bang[HC]["port"]["tong"], bang[HC]["port"]["trong"]) == (ban_do[HC]["tong"], ban_do[HC]["trong"]) == (16 * len(pops), 4 * len(pops))
    assert not ban_do[HA]["du"] and bang.get(HA, {}).get("port") is None, "phường chưa đủ file hộp cáp: bản đồ để xám thì bảng để trống"
    assert {k for k, x in bang.items() if x["port"]} == {k for k, x in ban_do.items() if x["du"]}, "không phường nào có số ở bảng mà bản đồ không có"


def test_bang_port_nap_tay_chi_dien_cho_phuong_khong_co_hop_cap():
    df = pd.DataFrame([("Phường Hai Chau", "DNGP001"), ("Phường Hai Chau", "DNGP005"), ("Xã Núi Thành", "QNMP001")], columns=["phuong", "pop"])
    nang_luc.luu_port(b"POP,Tong port,Port trong,Ngay\nDNGP005,99,99,01/12/2026\nQNMP001,8,1,01/12/2026\n", "p.csv", NAY.date(), "kiemthu", NAY)
    nui_thanh = dv.khoa("Xã Núi Thành")
    assert nhiet.port_phuong(df)[HC]["tong"] == 99, "chưa nạp hộp cáp nào thì gộp theo POP"
    ha_tang.luu(_har([_dong("DNGP001.0001/HW", 16, 8, *HAI_CHAU)]), "map.har", "kiemthu", NAY)
    x = nhiet.port_phuong(df)
    assert x[HC] == {"tong": 16, "trong": 8, "phu": 50.0, "du": False}, "phường có hộp cáp thì không trộn số nạp tay"
    assert x[nui_thanh] == {"tong": 8, "trong": 1, "phu": 100.0, "du": True, "tay": True}
    kq = nang_luc.tinh(df.assign(khu="DNG", online=True), pd.DataFrame(), nang_luc.doc_port_moi(), None, "phuong", NAY.date(), nang_luc.cai(), x)["o"]
    assert kq[nui_thanh]["port"]["trong"] == 1 and kq.get(HC, {}).get("port") is None
