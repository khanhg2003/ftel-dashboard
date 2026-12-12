"""Thành phần giao diện Bản đồ toàn cảnh (kiểu Grab / Google Maps) và Bảng xếp hạng điều quân cho trang Đi thị trường."""
from __future__ import annotations

from dash import dcc, html

from app.thi_truong import ha_tang, tri_nho_pop
from app.ui.components import so_vn
from app.ui.luoi import SO, bang

MAU_NHAN = {
    "uu_tien": ("#ECFDF3", "#027A48", "#A6F4C5"),
    "giu_khach": ("#FFFAEB", "#B54708", "#FEDF89"),
    "can_nhac": ("#EFF8FF", "#175CD3", "#B2DDFF"),
    "tam_tranh": ("#FEF3F2", "#B42318", "#FECDCA"),
}


def badge_muc(muc: str, text: str) -> html.Span:
    bg, fg, bd = MAU_NHAN.get(muc, ("#F2F4F7", "#344054", "#D0D5DD"))
    return html.Span(text, style={
        "display": "inline-block", "padding": "2px 10px", "borderRadius": "999px",
        "fontSize": "12px", "fontWeight": "600", "background": bg, "color": fg, "border": f"1px solid {bd}",
    })


def _stat_o(nhan: str, gia_tri: str, phu: str = "") -> html.Div:
    return html.Div([
        html.Div(nhan, style={"fontSize": "11px", "color": "var(--text-muted)"}),
        html.Div(gia_tri, style={"fontSize": "17px", "fontWeight": "700", "color": "var(--text)", "margin": "2px 0"}),
        html.Div(phu, style={"fontSize": "11px", "color": "var(--text-muted)"}) if phu else None,
    ], className="tc-stat-o")


def _khoi_tri_nho(pop: str, phuong: str) -> html.Div:
    """Hiển thị kinh nghiệm tích lũy & ô để BGĐ/TP dạy AI cho khu vực này."""
    ds = tri_nho_pop.doc_kinh_nghiem(pop, phuong, toi_da=6)
    items = [
        html.Div([
            html.Span(
                "Tự học" if r["loai"] == "tu_hoc" else "Đã dạy",
                style={
                    "fontSize": "10px", "fontWeight": "600", "padding": "1px 6px", "borderRadius": "999px",
                    "background": "#EFF8FF" if r["loai"] == "tu_hoc" else "#ECFDF3",
                    "color": "#175CD3" if r["loai"] == "tu_hoc" else "#027A48",
                    "flexShrink": "0", "marginTop": "2px",
                },
            ),
            html.Span(r["noi_dung"], style={"fontSize": "12px", "flex": "1", "lineHeight": "1.35"}),
            html.Button(
                "✕", id={"type": "dtt-tc-kn-xoa", "id": r["id"]}, n_clicks=0, type="button",
                title="Bỏ ghi nhớ này",
                style={"border": "none", "background": "transparent", "color": "#98A2B3", "cursor": "pointer", "fontSize": "12px", "padding": "0 4px"},
            ),
        ], style={"display": "flex", "alignItems": "flex-start", "gap": "6px", "padding": "4px 0", "borderBottom": "1px dashed #EAECF0"})
        for r in ds
    ]
    return html.Div([
        html.Div("Trí nhớ tích lũy & Dạy AI khu này", style={"fontSize": "12.5px", "fontWeight": "700", "marginBottom": "4px"}),
        html.Div(
            items if items else html.Div("Chưa có kinh nghiệm nào cho khu này. Nhập đặc thù địa bàn bên dưới để AI ghi nhớ.", className="desc"),
            style={"marginBottom": "6px"},
        ),
        html.Div([
            dcc.Input(
                id={"type": "dtt-tc-kn-inp", "pop": pop}, type="text",
                placeholder=f"Dạy AI về {pop} (vd: khu nhiều nhà trọ, hay chạy gói 1 thiết bị...)",
                style={"flex": "1", "fontSize": "12px", "padding": "5px 8px", "borderRadius": "6px", "border": "1px solid #D0D5DD"},
            ),
            html.Button("Lưu cho AI", id={"type": "dtt-tc-kn-luu", "pop": pop}, n_clicks=0, className="btn nho", type="button"),
        ], style={"display": "flex", "gap": "6px", "alignItems": "center"}),
    ], style={"marginBottom": "12px", "padding": "8px 10px", "background": "#F9FAFB", "borderRadius": "8px", "border": "1px solid #EAECF0"})


def _hai_chieu(nen: list[str], can: list[str], thieu: list[str] | None = None, toi_da: int = 3) -> html.Div:
    """Hiển thị rõ 2 chiều: Cơ hội (Vì sao nên đi) vs Rủi ro / Điểm cản + Dữ liệu còn thiếu."""
    khoi = []
    if nen:
        khoi.append(html.Div([
            html.Div("Cơ hội (Vì sao nên đi):", style={"fontSize": "12px", "fontWeight": "700", "color": "#027A48"}),
            html.Ul([html.Li(x) for x in nen[:toi_da]], className="tc-ul"),
        ], className="tc-chieu tc-chieu-nen"))
    if can:
        khoi.append(html.Div([
            html.Div("Rủi ro / Điểm cản:", style={"fontSize": "12px", "fontWeight": "700", "color": "#B42318"}),
            html.Ul([html.Li(x) for x in can[:toi_da]], className="tc-ul"),
        ], className="tc-chieu tc-chieu-can"))
    if thieu:
        khoi.append(html.Div(
            "Thiếu số để chắc hơn: " + "; ".join(thieu) + ".",
            style={"fontSize": "11.5px", "color": "#667085", "marginTop": "4px"},
        ))
    return html.Div(khoi, style={"marginTop": "6px"})


def _khoi_ai(bai: dict | None, loi_ai: str = "") -> html.Div:
    """Khung nút bấm gọi AI thật + kết quả phân tích của AI (đọc cả Nhật ký thị trường)."""
    nut = html.Div([
        html.Button("Hỏi AI đề xuất Top 5 khu nên đi", id="dtt-tc-ai-chay", n_clicks=0, className="btn primary", type="button"),
        html.Span("AI đọc toàn bộ số bán, port, rời mạng & Nhật ký thị trường 180 ngày để chọn.", className="desc", style={"fontSize": "11.5px"}),
    ], style={"display": "flex", "flexDirection": "column", "gap": "4px", "marginBottom": "10px"})

    if loi_ai:
        return html.Div([nut, html.Div(loi_ai, className="desc", style={"color": "#B42318"})])
    if not bai:
        return html.Div([nut])

    the_ai = []
    for i, m in enumerate(bai.get("chon") or [], 1):
        the_ai.append(html.Div([
            html.Div([
                html.Div([html.Span(f"AI #{i}", className="tc-hang"), html.B(m["pop"], style={"fontSize": "14px"})]),
                badge_muc("uu_tien", "AI chọn"),
            ], style={"display": "flex", "justifyContent": "space-between", "alignItems": "center"}),
            html.Div(m.get("tieu_de", ""), style={"fontWeight": "700", "fontSize": "13px", "color": "#0F2742", "marginTop": "4px"}),
            html.Ul([html.Li(c) for c in (m.get("diem") or [])], className="tc-ul", style={"marginTop": "4px"}),
            html.Div([html.B("Đến đó làm gì: "), m.get("viec", "")], style={"fontSize": "12px", "marginTop": "4px"}),
            html.Div([html.B("Lưu ý / Điểm cản: "), m.get("luu_y", "")],
                     style={"fontSize": "12px", "color": "#B42318", "marginTop": "3px"}) if m.get("luu_y") else None,
        ], id={"type": "dtt-cp-mo", "pop": m["pop"]}, n_clicks=0, className="tc-the-pop", style={"borderColor": "#84CAFF", "background": "#F5FAFF"}))

    bo_qua = [html.Li([html.B(f"{b['pop']}: "), b["vi_sao"]]) for b in (bai.get("bo_qua") or [])]
    return html.Div([
        nut,
        html.Div([
            html.Div("Nhận định của AI Thị trường", style={"fontWeight": "700", "fontSize": "13px", "color": "#175CD3"}),
            html.Div(bai.get("tom_tat", ""), style={"fontSize": "12.5px", "marginTop": "4px", "lineHeight": "1.45"}),
        ], className="tc-lenh", style={"marginBottom": "10px"}),
        html.Div(the_ai, className="tc-ds-the", style={"marginBottom": "10px"}),
        html.Div([
            html.Div("POP AI loại (nhìn tưởng đáng đi nhưng chưa chọn):", style={"fontSize": "12px", "fontWeight": "700", "color": "#475467"}),
            html.Ul(bo_qua, className="tc-ul"),
        ], style={"marginBottom": "8px"}) if bo_qua else None,
        html.Div([html.B("Để AI học tốt hơn: "), bai.get("nen_ghi_them", "")],
                 style={"fontSize": "11.5px", "color": "#475467", "background": "#F8FAFC", "padding": "7px 10px", "borderRadius": "8px"})
        if bai.get("nen_ghi_them") else None,
    ], style={"marginBottom": "12px"})


def panel_tong_quan(pops: list[dict], chi_nhanh: str, bai_ai: dict | None = None, loi_ai: str = "") -> list:
    """Ngăn phải khi chưa chọn POP: thống kê khách quan + Nút hỏi AI thật (không tự xếp hạng #1, #2 trước khi AI chạy)."""
    if not pops:
        return [html.Div("Chưa có dữ liệu POP của chi nhánh Đà Nẵng. Hãy nạp file bán hàng hoặc file .har hạ tầng.", className="desc")]
    dem = {k: sum(1 for p in pops if p["muc"] == k) for k in ("uu_tien", "giu_khach", "can_nhac", "tam_tranh")}
    tong_trong = sum(p["port_trong"] for p in pops)
    ten_cn = "toàn Đà Nẵng" if not chi_nhanh else chi_nhanh.replace("_", " ")

    return [
        html.Div([
            html.Div([html.B(f"Toàn cảnh {ten_cn}"), html.Span(f" ({len(pops)} POP)", className="desc")],
                     style={"fontSize": "15px", "marginBottom": "8px"}),
            html.Div([
                _stat_o("Đủ điều kiện xét", str(dem["uu_tien"] + dem["can_nhac"]), "còn port, không quá tải"),
                _stat_o("Cần giữ khách", str(dem["giu_khach"]), "rời mạng / Viettel"),
                _stat_o("Đang bị chặn", str(dem["tam_tranh"]), "quá tải / hết port / mới đi"),
                _stat_o("Port trống DNG", so_vn(tong_trong), "cổng còn lắp được"),
            ], className="tc-stats-luoi"),
        ], style={"marginBottom": "12px"}),
        dcc.Loading(_khoi_ai(bai_ai, loi_ai), type="dot"),
        html.Div(
            "Mẹo: Bấm trực tiếp vào bất kỳ chấm nào trên bản đồ (hoặc chọn ở ô Tìm nhanh POP phía trên) để soi hộp cáp và hồ sơ chi tiết của khu đó.",
            className="desc",
            style={"background": "#F8FAFC", "padding": "10px 12px", "borderRadius": "8px", "border": "1px solid var(--border)"},
        ) if not bai_ai else None,
    ]


def panel_chi_tiet(p: dict, hop_df, bai_pop: dict | None = None) -> list:
    """Ngăn phải kiểu Google Maps / Grab khi bấm vào 1 POP. Nếu đã chạy AI POP thì gộp Nhận định, Cơ hội, Rủi ro vào đây."""
    top_hop = ha_tang.top_hop_pop(p["pop"], hop_df, top=5)
    hop_items = []
    for h in top_hop:
        hop_items.append(html.Div([
            html.Div([
                html.B(h["ten"], style={"fontSize": "12.5px"}),
                html.Div(f"Còn trống {so_vn(h['trong'])} / {so_vn(h['tong'])} port", style={"fontSize": "11.5px", "color": "#027A48", "fontWeight": "600"}),
            ]),
            html.Button("Soi hẻm", id={"type": "dtt-tc-soi-hop", "lat": str(h["lat"]), "lon": str(h["lon"]), "ten": h["ten"]},
                        n_clicks=0, className="btn nho", type="button"),
        ], className="tc-hop-dong"))

    lan_chu = "Chưa ghi nhận đội đi" if p["so_ngay_di"] is None else f"{p['so_ngay_di']} ngày trước ({', '.join(p['phong_di'])})"
    roi_chu = f"{so_vn(p['roi_tong'])} ca" if p["roi_tong"] else "Chưa nạp"
    roi_phu = p["roi_ly_do"] or (f"Tháng gần nhất: {p['roi_thang_gan']} ca" if p["roi_thang_gan"] else "")

    return [
        html.Div([
            html.Button("← Toàn cảnh", id={"type": "dtt-tc-ve", "i": 0}, n_clicks=0, className="btn nho", type="button"),
            badge_muc(p["muc"], p["nhan_muc"]),
        ], style={"display": "flex", "justifyContent": "space-between", "alignItems": "center", "marginBottom": "8px"}),
        html.Div([
            html.H3(f"{p['pop']} · {p['phuong']}", style={"margin": "0", "fontSize": "18px"}),
            html.Div(f"Chi nhánh quản lý: {p['cn'].replace('_', ' ')} · Xếp hạng #{p['hang']} DNG", className="desc", style={"marginTop": "2px"}),
        ], style={"marginBottom": "10px"}),
        html.Div([
            html.Div(p["nhiem_vu"], style={"fontWeight": "700", "fontSize": "14px", "color": "#0F2742"}),
            html.Div([html.B("Nhận định khu vực (AI): "), bai_pop["chan_dung_khu"]],
                     style={"fontSize": "12.5px", "marginTop": "5px", "color": "#175CD3", "lineHeight": "1.45"})
            if bai_pop and bai_pop.get("chan_dung_khu") else None,
            _hai_chieu((bai_pop.get("co_hoi") or p["ly_do_nen"]) if bai_pop else p["ly_do_nen"],
                       (bai_pop.get("rui_ro") or p["ly_do_can"]) if bai_pop else p["ly_do_can"],
                       p["thieu_so"], toi_da=4),
        ], className=f"tc-lenh tc-lenh-{p['muc']}"),
        html.Div([
            _stat_o("Port còn trống", so_vn(p["port_trong"]) if p["port_tong"] else "Chưa có",
                    f"{p['port_pct']:.0f}% / {so_vn(p['port_tong'])} ({p['so_hop']} hộp)" if p["port_tong"] else "Chưa nạp .har"),
            _stat_o("Bán 30 ngày", so_vn(p["ban_30"]),
                    f"Tỉnh khác vào: {so_vn(p['ngoai_so'])} ca ({p['ngoai_pct']:.0f}%)" if p["ngoai_so"] else f"30n trước: {so_vn(p['ban_30_truoc'])}"),
            _stat_o("Rời mạng năm", roi_chu, roi_phu),
            _stat_o("Đội đi gần nhất", "Chưa đi" if p["so_ngay_di"] is None else f"{p['so_ngay_di']} ngày", lan_chu),
        ], className="tc-stats-luoi", style={"margin": "10px 0"}),
        html.Div([
            html.Div("Top hộp cáp nhiều port trống nhất (đến tận hẻm)", style={"fontSize": "12.5px", "fontWeight": "700", "marginBottom": "6px"}),
            html.Div(hop_items if hop_items else html.Div("Chưa có tọa độ hộp cáp cho POP này (cần nạp file .har từ map.fpt.net).", className="desc")),
        ], style={"marginBottom": "12px"}),
        _khoi_tri_nho(p["pop"], p["phuong"]),
        html.Div([
            html.Button("Nhận đi khu này", id={"type": "dtt-cp-dk", "pop": p["pop"]}, n_clicks=0, className="btn primary", type="button"),
            html.Button("Ghi nhật ký", id={"type": "dtt-tc-nk", "pop": p["pop"]}, n_clicks=0, className="btn", type="button"),
        ], style={"display": "flex", "gap": "8px", "flexWrap": "wrap"}),
    ]


COT_XEP_HANG = [
    {"field": "hang", "headerName": "#", "width": 54, "type": "numericColumn"},
    {"field": "pop", "headerName": "Mã POP", "width": 100, "cellStyle": {"fontWeight": "700"}},
    {"field": "phuong", "headerName": "Phường chính", "minWidth": 135, "flex": 1},
    {"field": "nhan_muc", "headerName": "Đề xuất", "width": 120},
    {"field": "nhiem_vu", "headerName": "Nhiệm vụ tác chiến", "minWidth": 190, "flex": 1.3},
    {"field": "port_trong", "headerName": "Port trống", "width": 100, "type": "numericColumn", "valueFormatter": SO},
    {"field": "ban_30", "headerName": "Bán 30n", "width": 88, "type": "numericColumn", "valueFormatter": SO},
    {"field": "ngoai_so", "headerName": "Tỉnh khác", "width": 92, "type": "numericColumn", "valueFormatter": SO},
    {"field": "roi_thang_gan", "headerName": "Rời mạng T.gần", "width": 120, "type": "numericColumn", "valueFormatter": SO},
]


def vung_xep_hang() -> html.Div:
    """Tab 2: Bảng xếp hạng POP DNG kèm bản đồ thu nhỏ & AI phân tích."""
    return html.Div([
        html.Div([
            html.Div([
                html.H3("Bảng xếp hạng khu vực nên đi (DNG)", style={"margin": "0 0 4px"}),
                html.Div("Bấm vào một dòng để xem vị trí và các hộp cáp còn port trống trên bản đồ thu nhỏ bên phải.", className="desc", style={"marginBottom": "8px"}),
                bang("dtt-xh-bang", COT_XEP_HANG, cao=520,
                     tuy_chon={"rowSelection": {"mode": "singleRow", "checkboxes": False, "enableClickSelection": True}}),
            ], className="tc-xh-trai"),
            html.Div([
                html.H4("Bản đồ thu nhỏ & chi tiết nhanh", style={"margin": "0 0 6px"}),
                html.Div(id="dtt-xh-tom-tat", className="desc", style={"marginBottom": "6px"}),
                html.Div(id="dtt-map-xh", className="dtt-map dtt-map-xh"),
            ], className="tc-xh-phai"),
        ], className="tc-xh-khung"),
    ], id="dtt-vung-xh", style={"display": "none"})
