"""Trang Tổng quan 4 khối (`/bgd`, chỉ Ban Giám đốc): mỗi khối một ô gồm 4 số chính, một bảng gọn, tối đa 3 điểm cần chú ý và
đường dẫn sang trang chi tiết. Số ở `app/bgd.py`; ở đây chỉ trình bày và nhận file nhân sự."""
from __future__ import annotations

import base64

from dash import Input, Output, State, dcc, html
from flask_login import current_user

from app import bgd, bgd_kho, bgd_ky_thuat, bgd_nhan_su
from app.ban_tin import _so
from app.config import rules_config
from app.dvkh.insight import _p
from app.ui.components import alert, callback_can_quyen
from app.ui.icons import icon


def topbar():
    return [html.Div([html.H1("Tổng quan 4 khối"), html.Div("Kinh doanh · Dịch vụ khách hàng · Kỹ thuật · Hành chính nhân sự", className="sub")])]


def _nut(id_: str, chu: str, toi_da: int):
    return dcc.Upload(id=id_, accept=".xlsx", max_size=toi_da,
                      children=html.Button([icon("upload", 15), html.Span(chu)], className="btn", type="button"))


def layout():
    nap = html.Div([
        _nut("bgd-nap-ns", "Cập nhật file nhân sự", bgd_nhan_su.TOI_DA_BYTE),
        _nut("bgd-nap-kt", "Cập nhật file kỹ thuật", bgd_ky_thuat.TOI_DA_BYTE),
        dcc.Loading(html.Div(id="bgd-bao"), type="dot"),
    ], className="bgd-nap")
    return html.Div([nap, dcc.Loading(html.Div(id="bgd-noi-dung"), type="dot")])


def _lien_ket(khoa: str, trong: str | None):
    if trong:
        return dcc.Link("Chi tiết →", href=trong, className="bgd-xem")
    url = (rules_config().get("bgd") or {}).get(khoa)
    return html.A("Chi tiết ↗", href=url, target="_blank", rel="noopener noreferrer", className="bgd-xem") if url else None


def _khung(ten: str, moc: str, lien_ket, noi_dung: list):
    return html.Section([
        html.Header([html.H3(ten), html.Span(moc, className="bgd-moc"), lien_ket]),
        *noi_dung,
    ], className="bgd-khoi")


def _so_chinh(so: list[dict]):
    return html.Div([html.Div([html.Div(o["nhan"], className="nhan"), html.Div(o["gia_tri"], className=f"so {o['muc']}".strip()),
                               html.Div(o["phu"], className="phu")], className="bgd-o") for o in so], className="bgd-so")


def _canh_bao(ds: list[dict]):
    return html.Ul([html.Li(x["chu"], className=x["muc"]) for x in ds], className="bgd-cb") if ds else None


def _thanh(ten: str, ty_le: float, muc: str, ghi: str):
    return html.Div([html.Span(ten, className="ten"),
                     html.Div(html.I(style={"width": f"{max(0.0, min(ty_le, 100.0)):.1f}%"}, className=muc), className="nen"),
                     html.Span(ghi, className="ghi")], className="bgd-thanh")


def _bang(cot: list[str], dong: list, tong_cuoi: bool = False):
    than = [html.Tr([html.Td(o) for o in d], className="tong" if tong_cuoi and i == len(dong) - 1 else "") for i, d in enumerate(dong)]
    return html.Table([html.Thead(html.Tr([html.Th(c) for c in cot])), html.Tbody(than)], className="bgd-bang")


def _trong(chu: str):
    return html.Div(chu, className="bgd-trong")


def _dong_phong(ten: str, rong: float, muc: str, so: str, dat: str, du_bao: str, lop: str = ""):
    thanh = html.Div(html.I(style={"width": f"{max(0.0, min(rong, 100.0)):.1f}%"}, className=muc), className="nen") if not lop else html.Span()
    return html.Div([html.Span(ten, className="ten"), thanh, html.Span(so, className="ghi"), html.Span(dat, className="dat"),
                     html.Span(du_bao, className=f"du {muc}".strip())], className=f"bgd-phong {lop}".strip())


def _kd(d):
    if d is None:
        return _khung("Kinh doanh", "", _lien_ket("", "/"), [_trong("Chưa có số bán hàng.")])
    dong = [_dong_phong("Phòng", 0, "", "Online / MT", "Đạt", "Dự báo", "dau")]
    dong += [_dong_phong(p["ten"], p["dat"], p["muc"], f"{_so(p['online'])}/{_so(p['mt'])}", _p(p["dat"], 0), _p(p["du_bao"], 0))
             for p in d["phong"]]
    khac = html.Div(f"Tổng Đà Nẵng còn {_so(d['khac'])} online ngoài các phòng trên (ANCS, chưa gán phòng).", className="bgd-khac") if d["khac"] else None
    return _khung("Kinh doanh", f"Đà Nẵng · số tới {d['ngay']}", _lien_ket("", "/"), [
        _so_chinh(d["so"]),
        html.Div([html.H4("Theo phòng (màu theo dự báo cuối tháng)"), *dong, khac], className="bgd-phan"),
        _canh_bao(d["canh_bao"])])


def _dv(d):
    if d is None:
        return _khung("Dịch vụ khách hàng", "", _lien_ket("", "/dvkh"), [_trong("Chưa nạp số DVKH.")])
    return _khung("Dịch vụ khách hàng", d["moc"], _lien_ket("", "/dvkh"), [
        _so_chinh(d["so"]),
        html.Div(_bang(["Luỹ kế tháng", "DNG1", "DNG2", "Tổng"], [[x["ten"], *x["o"]] for x in d["bang"]]), className="bgd-phan"),
        _canh_bao(d["canh_bao"])])


def _kt(d):
    if d is None:
        return _khung("Kỹ thuật", "", _lien_ket("link_ky_thuat", None), [_trong("Bấm “Cập nhật file kỹ thuật” và chọn file “Chỉ số DVKH 2026”.")])

    def hang(x, lop=""):
        return html.Tr([html.Td(x["ten"]), *[html.Td(html.Span(o["chu"], className=o["muc"])) for o in x["o"]]], className=lop)
    cot = ["Chi nhánh / đội", "Bảo trì", "CLL2", "Đúng hẹn", "RP TK", "RP BT", "Lỗi 7 ngày"]
    bang = html.Table([html.Thead(html.Tr([html.Th(c) for c in cot])),
                       html.Tbody([*[hang(x, "tong") for x in d["chi_nhanh"]], *[hang(x) for x in d["doi"]]])], className="bgd-bang")
    return _khung("Kỹ thuật", d["nap"], _lien_ket("link_ky_thuat", None), [
        _so_chinh(d["so"]),
        html.Div([html.H4("Theo chi nhánh và đội trưởng (đội xếp theo hạng)"), html.Div(bang, className="bgd-cuon")], className="bgd-phan"),
        _canh_bao(d["canh_bao"])])


def _ns(d):
    if d is None:
        return _khung("Hành chính nhân sự", "", _lien_ket("link_nhan_su", None), [_trong("Bấm “Cập nhật file nhân sự” ở đầu trang để có số.")])
    k = [[x["ten"], _so(x["hien_tai"]), _so(x["vao"]), _so(x["nghi"]), html.Span(_p(x["tor"]), className=x["muc"])] for x in d["khoi"]]
    t = d["tong"]
    k.append(["Tổng", _so(t["hien_tai"]), _so(t["vao"]), _so(t["nghi"]), _p(t["tor"])])
    tong_tn = sum(x["so"] for x in d["tham_nien"]) or 1
    lon = max(x["so"] for x in d["tham_nien"]) or 1
    tham_nien = [_thanh(x["ten"], x["so"] / lon * 100, "", f"{_so(x['so'])} · {_p(x['so'] / tong_tn * 100, 0)}") for x in d["tham_nien"]]
    dinh = max(d["nghi_thang"]) or 1
    cot = [html.Div([html.Span(_so(v) if v else "", className="v"), html.I(style={"height": f"{v / dinh * 100:.0f}%"}),
                     html.Span(f"T{i + 1}", className="t")], className="cot") for i, v in enumerate(d["nghi_thang"])]
    return _khung("Hành chính nhân sự", f"số tới {d['ngay']} · {d['nap']}", _lien_ket("link_nhan_su", None), [
        _so_chinh(d["so"]),
        html.Div(_bang(["Khối", "Người", f"Vào {d['nam']}", f"Nghỉ {d['nam']}", "Tỷ lệ nghỉ"], k, tong_cuoi=True), className="bgd-phan"),
        html.Div([html.Div([html.H4("Thâm niên người đang làm"), *tham_nien]),
                  html.Div([html.H4("Người nghỉ theo tháng"), html.Div(cot, className="bgd-cot")])], className="bgd-phan bgd-doi"),
        _canh_bao(d["canh_bao"])])


def noi_dung():
    return html.Div([_kd(bgd.kinh_doanh()), _dv(bgd.dich_vu()), _kt(bgd.ky_thuat()), _ns(bgd.nhan_su())], className="bgd-luoi")


def _nap(nguon, noi: str, ten_file: str, ten_khoi: str):
    try:
        du_lieu = nguon.doc_file(base64.b64decode(noi.split(",", 1)[1]))
    except bgd_kho.LoiFile as e:
        return alert(str(e), "bad")
    nguon.luu(du_lieu, ten_file or "", current_user.username)
    return alert(f"Đã cập nhật số {ten_khoi}. App chỉ lưu số gộp, không lưu file.", "ok")


def register(app):
    @callback_can_quyen(app, "duoc_tong_quan_chung")(
        Output("bgd-noi-dung", "children"), Output("bgd-bao", "children"), Output("bgd-nap-ns", "contents"), Output("bgd-nap-kt", "contents"),
        Input("bgd-nap-ns", "contents"), Input("bgd-nap-kt", "contents"), State("bgd-nap-ns", "filename"), State("bgd-nap-kt", "filename"))
    def _ve(ns, kt, ten_ns, ten_kt):
        bao = None
        if ns:
            bao = _nap(bgd_nhan_su, ns, ten_ns, "nhân sự")
        elif kt:
            bao = _nap(bgd_ky_thuat, kt, ten_kt, "kỹ thuật")
        return noi_dung(), bao, None, None
