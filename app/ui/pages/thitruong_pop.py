"""Khối "POP nên đi trước" ở tab "Đội AI thị trường" của trang "Đi thị trường", chỉ Ban Giám đốc (CEO 09/12/2026: hệ thống phải lọc, phân tích và chỉ ra POP đáng đi, đi để làm gì).
Cách xếp ở `app/thi_truong/pop_uu_tien.py`. Lọc theo khu vực và mục đích, bấm một POP để xem lý do và cụm hộp cáp còn port."""
from __future__ import annotations

from dash import Input, Output, dcc, html
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.thi_truong import pop_uu_tien as pu
from app.thi_truong import quyen
from app.thoi_gian import gio_viet_nam
from app.ui.components import callback_can_quyen, card, chu_giai, field, seg_control, so_vn
from app.ui.icons import icon
from app.ui.luoi import LOP, SO, bang
from app.ui.pages.thitruong_dia_ban import DIEM, DOI, KHU_CHON, PHAN_TRAM, _so
from app.ui.pages.thitruong_de_xuat import _lien_ket_ban_do

MUC_DICH = [("", "Tất cả")] + [(k, pu.TEN_NGAN[k]) for k in pu.THU_TU]
MAU_MUC = {"styleConditions": [{"condition": "params.value == 'Đẩy bán mới'", "style": {"color": "#047857", "fontWeight": 600}},
                               {"condition": "params.value == 'Giữ khách'", "style": {"color": "#B54708", "fontWeight": 600}},
                               {"condition": "params.value == 'Nâng cấp hạ tầng' || params.value == 'Xử lý chất lượng trước'", "style": {"color": "#B42318", "fontWeight": 600}}]}
COT = [{"field": "loai_ten", "headerName": "Đi để làm gì", "width": 185, "pinned": "left", "cellStyle": MAU_MUC},
       {"field": "xep", "headerName": "Hạng", "type": "numericColumn", "width": 78, "pinned": "left", "valueFormatter": DIEM},
       {"field": "pop", "headerName": "POP", "width": 115, "cellClass": "o-bam", "pinned": "left"},
       {"field": "phuong_chinh", "headerName": "Phường chính", "minWidth": 165, "flex": 1}, {"field": "khu_ten", "headerName": "Khu vực", "width": 110},
       _so("diem", "Tiềm năng", 115, DIEM, "Điểm 0 đến 100 của POP: 60 số hợp đồng online so POP dẫn đầu, 25 tỷ lệ online, 15 đà tăng 2 tháng."),
       _so("tao", "HĐ tạo", 90, SO), _so("ty_le", "Tỷ lệ online", 115, PHAN_TRAM), _so("da_tang", "Đà tăng", 95, DOI, "Online của 2 tháng đã khép gần nhất so 2 tháng trước đó."),
       _so("roi_so", "Rời mạng", 105, SO, "Số lượt rời mạng của cả POP trong các tháng có số (file Dịch vụ khách hàng theo POP). Chỉ có Đà Nẵng."),
       _so("port_trong", "Port trống", 105, SO, "Port còn trống của cả POP. Để trống là chưa nạp số port của POP này."),
       {"field": "nang_luc", "headerName": "Năng lực", "width": 140}, {"field": "tin_cay", "headerName": "Độ tin cậy", "width": 130},
       {"field": "cum_chu", "headerName": "Cụm hộp cáp còn port ⓘ", "minWidth": 240, "flex": 1, "tooltipField": "cum_chu", "headerClass": "co-chu-thich",
        "headerTooltip": "Tên hộp cáp trong ô khoảng 200 m còn nhiều port nhất, số trong ngoặc là port còn trống của cụm."},
       {"field": "phong", "headerName": "Phòng bán nhiều (gợi ý phụ)", "width": 190}]


def vung() -> html.Div:
    an = {"display": "none"}
    if not quyen.la_bgd(current_user):
        return html.Div(id="dtt-vung-pp", style=an)
    return html.Div([card([
        html.Div([field("Khu vực", seg_control("dtt-pp-khu", KHU_CHON, "")), field("Đi để làm gì", dcc.Dropdown(id="dtt-pp-loai", options=[{"label": n, "value": v} for v, n in MUC_DICH],
                                                                                                          value="", clearable=False))], className="dtt-hang dtt-loc"),
        html.Div(id="dtt-pp-dem", className="dtt-pp-dem"),
        html.Div(id="dtt-pp-moc", className="desc dtt-dp-moc"),
        dcc.Loading(bang("dtt-pp-bang", COT, cao=420, lop=f"{LOP} luoi-ke", tuy_chon={"rowSelection": {"mode": "singleRow", "checkboxes": False, "enableClickSelection": True}}), type="dot"),
        html.Div([icon("zoom_in", 14), html.Span("Bấm vào một POP để xem vì sao đi và đi đâu trong POP")], className="goi-y-bam"),
        html.Div(id="dtt-pp-ly"),
        chu_giai("Cách xếp POP", [
            ("Mỗi POP một mục đích", "Xét năng lực trước, rồi POP cần gì, rồi mới xếp. Kỹ thuật quá tải: xử lý chất lượng, chưa bán. Cần giữ khách: chăm sóc. Tiềm năng cao: hết port thì đề xuất hạ tầng, còn port thì đẩy bán."),
            ("Cần giữ khách", f"Rời mạng của POP trên 100 hợp đồng đã online trong 6 tháng, từ {pu.GIU_GAP} lần mức giữa của các POP và có từ {pu.GIU_TOI_THIEU} lượt rời mạng. "
                              "Đây là chỉ số để so các POP với nhau, không phải tỷ lệ rời mạng thật (file không có số khách của POP). Hoặc phường chính đang cần giữ khách theo số Dịch vụ khách hàng."),
            ("Phủ thương hiệu", "POP có phường chính ở Đà Nẵng lâu chưa ai đi, số online không tăng, chưa hết port."),
            ("Số theo phường", "Số Dịch vụ khách hàng và lần đi gần nhất chỉ có theo phường, nên POP mượn số của phường chính (phường có nhiều hợp đồng của POP nhất)."),
            ("Phòng đi", "Phòng nào đi POP nào do Ban Giám đốc và trưởng phòng quyết. Cột phòng chỉ là phòng đang bán nhiều nhất ở POP."),
            ("Chưa có tên đường", "Dữ liệu không có tên đường. Nơi cụ thể nhất là cụm hộp cáp còn port.")])],
        title="POP nên đi trước", desc="Máy lọc các POP và nói đi để làm gì, tính bằng công thức cố định, không dùng AI. Ban Giám đốc quyết.")], id="dtt-vung-pp", style=an)


def _chan():
    if not quyen.la_bgd(current_user):
        raise PreventUpdate


def ve_dem(dem: dict, dang: str):
    return [html.Span([html.B(so_vn(dem.get(k, 0))), f" POP {pu.TEN_NGAN[k].lower()}"], className="dtt-pp-the" + (" chon" if k == dang else "")) for k in pu.THU_TU]


def ve_ly_do(r: dict | None):
    if not r:
        return []
    cum = [html.Li(["Quanh hộp ", html.B(c["hop"]), f": {c['so_hop']} hộp, còn {so_vn(c['trong'])} / {so_vn(c['tong'])} port. ", _lien_ket_ban_do(c)]) for c in r["cum"]]
    return html.Div([html.H4(f"{r['loai_ten']}: {r['pop']} ({r['khu_ten']}, phường chính {r['phuong_chinh'] or '–'})"), html.Ul([html.Li(x) for x in r["ly_do"]]),
                     html.Div(f"Việc cần làm: {r['viec']}"),
                     html.Div([html.H5("Đi cụ thể ở đâu"), html.Ul(cum)]) if cum else html.Div("Chưa có hộp cáp còn port của POP này trong dữ liệu, đi theo phường chính.", className="desc"),
                     html.Div(f"Phòng đang bán nhiều nhất ở POP này: {r['phong']} (gợi ý phụ). Độ tin cậy: {r['tin_cay']}.", className="desc")], className="dtt-ly")


def cb_bang(tab, khu, loai):
    if tab != "tv":
        raise PreventUpdate
    _chan()
    kq = pu.bang(gio_viet_nam())
    dong = [r for r in kq["dong"] if (not khu or r["khu"] == khu) and (not loai or r["loai"] == loai)]
    dem = {k: sum(1 for r in kq["dong"] if r["loai"] == k and (not khu or r["khu"] == khu)) for k in pu.THU_TU}
    return ve_dem(dem, loai), kq["moc"] + ("" if kq["dong"] else " Chưa POP nào đạt ngưỡng."), dong, []


def cb_chon(chon):
    _chan()
    return ve_ly_do((chon or [None])[0])


def register(app):
    cb = callback_can_quyen(app, "duoc_di_thi_truong")           # quyền Ban Giám đốc kiểm thêm trong từng hàm
    cb(Output("dtt-pp-dem", "children"), Output("dtt-pp-moc", "children"), Output("dtt-pp-bang", "rowData"), Output("dtt-pp-bang", "selectedRows"),
       Input("dtt-tab", "value"), Input("dtt-pp-khu", "value"), Input("dtt-pp-loai", "value"))(cb_bang)
    cb(Output("dtt-pp-ly", "children"), Input("dtt-pp-bang", "selectedRows"), prevent_initial_call=True)(cb_chon)
