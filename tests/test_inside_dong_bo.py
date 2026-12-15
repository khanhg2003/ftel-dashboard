"""Đồng bộ từ inside.fpt.net: JSON của dịch vụ -> cùng bảng với file Excel -> cùng đường nạp.

Dữ liệu ở đây là dữ liệu GIẢ cùng dạng với phản hồi thật (tên trường lấy từ trang MasterReportNew).
"""
from __future__ import annotations

import io
import json
import sys
import zipfile
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import DATA_DIR                                        # noqa: E402

pytestmark = pytest.mark.skipif(not (DATA_DIR / "kiemthu.db").exists(),
                                reason="Chưa dựng được database kiểm thử (xem tests/conftest.py)")

MA = "KTINSIDE"
NGAY_MS = 1791565200000        # 2026-10-09 17:00 UTC = 10/10/2026 00:00 giờ Việt Nam


def _net(i: int, **doi):
    d = {"Contract": f"{MA}{i}", "SubCompanyName": "Đà Nẵng", "ObjBranchName": "DNG_01", "IBBBranchName": "DNG_01",
         "PKD": "IBB7", "LTClassDetail": "Goi A", "SaleType": "Trực tiếp", "StatusName": "Bình thường",
         "FullName": "Khach Test", "Date": f"/Date({NGAY_MS})/", "FirstAccess": f"/Date({NGAY_MS + 3600000})/",
         "SuspendDate": None, "SaleName": "DNG.Test1", "IBBPSID": "00387732", "DistrictName": "Xa  Tan Thanh",
         "WardName": "Không xác d?nh", "POP": "DNG0101", "CLBH": "CS1", "ConnectionFee": 300000.0, "PrepaidTime": 6,
         "PaymentType": "Trả trước", "RealPrepaid": 1800000.0, "ARPUTT": 300000.4, "ARPUTS": 0.0,
         "ObjectTypeNameVN": "Cá nhân"}
    d.update(doi)
    return d


def test_ngay_so_chu_theo_gio_viet_nam():
    from app.ingest import inside_dong_bo as ib
    assert ib._ngay(f"/Date({NGAY_MS})/") == "2026-10-10"
    assert ib._ngay(None) == "" and ib._ngay("") == ""
    assert ib._so(300000.0) == "300000" and ib._so(145.8333) == "145.83" and ib._so(None) == ""
    assert ib._chu("Không xác d?nh") == "Không xác định"


def test_bang_internet_doc_duoc_nhu_file_excel():
    from app.ingest import inside_dong_bo as ib
    res, _ = ib.chuan_bi("internet", [_net(1), _net(2, SuspendDate=f"/Date({NGAY_MS + 86400000})/")])
    assert res.dataset == "internet" and res.ok and res.rows_valid == 2 and res.rows_invalid == 0
    r = res.df.iloc[0]
    assert r["hop_dong"] == f"{MA}1" and r["ngay_tao_hd"] == date(2026, 10, 10)
    assert r["ma_nhan_vien"] == "387732"                         # bỏ số 0 đầu như file Excel
    assert r["xa_phuong"] == "Không xác định" and r["quan_huyen"] == "Xa Tan Thanh"
    assert res.df.iloc[1]["ngay_huy"] == date(2026, 10, 11)


def test_truyen_hinh_va_camera_duoc_nhan_dien_dung_loai():
    from app.ingest import inside_dong_bo as ib
    tv = _net(3, Package="V.VIP", TypeBox="No Box", TVCLKMSale="CS", TVPriceBox=0, TVSoThangTT=6,
              TVDateSale=f"/Date({NGAY_MS})/", TVStatus="Bình thường")
    res, _ = ib.chuan_bi("fptplay", [tv])
    assert res.dataset == "fptplay" and res.ok and res.df.iloc[0]["goi_fpt_play"] == "V.VIP"
    cam = _net(4, ActiveDate=f"/Date({NGAY_MS})/", PackageCam=1, CountCam=70000, NameCloud="Gói Cloud IQ3+",
               TypeSource=1, PretaxPrice=363636, Quantity=1, Total=363636, CMRService="Combo")
    res, _ = ib.chuan_bi("camera", [cam])
    assert res.dataset == "camera" and res.ok and res.df.iloc[0]["phan_loai"] == "Combo"


def test_loi_cau_chu_khi_khong_co_dong():
    from app.ingest import inside_dong_bo as ib
    with pytest.raises(ib.LoiDongBo):
        ib.chuan_bi("internet", [])
    with pytest.raises(ib.LoiDongBo):
        ib.chuan_bi("khac", [_net(1)])


def test_luu_ghi_nhu_nap_file_va_nap_lai_thi_cap_nhat():
    from sqlalchemy import delete, select
    from app.db import session_scope
    from app.ingest import inside_dong_bo as ib
    from app.models import FactInternet, UploadBatch
    with session_scope() as s:
        s.execute(delete(FactInternet).where(FactInternet.hop_dong.like(f"{MA}%")))
    try:
        kq = ib.luu("internet", [_net(i) for i in range(3)], "kiemthu")
        assert (kq["them_moi"], kq["cap_nhat"]) == (3, 0)
        kq = ib.luu("internet", [_net(i, StatusName="Đã chấm dứt hợp đồng") for i in range(4)], "kiemthu")
        assert (kq["them_moi"], kq["cap_nhat"]) == (1, 3)
        with session_scope() as s:
            h = s.execute(select(FactInternet).where(FactInternet.hop_dong == f"{MA}0")).scalar_one()
            assert h.tinh_trang == "Đã chấm dứt hợp đồng" and h.ngay_tao_hd == date(2026, 10, 10)
            assert s.execute(select(UploadBatch).where(UploadBatch.file_name.like("inside-internet-%"))).first()
    finally:
        with session_scope() as s:
            s.execute(delete(FactInternet).where(FactInternet.hop_dong.like(f"{MA}%")))
            s.execute(delete(UploadBatch).where(UploadBatch.file_name.like("inside-internet-%")))


def test_tu_choi_khi_lech_pham_vi_so_voi_du_lieu_da_co(monkeypatch):
    from app.ingest import inside_dong_bo as ib
    monkeypatch.setattr(ib, "kiem_trung_khop", lambda *a, **k: {"mau": 5000, "khop": 100, "ti_le": 0.02})
    with pytest.raises(ib.LoiDongBo, match="chưa lưu gì"):
        ib.luu("internet", [_net(1)], "kiemthu")


def test_ma_dong_bo_va_goi_tien_ich():
    from app.ingest import inside_dong_bo as ib
    ma = ib.tao_ma("nguoi_la_khong_co")
    assert ib.kiem_ma(ma) is None                                  # tài khoản không tồn tại
    assert ib.kiem_ma("abc:sai") is None and ib.kiem_ma("") is None
    z = zipfile.ZipFile(io.BytesIO(ib.tien_ich_zip(ma, "https://ftel-dng.duckdns.org")))
    assert set(z.namelist()) == {"manifest.json", "background.js", "content.js", "app.js"}
    man = json.loads(z.read("manifest.json"))
    assert man["manifest_version"] == 3 and "https://ftel-dng.duckdns.org/*" in man["host_permissions"]
    bg = z.read("background.js").decode("utf-8")
    assert ma in bg and "/api/inside/dong-bo" in bg and "LoadReportDetailSubsdev" in bg
    assert "StatusSuspend" in bg and "ServiceType" in bg
    assert "LoadListLocation" in bg and "chi_nhanh" not in json.dumps(bg[:400])


def test_noi_dung_tien_ich_co_cu_phap_javascript_hop_le():
    import shutil
    import subprocess
    import tempfile
    node = shutil.which("node")
    if not node:
        pytest.skip("Không có Node để kiểm cú pháp")
    from app.ingest import inside_dong_bo as ib
    z = zipfile.ZipFile(io.BytesIO(ib.tien_ich_zip("a:b", "https://x.vn")))
    with tempfile.TemporaryDirectory() as d:
        for ten in ("background.js", "content.js", "app.js"):
            p = Path(d) / ten
            p.write_bytes(z.read(ten))
            r = subprocess.run([node, "--check", str(p)], capture_output=True, text=True)
            assert r.returncode == 0, r.stderr


def test_api_dong_bo_tu_choi_ma_sai():
    from app.ui.app import server
    c = server.test_client()
    r = c.post("/api/inside/dong-bo", json={"loai": "internet", "dong": [_net(1)]}, headers={"Authorization": "Bearer x:y"})
    assert r.status_code == 403 and r.get_json()["ok"] is False
    assert c.post("/api/inside/dong-bo", json={"loai": "la", "dong": []}).status_code == 400
    assert c.get("/api/inside/tai-tien-ich").status_code in (302, 401, 403)     # chưa đăng nhập
