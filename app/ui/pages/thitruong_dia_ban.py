"""Tab "Tổng quan" và "Địa bàn" của trang "Đi thị trường": bức tranh Đà Nẵng, Quảng Nam theo phường / xã và POP, xem chi tiết một địa bàn, so hai địa bàn.
Số liệu và công thức ở `app/thi_truong/dia_ban.py` (Tiềm năng), `diem_phuong.py` (Cần đi, chỉ phường Đà Nẵng), `nguon_dvkh.py` (Cần giữ khách) và `nang_luc.py` (Kỹ thuật, port).
Tổng quan chỉ Ban Giám đốc; Địa bàn ai vào được mục này cũng xem, nhưng số Dịch vụ khách hàng chỉ Ban Giám đốc (kiểm ở máy chủ)."""
from __future__ import annotations

from datetime import date

import plotly.graph_objects as go
from dash import Input, Output, Patch, State, dcc, html
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.thi_truong import dia_ban as db
from app.thi_truong import diem_phuong as dp
from app.thi_truong import nang_luc as nl
from app.thi_truong import nguon_dvkh as dv
from app.thi_truong import quyen
from app.thoi_gian import gio_viet_nam
from app.ui.components import alert, callback_can_quyen, card, chu_giai, cua_so, field, kpi, pct_vn, seg_control, so_vn
from app.ui.icons import icon
from app.ui.luoi import LOP, SO, bang

KHU_CHON = [("", "Cả hai"), ("DNG", "Đà Nẵng"), ("QNM", "Quảng Nam")]
PHAN_TRAM = {"function": "params.value == null ? '–' : Number(params.value).toLocaleString('vi-VN', {maximumFractionDigits: 1}) + '%'"}
DOI = {"function": "params.value == null ? '–' : (params.value > 0 ? '+' : '') + Number(params.value).toLocaleString('vi-VN', {maximumFractionDigits: 0}) + '%'"}
DIEM = {"function": "params.value == null ? '–' : params.value"}


def _so(field_: str, ten: str, rong: int, dinh_dang=SO, chu_thich: str = "", **them) -> dict:
    cot = {"field": field_, "headerName": ten, "type": "numericColumn", "width": rong, "valueFormatter": dinh_dang, **them}
    return {**cot, "headerName": f"{ten} ⓘ", "headerTooltip": chu_thich, "headerClass": "co-chu-thich"} if chu_thich else cot


TIP_TIEM_NANG = (f"Điểm 0 đến 100.\n60: số hợp đồng đã online so với địa bàn dẫn đầu.\n25: tỷ lệ online.\n15: đà tăng online 2 tháng gần nhất so 2 tháng trước.\n"
                 f"Địa bàn dưới {db.MAU_TOI_THIEU} hợp đồng thì không chấm.")
TIP_CAN_DI = "Điểm 0 đến 100, chỉ phường Đà Nẵng.\n40: đơn vị ngoài bán vào nhiều.\n30: sale mình bán giảm.\n30: lâu chưa đi."
TIP_CAN_GIU = ("Điểm 0 đến 100, chỉ phường Đà Nẵng, số của Dịch vụ khách hàng.\n40: tỷ lệ rời mạng.\n30: khiếu nại trên 1.000 khách.\n15: nguy cơ rời mạng trên 1.000 khách.\n"
               "15: hoá đơn chưa thu.\nBằng mức chung được nửa điểm, từ gấp đôi mức chung được đủ điểm.")
TIP_NANG_LUC = ("Xét trước khi đẩy bán.\nKỹ thuật quá tải: sự cố hoặc tồn triển khai gấp từ 1,5 lần mức chung, hay đúng hẹn dưới 80%.\nHết port: còn trống dưới 10%.\n"
                "Khảo sát trước: chưa đủ số Kỹ thuật (kể cả báo cáo sự cố) và port còn mới.")
MAU_NANG_LUC = {"styleConditions": [{"condition": "params.value == 'Kỹ thuật quá tải' || params.value == 'Hết port'", "style": {"color": "#B42318", "fontWeight": 600}},
                                    {"condition": "params.value == 'Port còn ít'", "style": {"color": "#B54708", "fontWeight": 600}},
                                    {"condition": "params.value == 'Đủ điều kiện'", "style": {"color": "#067647", "fontWeight": 600}}]}
COT_NL = [_so("port_trong", "Port trống", 110), {"field": "nang_luc", "headerName": "Năng lực ⓘ", "width": 160, "headerTooltip": TIP_NANG_LUC, "headerClass": "co-chu-thich", "cellStyle": MAU_NANG_LUC}]
MOT_SO = {"function": "params.value == null ? '–' : Number(params.value).toLocaleString('vi-VN', {maximumFractionDigits: 2})"}
TEN_GON = {"field": "nhan", "minWidth": 150, "flex": 1, "tooltipField": "nhan"}                 # cột tên ở hai bảng ngắn của Tổng quan


def cot_giu() -> list[dict]:
    return [{**TEN_GON, "headerName": "Phường / xã"}, _so("can_giu", "Cần giữ", 105, DIEM, TIP_CAN_GIU), _so("roi_pct", "Rời mạng %", 115, MOT_SO),
            _so("kn_1000", "Khiếu nại / 1.000", 140, MOT_SO), _so("nc_1000", "Nguy cơ rời / 1.000", 150, MOT_SO), _so("no_pct", "Chưa thu %", 110, MOT_SO),
            {"field": "phong_chinh", "headerName": "Phòng bán nhiều", "width": 145}, {"field": "lan_di", "headerName": "Lần đi gần nhất", "width": 150}]


def cot_bang(cap: str, bgd: bool = False) -> list[dict]:
    doi_ung = ([{"field": "doi_ung", "headerName": "Phường chính", "width": 175}] if cap == "pop" else [_so("so_doi_ung", "Số POP", 95)])
    return [{"field": "hang", "headerName": "Hạng", "width": 72, "pinned": "left", "valueFormatter": DIEM},
            {"field": "nhan", "headerName": db.CAP[cap], "minWidth": 170, "flex": 1, "cellClass": "o-bam", "pinned": "left"},
            {"field": "khu_ten", "headerName": "Khu vực", "width": 115},
            _so("diem", "Tiềm năng", 120, DIEM, TIP_TIEM_NANG),
            *([_so("can_di", "Cần đi", 105, DIEM, TIP_CAN_DI)] if cap == "phuong" else []),
            *([_so("can_giu", "Cần giữ", 105, DIEM, TIP_CAN_GIU)] if cap == "phuong" and bgd else []), *COT_NL,
            _so("tao", "HĐ tạo", 95), _so("online", "Online", 95), _so("ty_le", "Tỷ lệ online", 120, PHAN_TRAM, "Trong số hợp đồng tạo trong kỳ, bao nhiêu phần trăm đã online."),
            _so("da_tang", "Đà tăng", 100, DOI, "Online của 2 tháng đã khép gần nhất so 2 tháng trước đó."),
            *doi_ung, {"field": "phong_chinh", "headerName": "Phòng bán nhiều", "width": 145},
            *([{"field": "lan_di", "headerName": "Lần đi gần nhất", "width": 170}] if cap == "phuong" else [])]


def _loc(tien_to: str, thang: list[str], them: list | None = None) -> html.Div:
    chon = [{"label": "Cả 6 tháng", "value": ""}] + [{"label": f"Tháng {t[5:]}/{t[:4]}", "value": t} for t in reversed(thang)]
    return html.Div([field("Khu vực", seg_control(f"{tien_to}-khu", KHU_CHON, "")), field("Kỳ", dcc.Dropdown(id=f"{tien_to}-thang", options=chon, value="", clearable=False)), *(them or [])],
                    className="dtt-hang dtt-loc")


def vung(thang: list[str]) -> list:
    an = {"display": "none"}
    bgd = quyen.la_bgd(current_user)
    tong_quan = html.Div([
        card([_loc("dtt-tq", thang), html.Div(id="dtt-tq-moc", className="desc dtt-dp-moc"), html.Div(id="dtt-tq-kpi", className="kpi-row kpi-5")], title="Tổng quan thị trường"),
        card(dcc.Loading(dcc.Graph(id="dtt-tq-hinh", config={"displayModeBar": False}), type="dot"), title="Hợp đồng tạo và online theo tháng", desc="Đổi khu vực ở ô lọc phía trên."),
        html.Div([card(bang("dtt-tq-tiem", [{**TEN_GON, "headerName": "Phường / xã"}, {"field": "khu_ten", "headerName": "Khu vực", "width": 105},
                                            _so("diem", "Tiềm năng", 110, DIEM, TIP_TIEM_NANG), _so("online", "Online", 85)]),
                       title="Phường tiềm năng nhất", desc="Bán tốt và đang lên. Bấm tab Địa bàn để xem đủ."),
                  card(bang("dtt-tq-can", [{**TEN_GON, "headerName": "Phường / xã"}, _so("can_di", "Cần đi", 95, DIEM, TIP_CAN_DI),
                                           {"field": "lan_di", "headerName": "Lần đi gần nhất", "width": 150}]),
                       title="Phường cần đi nhất (Đà Nẵng)", desc="Bị đơn vị ngoài bán vào, mình giảm, hoặc lâu chưa ai xuống.")], className="dtt-doi"),
        card([html.Div(id="dtt-tq-dvkh"), bang("dtt-tq-giu", cot_giu())], title="Phường cần giữ khách nhất (Đà Nẵng)",
             desc="Rời mạng, khiếu nại, nguy cơ rời mạng, nợ cước cao hơn mức chung. Nên đi cùng Dịch vụ khách hàng."),
    ], id="dtt-vung-tq", style=an)
    dia_ban = html.Div([
        card([_loc("dtt-db", thang, [field("Xem theo", seg_control("dtt-db-cap", list(db.CAP.items()), "phuong")),
                                      field("Tìm", dcc.Input(id="dtt-db-tim", type="search", className="o-tim", placeholder="Tên phường hoặc mã POP", autoComplete="off"))]),
              html.Div(id="dtt-db-moc", className="desc dtt-dp-moc"),
              bang("dtt-db-bang", cot_bang("phuong", bgd), cao=520, lop=f"{LOP} luoi-ke", tuy_chon={"rowSelection": {"mode": "singleRow", "checkboxes": False, "enableClickSelection": True}}),
              html.Div([icon("zoom_in", 14), html.Span("Bấm vào một địa bàn để xem chi tiết")], className="goi-y-bam"),
              chu_giai("Cách tính", [("Số liệu", "Hợp đồng Internet theo CN quản lý Đà Nẵng và Quảng Nam, không tính hợp đồng chi nhánh khác bán hộ (riêng điểm Cần đi có tính). Khác cách đếm của Báo cáo Tổng."),
                                     ("Tiềm năng", TIP_TIEM_NANG.replace("\n", " ")), ("Cần đi", TIP_CAN_DI.replace("\n", " ") + " Tính trên 90 ngày gần nhất, không đổi theo ô Kỳ."),
                                     *([("Cần giữ", TIP_CAN_GIU.replace("\n", " "))] if bgd else []),
                                     ("Năng lực", TIP_NANG_LUC.replace("\n", " ") + " Số lấy từ file Kỹ thuật và bảng port do Ban Giám đốc nạp.")])], title="Địa bàn"),
        card([html.Div([field("Địa bàn A", dcc.Dropdown(id="dtt-db-a", options=[], placeholder="Chọn địa bàn")), field("Địa bàn B", dcc.Dropdown(id="dtt-db-b", options=[], placeholder="Chọn địa bàn"))],
                       className="dtt-doi"),
              html.Div(id="dtt-db-ss")], title="So sánh hai địa bàn", desc="Cùng khu vực, cấp và kỳ đang lọc ở bảng trên."),
    ], id="dtt-vung-db", style=an)
    return [tong_quan, dia_ban, cua_so("dtt-db-md")]


# ------------------------------------------------------------------ số liệu để vẽ
def _can_di() -> dict:
    kq = dp.bang_diem(gio_viet_nam())
    return {x["phuong"]: x for x in (kq or {}).get("phuong", [])}


def _canh_bao_ngoai() -> str:
    return (dp.bang_diem(gio_viet_nam()) or {}).get("canh_bao", "")


def _lan_di_chu(x: dict | None) -> str:
    if not x or not x["lan_cuoi"]:
        return "Chưa ghi nhận"
    return f"{date.fromisoformat(x['lan_cuoi']):%d/%m} ({', '.join(x['phong_cuoi'])})"


def them_can_di(rows: list[dict], can: dict) -> list[dict]:
    """Gắn điểm Cần đi và lần đi gần nhất vào các dòng phường Đà Nẵng."""
    for r in rows:
        x = can.get(r["ten"]) if r["khu"] == "DNG" else None
        r["can_di"] = x["diem"] if x else None
        r["lan_di"] = _lan_di_chu(x) if r["khu"] == "DNG" else "–"
    return rows


def them_can_giu(rows: list[dict], kq: dict | None) -> list[dict]:
    """Gắn điểm Cần giữ (số DVKH) vào các dòng phường Đà Nẵng."""
    for r in rows:
        x = dv.cua_phuong(kq, r["ten"]) if r["khu"] == "DNG" else None
        r["can_giu"] = x["diem"] if x else None
    return rows


def dong_giu(phuong: list[dict], kq: dict | None, toi_da: int = 8) -> list[dict]:
    """Các phường điểm Cần giữ cao nhất, kèm phòng bán nhiều và lần đi gần nhất lấy từ bảng địa bàn."""
    kd = {dv.khoa(r["ten"]): r for r in phuong if r["khu"] == "DNG"}
    ds = sorted((x for x in (kq or {}).get("phuong", {}).values() if x["diem"] is not None), key=lambda x: (-x["diem"], x["ten"]))[:toi_da]
    return [{**{k: x[k] for k in ("roi_pct", "kn_1000", "nc_1000", "no_pct")}, "nhan": x["ten"], "can_giu": x["diem"],
             "phong_chinh": kd.get(dv.khoa(x["ten"]), {}).get("phong_chinh", ""), "lan_di": kd.get(dv.khoa(x["ten"]), {}).get("lan_di", "–")} for x in ds]


def _moc_dvkh(kq: dict | None):
    if kq is None:
        return alert("Chưa có số Dịch vụ khách hàng. Nạp file DVKH ở khối Dịch vụ khách hàng.", "warn")
    return alert(dv.chu_moc(kq), "warn") if kq["cu"] else html.Div(dv.chu_moc(kq), className="desc")


def them_nang_luc(rows: list[dict], kq: dict | None, cap: str) -> list[dict]:
    for r in rows:
        x = nl.cua(kq, cap, r["ten"])
        r["nang_luc"] = x["nhan"] if x else "Chưa có số"
        r["port_trong"] = x["port"]["trong"] if x and x["port"] else None
    return rows


def the_port(khu: str) -> tuple:
    """Thẻ "Port còn trống" của Tổng quan, theo lần chốt mới nhất của từng POP."""
    p = nl.doc_port_moi()
    if len(p) and khu:
        p = p[p["pop"].str.startswith(khu)]
    if not len(p):
        return kpi("Port còn trống", "Chưa có", "Nạp bảng port ở tab Nguồn dữ liệu")
    return kpi("Port còn trống", so_vn(p.trong.sum()), f"trên {so_vn(p.tong.sum())} port của {so_vn(len(p))} POP, chốt tới {p.ngay.max():%d/%m}")


def _du_lieu():
    den = db.ngay_cuoi(gio_viet_nam().date())
    return (den, db.doc(den)) if den else (None, None)


def _moc(df, den: date, thang: str) -> str:
    dau = df.ngay_tao.min()
    tu = db.tu_ngay(den) if dau != dau else dau.date()                                  # database mới nạp có thể chưa đủ 6 tháng: ghi ngày thật
    ky = f"tháng {thang[5:]}/{thang[:4]}" if thang else f"tạo từ {tu:%d/%m/%Y}"
    return f"Hợp đồng Internet {ky}, số tới {den:%d/%m/%Y} (chưa tính hôm nay). Khu vực theo CN quản lý của hợp đồng, không tính hợp đồng chi nhánh khác bán hộ."


def hinh_thang(dong: list[dict], cao: int = 280) -> go.Figure:
    x = [f"T{int(d['thang'][5:])}/{d['thang'][2:4]}" for d in dong]
    fig = go.Figure([go.Bar(x=x, y=[d["tao"] for d in dong], name="Hợp đồng tạo", marker_color="#0072BC"),
                     go.Bar(x=x, y=[d["online"] for d in dong], name="Online", marker_color="#F37021")])
    fig.update_layout(height=cao, barmode="group", margin={"l": 8, "r": 8, "t": 10, "b": 8}, legend={"orientation": "h", "y": 1.15}, plot_bgcolor="white", paper_bgcolor="white")
    fig.update_yaxes(gridcolor="#F1F5F9")
    return fig


def tong_quan(khu: str, thang: str):
    """(dòng mốc, thẻ số, biểu đồ, top phường tiềm năng, top phường cần đi, dòng mốc DVKH, top phường cần giữ khách)."""
    den, df = _du_lieu()
    if den is None:
        return "Chưa có hợp đồng nào.", [], go.Figure(), [], [], None, []
    t = db.tom_tat(df, khu, thang)
    the = [kpi("Hợp đồng tạo", so_vn(t["tao"]), f"{so_vn(t['so_phuong'])} phường, xã có hợp đồng"), kpi("Online", so_vn(t["online"]), "theo ngày online trong kỳ"),
           kpi("Tỷ lệ online", pct_vn(t["ty_le"]), f"{so_vn(t['online_lua'])} trong {so_vn(t['tao'])} hợp đồng tạo đã online"),
           kpi("POP có hợp đồng", so_vn(t["so_pop"]), f"{pct_vn(t['co_pop'])} hợp đồng có mã POP"), the_port(khu)]
    phuong = them_can_di(db.bang(df, "phuong", khu, thang, den), _can_di())
    can = sorted((r for r in phuong if r["can_di"] is not None), key=lambda r: -r["can_di"])[:8]
    kq = dv.bang(gio_viet_nam().date())
    giu = [] if khu == "QNM" else dong_giu(phuong, kq)                          # DVKH chỉ có Đà Nẵng
    moc = " ".join(x for x in (_moc(df, den, thang), _canh_bao_ngoai()) if x)
    return moc, the, hinh_thang(db.theo_thang(df, khu)), [r for r in phuong if r["diem"] is not None][:8], can, _moc_dvkh(kq), giu


def bang_dia_ban(khu: str, thang: str, cap: str, bgd: bool = False):
    """(dòng mốc, cột, dòng, lựa chọn so sánh). Số Dịch vụ khách hàng chỉ gắn khi `bgd`."""
    den, df = _du_lieu()
    if den is None:
        return "Chưa có hợp đồng nào.", cot_bang(cap, bgd), [], []
    rows = db.bang(df, cap, khu, thang, den)
    nang = nl.bang(den, gio_viet_nam().date(), cap)
    them_nang_luc(rows, nang, cap)
    moc = _moc(df, den, thang) + f" {so_vn(len(rows))} địa bàn, {so_vn(sum(1 for r in rows if r['diem'] is not None))} đủ mẫu để chấm. {nl.chu_moc(nang)}"
    if cap == "phuong":
        them_can_di(rows, _can_di())
        moc = " ".join(x for x in (moc, _canh_bao_ngoai()) if x)
        if bgd:
            kq = dv.bang(gio_viet_nam().date())
            them_can_giu(rows, kq)
            moc += " " + (dv.chu_moc(kq) if kq else "Chưa có số Dịch vụ khách hàng.")
    chon = [{"label": f"{r['nhan']} · {r['khu_ten']}", "value": r["khoa"]} for r in rows]
    return moc, cot_bang(cap, bgd), rows, chon


def ve_so_sanh(khu: str, thang: str, cap: str, a: str, b: str):
    if not a or not b or a == b:
        return html.Div("Chọn hai địa bàn khác nhau.", className="desc")
    den, df = _du_lieu()
    rows = db.bang(df, cap, khu, thang, den) if den else []
    ten = {r["khoa"]: r["nhan"] for r in rows}
    dong = db.so_sanh(rows, a, b)
    if not dong:
        return html.Div("Địa bàn không có số trong kỳ đang lọc.", className="desc")
    chu = lambda v, dv, dau=False: "–" if v is None else so_vn(v, 0 if float(v).is_integer() else 1, dau) + dv                    # noqa: E731
    return html.Table([html.Thead(html.Tr([html.Th("Chỉ số"), html.Th(ten[a]), html.Th(ten[b]), html.Th("A hơn B")])),
                       html.Tbody([html.Tr([html.Td(d["chi_so"]), html.Td(chu(d["a"], d["don_vi"])), html.Td(chu(d["b"], d["don_vi"])),
                                            html.Td(chu(d["chenh"], " điểm %" if d["don_vi"] else "", True))]) for d in dong])], className="dtt-ss")


# ------------------------------------------------------------------ chi tiết một địa bàn
def _khoi(ten: str, diem, toi_da: int, *dong) -> html.Div:
    return html.Div([html.H4(f"{ten}: {diem} / {toi_da} điểm" if diem is not None else ten), *[html.P(d) for d in dong if d]], className="dtt-dp-khoi")


def can_di(phuong: str) -> list:
    """Giải thích điểm Cần đi của một phường Đà Nẵng; tính lại ở máy chủ, không tin số gửi từ trình duyệt."""
    kq = dp.bang_diem(gio_viet_nam())
    x = next((p for p in (kq or {}).get("phuong", []) if p["phuong"] == phuong), None)
    if x is None:
        return [html.Div("Phường này không có số để chấm điểm Cần đi.", className="desc")]
    it = x["it_du_lieu"]
    don_vi = ", ".join(f"{cn} {so_vn(so)}" for cn, so in x["don_vi_ngoai"])
    doi = ("30 ngày trước đó mình chưa bán hợp đồng nào nên không tính giảm." if x["thay_doi"] is None else
           f"Thay đổi: {'tăng' if x['thay_doi'] > 0 else 'giảm' if x['thay_doi'] < 0 else 'không đổi'}" + (f" {so_vn(abs(x['thay_doi']), 1)}%." if x["thay_doi"] else "."))
    lan = ("Chưa có lần đi nào được ghi nhận ở phường này." if not x["lan_cuoi"] else
           f"Lần đi gần nhất: {date.fromisoformat(x['lan_cuoi']):%d/%m/%Y} ({', '.join(x['phong_cuoi'])}), cách {x['so_ngay']} ngày.")
    dau = f"Cần đi: ít dữ liệu, không chấm (dưới {dp.IT_DU_LIEU} hợp đồng)" if it else f"Cần đi: {x['diem']} / 100 điểm, hạng {x['hang']}"
    return [html.H3(dau), alert(kq["canh_bao"], "warn") if kq.get("canh_bao") else None,
            _khoi("Bên ngoài bán vào", x["d_ngoai"], dp.TOI_DA["ngoai"], f"{so_vn(x['ngoai'])} trong {so_vn(x['so_hd'])} hợp đồng mới 90 ngày ({so_vn(x['ty_le_ngoai'], 1)}%) do đơn vị ngoài Đà Nẵng, Quảng Nam bán.",
                  None if it else f"Phường cao nhất là {so_vn(kq['cao_nhat'], 1)}%, được đủ {dp.TOI_DA['ngoai']} điểm.", f"Đơn vị ngoài bán nhiều nhất: {don_vi}." if don_vi else None),
            _khoi("Sale mình giảm", x["d_giam"], dp.TOI_DA["giam"], f"{kq['moi_tu']:%d/%m}–{kq['den']:%d/%m} mình bán {so_vn(x['minh_moi'])} hợp đồng; {kq['truoc_tu']:%d/%m}–{kq['truoc_den']:%d/%m} bán {so_vn(x['minh_truoc'])}.", doi),
            _khoi("Lâu chưa đi", x["d_lau"], dp.TOI_DA["lau"], lan),
            _khoi("Tham khảo, không cộng điểm", None, 0, f"Khách đăng ký online: {so_vn(x['dkol'])} hợp đồng ({pct_vn(x['ty_le_dkol'])}) trong 90 ngày.")]


def _bang_nho(cot: list[str], dong: list[tuple]) -> html.Table:
    if not dong:
        return html.Div("Chưa có số trong 90 ngày.", className="desc")
    return html.Table([html.Thead(html.Tr([html.Th(c) for c in cot])), html.Tbody([html.Tr([html.Td(a), html.Td(so_vn(b)), html.Td(so_vn(c))]) for a, b, c in dong])], className="dtt-ss")


def _so_le(v, dv_: str = "") -> str:
    return "–" if v is None else so_vn(v, 2) + dv_


def khoi_dvkh(ten: str) -> list:
    """Khối "Dịch vụ khách hàng" của cửa sổ một phường Đà Nẵng (chỉ Ban Giám đốc)."""
    kq = dv.bang(gio_viet_nam().date())
    x = dv.cua_phuong(kq, ten)
    if x is None:
        return [html.H3("Dịch vụ khách hàng"), html.Div("Chưa có số Dịch vụ khách hàng cho phường này.", className="desc")]
    dau = (f"Cần giữ khách: {x['diem']} / 100 điểm, hạng {x['hang']}" if x["diem"] is not None else
           f"Cần giữ khách: không chấm ({so_vn(x['kh'])} khách đang dùng, dưới mức tối thiểu)")
    dong = []
    for k, (cot, nhan, don_vi) in dv.CHI_SO.items():
        p = x["phan"].get(k)
        dong.append(html.Tr([html.Td(nhan), html.Td(_so_le(x.get(cot), don_vi)), html.Td(_so_le(kq["tb"].get(cot), don_vi)), html.Td(f"{so_vn(p[0], 0)} / {so_vn(p[1], 0)}" if p else "–")]))
    dem = lambda v: "chưa có" if v is None else so_vn(v)                                                          # noqa: E731
    chu = (f"{so_vn(x['kh'])} khách đang dùng, {dem(x['roi'])} khách rời mạng, {dem(x['cho_tl'])} chờ thanh lý. {dem(x['khieu_nai'])} khiếu nại, {dem(x['thanh_ly'])} yêu cầu thanh lý, "
           f"{dem(x['ton'])} yêu cầu chưa xử lý xong, {dem(x['ha_tang'])} lượt chăm sóc vì chất lượng hạ tầng.")
    return [html.H3(dau), html.Table([html.Thead(html.Tr([html.Th(c) for c in ("Chỉ số", "Phường", "Mức chung", "Điểm")])), html.Tbody(dong)], className="dtt-ss"),
            html.P(chu), html.Div(dv.chu_moc(kq), className="desc")]


def khoi_nang_luc(cap: str, ten: str, den: date, bgd: bool = False) -> list:
    """Khối "Năng lực triển khai" của cửa sổ một địa bàn. Tỷ lệ trên khách đang dùng (số DVKH) chỉ hiện khi `bgd`."""
    kq = nl.bang(den, gio_viet_nam().date(), cap)
    x = nl.cua(kq, cap, ten)
    if x is None:
        return [html.H3("Năng lực triển khai: chưa có số"), html.Div(nl.chu_moc(kq), className="desc")]
    kt, port = x["kt"], x["port"]
    dong = []
    if port:
        dong.append(f"Port: còn trống {so_vn(port['trong'])} / {so_vn(port['tong'])} ({so_vn(port['ty'], 1)}%).")
    if kt:
        duoc = bgd or kt["mau"] != nl.MAU_KHACH
        ty = lambda v: f" ({so_vn(v, 1)} trên 1.000 {kt['mau']})" if duoc and v is not None else ""                      # noqa: E731
        dong += [f"Sự cố 30 ngày: {so_vn(kt['su_co'])}{ty(kt['su_co_ty'])}. Hợp đồng đang tồn triển khai: {so_vn(kt['ton'])}{ty(kt['ton_ty'])}.",
                 ("Đúng hẹn triển khai: " + (f"{so_vn(kt['dung_hen'], 0)}% trên {so_vn(kt['viec'])} việc." if kt["dung_hen"] is not None else "chưa đủ việc để tính.")),
                 f"Kỹ thuật viên có việc ở đây: {so_vn(kt['ktv'])} người."]
    return [html.H3(f"Năng lực triển khai: {x['nhan']}"), *[html.P(d) for d in dong], html.Ul([html.Li(s) for s in kt["ly_do"]]) if kt and kt["ly_do"] else None,
            html.Div(nl.chu_moc(kq), className="desc")]


def chi_tiet(cap: str, khoa: str, bgd: bool = False) -> tuple[str, list]:
    """(tiêu đề, nội dung) cửa sổ một địa bàn, tính lại ở máy chủ."""
    khu, _, ten = (khoa or "").partition("|")
    den, df = _du_lieu()
    x = db.chi_tiet(df, cap, khu, ten, den) if den and khu in db.KHU and cap in db.CAP else None
    if x is None:
        return ten, [html.Div("Không còn số liệu của địa bàn này.", className="desc")]
    d = x["dong"]
    diem = f"tiềm năng {d['diem']} / 100, hạng {d['hang']}" if d["diem"] is not None else "chưa đủ mẫu để chấm tiềm năng"
    doi_ung = "POP trong phường" if cap == "phuong" else "Phường của POP"
    than = [html.Div([kpi("Hợp đồng tạo", so_vn(d["tao"]), f"{db.SO_THANG} tháng"), kpi("Online", so_vn(d["online"])), kpi("Tỷ lệ online", pct_vn(d["ty_le"])),
                      kpi("Đà tăng online", "–" if d["da_tang"] is None else pct_vn(d["da_tang"], True), "2 tháng gần nhất so 2 tháng trước")], className="kpi-row"),
            dcc.Graph(figure=hinh_thang(x["thang"], 220), config={"displayModeBar": False}),
            html.Div([html.Div([html.H4(f"{doi_ung} (90 ngày)"), _bang_nho(["POP" if cap == "phuong" else "Phường / xã", "HĐ tạo", "Đã online"], x["doi_ung"])]),
                      html.Div([html.H4("Phòng bán ở đây (90 ngày)"), _bang_nho(["Phòng", "HĐ tạo", "Đã online"], x["phong"])])], className="dtt-doi")]
    than += khoi_nang_luc(cap, ten, den, bgd)
    if cap == "phuong" and khu == "DNG":
        than += can_di(ten) + (khoi_dvkh(ten) if bgd else [])
    return f"{d['nhan']} · {d['khu_ten']} · {diem}", than


# ------------------------------------------------------------------ callback
def cb_tong_quan(tab, khu, thang):
    if tab != "tq" or not quyen.la_bgd(current_user):
        raise PreventUpdate
    return tong_quan(khu or "", thang or "")


def cb_bang(tab, khu, thang, cap):
    if tab != "db":
        raise PreventUpdate
    return bang_dia_ban(khu or "", thang or "", cap or "phuong", quyen.la_bgd(current_user))


def cb_so_sanh(a, b, khu, thang, cap):
    return ve_so_sanh(khu or "", thang or "", cap or "phuong", a, b)


def cb_chi_tiet(chon, cap):
    r = (chon or [None])[0]
    if not r or not r.get("khoa"):
        raise PreventUpdate
    tieu_de, than = chi_tiet(cap or "phuong", r["khoa"], quyen.la_bgd(current_user))
    return "modal mo", tieu_de, than


def cb_dong(_nut, _nen):
    return "modal", []


def cb_tim(chu):
    """Ô tìm: chỉ đổi riêng chữ lọc nhanh của bảng."""
    p = Patch()
    p["quickFilterText"] = chu or ""
    return p


def register(app):
    cb = callback_can_quyen(app, "duoc_di_thi_truong")
    cb(Output("dtt-tq-moc", "children"), Output("dtt-tq-kpi", "children"), Output("dtt-tq-hinh", "figure"), Output("dtt-tq-tiem", "rowData"), Output("dtt-tq-can", "rowData"),
       Output("dtt-tq-dvkh", "children"), Output("dtt-tq-giu", "rowData"),
       Input("dtt-tab", "value"), Input("dtt-tq-khu", "value"), Input("dtt-tq-thang", "value"))(cb_tong_quan)
    cb(Output("dtt-db-moc", "children"), Output("dtt-db-bang", "columnDefs"), Output("dtt-db-bang", "rowData"), Output("dtt-db-a", "options"),
       Input("dtt-tab", "value"), Input("dtt-db-khu", "value"), Input("dtt-db-thang", "value"), Input("dtt-db-cap", "value"))(cb_bang)
    cb(Output("dtt-db-b", "options"), Input("dtt-db-a", "options"))(lambda o: o or [])
    cb(Output("dtt-db-ss", "children"), Input("dtt-db-a", "value"), Input("dtt-db-b", "value"), State("dtt-db-khu", "value"), State("dtt-db-thang", "value"), State("dtt-db-cap", "value"))(cb_so_sanh)
    cb(Output("dtt-db-md", "className"), Output("dtt-db-md-tieu-de", "children"), Output("dtt-db-md-than", "children"),
       Input("dtt-db-bang", "selectedRows"), State("dtt-db-cap", "value"), prevent_initial_call=True)(cb_chi_tiet)
    cb(Output("dtt-db-md", "className", allow_duplicate=True), Output("dtt-db-bang", "selectedRows", allow_duplicate=True),
       Input("dtt-db-md-dong", "n_clicks"), Input("dtt-db-md-nen", "n_clicks"), prevent_initial_call=True)(cb_dong)
    cb(Output("dtt-db-bang", "dashGridOptions"), Input("dtt-db-tim", "value"), prevent_initial_call=True)(cb_tim)
