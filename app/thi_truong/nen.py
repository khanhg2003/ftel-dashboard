"""Ảnh nền bản đồ OpenStreetMap tải HỘ qua máy chủ app: DNS của một số mạng (vd bộ định tuyến VNPT, đo 29/11/2026) không phân giải được tile.openstreetmap.org
nên trình duyệt tải thẳng thì bản đồ trắng. Theo chính sách dùng ô ảnh của OSM: tên ứng dụng riêng ở User-Agent (không kèm thông tin công ty), nhớ tạm ít nhất 7 ngày,
không tải trước. Chỉ nhận ô nằm trong vùng Đà Nẵng - Quảng Nam và có trần số lần gọi ra mỗi phút nên không dùng làm cổng chuyển tiếp được."""
from __future__ import annotations

import math
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict

from app.thi_truong.o_luoi import KHUNG

NGUON = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
TEN_UNG_DUNG = "field-map-viewer/1.0"
PHONG_TO = (10, 19)
NHO_GIAY = 7 * 24 * 3600
TOI_DA_O_NHO = 3000                 # mỗi ô vài chục KB: tối đa cỡ vài chục MB trong bộ nhớ
TOI_DA_GOI_MOI_PHUT = 900

_nho: OrderedDict[tuple, tuple[float, bytes]] = OrderedDict()
_goi: list[float] = []
_khoa = threading.Lock()


def _vi(y: int, n: int) -> float:
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))


def trong_vung(z: int, x: int, y: int) -> bool:
    """Ô ảnh (z, x, y) hợp lệ và chạm vào khung Đà Nẵng - Quảng Nam."""
    if not PHONG_TO[0] <= z <= PHONG_TO[1]:
        return False
    n = 2 ** z
    if not (0 <= x < n and 0 <= y < n):
        return False
    tay, dong = x / n * 360 - 180, (x + 1) / n * 360 - 180
    bac, nam = _vi(y, n), _vi(y + 1, n)
    return not (dong < KHUNG["kinh"][0] or tay > KHUNG["kinh"][1] or bac < KHUNG["vi"][0] or nam > KHUNG["vi"][1])


def _tai(z: int, x: int, y: int) -> bytes | None:
    req = urllib.request.Request(NGUON.format(z=z, x=x, y=y), headers={"User-Agent": TEN_UNG_DUNG})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            return r.read()
    except (urllib.error.URLError, TimeoutError, OSError):
        return None


def lay_o(z: int, x: int, y: int) -> bytes | None:
    """PNG của ô ảnh, lấy từ bộ nhớ tạm hoặc tải từ OSM. None nếu ngoài vùng, quá trần hoặc không tải được."""
    if not trong_vung(z, x, y):
        return None
    khoa, nay = (z, x, y), time.time()
    with _khoa:
        co = _nho.get(khoa)
        if co and nay - co[0] < NHO_GIAY:
            _nho.move_to_end(khoa)
            return co[1]
        _goi[:] = [t for t in _goi if nay - t < 60]
        if len(_goi) >= TOI_DA_GOI_MOI_PHUT:
            return co[1] if co else None
        _goi.append(nay)
    anh = _tai(z, x, y)
    if anh is None:
        return co[1] if co else None          # OSM lỗi: dùng bản cũ nếu có
    with _khoa:
        _nho[khoa] = (nay, anh)
        _nho.move_to_end(khoa)
        while len(_nho) > TOI_DA_O_NHO:
            _nho.popitem(last=False)
    return anh
