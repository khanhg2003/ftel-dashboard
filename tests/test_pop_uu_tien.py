"""Bảng "POP nên đi trước": mỗi POP một mục đích, thứ tự xét theo năng lực rồi nhu cầu (CEO 09/12/2026)."""
from __future__ import annotations

from app.thi_truong import de_xuat, pop_uu_tien as pu
from app.thi_truong import dia_ban as db

C = {**de_xuat.MAC_DINH}


def _x(diem=70, tt="du", giu=False, so_ngay=5, da_tang=10.0, khu="DNG") -> dict:
    kd = {"khu": khu, "khu_ten": db.TEN_KHU[khu], "ten": "DNGP001", "khoa": "dngp001", "nhan": "DNGP001", "diem": diem, "hang": 1, "tao": 100, "online": 90, "online_lua": 90, "ty_le": 90.0,
          "da_tang": da_tang, "doi_ung": "Phường Hải Châu", "so_doi_ung": 1, "phong_chinh": "IBB1"}
    return {"kd": kd, "nl": {"tt": tt, "nhan": tt, "kt": None, "port": None}, "giu": giu, "dv_giu": False, "can": {"so_ngay": so_ngay, "phong_cuoi": ["IBB1"]},
            "roi_so": None, "roi_chi_so": None}


def test_tiem_nang_cao_con_port_thi_ban_het_port_thi_ha_tang():
    assert pu.chon_muc_dich(_x(diem=80), C) == "ban_moi"
    assert pu.chon_muc_dich(_x(diem=80, tt="het_port"), C) == "ha_tang"


def test_qua_tai_thi_xu_ly_chat_luong_chu_khong_ban():
    assert pu.chon_muc_dich(_x(diem=80, tt="qua_tai"), C) == "chat_luong"
    assert pu.chon_muc_dich(_x(diem=10, tt="qua_tai"), C) is None          # POP quá tải mà không đáng quan tâm thì không nêu


def test_can_giu_khach_thang_ban_neu_khong_qua_tai():
    assert pu.chon_muc_dich(_x(diem=80, giu=True), C) == "giu_khach"
    assert pu.chon_muc_dich(_x(diem=10, giu=True, tt="qua_tai"), C) == "chat_luong"


def test_thuong_hieu_chi_khi_lau_chua_ai_di_va_khong_tang():
    assert pu.chon_muc_dich(_x(diem=50, so_ngay=45, da_tang=-5.0), C) == "thuong_hieu"
    assert pu.chon_muc_dich(_x(diem=50, so_ngay=45, da_tang=20.0), C) is None
    assert pu.chon_muc_dich(_x(diem=50, so_ngay=3, da_tang=-5.0), C) is None
    assert pu.chon_muc_dich(_x(diem=50, so_ngay=45, da_tang=-5.0, khu="QNM") | {"can": None}, C) is None       # Quảng Nam chưa có số lần đi


def test_ly_do_noi_ro_so_va_cum_khong_co_thi_noi_thieu():
    ra = " ".join(pu.ly_do(_x(diem=80), None, "tháng 04/2026 đến 09/2026"))
    assert "100 hợp đồng" in ra and "Tiềm năng 80" in ra and "chưa có số theo POP" in ra
    assert "đấu nối" not in ra
