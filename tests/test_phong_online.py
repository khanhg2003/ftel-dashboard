"""Phòng Online: nhóm người của IBB2 (5 người lúc chốt 07/11/2026, thêm TungTHH 20/11/2026) gom vào một bảng riêng cho BGĐ (chốt 07/11/2026)."""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date
from types import SimpleNamespace

import pytest

from app import bao_cao_phong as bp
from app import phong_online as po
from app.auth import ADMIN_USERNAME, SessionUser

THANG, NGAY = "2026-09", 11


def _tk(role: str, username: str | None = None, scope=()) -> SessionUser:
    return SessionUser(SimpleNamespace(id=1, username=username or f"kiemthu.{role}", ho_ten="K", role=role, ma_nv=None,
                                       session_version=0, scope=json.dumps(list(scope))))


def test_nhom_gom_dung_6_nguoi_cua_ibb2():
    assert po.phong_goc() == "IBB2"
    assert sorted(po.acc_nhom()) == ["dng.haoctp2", "dng.hieunt310", "dng.mottm", "dng.thutu", "dng.tungthh", "dng.vannhk"]
    assert po.la_nguoi_online("DNG.MoTTM") and not po.la_nguoi_online("dng.longph") and not po.la_nguoi_online(None)


def test_bang_chi_giu_nguoi_trong_nhom_va_khop_ibb2():
    nhom = po.bang_nhan_su(THANG, NGAY)
    nguoi = nhom[nhom.loai_dong == "data"]
    assert set(nguoi.acc_norm) <= set(po.acc_nhom())
    ibb2 = bp.bang_nhan_su(THANG, NGAY, "IBB2")
    ibb2 = ibb2[(ibb2.loai_dong == "data") & ibb2.acc_norm.isin(po.acc_nhom())].set_index("acc_norm")
    for r in nguoi.itertuples():         # số từng người y hệt Báo cáo phòng IBB2
        for cot in ("online", "ck_online", "vvip", "camera", "ban_moi", "ton"):
            assert getattr(r, cot) == ibb2.loc[r.acc_norm, cot], (r.acc_norm, cot)
    tong = nhom[nhom.loai_dong == "total"].iloc[0]
    assert tong.ho_ten == "TỔNG IBB8" and tong.online == nguoi.online.sum() and tong.vvip == nguoi.vvip.sum()
    assert sorted(nguoi.hang.dropna()) == sorted(nguoi.online.rank(method="min", ascending=False).astype(int))   # hạng trong riêng nhóm


def test_ibb2_khong_bi_doi():
    day_du = bp.bang_nhan_su(THANG, NGAY, "IBB2")
    assert len(day_du[day_du.loai_dong == "data"]) > len(po.acc_nhom())          # vẫn còn đủ người ngoài nhóm
    assert bp.bang_nhan_su(THANG, NGAY, "IBB2", acc=None).equals(day_du)


def test_so_theo_ngay_cong_dung_tong():
    for cong_don in (False, True):
        df = po.so_theo_ngay(THANG, NGAY, "online", cong_don=cong_don)
        nguoi, tong = df[df.loai_dong == "data"], df[df.loai_dong == "subtotal"].iloc[0]
        assert set(nguoi.acc_norm) <= set(po.acc_nhom())
        assert tong["Tổng"] == nguoi["Tổng"].sum() and tong[str(NGAY)] == nguoi[str(NGAY)].sum()


def test_quyen_xem_trang():
    bgd = _tk("admin")                                    # BGĐ
    ky_thuat = _tk("admin", username=ADMIN_USERNAME)      # tài khoản kỹ thuật: KHÔNG xem
    online = _tk("online")
    assert bgd.duoc_xem_phong_online and bgd.vao_duoc("/phongonline")
    assert not ky_thuat.duoc_xem_phong_online and not ky_thuat.vao_duoc("/phongonline")
    assert online.duoc_xem_phong_online and online.vao_duoc("/phongonline")
    for vai in ("operator", "phong", "nvkd", "dvkh"):
        assert not _tk(vai, scope=["IBB2"]).vao_duoc("/phongonline"), vai


def test_tai_khoan_online_chi_vao_dung_trang():
    online = _tk("online")
    for trang in ("/taikhoan", "/huongdan", "/baocaongay", "/soanmail", "/danhba", "/giafpt", "/nhapton"):    # báo cáo ngày + 3 công cụ (10/11/2026) + Nhập tồn (18/12/2026)
        assert online.vao_duoc(trang), trang
    for trang in ("/", "/phong", "/hr", "/phantich", "/tracking", "/upload", "/quantri", "/ads", "/dvkh"):
        assert not online.vao_duoc(trang), trang
    assert online.phong_duoc_xem() == [] and online.phong_nhan_su() == []     # không có số chung / nhân sự nào khác
    assert not online.duoc_cau_hinh and not online.duoc_upload and not online.duoc_xem_nhan_su


def test_tao_duoc_tai_khoan_vai_tro_online():
    from app.admin_service import ROLE_TEN, ROLES
    assert ("online", po.TEN) in ROLES and ROLE_TEN["online"] == po.TEN == "IBB8"


@pytest.mark.parametrize("acc,duoc", [("dng.mottm", True), ("dng.longph", False)])
def test_ngan_nhan_su_chi_mo_nguoi_trong_nhom(monkeypatch, acc, duoc):
    from app.ui import ngan_nhan_su as ns
    monkeypatch.setattr(ns, "current_user", _tk("online"))
    monkeypatch.setattr(ns, "_ngan_noi_dung", lambda thang, ngay, code, r: ("mo", code))   # chỉ kiểm cổng quyền, không dựng ngăn thật
    tieu_de, _ = ns.noi_dung(acc, [None], f"{THANG}-{NGAY:02d}")
    assert (tieu_de == "mo") == duoc if isinstance(tieu_de, str) else not duoc


# ------------------------------------------------------------------ Báo cáo ngày riêng + KHTN (10/11/2026)
def test_bao_cao_ngay_cua_nhom_rieng_voi_ibb7():
    from app import bao_cao_ngay as bc
    ds = bc.bang([bc.PHONG_ONLINE], date(2026, 9, 10))
    assert set(ds.acc_norm) <= set(po.acc_nhom()) and len(ds) >= 1 and set(ds.phong_code) == {bc.PHONG_ONLINE}
    ibb2 = bp.bang_nhan_su(THANG, 10, "IBB2")
    ibb2 = ibb2[(ibb2.loai_dong == "data") & ibb2.acc_norm.isin(po.acc_nhom())].set_index("acc_norm")
    for r in ds.itertuples():                  # PTTB luỹ kế y hệt Báo cáo phòng IBB2
        assert r.pttb_thang == ibb2.loc[r.acc_norm, "online"], r.acc_norm
    assert not set(bc.bang(["IBB7"], date(2026, 9, 10)).acc_norm) & set(po.acc_nhom())      # IBB7 không lẫn người của nhóm
    t = bc.tom_tat([bc.PHONG_ONLINE], date(2026, 9, 10))
    assert t["luy_ke"] == int(ds.pttb_thang.sum()) and t["so_nguoi"] == len(ds)


def test_khtn_luu_rieng_va_bao_cao_theo_nguoi():
    from sqlalchemy import delete, select

    from app import bao_cao_ngay as bc
    from app.db import session_scope
    from app.models import BaoCaoNgay
    ngay, acc = date(2026, 9, 10), po.acc_nhom()[0]
    bc.dam_bao_bang()
    with session_scope() as sess:
        sess.execute(delete(BaoCaoNgay).where(BaoCaoNgay.acc_norm.in_(po.acc_nhom())))
    try:
        # KHTN của nhóm giờ tự đếm từ Lead Online (`dong_bo_khtn`), không còn ghi được qua `bc.luu` (xem
        # test_khtn_tu_lead_khoa_sale_khong_go_tay_duoc) - ghi thẳng vào bảng để mô phỏng đúng cách số được
        # lưu (cron ghi đè mỗi ngày, số cuối cùng trong ngày trở thành lịch sử của ngày đó).
        with session_scope() as sess:
            sess.add(BaoCaoNgay(ngay=date(2026, 9, 9), acc_norm=acc, phong_code=bc.PHONG_ONLINE, khtn=6))
            sess.add(BaoCaoNgay(ngay=ngay, acc_norm=acc, phong_code=bc.PHONG_ONLINE, khtn=9))
        bc.luu(po.acc_nhom()[1], {"ghi_chu": "chỉ ghi chú"}, [bc.PHONG_ONLINE], "kiemthu", ngay)      # đã có báo cáo trong ngày (dù chỉ ghi chú) thì KHTN là số 0 đã nhập, như bảng Báo cáo ngày
        k = po.khtn_theo_ngay(THANG, 10).set_index("acc_norm")
        assert k.loc[acc, "hom_nay"] == 9 and k.loc[acc, "hom_qua"] == 6 and k.loc[acc, "tb"] == 7.5 and k.loc[acc, "so_ngay_nhap"] == 2
        assert k.loc[acc, "cao_nhat"] == 9 and k.loc[acc, "d09"] == 6
        assert k.loc[po.acc_nhom()[1], "so_ngay_nhap"] == 1 and k.loc[po.acc_nhom()[1], "hom_nay"] == 0
        chua = k[~k.index.isin(po.acc_nhom()[:2])]
        assert len(chua) and chua.so_ngay_nhap.eq(0).all() and chua.hom_nay.isna().all()      # người chưa có báo cáo nào: vẫn có dòng, ô trống (không ghi 0)
        with session_scope() as sess:                                           # số lưu với mã ảo, không dính IBB7
            ma = {r[0] for r in sess.execute(select(BaoCaoNgay.phong_code).where(BaoCaoNgay.acc_norm == acc))}
        assert ma == {bc.PHONG_ONLINE}
    finally:
        with session_scope() as sess:
            sess.execute(delete(BaoCaoNgay).where(BaoCaoNgay.acc_norm.in_(po.acc_nhom())))


def test_muc_tieu_thang_nhom_la_tong_muc_tieu_tung_nguoi():
    from app import bao_cao_ngay as bc
    acc = po.acc_nhom()
    bc.dat_muc_tieu(THANG, "NHAN_VIEN", acc[0], "internet", 20, "kiemthu")
    bc.dat_muc_tieu(THANG, "NHAN_VIEN", acc[1], "internet", 15, "kiemthu")
    try:
        assert bc.muc_tieu_thang(THANG, [bc.PHONG_ONLINE]) >= 35
    finally:
        from sqlalchemy import delete

        from app.db import session_scope
        from app.models import Target
        with session_scope() as sess:
            sess.execute(delete(Target).where(Target.thang == THANG, Target.doi_tuong == "NHAN_VIEN", Target.ma_doi_tuong.in_(acc[:2])))


def test_quyen_bao_cao_ngay_va_cong_cu_cua_nhom():
    online, bgd, ky_thuat, nvkd = _tk("online"), _tk("admin"), _tk("admin", username=ADMIN_USERNAME), _tk("nvkd", scope=["IBB7"])
    assert online.phong_bao_cao_ngay() == ["ONLINE"] and online.duoc_bao_cao_ngay and online.duoc_soan_mail
    assert "ONLINE" not in ky_thuat.phong_bao_cao_ngay() and "ONLINE" not in nvkd.phong_bao_cao_ngay() and "ONLINE" not in bgd.phong_bao_cao_ngay()
    assert nvkd.phong_bao_cao_ngay() == ["IBB7"]                                   # IBB7 giữ nguyên
    from app.ui.app import trang_mo_dau
    assert trang_mo_dau(online) == "/baocaongay"


# ------------------------------------------------------------------ Theo dõi Online của nhóm: nối Nhập tồn từ 18/12/2026 (trước đó KHÔNG nối, 10/11/2026)
def test_theo_doi_online_cua_nhom_them_ca_tay_van_chay():
    from sqlalchemy import delete, func, select

    from app import bao_cao_ngay as bc
    from app import online_ca as oc
    from app import online_ton as ot
    from app.db import session_scope
    from app.models import OnlineCa, TonTheoDoi
    ngay, acc = date(2026, 9, 10), po.acc_nhom()[0]
    ph = [bc.PHONG_ONLINE]
    assert {x["a"] for x in oc.nhan_vien(tuple(ph), ngay.isoformat())} <= set(po.acc_nhom())         # chỉ người của nhóm
    assert ot.noi_ton(ph) and ot.tu_dong(ph) and ot.noi_ton(["IBB7"]) and not ot.tu_dong(["IBB7"]) and not ot._ton(ph).empty
    oc.dam_bao_bang()
    with session_scope() as sess:
        sess.execute(delete(OnlineCa).where(OnlineCa.phong_code == bc.PHONG_ONLINE))
        truoc = sess.execute(select(func.count()).select_from(TonTheoDoi)).scalar()
    try:
        ket = oc.them_nhieu("DAAAP6381 DAAAP6382", acc, oc.khung()[0]["ma"], ph, "kiemthu", ngay, ghi_chu="khách hẹn sáng")
        assert ket["them"] == ["DAAAP6381", "DAAAP6382"] and not ket["hoi"]                          # không hỏi xác nhận ngày với Nhập tồn
        ca = oc.ds_ca(ph, ngay)
        assert len(ca) == 2 and all(c["acc"] == acc and c["gc"] == "khách hẹn sáng" for c in ca)
        oc.doi_trang_thai(ca[0]["id"], "da_online", ph, "kiemthu")
        oc.doi_khung(ca[1]["id"], "chua", ph, "kiemthu")
        gd = oc.du_lieu(ph, ngay)
        assert gd["tu_ca"] is True and gd["tu_ton"] is True and gd["hen"] == {} and gd["lech"] == {} and set(gd["ton"]) <= set(po.acc_nhom())
        with session_scope() as sess:
            assert sess.execute(select(func.count()).select_from(TonTheoDoi)).scalar() == truoc    # mã lạ (không có trong tồn) thì không ghi gì sang Nhập tồn
        d = bc.bang(ph, ngay).set_index("acc_norm").loc[acc]                                       # ngày đã qua: người có ca thì tự đếm
        assert d.tu_ca and d.thuc_hien == 1 and d.onl_sang == 1 and d.chua_xep == 1
        assert bc.khoa_onl(acc, ph, ngay) and not bc.che_do_onl(ngay, ["IBB7"])                    # IBB7 vẫn tạm dừng, không bị ảnh hưởng
    finally:
        with session_scope() as sess:
            sess.execute(delete(OnlineCa).where(OnlineCa.phong_code == bc.PHONG_ONLINE))


# ------------------------------------------------------------------ KHTN tự đếm từ Lead Online (chốt 19/11/2026)
def test_khtn_tu_lead_khoa_sale_khong_go_tay_duoc():
    from app import bao_cao_ngay as bc
    assert bc.khtn_tu_lead_bat([bc.PHONG_ONLINE]) and not bc.khtn_tu_lead_bat(["IBB7"])
    with pytest.raises(bc.LoiBaoCao):
        bc.luu(po.acc_nhom()[0], {"khtn": 5}, [bc.PHONG_ONLINE], "kiemthu", date(2026, 9, 10))
    bc.luu("kiemthu.tp", {"khtn": 5}, ["IBB7"], "kiemthu", date(2026, 9, 10))     # IBB7 không bị khoá


def test_bang_danh_dau_khtn_tu_dong_dung_phong():
    from app import bao_cao_ngay as bc
    nhom = bc.bang([bc.PHONG_ONLINE], date(2026, 9, 10))
    ibb7 = bc.bang(["IBB7"], date(2026, 9, 10))
    assert not nhom.empty and nhom.khtn_tu_dong.all()
    assert not ibb7.empty and not ibb7.khtn_tu_dong.any()


def test_dong_bo_khtn_ghi_dung_so_lead_dang_mo():
    from sqlalchemy import delete

    from app import bao_cao_ngay as bc
    from app import leads
    from app.bo_nho import xoa as xoa_nho
    from app.db import session_scope
    from app.models import BaoCaoNgay, CrmPage, Lead
    xoa_nho()
    hom, acc = bc.hom_nay(), po.acc_nhom()
    with session_scope() as sess:
        sess.execute(delete(Lead))
        sess.execute(delete(CrmPage))
        sess.execute(delete(BaoCaoNgay).where(BaoCaoNgay.ngay == hom, BaoCaoNgay.acc_norm.in_(acc)))
    try:
        leads.them_page("Hải Phòng", None, "kiemthu")
        pid = int(leads.ds_page().iloc[0].id)
        for _ in range(2):
            leads.tao_lead({"page_id": pid, "sale_1": acc[0]}, "kiemthu")
        lid = leads.tao_lead({"page_id": pid, "sale_1": acc[0]}, "kiemthu")
        leads.cap_nhat_lead(lid, {"tinh_trang_xu_ly": "Đã chốt"}, "kiemthu")       # đã đóng: không tính vào KHTN
        leads.tao_lead({"page_id": pid, "sale_1": acc[1]}, "kiemthu")
        n = bc.dong_bo_khtn()
        assert n == len(acc)
        with session_scope() as sess:
            rows = {r.acc_norm: r.khtn for r in sess.query(BaoCaoNgay)
                   .filter(BaoCaoNgay.ngay == hom, BaoCaoNgay.acc_norm.in_(acc)).all()}
        assert rows[acc[0]] == 2 and rows[acc[1]] == 1 and rows[acc[2]] == 0
    finally:
        with session_scope() as sess:
            sess.execute(delete(Lead))
            sess.execute(delete(CrmPage))
            sess.execute(delete(BaoCaoNgay).where(BaoCaoNgay.ngay == hom, BaoCaoNgay.acc_norm.in_(acc)))


def test_dong_bo_khtn_tat_cong_tac_thi_khong_ghi_gi(monkeypatch):
    from app import bao_cao_ngay as bc
    monkeypatch.setattr(po, "khtn_tu_lead", lambda: False)
    assert bc.dong_bo_khtn() == 0


# ------------------------------------------------------------------ thẻ "Bán / online theo tỉnh" (20/11/2026)
def test_theo_tinh_chi_giu_nguoi_trong_nhom_va_khop_ham_phan_tich():
    from app import phan_tich as pt
    tu, den = f"{THANG}-01", f"{THANG}-{NGAY:02d}"
    for theo in ("online", "ban"):
        nhom = po.hd_theo_tinh(tu, den, theo)
        goc = pt.hd_theo_tinh(tu, den, [po.phong_goc()], theo)
        acc = goc.acc_norm.fillna(goc.acc_nhan_vien.str.lower())
        mong = goc[acc.isin(set(po.acc_nhom()))]
        assert len(nhom) == len(mong) and len(nhom) <= len(goc)
        assert set(nhom.phong_code) <= {po.phong_goc()} and set(nhom.acc_norm.dropna()) <= set(po.acc_nhom())
    onl = po.hd_theo_tinh(tu, den, "online")
    tong = pt.bang_tinh(onl, po.hd_theo_tinh("2026-08-01", "2026-08-11", "online"))
    assert int(tong.online.sum()) == len(onl) if len(onl) else tong.empty


# ------------------------------------------------------------------ cột Mục tiêu gõ tay (05/12/2026)
def test_muc_tieu_go_tay_o_bang_phong_online_dung_chung_bao_cao_ngay(monkeypatch):
    from dash.exceptions import PreventUpdate

    from app import bao_cao_ngay as bc
    from app.ui.pages import phongonline as trang
    a, b = po.acc_nhom()[:2]
    for acc in (a, b):
        bc.xoa_muc_tieu(THANG, "NHAN_VIEN", acc, "internet", "kiemthu")
    try:
        assert po.dat_muc_tieu_nguoi(THANG, a, "30", "kiemthu") == 30 and po.dat_muc_tieu_nguoi(THANG, b, 0, "kiemthu") == 0
        assert bc.muc_tieu_nhan_vien(THANG)[a] == 30 and bc.muc_tieu_nhan_vien(THANG)[b] == 0, "gõ 0 vẫn là một mục tiêu đã đặt"
        for sai in ("abc", "2,5", -1):
            with pytest.raises(bc.LoiBaoCao):
                po.dat_muc_tieu_nguoi(THANG, a, sai, "kiemthu")
        with pytest.raises(bc.LoiBaoCao):
            po.dat_muc_tieu_nguoi(THANG, "dng.longph", 10, "kiemthu")          # ngoài nhóm
        assert bc.muc_tieu_nhan_vien(THANG)[a] == 30

        # cột nằm ngay bên phải Online, dòng TỔNG cộng đủ
        rows = [{"acc_norm": a}, {"acc_norm": b}, {"acc_norm": "dng.khongco"}]
        tong, cols = {}, [{"field": "hang"}, {"headerName": "LUỸ KẾ", "children": [{"field": "online"}, {"field": "ck_online"}]}]
        cols = trang._them_muc_tieu(cols, rows, tong, THANG)
        assert [c["field"] for c in cols[1]["children"]] == ["online", "mt_nv", "htkh", "ck_online"]
        assert rows[0]["mt_nv"] == 30 and rows[2]["mt_nv"] is None and tong["mt_nv"] == 30

        # lưu từ ô vừa gõ: vá mọi dòng (mức chung của màu HTKH đổi theo) + dòng TỔNG; số sai thì ô quay về số đã lưu
        lay = lambda va, acc: next(r for r in va["update"] if r["acc_norm"] == acc)
        monkeypatch.setattr(trang, "_duoc_xem", lambda: True)
        monkeypatch.setattr(trang, "current_user", _tk("online"))
        o = lambda acc, v: [{"colId": "mt_nv", "value": v, "data": {"acc_norm": acc, "ho_ten": "K", "mt_nv": v}}]
        va, tong_moi, _ = trang.luu_muc_tieu(o(b, "12"), f"{THANG}-{NGAY:02d}", rows, [{"ho_ten": "TỔNG"}])
        assert lay(va, b)["mt_nv"] == 12 and lay(va, a)["mt_nv"] == 30 and len(va["update"]) == 3 and tong_moi == [{"ho_ten": "TỔNG", "mt_nv": 42, "thieu_mt": True}]
        va, _, tin = trang.luu_muc_tieu(o(a, "xx"), f"{THANG}-{NGAY:02d}", rows, [{}])
        assert lay(va, a)["mt_nv"] == 30 and "phải là số" in repr(tin)
        va, tong_moi, _ = trang.luu_muc_tieu(o(a, ""), f"{THANG}-{NGAY:02d}", rows, [{}])
        assert lay(va, a)["mt_nv"] is None and a not in bc.muc_tieu_nhan_vien(THANG) and tong_moi[0]["mt_nv"] == 12
        monkeypatch.setattr(trang, "_duoc_xem", lambda: False)
        with pytest.raises(PreventUpdate):
            trang.luu_muc_tieu(o(a, "5"), f"{THANG}-{NGAY:02d}", rows, [{}])
    finally:
        for acc in (a, b):
            bc.xoa_muc_tieu(THANG, "NHAN_VIEN", acc, "internet", "kiemthu")


def test_the_theo_tinh_dung_duoc_va_callback_tra_du_cot(monkeypatch):
    from app.ui.pages import phongonline_tinh as pt_ui
    monkeypatch.setattr(pt_ui, "_duoc_xem", lambda: True)
    luu = {}
    app = SimpleNamespace(callback=lambda *a, **k: (lambda f: luu.setdefault(f.__name__, f) or f))
    pt_ui.register(app)
    kq = luu["_tinh"](f"{THANG}-01", f"{THANG}-{NGAY:02d}", "online", "tat_ca", {"suppressCellFocus": True})
    mo_ta, chips, fig, cot_bang, dong, opts, cot_nv, dong_nv = kq
    assert po.TEN in mo_ta and cot_bang[0]["field"] == "tinh" and "cellClass" not in cot_bang[0]
    assert [c["field"] for c in cot_bang] == ["tinh", "ban", "da_onl", "cho", "huy", "ty_le", "online"]      # ba con số cùng một bảng
    assert opts["suppressCellFocus"] and len(opts["pinnedBottomRowData"]) in (0, 1)
    assert all("acc_norm" in r and "ho_ten" in r for r in dong_nv) and len(dong_nv) <= len(po.acc_nhom())
    mo_ta2, dong_nv2, ghim = luu["_nhan_su"](f"{THANG}-01", f"{THANG}-{NGAY:02d}")                              # bảng tổng quan từng bạn: luôn đủ người của nhóm + dòng tổng
    assert po.TEN in mo_ta2 and {r["acc_norm"] for r in dong_nv2} == set(po.acc_nhom()) and (not ghim or ghim[0]["ho_ten"] == "Cả nhóm")
    ban = luu["_tinh"](f"{THANG}-01", f"{THANG}-{NGAY:02d}", "ban", "ngoai", {})
    assert ban[3][1]["headerName"] == "Bán mới" and ban[3] == cot_bang        # bảng không đổi theo nút Số online / Số bán mới
    monkeypatch.setattr(pt_ui, "_duoc_xem", lambda: False)
    from dash.exceptions import PreventUpdate
    with pytest.raises(PreventUpdate):
        luu["_tinh"](f"{THANG}-01", f"{THANG}-{NGAY:02d}", "online", "tat_ca", {})


def test_bang_tinh_tong_hop_chia_ban_thanh_online_huy_cho():
    """Bán mới = đã online + chờ + hủy (hủy trước khi online); online trong kỳ là số khác, tính theo ngày online (18/12/2026)."""
    import pandas as pd

    from app import phan_tich as pt

    def hd(tinh, ma, onl, huy):
        return {"ma_tinh": ma, "tinh": tinh, "ngay_online": onl, "ngay_huy": huy}
    ban = pd.DataFrame([hd("Đà Nẵng", "DNG", "2026-12-05", None), hd("Đà Nẵng", "DNG", None, None), hd("Đà Nẵng", "DNG", None, "2026-12-07"),
                        hd("Đồng Nai", "DNI", None, None), hd("Đồng Nai", "DNI", "2026-12-20", None),            # online SAU ngày xem -> còn chờ
                        hd("Đồng Nai", "DNI", "2026-12-06", "2026-12-17")])                                      # hủy SAU khi đã online -> vẫn là đã online
    onl = pd.DataFrame([{"ma_tinh": "DNG", "tinh": "Đà Nẵng"}] * 4 + [{"ma_tinh": "BDG", "tinh": "Bình Dương"}] * 2)
    b, tong = pt.bang_tinh_tong_hop(ban, onl, "2026-12-18")
    r = b.set_index("tinh")
    assert list(r.loc["Đà Nẵng", ["ban", "da_onl", "cho", "huy", "online"]]) == [3, 1, 1, 1, 4]
    assert list(r.loc["Đồng Nai", ["ban", "da_onl", "cho", "huy", "online"]]) == [3, 1, 2, 0, 0]
    assert list(r.loc["Bình Dương", ["ban", "online"]]) == [0, 2] and r.loc["Bình Dương", "ty_le"] is None      # chỉ có online, chưa bán mới -> không chia cho 0
    assert (r.ban == r.da_onl + r.cho + r.huy).all()
    assert tong["tinh"] == "Tất cả tỉnh" and tong["ban"] == 6 and tong["da_onl"] == 2 and tong["huy"] == 1 and tong["online"] == 6
    assert tong["ty_le"] == 33.3 and set(r.ty_le_chung) == {33.3}
    assert pt.bang_tinh_tong_hop(ban.iloc[0:0], onl.iloc[0:0], "2026-12-18")[1] == {}


def test_nhap_ton_cua_nhom_chi_vao_tai_khoan_online(monkeypatch):
    """Nhập tồn riêng của nhóm IBB8 (18/12/2026): mã ảo ONLINE, chỉ tài khoản vai trò online; IBB7 và BGĐ không bị đụng."""
    online, bgd, ky_thuat, nvkd = _tk("online"), _tk("admin"), _tk("admin", username=ADMIN_USERNAME), _tk("nvkd", scope=["IBB7"])
    assert online.phong_nhap_ton() == ["ONLINE"] and online.duoc_nhap_ton and online.vao_duoc("/nhapton")
    assert "ONLINE" not in bgd.phong_nhap_ton() and "ONLINE" not in ky_thuat.phong_nhap_ton() and "ONLINE" not in nvkd.phong_nhap_ton()
    assert nvkd.phong_nhap_ton() == ["IBB7"]
    monkeypatch.setattr(po, "nhap_ton_bat", lambda: False)                                  # tắt công tắc thì mất mục
    assert online.phong_nhap_ton() == []


def test_nhap_ton_cua_nhom_chi_thay_hop_dong_cua_nhom():
    from app import nhap_ton as nt
    from app import phan_tich as pt
    ton = nt.ton_cua(["ONLINE"], ten_kh=True)
    goc = pt.hop_dong_ton([po.phong_goc()])
    assert len(ton) <= len(goc) and set(ton.phong_code) <= {po.phong_goc()}
    assert set(ton.acc_norm.fillna(ton.acc_nhan_vien.str.lower())) <= set(po.acc_nhom())
    assert nt.ton_cua(["IBB7"]).equals(pt.hop_dong_ton(["IBB7"]))                           # phòng khác không đổi
    with_nhom = nt.ton_cua(["IBB7", "ONLINE"])
    assert len(with_nhom) == len(nt.ton_cua(["IBB7"])) + len(ton)


def test_chi_luu_ten_khach_cua_dung_nhom_online_khong_phai_ca_ibb2(monkeypatch):
    import pandas as pd

    from app.ingest import commit as cm
    monkeypatch.setattr(cm, "LUU_TEN_KHACH_HANG", False)
    monkeypatch.setattr(cm, "assign_phong", lambda acc, *a: ("IBB2", False))
    df = pd.DataFrame([{"hop_dong": "HD1", "acc_nhan_vien": "DNG.MotTM", "ten_khach_hang": "Nguyen Van A"},
                       {"hop_dong": "HD2", "acc_nhan_vien": "DNG.LongPH", "ten_khach_hang": "Tran Thi B"}])    # cùng IBB2 nhưng không thuộc nhóm
    assert cm.acc_luu_ten_kh() == set(po.acc_nhom())                                         # chủ app đồng ý lưu tên khách 18/12/2026 (rules.yml luu_ten_khach: true)
    monkeypatch.setattr(po, "luu_ten_khach", lambda: True)
    assert cm.acc_luu_ten_kh() == set(po.acc_nhom())
    rows = cm._fact_rows(SimpleNamespace(df=df, dataset="internet"), {}, 1)
    assert [r["ten_khach_hang"] for r in rows] == ["Nguyen Van A", None]
    monkeypatch.setattr(po, "luu_ten_khach", lambda: False)
    rows = cm._fact_rows(SimpleNamespace(df=df, dataset="internet"), {}, 1)
    assert [r["ten_khach_hang"] for r in rows] == [None, None]


def test_cot_htkh_la_online_chia_muc_tieu_va_de_trong_khi_chua_co_muc_tieu():
    """Công thức chạy ở trình duyệt nên chạy đúng chuỗi JS đó bằng Node; ô vừa gõ trả về chuỗi."""
    from app.ui.pages import phongonline as trang

    if not shutil.which("node"):
        pytest.skip("máy không có Node")
    ham = trang._cot_htkh(THANG)["valueGetter"]["function"]
    dong = [{"online": 26, "mt_nv": 55}, {"online": 77, "mt_nv": "190"}, {"online": 5, "mt_nv": None}, {"online": 5, "mt_nv": ""}, {"online": None, "mt_nv": 10}, {"online": 44, "mt_nv": 55, "thieu_mt": True}, {"online": 44, "mt_nv": 55, "thieu_mt": False}]
    js = f"console.log(JSON.stringify({json.dumps(dong)}.map(d => {{ const params = {{data: d}}; const v = {ham}; return v === null ? null : Math.round(v); }})))"
    assert json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout) == [47, 41, None, None, 0, None, 80]


def test_mau_htkh_o_nao_cung_co_mau_va_so_voi_muc_chung_ca_nhom():
    """Số thật 14/12: mức chung 77/190 = 41%. Từ mức chung trở lên xanh, thấp hơn dưới 10 điểm vàng, từ 10 điểm đỏ; so theo số đang hiện (đã làm tròn)."""
    from app import cot_phong as cp
    from app.ui.pages import phongonline as trang

    rows, tong = [{}], {"online": 77, "mt_nv": 190, "thieu_mt": False}
    trang._gan_htkh_chung(rows, tong)
    assert round(rows[0]["htkh_chung"], 1) == 40.5
    trang._gan_htkh_chung(rows, {**tong, "thieu_mt": True})
    assert rows[0]["htkh_chung"] is None, "còn người chưa có mục tiêu thì không tô"
    cot = trang._cot_htkh(THANG)
    assert cot["equals"] == {"function": "false"}, "bỏ đi thì sửa mục tiêu xong màu các dòng khác không đổi theo"
    assert [x["style"]["backgroundColor"] for x in cot["cellStyle"]["styleConditions"]] == ["#" + cp.DO[0], "#" + cp.VANG[0], "#" + cp.XANH[0]]
    if not shutil.which("node"):
        pytest.skip("máy không có Node")
    dk = [x["condition"] for x in cot["cellStyle"]["styleConditions"]]
    js = ("console.log(JSON.stringify([47.3, 40.6, 40.4, 37.1, 31.6, 31.4, 20].map(v => { const params = {value: v, node: {}, data: {htkh_chung: 7700 / 190}}; "
          f"return [{', '.join(dk)}].findIndex(Boolean); }})))")
    # 40,4% hiện là 40% nên dưới mức chung 41%; 31,4% hiện là 31%, thấp hơn đúng 10 điểm
    assert json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout) == [2, 2, 1, 1, 1, 0, 0]


# ------------------------------------------------------------------ Nhập tồn -> Theo dõi Online tự hiện ca, ca huỷ tự ẩn, cảnh báo chưa có ngày (CEO 18/12/2026)
@pytest.fixture
def nhom_ton():
    """Hợp đồng tồn của nhóm để thử; dọn sạch ca và phần sale ghi sau khi thử."""
    from sqlalchemy import delete

    from app import bao_cao_ngay as bc
    from app import nhap_ton as nt
    from app import online_ca as oc
    from app.db import session_scope
    from app.models import OnlineCa, TonTheoDoi
    ton = nt.ton_cua(["ONLINE"])
    if len(ton) < 2:
        pytest.skip("database kiểm thử không đủ HĐ tồn của nhóm")
    oc.dam_bao_bang()
    nt.dam_bao_bang()
    ma = list(ton.hop_dong)

    def don():
        with session_scope() as s:
            s.execute(delete(OnlineCa).where(OnlineCa.phong_code == bc.PHONG_ONLINE))
            s.execute(delete(TonTheoDoi).where(TonTheoDoi.hop_dong.in_(ma)))
    don()
    yield ton, bc.hom_nay()
    don()


def test_dien_ngay_trien_khai_la_ca_tu_hien_dung_nguoi_va_ghi_chu(nhom_ton):
    from app import nhap_ton as nt
    from app import online_ca as oc
    from app import online_ton as ot
    ton, hom = nhom_ton
    r = ton.iloc[0]
    ph = ["ONLINE"]
    assert ot.tu_tao_ca(ph, hom) == 0 and oc.ds_ca(ph, hom) == []                       # chưa điền ngày thì chưa có ca
    nt.luu(r.hop_dong, {"loai_moc": "hen", "ngay_moc": hom.isoformat(), "ghi_chu": "khách hẹn chiều"}, ph, "kiemthu")
    assert ot.tu_tao_ca(ph, hom) == 1
    ca = oc.ds_ca(ph, hom)
    assert [c["ma"] for c in ca] == [r.hop_dong] and ca[0]["khung"] == "chua" and ca[0]["tt"] == "du_kien"
    assert ca[0]["acc"] == nt._acc(ton.iloc[:1])[1].iloc[0] and ca[0]["gc"] == "khách hẹn chiều"
    assert ot.tu_tao_ca(ph, hom) == 0 and len(oc.ds_ca(ph, hom)) == 1                    # gọi lại không tạo thêm
    assert r.hop_dong not in {m for ds in ot.can_nhap(ph, hom).values() for m in [x["ma"] for x in ds]}
    d = oc.du_lieu(ph, hom)
    assert d["tu_ton"] is True and d["hen"] == {} and len(d["ca"]) == 1 and d["moc"].count("|") == 5


def test_ca_da_huy_o_nhap_ton_tu_an_va_khong_tinh_vao_so_cho(nhom_ton):
    from app import bao_cao_ngay as bc
    from app import nhap_ton as nt
    from app import online_ca as oc
    from app import online_ton as ot
    ton, hom = nhom_ton
    ph = ["ONLINE"]
    a, b = ton.iloc[0].hop_dong, ton.iloc[1].hop_dong
    for ma in (a, b):
        nt.luu(ma, {"loai_moc": "hen", "ngay_moc": hom.isoformat()}, ph, "kiemthu")
    assert ot.tu_tao_ca(ph, hom) == 2
    nt.luu(a, {"phuong_an": nt.PA_HUY}, ph, "kiemthu")
    assert ot.go_ca_da_huy(ph) == 1
    assert [c["ma"] for c in oc.ds_ca(ph, hom)] == [b]
    assert sum(v["tong"] for v in oc.dem_theo_nguoi(ph, hom).values()) == 1              # số ca chờ / đã online không còn tính HĐ đã huỷ
    assert ot.tu_tao_ca(ph, hom) == 0                                                     # không tự hiện lại
    assert a not in {x["ma"] for ds in ot.can_nhap(ph, hom).values() for x in ds}        # huỷ rồi thì không cảnh báo
    oc.doi_trang_thai(oc.ds_ca(ph, hom)[0]["id"], "da_online", ph, "kiemthu")
    nt.luu(b, {"phuong_an": nt.PA_HUY}, ph, "kiemthu")
    assert ot.go_ca_da_huy(ph) == 0 and len(oc.ds_ca(ph, hom)) == 1                      # ca đã online thì giữ
    assert bc.PHONG_ONLINE in ph


def test_huy_ca_o_theo_doi_online_dat_phuong_an_huy_o_nhap_ton(nhom_ton):
    from app import nhap_ton as nt
    from app import online_ca as oc
    from app import online_ton as ot
    ton, hom = nhom_ton
    ph, ma = ["ONLINE"], ton.iloc[0].hop_dong
    nt.luu(ma, {"loai_moc": "hen", "ngay_moc": hom.isoformat()}, ph, "kiemthu")
    ot.tu_tao_ca(ph, hom)
    oc.xoa(oc.ds_ca(ph, hom)[0]["id"], ph, "kiemthu")
    assert nt.danh_sach(ph).set_index("hop_dong").loc[ma].phuong_an == nt.PA_HUY
    assert ot.tu_tao_ca(ph, hom) == 0 and oc.ds_ca(ph, hom) == []                        # Nhập tồn vẫn hẹn hôm nay mà ca không bị tạo lại


def test_canh_bao_hop_dong_chua_co_ngay_trien_khai_hoac_qua_hen(nhom_ton):
    from datetime import timedelta

    from app import nhap_ton as nt
    from app import online_ton as ot
    ton, hom = nhom_ton
    ph = ["ONLINE"]
    if len(ton) < 4:
        pytest.skip("cần ít nhất 4 HĐ tồn của nhóm")
    chua, qua, dung, huy = (ton.iloc[i].hop_dong for i in range(4))
    nt.luu(qua, {"loai_moc": "hen", "ngay_moc": (hom - timedelta(days=2)).isoformat()}, ph, "kiemthu")
    nt.luu(dung, {"loai_moc": "hen", "ngay_moc": hom.isoformat()}, ph, "kiemthu")
    nt.luu(huy, {"phuong_an": nt.PA_HUY}, ph, "kiemthu")
    can = {x["ma"]: x["vi"] for ds in ot.can_nhap(ph, hom).values() for x in ds}
    assert can[chua] == "chua" and can[qua] == "qua" and dung not in can and huy not in can
    assert len(can) == len(ton) - 2                                                      # mọi HĐ còn lại (chưa ghi gì) đều bị nhắc
    assert ot.can_nhap(ph, hom - timedelta(days=1)) == {} and ot.can_nhap(["IBB7"], hom) == {}   # ngày đã qua / phòng khác: không nhắc


def test_nhom_khac_ibb7_van_giu_cach_cu_khong_tu_hien_ca():
    from app import online_ton as ot
    assert ot.tu_tao_ca(["IBB7"], ot.bc.hom_nay()) == 0 and ot.go_ca_da_huy(["IBB7"]) == 0
    ot.huy_theo_ca("KHONGCO999", ["IBB7"], "kiemthu")                                    # không ném lỗi, không ghi gì


def test_hd_da_co_o_nhap_ton_khong_them_tay_duoc_chi_ca_phat_sinh(nhom_ton):
    from app import online_ca as oc
    from app import online_ton as ot
    ton, hom = nhom_ton
    ph, ma = ["ONLINE"], ton.iloc[0].hop_dong
    acc = ot.nt._acc(ton.iloc[:1])[1].iloc[0]
    with pytest.raises(oc.LoiOnline, match="đã có ở Nhập tồn"):
        oc.them_nhieu(ma, acc, "08-10", ph, "kiemthu", hom)                              # trùng mã với Nhập tồn: không thêm tay được
    assert oc.ds_ca(ph, hom) == []
    kq = oc.them_nhieu(f"{ma} PHATSINH1", acc, "08-10", ph, "kiemthu", hom)              # ca phát sinh chưa có ở Nhập tồn vẫn thêm được, mã trùng bị bỏ qua
    assert kq["them"] == ["PHATSINH1"] and kq["bo_qua"][0][0] == ma
    assert oc.ton_tat_ca(ph, hom) == {}                                                   # không còn danh sách "Từ HĐ tồn" để bấm thêm


def test_doi_ngay_o_theo_doi_online_keo_theo_nhap_ton_va_khong_tao_lai_ca_cu(nhom_ton):
    from datetime import timedelta

    from app import nhap_ton as nt
    from app import online_ca as oc
    from app import online_ton as ot
    ton, hom = nhom_ton
    ph, ma = ["ONLINE"], ton.iloc[0].hop_dong
    mai = hom + timedelta(days=1)
    nt.luu(ma, {"loai_moc": "hen", "ngay_moc": hom.isoformat()}, ph, "kiemthu")
    ot.tu_tao_ca(ph, hom)
    oc.doi_ngay(oc.ds_ca(ph, hom)[0]["id"], ph, "kiemthu", mai.isoformat())
    assert ot._moc([ma])[ma]["ngay"] == mai                                               # Nhập tồn đổi ngày hẹn theo
    assert ot.tu_tao_ca(ph, hom) == 0 and oc.ds_ca(ph, hom) == []                         # hôm nay không tự hiện lại
    assert [c["ma"] for c in oc.ds_ca(ph, mai)] == [ma]
    assert ma not in {x["ma"] for ds in ot.can_nhap(ph, hom).values() for x in ds}


def test_doi_ngay_o_nhap_ton_keo_ca_theo(nhom_ton):
    from datetime import timedelta

    from app import nhap_ton as nt
    from app import online_ca as oc
    from app import online_ton as ot
    ton, hom = nhom_ton
    ph, ma = ["ONLINE"], ton.iloc[0].hop_dong
    mai = hom + timedelta(days=1)
    nt.luu(ma, {"loai_moc": "hen", "ngay_moc": hom.isoformat()}, ph, "kiemthu")
    ot.tu_tao_ca(ph, hom)
    import time
    time.sleep(1.1)
    nt.luu(ma, {"loai_moc": "hen", "ngay_moc": mai.isoformat()}, ph, "kiemthu")           # sale sửa ngày ở Nhập tồn
    assert oc.keo_ca_theo_ton(ma, ph, "kiemthu") is True
    assert oc.ds_ca(ph, hom) == [] and [c["ma"] for c in oc.ds_ca(ph, mai)] == [ma]


def test_phuong_an_da_trien_khai_o_nhap_ton_thanh_da_online_o_theo_doi(nhom_ton):
    from app import nhap_ton as nt
    from app import online_ca as oc
    from app import online_ton as ot
    ton, hom = nhom_ton
    ph, ma = ["ONLINE"], ton.iloc[0].hop_dong
    nt.luu(ma, {"loai_moc": "hen", "ngay_moc": hom.isoformat()}, ph, "kiemthu")
    ot.tu_tao_ca(ph, hom)
    nt.luu(ma, {"phuong_an": nt.PA_DA_TRIEN_KHAI}, ph, "kiemthu")
    assert ot.ca_theo_phuong_an(ma, ph, "kiemthu") == 1
    assert oc.ds_ca(ph, hom)[0]["tt"] == "da_online"
    assert ot.ca_theo_phuong_an(ma, ph, "kiemthu") == 0                                    # gọi lại không làm gì


def test_ca_phat_sinh_vao_ton_sau_thi_nhap_ton_nhan_ngay_va_khong_bi_nhac(nhom_ton):
    """HĐ có ca trước, hôm sau mới vào file tồn: Nhập tồn lấy ngày của ca, không báo "chưa điền ngày"."""
    from app import online_ca as oc
    from app import online_ton as ot
    from app.db import session_scope
    from app.models import OnlineCa
    ton, hom = nhom_ton
    ph, ma = ["ONLINE"], ton.iloc[0].hop_dong
    acc = ot.nt._acc(ton.iloc[:1])[1].iloc[0]
    with session_scope() as s:                                                            # ca có sẵn (như thêm tay khi HĐ chưa vào tồn), Nhập tồn chưa có mốc
        s.add(OnlineCa(ngay=hom, phong_code="ONLINE", ma_hd=ma, acc_norm=acc, khung="08-10", khung_dau="08-10", trang_thai="du_kien"))
    assert ma not in {x["ma"] for ds in ot.can_nhap(ph, hom).values() for x in ds}
    assert ot.nap_moc_tu_ca(ph) == 1
    assert ot._moc([ma])[ma]["loai"] == "hen" and ot._moc([ma])[ma]["ngay"] == hom
    assert ot.nap_moc_tu_ca(ph) == 0
    assert len(oc.ds_ca(ph, hom)) == 1


def test_hd_roi_khoi_ton_thi_nhac_kiem_tra_khong_tu_doi_trang_thai(nhom_ton, monkeypatch):
    """HĐ từng ở Nhập tồn nay không còn trong tồn mà ca vẫn Dự kiến: nhắc xác nhận. HĐ phát sinh chưa từng vào tồn, ca đã online, hoặc file tồn rỗng: không nhắc."""
    import pandas as pd

    from app import nhap_ton as nt
    from app import online_ca as oc
    from app import online_ton as ot
    ton, hom = nhom_ton
    ph, ma = ["ONLINE"], list(ton.hop_dong)
    nt.luu(ma[0], {"loai_moc": "hen", "ngay_moc": hom.isoformat()}, ph, "kiemthu")
    nt.luu(ma[1], {"loai_moc": "hen", "ngay_moc": hom.isoformat()}, ph, "kiemthu")
    ot.tu_tao_ca(ph, hom)
    ca = oc.ds_ca(ph, hom)
    assert len(ca) == 2 and ot.roi_ton(ph, ca) == []                                      # còn trong tồn: không nhắc
    con = ton[ton.hop_dong != ma[0]]
    monkeypatch.setattr(ot, "_ton", lambda phong: con)
    id0 = next(c["id"] for c in ca if c["ma"] == ma[0])
    assert ot.roi_ton(ph, ca) == [id0]                                                    # rời tồn: nhắc đúng HĐ đó
    oc.doi_trang_thai(id0, "da_online", ph, "kiemthu")
    assert ot.roi_ton(ph, oc.ds_ca(ph, hom)) == []                                        # sale đã xác nhận: hết nhắc
    monkeypatch.setattr(ot, "_ton", lambda phong: pd.DataFrame(columns=["hop_dong"]))
    assert ot.roi_ton(ph, oc.ds_ca(ph, hom)) == []                                        # chưa nạp file tồn: không nhắc oan
    assert ot.roi_ton(["IBB7"], ca) == []


def test_nhap_ton_ibb8_thu_cot_ten_khach_nhung_giu_dong_tieu_de_cum():
    """IBB8 không hiện cột Tên khách hàng (CEO 18/12/2026) nhưng dòng tiêu đề cụm nhân viên nằm trong cột đó nên chỉ thu hẹp, không bỏ."""
    from app.ui.pages import nhapton as ui
    ten = lambda cot: next(c for c in cot if c["field"] == "ten_khach_hang")   # noqa: E731
    assert ten(ui._cot(3, ["x"]))["headerName"] == "Tên khách hàng"
    c = ten(ui._cot(3, ["x"], an_ten=True))
    assert c["headerName"] == "" and c["cellClass"] == "cot-ten-an" and c["maxWidth"] <= 8 and "colSpan" in c
    assert "NHOM" not in c["valueFormatter"]["function"] and "'nhom'" in c["valueFormatter"]["function"]


def test_nhap_ton_ibb8_cot_moc_va_phuong_an_rong_ra_ghi_chu_hep_lai():
    from app.ui.pages import nhapton as ui
    def lay(an):
        return {c["field"]: c for c in ui._cot(3, ["x"], an_ten=an)}
    cu, moi = lay(False), lay(True)
    assert moi["loai_moc"]["width"] > cu["loai_moc"]["width"] and moi["phuong_an"]["width"] > cu["phuong_an"]["width"]
    assert moi["ghi_chu"]["flex"] < cu["ghi_chu"]["flex"]


# ------------------------------------------------------------------ lọc theo khoảng ngày (26/12/2026)
def test_khoang_xem_chi_trong_mot_thang():
    from app.ui.pages import phongonline as trang
    assert trang.khoang_xem("2026-09-05", "2026-09-11") == ("2026-09-05", "2026-09-11", False)
    assert trang.khoang_xem(None, "2026-09-11") == ("2026-09-01", "2026-09-11", False)
    assert trang.khoang_xem("2026-09-20", "2026-09-11") == ("2026-09-01", "2026-09-11", False)      # từ ngày sau đến ngày: về luỹ kế
    assert trang.khoang_xem("2026-08-28", "2026-09-05") == ("2026-09-01", "2026-09-05", True)       # vắt hai tháng: cắt về đầu tháng và báo


def test_bang_nhan_su_theo_khoang_khop_bang_tung_ngay_va_so_voi_khoang_lien_truoc():
    tu, den = 6, NGAY
    nhom = po.bang_nhan_su(THANG, den, f"{THANG}-{tu:02d}")
    ngay = po.so_theo_ngay(THANG, den, "online", tu_ngay=tu)
    assert [c for c in ngay.columns if c.isdigit()] == [str(i) for i in range(tu, den + 1)]
    theo_nguoi = ngay[ngay.loai_dong == "data"].set_index("acc_norm")["Tổng"]
    for r in nhom[nhom.loai_dong == "data"].itertuples():
        assert r.online == int(theo_nguoi.get(r.acc_norm, 0)), r.acc_norm
    tong = nhom[nhom.loai_dong == "total"].iloc[0]
    assert tong.online == ngay[ngay.loai_dong == "subtotal"].iloc[0]["Tổng"]
    # khoảng so sánh = 6 ngày liền trước (31/08 - 05/09), không phải cùng kỳ tháng trước
    from app import phan_tich as pt
    truoc = pt.hop_dong_online("2026-08-31", "2026-09-05", ["IBB2"])
    assert tong.ck_online == int(truoc.acc_norm.isin(po.acc_nhom()).sum())
    cong_don = po.so_theo_ngay(THANG, den, "online", cong_don=True, tu_ngay=tu)
    cuoi = cong_don[cong_don.loai_dong == "data"]
    assert (cuoi[str(den)] == cuoi["Tổng"]).all()


def test_bang_nhan_su_tu_ngay_01_giu_nguyen_so_cu():
    assert po.bang_nhan_su(THANG, NGAY, f"{THANG}-01").equals(po.bang_nhan_su(THANG, NGAY))


def test_tieu_de_khi_xem_khoang_tu_chon_bo_cung_ky_va_htkh():
    from app.ui.pages import phongonline as trang
    nv = po.bang_nhan_su(THANG, NGAY, f"{THANG}-06")
    rows, tong = trang.cp.dong_nhan_su(nv)
    cols = trang._them_muc_tieu(trang._cot_nv(THANG, NGAY, tong, "tat_ca"), rows, tong, THANG, co_htkh=False)
    trang._doi_tieu_de(cols, f"{THANG}-06", f"{THANG}-{NGAY:02d}")
    la = [x for c in cols for x in (c.get("children") or [c])]
    chu = [str(c.get("headerName")) for c in cols + la]
    assert "TỪ 06/09 ĐẾN 11/09" in chu and "Khoảng trước" in chu and "Bán mới trong khoảng" in chu
    assert not any("LUỸ KẾ" in x or "Cùng kỳ" in x for x in chu) and not any(c.get("field") == "htkh" for c in la)


def test_nut_chon_khoang(monkeypatch):
    from app.ui.pages import phongonline as trang
    ngays = [f"{THANG}-{i:02d}" for i in range(1, NGAY + 1)]
    den = f"{THANG}-{NGAY:02d}"
    assert trang.chon_ky("po-nhanh", "7ngay", None, den, ngays) == (f"{THANG}-05", den, False)
    assert trang.chon_ky("po-lui", None, f"{THANG}-06", den, ngays) == (f"{THANG}-05", f"{THANG}-10", False)      # dời cả khoảng
    assert trang.chon_ky("po-lui", None, f"{THANG}-01", den, ngays) == (f"{THANG}-01", f"{THANG}-10", False)      # đang luỹ kế thì giữ luỹ kế
    assert trang.chon_ky("po-p-moinhat", None, f"{THANG}-06", f"{THANG}-09", ngays) == (f"{THANG}-01", den, False)
    assert trang.chon_ky("po-toi", None, f"{THANG}-01", den, ngays) is None


def test_bang_nhan_su_tong_hop_dem_ban_online_huy_va_tinh_top():
    import pandas as pd

    from app import phan_tich as pt

    def hd(acc, cn, onl=None, huy=None):
        return {"acc_norm": acc, "acc_nhan_vien": acc, "cn_quan_ly": cn, "ngay_online": onl, "ngay_huy": huy}
    ban = pd.DataFrame([hd("a", "DNG_01", "2026-12-02"), hd("a", "DNG_01"), hd("a", "BTN", None, "2026-12-05"), hd("a", "BTN", "2026-12-20"),
                        hd("b", "DNI_01", "2026-12-03")])
    from app.tinh import ma_tinh, ten_tinh
    ban["ma_tinh"] = [ma_tinh(x) for x in ban.cn_quan_ly]
    ban["tinh"] = [ten_tinh(m) for m in ban.ma_tinh]
    onl = ban[ban.ngay_online.notna()]
    bang, tong = pt.bang_nhan_su_tong_hop(ban, onl, "2026-12-10", {"a": "An"}, ["a", "b", "c"])
    a = bang[bang.acc_norm == "a"].iloc[0]
    assert (a.ban, a.da_onl, a.cho, a.huy) == (4, 1, 2, 1)                       # online 20/12 chưa tới ngày 10/12 nên tính là chờ
    assert a.ty_le == 25.0 and a.ty_huy == 25.0
    c = bang[bang.acc_norm == "c"].iloc[0]                                        # người chưa bán vẫn có dòng, ô tỷ lệ trống
    assert c.ban == 0 and c.ty_le is None and c.ho_ten == "c"
    assert (tong["ban"], tong["da_onl"], tong["huy"], tong["cho"]) == (5, 2, 1, 2) and tong["ty_le"] == 40.0


def test_trang_phong_online_dung_duoc_the_nhan_su():
    from app.ui.pages import phongonline_tinh as pt_ui
    the = pt_ui.the_nhan_su()
    assert "po-nvth" in repr(the) and [c["field"] for c in pt_ui.cot_nhan_su()][:2] == ["ho_ten", "ban"]


def test_chi_tiet_mot_nguoi_theo_tinh_dung_voi_dong_cua_nguoi_do(monkeypatch):
    from types import SimpleNamespace

    from app.ui.pages import phongonline_tinh as pt_ui
    monkeypatch.setattr(pt_ui, "_duoc_xem", lambda: True)
    luu = {}
    pt_ui.register(SimpleNamespace(callback=lambda *a, **k: (lambda f: luu.setdefault(f.__name__, f) or f)))
    acc = po.acc_nhom()[0]
    cls, tieu_de, than = luu["_chi_tiet_nguoi"]([{"acc_norm": acc, "ho_ten": "Bạn A"}], f"{THANG}-01", f"{THANG}-{NGAY:02d}")
    assert cls == "modal mo" and "Bạn A" in tieu_de and than
    assert luu["_chi_tiet_nguoi"]([], f"{THANG}-01", f"{THANG}-{NGAY:02d}")[0] == "modal"
    assert luu["_chi_tiet_nguoi"]([{"acc_norm": "khong.phai.nguoi.nhom", "ho_ten": "X"}], f"{THANG}-01", f"{THANG}-{NGAY:02d}")[0] == "modal"
    assert luu["_dong_chi_tiet"](1, None) == ("modal", [])


def test_the_tung_ban_theo_dung_khoang_ngay_dang_chon(monkeypatch):
    from types import SimpleNamespace

    from app.ui.pages import phongonline_tinh as pt_ui
    monkeypatch.setattr(pt_ui, "_duoc_xem", lambda: True)
    luu = {}
    pt_ui.register(SimpleNamespace(callback=lambda *a, **k: (lambda f: luu.setdefault(f.__name__, f) or f)))
    for tu in (f"{THANG}-01", f"{THANG}-06"):
        mo_ta, dong, _ = luu["_nhan_su"](tu, f"{THANG}-{NGAY:02d}")
        assert sum(r["ban"] for r in dong) == len(po.hd_theo_tinh(tu, f"{THANG}-{NGAY:02d}", "ban"))
        assert sum(r["online"] for r in dong) == len(po.hd_theo_tinh(tu, f"{THANG}-{NGAY:02d}", "online")) and f"{tu[8:10]}" in mo_ta
