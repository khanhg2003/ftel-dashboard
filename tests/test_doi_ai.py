"""Đội AI thị trường: gom số, kiểm dữ liệu, bài học, lập và phản biện bằng AI giả, rủi ro, chuyển sang luật khi không có AI, tạm dừng / dừng hẳn, quyền, chặn chạy chồng, tin Zalo và gửi thử."""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date, timedelta
from pathlib import Path

import pytest

from tests.test_thi_truong import NAY, _bat, _phong, _tk, pytestmark, sach  # noqa: F401  (pytestmark + fixture dọn bảng)


@pytest.fixture(scope="module")
def kho():
    from app.thi_truong import doi_ai_so_lieu as sl
    return sl.thu(NAY)


def _goi(ten: str, tham_so: dict, i: int = 1) -> dict:
    return {"id": f"c{i}", "type": "function", "function": {"name": ten, "arguments": json.dumps(tham_so)}}


def _json(ds) -> dict:
    return {"content": json.dumps({"phuong_an": ds}, ensure_ascii=False)}


def _pa(kho, phong: str, ma: str, **them) -> dict:
    pop = (kho["phuong"].get(ma) or {}).get("pop") or []
    return {"phong": phong, "ma": ma, "pop": pop[0]["ma_pop"] if pop else "", "ngay": kho["ngay"][1].isoformat(), "loai": "ban_moi", "cach_lam": ["go_cua"], "vi_sao": "Phòng đang bán ở phường này.",
            "viec": "Gõ cửa theo cụm tổ.", "rui_ro": "", **them}


def _ai_gia(lap: list, soat: list | None = None):
    """AI giả: trả lần lượt các câu đã soạn cho tác nhân lập và tác nhân phản biện."""
    hang = {"lap": list(lap), "soat": list(soat or [])}
    nhan = []

    def hoi_ai(messages, tools, vai):
        nhan.append((vai, [m.get("content") for m in messages]))
        return hang[vai].pop(0) if hang[vai] else {"content": '{"nhan_xet": []}'}
    hoi_ai.nhan = nhan
    return hoi_ai


def test_gom_so_khong_co_ten_khach_va_lap_cho_tuan_toi(kho):
    from app.thi_truong import doi_ai_so_lieu as sl
    assert kho["phong"] and kho["phuong"] and kho["ngay"][0].weekday() == 0 and kho["ngay"][0] > NAY.date()
    assert sl.ngay_ke_hoach(NAY.date() - timedelta(days=1))[0] == NAY.date() - timedelta(days=1), "chạy thứ Hai thì lập cho chính tuần đó"
    chu = json.dumps(kho["phuong"], ensure_ascii=False, default=str).lower()
    assert "ten_kh" not in chu and "khach_hang" not in chu and "acc_norm" not in chu
    ds, cau = sl.chay_cong_cu(kho, "danh_sach_phuong", {"sap_theo": "tiem_nang", "so": 5})
    assert len(ds) == 5 and "Tra danh sách" in cau
    ho_so, _ = sl.chay_cong_cu(kho, "ho_so_phuong", {"ma": [ds[0]["mã"], "ma la"]})
    assert len(ho_so) == 1 and ho_so[0]["mã"] == ds[0]["mã"]


def test_phan_bien_bang_luat_chan_dung_loi(kho):
    from app.thi_truong import doi_ai_nao as nao
    p0, p1 = list(kho["phong"])[:2]
    m0, m1 = list(kho["phuong"])[:2]
    loi = nao.kiem(kho, [nao.chuan(x) for x in (
        _pa(kho, p0, m0), _pa(kho, p1, m0), _pa(kho, p0, m1), _pa(kho, "IBB99", m1), _pa(kho, p1, "DNG|Xa La"),
        _pa(kho, p1, m1, ngay="2020-01-01"), _pa(kho, p1, m1, vi_sao="Phường này có 98765 hộ."), _pa(kho, p1, m1, viec="Hỏi khách đã đấu nối chưa."),
        _pa(kho, p1, m1, cach_lam=["bay"]))])
    assert loi[0] == []
    chu = [" ".join(x) for x in loi[1:]]
    for i, doan in enumerate(("đã giao cho phòng khác", "đã có một phương án", "không có", "không có trong dữ liệu", "ngoài tuần", "Số 98765 ở phần lý do", "không được phép", "cách làm")):
        assert doan in chu[i], (i, chu[i])
    het = {**kho, "phuong": {**kho["phuong"], m1: {**kho["phuong"][m1], "tt_nang_luc": "het_port", "nang_luc": "Hết port"}}}
    assert "không được đẩy bán" in " ".join(nao.kiem(het, [nao.chuan(_pa(kho, p1, m1))])[0])
    assert nao.kiem(het, [nao.chuan(_pa(kho, p1, m1, loai="khao_sat"))])[0] == []


def test_phuong_an_phai_chon_pop_trong_phuong_va_khong_ban_vao_pop_het_port(kho):
    from app.thi_truong import doi_ai_nao as nao
    p1 = list(kho["phong"])[1]
    m1 = next(m for m, x in kho["phuong"].items() if len(x["pop"]) >= 2)
    pops = kho["phuong"][m1]["pop"]
    ma_pop = [d["ma_pop"] for d in pops]
    kiem = lambda kho_, **them: " ".join(nao.kiem(kho_, [nao.chuan(_pa(kho, p1, m1, **them))])[0])                       # noqa: E731
    assert kiem(kho) == "" and kiem(kho, pop=ma_pop[1].lower()) == "", "chọn POP khác trong phường, gõ thường cũng nhận"
    assert "Chưa chọn POP" in kiem(kho, pop="") and ma_pop[0] in kiem(kho, pop="")
    assert "không nằm trong hồ sơ" in kiem(kho, pop="DNGP999")
    assert kiem(kho, pop="", loai="khao_sat") == "", "khảo sát thì không bắt buộc POP"
    het = {**kho, "phuong": {**kho["phuong"], m1: {**kho["phuong"][m1], "pop": [{**pops[0], "tt_nang_luc": "het_port", "nang_luc": "Hết port"}, *pops[1:]]}}}
    assert "POP " + ma_pop[0] in kiem(het, pop=ma_pop[0]) and "không được đẩy bán" in kiem(het, pop=ma_pop[0])
    assert kiem(het, pop=ma_pop[0], loai="giu_khach") == "", "giữ khách vẫn được vào POP hết port"
    assert nao.mo_ta(kho, nao.chuan(_pa(kho, p1, m1))).count("POP " + ma_pop[0]) == 1
    luat = {x["phong"]: x for x in nao.theo_luat(kho)}
    assert luat and all(not x["pop"] or x["pop"] in [d["ma_pop"] for d in kho["phuong"][x["ma"]]["pop"]] for x in luat.values())


def test_ca_doi_chay_ai_tra_so_bi_tra_lai_roi_sua(kho):
    from app.thi_truong import doi_ai
    p0 = list(kho["phong"])[0]
    m0 = kho["phong"][p0]["phuong_ban_nhieu"][0]["ma"]
    ai = _ai_gia(lap=[{"content": None, "tool_calls": [_goi("ho_so_phuong", {"ma": [m0]})]}, _json([_pa(kho, p0, m0, vi_sao="Có 98765 hộ.")]), _json([_pa(kho, p0, m0)])])
    lan = doi_ai.tao_lan(_tk("admin"), NAY)
    doi_ai.chay(lan, NAY, "kiemthu.admin", ai)
    kq = doi_ai.moi_nhat()
    assert kq["trang_thai"] == "xong" and kq["nguon"] == "ai"
    chu = [f"{x['ten']}: {x['noi_dung']}" for x in kq["nhat_ky"]]
    assert any("Xem hồ sơ" in c for c in chu) and any("Phản biện: Trả lại" in c for c in chu) and any("Sau khi sửa" in c for c in chu)
    muc = {(x["tac_nhan"], x["muc"]) for x in kq["nhat_ky"]}
    assert {(2, "ai"), (2, "tra"), (3, "ai"), (3, "dat"), (3, "chuyen"), (1, "chuyen")} <= muc, "màn hình diễn theo các mức này"
    ds = kq["ket_qua"]["phuong_an"]
    (p,) = [x for x in ds if x["phong"] == p0]
    assert p["nguon"] == "ai" and p["tin_cay"] == "Thấp" and "chưa rõ port" in p["thieu"] and p["do_bang"] and p["ngay_chu"].startswith("thứ Ba")
    assert p["rui_ro_muc"] in ("cao", "vua", "thap") and isinstance(p["rui_ro_ds"], list)
    assert len(ds) > 1 and all(x["nguon"] == "luat" for x in ds if x["phong"] != p0), "phòng AI không làm được phải bù bằng luật"
    assert any("Bù theo luật" in c for c in chu) and "98765" in " ".join(c for c in chu if "Trả lại" in c), "câu trả lại phải nói đúng số sai"
    assert [kq["tac_nhan"][str(i)]["tt"] for i in doi_ai.THU_TU] == ["xong"] * 7
    thu_tu = list(dict.fromkeys(x["tac_nhan"] for x in kq["nhat_ky"]))
    assert thu_tu == list(doi_ai.THU_TU), "bảy tác nhân làm đúng thứ tự"
    assert "kiem" in kq["ket_qua"] and "bai_hoc" in kq["ket_qua"]
    assert any(vai == "lap" and "Phản biện trả lại" in str(noi_dung) for vai, noi_dung in ai.nhan), "lỗi phải được gửi lại cho tác nhân lập"


def test_y_kien_phan_bien_chua_giai_quyet_thi_giu_kem_ghi_chu(kho):
    from app.thi_truong import doi_ai_nao as nao
    p0 = list(kho["phong"])[0]
    m0 = list(kho["phuong"])[0]
    chan = {"content": json.dumps({"nhan_xet": [{"stt": 1, "dat": False, "ly_do": "Nên chọn phường khác."}]})}
    ai = _ai_gia(lap=[_json([_pa(kho, p0, m0)])] * 3, soat=[chan] * 3)
    ds = nao.lap_va_soat(kho, ai, lambda *a: None, lambda *a: None)
    assert len(ds) == 1 and ds[0]["phan_bien"] == "Nên chọn phường khác."
    assert sum(1 for vai, _ in ai.nhan if vai == "lap") == 1 + nao.VONG_SUA


def test_khong_co_ai_hoac_ai_loi_thi_lap_theo_luat_va_noi_ro():
    from app import tro_ly
    from app.thi_truong import doi_ai

    def hong(*_):
        raise tro_ly.LoiAI("OpenAI báo lỗi 500.")
    for hoi_ai in (None, hong, _ai_gia(lap=[{"content": "xin lỗi"}])):
        lan = doi_ai.tao_lan(_tk("admin"), NAY)
        doi_ai.chay(lan, NAY, "kiemthu.admin", hoi_ai)
        kq = doi_ai.moi_nhat()
        assert kq["trang_thai"] == "xong" and kq["nguon"] == "luat" and kq["ket_qua"]["phuong_an"]
        assert any("Chưa dùng được AI" in x["noi_dung"] for x in kq["nhat_ky"])
        assert len({p["ma"] for p in kq["ket_qua"]["phuong_an"]}) == len(kq["ket_qua"]["phuong_an"])


def test_quyen_chay_chong_va_gioi_han_luot():
    from app.thi_truong import doi_ai
    with pytest.raises(doi_ai.LoiDoiAi, match="Ban Giám đốc"):
        doi_ai.tao_lan(_tk("phong", ["IBB1"]), NAY)
    bgd = _tk("admin")
    doi_ai.tao_lan(bgd, NAY)
    with pytest.raises(doi_ai.LoiDoiAi, match="đang chạy"):
        doi_ai.tao_lan(bgd, NAY)
    from app.db import session_scope
    from app.thi_truong.models import TtDoiAi
    with session_scope() as s:
        r = s.query(TtDoiAi).one()
        r.cap_nhat -= timedelta(minutes=doi_ai.TREO_PHUT + 1)
    kq = doi_ai.moi_nhat()
    assert kq["trang_thai"] == "loi" and "bị ngắt" in kq["nhat_ky"][-1]["noi_dung"]
    for _ in range(doi_ai.TOI_DA_NGAY - 1):
        lan = doi_ai.tao_lan(bgd, NAY)
        doi_ai._ket_thuc(lan, "xong", "luat", {}, 0.0)
    with pytest.raises(doi_ai.LoiDoiAi, match="đủ"):
        doi_ai.tao_lan(bgd, NAY)


def test_tin_zalo_va_chi_gui_thu_cho_nguoi_duoc_chon(monkeypatch):
    from app import ban_tin, zalo_bot
    from app.thi_truong import doi_ai
    da_gui = []
    monkeypatch.setattr(zalo_bot, "gui_tin_du_phong", lambda chat, tin, **_: da_gui.append((chat, str(tin))))
    ds = [{"id": 1, "ten": "Người thử", "chat_id": "chat-1", "bat": True}, {"id": 2, "ten": "Người khác", "chat_id": "chat-2", "bat": True}]
    monkeypatch.setattr(ban_tin, "ds_nguoi_nhan", lambda loai=None, chi_bat=False: ds if loai == "bgd" else [])
    bgd = _tk("admin")
    lan = doi_ai.bat_dau(bgd, NAY, nen=False)
    assert da_gui == [], "chạy xong chưa được gửi gì"
    kq = doi_ai.moi_nhat()["ket_qua"]
    tin = doi_ai.tin_zalo(kq)
    assert tin and all(len(t) <= ban_tin.TOI_DA_KY_TU for t in tin) and "BẢN THỬ" in tin[0]
    chu = "".join(tin)
    assert all(f"{p['phong']} · {p['phuong']}" in chu for p in kq["phuong_an"]) and "dong y" not in chu
    assert doi_ai.nguoi_nhan_thu() == [{"label": "Người thử", "value": 1}, {"label": "Người khác", "value": 2}]
    with pytest.raises(doi_ai.LoiDoiAi, match="Chọn người"):
        doi_ai.gui_thu(bgd, lan, None)
    with pytest.raises(doi_ai.LoiDoiAi):
        doi_ai.gui_thu(_tk("phong", ["IBB1"]), lan, 1)
    assert "Người thử" in doi_ai.gui_thu(bgd, lan, 1)
    assert len(da_gui) == len(tin) and {c for c, _ in da_gui} == {"chat-1"}
    assert "Đã gửi thử" in doi_ai.moi_nhat()["nhat_ky"][-1]["noi_dung"]
    with pytest.raises(doi_ai.LoiDoiAi, match="mới nhất"):
        doi_ai.gui_thu(bgd, lan + 999, 1)


def test_so_gui_cho_ai_khong_co_chu_go_tu_do_hay_tai_khoan_sale():
    from app.db import session_scope
    from app.models import StaffMap
    from app.thi_truong import doi_ai_so_lieu as sl, nhat_ky, nhat_ky_mau as mau
    from tests.test_nhat_ky import _dang_ky, _tho
    khu = _dang_ky(_phong())
    nhat_ky.luu(_tk("admin"), {"khu_id": khu}, _tho(chu={k: "chuthurieng" for k in mau.CHU}), True, NAY)
    kho = sl.thu(NAY + timedelta(days=1))
    assert any(x["nhat_ky"] for x in kho["phuong"].values()), "nhật ký vừa ghi phải vào hồ sơ phường"
    chu = json.dumps([kho["phuong"], kho["phong"]], ensure_ascii=False, default=str).lower()
    assert "chuthurieng" not in chu
    with session_scope() as s:
        acc = [a for (a,) in s.query(StaffMap.acc_norm).limit(300) if a and "." in a]
    assert acc and not [a for a in acc if a.lower() in chu]


def test_man_hinh_va_callback_chi_ban_giam_doc():
    from dash.exceptions import PreventUpdate
    from flask_login import login_user

    from app.thi_truong import doi_ai
    from app.ui.app import app
    from app.ui.pages import thitruong_doi_ai as man
    with app.server.test_request_context():
        _bat()
        login_user(_tk("phong", [_phong(0)]))
        assert "dtt-ai-chay" not in repr(man.vung())
        for ham, tham in ((man.cb_nap, ("tv", None, 0)), (man.cb_chay, (1, 0)), (man.cb_gui, (1, 1, 1, 0)), (man.cb_lenh, (1, 0, 0, 1, 0, "dtt-ai-tam")),
                          (man.cb_y_kien, (1, 0, None, 1, {"type": "dtt-ai-ok", "i": 1}))):
            with pytest.raises(PreventUpdate):
                ham(*tham)
    lan = doi_ai.tao_lan(_tk("admin"), NAY)
    assert "đang làm việc" in man.ve_trang_thai(doi_ai.moi_nhat())
    doi_ai.chay(lan, NAY, "kiemthu.admin", None)
    kq = doi_ai.moi_nhat()
    assert "theo luật" in man.ve_trang_thai(kq) and "doi-pa" in str(man.ve_phuong_an(kq))
    goi = man.du_lieu(kq)
    assert goi["id"] == lan and goi["tt"] == "xong" and goi["chi_phi"] == "" and len(goi["nk"]) == len(kq["nhat_ky"]) and all(len(d) == 4 for d in goi["nk"])
    assert goi["nk"][-1][1] == 4 and goi["nk"][0][1] == 1 and json.dumps(goi, ensure_ascii=False)
    assert man.du_lieu(None)["id"] == 0 and man.ve_phuong_an(None) is None


def test_phong_dieu_hanh_dien_dung_tac_nhan_theo_nhat_ky():
    """Chạy đúng hàm `tinhBan` của trình duyệt bằng Node: bàn xếp theo thứ tự làm việc, bàn nào đang làm theo dòng nhật ký đang diễn, dừng thì hiện đúng chỗ dừng."""
    from app.thi_truong import doi_ai
    node = shutil.which("node")
    if not node:
        pytest.skip("Máy không có Node")
    tt = list(doi_ai.THU_TU)                                  # 1, 6, 5, 2, 3, 7, 4
    nk = [["", n, "", "x"] for n in (1, 6, 5, 2, 3, 2, 3)]
    xong = {str(i): {"tt": "xong"} for i in tt}
    do_dang = {**xong, "2": {"tt": "dang"}, "3": {"tt": "cho"}, "7": {"tt": "cho"}, "4": {"tt": "cho"}}
    goc = {"id": 1, "thu_tu": tt, "nk": nk}
    vao = [[{"id": 0, "thu_tu": tt, "nk": []}, 0], [{**goc, "tt": "xong", "tac_nhan": xong}, 0], [{**goc, "tt": "xong", "tac_nhan": xong}, 5],
           [{**goc, "tt": "chay", "nk": nk[:5], "tac_nhan": {}}, 5], [{**goc, "tt": "xong", "tac_nhan": xong}, 7],
           [{**goc, "tt": "tam_dung", "tac_nhan": do_dang}, 7], [{**goc, "tt": "xong", "tac_nhan": {str(i): {"tt": "xong"} for i in (1, 2, 3, 4)}}, 7]]
    js = Path(__file__).resolve().parent.parent / "assets" / "doi_ai.js"
    ma = "const m = require(process.argv[1]); const v = JSON.parse(require('fs').readFileSync(0, 'utf8')); console.log(JSON.stringify(v.map(a => m.tinhBan(a[0], a[1]))))"
    kq = subprocess.run([node, "-e", ma, str(js)], input=json.dumps(vao), capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert kq.returncode == 0, kq.stderr
    chua_co, dau, tra_ve, cho_ai, het, tam, luot_cu = json.loads(kq.stdout)
    assert chua_co["dang"] == 0 and chua_co["ban"] == ["cho"] * 7
    assert dau["dang"] == 1 and dau["ban"] == ["dang"] + ["cho"] * 6
    assert tra_ve["dang"] == 2 and tra_ve["ban"] == ["xong"] * 3 + ["dang"] + ["cho"] * 3, "bị trả về thì Phản biện chờ lại"
    assert cho_ai["dang"] == 3 and cho_ai["dienTiep"], "đang chạy mà hết dòng thì tác nhân của dòng cuối vẫn đang làm"
    assert het["dang"] == 0 and not het["dienTiep"] and het["ban"] == ["xong"] * 7
    assert not tam["dienTiep"] and tam["ban"] == ["xong"] * 3 + ["tam"] + ["cho"] * 3
    assert luot_cu["ban"] == ["xong", "chua", "chua", "xong", "xong", "chua", "xong"], "lượt chạy từ trước chưa có ba tác nhân mới"


# ------------------------------------------------------------------ câu chữ AI
def test_so_sai_noi_ro_con_so_va_cho_phep_so_ke_hoach(kho):
    from app.thi_truong import doi_ai_nao as nao
    p0 = list(kho["phong"])[0]
    m0 = list(kho["phuong"])[0]
    loi = lambda **them: " ".join(nao.kiem(kho, [nao.chuan(_pa(kho, p0, m0, **them))])[0])                # noqa: E731
    assert loi(viec="Đi 17h-19h30, 3 người, gõ 40 nhà, phát 1.200 tờ, quay lại sau 2 ngày lúc 08:00.") == ""
    assert "Số 98765 ở phần việc cần làm" in loi(viec="Phường có 98765 hợp đồng, ghé hết.")
    assert "Số 98765 ở phần rủi ro" in loi(rui_ro="Có 98765 hộ đã dùng mạng khác.")
    assert "phong_ban_90_ngay" in loi(vi_sao="Theo phong_ban_90_ngay thì nên đi.")
    assert "P01" in loi(vi_sao="Nên đi P01.")


def test_ban_gui_ai_khong_co_ten_cot_ky_thuat_va_ma_phuong_doi_lai_dung(kho):
    from app.thi_truong import doi_ai_nao as nao, doi_ai_so_lieu as sl
    chu = json.dumps(sl.cho_ai(kho, [list(kho["phuong"].values()), list(kho["phong"].values())]), ensure_ascii=False, default=str)
    assert "_" not in chu and "DNG|" not in chu and "QNM|" not in chu
    for ten in ("danh_sach_phuong", "thong_tin_phong"):
        kq, _ = sl.chay_cong_cu(kho, ten, {"sap_theo": "ban_giam"})
        assert "_" not in json.dumps(kq, ensure_ascii=False, default=str), ten
    ma = list(kho["phuong"])[3]
    assert nao.chuan({"ma": kho["ma_ngan"][ma]}, kho)["ma"] == ma and nao.chuan({"ma": "P999"}, kho)["ma"] == "P999"
    assert "khách online" in nao.LOI_DAN_LAP and "đã lắp xong" in nao.LOI_DAN_LAP


# ------------------------------------------------------------------ Kiểm dữ liệu, Học bài học, Quản trị rủi ro
def _nk(i, ma, phong="IBB1", ngay=date(2026, 9, 1), **so):
    from app.thi_truong import nhat_ky_mau as mau
    return {"id": i, "ma": ma, "phong_code": phong, "ngay": ngay, "ho_ghe": 30, "ho_gap": 20, "ho_tu_van": 10, "ky_nong": 2, "data_khtn": 5,
            **{k: None for k in mau.NHA_MANG}, "tiep_can": "", "them": {}, **so}


def test_kiem_du_lieu_chan_so_vo_ly_va_nhat_ky_chep_lai():
    from app.thi_truong import doi_ai_kiem as kiem, doi_ai_so_lieu as sl
    kho = sl.thu(NAY)
    m0, m1 = list(kho["phuong"])[:2]
    kho["phuong"][m0].update(hd_6_thang=10, da_online_6_thang=50)
    kho["hop_dong"] = kho["hop_dong"][kho["hop_dong"].ngay_tao.dt.date != kho["den"] - timedelta(days=3)]      # giả như thiếu file một ngày
    kho["ds_nk"] = [_nk(1, m1, ho_ghe=900), _nk(2, m1), _nk(3, m1), _nk(4, m1, ho_gap=12, ky_nong=9), _nk(5, m1, ho_gap=15)]
    ds = kiem.kiem(kho, NAY.date())
    chu = " | ".join(x["chu"] for x in ds)
    assert "chậm" in chu and "không có hợp đồng nào" in chu and "đã online nhiều hơn" in chu
    assert "ghé 900 hộ" in chu and "ký 9 trên 12" in chu and "giống hệt nhau" in chu
    assert ds[0]["muc"] == "nang" and m0 in kho["nghi"] and kho["so_ban_nghi"] and kiem.SO_BAN_NGHI in kho["thieu"]
    assert [x["id"] for x in kho["ds_nk"]] == [5], "nhật ký nghi không được dùng tiếp"
    assert kho["phuong"][m0]["canh_bao_du_lieu"]


def test_do_chuyen_di_so_voi_da_chung_ca_chi_nhanh():
    import pandas as pd

    from app.thi_truong import doi_ai_hoc as hoc
    ngay = date(2026, 9, 20)
    truoc, sau = ngay - timedelta(days=5), ngay + timedelta(days=5)
    dong = lambda phuong, d, n: [{"khu": "DNG", "phuong": phuong, "phong": "IBB1", "ngay_tao": pd.Timestamp(d)}] * n          # noqa: E731
    nen = dong("Khac", truoc, 100) + dong("Khac", sau, 100)                       # cả chi nhánh đi ngang

    def do(a, b, them=()):
        return hoc.do_chuyen_di({"den": date(2026, 11, 1), "hop_dong": pd.DataFrame(nen + list(them) + dong("A", truoc, a) + dong("A", sau, b))}, "IBB1", "DNG|A", ngay)
    assert do(4, 20)[0] == "tot" and "tăng hơn đà chung" in do(4, 20)[1]
    assert do(20, 4)[0] == "kem" and do(10, 11)[0] == "nhu_chung" and do(1, 2)[0] == "chua_du"
    assert do(10, 20, dong("Khac", sau, 200))[0] != "tot", "cả chi nhánh cùng tăng gấp ba thì không phải nhờ chuyến đi"
    cho = hoc.do_chuyen_di({"den": ngay + timedelta(days=3), "hop_dong": pd.DataFrame(nen)}, "IBB1", "DNG|A", ngay)
    assert cho[0] == "cho" and "Chờ đủ" in cho[1]


def test_bac_phuong_an_thi_luot_sau_khong_giao_lai():
    from app.thi_truong import doi_ai_hoc as hoc, doi_ai_nao as nao, doi_ai_so_lieu as sl
    bgd = _tk("admin")
    p0 = _phong(0)
    kho = sl.thu(NAY)
    goc = next(x for x in nao.theo_luat(kho) if x["phong"] == p0)
    with pytest.raises(ValueError, match="lý do"):
        hoc.ghi_phan_hoi(bgd, 1, p0, goc["ma"], "bac")
    with pytest.raises(ValueError, match="Ban Giám đốc"):
        hoc.ghi_phan_hoi(_tk("phong", [p0]), 1, p0, goc["ma"], "dong_y")
    hoc.ghi_phan_hoi(bgd, 1, p0, goc["ma"], "dong_y", luc=NAY)
    hoc.ghi_phan_hoi(bgd, 1, p0, goc["ma"], "bac", "khong_hop", luc=NAY)
    assert hoc.phan_hoi_cua(1) == {(p0, goc["ma"]): ("bac", "khong_hop")}, "đổi ý thì ghi đè, không nhân đôi"
    kho = sl.thu(NAY)
    bai = hoc.hoc(kho, NAY.date())
    assert kho["bac"] == {(p0, goc["ma"]): hoc.LY_DO["khong_hop"]} and "bác" in bai[0]["chu"] and bai[0]["chu"] in kho["phuong"][goc["ma"]]["bai_hoc"]
    assert "đã bác" in " ".join(nao.kiem(kho, [nao.chuan(_pa(kho, p0, goc["ma"]))])[0])
    assert all(x["ma"] != goc["ma"] for x in nao.theo_luat(kho) if x["phong"] == p0)
    assert "không giao lại" in nao.yeu_cau(kho)
    sau = sl.thu(NAY + timedelta(days=hoc.BAC_NGAY + 2))
    hoc.hoc(sau, (NAY + timedelta(days=hoc.BAC_NGAY + 2)).date())
    assert not sau["bac"], "quá hạn nhớ thì được giao lại"


def test_rui_ro_trung_dia_ban_va_so_lieu_nghi_la_cao(kho):
    from app.thi_truong import doi_ai_rui_ro as rr
    p0 = list(kho["phong"])[0]
    ma = kho["phong"][p0]["phuong_ban_nhieu"][0]["ma"]
    sach_ = {**kho["phuong"][ma], "da_dang_ky": [], "so_ngay_chua_di": 60, "tt_nang_luc": "du", "port": {"trong": 5, "tong": 10}, "dvkh": None, "hd_6_thang": 100}
    gia = {**kho, "phuong": {**kho["phuong"], ma: sach_}, "nghi": set(), "so_ban_nghi": False, "bai_hoc": []}
    p = {"phong": p0, "ma": ma, "loai": "ban_moi", "phan_bien": ""}
    assert rr.cham(gia, p) == ("thap", [])
    muc, ds = rr.cham({**gia, "phuong": {**gia["phuong"], ma: {**sach_, "da_dang_ky": ["IBB99 ngày 16/12"]}}}, p)
    assert muc == "cao" and "Trùng địa bàn" in ds[0] and "Chia tuyến" in ds[0]
    assert rr.cham({**gia, "nghi": {ma}}, p)[0] == "cao"
    assert rr.cham(gia, {**p, "phan_bien": "x"})[0] == "vua"
    assert rr.cham({**gia, "phuong": {**gia["phuong"], ma: {**sach_, "so_ngay_chua_di": 3, "port": None, "dvkh": {"can_giu": True}}}}, p)[0] == "cao"


# ------------------------------------------------------------------ tạm dừng, tiếp tục, dừng hẳn
def _chay_va_ra_lenh(lenh_ai: str, kho, monkeypatch, khi_cho=None):
    """Chạy một lượt; ở lần gọi AI đầu tiên Ban Giám đốc bấm `lenh_ai`; `khi_cho(bgd, lan)` được gọi trong lúc đội đứng chờ."""
    from app.thi_truong import doi_ai, doi_ai_lenh as lenh
    bgd = _tk("admin")
    lan = doi_ai.tao_lan(bgd, NAY)
    p0 = list(kho["phong"])[0]
    thay = []

    def hoi_ai(messages, tools, vai):
        if vai == "lap" and not thay:
            thay.append(lenh.ra_lenh(bgd, lan, lenh_ai))
            return {"content": None, "tool_calls": [_goi("thong_tin_phong", {})]}
        return _json([_pa(kho, p0, kho["phong"][p0]["phuong_ban_nhieu"][0]["ma"])]) if vai == "lap" else {"content": '{"nhan_xet": []}'}

    def ngu(_giay):
        with pytest.raises(doi_ai.LoiDoiAi, match="tạm dừng"):
            doi_ai.tao_lan(bgd, NAY)
        assert doi_ai.moi_nhat()["trang_thai"] == "tam_dung"
        khi_cho(bgd, lan)
    monkeypatch.setattr(lenh.time, "sleep", ngu)
    doi_ai.chay(lan, NAY, bgd.username, hoi_ai)
    monkeypatch.undo()
    return doi_ai.moi_nhat(), bgd, lan


def test_tam_dung_roi_tiep_tuc_lam_not(kho, monkeypatch):
    from app.thi_truong import doi_ai_lenh as lenh
    kq, bgd, lan = _chay_va_ra_lenh("tam_dung", kho, monkeypatch, lambda bgd, lan: lenh.ra_lenh(bgd, lan, "tiep"))
    chu = [x["noi_dung"] for x in kq["nhat_ky"]]
    assert kq["trang_thai"] == "xong" and kq["ket_qua"]["phuong_an"]
    i = next(i for i, c in enumerate(chu) if "Đã tạm dừng" in c)
    assert "Tiếp tục làm việc" in chu[i + 1]
    with pytest.raises(ValueError, match="đã kết thúc"):
        lenh.ra_lenh(bgd, lan, "dung")
    with pytest.raises(ValueError, match="Ban Giám đốc"):
        lenh.ra_lenh(_tk("phong", ["IBB1"]), lan, "dung")


def test_dung_han_khong_co_phuong_an(kho, monkeypatch):
    from app.thi_truong import doi_ai
    from app.ui.pages import thitruong_doi_ai as man
    kq, bgd, _ = _chay_va_ra_lenh("dung", kho, monkeypatch)
    assert kq["trang_thai"] == "dung" and not kq["ket_qua"] and "dừng hẳn" in kq["nhat_ky"][-1]["noi_dung"]
    assert not any("Chuyển sang lập theo luật" in x["noi_dung"] for x in kq["nhat_ky"]), "dừng hẳn không phải là AI lỗi"
    assert "đã dừng hẳn" in man.ve_trang_thai(kq) and "không có phương án" in str(man.ve_phuong_an(kq))
    assert man._nut_lenh(kq) == (man.AN, man.AN, man.AN)
    doi_ai.tao_lan(bgd, NAY)                                  # dừng rồi thì cho chạy lượt mới được


def test_tam_dung_qua_lau_thi_tu_dung(kho, monkeypatch):
    from app.thi_truong import doi_ai_lenh as lenh
    that = lenh.TAM_TOI_DA_PHUT
    lenh.TAM_TOI_DA_PHUT = 0
    try:
        kq, _, _ = _chay_va_ra_lenh("tam_dung", kho, monkeypatch)
    finally:
        lenh.TAM_TOI_DA_PHUT = that
    assert kq["trang_thai"] == "dung" and "tự dừng hẳn" in kq["nhat_ky"][-1]["noi_dung"]


def test_dong_y_bac_tu_man_hinh_ghi_vao_database():
    from flask_login import login_user

    from app.thi_truong import doi_ai, doi_ai_hoc as hoc
    from app.ui.app import app
    from app.ui.pages import thitruong_doi_ai as man
    bgd = _tk("admin")
    lan = doi_ai.bat_dau(bgd, NAY, nen=False)
    p = doi_ai.moi_nhat()["ket_qua"]["phuong_an"][0]
    with app.server.test_request_context():
        _bat()
        login_user(bgd)
        nut = {"type": "dtt-ai-bac", "i": 1}
        assert "Chọn lý do" in man.cb_y_kien(0, 1, None, lan, nut)
        assert "Đã ghi: bác" in man.cb_y_kien(0, 1, "vua_di", lan, nut)
        assert "mới nhất" in man.cb_y_kien(1, 0, None, lan + 9, {"type": "dtt-ai-ok", "i": 1})
        assert "Đã ghi: bác" in str(man.ve_phuong_an(doi_ai.moi_nhat()))
    assert hoc.phan_hoi_cua(lan) == {(p["phong"], p["ma"]): ("bac", "vua_di")}


# ------------------------------------------------------------------ Sổ của đội: bảng điểm và trí nhớ
def test_cham_diem_tu_nhat_ky_cua_luot_cu():
    from app.thi_truong import doi_ai_so as so
    soat = "Soát luật 7 phương án: mã phòng, phường, ngày, năng lực, con số."
    tra = lambda phong, ly_do="Có con số không khớp với hồ sơ phường và phòng.": f"Trả lại phương án {phong} - Phường A: {ly_do}"        # noqa: E731
    gui = "Gửi AI phản biện soát lại, chờ trả lời."
    dong = [soat, gui, tra("IBB2"), tra("IBB6"), "Trả 2 phương án về cho Lập phương án sửa.", soat, gui, tra("IBB2"), tra("IBB4"), tra("IBB6"), soat, gui, tra("IBB6"),
            tra("IBB7", "Hồ sơ không ghi IBB7 bán ở phường này."), "Đạt: IBB1 - Phường A"]
    d = so.cham_ai(dong)
    assert (d["nop"], d["dat_ngay"], d["bi_bat"]) == (7, 5, 7)
    assert d["loi"] == {"Sai con số": 6, so.LOI_KHAC: 1}
    assert so.cham_ai([soat, "Đạt: IBB1"]) is None, "soát phương án theo luật không phải điểm của AI"
    assert so.cham_ai([soat, gui, soat, "Đạt: IBB1"]) is None, "AI lỗi giữa chừng thì vòng đó không tính"
    assert so.cham_ai([soat, gui, "Đạt: IBB1 - Phường A"])["dat_ngay"] == 7
    assert so.loai_loi("Ban Giám đốc đã bác Phường A cho phòng này.; Số 9 ở phần lý do không có trong hồ sơ") == ["Sai con số", "Giao lại chỗ đã bị bác"]


def test_so_cua_doi_doc_dung_luot_chay_that_va_y_kien(kho):
    from app.thi_truong import doi_ai, doi_ai_hoc as hoc, doi_ai_so as so
    from app.ui.pages import thitruong_doi_so as man
    rong = so.so_cua_doi(NAY)
    assert rong["luot"] == [] and rong["cam"] == [] and "Chưa chạy lượt nào" in str(man.ve(rong))
    p0 = list(kho["phong"])[0]
    m0 = kho["phong"][p0]["phuong_ban_nhieu"][0]["ma"]
    bgd = _tk("admin")
    lan = doi_ai.tao_lan(bgd, NAY)
    doi_ai.chay(lan, NAY, "kiemthu.admin", _ai_gia(lap=[_json([_pa(kho, p0, m0, vi_sao="Có 98765 hộ.")]), _json([_pa(kho, p0, m0)])]))
    hoc.ghi_phan_hoi(bgd, lan, p0, m0, "bac", "vua_di", luc=NAY)
    d = so.so_cua_doi(NAY)
    r = d["luot"][0]
    assert (r["ai"]["nop"], r["ai"]["dat_ngay"], r["ai"]["bi_bat"]) == (1, 0, 1) and r["ai"]["loi"] == {"Sai con số": 1}, "đổi câu nhật ký của Phản biện thì sửa doi_ai_so"
    assert r["bu_luat"] == r["so_pa"] - 1 > 0 and (r["dong_y"], r["bac"]) == (0, 1) and r["da_di"] == 0 and d["chuyen"] == {}
    (c,) = d["cam"]
    assert c["phong"] == p0 and c["ly_do"] == hoc.LY_DO["vua_di"] and c["het"] == NAY.date() + timedelta(days=hoc.BAC_NGAY)
    assert d["bai_hoc"][0]["loai"] == "bac" and d["bai_hoc"][0]["phuong"] == c["phuong"]
    doi_ai.chay(doi_ai.tao_lan(bgd, NAY), NAY, "kiemthu.admin", _ai_gia(lap=[_json([_pa(kho, p0, m0)])] * 3))     # AI giao lại chỗ vừa bị bác
    d = so.so_cua_doi(NAY)
    assert d["doi"] and "đã bác" in d["doi"][0][1] and d["luot"][1]["id"] == lan
    hong = d["luot"][0]
    assert hong["nguon"] == "luat" and hong["ai"]["dat_ngay"] == 0 and hong["bu_luat"] == hong["so_pa"], "AI hỏng hết thì vẫn phải hiện điểm của AI"
    chu = str(man.ve(d))
    assert "Lượt trước: 0/1" in chu and "Đang không giao lại" in chu and "BGĐ bác" in chu and "dtt-so-luot" in chu


def test_chuyen_da_di_chi_tinh_khi_co_nhat_ky_dung_tuan():
    import pandas as pd

    from app.thi_truong import doi_ai_so as so
    tuan = date(2026, 9, 14)
    kho = {"den": date(2026, 9, 16), "hop_dong": pd.DataFrame(columns=["khu", "phuong", "phong", "ngay_tao"]),
           "ds_nk": [{"phong_code": "IBB1", "ma": "DNG|A", "ngay": tuan + timedelta(days=1)}, {"phong_code": "IBB2", "ma": "DNG|B", "ngay": tuan - timedelta(days=1)}]}
    lan = {"tuan": tuan, "kq": {"phuong_an": [{"phong": "IBB1", "ma": "DNG|A"}, {"phong": "IBB2", "ma": "DNG|B"}, {"phong": "IBB3", "ma": "DNG|A"}]}}
    assert so._chuyen_da_di(kho, lan) == {(tuan, "IBB1", "DNG|A"): "cho"}
    assert so._chuyen_da_di(None, lan) == {}


def test_tab_tri_nho_chi_ban_giam_doc():
    from dash import no_update
    from dash.exceptions import PreventUpdate
    from flask_login import login_user

    from app.ui.app import app
    from app.ui.pages import thitruong_doi_so as man
    with app.server.test_request_context():
        _bat()
        login_user(_tk("phong", [_phong(0)]))
        assert "dtt-so-than" not in repr(man.vung()) and man.cb_nap("tq") is no_update
        with pytest.raises(PreventUpdate):
            man.cb_nap("so")
    with app.server.test_request_context():
        login_user(_tk("admin"))
        assert "dtt-so-than" in repr(man.vung()) and "Sổ trí nhớ của đội" in str(man.cb_nap("so"))


# ------------------------------------------------------------------ lý do đi POP cho tin Zalo (09/12/2026)
def _kho_ly_do(port=True, dvkh=True) -> dict:
    pop = {"ma_pop": "DNGP110", "hd_6_thang": 265, "ty_le_online_pct": 80.4, "doi_online_2_thang_pct": -22.0, "roi_mang_luot": 147,
           "port": {"trong": 1695, "tong": 5277, "trong_pct": 32} if port else None, "nang_luc": "Đủ điều kiện", "tt_nang_luc": "du" if port else "chua_du",
           "cum_hop": [{"hop": "DNGP110.0197/HO", "so_hop": 3, "trong": 109}]}
    x = {"phuong": "Phường Hòa Khánh", "khu": "Đà Nẵng", "hd_6_thang": 900, "cn_ban_30_ngay": 222, "cn_ban_30_truoc": 230, "so_ngay_chua_di": 45,
         "dvkh": {"khieu_nai_tren_1000": 4.0, "roi_mang_pct": 0.04, "can_giu": True} if dvkh else None, "pop": [pop]}
    return {"phuong": {"DNG|Phường Hòa Khánh": x}, "thieu": ["Số Dịch vụ khách hàng đã cũ 63 ngày."]}


def test_ly_do_noi_ro_tung_khoi_bang_so_that_va_noi_thang_khi_thieu():
    from app.thi_truong import doi_ai_ly_do as ld
    p = {"ma": "DNG|Phường Hòa Khánh", "pop": "DNGP110", "loai": "ban_moi"}
    ra = ld.dong(_kho_ly_do(), p)
    chu = {m["nhan"]: m["chu"] for m in ra["muc"]}
    assert set(chu) == {"Kinh doanh", "Chăm sóc khách", "Hạ tầng", "Kỹ thuật"}
    assert "265 hợp đồng" in chu["Kinh doanh"] and "giảm 22%" in chu["Kinh doanh"] and "Cả phường Hòa Khánh" in chu["Kinh doanh"]
    assert "147 lượt" in chu["Chăm sóc khách"] and "0,04%" in chu["Chăm sóc khách"] and "63 ngày" in chu["Chăm sóc khách"]
    assert "1.695 / 5.277" in chu["Hạ tầng"] and "DNGP110.0197/HO" in chu["Hạ tầng"]
    thieu = ld.dong(_kho_ly_do(port=False, dvkh=False), p)
    chu = {m["nhan"]: m["chu"] for m in thieu["muc"]}
    assert "Kỹ thuật" not in chu and "Chưa có số port" in chu["Hạ tầng"] and "đấu nối" not in str(ra) + str(thieu)


def test_tin_zalo_co_ly_do_theo_khoi_va_lan_chay_cu_van_gui_duoc():
    from app.thi_truong import doi_ai
    p = {"phong": "IBB1", "phuong": "Phường Hòa Khánh", "pop": "DNGP110", "ngay_chu": "thứ Hai 14/12", "loai_ten": "Đẩy bán mới", "cach_ten": ["Gõ cửa từng nhà"],
         "vi_sao": "cả chi nhánh bán 222", "rui_ro_muc": "thap", "rui_ro_ds": [], "tin_cay": "Thấp", "thieu": ["chưa có nhật ký"]}
    moi = {**p, "ly_do_ds": {"mo": "Đi bán mới: POP bán được nhiều hợp đồng.", "muc": [{"nhan": "Kinh doanh", "chu": "POP có 265 hợp đồng."}, {"nhan": "Hạ tầng", "chu": "Còn 32% port."}]}}
    ra = lambda ds: "".join(str(t) for t in doi_ai.tin_zalo({"tu": "2026-12-14", "den": "2026-12-20", "phuong_an": ds}))          # noqa: E731
    assert "Vì sao đi POP này" in ra([moi]) and "• Kinh doanh: POP có 265 hợp đồng." in ra([moi]) and "• Hạ tầng" in ra([moi])
    assert "Vì: cả chi nhánh bán 222" in ra([p])
