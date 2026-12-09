"""Màn hình "Đội AI thị trường" ở đầu tab cùng tên của trang "Đi thị trường", chỉ Ban Giám đốc: bảy tác nhân đang làm tới đâu, nhật ký làm việc thật, nút tạm dừng /
tiếp tục / dừng hẳn, phương án kèm rủi ro và ý kiến đồng ý / bác, kiểm dữ liệu, bài học, gửi thử Zalo. Cách làm việc của từng tác nhân ở `app/thi_truong/doi_ai*.py`.
"Phòng điều hành" (nhân vật, terminal, băng chuyền) do `assets/doi_ai.js` vẽ từ `du_lieu()`; phần dưới do Dash dựng. Trang chỉ hỏi lại máy chủ (1,5 giây một lần)
khi một lượt đang chạy hay tạm dừng và đúng tab này đang mở."""
from __future__ import annotations

from dash import MATCH, ClientsideFunction, Input, Output, State, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.thi_truong import doi_ai, quyen
from app.thi_truong import doi_ai_hoc as hoc
from app.thi_truong import doi_ai_lenh as lenh
from app.thi_truong import doi_ai_rui_ro as rui_ro
from app.thoi_gian import gio_viet_nam
from app.ui.components import alert, callback_can_quyen, card, chu_giai, field

AI_LAM = {1: "Máy gom số, không dùng AI", 2: "AI tự chọn số cần tra", 3: "Luật cố định, rồi AI soát", 4: "Soạn tin, gửi khi được bấm", 5: "Máy đo các buổi đã đi",
          6: "Máy soát số bằng luật", 7: "Máy chấm rủi ro bằng luật"}
AN = {"display": "none"}
NUT_LENH = {"dtt-ai-tam": "tam_dung", "dtt-ai-tiep": "tiep", "dtt-ai-dung": "dung"}


def _chu_giai():
    return chu_giai("Đội AI làm việc thế nào", [
        ("Cho chạy", "Bấm nút là đội làm một lượt cho tuần sắp tới (thứ Hai thì cho tuần này). Thường mất vài phút, có thể rời trang rồi quay lại."),
        ("Tạm dừng, dừng hẳn", "Đội dừng sau bước đang làm, vì lời gọi AI đang dở không cắt được. Tạm dừng quá 30 phút thì tự dừng hẳn. Lượt dừng hẳn không có phương án."),
        ("Kiểm dữ liệu", "Soát ngày thiếu số, sụt giảm bất thường, tỷ lệ vô lý, nhật ký chép lại. Số bị nghi thì không dùng để đẩy bán."),
        ("Học bài học", "So hợp đồng của phòng ở phường 14 ngày sau buổi đi với 14 ngày trước và với đà chung cả chi nhánh. Phương án bị bác thì 28 ngày không giao lại."),
        ("Lập và phản biện", "AI lập mỗi phòng một phương án. Phản biện trả lại chỗ sai số, chỗ hết port hay kỹ thuật quá tải, chỗ lý do không khớp. Phòng AI làm chưa đạt thì bù bằng luật."),
        ("Quản trị rủi ro", "Chấm cao, vừa, thấp: trùng địa bàn, vừa có đội đi, phòng chưa bán ở đó, chưa rõ port, khách đang phàn nàn, số liệu bị nghi."),
        ("Giữ số cho đúng", "Con số trong câu của AI phải có trong hồ sơ đã tra, không thì bị bỏ. Độ tin cậy và phần còn thiếu do máy tính theo nguồn đang có."),
        ("Khi AI không chạy được", "Đội vẫn lập phương án theo luật cố định và ghi rõ trong nhật ký."),
        ("Chưa làm ở đợt này", "Chưa tự chạy theo lịch, chưa tự gửi cho ai, chưa nhận lệnh trả lời qua Zalo."),
        ("Riêng tư", "Không gửi cho AI tên khách, tên sale hay chữ gõ tự do trong nhật ký."),
    ])


def vung() -> html.Div:
    if not quyen.la_bgd(current_user):
        return html.Div(id="dtt-vung-ai", style=AN)
    return html.Div(card([
        html.Div([html.Div(id="dtt-ai-tt", className="doi-tt"),
                  html.Div([html.Button("Tạm dừng", id="dtt-ai-tam", n_clicks=0, className="btn", style=AN),
                            html.Button("Tiếp tục", id="dtt-ai-tiep", n_clicks=0, className="btn primary", style=AN),
                            html.Button("Dừng hẳn", id="dtt-ai-dung", n_clicks=0, className="btn doi-dung", style=AN),
                            html.Button("Cho đội AI chạy", id="dtt-ai-chay", n_clicks=0, className="btn primary")], className="doi-nut")], className="doi-dau"),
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
    ], title="Đội AI thị trường", desc="Bảy tác nhân cùng làm: gom số, kiểm dữ liệu, học bài học, lập phương án, phản biện, quản trị rủi ro, điều phối. Đợt này chưa tự gửi cho ai."),
        id="dtt-vung-ai", style=AN)


# ------------------------------------------------------------------ dựng phần hiển thị
def du_lieu(lan: dict | None) -> dict:
    """Gói gửi cho `assets/doi_ai.js`: chỉ nhật ký thật và trạng thái từng tác nhân."""
    chung = {"ten": doi_ai.TAC_NHAN, "lam": AI_LAM, "thu_tu": list(doi_ai.THU_TU)}
    if lan is None:
        return {**chung, "id": 0, "tt": "", "gio": "", "giay": 0, "chi_phi": "", "tac_nhan": {}, "nk": []}
    return {**chung, "id": lan["id"], "tt": lan["trang_thai"], "gio": f"{lan['bat_dau']:%d/%m %H:%M}", "giay": lan["giay"],
            "chi_phi": f"{lan['chi_phi']:.3f}".replace(".", ",") if lan["nguon"] == "ai" else "", "tac_nhan": lan["tac_nhan"],
            "nk": [[f"{x['luc']:%H:%M:%S}", x["tac_nhan"], x["muc"], x["noi_dung"]] for x in lan["nhat_ky"]]}


def _cau_y_kien(y: tuple | None) -> str:
    if not y:
        return ""
    return "Đã ghi: đồng ý. Đội nhớ cho lượt sau." if y[0] == "dong_y" else f"Đã ghi: bác ({hoc.LY_DO.get(y[1], y[1])}). {hoc.BAC_NGAY} ngày tới không giao lại phòng này vào phường này."


def _y_kien(i: int, y: tuple | None) -> html.Div:
    return html.Div([
        html.Div([html.Button("Đồng ý", id={"type": "dtt-ai-ok", "i": i}, n_clicks=0, className="btn"),
                  dcc.Dropdown(id={"type": "dtt-ai-ly", "i": i}, options=[{"label": v[:1].upper() + v[1:], "value": k} for k, v in hoc.LY_DO.items()],
                               value=y[1] if y and y[1] else None, placeholder="Lý do nếu bác", className="doi-ly"),
                  html.Button("Bác", id={"type": "dtt-ai-bac", "i": i}, n_clicks=0, className="btn")], className="doi-yk"),
        html.Div(_cau_y_kien(y), id={"type": "dtt-ai-yk-tb", "i": i}, className="doi-yk-tb"),
    ])


def _mot_phuong_an(i: int, p: dict, y: tuple | None = None) -> html.Details:
    chi_tiet = [("Việc cần làm", p["viec"]), ("Rủi ro AI nêu", p["rui_ro"]), ("Còn thiếu", ", ".join(p["thieu"])), ("Đo bằng", p["do_bang"])]
    muc = p.get("rui_ro_muc")
    nhan = [html.Span(f"Tin cậy {p['tin_cay'].lower()}", className="badge " + {"Khá": "ok", "Trung bình": "warn"}.get(p["tin_cay"], "muted"))]
    if muc:
        nhan.append(html.Span(rui_ro.MUC[muc], className="badge " + {"cao": "bad", "vua": "warn"}.get(muc, "ok")))
    if p.get("nguon") == "luat":
        nhan.append(html.Span("Lập theo luật", className="badge muted"))
    truoc = p.get("rui_ro_ds") or []
    return html.Details([
        html.Summary([html.Div([html.B(f"{i}. {p['phong']} · {p['phuong']}" + (f" · {p['pop']}" if p.get("pop") else "")), html.Span(p["ngay_chu"], className="doi-ngay"), *nhan], className="doi-pa-dau"),
                      html.Div(f"{p['loai_ten']} · {', '.join(p['cach_ten'])}", className="doi-pa-cach"),
                      html.Div(p["vi_sao"])]),
        html.Div([html.Div([html.B(f"{ten}: "), chu]) for ten, chu in chi_tiet if chu], className="doi-pa-them"),
        html.Div([html.B("Trước khi đi:"), html.Ul([html.Li(c) for c in truoc])], className="doi-pa-rr") if truoc else None,
        html.Div(f"Phản biện còn ý kiến: {p['phan_bien']}", className="doi-pa-y") if p.get("phan_bien") else None,
        _y_kien(i, y),
    ], className="doi-pa")


def _muc_gap(ten: str, dong: list[str], rong: str) -> html.Details:
    than = html.Ul([html.Li(c) for c in dong]) if dong else html.Div(rong, className="desc")
    return html.Details([html.Summary(f"{ten} ({len(dong)})"), than], className="doi-muc")


def ve_phuong_an(lan: dict | None) -> html.Div | None:
    """Phương án của lượt đã xong; đang chạy, tạm dừng hay chưa chạy thì để trống (phòng điều hành đã nói đội đang làm gì)."""
    if lan is None or lan["trang_thai"] in lenh.DANG_SONG:
        return None
    kq = lan["ket_qua"]
    ds = kq.get("phuong_an") or []
    if not ds:
        return html.Div("Lượt này đã dừng, không có phương án." if lan["trang_thai"] == "dung" else "Lượt này chưa ra phương án nào. Xem nhật ký ở trên.", className="desc")
    y = hoc.phan_hoi_cua(lan["id"])
    them = [html.Div(f"Chưa có phương án cho: {', '.join(kq['chua_co'])}.", className="desc")] if kq.get("chua_co") else []
    soat = []
    if "kiem" in kq:                                  # lượt chạy từ trước khi có hai tác nhân này thì không hiện mục rỗng
        soat = [_muc_gap("Kiểm dữ liệu: điều cần xem", [x["chu"] for x in kq["kiem"]], "Không thấy số bất thường."),
                _muc_gap("Bài học đội đang dùng", [x["chu"] for x in kq.get("bai_hoc", [])], "Chưa có. Cần nhật ký sau buổi đi và ý kiến đồng ý / bác của Ban Giám đốc.")]
    return html.Div([html.H4(f"Phương án đề xuất ({len(ds)})"), html.Div("Bấm vào một phương án để xem việc cần làm, rủi ro và cho ý kiến.", className="desc"),
                     html.Div([_mot_phuong_an(i, p, y.get((p["phong"], p["ma"]))) for i, p in enumerate(ds, 1)], className="doi-luoi"), *them, *soat,
                     html.Div(" ".join(kq.get("moc") or []), className="desc doi-moc")], className="doi-cot")


def ve_trang_thai(lan: dict | None) -> str:
    if lan is None:
        return "Chưa chạy lượt nào. Bấm “Cho đội AI chạy” để đội làm việc."
    dau = f"Lượt {lan['bat_dau']:%d/%m %H:%M} do {lan['nguoi']} cho chạy"
    tt = lan["trang_thai"]
    if tt == "tam_dung":
        return dau + " · đang tạm dừng. Bấm “Tiếp tục” hoặc “Dừng hẳn”."
    if tt == "chay":
        cho = {"tam_dung": " · sẽ tạm dừng sau bước đang làm…", "dung": " · đang dừng hẳn…"}.get(lan.get("lenh"))
        return dau + (cho or " · đang làm việc…")
    if tt == "loi":
        return dau + " · bị lỗi, xem nhật ký rồi cho chạy lại."
    if tt == "dung":
        return dau + " · đã dừng hẳn."
    kq = lan["ket_qua"]
    ngay = lambda iso: f"{iso[8:10]}/{iso[5:7]}"                                                  # noqa: E731
    tien = f"{lan['chi_phi']:.3f}".replace(".", ",")
    if lan["nguon"] == "ai":
        nguon = f"phương án do AI lập, lượt này tốn khoảng {tien} USD"
    elif lan["chi_phi"]:
        nguon = f"AI làm chưa đạt nên phương án lập theo luật, lượt này vẫn tốn khoảng {tien} USD"
    else:
        nguon = "phương án lập theo luật, không dùng AI"
    return f"{dau} · kế hoạch {ngay(kq['tu'])} đến {ngay(kq['den'])} · {nguon}."


# ------------------------------------------------------------------ callback (chỉ Ban Giám đốc)
def _chan():
    if not quyen.la_bgd(current_user):
        raise PreventUpdate


def _nut_lenh(lan: dict | None) -> tuple:
    """Kiểu hiển thị ba nút Tạm dừng, Tiếp tục, Dừng hẳn theo trạng thái và lệnh đang chờ."""
    tt, cho = (lan or {}).get("trang_thai"), (lan or {}).get("lenh")
    if tt not in lenh.DANG_SONG or cho == "dung":
        return AN, AN, AN
    dang_dung = tt == "tam_dung" or cho == "tam_dung"
    return AN if dang_dung else {}, {} if dang_dung else AN, {}


def cb_nap(tab, _nhip, _moi):
    """(trạng thái, dữ liệu phòng điều hành, phương án, tắt nhịp, mã lượt, xem trước tin, hiện phần gửi, khoá nút chạy, ba nút điều khiển). Rời tab thì tắt nhịp."""
    if tab != "tv":
        return no_update, no_update, no_update, True, no_update, no_update, no_update, no_update, no_update, no_update, no_update
    _chan()
    lan = doi_ai.moi_nhat()
    song = bool(lan and lan["trang_thai"] in lenh.DANG_SONG)
    tin = doi_ai.tin_zalo(lan["ket_qua"]) if lan and lan["trang_thai"] == "xong" else []
    return (ve_trang_thai(lan), du_lieu(lan), ve_phuong_an(lan), not song, lan["id"] if lan else None, [html.Div(str(t), className="doi-bong") for t in tin],
            {} if tin else AN, song, *_nut_lenh(lan))


def cb_chay(n, moi):
    _chan()
    if not n:
        raise PreventUpdate
    try:
        doi_ai.bat_dau(current_user._get_current_object(), gio_viet_nam())
    except doi_ai.LoiDoiAi as e:
        return alert(str(e), "warn"), (moi or 0) + 1
    return None, (moi or 0) + 1


def cb_lenh(tam, tiep, dung, lan_id, moi, nut: str | None = None):
    _chan()
    nut = nut or ctx.triggered_id
    if nut not in NUT_LENH or not {"dtt-ai-tam": tam, "dtt-ai-tiep": tiep, "dtt-ai-dung": dung}[nut]:
        raise PreventUpdate
    try:
        tin = lenh.ra_lenh(current_user, lan_id, NUT_LENH[nut])
    except ValueError as e:
        return alert(str(e), "warn"), (moi or 0) + 1
    return alert(tin, "info"), (moi or 0) + 1


def cb_y_kien(ok, bac, ly_do, lan_id, nut: dict | None = None):
    """Ghi Đồng ý / Bác cho phương án thứ `i` của lượt đang hiện."""
    _chan()
    nut = nut or ctx.triggered_id
    if not nut or not (ok if nut["type"] == "dtt-ai-ok" else bac):          # nút vừa được dựng ra cũng gọi hàm này
        raise PreventUpdate
    lan = doi_ai.moi_nhat()
    ds = (lan or {}).get("ket_qua", {}).get("phuong_an") or []
    if lan is None or lan["id"] != lan_id or not 1 <= nut["i"] <= len(ds):
        return "Kế hoạch này không còn là bản mới nhất. Tải lại trang."
    p = ds[nut["i"] - 1]
    y_kien = "dong_y" if nut["type"] == "dtt-ai-ok" else "bac"
    try:
        hoc.ghi_phan_hoi(current_user, lan["id"], p["phong"], p["ma"], y_kien, ly_do or "")
    except ValueError as e:
        return str(e)
    return _cau_y_kien((y_kien, ly_do or ""))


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
       Output("dtt-ai-tam", "style"), Output("dtt-ai-tiep", "style"), Output("dtt-ai-dung", "style"),
       Input("dtt-tab", "value"), Input("dtt-ai-nhip", "n_intervals"), Input("dtt-ai-moi", "data"))(cb_nap)
    cb(Output("dtt-ai-tb", "children", allow_duplicate=True), Output("dtt-ai-moi", "data", allow_duplicate=True), Input("dtt-ai-tam", "n_clicks"),
       Input("dtt-ai-tiep", "n_clicks"), Input("dtt-ai-dung", "n_clicks"), State("dtt-ai-lan", "data"), State("dtt-ai-moi", "data"), prevent_initial_call=True)(cb_lenh)
    cb(Output({"type": "dtt-ai-yk-tb", "i": MATCH}, "children"), Input({"type": "dtt-ai-ok", "i": MATCH}, "n_clicks"), Input({"type": "dtt-ai-bac", "i": MATCH}, "n_clicks"),
       State({"type": "dtt-ai-ly", "i": MATCH}, "value"), State("dtt-ai-lan", "data"), prevent_initial_call=True)(cb_y_kien)
    cb(Output("dtt-ai-tb", "children"), Output("dtt-ai-moi", "data", allow_duplicate=True), Input("dtt-ai-chay", "n_clicks"), State("dtt-ai-moi", "data"),
       prevent_initial_call=True, running=[(Output("dtt-ai-chay", "children"), "Đang mở lượt…", "Cho đội AI chạy")])(cb_chay)
    cb(Output("dtt-ai-gui-tb", "children"), Output("dtt-ai-moi", "data", allow_duplicate=True), Input("dtt-ai-gui", "n_clicks"), State("dtt-ai-lan", "data"),
       State("dtt-ai-nguoi", "value"), State("dtt-ai-moi", "data"), prevent_initial_call=True,
       running=[(Output("dtt-ai-gui", "disabled"), True, False), (Output("dtt-ai-gui", "children"), "Đang gửi…", "Gửi thử qua Zalo")])(cb_gui)
