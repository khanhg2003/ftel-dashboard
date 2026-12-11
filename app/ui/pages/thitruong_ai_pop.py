"""Phần vẽ của màn "Chọn POP": kết luận nên đi / không (luật), khung AI Agent (bấm mới chạy, terminal diễn các bước bằng số thật, `assets/ai_pop.js`)
và bài AI. Kịch bản terminal CHỈ ghi việc máy làm thật, không bịa dòng nào."""
from __future__ import annotations

from dash import dcc, html

from app.ui.components import so_vn

MAU = {"nen": "nen", "can_nhac": "can", "chua": "chua"}
BUOC = ("Thu số liệu", "Đối chiếu luật", "AI phân tích", "Soát số")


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
        html.Div([nhan(kl), html.Span(["Đi để ", html.B(kl["muc_dich"])] if kl["muc"] != "chua" else "", className="kl-de"),
                  html.Span(kl["chac"], className="kl-chac")], className="kl-dau"),
        html.Div(kl["thay_vao"], className="kl-thay") if kl["thay_vao"] else None,
        _doi(h),
        html.Div([ds("Vì sao nên đi", kl["ung_ho"], "Chưa thấy lý do rõ để đi."), ds("Điều cản", kl["can"], "Không thấy điều gì cản.")], className="kl-hai"),
    ], className=f"hs-khoi kl-hop {MAU[kl['muc']]}")


# ------------------------------------------------------------------ khung AI Agent
def khoi_agent(ma: str) -> html.Div:
    """Khung dựng sẵn (ẩn tới khi có kịch bản): nút chạy, terminal do `ai_pop.js` điền, bài AI do máy chủ điền."""
    return html.Div([
        html.Div([html.Span("AI AGENT", className="ai-dau"), html.B(id=f"dtt-ag-{ma}-ten"),
                  html.Button("▶ Chạy AI Agent", id=f"dtt-ag-{ma}-chay", n_clicks=0, className="btn primary ag-nut")], className="ag-dau"),
        html.Div(id=f"dtt-ag-{ma}-man"),
        html.Div(html.Div(id=f"dtt-ag-{ma}-kq"), className="ag-kq"),
        dcc.Store(id=f"dtt-ag-{ma}-kb"),
        dcc.Store(id=f"dtt-ag-{ma}-xong"),
    ], id=f"dtt-ag-{ma}", className="ag-khoi cho", style={"display": "none"})


def _dong(muc: str, chu: str, buoc: int) -> list:
    return [muc, chu, buoc]


def kich_ban_pop(h: dict, kl: dict) -> dict:
    kd, port, roi, d = h["kd"], h["port"], h["roi"], h.get("doi")
    doi = "" if kd["doi_pct"] is None else f", {'+' if kd['doi_pct'] >= 0 else ''}{kd['doi_pct']}% so 90 ngày trước"
    dong = [_dong("tra", f"kinh_doanh: {so_vn(kd['ban_90'])} hợp đồng trong 90 ngày{doi}", 0),
            _dong("tra", f"cham_soc_khach: {so_vn(h['het_han']['so'])} khách sắp hết trả trước, " + (f"{so_vn(roi['tong'])} lượt rời mạng" if roi else "chưa có số rời mạng"), 0),
            _dong("tra", f"ky_thuat: {so_vn(h['lap']['cho'])} hợp đồng chờ lắp · ha_tang: " + (f"{so_vn(port['trong'])}/{so_vn(port['tong'])} port trống" if port else "chưa có số port"), 0)]
    if d:
        dong.append(_dong("chuyen", f"đội đi: {d['ten']}, {d['so_nguoi']} người, chia {d['so_nhom']} nhóm", 0))
    dong += [_dong("dat", f"đối chiếu luật: {kl['ten']} ({len(kl['ung_ho'])} lý do nên đi, {len(kl['can'])} điều cản)", 1),
             _dong("ai", "chuyển số đã gộp cho trợ lý AI, không kèm tên khách", 2)]
    return {"ma": "pop", "lenh": f"quet {h['pop']}", "cho": "AI đang viết phân tích và kế hoạch cho cả phòng", "buoc": BUOC, "dong": dong}


def kich_ban_chon(ds: list[tuple[dict, dict]], khu: str, ten: str) -> dict | None:
    if not ds:
        return None
    dong = [_dong("tra", f"{h['pop']}: {so_vn(h['kd']['ban_90'])} hợp đồng / 90 ngày, {h['phuong'] or 'chưa rõ phường'}", 0) for h, _ in ds]
    dong += [_dong("dat" if kl["muc"] == "nen" else "canh", f"đối chiếu luật {h['pop']}: {kl['ten']}", 1) for h, kl in ds]
    dong.append(_dong("ai", f"chuyển {len(ds)} POP cho trợ lý AI so sánh", 2))
    return {"ma": "chon", "ten": ten, "lenh": f"tim-pop --khu {khu}", "cho": "AI đang so các POP", "buoc": BUOC, "dong": dong}


def ket_thuc(ma: str, kq: dict, lan: int) -> dict:
    """Các dòng cuối của terminal sau khi máy chủ có kết quả."""
    if not kq["kq"]:
        dong = [_dong("loi", kq["loi"] or "Không có gì để phân tích.", 3)]
    elif kq.get("cu"):
        dong = [_dong("dat", "đã có bài cho số liệu ngày này, dùng lại (không gọi AI nữa)", 3)]
    else:
        bo = kq["kq"].get("bo", 0)
        dong = [_dong("dat", f"AI trả bài sau {kq.get('giay', 0)} giây", 2), _dong("dat" if not bo else "canh", "soát số: mọi câu khớp số liệu" if not bo else f"soát số: bỏ {bo} câu có số không khớp", 3)]
    return {"ma": ma, "lan": lan, "dong": dong, "loi": not kq["kq"]}


def hop_ai_pop(kq: dict) -> html.Div | None:
    bai = kq["kq"]
    if not bai:
        return None
    cot = lambda ten, muc: html.Div([html.H5(ten), html.Ul([html.Li(x) for x in muc])]) if muc else None                                          # noqa: E731
    return html.Div([
        html.P(bai["tom_tat"], className="ai-tom"),
        html.Div([cot("Cơ hội", bai["co_hoi"]), cot("Rủi ro", bai["rui_ro"])], className="kl-hai"),
        html.H5("Kế hoạch cho cả phòng"),
        html.Div([html.Div([html.Span(m["khi"], className="ai-khi"), html.Span(m["viec"])], className="ai-viec") for m in bai["ke_hoach"]]),
        html.Div([html.H5("Lời mở đầu khi gõ cửa"), html.Blockquote(bai["loi_chao"], className="ai-chao")]) if bai["loi_chao"] else None,
    ], className="ai-hop")


def hop_ai_chon(kq: dict) -> html.Div | None:
    bai = kq["kq"]
    if not bai:
        return None
    return html.Div([
        html.P(bai["tom_tat"], className="ai-tom"),
        html.Ol([html.Li([html.Button(m["pop"], id={"type": "dtt-cp-goi", "pop": m["pop"]}, n_clicks=0, className="ai-pop"), html.Span(m["vi_sao"])]) for m in bai["thu_tu"]], className="ai-thu-tu"),
    ], className="ai-hop")
