"""Trang Phòng Online - nhóm người của IBB2 gom vào một bảng riêng để BGĐ theo dõi (chốt 07/11/2026).

Số liệu y hệt Báo cáo phòng của IBB2 (`app/phong_online.py` gọi lại cùng hàm), chỉ giữ người trong nhóm; IBB2 vẫn
hiện đủ mọi người ở Báo cáo phòng. Quyền: BGĐ (role admin, không phải tài khoản kỹ thuật) và tài khoản vai trò "online".
Mọi callback kiểm lại quyền ở máy chủ.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

import dash_ag_grid as dag
from dash import Input, Output, Patch, State, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app import bao_cao_ngay as bc
from app import cot_phong as cp
from app import canh_bao as quy_tac
from app import phan_tich as pt
from app import phong_online as po
from app.auth import ghi_log
from app.metrics import cac_ngay_co_du_lieu
from app.overview import trang_thai_ngay
from app.ui import ky_chung as kc
from app.ui import lien_ket as lk
from app.ui import ngan_nhan_su as nn
from app.ui.components import (DONG_TONG_NGAY, HEAT_NGAY, LOCALE_VI, LOP_DONG_NGAY, alert, chu_giai,
                               field, ghi_chu, kpi, lop_cot_ngay, seg_control)
from app.ui.icons import icon
from app.ui.luoi import PCT_GACH, bang
from app.ui.pages.phong import DINH_NGHIA, ROW_STYLE, TEN_KHOI, _cot_nv, _css


SO_TRONG = {"function": "params.value == null || isNaN(params.value) ? '–' : Number(params.value).toLocaleString('vi-VN')"}
CHENH_TRONG = {"function": "params.value == null || isNaN(params.value) ? '–' : (params.value > 0 ? '+' : '') + params.value"}


def _tong(serie) -> int | None:
    """Tổng một cột, bỏ ô chưa nhập; cả cột chưa nhập thì để trống (không ghi 0 cho người chưa báo)."""
    v = pd.to_numeric(serie, errors="coerce")
    return int(v.sum()) if v.notna().any() else None


# ------------------------------------------------------------------ cột Mục tiêu (gõ tay ngay trong bảng nhân sự)
def _cot_muc_tieu(thang: str) -> dict:
    return {"field": "mt_nv", "headerName": "Mục tiêu ✎", "minWidth": 96, "flex": 1, "type": "numericColumn",
            "editable": {"function": "!params.node.rowPinned"}, "singleClickEdit": True,
            "cellClass": "ag-right-aligned-cell po-o-mt khong-mo-ngan",
            "cellClassRules": {"po-o-mt-trong": "!params.node.rowPinned && (params.value == null || ('' + params.value) == '')"},
            "valueFormatter": {"function": "params.value == null || ('' + params.value) == '' ? (params.node.rowPinned ? '–' : 'Nhập số') : params.value"},
            "headerTooltip": f"Mục tiêu online tháng {int(thang[5:7])} của từng người.\nBấm vào ô để gõ, xoá trắng là bỏ.\n"
                             "Cùng một số với cột MT tháng ở Báo cáo ngày."}


def _cot_htkh(thang: str) -> dict:
    """Tỷ lệ hoàn thành kế hoạch = Online luỹ kế / Mục tiêu tháng. Trình duyệt tự tính để đổi ngay khi gõ mục tiêu; dòng TỔNG = tổng Online / tổng Mục tiêu.

    Màu riêng của cột này (chủ app chốt 14/12/2026, ô nào cũng có màu): so số ĐANG HIỆN với mức chung nằm sẵn trong từng dòng (`htkh_chung`);
    từ mức chung trở lên xanh, thấp hơn dưới 10 điểm vàng, từ 10 điểm đỏ."""
    lech = "Math.round(params.value) - Math.round(params.data.htkh_chung)"
    dk = "params.value != null && !params.node.rowPinned && params.data.htkh_chung != null && "
    mau = [{"condition": dk + lech + js, "style": _css(kieu)} for js, kieu in ((" <= -10", cp.DO), (" < 0", cp.VANG), (" >= 0", cp.XANH))]
    return {"field": "htkh", "headerName": "HTKH", "minWidth": 80, "flex": 1, "type": "numericColumn",
            "valueGetter": {"function": "params.data && !params.data.thieu_mt && Number(params.data.mt_nv) ? 100 * Number(params.data.online || 0) / Number(params.data.mt_nv) : null"},
            "valueFormatter": PCT_GACH,
            "equals": {"function": "false"},          # coi ô luôn đổi: mức chung đổi mà số của dòng không đổi thì vẫn phải tô lại
            "cellStyle": {"styleConditions": mau, "defaultStyle": {"backgroundColor": "", "color": "", "fontWeight": ""}},
            "headerTooltip": f"Tỷ lệ hoàn thành kế hoạch = Online luỹ kế / Mục tiêu tháng {int(thang[5:7])}.\nChưa có mục tiêu thì để trống (–).\n"
                             "Dòng TỔNG chỉ tính khi mọi người đã có mục tiêu.\n"
                             "Màu: xanh từ mức cả nhóm trở lên, vàng thấp hơn dưới 10 điểm, đỏ thấp hơn từ 10 điểm."}


def _them_muc_tieu(cols: list, rows: list[dict], tong: dict, thang: str, co_htkh: bool = True) -> list:
    """Gắn mục tiêu vào từng dòng và dòng TỔNG, chèn cột ngay bên phải cột Online.
    Xem khoảng tự chọn thì bỏ HTKH: mục tiêu là của cả tháng, chia số vài ngày cho nó sẽ hiểu nhầm."""
    mt = bc.muc_tieu_nhan_vien(thang)
    for r in rows:
        r["mt_nv"] = mt.get(r.get("acc_norm"))
    tong.update(_muc_tieu_tong(rows, mt))
    _gan_htkh_chung(rows, tong)
    for c in cols:
        con = c.get("children") or []
        i = next((k for k, x in enumerate(con) if x.get("field") == "online"), None)
        if i is not None:
            con[i + 1:i + 1] = [_cot_muc_tieu(thang)] + ([_cot_htkh(thang)] if co_htkh else [])
            break
    return cols


def _muc_tieu_tong(rows: list[dict], mt: dict) -> dict:
    """Ô Mục tiêu của dòng TỔNG; `thieu_mt` để không tính HTKH chung khi còn người chưa có mục tiêu (lấy online cả nhóm chia mục tiêu vài người là số ảo)."""
    co = [mt[r["acc_norm"]] for r in rows if r.get("acc_norm") in mt]
    return {"mt_nv": sum(co) if co else None, "thieu_mt": len(co) < len(rows)}


def _gan_htkh_chung(rows: list[dict], tong: dict) -> None:
    """Mức chung để tô màu HTKH = HTKH của dòng TỔNG; còn người chưa có mục tiêu thì không tô."""
    co = not tong.get("thieu_mt") and tong.get("mt_nv")
    chung = 100 * (tong.get("online") or 0) / tong["mt_nv"] if co else None
    for r in rows:
        r["htkh_chung"] = chung


def luu_muc_tieu(doi, ngay_iso, rows, tong):
    """Lưu ô Mục tiêu vừa gõ. Vá tại chỗ các dòng và dòng TỔNG (dựng lại cả bảng thì dòng nhảy chỗ); vá mọi dòng vì mức chung để tô màu HTKH đổi theo.
    Số gõ sai thì ô quay về số đã lưu."""
    if not _duoc_xem() or not doi or not ngay_iso:
        raise PreventUpdate
    thang = ngay_iso[:7]
    sua, loi = [], []
    for x in (doi if isinstance(doi, list) else [doi]):
        if x.get("colId") != "mt_nv":
            continue
        dong = dict(x.get("data") or {})
        try:
            po.dat_muc_tieu_nguoi(thang, dong.get("acc_norm"), x.get("value"), current_user.username)
        except bc.LoiBaoCao as e:
            loi.append(f"{dong.get('ho_ten') or dong.get('acc_norm')}: {e}")
        sua.append(dong)
    if not sua:
        raise PreventUpdate
    mt = bc.muc_tieu_nhan_vien(thang)
    moi = {r.get("acc_norm"): dict(r) for r in [*(rows or []), *sua]}
    for dong in moi.values():
        dong["mt_nv"] = mt.get(dong.get("acc_norm"))
    tong_moi = [{**t, **_muc_tieu_tong(rows or [], mt)} for t in (tong or [])]
    _gan_htkh_chung(list(moi.values()), tong_moi[0] if tong_moi else {})
    return {"update": list(moi.values())}, tong_moi, alert(" ".join(loi), "bad") if loi else html.Div("Đã lưu mục tiêu.", className="desc")


def _duoc_xem() -> bool:
    return bool(getattr(current_user, "is_authenticated", False)) and current_user.duoc_xem_phong_online


# ------------------------------------------------------------------ khoảng ngày đang xem
def khoang_xem(tu: str | None, den: str) -> tuple[str, str, bool]:
    """(từ ngày, đến ngày, đã cắt về đầu tháng). Trang này xem trong MỘT tháng (mục tiêu, KHTN, bảng từng ngày đều theo tháng);
    bỏ trống hoặc từ ngày sau đến ngày thì về luỹ kế từ ngày 01."""
    den = str(den)[:10]
    dau = den[:8] + "01"
    tu = str(tu or dau)[:10]
    return (tu if dau <= tu <= den else dau), den, tu < dau


def _ngan(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}"


def _doi_tieu_de(cols: list, tu: str, den: str) -> list:
    """Xem khoảng tự chọn: tiêu đề không được còn chữ "luỹ kế tháng" hay "cùng kỳ tháng trước"."""
    (truoc_tu, truoc_den), _ = pt.khoang_so_sanh(tu, den)
    truoc = f"{_ngan(truoc_tu)} - {_ngan(truoc_den)}"
    for c in cols:
        con = c.get("children")
        if con:
            if str(c.get("headerName")).startswith("LUỸ KẾ"):
                c["headerName"] = f"TỪ {_ngan(tu)} ĐẾN {_ngan(den)}"
            _doi_tieu_de(con, tu, den)
        elif c.get("field") == "ck_online":
            c.update(headerName="Khoảng trước", headerTooltip=f"Online từ {truoc}: khoảng liền trước, cùng số ngày.")
        elif c.get("field") == "chenh_ck":
            c["headerTooltip"] = f"Online so với khoảng {truoc}"
        elif c.get("field") == "ban_moi":
            c["headerName"] = "Bán mới trong khoảng"
    return cols


def _thanh_ky(ky: dict, ngays: list[str]):
    """Ô chọn từ ngày - đến ngày, cùng kiểu với Báo cáo Tổng. Mặc định luỹ kế từ ngày 01."""
    den = kc.ngay_co_so(ky.get("den"), ngays)
    tu = khoang_xem(ky.get("tu"), den)[0] if den else None
    return html.Div([
        html.Div([field("Kỳ báo cáo · từ ngày - đến ngày", html.Div([
            html.Button("‹", id="po-lui", className="nut-ky", title="Lùi một ngày"),
            dcc.DatePickerRange(id="po-khoang", start_date=tu, end_date=den, display_format="DD/MM/YYYY",
                                min_date_allowed=(ngays[0][:8] + "01") if ngays else None, max_date_allowed=ngays[-1] if ngays else None,
                                initial_visible_month=den, first_day_of_week=1, clearable=False, minimum_nights=0,
                                updatemode="bothdates", className="date-pick khoang"),
            html.Button("›", id="po-toi", className="nut-ky", title="Tới một ngày"),
            html.Button("Mới nhất", id="po-p-moinhat", className="btn nho", title="Luỹ kế từ ngày 01 đến ngày có số mới nhất"),
            dcc.Dropdown(id="po-nhanh", placeholder="Chọn nhanh", searchable=False, clearable=False, className="chon-nhanh",
                         options=[{"label": "Luỹ kế tháng này", "value": "luyke"}, {"label": "Tuần này (từ thứ 2)", "value": "tuan"},
                                  {"label": "7 ngày gần nhất", "value": "7ngay"}, {"label": "Riêng ngày mới nhất", "value": "motngay"}]),
        ], className="chon-ngay"))], className="toolbar loc-trang"),
        html.Div(id="po-ky-nhac"),
    ])


def chon_ky(nut: str, nhanh: str | None, tu: str | None, den: str, ngays: list[str]) -> tuple[str, str, bool] | None:
    """Khoảng mới khi bấm ‹ ›, Mới nhất, Chọn nhanh (cùng cách dời với Báo cáo Tổng) hoặc chọn trên lịch."""
    if nut == "po-khoang":
        return khoang_xem(tu, den)
    from app.ui.pages.tongquan import doi_ky
    kq = doi_ky(nut.replace("po-", "tq-", 1), nhanh, tu, den, ngays)
    return khoang_xem(*kq) if kq else None


def _gan_chon_ky(app):
    @app.callback(Output("po-khoang", "start_date"), Output("po-khoang", "end_date"), Output("po-nhanh", "value"),
                  Output("po-ky-nhac", "children"),
                  Input("po-lui", "n_clicks"), Input("po-toi", "n_clicks"), Input("po-p-moinhat", "n_clicks"),
                  Input("po-nhanh", "value"), Input("po-khoang", "start_date"), Input("po-khoang", "end_date"),
                  prevent_initial_call=True)
    def _chon(_a, _b, _c, nhanh, tu, den):
        ngays = cac_ngay_co_du_lieu()
        nut = ctx.triggered_id or "po-khoang"
        if not ngays or not den or (nut == "po-nhanh" and not nhanh):
            raise PreventUpdate
        kq = chon_ky(nut, nhanh, tu, den, ngays)
        if not kq:
            raise PreventUpdate
        moi_tu, moi_den, cat = kq
        nhac = alert(f"Trang này xem trong một tháng nên đang tính từ {_ngan(moi_tu)} đến {_ngan(moi_den)}.", "warn") if cat else ""
        giu = lambda moi, cu: no_update if moi == str(cu or "")[:10] else moi      # noqa: E731
        return giu(moi_tu, tu), giu(moi_den, den), None, nhac

    kc.ghi(app, ("po-khoang", "start_date"), ("po-khoang", "end_date"),
           chuyen=lambda tu, den: {"tu": tu, "den": den} if tu and den else {})


def topbar():
    return [html.Div([html.H1(po.TEN), html.Div("Nhóm online của IBB2: đủ chỉ số từng người, trong khoảng ngày đã chọn", className="sub")]),
            html.Div(className="spacer"), html.Div(id="po-badge")]


def layout(ky: dict | None = None):
    from app.ui.pages import phongonline_tinh
    ky = ky or {}
    if not _duoc_xem():
        return alert(f"Tài khoản này không xem được {po.TEN}.", "bad")
    ngays = cac_ngay_co_du_lieu()
    return html.Div([
        _thanh_ky(ky, ngays),
        html.Div(id="po-canh-bao"),
        dcc.Loading(html.Div(id="po-kpi", className="kpi-row kpi-5"), type="dot"),

        # Báo cáo KHTN từng bạn (để báo cáo sếp): lấy từ ô KHTN ở Báo cáo ngày của nhóm
        html.Div([
            html.Div([
                html.Div([html.H3("Báo cáo KHTN từng bạn", style={"margin": 0}),
                          html.Div(id="po-khtn-mo-ta", className="desc", style={"margin": "2px 0 0"})]),
                html.Div(className="grow"),
                seg_control("po-khtn-xem", [("tt", "Tóm tắt"), ("ngay", "Từng ngày")], "tt"),
                html.Button([icon("download", 14), html.Span("Excel")], id="po-khtn-xls", className="btn",
                            title="File Excel KHTN từng ngày của từng bạn, gửi sếp"),
            ], className="the-thanh"),
            dcc.Download(id="po-khtn-tai"),
            dcc.Loading(bang("po-khtn", [], lop="ag-theme-quartz ag-theme-ftel luoi-ke")),
            ghi_chu("KHTN là số khách đang theo, chưa lên hợp đồng, do từng bạn tự nhập ở Báo cáo ngày. "
                    "Ô trống (–) là ngày đó bạn chưa nhập, không phải số 0. Trung bình chỉ tính các ngày đã nhập.",
                    nhan="Cách đọc", style={"margin": "10px 0 4px"}),
        ], className="card"),

        html.Div([
            html.Div([
                html.Div([html.H3(f"Nhân sự {po.TEN}", style={"margin": 0}),
                          html.Div(id="po-mo-ta", className="desc", style={"margin": "2px 0 0"})]),
                html.Div(className="grow"),
                dcc.Input(id="po-tim", type="search", placeholder="Tìm tên hoặc acc…", className="o-tim",
                          autoComplete="off"),
                seg_control("po-xem", [("ban", "Bán hàng"), ("theo_doi", "Nhịp có số & tồn"), ("tat_ca", "Tất cả cột")], "ban"),
            ], className="the-thanh"),
            nn.goi_y("Bấm vào một nhân sự để xem chi tiết đầy đủ. Bấm vào ô Mục tiêu để gõ số.", style={"marginBottom": "8px"}),
            dcc.Loading(dag.AgGrid(
                id="po-nv", className=f"ag-theme-quartz ag-theme-ftel {nn.lop('mot')}", columnDefs=[], rowData=[],
                defaultColDef={"resizable": True, "sortable": True, "suppressMovable": True,
                               "wrapHeaderText": True, "autoHeaderHeight": True},
                dashGridOptions={"domLayout": "autoHeight", "tooltipShowDelay": 300, "stopEditingWhenCellsLoseFocus": True,
                                 "localeText": LOCALE_VI, "rowStyle": {"cursor": "pointer"}},
                getRowId="params.data.acc_norm", getRowStyle=ROW_STYLE, style={"width": "100%"})),
            html.Div(id="po-mt-msg"),
            ghi_chu("Màu VVIP/PTTB, Camera/PTTB so với mức chung của nhóm: xanh cao hơn từ 5 điểm, vàng thấp hơn 5-10 điểm, "
                    "đỏ thấp hơn từ 10 điểm. Màu HTKH: xanh từ mức cả nhóm trở lên, vàng thấp hơn dưới 10 điểm, đỏ thấp hơn từ 10 điểm. "
                    "Hạng xếp trong riêng nhóm.", nhan="Cách đọc màu", style={"margin": "10px 0 4px"}),
            chu_giai("Cách tính các cột", [
                ("Online", "Hợp đồng Internet có ngày online trong khoảng đang chọn, theo acc người bán."),
                ("Cùng kỳ / Khoảng trước", "Xem từ ngày 01: cùng số ngày tháng trước. Chọn khoảng khác: khoảng liền trước, cùng số ngày."),
                ("Mục tiêu · HTKH", "Mục tiêu là của cả tháng nên HTKH chỉ hiện khi xem từ ngày 01."),
                *DINH_NGHIA[2:]]),
        ], className="card"),

        phongonline_tinh.the_nhan_su(),

        phongonline_tinh.the(),

        html.Div([
            html.Div([
                html.Div([html.H3("Số bán theo ngày của từng nhân viên", style={"margin": 0}),
                          html.Div(id="po-ngay-mo-ta", className="desc", style={"margin": "2px 0 0"})]),
                html.Div(className="grow"),
                seg_control("po-khoi", [("online", "Số Online"), ("fptplay", "Số Combo"), ("vvip", "Số V.VIP"),
                                        ("camera", "Số Camera")], "online"),
                seg_control("po-khoi-xem", [("ngay", "Từng ngày"), ("congdon", "Cộng dồn")], "ngay"),
            ], className="the-thanh"),
            nn.goi_y(style={"marginBottom": "8px"}),
            dcc.Loading(dag.AgGrid(
                id="po-nv-ngay", className=f"ag-theme-quartz ag-theme-ftel {nn.lop()}", columnDefs=[], rowData=[],
                defaultColDef={"resizable": True, "sortable": False, "suppressMovable": True},
                dashGridOptions={"suppressCellFocus": True, "domLayout": "autoHeight", "rowHeight": 32, "headerHeight": 38,
                                 "localeText": LOCALE_VI, "rowClassRules": LOP_DONG_NGAY},
                getRowStyle=DONG_TONG_NGAY, style={"width": "100%"})),
        ], className="card"),
    ])


def _the(tong: dict, tu: str, den: str) -> list:
    """Năm thẻ tóm tắt lấy từ dòng TỔNG của nhóm."""
    (truoc_tu, truoc_den), luy_ke = pt.khoang_so_sanh(tu, den)
    khoang = "luỹ kế" if luy_ke else f"{_ngan(tu)} - {_ngan(den)}"
    so_voi = "cùng kỳ tháng trước" if luy_ke else f"{_ngan(truoc_tu)} - {_ngan(truoc_den)}"
    chenh = int(tong.get("chenh_ck") or 0)
    pct = lambda v: "–" if v is None else f"{v:.0f}%"            # noqa: E731
    return [
        kpi(f"Online {khoang}", f"{int(tong.get('online') or 0)}", f"{chenh:+d} so với {so_voi}", "ok" if chenh >= 0 else "bad"),
        kpi("VVIP/PTTB", pct(tong.get("kem_vvip")), f"{int(tong.get('vvip') or 0)} V.VIP trên {int(tong.get('online') or 0)} online"),
        kpi("Camera/PTTB", pct(tong.get("kem_camera")), f"{int(tong.get('camera') or 0)} camera trên {int(tong.get('online') or 0)} online"),
        kpi(f"Bán mới {khoang}", f"{int(tong.get('ban_moi') or 0)}", f"{int(tong.get('ban_moi_ngay') or 0)} trong ngày {_ngan(den)}"),
        kpi("HĐ chờ từ 7 ngày", f"{int(tong.get('ton_qua_7') or 0)}", f"trên {int(tong.get('ton') or 0)} hợp đồng chưa online",
            "warn" if tong.get("ton_qua_7") else "ok"),
    ]


def register(app):
    from app.ui.pages import phongonline_tinh
    _gan_chon_ky(app)
    phongonline_tinh.register(app)

    @app.callback(
        Output("po-kpi", "children"), Output("po-badge", "children"), Output("po-canh-bao", "children"),
        Output("po-mo-ta", "children"), Output("po-nv", "columnDefs"), Output("po-nv", "rowData"),
        Output("po-nv", "pinnedBottomRowData"),
        Input("po-khoang", "start_date"), Input("po-khoang", "end_date"), Input("po-xem", "value"))
    def _cap_nhat(tu, den, xem):
        if not _duoc_xem() or not den:
            raise PreventUpdate
        tu, den, _ = khoang_xem(tu, den)
        d = date.fromisoformat(den)
        thang, ngay = f"{d.year}-{d.month:02d}", d.day
        luy_ke = tu.endswith("-01")
        tam_tinh, luc = trang_thai_ngay(den)
        nv = po.bang_nhan_su(thang, ngay, tu)
        rows, tong = cp.dong_nhan_su(nv)
        du_lieu = nv[nv.loai_dong == "data"]
        can_chu_y = du_lieu[du_lieu.muc_chu_y.fillna("") != ""]
        so_ngay_ngay = int((can_chu_y.muc_chu_y == quy_tac.TRAO_DOI_NGAY).sum())
        badge = ""
        if luc:
            badge = (html.Span([html.I(className="cham nhap-nhay"), f"Đang cập nhật · số lúc {luc:%H:%M}"], className="badge warn")
                     if tam_tinh else html.Span([html.I(className="cham"), "Đã chốt số"], className="badge ok"))
        canh_bao = alert([html.B(f"Ngày {ngay:02d}/{d.month:02d} đang cập nhật. "), f"Số tính đến {luc:%H:%M}."],
                         "warn") if tam_tinh and luc else ""
        mo_ta = (f"{int((du_lieu.khong_xet != 'Trưởng phòng').sum())} nhân sự · {so_ngay_ngay} trao đổi ngay · "
                 f"{len(can_chu_y) - so_ngay_ngay} theo dõi · " + (f"luỹ kế 01 - {_ngan(den)}" if luy_ke else f"từ {_ngan(tu)} đến {_ngan(den)}"))
        cols = _them_muc_tieu(lk.them_giai_thich(_cot_nv(thang, ngay, tong, xem or "ban")), rows, tong, thang, co_htkh=luy_ke)
        if not luy_ke:
            _doi_tieu_de(cols, tu, den)
        return (_the(tong, tu, den), badge, canh_bao, mo_ta, cols, rows, [tong])

    app.callback(Output("po-nv", "rowTransaction"), Output("po-nv", "pinnedBottomRowData", allow_duplicate=True), Output("po-mt-msg", "children"),
                 Input("po-nv", "cellValueChanged"), State("po-khoang", "end_date"), State("po-nv", "rowData"), State("po-nv", "pinnedBottomRowData"),
                 prevent_initial_call=True)(luu_muc_tieu)

    @app.callback(Output("po-khtn", "columnDefs"), Output("po-khtn", "rowData"), Output("po-khtn", "pinnedBottomRowData"),
                  Output("po-khtn-mo-ta", "children"), Input("po-khoang", "start_date"), Input("po-khoang", "end_date"),
                  Input("po-khtn-xem", "value"))
    def _khtn(tu, den, xem):
        if not _duoc_xem() or not den:
            raise PreventUpdate
        tu, den, _ = khoang_xem(tu, den)
        d, tu_ngay = date.fromisoformat(den), int(tu[8:10])
        df = po.khtn_theo_ngay(f"{d.year}-{d.month:02d}", d.day, tu_ngay)
        if df.empty:
            return [], [], [], "Chưa có nhân sự để báo cáo."
        so = {"type": "numericColumn", "valueFormatter": SO_TRONG, "minWidth": 70, "flex": 1}
        ten = {"field": "ho_ten", "headerName": "Nhân sự", "pinned": "left", "width": 190, "tooltipField": "acc",
               "cellClass": "o-dam"}
        trong = "trong tháng" if tu_ngay == 1 else f"từ {_ngan(tu)}"
        mo_ta = f"{int(df.so_ngay_nhap.gt(0).sum())}/{len(df)} bạn đã báo KHTN {trong} · tính đến {d:%d/%m/%Y}"
        if xem == "ngay":
            cot = [ten] + [{"field": c, "headerName": c[1:], "width": 52, "minWidth": 46, "type": "numericColumn",
                            "valueFormatter": SO_TRONG, "cellClass": "o-giua " + lop_cot_ngay(f"{d.year}-{d.month:02d}", c[1:]),
                            "headerClass": "tieu-de-giua"} for c in df.columns if c.startswith("d") and c[1:].isdigit()]
            cot += [{"field": "tb", "headerName": "TB", "pinned": "right", "width": 70, **so, "cellStyle": {"fontWeight": "700"}}]
            tong = {"ho_ten": "TỔNG", **{c: _tong(df[c]) for c in df.columns if c.startswith("d") and c[1:].isdigit()},
                    "tb": _tong(df["tb"])}
            return cot, df.to_dict("records"), [tong], mo_ta
        cot = [ten,
               {"field": "hom_nay", "headerName": f"Hôm nay {d:%d/%m}", **so, "cellStyle": {"fontWeight": "700"}},
               {"field": "hom_qua", "headerName": "Hôm qua", **so},
               {"field": "chenh", "headerName": "+/−", **so, "valueFormatter": CHENH_TRONG,
                "cellStyle": {"styleConditions": [{"condition": "params.value > 0", "style": {"color": "#1B7A4B", "fontWeight": "600"}},
                                                  {"condition": "params.value < 0", "style": {"color": "#B3261E", "fontWeight": "600"}}]}},
               {"field": "tb", "headerName": "TB tháng" if tu_ngay == 1 else "TB khoảng", **so}, {"field": "cao_nhat", "headerName": "Cao nhất", **so},
               {"field": "so_ngay_nhap", "headerName": "Số ngày đã nhập", **so}]
        df["chenh"] = df.hom_nay - df.hom_qua
        tong = {"ho_ten": "TỔNG", "hom_nay": _tong(df.hom_nay), "hom_qua": _tong(df.hom_qua), "chenh": _tong(df.chenh),
                "tb": _tong(df.tb), "cao_nhat": _tong(df.cao_nhat)}
        return cot, df.to_dict("records"), [tong], mo_ta

    @app.callback(Output("po-khtn-tai", "data"), Input("po-khtn-xls", "n_clicks"), State("po-khoang", "start_date"),
                  State("po-khoang", "end_date"), prevent_initial_call=True)
    def _khtn_excel(_n, tu, den):
        if not _duoc_xem() or not den:
            raise PreventUpdate
        tu, den, _ = khoang_xem(tu, den)
        d = date.fromisoformat(den)
        df = po.khtn_theo_ngay(f"{d.year}-{d.month:02d}", d.day, int(tu[8:10]))
        if df.empty:
            raise PreventUpdate
        ngay_cot = [c for c in df.columns if c.startswith("d") and c[1:].isdigit()]
        out = df[["ho_ten", "acc"]].rename(columns={"ho_ten": "Nhân sự", "acc": "Acc"})
        for c in ngay_cot:
            out[c[1:]] = df[c]
        out["Trung bình"], out["Cao nhất"], out["Số ngày đã nhập"] = df.tb, df.cao_nhat, df.so_ngay_nhap
        ghi_log("xuat_khtn_phong_online", f"{_ngan(tu)} - {d:%d/%m/%Y}")
        ten = f"{d:%Y%m%d}" if tu.endswith("-01") else f"{tu.replace('-', '')}-{d:%Y%m%d}"
        return dcc.send_data_frame(out.to_excel, f"KHTN_PhongOnline_{ten}.xlsx", sheet_name="KHTN", index=False)

    @app.callback(Output("po-nv-ngay", "columnDefs"), Output("po-nv-ngay", "rowData"), Output("po-ngay-mo-ta", "children"),
                  Input("po-khoang", "start_date"), Input("po-khoang", "end_date"), Input("po-khoi", "value"),
                  Input("po-khoi-xem", "value"))
    def _ngay_theo_nhan_su(tu, den, khoi, xem):
        if not _duoc_xem() or not den:
            raise PreventUpdate
        tu, den, _ = khoang_xem(tu, den)
        d, tu_ngay = date.fromisoformat(den), int(tu[8:10])
        thang = f"{d.year}-{d.month:02d}"
        df = po.so_theo_ngay(thang, d.day, khoi or "online", cong_don=xem == "congdon", tu_ngay=tu_ngay)
        ngay_cols = [c for c in df.columns if c.isdigit()]
        cols = [{"field": "acc", "headerName": "Acc nhân viên", "pinned": "left", "width": 170, "cellStyle": {"fontWeight": "600"}},
                {"field": "ten", "headerName": "Họ tên", "pinned": "left", "width": 170}]
        cols += [{"field": c, "headerName": c.zfill(2), "width": 48, "flex": 1, "minWidth": 44, "type": "numericColumn",
                  "cellStyle": HEAT_NGAY, "cellClass": f"o-giua {lop_cot_ngay(thang, c)}".strip(),
                  "headerClass": f"tieu-de-giua {lop_cot_ngay(thang, c)}".strip()} for c in ngay_cols]
        cols.append({"field": "Tổng", "headerName": "TỔNG", "pinned": "right", "width": 84, "type": "numericColumn",
                     "cellClass": "o-giua", "headerClass": "tieu-de-giua", "cellStyle": {"fontWeight": "700"}})
        cach = f"cộng dồn từ ngày {tu_ngay:02d}" if xem == "congdon" else "số của riêng từng ngày"
        mo_ta = (f"{TEN_KHOI.get(khoi or 'online')} · {int((df.loai_dong == 'data').sum())} nhân sự · {tu_ngay:02d}-{d:%d/%m/%Y} · {cach}. "
                 f"Tổng các nhân viên bằng số của {po.TEN}.")
        return cols, df.to_dict("records"), mo_ta

    @app.callback(Output("po-nv", "dashGridOptions"), Input("po-tim", "value"), prevent_initial_call=True)
    def _tim(chu):
        if not _duoc_xem():
            raise PreventUpdate
        p = Patch()
        p["quickFilterText"] = chu or ""
        return p
