"""Năng lực triển khai (giai đoạn 3 Đi thị trường): đọc file Kỹ thuật và bảng port, lưu / gỡ, luật quá tải và hết port, loại chỗ không đủ sức khỏi lịch gợi ý."""
from __future__ import annotations

import io
from datetime import date, datetime

import pandas as pd
import pytest

from tests.test_thi_truong import NAY, _bat, _phong, _tk, pytestmark, sach  # noqa: F401

from app.thi_truong import doc_nguon, nang_luc, tu_van
from app.thi_truong import dia_ban as db

C = {**nang_luc.MAC_DINH}


def _xlsx(cot: list[str], dong: list[list]) -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    wb.active.append(cot)
    for d in dong:
        wb.active.append(d)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def test_doc_bao_cao_ky_thuat_nhan_theo_ten_cot_va_khong_giu_ten_khach():
    tep = _xlsx(["Số HĐ", "Số lần lặp", "Tg tạo CL", "Nhân viên", "Tên khách hàng"],
                [["dna001", 2, "03/12/2026 08:00:00", "ktv1", "Nguyễn A"], ["DNA002", 3, datetime(2026, 12, 4, 9), "ktv2", "Trần B"], ["", 1, "04/12/2026", "ktv1", "C"]])
    loai, d = doc_nguon.doc_ky_thuat(doc_nguon.doc_bang(tep, "cl.xlsx"), "cl.xlsx")
    assert loai == "checklist" and list(d.so_hd) == ["DNA001", "DNA002"] and list(d.ngay.dt.day) == [3, 4], "ngày trước tháng, đọc được cả ô ngày của Excel"
    assert list(d.columns) == doc_nguon.COT_KT and "Nguyễn A" not in d.to_csv()
    tk = _xlsx(["Số hợp đồng", "Số lần hẹn", "Ngày hoàn tất PTC", "Đúng hẹn", "Quận/Huyện", "Tập điểm"], [["DNA003", 1, "2026-12-01", "1", "Phuong Hai Chau", "DNGP001-3"]])
    loai, d = doc_nguon.doc_ky_thuat(doc_nguon.doc_bang(tk, "tk.xlsx"), "tk.xlsx")
    assert loai == "trien_khai" and d.dung_hen.iloc[0] == 1 and d["pop"].iloc[0] == "DNGP001"
    with pytest.raises(doc_nguon.LoiNguon):
        doc_nguon.doc_ky_thuat(doc_nguon.doc_bang(_xlsx(["A"], [["1"]]), "x.xlsx"), "x.xlsx")
    with pytest.raises(doc_nguon.LoiNguon):
        doc_nguon.doc_bang(b"khong phai excel", "x.xlsx")


def test_doc_bang_port_theo_ten_cot_va_bo_dong_sai():
    csv = "Tập điểm;Tổng port;Port đã dùng;Ngày chốt\nDNGP001-1;16;10;01/12/2026\nDNGP001-2;16;16;01/12/2026\nQNMP044;8;9;01/12/2026\nHCMP001;8;1;01/12/2026\nDNGP002;1.024;1.000;01/11/2026\n"
    p, bo = doc_nguon.doc_port(doc_nguon.doc_bang(csv.encode("utf-8-sig"), "p.csv"), date(2026, 12, 5))
    assert bo == 2 and p.to_dict("records")[0]["pop"] == "DNGP001" and (p.tong.iloc[0], p.trong.iloc[0]) == (32, 6), "POP HCM và dòng dùng quá tổng bị bỏ; chỉ lấy ngày mới nhất"
    assert len(p) == 1
    mau, _ = doc_nguon.doc_port(doc_nguon.doc_bang(doc_nguon.MAU_PORT.encode("utf-8-sig"), "mau.csv"), date(2026, 12, 5))
    assert len(mau) == 2
    with pytest.raises(doc_nguon.LoiNguon):
        doc_nguon.doc_port(pd.DataFrame({"POP": ["DNGP001"], "Tổng port": ["1"]}), date(2026, 12, 5))


def _df() -> pd.DataFrame:
    dong = []
    for phuong, pop, n in (("Phuong Hai Chau", "DNGP001", 100), ("Phuong Thanh Khe", "DNGP002", 100), ("Phuong An Khe", "DNGP003", 100)):
        dong += [{"cn_quan_ly": "DNG_01", "quan_huyen": phuong, "tap_diem": pop, "phong_code": "IBB1", "ngay_tao_hd": "2026-11-01", "ngay_online": "2026-11-03", "ngay_huy": None}] * n
    return db.chuan_hoa(pd.DataFrame(dong), date(2026, 7, 1), date(2026, 12, 1))


def _viec(*ds) -> pd.DataFrame:
    ra = []
    for loai, phuong, pop, n, dung in ds:
        ra += [{"loai": loai, "so_hd": f"H{len(ra) + i}", "ngay": pd.Timestamp("2026-12-01"), "phuong": phuong, "pop": pop, "ktv": f"k{i % 3}", "dung_hen": dung} for i in range(n)]
    return pd.DataFrame(ra)


def test_qua_tai_het_port_va_khao_sat_truoc():
    viec = _viec(("checklist", "phuong hai chau", "DNGP001", 12, None), ("checklist", "phuong thanh khe", "DNGP002", 2, None),
                 ("trien_khai", "phuong an khe", "DNGP003", 12, 1))
    port = pd.DataFrame([{"pop": "DNGP001", "ngay": pd.Timestamp("2026-12-01"), "tong": 100, "dung": 50, "trong": 50},
                         {"pop": "DNGP002", "ngay": pd.Timestamp("2026-12-01"), "tong": 100, "dung": 95, "trong": 5},
                         {"pop": "DNGP003", "ngay": pd.Timestamp("2026-12-01"), "tong": 100, "dung": 40, "trong": 60}])
    kq = nang_luc.tinh(_df(), viec, port, None, "phuong", date(2026, 12, 5), C)
    a, b, c = (nang_luc.cua(kq, "phuong", t) for t in ("Phường Hải Châu", "Phường Thanh Khê", "Phường An Khê"))
    assert a["tt"] == "qua_tai" and a["kt"]["su_co"] == 12 and "gấp 2,6 lần" in a["kt"]["ly_do"][0]
    assert b["tt"] == "het_port" and b["port"]["trong"] == 5
    assert c["tt"] == "du" and c["kt"]["dung_hen"] == 100 and c["kt"]["ktv"] == 3
    cu = nang_luc.tinh(_df(), viec, port, None, "phuong", date(2027, 3, 1), C)
    assert nang_luc.cua(cu, "phuong", "Phường An Khê")["tt"] == "chua_du" and cu["kt_cu"] and "số cũ" in nang_luc.chu_moc(cu), "số cũ không đủ để ghi Đủ điều kiện"
    assert nang_luc.cua(cu, "phuong", "Phường Hải Châu")["tt"] == "qua_tai", "cảnh báo thì vẫn giữ"
    chi_port = nang_luc.tinh(_df(), viec.iloc[0:0], port, None, "pop", date(2026, 12, 5), C)
    assert nang_luc.cua(chi_port, "pop", "DNGP003")["tt"] == "chua_du" and nang_luc.cua(chi_port, "pop", "DNGP002")["tt"] == "het_port"
    kem = nang_luc.tinh(_df(), _viec(("trien_khai", "phuong an khe", "DNGP003", 12, 0)), port, None, "phuong", date(2026, 12, 5), C)
    assert "Đúng hẹn triển khai 0%" in nang_luc.cua(kem, "phuong", "Phường An Khê")["kt"]["ly_do"][0]
    chua_su_co = nang_luc.tinh(_df(), _viec(("trien_khai", "phuong an khe", "DNGP003", 12, 1)), port, None, "phuong", date(2026, 12, 5), C)
    assert nang_luc.cua(chua_su_co, "phuong", "Phường An Khê")["tt"] == "chua_du", "chưa có báo cáo sự cố thì chưa được ghi Đủ điều kiện"


def test_ky_thuat_khong_phu_toi_tinh_kia_va_moi_loai_mot_cua_so():
    qnm = {"cn_quan_ly": "QNM", "quan_huyen": "Xa Nui Thanh", "tap_diem": "QNMP001", "phong_code": "IBB1", "ngay_tao_hd": "2026-11-01", "ngay_online": "2026-11-03", "ngay_huy": None}
    df = pd.concat([_df(), db.chuan_hoa(pd.DataFrame([qnm] * 50), date(2026, 7, 1), date(2026, 12, 1))], ignore_index=True)
    port = pd.DataFrame([{"pop": p, "ngay": pd.Timestamp("2026-12-01"), "tong": 100, "dung": 40, "trong": 60} for p in ("DNGP003", "QNMP001")])
    viec = _viec(("checklist", "phuong hai chau", "DNGP001", 12, None))
    kq = nang_luc.tinh(df, viec, port, None, "phuong", date(2026, 12, 5), C)
    assert nang_luc.cua(kq, "phuong", "Phường An Khê")["tt"] == "du", "tỉnh có báo cáo, phường không có việc nào: thật sự không có sự cố"
    x = nang_luc.cua(kq, "phuong", "Xã Núi Thành")
    assert x["kt"] is None and x["tt"] == "chua_du", "báo cáo không phủ Quảng Nam thì không được coi là không có sự cố"
    cu = _viec(("trien_khai", "phuong an khe", "DNGP003", 12, 0)).assign(ngay=pd.Timestamp("2026-09-01"))
    ca_hai = nang_luc.tinh(df, pd.concat([viec, cu], ignore_index=True), port, None, "phuong", date(2026, 12, 5), C)
    a = nang_luc.cua(ca_hai, "phuong", "Phường An Khê")
    assert a["kt"]["viec"] == 12 and ca_hai["kt_cu"] and ca_hai["kt_den"] == date(2026, 9, 1), "file cũ vẫn được tính nhưng bị ghi số cũ"


def test_lich_goi_y_loai_cho_khong_du_suc():
    chon = [{"phong": "A", "pop": p, "phuong": ph, "diem": 80} for p, ph in (("DNGP001", "Phường Hai Chau"), ("DNGP002", "Phường Thanh Khe"), ("DNGP003", "Phường An Khe"), ("DNGP009", "Phường Lạ"))]
    viec = _viec(("checklist", "phuong hai chau", "DNGP001", 12, None))
    port = pd.DataFrame([{"pop": p, "ngay": pd.Timestamp("2026-12-01"), "tong": 100, "dung": 100 - t, "trong": t} for p, t in (("DNGP001", 50), ("DNGP002", 5), ("DNGP003", 15))])
    kq = {cap: nang_luc.tinh(_df(), viec, port, None, cap, date(2026, 12, 5), C) for cap in ("phuong", "pop")}
    con, bo = tu_van.xet_nang_luc(chon, kq["phuong"], kq["pop"])
    assert bo == {"DNGP001": "kỹ thuật quá tải", "DNGP002": "hết port"}
    theo = {c["pop"]: c for c in con}
    assert theo["DNGP003"]["danh_gia"] == "Port còn ít" and theo["DNGP003"]["diem"] == 70 and theo["DNGP003"]["ghi_nl"]
    assert theo["DNGP009"]["danh_gia"] == "Khảo sát trước" and theo["DNGP009"]["diem"] == 80
    assert tu_van.xet_nang_luc(chon, None, None)[0][0]["diem"] == 80


def test_luu_thay_dung_phan_trung_va_go_lan_nap():
    from sqlalchemy import text

    from app.db import engine
    with engine.connect() as c:
        hd = c.execute(text("SELECT hop_dong, quan_huyen FROM fact_internet WHERE cn_quan_ly = 'DNG_01' AND quan_huyen LIKE 'Phuong %' LIMIT 1")).first()
    cot = ["Số HĐ", "Số lần lặp", "Tg tạo CL", "Nhân viên"]
    tin = nang_luc.luu_ky_thuat(_xlsx(cot, [[hd[0], 2, "03/12/2026", "k1"], ["KHONGCO", 2, "05/12/2026", "k2"]]), "cl1.xlsx", "kiemthu", NAY)
    assert "lưu 2 việc" in tin and "ghép được địa bàn 50%" in tin
    v = nang_luc.doc_viec()
    assert v[v.so_hd == hd[0]].phuong.iloc[0] == nang_luc.dv.khoa(db.ten_xa(hd[1])), "ghép phường theo mã hợp đồng"
    nang_luc.luu_ky_thuat(_xlsx(cot, [["MOI1", 2, "04/12/2026", "k1"], ["MOI2", 2, "06/12/2026", "k1"]]), "cl2.xlsx", "kiemthu", NAY)
    assert sorted(nang_luc.doc_viec().so_hd) == sorted([hd[0], "MOI1", "MOI2"]), "chỉ thay phần trùng khoảng ngày 04 đến 06"
    nang_luc.luu_port(doc_nguon.MAU_PORT.encode("utf-8-sig"), "p.csv", date(2026, 12, 5), "kiemthu", NAY)
    assert len(nang_luc.doc_port_moi()) == 2
    ls = nang_luc.lich_su_nap()
    assert [x["loai"] for x in ls] == ["port", "checklist", "checklist"]
    nang_luc.go_lan_nap(ls[0]["id"], "kiemthu")
    assert nang_luc.doc_port_moi().empty and len(nang_luc.doc_viec()) == 3
    nang_luc.luu_ky_thuat(_xlsx(cot, [["MOI3", 2, "03/12/2026", "k1"], ["MOI4", 2, "06/12/2026", "k1"]]), "cl3.xlsx", "kiemthu", NAY)
    assert [x["ten_file"] for x in nang_luc.lich_su_nap()] == ["cl3.xlsx"], "lần nạp bị thay hết dòng không còn trong lịch sử"
    from app.thi_truong import nguon
    kt = nguon.nguon(date(2027, 3, 1))[3]
    assert kt["trang_thai"] == "Đang dùng, số cũ" and "tới 06/12" in kt["ghi_chu"]
    with pytest.raises(doc_nguon.LoiNguon):
        nang_luc.luu_port(b"POP,Tong port,Port trong,Ngay\nDNGP001,8,1,01/01/2031\n", "p.csv", date(2026, 12, 5), "kiemthu", NAY)


def test_ty_le_tren_khach_cua_dvkh_chi_ban_giam_doc(monkeypatch):
    from app.ui.pages import thitruong_dia_ban as tab
    dvkh = {"phuong": {nang_luc.dv.khoa("Phường Hải Châu"): {"kh": 1000}}}
    kq = nang_luc.tinh(_df(), _viec(("checklist", "phuong hai chau", "DNGP001", 12, None), ("checklist", "phuong thanh khe", "DNGP002", 1, None)),
                       pd.DataFrame(columns=["pop", "ngay", "tong", "dung", "trong"]), dvkh, "phuong", date(2026, 12, 5), C)
    monkeypatch.setattr(tab.nl, "bang", lambda den, nay, cap: kq)
    ve = lambda bgd, ten="Phường Hải Châu": repr(tab.khoi_nang_luc("phuong", ten, date(2026, 12, 1), bgd))                  # noqa: E731
    assert "12,0 trên 1.000 khách đang dùng" in ve(True) and "trên 1.000" not in ve(False)
    assert "trên 1.000 hợp đồng online" in ve(False, "Phường Thanh Khê"), "mẫu số từ file Kinh doanh thì ai cũng xem được"


def test_nap_va_go_chi_ban_giam_doc():
    from dash.exceptions import PreventUpdate
    from flask_login import login_user

    from app.ui.app import app
    from app.ui.pages import thitruong_nguon as tab
    noi_dung = "data:text/csv;base64," + __import__("base64").b64encode(doc_nguon.MAU_PORT.encode("utf-8-sig")).decode()
    with app.server.test_request_context():
        _bat()
        login_user(_tk("phong", [_phong(0)]))
        for ham, tham in ((tab.cb_bang, ("nd", 0)), (tab.cb_nap_port, (noi_dung, "p.csv", "2026-12-05", 0)), (tab.cb_nap_kt, ([noi_dung], ["p.csv"], 0)),
                          (tab.cb_mau, (1,)), (tab.cb_go, (1, [{"id": 1}], 0)), (tab.cb_hoi, (1, []))):
            with pytest.raises(PreventUpdate):
                ham(*tham)
    with app.server.test_request_context():
        login_user(_tk("admin"))
        tin, moi, _ = tab.cb_nap_port(noi_dung, "p.csv", "2026-12-05", 0)
        assert moi == 1 and "lưu 2 POP" in repr(tin)
        assert "Không nhận ra" in repr(tab.cb_nap_kt([noi_dung], ["p.csv"], 0)[0])
        nguon, ls, _ = tab.cb_bang("nd", 1)
        assert ls[0]["loai"] == "Port hạ tầng" and nguon[4]["trang_thai"] == "Đang dùng"
