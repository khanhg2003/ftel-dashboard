"""Nên đi POP này không, AI phân tích POP và vị trí POP trên bản đồ (CEO 10/12/2026: có kết luận, lý do, việc làm, nhìn được trên bản đồ)."""
from __future__ import annotations

import json
from datetime import date

import pandas as pd

from tests.test_thi_truong import NAY, _bat, _phong, _tk, pytestmark, sach  # noqa: F401

from app import tro_ly
from app.db import session_scope
from app.models import AiNhanXet
from app.thi_truong import ai_pop as ai, doi_di as dd, goi_y_pop as gy, ho_so_pop as hs, ket_luan_pop as klp, vi_tri_pop as vt

MOC = [500, 300, 200, 150, 120, 90, 60, 40]


def _h(**them) -> dict:
    h = {"pop": "DNGP001", "den": date(2026, 9, 30), "kd": {"ban_90": 400, "doi_pct": 20, "ngoai_pct": 5.0, "huy_lap_pct": 20.0, "huy_lap_chung": 22.0},
         "port": {"trong": 900, "tong": 2000}, "lap": {"cho": 0}, "het_han": {"so": 40}, "roi": {"tren_100": 4.0, "tren_100_giua": 2.0}, "ky_thuat": None,
         "canh_bao": None, "lan_di": None}
    return {**h, **them}


def test_nen_di_khi_nhu_cau_cao_con_port_va_co_khach_can_giu():
    k = klp.ket_luan(_h(), MOC)
    assert (k["muc"], k["ten"], k["muc_dich"], k["thay_vao"]) == ("nen", "NÊN ĐI", "bán mới và giữ khách, gia hạn", "")
    chu = " ".join(k["ung_ho"])
    assert "đứng 2/8 POP" in chu and "+20%" in chu and "900 port trống (45%)" in chu and "40 khách" in chu and "4 lượt rời trên 100 port" in chu


def test_het_port_hoac_ky_thuat_qua_tai_thi_chua_nen_day_ban_du_nhu_cau_cao():
    k = klp.ket_luan(_h(port={"trong": 10, "tong": 2000}), MOC)
    assert k["muc"] == "chua" and "Chưa đẩy bán" in k["thay_vao"] and "bán mới" not in k["muc_dich"] and "10 / 2.000 port" in k["can"][0]
    assert klp.ket_luan(_h(nang_luc="qua_tai"), MOC)["muc"] == "chua"
    h = klp.ket_luan(_h(port=None, nang_luc="het_port"), MOC)
    assert h["muc"] == "chua" and "Hết port" in h["can"][0]


def test_pop_nhu_cau_thap_dang_giam_va_moi_di_thi_chua_nen_di():
    kd = {"ban_90": 20, "doi_pct": -40, "ngoai_pct": 0.0, "huy_lap_pct": 40.0, "huy_lap_chung": 22.0}
    k = klp.ket_luan(_h(kd=kd, port=None, roi=None, het_han={"so": 2}, lap={"cho": 30}, lan_di={"so_ngay": 3}), MOC)
    chu = " ".join(k["can"])
    assert k["muc"] == "chua" and k["thay_vao"] and not k["ung_ho"]
    assert "đứng 9/9" in chu and "Nhu cầu thấp" in chu and "giảm: 40%" in chu and "30 hợp đồng chờ lắp" in chu and "3 ngày trước" in chu
    assert "port, rời mạng" in k["chac"]


def test_canh_bao_dich_vu_khach_hang_khong_lam_doi_ket_luan():
    co, khong = klp.ket_luan(_h(canh_bao={"nguy_co": 50}), MOC), klp.ket_luan(_h(), MOC)
    assert (co["muc"], co["diem"], co["muc_dich"]) == (khong["muc"], khong["diem"], khong["muc_dich"]), "trưởng phòng không thấy cảnh báo vẫn ra cùng kết luận"
    assert any("50 khách" in c for c in co["ung_ho"])


def test_bai_ai_chi_giu_cau_co_so_dung():
    du_lieu = {"pop": "DNGP001", "kinh_doanh_90_ngay": {"ban_90": 110, "huy_lap_pct": 23.6}, "sap_het": 32}
    bang = ai._bang(du_lieu)
    j = {"tom_tat": "Khu này bán 110 hợp đồng, huỷ trước lắp 24%.", "co_hoi": ["32 khách sắp hết trả trước.", "Có 999 hộ mới."], "rui_ro": ["Khách chưa đấu nối nhiều."],
         "ke_hoach": [{"khi": "Hôm đi", "viec": "Ghé 32 khách, mỗi người 2 giờ."}, {"khi": "Lạ", "viec": "Gọi hẹn trước."}, {"khi": "Trước khi đi", "viec": "Giảm cước còn 5000 đồng."}],
         "loi_chao": "Chào anh chị, em bên FPT."}
    ra = ai.kiem_pop(j, bang)
    assert ra["co_hoi"] == ["32 khách sắp hết trả trước."] and ra["rui_ro"] == [] and "999" not in json.dumps(ra, ensure_ascii=False) and "5000" not in json.dumps(ra)
    assert [m["khi"] for m in ra["ke_hoach"]] == ["Hôm đi", "Hôm đi"], "buổi lạ đổi thành hôm đi"
    assert ai.kiem_pop({**j, "tom_tat": "Khu này bán 777 hợp đồng."}, bang) is None and ai.kiem_pop(None, bang) is None
    chon = ai.kiem_chon({"tom_tat": "Đi DNGP001 trước.", "thu_tu": [{"pop": "dngp001", "vi_sao": "110 hợp đồng."}, {"pop": "DNGP999", "vi_sao": "x"}]}, bang, {"DNGP001"})
    assert chon["thu_tu"] == [{"pop": "DNGP001", "vi_sao": "110 hợp đồng."}]


def test_ai_tra_mot_cau_lien_thi_khong_bi_tach_thanh_tung_chu():
    ra = ai.kiem_pop({"tom_tat": "Khu này nên ghé.", "co_hoi": "Bán thêm cho khách mới.", "rui_ro": "", "ke_hoach": []}, ai._bang({}))
    assert ra["co_hoi"] == ["Bán thêm cho khách mới."] and ra["rui_ro"] == []


def test_doi_di_la_ca_phong_chia_nhom_theo_khu_va_chi_nhan_viec_cua_phong():
    assert dd.chia_nhom(5, ["A", "B"]) == [{"khu": "A", "nhom": [1, 3, 5]}, {"khu": "B", "nhom": [2, 4]}]
    assert dd.chia_nhom(1, ["A", "B"]) == [{"khu": "A", "nhom": [1]}] and dd.chia_nhom(3, []) == []
    from app.ui.app import app

    with app.server.test_request_context():
        _bat()
        pop = gy.lua_chon(_phong(), NAY)[0]["pop"]
        h = hs.ho_so(pop, NAY)
        cua, goi_y = dd.doi_di(h, _phong()), dd.doi_di(h, "")
    assert cua["phong"] == _phong() and not cua["goi_y"] and cua["so_nguoi"] > 0 and cua["so_nhom"] == -(-cua["so_nguoi"] // dd.NGUOI_MOT_NHOM)
    assert cua["cho_lap_cua_phong"] <= h["lap"]["cho"] and cua["sap_het_cua_phong"] <= h["het_han"]["so"] and goi_y["goi_y"]


def test_goi_y_tach_rieng_da_nang_va_quang_nam():
    from app.ui.app import app

    with app.server.test_request_context():
        _bat()
        for khu in ("DNG", "QNM"):
            assert all(o["pop"].startswith(khu) for o in gy.lua_chon("", NAY, khu=khu))


def test_pop_co_hop_dong_lech_khu_khong_hien_hai_lan(monkeypatch):
    dong = [{"pop": "QNMP999", "khu": khu, "loai": loai, "xep": 1} for khu, loai in (("QNM", "ban_moi"), ("DNG", "giu_khach"))]
    monkeypatch.setattr(gy, "_bang_pop", lambda _ngay: dong)
    from app.ui.app import app

    with app.server.test_request_context():
        _bat()
        ds = gy.lua_chon("", NAY, khu="QNM")
    assert [o["pop"] for o in ds].count("QNMP999") == 1 and next(o for o in ds if o["pop"] == "QNMP999")["loai"] == "ban_moi"


def test_ai_goi_mot_lan_roi_nho_va_khong_gui_ten_khach(monkeypatch):
    with session_scope() as s:
        tro_ly._dam_bao_bang()
        s.query(AiNhanXet).filter(AiNhanXet.loai == "tt_pop").delete()
    gui = []

    def hoi_gia(tin, *a, **kw):
        gui.append(tin)
        return {"content": json.dumps({"tom_tat": "Khu này nên ghé.", "co_hoi": [], "rui_ro": [], "ke_hoach": [], "loi_chao": ""}, ensure_ascii=False)}

    monkeypatch.setattr(tro_ly, "kiem_tra", lambda user, ch=None: {"model_nhan_xet": "m", "key": "k"})
    monkeypatch.setattr(tro_ly, "hoi", hoi_gia)
    from flask_login import current_user, login_user

    from app.ui.app import app

    with app.server.test_request_context():
        _bat()
        h = hs.ho_so(gy.lua_chon(_phong(), NAY)[0]["pop"], NAY)
        kl = klp.ket_luan(h, klp.moc_ban(h["den"]))
        login_user(_tk("admin"))
        a, b = ai.phan_tich_pop(h, kl, current_user), ai.phan_tich_pop(h, kl, current_user)
    assert a["kq"]["tom_tat"] == "Khu này nên ghé." and b["kq"] == a["kq"] and b["cu"] and len(gui) == 1, "lần sau lấy bài đã nhớ, không tốn tiền"
    chu = json.dumps(gui[0], ensure_ascii=False)
    assert "ten_kh" not in chu and "acc_norm" not in chu and "hop_dong\"" not in chu


def test_vi_tri_lay_tu_hop_cap_khong_co_thi_uoc_theo_phuong_va_noi_ro():
    from app.ui.app import app

    with app.server.test_request_context():
        _bat()
        den = hs.db.ngay_cuoi(NAY.date())
        pop = gy.lua_chon(_phong(), NAY)[0]["pop"]
        rong = pd.DataFrame(columns=["nhanh", "ngay", "ten", "pop", "tong", "trong", "lat", "lon"])
        uoc = vt.vi_tri(pop, den, rong)
        hop = pd.DataFrame([{"pop": pop, "ten": f"A/{i}", "tong": 16, "trong": i, "lat": 16.06 + i / 1000, "lon": 108.21} for i in range(3)])
        that = vt.vi_tri(pop, den, hop)
    assert (that["chac"], round(that["lat"], 3), len(that["hop"])) == (True, 16.061, 3)
    assert uoc is None or (uoc["chac"] is False and uoc["hop"] == [] and 14 < uoc["lat"] < 17)
