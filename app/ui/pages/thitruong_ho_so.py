"""Vẽ hồ sơ một POP ở tab "Chọn POP". Thứ tự đọc (CEO 11/12/2026 chê khó nhìn): việc nên làm, vài số chính, khách mới đang mua gì, đi phường nào,
xu hướng và lý do khách rời. Số về khách đang dùng, kỹ thuật, hạ tầng, ai đang bán nằm trong mục "Xem thêm" đóng sẵn."""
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


# ------------------------------------------------------------------ số chính
def _o(nhan: str, so: str, phu: str = "", mau: str = "") -> html.Div:
    return html.Div([html.Small(nhan), html.B(so), html.Span(phu, className=mau) if phu else None], className="hs-o")


def _o_phu(h: dict) -> html.Div:
    """Tỷ lệ phủ của phường chính; không có số khách (Quảng Nam, hoặc không được xem số DVKH) thì giữ ô nơi khác bán vào."""
    if h.get("phu_phuong") is None:
        k = h["kd"]
        return _o("Nơi khác bán vào", _pct(k["ngoai_pct"]), f"{so_vn(k['ngoai_so'])} hợp đồng trong 90 ngày")
    phu, chung = h["phu_phuong"], h["phu"]["chung"]
    so = "thấp hơn" if phu < chung else "cao hơn" if phu > chung else "bằng"
    return _o(f"Phủ ở {h['phuong']}", _pct(phu), f"{so} Đà Nẵng ({_pct(chung)})", "tang" if phu < chung else "")          # thấp = còn nhiều chỗ


def _chu_phu(h: dict) -> html.Div | None:
    if h.get("phu_phuong") is None:
        return None
    return html.Div(f"Phủ = khách đang dùng FPT (file Dịch vụ khách hàng chốt {h['phu']['ngay']:%d/%m/%Y}) chia dân số phường. "
                    "Một khách thường là một hộ, nên con số này thấp hơn nhiều so với tỷ lệ hộ đã dùng.", className="desc hs-chu-phu")


def _so_chinh(h: dict) -> html.Div:
    k, r, p, lan = h["kd"], h["roi"], h["port"], h.get("lan_di")
    doi = k["doi_pct"]
    chua_di = not lan or lan["so_ngay"] is None
    return html.Div([
        _o("Bán 30 ngày qua", so_vn(k["ban_30"]), f"30 ngày trước đó: {so_vn(k['ban_30_truoc'])}", "tang" if k["ban_30"] >= k["ban_30_truoc"] else "giam"),
        _o("Bán 90 ngày", so_vn(k["ban_90"]), f"90 ngày trước đó: {so_vn(k['ban_truoc'])}" if doi is None else f"{'▲ tăng' if doi >= 0 else '▼ giảm'} {abs(doi)}%",
           "" if doi is None else "tang" if doi >= 0 else "giam"),
        _o_phu(h),
        _o(f"Rời mạng năm {r['nam']}" if r else "Rời mạng", so_vn(r["tong"]) if r else "chưa có", "lượt" if r else ""),
        _o("Port còn trống", so_vn(p["trong"]) if p else "chưa có", f"{p['trong'] * 100 / p['tong']:.0f}% của {so_vn(p['tong'])} port" if p and p["tong"] else ""),
        _o("Đội đi gần nhất", "chưa đi" if chua_di else f"{lan['so_ngay']} ngày", "chưa ghi nhận lần nào" if chua_di else "trước · " + ", ".join(lan["phong"])),
    ], className="hs-so-chinh")


# ------------------------------------------------------------------ khách mới
def _the_thanh(ten: str, muc: list[tuple[str, float]]) -> html.Div:
    return _khoi(ten, _thanh([(n, v, _pct(v)) for n, v in muc]) if muc else _trong("Chưa có số."))


def _so_chung(h: dict) -> html.Div:
    """Vài tỷ lệ đặt cạnh mức toàn chi nhánh để biết cao hay thấp."""
    k, lap = h["kd"], h["lap"]
    dong = [("Kèm truyền hình (FPT Play)", k["play_pct"], k["play_chung"]), ("Kèm camera", k["cam_pct"], k["cam_chung"])]
    if k["vvip_pct"] != k["play_pct"]:
        dong.append(("Kèm V.VIP", k["vvip_pct"], k["vvip_chung"]))
    dong += [("Huỷ trước khi lắp", k["huy_lap_pct"], k["huy_lap_chung"]), (f"Lắp quá {hs.CHAM_NGAY} ngày", lap["cham_pct"], lap["cham_chung"])]
    return _khoi("So với toàn chi nhánh", html.Table([
        html.Thead(html.Tr([html.Th("90 ngày"), html.Th("POP này"), html.Th("Chi nhánh")])),
        html.Tbody([html.Tr([html.Td(n), html.Td(html.B(_pct(a))), html.Td(_pct(b))]) for n, a, b in dong])], className="hs-bang"))


def _khach_moi(h: dict) -> list:
    k = h["kd"]
    return [html.H3("Khách mới ở đây đang mua gì", className="hs-muc"),
            html.Div([_the_thanh("Trả tiền (90 ngày)", k["tra_tien"]), _the_thanh("Combo (90 ngày)", k["combo"]), _the_thanh("Gói (90 ngày)", k["goi"]),
                      _the_thanh(f"Giá mỗi tháng ({hs.GIA_NGAY} ngày)", k["gia"]), _the_thanh(f"Phí hòa mạng ({hs.GIA_NGAY} ngày)", k["phi"]), _so_chung(h)], className="hs-the")]


def _phuong(ds: list[dict]) -> html.Div | None:
    """Đi phường nào trong POP: chỉ hiện khi POP có từ hai phường đủ số."""
    if len(ds) < 2:
        return None
    co_phu = any(p.get("phu_pct") is not None for p in ds)
    dau = ["Phường", "30 ngày qua", "30 ngày trước", "90 ngày", *(["Phủ"] if co_phu else []), "Gói chọn nhiều", "Kèm truyền hình", "Trả từng tháng"]
    dong = [html.Tr([html.Td(p["phuong"]), html.Td(html.B(so_vn(p["ban_30"]))), html.Td(so_vn(p["ban_30_truoc"])), html.Td(so_vn(p["ban_90"])),
                     *([html.Td(_pct(p.get("phu_pct")))] if co_phu else []), html.Td(p["goi"]), html.Td(_pct(p["play_pct"])), html.Td(_pct(p["thang_pct"]))]) for p in ds]
    return _khoi("Đi phường nào trong POP", html.Div(html.Table([html.Thead(html.Tr([html.Th(x) for x in dau])), html.Tbody(dong)], className="hs-bang"), className="hs-bang-cuon"))


def _hinh(h: dict) -> dcc.Graph:
    thang = [m for m, _ in h["kd"]["thang"] if m < h["den"].month]           # tháng đang chạy chưa trọn thì không vẽ
    x, ban = [f"T{m}" for m in thang], dict(h["kd"]["thang"])
    cot = [go.Bar(name="Bán mới", x=x, y=[ban.get(m, 0) for m in thang], marker_color="#0072BC")]
    if h["roi"]:
        roi = {t["thang"]: t["cham_dut"] + t["khac"] for t in h["roi"]["thang"]}
        cot.append(go.Bar(name="Rời mạng", x=x, y=[roi.get(m, 0) for m in thang], marker_color="#C0392B"))
    fig = go.Figure(cot)
    fig.update_layout(height=230, margin={"l": 28, "r": 4, "t": 4, "b": 24}, barmode="group", showlegend=True, legend={"orientation": "h", "y": 1.14},
                      plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", font={"size": 12})
    fig.update_yaxes(gridcolor="#E8ECF1")
    return dcc.Graph(figure=fig, config={"displayModeBar": False})


def _xu_huong(h: dict) -> html.Div:
    r = h["roi"]
    ly_do = _thanh([(gy.ly_do_ngan(n), p, f"{so_vn(s)} ({p:.0f}%)") for n, s, p in r["ly_do"]]) if r else _trong("Chưa có số rời mạng của POP này.")
    return html.Div([_khoi("Từng tháng", _hinh(h)), _khoi("Vì sao khách rời", ly_do)], className="hs-luoi")


# ------------------------------------------------------------------ xem thêm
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


def _khach_dang_dung(h: dict) -> html.Div:
    r, y = h["roi"], h["yeu_cau"]
    ra: list = _dang_dung(h)
    if r and r["tren_100"] is not None:
        giua = "" if r["tren_100_giua"] is None else f"mức giữa các POP {_pct(r['tren_100_giua'])}"
        ra.append(_dong("Rời mạng so port đang dùng", _pct(r["tren_100"]), giua))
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
    return _khoi("Khách đang dùng", *ra)


def _ai_ban(h: dict) -> html.Div:
    k = h["kd"]
    binh_quan = f"bình quân {k['ban_90'] / k['sale']:.1f} hợp đồng / người".replace(".", ",") if k["sale"] else ""
    return _khoi("Ai đang bán ở đây (90 ngày)",
                 _dong("Sale đang bán", f"{so_vn(k['sale'])} người", binh_quan),
                 _dong("Hợp đồng tạo", so_vn(k["tao_90"]), f"{so_vn(k['online_90'])} đã online · {so_vn(k['huy_lap'])} huỷ trước lắp"),
                 _dong("Tự đăng ký online", _pct(k["dkol_pct"]), "khách tự tìm đến"),
                 _dong("Nơi khác bán vào qua ECOM", so_vn(k["ecom_so"]), f"trong {so_vn(k['ngoai_so'])} hợp đồng nơi khác"),
                 html.H5("Phòng"), _thanh([(p, n * 100 / max(1, k["ban_90"]), so_vn(n)) for p, n in k["phong"]]),
                 html.H5("Kênh bán"), _thanh([(n, p, _pct(p)) for n, p in k["kenh"]]))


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
    them = html.Details([
        html.Summary("Xem thêm: khách đang dùng, kỹ thuật, hạ tầng, ai đang bán"),
        html.Div([_khach_dang_dung(h), _ai_ban(h), _ky_thuat(h), _ha_tang(h)], className="hs-luoi"),
        html.Div([html.H4("Còn thiếu số, xin thêm thì hồ sơ đầy đủ hơn"), html.Ul([html.Li(x) for x in h["thieu"]])], className="hs-khoi hs-thieu"),
    ], className="hs-them")
    return [
        _so_chinh(h),
        _chu_phu(h),
        html.Div([html.H3("Việc nên làm, tính từ số liệu"), viec], className="hs-khoi hs-viec-khoi"),
        *_khach_moi(h),
        _phuong(h["kd"]["cac_phuong"]),
        _xu_huong(h),
        them,
    ]
