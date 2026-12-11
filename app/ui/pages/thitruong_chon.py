"""Tab "Chọn POP", màn đầu của trang "Đi thị trường" (CEO 10/12/2026: đơn giản, dễ dùng): chọn phòng, khu -> bấm chạy, AI tự chọn POP trong TẤT CẢ POP
của khu -> bấm một POP xem hồ sơ và việc cần chuẩn bị. AI chọn ở `app/thi_truong/ai_chon.py`, hồ sơ ở `ho_so_pop.py`, việc cần làm ở `goi_y_pop.py`,
phần soát theo luật trên hồ sơ ở `ket_luan_pop.py`, bài AI của một POP ở `ai_pop.py`, vị trí trên bản đồ ở `vi_tri_pop.py` (vẽ bằng `assets/thi_truong.js`
→ `vePop`), đội đi là cả phòng ở `doi_di.py`; phần vẽ ở `thitruong_ho_so.py` và `thitruong_ai_pop.py` (khung AI Agent: `assets/ai_pop.js`).
Đà Nẵng và Quảng Nam chọn riêng."""
from __future__ import annotations

from dash import ALL, ClientsideFunction, Input, Output, State, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.thi_truong import ai_chon as ac
from app.thi_truong import ai_pop as ai
from app.thi_truong import ha_tang
from app.thi_truong import dia_ban as db
from app.thi_truong import doi_di as dd
from app.thi_truong import ho_so_pop as hs
from app.thi_truong import ket_luan_pop as klp
from app.thi_truong import quyen
from app.thi_truong import vi_tri_pop as vt
from app.thoi_gian import gio_viet_nam
from app.ui.components import callback_can_quyen
from app.ui.pages import thitruong_ai_pop as va
from app.ui.pages import thitruong_ho_so as ve

KHU = ac.KHU


def _phong() -> tuple[list[dict], str]:
    """(lựa chọn phòng, phòng chọn sẵn). Trưởng phòng thấy phòng mình trước; ai cũng xem được cả chi nhánh."""
    ten = db.ten_phong()
    cua = quyen.phong_cua(current_user)
    ds = [{"label": "Cả chi nhánh", "value": ""}] + [{"label": ten.get(p, p), "value": p} for p in cua]
    return ds, "" if quyen.la_bgd(current_user) else (cua[0] if cua else "")


def vung() -> html.Div:
    ds, mac_dinh = _phong()
    den = db.ngay_cuoi(gio_viet_nam().date())
    pop = [{"label": nhan, "value": p} for p, nhan in hs.ds_pop(den)] if den else []
    return html.Div([
        dcc.Store(id="dtt-cp-xem"),
        html.Div([
            html.Div([html.Label("Phòng của bạn"), dcc.RadioItems(id="dtt-cp-phong", options=ds, value=mac_dinh, className="cp-phong", inline=True)], className="cp-loc-o"),
            html.Div([html.Label("Khu vực"), dcc.RadioItems(id="dtt-cp-khu", options=[{"label": v, "value": k} for k, v in KHU.items()], value=_khu_cua(mac_dinh),
                                                           className="cp-phong", inline=True)], className="cp-loc-o"),
            html.Div([html.Label("Hoặc tra một POP bất kỳ"), dcc.Dropdown(id="dtt-cp-tra", options=pop, placeholder="Gõ mã POP, vd DNGP131")], className="cp-loc-o cp-tra"),
        ], className="cp-loc"),
        dcc.Store(id="dtt-cp-bd"),
        dcc.Store(id="dtt-cp-pin"),
        dcc.Store(id="dtt-cp-kq", data={}),          # bài AI đã chạy trong phiên: {"phòng|khu": bài}
        dcc.Store(id="dtt-cp-gui"),
        dcc.Store(id="dtt-ag-chon-gom"),
        va.khoi_agent("chon"),
        html.Div(id="dtt-cp-ds"),
        html.Div(id="dtt-cp-dau"),
        html.Div([html.Div(id="dtt-map-pop-ghi", className="desc"), html.Div(id="dtt-map-pop", className="dtt-map dtt-map-pop")], id="dtt-cp-map-o", style={"display": "none"}),
        va.khoi_agent("pop"),
        html.Div(id="dtt-cp-ho-so"),
    ], id="dtt-vung-cp", style={"display": "none"})


def _khu_cua(phong: str) -> str:
    """Khu chọn sẵn: nơi phòng bán nhiều nhất trong 90 ngày; cả chi nhánh thì Đà Nẵng."""
    den = db.ngay_cuoi(gio_viet_nam().date())
    if not phong or den is None:
        return "DNG"
    df = hs.hop_dong(den.isoformat())
    pop = hs.ban_that(hs.khung(df[(df.phong_code == phong) & (df["pop"] != "")], den)[0])["pop"]
    return "QNM" if pop.str.startswith("QNM").sum() > pop.str.startswith("DNG").sum() else "DNG"


def _ho_so(pop: str, phong: str = "") -> tuple[dict, dict] | None:
    """(hồ sơ, kết luận) theo quyền của người đang xem, kèm đội đi của `phong`."""
    h = hs.ho_so(pop, gio_viet_nam(), xem_dvkh=quyen.la_bgd(current_user))
    if not h:
        return None
    h["doi"] = dd.doi_di(h, phong)
    return h, klp.ket_luan(h, klp.moc_ban(h["den"], pop[:3]))


def _ban_do(pops: list[tuple[str, dict, int | None]], den, chi_tiet: bool) -> dict | None:
    """Dữ liệu cho bản đồ: `pops` = [(mã, kết luận, số thứ tự)]; xem một POP thì kèm hộp cáp và các phường."""
    hop = ha_tang.doc_hop()
    diem, hop_ve, phuong = [], [], {}
    for pop, kl, so in pops:
        v = vt.vi_tri(pop, den, hop)
        if not v:
            continue
        diem.append({"pop": pop, "lat": v["lat"], "lon": v["lon"], "chac": v["chac"], "muc": kl["muc"], "so": so, "chu": f"{pop} · {kl['ten']}"})
        if chi_tiet:
            hop_ve, phuong = v["hop"], v["phuong"]
    return {"diem": diem, "hop": hop_ve, "phuong": phuong, "mot": chi_tiet, "khoa": f"{chi_tiet}|" + ",".join(d["pop"] for d in diem)} if diem else None


def _ghi_ban_do(du_lieu: dict | None) -> str:
    if not du_lieu:
        return ""
    if not du_lieu["mot"]:
        return "Số trên chấm là thứ tự AI xếp. Bấm một chấm để xem hồ sơ." + (" Chấm viền đứt là vị trí ước theo phường." if any(not d["chac"] for d in du_lieu["diem"]) else "")
    if du_lieu["diem"][0]["chac"]:
        return "Vị trí lấy từ hộp cáp của POP: xanh còn port, vàng còn ít, đỏ hết. Vùng tô là các phường có hợp đồng của POP."
    return "POP này chưa nạp toạ độ hộp cáp: chấm chỉ ước theo phường có nhiều hợp đồng nhất. Vùng tô là các phường có hợp đồng của POP."


def _ve_ai(bai: dict, phong: str, khu: str) -> tuple[list, dict | None]:
    """(các thẻ POP AI chọn, dữ liệu bản đồ)."""
    ten = db.ten_phong().get(phong, phong) if phong else "cả chi nhánh"
    den = db.ngay_cuoi(gio_viet_nam().date())
    bd = _ban_do([(m["pop"], {"muc": "ai", "ten": f"AI chọn thứ {i}"}, i) for i, m in enumerate(bai["chon"], 1)], den, False)
    return va.hop_ai_chon(bai, KHU[khu], ten), bd


def _ai_da_chon(da: dict | None, pop: str) -> tuple[int, dict] | None:
    """(thứ tự, bài) nếu AI đã chọn POP này trong phiên."""
    for bai in (da or {}).values():
        for i, m in enumerate(bai["chon"], 1):
            if m["pop"] == pop:
                return i, m
    return None


# ------------------------------------------------------------------ callback
def cb_xem(_mo, tra, _ve, pin, _goi, tab):
    """POP đang xem: bấm thẻ, tra ở ô tìm, hoặc quay lại danh sách. Trả (mã POP | None, giá trị ô tìm)."""
    t = ctx.triggered_id
    if t == "dtt-cp-pin":
        if not pin:
            raise PreventUpdate
        return pin["pop"], no_update
    if t == "dtt-cp-tra":
        if not tra:
            raise PreventUpdate
        return tra, no_update
    if not isinstance(t, dict) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    return (None, None) if t["type"] == "dtt-cp-ve" else (t["pop"], no_update)


def cb_khu(phong):
    return _khu_cua(phong or "")


def cb_ve(tab, phong, pop, khu, da=None):
    """(danh sách, đầu hồ sơ + kết luận, hồ sơ, bản đồ, ghi chú bản đồ, ẩn hiện bản đồ, kịch bản AI chọn POP, kịch bản AI quét POP, ẩn hiện hai khung AI).
    Đang xem một POP thì ẩn danh sách. `da` = bài AI đã chạy trong phiên; chưa chạy thì không có POP nào được đưa ra."""
    if tab != "cp":
        raise PreventUpdate
    an, hien = {"display": "none"}, {"display": "block"}
    if pop:
        x = _ho_so(pop, phong or "")
        if not x:
            return [], [ve.nut_ve(), html.Div(f"Không có hợp đồng nào của {pop} trong 13 tháng đã nạp.", className="desc")], [], None, "", an, None, None, an, an
        h, kl = x
        chon = _ai_da_chon(da, pop)
        pin = (pop, {"muc": "ai", "ten": f"AI chọn thứ {chon[0]}"}, chon[0]) if chon else (pop, kl, None)
        bd = _ban_do([pin], h["den"], True)
        dau = [*ve.ve_dau(h), va.hop_ai_noi(h, kl, *chon) if chon else va.hop_ket_luan(h, kl)]
        return [], dau, ve.ve_ho_so(h), bd, _ghi_ban_do(bd), hien if bd else an, None, va.kich_ban_pop(h), an, hien
    bai = (da or {}).get(f"{phong or ''}|{khu}")
    ds, bd = _ve_ai(bai, phong or "", khu) if bai else ([], None)
    ten = db.ten_phong().get(phong, phong) if phong else "cả chi nhánh"
    kb = va.kich_ban_chon(khu, phong or "", f"Tìm POP nên đi ở {KHU[khu]} cho {ten}")
    return ds, [], [], bd, _ghi_ban_do(bd), hien if bd else an, kb, None, hien, an


def cb_ai_pop(n, pop, phong, tab):
    """Chỉ chạy khi bấm nút; đổi POP hay phòng thì xoá bài cũ."""
    if ctx.triggered_id != "dtt-ag-pop-chay" or not n or tab != "cp" or not pop:
        return [], None
    x = _ho_so(pop, phong or "")
    if not x:
        return [], None
    kq = ai.phan_tich_pop(*x, current_user)
    return va.hop_ai_pop(kq), va.ket_thuc("pop", pop, kq, n)


def _so_lieu_chon(phong: str, khu: str) -> tuple[dict, dict]:
    """Bảng số mọi POP của khu theo quyền người đang xem; phòng / khu lạ từ trình duyệt thì bỏ."""
    if khu not in KHU or (phong and phong not in quyen.phong_cua(current_user)):
        raise PreventUpdate
    gio = gio_viet_nam().replace(minute=0, second=0, microsecond=0).isoformat()
    return ac.bang_pop(khu, phong, gio, quyen.la_bgd(current_user))


def cb_gom(n, phong, khu, tab):
    """Bước 1 khi bấm chạy: đọc số thật rồi mới ghi terminal, xong thì gửi yêu cầu sang bước gọi AI."""
    if not n or tab != "cp":
        raise PreventUpdate
    phong = phong or ""
    _, dem = _so_lieu_chon(phong, khu)
    khoa = f"{phong}|{khu}"
    return va.gom_xong(dem, khoa, KHU[khu], n), {"phong": phong, "khu": khu, "lan": n} if dem else no_update


def cb_ai_chon(gui, da):
    """Bước 2: AI tự chọn. Chỉ ghi vào kho bài đã chạy: đổi phòng / khu giữa chừng thì bài về muộn không đè lên màn đang xem."""
    if not gui:
        raise PreventUpdate
    du_lieu, _ = _so_lieu_chon(gui["phong"], gui["khu"])
    khoa = f"{gui['phong']}|{gui['khu']}"
    kq = ac.chon(du_lieu, current_user)
    moi = {**(da or {}), khoa: kq["kq"]} if kq["kq"] else no_update
    return moi, va.ket_thuc("chon", khoa, kq, gui["lan"])


def cb_dang_ky(_n, _loai):
    """Nút "Đăng ký đi POP này": sang tab Đăng ký, điền sẵn tên khu và phường."""
    t = ctx.triggered_id
    if not isinstance(t, dict) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    from app.thi_truong import danh_muc
    from app.thi_truong import nguon_dvkh as dv
    khoa = dv.khoa(hs.phuong_chinh(t["pop"], gio_viet_nam()))
    phuong = next((p["gia_tri"] for p in danh_muc.ds_phuong() if dv.khoa(db.ten_dep(p["nhan"])) == khoa or dv.khoa(p["nhan"]) == khoa), None)
    return "dk", f"POP {t['pop']}", phuong


def register(app):
    cb = callback_can_quyen(app, "duoc_di_thi_truong")
    cb(Output("dtt-cp-xem", "data"), Output("dtt-cp-tra", "value"), Input({"type": "dtt-cp-mo", "pop": ALL}, "n_clicks"), Input("dtt-cp-tra", "value"),
       Input({"type": "dtt-cp-ve", "i": ALL}, "n_clicks"), Input("dtt-cp-pin", "data"), Input({"type": "dtt-cp-goi", "pop": ALL}, "n_clicks"),
       State("dtt-tab", "value"), prevent_initial_call=True)(cb_xem)
    cb(Output("dtt-cp-khu", "value"), Input("dtt-cp-phong", "value"), prevent_initial_call=True)(cb_khu)
    def _cb_ve(tab, phong, pop, khu, da):
        ra = cb_ve(tab, phong, pop, khu, da)
        if ctx.triggered_id == "dtt-cp-kq":                 # bài AI vừa về: đừng dựng lại khung AI Agent, terminal đang chạy
            ra = (*ra[:6], no_update, no_update, *ra[8:])
        return ra

    cb(Output("dtt-cp-ds", "children"), Output("dtt-cp-dau", "children"), Output("dtt-cp-ho-so", "children"), Output("dtt-cp-bd", "data"),
       Output("dtt-map-pop-ghi", "children"), Output("dtt-cp-map-o", "style"), Output("dtt-ag-chon-kb", "data"), Output("dtt-ag-pop-kb", "data"),
       Output("dtt-ag-chon", "style"), Output("dtt-ag-pop", "style"),
       Input("dtt-tab", "value"), Input("dtt-cp-phong", "value"), Input("dtt-cp-xem", "data"), Input("dtt-cp-khu", "value"), Input("dtt-cp-kq", "data"))(_cb_ve)
    cb(Output("dtt-ag-pop-kq", "children"), Output("dtt-ag-pop-xong", "data"), Input("dtt-ag-pop-chay", "n_clicks"), Input("dtt-cp-xem", "data"),
       Input("dtt-cp-phong", "value"), State("dtt-tab", "value"), prevent_initial_call=True)(cb_ai_pop)
    cb(Output("dtt-ag-chon-gom", "data"), Output("dtt-cp-gui", "data"), Input("dtt-ag-chon-chay", "n_clicks"), State("dtt-cp-phong", "value"),
       State("dtt-cp-khu", "value"), State("dtt-tab", "value"), prevent_initial_call=True)(cb_gom)
    cb(Output("dtt-cp-kq", "data"), Output("dtt-ag-chon-xong", "data"), Input("dtt-cp-gui", "data"), State("dtt-cp-kq", "data"), prevent_initial_call=True)(cb_ai_chon)
    app.clientside_callback(ClientsideFunction("dtt_ag", "gom"), Output("dtt-ag-chon-man", "lang"), Input("dtt-ag-chon-gom", "data"), prevent_initial_call=True)
    app.clientside_callback(ClientsideFunction("dtt", "vePop"), Output("dtt-map-pop", "title"), Input("dtt-cp-bd", "data"), State("dtt-tab", "value"))
    for ma, ten in (("chon", "Chon"), ("pop", "Pop")):
        app.clientside_callback(ClientsideFunction("dtt_ag", f"dat{ten}"), Output(f"dtt-ag-{ma}-man", "title"), Input(f"dtt-ag-{ma}-kb", "data"))
        app.clientside_callback(ClientsideFunction("dtt_ag", f"chay{ten}"), Output(f"dtt-ag-{ma}-kq", "title"), Input(f"dtt-ag-{ma}-chay", "n_clicks"), prevent_initial_call=True)
        app.clientside_callback(ClientsideFunction("dtt_ag", "xong"), Output(f"dtt-ag-{ma}", "title"), Input(f"dtt-ag-{ma}-xong", "data"), prevent_initial_call=True)
    cb(Output("dtt-tab", "value", allow_duplicate=True), Output("dtt-ten", "value", allow_duplicate=True), Output("dtt-phuong", "value", allow_duplicate=True),
       Input({"type": "dtt-cp-dk", "pop": ALL}, "n_clicks"), State("dtt-tab", "value"), prevent_initial_call=True)(cb_dang_ky)
