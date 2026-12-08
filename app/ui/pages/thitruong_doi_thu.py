"""Tab "Đối thủ & khách hàng": bức tranh thị trường cộng từ Nhật ký thị trường (mọi phòng cùng xem). Cộng gộp ở `app/thi_truong/nhat_ky_tong_hop.py`.
Mỗi khối trả lời một câu hỏi bán hàng; số lấy từ lời sale hỏi được nên luôn ghi rõ trên bao nhiêu hộ."""
from __future__ import annotations

from datetime import timedelta

from dash import Input, Output, State, dcc, html
from dash.exceptions import PreventUpdate

from app import gia_fpt, gia_fpt_nhom
from app.thi_truong import nguon_dvkh as dv
from app.thi_truong import nhat_ky as nk
from app.thi_truong import nhat_ky_mau as mau
from app.thi_truong import nhat_ky_tong_hop as th
from app.thoi_gian import gio_viet_nam
from app.ui.components import callback_can_quyen, card, field, kpi, pct_vn, seg_control, so_vn
from app.ui.pages.thitruong_nhat_ky import thanh_thi_phan

KY = [("30", "30 ngày"), ("90", "90 ngày"), ("180", "6 tháng"), ("0", "Tất cả")]


def vung() -> list:
    loc = html.Div([field("Ghi trong", seg_control("dtt-dt-ky", KY, "90")),
                    field("Phường / xã", dcc.Dropdown(id="dtt-dt-phuong", options=[], placeholder="Mọi phường đã ghi")),
                    field("Phòng ghi", dcc.Dropdown(id="dtt-dt-phong", options=[], placeholder="Mọi phòng"))], className="dtt-hang dtt-loc")
    return [html.Div([card([loc, html.Div(id="dtt-dt-kpi", className="kpi-row kpi-5")], title="Đối thủ và khách hàng",
                           desc="Cộng từ các Nhật ký thị trường đã hoàn tất."),
                      dcc.Loading(html.Div(id="dtt-dt-than", className="nk-dt"), type="dot")], id="dtt-vung-dt", style={"display": "none"})]


def _doc(ky: str) -> list[dict]:
    ngay = int(ky or 90)
    return nk.ds(gio_viet_nam().date() - timedelta(days=ngay - 1) if ngay else None)


def _the_so(t: dict) -> list:
    ty = t["ky_nong"] * 100 / t["ho_tu_van"] if t["ho_tu_van"] else None
    gap = t["ho_gap"] * 100 / t["ho_ghe"] if t["ho_ghe"] else None
    return [kpi("Nhật ký", so_vn(t["so_nhat_ky"]), "đã hoàn tất"), kpi("Hộ gặp được", so_vn(t["ho_gap"]), f"{pct_vn(gap)} số hộ đã ghé"),
            kpi("Hợp đồng ký nóng", so_vn(t["ky_nong"]), f"{pct_vn(ty)} số hộ được tư vấn"), kpi("Data khách tiềm năng", so_vn(t["data_khtn"]), "để chăm tiếp"),
            kpi("Hộ đã hỏi mạng", so_vn(t["da_hoi"]), "cơ sở tính thị phần")]


def _ds_dem(ten: str, dem: list[tuple[str, int]], tong: int, phu: str = "") -> html.Div:
    """Danh sách có thanh: bao nhiêu nhật ký nhắc tới từng ý."""
    if not dem:
        return card(html.Div("Chưa ai ghi mục này.", className="nk-goi-y"), title=ten)
    lon = dem[0][1]
    dong = [html.Div([html.Span(chu, className="nk-dem-chu"), html.Div(html.I(style={"width": f"{n * 100 / lon:.0f}%"}), className="nk-dem-thanh"),
                      html.Span(f"{n}/{tong}", className="nk-dem-so")], className="nk-dem") for chu, n in dem[:7]]
    return card([*dong, html.Div(phu or "Số nhật ký có nhắc tới, trên tổng số nhật ký.", className="nk-goi-y")], title=ten)


def _thi_phan(ds: list[dict], t: dict) -> html.Div:
    dong = [html.Tr([html.Td([r["phuong"], html.Span("ít mẫu", className="badge warn nk-it") if r["it_mau"] and r["da_hoi"] else None]),
                     html.Td(so_vn(r["da_hoi"])), html.Td(thanh_thi_phan({k: r[k] for k in mau.NHA_MANG}, chu_giai=False), className="nk-o-thanh"),
                     *[html.Td(pct_vn(r[k])) for k in ("tp_fpt", "tp_viettel", "tp_vnpt")], html.Td(so_vn(r["ky_nong"]))]) for r in th.theo_phuong(ds)]
    dau = ("Phường / xã", "Hộ đã hỏi", "Chia thị phần", "FPT", "Viettel", "VNPT", "Ký nóng")
    return card([thanh_thi_phan(t["thi_phan"]),
                 html.Div(html.Table([html.Thead(html.Tr([html.Th(c) for c in dau])), html.Tbody(dong)], className="dtt-ss"), className="nk-cuon"),
                 html.Div(f"Theo số hộ sale đã hỏi, không phải số liệu chính thức. Dưới {th.MAU_IT} hộ ghi “ít mẫu”.", className="nk-goi-y")],
                title="Ai đang chiếm nhà khách?")


def _gia(ds: list[dict], phuong: str) -> html.Div:
    dong = th.bang_gia(ds)
    nhan = [v[0] for v in mau.O_GIA.values()]
    bang = (html.Div(html.Table([html.Thead(html.Tr([html.Th(c) for c in ("Ghi ngày", "Phường / xã", "Nhà mạng", *nhan, "Quà, thiết bị", "Phòng ghi")])),
                                 html.Tbody([html.Tr([html.Td(r["ngay"]), html.Td(r["phuong"]), html.Td(r["mang"]), *[html.Td(so_vn(r[k])) for k in mau.O_GIA],
                                                      html.Td(r["qua"]), html.Td(r["phong"])]) for r in dong[:30]])], className="dtt-ss"), className="nk-cuon")
            if dong else html.Div("Chưa ghi gói nào của đối thủ.", className="nk-goi-y"))
    fpt = ([html.Button("Xem giá FPT ở phường này để so", id="dtt-dt-gia-nut", n_clicks=0, className="btn nho"), dcc.Loading(html.Div(id="dtt-dt-gia"), type="dot")]
           if phuong else [html.Div("Chọn một phường ở ô lọc để so với giá FPT của phường đó.", className="nk-goi-y")])
    return card([bang, *fpt], title="Đối thủ đang chào giá nào?")


def _het_han(ds: list[dict]) -> html.Div:
    cac = th.het_han(ds, gio_viet_nam().date())
    if not any(x["so"] for x in cac):
        return card(html.Div("Chưa ai ghi tháng hết hạn của khách.", className="nk-goi-y"), title="Khi nào nên quay lại chốt khách?")
    lon = max(x["so"] for x in cac)
    dong = [html.Div([html.Span(f"Tháng {int(x['thang'][5:])}/{x['thang'][:4]}", className="nk-dem-chu"),
                      html.Div(html.I(style={"width": f"{x['so'] * 100 / lon:.0f}%"}), className="nk-dem-thanh"), html.Span(f"{so_vn(x['so'])} hộ", className="nk-dem-so"),
                      html.Span(", ".join(f"{p} {n}" for p, n in x["phuong"][:4]), className="nk-dem-phu")], className="nk-dem rong") for x in cac if x["so"]]
    return card([*dong, html.Div("Số hộ đang dùng mạng khác sắp hết hạn. Nên quay lại trước tháng đó 2 đến 4 tuần.", className="nk-goi-y")], title="Khi nào nên quay lại chốt khách?")


def _cach_lam(ds: list[dict]) -> html.Div:
    cac = th.theo_cach_lam(ds)
    if not cac:
        return card(html.Div("Chưa ai ghi cách đã làm.", className="nk-goi-y"), title="Cách làm nào ra số?")
    bang = html.Table([html.Thead(html.Tr([html.Th(c) for c in ("Cách tiếp cận", "Số buổi", "Hộ gặp", "Ký nóng / 100 hộ gặp", "Data / 100 hộ gặp")])),
                       html.Tbody([html.Tr([html.Td(r["cach"]), html.Td(so_vn(r["so"])), html.Td(so_vn(r["ho_gap"])), html.Td(so_vn(r["ky_100"], 1)),
                                            html.Td(so_vn(r["data_100"], 1))]) for r in cac])], className="dtt-ss")
    return card([html.Div(bang, className="nk-cuon"), html.Div("Một buổi dùng nhiều cách thì tính cho từng cách. Ít buổi thì chỉ để tham khảo.", className="nk-goi-y")],
                title="Cách làm nào ra số?")


def _ghi_chu(ds: list[dict]) -> html.Div:
    cac = th.ghi_chu(ds)
    if not cac:
        return card(html.Div("Chưa có ghi chú.", className="nk-goi-y"), title="Trưởng phòng ghi gì?")
    return card([html.Div([html.Div(f"{x['ngay']:%d/%m} · {x['phong']} · {x['phuong']} · {x['khu']}", className="nk-goi-y"),
                           *[html.Div([html.B(f"{a}: "), b]) for a, b in x["dong"]]], className="nk-ghi") for x in cac], title="Trưởng phòng ghi gì?")


def noi_dung(ds: list[dict], phuong: str = "") -> list:
    if not ds:
        return [card(html.Div(["Chưa có nhật ký nào trong khoảng này. Trưởng phòng ghi ở tab ", html.B("Nhật ký thị trường"),
                               " (nhóm Đi thực địa); ghi xong là số hiện ở đây."], className="nk-trong"))]
    t = th.tong(ds)
    n = t["so_nhat_ky"]
    y = lambda ten, k, phu="": _ds_dem(ten, th.dem_chon(ds, k), n, phu)                                       # noqa: E731
    return [_thi_phan(ds, t), _gia(ds, phuong), _het_han(ds),
            html.Div([y("Khách than gì về mạng đang dùng?", "than_phien"), y("Vì sao chưa chọn FPT?", "tu_choi"), y("Vì sao chọn FPT?", "chon_fpt")], className="nk-ba"),
            _cach_lam(ds),
            html.Div([y("Khu này ai ở?", "dan_cu"), y("Khách làm nghề gì?", "nghe"), y("Thói quen, sở thích", "thoi_quen")], className="nk-ba"),
            html.Div([y("Đối thủ đang làm gì?", "doi_thu_lam"), y("Cơ hội sắp tới", "co_hoi"), y("Vướng hạ tầng", "vuong")], className="nk-ba"),
            _ghi_chu(ds)]


def khoi_phuong(ten_phuong: str) -> list:
    """Tóm tắt nhật ký của một phường, dùng trong cửa sổ chi tiết địa bàn."""
    ds = th.loc(nk.ds(), ten_phuong)
    if not ds:
        return [html.H3("Từ nhật ký thị trường"), html.Div("Chưa có nhật ký nào ghi ở phường này.", className="nk-goi-y")]
    t = th.tong(ds)
    than = ", ".join(f"{c} ({n})" for c, n in th.dem_chon(ds, "than_phien")[:3])
    choi = ", ".join(f"{c} ({n})" for c, n in th.dem_chon(ds, "tu_choi")[:3])
    gia = [f"{r['mang']}: " + " · ".join(c for c in (f"{r['toc_do']} Mbps" if r["toc_do"] else "", f"{so_vn(r['gia'])} nghìn/tháng" if r["gia"] else "", r["qua"]) if c)
           for r in th.bang_gia(ds)[:4]]
    return [html.H3(f"Từ nhật ký thị trường ({t['so_nhat_ky']} lần ghi, mới nhất {max(x['ngay'] for x in ds):%d/%m})"),
            html.P(f"Thị phần theo {so_vn(t['da_hoi'])} hộ đã hỏi:" + (" (ít mẫu)" if 0 < t["da_hoi"] < th.MAU_IT else "")), thanh_thi_phan(t["thi_phan"]),
            html.P(f"Gặp {so_vn(t['ho_gap'])} hộ, ký nóng {so_vn(t['ky_nong'])}, data {so_vn(t['data_khtn'])}."),
            html.P(f"Khách than: {than}.") if than else None, html.P(f"Chưa chọn FPT vì: {choi}.") if choi else None,
            html.Div([html.P("Giá đối thủ ghi gần đây:"), html.Ul([html.Li(g) for g in gia])], className="dtt-ly") if gia else None]


def bang_gia_fpt(phuong: str):
    """Giá gói Internet đơn (nhóm cá nhân + gia đình của trang Tra cứu giá) ở đúng phường, để so cùng loại với gói đối thủ."""
    ten = dv.khoa(th.ten_phuong(phuong))
    try:
        ds = gia_fpt.danh_sach_phuong(gia_fpt.TINH_MAC_DINH)
        ma = next((p["id"] for p in ds if dv.khoa(p["ten"]) == ten or ten.endswith(dv.khoa(p["ten"]))), None)
        if ma is None:
            return html.Div("Không tìm thấy phường này bên bảng giá FPT. Xem ở mục Tra cứu giá.", className="nk-goi-y")
        nhom = gia_fpt_nhom.chia_nhom(gia_fpt.goi_theo_phuong(gia_fpt.TINH_MAC_DINH, ma)["goi"])
    except gia_fpt.LoiGia as e:
        return html.Div(str(e), className="nk-goi-y")
    chon = {g["code"]: g for nhan in ("Internet cá nhân", "Internet gia đình") for g in nhom.get(nhan, []) if g["gia"]}
    goi = sorted(chon.values(), key=lambda g: (g["gia"], g["ten"]))
    bang = html.Table([html.Thead(html.Tr([html.Th(c) for c in ("Gói FPT", "Tốc độ (xuống / lên)", "Giá tháng (nghìn đ)")])),
                       html.Tbody([html.Tr([html.Td(g["ten"]), html.Td(g["toc_do"] or "–"), html.Td(so_vn(g["gia"] / 1000))]) for g in goi])], className="dtt-ss")
    return [html.Div(bang, className="nk-cuon"), html.Div("Chỉ gói Internet đơn. Combo và phí lắp xem ở mục Tra cứu giá.", className="nk-goi-y")]


# ------------------------------------------------------------------ callback
def cb_xem(tab, ky, phuong, phong, _lam=None):
    """(thẻ số, nội dung, lựa chọn phường, lựa chọn phòng)."""
    if tab != "dt":
        raise PreventUpdate
    tat = _doc(ky)
    ten = sorted({th.ten_phuong(x["phuong"]): x["phuong"] for x in tat}.items())
    ds = th.loc(tat, phuong or "", phong or "")
    return (_the_so(th.tong(ds)) if ds else []), noi_dung(ds, phuong or ""), [{"label": a, "value": b} for a, b in ten], sorted({x["phong_code"] for x in tat})


def cb_gia(n, phuong):
    if not n or not phuong:
        raise PreventUpdate
    return bang_gia_fpt(phuong)


def register(app):
    cb = callback_can_quyen(app, "duoc_di_thi_truong")
    cb(Output("dtt-dt-kpi", "children"), Output("dtt-dt-than", "children"), Output("dtt-dt-phuong", "options"), Output("dtt-dt-phong", "options"),
       Input("dtt-tab", "value"), Input("dtt-dt-ky", "value"), Input("dtt-dt-phuong", "value"), Input("dtt-dt-phong", "value"), Input("dtt-nk-lam", "data"))(cb_xem)
    cb(Output("dtt-dt-gia", "children"), Input("dtt-dt-gia-nut", "n_clicks"), State("dtt-dt-phuong", "value"), prevent_initial_call=True)(cb_gia)
