"""Tab "Trí nhớ đội AI" của trang "Đi thị trường", chỉ Ban Giám đốc: bảng điểm từng lượt chạy và những gì đội đang nhớ. Số do `app/thi_truong/doi_ai_so.py` tính,
chỉ tính khi đúng tab này đang mở."""
from __future__ import annotations

from collections import Counter

from dash import Input, Output, html, no_update
from dash.exceptions import PreventUpdate
from flask_login import current_user

from app.thi_truong import doi_ai_hoc as hoc
from app.thi_truong import doi_ai_so as so
from app.thi_truong import quyen
from app.thoi_gian import gio_viet_nam
from app.ui.components import callback_can_quyen, card, chu_giai, kpi
from app.ui.luoi import SO, SO_1, bang
from app.ui.pages import thitruong_tri_nho as tn

AN = {"display": "none"}
TRANG_THAI = {"xong": "Xong", "dung": "Đã dừng", "loi": "Lỗi", "chay": "Đang chạy", "tam_dung": "Tạm dừng"}
BAI = {"tot": ("Bán tốt hơn", "ok"), "kem": ("Bán kém hơn", "bad"), "nhu_chung": ("Chưa khác rõ", "muted"), "chua_du": ("Chưa đủ số", "muted"),
       "cho": ("Chờ đo", "warn"), "dong_y": ("BGĐ đồng ý", "ok"), "bac": ("BGĐ bác", "bad")}


def vung() -> html.Div:
    if not quyen.la_bgd(current_user):
        return html.Div(id="dtt-vung-so", style=AN)
    return html.Div(html.Div(id="dtt-so-than"), id="dtt-vung-so", style=AN)


# ------------------------------------------------------------------ bảng điểm
def _tien(v: float) -> str:
    return f"{v:.3f}".replace(".", ",")


def _the_chi_so(d: dict) -> html.Div:
    ai = [r for r in d["luot"] if r["ai"]]
    moi, truoc = (ai[0] if ai else None), (ai[1] if len(ai) > 1 else None)

    def so_sanh(chu) -> str:
        return f"Lượt trước: {chu(truoc)}" if truoc else ("Chưa có lượt trước để so" if moi else "Chưa có lượt nào dùng AI")

    dat = lambda r: f"{r['ai']['dat_ngay']}/{r['ai']['nop']}"                                      # noqa: E731
    dong_y, bac = sum(r["dong_y"] for r in d["luot"]), sum(r["bac"] for r in d["luot"])
    tot = sum(1 for v in d["chuyen"].values() if v == "tot")
    return html.Div([
        kpi("Đạt ngay lần đầu", dat(moi) if moi else "–", so_sanh(dat)),
        kpi("Số lần bị bắt lỗi", str(moi["ai"]["bi_bat"]) if moi else "–", so_sanh(lambda r: r["ai"]["bi_bat"])),
        kpi("Chi phí một lượt (USD)", _tien(moi["chi_phi"]) if moi else "–", so_sanh(lambda r: _tien(r["chi_phi"]))),
        kpi("Ban Giám đốc đồng ý", f"{dong_y}/{dong_y + bac}" if dong_y + bac else "–", "Trên số phương án đã cho ý kiến" if dong_y + bac else "Chưa cho ý kiến phương án nào"),
        kpi("Phương án đã đi thật", str(len(d["chuyen"])), f"{tot} chuyến bán tốt hơn đà chung" if d["chuyen"] else "Chưa có nhật ký khớp phương án"),
    ], className="kpi-row")


def _cot(ten: str, truong: str, rong: int = 100, giai: str = "", so_kieu=None) -> dict:
    c = {"headerName": ten, "field": truong, "minWidth": rong, "flex": 1}
    if giai:
        c.update(headerName=f"{ten} ⓘ", headerTooltip=giai, headerClass="co-chu-thich")
    if so_kieu:
        c.update(type="numericColumn", valueFormatter=so_kieu)
    return c


def _bang_luot(luot: list[dict]):
    if not luot:
        return html.Div("Chưa chạy lượt nào. Sang tab Đội AI thị trường và bấm “Cho đội AI chạy”.", className="desc")
    dong = [{"luot": f"{r['luc']:%d/%m %H:%M}", "tt": TRANG_THAI.get(r["trang_thai"], r["trang_thai"]), "ai_lap": {"ai": "AI", "luat": "Luật"}.get(r["nguon"], "–"),
             "pa": r["so_pa"], "dat": f"{r['ai']['dat_ngay']}/{r['ai']['nop']}" if r["ai"] else "–", "bat": r["ai"]["bi_bat"] if r["ai"] else None,
             "bu": r["bu_luat"], "usd": r["chi_phi"], "phut": r["phut"], "yk": f"{r['dong_y']} / {r['bac']}" if r["dong_y"] + r["bac"] else "–", "di": r["da_di"]} for r in luot]
    cot = [_cot("Lượt", "luot", 120), _cot("Trạng thái", "tt", 100), _cot("Ai lập", "ai_lap", 80), _cot("Phương án", "pa", 95, so_kieu=SO),
           _cot("Đạt ngay", "dat", 95, "AI nộp bao nhiêu phương án.\nBao nhiêu cái qua được soát ngay vòng đầu."),
           _cot("Bị bắt lỗi", "bat", 95, "Tổng số lần Phản biện bắt lỗi một phương án, cộng mọi vòng.\nCàng ít càng tốt.", SO),
           _cot("Bù theo luật", "bu", 95, "Phòng mà AI làm không đạt nên máy lập thay.", SO), _cot("USD", "usd", 80, so_kieu={"function": "params.value == null ? '' : Number(params.value).toFixed(3).replace('.', ',')"}),
           _cot("Phút", "phut", 75, "Thời gian làm việc, không tính lúc tạm dừng.", SO_1), _cot("Đồng ý / Bác", "yk", 100), _cot("Đã đi", "di", 75, "Phương án có nhật ký thị trường đúng phòng, đúng phường trong tuần đó.", SO)]
    g = bang("dtt-so-luot", cot)
    g.rowData = dong
    return g


def _loi_hay_mac(luot: list[dict]):
    ai = [r for r in luot if r["ai"]]
    tong = sum((r["ai"]["loi"] for r in ai), Counter())
    if not tong:
        return html.Div("Chưa ghi nhận lỗi nào." if ai else "Chưa có lượt nào dùng AI.", className="desc")
    moi = ai[0]["ai"]["loi"]
    return html.Table([html.Thead(html.Tr([html.Th("Loại lỗi"), html.Th("Lượt mới nhất"), html.Th(f"Cộng {len(ai)} lượt")])),
                       html.Tbody([html.Tr([html.Td(ten), html.Td(moi.get(ten, 0)), html.Td(n)]) for ten, n in tong.most_common()])], className="doi-so-loi")


# ------------------------------------------------------------------ trí nhớ
def _dang_cam(cam: list[dict]) -> html.Div:
    if not cam:
        return html.Div("Chưa có chỗ nào bị cấm. Bấm “Bác” ở một phương án thì chỗ đó hiện ở đây.", className="desc")
    return html.Ul([html.Li([html.B(f"{c['phong']} · {c['phuong']}"), f": {c['ly_do']}. Bác ngày {c['luc']:%d/%m}, giao lại được sau {c['het']:%d/%m}."]) for c in cam])


def _bai_hoc(d: dict) -> html.Div:
    if not d["bai_hoc"]:
        return html.Div("Đội chưa có bài học nào. Đội học từ hai thứ: nhật ký thị trường ghi sau mỗi buổi đi, và nút Đồng ý / Bác ở từng phương án.", className="desc")
    theo: dict[str, list] = {}
    for b in d["bai_hoc"]:                                   # đã xếp mới nhất trước nên phường có bài mới đứng đầu
        theo.setdefault(b["phuong"], []).append(b)
    o = []
    for phuong, ds in theo.items():
        dong = [html.Li([html.Span(BAI.get(b["loai"], (b["loai"], "muted"))[0], className="badge " + BAI.get(b["loai"], (b["loai"], "muted"))[1]), " ", b["chu"]]) for b in ds]
        o.append(html.Div([html.B(f"{phuong} ({len(ds)})"), html.Ul(dong)], className="doi-so-o"))
    return html.Div(o, className="doi-so-luoi")


def _da_doi(doi: list[tuple]):
    if not doi:
        return html.Div("Chưa lần nào. Khi AI giao lại chỗ đã bị bác, hay dựa vào số đang bị nghi, máy chặn lại và ghi ở đây.", className="desc")
    return html.Ul([html.Li(f"{luc:%d/%m %H:%M} · {chu}") for luc, chu in doi])


def _giai_thich():
    return chu_giai("Đọc trang này thế nào", [
        ("Đội có khá lên không", "Xem “Đạt ngay lần đầu” tăng và “Số lần bị bắt lỗi” giảm qua các lượt. Một hai lượt chưa nói lên gì, vì AI mỗi lần trả lời khác nhau."),
        ("Phương án đúng hay không", "Chỉ kết quả đi thật mới trả lời được: cần nhật ký thị trường sau buổi đi, rồi chờ đủ 14 ngày để so số bán."),
        ("Đội nhớ bằng cách nào", "Mô hình AI không tự nhớ. Mỗi lượt, máy tính lại bài học từ nhật ký và ý kiến rồi đưa vào hồ sơ phường cho AI đọc."),
        ("Bác phương án", f"Chỗ bị bác thì {hoc.BAC_NGAY} ngày không giao lại phòng đó vào phường đó, kể cả phương án lập theo luật."),
        ("Nhật ký bị loại", "Nhật ký có số cao bất thường hoặc giống hệt nhau không được dùng để học."),
    ])


def ve(d: dict) -> list:
    bo = f" Đã bỏ {d['bo_nhat_ky']} bản vì số bị nghi sai." if d["bo_nhat_ky"] else ""
    return [
        card([_the_chi_so(d), _bang_luot(d["luot"]), html.H4("AI hay sai ở đâu"), _loi_hay_mac(d["luot"]), _giai_thich()],
             title="Bảng điểm đội AI", desc=f"{so.SO_LUOT} lượt gần nhất. Điểm tính lại từ nhật ký làm việc thật của từng lượt."),
        card([html.H4("Đang không giao lại"), _dang_cam(d["cam"]), html.H4("Bài học theo phường"), _bai_hoc(d), html.H4("Trí nhớ đã chặn phương án"), _da_doi(d["doi"])],
             title="Sổ trí nhớ của đội", desc=f"Đúng những gì lượt chạy kế tiếp sẽ đọc. Đang dùng {d['so_nhat_ky']} bản nhật ký trong 90 ngày.{bo}"),
        card(tn.danh_sach_tri_nho(toi_da=40),
             title="Kho trí nhớ tích lũy (Toàn Đà Nẵng & Khu vực)",
             desc="Quy tắc tổng quan BGĐ dạy, kinh nghiệm khu vực từ Nhật ký và bài AI tự học 14 ngày."),
    ]


# ------------------------------------------------------------------ callback (chỉ Ban Giám đốc)
def cb_nap(tab):
    if tab != "so":
        return no_update
    if not quyen.la_bgd(current_user):
        raise PreventUpdate
    return ve(so.so_cua_doi(gio_viet_nam()))


def register(app):
    callback_can_quyen(app, "duoc_di_thi_truong")(Output("dtt-so-than", "children"), Input("dtt-tab", "value"))(cb_nap)     # quyền Ban Giám đốc kiểm thêm trong hàm
