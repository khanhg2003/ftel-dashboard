"""Bản đồ đi thị trường (chi nhánh DNG), đợt 1: đăng ký khu, link cá nhân cho sale, ghi điểm có vị trí, theo dõi và đo đi trùng.

Đề án CEO duyệt 29/11/2026. Quy tắc đã chốt: ô vuông ~200 m; ô "đã đi" khi một buổi có từ 3 lượt ghi điểm hợp lệ (sai số vị trí <= 100 m) trong ô;
màu ô tính theo lần PHÒNG KHÁC đi gần nhất (đỏ <= 14 ngày hoặc đang giữ trong ngày, chung cư 30 ngày; vàng 15-30; xanh còn lại); chính phòng mình đi lại chỉ nhắc.
Chỉ THÊM bảng mới (`tt_*`), không đọc / sửa số liệu hay công thức nào của app. Không thu tên, số điện thoại khách.
"""
