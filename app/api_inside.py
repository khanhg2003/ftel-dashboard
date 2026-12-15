"""Đường nhận dữ liệu đồng bộ từ tiện ích trình duyệt đang mở inside.fpt.net, và đường tải tiện ích.

`POST /api/inside/dong-bo` xác thực bằng mã đồng bộ riêng từng tài khoản (header Authorization: Bearer ...), không cần
phiên đăng nhập. Logic nằm ở `app/ingest/inside_dong_bo.py`.
"""
from __future__ import annotations

from flask import Blueprint, Response, jsonify, request

from app.ingest import inside_dong_bo as ib

bp = Blueprint("api_inside", __name__)
TOI_DA_BYTE = 60 * 1024 * 1024


def _tra(du_lieu: dict, ma: int = 200):
    r = jsonify(du_lieu)
    r.status_code = ma
    r.headers["Cache-Control"] = "no-store"
    return r


@bp.route("/api/inside/dong-bo", methods=["POST", "OPTIONS"])
def dong_bo():
    from app.auth import ghi_log_cho

    if request.method == "OPTIONS":                      # tiện ích gọi từ service worker, không qua CORS; để cho an toàn
        return Response(status=204, headers={"Access-Control-Allow-Origin": "*",
                                             "Access-Control-Allow-Headers": "Content-Type, Authorization",
                                             "Access-Control-Allow-Methods": "POST, OPTIONS"})
    if not ib.cau_hinh()["bat"]:
        return _tra({"ok": False, "loi": "Tính năng đồng bộ từ inside đang tắt."}, 403)
    token = request.headers.get("Authorization", "")
    token = token[7:].strip() if token.startswith("Bearer ") else ""
    d = request.get_json(silent=True) or {}
    loai = str(d.get("loai") or "")
    if loai not in ib.LOAI:
        return _tra({"ok": False, "loi": "Loại dữ liệu không đúng."}, 400)
    nguoi = ib.kiem_ma(token, loai)
    if not nguoi:
        return _tra({"ok": False, "loi": "Mã đồng bộ không hợp lệ hoặc tài khoản không được nạp loại dữ liệu này. Tải lại tiện ích trên trang Nạp dữ liệu."}, 403)
    if (request.content_length or 0) > TOI_DA_BYTE:
        return _tra({"ok": False, "loi": "Dữ liệu quá lớn."}, 413)
    try:
        if d.get("thu"):
            kq = ib.thu(loai, d.get("dong") or [])
            tl = "chưa đủ dữ liệu cũ để so" if kq["trung_khop"] is None else f"trùng {kq['trung_khop']:.0%} hợp đồng đã có"
            return _tra({"ok": True, "chi_tiet": kq,
                         "thong_bao": f"[Kiểm tra, chưa lưu] {ib.TEN_LOAI[loai]}: {kq['dong']} dòng, {tl}."})
        kq = ib.luu(loai, d.get("dong") or [], nguoi)
        ghi_log_cho(nguoi, "inside_dong_bo", f"{loai}: {kq['dong']} dòng, thêm {kq['them_moi']}, cập nhật {kq['cap_nhat']}")
        return _tra({"ok": True, "chi_tiet": kq, "thong_bao": ib.thong_bao(loai, kq)})
    except ib.LoiDongBo as e:
        return _tra({"ok": False, "loi": str(e)}, 400)
    except Exception:                                    # noqa: BLE001 - không để lộ chi tiết kỹ thuật ra ngoài
        return _tra({"ok": False, "loi": "App gặp lỗi khi lưu. Thử lại sau ít phút hoặc báo quản trị."}, 500)


@bp.get("/api/inside/tai-tien-ich")
def tai_tien_ich():
    """Tải gói tiện ích đã gắn sẵn mã đồng bộ của CHÍNH tài khoản đang đăng nhập (không chia sẻ gói này)."""
    from flask_login import current_user

    from app.auth import ghi_log

    if not current_user.is_authenticated or not all(current_user.duoc_nap(x) for x in ib.LOAI):
        return _tra({"ok": False}, 403)
    ghi_log("inside_tai_tien_ich", "")
    goc = request.host_url.rstrip("/")
    if goc.startswith("http://") and "localhost" not in goc and "127.0.0.1" not in goc:
        goc = "https://" + goc[len("http://"):]
    return Response(ib.tien_ich_zip(ib.tao_ma(current_user.username), goc), mimetype="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="ftel_dong_bo_inside.zip"',
                             "Cache-Control": "no-store"})
