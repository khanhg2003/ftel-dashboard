"""Nhắc ghi Nhật ký thị trường: đúng mốc giờ, đúng người, không gửi trùng, lỗi thì thử lại, số đỏ ở menu. Zalo được giả lập, không gửi gì thật."""
from __future__ import annotations

from datetime import datetime, time, timedelta

import pytest

from tests.test_nhat_ky import _dang_ky, _tho
from tests.test_thi_truong import NAY, _bat, _phong, _tk, pytestmark, sach  # noqa: F401  (pytestmark + fixture dọn bảng)

NGAY = NAY.date()


def _luc(sau: int = 0, gio: int = 18) -> datetime:
    return datetime.combine(NGAY + timedelta(days=sau), time(gio))


@pytest.fixture
def zalo(monkeypatch):
    """Người nhận giả + hộp thư giả. `hop["loi"] = True` thì mọi lần gửi đều hỏng."""
    from app import ban_tin, zalo_bot
    hop = {"tin": [], "loi": False}
    ds = {"truong_phong": [{"id": 1, "ten": "TP Một", "chat_id": "c1", "phong": [_phong(0)]}], "bgd": [{"id": 9, "ten": "BGĐ", "chat_id": "c9", "phong": []}]}
    monkeypatch.setattr(ban_tin, "ds_nguoi_nhan", lambda loai=None, chi_bat=False: ds.get(loai, []))

    def gui(chat_id, chu, **_):
        if hop["loi"]:
            raise zalo_bot.LoiZalo("Zalo không nhận.")
        hop["tin"].append((chat_id, chu))

    monkeypatch.setattr(zalo_bot, "gui_tin_du_phong", gui)
    return hop


def test_tat_cong_tac_thi_khong_gui_gi(zalo):
    from app.thi_truong import nhac_nhat_ky as nhac
    _dang_ky(_phong(0))
    _bat()
    assert nhac.chay(_luc())["bat"] is False
    assert len(nhac.chay(_luc(), kho=True)["tin"]) == 1, "chạy thử vẫn xem được tin dù chưa bật"
    assert zalo["tin"] == []


def test_nhac_chieu_ngay_di_va_sang_hom_sau_moi_moc_mot_lan(zalo):
    from app.thi_truong import nhac_nhat_ky as nhac
    _dang_ky(_phong(0))
    _bat(nhac=True)
    assert nhac.chay(_luc(0, 17))["gui"] == 0 and nhac.chay(_luc(0, 22))["gui"] == 0, "ngoài khung giờ"
    assert nhac.chay(_luc(0, 18))["gui"] == 1 and nhac.chay(_luc(0, 19))["gui"] == 0
    chat, chu = zalo["tin"][0]
    assert chat == "c1" and chu.startswith("NHẮC GHI NHẬT KÝ THỊ TRƯỜNG - " + _phong(0)) and "1 khu đi hôm nay" in chu
    assert nhac.chay(_luc(1, 7))["gui"] == 0
    assert nhac.chay(_luc(1, 8))["gui"] == 1 and nhac.chay(_luc(1, 9))["gui"] == 0
    assert zalo["tin"][1][1].startswith("NHẮC LẠI") and "hôm qua" in zalo["tin"][1][1]
    assert nhac.chay(_luc(2, 9))["gui"] == 0, "ngày thứ hai không nhắc"


def test_ghi_xong_hoac_khong_di_thi_thoi_nhac(zalo):
    from app.thi_truong import nhac_nhat_ky as nhac
    from app.thi_truong import nhat_ky as nk
    k0, k1 = _dang_ky(_phong(0)), _dang_ky(_phong(1), di=6)
    _bat(nhac=True)
    nk.luu(_tk("admin"), {"khu_id": k0}, _tho(), True, NAY)
    nk.khong_di(_tk("admin"), k1, NAY)
    assert nhac.chay(_luc())["gui"] == 0 and nhac.chay(_luc(3, 9))["gui"] == 0


def test_qua_hai_ngay_bao_ban_giam_doc_mot_lan_ke_ca_phong_khong_co_nguoi_nhan(zalo):
    from app.thi_truong import nhac_nhat_ky as nhac
    _dang_ky(_phong(0))
    _dang_ky(_phong(1), di=6)
    _bat(nhac=True)
    assert nhac.chay(_luc())["gui"] == 1, "phòng chưa có người nhận thì không có tin nhắc trưởng phòng"
    zalo["tin"].clear()
    assert nhac.chay(_luc(2, 9))["gui"] == 0
    assert nhac.chay(_luc(3, 9))["gui"] == 1 and nhac.chay(_luc(4, 9))["gui"] == 0
    chat, chu = zalo["tin"][0]
    assert chat == "c9" and f"• {_phong(0)}: 1 khu" in chu and f"• {_phong(1)}: 1 khu" in chu
    assert f"không được nhắc trực tiếp: {_phong(1)}." in chu
    assert nhac.chay(_luc(8, 9))["gui"] == 0, "quá 7 ngày thì thôi"


def test_gui_loi_thi_thu_lai_co_gioi_han(zalo, monkeypatch):
    from app.thi_truong import nhac_nhat_ky as nhac
    _dang_ky(_phong(0))
    _bat(nhac=True)
    zalo["loi"] = True
    assert nhac.chay(_luc())["loi"] == 1
    assert nhac.chay(_luc())["loi"] == 0, "vừa thử xong thì chưa thử lại"
    monkeypatch.setattr(nhac, "CHO_THU_LAI", timedelta(0))
    assert [nhac.chay(_luc())["loi"] for _ in range(3)] == [1, 1, 0], "tối đa 3 lần"
    assert "lỗi: Zalo không nhận." in nhac.tinh_trang()[1]


def test_so_do_o_menu_cho_truong_phong_khong_cho_ban_giam_doc(zalo, monkeypatch):
    from app.thi_truong import nhac_nhat_ky as nhac
    _dang_ky(_phong(0))
    _bat()
    monkeypatch.setattr(nhac, "gio_viet_nam", lambda: NAY)
    assert nhac.dem_menu(_tk("phong", [_phong(0)])) == 1
    assert nhac.dem_menu(_tk("phong", [_phong(1)])) == 0
    assert nhac.dem_menu(_tk("admin")) == 0
    from flask_login import login_user
    from app.ui.app import _sidebar, app
    with app.server.test_request_context():
        login_user(_tk("phong", [_phong(0)]))
        assert "1 khu chưa ghi nhật ký thị trường" in repr(_sidebar("/"))
    cau = nhac.tinh_trang()[0]
    assert f"đã có người nhận Zalo: {_phong(0)}." in cau and _phong(1) in cau.split("Chưa có:")[1]
