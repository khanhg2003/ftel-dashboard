"""Hạ tầng đọc từ HAR: chỉ lấy hộp cáp, thay theo chi nhánh, cộng port theo POP, chỉ BGĐ và trưởng phòng xem. Dữ liệu trong test là tự bịa."""
from __future__ import annotations

import base64
import json
from datetime import date

import pytest

from tests.test_thi_truong import NAY, _bat, _phong, _tk, may, pytestmark, sach  # noqa: F401

from app.thi_truong import doc_nguon, ha_tang, nang_luc, nguon


def _dong(ten, tong, trong, lat=16.06, lon=108.22, loai="3"):
    return {"id": ten, "name": ten, "type": loai, "porttotal": tong, "portused": tong - trong, "portfree": trong, "latlng": f"({lat}, {lon})"}


def _har(dong, nhanh="12", luc="2026-12-05T02:00:00.000Z", url=None, base=False) -> bytes:
    chu = json.dumps(json.dumps({"table": dong}))                    # hệ thống bọc JSON trong chuỗi
    noi_dung = {"text": base64.b64encode(chu.encode()).decode(), "encoding": "base64"} if base else {"text": chu}
    url = url or f"https://map.fpt.net/PON/LoadObjectPONByBranch?branchId={nhanh}&cabType=2"
    return json.dumps({"log": {"entries": [
        {"request": {"url": "https://mt0.google.com/vt?x=1"}, "response": {"content": {"text": "anh"}}},
        {"startedDateTime": luc, "request": {"url": url}, "response": {"content": noi_dung}}]}}).encode()


DONG = [_dong("DNGP001.0001/HW", 16, 4), _dong("dngp001.0002/ho", 16, 0, 16.061), _dong("DNGP002.0001/HW", 8, 8, 16.09, 108.15),
        _dong("DNGP001", 128, 50, loai="1"),                        # thiết bị cấp trên
        _dong("LALA", 8, 1),                                        # không ra mã POP
        _dong("DNGP003.0001/HW", 8, 9),                             # trống nhiều hơn tổng
        _dong("DNGP003.0002/HW", 8, 1, 21.0, 105.8),                # ngoài vùng
        {**_dong("DNGP003.0003/HW", 8, 1), "latlng": ""}]


def test_chi_lay_hop_cap_hop_le_va_tu_choi_file_khong_co_danh_sach():
    for base in (False, True):
        [c] = ha_tang.doc_har(_har(DONG, base=base))
        assert c["nhanh"] == "12" and c["ngay"] == date(2026, 12, 5) and c["bo"] == 5
        assert [h["ten"] for h in c["hop"]] == ["DNGP001.0001/HW", "DNGP001.0002/HO", "DNGP002.0001/HW"]
        assert c["hop"][0]["pop"] == "DNGP001"
    assert ha_tang.doc_har(_har(DONG, luc="2026-12-05T18:00:00Z"))[0]["ngay"] == date(2026, 12, 6), "ngày theo giờ Việt Nam"
    for xau in (b"khong phai json", b"{}", _har(DONG, url="https://gia-mao.example/PON/LoadObjectPONByBranch?branchId=12"),
                _har(DONG, url="https://map.fpt.net/PON/GetObjectDetailPON?id=1"), _har([])):
        with pytest.raises(doc_nguon.LoiNguon):
            ha_tang.doc_har(xau)


def test_luu_thay_dung_chi_nhanh_cong_port_theo_pop_va_go_duoc():
    nang_luc.luu_port(b"POP,Tong port,Port trong,Ngay\nDNGP001,8,8,01/12/2026\nDNGP005,8,1,01/12/2026\n", "p.csv", NAY.date(), "kiemthu", NAY)
    tin = ha_tang.luu(_har(DONG), "map.har", "kiemthu", NAY)
    assert "Đà Nẵng 1: 3 hộp cáp, còn trống 12 / 40 port, chụp ngày 05/12/2026." in tin
    port = nang_luc.doc_port_moi().set_index("pop")
    assert (port.loc["DNGP001", "tong"], port.loc["DNGP001", "trong"]) == (32, 4), "số hộp cáp mới hơn thay số nạp tay"
    assert port.loc["DNGP005", "trong"] == 1 and port.loc["DNGP002", "trong"] == 8
    ha_tang.luu(_har([_dong("DNGP007.0001/HW", 8, 2)], nhanh="13"), "dn2.har", "kiemthu", NAY)
    ha_tang.luu(_har([_dong("DNGP001.0009/HW", 8, 2)]), "moi.har", "kiemthu", NAY)
    assert sorted(ha_tang.doc_hop().ten) == ["DNGP001.0009/HW", "DNGP007.0001/HW"], "chỉ thay đúng chi nhánh có trong file"
    assert [x["ten"] for x in ha_tang.tom_tat()] == ["Đà Nẵng 1", "chi nhánh mã 13"]
    ls = [x for x in nang_luc.lich_su_nap() if x["loai"] == "ha_tang"]
    assert [x["ten_file"] for x in ls] == ["moi.har (Đà Nẵng 1)", "dn2.har (chi nhánh mã 13)"]
    assert "Từ map.fpt.net: Đà Nẵng 1 (1 hộp, 05/12)" in nguon.nguon(NAY.date())[4]["ghi_chu"]
    nang_luc.go_lan_nap(ls[0]["id"], "kiemthu")
    assert list(ha_tang.doc_hop().ten) == ["DNGP007.0001/HW"]
    assert nang_luc.doc_port_moi().set_index("pop").loc["DNGP001", "trong"] == 8, "gỡ rồi quay về số nạp tay"
    ha_tang.luu(_har([_dong("DNGP007.0002/HW", 8, 3)], nhanh="14", luc="2026-12-04T02:00:00Z"), "dn3.har", "kiemthu", NAY)
    p7 = nang_luc.doc_port_moi().set_index("pop").loc["DNGP007"]
    assert (p7.tong, p7.trong) == (16, 5), "một POP nằm ở hai chi nhánh chụp khác ngày thì cộng cả hai"
    with pytest.raises(doc_nguon.LoiNguon):
        ha_tang.luu(_har(DONG, luc="2031-01-01T00:00:00Z"), "x.har", "kiemthu", NAY)


def test_hop_trong_khung_xep_muc_va_qua_nhieu_thi_phai_phong_to(monkeypatch):
    assert ha_tang.trong_khung(15, 107, 17, 109) == {"hop": [], "nhieu": False, "den": None}
    ha_tang.luu(_har(DONG), "map.har", "kiemthu", NAY)
    kq = ha_tang.trong_khung(16.05, 108.2, 16.07, 108.23)
    assert [(h[5], h[2], h[3]) for h in kq["hop"]] == [("DNGP001.0001/HW", 4, 16), ("DNGP001.0002/HO", 0, 16)]
    assert kq["hop"][1][4] == "het" and kq["den"] == "05/12/2026" and not kq["nhieu"]
    monkeypatch.setattr(ha_tang, "TOI_DA_VE", 2)
    assert ha_tang.trong_khung(15, 107, 17, 109) == {"hop": [], "nhieu": True, "den": "05/12/2026"}


def test_duong_hop_cap_chi_ban_giam_doc_va_truong_phong_khi_da_mo(may, monkeypatch):
    from app import auth
    ha_tang.luu(_har(DONG), "map.har", "kiemthu", NAY)
    duong = "/thi-truong/ha-tang?s=16.05&w=108.2&n=16.07&e=108.23"
    r = may.get(duong)
    assert r.status_code in (302, 403) and b"DNGP001" not in r.data, "không đăng nhập (gồm sale dùng link) không lấy được"
    tai_khoan = {}
    monkeypatch.setattr(auth.login_manager, "_user_callback", lambda uid: tai_khoan["u"])
    with may.session_transaction() as phien:
        phien["_user_id"] = "1"
    p = _phong()
    for u in (_tk("phong", [p]), _tk("nvkd", [p]), _tk("operator"), _tk("dvkh"), _tk("online")):
        tai_khoan["u"] = u
        assert may.get(duong).status_code == 403, u.role
    tai_khoan["u"] = _tk("admin")
    r = may.get(duong)
    assert r.status_code == 200 and r.get_json()["hop"][0][5] == "DNGP001.0001/HW" and r.headers["Cache-Control"] == "no-store"
    assert may.get("/thi-truong/ha-tang?s=a").status_code == 400
    assert may.get(duong + "&z=abc").status_code == 400 and "cum" in may.get(duong + "&z=12").get_json()
    _bat()
    tai_khoan["u"] = _tk("phong", [p])
    assert may.get(duong).status_code == 200
    tai_khoan["u"] = _tk("nvkd", [p])
    assert may.get(duong).status_code == 403


def test_nap_file_har_qua_trang_nguon():
    from flask_login import login_user

    from app.ui.app import app
    from app.ui.pages import thitruong_nguon as tab
    noi_dung = "data:application/json;base64," + base64.b64encode(_har(DONG)).decode()
    with app.server.test_request_context():
        login_user(_tk("admin"))
        tin, moi, _ = tab.cb_nap_port(noi_dung, "map.HAR", "2026-12-05", 0)
        assert moi == 1 and "3 hộp cáp" in repr(tin)
        assert "Hạ tầng map.fpt.net" in repr(tab.lich_su())


def test_nhin_xa_thi_gop_cum_dem_tron_o_va_hop_le_van_hien_rieng(monkeypatch):
    ha_tang.luu(_har([_dong(f"DNGP001.{i:04d}/HW", 16, 4, 16.0601, 108.2201) for i in range(1, 6)] + [_dong("DNGP002.0001/HW", 8, 8, 16.09, 108.15)]), "map.har", "kiemthu", NAY)
    monkeypatch.setattr(ha_tang, "TOI_DA_VE", 2)
    kq = ha_tang.trong_khung(16.0, 108.1, 16.2, 108.3, 13)
    assert kq["cum"] == [[16.0601, 108.2201, 5]] and [h[5] for h in kq["hop"]] == ["DNGP002.0001/HW"] and kq["so"] == 6 and not kq["nhieu"]
    assert ha_tang.trong_khung(16.0602, 108.2202, 16.0605, 108.2205, 13)["cum"] == [[16.0601, 108.2201, 5]], "khung chỉ lấn vào một góc ô vẫn đếm đủ ô"


def test_hai_cum_sat_nhau_don_vao_cum_lon_va_khong_mat_hop():
    canh = ha_tang.O_CUM / 2 ** 13
    ria = round(1170 * canh, 6)                                                  # đúng ranh hai ô: hai nhóm cách nhau vài chục mét
    ha_tang.luu(_har([_dong(f"DNGP001.{i:04d}/HW", 8, 1, ria - 0.0002, 108.2201) for i in range(1, 8)]
                     + [_dong(f"DNGP002.{i:04d}/HW", 8, 1, ria + 0.0002, 108.2201) for i in range(1, 4)]), "map.har", "kiemthu", NAY)
    kq = ha_tang.trong_khung(16.0, 108.1, 16.2, 108.3, 13)
    assert [c[2] for c in kq["cum"]] == [10] and kq["cum"][0][0] == round(ria - 0.0002, 6) and not kq["hop"] and kq["so"] == 10


def test_dong_bo_truc_tiep_tu_map_fpt(may, monkeypatch):
    from app import auth
    assert may.post("/api/thi-truong/dong-bo-ha-tang", json={"nhanh": {"492": DONG}}).status_code == 403
    tai_khoan = {"u": _tk("admin")}
    monkeypatch.setattr(auth.login_manager, "_user_callback", lambda uid: tai_khoan["u"])
    with may.session_transaction() as phien:
        phien["_user_id"] = "1"
    r = may.post("/api/thi-truong/dong-bo-ha-tang", json={"nhanh": {"492": DONG}}, headers={"Origin": "http://map.fpt.net"})
    assert r.status_code == 200 and r.get_json()["ok"] and "Đà Nẵng 2: 3 hộp cáp" in r.get_json()["thong_bao"]
    assert r.headers["Access-Control-Allow-Origin"] == "http://map.fpt.net"
    opt = may.options("/api/thi-truong/dong-bo-ha-tang", headers={"Origin": "extension://abcdef"})
    assert opt.status_code == 204 and opt.headers["Access-Control-Allow-Origin"] == "extension://abcdef"
    tok = ha_tang.tao_ma_dong_bo("khong_ton_tai")
    assert ha_tang.kiem_ma_dong_bo(tok) is None and ha_tang.kiem_ma_dong_bo(tok + "x") is None
    z = may.get("/api/thi-truong/tai-tien-ich-map")
    assert z.status_code == 200 and z.data[:2] == b"PK"
    top = ha_tang.top_hop_pop("DNGP001", top=5)
    assert top and top[0]["pct_trong"] > 0 and top[0]["cum_hop"] >= 1 and top[0]["cum_trong"] >= top[0]["trong"]
