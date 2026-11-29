"""Tab "Điểm phường" của trang "Đi thị trường": bảng xếp hạng phường / xã đáng đi, bấm một dòng để xem từng thành phần điểm. Công thức ở `app/thi_truong/diem_phuong.py`."""
from __future__ import annotations

from datetime import date

from dash import Input, Output, html
from dash.exceptions import PreventUpdate

from app.thi_truong import diem_phuong as dp
from app.thoi_gian import gio_viet_nam
from app.ui.components import callback_can_quyen, card, chu_giai, cua_so, pct_vn, so_vn
from app.ui.icons import icon
from app.ui.luoi import LOP, SO, bang


def _so(field: str, ten: str, rong: int, dinh_dang=SO, chu_thich: str = "") -> dict:
    cot = {"field": field, "headerName": ten, "type": "numericColumn", "width": rong, "valueFormatter": dinh_dang}
    return {**cot, "headerName": f"{ten} ⓘ", "headerTooltip": chu_thich, "headerClass": "co-chu-thich"} if chu_thich else cot


PHAN_TRAM = {"function": "params.value == null ? '–' : Number(params.value).toLocaleString('vi-VN', {maximumFractionDigits: 1}) + '%'"}
DOI = {"function": "params.value == null ? '–' : (params.value > 0 ? '+' : '') + Number(params.value).toLocaleString('vi-VN', {maximumFractionDigits: 0}) + '%'"}
COT = [
    {"field": "hang", "headerName": "Hạng", "width": 70, "pinned": "left", "valueFormatter": {"function": "params.value == null ? '–' : params.value"}},
    {"field": "phuong", "headerName": "Phường / xã", "minWidth": 170, "flex": 1, "cellClass": "o-bam", "pinned": "left"},
    {"field": "diem", "headerName": "Điểm", "width": 105, "valueFormatter": {"function": "params.value == null ? 'Ít dữ liệu' : params.value"}},
    _so("d_ngoai", "Bên ngoài bán vào", 125, chu_thich="Tối đa 40.\nTỷ lệ hợp đồng đơn vị ngoài Đà Nẵng, Quảng Nam bán, so với phường cao nhất."),
    _so("d_giam", "Sale mình giảm", 115, chu_thich="Tối đa 30.\n30 ngày gần nhất so 30 ngày trước đó.\nGiảm từ 50% được đủ điểm."),
    _so("d_lau", "Lâu chưa đi", 105, chu_thich="Tối đa 30.\nSố ngày từ lần đi gần nhất chia 30.\nChưa đi lần nào được đủ điểm."),
    _so("so_hd", "HĐ mới 90 ngày", 115),
    _so("ty_le_ngoai", "% bên ngoài bán", 115, PHAN_TRAM),
    _so("minh_moi", "Mình bán 30 ngày", 115),
    _so("minh_truoc", "30 ngày trước đó", 115),
    _so("thay_doi", "Mình tăng / giảm", 115, DOI),
    _so("ty_le_dkol", "% khách đăng ký online", 135, PHAN_TRAM, chu_thich="Chỉ để tham khảo, không cộng vào điểm."),
    {"field": "lan_di", "headerName": "Lần đi gần nhất", "width": 175},
]


def vung() -> list:
    return [
        html.Div(card([html.Div(id="dtt-dp-moc", className="desc dtt-dp-moc"),
                       bang("dtt-dp-bang", COT, cao=520, lop=f"{LOP} luoi-ke", tuy_chon={"rowSelection": {"mode": "singleRow", "checkboxes": False, "enableClickSelection": True}}),
                       html.Div([icon("zoom_in", 14), html.Span("Bấm vào một phường để xem điểm tính ra thế nào")], className="goi-y-bam"),
                       chu_giai("Cách tính điểm", [
                           ("Số liệu", "Hợp đồng Internet tạo mới có CN quản lý DNG_01, DNG_02, bỏ hợp đồng đã huỷ. Không so được với số bán của Báo cáo Tổng."),
                           ("Bên ngoài bán vào (40)", "Tỷ lệ hợp đồng 90 ngày do đơn vị ngoài Đà Nẵng, Quảng Nam bán, chia cho tỷ lệ của phường cao nhất. Khách đăng ký online không tính vào đây."),
                           ("Sale mình giảm (30)", "Hợp đồng do đơn vị Đà Nẵng, Quảng Nam bán, 30 ngày gần nhất so 30 ngày trước đó. Giảm từ 50% được đủ 30, không giảm được 0."),
                           ("Lâu chưa đi (30)", "Số ngày từ lần đi gần nhất chia 30. Chỉ tính ô đã đi nằm trong khu đã đăng ký."),
                           ("Ít dữ liệu", f"Phường có dưới {dp.IT_DU_LIEU} hợp đồng trong 90 ngày thì không chấm."),
                       ])], title="Điểm phường",
                      desc="Gợi ý phường, xã đáng đi. Điểm 0 đến 100, tính bằng công thức cố định. Điểm cao không có nghĩa chắc chắn bán được."), id="dtt-vung-dp", style={"display": "none"}),
        cua_so("dtt-dp-md"),
    ]


def _lan_di_chu(x: dict) -> str:
    if not x["lan_cuoi"]:
        return "Chưa ghi nhận"
    return f"{date.fromisoformat(x['lan_cuoi']):%d/%m} ({', '.join(x['phong_cuoi'])})"


def du_lieu_bang() -> tuple[str, list[dict]]:
    """(dòng ghi mốc ngày, dòng bảng)."""
    kq = dp.bang_diem(gio_viet_nam())
    if not kq or not kq["phuong"]:
        return "Chưa có hợp đồng nào để chấm điểm.", []
    moc = (f"Hợp đồng tạo từ {kq['tu']:%d/%m} đến {kq['den']:%d/%m/%Y} (90 ngày, chưa tính hôm nay). "
           f"Sale mình: {kq['moi_tu']:%d/%m}–{kq['den']:%d/%m} so với {kq['truoc_tu']:%d/%m}–{kq['truoc_den']:%d/%m}.")
    if kq["khong_ro"]:
        moc += f" {so_vn(kq['khong_ro'])} hợp đồng không rõ phường nên không tính."
    if not kq["co_lich_su"]:
        moc += " Chưa có lần đi nào được ghi nhận, nên phường nào cũng được đủ 30 điểm “Lâu chưa đi”."
    cot = {c["field"] for c in COT}
    return moc, [{**{k: v for k, v in x.items() if k in cot}, "lan_di": _lan_di_chu(x)} for x in kq["phuong"]]


def _khoi(ten: str, diem, toi_da: int, *dong) -> html.Div:
    return html.Div([html.H4(f"{ten}: {diem} / {toi_da} điểm" if diem is not None else ten), *[html.P(d) for d in dong if d]], className="dtt-dp-khoi")


def chi_tiet(phuong: str) -> tuple[str, list]:
    """(tiêu đề, nội dung) cửa sổ chi tiết một phường; tính lại ở máy chủ, không tin số gửi từ trình duyệt."""
    kq = dp.bang_diem(gio_viet_nam())
    x = next((p for p in (kq or {}).get("phuong", []) if p["phuong"] == phuong), None)
    if x is None:
        return phuong, [html.Div("Không còn số liệu của phường này.", className="desc")]
    it = x["it_du_lieu"]
    tieu_de = f"{phuong} · " + (f"ít dữ liệu, không chấm (dưới {dp.IT_DU_LIEU} hợp đồng)" if it else f"{x['diem']} / 100 điểm, hạng {x['hang']}")
    don_vi = ", ".join(f"{cn} {so_vn(so)}" for cn, so in x["don_vi_ngoai"])
    doi = ("30 ngày trước đó mình chưa bán hợp đồng nào nên không tính giảm." if x["thay_doi"] is None else
           f"Thay đổi: {'tăng' if x['thay_doi'] > 0 else 'giảm' if x['thay_doi'] < 0 else 'không đổi'}"
           + (f" {so_vn(abs(x['thay_doi']), 1)}%." if x["thay_doi"] else "."))
    lan = ("Chưa có lần đi nào được ghi nhận ở phường này." if not x["lan_cuoi"] else
           f"Lần đi gần nhất: {date.fromisoformat(x['lan_cuoi']):%d/%m/%Y} ({', '.join(x['phong_cuoi'])}), cách {x['so_ngay']} ngày.")
    return tieu_de, [
        _khoi("Bên ngoài bán vào", x["d_ngoai"], dp.TOI_DA["ngoai"],
              f"{so_vn(x['ngoai'])} trong {so_vn(x['so_hd'])} hợp đồng mới 90 ngày ({so_vn(x['ty_le_ngoai'], 1)}%) do đơn vị ngoài Đà Nẵng, Quảng Nam bán.",
              None if it else f"Phường cao nhất là {so_vn(kq['cao_nhat'], 1)}%, được đủ {dp.TOI_DA['ngoai']} điểm.",
              f"Đơn vị ngoài bán nhiều nhất: {don_vi}." if don_vi else None),
        _khoi("Sale mình giảm", x["d_giam"], dp.TOI_DA["giam"],
              f"{kq['moi_tu']:%d/%m}–{kq['den']:%d/%m} mình bán {so_vn(x['minh_moi'])} hợp đồng; {kq['truoc_tu']:%d/%m}–{kq['truoc_den']:%d/%m} bán {so_vn(x['minh_truoc'])}.", doi),
        _khoi("Lâu chưa đi", x["d_lau"], dp.TOI_DA["lau"], lan),
        _khoi("Tham khảo, không cộng điểm", None, 0,
              f"Khách đăng ký online: {so_vn(x['dkol'])} hợp đồng ({pct_vn(x['ty_le_dkol'])}) trong 90 ngày."),
    ]


# ------------------------------------------------------------------ callback
def cb_diem(tab):
    if tab != "dp":
        raise PreventUpdate
    return du_lieu_bang()


def cb_chi_tiet(chon):
    r = (chon or [None])[0]
    if not r or not r.get("phuong"):
        raise PreventUpdate
    tieu_de, than = chi_tiet(r["phuong"])
    return "modal mo", tieu_de, than


def cb_dong(_nut, _nen):
    return "modal", []


def register(app):
    cb = callback_can_quyen(app, "duoc_di_thi_truong")
    cb(Output("dtt-dp-moc", "children"), Output("dtt-dp-bang", "rowData"), Input("dtt-tab", "value"))(cb_diem)
    cb(Output("dtt-dp-md", "className"), Output("dtt-dp-md-tieu-de", "children"), Output("dtt-dp-md-than", "children"),
       Input("dtt-dp-bang", "selectedRows"), prevent_initial_call=True)(cb_chi_tiet)
    cb(Output("dtt-dp-md", "className", allow_duplicate=True), Output("dtt-dp-bang", "selectedRows", allow_duplicate=True),
       Input("dtt-dp-md-dong", "n_clicks"), Input("dtt-dp-md-nen", "n_clicks"), prevent_initial_call=True)(cb_dong)
