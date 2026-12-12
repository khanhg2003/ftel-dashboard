"""Tab "Bản đồ toàn cảnh" (`cp`) & "Xếp hạng & Điều quân" (`xh`) của trang "Đi thị trường".

Màn hình chính là Bản đồ toàn cảnh kiểu Grab / Google Maps (chiếm chủ đạo bên trái, ngăn chi tiết bên phải):
- Chưa chọn POP: hiện toàn bộ POP của Đà Nẵng (`cn_quan_ly` DNG) tô màu Xanh / Vàng / Đỏ + Top 6 khu đáng đi hôm nay.
- Bấm vào 1 POP trên bản đồ (hoặc từ danh sách): ngăn phải mở chi tiết tác chiến, top hộp cáp nhiều port trống (bấm "Soi hẻm" để zoom tận hộp),
  nút "Nhận đi khu này" và "Ghi nhật ký"; bên dưới mở thêm hồ sơ đầy đủ & Trợ lý AI phân tích sâu.
Tab "Xếp hạng & Điều quân" (`xh`): Bảng xếp hạng tất cả POP DNG kèm bản đồ thu nhỏ & Đội AI chọn 5 POP.
"""
from __future__ import annotations

from dash import ALL, ClientsideFunction, Input, Output, State, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.thi_truong import ai_chon as ac
from app.thi_truong import ai_pop as ai
from app.thi_truong import dia_ban as db
from app.thi_truong import doi_di as dd
from app.thi_truong import ha_tang
from app.thi_truong import ho_so_pop as hs
from app.thi_truong import ket_luan_pop as klp
from app.thi_truong import quyen
from app.thi_truong import toan_canh as tc
from app.thi_truong import tri_nho_pop
from app.thi_truong import vi_tri_pop as vt
from app.thoi_gian import gio_viet_nam
from app.ui.components import callback_can_quyen
from app.ui.pages import thitruong_ai_pop as va
from app.ui.pages import thitruong_ho_so as ve
from app.ui.pages import thitruong_toan_canh as tc_ui

KHU = ac.KHU
CN_LOC = [{"label": "Tất cả DNG", "value": ""}, {"label": "DNG 01", "value": "DNG_01"}, {"label": "DNG 02", "value": "DNG_02"}]
MUC_LOC = [
    {"label": "Tất cả", "value": ""},
    {"label": "Nên đi ngay", "value": "uu_tien"},
    {"label": "Đi giữ khách", "value": "giu_khach"},
    {"label": "Cân nhắc", "value": "can_nhac"},
    {"label": "Tạm tránh", "value": "tam_tranh"},
]


def _phong() -> tuple[list[dict], str]:
    """(lựa chọn phòng, phòng chọn sẵn). Trưởng phòng thấy phòng mình trước; ai cũng xem được cả chi nhánh."""
    ten = db.ten_phong()
    cua = quyen.phong_cua(current_user)
    ds = [{"label": "Cả chi nhánh", "value": ""}] + [{"label": ten.get(p, p), "value": p} for p in cua]
    return ds, "" if quyen.la_bgd(current_user) else (cua[0] if cua else "")


def vung() -> html.Div:
    ds, mac_dinh = _phong()
    den = db.ngay_cuoi(gio_viet_nam().date())
    pop = [{"label": nhan, "value": p} for p, nhan in hs.ds_pop(den) if p.startswith("DNG")] if den else []
    return html.Div([
        dcc.Store(id="dtt-cp-xem"),
        dcc.Store(id="dtt-tc-soi"),
        dcc.Store(id="dtt-xh-bd"),
        html.Div([
            html.Div([html.Label("Phòng của bạn"), dcc.Dropdown(id="dtt-cp-phong", options=ds, value=mac_dinh, clearable=False)], className="cp-loc-o", style={"minWidth": "170px"}),
            html.Div([html.Label("Chi nhánh DNG"), dcc.RadioItems(id="dtt-tc-cn", options=CN_LOC, value="", className="cp-phong", inline=True)], className="cp-loc-o"),
            html.Div([html.Label("Trạng thái"), dcc.RadioItems(id="dtt-tc-muc", options=MUC_LOC, value="", className="cp-phong", inline=True)], className="cp-loc-o"),
            html.Div([html.Label("Tìm nhanh POP"), dcc.Dropdown(id="dtt-cp-tra", options=pop, placeholder="Gõ mã POP, vd DNGP107")], className="cp-loc-o cp-tra"),
            html.Div(dcc.RadioItems(id="dtt-cp-khu", options=[{"label": v, "value": k} for k, v in KHU.items()], value="DNG"), style={"display": "none"}),
        ], className="cp-loc"),
        dcc.Store(id="dtt-cp-bd"),
        dcc.Store(id="dtt-cp-pin"),
        dcc.Store(id="dtt-cp-kq", data={}),
        dcc.Store(id="dtt-cp-gui"),
        dcc.Store(id="dtt-ag-chon-gom"),
        html.Div([
            html.Div([
                html.Div(id="dtt-map-pop", className="dtt-map dtt-map-toan-canh"),
                html.Div(id="dtt-map-pop-ghi", className="desc", style={"marginTop": "6px"}),
            ], id="dtt-cp-map-o", className="tc-map-cot"),
            html.Div(id="dtt-tc-panel", className="tc-panel"),
        ], className="tc-khung"),
        dcc.Store(id="dtt-tc-ai-loi", data=""),
        dcc.Store(id="dtt-tc-ai-pop-cache", data={}),
        dcc.Store(id="dtt-tc-kn-moi", data=0),
        html.Div(id="dtt-cp-dau", style={"marginTop": "14px"}),
        va.khoi_agent("pop"),
        html.Div(id="dtt-cp-ho-so"),
    ], id="dtt-vung-cp", style={"display": "none"})


def _khu_cua(phong: str) -> str:
    return "DNG"


def _ho_so(pop: str, phong: str = "") -> tuple[dict, dict] | None:
    """(hồ sơ, kết luận) theo quyền của người đang xem, kèm đội đi của `phong`."""
    h = hs.ho_so(pop, gio_viet_nam(), xem_dvkh=quyen.la_bgd(current_user))
    if not h:
        return None
    h["doi"] = dd.doi_di(h, phong)
    return h, klp.ket_luan(h, klp.moc_ban(h["den"], pop[:3]))


def _ban_do(pops: list[tuple[str, dict, int | None]], den, chi_tiet: bool) -> dict | None:
    """Dữ liệu cho bản đồ một POP (kèm hộp cáp và ranh phường)."""
    hop = ha_tang.doc_hop()
    diem, hop_ve, phuong = [], [], {}
    for pop, kl, so in pops:
        v = vt.vi_tri(pop, den, hop)
        if not v:
            continue
        diem.append({"pop": pop, "lat": v["lat"], "lon": v["lon"], "chac": v["chac"], "muc": kl["muc"],
                     "so": so, "chon_duoc": True, "chu": f"{pop} · {kl['ten']}"})
        if chi_tiet:
            hop_ve, phuong = v["hop"], v["phuong"]
    return {"diem": diem, "hop": hop_ve, "phuong": phuong, "mot": chi_tiet,
            "khoa": f"{chi_tiet}|" + ",".join(d["pop"] for d in diem)} if diem else None


def _ban_do_toan_canh(pops: list[dict], bai_ai: dict | None = None) -> dict | None:
    """Dữ liệu vẽ toàn bộ POP DNG lên bản đồ toàn cảnh.
    Trước khi bấm AI: chấm hiện khách quan theo trạng thái (không đánh số #1, #2 giả tạo).
    Sau khi AI chọn: 5 POP AI chọn hiện số 1..5 màu xanh nổi bật.
    """
    if not pops:
        return None
    ai_thu = {m["pop"]: i for i, m in enumerate((bai_ai or {}).get("chon") or [], 1)}
    diem = []
    for p in pops:
        if p["pop"] in ai_thu:
            muc, nhan, chon = "ai", str(ai_thu[p["pop"]]), True
            chu = f"★ AI chọn #{ai_thu[p['pop']]}: {p['pop']} ({p['phuong']})"
        else:
            muc = "tam_tranh" if p["muc"] == "tam_tranh" else ("giu_khach" if p["muc"] == "giu_khach" else "uu_tien")
            nhan, chon = "•", False
            chu = (f"{p['pop']} ({p['phuong']}) · {p['nhan_muc']}" if ai_thu
                   else f"{p['pop']} ({p['phuong']}) · Trống {p['port_trong']} port · Bán 30n: {p['ban_30']}")
        diem.append({
            "pop": p["pop"], "lat": p["lat"], "lon": p["lon"], "chac": p["chac"],
            "muc": muc, "so": p["hang"], "nhan": nhan, "dang_chon": chon, "chon_duoc": True, "chu": chu,
        })
    return {"diem": diem, "hop": [], "phuong": {}, "mot": False, "co_ai": bool(ai_thu),
            "khoa": f"tc|{len(ai_thu)}|" + ",".join(d["pop"] for d in diem[:15]) + f"|{len(diem)}"}


def _ghi_ban_do(du_lieu: dict | None) -> str:
    if not du_lieu:
        return ""
    if not du_lieu["mot"]:
        if du_lieu.get("co_ai"):
            return "Chấm xanh dương đậm có số 1–5 là Top 5 POP AI chọn. Bấm vào một chấm bất kỳ để xem hồ sơ và soi hộp cáp."
        return ("Chấm xanh lá: đủ điều kiện xét · vàng: cần giữ khách · đỏ: đang bị chặn. Bấm 'Hỏi AI đề xuất Top 5' ở bên phải hoặc bấm trực tiếp một chấm."
                + (" (Viền đứt là vị trí ước theo phường)" if any(not d["chac"] for d in du_lieu["diem"]) else ""))
    if du_lieu["diem"][0]["chac"]:
        return "Vị trí lấy từ hộp cáp của POP: xanh còn port, vàng còn ít, đỏ hết. Vùng tô là các phường có hợp đồng của POP."
    return "POP này chưa nạp toạ độ hộp cáp: chấm ước theo phường chính của POP."


def _ai_da_chon(da: dict | None, pop: str) -> tuple[int, dict] | None:
    for bai in (da or {}).values():
        for i, m in enumerate(bai["chon"], 1):
            if m["pop"] == pop:
                return i, m
    return None


# ------------------------------------------------------------------ callback
def cb_xem(_mo, tra, _ve, _ve_tc, pin, tab):
    """POP đang xem: bấm thẻ/bản đồ, tra ở ô tìm, hoặc quay lại toàn cảnh."""
    t = ctx.triggered_id
    if t == "dtt-cp-pin":
        if not pin or pin.get("tab") == "dtt-map-xh":
            raise PreventUpdate
        return pin["pop"], no_update, None
    if t == "dtt-cp-tra":
        if not tra:
            raise PreventUpdate
        return tra, no_update, None
    if not isinstance(t, dict) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    return (None, None, None) if t["type"] in ("dtt-cp-ve", "dtt-tc-ve") else (t["pop"], no_update, None)


def cb_soi_hop(_bam):
    t = ctx.triggered_id
    if not isinstance(t, dict) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    return {"lat": float(t["lat"]), "lon": float(t["lon"]), "ten": t["ten"]}


def cb_khu(phong):
    return _khu_cua(phong or "")


def cb_ve(tab, phong, pop, cn, muc_loc, soi, da=None, loi_ai="", pop_ai_cache=None, _kn_moi=0):
    """Cập nhật bản đồ toàn cảnh + ngăn chi tiết bên phải + hồ sơ sâu bên dưới."""
    if tab != "cp":
        raise PreventUpdate
    an, hien = {"display": "none"}, {"display": "block"}
    den = db.ngay_cuoi(gio_viet_nam().date())
    pops = tc.tat_ca_pop_dng(den.isoformat(), cn or "") if den else []
    if muc_loc:
        pops = [p for p in pops if p["muc"] == muc_loc]
    hop_df = ha_tang.doc_hop()

    if pop:
        p_info = next((x for x in pops if x["pop"] == pop), None)
        if not p_info and den:
            tat_ca = tc.tat_ca_pop_dng(den.isoformat(), "")
            p_info = next((x for x in tat_ca if x["pop"] == pop), None)
        x = _ho_so(pop, phong or "")
        bai_pop = (pop_ai_cache or {}).get(pop)
        panel = tc_ui.panel_chi_tiet(p_info, hop_df, bai_pop=bai_pop) if p_info else [html.Div(f"Không có dữ liệu chi tiết cho {pop}.", className="desc")]
        if not x:
            bd = _ban_do([(pop, {"muc": p_info["muc"] if p_info else "can_nhac", "ten": pop}, None)], den, True) if p_info else None
            if bd and soi:
                bd["phong_hop"] = soi
                bd["khoa"] = f"soi|{pop}|{soi['lat']}|{soi['lon']}"
            return panel, [], [], bd, _ghi_ban_do(bd), hien, None, an
        h, kl = x
        bd = _ban_do([(pop, {"muc": p_info["muc"] if p_info else kl["muc"], "ten": kl["ten"]}, None)], h["den"], True)
        if bd and soi:
            bd["phong_hop"] = soi
            bd["khoa"] = f"soi|{pop}|{soi['lat']}|{soi['lon']}"
        return panel, [], ve.ve_ho_so(h), bd, _ghi_ban_do(bd), hien, va.kich_ban_pop(h), hien

    bai_ai = (da or {}).get(f"{phong or ''}|DNG")
    bd = _ban_do_toan_canh(pops, bai_ai)
    panel = tc_ui.panel_tong_quan(pops, cn or "", bai_ai=bai_ai, loi_ai=loi_ai or "")
    return panel, [], [], bd, _ghi_ban_do(bd), hien, None, an


def cb_tc_ai_chay(n, phong, da):
    """Chạy AI thật (`ai_chon.chon`) đọc toàn bộ POP DNG + Nhật ký thị trường 180 ngày."""
    if not n:
        raise PreventUpdate
    phong = phong or ""
    if phong and phong not in quyen.phong_cua(current_user):
        raise PreventUpdate
    gio = gio_viet_nam().replace(minute=0, second=0, microsecond=0).isoformat()
    du_lieu, dem = ac.bang_pop("DNG", phong, gio, quyen.la_bgd(current_user))
    if not dem:
        return no_update, "Chưa đủ dữ liệu POP ở Đà Nẵng để AI phân tích."
    kq = ac.chon(du_lieu, current_user)
    if kq.get("kq"):
        return {**(da or {}), f"{phong}|DNG": kq["kq"]}, ""
    return no_update, kq.get("loi") or "AI chưa trả về được kết quả, anh/chị thử lại sau ít phút."


def cb_xep_hang(tab, cn, muc_loc):
    """Nạp bảng xếp hạng ở tab `xh`."""
    if tab != "xh":
        raise PreventUpdate
    den = db.ngay_cuoi(gio_viet_nam().date())
    pops = tc.tat_ca_pop_dng(den.isoformat(), cn or "") if den else []
    if muc_loc:
        pops = [p for p in pops if p["muc"] == muc_loc]
    return pops


def cb_xh_chon(chon, tab):
    """Khi bấm 1 dòng trong bảng xếp hạng -> cập nhật bản đồ thu nhỏ bên phải."""
    if tab != "xh" or not chon:
        raise PreventUpdate
    r = chon[0]
    pop = r.get("pop")
    den = db.ngay_cuoi(gio_viet_nam().date())
    if not pop or not den:
        raise PreventUpdate
    bd = _ban_do([(pop, {"muc": r.get("muc", "uu_tien"), "ten": r.get("nhiem_vu", pop)}, r.get("hang"))], den, True)
    chu = f"{pop} · {r.get('phuong', '')} — {r.get('nhiem_vu', '')} ({r.get('ly_do', '')})"
    return bd, chu


def cb_ai_pop(n, pop, phong, tab, cache):
    if ctx.triggered_id != "dtt-ag-pop-chay" or not n or tab != "cp" or not pop:
        return [], None, no_update
    x = _ho_so(pop, phong or "")
    if not x:
        return [], None, no_update
    kq = ai.phan_tich_pop(*x, current_user)
    moi = {**(cache or {}), pop: kq["kq"]} if kq.get("kq") else no_update
    return va.hop_ai_pop(kq, gon=True), va.ket_thuc("pop", pop, kq, n), moi


def cb_kn_luu(_n, inps, ids, cur, pop_cache):
    """Lưu ghi nhớ do BGĐ/TP dạy cho AI ở POP đang mở."""
    t = ctx.triggered_id
    if not isinstance(t, dict) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    pop = t["pop"]
    txt = next((v for v, i in zip(inps or [], ids or []) if i.get("pop") == pop), "")
    if not txt or not txt.strip():
        raise PreventUpdate
    tri_nho_pop.luu_kinh_nghiem(pop, txt.strip(), getattr(current_user, "username", ""), gio_viet_nam())
    moi = {k: v for k, v in (pop_cache or {}).items() if k != pop}
    return (cur or 0) + 1, moi


def cb_kn_xoa(_n, cur, pop, pop_cache):
    """Bỏ một ghi nhớ trong Trí nhớ tích lũy."""
    t = ctx.triggered_id
    if not isinstance(t, dict) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    ok = tri_nho_pop.xoa_kinh_nghiem(int(t["id"]), getattr(current_user, "username", ""), quyen.la_bgd(current_user))
    if not ok:
        raise PreventUpdate
    moi = {k: v for k, v in (pop_cache or {}).items() if k != pop}
    return (cur or 0) + 1, moi


def cb_dang_ky(_n):
    t = ctx.triggered_id
    if not isinstance(t, dict) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    from app.thi_truong import danh_muc
    from app.thi_truong import nguon_dvkh as dv
    khoa = dv.khoa(hs.phuong_chinh(t["pop"], gio_viet_nam()))
    phuong = next((p["gia_tri"] for p in danh_muc.ds_phuong() if dv.khoa(db.ten_dep(p["nhan"])) == khoa or dv.khoa(p["nhan"]) == khoa), None)
    return "dk", f"POP {t['pop']}", phuong


def register(app):
    cb = callback_can_quyen(app, "duoc_di_thi_truong")
    cb(Output("dtt-cp-xem", "data"), Output("dtt-cp-tra", "value"), Output("dtt-tc-soi", "data", allow_duplicate=True),
       Input({"type": "dtt-cp-mo", "pop": ALL}, "n_clicks"), Input("dtt-cp-tra", "value"),
       Input({"type": "dtt-cp-ve", "i": ALL}, "n_clicks"), Input({"type": "dtt-tc-ve", "i": ALL}, "n_clicks"), Input("dtt-cp-pin", "data"),
       State("dtt-tab", "value"), prevent_initial_call=True)(cb_xem)
    cb(Output("dtt-tc-soi", "data"), Input({"type": "dtt-tc-soi-hop", "lat": ALL, "lon": ALL, "ten": ALL}, "n_clicks"),
       prevent_initial_call=True)(cb_soi_hop)
    cb(Output("dtt-cp-khu", "value"), Input("dtt-cp-phong", "value"), prevent_initial_call=True)(cb_khu)
    cb(Output("dtt-tc-panel", "children"), Output("dtt-cp-dau", "children"), Output("dtt-cp-ho-so", "children"),
       Output("dtt-cp-bd", "data"), Output("dtt-map-pop-ghi", "children"), Output("dtt-cp-map-o", "style"),
       Output("dtt-ag-pop-kb", "data"), Output("dtt-ag-pop", "style"),
       Input("dtt-tab", "value"), Input("dtt-cp-phong", "value"), Input("dtt-cp-xem", "data"),
       Input("dtt-tc-cn", "value"), Input("dtt-tc-muc", "value"), Input("dtt-tc-soi", "data"),
       Input("dtt-cp-kq", "data"), Input("dtt-tc-ai-loi", "data"), Input("dtt-tc-ai-pop-cache", "data"),
       Input("dtt-tc-kn-moi", "data"))(cb_ve)
    cb(Output("dtt-tc-kn-moi", "data"), Output("dtt-tc-ai-pop-cache", "data", allow_duplicate=True),
       Input({"type": "dtt-tc-kn-luu", "pop": ALL}, "n_clicks"),
       State({"type": "dtt-tc-kn-inp", "pop": ALL}, "value"),
       State({"type": "dtt-tc-kn-inp", "pop": ALL}, "id"),
       State("dtt-tc-kn-moi", "data"), State("dtt-tc-ai-pop-cache", "data"), prevent_initial_call=True)(cb_kn_luu)
    cb(Output("dtt-tc-kn-moi", "data", allow_duplicate=True), Output("dtt-tc-ai-pop-cache", "data", allow_duplicate=True),
       Input({"type": "dtt-tc-kn-xoa", "id": ALL}, "n_clicks"),
       State("dtt-tc-kn-moi", "data"), State("dtt-cp-xem", "data"), State("dtt-tc-ai-pop-cache", "data"),
       prevent_initial_call=True)(cb_kn_xoa)
    cb(Output("dtt-cp-kq", "data"), Output("dtt-tc-ai-loi", "data"),
       Input("dtt-tc-ai-chay", "n_clicks"), State("dtt-cp-phong", "value"), State("dtt-cp-kq", "data"),
       prevent_initial_call=True, running=[(Output("dtt-tc-ai-chay", "disabled"), True, False)])(cb_tc_ai_chay)
    cb(Output("dtt-xh-bang", "rowData"), Input("dtt-tab", "value"), Input("dtt-tc-cn", "value"), Input("dtt-tc-muc", "value"))(cb_xep_hang)
    cb(Output("dtt-xh-bd", "data"), Output("dtt-xh-tom-tat", "children"),
       Input("dtt-xh-bang", "selectedRows"), State("dtt-tab", "value"), prevent_initial_call=True)(cb_xh_chon)
    cb(Output("dtt-ag-pop-kq", "children"), Output("dtt-ag-pop-xong", "data"), Output("dtt-tc-ai-pop-cache", "data"),
       Input("dtt-ag-pop-chay", "n_clicks"), Input("dtt-cp-xem", "data"), Input("dtt-cp-phong", "value"),
       State("dtt-tab", "value"), State("dtt-tc-ai-pop-cache", "data"), prevent_initial_call=True)(cb_ai_pop)
    app.clientside_callback(ClientsideFunction("dtt", "vePop"), Output("dtt-map-pop", "title"), Input("dtt-cp-bd", "data"), State("dtt-tab", "value"))
    app.clientside_callback(ClientsideFunction("dtt", "veXh"), Output("dtt-map-xh", "title"), Input("dtt-xh-bd", "data"), State("dtt-tab", "value"))
    app.clientside_callback(ClientsideFunction("dtt_ag", "datPop"), Output("dtt-ag-pop-man", "title"), Input("dtt-ag-pop-kb", "data"))
    app.clientside_callback(ClientsideFunction("dtt_ag", "chayPop"), Output("dtt-ag-pop-kq", "title"), Input("dtt-ag-pop-chay", "n_clicks"), prevent_initial_call=True)
    app.clientside_callback(ClientsideFunction("dtt_ag", "xong"), Output("dtt-ag-pop", "title"), Input("dtt-ag-pop-xong", "data"), prevent_initial_call=True)
    cb(Output("dtt-tab", "value", allow_duplicate=True), Output("dtt-ten", "value", allow_duplicate=True), Output("dtt-phuong", "value", allow_duplicate=True),
       Input({"type": "dtt-cp-dk", "pop": ALL}, "n_clicks"), prevent_initial_call=True)(cb_dang_ky)
    cb(Output("dtt-tab", "value", allow_duplicate=True), Input({"type": "dtt-tc-nk", "pop": ALL}, "n_clicks"),
       prevent_initial_call=True)(lambda _n: "nk" if any(_n or []) else no_update)
