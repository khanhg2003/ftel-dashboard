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


def _phuong(ds: list[dict]) -> list:
    """Đi phường nào trong POP: chỉ hiện khi POP có từ hai phường đủ số."""
    if len(ds) < 2:
        return []
    dau = ["Phường", "30 ngày qua", "30 ngày trước", "90 ngày", "Gói chọn nhiều", "Kèm truyền hình", "Trả từng tháng"]
    dong = [html.Tr([html.Td(p["phuong"]), html.Td(so_vn(p["ban_30"])), html.Td(so_vn(p["ban_30_truoc"])), html.Td(so_vn(p["ban_90"])), html.Td(p["goi"]),
                     html.Td(_pct(p["play_pct"])), html.Td(_pct(p["thang_pct"]))]) for p in ds]
    return [html.H5("Đi phường nào trong POP"), html.Div(html.Table([html.Thead(html.Tr([html.Th(x) for x in dau])), html.Tbody(dong)], className="hs-bang"),
                                                         className="hs-bang-cuon")]


def _kinh_doanh(h: dict) -> html.Div:
    k = h["kd"]
    doi = "" if k["doi_pct"] is None else f"{'tăng' if k['doi_pct'] >= 0 else 'giảm'} {abs(k['doi_pct'])}%"
    lan = h.get("lan_di")
    binh_quan = f"bình quân {k['ban_90'] / k['sale']:.1f} hợp đồng / người".replace(".", ",") if k["sale"] else ""
    return _khoi("Kinh doanh",
                 _dong("Bán 90 ngày", f"{so_vn(k['ban_90'])} hợp đồng", f"90 ngày trước {so_vn(k['ban_truoc'])}" + (f", {doi}" if doi else "") + " · không tính huỷ trước lắp"),
                 _dong("Bán 30 ngày gần nhất", f"{so_vn(k['ban_30'])} hợp đồng", f"30 ngày trước đó {so_vn(k['ban_30_truoc'])}"),
                 _dong("Tạo 90 ngày", f"{so_vn(k['tao_90'])} hợp đồng", f"{so_vn(k['online_90'])} đã online · {so_vn(k['huy_lap'])} huỷ trước lắp"),
                 _dong("Huỷ trước khi lắp", _pct(k["huy_lap_pct"]), f"toàn chi nhánh {_pct(k['huy_lap_chung'])}"),
                 _dong("Sale đang bán ở đây", f"{so_vn(k['sale'])} người", binh_quan),
                 _dong("Đội đi gần nhất", "chưa ghi nhận" if not lan or lan["so_ngay"] is None else f"{lan['so_ngay']} ngày trước",
                       ", ".join(lan["phong"]) if lan and lan["phong"] else "tính theo phường chính"),
                 _dong("Nơi khác bán vào", _pct(k["ngoai_pct"]), f"{k['ngoai_so']} hợp đồng, trong đó ECOM {k['ecom_so']}"),
                 _dong("Bán kèm FPT Play", _pct(k["play_pct"]), f"toàn chi nhánh {_pct(k['play_chung'])}"),
                 _dong("Bán kèm Camera", _pct(k["cam_pct"]), f"toàn chi nhánh {_pct(k['cam_chung'])}"),
                 _dong("Bán kèm V.VIP", _pct(k["vvip_pct"]),
                       f"toàn chi nhánh {_pct(k['vvip_chung'])}" + (" · FPT Play bán kèm ở đây đều là V.VIP" if k["vvip_pct"] and k["vvip_pct"] == k["play_pct"] else "")),
                 _dong("Tự đăng ký online", _pct(k["dkol_pct"]), "khách tự tìm đến, không cần sale gõ cửa"),
                 *_phuong(k["cac_phuong"]),
                 html.H5("Bán mới theo tháng"), _thanh([(t, n * 100 / max(1, max(v for _, v in k["theo_thang"])), so_vn(n)) for t, n in k["theo_thang"]]),
                 html.H5("Khách mới trả tiền thế nào (90 ngày)"), _thanh([(n, p, _pct(p)) for n, p in k["tra_tien"]]),
                 html.H5("Combo khách mới chọn (90 ngày)"), _thanh([(n, p, _pct(p)) for n, p in k["combo"]]),
                 html.H5(f"Mức giá khách đang mua ({hs.GIA_NGAY} ngày gần nhất)"), _thanh([(g, p, _pct(p)) for g, p in k["gia"]]),
                 html.H5(f"Phí hòa mạng đã áp ({hs.GIA_NGAY} ngày gần nhất)"), _thanh([(g, p, _pct(p)) for g, p in k["phi"]]),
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


def _dang_dung(h: dict) -> list:
    """Khách trả trước sắp hết hạn và tình trạng hiện nay của khách đã lắp."""
    het, tt = h["het_han"], h["trang_thai"]
    ra = [_dong(f"Hết trả trước trong {hs.GIA_HAN_NGAY} ngày", f"{so_vn(het['so'])} khách", " · ".join(f"gói {m} tháng: {n}" for m, n in het["thang"]))]
    if het["phuong"]:
        ra.append(html.Div("Nhiều nhất ở: " + ", ".join(f"{k} ({v})" for k, v in het["phuong"]), className="desc"))
    if tt:
        ra += [html.H5(f"Khách đã lắp trong 13 tháng ({so_vn(tt['da_lap'])})"),
               *[_dong(nhan, f"{so_vn(n)} ({_pct(p)})", f"toàn chi nhánh {_pct(c)}") for nhan, n, p, c in tt["dong"]]]
    return ra


def _do_dvkh(h: dict) -> list:
    """Số chỉ Ban Giám đốc xem: Dịch vụ khách hàng đã dò ra gì ở khách của POP và cả phường."""
    c, d, tb, ra = h["canh_bao"], h["dvkh_phuong"], h["dvkh_chung"] or {}, []
    if c and (c["nguy_co"] or c["ha_tang"]):
        ky = f" ({c['tu']:%d/%m} đến {c['den']:%d/%m})" if c["tu"] else ""
        ra += [html.H5(f"Cảnh báo chủ động{ky}"), _dong("Có nguy cơ rời mạng", f"{so_vn(c['nguy_co'])} khách"), _dong("Vướng hạ tầng", f"{so_vn(c['ha_tang'])} khách")]
        if c["mat_kn"]:
            ra.append(html.Div("Lý do mất kết nối: " + ", ".join(f"{n} ({s})" for n, s in c["mat_kn"]), className="desc"))
    if d:
        so = lambda v, le=1: "chưa có" if v is None else f"{v:.{le}f}".replace(".", ",")                       # noqa: E731
        ra.append(html.H5(f"Cả {h['phuong']}" + (f" · số cũ {h['dvkh_cu']} ngày" if h["dvkh_cu"] else "") + (" · đang cần giữ khách" if d.get("can_giu") else "")))
        for nhan, khoa, duoi in (("Tỷ lệ rời mạng", "roi_pct", "%"), ("Khiếu nại / 1.000 khách", "kn_1000", ""),
                                 ("Nguy cơ rời / 1.000 khách", "nc_1000", ""), ("Hoá đơn còn nợ", "no_pct", "%")):
            if d.get(khoa) is not None:
                le = 2 if khoa == "roi_pct" else 1
                ra.append(_dong(nhan, so(d[khoa], le) + duoi, "" if tb.get(khoa) is None else f"mức chung {so(tb[khoa], le)}{duoi}"))
        if d.get("ton") is not None:
            ra.append(_dong("Yêu cầu còn tồn", so_vn(d["ton"])))
    return ra


def _cham_soc(h: dict) -> html.Div:
    r, y = h["roi"], h["yeu_cau"]
    ra: list = _dang_dung(h)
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
    if not h.get("an_dvkh"):
        ra += _do_dvkh(h)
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


def ve_dau(h: dict) -> list:
    """Nút về, tên POP và nút đăng ký đi."""
    khac = f" · cả {', '.join(h['phuong_khac'])}" if h["phuong_khac"] else ""
    return [
        nut_ve(),
        html.Div([html.Div([html.H2(h["pop"]), html.Div(f"{h['phuong'] or 'Chưa rõ phường'}{khac} · {h['khu']} · số tới {h['den']:%d/%m/%Y}", className="desc")]),
                  html.Button("Đăng ký đi POP này", id={"type": "dtt-cp-dk", "pop": h["pop"]}, n_clicks=0, className="btn primary")], className="hs-dau"),
    ]


def ve_ho_so(h: dict) -> list:
    viec = html.Ol([html.Li([html.B(v["viec"]), html.Div(v["co_so"], className="hs-co-so")]) for v in gy.viec_can_lam(h)], className="hs-viec")
    return [
        html.Div([html.H3("Việc nên làm, tính từ số liệu"), viec], className="hs-khoi hs-viec-khoi"),
        html.Div([_kinh_doanh(h), _cham_soc(h), _ky_thuat(h), _ha_tang(h)], className="hs-luoi"),
        html.Div([html.H4("Còn thiếu số, xin thêm thì hồ sơ đầy đủ hơn"), html.Ul([html.Li(x) for x in h["thieu"]])], className="hs-khoi hs-thieu"),
    ]
