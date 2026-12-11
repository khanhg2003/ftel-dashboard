"""Tab "Chọn POP", màn đầu của trang "Đi thị trường" (CEO 10/12/2026: đơn giản, dễ dùng): chọn phòng -> vài POP để so -> bấm một POP xem hồ sơ và việc cần chuẩn bị.
Số liệu ở `app/thi_truong/ho_so_pop.py`, cách chọn và việc cần làm ở `goi_y_pop.py`, nên đi hay không ở `ket_luan_pop.py`, AI ở `ai_pop.py`, vị trí trên bản đồ ở
`vi_tri_pop.py` (vẽ bằng `assets/thi_truong.js` → `vePop`), đội đi là cả phòng ở `doi_di.py`; phần vẽ ở `thitruong_ho_so.py` và `thitruong_ai_pop.py`
(khung AI Agent: bấm mới chạy, `assets/ai_pop.js`). Đà Nẵng và Quảng Nam đề xuất riêng."""
from __future__ import annotations

from dash import ALL, ClientsideFunction, Input, Output, State, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.thi_truong import ai_pop as ai
from app.thi_truong import ha_tang
from app.thi_truong import dia_ban as db
from app.thi_truong import doi_di as dd
from app.thi_truong import goi_y_pop as gy
from app.thi_truong import ho_so_pop as hs
from app.thi_truong import ket_luan_pop as klp
from app.thi_truong import quyen
from app.thi_truong import vi_tri_pop as vt
from app.thoi_gian import gio_viet_nam
from app.ui.components import callback_can_quyen, so_vn
from app.ui.pages import thitruong_ai_pop as va
from app.ui.pages import thitruong_ho_so as ve

MAU_LOAI = {"ban_moi": "ban", "giu_khach": "giu", "thuong_hieu": "phu", "ha_tang": "chan", "chat_luong": "chan", "": ""}
THU_TU_MUC = {klp.NEN: 0, klp.CAN_NHAC: 1, klp.CHUA: 2}
KHU = {"DNG": "Đà Nẵng", "QNM": "Quảng Nam"}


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
        va.khoi_agent("chon"),
        html.Div(id="dtt-cp-ds"),
        html.Div(id="dtt-cp-dau"),
        html.Div([html.Div(id="dtt-map-pop-ghi", className="desc"), html.Div(id="dtt-map-pop", className="dtt-map dtt-map-pop")], id="dtt-cp-map-o", style={"display": "none"}),
        va.khoi_agent("pop"),
        html.Div(id="dtt-cp-ho-so"),
    ], id="dtt-vung-cp", style={"display": "none"})


def _so_o(nhan: str, gia_tri: str, phu: str = "", mau: str = "") -> html.Div:
    return html.Div([html.Small(nhan), html.B(gia_tri), html.Span(phu, className=mau) if phu else None], className="cp-so")


def _the(o: dict, i: int, kl: dict) -> html.Div:
    doi = "" if o["doi_pct"] is None else f"{'▲' if o['doi_pct'] >= 0 else '▼'} {abs(o['doi_pct'])}%"
    port = "chưa có" if o["port_trong"] is None else so_vn(o["port_trong"])
    port_phu = "" if not o["port_tong"] else f"{o['port_trong'] * 100 / o['port_tong']:.0f}% còn trống"
    return html.Div([
        html.Div([va.nhan(kl), html.Span(o["loai_ten"], className=f"cp-loai {MAU_LOAI.get(o['loai'], '')}")], className="cp-dau"),
        html.Div([html.B(o["pop"]), html.Span(o["phuong"] or "chưa rõ phường")], className="cp-ten"),
        html.P(o["vi_sao"], className="cp-vi"),
        html.Div(f"Lưu ý: {kl['can'][0]}", className="cp-can") if kl["can"] else None,
        html.Div([_so_o("Bán 90 ngày", so_vn(o["ban_90"]), doi, "tang" if (o["doi_pct"] or 0) >= 0 else "giam"),
                  _so_o("Rời mạng năm nay", "chưa có" if o["roi"] is None else so_vn(o["roi"])),
                  _so_o("Port trống", port, port_phu)], className="cp-luoi-so"),
        html.Div(f"Phòng này bán ở đây: {so_vn(o['phong_90'])} hợp đồng (90 ngày)", className="desc") if o["phong_90"] is not None else None,
        html.Button("Xem hồ sơ và cách đi →", id={"type": "dtt-cp-mo", "pop": o["pop"]}, n_clicks=0, className="btn primary cp-nut"),
    ], className="cp-the")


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


def _goi_y(phong: str, khu: str) -> list[tuple[dict, dict, dict]]:
    """[(thẻ, hồ sơ, kết luận)] của các POP gợi ý, POP nên đi đứng trước."""
    ra = []
    for o in gy.lua_chon(phong, gio_viet_nam(), khu=khu):
        x = _ho_so(o["pop"], phong)
        if x:
            ra.append((o, *x))
    return sorted(ra, key=lambda x: (THU_TU_MUC[x[2]["muc"]], -x[2]["diem"]))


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
        return "Vị trí các POP trên bản đồ, màu theo kết luận. Bấm một chấm để xem hồ sơ." + (" Chấm viền đứt là vị trí ước theo phường." if any(not d["chac"] for d in du_lieu["diem"]) else "")
    if du_lieu["diem"][0]["chac"]:
        return "Vị trí lấy từ hộp cáp của POP: xanh còn port, vàng còn ít, đỏ hết. Vùng tô là các phường có hợp đồng của POP."
    return "POP này chưa nạp toạ độ hộp cáp: chấm chỉ ước theo phường có nhiều hợp đồng nhất. Vùng tô là các phường có hợp đồng của POP."


def ve_lua_chon(phong: str, khu: str, ds: list) -> list:
    ten = db.ten_phong().get(phong, phong) if phong else "cả chi nhánh"
    if not ds:
        return [html.Div(f"Chưa có POP nào ở {KHU[khu]} để gợi ý cho {ten}. Đổi khu vực, chọn “Cả chi nhánh” hoặc tra một POP.", className="desc")]
    return [html.H3(f"{len(ds)} POP ở {KHU[khu]} để {ten} chọn", className="cp-tieu"),
            html.Div("Mỗi POP một lý do khác nhau, so số rồi chọn. Máy tính từ số liệu đã nạp, phòng quyết đi đâu.", className="desc"),
            html.Div([_the(o, i, kl) for i, (o, _, kl) in enumerate(ds, 1)], className="cp-luoi")]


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


def cb_ve(tab, phong, pop, khu):
    """(danh sách, đầu hồ sơ + kết luận, hồ sơ, bản đồ, ghi chú bản đồ, ẩn hiện bản đồ, kịch bản AI so POP, kịch bản AI quét POP, ẩn hiện hai khung AI).
    Đang xem một POP thì ẩn danh sách."""
    if tab != "cp":
        raise PreventUpdate
    an, hien = {"display": "none"}, {"display": "block"}
    if pop:
        x = _ho_so(pop, phong or "")
        if not x:
            return [], [ve.nut_ve(), html.Div(f"Không có hợp đồng nào của {pop} trong 13 tháng đã nạp.", className="desc")], [], None, "", an, None, None, an, an
        h, kl = x
        bd = _ban_do([(pop, kl, None)], h["den"], True)
        return [], [*ve.ve_dau(h), va.hop_ket_luan(h, kl)], ve.ve_ho_so(h), bd, _ghi_ban_do(bd), hien if bd else an, None, va.kich_ban_pop(h, kl), an, hien
    ds = _goi_y(phong or "", khu)
    bd = _ban_do([(o["pop"], kl, i) for i, (o, _, kl) in enumerate(ds, 1)], ds[0][1]["den"], False) if ds else None
    ai_cho = db.ten_phong().get(phong, phong) if phong else "cả chi nhánh"
    kb = va.kich_ban_chon([(h, kl) for _, h, kl in ds], khu, f"Tìm POP nên đi ở {KHU[khu]} cho {ai_cho}")
    return ve_lua_chon(phong or "", khu, ds), [], [], bd, _ghi_ban_do(bd), hien if bd else an, kb, None, hien if kb else an, an


def cb_ai_pop(n, pop, phong, tab):
    """Chỉ chạy khi bấm nút; đổi POP hay phòng thì xoá bài cũ."""
    if ctx.triggered_id != "dtt-ag-pop-chay" or not n or tab != "cp" or not pop:
        return [], None
    x = _ho_so(pop, phong or "")
    if not x:
        return [], None
    kq = ai.phan_tich_pop(*x, current_user)
    return va.hop_ai_pop(kq), va.ket_thuc("pop", kq, n)


def cb_ai_chon(n, phong, khu, pop, tab):
    if ctx.triggered_id != "dtt-ag-chon-chay" or not n or tab != "cp" or pop:
        return [], None
    ds = _goi_y(phong or "", khu)
    kq = ai.so_va_chon(phong or "", [(h, kl) for _, h, kl in ds], current_user)
    return va.hop_ai_chon(kq), va.ket_thuc("chon", kq, n)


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
    cb(Output("dtt-cp-ds", "children"), Output("dtt-cp-dau", "children"), Output("dtt-cp-ho-so", "children"), Output("dtt-cp-bd", "data"),
       Output("dtt-map-pop-ghi", "children"), Output("dtt-cp-map-o", "style"), Output("dtt-ag-chon-kb", "data"), Output("dtt-ag-pop-kb", "data"),
       Output("dtt-ag-chon", "style"), Output("dtt-ag-pop", "style"),
       Input("dtt-tab", "value"), Input("dtt-cp-phong", "value"), Input("dtt-cp-xem", "data"), Input("dtt-cp-khu", "value"))(cb_ve)
    cb(Output("dtt-ag-pop-kq", "children"), Output("dtt-ag-pop-xong", "data"), Input("dtt-ag-pop-chay", "n_clicks"), Input("dtt-cp-xem", "data"),
       Input("dtt-cp-phong", "value"), State("dtt-tab", "value"), prevent_initial_call=True)(cb_ai_pop)
    cb(Output("dtt-ag-chon-kq", "children"), Output("dtt-ag-chon-xong", "data"), Input("dtt-ag-chon-chay", "n_clicks"), Input("dtt-cp-phong", "value"),
       Input("dtt-cp-khu", "value"), Input("dtt-cp-xem", "data"), State("dtt-tab", "value"), prevent_initial_call=True)(cb_ai_chon)
    app.clientside_callback(ClientsideFunction("dtt", "vePop"), Output("dtt-map-pop", "title"), Input("dtt-cp-bd", "data"), State("dtt-tab", "value"))
    for ma, ten in (("chon", "Chon"), ("pop", "Pop")):
        app.clientside_callback(ClientsideFunction("dtt_ag", f"dat{ten}"), Output(f"dtt-ag-{ma}-man", "title"), Input(f"dtt-ag-{ma}-kb", "data"))
        app.clientside_callback(ClientsideFunction("dtt_ag", f"chay{ten}"), Output(f"dtt-ag-{ma}-kq", "title"), Input(f"dtt-ag-{ma}-chay", "n_clicks"), prevent_initial_call=True)
        app.clientside_callback(ClientsideFunction("dtt_ag", "xong"), Output(f"dtt-ag-{ma}", "title"), Input(f"dtt-ag-{ma}-xong", "data"), prevent_initial_call=True)
    cb(Output("dtt-tab", "value", allow_duplicate=True), Output("dtt-ten", "value", allow_duplicate=True), Output("dtt-phuong", "value", allow_duplicate=True),
       Input({"type": "dtt-cp-dk", "pop": ALL}, "n_clicks"), State("dtt-tab", "value"), prevent_initial_call=True)(cb_dang_ky)
