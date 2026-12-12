"""Phần vẽ của màn "Chọn POP": các POP AI chọn, bài AI của một POP, kết luận soát theo luật và khung AI Agent (bấm mới chạy, `assets/ai_pop.js`).
Terminal CHỈ ghi việc máy đang làm thật, mỗi dòng mang giờ của máy chủ; không phát lại số đã tính sẵn."""
from __future__ import annotations

from dash import dcc, html

from app.thoi_gian import gio_viet_nam
from app.ui.components import so_vn

MAU = {"nen": "nen", "can_nhac": "can", "chua": "chua"}


def nhan(kl: dict) -> html.Span:
    return html.Span(kl["ten"], className=f"kl-nhan {MAU[kl['muc']]}")


def _doi(h: dict) -> html.Div | None:
    d = h.get("doi")
    if not d:
        return None
    dau = "Gợi ý phòng đi: " if d["goi_y"] else "Phòng đi: "
    them = " (bán nhiều nhất ở POP này)" if d["goi_y"] else ""
    return html.Div([dau, html.B(d["ten"]), f"{them} · {d['so_nguoi']} người đang bán, chia {d['so_nhom']} nhóm · phòng bán {so_vn(d['ban_90_cua_phong'])} hợp đồng ở đây trong 90 ngày"],
                    className="kl-doi")


def hop_ket_luan(h: dict, kl: dict) -> html.Div:
    ds = lambda ten, muc, trong: html.Div([html.H5(ten), html.Ul([html.Li(x) for x in muc]) if muc else html.Div(trong, className="hs-trong")])      # noqa: E731
    return html.Div([
        html.Div("Chấm nhanh theo số (AI chưa chọn POP này)", className="kl-nguon"),
        html.Div([nhan(kl), html.Span(["Đi để ", html.B(kl["muc_dich"])] if kl["muc"] != "chua" else "", className="kl-de"),
                  html.Span(kl["chac"], className="kl-chac")], className="kl-dau"),
        html.Div(kl["thay_vao"], className="kl-thay") if kl["thay_vao"] else None,
        _doi(h),
        html.Div([ds("Vì sao nên đi", kl["ung_ho"], "Chưa thấy lý do rõ để đi."), ds("Điều cản", kl["can"], "Không thấy điều gì cản.")], className="kl-hai"),
    ], className=f"hs-khoi kl-hop {MAU[kl['muc']]}")


# ------------------------------------------------------------------ POP do AI chọn
def _so_o(nhan_o: str, gia_tri: str, phu: str = "", mau: str = "") -> html.Div:
    return html.Div([html.Small(nhan_o), html.B(gia_tri), html.Span(phu, className=mau) if phu else None], className="cp-so")


def _the(m: dict, i: int) -> html.Div:
    so = m["so"]
    doi = so.get("doi_phan_tram")
    trong, tong = so.get("port_trong"), so.get("port_tong")
    phong = so.get("phong_di_ban_o_day_180_ngay")
    return html.Div([
        html.Div(html.Span(f"AI chọn thứ {i}", className="ai-hang"), className="cp-dau"),
        html.Div([html.B(m["pop"]), html.Span(so.get("phuong") or "chưa rõ phường")], className="cp-ten"),
        html.Div(m["tieu_de"], className="cp-ly-do") if m["tieu_de"] else None,
        html.Ul([html.Li(x) for x in m["diem"]], className="cp-diem") if m["diem"] else html.P("AI viết con số không khớp số liệu nên phần căn cứ đã bị bỏ. Xem số bên dưới.", className="cp-vi"),
        html.P([html.B("Cách đi: "), m["viec"]], className="cp-vi") if m["viec"] else None,
        html.Div(f"Lưu ý: {m['luu_y']}", className="cp-can") if m["luu_y"] else None,
        html.Div([_so_o("Bán 90 ngày", so_vn(so.get("ban_90_ngay") or 0), "" if doi is None else f"{'▲' if doi >= 0 else '▼'} {abs(doi)}%", "tang" if (doi or 0) >= 0 else "giam"),
                  _so_o("Rời mạng năm nay", "chưa có" if so.get("roi_mang_nam_nay") is None else so_vn(so["roi_mang_nam_nay"])),
                  _so_o("Port trống", "chưa có" if trong is None else so_vn(trong), f"{trong * 100 / tong:.0f}% còn trống" if tong else "")], className="cp-luoi-so"),
        html.Div(f"Phủ ở phường này: {so['phu_pct']:g}% dân số (Đà Nẵng {so['phu_chung_pct']:g}%)".replace(".", ","), className="desc") if so.get("phu_pct") is not None else None,
        html.Div(f"Phòng này bán ở đây: {so_vn(phong)} hợp đồng (180 ngày)", className="desc") if phong is not None else None,
        html.Button("Xem hồ sơ và cách đi →", id={"type": "dtt-cp-mo", "pop": m["pop"]}, n_clicks=0, className="btn primary cp-nut"),
    ], className="cp-the")


def hop_ai_chon(bai: dict, khu_ten: str, ten: str) -> list:
    bo_qua = None if not bai["bo_qua"] else html.Div([
        html.H5("AI đã xét nhưng không chọn"),
        html.Ul([html.Li([html.Button(m["pop"], id={"type": "dtt-cp-goi", "pop": m["pop"]}, n_clicks=0, className="ai-pop"), html.Span(m["vi_sao"])]) for m in bai["bo_qua"]]),
    ], className="ai-bo-qua")
    return [
        html.H3(f"AI chọn {len(bai['chon'])} POP ở {khu_ten} cho {ten}", className="cp-tieu"),
        html.Div(f"Chọn từ {bai['so_pop']} POP, lúc {bai.get('luc', '')}. Lý do do AI viết. Số trên thẻ máy đọc thẳng từ dữ liệu."
                 + (f" Đã bỏ {bai['bo']} câu có số không khớp." if bai["bo"] else ""), className="desc"),
        html.P(bai["tom_tat"], className="ai-tom") if bai["tom_tat"] else None,
        html.Div([_the(m, i) for i, m in enumerate(bai["chon"], 1)], className="cp-luoi"),
        bo_qua,
        html.Div([html.B("Để lần sau chọn chắc hơn: "), bai["nen_ghi_them"]], className="ai-ghi-them") if bai["nen_ghi_them"] else None,
    ]


def hop_ai_noi(h: dict, kl: dict, i: int, m: dict) -> html.Div:
    """Trên hồ sơ của một POP AI đã chọn: một câu trả lời duy nhất là của AI; máy chỉ nhắc điều cần lưu ý (và chặn khi không lắp được)."""
    luu_y = [*kl["can"], *([m["luu_y"]] if m["luu_y"] else [])]
    return html.Div([
        html.Div([html.Span(f"AI chọn thứ {i}", className="ai-hang"), html.B(m["tieu_de"])], className="ai-noi-dau"),
        html.Div(kl["chan"], className="ai-chan") if kl["chan"] else None,
        html.Ul([html.Li(x) for x in m["diem"]], className="cp-diem") if m["diem"] else None,
        html.P([html.B("Cách đi: "), m["viec"]], className="cp-vi") if m["viec"] else None,
        _doi(h),
        html.Div([html.H5("Lưu ý trước khi đi"), html.Ul([html.Li(x) for x in luu_y], className="cp-diem")], className="ai-luu-y") if luu_y else None,
    ], className="hs-khoi ai-noi")


# ------------------------------------------------------------------ khung AI Agent
def khoi_agent(ma: str) -> html.Div:
    """Khung dựng sẵn (ẩn tới khi có kịch bản): nút chạy, terminal do `ai_pop.js` điền, bài AI của một POP do máy chủ điền."""
    return html.Div([
        html.Div([html.Span("AI AGENT", className="ai-dau"), html.B(id=f"dtt-ag-{ma}-ten"),
                  html.Button("▶ Chạy AI Agent", id=f"dtt-ag-{ma}-chay", n_clicks=0, className="btn primary ag-nut")], className="ag-dau"),
        html.Div(id=f"dtt-ag-{ma}-man"),
        html.Div(html.Div(id=f"dtt-ag-{ma}-kq"), className="ag-kq"),
        dcc.Store(id=f"dtt-ag-{ma}-kb"),
        dcc.Store(id=f"dtt-ag-{ma}-xong"),
    ], id=f"dtt-ag-{ma}", className="ag-khoi cho", style={"display": "none"})


def _dong(muc: str, chu: str, buoc: int) -> list:
    return [muc, chu, buoc, f"{gio_viet_nam():%H:%M:%S}"]


def kich_ban_pop(h: dict) -> dict:
    return {"ma": "pop", "khoa": h["pop"], "lenh": f"phan-tich {h['pop']}", "cho": "AI đang viết phân tích và kế hoạch cho cả phòng", "buoc_cho": 1,
            "buoc": ("Gửi số", "AI phân tích", "Soát số"),
            "dong": [["ai", f"gửi số của {h['pop']} đang hiện trên trang cho trợ lý AI, không kèm tên khách", 0]]}


def kich_ban_chon(khu: str, phong: str, ten: str) -> dict:
    """Chưa có dòng nào: máy chủ đọc số xong mới ghi (`gom_xong`)."""
    return {"ma": "chon", "khoa": f"{phong}|{khu}", "ten": ten, "lenh": f"chon-pop --khu {khu}", "cho": "máy chủ đang đọc số liệu của mọi POP", "buoc_cho": 0,
            "buoc": ("Đọc số liệu", "AI chọn POP", "Soát số"), "dong": []}


def gom_xong(dem: dict, khoa: str, khu_ten: str, lan: int) -> dict:
    """Các dòng terminal sau khi đã đọc số thật: đọc được gì, thiếu gì."""
    if not dem:
        return {"ma": "chon", "khoa": khoa, "lan": lan, "loi": True, "dong": [_dong("loi", f"Chưa có hợp đồng nào ở {khu_ten} để phân tích.", 0)]}
    dong = [_dong("dat", f"đã đọc {so_vn(dem['hop_dong'])} hợp đồng của {dem['pop']} POP ở {khu_ten} (13 tháng, tới {dem['den']})", 0),
            _dong("dat" if dem["pop_co_port"] else "canh", f"port trống: {dem['pop_co_port']}/{dem['pop']} POP có số", 0),
            _dong("dat" if dem["pop_co_roi"] else "canh", f"rời mạng: {dem['pop_co_roi']}/{dem['pop']} POP có số", 0),
            _dong("dat", f"nhật ký thị trường 180 ngày: {dem['nhat_ky']} buổi", 0) if dem["nhat_ky"]
            else _dong("canh", "nhật ký thị trường: chưa có buổi nào, AI chưa học được gì từ thực địa", 0)]
    if dem["pop_co_phu"]:
        dong.append(_dong("dat", f"tỷ lệ phủ theo phường: {dem['pop_co_phu']}/{dem['pop']} POP có số", 0))
    if not dem["dvkh"]:
        dong.append(_dong("canh", "không gửi số Dịch vụ khách hàng (tài khoản này không được xem)", 0))
    dong.append(_dong("ai", f"gửi bảng số của cả {dem['pop']} POP cho trợ lý AI tự chọn, không kèm tên khách", 1))
    return {"ma": "chon", "khoa": khoa, "lan": lan, "loi": False, "dong": dong, "cho": f"AI đang đọc {dem['pop']} POP và tự chọn", "buoc_cho": 1}


def ket_thuc(ma: str, khoa: str, kq: dict, lan: int) -> dict:
    """Các dòng cuối của terminal sau khi máy chủ có kết quả."""
    if not kq["kq"]:
        dong = [_dong("loi", kq["loi"] or "Không có gì để phân tích.", 1)]
    elif kq.get("cu"):
        dong = [_dong("dat", f"đúng bộ số này AI đã làm lúc {kq['kq'].get('luc', '')}: dùng lại bài đó, không gọi AI nữa", 2)]
    else:
        bo = kq["kq"].get("bo", 0)
        dong = [_dong("dat", f"AI trả bài sau {kq.get('giay', 0)} giây", 1), _dong("dat" if not bo else "canh", "soát số: mọi câu khớp số liệu" if not bo else f"soát số: bỏ {bo} câu có số không khớp", 2)]
    return {"ma": ma, "khoa": khoa, "lan": lan, "dong": dong, "loi": not kq["kq"]}


def hop_ai_pop(kq: dict, gon: bool = False) -> html.Div | None:
    bai = kq["kq"]
    if not bai:
        return None
    cot = lambda ten, muc: html.Div([html.H5(ten), html.Ul([html.Li(x) for x in muc])]) if muc else None                                          # noqa: E731
    return html.Div([
        html.P(bai["tom_tat"], className="ai-tom"),
        None if gon else html.Div([html.B("Nhận định khu vực (Sale đọc nhanh): "), bai["chan_dung_khu"]],
                                  style={"background": "#F5FAFF", "borderLeft": "4px solid #175CD3", "padding": "8px 12px", "borderRadius": "8px", "marginBottom": "10px", "fontSize": "13px", "lineHeight": "1.5"})
        if bai.get("chan_dung_khu") and not gon else None,
        None if gon else html.Div([cot("Cơ hội", bai["co_hoi"]), cot("Rủi ro", bai["rui_ro"])], className="kl-hai"),
        html.H5("Kế hoạch cho cả phòng"),
        html.Div([html.Div([html.Span(m["khi"], className="ai-khi"), html.Span(m["viec"])], className="ai-viec") for m in bai["ke_hoach"]]),
        html.Div([html.H5("Lời mở đầu khi gõ cửa"), html.Blockquote(bai["loi_chao"], className="ai-chao")]) if bai["loi_chao"] else None,
    ], className="ai-hop")
