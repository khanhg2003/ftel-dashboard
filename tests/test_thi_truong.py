"""Bản đồ đi thị trường: lưới ô, link sale, đăng ký, luật màu / chặn, ghi điểm và đo đi trùng (xem app/thi_truong/)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import delete

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import DATA_DIR  # noqa: E402

pytestmark = pytest.mark.skipif(not (DATA_DIR / "kiemthu.db").exists(), reason="Chưa dựng được database kiểm thử (xem tests/conftest.py)")

NAY = datetime(2026, 12, 15, 10, 0)             # 10h sáng, trước hạn đăng ký 14h
LAT, LON = 16.0601, 108.2145


def _xoa():
    from app.db import session_scope
    from app.models import CaiDat
    from app.thi_truong import cai_dat, diem
    from app.bo_nho import xoa as xoa_nho
    from app.thi_truong.models import TtBuoi, TtDiem, TtDoiAi, TtDoiAiLenh, TtDoiAiNk, TtDoiAiPhanHoi, TtHaTang, TtKhu, TtKtViec, TtLink, TtNguonNap, TtNhac, TtNhatKy, TtO, TtPort, TtQuyet, TtRoiPop, TtThanhVien, dam_bao_bang
    dam_bao_bang()
    cai_dat.doc()
    with session_scope() as s:
        for b in (TtDiem, TtThanhVien, TtO, TtKhu, TtBuoi, TtLink, TtKtViec, TtPort, TtHaTang, TtRoiPop, TtNguonNap, TtQuyet, TtNhatKy, TtDoiAi, TtDoiAiNk, TtDoiAiLenh, TtDoiAiPhanHoi, TtNhac):
            s.execute(delete(b))
        s.execute(delete(CaiDat).where(CaiDat.khoa == cai_dat.KHOA))
    diem._ngay_da_don = None
    xoa_nho("thi_truong")


@pytest.fixture(autouse=True)
def sach():
    _xoa()
    yield
    _xoa()


def _tk(role: str, scope: list[str] | None = None, ten: str | None = None):
    from app.auth import SessionUser
    return SessionUser(SimpleNamespace(id=1, username=ten or f"kiemthu.{role}", ho_ten="Kiểm thử", role=role, ma_nv=None, session_version=0, scope=json.dumps(scope or [])))


def _cai() -> dict:
    from app.thi_truong import cai_dat
    return cai_dat.doc()


def _bat(**them):
    from app.thi_truong import cai_dat
    cai_dat.luu({"mo": True, **them}, "kiemthu")


def _phong(i: int = 0) -> str:
    from app.thi_truong import quyen
    return quyen.phong_ap_dung()[i]


def _sale(phong: str, i: int = 0) -> str:
    from app.thi_truong import danh_muc
    return danh_muc.ds_sale(phong, NAY.date())[i]["acc_norm"]


def _o(di: int = 0, dj: int = 0) -> str:
    from app.thi_truong import o_luoi
    h, c = o_luoi.tach_o(o_luoi.o_cua(LAT, LON))
    return f"{h + di}:{c + dj}"


def _khu(o: list[str], ten: str = "Đường thử", **them) -> dict:
    from app.thi_truong import danh_muc
    return {"ten": ten, "phuong": danh_muc.ds_phuong()[0]["gia_tri"], "loai": "khu", "o": o, **them}


def _tao(phong: str, o: list[str], ngay=None, now=NAY, user=None, nguoi=0, **them) -> dict:
    from app.thi_truong import buoi
    return buoi.tao_buoi(user or _tk("admin"), phong, ngay or now.date(), [_sale(phong, nguoi)], [_khu(o, **them)], now)


def _ms(luc: datetime) -> float:
    """Giờ VN -> mili giây kiểu Date.now() của điện thoại."""
    from app.thoi_gian import LECH_GIO_VN
    return (luc - LECH_GIO_VN - datetime(1970, 1, 1)).total_seconds() * 1000


def _diem(o: str, luc: datetime, so: int, sai_so: float = 12, **them) -> dict:
    from app.thi_truong import o_luoi
    lat, lon = o_luoi.tam_o(o)
    return {"ma": f"diem-thu-{so:04d}", "lat": lat + so % 5 * 0.0002, "lon": lon, "sai_so": sai_so, "luc": _ms(luc), "hanh_dong": ["sticker"], **them}


def _link(phong: str, nguoi: int = 0) -> dict:
    from app.thi_truong import link
    acc = _sale(phong, nguoi)
    r = next(x for x in link.ds_link(_tk("admin"), phong, NAY.date(), NAY) if x["acc_norm"] == acc)
    return link.doc_link(r["ma"])


def _di(phong: str, o: str, luc: datetime, so_diem: int = 3, nguoi: int = 0, goc: int = 0, tao: bool = True) -> list[dict]:
    """Phòng đăng ký ô `o` ngày của `luc` rồi sale ghi `so_diem` điểm cách nhau 2 phút."""
    from app.thi_truong import diem
    if tao:
        _tao(phong, [o], ngay=luc.date(), now=luc.replace(hour=8), nguoi=nguoi)
    ds = [_diem(o, luc + timedelta(minutes=2 * i), goc + i) for i in range(so_diem)]
    return diem.ghi_diem(_link(phong, nguoi), ds, luc + timedelta(minutes=2 * so_diem))


# ------------------------------------------------------------------ lưới, phòng áp dụng, cài đặt
def test_luoi_o_khoang_200m_va_doi_qua_lai():
    from app.thi_truong import o_luoi
    o = o_luoi.o_cua(LAT, LON)
    assert o_luoi.o_cua(*o_luoi.tam_o(o)) == o and o_luoi.o_hop_le(o) and not o_luoi.o_hop_le("1:2") and not o_luoi.o_hop_le("abc")
    h, c = o_luoi.tach_o(o)
    ngang = o_luoi.khoang_cach_m(*o_luoi.tam_o(o), *o_luoi.tam_o(f"{h}:{c + 1}"))
    doc = o_luoi.khoang_cach_m(*o_luoi.tam_o(o), *o_luoi.tam_o(f"{h + 1}:{c}"))
    assert 195 < ngang < 205 and 195 < doc < 205


def test_chi_ap_dung_phong_ban_hang_dng_va_quyen_theo_cong_tac():
    from app.thi_truong import quyen
    ds = quyen.phong_ap_dung()
    assert ds and all(c.startswith("IBB") for c in ds)                     # không có phòng Quảng Nam, kỹ thuật, CSKH, ECOM
    tp = _tk("phong", [ds[0], "TAMKY"])
    assert quyen.phong_cua(tp) == [ds[0]] and quyen.phong_cua(_tk("admin")) == ds and quyen.phong_cua(_tk("nvkd", [ds[0]])) == []
    assert not quyen.duoc_vao(tp) and quyen.duoc_vao(_tk("admin"))        # mặc định TẮT với trưởng phòng
    assert not tp.duoc_di_thi_truong
    _bat()
    assert quyen.duoc_vao(tp) and tp.duoc_di_thi_truong and not _tk("nvkd", [ds[0]]).duoc_di_thi_truong and not _tk("operator").duoc_di_thi_truong


def test_tai_khoan_ky_thuat_khong_thay_muc_nay_ke_ca_khi_mo():
    from app.auth import ADMIN_USERNAME
    from app.thi_truong import quyen
    kt = _tk("admin", ten=ADMIN_USERNAME)
    for mo in (False, True):
        if mo:
            _bat()
        assert not quyen.duoc_vao(kt) and not kt.duoc_di_thi_truong and quyen.phong_cua(kt) == [] and not quyen.la_bgd(kt)
    assert _tk("admin", ten="bgd.thu").duoc_di_thi_truong


def test_cai_dat_mac_dinh_tat_va_chan_gia_tri_vo_ly():
    from app.thi_truong import cai_dat
    assert cai_dat.doc()["mo"] is False and cai_dat.doc()["chan"] is False and cai_dat.doc()["ngay_do"] == 10
    with pytest.raises(ValueError):
        cai_dat.luu({"ngay_do": 0}, "x")
    with pytest.raises(ValueError):
        cai_dat.luu({"ngay_do": 40, "ngay_vang": 30}, "x")
    with pytest.raises(ValueError):
        cai_dat.luu({"o_toi_da": "nhiều"}, "x")
    assert cai_dat.luu({"ngay_do": 10, "chan": True, "la_gi": 1}, "x")["ngay_do"] == 10 and cai_dat.doc()["chan"] is True


# ------------------------------------------------------------------ link sale
def test_link_dung_chu_ky_gan_mot_may_va_cap_moi_lam_hong_link_cu():
    from app.thi_truong import link
    p = _phong()
    u = _tk("admin")
    r = link.ds_link(u, p, NAY.date(), NAY)[0]
    assert link.doc_link(r["ma"])["acc_norm"] == r["acc_norm"]
    sai = r["ma"][:-1] + ("0" if r["ma"][-1] != "0" else "1")
    assert link.doc_link(sai) is None and link.doc_link("1.1") is None and link.doc_link("") is None and link.doc_link(None) is None
    lid = link.doc_link(r["ma"])["id"]
    assert not link.gan_may(lid, "ngan", NAY)
    assert link.gan_may(lid, "may-thu-nhat-1234567", NAY) and link.gan_may(lid, "may-thu-nhat-1234567", NAY) and not link.gan_may(lid, "may-thu-hai-1234567", NAY)
    link.doi_may(u, r["acc_norm"], cap_moi=False)
    assert link.doc_link(r["ma"]) and link.gan_may(lid, "may-thu-hai-1234567", NAY)
    link.doi_may(u, r["acc_norm"], cap_moi=True)
    assert link.doc_link(r["ma"]) is None
    assert link.ds_link(u, p, NAY.date(), NAY)[0]["ma"] != r["ma"]


def test_truong_phong_chi_quan_ly_link_phong_minh():
    from app.thi_truong import link
    _bat()
    tp = _tk("phong", [_phong(0)])
    with pytest.raises(link.LoiLink):
        link.ds_link(tp, _phong(1), NAY.date(), NAY)
    r = link.ds_link(_tk("admin"), _phong(1), NAY.date(), NAY)[0]
    with pytest.raises(link.LoiLink):
        link.doi_may(tp, r["acc_norm"], cap_moi=True)


# ------------------------------------------------------------------ đăng ký
def test_dang_ky_kiem_quyen_ngay_gio_va_gioi_han():
    from app.thi_truong import buoi
    p, p2 = _phong(0), _phong(1)
    with pytest.raises(buoi.LoiDangKy, match="đang tắt"):
        _tao(p, [_o()], user=_tk("phong", [p]))
    _bat()
    tp = _tk("phong", [p])
    with pytest.raises(buoi.LoiDangKy, match="không đăng ký được"):
        _tao(p2, [_o()], user=tp)
    with pytest.raises(buoi.LoiDangKy, match="đã qua"):
        _tao(p, [_o()], ngay=NAY.date() - timedelta(days=1))
    with pytest.raises(buoi.LoiDangKy, match="tối đa 2 ngày"):
        _tao(p, [_o()], ngay=NAY.date() + timedelta(days=3))
    with pytest.raises(buoi.LoiDangKy, match="Đã quá 14h"):
        _tao(p, [_o()], now=NAY.replace(hour=14), user=tp)
    with pytest.raises(buoi.LoiDangKy, match="tối đa 15 ô"):
        _tao(p, [_o(0, i) for i in range(16)], user=tp)
    with pytest.raises(buoi.LoiDangKy, match="tối đa 2 khu"):
        buoi.tao_buoi(tp, p, NAY.date(), [_sale(p)], [_khu([_o(i)], f"K{i}") for i in range(3)], NAY)
    with pytest.raises(buoi.LoiDangKy, match="chưa chọn phường"):
        buoi.tao_buoi(tp, p, NAY.date(), [_sale(p)], [{**_khu([_o()]), "phuong": "Phuong Bia Dat"}], NAY)
    with pytest.raises(buoi.LoiDangKy, match="chưa chọn ô"):
        buoi.tao_buoi(tp, p, NAY.date(), [_sale(p)], [_khu(["1:2", "x"])], NAY)
    with pytest.raises(buoi.LoiDangKy, match="Chưa chọn sale"):
        buoi.tao_buoi(tp, p, NAY.date(), [_sale(p2)], [_khu([_o()])], NAY)       # sale phòng khác không tính
    with pytest.raises(buoi.LoiDangKy, match="Chỉ Ban Giám đốc tạo được chiến dịch"):
        buoi.tao_buoi(tp, p, NAY.date(), [_sale(p)], [_khu([_o()])], NAY, "Chiến dịch X")
    assert _tao(p, [_o()], user=tp)["buoi_id"]
    with pytest.raises(buoi.LoiDangKy, match="buổi khác"):
        _tao(p, [_o(5)], user=tp)                                              # cùng người, cùng ngày
    assert _tao(p, [_o(5)], now=NAY.replace(hour=15), nguoi=1)["buoi_id"]       # BGĐ đăng ký sau 14h được


# ------------------------------------------------------------------ ghi điểm
def test_ghi_diem_hop_le_trung_lap_sai_so_va_ghi_chu_che_so():
    from app.db import session_scope
    from app.thi_truong import diem
    from app.thi_truong.models import TtDiem
    p = _phong()
    _tao(p, [_o()])
    lk, t = _link(p), NAY.replace(hour=16)
    ds = [_diem(_o(), t, 1, ghi_chu="khách hẹn 0905 123 456 gọi lại"), _diem(_o(), t + timedelta(seconds=20), 1 + 5), _diem(_o(), t + timedelta(minutes=5), 2, sai_so=180),
          _diem(_o(), t + timedelta(minutes=9), 3, hanh_dong=[])]
    kq = {r["ma"]: r for r in diem.ghi_diem(lk, ds, t + timedelta(minutes=10))}
    assert kq["diem-thu-0001"]["hop_le"] is True and kq["diem-thu-0001"]["trong_khu"] is True
    assert kq["diem-thu-0006"]["hop_le"] is False and "Bấm lặp" in kq["diem-thu-0006"]["canh_bao"]
    assert kq["diem-thu-0002"]["hop_le"] is False and "kém chính xác" in kq["diem-thu-0002"]["canh_bao"]
    assert kq["diem-thu-0003"]["ok"] is False
    lai = diem.ghi_diem(lk, ds[:1], t + timedelta(minutes=20))           # điện thoại gửi lại khi có mạng: không ghi trùng
    assert lai[0]["ok"] and lai[0]["hop_le"] is True
    with session_scope() as s:
        dong = s.query(TtDiem).all()
        assert len(dong) == 3
        assert "0905" not in dong[0].ghi_chu and "[số đã ẩn]" in dong[0].ghi_chu
    assert diem.so_diem_hom_nay(lk["acc_norm"], t.date()) == {"hop_le": 1, "khong_hop_le": 2}


def test_ghi_diem_tu_choi_ngoai_khung_qua_cu_va_khong_co_buoi_canh_bao_di_nhanh():
    from app.thi_truong import diem
    p = _phong()
    lk, t = _link(p), NAY.replace(hour=16)
    assert "chưa có tên trong buổi" in diem.ghi_diem(lk, [_diem(_o(), t, 1)], t)[0]["loi"]
    _tao(p, [_o()])
    assert "không nằm trong khu vực" in diem.ghi_diem(lk, [{**_diem(_o(), t, 2), "lat": 21.0}], t)[0]["loi"]
    assert "quá 24 giờ" in diem.ghi_diem(lk, [_diem(_o(), t - timedelta(hours=30), 3)], t)[0]["loi"]
    assert "Thiếu vị trí" in diem.ghi_diem(lk, [{"ma": "diem-thu-0099"}], t)[0]["loi"]
    diem.ghi_diem(lk, [_diem(_o(), t, 4)], t)
    nhanh = diem.ghi_diem(lk, [_diem(_o(0, 25), t + timedelta(seconds=90), 5)], t + timedelta(minutes=2))[0]   # 5 km trong 90 giây
    assert nhanh["hop_le"] is True and nhanh["canh_bao"] == "Di chuyển nhanh bất thường" and nhanh["trong_khu"] is False


def test_don_toa_do_sau_6_thang_giu_lai_o():
    from app.db import session_scope
    from app.thi_truong import diem
    from app.thi_truong.models import TtDiem
    p = _phong()
    t = NAY.replace(hour=16)
    _di(p, _o(), t)
    assert diem.don_toa_do_cu(t + timedelta(days=100), ep=True) == 0
    assert diem.don_toa_do_cu(t + timedelta(days=200), ep=True) == 3
    with session_scope() as s:
        assert all(d.lat is None and d.lon is None and d.o == _o() for d in s.query(TtDiem).all())


# ------------------------------------------------------------------ màu ô, chặn, duyệt
def _mau(phong: str, o: str, now: datetime = NAY) -> dict:
    from app.thi_truong import luat
    return luat.BoiCanh(now.date(), now).cham({"loai": "o", "o": o, "lat": None, "lon": None}, phong)


@pytest.mark.parametrize("cach,mau", [(1, "do"), (10, "do"), (11, "vang"), (20, "vang"), (21, "xanh")])
def test_mau_o_theo_so_ngay_phong_khac_da_di(cach, mau):
    _di(_phong(0), _o(), (NAY - timedelta(days=cach)).replace(hour=16))
    assert _mau(_phong(1), _o())["mau"] == mau
    assert _mau(_phong(1), _o(0, 3))["mau"] == "xanh"
    rieng = _mau(_phong(0), _o())                           # phòng mình: không bao giờ đỏ / vàng vì chính mình
    assert rieng["mau"] == "xanh" and bool(rieng["nhac"]) == (cach <= 10)


def test_duoi_3_diem_hop_le_chua_tinh_la_da_di():
    _di(_phong(0), _o(), (NAY - timedelta(days=2)).replace(hour=16), so_diem=2)
    assert _mau(_phong(1), _o())["mau"] == "xanh"


def test_dang_giu_va_tu_nha_cho_luc_16h_neu_chua_co_diem():
    _tao(_phong(0), [_o()])
    assert _mau(_phong(1), _o())["mau"] == "do" and "đang giữ" in _mau(_phong(1), _o())["ly_do"]
    assert _mau(_phong(1), _o(), NAY.replace(hour=16, minute=5))["mau"] == "xanh"
    _di(_phong(0), _o(), NAY.replace(hour=14), so_diem=1, tao=False)    # đã có điểm: vẫn giữ sau 16h
    assert _mau(_phong(1), _o(), NAY.replace(hour=17))["mau"] == "do"


def test_buoi_tao_muon_van_giu_toi_thieu_2_gio():
    from app.thi_truong import buoi
    muon = NAY.replace(hour=17)
    _tao(_phong(0), [_o()], now=muon)
    assert _mau(_phong(1), _o(), muon.replace(hour=18))["mau"] == "do" and buoi.ds_buoi(NAY.date(), NAY.date(), muon)[0]["khu"][0]["hieu_luc"] == "giu"
    assert _mau(_phong(1), _o(), muon.replace(hour=19, minute=1))["mau"] == "xanh"


def test_giu_cho_ngay_sau_cung_chan_phong_khac_di_hom_nay():
    _tao(_phong(0), [_o()], ngay=NAY.date() + timedelta(days=2))
    assert _mau(_phong(1), _o())["mau"] == "do"


def test_giai_doan_ghi_nhan_chi_canh_bao_khong_chan():
    _di(_phong(0), _o(), (NAY - timedelta(days=3)).replace(hour=16))
    _bat()
    kq = _tao(_phong(1), [_o()], user=_tk("phong", [_phong(1)]))
    assert kq["cho_duyet"] == [] and any("đi ngày" in c for c in kq["canh_bao"])


def test_bat_chan_o_do_can_ly_do_va_cho_bgd_duyet():
    from app.thi_truong import buoi
    _di(_phong(0), _o(), (NAY - timedelta(days=3)).replace(hour=16))
    _bat(chan=True)
    tp = _tk("phong", [_phong(1)])
    with pytest.raises(buoi.LoiDangKy, match="ô đỏ nên phải ghi lý do"):
        _tao(_phong(1), [_o()], user=tp)
    kq = _tao(_phong(1), [_o()], user=tp, ly_do="Khách hẹn lắp nhiều nhà")
    assert kq["cho_duyet"] == ["Đường thử"]
    khu = buoi.ds_buoi(NAY.date(), NAY.date(), NAY)[0]["khu"][0]
    assert khu["hieu_luc"] == "cho_duyet"
    with pytest.raises(buoi.LoiDangKy, match="Chỉ Ban Giám đốc"):
        buoi.duyet_khu(tp, khu["id"], True, NAY)
    buoi.duyet_khu(_tk("admin"), khu["id"], False, NAY)
    assert buoi.ds_buoi(NAY.date(), NAY.date(), NAY)[0]["khu"][0]["hieu_luc"] == "tu_choi"
    assert _mau(_phong(2), _o(0, 0))["ly_do"].startswith(_phong(0))     # khu bị từ chối không giữ chỗ


def test_bat_chan_o_vang_can_ly_do_nhung_khong_cho_duyet():
    from app.thi_truong import buoi
    _di(_phong(0), _o(), (NAY - timedelta(days=20)).replace(hour=16))
    _bat(chan=True)
    tp = _tk("phong", [_phong(1)])
    with pytest.raises(buoi.LoiDangKy, match="ô vàng"):
        _tao(_phong(1), [_o()], user=tp)
    assert _tao(_phong(1), [_o()], user=tp, ly_do="Dự án mới")["cho_duyet"] == []


def test_cung_chien_dich_khong_tinh_trung():
    from app.thi_truong import buoi, luat, theo_doi
    p0, p1 = _phong(0), _phong(1)
    for p in (p0, p1):
        buoi.tao_buoi(_tk("admin"), p, NAY.date(), [_sale(p)], [_khu([_o()])], NAY, "Phủ Hải Châu")
    assert luat.BoiCanh(NAY.date(), NAY).cham({"loai": "o", "o": _o(), "lat": None, "lon": None}, p1, "Phủ Hải Châu")["mau"] == "xanh"
    for i, p in enumerate((p0, p1)):
        _di(p, _o(), NAY.replace(hour=15 + i), goc=10 * i, tao=False)
    assert theo_doi.chi_so(NAY.date(), NAY.date())["so_trung"] == 0


def test_chung_cu_khong_khoa_ca_o_va_hai_diem_gan_la_mot_toa():
    from app.thi_truong import buoi, luat, o_luoi
    lat, lon = o_luoi.tam_o(_o())
    p0, p1 = _phong(0), _phong(1)
    cc = {**_khu([], "Chung cư A"), "loai": "chung_cu", "lat": lat, "lon": lon}
    buoi.tao_buoi(_tk("admin"), p0, NAY.date(), [_sale(p0)], [cc], NAY)
    _di(p0, _o(), NAY.replace(hour=15), tao=False)
    bc = luat.BoiCanh((NAY + timedelta(days=20)).date(), NAY + timedelta(days=20))
    assert bc.cham({"loai": "o", "o": _o(), "lat": None, "lon": None}, p1)["mau"] == "xanh"          # đường quanh toà nhà không bị khoá
    gan = {"loai": "cc", "o": _o(), "lat": lat + 0.0003, "lon": lon}                                  # cách ~33 m: cùng toà, chung cư khoá 30 ngày
    assert bc.cham(gan, p1)["mau"] == "do"
    assert bc.cham({"loai": "cc", "o": _o(0, 1), "lat": lat, "lon": lon + 0.002}, p1)["mau"] == "xanh"


def test_chung_cu_tinh_diem_theo_ban_kinh_ke_ca_diem_roi_sang_o_ben():
    from app.thi_truong import buoi, diem, luat, o_luoi
    lat, lon = o_luoi.tam_o(_o())
    lon_cc = lon + 0.45 * o_luoi.BUOC_KINH                                                     # chỗ chấm sát mép đông của ô
    p0, p1 = _phong(0), _phong(1)
    cc = {**_khu([], "Chung cư B"), "loai": "chung_cu", "lat": lat, "lon": lon_cc}
    buoi.tao_buoi(_tk("admin"), p0, NAY.date(), [_sale(p0)], [cc], NAY)
    luc = NAY.replace(hour=15)
    ben_canh = [{**_diem(_o(0, 1), luc + timedelta(minutes=2 * i), i), "lat": lat + i * 0.0002, "lon": lon + 0.7 * o_luoi.BUOC_KINH} for i in range(3)]
    xa = {**_diem(_o(), luc + timedelta(minutes=10), 9), "lat": lat, "lon": lon - 0.45 * o_luoi.BUOC_KINH}          # cùng ô nhưng cách toà ~180 m
    kq = diem.ghi_diem(_link(p0), [*ben_canh, xa], luc + timedelta(minutes=12))
    assert [x["trong_khu"] for x in kq] == [True, True, True, False] and kq[0]["o"] == _o(0, 1)
    assert [(v["loai"], v["ten"]) for v in luat.lan_di(NAY.date(), NAY.date())] == [("cc", "Chung cư B")]
    b = buoi.ds_buoi(NAY.date(), NAY.date(), NAY.replace(hour=18))[0]
    assert b["so_diem"] == 4 and (b["khu"][0]["hieu_luc"], b["khu"][0]["o_da_di"]) == ("da_di", 1)
    assert luat.dang_giu(NAY.date(), NAY.date(), NAY.replace(hour=18), {**_cai(), "diem_toi_thieu": 3}), "có điểm quanh toà thì không tự nhả"
    bc = luat.BoiCanh((NAY + timedelta(days=1)).date(), NAY + timedelta(days=1))
    assert bc.cham({"loai": "o", "o": _o(0, 1), "lat": None, "lon": None}, p1)["mau"] == "xanh", "ô bên cạnh không bị khoá"
    assert bc.cham({"loai": "cc", "o": _o(), "lat": lat, "lon": lon_cc}, p1)["mau"] == "do"
    khus = [{"loai": "chung_cu", "lat": lat, "lon": lon_cc, "o": {_o()}}]
    assert luat.toa_cua_diem(khus, _o(), None, None, 100) is khus[0] and luat.toa_cua_diem(khus, _o(0, 1), None, None, 100) is None


def test_dang_ky_duoc_phuong_quang_nam():
    from app.thi_truong import buoi, danh_muc
    ds = danh_muc.ds_phuong()
    qnm = [p for p in ds if p["khu"] == "QNM"]
    assert ds[0]["khu"] == "DNG" and qnm and all(p["nhan"].endswith("Quảng Nam") for p in qnm)
    assert [p["khu"] for p in ds] == sorted((p["khu"] for p in ds), key=lambda k: k != "DNG")
    p0 = _phong(0)
    khu = {**_khu([_o()]), "phuong": qnm[0]["gia_tri"]}
    assert buoi.tao_buoi(_tk("admin"), p0, NAY.date(), [_sale(p0)], [khu], NAY)["buoi_id"]


# ------------------------------------------------------------------ đo đi trùng, theo dõi, huỷ
def test_ty_le_di_trung_va_o_moi():
    from app.thi_truong import theo_doi
    p0, p1 = _phong(0), _phong(1)
    _di(p0, _o(), (NAY - timedelta(days=10)).replace(hour=16))
    _di(p1, _o(), (NAY - timedelta(days=2)).replace(hour=16), goc=20)          # trùng (cách 8 ngày)
    _di(p1, _o(0, 4), (NAY - timedelta(days=1)).replace(hour=16), goc=40)      # ô mới
    cs = theo_doi.chi_so((NAY - timedelta(days=6)).date(), NAY.date())
    assert (cs["so_lan"], cs["so_trung"], cs["o_moi"]) == (2, 1, 1) and cs["pct"] == 50
    assert cs["phong"][p1] == {"so_lan": 2, "so_trung": 1}
    ds = theo_doi.o_da_di((NAY - timedelta(days=30)).date(), NAY.date())
    assert len(ds) == 2 and next(x for x in ds if x["o"] == _o())["trung"] is True


def test_theo_ngay_chi_tra_phong_duoc_xem_va_giu_dong_sale_chua_ghi():
    from app.thi_truong import buoi, theo_doi
    p0, p1 = _phong(0), _phong(1)
    buoi.tao_buoi(_tk("admin"), p0, NAY.date(), [_sale(p0, 0), _sale(p0, 1)], [_khu([_o()])], NAY)
    _tao(p1, [_o(8)])
    _di(p0, _o(), NAY.replace(hour=15), tao=False)
    d = theo_doi.theo_ngay(NAY.date(), [p0], NAY.replace(hour=18))
    assert {r["phong"] for r in d["sale"]} == {p0} and len(d["sale"]) == 2 and {r["so_diem"] for r in d["sale"]} == {0, 3}
    assert all(x["phong"] == p0 for x in d["diem"]) and len(d["diem"]) == 3


def test_huy_buoi_chi_khi_chua_co_diem_va_dung_quyen():
    from app.thi_truong import buoi
    p0, p1 = _phong(0), _phong(1)
    _bat()
    b = _tao(p0, [_o()])["buoi_id"]
    with pytest.raises(buoi.LoiDangKy, match="không huỷ được"):
        buoi.huy_buoi(_tk("phong", [p1]), b, NAY)
    buoi.huy_buoi(_tk("phong", [p0]), b, NAY)
    assert buoi.ds_buoi(NAY.date(), NAY.date(), NAY) == [] and _mau(p1, _o())["mau"] == "xanh"
    b2 = _tao(p0, [_o()])["buoi_id"]
    _di(p0, _o(), NAY.replace(hour=15), so_diem=1, tao=False)
    with pytest.raises(buoi.LoiDangKy, match="đã có điểm"):
        buoi.huy_buoi(_tk("admin"), b2, NAY)


# ------------------------------------------------------------------ đường không đăng nhập của sale
@pytest.fixture
def may(monkeypatch):
    """Máy khách Flask KHÔNG đăng nhập, đồng hồ đặt ở NAY 16h30."""
    from app import thoi_gian
    from app.ui.app import server
    monkeypatch.setattr(thoi_gian, "gio_viet_nam", lambda: NAY.replace(hour=16, minute=30))
    return server.test_client()


def _ma(phong: str, nguoi: int = 0) -> str:
    from app.thi_truong import link
    acc = _sale(phong, nguoi)
    return next(x for x in link.ds_link(_tk("admin"), phong, NAY.date(), NAY) if x["acc_norm"] == acc)["ma"]


def test_trang_sale_mo_duoc_khong_dang_nhap_nhung_du_lieu_can_link_dung(may):
    p = _phong()
    _tao(p, [_o()])
    ma = _ma(p)
    trang = may.get(f"/thi-truong/s/{ma}")
    assert trang.status_code == 200 and "Ghi điểm tại đây" in trang.get_data(as_text=True) and trang.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert may.get("/thi-truong/sale.js").status_code == 200
    than = {"ma": ma, "may": "may-thu-nhat-1234567"}
    r = may.post("/api/thi-truong/toi", json=than)
    assert r.status_code == 403 and "đang tắt" in r.get_json()["loi"]                    # công tắc tắt: không trả gì
    _bat()
    j = may.post("/api/thi-truong/toi", json=than).get_json()
    assert j["ok"] and j["phong"] == p and j["co_buoi"] and j["khu"][0]["o"] == [_o()] and j["khu"][0]["phuong"].startswith(("Phường", "Xã"))
    assert [k for k, _ in j["viec"]] == ["sticker", "gap_khach", "tiem_nang", "doi_thu"]            # giữ đúng thứ tự nút
    assert "[hidden] { display: none !important; }" in trang.get_data(as_text=True)
    assert set(j) == {"ok", "ten", "phong", "ngay", "co_buoi", "khu", "dem", "luoi", "viec", "doi_thu", "sai_so_toi_da", "ban_kinh_chung_cu"}    # không có số liệu kinh doanh
    for xau in ({"ma": "1.1.abc"}, {"ma": ma[:-2] + "zz"}, {}):
        assert may.post("/api/thi-truong/toi", json=xau).status_code == 403
    assert may.post("/api/thi-truong/toi", data="khong phai json").status_code == 400
    assert may.post("/api/thi-truong/diem", json={**than, "diem": [{"ghi_chu": "x" * 70_000}]}).status_code == 413
    assert may.get("/dithitruong").status_code == 302                                    # trang trong app vẫn bắt đăng nhập


def test_ghi_diem_qua_duong_sale_gan_may_dau_tien_va_chan_may_khac(may):
    p = _phong()
    _tao(p, [_o()])
    _bat()
    ma, t = _ma(p), NAY.replace(hour=16)
    than = {"ma": ma, "may": "may-thu-nhat-1234567", "diem": [_diem(_o(), t + timedelta(minutes=i * 2), i) for i in range(3)]}
    assert may.post("/api/thi-truong/toi", json={"ma": ma, "may": "may-chi-xem-chua-ghi-1"}).status_code == 200   # chỉ mở xem chưa gắn máy
    j = may.post("/api/thi-truong/diem", json=than).get_json()
    assert j["ok"] and [r["hop_le"] for r in j["kq"]] == [True, True, True] and j["dem"] == {"hop_le": 3, "khong_hop_le": 0}
    assert may.post("/api/thi-truong/diem", json=than).get_json()["dem"]["hop_le"] == 3           # gửi lại: không nhân đôi
    khac = may.post("/api/thi-truong/diem", json={**than, "may": "may-thu-hai-1234567"})
    assert khac.status_code == 403 and "điện thoại khác" in khac.get_json()["loi"]
    assert may.post("/api/thi-truong/toi", json={"ma": ma, "may": "may-thu-hai-1234567"}).status_code == 403
    assert _mau(_phong(1), _o(), NAY.replace(hour=17))["mau"] == "do"


def test_anh_nen_chi_trong_vung_nho_tam_va_khong_can_dang_nhap(may, monkeypatch):
    from app.thi_truong import nen
    goi = []
    monkeypatch.setattr(nen, "_tai", lambda z, x, y: goi.append((z, x, y)) or b"PNG-thu")
    nen._nho.clear()
    assert nen.trong_vung(15, 26233, 14946) and not nen.trong_vung(15, 0, 0) and not nen.trong_vung(8, 204, 116) and not nen.trong_vung(20, 1, 1) and not nen.trong_vung(15, -1, 5)
    r = may.get("/thi-truong/nen/15/26233/14946.png")
    assert r.status_code == 200 and r.data == b"PNG-thu" and "max-age=604800" in r.headers["Cache-Control"]
    assert may.get("/thi-truong/nen/15/26233/14946.png").status_code == 200 and goi == [(15, 26233, 14946)]        # lần hai lấy từ bộ nhớ tạm
    assert may.get("/thi-truong/nen/15/100/100.png").status_code == 404 and len(goi) == 1                          # ngoài vùng: không gọi ra ngoài
    monkeypatch.setattr(nen, "TOI_DA_GOI_MOI_PHUT", 1)
    assert may.get("/thi-truong/nen/15/26234/14946.png").status_code == 404 and len(goi) == 1                       # quá trần mỗi phút
    nen._nho.clear()
    nen._goi.clear()


# ------------------------------------------------------------------ trang trong app
def test_trang_va_menu_theo_quyen():
    from dash.exceptions import PreventUpdate
    from flask_login import login_user
    from app.ui import app as ung_dung
    from app.ui.app import server
    from app.ui.pages import thitruong, thitruong_theo_doi
    p = _phong()
    with server.test_request_context("/"):
        for role, scope in (("phong", [p]), ("operator", []), ("nvkd", [p]), ("online", []), ("dvkh", [])):
            login_user(_tk(role, scope))
            assert "/dithitruong" not in repr(ung_dung._sidebar("/")), role
        login_user(_tk("phong", [p]))
        assert "chưa được mở" in repr(ung_dung._router("/dithitruong", "", None)[0])
        login_user(_tk("admin"))
        assert "/dithitruong" in repr(ung_dung._sidebar("/"))
        ly = repr(ung_dung._router("/dithitruong", "", None)[0])
        assert "dtt-map-dk" in ly and "CHƯA MỞ" in ly and "dtt-cd-luu" in ly
        _bat()
        login_user(_tk("phong", [p]))
        assert "/dithitruong" in repr(ung_dung._sidebar("/"))
        ly = repr(ung_dung._router("/dithitruong", "", None)[0])
        assert "dtt-map-dk" in ly and "dtt-cd-luu" not in ly and "GHI NHẬN" in ly                    # trưởng phòng không có tab Cài đặt
        with pytest.raises(PreventUpdate):
            thitruong_theo_doi.cb_luu_cai_dat(1, ["chan"], [], [])                                   # gọi thẳng vẫn bị chặn
        assert "không quản lý được" in repr(thitruong_theo_doi.ve_link(_phong(1)))
        assert thitruong.cb_sale(_phong(1), NAY.date().isoformat()) == ([], [])


def test_trang_dung_danh_sach_theo_doi_link_va_che_thong_tin_phong_khac(monkeypatch):
    from flask_login import login_user
    from app.ui.app import server
    from app.ui.pages import thitruong, thitruong_theo_doi as td
    from app.thi_truong import danh_muc
    p0, p1 = _phong(0), _phong(1)
    _bat()
    monkeypatch.setattr(thitruong, "gio_viet_nam", lambda: NAY)
    monkeypatch.setattr(td, "gio_viet_nam", lambda: NAY.replace(hour=18))
    _tao(p0, [_o()])
    _di(p0, _o(), NAY.replace(hour=15), tao=False)
    ten_sale_p0 = danh_muc.ds_sale(p0, NAY.date())[0]["ho_ten"]
    monkeypatch.setenv("APP_URL", "https://vi-du.test")
    with server.test_request_context("/"):
        login_user(_tk("phong", [p1]))
        khac = repr(thitruong.ve_ds_buoi(NAY.date().isoformat()))
        assert p0 in khac and "1 sale" in khac and ten_sale_p0 not in khac                         # phòng khác: thấy khu, không thấy tên sale
        _, _, bd, sale = td.du_lieu_theo_doi(NAY.date().isoformat(), "1")
        assert bd["diem"] == [] and sale == [] and len(bd["o"]) == 1                                 # thấy ô phòng khác đã đi, không thấy điểm
        login_user(_tk("phong", [p0]))
        the, _, bd, sale = td.du_lieu_theo_doi(NAY.date().isoformat(), "1")
        assert len(bd["diem"]) == 3 and sale[0]["so_diem"] == 3 and "1 / 1" in repr(the)
        assert ten_sale_p0 in repr(thitruong.ve_ds_buoi(NAY.date().isoformat()))
        links = repr(td.ve_link(p0))
        assert "https://vi-du.test/thi-truong/s/" in links and "Đã gắn máy" not in links
        tom = repr(thitruong.tom_tat_chon({"o": [_o()], "diem": None}, "khu", p0, NAY.date().isoformat(), ""))
        assert "Đang chọn 1 ô" in tom and "Phòng mình đã đi" in tom
        bd = thitruong.du_lieu_ban_do(NAY.date().isoformat(), p0, "", [])
        assert [x["mau"] for x in bd["o"]] == ["minh"]
        assert thitruong.du_lieu_ban_do(NAY.date().isoformat(), p1, "", []) == {"o": [], "khu": []}


def test_moi_callback_cua_trang_nhan_du_so_tham_so():
    """Số đầu vào + trạng thái của từng callback phải khớp chữ ký hàm (gọi hàm trực tiếp trong test không bắt được lỗi này)."""
    import inspect
    from app.ui.app import app
    dem = 0
    for dau_ra, cb in app.callback_map.items():
        if "dtt-" not in dau_ra or "callback" not in cb:
            continue
        ham = inspect.unwrap(cb["callback"])
        so = len(cb["inputs"]) + len(cb["state"])
        inspect.signature(ham).bind(*[None] * so)                  # TypeError nếu lệch
        dem += 1
    assert dem >= 12


# ------------------------------------------------------------------ JavaScript
@pytest.mark.skipif(shutil.which("node") is None, reason="Không có Node để chạy đoạn JS")
def test_js_luoi_o_khop_python_hang_cho_va_chon_o():
    from app.thi_truong import o_luoi
    goc = Path(__file__).resolve().parent.parent
    sale_js = json.dumps(str(goc / "app" / "thi_truong" / "web" / "sale.js"))
    ban_do_js = json.dumps(str(goc / "assets" / "thi_truong.js"))
    ma = f"""
const s = require({sale_js});
const d = require({ban_do_js});
const v = JSON.parse(require("fs").readFileSync(0, "utf8"));
const a = d.chonMoi({{o: [], diem: null}}, "khu", 16, 108, "1:1");
const b = d.chonMoi(a, "khu", 16, 108, "1:2");
const c = d.chonMoi(b, "khu", 16, 108, "1:1");
console.log(JSON.stringify({{
  o: v.diem.map(p => s.oCua(p[0], p[1], v.luoi)),
  con: s.conCho([{{ma: "a"}}, {{ma: "b"}}, {{ma: "c"}}], [{{ma: "a", ok: true}}, {{ma: "b", ok: false}}]),
  zalo: [s.trongApp("Mozilla/5.0 Zalo iOS"), s.trongApp("Mozilla/5.0 Chrome/120")],
  chon: [a.o, b.o, c.o, d.chonMoi(c, "chung_cu", 16.1, 108.2, "5:5"), d.chonMoi({{o: ["5:5"], diem: [1, 2]}}, "khu", 16, 108, "7:7").o],
  trong: [[16.0605, 108.2145], [16.0620, 108.2145]].map(p => s.trongKhu([{{loai: "chung_cu", lat: 16.0601, lon: 108.2145, o: []}}], p[0], p[1], "x", 100)).concat(
    s.trongKhu([{{loai: "khu", o: ["x"]}}], 16, 108, "x", 100))
}}));
"""
    diem = [[16.0601, 108.2145], [15.5701, 108.4739], [16.2, 108.05]]
    ra = subprocess.run([shutil.which("node"), "-e", ma], input=json.dumps({"diem": diem, "luoi": o_luoi.hang_so()}), capture_output=True, text=True, encoding="utf-8", check=True).stdout
    kq = json.loads(ra)
    assert kq["o"] == [o_luoi.o_cua(*p) for p in diem]
    assert kq["con"] == [{"ma": "c"}] and kq["zalo"] == [True, False] and kq["trong"] == [True, False, True]
    assert kq["chon"] == [["1:1"], ["1:1", "1:2"], ["1:2"], {"o": ["5:5"], "diem": [16.1, 108.2]}, ["7:7"]]


def test_dang_ky_pop_nhanh_va_trung_10_ngay():
    from app.thi_truong import buoi, cai_dat, danh_muc
    cai_dat.luu({"mo": True}, "bgd")
    p0, p1 = _phong(0), _phong(1)
    s0 = danh_muc.ds_sale(p0, NAY.date())[0]["acc_norm"]
    s1 = danh_muc.ds_sale(p1, NAY.date())[0]["acc_norm"]
    pop = "DNGP133"
    kq0 = buoi.dang_ky_pop_nhanh(_tk("phong", [p0], "tp0"), p0, NAY.date(), pop, "Lê Đình Lý", [s0], "", NAY)
    assert kq0["muc"] == "xanh" and kq0["cho_duyet"] == []
    # Phòng khác đăng ký cùng ngày (<= 10 ngày): Đỏ -> bắt ghi lý do và chờ BGĐ duyệt
    with pytest.raises(buoi.LoiDangKy):
        buoi.dang_ky_pop_nhanh(_tk("phong", [p1], "tp1"), p1, NAY.date(), pop, "Ngũ Hành Sơn", [s1], "", NAY)
    kq1 = buoi.dang_ky_pop_nhanh(_tk("phong", [p1], "tp1"), p1, NAY.date(), pop, "Ngũ Hành Sơn", [s1], "Đi tuyến khác", NAY)
    assert kq1["muc"] == "do" and len(kq1["cho_duyet"]) == 1


def test_quang_duong_sale_theo_ngay():
    from app.thi_truong import buoi, cai_dat, danh_muc, diem, theo_doi
    cai_dat.luu({"mo": True}, "bgd")
    p0 = _phong(0)
    sale = danh_muc.ds_sale(p0, NAY.date())[0]["acc_norm"]
    kq = buoi.dang_ky_pop_nhanh(_tk("phong", [p0], "tp0"), p0, NAY.date(), "DNGP100", "Hải Châu", [sale], "", NAY)
    assert kq["buoi_id"] > 0
    ms1 = int((NAY.replace(hour=9, minute=0) - timedelta(hours=7)).timestamp() * 1000)
    ms2 = int((NAY.replace(hour=9, minute=10) - timedelta(hours=7)).timestamp() * 1000)
    diem.ghi_diem({"id": 1, "acc_norm": sale}, [
        {"ma": "diem_0001", "lat": 16.0600, "lon": 108.2100, "sai_so": 15, "luc": ms1, "hanh_dong": ["gap_khach"]},
        {"ma": "diem_0002", "lat": 16.0650, "lon": 108.2100, "sai_so": 15, "luc": ms2, "hanh_dong": ["sticker"]},
    ], NAY)
    td = theo_doi.theo_ngay(NAY.date(), [p0], NAY)
    assert len(td["tuyen"]) == 1 and td["tuyen"][0]["km"] > 0.4
    assert any(r["acc_norm"] == sale and r["quang_duong_km"] > 0.4 for r in td["sale"])
