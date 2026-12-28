"""Phòng Online - thẻ "Bán / online theo tỉnh" (CEO yêu cầu 20/11/2026): khách của nhóm ở tỉnh nào, so cùng kỳ tháng trước, từng bạn bán ở tỉnh nào.

Số liệu đúng như thẻ "Bán theo tỉnh" của Phân tích bán hàng (`phan_tich.hd_theo_tinh` / `bang_tinh` / `ma_tran_nv_tinh`, biểu đồ và cột dùng chung ở
`phantich_tinh`), chỉ giữ người của nhóm (`phong_online.hd_theo_tinh`). Theo khoảng ngày chọn ở đầu trang: từ ngày 01 thì so cùng kỳ tháng trước, khoảng khác so khoảng liền trước.
Quyền như trang Phòng Online (BGĐ và vai trò "online"); callback kiểm lại ở máy chủ."""
from __future__ import annotations

from datetime import date

from dash import Input, Output, State, html
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app import phan_tich as pt
from app import phong_online as po
from app.tinh import NOI_TINH
from app.ui import ngan_nhan_su as nn
from app.ui.components import cua_so, ghi_chu, seg_control
from app.ui.luoi import SO, bang
from app.ui.pages.phantich import _dau_the, _graph, _grid
from app.ui.pages.phantich_tinh import cot_nv_tinh, hinh_tinh

CHI_SO = {"online": ("Online", "online", "online trong kỳ"), "ban": ("Bán mới", "bán mới", "hợp đồng tạo mới trong kỳ, gồm cả hợp đồng chưa online")}


# % online của tỉnh so với mức chung của cả nhóm hợp đồng đang xem: từ mức chung trở lên xanh, thấp hơn dưới 10 điểm vàng, từ 10 điểm đỏ.
# Tỉnh dưới 5 hợp đồng bán mới thì ít mẫu, để xám. Các điều kiện loại trừ nhau vì dash-ag-grid không đảm bảo thứ tự ưu tiên.
_TY_LE = {"styleConditions": [
    {"condition": "params.value == null || params.data.ban < 5", "style": {"color": "#8A94A3"}},
    {"condition": "params.data.ban >= 5 && params.value >= params.data.ty_le_chung", "style": {"color": "#04843F", "fontWeight": "700"}},
    {"condition": "params.data.ban >= 5 && params.value < params.data.ty_le_chung && params.value >= params.data.ty_le_chung - 10",
     "style": {"color": "#8A5A00", "fontWeight": "700"}},
    {"condition": "params.data.ban >= 5 && params.value < params.data.ty_le_chung - 10", "style": {"color": "#C8372D", "fontWeight": "700"}}]}
# % hủy thì THẤP là tốt: từ mức chung trở xuống xanh, cao hơn dưới 5 điểm vàng, từ 5 điểm đỏ. Dưới 5 hợp đồng bán mới thì xám.
_TY_HUY = {"styleConditions": [
    {"condition": "params.value == null || params.data.ban < 5", "style": {"color": "#8A94A3"}},
    {"condition": "params.data.ban >= 5 && params.value <= params.data.ty_huy_chung", "style": {"color": "#04843F", "fontWeight": "700"}},
    {"condition": "params.data.ban >= 5 && params.value > params.data.ty_huy_chung && params.value <= params.data.ty_huy_chung + 5",
     "style": {"color": "#8A5A00", "fontWeight": "700"}},
    {"condition": "params.data.ban >= 5 && params.value > params.data.ty_huy_chung + 5", "style": {"color": "#C8372D", "fontWeight": "700"}}]}
_HUY = {"styleConditions": [{"condition": "params.value > 0", "style": {"color": "#C8372D", "fontWeight": "700"}}]}
_PCT1 = {"function": "params.value == null ? '–' : params.value.toFixed(1) + '%'"}


def _duoc_xem() -> bool:
    return current_user.is_authenticated and current_user.duoc_xem_phong_online


def cot_bang_tong_hop() -> list[dict]:
    """Bảng tỉnh: bán mới chia ra đã online / chờ / hủy, % online, rồi online trong kỳ (xem `phan_tich.bang_tinh_tong_hop`)."""
    so = {"type": "numericColumn", "valueFormatter": SO, "minWidth": 72, "flex": 1}
    return [{"field": "tinh", "headerName": "Tỉnh", "pinned": "left", "minWidth": 120, "flex": 1.3},
            {"field": "ban", "headerName": "Bán mới", **so, "cellStyle": {"fontWeight": "700"},
             "headerTooltip": "Hợp đồng tạo mới trong kỳ, gồm cả hợp đồng chưa online."},
            {"field": "da_onl", "headerName": "Đã online", **so,
             "headerTooltip": "Trong số bán mới ở trên, đã online tính tới ngày đang chọn."},
            {"field": "cho", "headerName": "Chờ online", **so,
             "headerTooltip": "Trong số bán mới ở trên, chưa online và chưa hủy.\nCột này là việc cần xử lý."},
            {"field": "huy", "headerName": "Hủy", **so, "cellStyle": _HUY,
             "headerTooltip": "Trong số bán mới ở trên, đã hủy trước khi online."},
            {"field": "ty_le", "headerName": "% online ⓘ", "headerClass": "co-chu-thich", "type": "numericColumn", "minWidth": 84, "flex": 1,
             "valueFormatter": _PCT1, "cellStyle": _TY_LE,
             "headerTooltip": "Đã online / Bán mới của tỉnh.\nHợp đồng mới tạo vài ngày nay chưa kịp lắp nên tỷ lệ thấp ở mọi tỉnh: chỉ so tỉnh với mức chung ở dòng cuối.\n"
                              "Xanh: bằng hoặc cao hơn mức chung. Vàng: thấp hơn dưới 10 điểm. Đỏ: thấp hơn từ 10 điểm. Xám: dưới 5 hợp đồng."},
            {"field": "online", "headerName": "Online trong kỳ ⓘ", "headerClass": "co-chu-thich", **so, "minWidth": 96,
             "headerTooltip": "Hợp đồng có ngày online trong kỳ, kể cả hợp đồng bán từ trước.\nVì vậy không bằng cột Đã online."}]


def cot_nhan_su() -> list[dict]:
    """Bảng tổng quan từng bạn (xem `phan_tich.bang_nhan_su_tong_hop`): bán mới, đã online / chờ / hủy, % online, % hủy, online trong kỳ."""
    so = {"type": "numericColumn", "valueFormatter": SO, "minWidth": 72, "maxWidth": 110}
    pct = {"type": "numericColumn", "valueFormatter": _PCT1, "minWidth": 78, "maxWidth": 110}
    return [{"field": "ho_ten", "headerName": "Nhân sự", "pinned": "left", "minWidth": 150, "flex": 1, "cellClass": "o-dam o-bam"},
            {"field": "ban", "headerName": "Bán mới", **so, "cellStyle": {"fontWeight": "700"},
             "headerTooltip": "Hợp đồng người đó tạo trong kỳ, gồm cả hợp đồng chưa online."},
            {"field": "da_onl", "headerName": "Đã online", **so, "headerTooltip": "Trong số bán mới, đã online tính tới ngày đang chọn."},
            {"field": "cho", "headerName": "Chờ online", **so, "headerTooltip": "Trong số bán mới, chưa online và chưa hủy: việc cần xử lý."},
            {"field": "huy", "headerName": "Hủy", **so, "cellStyle": _HUY, "headerTooltip": "Trong số bán mới, đã hủy trước khi online."},
            {"field": "ty_le", "headerName": "% online ⓘ", "headerClass": "co-chu-thich", **pct, "cellStyle": _TY_LE,
             "headerTooltip": "Đã online / Bán mới của người đó.\nXanh: bằng hoặc cao hơn mức chung của nhóm (dòng cuối). Vàng: thấp hơn dưới 10 điểm. Đỏ: thấp hơn từ 10 điểm.\nXám: dưới 5 hợp đồng."},
            {"field": "ty_huy", "headerName": "% hủy ⓘ", "headerClass": "co-chu-thich", **pct, "cellStyle": _TY_HUY,
             "headerTooltip": "Hủy / Bán mới của người đó. Càng thấp càng tốt.\nXanh: bằng hoặc thấp hơn mức chung. Vàng: cao hơn dưới 5 điểm. Đỏ: cao hơn từ 5 điểm.\nXám: dưới 5 hợp đồng."},
            {"field": "online", "headerName": "Online trong kỳ ⓘ", "headerClass": "co-chu-thich", **so, "minWidth": 96,
             "headerTooltip": "Hợp đồng có ngày online trong kỳ, kể cả hợp đồng bán từ trước.\nVì vậy không bằng cột Đã online."}]


def the_nhan_su() -> html.Div:
    """Thẻ tổng quan từng bạn: MỘT bảng gom số bán, online, hủy (CEO yêu cầu 21/12/2026); bấm một dòng mở cửa sổ số bán / online / hủy theo từng tỉnh của bạn đó.
    Luôn tính trên số bán mới của kỳ, không đổi theo nút ở thẻ tỉnh."""
    return html.Div([
        _dau_the("Tổng quan từng bạn", "po-nvth-mo-ta"),
        nn.goi_y("Bấm vào một bạn để xem bán, online, hủy của bạn đó theo từng tỉnh.", style={"margin": "4px 0 8px"}),
        bang("po-nvth", cot_nhan_su(), lop="ag-theme-quartz ag-theme-ftel luoi-ke",
             tuy_chon={"rowSelection": {"mode": "singleRow", "checkboxes": False, "enableClickSelection": True}}),
        ghi_chu("Mỗi dòng một bạn, tính trên hợp đồng TẠO MỚI trong kỳ (gồm cả hợp đồng chưa online). Bán mới chia ra Đã online, Chờ online và Hủy (hủy trước khi online). "
                "% online và % hủy so với mức chung của cả nhóm ở dòng cuối. Bấm vào một bạn để xem cùng các số đó theo từng tỉnh (tỉnh theo CN quản lý của hợp đồng, nơi khách ở).",
                nhan="Cách đọc bảng", style={"margin": "8px 0 0"}),
        cua_so("po-nvth-md"),
    ], className="card")


def the() -> html.Div:
    return html.Div([
        _dau_the("Bán / online theo tỉnh", "po-tinh-mo-ta",
                 seg_control("po-tinh-chi-so", [("online", "Số online"), ("ban", "Số bán mới")], "online"),
                 seg_control("po-tinh-loai", [("tat_ca", "Tất cả tỉnh"), ("ngoai", "Chỉ ngoại tỉnh")], "tat_ca")),
        html.Div(id="po-tinh-tom-tat", className="chips", style={"margin": "4px 0 10px"}),
        html.Div([
            html.Div(_graph("po-tinh-bd"), className="chart-col"),
            html.Div(_grid("po-tinh-bang", cao=420, className="ag-theme-quartz ag-theme-ftel luoi-ke"), className="chart-col"),
        ], className="chart-row doi"),
        ghi_chu("Bảng bên phải gom cả ba con số của mỗi tỉnh, không đổi theo nút Số online / Số bán mới. Bán mới = hợp đồng tạo trong kỳ, chia ra Đã online, Chờ online và Hủy "
                "(hủy trước khi online). % online = Đã online / Bán mới, so với mức chung ở dòng cuối: tỉnh đỏ là tỉnh cần xử lý hợp đồng chờ. "
                "Online trong kỳ tính theo ngày online nên gồm cả hợp đồng bán từ trước. Bấm tiêu đề cột để xếp lại.", nhan="Cách đọc bảng tỉnh", style={"margin": "6px 0 0"}),
        html.Div([html.H3("Từng bạn bán ở tỉnh nào", style={"margin": 0, "fontSize": "14px"})], className="the-thanh", style={"margin": "18px 0 6px"}),
        nn.goi_y("Bấm vào tên một bạn để xem chi tiết đầy đủ.", style={"marginBottom": "8px"}),
        ghi_chu("Mỗi dòng một bạn trong nhóm, mỗi cột một tỉnh có số (nhiều trước, kéo ngang để xem hết). Màu theo tỷ trọng trong số của chính người đó: "
                "xanh đậm từ 20%, xanh nhạt 5-20%. Tỉnh theo CN quản lý của hợp đồng (nơi khách ở).", nhan="Cách đọc bảng", style={"margin": "0 0 8px"}),
        _grid("po-tinh-nv", cao=300, className=f"ag-theme-quartz ag-theme-ftel luoi-ke {nn.lop('mot')}"),
    ], className="card")


def _ky(tu: str, den: str) -> dict:
    """Khoảng đang xem và khoảng so sánh (cùng quy tắc `phan_tich.khoang_so_sanh` của trang Phân tích)."""
    d, d_tu = date.fromisoformat(den), date.fromisoformat(tu)
    (ck_tu, ck_den), luy_ke = pt.khoang_so_sanh(tu, den)
    return {"tu": tu, "den": den, "ck": (ck_tu, ck_den), "ten_ck": f"cùng kỳ t{int(ck_tu[5:7]):02d}" if luy_ke else "khoảng trước",
            "ten_ck_day": f"{ck_tu[8:10]}/{ck_tu[5:7]} - {ck_den[8:10]}/{ck_den[5:7]}",
            "nhan": f"01 - {d:%d/%m}" if luy_ke else f"{d_tu:%d/%m} - {d:%d/%m}"}


def register(app):
    from app.ui.pages.phongonline import khoang_xem

    @app.callback(Output("po-nvth-md", "className"), Output("po-nvth-md-tieu-de", "children"), Output("po-nvth-md-than", "children"),
                  Input("po-nvth", "selectedRows"), State("po-khoang", "start_date"), State("po-khoang", "end_date"))
    def _chi_tiet_nguoi(chon, tu, den):
        """Bán / online / hủy của MỘT bạn theo từng tỉnh, cùng cách đếm với bảng tỉnh (`phan_tich.bang_tinh_tong_hop`)."""
        if not _duoc_xem() or not den:
            raise PreventUpdate
        r = (chon or [None])[0]
        if not r or not r.get("acc_norm") or not po.la_nguoi_online(r["acc_norm"]):
            return "modal", "", []
        ky = _ky(*khoang_xem(tu, den)[:2])
        acc = r["acc_norm"]
        loc = lambda d: d[d.acc_norm.fillna(d.acc_nhan_vien.str.lower()) == acc]          # noqa: E731
        ban, onl = loc(po.hd_theo_tinh(ky["tu"], ky["den"], "ban")), loc(po.hd_theo_tinh(ky["tu"], ky["den"], "online"))
        tong_hop, dong_tong = pt.bang_tinh_tong_hop(ban, onl, ky["den"])
        luoi = bang("po-nvth-tinh", cot_bang_tong_hop(), min(420, 60 + 42 * (len(tong_hop) + 1)), lop="ag-theme-quartz ag-theme-ftel luoi-ke",
                    tuy_chon={"pinnedBottomRowData": [dong_tong] if dong_tong else []})
        luoi.rowData = tong_hop.to_dict("records") if len(tong_hop) else []
        than = [html.Div(f"Hợp đồng tạo mới {ky['nhan']} · tỉnh theo CN quản lý của hợp đồng (nơi khách ở)", className="desc", style={"margin": "0 0 8px"}), luoi,
                ghi_chu("Mỗi dòng một tỉnh của bạn này. Bán mới chia ra Đã online, Chờ online và Hủy (hủy trước khi online); dòng cuối là tổng các tỉnh.",
                        style={"margin": "8px 0 0"})]
        return "modal mo", f"{r['ho_ten']} · bán, online, hủy theo tỉnh", than

    @app.callback(Output("po-nvth-md", "className", allow_duplicate=True), Output("po-nvth", "selectedRows", allow_duplicate=True),
                  Input("po-nvth-md-dong", "n_clicks"), Input("po-nvth-md-nen", "n_clicks"), prevent_initial_call=True)
    def _dong_chi_tiet(_a, _b):
        return "modal", []

    @app.callback(Output("po-nvth-mo-ta", "children"), Output("po-nvth", "rowData"), Output("po-nvth", "pinnedBottomRowData"), Input("po-khoang", "start_date"), Input("po-khoang", "end_date"))
    def _nhan_su(tu, den):
        if not _duoc_xem() or not den:
            raise PreventUpdate
        ky = _ky(*khoang_xem(tu, den)[:2])
        ban, onl = po.hd_theo_tinh(ky["tu"], ky["den"], "ban"), po.hd_theo_tinh(ky["tu"], ky["den"], "online")
        bang_nv, tong = pt.bang_nhan_su_tong_hop(ban, onl, ky["den"], pt.ten_nhan_vien(), po.acc_nhom())
        return (f"{po.TEN} · hợp đồng tạo mới {ky['nhan']} · tỉnh theo CN quản lý của hợp đồng (nơi khách ở)",
                bang_nv.to_dict("records") if len(bang_nv) else [], [tong] if tong else [])

    @app.callback(Output("po-tinh-mo-ta", "children"), Output("po-tinh-tom-tat", "children"), Output("po-tinh-bd", "figure"),
                  Output("po-tinh-bang", "columnDefs"), Output("po-tinh-bang", "rowData"), Output("po-tinh-bang", "dashGridOptions"),
                  Output("po-tinh-nv", "columnDefs"), Output("po-tinh-nv", "rowData"),
                  Input("po-khoang", "start_date"), Input("po-khoang", "end_date"), Input("po-tinh-chi-so", "value"),
                  Input("po-tinh-loai", "value"), State("po-tinh-bang", "dashGridOptions"))
    def _tinh(tu, den, chi_so, loai, opts):
        if not _duoc_xem() or not den:
            raise PreventUpdate
        theo = chi_so if chi_so in CHI_SO else "online"
        _, nhan_ngan, nhan_dai = CHI_SO[theo]
        ky = _ky(*khoang_xem(tu, den)[:2])
        df, df_ck = po.hd_theo_tinh(ky["tu"], ky["den"], theo), po.hd_theo_tinh(*ky["ck"], theo)
        bang = pt.bang_tinh(df, df_ck)
        tong = int(bang.online.sum()) if len(bang) else 0
        noi = int(bang[bang.noi_tinh].online.sum()) if len(bang) else 0
        ngoai = bang[~bang.noi_tinh & (bang.online > 0)] if len(bang) else bang
        chips = []
        if tong:
            chips = [html.Span(f"{tong:,} hợp đồng {nhan_ngan}".replace(",", "."), className="chip"),
                     html.Span(f"Nội tỉnh (Đà Nẵng + Quảng Nam): {noi / tong * 100:.0f}%", className="chip"),
                     html.Span(f"Ngoại tỉnh: {(tong - noi) / tong * 100:.0f}% · {len(ngoai)} tỉnh", className="chip")]
            if len(ngoai):
                r = ngoai.iloc[0]
                chips.append(html.Span(f"Ngoại tỉnh nhiều nhất: {r.tinh} ({int(r.online)})", className="chip"))
        x = bang[~bang.noi_tinh] if loai == "ngoai" and len(bang) else bang
        x = x[x.online > 0].head(15)
        mo_ta = f"{po.TEN} · {nhan_dai} {ky['nhan']}, so {ky['ten_ck_day']} · tỉnh theo CN quản lý của hợp đồng (nơi khách ở)"
        loc = (lambda d: d[~d.ma_tinh.isin(NOI_TINH)]) if loai == "ngoai" else (lambda d: d)
        ban, onl = (df, po.hd_theo_tinh(ky["tu"], ky["den"], "online")) if theo == "ban" else (po.hd_theo_tinh(ky["tu"], ky["den"], "ban"), df)
        tong_hop, dong_tong = pt.bang_tinh_tong_hop(loc(ban), loc(onl), ky["den"])
        opts = {**(opts or {}), "pinnedBottomRowData": [dong_tong] if dong_tong else []}
        d_nv = loc(df)
        mt, tinh = pt.ma_tran_nv_tinh(d_nv, pt.ten_nhan_vien(), {po.phong_goc(): po.TEN})
        mt = mt.drop(columns=["khac"], errors="ignore")
        rows_nv = [{**r, "acc_norm": r["acc_key"]} for r in mt.to_dict("records")] if len(mt) else []
        return (mo_ta, chips, hinh_tinh(x, ky["ten_ck"]), cot_bang_tong_hop(),
                tong_hop.to_dict("records") if len(tong_hop) else [], opts, [c for c in cot_nv_tinh(tinh, bam_duoc=False) if c["field"] != "phong"], rows_nv)   # cột Phòng thừa: cả nhóm cùng một phòng
