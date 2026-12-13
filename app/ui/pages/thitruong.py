"""Trang "Đi thị trường" (`/dithitruong`): BGĐ và trưởng phòng bán hàng DNG (khi BGĐ bật mở). Tab Đăng ký buổi đi ở đây; Theo dõi, Link cho sale, Cài đặt ở
`thitruong_theo_doi.py`; Nhật ký thị trường ở `thitruong_nhat_ky.py` + `thitruong_nk_form.py`, Đối thủ & khách hàng (cộng từ nhật ký) ở `thitruong_doi_thu.py`; Tổng quan (bản đồ theo POP) ở `thitruong_tong_quan.py`; Phường / xã, Phân tích POP, So sánh khu vực ở `thitruong_dia_ban.py`; Đội AI thị trường gồm `thitruong_doi_ai.py` (đội AI), `thitruong_de_xuat.py` (đề xuất theo luật) và `thitruong_tu_van.py`; Nguồn dữ liệu (nạp file Kỹ thuật, port) ở `thitruong_nguon.py`. Bản đồ do `assets/thi_truong.js` vẽ (Leaflet + nền OpenStreetMap, chỉ tải khi mở trang). Mọi kiểm tra quyền và luật nằm ở `app/thi_truong/`."""
from __future__ import annotations

from datetime import date, timedelta

from dash import ALL, ClientsideFunction, Input, Output, State, clientside_callback, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.phan_tich import ten_xa
from app.thi_truong import buoi, cai_dat, danh_muc, luat, o_luoi, quyen
from app.thoi_gian import gio_viet_nam
from app.ui.components import alert, callback_can_quyen, card, field

QUYEN = "duoc_di_thi_truong"
HIEU_LUC = {"giu": ("Đang giữ chỗ", "info"), "cho_duyet": ("Chờ Ban Giám đốc duyệt", "warn"), "tu_choi": ("Bị từ chối", "bad"),
            "tu_nha": ("Đã tự nhả (không ghi điểm)", ""), "da_di": ("Đã đi", "good")}
TEN_MAU = {"do": "đỏ", "vang": "vàng"}


def topbar():
    return [html.Div([html.H1("Đi thị trường"), html.Div("Chọn POP đáng đi, xem hồ sơ và việc cần làm, rồi đăng ký và ghi nhật ký", className="sub")])]


def hom_nay() -> date:
    return gio_viet_nam().date()


def _ngay_chon(ch: dict) -> list[dict]:
    nay = hom_nay()
    ten = {0: "Hôm nay", 1: "Ngày mai"}
    return [{"label": f"{ten.get(i, 'Ngày')} {nay + timedelta(days=i):%d/%m}", "value": (nay + timedelta(days=i)).isoformat()} for i in range(ch["dang_ky_truoc_ngay"] + 1)]


def _che_do(ch: dict) -> html.Div:
    if not ch["mo"]:
        return alert("Mục này CHƯA MỞ cho trưởng phòng và sale: chỉ Ban Giám đốc thấy, link sale chưa ghi được điểm. Bật ở Thiết lập → Cài đặt.", "warn")
    if not ch["chan"]:
        return alert("Giai đoạn GHI NHẬN: ô đỏ / vàng chỉ cảnh báo, chưa chặn.", "info")
    return alert(f"Đang CHẶN: ô đỏ (phòng khác đi trong {ch['ngay_do']} ngày hoặc đang giữ) phải được Ban Giám đốc duyệt; ô vàng phải ghi lý do.", "info")


def _chu_giai() -> html.Div:
    muc = (("dtt-m-do", "Đỏ: phòng khác vừa đi hoặc đang giữ"), ("dtt-m-vang", "Vàng: phòng khác đi cách đây ít lâu"), ("dtt-m-minh", "Phòng mình đã đi gần đây"),
           ("dtt-m-chon", "Đang chọn"), ("dtt-m-khu", "Khu đã thêm vào buổi"))
    return html.Div([html.Span([html.I(className=lop), chu]) for lop, chu in muc], className="dtt-chu-giai")


def _form_dang_ky(ch: dict) -> html.Div:
    from app.thi_truong import dia_ban as db_tt
    from app.thi_truong import ho_so_pop as hs_tt
    phong = quyen.phong_cua(current_user)
    den = db_tt.ngay_cuoi(hom_nay())
    ds_pop = [{"label": p, "value": p} for p in (hs_tt.ds_pop(den) if den else [])]
    return html.Div([
        field("Ngày đi", dcc.Dropdown(id="dtt-ngay", options=_ngay_chon(ch), value=hom_nay().isoformat(), clearable=False)),
        field("Phòng", dcc.Dropdown(id="dtt-phong", options=phong, value=phong[0] if phong else None, clearable=False)),
        field("Sale đi trong buổi", dcc.Dropdown(id="dtt-sale", options=[], value=[], multi=True, placeholder="Chọn người đi")),
        html.H4("Đăng ký nhanh theo Mã POP"),
        field("Mã POP", dcc.Dropdown(id="dtt-dk-pop", options=ds_pop, placeholder="Chọn mã POP, vd DNGP133")),
        html.Div(id="dtt-dk-pop-tt", style={"marginBottom": "8px"}),
        field("Tuyến đường / chung cư cụ thể", dcc.Input(id="dtt-dk-tuyen", type="text", className="inp", maxLength=80, placeholder="vd: đường Lê Đình Lý đoạn 1, chung cư Monarchy")),
        field("Lý do (bắt buộc nếu POP đỏ hoặc vàng)", dcc.Input(id="dtt-lydo", type="text", className="inp", maxLength=300)),
        html.Button("Đăng ký đi POP này", id="dtt-dk-pop-luu", n_clicks=0, className="btn primary dtt-rong", style={"marginBottom": "10px"}),
        html.Div(id="dtt-tb"),
        html.Details([
            html.Summary("Hoặc tự chấm ô trên bản đồ (nâng cao)", style={"cursor": "pointer", "fontSize": "12.5px", "color": "#475467", "marginBottom": "8px"}),
            html.Div(field("Chiến dịch chi nhánh (bỏ trống nếu là buổi thường)", dcc.Input(id="dtt-cd", type="text", className="inp", maxLength=80, value="")),
                     style={} if quyen.la_bgd(current_user) else {"display": "none"}),
            field("Loại", dcc.RadioItems(id="dtt-loai", options=[{"label": " Tuyến đường / cụm tổ (chọn ô)", "value": "khu"}, {"label": " Chung cư (chấm 1 điểm)", "value": "chung_cu"}],
                                         value="khu", className="dtt-radio")),
            field("Tên khu", dcc.Input(id="dtt-ten", type="text", className="inp", maxLength=120, placeholder="vd: đường Lê Đình Lý đoạn 1")),
            field("Phường / xã", dcc.Dropdown(id="dtt-phuong", options=[{"label": p["nhan"], "value": p["gia_tri"]} for p in danh_muc.ds_phuong()], placeholder="Chọn phường")),
            html.Div(id="dtt-chon-tt", className="dtt-chon-tt"),
            html.Div([html.Button("Thêm khu vào buổi", id="dtt-them", n_clicks=0, className="btn"), html.Button("Bỏ chọn", id="dtt-bo-chon", n_clicks=0, className="btn")], className="dtt-hang"),
            html.Div(id="dtt-ds-khu"),
            html.Button("Đăng ký buổi đi (theo ô)", id="dtt-dang-ky", n_clicks=0, className="btn primary dtt-rong"),
        ]),
    ], className="dtt-form")


def _nhom_tab(bgd: bool) -> list[tuple[str, str, list[tuple[str, str]]]]:
    """Menu nhỏ theo đúng trình tự công việc: [(bước, câu hỏi của bước, [(tab, nhãn)])]."""
    ra = [("Bản đồ toàn cảnh", "Đi đâu, vì sao, làm gì?", [("cp", "Bản đồ toàn cảnh"), ("xh", "Tra cứu số liệu POP"), ("kn", "Kho trí nhớ AI")]),
          ("Đi thực địa", "Đăng ký, đi, ghi nhật ký", [("dk", "Đăng ký buổi đi"), ("nk", "Nhật ký"), ("td", "Theo dõi"), ("link", "Link cho sale")]),
          ("Số liệu thêm", "Bản đồ phường, so sánh khu vực", [("tq", "Bản đồ phường"), ("px", "Phường / xã"), ("pop", "Phân tích POP"), ("ss", "So sánh khu vực"), ("dt", "Đối thủ & khách hàng")])]
    if bgd:
        ra.append(("Thiết lập", "Nạp dữ liệu, Đội AI", [("nd", "Nguồn dữ liệu"), ("cd", "Cài đặt"), ("tv", "Đội AI thị trường"), ("so", "Trí nhớ đội AI")]))
    return ra


def _tab(bgd: bool) -> list[tuple[str, str]]:
    return [t for _, _, ds in _nhom_tab(bgd) for t in ds]


def _thanh_tab(bgd: bool, mo_dau: str) -> html.Div:
    """Hàng trên là các bước, hàng dưới là tab của bước đang mở. Chỉ một `dcc.Tabs` (một giá trị `dtt-tab`); tab ngoài bước được CSS ẩn theo lớp `nhom-i`,
    nên nơi nào đổi `dtt-tab` thì bước tự theo (`assets/thi_truong.js`)."""
    nhom = _nhom_tab(bgd)
    dang = next(i for i, (_, _, ds) in enumerate(nhom) if mo_dau in dict(ds))
    nut = [html.Button([html.Span("⚙" if i == 3 else str(i + 1), className="dtt-buoc-so"), html.Span([html.B(ten), html.Small(hoi)], className="dtt-buoc-chu")],
                       id={"type": "dtt-buoc", "i": i}, n_clicks=0, type="button", className="dtt-buoc" + (" thiet-lap" if i == 3 else "") + (" active" if i == dang else ""))
           for i, (ten, hoi, _) in enumerate(nhom)]
    tabs = [dcc.Tab(label=nhan, value=v, className=f"seg-item dtt-n{i}", selected_className=f"seg-item active dtt-n{i}") for i, (_, _, ds) in enumerate(nhom) for v, nhan in ds]
    return html.Div([html.Div(nut, className="dtt-buoc-hang"), dcc.Tabs(id="dtt-tab", value=mo_dau, className="seg dtt-tabs", mobile_breakpoint=0, children=tabs),
                     dcc.Store(id="dtt-nhom", data=[[v for v, _ in ds] for _, _, ds in nhom]), dcc.Store(id="dtt-ve4")], id="dtt-nav", className=f"dtt-nav nhom-{dang}")


def layout():
    from app.thi_truong import dia_ban
    from app.ui.pages import thitruong_chon, thitruong_de_xuat, thitruong_dia_ban, thitruong_doi_ai, thitruong_doi_so, thitruong_doi_thu, thitruong_nguon, thitruong_nhat_ky, thitruong_toan_canh, thitruong_tong_quan, thitruong_tri_nho, thitruong_tu_van
    from app.ui.pages import thitruong_theo_doi as td
    ch = cai_dat.doc()
    bgd = quyen.la_bgd(current_user)
    an = {"display": "none"}
    den = dia_ban.ngay_cuoi(hom_nay())
    thang = dia_ban.cac_thang(dia_ban.doc(den)) if den else []
    return html.Div([
        dcc.Store(id="dtt-chon", data={"o": [], "diem": None}), dcc.Store(id="dtt-khu", data=[]), dcc.Store(id="dtt-bd"), dcc.Store(id="dtt-moi", data=0), dcc.Store(id="dtt-ve1"),
        html.Div(_che_do(ch), id="dtt-che-do"),
        thitruong_nhat_ky.nhac_cho_truong_phong(),
        _thanh_tab(bgd, "cp"),
        thitruong_chon.vung(),
        thitruong_toan_canh.vung_xep_hang(),
        *thitruong_tong_quan.vung(thang), *thitruong_dia_ban.vung(thang), *thitruong_doi_thu.vung(), *thitruong_nhat_ky.vung(),
        thitruong_doi_ai.vung(), thitruong_doi_so.vung(), thitruong_tri_nho.vung(), thitruong_de_xuat.vung(), thitruong_tu_van.vung(), thitruong_nguon.vung(),
        html.Div([card(_form_dang_ky(ch), title="Đăng ký"),
                  card([_chu_giai(), html.Div(id="dtt-map-dk", className="dtt-map", **{"data-luoi-vi": str(o_luoi.BUOC_VI), "data-luoi-kinh": str(o_luoi.BUOC_KINH), "data-ban-kinh-cc": str(ch["ban_kinh_chung_cu"])})], title="Bản đồ chọn khu")],
                 id="dtt-vung-dk", className="dtt-hai-cot", style=an),
        html.Div(card(html.Div(id="dtt-ds-buoi"), title="Các buổi trong ngày đã chọn", desc="Gồm buổi của mọi phòng DNG, để biết khu nào đã có đội giữ."), id="dtt-vung-ds", style=an),
        *td.vung(ch),
    ], className="dtt-trang")


# ------------------------------------------------------------------ dựng phần hiển thị
def _khu_tam(chon: dict | None, loai: str) -> dict | None:
    """Khu đang chọn trên bản đồ (chưa thêm) ở dạng `luat` hiểu được."""
    chon = chon or {}
    o = [x for x in chon.get("o") or [] if o_luoi.o_hop_le(x)]
    if loai == "chung_cu":
        d = chon.get("diem")
        return {"ten": "", "loai": "chung_cu", "o": {o_luoi.o_cua(*d)}, "lat": d[0], "lon": d[1]} if d else None
    return {"ten": "", "loai": "khu", "o": set(o), "lat": None, "lon": None} if o else None


def tom_tat_chon(chon: dict | None, loai: str, phong: str, ngay: str, chien_dich: str) -> list:
    khu = _khu_tam(chon, loai)
    if khu is None or not phong or not ngay:
        return [html.Span("Chưa chọn chỗ nào trên bản đồ.", className="desc")]
    mau = buoi.xet_mau([khu], phong, date.fromisoformat(ngay), (chien_dich or "").strip(), gio_viet_nam())
    so = {m: sum(1 for x in mau if x["mau"] == m) for m in ("do", "vang")}
    dau = f"Đã chấm vị trí chung cư (tính điểm trong {cai_dat.doc()['ban_kinh_chung_cu']} m quanh chỗ chấm)" if loai == "chung_cu" else f"Đang chọn {len(khu['o'])} ô"
    ra = [html.B(dau + (f": {so['do']} đỏ, {so['vang']} vàng" if so["do"] or so["vang"] else ": không trùng phòng khác"))]
    ly_do = sorted({f"{TEN_MAU[m['mau']].capitalize()}: {m['ly_do']}" for m in mau if m["mau"] in TEN_MAU} | {m["nhac"] for m in mau if m["nhac"]})
    return ra + [html.Div(x, className="dtt-ly-do") for x in ly_do[:6]]


def ve_ds_khu(khus: list[dict]) -> list:
    return [html.Div([html.Span(f"{k['ten']} · {ten_xa(k['phuong'])} · " + ("chung cư" if k["loai"] == "chung_cu" else f"{len(k['o'])} ô")),
                      html.Button("✕", id={"type": "dtt-xoa-khu", "i": i}, n_clicks=0, className="dtt-x", title="Bỏ khu này")], className="dtt-khu-dong") for i, k in enumerate(khus or [])]


def _nut_buoi(b: dict, cua_toi: set, bgd: bool) -> list:
    nut = []
    if b["phong"] in cua_toi and not b["so_diem"]:
        nut.append(html.Button("Huỷ buổi", id={"type": "dtt-huy", "id": b["id"]}, n_clicks=0, className="btn nho"))
    if bgd:
        for k in b["khu"]:
            if k["hieu_luc"] == "cho_duyet":
                nut += [html.Button(f"Duyệt “{k['ten']}”", id={"type": "dtt-duyet", "id": k["id"], "ok": 1}, n_clicks=0, className="btn nho primary"),
                        html.Button("Từ chối", id={"type": "dtt-duyet", "id": k["id"], "ok": 0}, n_clicks=0, className="btn nho")]
    return nut


def ve_ds_buoi(ngay: str) -> list:
    """Danh sách buổi của ngày; trưởng phòng chỉ thấy tên sale của phòng mình."""
    if not ngay:
        return []
    cua_toi, bgd = set(quyen.phong_cua(current_user)), quyen.la_bgd(current_user)
    ds = buoi.ds_buoi(date.fromisoformat(ngay), date.fromisoformat(ngay), gio_viet_nam())
    if not ds:
        return [html.Div("Ngày này chưa có phòng nào đăng ký.", className="desc")]
    ra = []
    for b in ds:
        khu = [html.Div([html.Span(f"{k['ten']} · {ten_xa(k['phuong'])} · " + ("chung cư" if k["loai"] == "chung_cu" else f"{len(k['o'])} ô")),
                         html.Span(HIEU_LUC[k["hieu_luc"]][0] + (f" {k['o_da_di']} ô" if k["hieu_luc"] == "da_di" and k["loai"] != "chung_cu" else ""), className=f"badge {HIEU_LUC[k['hieu_luc']][1]}".strip()),
                         html.Div(f"Lý do: {k['ly_do']}", className="dtt-ly-do") if k["ly_do"] and (bgd or b["phong"] in cua_toi) else None], className="dtt-khu-dong")
               for k in b["khu"]]
        nguoi = ", ".join(t["ho_ten"] for t in b["thanh_vien"]) if b["phong"] in cua_toi else f"{len(b['thanh_vien'])} sale"
        ra.append(html.Div([html.Div([html.B(b["phong"]), html.Span(f" · chiến dịch {b['chien_dich']}" if b["chien_dich"] else ""), html.Span(f" · {b['so_diem']} điểm đã ghi", className="desc")]),
                            html.Div(nguoi, className="desc"), *khu, html.Div(_nut_buoi(b, cua_toi, bgd), className="dtt-hang")], className="dtt-buoi"))
    return ra


def du_lieu_ban_do(ngay: str, phong: str, chien_dich: str, khus: list[dict], _moi=None) -> dict:
    if not ngay or not phong or phong not in quyen.phong_cua(current_user):
        return {"o": [], "khu": []}
    bc = luat.BoiCanh(date.fromisoformat(ngay), gio_viet_nam())
    return {"o": bc.ban_do(phong, (chien_dich or "").strip()), "khu": [{"ten": k["ten"], "loai": k["loai"], "o": list(k["o"]), "lat": k.get("lat"), "lon": k.get("lon")} for k in khus or []]}


# ------------------------------------------------------------------ callback đăng ký
def cb_sale(phong, ngay):
    if not phong or phong not in quyen.phong_cua(current_user) or not ngay:
        return [], []
    return [{"label": x["ho_ten"], "value": x["acc_norm"]} for x in danh_muc.ds_sale(phong, date.fromisoformat(ngay))], []


def cb_khu(_them, _xoa, khus, chon, loai, ten, phuong, lydo):
    """Thêm khu đang chọn vào buổi, hoặc bỏ một khu đã thêm. Trả (danh sách khu, lựa chọn bản đồ, ô tên, ô lý do, thông báo)."""
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    khus = list(khus or [])
    if isinstance(ctx.triggered_id, dict):
        i = ctx.triggered_id["i"]
        return [k for j, k in enumerate(khus) if j != i], no_update, no_update, no_update, None
    khu = _khu_tam(chon, loai)
    ten = " ".join((ten or "").split())
    thieu = "Chọn ô (hoặc chấm vị trí chung cư) trên bản đồ trước." if khu is None else "Điền tên khu." if not ten else "Chọn phường / xã của khu." if not phuong else ""
    if thieu:
        return no_update, no_update, no_update, no_update, alert(thieu, "bad")
    khus.append({"ten": ten, "phuong": phuong, "loai": loai, "o": sorted(khu["o"]), "lat": khu["lat"], "lon": khu["lon"], "ly_do": (lydo or "").strip()})
    return khus, {"o": [], "diem": None}, "", "", None


def cb_dang_ky(n, phong, ngay, sale, chien_dich, khus):
    """Gửi đăng ký. Trả (thông báo, danh sách khu, lần làm mới)."""
    if not n:
        raise PreventUpdate
    try:
        kq = buoi.tao_buoi(current_user, phong, date.fromisoformat(ngay), sale or [], khus or [], gio_viet_nam(), chien_dich or "")
    except buoi.LoiDangKy as e:
        return alert(str(e), "bad"), no_update, no_update
    except (TypeError, ValueError):
        return alert("Thiếu thông tin đăng ký, kiểm tra lại ngày và phòng.", "bad"), no_update, no_update
    tin = [html.Div("Đã đăng ký buổi đi. Gửi link cho sale ở Đi thực địa → Link cho sale (mỗi người một link, dùng lại cho các buổi sau).")]
    if kq["cho_duyet"]:
        tin.append(html.Div(f"Chờ Ban Giám đốc duyệt: {', '.join(kq['cho_duyet'])}."))
    tin += [html.Div(c, className="dtt-ly-do") for c in kq["canh_bao"][:6]]
    return alert(tin, "warn" if kq["canh_bao"] else "ok"), [], n


def cb_dk_pop_tt(pop, phong, ngay):
    if not pop or not phong or not ngay:
        return None
    kq = buoi.kiem_tra_trung_pop(pop, phong, date.fromisoformat(ngay), gio_viet_nam())
    loai = {"do": "bad", "vang": "warn"}.get(kq["muc"], "ok")
    return alert(kq["ly_do"], loai)


def cb_dk_pop_luu(n, phong, ngay, pop, tuyen, sale, lydo):
    if not n:
        raise PreventUpdate
    try:
        kq = buoi.dang_ky_pop_nhanh(current_user, phong, date.fromisoformat(ngay), pop, tuyen or "", sale or [], lydo or "", gio_viet_nam())
    except buoi.LoiDangKy as e:
        return alert(str(e), "bad"), no_update, no_update
    except (TypeError, ValueError):
        return alert("Thiếu thông tin đăng ký, kiểm tra lại ngày và phòng.", "bad"), no_update, no_update
    tin = [html.Div(f"Đã đăng ký {pop}. Sau khi đi về, vào Nhật ký để điền kết quả buổi đi.")]
    if kq["cho_duyet"]:
        tin.append(html.Div(f"Đang chờ Ban Giám đốc duyệt (trùng dưới 10 ngày): {', '.join(kq['cho_duyet'])}."))
    elif kq["canh_bao"]:
        tin.append(html.Div(kq["canh_bao"][0], className="dtt-ly-do"))
    return alert(tin, "warn" if kq["canh_bao"] else "ok"), "", n


def cb_huy_duyet(_huy, _duyet, moi):
    """Huỷ buổi / duyệt khu từ danh sách. Trả (thông báo, lần làm mới)."""
    t = ctx.triggered_id
    if not isinstance(t, dict) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    try:
        if t["type"] == "dtt-huy":
            buoi.huy_buoi(current_user, t["id"], gio_viet_nam())
            tin = "Đã huỷ buổi."
        else:
            buoi.duyet_khu(current_user, t["id"], bool(t["ok"]), gio_viet_nam())
            tin = "Đã duyệt khu." if t["ok"] else "Đã từ chối khu."
    except buoi.LoiDangKy as e:
        return alert(str(e), "bad"), no_update
    return alert(tin, "ok"), (moi or 0) + 1000


def register(app):
    """Mọi callback kiểm quyền ở máy chủ (`callback_can_quyen`); quyền theo PHÒNG kiểm thêm trong `app/thi_truong/`."""
    cb = callback_can_quyen(app, QUYEN)
    cb(Output("dtt-sale", "options"), Output("dtt-sale", "value"), Input("dtt-phong", "value"), Input("dtt-ngay", "value"))(cb_sale)
    cb(Output("dtt-bd", "data"), Input("dtt-ngay", "value"), Input("dtt-phong", "value"), Input("dtt-cd", "value"), Input("dtt-khu", "data"), Input("dtt-moi", "data"))(du_lieu_ban_do)
    cb(Output("dtt-chon-tt", "children"), Input("dtt-chon", "data"), Input("dtt-loai", "value"), Input("dtt-phong", "value"), Input("dtt-ngay", "value"), State("dtt-cd", "value"))(tom_tat_chon)
    cb(Output("dtt-khu", "data"), Output("dtt-chon", "data"), Output("dtt-ten", "value"), Output("dtt-lydo", "value"), Output("dtt-tb", "children"),
       Input("dtt-them", "n_clicks"), Input({"type": "dtt-xoa-khu", "i": ALL}, "n_clicks"),
       State("dtt-khu", "data"), State("dtt-chon", "data"), State("dtt-loai", "value"), State("dtt-ten", "value"), State("dtt-phuong", "value"), State("dtt-lydo", "value"), prevent_initial_call=True)(cb_khu)
    cb(Output("dtt-chon", "data", allow_duplicate=True), Input("dtt-bo-chon", "n_clicks"), Input("dtt-loai", "value"), prevent_initial_call=True)(lambda _n, _l: {"o": [], "diem": None})
    cb(Output("dtt-ds-khu", "children"), Input("dtt-khu", "data"))(ve_ds_khu)
    cb(Output("dtt-tb", "children", allow_duplicate=True), Output("dtt-khu", "data", allow_duplicate=True), Output("dtt-moi", "data"), Input("dtt-dang-ky", "n_clicks"),
       State("dtt-phong", "value"), State("dtt-ngay", "value"), State("dtt-sale", "value"), State("dtt-cd", "value"), State("dtt-khu", "data"), prevent_initial_call=True,
       running=[(Output("dtt-dang-ky", "disabled"), True, False)])(cb_dang_ky)
    cb(Output("dtt-dk-pop-tt", "children"), Input("dtt-dk-pop", "value"), Input("dtt-phong", "value"), Input("dtt-ngay", "value"))(cb_dk_pop_tt)
    cb(Output("dtt-tb", "children", allow_duplicate=True), Output("dtt-dk-tuyen", "value"), Output("dtt-moi", "data", allow_duplicate=True),
       Input("dtt-dk-pop-luu", "n_clicks"), State("dtt-phong", "value"), State("dtt-ngay", "value"),
       State("dtt-dk-pop", "value"), State("dtt-dk-tuyen", "value"), State("dtt-sale", "value"), State("dtt-lydo", "value"),
       prevent_initial_call=True, running=[(Output("dtt-dk-pop-luu", "disabled"), True, False)])(cb_dk_pop_luu)
    cb(Output("dtt-ds-buoi", "children"), Input("dtt-ngay", "value"), Input("dtt-moi", "data"))(lambda ngay, _m: ve_ds_buoi(ngay))
    cb(Output("dtt-tb", "children", allow_duplicate=True), Output("dtt-moi", "data", allow_duplicate=True), Input({"type": "dtt-huy", "id": ALL}, "n_clicks"),
       Input({"type": "dtt-duyet", "id": ALL, "ok": ALL}, "n_clicks"), State("dtt-moi", "data"), prevent_initial_call=True)(cb_huy_duyet)
    clientside_callback(ClientsideFunction(namespace="dtt", function_name="toBuoc"), Output("dtt-ve4", "data"), Input("dtt-tab", "value"), State("dtt-nhom", "data"))
    clientside_callback(ClientsideFunction(namespace="dtt", function_name="chonBuoc"), Output("dtt-tab", "value", allow_duplicate=True),
                        Input({"type": "dtt-buoc", "i": ALL}, "n_clicks"), State("dtt-nhom", "data"), State("dtt-tab", "value"), prevent_initial_call=True)
    clientside_callback(ClientsideFunction(namespace="dtt", function_name="veDangKy"), Output("dtt-ve1", "data"),
                        Input("dtt-bd", "data"), Input("dtt-chon", "data"), Input("dtt-loai", "value"), Input("dtt-tab", "value"))
    from app.ui.pages import thitruong_theo_doi as td
    td.register(app)
    from app.ui.pages import thitruong_chon, thitruong_de_xuat, thitruong_dia_ban, thitruong_nguon, thitruong_tong_quan, thitruong_tu_van
    thitruong_chon.register(app)
    thitruong_de_xuat.register(app)
    thitruong_tong_quan.register(app)
    thitruong_dia_ban.register(app)
    thitruong_tu_van.register(app)
    thitruong_nguon.register(app)
    from app.ui.pages import thitruong_doi_ai, thitruong_doi_so, thitruong_doi_thu, thitruong_nhat_ky, thitruong_tri_nho
    thitruong_doi_ai.register(app)
    thitruong_doi_so.register(app)
    thitruong_nhat_ky.register(app)
    thitruong_tri_nho.register(app)
    thitruong_doi_thu.register(app)
