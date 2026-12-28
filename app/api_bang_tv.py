"""Màn hình TV bảng thi đua: trang CHỈ XEM, không đăng nhập, xác thực bằng mã trong link (`app/bang_tv.py`).

GET /tv/<mã>      : trang chiếu TV (không phải Dash).  GET /tv/tv.js, /tv/hieu_ung.js, /tv/tv.css, ảnh nền / huy hiệu : phần tĩnh của trang (không có số liệu).
GET /tv/<mã>/so   : số liệu cho trang (tên phòng, mã account, số online và mục tiêu phòng).
Mã sai hoặc đã bị cấp lại đều trả cùng một 404. Không nhận tham số nào khác nên link không mở rộng được phạm vi.
"""
from __future__ import annotations

from pathlib import Path

from flask import Blueprint, Response, jsonify

from app import bang_tv

bp = Blueprint("api_bang_tv", __name__)
_WEB = Path(__file__).resolve().parent / "bang_tv_web"
_CHUNG = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex"}


def _tep(ten: str, kieu: str) -> Response:
    return Response((_WEB / ten).read_bytes(), mimetype=kieu, headers=_CHUNG)


@bp.get("/tv/tv.js")
def tv_js():
    return _tep("tv.js", "application/javascript")


@bp.get("/tv/hieu_ung.js")
def hieu_ung_js():
    return _tep("hieu_ung.js", "application/javascript")


@bp.get("/tv/tv.css")
def tv_css():
    return _tep("tv.css", "text/css")


@bp.get("/tv/<any('nen.jpg', 'bong.png', 'huy1.png', 'huy2.png', 'huy3.png'):ten>")
def anh(ten: str):
    """Ảnh nền, bóng và huy hiệu của màn hình (không chứa số liệu)."""
    return _tep(ten, "image/jpeg" if ten.endswith(".jpg") else "image/png")


@bp.get("/tv/<ma>")
def trang(ma: str):
    if not bang_tv.dung_ma(ma):
        return Response("Link không còn dùng được.", status=404, headers=_CHUNG)
    return _tep("tv.html", "text/html")


@bp.get("/tv/<ma>/so")
def so_lieu(ma: str):
    if not bang_tv.dung_ma(ma):
        return jsonify({"ok": False}), 404
    kq = jsonify({"ok": True, "du_lieu": bang_tv.du_lieu()})
    kq.headers.update(_CHUNG)
    return kq
