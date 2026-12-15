"""Thẻ "Đồng bộ thẳng từ inside" ở trang Nạp dữ liệu: tải tiện ích 1 lần, sau đó chỉ cần bấm nút ngay trên inside."""
from __future__ import annotations

from dash import html
from flask_login import current_user
from sqlalchemy import select

from app.db import session_scope
from app.ingest import inside_dong_bo as ib
from app.models import UploadBatch
from app.ui.components import card, ghi_chu

CACH_LAM = [
    "Cài một lần: bấm \"Tải tiện ích\", giải nén, vào chrome://extensions (Edge: edge://extensions), bật \"Chế độ nhà phát triển\", chọn \"Tải tiện ích đã giải nén\". Có bản mới thì tải lại và bấm biểu tượng tải lại ở thẻ của tiện ích.",
    "Mỗi lần dùng: đăng nhập inside ở một thẻ của cùng trình duyệt, rồi quay lại đây bấm \"Đồng bộ ngay\". App lấy Internet, Truyền hình, Camera cùng lúc và báo kết quả từng loại.",
    "Phạm vi lấy theo tài khoản inside đang đăng nhập: tài khoản Đà Nẵng ra số Đà Nẵng, tài khoản Quảng Nam ra số Quảng Nam. Muốn cập nhật cả hai thì đổi tài khoản inside rồi bấm thêm một lần.",
    "Muốn thử trước thì bấm \"Kiểm tra (không lưu)\".",
]


def _lan_dong_bo_gan_day() -> list:
    try:
        with session_scope() as s:
            ds = s.execute(select(UploadBatch).where(UploadBatch.file_name.like(f"{ib.TIEN_TO_FILE}%"))
                           .order_by(UploadBatch.id.desc()).limit(3)).scalars().all()
            return [f"{ib.TEN_LOAI.get(b.dataset, b.dataset)}: {b.rows_valid:,} dòng · {b.uploaded_at:%d/%m %H:%M} · {b.uploaded_by}"
                    .replace(",", ".") for b in ds]
    except Exception:                                   # noqa: BLE001 - thẻ phụ, không làm hỏng trang nạp
        return []


def the_dong_bo():
    """None nếu tính năng tắt hoặc tài khoản không được nạp đủ ba loại bán hàng."""
    ham = getattr(current_user, "duoc_nap", None)
    if not callable(ham) or not ib.cau_hinh()["bat"] or not all(ham(x) for x in ib.LOAI):
        return None
    gan = _lan_dong_bo_gan_day()
    return card([
        html.Ol([html.Li(c) for c in CACH_LAM], className="ds-huong-dan"),
        html.Div([html.Button("Đồng bộ ngay", id="ins-chay", className="btn primary"),
                  html.Button("Kiểm tra (không lưu)", id="ins-thu", className="btn"),
                  html.A("Tải tiện ích đồng bộ (.zip)", href="/api/inside/tai-tien-ich", className="btn")],
                 style={"margin": "8px 0", "display": "flex", "gap": "8px", "flexWrap": "wrap"}),
        html.Div(id="ins-tb", className="desc", style={"minHeight": "20px"}),
        ghi_chu("Gói tải về đã gắn mã riêng của tài khoản bạn: đừng gửi cho người khác. App chỉ nhận dữ liệu khi cùng phạm vi với "
                "dữ liệu đã có; chọn nhầm loại dịch vụ thì không lưu gì."),
        html.Div([html.B("Lần đồng bộ gần đây: "), " · ".join(gan) if gan else "chưa có"], className="desc"),
    ], title="Đồng bộ thẳng từ inside (không cần tải Excel)",
        desc="Thay cho việc tải 3 file Excel ở inside rồi nạp lại. Bấm 1 nút ngay trên inside là App tự cập nhật.")
