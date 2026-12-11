"""Thành phần giao diện Bản đồ toàn cảnh (kiểu Grab / Google Maps) và Bảng xếp hạng điều quân cho trang Đi thị trường."""
from __future__ import annotations

from dash import html

from app.thi_truong import ha_tang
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


def panel_tong_quan(pops: list[dict], chi_nhanh: str) -> list:
    """Ngăn phải khi chưa chọn POP: thống kê nhanh DNG + Top 6 khu đáng đi nhất."""
    if not pops:
        return [html.Div("Chưa có dữ liệu POP của chi nhánh Đà Nẵng. Hãy nạp file bán hàng hoặc file .har hạ tầng.", className="desc")]
    dem = {k: sum(1 for p in pops if p["muc"] == k) for k in ("uu_tien", "giu_khach", "can_nhac", "tam_tranh")}
    tong_trong = sum(p["port_trong"] for p in pops)
    ten_cn = "toàn Đà Nẵng" if not chi_nhanh else chi_nhanh.replace("_", " ")
    top = [p for p in pops if p["muc"] in ("uu_tien", "giu_khach")][:6] or pops[:6]

    the_top = []
    for p in top:
        the_top.append(html.Div([
            html.Div([
                html.Div([
                    html.Span(f"#{p['hang']}", className="tc-hang"),
                    html.B(p["pop"], style={"fontSize": "14px"}),
                    html.Span(f" · {p['phuong']}", style={"fontSize": "13px", "color": "var(--text-muted)"}),
                ]),
                badge_muc(p["muc"], p["nhan_muc"]),
            ], style={"display": "flex", "justifyContent": "space-between", "alignItems": "center", "gap": "8px"}),
            html.Div(p["nhiem_vu"], style={"fontSize": "13px", "fontWeight": "600", "color": "#0F2742", "marginTop": "5px"}),
            html.Div(p["ly_do"], style={"fontSize": "12px", "color": "var(--text-muted)", "marginTop": "2px", "lineHeight": "1.4"}),
            html.Div([
                html.Span(f"Trống {so_vn(p['port_trong'])} port" if p["port_tong"] else "Chưa có port"),
                html.Span(f" · Bán 30n: {so_vn(p['ban_30'])}"),
                html.Span(f" · Tỉnh khác: {so_vn(p['ngoai_so'])}" if p["ngoai_so"] else ""),
            ], style={"fontSize": "11px", "color": "#475467", "marginTop": "6px"}),
        ], id={"type": "dtt-cp-mo", "pop": p["pop"]}, n_clicks=0, className="tc-the-pop"))

    return [
        html.Div([
            html.Div([html.B(f"Toàn cảnh {ten_cn}"), html.Span(f" ({len(pops)} POP)", className="desc")],
                     style={"fontSize": "15px", "marginBottom": "8px"}),
            html.Div([
                _stat_o("Nên đi ngay", str(dem["uu_tien"]), "khu vực màu xanh"),
                _stat_o("Đi giữ khách", str(dem["giu_khach"]), "rời mạng / Viettel"),
                _stat_o("Tạm tránh", str(dem["tam_tranh"]), "quá tải / mới đi"),
                _stat_o("Port trống DNG", so_vn(tong_trong), "cổng còn lắp được"),
            ], className="tc-stats-luoi"),
        ], style={"marginBottom": "12px"}),
        html.Div("Gợi ý đi hôm nay (bấm để soi bản đồ & hộp cáp)", style={"fontSize": "13px", "fontWeight": "700", "margin": "6px 0 8px"}),
        html.Div(the_top, className="tc-ds-the"),
    ]


def panel_chi_tiet(p: dict, hop_df) -> list:
    """Ngăn phải kiểu Google Maps / Grab khi bấm vào 1 POP."""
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
            html.Button("← Toàn cảnh", id={"type": "dtt-cp-ve", "i": 0}, n_clicks=0, className="btn nho", type="button"),
            badge_muc(p["muc"], p["nhan_muc"]),
        ], style={"display": "flex", "justifyContent": "space-between", "alignItems": "center", "marginBottom": "8px"}),
        html.Div([
            html.H3(f"{p['pop']} · {p['phuong']}", style={"margin": "0", "fontSize": "18px"}),
            html.Div(f"Chi nhánh quản lý: {p['cn'].replace('_', ' ')} · Xếp hạng #{p['hang']} DNG", className="desc", style={"marginTop": "2px"}),
        ], style={"marginBottom": "10px"}),
        html.Div([
            html.Div(p["nhiem_vu"], style={"fontWeight": "700", "fontSize": "14px", "color": "#0F2742"}),
            html.Div(p["ly_do"], style={"fontSize": "13px", "marginTop": "4px", "lineHeight": "1.45"}),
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
