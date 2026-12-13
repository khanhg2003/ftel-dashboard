"""Trang và đường ghi điểm cho SALE (không đăng nhập): xác thực bằng mã trong link cá nhân (`app/thi_truong/link.py`), điện thoại gắn từ lượt ghi điểm đầu tiên.

GET  /thi-truong/s/<mã>      : trang nhẹ cho điện thoại (không phải Dash). GET /thi-truong/sale.js : mã của trang.
POST /api/thi-truong/toi     : {ma, may} -> tên, buổi và khu HÔM NAY của chính người đó, số điểm đã ghi.
POST /api/thi-truong/diem    : {ma, may, diem: [...]} -> kết quả từng điểm. Gửi lại cùng điểm không ghi trùng.
GET  /thi-truong/nen/z/x/y.png : ảnh nền OpenStreetMap tải hộ, chỉ vùng Đà Nẵng - Quảng Nam (công khai, không có dữ liệu app).
GET  /thi-truong/ha-tang     : hộp cáp trong khung đang xem. KHÔNG dành cho sale: cần đăng nhập Ban Giám đốc hoặc trưởng phòng.
Chỉ trả dữ liệu của đúng người cầm link, không có số liệu kinh doanh. Công tắc "mở" tắt thì mọi lệnh đều bị từ chối.
"""
from __future__ import annotations

from pathlib import Path

from flask import Blueprint, Response, jsonify, request

bp = Blueprint("api_thi_truong", __name__)
_WEB = Path(__file__).resolve().parent / "thi_truong" / "web"
TOI_DA_BYTE_NHAN = 64_000


def _tep(ten: str, kieu: str) -> Response:
    return Response((_WEB / ten).read_text(encoding="utf-8"), mimetype=kieu,
                    headers={"Cache-Control": "no-cache", "Referrer-Policy": "strict-origin-when-cross-origin", "X-Robots-Tag": "noindex"})


@bp.get("/thi-truong/s/<ma>")
def trang_sale(ma: str):
    return _tep("sale.html", "text/html")


@bp.get("/thi-truong/sale.js")
def sale_js():
    return _tep("sale.js", "application/javascript")


@bp.get("/thi-truong/nen/<int:z>/<int:x>/<int:y>.png")
def nen(z: int, x: int, y: int):
    """Ảnh nền bản đồ tải hộ (chỉ vùng Đà Nẵng - Quảng Nam, xem app/thi_truong/nen.py)."""
    from app.thi_truong import nen as bn
    anh = bn.lay_o(z, x, y)
    if anh is None:
        return Response(status=404)
    return Response(anh, mimetype="image/png", headers={"Cache-Control": "public, max-age=604800"})


@bp.get("/thi-truong/ha-tang")
def lop_ha_tang():
    """Hộp cáp trong khung bản đồ đang xem. Cần đăng nhập, CHỈ Ban Giám đốc và trưởng phòng (khi mục đã mở); link của sale không gọi được."""
    from flask_login import current_user

    from app.thi_truong import ha_tang, quyen
    if not current_user.is_authenticated or not quyen.duoc_vao(current_user):
        return jsonify({"ok": False}), 403
    try:
        nam, tay, bac, dong = (float(request.args[k]) for k in ("s", "w", "n", "e"))
        phong = int(request.args["z"]) if "z" in request.args else None          # có z = đang nhìn xa, gộp cụm
    except (KeyError, ValueError):
        return jsonify({"ok": False}), 400
    kq = jsonify({"ok": True, **ha_tang.trong_khung(nam, tay, bac, dong, phong)})
    kq.headers["Cache-Control"] = "no-store"
    return kq


@bp.route("/api/thi-truong/dong-bo-ha-tang", methods=["POST", "OPTIONS"])
def dong_bo_ha_tang():
    """Nhận dữ liệu hộp cáp gửi trực tiếp từ trình duyệt đang mở http://map.fpt.net (chỉ BGĐ có mã hợp lệ)."""
    from flask_login import current_user

    from app.thi_truong import doc_nguon, ha_tang, quyen
    from app.thoi_gian import gio_viet_nam

    origin = request.headers.get("Origin", "")
    cho_phep = origin in ("http://map.fpt.net", "https://map.fpt.net") or origin.startswith(("chrome-extension://", "extension://"))
    cors = {
        "Access-Control-Allow-Origin": origin if cho_phep else "http://map.fpt.net",
        "Access-Control-Allow-Methods": "POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, Authorization",
    }
    if request.method == "OPTIONS":
        return Response(status=204, headers=cors)

    auth = request.headers.get("Authorization", "")
    token = auth[7:].strip() if auth.startswith("Bearer ") else ""
    nguoi = ha_tang.kiem_ma_dong_bo(token)
    if not nguoi and current_user.is_authenticated and quyen.la_bgd(current_user):
        nguoi = current_user.username
    if not nguoi:
        return Response(jsonify({"ok": False, "loi": "Mã đồng bộ không hợp lệ hoặc không có quyền Ban Giám đốc."}).get_data(),
                        status=403, mimetype="application/json", headers=cors)
    if (request.content_length or 0) > 12 * 1024 * 1024:
        return Response(jsonify({"ok": False, "loi": "Dữ liệu quá lớn (>12 MB)."}).get_data(),
                        status=413, mimetype="application/json", headers=cors)
    d = request.get_json(silent=True) or {}
    try:
        tb = ha_tang.dong_bo_bang(d.get("nhanh") or {}, nguoi, gio_viet_nam())
        return Response(jsonify({"ok": True, "thong_bao": tb}).get_data(),
                        status=200, mimetype="application/json", headers=cors)
    except doc_nguon.LoiNguon as e:
        return Response(jsonify({"ok": False, "loi": str(e)}).get_data(),
                        status=400, mimetype="application/json", headers=cors)


@bp.get("/api/thi-truong/tai-tien-ich-map")
def tai_tien_ich_map():
    """Tải gói tiện ích Chrome cầu nối (chỉ Ban Giám đốc)."""
    from flask_login import current_user

    from app.thi_truong import ha_tang, quyen

    if not current_user.is_authenticated or not quyen.la_bgd(current_user):
        return jsonify({"ok": False}), 403
    return Response(
        ha_tang.dong_bo_extension_zip(),
        mimetype="application/zip",
        headers={"Content-Disposition": 'attachment; filename="ftel_dong_bo_map.zip"', "Cache-Control": "no-store"},
    )


def _xac_thuc():
    """(dữ liệu gửi lên, link, giờ VN) hoặc (None, phản hồi lỗi, None)."""
    from app.thi_truong import cai_dat, danh_muc, link
    from app.thoi_gian import gio_viet_nam

    def loi(chu: str, ma: int = 403):
        return None, (jsonify({"ok": False, "loi": chu}), ma), None
    if (request.content_length or 0) > TOI_DA_BYTE_NHAN:
        return loi("Dữ liệu gửi lên quá lớn.", 413)
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        return loi("Yêu cầu không hợp lệ.", 400)
    lk = link.doc_link(str(d.get("ma") or ""))
    if lk is None:
        return loi("Link này không còn dùng được. Nhờ trưởng phòng gửi link mới.")
    if not cai_dat.doc()["mo"]:
        return loi("Mục Đi thị trường đang tắt.")
    now = gio_viet_nam()
    if lk["acc_norm"] not in {x["acc_norm"] for x in danh_muc.ds_sale(lk["phong"], now.date())}:
        return loi("Bạn không còn trong danh sách sale của phòng này. Liên hệ trưởng phòng.")
    return d, lk, now


def _khac_may(lk: dict, may: str) -> bool:
    from app.thi_truong import link
    return bool(lk["may_bam"]) and lk["may_bam"] != link.bam_may(may)


LOI_KHAC_MAY = "Link này đã gắn với một điện thoại khác (hoặc trình duyệt khác). Nhờ trưởng phòng bấm “Gỡ máy” rồi mở lại."


@bp.post("/api/thi-truong/toi")
def toi():
    from app.thi_truong import buoi, cai_dat, diem, o_luoi
    from app.phan_tich import ten_xa
    d, lk, now = _xac_thuc()
    if d is None:
        return lk
    if _khac_may(lk, str(d.get("may") or "")):
        return jsonify({"ok": False, "loi": LOI_KHAC_MAY}), 403
    b = buoi.buoi_cua_sale(lk["acc_norm"], now.date(), now)
    khu = [{"ten": k["ten"], "phuong": ten_xa(k["phuong"]), "loai": k["loai"], "o": sorted(k["o"]), "lat": k["lat"], "lon": k["lon"], "trang_thai": k["trang_thai"]}
           for k in (b["khu"] if b else []) if k["trang_thai"] != "tu_choi"]
    return jsonify({"ok": True, "ten": lk["ho_ten"], "phong": lk["phong"], "ngay": f"{now:%d/%m/%Y}", "co_buoi": b is not None, "khu": khu,
                    "dem": diem.so_diem_hom_nay(lk["acc_norm"], now.date()), "luoi": o_luoi.hang_so(), "viec": [list(x) for x in diem.HANH_DONG.items()], "doi_thu": list(diem.DOI_THU),
                    "sai_so_toi_da": cai_dat.doc()["sai_so_toi_da"], "ban_kinh_chung_cu": cai_dat.doc()["ban_kinh_chung_cu"]})


@bp.post("/api/thi-truong/diem")
def ghi_diem():
    from app.thi_truong import diem, link
    d, lk, now = _xac_thuc()
    if d is None:
        return lk
    ds = d.get("diem")
    if not isinstance(ds, list) or not ds:
        return jsonify({"ok": False, "loi": "Không có điểm nào."}), 400
    if not link.gan_may(lk["id"], str(d.get("may") or ""), now):
        return jsonify({"ok": False, "loi": LOI_KHAC_MAY}), 403
    kq = diem.ghi_diem(lk, ds, now)
    return jsonify({"ok": True, "kq": kq, "dem": diem.so_diem_hom_nay(lk["acc_norm"], now.date())})
