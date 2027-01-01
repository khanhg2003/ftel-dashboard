"""Bảng thi đua trên TV: 8 phòng (IBB8 tách khỏi IBB2), top 10 theo thâm niên, link chỉ để xem."""
from __future__ import annotations

import json

import pytest

from app import bang_tv, overview
from app import bao_cao_ngay as bc
from app import canh_bao as cb
from app import phong_online as po
from app.bo_nho import xoa

THANG, NGAY = "2026-09", 11


@pytest.fixture(scope="module")
def du_lieu():
    xoa("so_lieu")
    return bang_tv._du_lieu_ngay(f"{THANG}-{NGAY:02d}", False)


def _phong(du_lieu) -> dict:
    return {r["ten"]: r for r in du_lieu["phong"]}


def test_du_8_phong_va_ibb8_khong_bi_dem_hai_lan(du_lieu):
    phong = _phong(du_lieu)
    assert set(phong) == {"IBB1", "IBB2", "IBB3", "IBB4", "IBB5", "IBB6", "IBB7", "IBB8"}
    tq, _ = overview.bang_tong_quan(THANG, NGAY)
    tq = tq[tq.loai_dong == "data"].set_index("phong_code")
    assert sum(r["online"] for r in phong.values()) == int(tq.loc[bang_tv.phong_thi(), "online"].sum())
    assert phong["IBB2"]["online"] + phong["IBB8"]["online"] == int(tq.loc["IBB2", "online"])
    nhom = po.bang_nhan_su(THANG, NGAY)
    assert phong["IBB8"]["online"] == int(nhom[nhom.loai_dong == "total"].online.iloc[0])
    for ten in ("IBB1", "IBB7"):
        assert phong[ten]["online"] == int(tq.loc[ten, "online"])


def test_muc_tieu_ibb2_tru_phan_ibb8(du_lieu):
    phong = _phong(du_lieu)
    tq, _ = overview.bang_tong_quan(THANG, NGAY)
    goc = int(tq[tq.phong_code == "IBB2"].mt_internet.iloc[0])
    cua_ibb8 = bc.muc_tieu_thang(THANG, [po.MA])
    assert phong["IBB8"]["mt"] == cua_ibb8
    assert phong["IBB2"]["mt"] == (goc - cua_ibb8 if goc > cua_ibb8 else goc)


def test_phong_xep_theo_ti_le_dat(du_lieu):
    ds = du_lieu["phong"]
    ti_le = [r["online"] / r["mt"] if r["mt"] else -1 for r in ds]
    assert ti_le == sorted(ti_le, reverse=True)
    assert [r["hang"] for r in ds] == sorted(r["hang"] for r in ds) and ds[0]["hang"] == 1
    for r in ds:
        assert r["ht"] == (round(r["online"] / r["mt"] * 100) if r["mt"] else None)


def test_top_ca_nhan_theo_online_khong_co_truong_phong(du_lieu):
    nhom = bang_tv._nhan_su(THANG, NGAY)
    assert nhom and not (set(nhom) & cb.acc_truong_phong(nhom))
    for ma, tren in (("tren_12", True), ("duoi_12", False)):
        ds = du_lieu[ma]
        ung_vien = sorted((v["online"] for v in nhom.values() if bang_tv.tren_12_thang(v["tham_nien"]) == tren), reverse=True)
        assert [r["online"] for r in ds] == ung_vien[:10]
        assert all(r["online"] > 0 for r in ds)
    assert {v["phong"] for v in nhom.values()} <= set(bang_tv.phong_thi()) | {po.TEN}
    assert all(v["phong"] == po.TEN for a, v in nhom.items() if a in po.acc_nhom())


def test_tham_nien_tren_12_thang():
    assert bang_tv.tren_12_thang("13+")
    for bucket in ("1", "6", "7-12", "12", None, ""):
        assert not bang_tv.tren_12_thang(bucket)


def test_bang_diem_bang_nhau_thi_cung_hang():
    assert bang_tv._hang({"a": (5,), "b": (7,), "c": (5,), "d": (1,)}) == {"b": 1, "a": 2, "c": 2, "d": 4}


def test_link_chi_xem_khong_can_dang_nhap_va_cap_moi_thi_link_cu_chet():
    from app.ui.app import server
    khach = server.test_client()
    ma = bang_tv.ma_link()
    assert khach.get(f"/tv/{ma}").status_code == 200
    for tep in ("tv.js", "hieu_ung.js", "tv.css", "nen.jpg", "bong.png", "huy1.png", "huy2.png", "huy3.png"):
        assert khach.get(f"/tv/{tep}").status_code == 200, tep
    so = khach.get(f"/tv/{ma}/so")
    assert so.status_code == 200 and so.headers["Cache-Control"] == "no-store"
    d = json.loads(so.data)["du_lieu"]
    assert len(d["thong_diep"]) == 2 and d["thong_diep"][1] and "nap_luc" in d
    assert len(d["phong"]) == 8 and all(set(r) == {"ten", "online", "hang", "hang_truoc", "moi_vao"} for r in d["tren_12"])
    assert all("." not in r["ten"] and r["ten"] == r["ten"].upper() for r in d["tren_12"] + d["duoi_12"])
    assert khach.get("/tv/sai-ma").status_code == 404 and khach.get("/tv/sai-ma/so").status_code == 404
    assert khach.get("/quantri").status_code == 302          # mọi trang khác vẫn phải đăng nhập
    moi = bang_tv.cap_link_moi("kiemthu")
    assert moi != ma
    assert khach.get(f"/tv/{ma}").status_code == 404 and khach.get(f"/tv/{moi}").status_code == 200


def test_chi_tieu_ibb8_nhap_o_quan_tri_len_tv_ngay_va_khong_cong_them_vao_tong():
    from app.ui.pages.settings import _luu_target_rows, _target_rows

    def o(ma):
        return next(r for r in _target_rows(THANG)[1] if r["phong_code"] == ma)["internet"]

    def tv():
        return {r["ten"]: r["mt"] for r in bang_tv._du_lieu_ngay(f"{THANG}-{NGAY:02d}", False)["phong"]}

    cu, goc = o(po.MA), o("IBB2")
    ibb2_tong, _ = overview.bang_tong_quan(THANG, NGAY)
    try:
        _luu_target_rows(THANG, [{"phong_code": po.MA, "internet": 40, "camera": 9}], "test", xoa_o_trong=True)
        assert o(po.MA) == 40 and bc.muc_tieu_thang(THANG, [po.MA]) == 40
        assert tv()["IBB8"] == 40 and tv()["IBB2"] == int(goc) - 40
        sau, _ = overview.bang_tong_quan(THANG, NGAY)
        assert sau.mt_internet.sum() == ibb2_tong.mt_internet.sum()
        _luu_target_rows(THANG, [{"phong_code": po.MA, "internet": None}], "test", xoa_o_trong=True)
        assert o(po.MA) is None
    finally:
        _luu_target_rows(THANG, [{"phong_code": po.MA, "internet": cu}], "test", xoa_o_trong=True)

