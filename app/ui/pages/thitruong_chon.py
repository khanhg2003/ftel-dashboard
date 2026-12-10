"""Tab "Chọn POP", màn đầu của trang "Đi thị trường" (CEO 10/12/2026: đơn giản, dễ dùng): chọn phòng -> vài POP để so -> bấm một POP xem hồ sơ và việc cần chuẩn bị.
Số liệu ở `app/thi_truong/ho_so_pop.py`, cách chọn và việc cần làm ở `goi_y_pop.py`; phần vẽ hồ sơ ở `thitruong_ho_so.py`."""
from __future__ import annotations

from dash import ALL, Input, Output, State, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.thi_truong import dia_ban as db
from app.thi_truong import goi_y_pop as gy
from app.thi_truong import ho_so_pop as hs
from app.thi_truong import quyen
from app.thoi_gian import gio_viet_nam
from app.ui.components import callback_can_quyen, so_vn
from app.ui.pages import thitruong_ho_so as ve

MAU_LOAI = {"ban_moi": "ban", "giu_khach": "giu", "thuong_hieu": "phu", "ha_tang": "chan", "chat_luong": "chan", "": ""}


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
            html.Div([html.Label("Hoặc tra một POP bất kỳ"), dcc.Dropdown(id="dtt-cp-tra", options=pop, placeholder="Gõ mã POP, vd DNGP131")], className="cp-loc-o cp-tra"),
        ], className="cp-loc"),
        dcc.Loading(html.Div(id="dtt-cp-ds"), type="dot"),
        dcc.Loading(html.Div(id="dtt-cp-ho-so"), type="dot"),
    ], id="dtt-vung-cp", style={"display": "none"})


def _so_o(nhan: str, gia_tri: str, phu: str = "", mau: str = "") -> html.Div:
    return html.Div([html.Small(nhan), html.B(gia_tri), html.Span(phu, className=mau) if phu else None], className="cp-so")


def _the(o: dict, i: int) -> html.Div:
    doi = "" if o["doi_pct"] is None else f"{'▲' if o['doi_pct'] >= 0 else '▼'} {abs(o['doi_pct'])}%"
    port = "chưa có" if o["port_trong"] is None else so_vn(o["port_trong"])
    port_phu = "" if not o["port_tong"] else f"{o['port_trong'] * 100 / o['port_tong']:.0f}% còn trống"
    return html.Div([
        html.Div([html.Span(f"Lựa chọn {i}", className="cp-stt"), html.Span(o["loai_ten"], className=f"cp-loai {MAU_LOAI.get(o['loai'], '')}")], className="cp-dau"),
        html.Div([html.B(o["pop"]), html.Span(o["phuong"] or "chưa rõ phường")], className="cp-ten"),
        html.P(o["vi_sao"], className="cp-vi"),
        html.Div([_so_o("Bán 90 ngày", so_vn(o["ban_90"]), doi, "tang" if (o["doi_pct"] or 0) >= 0 else "giam"),
                  _so_o("Rời mạng năm nay", "chưa có" if o["roi"] is None else so_vn(o["roi"])),
                  _so_o("Port trống", port, port_phu)], className="cp-luoi-so"),
        html.Div(f"Phòng này bán ở đây: {so_vn(o['phong_90'])} hợp đồng (90 ngày)", className="desc") if o["phong_90"] is not None else None,
        html.Button("Xem hồ sơ và cách đi →", id={"type": "dtt-cp-mo", "pop": o["pop"]}, n_clicks=0, className="btn primary cp-nut"),
    ], className="cp-the")


def ve_lua_chon(phong: str) -> list:
    ds = gy.lua_chon(phong, gio_viet_nam())
    if not ds:
        return [html.Div("Chưa có POP nào để gợi ý. Chọn “Cả chi nhánh” hoặc tra một POP ở ô bên trên.", className="desc")]
    ten = db.ten_phong().get(phong, phong) if phong else "cả chi nhánh"
    return [html.H3(f"{len(ds)} POP để {ten} chọn", className="cp-tieu"),
            html.Div("Mỗi POP một lý do khác nhau, so số rồi chọn. Máy tính từ số liệu đã nạp, phòng quyết đi đâu.", className="desc"),
            html.Div([_the(o, i) for i, o in enumerate(ds, 1)], className="cp-luoi")]


# ------------------------------------------------------------------ callback
def cb_xem(_mo, tra, _ve, tab):
    """POP đang xem: bấm thẻ, tra ở ô tìm, hoặc quay lại danh sách. Trả (mã POP | None, giá trị ô tìm)."""
    t = ctx.triggered_id
    if t == "dtt-cp-tra":
        if not tra:
            raise PreventUpdate
        return tra, no_update
    if not isinstance(t, dict) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    return (None, None) if t["type"] == "dtt-cp-ve" else (t["pop"], no_update)


def cb_ve(tab, phong, pop):
    """(danh sách lựa chọn, hồ sơ). Đang xem một POP thì ẩn danh sách."""
    if tab != "cp":
        raise PreventUpdate
    if pop:
        h = hs.ho_so(pop, gio_viet_nam(), xem_dvkh=quyen.la_bgd(current_user))
        return [], ve.ve_ho_so(h) if h else [ve.nut_ve(), html.Div(f"Không có hợp đồng nào của {pop} trong 13 tháng đã nạp.", className="desc")]
    return ve_lua_chon(phong or ""), []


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
       Input({"type": "dtt-cp-ve", "i": ALL}, "n_clicks"), State("dtt-tab", "value"), prevent_initial_call=True)(cb_xem)
    cb(Output("dtt-cp-ds", "children"), Output("dtt-cp-ho-so", "children"), Input("dtt-tab", "value"), Input("dtt-cp-phong", "value"), Input("dtt-cp-xem", "data"))(cb_ve)
    cb(Output("dtt-tab", "value", allow_duplicate=True), Output("dtt-ten", "value", allow_duplicate=True), Output("dtt-phuong", "value", allow_duplicate=True),
       Input({"type": "dtt-cp-dk", "pop": ALL}, "n_clicks"), State("dtt-tab", "value"), prevent_initial_call=True)(cb_dang_ky)
