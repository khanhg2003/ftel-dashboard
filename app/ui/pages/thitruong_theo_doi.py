"""Ba tab của trang "Đi thị trường" (tab phân tích ở `thitruong_dia_ban.py`, `thitruong_tu_van.py`): Theo dõi (bản đồ + bảng sale + đo đi trùng), Link cho sale, Cài đặt (BGĐ). Trưởng phòng chỉ xem chi tiết sale phòng mình."""
from __future__ import annotations

import os
from datetime import date, timedelta

from dash import ALL, ClientsideFunction, Input, Output, State, clientside_callback, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask import has_request_context, request
from flask_login import current_user

from app.thi_truong import cai_dat, link, nhac_nhat_ky, quyen, theo_doi
from app.thoi_gian import gio_viet_nam
from app.ui import ngan_nhan_su as nn
from app.ui.components import alert, callback_can_quyen, card, field, kpi, pct_vn
from app.ui.luoi import LOP, SO, bang

PHAM_VI = (("1", "Chỉ ngày đã chọn"), ("7", "7 ngày tới ngày đã chọn"), ("30", "30 ngày tới ngày đã chọn"))
O_SO = (("ngay_do", "Đỏ: phòng khác đi trong (ngày)"), ("ngay_do_chung_cu", "Chung cư đỏ trong (ngày)"), ("ngay_vang", "Vàng tới (ngày)"),
        ("ban_kinh_chung_cu", "Chung cư: tính điểm trong bán kính (m)"),
        ("diem_toi_thieu", "Số điểm để tính ô đã đi"), ("sai_so_toi_da", "Sai số vị trí tối đa (m)"), ("khu_toi_da", "Số khu tối đa mỗi buổi"),
        ("o_toi_da", "Số ô tối đa mỗi buổi"), ("dang_ky_truoc_ngay", "Đăng ký trước tối đa (ngày)"), ("gio_dang_ky", "Hạn đăng ký cho hôm nay (giờ)"), ("gio_tu_nha", "Giờ tự nhả chỗ nếu chưa ghi điểm"))
COT_SALE = [{"field": "phong", "headerName": "Phòng", "width": 90}, {"field": "ho_ten", "headerName": "Sale", "minWidth": 180, "flex": 1},
            {"field": "so_diem", "headerName": "Điểm tính", "type": "numericColumn", "valueFormatter": SO, "width": 105},
            {"field": "quang_duong_km", "headerName": "Quãng đường (km)", "type": "numericColumn", "width": 140},
            {"field": "khong_hop_le", "headerName": "Không tính", "type": "numericColumn", "valueFormatter": SO, "width": 110},
            {"field": "canh_bao", "headerName": "Cảnh báo", "type": "numericColumn", "valueFormatter": SO, "width": 105},
            {"field": "sticker", "headerName": "Dán sticker", "type": "numericColumn", "valueFormatter": SO, "width": 115},
            {"field": "gap_khach", "headerName": "Gặp khách", "type": "numericColumn", "valueFormatter": SO, "width": 110},
            {"field": "tiem_nang", "headerName": "KH tiềm năng", "type": "numericColumn", "valueFormatter": SO, "width": 125},
            {"field": "doi_thu", "headerName": "Thấy đối thủ", "type": "numericColumn", "valueFormatter": SO, "width": 120},
            {"field": "gio_dau", "headerName": "Điểm đầu", "width": 100}, {"field": "gio_cuoi", "headerName": "Điểm cuối", "width": 100}]


def vung(ch: dict) -> list:
    nay = gio_viet_nam().date()
    phong = quyen.phong_cua(current_user)
    theo_doi_tab = html.Div([
        card([html.Div([field("Ngày", dcc.DatePickerSingle(id="dtt-td-ngay", date=nay.isoformat(), display_format="DD/MM/YYYY", first_day_of_week=1, clearable=False)),
                        field("Bản đồ gồm", dcc.Dropdown(id="dtt-td-pham-vi", options=[{"label": b, "value": a} for a, b in PHAM_VI], value="1", clearable=False)),
                        html.Button("Làm mới", id="dtt-td-moi", n_clicks=0, className="btn")], className="dtt-hang dtt-loc"),
              html.Div(id="dtt-td-kpi", className="kpi-row")], title="Theo dõi",
             desc="Đi trùng: trong các lần đi một ô, phần mà phòng khác đã đi ô đó trong mấy ngày trước đó. Chiến dịch chung không tính."),
        card([html.Div(id="dtt-td-chu", className="dtt-chu-giai"), html.Div(id="dtt-map-td", className="dtt-map")], title="Ô đã đi và điểm ghi",
             desc="Ô viền đỏ đậm là ô từ hai phòng trở lên đã đi. Chấm tròn là điểm ghi của sale (chỉ phòng bạn được xem chi tiết)."),
        card([nn.goi_y(), bang("dtt-td-bang", COT_SALE, cao=420, lop=f"{LOP} {nn.lop('mot')}")], title="Sale trong ngày đã chọn",
             desc="Sale có tên trong buổi nhưng chưa ghi điểm vẫn hiện với số 0."),
    ], id="dtt-vung-td", style={"display": "none"})
    link_tab = html.Div(card([field("Phòng", dcc.Dropdown(id="dtt-link-phong", options=phong, value=phong[0] if phong else None, clearable=False)),
                              html.Div(id="dtt-link-tb"), html.Div(id="dtt-link-ds")], title="Link cho sale",
                             desc="Mỗi sale một link, dùng cho mọi buổi. Gửi RIÊNG cho từng người, không gửi vào nhóm chung. Link gắn với điện thoại đầu tiên ghi điểm; "
                                  "sale đổi máy thì bấm Gỡ máy, lộ link thì bấm Cấp link mới. Sale nên mở bằng Chrome hoặc Safari, không mở trong Zalo."), id="dtt-vung-link", style={"display": "none"})
    cd_tab = html.Div(_cai_dat(ch) if quyen.la_bgd(current_user) else [], id="dtt-vung-cd", style={"display": "none"})
    return [theo_doi_tab, link_tab, cd_tab, dcc.Store(id="dtt-link-moi", data=0), dcc.Store(id="dtt-td-bd"), dcc.Store(id="dtt-ve2")]


def _cai_dat(ch: dict) -> html.Div:
    cong_tac = dcc.Checklist(id="dtt-cd-bat", value=[k for k in ("mo", "chan", "nhac") if ch[k]], className="dtt-radio",
                             options=[{"label": " Mở cho trưởng phòng và sale (tắt: chỉ Ban Giám đốc thấy, link sale không ghi được)", "value": "mo"},
                                      {"label": " Bật chặn ô đỏ (tắt: giai đoạn ghi nhận, chỉ cảnh báo)", "value": "chan"},
                                      {"label": " Nhắc ghi nhật ký qua Zalo (18:00 ngày đi, 08:00 hôm sau; quá 2 ngày thì báo Ban Giám đốc)", "value": "nhac"}])
    o_so = html.Div([field(nhan, dcc.Input(id={"type": "dtt-cd-so", "k": k}, type="number", value=ch[k], min=cai_dat.GIOI_HAN[k][0], max=cai_dat.GIOI_HAN[k][1], step=1, className="inp"))
                     for k, nhan in O_SO], className="dtt-luoi-so")
    nhac = html.Div([html.Div(c) for c in nhac_nhat_ky.tinh_trang()], className="desc")
    return card([cong_tac, nhac, o_so, html.Button("Lưu cài đặt", id="dtt-cd-luu", n_clicks=0, className="btn primary"), html.Div(id="dtt-cd-tb")], title="Cài đặt",
                desc="Chỉ Ban Giám đốc chỉnh được. Mốc đã duyệt: đỏ 14 ngày, vàng tới 30 ngày, ô tính đã đi khi đủ 3 điểm.")


def dia_chi_goc() -> str:
    """Địa chỉ công khai của app để ghép link sale (biến APP_URL; không có thì lấy địa chỉ đang mở)."""
    goc = os.environ.get("APP_URL", "").strip()
    if not goc and has_request_context():
        goc = request.host_url
    return goc.rstrip("/")


def ve_link(phong: str) -> list:
    now = gio_viet_nam()
    try:
        ds = link.ds_link(current_user, phong, now.date(), now)
    except link.LoiLink as e:
        return [alert(str(e), "bad")]
    if not ds:
        return [html.Div("Phòng này chưa có sale nào trong danh mục.", className="desc")]
    goc = dia_chi_goc()
    ra = []
    for x in ds:
        url = f"{goc}/thi-truong/s/{x['ma']}"
        may = f"Đã gắn máy lúc {x['may_luc']:%H:%M %d/%m}" if x["may_luc"] else "Chưa gắn máy"
        ra.append(html.Div([
            html.Div([html.B(x["ho_ten"]), html.Div(may, className="desc")], className="dtt-link-ten"),
            dcc.Input(value=url, readOnly=True, className="inp dtt-link-o"),
            dcc.Clipboard(content=url, title="Chép link", className="dtt-chep"),
            html.Button("Gỡ máy", id={"type": "dtt-go", "acc": x["acc_norm"]}, n_clicks=0, className="btn nho", disabled=not x["may_luc"]),
            dcc.ConfirmDialogProvider(html.Button("Cấp link mới", className="btn nho"), id={"type": "dtt-cap", "acc": x["acc_norm"]},
                                      message=f"Cấp link mới cho {x['ho_ten']}? Link cũ sẽ không dùng được nữa."),
        ], className="dtt-link-dong"))
    return ra


def du_lieu_theo_doi(ngay: str, pham_vi: str) -> tuple:
    """(thẻ số, chú giải, dữ liệu bản đồ, dòng bảng sale)."""
    d = date.fromisoformat(ngay[:10])
    now = gio_viet_nam()
    cua_toi = quyen.phong_cua(current_user)
    tuan = theo_doi.chi_so(d - timedelta(days=6), d)
    ngay_do = theo_doi.theo_ngay(d, cua_toi, now)
    ghi = sum(1 for r in ngay_do["sale"] if r["so_diem"])
    the = [kpi("Lần đi ô, 7 ngày tới ngày chọn", str(tuan["so_lan"]), "cả chi nhánh DNG"),
           kpi("Đi trùng, 7 ngày", pct_vn(tuan["pct"]), f"{tuan['so_trung']} / {tuan['so_lan']} lần đi ô", "bad" if tuan["so_trung"] else ""),
           kpi("Ô mới được phủ, 7 ngày", str(tuan["o_moi"]), "trước đó chưa ai đi"),
           kpi("Sale đã ghi điểm trong ngày", f"{ghi} / {len(ngay_do['sale'])}", "phòng bạn được xem")]
    o = theo_doi.o_da_di(d - timedelta(days=int(pham_vi or 1) - 1), d)
    phong = sorted({p for x in o for p in x["phong"]})
    chu = [html.Span([html.I(className=f"dtt-m-p{i % 8}"), p]) for i, p in enumerate(phong)] or [html.Span("Chưa có ô nào đủ điểm trong khoảng này.")]
    bd = {"o": [{**{k: x[k] for k in ("loai", "o", "lat", "lon", "trung")}, "mau": phong.index(x["phong"][-1]) % 8,
                 "nhan": f"{x['ten'] or 'Ô'}: {', '.join(x['phong'])} · lần cuối {x['ngay_cuoi']:%d/%m}"} for x in o],
          "diem": ngay_do["diem"], "tuyen": ngay_do.get("tuyen", [])}
    return the, chu, bd, ngay_do["sale"]


# ------------------------------------------------------------------ callback
VUNG_THEO_TAB = (("cp", ("cp",)), ("xh", ("xh",)), ("tq", ("tq",)), ("dx", ("tv",)), ("db", ("px", "pop")), ("ss", ("ss",)), ("tv", ("tv",)), ("dk", ("dk",)), ("ds", ("dk",)),
                 ("td", ("td",)), ("link", ("link",)), ("nd", ("nd",)), ("cd", ("cd",)), ("nk", ("nk",)), ("dt", ("dt",)), ("ai", ("tv",)), ("so", ("so",)), ("kn", ("kn",)))                  # vùng "dtt-vung-<mã>" hiện ở những tab nào


def cb_tab(tab):
    an = {"display": "none"}
    return tuple({} if tab in cac else an for _, cac in VUNG_THEO_TAB)


def cb_theo_doi(tab, ngay, pham_vi, _n):
    if tab != "td" or not ngay:
        raise PreventUpdate
    return du_lieu_theo_doi(ngay, pham_vi)


def cb_link(tab, phong, _moi):
    if tab != "link" or not phong:
        raise PreventUpdate
    return ve_link(phong)


def cb_doi_may(_go, _cap, moi):
    """Gỡ máy / cấp link mới. Trả (thông báo, lần làm mới)."""
    t = ctx.triggered_id
    if not isinstance(t, dict) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    try:
        link.doi_may(current_user, t["acc"], cap_moi=t["type"] == "dtt-cap")
    except link.LoiLink as e:
        return alert(str(e), "bad"), no_update
    return alert("Đã cấp link mới, gửi lại cho sale." if t["type"] == "dtt-cap" else "Đã gỡ máy. Máy kế tiếp ghi điểm sẽ được gắn.", "ok"), (moi or 0) + 1


def cb_luu_cai_dat(n, bat, gia_tri, ids):
    if not n:
        raise PreventUpdate
    if not quyen.la_bgd(current_user):
        raise PreventUpdate
    moi = {**{k: k in (bat or []) for k in ("mo", "chan", "nhac")}, **{i["k"]: v for i, v in zip(ids, gia_tri)}}
    try:
        ch = cai_dat.luu(moi, current_user.username)
    except ValueError as e:
        return alert(str(e), "bad"), no_update
    from app.ui.pages.thitruong import _che_do
    return alert("Đã lưu cài đặt.", "ok"), _che_do(ch)


def register(app):
    cb = callback_can_quyen(app, "duoc_di_thi_truong")
    cb(*[Output(f"dtt-vung-{v}", "style") for v, _ in VUNG_THEO_TAB], Input("dtt-tab", "value"))(cb_tab)
    cb(Output("dtt-td-kpi", "children"), Output("dtt-td-chu", "children"), Output("dtt-td-bd", "data"), Output("dtt-td-bang", "rowData"),
       Input("dtt-tab", "value"), Input("dtt-td-ngay", "date"), Input("dtt-td-pham-vi", "value"), Input("dtt-td-moi", "n_clicks"))(cb_theo_doi)
    cb(Output("dtt-link-ds", "children"), Input("dtt-tab", "value"), Input("dtt-link-phong", "value"), Input("dtt-link-moi", "data"))(cb_link)
    cb(Output("dtt-link-tb", "children"), Output("dtt-link-moi", "data"), Input({"type": "dtt-go", "acc": ALL}, "n_clicks"),
       Input({"type": "dtt-cap", "acc": ALL}, "submit_n_clicks"), State("dtt-link-moi", "data"), prevent_initial_call=True)(cb_doi_may)
    callback_can_quyen(app, "duoc_cau_hinh")(Output("dtt-cd-tb", "children"), Output("dtt-che-do", "children"), Input("dtt-cd-luu", "n_clicks"), State("dtt-cd-bat", "value"),
                                             State({"type": "dtt-cd-so", "k": ALL}, "value"), State({"type": "dtt-cd-so", "k": ALL}, "id"), prevent_initial_call=True)(cb_luu_cai_dat)
    clientside_callback(ClientsideFunction(namespace="dtt", function_name="veTheoDoi"), Output("dtt-ve2", "data"), Input("dtt-td-bd", "data"), Input("dtt-tab", "value"))
