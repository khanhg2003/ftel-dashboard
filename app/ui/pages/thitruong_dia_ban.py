"""Tab "Phường / xã", "Phân tích POP" và "So sánh khu vực" của trang "Đi thị trường": bảng địa bàn, chi tiết một địa bàn, so hai địa bàn. Tab Tổng quan ở `thitruong_tong_quan.py` (dùng lại các hàm ở đây).
Số liệu và công thức ở `app/thi_truong/dia_ban.py` (Tiềm năng), `diem_phuong.py` (Cần đi, chỉ phường Đà Nẵng), `nguon_dvkh.py` (Cần giữ khách) và `nang_luc.py` (Kỹ thuật, port).
Ai vào được mục này cũng xem, nhưng số Dịch vụ khách hàng chỉ Ban Giám đốc (kiểm ở máy chủ), riêng TỶ LỆ RỜI MẠNG theo phường thì trưởng phòng cũng xem (CEO chốt 08/12/2026)."""
from __future__ import annotations

from datetime import date

import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, Patch, State, dcc, html
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.thi_truong import dia_ban as db
from app.thi_truong import diem_phuong as dp
from app.thi_truong import nang_luc as nl
from app.thi_truong import nguon_dvkh as dv
from app.thi_truong import quyen, roi_pop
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
                "Khảo sát trước: chưa đủ số Kỹ thuật (kể cả báo cáo sự cố) và port còn mới.\n"
                "Port của phường: cùng số với bản đồ (hộp cáp nằm trong ranh); chưa đủ file hộp cáp thì để trống.")
MAU_NANG_LUC = {"styleConditions": [{"condition": "params.value == 'Kỹ thuật quá tải' || params.value == 'Hết port'", "style": {"color": "#B42318", "fontWeight": 600}},
                                    {"condition": "params.value == 'Port còn ít'", "style": {"color": "#B54708", "fontWeight": 600}},
                                    {"condition": "params.value == 'Đủ điều kiện'", "style": {"color": "#067647", "fontWeight": 600}}]}
COT_NL = [_so("port_trong", "Port trống", 110), {"field": "nang_luc", "headerName": "Năng lực ⓘ", "width": 160, "headerTooltip": TIP_NANG_LUC, "headerClass": "co-chu-thich", "cellStyle": MAU_NANG_LUC}]
MOT_SO = {"function": "params.value == null ? '–' : Number(params.value).toLocaleString('vi-VN', {maximumFractionDigits: 2})"}
TIP_ROI = "Tỷ lệ khách rời mạng của phường, số Dịch vụ khách hàng.\nChỉ có Đà Nẵng."
TEN_GON = {"field": "nhan", "minWidth": 150, "flex": 1, "tooltipField": "nhan"}                 # cột tên ở các bảng ngắn của Tổng quan


def cot_giu() -> list[dict]:
    return [{**TEN_GON, "headerName": "Phường / xã"}, _so("can_giu", "Cần giữ", 105, DIEM, TIP_CAN_GIU), _so("roi_pct", "Rời mạng %", 115, MOT_SO),
            _so("kn_1000", "Khiếu nại / 1.000", 140, MOT_SO), _so("nc_1000", "Nguy cơ rời / 1.000", 150, MOT_SO), _so("no_pct", "Chưa thu %", 110, MOT_SO),
            {"field": "phong_chinh", "headerName": "Phòng bán nhiều", "width": 145}, {"field": "lan_di", "headerName": "Lần đi gần nhất", "width": 150}]


TIP_ROI_POP = "Số lượt khách rời mạng của POP trong các tháng có số của kỳ đang chọn (file Dịch vụ khách hàng).\nTính cả đã chấm dứt hợp đồng và chủ thuê bao đi vắng, như trong file."
COT_ROI_POP = [_so("roi_so", "Rời mạng", 120, chu_thich=TIP_ROI_POP),
               {"field": "roi_ly_do", "headerName": "Lý do rời nhiều nhất ⓘ", "width": 300, "tooltipField": "roi_ly_do", "headerClass": "co-chu-thich",
                "headerTooltip": "Lý do gặp nhiều nhất và tỷ lệ của nó, tính trên CẢ NĂM (file không chia lý do theo tháng)."}]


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
            *([_so("roi_pct", "Rời mạng %", 125, MOT_SO, TIP_ROI)] if cap == "phuong" else []),
            *(COT_ROI_POP if cap == "pop" and bgd else []),
            *doi_ung, {"field": "phong_chinh", "headerName": "Phòng bán nhiều", "width": 145},
            *([{"field": "lan_di", "headerName": "Lần đi gần nhất", "width": 170}] if cap == "phuong" else [])]


def chon_ky(thang: list[str]) -> list[dict]:
    return [{"label": "Cả 6 tháng", "value": ""}] + [{"label": f"Tháng {t[5:]}/{t[:4]}", "value": t} for t in reversed(thang)]


def _loc(tien_to: str, thang: list[str], them: list | None = None) -> html.Div:
    return html.Div([field("Khu vực", seg_control(f"{tien_to}-khu", KHU_CHON, "")), field("Kỳ", dcc.Dropdown(id=f"{tien_to}-thang", options=chon_ky(thang), value="", clearable=False)),
                     *(them or [])], className="dtt-hang dtt-loc")


def vung(thang: list[str]) -> list:
    """Bảng địa bàn (dùng chung cho tab Phường / xã và Phân tích POP, cấp lấy theo tab) và tab So sánh khu vực."""
    an = {"display": "none"}
    bgd = quyen.la_bgd(current_user)
    dia_ban = html.Div([
        card([_loc("dtt-db", thang, [field("Tìm", dcc.Input(id="dtt-db-tim", type="search", className="o-tim", placeholder="Tên phường hoặc mã POP", autoComplete="off"))]),
              dcc.Store(id="dtt-db-cap", data="phuong"),
              html.Div(id="dtt-db-moc", className="desc dtt-dp-moc"),
              bang("dtt-db-bang", cot_bang("phuong", bgd), cao=520, lop=f"{LOP} luoi-ke", tuy_chon={"rowSelection": {"mode": "singleRow", "checkboxes": False, "enableClickSelection": True}}),
              html.Div([icon("zoom_in", 14), html.Span("Bấm vào một địa bàn để xem chi tiết")], className="goi-y-bam"),
              chu_giai("Cách tính", [("Số liệu", "Hợp đồng Internet theo CN quản lý Đà Nẵng và Quảng Nam, không tính hợp đồng chi nhánh khác bán hộ (riêng điểm Cần đi có tính). Khác cách đếm của Báo cáo Tổng."),
                                     ("Tiềm năng", TIP_TIEM_NANG.replace("\n", " ")), ("Cần đi", TIP_CAN_DI.replace("\n", " ") + " Tính trên 90 ngày gần nhất, không đổi theo ô Kỳ."),
                                     *([("Cần giữ", TIP_CAN_GIU.replace("\n", " "))] if bgd else []),
                                     ("Năng lực", TIP_NANG_LUC.replace("\n", " ") + " Số lấy từ file Kỹ thuật và bảng port do Ban Giám đốc nạp.")])], title="Bảng địa bàn"),
    ], id="dtt-vung-db", style=an)
    so_sanh = html.Div([
        card([_loc("dtt-ss", thang, [field("So theo", seg_control("dtt-ss-cap", list(db.CAP.items()), "phuong"))]),
              html.Div([field("Địa bàn A", dcc.Dropdown(id="dtt-db-a", options=[], placeholder="Chọn địa bàn")), field("Địa bàn B", dcc.Dropdown(id="dtt-db-b", options=[], placeholder="Chọn địa bàn"))],
                       className="dtt-doi"),
              html.Div(id="dtt-db-ss")], title="So sánh hai địa bàn", desc="Chọn khu vực, kỳ và cấp so, rồi chọn hai phường hoặc hai POP."),
    ], id="dtt-vung-ss", style=an)
    return [dia_ban, so_sanh, cua_so("dtt-db-md")]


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


def them_roi_mang(rows: list[dict], kq: dict | None) -> list[dict]:
    """Gắn riêng tỷ lệ rời mạng vào dòng phường Đà Nẵng: số duy nhất của DVKH mà trưởng phòng cũng xem."""
    for r in rows:
        x = dv.cua_phuong(kq, r["ten"]) if r["khu"] == "DNG" else None
        r["roi_pct"] = x["roi_pct"] if x else None
    return rows


def _chu_roi(kq: dict | None) -> str:
    ngay = (kq or {}).get("moc", {}).get("roi_mang")
    return f"Rời mạng chốt {ngay:%d/%m/%Y}." if ngay else "Chưa có số rời mạng."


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


def _thang_trong_khung(den: date) -> list[str]:
    """Các tháng "YYYY-MM" của kỳ "Cả 6 tháng"."""
    return [str(m) for m in pd.period_range(db.tu_ngay(den), den, freq="M")]


def _dung_khu(khu: str, pop: str) -> bool:
    """Một POP có hợp đồng do CN bên kia quản lý thì hiện hai dòng; số rời mạng là của cả POP nên chỉ gắn vào dòng đúng khu theo mã POP, tránh đọc thành gấp đôi."""
    return pop.startswith(khu)


def them_roi_pop(rows: list[dict], cac_thang: list[str]) -> str:
    """Gắn số rời mạng và lý do vào dòng POP (chỉ gọi cho Ban Giám đốc); trả câu ghi khoảng tháng của số."""
    kq = roi_pop.theo_pop(cac_thang)
    for r in rows:
        dung = _dung_khu(r["khu"], r["ten"])
        r["roi_so"], r["roi_ly_do"] = (kq["so"].get(r["ten"]), kq["ly_do"].get(r["ten"], "")) if dung else (None, "")
    return f"Rời mạng theo POP {kq['ky']}." if kq["ky"] else "Chưa có số rời mạng theo POP cho kỳ này."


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
        kq = dv.bang(gio_viet_nam().date())
        them_roi_mang(rows, kq)
        if bgd:
            them_can_giu(rows, kq)
            moc += " " + (dv.chu_moc(kq) if kq else "Chưa có số Dịch vụ khách hàng.")
        else:
            moc += " " + _chu_roi(kq)
    elif bgd:
        moc += " " + them_roi_pop(rows, [thang] if thang else _thang_trong_khung(den))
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


def khoi_roi_mang(ten: str) -> list:
    """Một dòng tỷ lệ rời mạng cho người không phải Ban Giám đốc."""
    kq = dv.bang(gio_viet_nam().date())
    x = dv.cua_phuong(kq, ten)
    if x is None or x.get("roi_pct") is None:
        return []
    return [html.P(f"Rời mạng của phường: {_so_le(x['roi_pct'], '%')}, mức chung {_so_le(kq['tb'].get('roi_pct'), '%')}. {_chu_roi(kq)}")]


def khoi_roi_pop(pop: str) -> list:
    """Khối rời mạng của cửa sổ một POP (chỉ Ban Giám đốc)."""
    x = roi_pop.cua_pop(pop)
    if x is None:
        return [html.H3("Rời mạng của POP"), html.Div("File rời mạng theo POP không có số của POP này.", className="desc")]
    ten = [f"T{d['thang']}" for d in x["thang"]]
    fig = go.Figure([go.Bar(x=ten, y=[d["cham_dut"] for d in x["thang"]], name=roi_pop.CHAM_DUT, marker_color="#B42318"),
                     go.Bar(x=ten, y=[d["khac"] for d in x["thang"]], name="Đi vắng, khác", marker_color="#F5A9A2")])
    fig.update_layout(height=220, barmode="stack", margin={"l": 8, "r": 8, "t": 10, "b": 8}, legend={"orientation": "h", "y": 1.15}, plot_bgcolor="white", paper_bgcolor="white")
    fig.update_yaxes(gridcolor="#F1F5F9")
    them = f" {so_vn(x['khong_ro_thang'])} lượt không rõ tháng nên không có trên biểu đồ." if x["khong_ro_thang"] else ""
    return [html.H3(f"Rời mạng của POP năm {x['nam']}: {so_vn(x['tong'])} lượt"),
            html.P(f"Trong đó {so_vn(x['cham_dut'])} lượt đã chấm dứt hợp đồng, {so_vn(x['tong'] - x['cham_dut'])} lượt đi vắng hoặc tình trạng khác.{them}"),
            dcc.Graph(figure=fig, config={"displayModeBar": False}),
            html.Table([html.Thead(html.Tr([html.Th(c) for c in ("Lý do (cả năm)", "Số lượt", "Tỷ lệ")])),
                        html.Tbody([html.Tr([html.Td(a), html.Td(so_vn(b)), html.Td(pct_vn(c))]) for a, b, c in x["ly_do"]])], className="dtt-ss")]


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
    else:
        dong.append("Port: chưa đủ số cho nơi này.")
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
    if cap == "phuong":
        from app.ui.pages.thitruong_doi_thu import khoi_phuong
        than += (khoi_roi_mang(ten) if khu == "DNG" and not bgd else []) + khoi_phuong(ten)
    if cap == "pop" and bgd and _dung_khu(khu, ten):
        than += khoi_roi_pop(ten)
    than += khoi_nang_luc(cap, ten, den, bgd)
    if cap == "phuong" and khu == "DNG":
        than += can_di(ten) + (khoi_dvkh(ten) if bgd else [])
    return f"{d['nhan']} · {d['khu_ten']} · {diem}", than


# ------------------------------------------------------------------ callback
CAP_THEO_TAB = {"px": "phuong", "pop": "pop"}


def cb_bang(tab, khu, thang):
    """(dòng mốc, cột, dòng, cấp đang xem) của tab Phường / xã hoặc Phân tích POP."""
    if tab not in CAP_THEO_TAB:
        raise PreventUpdate
    cap = CAP_THEO_TAB[tab]
    moc, cot, rows, _ = bang_dia_ban(khu or "", thang or "", cap, quyen.la_bgd(current_user))
    return moc, cot, rows, cap


def cb_chon_so_sanh(tab, khu, thang, cap):
    """Lựa chọn hai ô địa bàn của tab So sánh khu vực."""
    if tab != "ss":
        raise PreventUpdate
    chon = bang_dia_ban(khu or "", thang or "", cap or "phuong")[3]
    return chon, chon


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
    cb(Output("dtt-db-moc", "children"), Output("dtt-db-bang", "columnDefs"), Output("dtt-db-bang", "rowData"), Output("dtt-db-cap", "data"),
       Input("dtt-tab", "value"), Input("dtt-db-khu", "value"), Input("dtt-db-thang", "value"))(cb_bang)
    cb(Output("dtt-db-a", "options"), Output("dtt-db-b", "options"), Input("dtt-tab", "value"), Input("dtt-ss-khu", "value"), Input("dtt-ss-thang", "value"),
       Input("dtt-ss-cap", "value"))(cb_chon_so_sanh)
    cb(Output("dtt-db-ss", "children"), Input("dtt-db-a", "value"), Input("dtt-db-b", "value"), Input("dtt-ss-khu", "value"), Input("dtt-ss-thang", "value"),
       Input("dtt-ss-cap", "value"))(cb_so_sanh)
    cb(Output("dtt-db-md", "className"), Output("dtt-db-md-tieu-de", "children"), Output("dtt-db-md-than", "children"),
       Input("dtt-db-bang", "selectedRows"), State("dtt-db-cap", "data"), prevent_initial_call=True)(cb_chi_tiet)
    cb(Output("dtt-db-md", "className", allow_duplicate=True), Output("dtt-db-bang", "selectedRows", allow_duplicate=True),
       Input("dtt-db-md-dong", "n_clicks"), Input("dtt-db-md-nen", "n_clicks"), prevent_initial_call=True)(cb_dong)
    cb(Output("dtt-db-bang", "dashGridOptions"), Input("dtt-db-tim", "value"), prevent_initial_call=True)(cb_tim)
