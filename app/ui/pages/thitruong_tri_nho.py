"""Giao diện dùng chung cho Kho trí nhớ tích lũy & Dạy AI (Toàn cảnh · Nhật ký · Trí nhớ đội AI)."""
from __future__ import annotations

from dash import ALL, Input, Output, State, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.thi_truong import danh_muc, quyen, tri_nho_pop
from app.thi_truong import dia_ban as db
from app.thi_truong import ho_so_pop as hs
from app.thoi_gian import gio_viet_nam
from app.ui.components import alert, callback_can_quyen, card, cua_so

NHOM_LOC = [
    {"label": "Tất cả", "value": ""},
    {"label": "Tổng quan (toàn DNG)", "value": "chung"},
    {"label": "Khu vực (từ Nhật ký)", "value": "khu_vuc"},
    {"label": "AI tự học (14 ngày)", "value": "tu_hoc"},
]


def _nhan_loai(r: dict) -> tuple[str, str, str]:
    if r["loai"] == "tu_hoc":
        return "AI tự học", "#EFF8FF", "#175CD3"
    if r["pham_vi"] == "CHUNG":
        return "Tổng quan", "#F4F3FF", "#5925DC"
    return "Khu vực", "#ECFDF3", "#027A48"


def _tom_tat_chu() -> str:
    dem = tri_nho_pop.dem_theo_nhom()
    return f"Tổng cộng {dem['tong']} bài nhớ đang bật: {dem['chung']} tổng quan · {dem['khu_vuc']} khu vực · {dem['tu_hoc']} AI tự học từ Nhật ký."


def _dong_tri_nho(r: dict, duoc_sua: bool, dang_sua: bool) -> html.Div:
    ten, bg, fg = _nhan_loai(r)
    if dang_sua:
        noi_dung = html.Div([
            dcc.Input(id={"type": "dtt-kn-sua-inp", "id": r["id"]}, type="text", value=r["noi_dung"], className="inp", style={"flex": "1"}),
            html.Button("Lưu", id={"type": "dtt-kn-sua-luu", "id": r["id"]}, n_clicks=0, type="button", className="btn nho primary"),
            html.Button("Huỷ", id={"type": "dtt-kn-sua-huy", "id": r["id"]}, n_clicks=0, type="button", className="btn nho"),
        ], style={"flex": "1", "display": "flex", "gap": "6px", "alignItems": "center"})
    else:
        noi_dung = html.Div([
            html.Div(r["noi_dung"], style={"fontSize": "13px", "lineHeight": "1.4"}),
            html.Div(f"{r['nguoi']} · {r['luc']}", style={"fontSize": "11px", "color": "#667085", "marginTop": "2px"}),
        ], style={"flex": "1"})
    nut = [
        html.Button(
            "Sửa", id={"type": "dtt-kn-sua", "id": r["id"]}, n_clicks=0, type="button",
            style={"border": "none", "background": "transparent", "color": "#175CD3", "cursor": "pointer", "fontSize": "12px", "padding": "2px 4px"},
        ),
        html.Button(
            "✕", id={"type": "dtt-kn-xoa", "id": r["id"]}, n_clicks=0, type="button", title="Bỏ ghi nhớ này",
            style={"border": "none", "background": "transparent", "color": "#98A2B3", "cursor": "pointer", "fontSize": "13px", "padding": "2px 4px"},
        ),
    ] if (duoc_sua and not dang_sua) else []
    return html.Div([
        html.Span(ten, style={"fontSize": "11px", "fontWeight": "600", "padding": "2px 8px", "borderRadius": "999px", "background": bg, "color": fg, "flexShrink": "0"}),
        html.Span(r["pham_vi"], style={"fontSize": "11px", "fontWeight": "700", "color": "#344054", "minWidth": "95px", "flexShrink": "0"}),
        noi_dung, *nut,
    ], style={"display": "flex", "alignItems": "flex-start", "gap": "8px", "padding": "8px 0", "borderBottom": "1px dashed #EAECF0"})


def danh_sach_tri_nho(nhom: str = "", tu_khoa: str = "", toi_da: int = 50, sua_id: int | None = None) -> html.Div:
    """Hiển thị danh sách kinh nghiệm tích lũy kèm nút sửa / xoá theo quyền."""
    ds = tri_nho_pop.doc_tat_ca(nhom=nhom or "", tu_khoa=tu_khoa or "", toi_da=toi_da)
    if not ds:
        return html.Div("Chưa có bài học nào theo bộ lọc này.", className="desc")
    bgd = quyen.la_bgd(current_user)
    user = getattr(current_user, "username", "")
    return html.Div([_dong_tri_nho(r, bgd or (r["nguoi"] == user), sua_id == r["id"]) for r in ds])


def noi_dung_kho(nhom: str = "", tu_khoa: str = "") -> list:
    """Nội dung cửa sổ Kho trí nhớ tích lũy (dùng chung cho Toàn cảnh & Trí nhớ đội AI)."""
    bgd = quyen.la_bgd(current_user)
    day_tong_quan = html.Div([
        html.Div("Dạy quy tắc tổng quan (áp dụng toàn Đà Nẵng)", style={"fontSize": "13px", "fontWeight": "700", "marginBottom": "6px"}),
        html.Div([
            dcc.Input(
                id="dtt-kn-chung-inp", type="text", className="inp",
                placeholder="Vd: Ưu tiên khu phủ dưới 12% nhưng bán 90n trên 150 ca; đẩy mạnh combo Camera...",
                style={"flex": "1"},
            ),
            html.Button("Lưu quy tắc chung", id="dtt-kn-chung-luu", n_clicks=0, className="btn primary", type="button"),
        ], style={"display": "flex", "gap": "8px", "alignItems": "center"}),
    ], style={"padding": "10px 12px", "background": "#F4F3FF", "border": "1px solid #D9D6FE", "borderRadius": "8px", "marginBottom": "12px"}) if bgd else html.Div(
        "Quy tắc tổng quan do Ban Giám đốc thiết lập. Trưởng phòng có thể dạy kinh nghiệm khu vực ở tab Nhật ký.",
        className="desc", style={"marginBottom": "10px"},
    )
    return [
        html.Div(_tom_tat_chu(), id="dtt-kn-tom-tat", style={"fontSize": "13px", "fontWeight": "600", "color": "#344054", "marginBottom": "10px"}),
        day_tong_quan,
        html.Div(id="dtt-kn-chung-tb"),
        html.Div([
            dcc.RadioItems(id="dtt-kn-loc-nhom", options=NHOM_LOC, value=nhom or "", inline=True, className="cp-phong"),
            dcc.Input(id="dtt-kn-loc-tu", type="text", className="inp", value=tu_khoa or "", placeholder="Tìm theo POP, phường hoặc nội dung...", style={"minWidth": "230px"}),
        ], style={"display": "flex", "justifyContent": "space-between", "alignItems": "center", "gap": "10px", "flexWrap": "wrap", "marginBottom": "10px"}),
        html.Div(danh_sach_tri_nho(nhom, tu_khoa), id="dtt-kn-kho-ds", style={"maxHeight": "420px", "overflowY": "auto"}),
    ]


def cua_so_kho() -> html.Div:
    return html.Div([cua_so("dtt-kn-md"), dcc.Store(id="dtt-kn-lam", data=0), dcc.Store(id="dtt-kn-sua-id", data=None)])


def _ds_pham_vi() -> list[dict]:
    """Lựa chọn Phường và POP để dạy AI ở tab Nhật ký."""
    phuong = [{"label": f"Phường · {p['nhan']}", "value": p["nhan"]} for p in danh_muc.ds_phuong()]
    den = db.ngay_cuoi(gio_viet_nam().date())
    pops = [{"label": f"POP · {p}", "value": p} for p in (hs.ds_pop(den) if den else [])]
    return phuong + pops


def khung_day_khu_vuc() -> html.Div:
    """Thẻ dạy AI theo khu vực đặt trong tab Nhật ký."""
    ds_pv = _ds_pham_vi()
    return card([
        html.Div([
            dcc.Dropdown(id="dtt-nk-kn-pv", options=ds_pv, placeholder="Chọn Phường hoặc Mã POP...", style={"minWidth": "240px"}),
            dcc.Input(
                id="dtt-nk-kn-inp", type="text", className="inp",
                placeholder="Ghi nhận thực địa để AI nhớ (vd: khu nhiều nhà trọ, chuộng gói 1 thiết bị, đối thủ đang giảm giá...)",
                style={"flex": "1", "minWidth": "260px"},
            ),
            html.Button("Dạy AI khu này", id="dtt-nk-kn-luu", n_clicks=0, className="btn primary", type="button"),
        ], style={"display": "flex", "gap": "8px", "flexWrap": "wrap", "alignItems": "center", "marginBottom": "8px"}),
        html.Div(id="dtt-nk-kn-tb"),
        html.Div(id="dtt-nk-kn-ds"),
    ], title="Dạy AI theo khu vực", desc="Trưởng phòng ghi lại đặc thù từng phường / POP sau khi đi thực tế. AI sẽ đọc và áp dụng cho toàn bộ Đi thị trường.")


# ------------------------------------------------------------------ callback
def cb_mo_kho(_n):
    if not _n:
        raise PreventUpdate
    return "modal mo", "Kho trí nhớ tích lũy & Dạy tổng quan", noi_dung_kho()


def cb_dong_kho(_d, _n):
    return "modal"


def cb_loc_kho(nhom, tu, _lam, sua_id):
    return danh_sach_tri_nho(nhom or "", tu or "", sua_id=sua_id), _tom_tat_chu()


def cb_luu_chung(_n, txt, lam):
    if not _n or not quyen.la_bgd(current_user):
        raise PreventUpdate
    if not txt or not txt.strip():
        return alert("Nhập nội dung quy tắc tổng quan trước khi lưu.", "warn"), no_update, no_update
    tri_nho_pop.luu_kinh_nghiem("CHUNG", txt.strip(), getattr(current_user, "username", ""), gio_viet_nam())
    return alert("Đã lưu quy tắc tổng quan vào Kho trí nhớ AI.", "ok"), "", (lam or 0) + 1


def cb_luu_khu_vuc(_n, pv, txt, lam):
    if not _n:
        raise PreventUpdate
    if not pv or not txt or not txt.strip():
        return alert("Chọn Phường / POP và nhập nội dung cần dạy AI.", "warn"), no_update, no_update
    tri_nho_pop.luu_kinh_nghiem(pv, txt.strip(), getattr(current_user, "username", ""), gio_viet_nam())
    return alert(f"Đã dạy AI ghi nhớ cho {pv}.", "ok"), "", (lam or 0) + 1


def cb_xoa_tri_nho(_n, lam):
    t = ctx.triggered_id
    if not isinstance(t, dict) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    ok = tri_nho_pop.xoa_kinh_nghiem(int(t["id"]), getattr(current_user, "username", ""), quyen.la_bgd(current_user))
    if not ok:
        raise PreventUpdate
    return (lam or 0) + 1


def cb_sua_chon(_sua, _huy):
    t = ctx.triggered_id
    if not isinstance(t, dict) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    return None if t["type"] == "dtt-kn-sua-huy" else int(t["id"])


def cb_sua_luu(_n, inps, ids, lam):
    t = ctx.triggered_id
    if not isinstance(t, dict) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    kn_id = int(t["id"])
    txt = next((v for v, i in zip(inps or [], ids or []) if i.get("id") == kn_id), "")
    ok = tri_nho_pop.sua_kinh_nghiem(kn_id, txt, getattr(current_user, "username", ""), gio_viet_nam(), quyen.la_bgd(current_user))
    if not ok:
        raise PreventUpdate
    return None, (lam or 0) + 1


def cb_ds_nk(tab, _lam, sua_id):
    if tab != "nk":
        raise PreventUpdate
    return danh_sach_tri_nho(nhom="khu_vuc", toi_da=15, sua_id=sua_id)


def register(app):
    cb = callback_can_quyen(app, "duoc_di_thi_truong")
    cb(Output("dtt-kn-md", "className"), Output("dtt-kn-md-tieu-de", "children"), Output("dtt-kn-md-than", "children"),
       Input("dtt-kn-mo", "n_clicks"), prevent_initial_call=True)(cb_mo_kho)
    cb(Output("dtt-kn-md", "className", allow_duplicate=True),
       Input("dtt-kn-md-dong", "n_clicks"), Input("dtt-kn-md-nen", "n_clicks"), prevent_initial_call=True)(cb_dong_kho)
    cb(Output("dtt-kn-kho-ds", "children"), Output("dtt-kn-tom-tat", "children"),
       Input("dtt-kn-loc-nhom", "value"), Input("dtt-kn-loc-tu", "value"), Input("dtt-kn-lam", "data"), Input("dtt-kn-sua-id", "data"),
       prevent_initial_call=True)(cb_loc_kho)
    cb(Output("dtt-kn-chung-tb", "children"), Output("dtt-kn-chung-inp", "value"), Output("dtt-kn-lam", "data"),
       Input("dtt-kn-chung-luu", "n_clicks"), State("dtt-kn-chung-inp", "value"), State("dtt-kn-lam", "data"),
       prevent_initial_call=True)(cb_luu_chung)
    cb(Output("dtt-nk-kn-tb", "children"), Output("dtt-nk-kn-inp", "value"), Output("dtt-kn-lam", "data", allow_duplicate=True),
       Input("dtt-nk-kn-luu", "n_clicks"), State("dtt-nk-kn-pv", "value"), State("dtt-nk-kn-inp", "value"), State("dtt-kn-lam", "data"),
       prevent_initial_call=True)(cb_luu_khu_vuc)
    cb(Output("dtt-kn-lam", "data", allow_duplicate=True),
       Input({"type": "dtt-kn-xoa", "id": ALL}, "n_clicks"), State("dtt-kn-lam", "data"),
       prevent_initial_call=True)(cb_xoa_tri_nho)
    cb(Output("dtt-kn-sua-id", "data"),
       Input({"type": "dtt-kn-sua", "id": ALL}, "n_clicks"), Input({"type": "dtt-kn-sua-huy", "id": ALL}, "n_clicks"),
       prevent_initial_call=True)(cb_sua_chon)
    cb(Output("dtt-kn-sua-id", "data", allow_duplicate=True), Output("dtt-kn-lam", "data", allow_duplicate=True),
       Input({"type": "dtt-kn-sua-luu", "id": ALL}, "n_clicks"),
       State({"type": "dtt-kn-sua-inp", "id": ALL}, "value"), State({"type": "dtt-kn-sua-inp", "id": ALL}, "id"),
       State("dtt-kn-lam", "data"), prevent_initial_call=True)(cb_sua_luu)
    cb(Output("dtt-nk-kn-ds", "children"), Input("dtt-tab", "value"), Input("dtt-kn-lam", "data"), Input("dtt-kn-sua-id", "data"))(cb_ds_nk)
