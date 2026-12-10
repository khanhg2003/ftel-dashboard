"""Vẽ hồ sơ một POP ở tab "Chọn POP": việc cần làm lên đầu, rồi bốn khối số (Kinh doanh, Chăm sóc khách, Kỹ thuật và lắp đặt, Hạ tầng) và phần còn thiếu số."""
from __future__ import annotations

import plotly.graph_objects as go
from dash import dcc, html

from app.thi_truong import goi_y_pop as gy
from app.thi_truong import ho_so_pop as hs
from app.ui.components import so_vn
from app.ui.pages.thitruong_de_xuat import _lien_ket_ban_do


def _pct(v) -> str:
    return "chưa có" if v is None else f"{v:g}%".replace(".", ",")


def _dong(nhan: str, gia_tri, ghi: str = "") -> html.Div:
    return html.Div([html.Span(nhan, className="hs-nhan"), html.Span([html.B(gia_tri), html.Small(ghi) if ghi else None], className="hs-gt")], className="hs-dong")


def _thanh(muc: list[tuple[str, float, str]]) -> html.Div:
    """[(nhãn, tỷ lệ %, chữ số)] thành các thanh ngang nhỏ."""
    return html.Div([html.Div([html.Div([html.Span(n), html.B(chu)], className="hs-thanh-chu"), html.Div(html.I(style={"width": f"{min(100, p):.0f}%"}), className="hs-thanh")],
                              className="hs-thanh-o") for n, p, chu in muc])


def _khoi(ten: str, *noi_dung) -> html.Div:
    return html.Div([html.H4(ten), *noi_dung], className="hs-khoi")


def _trong(chu: str) -> html.Div:
    return html.Div(chu, className="hs-trong")


def nut_ve() -> html.Button:
    return html.Button("← Về danh sách POP", id={"type": "dtt-cp-ve", "i": 0}, n_clicks=0, className="btn nho")


def _kinh_doanh(h: dict) -> html.Div:
    k = h["kd"]
    doi = "" if k["doi_pct"] is None else f"{'tăng' if k['doi_pct'] >= 0 else 'giảm'} {abs(k['doi_pct'])}%"
    return _khoi("Kinh doanh",
                 _dong("Bán 90 ngày", f"{so_vn(k['ban_90'])} hợp đồng", f"90 ngày trước {so_vn(k['ban_truoc'])}" + (f", {doi}" if doi else "")),
                 _dong("Đã online (13 tháng)", _pct(k["ty_le_online"]), f"trên {so_vn(k['tong'])} hợp đồng"),
                 _dong("Nơi khác bán vào", _pct(k["ngoai_pct"]), f"{k['ngoai_so']} hợp đồng, trong đó ECOM {k['ecom_so']}"),
                 _dong("Bán kèm FPT Play", _pct(k["play_pct"]), f"toàn chi nhánh {_pct(k['play_chung'])}"),
                 _dong("Bán kèm Camera", _pct(k["cam_pct"]), f"toàn chi nhánh {_pct(k['cam_chung'])}"),
                 _dong("Trả trước từ 6 tháng", _pct(k["tra_truoc_pct"])),
                 html.H5("Gói khách hay chọn (90 ngày)"), _thanh([(g, p, _pct(p)) for g, p in k["goi"]]),
                 html.H5("Phòng đang bán ở đây (90 ngày)"), _thanh([(p, n * 100 / max(1, k["ban_90"]), so_vn(n)) for p, n in k["phong"]]),
                 html.H5("Kênh bán (90 ngày)"), _thanh([(n, p, _pct(p)) for n, p in k["kenh"]]))


def _hinh(h: dict) -> dcc.Graph:
    ban = dict(h["kd"]["thang"])
    roi = {t["thang"]: t["cham_dut"] + t["khac"] for t in h["roi"]["thang"]}
    thang = [m for m in sorted(ban) if m < h["den"].month]                  # tháng đang chạy chưa trọn thì không vẽ
    x = [f"T{m}" for m in thang]
    fig = go.Figure([go.Bar(name="Bán mới", x=x, y=[ban.get(m, 0) for m in thang], marker_color="#0072BC"),
                     go.Bar(name="Rời mạng", x=x, y=[roi.get(m, 0) for m in thang], marker_color="#C0392B")])
    fig.update_layout(height=210, margin={"l": 28, "r": 4, "t": 4, "b": 24}, barmode="group", legend={"orientation": "h", "y": 1.14},
                      plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", font={"size": 12})
    fig.update_yaxes(gridcolor="#E8ECF1")
    return dcc.Graph(figure=fig, config={"displayModeBar": False})


def _cham_soc(h: dict) -> html.Div:
    r, y, d = h["roi"], h["yeu_cau"], h["dvkh_phuong"]
    ra: list = []
    if r:
        so = "" if r["tren_100"] is None else f"{_pct(r['tren_100'])} so port đang dùng" + (f", mức giữa các POP {_pct(r['tren_100_giua'])}" if r["tren_100_giua"] is not None else "")
        ra += [_dong(f"Rời mạng năm {r['nam']}", f"{so_vn(r['tong'])} lượt", so), html.H5("Vì sao khách rời"),
               _thanh([(gy.ly_do_ngan(n), p, f"{so_vn(s)} ({p:.0f}%)") for n, s, p in r["ly_do"]]), html.H5("Bán mới và rời mạng từng tháng"), _hinh(h)]
    else:
        ra.append(_trong("Chưa có số rời mạng của POP này."))
    if h.get("an_dvkh"):
        ra.append(_trong("Yêu cầu, khiếu nại của khách hiện chỉ Ban Giám đốc xem."))
    elif y and y["tong"]:
        ra += [html.H5(f"Yêu cầu của khách ({y['tu']:%d/%m} đến {y['den']:%d/%m/%Y})"), _dong("Ghép được", f"{y['tong']} yêu cầu", f"trong đó {y['khieu_nai']} khiếu nại"),
               _thanh([(n, s * 100 / y["tong"], so_vn(s)) for n, s in y["loai"]])]
        if y["nguyen_nhan"]:
            ra += [html.H5("Nguyên nhân khiếu nại"), _thanh([(n, s * 100 / y["khieu_nai"], so_vn(s)) for n, s in y["nguyen_nhan"]])]
    else:
        ra.append(_trong("Chưa ghép được yêu cầu / khiếu nại nào về POP này."))
    if d and d.get("kn_1000") is not None:
        ra.append(_dong(f"Cả {h['phuong']}", f"{d['kn_1000']:.1f}".replace(".", ",") + " khiếu nại / 1.000 khách",
                        ("đang cần giữ khách" if d.get("can_giu") else "") + (f" · số cũ {h['dvkh_cu']} ngày" if h["dvkh_cu"] else "")))
    return _khoi("Chăm sóc khách", *ra)


def _ky_thuat(h: dict) -> html.Div:
    t, kt = h["lap"], h["ky_thuat"]
    ra = [_dong("Thường lắp xong sau", "chưa có" if t["trung_vi"] is None else f"{t['trung_vi']:g} ngày".replace(".", ","), "tính từ ngày tạo hợp đồng, 90 ngày"),
          _dong(f"Lắp quá {hs.CHAM_NGAY} ngày", _pct(t["cham_pct"]), f"toàn chi nhánh {_pct(t['cham_chung'])}"),
          _dong("Đang chờ lắp", f"{t['cho']} hợp đồng", f"quá {hs.CHO_QUA_NGAY} ngày chưa online")]
    if kt:
        ra += [_dong("Đánh giá của Kỹ thuật", kt["nhan"]), *[html.Div(x, className="desc") for x in kt["ly_do"]]]
    else:
        ra.append(_trong("Chưa có phiếu Kỹ thuật, nên chưa biết đủ người lắp thêm hay không."))
    return _khoi("Kỹ thuật và lắp đặt", *ra)


def _ha_tang(h: dict) -> html.Div:
    p = h["port"]
    if not p:
        return _khoi("Hạ tầng", _trong("Chưa có số port và hộp cáp của POP này."))
    ra = [_dong("Port còn trống", f"{so_vn(p['trong'])} / {so_vn(p['tong'])}", f"{p['trong'] * 100 / p['tong']:.0f}%, chụp ngày {p['ngay']:%d/%m}" if p["tong"] else ""),
          _dong("Hộp cáp", so_vn(p["so_hop"]), f"{p['het']} hộp đã hết chỗ")]
    if p["cum"]:
        ra += [html.H5("Nơi còn nhiều port (quanh hộp)"), html.Ul([html.Li([html.B(c["hop"]), f": còn {so_vn(c['trong'])} port. ", _lien_ket_ban_do(c)]) for c in p["cum"]], className="hs-cum")]
    return _khoi("Hạ tầng", *ra)


def ve_ho_so(h: dict) -> list:
    viec = html.Ol([html.Li([html.B(v["viec"]), html.Div(v["co_so"], className="hs-co-so")]) for v in gy.viec_can_lam(h)], className="hs-viec")
    khac = f" · cả {', '.join(h['phuong_khac'])}" if h["phuong_khac"] else ""
    return [
        nut_ve(),
        html.Div([html.Div([html.H2(h["pop"]), html.Div(f"{h['phuong'] or 'Chưa rõ phường'}{khac} · {h['khu']} · số tới {h['den']:%d/%m/%Y}", className="desc")]),
                  html.Button("Đăng ký đi POP này", id={"type": "dtt-cp-dk", "pop": h["pop"]}, n_clicks=0, className="btn primary")], className="hs-dau"),
        html.Div([html.H3("Đi thị trường ở đây thì làm gì"), viec], className="hs-khoi hs-viec-khoi"),
        html.Div([_kinh_doanh(h), _cham_soc(h), _ky_thuat(h), _ha_tang(h)], className="hs-luoi"),
        html.Div([html.H4("Còn thiếu số, xin thêm thì hồ sơ đầy đủ hơn"), html.Ul([html.Li(x) for x in h["thieu"]])], className="hs-khoi hs-thieu"),
    ]
