"""Ba khối vẽ của màn "Chọn POP": kết luận nên đi / không (luật), bài AI phân tích một POP, AI so các POP; kèm hiệu ứng AI đang quét."""
from __future__ import annotations

from dash import html

MAU = {"nen": "nen", "can_nhac": "can", "chua": "chua"}
QUET_POP = ("Kinh doanh: hợp đồng, giá đang mua, sale đang bán", "Chăm sóc khách: rời mạng, sắp hết trả trước, cảnh báo",
            "Kỹ thuật và hạ tầng: chờ lắp, port, hộp cáp", "Đối chiếu các khối rồi viết kế hoạch đi")
QUET_CHON = ("Đọc số của từng POP", "So nhu cầu, khách cần giữ, chỗ còn lắp được", "Chọn nơi nên đi trước")


def dang_quet(ten: str, dong: tuple[str, ...]) -> html.Div:
    return html.Div([html.Div([html.Span("AI", className="ai-dau"), html.B(ten)], className="ai-tieu"),
                     html.Ul([html.Li(d, style={"animationDelay": f"{i * 2.5}s"}) for i, d in enumerate(dong)], className="ai-quet")], className="ai-hop")


def o_cho(ma: str, ten: str, dong: tuple[str, ...]) -> html.Div:
    """Chỗ hiện "AI đang quét" khi đang chờ máy chủ (chiếm chỗ thật, không đè lên danh sách); chờ rất ngắn thì không kịp hiện."""
    return html.Div(html.Div(dang_quet(ten, dong), className="ai-cho"), id=ma, style={"display": "none"})


def nhan(kl: dict) -> html.Span:
    return html.Span(kl["ten"], className=f"kl-nhan {MAU[kl['muc']]}")


def hop_ket_luan(h: dict, kl: dict) -> html.Div:
    ds = lambda ten, muc, trong: html.Div([html.H5(ten), html.Ul([html.Li(x) for x in muc]) if muc else html.Div(trong, className="hs-trong")])      # noqa: E731
    return html.Div([
        html.Div([nhan(kl), html.Span(["Đi để ", html.B(kl["muc_dich"])] if kl["muc"] != "chua" else "", className="kl-de"),
                  html.Span(kl["chac"], className="kl-chac")], className="kl-dau"),
        html.Div(kl["thay_vao"], className="kl-thay") if kl["thay_vao"] else None,
        html.Div([ds("Vì sao nên đi", kl["ung_ho"], "Chưa thấy lý do rõ để đi."), ds("Điều cản", kl["can"], "Không thấy điều gì cản.")], className="kl-hai"),
    ], className=f"hs-khoi kl-hop {MAU[kl['muc']]}")


def _loi(chu: str) -> html.Div:
    return html.Div([html.Div(chu, className="hs-trong"), html.Button("Quét lại", id={"type": "dtt-cp-quet", "i": 0}, n_clicks=0, className="btn nho")], className="ai-hop")


def hop_ai_pop(kq: dict) -> html.Div:
    bai = kq["kq"]
    if not bai:
        return _loi(kq["loi"])
    cot = lambda ten, muc: html.Div([html.H5(ten), html.Ul([html.Li(x) for x in muc])]) if muc else None                                          # noqa: E731
    return html.Div([
        html.Div([html.Span("AI", className="ai-dau"), html.B("AI phân tích khu này")], className="ai-tieu"),
        html.P(bai["tom_tat"], className="ai-tom"),
        html.Div([cot("Cơ hội", bai["co_hoi"]), cot("Rủi ro", bai["rui_ro"])], className="kl-hai"),
        html.H5("Kế hoạch đi"),
        html.Div([html.Div([html.Span(m["khi"], className="ai-khi"), html.Span(m["viec"])], className="ai-viec") for m in bai["ke_hoach"]]),
        html.Div([html.H5("Lời mở đầu khi gõ cửa"), html.Blockquote(bai["loi_chao"], className="ai-chao")]) if bai["loi_chao"] else None,
        html.Div("AI viết từ số liệu của POP này; câu có số không khớp đã bị bỏ. Kết luận nên đi hay không do luật tính.", className="desc"),
    ], className="ai-hop")


def hop_ai_chon(kq: dict) -> html.Div | None:
    bai = kq["kq"]
    if not bai:
        return _loi(kq["loi"]) if kq["loi"] else None
    return html.Div([
        html.Div([html.Span("AI", className="ai-dau"), html.B("AI khuyên đi đâu trước")], className="ai-tieu"),
        html.P(bai["tom_tat"], className="ai-tom"),
        html.Ol([html.Li([html.Button(m["pop"], id={"type": "dtt-cp-goi", "pop": m["pop"]}, n_clicks=0, className="ai-pop"), html.Span(m["vi_sao"])]) for m in bai["thu_tu"]], className="ai-thu-tu"),
    ], className="ai-hop")
