"""Trang Tổng quan 4 khối (`/bgd`, chỉ Ban Giám đốc): mỗi khối một ô gồm 4 số chính, một bảng gọn, tối đa 3 điểm cần chú ý và
đường dẫn sang trang chi tiết. Số ở `app/bgd.py`; ở đây chỉ trình bày và nhận file nhân sự."""
from __future__ import annotations

import base64

from dash import Input, Output, State, dcc, html
from flask_login import current_user

from app import bgd, bgd_nhan_su
from app.ban_tin import _so
from app.config import rules_config
from app.dvkh.insight import _p
from app.ui.components import alert, callback_can_quyen
from app.ui.icons import icon


def topbar():
    return [html.Div([html.H1("Tổng quan 4 khối"), html.Div("Kinh doanh · Dịch vụ khách hàng · Kỹ thuật · Hành chính nhân sự", className="sub")])]


def layout():
    nap = html.Div([
        dcc.Upload(id="bgd-nap-ns", accept=".xlsx", max_size=bgd_nhan_su.TOI_DA_BYTE,
                   children=html.Button([icon("upload", 15), html.Span("Cập nhật file nhân sự")], className="btn", type="button")),
        html.Div(id="bgd-bao"),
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


def _kd(d):
    if d is None:
        return _khung("Kinh doanh", "", _lien_ket("", "/"), [_trong("Chưa có số bán hàng.")])
    thanh = [_thanh(p["ten"], p["du_bao"] or 0, p["muc"], f"{_p(p['du_bao'], 0)} · {_so(p['online'])}/{_so(p['mt'])}") for p in d["phong"]]
    return _khung("Kinh doanh", f"số tới {d['ngay']}", _lien_ket("", "/"), [
        _so_chinh(d["so"]),
        html.Div([html.H4("Phòng bán hàng: dự báo % mục tiêu · online / mục tiêu"), *thanh], className="bgd-phan"),
        _canh_bao(d["canh_bao"])])


def _dv(d):
    if d is None:
        return _khung("Dịch vụ khách hàng", "", _lien_ket("", "/dvkh"), [_trong("Chưa nạp số DVKH.")])
    return _khung("Dịch vụ khách hàng", d["moc"], _lien_ket("", "/dvkh"), [
        _so_chinh(d["so"]),
        html.Div(_bang(["Luỹ kế tháng", "DNG1", "DNG2", "Tổng"], [[x["ten"], *x["o"]] for x in d["bang"]]), className="bgd-phan"),
        _canh_bao(d["canh_bao"])])


def _kt():
    return _khung("Kỹ thuật", "chưa có số", _lien_ket("link_ky_thuat", None), [
        _trong("Chưa nối nguồn số. Cần file Excel “Chỉ số DVKH 2026” (có sheet chỉ số kỹ thuật theo chi nhánh).")])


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
    return html.Div([_kd(bgd.kinh_doanh()), _dv(bgd.dich_vu()), _kt(), _ns(bgd.nhan_su())], className="bgd-luoi")


def _nap(noi: str, ten_file: str):
    try:
        du_lieu = bgd_nhan_su.doc_file(base64.b64decode(noi.split(",", 1)[1]))
    except bgd_nhan_su.LoiFile as e:
        return alert(str(e), "bad")
    bgd_nhan_su.luu(du_lieu, ten_file or "", current_user.username)
    return alert("Đã cập nhật số nhân sự. App chỉ lưu số gộp, không lưu file hay thông tin cá nhân.", "ok")


def register(app):
    @callback_can_quyen(app, "duoc_tong_quan_chung")(
        Output("bgd-noi-dung", "children"), Output("bgd-bao", "children"), Output("bgd-nap-ns", "contents"),
        Input("bgd-nap-ns", "contents"), State("bgd-nap-ns", "filename"))
    def _ve(noi, ten_file):
        bao = _nap(noi, ten_file) if noi else None
        return noi_dung(), bao, None
