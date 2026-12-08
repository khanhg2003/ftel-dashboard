"""Tab "Tổng quan" của trang "Đi thị trường": bộ lọc, thẻ số, bản đồ nhiệt theo phường, số theo tháng, phường ưu tiên.
Ban Giám đốc và trưởng phòng đều xem (CEO chốt 08/12/2026); số Dịch vụ khách hàng chỉ Ban Giám đốc, chặn ở máy chủ (`bgd`)."""
from __future__ import annotations

import plotly.graph_objects as go
from dash import ClientsideFunction, Input, Output, clientside_callback, dcc, html
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.thi_truong import ban_do_nhiet as nhiet
from app.thi_truong import dia_ban as db
from app.thi_truong import nang_luc as nl
from app.thi_truong import nguon_dvkh as dv
from app.thi_truong import quyen
from app.thoi_gian import gio_viet_nam
from app.ui.components import callback_can_quyen, card, field, kpi, pct_vn, seg_control, so_vn
from app.ui.luoi import bang
from app.ui.pages import thitruong_dia_ban as tab_db


def _loc(thang: list[str]) -> html.Div:
    return html.Div([field("Khu vực", seg_control("dtt-tq-khu", tab_db.KHU_CHON, "")),
                     field("Phường / xã", dcc.Dropdown(id="dtt-tq-phuong", options=[], placeholder="Tất cả phường, xã")),
                     field("POP", dcc.Dropdown(id="dtt-tq-pop", options=[], placeholder="Tất cả POP")),
                     field("Kỳ", dcc.Dropdown(id="dtt-tq-thang", options=tab_db.chon_ky(thang), value="", clearable=False))], className="dtt-hang dtt-loc")


def _the_ban_do() -> html.Div:
    return card([seg_control("dtt-nhiet-cs", list(nhiet.CHI_SO), "online"),
                 html.Div(id="dtt-nhiet-giai", className="dtt-chu-giai"),
                 html.Div(id="dtt-map-nhiet", className="dtt-map"),
                 html.Div(id="dtt-nhiet-phu", className="desc"),
                 dcc.Store(id="dtt-nhiet-bd"), dcc.Store(id="dtt-nhiet-chon"), dcc.Store(id="dtt-ve3")],
                title="Bản đồ theo phường, xã", desc="Chọn chỉ số để tô màu. Rê chuột vào một phường để xem các số của phường đó, bấm để mở chi tiết.")


def vung(thang: list[str]) -> list:
    bgd = quyen.la_bgd(current_user)
    ten = tab_db.TEN_GON
    return [html.Div([
        card([_loc(thang), html.Div(id="dtt-tq-moc", className="desc dtt-dp-moc"), html.Div(id="dtt-tq-kpi", className="kpi-row kpi-5")], title="Tổng quan thị trường"),
        _the_ban_do(),
        card(dcc.Loading(dcc.Graph(id="dtt-tq-hinh", config={"displayModeBar": False}), type="dot"), title="Hợp đồng tạo và online theo tháng", desc="Theo các ô lọc phía trên."),
        html.Div([card(bang("dtt-tq-tiem", [{**ten, "headerName": "Phường / xã"}, {"field": "khu_ten", "headerName": "Khu vực", "width": 105},
                                            tab_db._so("diem", "Tiềm năng", 110, tab_db.DIEM, tab_db.TIP_TIEM_NANG), tab_db._so("online", "Online", 85)]),
                       title="Phường tiềm năng nhất", desc="Bán tốt và đang lên, theo ô Khu vực và Kỳ. Xem đủ ở tab Phường / xã."),
                  card(bang("dtt-tq-can", [{**ten, "headerName": "Phường / xã"}, tab_db._so("can_di", "Cần đi", 95, tab_db.DIEM, tab_db.TIP_CAN_DI),
                                           {"field": "lan_di", "headerName": "Lần đi gần nhất", "width": 150}]),
                       title="Phường cần đi nhất (Đà Nẵng)", desc="Bị đơn vị ngoài bán vào, mình giảm, hoặc lâu chưa ai xuống.")], className="dtt-doi"),
        html.Div(card([html.Div(id="dtt-tq-dvkh"), bang("dtt-tq-giu", tab_db.cot_giu())], title="Phường cần giữ khách nhất (Đà Nẵng)",
                      desc="Rời mạng, khiếu nại, nguy cơ rời mạng, nợ cước cao hơn mức chung. Nên đi cùng Dịch vụ khách hàng."), style={} if bgd else {"display": "none"}),
    ], id="dtt-vung-tq", style={"display": "none"})]


# ------------------------------------------------------------------ số liệu
def loc_dia_ban(df, phuong: str | None, pop: str | None):
    """Thu hẹp theo ô Phường / xã ("khu|tên") và ô POP."""
    if phuong:
        khu, _, ten = phuong.partition("|")
        df = df[(df.khu == khu) & (df.phuong == ten)]
    return df[df["pop"] == pop] if pop else df


def lua_chon(khu: str, phuong: str | None) -> tuple[list[dict], list[dict]]:
    """(lựa chọn phường, lựa chọn POP) theo khu vực; POP thu theo phường đang chọn."""
    den, df = tab_db._du_lieu()
    if den is None:
        return [], []
    df = df[df.khu == khu] if khu else df
    cap = sorted(df.loc[df.phuong != "", ["khu", "phuong"]].drop_duplicates().itertuples(index=False, name=None), key=lambda x: (x[0], db.ten_dep(x[1])))
    pop = loc_dia_ban(df, phuong, None)["pop"]
    return ([{"label": f"{db.ten_dep(p)} · {db.TEN_KHU[k]}", "value": f"{k}|{p}"} for k, p in cap],
            [{"label": p, "value": p} for p in sorted(set(pop[pop != ""]))])


def the_port(khu: str, pops: set | None = None, phuong: str = "", df=None):
    """Thẻ "Port còn trống", theo lần chốt mới nhất của từng POP; `pops` thu theo ô POP. Lọc một phường thì lấy đúng số của phường đó trên bản đồ."""
    if phuong:
        x = nhiet.port_phuong(df).get(dv.khoa(phuong.partition("|")[2]))
        if not x or not x["du"]:
            return kpi("Port còn trống", "Chưa đủ số", "Chưa có đủ file hộp cáp của phường này")
        nguon = "theo bảng port nạp tay" if x.get("tay") else "của hộp cáp trong ranh phường"
        return kpi("Port còn trống", so_vn(x["trong"]), f"trên {so_vn(x['tong'])} port {nguon}")
    p = nl.doc_port_moi()
    if len(p) and khu:
        p = p[p["pop"].str.startswith(khu)]
    if len(p) and pops is not None:
        p = p[p["pop"].isin(pops)]
    if not len(p):
        return kpi("Port còn trống", "Chưa có", "Chưa nạp số port cho khu đang lọc")
    return kpi("Port còn trống", so_vn(p.trong.sum()), f"trên {so_vn(p.tong.sum())} port của {so_vn(len(p))} POP, chốt tới {p.ngay.max():%d/%m}")


def tong_quan(khu: str, thang: str, phuong: str = "", pop: str = "", bgd: bool = False):
    """(dòng mốc, thẻ số, biểu đồ, top phường tiềm năng, top phường cần đi, dòng mốc DVKH, top phường cần giữ khách).
    Thẻ số và biểu đồ theo mọi ô lọc; các bảng xếp hạng phường chỉ theo Khu vực và Kỳ (lọc còn một nơi thì không xếp hạng được)."""
    den, df = tab_db._du_lieu()
    if den is None:
        return "Chưa có hợp đồng nào.", [], go.Figure(), [], [], None, []
    hep = loc_dia_ban(df, phuong, pop)
    t = db.tom_tat(hep, khu, thang)
    pops = set(hep.loc[(hep["pop"] != "") & ((hep.khu == khu) if khu else True), "pop"]) if phuong or pop else None
    the = [kpi("Hợp đồng tạo", so_vn(t["tao"]), f"{so_vn(t['so_phuong'])} phường, xã có hợp đồng"), kpi("Online", so_vn(t["online"]), "theo ngày online trong kỳ"),
           kpi("Tỷ lệ online", pct_vn(t["ty_le"]), f"{so_vn(t['online_lua'])} trong {so_vn(t['tao'])} hợp đồng tạo đã online"),
           kpi("POP có hợp đồng", so_vn(t["so_pop"]), f"{pct_vn(t['co_pop'])} hợp đồng có mã POP"), the_port(khu, pops, "" if pop else phuong, df)]
    phuong_bang = tab_db.them_can_di(db.bang(df, "phuong", khu, thang, den), tab_db._can_di())
    can = sorted((r for r in phuong_bang if r["can_di"] is not None), key=lambda r: -r["can_di"])[:8]
    moc_dv, giu = None, []
    if bgd:
        kq = dv.bang(gio_viet_nam().date())
        moc_dv = tab_db._moc_dvkh(kq)
        giu = [] if khu == "QNM" else tab_db.dong_giu(phuong_bang, kq)           # DVKH chỉ có Đà Nẵng
    moc = " ".join(x for x in (tab_db._moc(df, den, thang), tab_db._canh_bao_ngoai()) if x)
    return moc, the, tab_db.hinh_thang(db.theo_thang(hep, khu)), [r for r in phuong_bang if r["diem"] is not None][:8], can, moc_dv, giu


def _dong_chu(ten: str, x: dict) -> list[str]:
    """Các dòng hiện khi rê chuột vào một phường."""
    r, port = x["dong"], x["port"]
    it_mau = r["tao"] < db.MAU_TOI_THIEU
    ra = [ten, f"Hợp đồng tạo {so_vn(r['tao'])} · online {so_vn(r['online'])}",
          f"Tỷ lệ online {pct_vn(r['ty_le'])}{' (ít hợp đồng)' if it_mau else ''} · đà tăng {'–' if r['da_tang'] is None else pct_vn(r['da_tang'], True)}",
          "Tiềm năng: chưa đủ mẫu" if r["diem"] is None else f"Tiềm năng {r['diem']} / 100"]
    if r["phong_chinh"]:
        ra.append(f"Phòng bán nhiều: {r['phong_chinh']}")
    if not port:
        ra.append("Chưa có số port")
    elif port["du"]:
        ra.append(f"Port trống {so_vn(port['trong'])} / {so_vn(port['tong'])}{' (bảng nạp tay)' if port.get('tay') else ''}")
    else:
        ra.append(f"Port: chưa đủ số, mới có hộp cáp cho {pct_vn(port['phu'])} hợp đồng")
    return ra


def _chu_giai_mau(chi_so: str, giai: list[tuple]) -> list:
    if not giai:
        return []
    don_vi = "%" if chi_so in ("ty_le", "port") else ""
    chu = lambda v: so_vn(v, 0 if float(v).is_integer() else 1) + don_vi                          # noqa: E731
    muc = [(g[0], g[1]) if len(g) == 2 else (g[0], chu(g[1]) if g[1] == g[2] else f"{chu(g[1])} đến {chu(g[2])}") for g in giai]
    return [html.Span([html.I(style={"background": mau}), nhan]) for mau, nhan in [*muc, (nhiet.KHONG, "Chưa có số")]]


def ban_do(khu: str, thang: str, phuong: str, pop: str, chi_so: str):
    """(dữ liệu vẽ cho trình duyệt, chú giải, dòng nói rõ cách tô và chỗ thiếu)."""
    den, df = tab_db._du_lieu()
    rows = db.bang(loc_dia_ban(df, phuong, pop), "phuong", khu, thang, den) if den else []
    port = nhiet.port_phuong(df, pop) if den else {}
    kq = nhiet.tinh(rows, port, chi_so)
    du_lieu = {"phuong": {ten: {"mau": x["mau"], "khoa": x["dong"]["khoa"], "chu": _dong_chu(ten, x)} for ten, x in kq["phuong"].items()},
               "vua": f"{khu}|{phuong or ''}|{pop or ''}"}
    phu = f"Tô theo phường ghi trên hợp đồng: {so_vn(kq['so_ve'])} phường, xã"
    ty = "gần 100%" if kq["ngoai"] and pct_vn(kq["phu"]) == "100%" else pct_vn(kq["phu"])          # còn hợp đồng không vẽ được thì không làm tròn thành đủ
    phu += "." if kq["phu"] is None else f", chiếm {ty} hợp đồng tạo đang lọc."
    if kq["ngoai"]:
        phu += f" {so_vn(kq['ngoai'])} hợp đồng ghi tên phường không có trên bản đồ."
    if chi_so == "port":
        du = sum(1 for x in kq["phuong"].values() if x["port"] and x["port"]["du"])
        phu += (f" Port cộng từ hộp cáp nằm trong ranh phường: {so_vn(du)} phường đủ số, {so_vn(kq['so_ve'] - du)} phường chưa đủ file hộp cáp nên để xám."
                " Phường không có hộp cáp nào thì lấy bảng port nạp tay nếu có. Port là số chụp mới nhất, không đổi theo ô Kỳ.")
    phu += " Ranh phường lấy từ OpenStreetMap, chỉ để nhìn tổng quan, không phải bản đồ hành chính chính thức."
    return du_lieu, _chu_giai_mau(chi_so, kq["giai"]), phu


# ------------------------------------------------------------------ callback
def cb_loc_phuong(tab, khu, dang):
    if tab != "tq":
        raise PreventUpdate
    ds = lua_chon(khu or "", None)[0]
    return ds, dang if dang in {x["value"] for x in ds} else None


def cb_loc_pop(tab, khu, phuong, dang):
    if tab != "tq":
        raise PreventUpdate
    ds = lua_chon(khu or "", phuong)[1]
    return ds, dang if dang in {x["value"] for x in ds} else None


def cb_tong_quan(tab, khu, thang, phuong, pop):
    if tab != "tq":
        raise PreventUpdate
    return tong_quan(khu or "", thang or "", phuong or "", pop or "", quyen.la_bgd(current_user))


def cb_ban_do(tab, khu, thang, phuong, pop, chi_so):
    if tab != "tq":
        raise PreventUpdate
    return ban_do(khu or "", thang or "", phuong or "", pop or "", chi_so or "online")


def cb_mo_phuong(chon):
    """Bấm một phường trên bản đồ -> cửa sổ chi tiết của phường đó (dùng chung với tab Phường / xã)."""
    if not chon or not chon.get("khoa"):
        raise PreventUpdate
    tieu_de, than = tab_db.chi_tiet("phuong", chon["khoa"], quyen.la_bgd(current_user))
    return "modal mo", tieu_de, than


def register(app):
    cb = callback_can_quyen(app, "duoc_di_thi_truong")
    loc = [Input("dtt-tab", "value"), Input("dtt-tq-khu", "value"), Input("dtt-tq-thang", "value"), Input("dtt-tq-phuong", "value"), Input("dtt-tq-pop", "value")]
    cb(Output("dtt-tq-phuong", "options"), Output("dtt-tq-phuong", "value"), Input("dtt-tab", "value"), Input("dtt-tq-khu", "value"), Input("dtt-tq-phuong", "value"))(cb_loc_phuong)
    cb(Output("dtt-tq-pop", "options"), Output("dtt-tq-pop", "value"), Input("dtt-tab", "value"), Input("dtt-tq-khu", "value"), Input("dtt-tq-phuong", "value"),
       Input("dtt-tq-pop", "value"))(cb_loc_pop)
    cb(Output("dtt-tq-moc", "children"), Output("dtt-tq-kpi", "children"), Output("dtt-tq-hinh", "figure"), Output("dtt-tq-tiem", "rowData"), Output("dtt-tq-can", "rowData"),
       Output("dtt-tq-dvkh", "children"), Output("dtt-tq-giu", "rowData"), *loc)(cb_tong_quan)
    cb(Output("dtt-nhiet-bd", "data"), Output("dtt-nhiet-giai", "children"), Output("dtt-nhiet-phu", "children"), *loc, Input("dtt-nhiet-cs", "value"))(cb_ban_do)
    cb(Output("dtt-db-md", "className", allow_duplicate=True), Output("dtt-db-md-tieu-de", "children", allow_duplicate=True), Output("dtt-db-md-than", "children", allow_duplicate=True),
       Input("dtt-nhiet-chon", "data"), prevent_initial_call=True)(cb_mo_phuong)
    clientside_callback(ClientsideFunction(namespace="dtt", function_name="veNhiet"), Output("dtt-ve3", "data"), Input("dtt-nhiet-bd", "data"), Input("dtt-tab", "value"))
