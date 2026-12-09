"""Khối "Đề xuất theo luật cố định" ở tab "Đội AI thị trường" (dưới màn hình đội AI, trên Tư vấn triển khai) của trang "Đi thị trường", chỉ Ban Giám đốc: đề xuất ghép từ Kinh doanh, Dịch vụ khách hàng, Kỹ thuật và port, quyết "Đồng ý / Không làm",
rồi xem hiệu quả. Cách chọn và cách đo ở `app/thi_truong/de_xuat.py`."""
from __future__ import annotations

from datetime import date, timedelta

from dash import Input, Output, State, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.thi_truong import cai_dat, de_xuat, quyen
from app.thi_truong import dia_ban as db
from app.thoi_gian import gio_viet_nam
from app.ui.components import alert, callback_can_quyen, card, chu_giai, field, pct_vn, so_vn
from app.ui.icons import icon
from app.ui.luoi import LOP, bang

# chuyến có Sale đi thì mới mang sang Đăng ký buổi đi
CO_SALE = ("ban_moi", "thuong_hieu", "giu_khach")
VIEC_NGOAI = {"chat_luong": "Chuyến này của Kỹ thuật và Dịch vụ khách hàng, không đăng ký trên bản đồ của Sale.",
              "ha_tang": "Việc cần làm là gửi đề xuất đầu tư hạ tầng (mục Soạn email có sẵn mẫu), không phải đi bán."}
COT = [{"field": "loai_ten", "headerName": "Loại chuyến", "minWidth": 225, "flex": 1, "cellClass": "o-bam", "pinned": "left", "tooltipField": "loai_ten"},
       {"field": "phuong_nhan", "headerName": "Phường / xã", "minWidth": 165, "flex": 1},
       {"field": "diem_den_chu", "headerName": "POP nên đi trước ⓘ", "minWidth": 300, "flex": 1, "tooltipField": "diem_den_chu", "headerClass": "co-chu-thich",
        "headerTooltip": "Các POP của phường, xếp theo loại chuyến.\nSố trong ngoặc: hợp đồng tạo của chính phường đó trong 6 tháng.\nBấm dòng để xem cụm hộp cáp còn port."},
       {"field": "quyet", "headerName": "Quyết định", "width": 120,
        "cellStyle": {"styleConditions": [{"condition": "params.value == 'Đồng ý'", "style": {"color": "#047857", "fontWeight": 600}},
                                          {"condition": "params.value == 'Chờ quyết'", "style": {"color": "#b45309"}}]}},
       {"field": "tin_cay", "headerName": "Độ tin cậy", "width": 130}, {"field": "phong_ten", "headerName": "Phòng bán nhiều nhất", "width": 175},
       {"field": "ai_di", "headerName": "Ai đi", "minWidth": 230, "flex": 1, "tooltipField": "ai_di"}, {"field": "khu_ten", "headerName": "Khu vực", "width": 115}]
COT_HQ = [{"field": "tuan", "headerName": "Tuần từ", "width": 90}, {"field": "loai_ten", "headerName": "Loại chuyến", "width": 215, "tooltipField": "loai_ten"},
          {"field": "phuong_nhan", "headerName": "Phường / xã", "width": 165}, {"field": "quyet", "headerName": "Quyết định", "width": 115},
          {"field": "danh_gia", "headerName": "Đánh giá", "width": 185, "tooltipField": "danh_gia",
           "cellStyle": {"styleConditions": [{"condition": "params.value == 'Tốt hơn mức chung' || params.value == 'Tốt lên'", "style": {"color": "#047857", "fontWeight": 600}},
                                             {"condition": "params.value == 'Kém mức chung' || params.value == 'Xấu đi'", "style": {"color": "#b91c1c", "fontWeight": 600}}]}},
          {"field": "da_di", "headerName": "Đã đi chưa", "width": 210, "tooltipField": "da_di"},
          {"field": "ket_qua", "headerName": "Số thay đổi", "minWidth": 340, "flex": 1, "tooltipField": "ket_qua"},
          {"field": "ghi_chu", "headerName": "Ghi chú", "width": 200, "tooltipField": "ghi_chu"}, {"field": "nguoi", "headerName": "Người quyết", "width": 125}]


def _chu_giai():
    c = de_xuat.cai()
    return chu_giai("Cách xếp đề xuất", [
        ("Thứ tự xét", "Năng lực triển khai trước, rồi khu đó cần gì, rồi mới xếp ưu tiên. Không cộng mọi thứ vào một điểm. Mỗi phường nhiều nhất một loại chuyến."),
        ("Chưa đẩy bán", f"Kỹ thuật đang quá tải mà phường cần giữ khách hoặc tiềm năng từ {c['tiem_nang_chat_luong']} điểm: xử lý chất lượng trước."),
        ("Giữ khách", "Phường có điểm Cần giữ cao: Dịch vụ khách hàng đi cùng Sale."),
        ("Bán mới, hạ tầng", f"Tiềm năng từ {c['tiem_nang']} điểm: còn port thì đẩy bán mới, hết port thì đề xuất nâng cấp."),
        ("Thương hiệu", f"Phường Đà Nẵng từ {c['lau_ngay']} ngày chưa ai đi và số online không tăng."),
        ("Đi cụ thể ở đâu", "Trong mỗi phường, máy chỉ POP nên đi trước (bán: POP nhiều hợp đồng còn port; giữ khách: POP rời mạng nhiều; hạ tầng: POP hết port) "
                            "và cụm hộp cáp còn port. Chưa có tên đường trong dữ liệu."),
        ("Số lượng", f"Mỗi loại nhiều nhất {c['so_moi_loai']} phường một tuần."),
        ("Đo hiệu quả", f"Chuyến bán và thương hiệu: hợp đồng tạo {c['do_sau_ngay']} ngày sau ngày quyết so {c['do_sau_ngay']} ngày trước, đối chiếu cả tỉnh. "
                        "Lệch dưới " + str(c["chenh_dang_ke"]) + " điểm phần trăm coi như mức chung. Chuyến khác chờ file mới của khối liên quan."),
        ("Đọc cho đúng", "Tốt hơn mức chung chưa chắc là nhờ chuyến đi: còn có khuyến mãi, mùa vụ, đối thủ."),
    ])


def vung() -> html.Div:
    an = {"display": "none"}
    if not quyen.la_bgd(current_user):
        return html.Div(id="dtt-vung-dx", style=an)
    return html.Div([
        card([html.Div(id="dtt-dx-moc", className="desc dtt-dp-moc"),
              dcc.Loading(bang("dtt-dx-bang", COT, cao=420, lop=f"{LOP} luoi-ke", tuy_chon={"rowSelection": {"mode": "singleRow", "checkboxes": False, "enableClickSelection": True}}),
                          type="dot"),
              html.Div([icon("zoom_in", 14), html.Span("Bấm vào một dòng để xem lý do và quyết")], className="goi-y-bam"),
              dcc.Store(id="dtt-dx-chon"), dcc.Store(id="dtt-dx-moi", data=0),
              html.Div(id="dtt-dx-ly"),
              html.Div([field("Ghi chú của Ban Giám đốc (không bắt buộc)", dcc.Input(id="dtt-dx-ghi", type="text", className="inp", maxLength=300, value="")),
                        html.Div([html.Button("Đồng ý", id="dtt-dx-dong", n_clicks=0, className="btn primary"),
                                  html.Button("Không làm", id="dtt-dx-bo", n_clicks=0, className="btn"),
                                  html.Button("Mang sang Đăng ký buổi đi", id="dtt-dx-mang", n_clicks=0, className="btn", style=an)], className="dtt-hang")],
                       id="dtt-dx-nut", style=an),
              html.Div(id="dtt-dx-tb"),
              _chu_giai()],
             title="Đề xuất theo luật cố định", desc="Không dùng AI. Máy xếp từ số của các khối, Ban Giám đốc quyết. Chỗ thiếu số được ghi rõ ở cột Độ tin cậy."),
        card([html.Div("Chưa có quyết định nào.", id="dtt-dx-hq-trong", className="desc"),
              html.Div(bang("dtt-dx-hq", COT_HQ, cao=320, lop=f"{LOP} luoi-ke"), id="dtt-dx-hq-khung", style=an)], title="Đã quyết và hiệu quả"),
    ], id="dtt-vung-dx", style=an)


def _lien_ket_ban_do(c: dict):
    return html.A(f"{c['lat']:.5f}, {c['lon']:.5f}", href=f"https://www.google.com/maps?q={c['lat']},{c['lon']}", target="_blank", rel="noopener noreferrer")


def ve_diem_den(r: dict):
    """Khối "Đi cụ thể ở đâu": từng POP của phường kèm cụm hộp cáp còn nhiều port. Dữ liệu không có tên đường nên chỉ chỉ tới hộp cáp."""
    ds = r.get("diem_den") or []
    if not ds:
        return html.Div("Chưa đủ căn cứ để chỉ POP cụ thể trong phường này (POP nào cũng ít hợp đồng, hoặc đều hết port / quá tải). Đi theo cả phường.", className="desc")
    khoi = []
    for d in ds:
        port = d.get("port")
        dong = [f"{d['tao']} hợp đồng tạo trong phường", f"tỷ lệ online {pct_vn(d['ty_le'])}" if d.get("ty_le") is not None else None,
                None if d.get("da_tang") is None else f"online 2 tháng gần nhất {'tăng' if d['da_tang'] >= 0 else 'giảm'} {pct_vn(abs(d['da_tang']))}",
                None if d.get("roi_so") is None else f"{so_vn(d['roi_so'])} lượt rời mạng (cả POP)",
                f"port còn {so_vn(port['trong'])} / {so_vn(port['tong'])} (cả POP)" if port else "chưa có số port", d.get("nang_luc")]
        cum = [html.Li(["Quanh hộp ", html.B(c["hop"]), f": {c['so_hop']} hộp, còn {so_vn(c['trong'])} / {so_vn(c['tong'])} port. ", _lien_ket_ban_do(c)]) for c in d.get("cum") or []]
        khoi.append(html.Div([html.B(d["pop"]), html.Span(" · " + "; ".join(x for x in dong if x)), html.Div(d["luu_y"], className="desc") if d.get("luu_y") else None,
                              html.Ul(cum) if cum else html.Div("Chưa có hộp cáp còn port nằm trong ranh phường này.", className="desc")], className="dtt-diem-den"))
    return html.Div([html.H5("Đi cụ thể ở đâu"), html.Div("Dữ liệu chưa có tên đường. Nơi cụ thể nhất là cụm hộp cáp (ô khoảng 200 m); khách thật nằm quanh các hộp này.", className="desc"), *khoi])


def ve_ly_do(r: dict | None):
    if not r:
        return []
    return html.Div([html.H4(f"{r['loai_ten']}: {r['phuong_nhan']} ({r['khu_ten']})"), html.Ul([html.Li(x) for x in r["ly_do"]]), ve_diem_den(r),
                     html.Div(f"Mục tiêu và cách đo: {r['muc_tieu']}"), html.Div(f"Người đi: {r['ai_di']}. Phòng bán nhiều nhất ở đây: {r['phong_ten']}.", className="desc"),
                     html.Div(VIEC_NGOAI[r["loai"]], className="desc") if r["loai"] in VIEC_NGOAI else None], className="dtt-ly")


def goi_mang(r: dict, ch: dict) -> tuple[dict | None, str]:
    """Điền form Đăng ký từ một đề xuất, ngày gợi ý là ngày mai (hoặc hôm nay nếu không đăng ký trước được)."""
    from app.ui.pages import thitruong_tu_van
    nay = gio_viet_nam().date()
    ngay: date = nay + timedelta(days=min(1, ch["dang_ky_truoc_ngay"]))
    pop = (r.get("diem_den") or [{}])[0].get("pop", "")
    return thitruong_tu_van.mang_sang({"phong": r["phong"], "khu": db.TEN_KHU[r["khu"]], "ngay": ngay.isoformat(), "ngay_hien": f"{ngay:%d/%m}", "pop": pop,
                                       "phuong": r["phuong"], "ten": f"{r['loai_ten']} - {r['phuong_nhan']}" + (f" - POP {pop}" if pop else "")}, ch)


# ------------------------------------------------------------------ callback (chỉ Ban Giám đốc)
def _chan():
    if not quyen.la_bgd(current_user):
        raise PreventUpdate


def cb_bang(tab, _moi):
    if tab != "tv":
        raise PreventUpdate
    _chan()
    now = gio_viet_nam()
    kq, hq = de_xuat.tuan_nay(now), de_xuat.hieu_qua(now)
    moc = kq["moc"] + ("" if kq["dong"] else " Tuần này chưa phường nào đạt ngưỡng đề xuất.")
    an = {"display": "none"}
    return moc, kq["dong"], hq, an if hq else {}, {} if hq else an, []


def cb_chon(chon):
    _chan()
    r = (chon or [None])[0]
    an = {"display": "none"}
    if not r:
        return None, [], an, an, ""
    return r, ve_ly_do(r), {}, {} if r["loai"] in CO_SALE else an, r.get("ghi_chu") or ""


def cb_quyet(chon: str, r: dict | None, ghi_chu: str | None, moi):
    """Ghi quyết định. Máy chủ chỉ nhận KHOÁ đề xuất, số được tính lại ở máy chủ."""
    _chan()
    if not r:
        raise PreventUpdate
    try:
        tin = de_xuat.quyet(str(r.get("khoa")), chon, ghi_chu or "", current_user.username, gio_viet_nam())
    except ValueError as e:
        return alert(str(e), "warn"), (moi or 0) + 1
    return alert(tin, "ok"), (moi or 0) + 1


def cb_mang(n, r):
    """Trả (tab, ngày, phòng, phường, tên khu, thông báo ở tab đề xuất, thông báo ở form)."""
    _chan()
    if not n or not r or r.get("loai") not in CO_SALE:
        raise PreventUpdate
    dien, ly_do = goi_mang(r, cai_dat.doc())
    if dien is None:
        return no_update, no_update, no_update, no_update, no_update, alert(ly_do, "warn"), no_update
    tin = alert(f"Đã điền sẵn từ đề xuất {dien['ten']}. Chọn người đi, chọn ô trên bản đồ rồi bấm Thêm khu.", "ok")
    return "dk", dien["ngay"], dien["phong"], dien["phuong"], dien["ten"], None, tin


def register(app):
    cb = callback_can_quyen(app, "duoc_di_thi_truong")           # quyền Ban Giám đốc kiểm thêm trong từng hàm
    cb(Output("dtt-dx-moc", "children"), Output("dtt-dx-bang", "rowData"), Output("dtt-dx-hq", "rowData"), Output("dtt-dx-hq-trong", "style"),
       Output("dtt-dx-hq-khung", "style"), Output("dtt-dx-bang", "selectedRows"), Input("dtt-tab", "value"), Input("dtt-dx-moi", "data"))(cb_bang)
    cb(Output("dtt-dx-chon", "data"), Output("dtt-dx-ly", "children"), Output("dtt-dx-nut", "style"), Output("dtt-dx-mang", "style"), Output("dtt-dx-ghi", "value"),
       Input("dtt-dx-bang", "selectedRows"), prevent_initial_call=True)(cb_chon)
    dang = [(Output("dtt-dx-dong", "disabled"), True, False), (Output("dtt-dx-bo", "disabled"), True, False)]
    for nut, chon in (("dtt-dx-dong", "dong_y"), ("dtt-dx-bo", "bo_qua")):
        cb(Output("dtt-dx-tb", "children", allow_duplicate=True), Output("dtt-dx-moi", "data", allow_duplicate=True), Input(nut, "n_clicks"),
           State("dtt-dx-chon", "data"), State("dtt-dx-ghi", "value"), State("dtt-dx-moi", "data"), prevent_initial_call=True, running=dang)(_bam(chon))
    cb(Output("dtt-tab", "value", allow_duplicate=True), Output("dtt-ngay", "value", allow_duplicate=True), Output("dtt-phong", "value", allow_duplicate=True),
       Output("dtt-phuong", "value", allow_duplicate=True), Output("dtt-ten", "value", allow_duplicate=True),
       Output("dtt-dx-tb", "children", allow_duplicate=True), Output("dtt-tb", "children", allow_duplicate=True),
       Input("dtt-dx-mang", "n_clicks"), State("dtt-dx-chon", "data"), prevent_initial_call=True)(cb_mang)


def _bam(chon: str):
    def ham(n, r, ghi_chu, moi):
        if not n:
            raise PreventUpdate
        return cb_quyet(chon, r, ghi_chu, moi)
    return ham
