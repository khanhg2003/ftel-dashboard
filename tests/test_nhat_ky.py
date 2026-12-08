"""Nhật ký thị trường: quyền ghi / đọc, kiểm số, nháp và hoàn tất, khu cần ghi, cộng gộp cho tab Đối thủ & khách hàng."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pandas as pd
import pytest

from tests.test_thi_truong import NAY, _bat, _o, _phong, _tao, _tk, pytestmark, sach  # noqa: F401  (pytestmark + fixture dọn bảng)


def _tho(chon=None, chu=None, thang=None, gia=None, **so) -> dict:
    goc = {"ho_ghe": 40, "ho_gap": 20, "ho_tu_van": 12, "ky_nong": 2, "data_khtn": 6, "tp_fpt": 5, "tp_viettel": 10}
    return {"so": {**goc, **so}, "chon": {"tiep_can": "thuong", "cach_lam": ["go_cua"], "than_phien": ["cham"], **(chon or {})},
            "chu": chu or {}, "thang": thang or {}, "gia": gia or []}


def _dang_ky(phong: str, di: int = 0, ngay: date | None = None) -> int:
    """Đăng ký một khu, trả mã khu."""
    from app.db import session_scope
    from app.thi_truong.models import TtKhu
    d = ngay or NAY.date()
    kq = _tao(phong, [_o(di)], ngay=d, now=datetime.combine(d, time(8)))
    with session_scope() as s:
        return s.query(TtKhu.id).filter(TtKhu.buoi_id == kq["buoi_id"]).scalar()


def _phuong() -> str:
    from app.thi_truong import danh_muc
    return danh_muc.ds_phuong()[0]["gia_tri"]


def test_truong_phong_chi_ghi_phong_minh_nhung_xem_duoc_moi_phong():
    from app.thi_truong import nhat_ky as nk
    p0, p1 = _phong(0), _phong(1)
    k0, k1 = _dang_ky(p0), _dang_ky(p1, di=6)
    tp = _tk("phong", [p0])
    assert not nk.duoc_sua(tp, p0), "công tắc mở đang tắt thì trưởng phòng chưa ghi được"
    _bat()
    assert [x["khu_id"] for x in nk.can_ghi(tp, NAY)] == [k0]
    assert {x["khu_id"] for x in nk.can_ghi(_tk("admin"), NAY)} == {k0, k1}
    nk.luu(tp, {"khu_id": k0}, _tho(), True, NAY)
    with pytest.raises(nk.LoiNhatKy):
        nk.luu(tp, {"khu_id": k1}, _tho(), True, NAY)
    with pytest.raises(nk.LoiNhatKy):
        nk.khong_di(tp, k1, NAY)
    nk.luu(_tk("admin"), {"khu_id": k1}, _tho(), True, NAY)
    assert {x["phong_code"] for x in nk.ds()} == {p0, p1}
    assert not nk.ngu_canh(tp, khu_id=k1, now=NAY)["sua"]


def test_nhap_duoc_thieu_hoan_tat_phai_du_va_da_xong_thi_khong_lui_ve_nhap():
    from app.thi_truong import nhat_ky as nk
    khu, bgd = _dang_ky(_phong()), _tk("admin")
    ma = nk.luu(bgd, {"khu_id": khu}, {"so": {"ho_ghe": "10"}}, False, NAY)
    assert nk.ds() == [] and nk.mot(ma)["trang_thai"] == "nhap" and nk.can_ghi(bgd, NAY)[0]["nk_id"] == ma
    with pytest.raises(nk.LoiNhatKy) as loi:
        nk.luu(bgd, {"nk_id": ma}, {"so": {"ho_ghe": "10"}}, True, NAY)
    assert loi.value.buoc == 1
    assert nk.luu(bgd, {"khu_id": khu}, _tho(), True, NAY) == ma, "một khu chỉ có một nhật ký"
    assert nk.can_ghi(bgd, NAY) == [] and len(nk.ds()) == 1
    with pytest.raises(nk.LoiNhatKy):
        nk.luu(bgd, {"nk_id": ma}, {"so": {"ho_ghe": "10"}}, False, NAY)
    assert nk.mot(ma)["trang_thai"] == "xong" and nk.mot(ma)["ky_nong"] == 2
    with pytest.raises(nk.LoiNhatKy):
        nk.khong_di(bgd, khu, NAY)


@pytest.mark.parametrize("them, buoc", [
    ({"ho_gap": 50}, 1), ({"ho_tu_van": 25}, 1), ({"ky_nong": 13}, 1), ({"ho_ghe": "abc"}, 1),
    ({"tp_viettel": 16}, 2), ({"tp_fpt": 0, "tp_viettel": 0}, 2),
])
def test_chan_so_vo_ly(them, buoc):
    from app.thi_truong import nhat_ky as nk
    with pytest.raises(nk.LoiNhatKy) as loi:
        nk.chuan(_tho(**them), NAY.date(), True)
    assert loi.value.buoc == buoc


def test_chi_giu_ma_trong_danh_muc_gia_phai_co_nha_mang_va_che_so_dien_thoai():
    from app.thi_truong import nhat_ky as nk
    thang = nk.cac_thang_toi(NAY.date())
    assert thang[0] == "2026-12" and thang[1] == "2027-01" and len(thang) == 12
    cot, them = nk.chuan(_tho(chon={"than_phien": ["cham", "ma_la"]}, chu={"ghi_chu": "gọi lại số 0905 123 456 nhé"},
                              thang={thang[1]: "3", "2020-01": "9"}, gia=[{}, {"mang": "VNPT", "gia": "195"}]), NAY.date(), True)
    assert cot["ho_gap"] == 20 and cot["tiep_can"] == "thuong" and them["than_phien"] == ["cham"]
    assert them["het_han"] == {thang[1]: 3} and them["gia"] == [{"mang": "VNPT", "gia": 195}]
    assert "123" not in them["ghi_chu"]
    with pytest.raises(nk.LoiNhatKy) as loi:
        nk.chuan(_tho(gia=[{"gia": "200"}]), NAY.date(), True)
    assert loi.value.buoc == 2


def test_khong_di_thi_het_nhac_va_ghi_duoc_buoi_khong_dang_ky():
    from app.thi_truong import nhat_ky as nk
    _bat()
    p0 = _phong()
    tp = _tk("phong", [p0])
    khu = _dang_ky(p0, ngay=NAY.date() - timedelta(days=2))
    nk.khong_di(tp, khu, NAY)
    assert nk.can_ghi(tp, NAY) == [] and nk.ds() == []
    goc = {"phong": p0, "ngay": NAY.date().isoformat(), "phuong": _phuong(), "khu_ten": "  Kiệt   12 "}
    ma = nk.luu(tp, goc, _tho(), True, NAY)
    assert nk.mot(ma)["khu_ten"] == "Kiệt 12" and nk.mot(ma)["khu_id"] is None
    for sai, chu in (({"phong": None}, "Chưa chọn phòng"), ({"phong": _phong(1)}, "không ghi được"), ({"phuong": "Xã lạ"}, "phường"),
                     ({"khu_ten": " "}, "tên khu"), ({"ngay": (NAY.date() + timedelta(days=1)).isoformat()}, "Ngày đi"),
                     ({"ngay": (NAY.date() - timedelta(days=nk.NGOAI_LICH_TOI_DA + 1)).isoformat()}, "Ngày đi")):
        with pytest.raises(nk.LoiNhatKy, match=chu):
            nk.luu(tp, {**goc, **sai}, _tho(), True, NAY)


def test_cong_gop_thi_phan_gia_het_han_va_cach_lam():
    from app.thi_truong import nhat_ky as nk
    from app.thi_truong import nhat_ky_tong_hop as th
    bgd = _tk("admin")
    thang = nk.cac_thang_toi(NAY.date())[2]
    gia = [{"mang": "Viettel", "toc_do": 300, "gia": 220}]
    for i, cach in enumerate((["go_cua"], ["go_cua", "to_roi"])):
        khu = _dang_ky(_phong(i), di=6 * i)
        nk.luu(bgd, {"khu_id": khu}, _tho(chon={"cach_lam": cach}, thang={thang: 4}, gia=gia), True, NAY)
    ds = nk.ds()
    t = th.tong(ds)
    assert t["so_nhat_ky"] == 2 and t["ho_gap"] == 40 and t["da_hoi"] == 30 and t["thi_phan"]["tp_viettel"] == 20
    dong = th.theo_phuong(ds)
    assert len(dong) == 1 and dong[0]["tp_fpt"] == 33 and dong[0]["tp_viettel"] == 67 and not dong[0]["it_mau"]
    assert th.theo_phuong(ds[:1])[0]["it_mau"]
    assert len(th.bang_gia(ds)) == 1, "cùng phường cùng gói chỉ giữ một dòng"
    assert next(x for x in th.het_han(ds, NAY.date()) if x["thang"] == thang)["so"] == 8
    cach = {r["cach"]: r for r in th.theo_cach_lam(ds)}
    assert sorted(r["so"] for r in cach.values()) == [1, 2] and all(r["ky_100"] == 10.0 and r["data_100"] == 30.0 for r in cach.values())
    assert th.loc(ds, phong=_phong(1))[0]["phong_code"] == _phong(1) and len(th.loc(ds, _phuong())) == 2


def test_ban_sau_buoi_chi_tinh_khi_du_ngay():
    from app.thi_truong import nhat_ky_tong_hop as th
    x = {"phong_code": "IBB1", "phuong": "Phường Hải Châu", "ngay": date(2026, 9, 1)}
    ten = th.ten_phuong(x["phuong"])
    df = pd.DataFrame({"phong": ["IBB1", "IBB1", "IBB1", "IBB2"], "phuong": [ten] * 4,
                       "ngay_tao": pd.to_datetime(["2026-09-01", "2026-09-14", "2026-09-15", "2026-09-02"])})
    assert th.sau_buoi(x, df, date(2026, 9, 20)) == {14: 2, 30: None}
    assert th.sau_buoi(x, df, date(2026, 9, 30)) == {14: 2, 30: 3}
    assert th.sau_buoi(x, df, None) == {14: None, 30: None}


def test_truong_phong_thay_cot_roi_mang_nhung_khong_thay_diem_can_giu():
    from app.ui.pages import thitruong_dia_ban as tab
    cot = {c.get("field") for c in tab.bang_dia_ban("", "", "phuong", False)[1]}
    assert "roi_pct" in cot and "can_giu" not in cot
