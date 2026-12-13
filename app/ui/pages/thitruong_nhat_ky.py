"""Tab "Nhật ký thị trường": khu cần ghi (của phòng mình), nhật ký đã ghi (mọi phòng), hộp thoại ghi / xem. Form ở `thitruong_nk_form.py`.
Quyền kiểm lại ở `app/thi_truong/nhat_ky.py` cho từng thao tác; ẩn nút chỉ là cho gọn."""
from __future__ import annotations

from dash import ALL, ClientsideFunction, Input, Output, State, clientside_callback, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.thi_truong import dia_ban as db
from app.thi_truong import nguon_dvkh as dv
from app.thi_truong import nhat_ky as nk
from app.thi_truong import nhat_ky_mau as mau
from app.thi_truong import nhat_ky_tong_hop as th
from app.thi_truong import quyen
from app.thoi_gian import gio_viet_nam
from app.ui.components import alert, callback_can_quyen, card, cua_so, field, modal, so_vn
from app.ui.pages import thitruong_nk_form as form
from app.ui.pages import thitruong_tri_nho as tn

QUYEN = "duoc_di_thi_truong"
TOI_DA_HIEN = 40


def _thu(ngay) -> str:
    return ("Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật")[ngay.weekday()] + f" {ngay:%d/%m}"


def thanh_thi_phan(tp: dict, chu_giai: bool = True) -> html.Div:
    """Thanh một dòng chia theo nhà mạng. `tp` = {khoá nhà mạng: số hộ}."""
    tong = sum(tp.get(k) or 0 for k in mau.NHA_MANG)
    if not tong:
        return html.Div("Chưa ghi thị phần.", className="nk-goi-y")
    phan = [(k, ten, (tp.get(k) or 0) * 100 / tong) for k, ten in mau.NHA_MANG.items() if tp.get(k)]
    thanh = html.Div([html.I(style={"width": f"{p:.1f}%", "background": mau.MAU_NHA_MANG[k]}, title=f"{ten}: {p:.0f}%") for k, ten, p in phan], className="nk-thanh")
    giai = html.Div([html.Span([html.I(style={"background": mau.MAU_NHA_MANG[k]}), f"{ten} {p:.0f}%"]) for k, ten, p in phan], className="nk-giai") if chu_giai else None
    return html.Div([thanh, giai])


def _the_can_ghi(x: dict) -> html.Div:
    nhap = x["nk_id"] is not None
    mo = html.Button("Ghi tiếp" if nhap else "Ghi nhật ký", id={"type": "dtt-nk-mo", "khu": x["khu_id"], "nk": 0}, n_clicks=0, className="btn primary")
    bo = dcc.ConfirmDialogProvider(html.Button("Không đi khu này", className="btn nho"), id={"type": "dtt-nk-bo", "khu": x["khu_id"]},
                                   message=f"Đánh dấu KHÔNG ĐI khu “{x['khu_ten']}” ngày {x['ngay']:%d/%m}? App sẽ không nhắc ghi nhật ký khu này nữa.")
    return html.Div([
        html.Div([html.Span(_thu(x["ngay"]), className="nk-ngay"), html.Span(x["phong"], className="badge muted"), html.Span("Đang ghi dở", className="badge warn") if nhap else None]),
        html.Div(x["khu_ten"], className="nk-the-ten"),
        html.Div(f"{th.ten_phuong(x['phuong'])} · {x['so_sale']} sale · {x['so_diem']} điểm đã ghi", className="nk-goi-y"),
        html.Div([mo, bo], className="nk-nut"),
    ], className="nk-the can")


def ve_can_ghi() -> list:
    ds = nk.can_ghi(current_user, gio_viet_nam())
    if not ds:
        return [html.Div("Không còn khu nào chờ ghi. Buổi mới đăng ký sẽ tự hiện ở đây từ ngày đi.", className="nk-trong")]
    return [html.Div(f"{len(ds)} khu chờ ghi. Ghi ngay trong ngày thì nhớ chính xác nhất.", className="nk-goi-y"), html.Div([_the_can_ghi(x) for x in ds], className="nk-luoi-the")]


def _so_chinh(x: dict) -> str:
    return (f"Ký nóng {so_vn(x['ky_nong'])} · Data {so_vn(x['data_khtn'])} · Tư vấn {so_vn(x['ho_tu_van'])} / gặp {so_vn(x['ho_gap'])} / ghé {so_vn(x['ho_ghe'])} hộ"
            + (f" · Tiếp cận: {mau.TIEP_CAN[x['tiep_can']].lower()}" if x["tiep_can"] else ""))


def _sau(x: dict, df, den) -> str:
    kq = th.sau_buoi(x, df, den)
    chu = [f"{n} ngày: {v} hợp đồng" for n, v in kq.items() if v is not None]
    return f"{x['phong_code']} bán ở phường này sau " + ", ".join(chu) if chu else ""


def ve_ds(phong: str = "", phuong: str = "") -> list:
    """Nhật ký đã hoàn tất của mọi phòng."""
    ds = th.loc(nk.ds(), phuong or "", phong or "")
    if not ds:
        return [html.Div("Chưa có nhật ký nào theo bộ lọc này.", className="nk-trong")]
    den = db.ngay_cuoi(gio_viet_nam().date())
    df = db.doc(den) if den else None
    ra = []
    for x in ds[:TOI_DA_HIEN]:
        sua = nk.duoc_sua(current_user, x["phong_code"])
        sau = _sau(x, df, den)
        ra.append(html.Div([
            html.Div([html.Span(_thu(x["ngay"]), className="nk-ngay"), html.Span(x["phong_code"], className="badge muted")]),
            html.Div(f"{th.ten_phuong(x['phuong'])} · {x['khu_ten']}", className="nk-the-ten"),
            html.Div(_so_chinh(x), className="nk-so-chinh"),
            thanh_thi_phan(x),
            html.Div(sau, className="nk-goi-y") if sau else None,
            html.Div([html.Button("Xem", id={"type": "dtt-nk-xem", "nk": x["id"]}, n_clicks=0, className="btn nho"),
                      html.Button("Sửa", id={"type": "dtt-nk-mo", "khu": 0, "nk": x["id"]}, n_clicks=0, className="btn nho") if sua else None], className="nk-nut"),
        ], className="nk-the"))
    thua = f"Đang hiện {TOI_DA_HIEN} nhật ký mới nhất trong {len(ds)}. Lọc theo phòng hoặc phường để xem thêm." if len(ds) > TOI_DA_HIEN else ""
    return [html.Div(ra, className="nk-luoi-the"), html.Div(thua, className="nk-goi-y") if thua else None]


def xem(x: dict) -> list:
    """Nội dung chỉ đọc của một nhật ký (mọi phòng đều xem được)."""
    t = x["them"]
    dong = [("Kết quả", _so_chinh(x))]
    dong += [(mau.CHON[k][0], ", ".join(mau.CHON[k][1][m] for m in t[k] if m in mau.CHON[k][1])) for k in mau.CHON if t.get(k)]
    dong += [(mau.CHU[k][0], t[k]) for k in mau.CHU if t.get(k)]
    het = [(f"T{int(m[5:])}/{m[:4]}" if m != "chua_ro" else "chưa rõ tháng") + f": {n} hộ" for m, n in sorted(t.get("het_han", {}).items())]
    if het:
        dong.append(("Hộ sắp hết hạn", ", ".join(het)))
    qt = [f"{nhan}: {t[k]} hộ" for k, nhan in mau.QUAN_TAM.items() if t.get(k)]
    if qt:
        dong.append(("Hỏi thêm", ", ".join(qt)))
    if t.get("quay_lai"):
        thang = t.get("quay_lai_thang")
        dong.append(("Quay lại", mau.QUAY_LAI[t["quay_lai"]] + (f" · tháng {int(thang[5:])}/{thang[:4]}" if thang else "")))
    gia = [html.Li(" · ".join(c for c in (g.get("mang"), f"{g['toc_do']} Mbps" if g.get("toc_do") else "", f"{so_vn(g['gia'])} nghìn/tháng" if g.get("gia") else "",
                                         f"trả trước {g['tra_truoc']} tháng" if g.get("tra_truoc") else "", f"tặng {g['tang']} tháng" if g.get("tang") else "",
                                         f"phí lắp {so_vn(g['phi_lap'])} nghìn" if g.get("phi_lap") is not None else "", g.get("qua", "")) if c)) for g in t.get("gia", [])]
    return [html.Div(f"{x['phong_code']} · đi ngày {x['ngay']:%d/%m/%Y} · sửa lần cuối {x['sua_luc']:%H:%M %d/%m}", className="nk-goi-y"), thanh_thi_phan(x),
            html.Table(html.Tbody([html.Tr([html.Th(a), html.Td(b)]) for a, b in dong]), className="dtt-ss nk-xem"),
            html.Div([html.H4("Giá và ưu đãi đối thủ"), html.Ul(gia)], className="dtt-ly") if gia else None]


def _roi_mang(phuong: str) -> str:
    kq = dv.bang(gio_viet_nam().date())
    x = dv.cua_phuong(kq, th.ten_phuong(phuong))
    if not x or x.get("roi_pct") is None:
        return ""
    ngay = kq["moc"]["roi_mang"]
    return f"Rời mạng của phường: {so_vn(x['roi_pct'], 2)}% (số chốt {ngay:%d/%m/%Y})." if ngay else f"Rời mạng của phường: {so_vn(x['roi_pct'], 2)}%."


def vung() -> list:
    phong = quyen.phong_cua(current_user)
    can = card([html.Div(id="dtt-nk-can"), html.Button("+ Ghi cho buổi không đăng ký", id="dtt-nk-ngoai", n_clicks=0, className="btn nho")],
               title="Cần ghi", desc="Mỗi khu đã đăng ký đi là một nhật ký. Ghi dở thì bấm Lưu nháp rồi ghi tiếp sau.")
    loc = html.Div([field("Phòng", dcc.Dropdown(id="dtt-nk-loc-phong", options=quyen.phong_ap_dung(), placeholder="Mọi phòng")),
                    field("Phường / xã", dcc.Dropdown(id="dtt-nk-loc-phuong", options=[], placeholder="Mọi phường"))], className="dtt-hang dtt-loc")
    hop = html.Div([html.Div(id="dtt-nk-than"), html.Div(id="dtt-nk-loi", className="nk-loi")])
    return [
        html.Div([html.Div(id="dtt-nk-tb"), can if phong else None, tn.khung_day_khu_vuc(),
                  card([loc, html.Div(id="dtt-nk-ds")], title="Nhật ký đã ghi", desc="Của mọi phòng, để cùng nắm thị trường.")],
                 id="dtt-vung-nk", style={"display": "none"}),
        html.Div(modal("dtt-nk-md", "Nhật ký thị trường", [hop], nut_chinh="Hoàn tất",
                       nut_phu=html.Button("Lưu nháp", id="dtt-nk-md-nhap", n_clicks=0, className="btn")), className="nk-hop"),
        cua_so("dtt-nk-xem-md"),
        dcc.Store(id="dtt-nk-goc"), dcc.Store(id="dtt-nk-lam", data=0), dcc.Store(id="dtt-nk-buoc"), dcc.Store(id="dtt-ve-nk"), dcc.Store(id="dtt-ve-nk2"),
    ]


def nhac_cho_truong_phong():
    """Dải nhắc đầu trang khi trưởng phòng còn khu chưa ghi nhật ký (Ban Giám đốc không bị nhắc)."""
    if quyen.la_bgd(current_user):
        return html.Div(id="dtt-nk-nhac", n_clicks=0)
    n = len(nk.can_ghi(current_user, gio_viet_nam()))
    return html.Button(f"Phòng bạn còn {n} khu chưa ghi nhật ký thị trường. Bấm để ghi →" if n else "", id="dtt-nk-nhac", n_clicks=0,
                       className="nk-nhac", style={} if n else {"display": "none"})


# ------------------------------------------------------------------ callback
def cb_ds(tab, phong, phuong, _lam):
    """(danh sách đã ghi, lựa chọn phường)."""
    if tab != "nk":
        raise PreventUpdate
    ten = sorted({th.ten_phuong(x["phuong"]): x["phuong"] for x in nk.ds()}.items())
    return ve_ds(phong, phuong), [{"label": a, "value": b} for a, b in ten]


def cb_can(tab, lam):
    if tab != "nk" or not quyen.phong_cua(current_user):
        raise PreventUpdate
    return ve_can_ghi()


def cb_mo(_mo, _ngoai):
    """Mở hộp ghi. Trả (lớp hộp, gốc nhật ký, nội dung, lỗi)."""
    t = ctx.triggered_id
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    now = gio_viet_nam()
    if t == "dtt-nk-ngoai":
        if not quyen.phong_cua(current_user):
            raise PreventUpdate
        return "modal mo", {"moi": True}, form.than_form(None, now.date()), None
    try:
        g = nk.ngu_canh(current_user, t["nk"] or None, t["khu"] or None, now)
    except nk.LoiNhatKy as e:
        return "modal mo", None, None, alert(str(e), "bad")
    if not g["sua"]:
        raise PreventUpdate
    goc = {"nk_id": g["nk_id"]} if g["nk_id"] else {"khu_id": g["khu_id"]}
    return "modal mo", goc, form.than_form(g, now.date(), nk.tu_dong(g["buoi_id"]), _roi_mang(g["phuong"])), None


def gom(states: list) -> dict:
    """Gom giá trị các ô của form (`ctx.states_list`) thành dạng `nhat_ky.chuan` đọc."""
    tho: dict = {"so": {}, "chon": {}, "chu": {}, "thang": {}, "gia": [{} for _ in range(mau.SO_DONG_GIA)], "goc": {}}
    vao = {"nk-so": "so", "nk-nhieu": "chon", "nk-mot": "chon", "nk-chu": "chu", "nk-thang": "thang", "nk-goc": "goc"}
    for nhom in states:
        for o in nhom if isinstance(nhom, list) else [nhom]:
            i, v = o.get("id"), o.get("value")
            if not isinstance(i, dict):
                continue
            if i["type"] == "nk-gia":
                tho["gia"][i["i"]][i["k"]] = v
            else:
                tho[vao[i["type"]]][i["k"]] = v
    return tho


def cb_luu(_nhap, _xong, goc, ngay_ngoai, *_o):
    """Lưu nháp hoặc hoàn tất. Trả (lỗi trong hộp, lớp hộp, thông báo ngoài trang, lần làm mới, bước cần sửa)."""
    if not ctx.triggered or not ctx.triggered[0]["value"] or not goc:
        raise PreventUpdate
    hoan_tat = ctx.triggered_id == "dtt-nk-md-ok"
    tho = gom(ctx.states_list[2:])
    if goc.get("moi"):
        goc = {**tho["goc"], "ngay": (ngay_ngoai or [None])[0]}
    try:
        nk.luu(current_user, goc, tho, hoan_tat, gio_viet_nam())
    except nk.LoiNhatKy as e:
        return alert(str(e), "bad"), no_update, no_update, no_update, {"buoc": e.buoc, "lan": (_nhap or 0) + (_xong or 0)}
    tin = "Đã hoàn tất nhật ký." if hoan_tat else "Đã lưu nháp. Nhật ký chưa tính vào tổng hợp cho tới khi bấm Hoàn tất."
    return None, "modal", alert(tin, "ok"), f"{ctx.triggered_id}-{(_nhap or 0)}-{(_xong or 0)}-{gio_viet_nam():%H%M%S%f}", no_update


def cb_dong(_huy, _x):
    return "modal"


def cb_khong_di(_n):
    t = ctx.triggered_id
    if not isinstance(t, dict) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    try:
        nk.khong_di(current_user, t["khu"], gio_viet_nam())
    except nk.LoiNhatKy as e:
        return alert(str(e), "bad"), no_update
    return alert("Đã đánh dấu không đi.", "ok"), f"bo-{t['khu']}"


def cb_xem(_n):
    t = ctx.triggered_id
    if not isinstance(t, dict) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    x = nk.mot(t["nk"])
    if x is None or x["trang_thai"] != "xong":
        raise PreventUpdate
    return "modal mo", f"{th.ten_phuong(x['phuong'])} · {x['khu_ten']}", xem(x)


def register(app):
    cb = callback_can_quyen(app, QUYEN)
    cb(Output("dtt-nk-can", "children"), Input("dtt-tab", "value"), Input("dtt-nk-lam", "data"))(cb_can)
    cb(Output("dtt-nk-ds", "children"), Output("dtt-nk-loc-phuong", "options"), Input("dtt-tab", "value"), Input("dtt-nk-loc-phong", "value"),
       Input("dtt-nk-loc-phuong", "value"), Input("dtt-nk-lam", "data"))(cb_ds)
    cb(Output("dtt-nk-md", "className"), Output("dtt-nk-goc", "data"), Output("dtt-nk-than", "children"), Output("dtt-nk-loi", "children"),
       Input({"type": "dtt-nk-mo", "khu": ALL, "nk": ALL}, "n_clicks"), Input("dtt-nk-ngoai", "n_clicks"), prevent_initial_call=True)(cb_mo)
    o = [State({"type": t, "k": ALL}, "value") for t in ("nk-so", "nk-nhieu", "nk-mot", "nk-chu", "nk-thang", "nk-goc")]
    o.append(State({"type": "nk-gia", "i": ALL, "k": ALL}, "value"))
    cb(Output("dtt-nk-loi", "children", allow_duplicate=True), Output("dtt-nk-md", "className", allow_duplicate=True), Output("dtt-nk-tb", "children"),
       Output("dtt-nk-lam", "data"), Output("dtt-nk-buoc", "data"), Input("dtt-nk-md-nhap", "n_clicks"), Input("dtt-nk-md-ok", "n_clicks"),
       State("dtt-nk-goc", "data"), State({"type": "nk-goc-ngay", "k": ALL}, "date"), *o, prevent_initial_call=True,
       running=[(Output("dtt-nk-md-ok", "disabled"), True, False), (Output("dtt-nk-md-nhap", "disabled"), True, False)])(cb_luu)
    cb(Output("dtt-nk-md", "className", allow_duplicate=True), Input("dtt-nk-md-huy", "n_clicks"), Input("dtt-nk-md-dong", "n_clicks"), prevent_initial_call=True)(cb_dong)
    cb(Output("dtt-nk-tb", "children", allow_duplicate=True), Output("dtt-nk-lam", "data", allow_duplicate=True),
       Input({"type": "dtt-nk-bo", "khu": ALL}, "submit_n_clicks"), prevent_initial_call=True)(cb_khong_di)
    cb(Output("dtt-nk-xem-md", "className"), Output("dtt-nk-xem-md-tieu-de", "children"), Output("dtt-nk-xem-md-than", "children"),
       Input({"type": "dtt-nk-xem", "nk": ALL}, "n_clicks"), prevent_initial_call=True)(cb_xem)
    cb(Output("dtt-nk-xem-md", "className", allow_duplicate=True), Input("dtt-nk-xem-md-dong", "n_clicks"), Input("dtt-nk-xem-md-nen", "n_clicks"), prevent_initial_call=True)(cb_dong)
    cb(Output("dtt-tab", "value"), Input("dtt-nk-nhac", "n_clicks"), prevent_initial_call=True)(lambda n: "nk" if n else no_update)
    clientside_callback(ClientsideFunction(namespace="nk", function_name="moi"), Output("dtt-ve-nk", "data"), Input("dtt-nk-than", "children"))
    clientside_callback(ClientsideFunction(namespace="nk", function_name="buoc"), Output("dtt-ve-nk2", "data"), Input("dtt-nk-buoc", "data"))
