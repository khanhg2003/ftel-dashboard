"""Đội AI thị trường: gom số, lập và phản biện bằng AI giả, chuyển sang luật khi không có AI, quyền, chặn chạy chồng, tin Zalo và gửi thử."""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import timedelta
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
    return {"phong": phong, "ma": ma, "ngay": kho["ngay"][1].isoformat(), "loai": "ban_moi", "cach_lam": ["go_cua"], "vi_sao": "Phòng đang bán ở phường này.",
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
    ho_so, _ = sl.chay_cong_cu(kho, "ho_so_phuong", {"ma": [ds[0]["ma"], "ma la"]})
    assert len(ho_so) == 1 and ho_so[0]["ma"] == ds[0]["ma"]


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
    for i, doan in enumerate(("đã giao cho phòng khác", "đã có một phương án", "không có", "không có trong dữ liệu", "ngoài tuần", "không khớp", "không được phép", "cách làm")):
        assert doan in chu[i], (i, chu[i])
    het = {**kho, "phuong": {**kho["phuong"], m1: {**kho["phuong"][m1], "tt_nang_luc": "het_port", "nang_luc": "Hết port"}}}
    assert "không được đẩy bán" in " ".join(nao.kiem(het, [nao.chuan(_pa(kho, p1, m1))])[0])
    assert nao.kiem(het, [nao.chuan(_pa(kho, p1, m1, loai="khao_sat"))])[0] == []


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
    (p,) = kq["ket_qua"]["phuong_an"]
    assert p["phong"] == p0 and p["tin_cay"] == "Thấp" and "chưa rõ port" in p["thieu"] and p["do_bang"] and p["ngay_chu"].startswith("thứ Ba")
    assert [kq["tac_nhan"][str(i)]["tt"] for i in range(1, 6)] == ["xong", "xong", "xong", "xong", "chua"]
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
        for ham, tham in ((man.cb_nap, ("tv", None, 0)), (man.cb_chay, (1, 0)), (man.cb_gui, (1, 1, 1, 0))):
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
    """Chạy đúng hàm `tinhBan` của trình duyệt bằng Node: bàn nào đang làm phải theo dòng nhật ký đang diễn, không theo trạng thái cuối."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Máy không có Node")
    nk = [["", n, "", "x"] for n in (1, 2, 3, 2, 3, 4)]
    xong = {str(i): {"tt": "xong"} for i in range(1, 5)} | {"5": {"tt": "chua"}}
    vao = [[{"id": 0, "nk": []}, 0], [{"id": 1, "tt": "xong", "nk": nk, "tac_nhan": xong}, 0], [{"id": 1, "tt": "xong", "nk": nk, "tac_nhan": xong}, 3],
           [{"id": 1, "tt": "chay", "nk": nk[:3], "tac_nhan": {}}, 3], [{"id": 1, "tt": "xong", "nk": nk, "tac_nhan": xong}, 6]]
    js = Path(__file__).resolve().parent.parent / "assets" / "doi_ai.js"
    ma = "const m = require(process.argv[1]); const v = JSON.parse(require('fs').readFileSync(0, 'utf8')); console.log(JSON.stringify(v.map(a => m.tinhBan(a[0], a[1]))))"
    kq = subprocess.run([node, "-e", ma, str(js)], input=json.dumps(vao), capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert kq.returncode == 0, kq.stderr
    chua_co, dau, tra_ve, cho_ai, het = json.loads(kq.stdout)
    assert chua_co["dang"] == 0 and chua_co["ban"] == ["cho"] * 4 + ["chua"]
    assert dau["dang"] == 1 and dau["ban"] == ["dang", "cho", "cho", "cho", "chua"]
    assert tra_ve["dang"] == 2 and tra_ve["ban"] == ["xong", "dang", "cho", "cho", "chua"], "bị trả về thì Phản biện chờ lại"
    assert cho_ai["dang"] == 3 and cho_ai["dienTiep"], "đang chạy mà hết dòng thì tác nhân của dòng cuối vẫn đang làm"
    assert het["dang"] == 0 and not het["dienTiep"] and het["ban"] == ["xong"] * 4 + ["chua"]
