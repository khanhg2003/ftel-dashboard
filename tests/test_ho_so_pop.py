"""Hồ sơ POP (CEO 10/12/2026): số của từng khối và việc cần làm kèm cơ sở."""
from __future__ import annotations

from datetime import date

import pandas as pd

from tests.test_thi_truong import NAY, _bat, _phong, _tk, pytestmark, sach  # noqa: F401

from app.thi_truong import goi_y_pop as gy, ho_so_pop as hs

DEN = date(2026, 9, 30)


def _df(dong: list[dict]) -> pd.DataFrame:
    mac_dinh = {"cn_ban": "DNG_01", "phong_code": "IBB1", "nguon_ban": "IBB", "goi_dich_vu": "Giga", "ngay_online": None, "ngay_huy": None, "so_thang_tra_truoc": 0,
                "play": False, "cam": False, "vvip": False, "phuong": "", "pop": "DNGP001", "tinh_trang": "Bình thường", "chinh_sach_ban": "", "acc_norm": "s1", "tap_diem": "", "tien_hoa_mang": 300000}
    df = pd.DataFrame([{**mac_dinh, "hop_dong": f"H{i}", **d} for i, d in enumerate(dong)])
    for cot, goc in (("tao", "ngay_tao_hd"), ("online", "ngay_online"), ("huy", "ngay_huy")):
        df[cot] = pd.to_datetime(df[goc], errors="coerce")
    df["huy_lap"] = df.huy.notna() & df.online.isna()
    return df


def test_kinh_doanh_tach_noi_khac_ban_vao_va_so_ban_kem_voi_toan_chi_nhanh():
    x = [{"ngay_tao_hd": "2026-09-01", "ngay_online": "2026-09-02"}] * 8 + [{"ngay_tao_hd": "2026-09-01", "cn_ban": "HCM_ECOM", "phong_code": "NGOAI_CN"}] * 2
    x += [{"ngay_tao_hd": "2026-05-01"}] * 10
    khac = [{"ngay_tao_hd": "2026-09-01", "pop": "DNGP002", "play": True}] * 10
    tat = _df(x + khac)
    k = hs.kinh_doanh(tat[tat["pop"] == "DNGP001"], tat, DEN, {"IBB1": "IBB1"})
    assert (k["ban_90"], k["ban_truoc"], k["doi_pct"]) == (10, 10, 0)
    assert (k["ngoai_pct"], k["ngoai_so"], k["ecom_so"]) == (20.0, 2, 2) and k["phong"] == [("IBB1", 8)], "đơn vị ngoài danh mục phòng không đứng trong bảng phòng"
    assert (k["play_pct"], k["play_chung"]) == (0.0, 50.0)


def test_hop_dong_huy_truoc_lap_khong_tinh_la_ban_va_gia_doc_tu_ten_chinh_sach():
    x = [{"ngay_tao_hd": "2026-09-01", "chinh_sach_ban": "Tra truoc 6T 660k/6T, 300k PHM"}] * 3 + [{"ngay_tao_hd": "2026-09-01", "chinh_sach_ban": "Goi 1T 195K/T"}]
    x += [{"ngay_tao_hd": "2026-09-02", "ngay_huy": "2026-09-03"}] * 4 + [{"ngay_tao_hd": "2026-05-01"}] * 10
    df = _df(x)
    k = hs.kinh_doanh(df, df, DEN, {})
    assert (k["ban_90"], k["ban_truoc"], k["doi_pct"]) == (4, 10, -60), "đếm cả hợp đồng huỷ trước lắp thì thành -20%, che mất mức giảm thật"
    assert (k["tao_90"], k["huy_lap"], k["huy_lap_pct"]) == (8, 4, 50.0)
    assert k["gia"] == [("110.000 đ/tháng", 75.0), ("195.000 đ/tháng", 25.0)] and k["phi"] == [("300.000 đ", 100.0)]


def test_gia_dang_mua_chi_lay_hop_dong_30_ngay_gan_nhat():
    dong = [{"ngay_tao_hd": "2026-09-20", "chinh_sach_ban": "Basic Net 1T 132k/1T, 300k PHM"}]
    dong += [{"ngay_tao_hd": "2026-08-01", "chinh_sach_ban": "Basic Net 1T 120k/1T, 500k PHM"}] * 5      # giá cũ, quá 30 ngày
    df = _df(dong)
    k = hs.kinh_doanh(df, df, DEN, {})
    assert k["ban_90"] == 6 and k["gia"] == [("132.000 đ/tháng", 100.0)] and k["phi"] == [("300.000 đ", 100.0)]


def test_phi_hoa_mang_ghi_theo_nghin_hay_theo_dong_deu_ra_mot_muc():
    df = _df([{"ngay_tao_hd": "2026-09-20", "tien_hoa_mang": 300}, {"ngay_tao_hd": "2026-09-20", "tien_hoa_mang": 300000}, {"ngay_tao_hd": "2026-09-20", "tien_hoa_mang": 0}])
    assert hs.gia_dang_mua(df)["phi"] == [("300.000 đ", 66.7), ("0 đ", 33.3)]


def test_gia_co_so_le_trong_ten_chinh_sach_phai_doc_du():
    df = _df([{"ngay_tao_hd": "2026-09-20", "chinh_sach_ban": "Basic Net 1T 92.4k/1T, 300k PHM"}, {"ngay_tao_hd": "2026-09-20", "chinh_sach_ban": "Tra truoc 6T 673.2k/6T"}])
    assert sorted(g for g, _ in hs.gia_dang_mua(df)["gia"]) == ["112.200 đ/tháng", "92.400 đ/tháng"], "từng đọc nhầm thành 4.000 đ"


def test_khach_sap_het_tra_truoc_va_tinh_trang_khach_da_lap():
    dong = [{"ngay_tao_hd": "2026-04-10", "ngay_online": "2026-04-15", "so_thang_tra_truoc": 6, "phuong": "Hải Châu"}] * 2      # hết 15/10
    dong += [{"ngay_tao_hd": "2026-04-10", "ngay_online": "2026-04-15", "so_thang_tra_truoc": 13}]                                      # còn lâu
    dong += [{"ngay_tao_hd": "2026-04-10", "ngay_online": "2026-04-15", "so_thang_tra_truoc": 6, "tinh_trang": "Đã chấm dứt hợp đồng"}]   # đã nghỉ thì không ghé
    df = _df(dong)
    h = hs.sap_het_han(df, DEN)
    assert (h["so"], h["thang"]) == (2, [(6, 2)]) and h["phuong"][0][1] == 2
    t = hs.tinh_trang_khach(df, df)
    assert t["da_lap"] == 4 and t["dong"][0][:3] == ("Đã chấm dứt", 1, 25.0)


def test_trien_khai_dem_hop_dong_cho_lap_va_ty_le_lap_cham():
    dong = [{"ngay_tao_hd": "2026-09-01", "ngay_online": "2026-09-02"}] * 3 + [{"ngay_tao_hd": "2026-09-01", "ngay_online": "2026-09-09"}]
    dong += [{"ngay_tao_hd": "2026-09-10"}] * 2 + [{"ngay_tao_hd": "2026-09-29"}] + [{"ngay_tao_hd": "2026-09-10", "ngay_huy": "2026-09-12"}]
    df = _df(dong)
    t = hs.trien_khai(df, df, DEN)
    assert (t["trung_vi"], t["cham_pct"], t["cho"]) == (1.0, 25.0, 2), "mới ký hôm qua và đã huỷ thì không tính là đang chờ"


DOI = {"phong": "IBB1", "ten": "IBB1", "goi_y": False, "ban_90_cua_phong": 12, "so_nguoi": 8, "so_nhom": 3, "cho_lap_cua_phong": 2, "sap_het_cua_phong": 5,
       "phan_cong": [{"khu": "quanh hộp A/HO", "nhom": [1, 2, 3]}]}


def _h(**them) -> dict:
    kd = {"play_pct": 20.0, "play_chung": 42.0, "cam_pct": 31.0, "cam_chung": 32.0, "gia": [("110.000 đ/tháng", 42.0)], "ngoai_pct": 18.0, "ngoai_so": 21,
          "huy_lap_pct": 31.0, "huy_lap_chung": 24.0}
    return {"pop": "DNGP001", "kd": kd, "lap": {"cho": 3, "cham_pct": 25.0, "cham_chung": 9.0}, "port": {"trong": 100, "tong": 500, "het": 4, "cum": [{"hop": "A/HO", "trong": 30}]},
            "het_han": {"so": 32, "phuong": [("Phường Hải Châu", 4)]},
            "roi": {"ly_do": [("Nhu cầu sử dụng - Người thuê nhà không sử dụng", 50, 25.0), ("Lạ", 20, 10.0), ("Cước cao", 10, 5.0)]}, "doi_thu": None, **them}


def test_viec_can_lam_di_tu_so_va_moi_viec_deu_co_co_so():
    ra = gy.viec_can_lam(_h(doi=DOI))
    assert ra[0]["viec"].startswith("IBB1 đi cả phòng, chia 3 nhóm") and all(v["viec"] and v["co_so"] for v in ra)
    chu = " ".join(v["viec"] + v["co_so"] for v in ra)
    assert "A/HO" in chu and "chủ trọ" in chu and "gói thấp hơn" in chu and "FPT Play" in chu and "18%" in chu
    assert "31% hợp đồng huỷ" in chu and "110.000 đ/tháng" in chu
    assert "gọi lại" not in chu.lower() and "gia hạn" not in chu and "sắp hết trả trước" not in chu, "đi thị trường là tìm khách mới, không giao việc chăm khách cũ"
    assert "Camera" not in chu, "thấp hơn mức chung chưa tới ngưỡng thì không nêu"
    assert "đấu nối" not in chu and ra[-1]["viec"].startswith("Hỏi mỗi hộ")
    ca_pop = " ".join(v["viec"] for v in gy.viec_can_lam(_h()))
    assert "gọi lại" not in ca_pop.lower() and "A/HO (còn 30)" in ca_pop, "chưa rõ phòng đi thì không giao việc của cả POP cho ai"
    thieu = " ".join(v["viec"] for v in gy.viec_can_lam(_h(port=None, roi=None)))
    assert "hỏi Hạ tầng" in thieu.lower() or "Hỏi Hạ tầng" in thieu


def test_ho_so_tren_du_lieu_that_va_man_hinh_ve_duoc():
    from flask_login import login_user

    from app.ui.app import app
    from app.ui.pages import thitruong_chon as man

    with app.server.test_request_context():
        _bat()
        khu = man._khu_cua(_phong())
        df = hs.hop_dong(hs.db.ngay_cuoi(NAY.date()).isoformat())
        pop = str(df[(df.phong_code == _phong()) & df["pop"].str.startswith(khu)]["pop"].value_counts().index[0])
        h = hs.ho_so(pop, NAY)
        assert h["kd"]["tao_90"] > 0 and h["het_han"]["so"] >= 0 and h["thieu"] and hs.ho_so("DNGP999", NAY) is None
        login_user(_tk("phong", [_phong()]))
        rong, dau, ve, bd, ghi, _, kb, kb_pop, _, _ = man.cb_ve("cp", _phong(), pop, khu)
        assert rong == [] and kb is None and kb_pop["ma"] == "pop" and pop in kb_pop["lenh"] and "Phòng đi" in repr(dau)
        assert "Việc nên làm, tính từ số liệu" in repr(ve) and "Còn thiếu số" in repr(ve) and "Chấm nhanh theo số (AI chưa chọn POP này)" in repr(dau)
        assert "Vì sao nên đi" in repr(dau) and "Điều cản" in repr(dau) and "Đăng ký đi POP này" in repr(dau)
        assert bd["mot"] is True and [d["pop"] for d in bd["diem"]] == [pop] and ghi
        assert "chỉ Ban Giám đốc xem" in repr(ve) and "khiếu nại / 1.000" not in repr(ve), "trưởng phòng không xem số Dịch vụ khách hàng"
        an = hs.ho_so(pop, NAY)
        assert an["yeu_cau"] is None and an["canh_bao"] is None and an["dvkh_phuong"] is None, "mặc định là ẩn"
    with app.server.test_request_context():
        login_user(_tk("admin"))
        assert "chỉ Ban Giám đốc xem" not in repr(man.cb_ve("cp", "", pop, "DNG")[2])


def test_khach_moi_tach_theo_phuong_da_30_ngay_va_cach_tra_tien():
    nong = [{"ngay_tao_hd": "2026-09-20", "phuong": "Hải Châu", "play": True}] * 12 + [{"ngay_tao_hd": "2026-08-10", "phuong": "Hải Châu", "so_thang_tra_truoc": 6}] * 4
    nguoi = [{"ngay_tao_hd": "2026-08-10", "phuong": "Hòa Cường", "cam": True, "nguon_ban": "ĐKOL"}] * 12
    it = [{"ngay_tao_hd": "2026-09-20", "phuong": "Thanh Khê"}] * 3
    huy = [{"ngay_tao_hd": "2026-09-20", "phuong": "Hải Châu", "ngay_huy": "2026-09-21"}] * 5
    k = hs.khach_moi.cua(_df(nong + nguoi + it + huy), DEN)
    assert (k["ban_30"], k["ban_30_truoc"]) == (15, 16), "huỷ trước khi lắp không tính là bán"
    assert [p["phuong"].split()[-2:] for p in k["cac_phuong"]] == [["Hải", "Châu"], ["Hòa", "Cường"]], "phường đang bán nhiều đứng trước, phường dưới 10 hợp đồng không tách"
    assert k["cac_phuong"][0]["thang_pct"] == 75 and dict(k["tra_tien"])["Trả trước 6 tháng"] == 13
    assert dict(k["combo"]) == {"Internet + truyền hình": 39, "Internet + camera": 39, "Chỉ Internet": 23} and k["dkol_pct"] == 39
    assert k["theo_thang"] == [("T8", 16), ("T9", 15)], "tháng chưa có số nào thì không ghi 0"


def test_pop_ai_da_chon_thi_trang_khong_con_nhan_can_nhac_cua_luat():
    from app.ui.pages import thitruong_ai_pop as va

    kl = {"ten": "CÂN NHẮC", "can": ["Còn 16 hợp đồng chờ lắp quá 7 ngày."], "chan": "", "muc": "can_nhac"}
    m = {"pop": "DNGP001", "tieu_de": "Đang bán tốt", "diem": ["90 ngày qua bán 244 hợp đồng."], "viec": "Gõ cửa nhà mới.", "luu_y": ""}
    chu = repr(va.hop_ai_noi({}, kl, 1, m))
    assert "AI chọn thứ 1" in chu and "Lưu ý trước khi đi" in chu and "16 hợp đồng" in chu and "CÂN NHẮC" not in chu
    assert "Chưa nên đi bán mới" in repr(va.hop_ai_noi({}, {**kl, "chan": "Chưa nên đi bán mới: hết chỗ lắp."}, 1, m)), "không lắp được thì vẫn phải nói"


def test_ty_le_phu_la_khach_dang_dung_chia_dan_so_va_chung_tinh_tren_tong():
    from app.thi_truong import ty_le_phu as tl

    dan = tl.dan_so()
    assert len(dan) >= 90 and dan["phuong hai chau"] > 100_000
    dvkh = {"phuong": {"phuong hai chau": {"kh": dan["phuong hai chau"] * 0.1}, "phuong thanh khe": {"kh": dan["phuong thanh khe"] * 0.05},
                       "phuong la": {"kh": 500}, "dac khu hoang sa": {"kh": 1}}, "moc": {"roi_mang": date(2026, 10, 21)}}
    phu = tl.tinh(dvkh)
    assert phu["phuong"] == {"phuong hai chau": 10.0, "phuong thanh khe": 5.0}, "phường không có dân số thì không ghi tỷ lệ"
    tong = dan["phuong hai chau"] * 0.1 + dan["phuong thanh khe"] * 0.05
    assert phu["chung"] == round(tong * 100 / (dan["phuong hai chau"] + dan["phuong thanh khe"]), 1), "mức chung tính trên tổng, không lấy trung bình các tỷ lệ"
    assert tl.cua(phu, "Phường Hải Châu") == 10.0 and tl.cua(phu, "Xã Núi Thành") is None and tl.tinh(None) is None


def test_trang_pop_hien_ty_le_phu_khi_co_va_giu_o_cu_khi_khong():
    from app.ui.pages import thitruong_ho_so as ve

    h = {"phuong": "Phường Hải Châu", "phu_phuong": 7.2, "phu": {"chung": 10.7, "ngay": date(2026, 10, 21)}, "kd": {"ngoai_pct": 5.4, "ngoai_so": 7}}
    assert "Phủ ở Phường Hải Châu" in repr(ve._o_phu(h)) and "thấp hơn Đà Nẵng (10,7%)" in repr(ve._o_phu(h)) and "21/10/2026" in repr(ve._chu_phu(h))
    h["phu_phuong"] = None
    assert "Nơi khác bán vào" in repr(ve._o_phu(h)) and ve._chu_phu(h) is None
