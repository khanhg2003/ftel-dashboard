"""Tổng quan 4 khối (chỉ BGĐ): đọc file nhân sự chỉ lấy số gộp, ghép số các khối, quyền xem."""
from __future__ import annotations

import io
import json
from datetime import datetime
from types import SimpleNamespace

import openpyxl
import pytest

from app import bgd, bgd_kho, bgd_ky_thuat, bgd_nhan_su
from app.auth import ADMIN_USERNAME, SessionUser
from app.db import session_scope
from app.models import CaiDat

NGAY = datetime(2026, 12, 28)


def _tk(role: str, username: str | None = None) -> SessionUser:
    return SessionUser(SimpleNamespace(id=1, username=username or f"kiemthu.{role}", ho_ten="K", role=role, ma_nv=None,
                                       session_version=0, scope=json.dumps([])))


def _file_nhan_su() -> bytes:
    """File giả đúng mẫu: ba bảng trong BC NHÂN SỰ, QUOTA, DS OUT (có tên người để kiểm tra không bị lưu lại)."""
    wb = openpyxl.Workbook()
    bc = wb.active
    bc.title = "BC NHÂN SỰ"
    for d in (["TT", "Bộ phận", "SL NHÂN SỰ", None, None, "THÂM NIÊN NHÂN SỰ HIỆN TẠI"],
              [None, None, datetime(2026, 1, 1), NGAY, "Tăng/ giảm", "<3T", "3T-6T", "6T-12T", "12T-24T", ">24T"],
              ["TỔNG DNG", None, 40, 50, 10, 5, 5, 10, 10, 20],
              ["TT", "Bộ phận", "SL NHÂN SỰ", None, "TOR", None, None, "THÂM NIÊN NHÂN SỰ OUT"],
              [None, None, datetime(2026, 1, 1), NGAY, "IN 2026", "OUT 2026", "TOR", "<3T"],
              ["FTEL", "DNGB1", 10, 13, 9, 8, 0.6154, 6],
              [None, "DNGB2", 30, 37, 6, 2, 0.06, 0],
              ["TỔNG", None, 40, 50, 15, 10, 0.222, 6],
              ["TT", "KHỐI", "SL NHÂN SỰ"],
              [None, None, datetime(2026, 1, 1), NGAY, "Tăng/ giảm NS", "IN 2026", "OUT 2026"],
              ["DNG", "Kinh doanh", 20, 30, 10, 12, 9, 0.36],
              [None, "DVKH", 20, 20, 0, 3, 1, 0.05],
              ["TỔNG", None, 40, 50, 10, 15, 10, 0.222]):
        bc.append(d)
    q = wb.create_sheet("QUOTA")
    for d in (["Đơn vị", "Thời điểm", "IBB", "KTV", "Total FTEL", "Total DNG"],
              ["DNG", "2026 phê duyệt", 20, 32, 52, 52], ["DNG", NGAY, 22, 28, 50, 50],
              ["DNG", "(+)thừa/(-)thiếu", 2, -4, -2, -2], ["DNG", "Học việc", 3, 4, 7, 7], ["Quota 2027 dự kiến", None, 25, 32, 57, 57]):
        q.append(d)
    out = wb.create_sheet("DS OUT")
    out.append(["DANH SÁCH"])
    out.append(["Mã nhân viên", "Họ và tên", "Số CCCD", "Ngày nghỉ việc"])
    out.append([1, "Nguyễn Văn Bí Mật", "049000000001", datetime(2026, 4, 5)])
    out.append([2, "Trần Thị Kín", "049000000002", datetime(2026, 4, 9)])
    out.append([3, "Người Năm Cũ", "049000000003", datetime(2025, 4, 9)])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _file_ky_thuat() -> bytes:
    """File giả: dòng block (bỏ), hai dòng chi nhánh, hai đội; một ô RP bị Google Sheet đổi thành ngày 13/08."""
    wb = openpyxl.Workbook()
    wb.active.title = "SR bị động"
    ws = wb.create_sheet("Chỉ số chung kĩ thuật theo chi ")
    for d in (["PHÒNG/BLOCK", "Số lg NS", "AU", "TK", "BT", "SWAP", "CLL2", "Tỉ lệ CLL2", "ĐÚNG HẸN TK-BT", "RP TK", "RP BT",
               "7 ngày TK-BT", "CSAT 1,2", "RANK"],
              ["Phuong X-001", 6, 100, 1, 2, None, 0, "0.00%", "100%", "1", "1", "0%", 0],
              ["TIN DNG-01", 10, 500, 4, 20, None, 4, "20.00%", "90.00%", "40.5", "11", "7.4%", 1],
              ["TIN DNG-02", 12, 600, 6, 30, None, 1, "3.33%", "96.00%", "50", "12", "4%", 0],
              ["Doi A", 5, 200, 2, 10, None, 3, "30.00%", "85.00%", datetime(2026, 8, 13), "11", "5%", 1, 2],
              ["Doi B", 5, 200, 2, 10, None, 0, 0.0, 0.99, "70", "25", "5%", 0, 1]):
        ws.append(d)
    ws["J5"].number_format = "dd.mm"
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


@pytest.fixture
def khong_de_lai():
    yield
    with session_scope() as s:
        for khoa in (bgd_nhan_su.KHOA, bgd_ky_thuat.KHOA):
            r = s.get(CaiDat, khoa)
            if r is not None:
                s.delete(r)


def test_doc_file_ky_thuat_bo_block_va_doc_dung_o_bi_doi_thanh_ngay():
    d = bgd_ky_thuat.doc_file(_file_ky_thuat())
    assert [x["ten"] for x in d["chi_nhanh"]] == ["TIN DNG-01", "TIN DNG-02"]
    assert [x["ten"] for x in d["doi"]] == ["Doi A", "Doi B"]
    a, b = d["doi"]
    assert (a["rp_tk"], a["ty_cll2"], a["dung_hen"], a["hang"]) == (13.08, 30.0, 85.0, 2.0)
    assert (b["ty_cll2"], b["dung_hen"]) == (0.0, 99.0)                      # ô số phần trăm thật (0,99) thành 99%
    with pytest.raises(bgd_kho.LoiFile, match="kĩ thuật"):
        bgd_ky_thuat.doc_file(_file_nhan_su())


def test_khoi_ky_thuat_sau_khi_nap(khong_de_lai):
    bgd_ky_thuat.luu(bgd_ky_thuat.doc_file(_file_ky_thuat()), "thu.xlsx", "kiemthu")
    k = bgd.ky_thuat()
    assert [o["gia_tri"] for o in k["so"]] == ["10,0%", "90,0% · 96,0%", "10 / 50", "1"]
    assert [x["ten"] for x in k["chi_nhanh"]] == ["DNG1", "DNG2"]
    assert [x["ten"] for x in k["doi"]] == ["Doi B", "Doi A"]                 # theo hạng
    chu = " ".join(c["chu"] for c in k["canh_bao"])
    assert "1/2 đội vượt mục tiêu CLL2" in chu and "Doi A 85,0%" in chu


def test_doc_file_nhan_su_chi_lay_so_gop():
    d = bgd_nhan_su.doc_file(_file_nhan_su())
    assert d["ngay"] == "2026-12-28" and d["nam"] == 2026
    assert (d["tong"]["hien_tai"], d["tong"]["vao"], d["tong"]["nghi"], d["tong"]["tor"]) == (50, 15, 10, 22.2)
    assert [k["ten"] for k in d["khoi"]] == ["Kinh doanh", "DVKH"]
    assert [x["so"] for x in d["tham_nien"]] == [5, 5, 10, 10, 20]
    assert d["nghi_moi"] == {"nghi": 10, "duoi_3t": 6}
    assert d["dinh_bien"] == {"phe_duyet": 52, "hien_tai": 50, "hoc_viec": 7, "nam_sau": 57,
                              "nhom": [{"ten": "KTV", "chenh": -4}, {"ten": "IBB", "chenh": 2}]}
    assert d["nghi_thang"][3] == 2 and sum(d["nghi_thang"]) == 2                    # không đếm người nghỉ năm trước
    goi = json.dumps(d, ensure_ascii=False)
    assert "Bí Mật" not in goi and "049000" not in goi


def test_file_sai_mau_bao_loi_de_hieu():
    with pytest.raises(bgd_nhan_su.LoiFile):
        bgd_nhan_su.doc_file(b"khong phai excel")
    wb = openpyxl.Workbook()
    b = io.BytesIO()
    wb.save(b)
    with pytest.raises(bgd_nhan_su.LoiFile, match="BC NHÂN SỰ"):
        bgd_nhan_su.doc_file(b.getvalue())


def test_khoi_nhan_su_sau_khi_nap(khong_de_lai):
    bgd_nhan_su.luu(bgd_nhan_su.doc_file(_file_nhan_su()), "thu.xlsx", "kiemthu")
    k = bgd.nhan_su()
    assert [o["gia_tri"] for o in k["so"]] == ["50/52", "22,2%", "60%", "7"]
    assert k["ngay"] == "28/12/2026"
    chu = " ".join(c["chu"] for c in k["canh_bao"])
    assert "KTV 4" in chu and "DNGB1 62%" in chu
    assert [c["muc"] for c in k["canh_bao"]] == sorted((c["muc"] for c in k["canh_bao"]), key=["do", "vang"].index)


def test_khoi_kinh_doanh_chi_da_nang_va_khop_bao_cao_tong():
    from app import org, overview
    k = bgd.kinh_doanh()
    ma = org.loc_chi_nhanh(None, "DNG", "2026-09")
    df, _ = overview.bang_tong_quan("2026-09", 11, chi_phong=ma, chi_nhanh="DNG")
    tong = df[df.loai_dong == "total"].iloc[0]
    assert k["so"][0]["gia_tri"] == f"{int(tong['online']):,}".replace(",", ".")
    ten = {p["ten"] for p in k["phong"]}
    assert {"IBB1", "IBB7", "KT DNG1", "KT DNG2", "CUS DNG1", "CUS DNG2"} <= ten
    assert not ten & {"Hội An", "Tam Kỳ", "Núi Thành", "Đại Lộc", "Điện Bàn", "KT QNM", "CUS QNM", "ECOM QNM", "ANCS"}
    theo_bang = {str(r["phong"]).removeprefix("Phòng "): r for _, r in df[df.loai_dong == "data"].iterrows()}
    for p in k["phong"]:                                     # % đạt đúng cột của Báo cáo Tổng, không phải số dự báo
        assert (p["online"], p["mt"], p["dat"]) == tuple(float(theo_bang[p["ten"]][c]) for c in ("online", "mt_internet", "htkh_internet"))
    assert sum(p["online"] for p in k["phong"]) + k["khac"] == int(tong["online"]) and k["khac"] >= 0
    assert len(k["canh_bao"]) <= 3


def test_chi_ban_giam_doc_duoc_xem():
    assert _tk("admin").duoc_tong_quan_chung
    assert not _tk("admin", ADMIN_USERNAME).duoc_tong_quan_chung
    for vai in ("operator", "phong", "nvkd", "online", "dvkh", "nhanvien"):
        assert not _tk(vai).duoc_tong_quan_chung, vai
