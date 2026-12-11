"""AI tự chọn POP (CEO 11/12/2026): AI nhận TẤT CẢ POP của khu, máy chỉ soát mã và con số; chưa chạy thì không có POP nào hiện ra."""
from __future__ import annotations

import json

from tests.test_thi_truong import NAY, _bat, _phong, _tk, pytestmark, sach  # noqa: F401

from app import tro_ly
from app.db import session_scope
from app.models import AiNhanXet
from app.thi_truong import ai_chon as ac, ho_so_pop as hs

def _ten_bien(x) -> list[str]:
    if isinstance(x, dict):
        return [k for k in x if "_" in str(k)] + [k for v in x.values() for k in _ten_bien(v)]
    return [k for v in x for k in _ten_bien(v)] if isinstance(x, list) else []


GIO = NAY.replace(minute=0, second=0, microsecond=0).isoformat()


def _du_lieu() -> dict:
    return {"muc_chung_ca_khu": {"so_pop": 3}, "pop": [{"pop": "DNGP001", "phuong": "Phường A", "ban_90_ngay": 110, "hang_theo_ban": 2, "port_trong": 40, "port_tong": 80},
                                                      {"pop": "DNGP002", "phuong": "Phường B", "ban_90_ngay": 300, "hang_theo_ban": 1},
                                                      {"pop": "DNGP003", "phuong": "Phường C", "ban_90_ngay": 7, "hang_theo_ban": 3}]}


def test_ai_nhan_tat_ca_pop_cua_khu_va_khong_nhan_ten_hay_ket_luan_theo_luat():
    from app.ui.app import app

    with app.server.test_request_context():
        _bat()
        du_lieu, dem = ac.bang_pop("DNG", "", GIO, False)
        df = hs.hop_dong(hs.db.ngay_cuoi(NAY.date()).isoformat())
    moi = set(df[df["pop"].str.startswith("DNG")]["pop"])
    assert {r["pop"] for r in du_lieu["pop"]} == moi and dem["pop"] == len(moi) > ac.SO_CHON, "không lọc trước POP nào"
    chu = json.dumps(du_lieu, ensure_ascii=False)
    for cam in ("ten_kh", "acc_norm", "hop_dong\"", "NÊN ĐI", "CÂN NHẮC", "khieu_nai", "sap_het", "cho_lap", "huy_truoc", "chua_thanh_toan", "nguy_co"):
        assert cam not in chu, cam
    gui = ac.cho_ai(du_lieu)
    assert not _ten_bien(gui) and gui["pop"][0]["bán mới 90 ngày"] == du_lieu["pop"][0]["ban_90_ngay"], "AI chỉ nhận tên tiếng Việt, số giữ nguyên"
    assert dem["nhat_ky"] == 0 and not dem["dvkh"]


def test_co_phong_thi_gui_them_noi_phong_dang_ban():
    from app.ui.app import app

    with app.server.test_request_context():
        _bat()
        du_lieu, _ = ac.bang_pop("DNG", _phong(), GIO, False)
    assert du_lieu["phong_di"]["so_nguoi_dang_ban"] > 0 and all("phong_di_ban_o_day_180_ngay" in r for r in du_lieu["pop"])


def test_soat_giu_lua_chon_cua_ai_chi_bo_cau_sai_so_ten_bien_va_pop_khong_co():
    j = {"tom_tat": "Đánh DNGP003 trước.", "chon": [
        {"pop": "dngp003", "tieu_de": "Ít người đi, còn đất mới", "diem": ["Chỉ có 7 hợp đồng.", "Có 999 hộ mới.", "port_trong còn nhiều."], "viec": "Ghé 3 người một nhóm, phát 200 tờ rơi.", "luu_y": ""},
        {"pop": "DNGP999", "tieu_de": "x"}, {"pop": "DNGP003", "tieu_de": "lặp"},
        {"pop": "DNGP001", "tieu_de": "Còn chỗ lắp", "diem": "Còn 40 port trống.", "viec": "Gõ cửa.", "luu_y": "Bán 300 hợp đồng."}],
        "bo_qua": [{"pop": "DNGP002", "vi_sao": "Đã bán 300 hợp đồng."}], "nen_ghi_them": "Ghi số hộ gặp được."}
    ra = ac.kiem_chon(j, _du_lieu())
    assert [m["pop"] for m in ra["chon"]] == ["DNGP003", "DNGP001"], "thứ tự là của AI, POP bán ít vẫn đứng đầu"
    assert ra["chon"][0]["diem"] == ["Chỉ có 7 hợp đồng."] and "200 tờ rơi" in ra["chon"][0]["viec"] and ra["chon"][1]["diem"] == ["Còn 40 port trống."]
    assert ra["chon"][1]["luu_y"] == "", "số của POP khác không được gán cho POP này"
    assert ra["bo"] == 3 and ra["bo_qua"][0]["pop"] == "DNGP002" and ra["so_pop"] == 3 and ra["chon"][1]["so"]["port_trong"] == 40
    assert ac.kiem_chon({"chon": [{"pop": "DNGP999"}]}, _du_lieu()) is None and ac.kiem_chon(None, _du_lieu()) is None


def test_chua_chay_khong_co_pop_nao_chay_xong_moi_hien_dung_pop_ai_chon(monkeypatch):
    from flask_login import login_user

    from app.ui.app import app
    from app.ui.pages import thitruong_chon as man

    with session_scope() as s:
        tro_ly._dam_bao_bang()
        s.query(AiNhanXet).filter(AiNhanXet.loai == "tt_pop").delete()
    gui = []

    def hoi_gia(tin, *a, **kw):
        du_lieu = json.loads(tin[1]["content"])["du_lieu"]
        gui.append(du_lieu)
        it_nhat = du_lieu["pop"][-1]["pop"]
        return {"content": json.dumps({"tom_tat": "Đi POP này.", "chon": [{"pop": it_nhat, "tieu_de": "Ít người đi", "diem": ["Chưa ai phủ."], "viec": "Gõ cửa.", "luu_y": ""}],
                                       "bo_qua": [], "nen_ghi_them": ""}, ensure_ascii=False)}

    monkeypatch.setattr(tro_ly, "kiem_tra", lambda user, ch=None: {"model_nhan_xet": "m", "key": "k"})
    monkeypatch.setattr(tro_ly, "hoi", hoi_gia)
    with app.server.test_request_context():
        _bat()
        login_user(_tk("admin"))
        truoc = man.cb_ve("cp", "", None, "DNG", {})
        assert truoc[0] == [] and truoc[3] is None and truoc[6]["dong"] == [] and not gui, "chưa bấm thì không có POP, không có bản đồ, không có dòng terminal"
        gom, yeu_cau = man.cb_gom(1, "", "DNG", "cp")
        assert "đã đọc" in gom["dong"][0][1] and yeu_cau == {"phong": "", "khu": "DNG", "lan": 1} and not gui
        kho, xong = man.cb_ai_chon(yeu_cau, {})
        assert xong["khoa"] == gom["khoa"] and not xong["loi"] and len(gui) == 1
        sau = man.cb_ve("cp", "", None, "DNG", kho)
        pop = gui[0]["pop"][-1]["pop"]
        assert pop in repr(sau[0]) and "AI chọn thứ 1" in repr(sau[0]) and "NÊN ĐI" not in repr(sau[0])
        assert man.cb_ve("cp", "", None, "QNM", kho)[0] == [], "khu khác phải chạy riêng"
        assert "AI chọn thứ 1" in repr(man.cb_ve("cp", "", pop, "DNG", kho)[1])
        kho2, xong2 = man.cb_ai_chon(yeu_cau, {})
        assert len(gui) == 1 and "dùng lại" in xong2["dong"][0][1] and kho2 == kho, "cùng bộ số thì không gọi AI lại"


def test_ai_loi_thi_bao_loi_khong_dua_danh_sach_theo_luat(monkeypatch):
    from dash import no_update
    from flask_login import login_user

    from app.ui.app import app
    from app.ui.pages import thitruong_chon as man

    with session_scope() as s:
        tro_ly._dam_bao_bang()
        s.query(AiNhanXet).filter(AiNhanXet.loai == "tt_pop").delete()

    def tat(user, ch=None):
        raise tro_ly.LoiAI("Trợ lý AI đang tắt.")

    monkeypatch.setattr(tro_ly, "kiem_tra", tat)
    with app.server.test_request_context():
        _bat()
        login_user(_tk("admin"))
        kho, xong = man.cb_ai_chon({"phong": "", "khu": "DNG", "lan": 1}, {})
    assert kho is no_update and xong["loi"] and "đang tắt" in xong["dong"][0][1]
