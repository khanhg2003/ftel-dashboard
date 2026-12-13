"""Nên đi POP này không, AI phân tích POP và vị trí POP trên bản đồ (CEO 10/12/2026: có kết luận, lý do, việc làm, nhìn được trên bản đồ)."""
from __future__ import annotations

import json
from datetime import date

import pandas as pd

from tests.test_thi_truong import NAY, _bat, _phong, _tk, pytestmark, sach  # noqa: F401

from app import tro_ly
from app.db import session_scope
from app.models import AiNhanXet
from app.thi_truong import ai_pop as ai, doi_di as dd, ho_so_pop as hs, ket_luan_pop as klp, vi_tri_pop as vt

MOC = [500, 300, 200, 150, 120, 90, 60, 40]


def _pop_cua(phong: str) -> str:
    """POP phòng bán nhiều nhất trong dữ liệu kiểm thử."""
    df = hs.hop_dong(hs.db.ngay_cuoi(NAY.date()).isoformat())
    return str(df[(df.phong_code == phong) & (df["pop"] != "")]["pop"].value_counts().index[0])


def _ten_bien(x) -> list[str]:
    """Các tên mục còn dấu gạch dưới trong gói gửi AI."""
    if isinstance(x, dict):
        return [k for k in x if "_" in str(k)] + [k for v in x.values() for k in _ten_bien(v)]
    return [k for v in x for k in _ten_bien(v)] if isinstance(x, list) else []


def _h(**them) -> dict:
    h = {"pop": "DNGP001", "den": date(2026, 9, 30), "kd": {"ban_90": 400, "doi_pct": 20, "ngoai_pct": 5.0, "huy_lap_pct": 20.0, "huy_lap_chung": 22.0},
         "port": {"trong": 900, "tong": 2000}, "lap": {"cho": 0}, "het_han": {"so": 40}, "roi": {"tren_100": 4.0, "tren_100_giua": 2.0}, "ky_thuat": None,
         "canh_bao": None, "lan_di": None}
    return {**h, **them}


def test_nen_di_khi_nhu_cau_cao_va_con_port():
    k = klp.ket_luan(_h(), MOC)
    assert (k["muc"], k["ten"], k["muc_dich"], k["thay_vao"]) == ("nen", "NÊN ĐI", "bán mới", "")
    chu = " ".join(k["ung_ho"])
    assert "đứng 2/8 POP" in chu and "+20%" in chu and "900 port trống (45%)" in chu
    assert "trả trước" not in chu and "rời" not in chu, "chăm khách cũ không phải lý do đi thị trường"


def test_het_port_hoac_ky_thuat_qua_tai_thi_chua_nen_day_ban_du_nhu_cau_cao():
    k = klp.ket_luan(_h(port={"trong": 10, "tong": 2000}), MOC)
    assert k["muc"] == "chua" and "Chưa nên đi bán mới" in k["thay_vao"] and "bán mới" not in k["muc_dich"] and "10 / 2.000 port" in k["can"][0]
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


def test_khach_cu_khong_lam_doi_ket_luan():
    assert klp.ket_luan(_h(canh_bao={"nguy_co": 50}, het_han={"so": 500}, roi={"tren_100": 90.0, "tren_100_giua": 2.0}), MOC) == klp.ket_luan(_h(), MOC)


def test_bai_ai_chi_giu_cau_co_so_dung():
    du_lieu = {"pop": "DNGP001", "kinh_doanh_90_ngay": {"ban_90": 110, "huy_lap_pct": 23.6}, "sap_het": 32}
    bang = ai.bang_so(du_lieu)
    j = {"tom_tat": "Khu này bán 110 hợp đồng, huỷ trước lắp 24%.", "co_hoi": ["32 khách sắp hết trả trước.", "Có 999 hộ mới."], "rui_ro": ["Khách chưa đấu nối nhiều."],
         "ke_hoach": [{"khi": "Hôm đi", "viec": "Ghé 32 khách, mỗi người 2 giờ."}, {"khi": "Lạ", "viec": "Gọi hẹn trước."}, {"khi": "Trước khi đi", "viec": "Giảm cước còn 5000 đồng."}],
         "loi_chao": "Chào anh chị, em bên FPT."}
    ra = ai.kiem_pop(j, bang)
    assert ra["co_hoi"] == ["32 khách sắp hết trả trước."] and ra["rui_ro"] == [] and "999" not in json.dumps(ra, ensure_ascii=False) and "5000" not in json.dumps(ra)
    assert [m["khi"] for m in ra["ke_hoach"]] == ["Hôm đi", "Hôm đi"], "buổi lạ đổi thành hôm đi"
    assert ai.kiem_pop({**j, "tom_tat": "Khu này bán 777 hợp đồng."}, bang) is None and ai.kiem_pop(None, bang) is None


def test_ai_tra_mot_cau_lien_thi_khong_bi_tach_thanh_tung_chu():
    ra = ai.kiem_pop({"tom_tat": "Khu này nên ghé.", "co_hoi": "Bán thêm cho khách mới.", "rui_ro": "", "ke_hoach": []}, ai.bang_so({}))
    assert ra["co_hoi"] == ["Bán thêm cho khách mới."] and ra["rui_ro"] == []


def test_doi_di_la_ca_phong_chia_nhom_theo_khu_va_chi_nhan_viec_cua_phong():
    assert dd.chia_nhom(5, ["A", "B"]) == [{"khu": "A", "nhom": [1, 3, 5]}, {"khu": "B", "nhom": [2, 4]}]
    assert dd.chia_nhom(1, ["A", "B"]) == [{"khu": "A", "nhom": [1]}] and dd.chia_nhom(3, []) == []
    from app.ui.app import app

    with app.server.test_request_context():
        _bat()
        pop = _pop_cua(_phong())
        h = hs.ho_so(pop, NAY)
        cua, goi_y = dd.doi_di(h, _phong()), dd.doi_di(h, "")
    assert cua["phong"] == _phong() and not cua["goi_y"] and cua["so_nguoi"] > 0 and cua["so_nhom"] == -(-cua["so_nguoi"] // dd.NGUOI_MOT_NHOM)
    assert goi_y["goi_y"]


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
        h = hs.ho_so(_pop_cua(_phong()), NAY)
        kl = klp.ket_luan(h, klp.moc_ban(h["den"]))
        login_user(_tk("admin"))
        a, b = ai.phan_tich_pop(h, kl, current_user), ai.phan_tich_pop(h, kl, current_user)
    assert a["kq"]["tom_tat"] == "Khu này nên ghé." and b["kq"] == a["kq"] and b["cu"] and len(gui) == 1, "lần sau lấy bài đã nhớ, không tốn tiền"
    chu = json.dumps(gui[0], ensure_ascii=False)
    assert "ten_kh" not in chu and "acc_norm" not in chu and "hop_dong\"" not in chu
    du_lieu = json.loads(gui[0][1]["content"])["du_lieu"]
    assert not _ten_bien(du_lieu), "AI chỉ nhận tên tiếng Việt"
    for cu in ("sap_het", "chờ lắp quá", "gia hạn", "gọi lại"):
        assert cu not in json.dumps(du_lieu, ensure_ascii=False), cu


def test_vi_tri_lay_tu_hop_cap_khong_co_thi_uoc_theo_phuong_va_noi_ro():
    from app.ui.app import app

    with app.server.test_request_context():
        _bat()
        den = hs.db.ngay_cuoi(NAY.date())
        pop = _pop_cua(_phong())
        rong = pd.DataFrame(columns=["nhanh", "ngay", "ten", "pop", "tong", "trong", "lat", "lon"])
        uoc = vt.vi_tri(pop, den, rong)
        hop = pd.DataFrame([{"pop": pop, "ten": f"A/{i}", "tong": 16, "trong": i, "lat": 16.06 + i / 1000, "lon": 108.21} for i in range(3)])
        that = vt.vi_tri(pop, den, hop)
    assert (that["chac"], round(that["lat"], 3), len(that["hop"])) == (True, 16.061, 3)
    assert uoc is None or (uoc["chac"] is False and uoc["hop"] == [] and 14 < uoc["lat"] < 17)


def test_tri_nho_pop_luu_doc_xoa_va_doi_chu_ky():
    from app.thi_truong import tri_nho_pop

    _bat()
    pop = _pop_cua(_phong())
    ck_truoc = tri_nho_pop.chu_ky_nho(pop, "Phường Ngũ Hành Sơn")
    id_chung = tri_nho_pop.luu_kinh_nghiem("CHUNG", "Ưu tiên khu phủ dưới 12%", "bgd", NAY)
    kn_id = tri_nho_pop.luu_kinh_nghiem(pop, "Khu này nhiều nhà trọ, ưu tiên chào gói 1 thiết bị", "tester", NAY)
    assert kn_id > 0 and id_chung > 0
    ds = tri_nho_pop.doc_kinh_nghiem(pop, "Phường Ngũ Hành Sơn")
    assert any(r["id"] == kn_id and "nhà trọ" in r["noi_dung"] for r in ds)
    assert any(r["id"] == id_chung and r["pham_vi"] == "CHUNG" for r in ds)
    dem = tri_nho_pop.dem_theo_nhom()
    assert dem["chung"] >= 1 and dem["khu_vuc"] >= 1 and dem["tong"] >= 2
    ck_sau = tri_nho_pop.chu_ky_nho(pop, "Phường Ngũ Hành Sơn")
    assert ck_sau != ck_truoc
    assert tri_nho_pop.sua_kinh_nghiem(kn_id, "Khu này nhiều nhà trọ, ưu tiên gói 1 thiết bị + trả từng tháng", "tester", NAY)
    ds_sua = tri_nho_pop.doc_kinh_nghiem(pop, "Phường Ngũ Hành Sơn")
    assert any(r["id"] == kn_id and "trả từng tháng" in r["noi_dung"] for r in ds_sua)
    assert tri_nho_pop.xoa_kinh_nghiem(kn_id, "tester", la_bgd=False)
    assert tri_nho_pop.xoa_kinh_nghiem(id_chung, "bgd", la_bgd=True)
    ds_sau = tri_nho_pop.doc_kinh_nghiem(pop, "Phường Ngũ Hành Sơn")
    assert all(r["id"] not in (kn_id, id_chung) for r in ds_sau)


def test_ai_pop_khong_cat_chu_va_du_dvkh():
    from app.thi_truong import ai_pop as ai

    _bat()
    h = hs.ho_so(_pop_cua(_phong()), NAY, xem_dvkh=True)
    h["yeu_cau"] = {"tong": 12, "khieu_nai": 3, "nguyen_nhan": [("Mất kết nối", 2)]}
    h["canh_bao"] = {"nguy_co": 4, "ha_tang": 1, "mat_kn": [("Suy hao", 2)]}
    kl = klp.ket_luan(h, klp.moc_ban(h["den"]))
    dl = ai.du_lieu_pop(h, kl)
    assert "khiếu nại ghép theo hợp đồng POP" in dl and "cảnh báo khách hàng DVKH" in dl
    cau_dai = "Đây là câu một. Đây là câu hai rất dài " + ("a" * 260) + " kết thúc trọn vẹn."
    kq = ai.kiem_pop(
        {"tom_tat": "Tóm tắt đủ ý.", "co_hoi": [cau_dai], "rui_ro": [], "ke_hoach": [], "loi_chao": ""},
        ai.bang_so(dl),
    )
    assert kq and len(kq["co_hoi"]) == 2 and kq["co_hoi"][1].endswith("kết thúc trọn vẹn.")
