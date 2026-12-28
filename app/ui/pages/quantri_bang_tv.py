"""Tab "Bảng TV" ở Quản trị: lấy link chiếu bảng thi đua lên TV (chỉ xem, không đăng nhập) và cấp link mới khi bị lộ."""
from __future__ import annotations

import os

from dash import Input, Output, dcc, html, no_update
from flask import request
from flask_login import current_user

from app import bang_tv
from app.ui.components import alert, callback_can_quyen, card, ghi_chu
from app.ui.icons import icon

AN = {"display": "none"}


def _dia_chi(ma: str) -> str:
    goc = os.getenv("APP_URL", "").strip() or request.host_url
    return f"{goc.rstrip('/')}/tv/{ma}"


def pane(tab: str):
    return html.Div(id="tvq-pane", style={} if tab == "bangtv" else AN, children=[
        dcc.ConfirmDialog(id="tvq-xacnhan", message="Cấp link mới? TV đang mở link cũ sẽ ngừng nhận số, phải mở lại bằng link mới."),
        card([
            html.Div(id="tvq-msg"),
            html.Div([
                dcc.Input(id="tvq-link", type="text", readOnly=True, className="inp", style={"flex": "1", "minWidth": "260px"}),
                dcc.Clipboard(target_id="tvq-link", title="Chép link", style={"fontSize": "20px", "cursor": "pointer"}),
                html.A([icon("chart", 14), html.Span("Mở bảng")], id="tvq-mo", target="_blank", className="btn primary"),
                html.Button([icon("refresh", 14), html.Span("Cấp link mới")], id="tvq-moi", className="btn"),
            ], className="toolbar"),
            ghi_chu("Mở link trên trình duyệt của TV rồi bấm chuột (hoặc phím F) để phóng toàn màn hình. "
                    "Một màn hình gồm ba bảng: 8 phòng, top 10 trên 12 tháng, top 10 từ 12 tháng trở xuống. Số tự nạp mới mỗi 2 phút. "
                    "TV chạy giật thì thêm ?nhe=1 vào cuối link. "
                    "Ai có link đều xem được tên và số của nhân viên, không cần đăng nhập: chỉ mở trên TV của văn phòng. "
                    "Lộ link thì bấm Cấp link mới.", nhan="Cách dùng", style={"marginTop": "12px"}),
        ], title="Bảng xếp hạng thi đua trên TV"),
    ])


def register(app):
    cb = callback_can_quyen(app, "duoc_cau_hinh")

    @cb(Output("tvq-pane", "style"), Input("qt-tab", "value"), prevent_initial_call=True)
    def _hien_tab(tab):
        return {} if tab == "bangtv" else AN

    @cb(Output("tvq-link", "value"), Output("tvq-mo", "href"), Input("qt-tab", "value"))
    def _nap(tab):
        if tab != "bangtv":
            return no_update, no_update
        url = _dia_chi(bang_tv.ma_link())
        return url, url

    @cb(Output("tvq-xacnhan", "displayed"), Input("tvq-moi", "n_clicks"), prevent_initial_call=True)
    def _hoi(n):
        return bool(n)

    @cb(Output("tvq-link", "value", allow_duplicate=True), Output("tvq-mo", "href", allow_duplicate=True), Output("tvq-msg", "children"),
        Input("tvq-xacnhan", "submit_n_clicks"), prevent_initial_call=True)
    def _cap_moi(n):
        if not n:
            return no_update, no_update, no_update
        url = _dia_chi(bang_tv.cap_link_moi(current_user.username))
        return url, url, alert("Đã cấp link mới. Link cũ không còn dùng được.", "ok")
