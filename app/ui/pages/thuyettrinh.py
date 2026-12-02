"""Trang "Thuyết trình AI" (`/thuyettrinh`, chỉ Ban Giám đốc, không gồm tài khoản kỹ thuật - `duoc_thuyet_trinh`), khối Kinh doanh (chủ app chốt 23/11/2026, bản đầu).

Gõ hoặc nói YÊU CẦU ("báo cáo toàn bộ chi nhánh từ đầu tháng 11 đến 22/11", "phân tích phòng IBB7"; để trống = toàn chi nhánh, số mới nhất): `app/thuyet_trinh_yeu_cau.py` hiểu yêu cầu bằng luật,
máy chủ dựng các slide phù hợp từ số liệu của app (`app/thuyet_trinh.py` cho chi nhánh, `thuyet_trinh_phong.py` cho một phòng) và hiện NGAY; lượt sau mới nhờ AI viết lời nói (`app/thuyet_trinh_ai.py`).
Trình duyệt đọc to từng slide bằng giọng AI (`assets/thuyet_trinh.js`), hiện phụ đề từng câu cạnh con cáo, tự chuyển slide, nghe giọng nói để tạo bài, ra lệnh (tiếp, lùi, dừng, nói lại,
slide N) hoặc đặt câu hỏi về slide đang xem; câu hỏi gửi lên máy chủ, AI trả lời bằng chính bộ công cụ số liệu của Fox, app chèn một slide bổ sung (`app/thuyet_trinh_hoi.py`) rồi trình duyệt đọc câu trả lời. Mọi callback kiểm quyền ở máy chủ.
"""
from __future__ import annotations

import json

from dash import ClientsideFunction, Input, Output, State, clientside_callback, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app import metrics, thuyet_trinh as tt, thuyet_trinh_ai as ai, thuyet_trinh_giong as giong_ai, thuyet_trinh_google as gc, thuyet_trinh_hoi as hd, thuyet_trinh_yeu_cau as yc, tro_ly
from app.org import phong_order
from app.ui.components import alert, callback_can_quyen, card
from app.ui.icons import icon
from app.ui.tro_ly import con_cao

QUYEN = "duoc_thuyet_trinh"
TOC_DO = (("Chậm", "0.85"), ("Vừa", "1"), ("Nhanh", "1.15"), ("Rất nhanh", "1.3"))
TOI_DA_LICH_SU = 12


def topbar():
    return [html.Div([html.H1("Thuyết trình AI"), html.Div("AI dựng slide từ số liệu khối Kinh doanh và thuyết trình bằng giọng nói; bấm lùi hoặc hỏi để nghe giải thích sâu hơn", className="sub")])]


def _cho_phep() -> bool:
    return bool(getattr(current_user, QUYEN, False))


def _nut(id_: str, chu, lop: str = "btn", **kw):
    return html.Button(chu, id=id_, n_clicks=0, className=lop, **kw)


# ------------------------------------------------------------------ slide
def _kpi(k: dict) -> html.Div:
    return html.Div([html.Div(k["nhan"], className="tt-kpi-nhan"), html.Div(k["gia_tri"], className="tt-kpi-so"), html.Div(k["phu"], className="tt-kpi-phu")], className=f"tt-kpi {k.get('mau') or ''}".strip())


def _bang(b: dict) -> html.Table:
    return html.Table([html.Thead(html.Tr([html.Th(c) for c in b["cot"]])), html.Tbody([html.Tr([html.Td(str(x)) for x in d]) for d in b["dong"]])], className="tt-bang")


def ve_slide(s: dict, i: int, n: int, bai: dict) -> html.Div:
    """Một slide: tiêu đề, hàng chỉ số (nếu có), biểu đồ hoặc bảng, các ý chính; chân slide ghi lời nói do AI hay do lời mẫu."""
    diem = html.Ul([html.Li(d) for d in s["diem"]], className="tt-diem")
    if s["kpi"]:
        than = [html.Div([_kpi(k) for k in s["kpi"]], className="tt-kpi-hang"), diem]
    elif s["hinh"]:
        than = [html.Div([dcc.Graph(figure=s["hinh"], config={"displayModeBar": False}, className="tt-do-thi"), diem], className="tt-hai-cot"), *([_bang(s["bang"])] if s["bang"] else [])]
    elif s["bang"]:
        than = [_bang(s["bang"]), diem]
    else:
        than = [diem]
    cho = bool(bai.get("cho_loi"))
    if cho:
        chan = "Slide đã dựng xong. Fox đang viết lời thuyết trình…"
    elif s["nguon_loi"] == "hoi":
        chan = "Slide bổ sung theo câu vừa hỏi. Số trong các ý đã được đối chiếu với số liệu của hệ thống; lời đọc là câu trả lời của AI."
    else:
        chan = "Lời nói do AI viết, số liệu do hệ thống tính." if s["nguon_loi"] == "ai" else "Lời nói mẫu do hệ thống viết (số liệu do hệ thống tính)."
    tam = html.Div("Số của ngày cuối còn tạm tính.", className="tt-tam") if bai.get("tam_tinh") and i == 0 else None
    tien = html.Div(html.Div(style={"width": f"{(i + 1) / n * 100:.0f}%"}), className="tt-tien-do")
    lop = "tt-slide" + (" tt-cho-loi" if cho else "") + (" tt-bo-sung" if s["nguon_loi"] == "hoi" else "")
    return html.Div([html.Div([html.Span(f"{i + 1}/{n}", className="tt-so"), html.H2(s["tieu_de"])], className="tt-dau"), tien, *than, tam, html.Div(chan, className="tt-chan")], className=lop)


def _bong(lich_su: list[dict]) -> list:
    if not lich_su:
        return [html.Div("Chưa có câu hỏi. Bấm mic và nói, hoặc gõ câu hỏi về slide đang xem.", className="desc")]
    return [html.Div([html.Div(("Bạn" if m["role"] == "user" else "AI") + (f" · {m['slide']}" if m.get("slide") else ""), className="tt-bong-ai"), html.Div(m["content"])],
                     className=f"tt-bong {'hoi' if m['role'] == 'user' else 'dap'}") for m in lich_su[-TOI_DA_LICH_SU:]]


# ------------------------------------------------------------------ giao diện
def _phu_de() -> html.Div:
    """Dải phụ đề dưới slide: con cáo + trạng thái (đang thuyết trình / nghe / trả lời) + câu người dùng vừa yêu cầu hoặc hỏi + câu đang đọc. Do `assets/thuyet_trinh.js` điền chữ, Dash không dựng lại."""
    return html.Div([html.Div(con_cao("lon"), className="tt-fox"),
                     html.Div([html.Div("Sẵn sàng", id="tt-chip", className="tt-chip"), html.Div(id="tt-yc-hien", className="tt-yc"),
                               html.Div("Phụ đề lời thuyết trình sẽ hiện ở đây.", id="tt-phu-de-chu", className="tt-phu-de-chu")], className="tt-phu-de-than"),
                     _nut("tt-phat2", "▶ Bắt đầu thuyết trình", "btn tt-phat2")], id="tt-phu-de", className="tt-phu-de")


def _the_giong(ten: str, nhan: str, mo_ta: str) -> html.Div:
    return html.Div([html.Div([html.Span(nhan, className="tt-gv-ten"), html.Span("đang dùng", className="tt-gv-dang", style={"display": "none"})], className="tt-gv-dau"), html.Div(mo_ta, className="tt-gv-mo"),
                     html.Div([html.Button("▶ Nghe thử", className="btn tt-gv-nghe", **{"data-giong": ten}),
                               html.Button("Dùng giọng này", className="btn primary tt-gv-dung", **{"data-giong": ten})], className="tt-gv-nut")],
                    className="tt-gv", **{"data-giong": ten})


def _nhom_gemini() -> list:
    return [html.Div([html.H4(ten_nhom, className="tt-gv-nhom"), html.Div([_the_giong(t, t, m) for t, m, g in giong_ai.GIONG if g == ma], className="tt-gv-luoi")]) for ma, ten_nhom in (("nu", "Giọng nữ"), ("nam", "Giọng nam"))]


def _nhom_google(ds: list[dict]) -> list:
    """Giọng Google Cloud gom theo loại (tự nhiên nhất trước). Chirp 3 HD mang tên giống bộ giọng Gemini nên dùng lại mô tả; loại khác chỉ ghi giới tính."""
    mo_ta = {ten: m for ten, m, _ in giong_ai.GIONG}
    gioi = {"nu": "giọng nữ", "nam": "giọng nam", "": ""}
    nhom = []
    for ma, nhan, _, _ in gc.LOAI:
        gs = [g for g in ds if g["loai"] == ma]
        if gs:
            the = [_the_giong(g["ten"], g["ten"].split("-")[-1] if ma == "Chirp3-HD" else g["ten"][6:], (mo_ta.get(g["ten"].split("-")[-1], "") + " · " if ma == "Chirp3-HD" and g["ten"].split("-")[-1] in mo_ta else "") + gioi[g["gioi"]]) for g in gs]
            nhom.append(html.Div([html.H4(nhan, className="tt-gv-nhom"), html.Div(the, className="tt-gv-luoi")]))
    return nhom


def _noi_dung_giong() -> tuple[list, str]:
    """(các nhóm thẻ giọng, giọng chọn sẵn) theo mã đã có: Google Cloud là nguồn chính, Gemini (nếu có mã) nằm trong mục phụ."""
    k = gc.khoa()
    ds = gc.danh_sach_giong(k) if k else []
    co_gemini = bool(giong_ai.khoa_gemini())
    phan = _nhom_google(ds)
    if k and not ds:
        phan.append(html.Div("Có mã Google Cloud nhưng chưa lấy được danh sách giọng. Kiểm tra đã bật dịch vụ Cloud Text-to-Speech cho dự án và đã bật thanh toán, rồi lưu lại mã.", className="desc"))
    if not k and not co_gemini:
        phan.append(html.Div("Chưa có giọng đọc. Dán mã Google Cloud ở mục “Mã giọng đọc” bên dưới.", className="desc"))
    if co_gemini:
        phan.append(html.Details([html.Summary("Giọng Gemini (phụ, gói miễn phí chỉ 3 lượt mỗi phút)"), *_nhom_gemini()], className="tt-gm-hop"))
    return phan, (gc.mac_dinh(ds) if ds else giong_ai.MAC_DINH)


def _trang_thai_ma() -> str:
    return f"{gc.trang_thai()} {giong_ai.trang_thai_khoa()}"


def _chon_giong() -> html.Div:
    """Bảng chọn giọng đọc: bấm Nghe thử để nghe, Dùng giọng này để chọn (nhớ trên máy này). Nút do `assets/thuyet_trinh.js` xử lý; ô mã do callback `cb_khoa` lưu rồi dựng lại bảng."""
    phan, mac = _noi_dung_giong()
    khoa = html.Div([html.Div(id="tt-gm-tt", className="desc", children=_trang_thai_ma()),
                     html.Div([dcc.Input(id="tt-gc-key", type="password", placeholder="Mã Google Cloud (Credentials → API key, đã bật Cloud Text-to-Speech API)", className="tt-o-hoi", autoComplete="off"),
                               _nut("tt-gc-luu", "Lưu mã", "btn primary"), _nut("tt-gc-xoa", "Xoá mã", "btn")], className="tt-hang-hoi"),
                     html.Div([dcc.Input(id="tt-gm-key", type="password", placeholder="Mã Gemini (phụ, tuỳ chọn, aistudio.google.com/apikey)", className="tt-o-hoi", autoComplete="off"),
                               _nut("tt-gm-luu", "Lưu mã", "btn"), _nut("tt-gm-xoa", "Xoá mã", "btn")], className="tt-hang-hoi"),
                     dcc.Loading(html.Div(id="tt-gm-msg"), type="dot")], className="tt-gm")
    return card([html.Div(id="tt-gv-bao", className="tt-gv-bao"), html.Div(id="tt-giong-ds", children=phan, **{"data-mac-dinh": mac}), html.Details([html.Summary("Mã giọng đọc"), khoa], className="tt-gm-hop")], title="Giọng của Fox",
                desc="Bấm Nghe thử để nghe từng giọng, rồi bấm Dùng giọng này. Giọng mới áp dụng ngay từ câu đọc tiếp theo, nhớ trên máy này. "
                     "Giọng do Google Cloud tạo, miễn phí trong hạn mức mỗi tháng và app tự dừng trước khi vượt (Chirp 3 HD và Neural2 mỗi loại 1 triệu ký tự, WaveNet và Standard mỗi loại 4 triệu ký tự). Một bài thuyết trình khoảng 6.000 ký tự.")


def layout():
    giong = html.Select([html.Option(ten, value=v, selected=v == "1") for ten, v in TOC_DO], id="tt-toc-do", className="tt-chon")
    yeu_cau = html.Div([dcc.Input(id="tt-yeu-cau", type="text", n_submit=0, className="tt-o-hoi", debounce=False,
                                  placeholder="Yêu cầu, ví dụ: báo cáo toàn bộ chi nhánh từ đầu tháng 11 đến 22/11  ·  phân tích phòng IBB7  (để trống = toàn chi nhánh)"),
                        _nut("tt-tao", "Tạo bài thuyết trình", "btn primary")], className="tt-hang-hoi")
    dieu_khien = html.Div([
        _nut("tt-mic", [icon("mic", 15), html.Span("Nói yêu cầu")], "btn"),
        html.Span(className="tt-ngan"),
        _nut("tt-lui", "‹ Lùi"), _nut("tt-phat", "▶ Bắt đầu thuyết trình", "btn primary"), _nut("tt-tiep", "Tiếp ›"),
        dcc.Checklist(id="tt-tu-chuyen", options=[{"label": " Tự chuyển slide", "value": "auto"}], value=["auto"], className="tt-tick"),
        html.Label(["Tốc độ đọc ", giong], className="tt-nhan"),
        _nut("tt-toan-man", "Toàn màn hình"),
    ], className="tt-dieu-khien")
    hoi = html.Div([dcc.Input(id="tt-cau-hoi", type="text", placeholder="Hỏi về slide đang xem, ví dụ: vì sao IBB5 hụt nhiều nhất?", debounce=False, n_submit=0, className="tt-o-hoi"),
                    _nut("tt-hoi", "Hỏi", "btn primary")], className="tt-hang-hoi")
    return html.Div([
        dcc.Store(id="tt-bai"), dcc.Store(id="tt-i", data=0), dcc.Store(id="tt-hoi-thoai", data=[]), dcc.Store(id="tt-tra-loi"), dcc.Store(id="tt-cho-loi"), dcc.Store(id="tt-d1"), dcc.Store(id="tt-d2"),
        dcc.Input(id="tt-nhay", type="text", value="", style={"display": "none"}),
        card([yeu_cau, dieu_khien, html.Div(id="tt-js-bao", className="desc"), dcc.Loading(html.Div(id="tt-thongbao"), type="dot")], title="Yêu cầu thuyết trình",
             desc="Gõ yêu cầu rồi bấm “Tạo bài thuyết trình”, hoặc bấm “Nói yêu cầu” và nói (vd “phân tích phòng IBB7”). Có bài rồi thì nói “tiếp”, “lùi”, “dừng”, “đọc tiếp”, “nói lại”, “slide ba”; câu khác là câu hỏi về slide đang xem. "
                  "Nghe giọng nói dùng Chrome hoặc Edge. Giọng đọc chọn ở mục “Giọng của Fox” bên dưới. App chỉ có số luỹ kế từ ngày 01 của tháng."),
        html.Div([html.Div([html.Div(html.Div("Chưa có bài thuyết trình. Gõ hoặc nói yêu cầu ở trên.", className="desc"), id="tt-slide", className="tt-man"), _phu_de()], className="tt-cot-trai"),
                  html.Div([html.H3("Hỏi AI về slide này"), hoi, html.Div(_bong([]), id="tt-hoi-thoai-hien", className="tt-bong-ds")], className="tt-hoi-khung")],
                 id="tt-khung", className="tt-khung"),
        _chon_giong(),
        html.Div(id="tt-loi", style={"display": "none"}), html.Div(id="tt-loi-hien", style={"display": "none"}), html.Div(id="tt-loi-sau", style={"display": "none"}), html.Div(id="tt-loi-tat-ca", style={"display": "none"}), dcc.Store(id="tt-d3"),
    ], className="tt-trang")


# ------------------------------------------------------------------ callback
def cb_tao(_n, _enter, yeu_cau):
    """Hiểu yêu cầu (`thuyet_trinh_yeu_cau`), dựng slide chi nhánh hoặc một phòng và hiện ngay (vài giây); lời nói do `cb_viet_loi` viết tiếp ở lượt sau.
    Báo lại cách app đã hiểu yêu cầu để người dùng sửa nếu hiểu sai."""
    if not _cho_phep() or not (ctx.triggered and ctx.triggered[0]["value"]):
        raise PreventUpdate
    try:
        y = yc.phan_tich(yeu_cau or "", metrics.cac_ngay_co_du_lieu(), list(phong_order()))
        bai = tt.dung_bai(current_user, y["ngay"], y["phong"])
    except ValueError as e:
        return no_update, no_update, no_update, alert(str(e), "bad"), no_update
    except Exception as e:                                   # lỗi nguồn dữ liệu không được làm trang đứng
        return no_update, no_update, no_update, alert(f"Chưa dựng được bài thuyết trình ({type(e).__name__}). Xem lại dữ liệu rồi thử lại.", "bad"), no_update
    bai["yeu_cau"], bai["ghi_chu"], bai["cho_loi"] = (yeu_cau or "").strip()[:300], y["ghi_chu"], True
    tin = [html.Div(y["ghi_chu"]), html.Div(f"Đã dựng {len(bai['slides'])} slide, xem trước được ngay. Fox đang viết lời thuyết trình…")]
    return bai, 0, [], alert(tin, "ok"), f"{bai['tao_luc']}|{_n}|{_enter}"


def cb_viet_loi(ma, bai):
    """Lượt hai: nhờ AI viết lời nói cho bài vừa dựng. Lỗi gì cũng phải trả bài về (giữ lời mẫu), không để trang kẹt ở trạng thái đang viết."""
    if not _cho_phep() or not ma or not bai or not bai.get("cho_loi"):
        raise PreventUpdate
    try:
        ai.viet_loi(current_user, bai)
    except Exception as e:
        bai["dung_ai"], bai["ly_do_luat"] = False, f"lỗi khi viết lời ({type(e).__name__})"
    bai["cho_loi"] = False
    _ghi("thuyet_trinh", f"phong={bai.get('phong') or 'all'} ngay={bai['ngay']} slide={len(bai['slides'])} ai={bai['dung_ai']} yc={bai.get('yeu_cau', '')[:100]}")
    du = bai["dung_ai"] and not bai["ly_do_luat"]
    tin = [html.Div(bai.get("ghi_chu", "")), html.Div(f"Đã dựng {len(bai['slides'])} slide. " + ("Lời nói do AI viết." if du else f"Đang dùng lời nói mẫu một phần hoặc toàn bộ. Lý do: {bai['ly_do_luat']}"))]
    return bai, alert(tin, "ok" if du else "warn")


def cb_chuyen(_lui, _tiep, nhay, i, bai):
    if not _cho_phep() or not bai:
        raise PreventUpdate
    n = len(bai["slides"])
    if ctx.triggered_id == "tt-nhay":
        try:
            moi = int(str(nhay).split(":")[0]) - 1
        except ValueError:
            raise PreventUpdate
    elif ctx.triggered_id in ("tt-lui", "tt-tiep") and ctx.triggered[0]["value"]:
        moi = (i or 0) + (1 if ctx.triggered_id == "tt-tiep" else -1)
    else:
        raise PreventUpdate
    moi = max(0, min(n - 1, moi))
    if moi == (i or 0):
        raise PreventUpdate
    return moi


def cb_ve(bai, i):
    if not _cho_phep() or not bai:
        raise PreventUpdate
    n, i = len(bai["slides"]), max(0, min(int(i or 0), len(bai["slides"]) - 1))
    s = bai["slides"][i]
    if bai.get("cho_loi"):                                                         # chưa có lời: không đưa lời mẫu ra để khỏi đọc / tạo giọng thừa
        return ve_slide(s, i, n, bai), "", "", "", i == 0, i >= n - 1
    sau = tt.cho_giong(bai["slides"][i + 1]["loi_noi"]) if i + 1 < n else ""       # trình duyệt xin sẵn giọng đọc của slide kế tiếp
    return ve_slide(s, i, n, bai), tt.cho_giong(s["loi_noi"]), s["loi_noi"], sau, i == 0, i >= n - 1


def cb_loi_tat_ca(bai):
    """Lời đọc của MỌI slide (đã chuẩn hoá cho giọng đọc) để trình duyệt tạo sẵn giọng cho cả bài trước khi thuyết trình."""
    if not _cho_phep() or not bai:
        raise PreventUpdate
    return json.dumps([] if bai.get("cho_loi") else [tt.cho_giong(s["loi_noi"]) for s in bai["slides"]], ensure_ascii=False)


def cb_hoi(_n, _enter, cau, bai, i, lich_su):
    """Trả lời câu hỏi về slide đang xem; có slide bổ sung thì chèn ngay sau slide đó và chuyển tới, trình duyệt đọc câu trả lời trên slide mới."""
    if not _cho_phep() or not bai or bai.get("cho_loi") or not (cau or "").strip():
        raise PreventUpdate
    i = max(0, min(int(i or 0), len(bai["slides"]) - 1))
    lich_su = list(lich_su or [])
    nhan, moi = bai["slides"][i]["tieu_de"], None
    try:
        tra_loi, moi = hd.hoi(current_user, bai, i, cau, [{"role": m["role"], "content": m["content"]} for m in lich_su])
        _ghi("thuyet_trinh_hoi", f"slide={bai['slides'][i]['id']} {cau.strip()[:150]}")
    except tro_ly.LoiAI as e:
        tra_loi = str(e)
    except Exception as e:
        tra_loi = f"Chưa trả lời được ({type(e).__name__}). Bạn hỏi lại giúp mình nhé."
    lich_su += [{"role": "user", "content": cau.strip()[:500], "slide": nhan}, {"role": "assistant", "content": tra_loi, "slide": nhan}]
    doc = {"n": len(lich_su), "text": tt.cho_giong(tra_loi), "hien": tra_loi, "slide": bool(moi)}
    if moi:
        bai["slides"].insert(i + 1, moi)
    return lich_su[-2 * TOI_DA_LICH_SU:], "", doc, bai if moi else no_update, i + 1 if moi else no_update


def cb_khoa(_gc_luu, _gc_xoa, _gm_luu, _gm_xoa, gc_khoa, gm_khoa):
    """Lưu / xoá mã Google Cloud (chính) hoặc Gemini (phụ): mã hoá, chỉ ở máy chủ. Lưu xong báo ngay mã có dùng được không rồi dựng lại bảng giọng."""
    if not _cho_phep() or not ctx.triggered or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    nut, nguoi = ctx.triggered_id, current_user.username
    if nut == "tt-gc-xoa":
        gc.luu_khoa(None, nguoi)
        tin = alert("Đã xoá mã Google Cloud.", "ok")
    elif nut == "tt-gm-xoa":
        giong_ai.luu_khoa(None, nguoi)
        tin = alert("Đã xoá mã Gemini.", "ok")
    elif nut == "tt-gc-luu":
        k = (gc_khoa or "").strip()
        if len(k) < 20 or " " in k:
            return (no_update, no_update, no_update, alert("Mã Google Cloud thường dài khoảng 40 ký tự. Kiểm tra lại mã rồi dán lại.", "bad"), no_update)
        gc.luu_khoa(k, nguoi)
        so = len(gc.danh_sach_giong(k))
        tin = alert(f"Đã lưu mã Google Cloud, lấy được {so} giọng tiếng Việt. Bấm Nghe thử ở các giọng bên trên.", "ok") if so else \
            alert("Đã lưu mã nhưng chưa lấy được danh sách giọng. Kiểm tra đã bật Cloud Text-to-Speech API, bật thanh toán cho dự án và mã không bị giới hạn sai dịch vụ.", "warn")
    else:
        k = (gm_khoa or "").strip()
        if len(k) < 20 or " " in k:
            return (no_update, no_update, no_update, alert("Mã Gemini thường dài khoảng 40 ký tự. Kiểm tra lại mã rồi dán lại.", "bad"), no_update)
        giong_ai.luu_khoa(k, nguoi)
        try:
            giong_ai.doc(current_user, "Xin chào, em là Fox.", giong_ai.MAC_DINH)
            tin = alert("Đã lưu mã Gemini và thử tạo giọng thành công.", "ok")
        except tro_ly.LoiAI as e:
            tin = alert(f"Đã lưu mã nhưng chưa tạo được giọng: {e}", "warn")
    phan, mac = _noi_dung_giong()
    return phan, mac, _trang_thai_ma(), tin, ""


def _ghi(hanh_dong: str, chi_tiet: str) -> None:
    try:
        from app.auth import ghi_log
        ghi_log(hanh_dong, chi_tiet[:200])
    except Exception:                                         # nhật ký lỗi không được làm hỏng bài thuyết trình
        pass


def register(app):
    """Callback nào cũng kiểm `duoc_thuyet_trinh` ở máy chủ (`callback_can_quyen`). Phần đọc to và nghe giọng nói chạy ở trình duyệt (`assets/thuyet_trinh.js`)."""
    cb = callback_can_quyen(app, QUYEN)
    cb(Output("tt-bai", "data"), Output("tt-i", "data"), Output("tt-hoi-thoai", "data"), Output("tt-thongbao", "children"), Output("tt-cho-loi", "data"), Input("tt-tao", "n_clicks"),
       Input("tt-yeu-cau", "n_submit"), State("tt-yeu-cau", "value"), prevent_initial_call=True,
       running=[(Output("tt-tao", "disabled"), True, False), (Output("tt-phat", "disabled"), True, False)])(cb_tao)
    cb(Output("tt-bai", "data", allow_duplicate=True), Output("tt-thongbao", "children", allow_duplicate=True), Input("tt-cho-loi", "data"), State("tt-bai", "data"), prevent_initial_call=True,
       running=[(Output("tt-tao", "disabled"), True, False), (Output("tt-hoi", "disabled"), True, False), (Output("tt-phat", "disabled"), True, False)])(cb_viet_loi)
    cb(Output("tt-i", "data", allow_duplicate=True), Input("tt-lui", "n_clicks"), Input("tt-tiep", "n_clicks"), Input("tt-nhay", "value"), State("tt-i", "data"), State("tt-bai", "data"),
       prevent_initial_call=True)(cb_chuyen)
    cb(Output("tt-slide", "children"), Output("tt-loi", "children"), Output("tt-loi-hien", "children"), Output("tt-loi-sau", "children"), Output("tt-lui", "disabled"), Output("tt-tiep", "disabled"), Input("tt-bai", "data"),
       Input("tt-i", "data"))(cb_ve)
    cb(Output("tt-hoi-thoai", "data", allow_duplicate=True), Output("tt-cau-hoi", "value"), Output("tt-tra-loi", "data"), Output("tt-bai", "data", allow_duplicate=True),
       Output("tt-i", "data", allow_duplicate=True), Input("tt-hoi", "n_clicks"), Input("tt-cau-hoi", "n_submit"),
       State("tt-cau-hoi", "value"), State("tt-bai", "data"), State("tt-i", "data"), State("tt-hoi-thoai", "data"), prevent_initial_call=True,
       running=[(Output("tt-hoi", "disabled"), True, False)])(cb_hoi)
    cb(Output("tt-hoi-thoai-hien", "children"), Input("tt-hoi-thoai", "data"))(lambda ls: _bong(ls or []))
    cb(Output("tt-giong-ds", "children"), Output("tt-giong-ds", "data-mac-dinh"), Output("tt-gm-tt", "children"), Output("tt-gm-msg", "children"), Output("tt-gm-key", "value"),
       Input("tt-gc-luu", "n_clicks"), Input("tt-gc-xoa", "n_clicks"), Input("tt-gm-luu", "n_clicks"), Input("tt-gm-xoa", "n_clicks"), State("tt-gc-key", "value"), State("tt-gm-key", "value"),
       prevent_initial_call=True)(cb_khoa)
    cb(Output("tt-loi-tat-ca", "children"), Input("tt-bai", "data"))(cb_loi_tat_ca)
    clientside_callback(ClientsideFunction(namespace="tt", function_name="chuanBi"), Output("tt-d3", "data"), Input("tt-loi-tat-ca", "children"))
    clientside_callback(ClientsideFunction(namespace="tt", function_name="noiSlide"), Output("tt-d1", "data"), Input("tt-loi", "children"))
    clientside_callback(ClientsideFunction(namespace="tt", function_name="noiTraLoi"), Output("tt-d2", "data"), Input("tt-tra-loi", "data"))
