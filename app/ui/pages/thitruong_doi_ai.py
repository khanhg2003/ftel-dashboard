"""Màn hình "Đội AI thị trường" ở đầu tab cùng tên của trang "Đi thị trường", chỉ Ban Giám đốc: năm tác nhân đang làm tới đâu, nhật ký làm việc thật, phương án, gửi thử Zalo.
Cách làm việc của từng tác nhân ở `app/thi_truong/doi_ai*.py`. "Phòng điều hành" (nhân vật, terminal, băng chuyền) do `assets/doi_ai.js` vẽ từ `du_lieu()`; phần dưới
(phương án, tin Zalo) do Dash dựng. Trang chỉ hỏi lại máy chủ (1,5 giây một lần) khi một lượt đang chạy và đúng tab này đang mở."""
from __future__ import annotations

from dash import ClientsideFunction, Input, Output, State, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.thi_truong import doi_ai, quyen
from app.thoi_gian import gio_viet_nam
from app.ui.components import alert, callback_can_quyen, card, chu_giai, field

AI_LAM = {1: "Máy gom, không dùng AI", 2: "AI tự chọn số cần tra", 3: "Luật cố định, rồi AI soát", 4: "Soạn tin, gửi khi được bấm", 5: "So số bán sau chuyến đi"}
AN = {"display": "none"}


def _chu_giai():
    return chu_giai("Đội AI làm việc thế nào", [
        ("Cho chạy", "Bấm nút là đội làm một lượt cho tuần sắp tới (thứ Hai thì cho tuần này). Thường mất vài phút, có thể rời trang rồi quay lại."),
        ("Lập và phản biện", "AI lập mỗi phòng một phương án. Phản biện trả lại chỗ sai số, chỗ hết port hay kỹ thuật quá tải, chỗ lý do không khớp."),
        ("Giữ số cho đúng", "Con số trong câu của AI phải có trong hồ sơ đã tra, không thì bị bỏ. Độ tin cậy và phần còn thiếu do máy tính theo nguồn đang có."),
        ("Khi AI không chạy được", "Đội vẫn lập phương án theo luật cố định và ghi rõ trong nhật ký."),
        ("Chưa làm ở đợt này", "Chưa tự chạy theo lịch, chưa tự gửi cho ai, chưa nhận lệnh trả lời qua Zalo, chưa đo kết quả."),
        ("Riêng tư", "Không gửi cho AI tên khách, tên sale hay chữ gõ tự do trong nhật ký."),
    ])


def vung() -> html.Div:
    if not quyen.la_bgd(current_user):
        return html.Div(id="dtt-vung-ai", style=AN)
    return html.Div(card([
        html.Div([html.Div(id="dtt-ai-tt", className="doi-tt"), html.Button("Cho đội AI chạy", id="dtt-ai-chay", n_clicks=0, className="btn primary")], className="doi-dau"),
        html.Div(id="dtt-ai-tb"),
        html.Div(id="dtt-ai-san"),
        html.Div(id="dtt-ai-than"),
        html.Div([
            html.Details([html.Summary("Xem trước tin Zalo"), html.Div(id="dtt-ai-xem", className="doi-tin")]),
            html.Div([field("Gửi thử cho (chỉ người này nhận)", dcc.Dropdown(id="dtt-ai-nguoi", options=doi_ai.nguoi_nhan_thu(), placeholder="Chọn tên bạn")),
                      html.Button("Gửi thử qua Zalo", id="dtt-ai-gui", n_clicks=0, className="btn")], className="doi-gui"),
            html.Div(id="dtt-ai-gui-tb"),
        ], id="dtt-ai-zalo", style=AN),
        dcc.Store(id="dtt-ai-lan"), dcc.Store(id="dtt-ai-moi", data=0), dcc.Store(id="dtt-ai-du-lieu"), dcc.Store(id="dtt-ai-da-ve"),
        dcc.Interval(id="dtt-ai-nhip", interval=1500, disabled=True),
        _chu_giai(),
    ], title="Đội AI thị trường", desc="Năm tác nhân cùng làm: gom số, lập phương án, phản biện, điều phối, đo kết quả. Đợt này chưa tự gửi cho ai."),
        id="dtt-vung-ai", style=AN)


# ------------------------------------------------------------------ dựng phần hiển thị
def du_lieu(lan: dict | None) -> dict:
    """Gói gửi cho `assets/doi_ai.js`: chỉ nhật ký thật và trạng thái từng tác nhân."""
    chung = {"ten": doi_ai.TAC_NHAN, "lam": AI_LAM}
    if lan is None:
        return {**chung, "id": 0, "tt": "", "gio": "", "giay": 0, "chi_phi": "", "tac_nhan": {}, "nk": []}
    return {**chung, "id": lan["id"], "tt": lan["trang_thai"], "gio": f"{lan['bat_dau']:%d/%m %H:%M}", "giay": lan["giay"],
            "chi_phi": f"{lan['chi_phi']:.3f}".replace(".", ",") if lan["nguon"] == "ai" else "", "tac_nhan": lan["tac_nhan"],
            "nk": [[f"{x['luc']:%H:%M:%S}", x["tac_nhan"], x["muc"], x["noi_dung"]] for x in lan["nhat_ky"]]}


def _mot_phuong_an(i: int, p: dict) -> html.Details:
    chi_tiet = [("Việc cần làm", p["viec"]), ("Rủi ro", p["rui_ro"]), ("Còn thiếu", ", ".join(p["thieu"])), ("Đo bằng", p["do_bang"])]
    return html.Details([
        html.Summary([html.Div([html.B(f"{i}. {p['phong']} · {p['phuong']}"), html.Span(p["ngay_chu"], className="doi-ngay"),
                                html.Span(f"Tin cậy {p['tin_cay'].lower()}", className="badge " + {"Khá": "ok", "Trung bình": "warn"}.get(p["tin_cay"], "muted"))], className="doi-pa-dau"),
                      html.Div(f"{p['loai_ten']} · {', '.join(p['cach_ten'])}", className="doi-pa-cach"),
                      html.Div(p["vi_sao"])]),
        html.Div([html.Div([html.B(f"{ten}: "), chu]) for ten, chu in chi_tiet if chu], className="doi-pa-them"),
        html.Div(f"Phản biện còn ý kiến: {p['phan_bien']}", className="doi-pa-y") if p.get("phan_bien") else None,
    ], className="doi-pa")


def ve_phuong_an(lan: dict | None) -> html.Div | None:
    """Phương án của lượt đã xong; đang chạy hay chưa chạy thì để trống (phòng điều hành đã nói đội đang làm gì)."""
    if lan is None or lan["trang_thai"] == "chay":
        return None
    kq = lan["ket_qua"]
    ds = kq.get("phuong_an") or []
    if not ds:
        return html.Div("Lượt này chưa ra phương án nào. Xem nhật ký ở trên.", className="desc")
    them = [html.Div(f"Chưa có phương án cho: {', '.join(kq['chua_co'])}.", className="desc")] if kq.get("chua_co") else []
    return html.Div([html.H4(f"Phương án đề xuất ({len(ds)})"), html.Div("Bấm vào một phương án để xem việc cần làm và cách đo.", className="desc"),
                     html.Div([_mot_phuong_an(i, p) for i, p in enumerate(ds, 1)], className="doi-luoi"), *them,
                     html.Div(" ".join(kq.get("moc") or []), className="desc doi-moc")], className="doi-cot")


def ve_trang_thai(lan: dict | None) -> str:
    if lan is None:
        return "Chưa chạy lượt nào. Bấm “Cho đội AI chạy” để đội làm việc."
    dau = f"Lượt {lan['bat_dau']:%d/%m %H:%M} do {lan['nguoi']} cho chạy"
    if lan["trang_thai"] == "chay":
        return dau + " · đang làm việc…"
    if lan["trang_thai"] == "loi":
        return dau + " · bị lỗi, xem nhật ký rồi cho chạy lại."
    kq = lan["ket_qua"]
    ngay = lambda iso: f"{iso[8:10]}/{iso[5:7]}"                                                  # noqa: E731
    tien = f"{lan['chi_phi']:.3f}".replace(".", ",")
    nguon = f"phương án do AI lập, lượt này tốn khoảng {tien} USD" if lan["nguon"] == "ai" else "phương án lập theo luật, không dùng AI"
    return f"{dau} · kế hoạch {ngay(kq['tu'])} đến {ngay(kq['den'])} · {nguon}."


# ------------------------------------------------------------------ callback (chỉ Ban Giám đốc)
def _chan():
    if not quyen.la_bgd(current_user):
        raise PreventUpdate


def cb_nap(tab, _nhip, _moi):
    """(trạng thái, dữ liệu phòng điều hành, phương án, tắt nhịp, mã lượt, xem trước tin, hiện phần gửi, khoá nút chạy). Rời tab thì tắt nhịp."""
    if tab != "tv":
        return no_update, no_update, no_update, True, no_update, no_update, no_update, no_update
    _chan()
    lan = doi_ai.moi_nhat()
    chay = bool(lan and lan["trang_thai"] == "chay")
    tin = doi_ai.tin_zalo(lan["ket_qua"]) if lan and lan["trang_thai"] == "xong" else []
    return (ve_trang_thai(lan), du_lieu(lan), ve_phuong_an(lan), not chay, lan["id"] if lan else None, [html.Div(str(t), className="doi-bong") for t in tin], {} if tin else AN, chay)


def cb_chay(n, moi):
    _chan()
    if not n:
        raise PreventUpdate
    try:
        doi_ai.bat_dau(current_user._get_current_object(), gio_viet_nam())
    except doi_ai.LoiDoiAi as e:
        return alert(str(e), "warn"), (moi or 0) + 1
    return None, (moi or 0) + 1


def cb_gui(n, lan_id, nguoi, moi):
    _chan()
    if not n:
        raise PreventUpdate
    try:
        tin = doi_ai.gui_thu(current_user, lan_id, nguoi)
    except doi_ai.LoiDoiAi as e:
        return alert(str(e), "warn"), (moi or 0) + 1
    return alert(tin, "ok"), (moi or 0) + 1


def register(app):
    cb = callback_can_quyen(app, "duoc_di_thi_truong")           # quyền Ban Giám đốc kiểm thêm trong từng hàm
    app.clientside_callback(ClientsideFunction("doiAi", "nhan"), Output("dtt-ai-da-ve", "data"), Input("dtt-ai-du-lieu", "data"))
    cb(Output("dtt-ai-tt", "children"), Output("dtt-ai-du-lieu", "data"), Output("dtt-ai-than", "children"), Output("dtt-ai-nhip", "disabled"), Output("dtt-ai-lan", "data"),
       Output("dtt-ai-xem", "children"), Output("dtt-ai-zalo", "style"), Output("dtt-ai-chay", "disabled"),
       Input("dtt-tab", "value"), Input("dtt-ai-nhip", "n_intervals"), Input("dtt-ai-moi", "data"))(cb_nap)
    cb(Output("dtt-ai-tb", "children"), Output("dtt-ai-moi", "data", allow_duplicate=True), Input("dtt-ai-chay", "n_clicks"), State("dtt-ai-moi", "data"),
       prevent_initial_call=True, running=[(Output("dtt-ai-chay", "children"), "Đang mở lượt…", "Cho đội AI chạy")])(cb_chay)
    cb(Output("dtt-ai-gui-tb", "children"), Output("dtt-ai-moi", "data", allow_duplicate=True), Input("dtt-ai-gui", "n_clicks"), State("dtt-ai-lan", "data"),
       State("dtt-ai-nguoi", "value"), State("dtt-ai-moi", "data"), prevent_initial_call=True,
       running=[(Output("dtt-ai-gui", "disabled"), True, False), (Output("dtt-ai-gui", "children"), "Đang gửi…", "Gửi thử qua Zalo")])(cb_gui)
