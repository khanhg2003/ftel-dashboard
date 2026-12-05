"""Tab "Tư vấn triển khai" và "Nguồn dữ liệu" của trang "Đi thị trường", chỉ Ban Giám đốc (người quyết đề xuất, CEO chốt 05/12/2026).
Cách gợi ý ở `app/thi_truong/tu_van.py`. Chọn một dòng gợi ý để xem lý do, bấm "Mang sang Đăng ký buổi đi" để điền sẵn phòng, ngày, phường và tên khu (ô trên bản đồ vẫn chọn tay)."""
from __future__ import annotations

from datetime import date, timedelta

from dash import Input, Output, State, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.org import phong_order
from app.phan_tich import ten_xa
from app.thi_truong import cai_dat, danh_muc, quyen, tu_van
from app.thi_truong import dia_ban as db
from app.thi_truong import nguon_dvkh as dv
from app.thoi_gian import gio_viet_nam
from app.ui.components import alert, callback_can_quyen, card, chu_giai, field, seg_control, so_vn
from app.ui.icons import icon
from app.ui.luoi import LOP, SO, bang
from app.ui.pages.thitruong_dia_ban import KHU_CHON

COT = [{"field": "ngay_hien", "headerName": "Ngày", "width": 80, "pinned": "left"}, {"field": "phong_ten", "headerName": "Phòng", "width": 115, "pinned": "left"},
       {"field": "pop", "headerName": "POP", "width": 110, "cellClass": "o-bam"}, {"field": "phuong_nhan", "headerName": "Phường / xã", "minWidth": 170, "flex": 1},
       {"field": "khu", "headerName": "Khu vực", "width": 115}, {"field": "diem", "headerName": "Điểm phù hợp", "type": "numericColumn", "width": 125, "valueFormatter": SO},
       {"field": "luu_y", "headerName": "Lưu ý", "minWidth": 200, "flex": 1, "tooltipField": "luu_y"},
       {"field": "du_phong", "headerName": "Dự phòng", "minWidth": 210, "flex": 1, "tooltipField": "du_phong"}]
COT_NGUON = [{"field": "nguon", "headerName": "Nguồn", "minWidth": 260, "flex": 1}, {"field": "trang_thai", "headerName": "Tình trạng", "width": 175},
             {"field": "den", "headerName": "Số tới ngày", "width": 125}, {"field": "ghi_chu", "headerName": "Ghi chú", "minWidth": 320, "flex": 2, "tooltipField": "ghi_chu"}]


def vung() -> list:
    an = {"display": "none"}
    if not quyen.la_bgd(current_user):
        return [html.Div(id="dtt-vung-tv", style=an), html.Div(id="dtt-vung-nd", style=an)]
    mai = gio_viet_nam().date() + timedelta(days=1)
    tu_van_tab = html.Div([card([
        html.Div([field("Bắt đầu từ", dcc.DatePickerSingle(id="dtt-tv-ngay", date=mai.isoformat(), display_format="DD/MM/YYYY", first_day_of_week=1, clearable=False)),
                  field("Số ngày", dcc.Dropdown(id="dtt-tv-so", options=[{"label": f"{n} ngày", "value": n} for n in tu_van.SO_NGAY_CHON], value=3, clearable=False)),
                  field("Khu vực", seg_control("dtt-tv-khu", KHU_CHON, "")),
                  field("Phòng", dcc.Dropdown(id="dtt-tv-phong", options=[{"label": db.ten_phong().get(p, p), "value": p} for p in tu_van.phong_ban_hang()], placeholder="Tất cả phòng"))], className="dtt-hang dtt-loc"),
        alert("Chưa có số cổng hạ tầng và sức làm của kỹ thuật, nên mọi gợi ý đều ghi “Khảo sát trước”: hỏi kỹ thuật trước khi chốt.", "warn"),
        html.Div(id="dtt-tv-moc", className="desc dtt-dp-moc"),
        dcc.Loading(bang("dtt-tv-bang", COT, cao=420, lop=f"{LOP} luoi-ke", tuy_chon={"rowSelection": {"mode": "singleRow", "checkboxes": False, "enableClickSelection": True}}), type="dot"),
        html.Div([icon("zoom_in", 14), html.Span("Bấm vào một dòng để xem vì sao chọn và mang sang Đăng ký")], className="goi-y-bam"),
        dcc.Store(id="dtt-tv-chon"),
        html.Div(id="dtt-tv-ly"),
        html.Button("Mang sang Đăng ký buổi đi", id="dtt-tv-mang", n_clicks=0, className="btn primary", style=an),
        html.Div(id="dtt-tv-tb"),
        chu_giai("Cách gợi ý", [("Mỗi ngày", "Mỗi phòng bán hàng một POP chính và một POP dự phòng, không hai phòng chung POP. POP vừa gợi ý 1 đến 4 ngày trước bị hạ ưu tiên."),
                                ("Điểm phù hợp", "Lịch sử phòng bán ở đó, nhu cầu của POP trong 28 ngày, 7 ngày gần nhất so 7 ngày trước, tỷ lệ online, và phường ít được đi."),
                                ("Điểm chưa tính", "Port trống, sự cố kỹ thuật, rời mạng và khiếu nại: sẽ vào ở các giai đoạn sau.")])],
        title="Tư vấn triển khai thị trường", desc="Gợi ý cho Ban Giám đốc, tính bằng công thức cố định. Gợi ý không chắc chắn bán được."), ], id="dtt-vung-tv", style=an)
    nguon_tab = html.Div(card(bang("dtt-nd-bang", COT_NGUON), title="Nguồn dữ liệu", desc="Bức tranh địa bàn đang dùng nguồn nào, số tới ngày nào, còn thiếu gì."), id="dtt-vung-nd", style=an)
    return [tu_van_tab, nguon_tab]


def du_lieu(ngay: str, so_ngay: int, khu: str, phong: str | None) -> tuple[str, list[dict]]:
    """(dòng mốc, các dòng gợi ý)."""
    now = gio_viet_nam()
    den = db.ngay_cuoi(now.date())
    if den is None:
        return "Chưa có hợp đồng nào để gợi ý.", []
    kq = tu_van.lap_lich(db.doc(den), den, date.fromisoformat(ngay[:10]), int(so_ngay or 1), khu or "", now)
    ten, thu_tu = db.ten_phong(), {p["code"]: i for i, p in enumerate(phong_order())}
    dong = [{**x, "khoa": f"{x['ngay']}|{x['phong']}", "phong_ten": ten.get(x["phong"], x["phong"])} for x in kq["dong"] if not phong or x["phong"] == phong]
    dong.sort(key=lambda x: (x["ngay"], thu_tu.get(x["phong"], 999)))                  # cùng thứ tự phòng như Báo cáo Tổng
    them_luu_y(dong, dv.bang(now.date()))
    moc = f"Dựa trên hợp đồng từ {kq['tu']:%d/%m} đến {kq['den']:%d/%m/%Y} (90 ngày). {so_vn(len(dong))} gợi ý."
    thieu = [p for p in kq["chua_xep"] if not phong or p == phong]
    if thieu:
        moc += f" Chưa xếp đủ cho: {', '.join(ten.get(p, p) for p in thieu)} (thiếu căn cứ trong khu vực đang lọc)."
    if (date.fromisoformat(ngay[:10]) - den).days > 7:
        moc += " Số hợp đồng đã cách ngày đi hơn 7 ngày, nạp file mới để gợi ý đúng hơn."
    return moc, dong


def them_luu_y(dong: list[dict], kq: dict | None) -> list[dict]:
    """Gợi ý rơi vào phường đang cần giữ khách thì nhắc đi cùng Dịch vụ khách hàng (không đổi điểm phù hợp)."""
    for r in dong:
        x = dv.cua_phuong(kq, r["phuong"]) if r["khu"] == db.TEN_KHU["DNG"] else None
        r["luu_y"] = f"Cần giữ khách ({x['diem']} điểm): đi cùng DVKH" if x and x["can_giu"] else ""
        if r["luu_y"]:
            r["ly_do"] = r["ly_do"] + [f"Phường đang cần giữ khách ({x['diem']} / 100): ngoài bán mới nên ghé chăm sóc khách cũ cùng Dịch vụ khách hàng." + (" Số DVKH đã cũ." if kq["cu"] else "")]
    return dong


def ve_ly_do(r: dict | None):
    if not r:
        return []
    return html.Div([html.H4(f"{r.get('phong_ten') or r['phong']} · {r['ngay_hien']}: {r['pop']}, {r['phuong_nhan']} ({r['danh_gia'].lower()})"), html.Ul([html.Li(x) for x in r["ly_do"]]),
                     html.Div(f"Dự phòng: {r['du_phong']}", className="desc") if r["du_phong"] else None], className="dtt-ly")


def mang_sang(r: dict, ch: dict) -> tuple[dict | None, str]:
    """(giá trị điền vào form Đăng ký, hoặc None kèm lý do không mang được)."""
    from app.ui.pages.thitruong import _ngay_chon
    if r["phong"] not in quyen.phong_cua(current_user):
        return None, "Đăng ký buổi đi hiện chỉ áp dụng cho phòng Đà Nẵng."
    if r.get("khu") == db.TEN_KHU["QNM"]:
        return None, "Gợi ý này nằm ở Quảng Nam; đăng ký và bản đồ ô hiện chỉ áp dụng địa bàn Đà Nẵng."
    if r["ngay"] not in {x["value"] for x in _ngay_chon(ch)}:
        return None, f"Ngày {r['ngay_hien']} nằm ngoài khung được đăng ký trước ({ch['dang_ky_truoc_ngay']} ngày)."
    phuong = next((p["gia_tri"] for p in danh_muc.ds_phuong() if ten_xa(p["gia_tri"]) == r["phuong"]), None)
    return {"ngay": r["ngay"], "phong": r["phong"], "phuong": phuong, "ten": f"POP {r['pop']}"}, ""


# ------------------------------------------------------------------ callback
def cb_goi_y(tab, ngay, so_ngay, khu, phong):
    if tab != "tv" or not ngay or not quyen.la_bgd(current_user):
        raise PreventUpdate
    moc, dong = du_lieu(ngay, so_ngay, khu, phong)
    return moc, dong, []


def cb_chon(chon):
    r = (chon or [None])[0]
    return r, ve_ly_do(r), {} if r else {"display": "none"}, None


def cb_mang(n, r):
    """Điền sẵn form Đăng ký rồi chuyển tab. Trả (tab, ngày, phòng, phường, tên khu, thông báo ở tab tư vấn, thông báo ở form)."""
    if not n or not r or not quyen.la_bgd(current_user):
        raise PreventUpdate
    dien, ly_do = mang_sang(r, cai_dat.doc())
    if dien is None:
        return no_update, no_update, no_update, no_update, no_update, alert(ly_do, "warn"), no_update
    tin = alert(f"Đã điền sẵn từ gợi ý {dien['ten']}. Chọn người đi, chọn ô quanh khu trên bản đồ rồi bấm Thêm khu.", "ok")
    return "dk", dien["ngay"], dien["phong"], dien["phuong"], dien["ten"], None, tin


def cb_nguon(tab):
    if tab != "nd" or not quyen.la_bgd(current_user):
        raise PreventUpdate
    return db.nguon(gio_viet_nam().date())


def register(app):
    cb = callback_can_quyen(app, "duoc_di_thi_truong")           # quyền Ban Giám đốc kiểm thêm trong từng hàm
    cb(Output("dtt-tv-moc", "children"), Output("dtt-tv-bang", "rowData"), Output("dtt-tv-bang", "selectedRows"),
       Input("dtt-tab", "value"), Input("dtt-tv-ngay", "date"), Input("dtt-tv-so", "value"), Input("dtt-tv-khu", "value"), Input("dtt-tv-phong", "value"))(cb_goi_y)
    cb(Output("dtt-tv-chon", "data"), Output("dtt-tv-ly", "children"), Output("dtt-tv-mang", "style"), Output("dtt-tv-tb", "children"),
       Input("dtt-tv-bang", "selectedRows"), prevent_initial_call=True)(cb_chon)
    cb(Output("dtt-tab", "value"), Output("dtt-ngay", "value"), Output("dtt-phong", "value"), Output("dtt-phuong", "value"), Output("dtt-ten", "value", allow_duplicate=True),
       Output("dtt-tv-tb", "children", allow_duplicate=True), Output("dtt-tb", "children", allow_duplicate=True),
       Input("dtt-tv-mang", "n_clicks"), State("dtt-tv-chon", "data"), prevent_initial_call=True)(cb_mang)
    cb(Output("dtt-nd-bang", "rowData"), Input("dtt-tab", "value"))(cb_nguon)
