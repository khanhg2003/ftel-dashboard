"""Tab "Nguồn dữ liệu" của trang "Đi thị trường", chỉ Ban Giám đốc: tình trạng từng nguồn, nạp báo cáo Kỹ thuật, port hạ tầng và rời mạng theo POP, lịch sử nạp và gỡ.
Đọc file ở `app/thi_truong/doc_nguon.py`, lưu và xét năng lực ở `nang_luc.py`. Rời mạng theo POP ở `roi_pop.py`. File Báo cáo DVKH nạp ở khối DVKH, file Internet ở mục Nạp dữ liệu."""
from __future__ import annotations

import base64
from datetime import date

from dash import Input, Output, State, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.thi_truong import doc_nguon, ha_tang, nang_luc, nguon, quyen, roi_pop
from app.thoi_gian import gio_viet_nam
from app.ui.components import alert, callback_can_quyen, card, field
from app.ui.icons import icon
from app.ui.luoi import SO, bang

TOI_DA_BYTE = 40 * 1024 * 1024
COT_NGUON = [{"field": "nguon", "headerName": "Nguồn", "minWidth": 260, "flex": 1}, {"field": "trang_thai", "headerName": "Tình trạng", "width": 175},
             {"field": "den", "headerName": "Số tới ngày", "width": 125}, {"field": "ghi_chu", "headerName": "Ghi chú", "minWidth": 320, "flex": 2, "tooltipField": "ghi_chu"}]
COT_NAP = [{"field": "luc", "headerName": "Nạp lúc", "width": 140}, {"field": "loai", "headerName": "Loại", "width": 200},
           {"field": "ten_file", "headerName": "Tên file", "minWidth": 220, "flex": 1, "tooltipField": "ten_file"}, {"field": "ky", "headerName": "Số liệu", "width": 175},
           {"field": "so_dong", "headerName": "Số dòng", "type": "numericColumn", "width": 105, "valueFormatter": SO},
           {"field": "so_khop", "headerName": "Ghép được địa bàn", "type": "numericColumn", "width": 160, "valueFormatter": SO}, {"field": "nap_boi", "headerName": "Người nạp", "width": 120}]


def _nut_tai(id_: str, chu: str, nhieu: bool, loai_file: str = ".xlsx,.csv") -> dcc.Upload:
    return dcc.Upload(id=id_, multiple=nhieu, accept=loai_file, children=html.Button([icon("upload", 15), html.Span(chu)], className="btn", type="button"))


def _khung_dong_bo() -> html.Div:
    from app.ui.pages.thitruong_theo_doi import dia_chi_goc
    goc = dia_chi_goc() or "https://ftel-dng.duckdns.org"
    api = f"{goc.rstrip('/')}/api/thi-truong/dong-bo-ha-tang"
    token = ha_tang.tao_ma_dong_bo(getattr(current_user, "username", ""))
    ma_bm = ha_tang.ma_js_dong_bo(goc, token)
    return html.Div([
        html.Div("Đồng bộ 1 nút ngay trên App (lấy cả Đà Nẵng 1 + Đà Nẵng 2 từ map.fpt.net)", style={"fontSize": "12.5px", "fontWeight": "700", "color": "#175CD3", "marginBottom": "6px"}),
        html.Div([
            html.Button("⚡ Đồng bộ ngay từ map.fpt.net", id="dtt-nd-sync-now", n_clicks=0, className="btn primary", type="button",
                        **{"data-api": api, "data-token": token}),
            html.A("Tải tiện ích cầu nối (.zip)", href="/api/thi-truong/tai-tien-ich-map", target="_blank", className="btn"),
        ], style={"display": "flex", "flexWrap": "wrap", "gap": "8px", "alignItems": "center", "marginBottom": "6px"}),
        html.Div(id="dtt-nd-sync-tb", style={"marginBottom": "6px"}),
        html.Div(
            "Cài cầu nối 1 lần (10 giây): Tải file .zip → giải nén → mở Chrome gõ chrome://extensions → bật 'Chế độ cho nhà phát triển' → bấm 'Tải tiện ích đã giải nén' chọn thư mục vừa giải nén. "
            "Từ sau chỉ cần mở máy (đã đăng nhập http://map.fpt.net) và bấm nút xanh phía trên là tự đồng bộ.",
            className="desc",
        ),
        html.Details([
            html.Summary("Hoặc dùng dấu trang Chrome (nếu không muốn cài tiện ích)", style={"cursor": "pointer", "fontSize": "11.5px", "color": "#475467", "marginTop": "4px"}),
            html.Div([
                dcc.Clipboard(content=ma_bm, title="Chép mã đồng bộ", className="dtt-chep"),
                html.Span("Chép mã dấu trang: Ctrl+Shift+O → thêm dấu trang dán vào URL, khi ở http://map.fpt.net bấm 1 cái.", className="desc"),
            ], style={"display": "flex", "alignItems": "center", "gap": "8px", "marginTop": "4px"}),
        ]),
    ], style={"marginTop": "10px", "padding": "10px 12px", "background": "#F5FAFF", "border": "1px solid #B2DDFF", "borderRadius": "8px"})


def vung() -> html.Div:
    an = {"display": "none"}
    if not quyen.la_bgd(current_user):
        return html.Div(id="dtt-vung-nd", style=an)
    nay = gio_viet_nam().date()
    return html.Div([
        card(bang("dtt-nd-bang", COT_NGUON), title="Nguồn dữ liệu", desc="Bức tranh địa bàn đang dùng nguồn nào, số tới ngày nào, còn thiếu gì."),
        html.Div([
            card([_nut_tai("dtt-nd-kt", "Chọn file Kỹ thuật (chọn được nhiều file)", True),
                  html.Div("Báo cáo xuất từ hệ thống: tồn triển khai, triển khai đúng hẹn, checklist lặp, checklist sau triển khai. "
                           "App không đọc tên, số điện thoại hay ghi chú của khách.", className="desc")], title="Nạp báo cáo Kỹ thuật"),
            card([html.Div([field("Ngày chốt (khi file không có cột ngày)", dcc.DatePickerSingle(id="dtt-nd-ngay", date=nay.isoformat(), display_format="DD/MM/YYYY", first_day_of_week=1)),
                            _nut_tai("dtt-nd-port", "Chọn file .har hoặc bảng port", False, ".har,.xlsx,.csv"),
                            html.Button("Tải file mẫu", id="dtt-nd-mau", n_clicks=0, className="btn")], className="dtt-hang"),
                  html.Div("File .har xuất từ map.fpt.net (bản sanitized): app chỉ lấy hộp cáp, số port và vị trí, không lưu file. Mỗi chi nhánh giữ bản mới nhất. "
                           "Bảng port nạp tay: mỗi dòng một POP hoặc tập điểm với tổng port, đã dùng, còn trống.", className="desc"),
                  _khung_dong_bo(),
                  dcc.Download(id="dtt-nd-tai")], title="Nạp port hạ tầng"),
        ], className="dtt-doi"),
        card([_nut_tai("dtt-nd-roi", "Chọn file rời mạng theo POP (.xlsx hoặc .csv)", False, ".xlsx,.csv"),
              html.Div("File Excel hoặc CSV tổng hợp của khối Dịch vụ khách hàng, gồm bảng đếm theo POP và tháng và bảng đếm theo POP và lý do "
                       "(nếu file gốc >10MB, chỉ cần lưu riêng sheet tổng hợp sang .csv hoặc .xlsx là nạp được ngay). "
                       "Tên file ghi năm của số liệu. Nạp lại thì thay toàn bộ số của năm đó. Ban Giám đốc và trưởng phòng xem ở tab Phân tích POP.", className="desc")], title="Nạp rời mạng theo POP"),
        dcc.Loading(html.Div(id="dtt-nd-tb"), type="dot"),
        card([bang("dtt-nd-ls", COT_NAP, cao=300, tuy_chon={"rowSelection": {"mode": "singleRow", "checkboxes": False, "enableClickSelection": True}}),
              html.Button("Gỡ lần nạp đã chọn", id="dtt-nd-go", n_clicks=0, className="btn"),
              dcc.ConfirmDialog(id="dtt-nd-hoi", message="Gỡ lần nạp này? Số liệu của lần nạp đó bị xoá khỏi phân tích địa bàn.")], title="Lịch sử nạp"),
        dcc.Store(id="dtt-nd-moi", data=0),
    ], id="dtt-vung-nd", style=an)


def _giai_ma(noi_dung: str) -> bytes:
    du_lieu = base64.b64decode(noi_dung.split(",", 1)[1])
    if len(du_lieu) > TOI_DA_BYTE:
        raise doc_nguon.LoiNguon("File lớn hơn 40 MB.")
    return du_lieu


def nap_ky_thuat(noi_dung: list, ten: list) -> list:
    """Nạp lần lượt từng file; file lỗi không chặn file khác."""
    ra = []
    for c, t in zip(noi_dung, ten):
        try:
            ra.append(alert(nang_luc.luu_ky_thuat(_giai_ma(c), t, current_user.username, gio_viet_nam()), "ok"))
        except doc_nguon.LoiNguon as e:
            ra.append(alert(f"{t}: {e}", "bad"))
    return ra


def nap_port(noi_dung: str, ten: str, ngay: str):
    try:
        nay = gio_viet_nam()
        if str(ten).lower().endswith(".har"):
            return alert(ha_tang.luu(_giai_ma(noi_dung), ten, current_user.username, nay), "ok")
        return alert(nang_luc.luu_port(_giai_ma(noi_dung), ten, date.fromisoformat((ngay or nay.date().isoformat())[:10]), current_user.username, nay), "ok")
    except doc_nguon.LoiNguon as e:
        return alert(f"{ten}: {e}", "bad")


def nap_roi_pop(noi_dung: str, ten: str):
    try:
        return alert(roi_pop.luu(_giai_ma(noi_dung), ten, current_user.username, gio_viet_nam()), "ok")
    except doc_nguon.LoiNguon as e:
        return alert(f"{ten}: {e}", "bad")


def lich_su() -> list[dict]:
    ten = {**doc_nguon.TEN_LOAI, "port": "Port hạ tầng", "ha_tang": "Hạ tầng map.fpt.net", roi_pop.LOAI_NAP: "Rời mạng theo POP"}
    ra = []
    for r in nang_luc.lich_su_nap():
        tu, den = (f"{date.fromisoformat(str(r[k])[:10]):%d/%m/%Y}" for k in ("tu", "den"))
        ra.append({**{k: r[k] for k in ("id", "ten_file", "nap_boi", "so_dong", "so_khop")}, "loai": ten.get(r["loai"], r["loai"]),
                   "luc": f"{str(r['nap_luc'])[8:10]}/{str(r['nap_luc'])[5:7]} {str(r['nap_luc'])[11:16]}", "ky": den if tu == den else f"{tu[:5]} đến {den}"})
    return ra


# ------------------------------------------------------------------ callback (chỉ Ban Giám đốc)
def _chan():
    if not quyen.la_bgd(current_user):
        raise PreventUpdate


def cb_bang(tab, _moi):
    if tab != "nd":
        raise PreventUpdate
    _chan()
    return nguon.nguon(gio_viet_nam().date()), lich_su(), []


def cb_nap_kt(noi_dung, ten, moi):
    _chan()
    if not noi_dung:
        raise PreventUpdate
    return nap_ky_thuat(noi_dung, ten), (moi or 0) + 1, None


def cb_nap_port(noi_dung, ten, ngay, moi):
    _chan()
    if not noi_dung:
        raise PreventUpdate
    return nap_port(noi_dung, ten, ngay), (moi or 0) + 1, None


def cb_nap_roi(noi_dung, ten, moi):
    _chan()
    if not noi_dung:
        raise PreventUpdate
    return nap_roi_pop(noi_dung, ten), (moi or 0) + 1, None


def cb_mau(n):
    _chan()
    if not n:
        raise PreventUpdate
    return dcc.send_bytes(doc_nguon.MAU_PORT.encode("utf-8-sig"), "mau_port_ha_tang.csv")


def cb_hoi(n, chon):
    _chan()
    if not n:
        raise PreventUpdate
    if not chon:
        return False, alert("Chọn một dòng trong lịch sử nạp trước.", "warn")
    return True, no_update


def cb_go(xn, chon, moi):
    _chan()
    if not xn or not chon or not chon[0].get("id"):
        raise PreventUpdate
    return alert(nang_luc.go_lan_nap(chon[0]["id"], current_user.username), "ok"), (moi or 0) + 1


def register(app):
    cb = callback_can_quyen(app, "duoc_di_thi_truong")
    cb(Output("dtt-nd-bang", "rowData"), Output("dtt-nd-ls", "rowData"), Output("dtt-nd-ls", "selectedRows"), Input("dtt-tab", "value"), Input("dtt-nd-moi", "data"))(cb_bang)
    dang = [(Output("dtt-nd-go", "disabled"), True, False)]
    cb(Output("dtt-nd-tb", "children"), Output("dtt-nd-moi", "data"), Output("dtt-nd-kt", "contents"),
       Input("dtt-nd-kt", "contents"), State("dtt-nd-kt", "filename"), State("dtt-nd-moi", "data"), prevent_initial_call=True, running=dang)(cb_nap_kt)
    cb(Output("dtt-nd-tb", "children", allow_duplicate=True), Output("dtt-nd-moi", "data", allow_duplicate=True), Output("dtt-nd-port", "contents"),
       Input("dtt-nd-port", "contents"), State("dtt-nd-port", "filename"), State("dtt-nd-ngay", "date"), State("dtt-nd-moi", "data"), prevent_initial_call=True, running=dang)(cb_nap_port)
    cb(Output("dtt-nd-tb", "children", allow_duplicate=True), Output("dtt-nd-moi", "data", allow_duplicate=True), Output("dtt-nd-roi", "contents"),
       Input("dtt-nd-roi", "contents"), State("dtt-nd-roi", "filename"), State("dtt-nd-moi", "data"), prevent_initial_call=True, running=dang)(cb_nap_roi)
    cb(Output("dtt-nd-tai", "data"), Input("dtt-nd-mau", "n_clicks"), prevent_initial_call=True)(cb_mau)
    cb(Output("dtt-nd-hoi", "displayed"), Output("dtt-nd-tb", "children", allow_duplicate=True), Input("dtt-nd-go", "n_clicks"), State("dtt-nd-ls", "selectedRows"), prevent_initial_call=True)(cb_hoi)
    cb(Output("dtt-nd-tb", "children", allow_duplicate=True), Output("dtt-nd-moi", "data", allow_duplicate=True),
       Input("dtt-nd-hoi", "submit_n_clicks"), State("dtt-nd-ls", "selectedRows"), State("dtt-nd-moi", "data"), prevent_initial_call=True)(cb_go)
