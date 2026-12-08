"""Form Nhật ký thị trường: bốn bước ngắn, chủ yếu bấm chọn. Chỉ dựng giao diện; luật và quyền ở `app/thi_truong/nhat_ky.py`.
Chuyển bước, thanh thị phần và dấu đã điền do `assets/nhat_ky.js` làm ngay trên trình duyệt (mọi bước luôn nằm trong trang nên không mất chữ đã nhập)."""
from __future__ import annotations

from datetime import date

from dash import dcc, html
from flask_login import current_user

from app.thi_truong import danh_muc, quyen
from app.thi_truong import nhat_ky as nk
from app.thi_truong import nhat_ky_mau as mau
from app.thi_truong import nhat_ky_tong_hop as th
from app.ui.components import alert, field

BUOC = ("Kết quả buổi đi", "Đối thủ", "Khách và dân cư", "Cơ hội, đề xuất")


def _chu(v) -> str:
    return "" if v is None else str(v)


def _o_so(khoa: str, nhan: str, goi_y: str, gia_tri) -> html.Div:
    return html.Div([html.Label(nhan), dcc.Input(id={"type": "nk-so", "k": khoa}, type="text", inputMode="numeric", value=_chu(gia_tri), className="inp nk-so",
                                                 autoComplete="off", maxLength=5, placeholder="–"), html.Div(goi_y, className="nk-goi-y") if goi_y else None],
                    className="nk-o", **{"data-k": khoa})


def _muc(nhan: str, *noi_dung, goi_y: str = "") -> html.Div:
    return html.Div([html.Div([html.B(nhan), html.Span(goi_y, className="nk-goi-y") if goi_y else None], className="nk-muc-dau"), *noi_dung], className="nk-muc")


def _nhieu(khoa: str, them: dict, goi_y: str = "") -> html.Div:
    nhan, ds = mau.CHON[khoa]
    return _muc(nhan, dcc.Checklist(id={"type": "nk-nhieu", "k": khoa}, options=[{"label": t, "value": m} for m, t in ds.items()], value=them.get(khoa, []),
                                    className="nk-chips", inline=True), goi_y=goi_y)


def _mot(khoa: str, nhan: str, ds: dict, gia_tri: str) -> html.Div:
    return _muc(nhan, dcc.RadioItems(id={"type": "nk-mot", "k": khoa}, options=[{"label": t, "value": m} for m, t in ds.items()], value=gia_tri or None,
                                     className="nk-chips", inline=True))


def _o_chu(khoa: str, them: dict, nhieu_dong: bool = False) -> html.Div:
    nhan, goi_y, dai = mau.CHU[khoa]
    o = (dcc.Textarea(id={"type": "nk-chu", "k": khoa}, value=them.get(khoa, ""), maxLength=dai, placeholder=goi_y, className="inp nk-chu-dai") if nhieu_dong else
         dcc.Input(id={"type": "nk-chu", "k": khoa}, type="text", value=them.get(khoa, ""), maxLength=dai, placeholder=goi_y, className="inp", autoComplete="off"))
    return _muc(nhan, o)


def _buoc1(cu: dict, them: dict, td: dict) -> list:
    so = [_o_so(k, nhan, goi_y, cu.get(k)) for k, (nhan, goi_y) in mau.KET_QUA.items()]
    nhac = (f"Sale đã bấm trên điện thoại: {td['gap_khach']} lần “Gặp khách”, {td['tiem_nang']} lần “Khách tiềm năng”. Dùng để đối chiếu." if td.get("so_diem") else "")
    return [_muc("Con số của khu này", html.Div(so, className="nk-luoi-so"), html.Div(nhac, className="nk-goi-y") if nhac else None, goi_y="Bắt buộc. Không có thì ghi 0."),
            _mot("tiep_can", "Độ tiếp cận (bắt buộc)", mau.TIEP_CAN, cu.get("tiep_can")),
            _nhieu("ly_do_kho", them, "nếu khó"), _nhieu("gio_de_gap", them), _nhieu("cach_lam", them, "để biết cách nào ra số"), _o_chu("da_chao", them)]


def _dong_gia(i: int, g: dict, hien: bool) -> html.Div:
    o = [html.Div([html.Label("Nhà mạng"), dcc.Dropdown(id={"type": "nk-gia", "i": i, "k": "mang"}, options=list(mau.DOI_THU), value=g.get("mang"), placeholder="Chọn")], className="nk-o")]
    o += [html.Div([html.Label(nhan), dcc.Input(id={"type": "nk-gia", "i": i, "k": k}, type="text", inputMode="numeric", value=_chu(g.get(k)), className="inp",
                                                autoComplete="off", maxLength=7)], className="nk-o") for k, (nhan, _) in mau.O_GIA.items()]
    o.append(html.Div([html.Label("Quà, thiết bị kèm"), dcc.Input(id={"type": "nk-gia", "i": i, "k": "qua"}, type="text", value=g.get("qua", ""), className="inp",
                                                                  maxLength=120, autoComplete="off", placeholder="vd: tặng modem Wi-Fi 6, camera")], className="nk-o nk-o-rong"))
    return html.Div(o, className="nk-gia" + ("" if hien else " an"))


def _buoc2(cu: dict, them: dict) -> list:
    thi_phan = html.Div([_o_so(k, nhan, "", cu.get(k)) for k, nhan in mau.NHA_MANG.items()], className="nk-luoi-so nk-tp")
    gia = them.get("gia", [])
    dong = [_dong_gia(i, gia[i] if i < len(gia) else {}, i < max(1, len(gia))) for i in range(mau.SO_DONG_GIA)]
    return [_muc("Thị phần: trong số hộ gặp được, mấy hộ đang dùng", thi_phan, html.Div(id="nk-thanh"), goi_y="Bắt buộc nếu có gặp được hộ nào."),
            _muc("Giá cước và ưu đãi của đối thủ", *dong, html.Button("+ Thêm gói khác", className="btn nho", type="button", **{"data-them-gia": "1"}), goi_y="Nghe được gói nào ghi gói đó."),
            _nhieu("doi_thu_lam", them), _o_chu("doc_quyen", them)]


def _buoc3(them: dict, ngay: date) -> list:
    thang = [(m, f"T{int(m[5:])}/{m[2:4]}") for m in nk.cac_thang_toi(ngay)] + [("chua_ro", "Chưa rõ")]
    het = them.get("het_han", {})
    o_thang = [html.Div([html.Label(t), dcc.Input(id={"type": "nk-thang", "k": m}, type="text", inputMode="numeric", value=_chu(het.get(m)), className="inp", maxLength=4,
                                                  autoComplete="off", placeholder="–")], className="nk-o") for m, t in thang]
    qt = [_o_so(k, nhan, "", them.get(k)) for k, nhan in mau.QUAN_TAM.items()]
    return [_muc("Hộ dùng mạng khác sẽ hết hạn vào tháng nào", html.Div(o_thang, className="nk-luoi-thang"), goi_y="Ghi số hộ. Rất quý: app nhắc được lúc quay lại."),
            _nhieu("than_phien", them), _nhieu("tu_choi", them), _nhieu("chon_fpt", them, "của hộ đã ký"),
            _nhieu("dan_cu", them), _nhieu("nghe", them), _nhieu("tuoi", them), _nhieu("thoi_quen", them), _nhieu("muc_chi", them),
            _muc("Số hộ hỏi thêm sản phẩm", html.Div(qt, className="nk-luoi-so"))]


def _buoc4(them: dict, ngay: date) -> list:
    thang = [{"label": f"Tháng {int(m[5:])}/{m[:4]}", "value": m} for m in nk.cac_thang_toi(ngay)]
    return [_nhieu("co_hoi", them), _nhieu("vuong", them),
            _mot("quay_lai", "Có nên quay lại khu này không", mau.QUAY_LAI, them.get("quay_lai")),
            _muc("Nên quay lại vào tháng", dcc.Dropdown(id={"type": "nk-mot", "k": "quay_lai_thang"}, options=thang, value=them.get("quay_lai_thang"), placeholder="Chọn tháng (nếu biết)")),
            _nhieu("can_ho_tro", them), _o_chu("ghi_chu", them, True)]


def _ngoai_lich(nay: date) -> html.Div:
    """Các ô chỉ có ở nhật ký ghi cho buổi không đăng ký."""
    phong = quyen.phong_cua(current_user)
    return html.Div([
        field("Phòng", dcc.Dropdown(id={"type": "nk-goc", "k": "phong"}, options=phong, value=phong[0] if len(phong) == 1 else None, placeholder="Chọn phòng")),
        field("Ngày đi", dcc.DatePickerSingle(id={"type": "nk-goc-ngay", "k": "ngay"}, date=nay.isoformat(), max_date_allowed=nay.isoformat(), display_format="DD/MM/YYYY", first_day_of_week=1)),
        field("Phường / xã", dcc.Dropdown(id={"type": "nk-goc", "k": "phuong"}, options=[{"label": p["nhan"], "value": p["gia_tri"]} for p in danh_muc.ds_phuong()], placeholder="Chọn phường")),
        field("Tên khu", dcc.Input(id={"type": "nk-goc", "k": "khu_ten"}, type="text", className="inp", maxLength=120, placeholder="vd: kiệt 12 Lê Độ")),
    ], className="nk-ngoai-lich")


def _dau(goc: dict | None, td: dict, roi: str) -> html.Div:
    if goc is None:
        return alert("Nhật ký cho buổi không đăng ký trước. Lần sau đăng ký buổi đi thì app tự điền phần này.", "info")
    the = []
    if td:
        the = [f"{td['so_sale']} sale", f"{td['so_diem']} điểm đã ghi"] + ([f"{td['gio_dau']} đến {td['gio_cuoi']}"] if td.get("gio_dau") else [])
    return html.Div([html.Div(f"{th.ten_phuong(goc['phuong'])} · {goc['khu_ten']}", className="nk-dau-ten"),
                     html.Div(" · ".join([goc["phong"], f"đi ngày {goc['ngay']:%d/%m/%Y}", *the]), className="nk-goi-y"),
                     html.Div(roi, className="nk-goi-y") if roi else None], className="nk-dau")


def than_form(goc: dict | None, nay: date, td: dict | None = None, roi: str = "") -> list:
    """Nội dung hộp thoại. `goc` = kết quả `nhat_ky.ngu_canh` (None = ngoài lịch)."""
    cu = (goc or {}).get("cu") or {}
    them = cu.get("them", {})
    ngay = goc["ngay"] if goc else nay
    cac = (_buoc1(cu, them, td or {}), _buoc2(cu, them), _buoc3(them, ngay), _buoc4(them, ngay))
    nut = [html.Button([html.Span(str(i), className="nk-so-buoc"), html.Span(ten)], type="button", className="nk-buoc-nut" + (" mo" if i == 1 else ""), **{"data-buoc": str(i)})
           for i, ten in enumerate(BUOC, 1)]
    return [_dau(goc, td or {}, roi), _ngoai_lich(nay) if goc is None else None,
            html.Div(nut, className="nk-thanh-buoc"),
            *[html.Div(noi_dung, className="nk-buoc" + (" mo" if i == 1 else ""), **{"data-buoc": str(i)}) for i, noi_dung in enumerate(cac, 1)],
            html.Div([html.Button("← Bước trước", type="button", className="btn", **{"data-di": "-1"}), html.Button("Bước tiếp →", type="button", className="btn", **{"data-di": "1"})],
                     className="nk-chuyen"),
            html.Div("Chỉ ghi số và đặc điểm chung. Không ghi tên hay số điện thoại khách.", className="nk-goi-y")]
