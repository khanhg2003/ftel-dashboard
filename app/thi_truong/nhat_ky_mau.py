"""Danh mục các ô của Nhật ký thị trường (CEO duyệt mẫu 08/12/2026). Chỉ khai báo, không có logic.

Ô chọn có sẵn là chính, hạn chế gõ tự do, để cộng gộp và cho AI đọc lại được. Mã (khoá) đã lưu vào database: sửa chữ hiển thị thì được, KHÔNG đổi mã.
Phần "triển khai hình ảnh" (sticker, băng rôn) chưa đưa vào vì chủ app chưa có số liệu.
"""
from __future__ import annotations

# khoá cột -> (nhãn, gợi ý dưới ô)
KET_QUA = {"ho_ghe": ("Hộ đã ghé", "Gõ cửa, đứng trước nhà"), "ho_gap": ("Hộ gặp được", "Có người tiếp chuyện"), "ho_tu_van": ("Hộ tư vấn được", "Nghe giới thiệu gói"),
           "ky_nong": ("Hợp đồng ký nóng", "Ký và lên ngay tại nhà"), "data_khtn": ("Khách quan tâm", "Xin được số để chăm tiếp")}
BAT_BUOC = ("ho_gap", "data_khtn")          # hai số phải có để hoàn tất; các số khác ghi thêm được
NHA_MANG = {"tp_fpt": "FPT", "tp_viettel": "Viettel", "tp_vnpt": "VNPT", "tp_khac": "Mạng khác", "tp_chua": "Chưa có mạng"}
MAU_NHA_MANG = {"tp_fpt": "#F37021", "tp_viettel": "#C8102E", "tp_vnpt": "#0066B3", "tp_khac": "#7A6FB0", "tp_chua": "#9AA7B6"}
TIEP_CAN = {"de": "Dễ", "thuong": "Bình thường", "kho": "Khó"}
QUAY_LAI = {"co": "Nên quay lại", "khong": "Không nên", "chua_ro": "Chưa rõ"}
DOI_THU = ("Viettel", "VNPT", "Mạng khác")

# khoá -> (nhãn, {mã: chữ}); chọn được nhiều
CHON = {
    "ly_do_kho": ("Khó vì sao", {"vang": "Vắng nhà", "kin_cong": "Nhà kín cổng", "bao_ve": "Bảo vệ không cho vào", "ngai": "Ngại người lạ"}),
    "gio_de_gap": ("Giờ dễ gặp khách", {"sang": "Sáng", "trua": "Trưa", "chieu": "Chiều", "toi": "Tối", "cuoi_tuan": "Cuối tuần"}),
    "cach_lam": ("Mình đã làm cách nào", {"go_cua": "Gõ cửa từng nhà", "ban_luu_dong": "Bàn bán lưu động", "to_roi": "Phát tờ rơi", "chu_tro": "Qua chủ trọ, ban quản lý",
                                          "dau_moi": "Qua người quen địa phương", "su_kien": "Sự kiện, ưu đãi tại chỗ"}),
    "doi_thu_lam": ("Đối thủ đang làm gì ở đây", {"di_nha": "Sale đi tận nhà", "ban_luu_dong": "Bàn bán lưu động", "khuyen_mai": "Khuyến mãi mạnh", "quang_cao": "Băng rôn, tờ rơi nhiều"}),
    "dan_cu": ("Loại hình dân cư", {"gia_dinh": "Hộ gia đình", "tro_sv": "Trọ sinh viên", "tro_cn": "Trọ công nhân", "kinh_doanh": "Hộ kinh doanh", "chung_cu": "Chung cư",
                                    "van_phong": "Văn phòng, công ty", "luu_tru": "Nhà nghỉ, homestay"}),
    "nghe": ("Nghề nghiệp phổ biến", {"cong_nhan": "Công nhân", "van_phong": "Công chức, văn phòng", "buon_ban": "Buôn bán", "sinh_vien": "Sinh viên", "tu_do": "Lao động tự do",
                                      "du_lich": "Du lịch, dịch vụ", "huu_tri": "Hưu trí", "nong_ngu": "Nông, ngư dân"}),
    "tuoi": ("Tuổi người quyết định", {"duoi_30": "Dưới 30", "30_45": "30 đến 45", "46_60": "46 đến 60", "tren_60": "Trên 60"}),
    "thoi_quen": ("Thói quen, sở thích", {"bong_da": "Xem bóng đá", "game": "Chơi game", "lam_online": "Làm việc online", "con_hoc": "Con học online", "phim": "Xem phim, truyền hình",
                                          "ban_online": "Bán hàng online", "an_ninh": "Quan tâm an ninh"}),
    "muc_chi": ("Mức đang trả cho mạng mỗi tháng", {"duoi_200": "Dưới 200 nghìn", "200_300": "200 đến 300 nghìn", "tren_300": "Trên 300 nghìn"}),
    "than_phien": ("Than phiền về mạng đang dùng", {"cham": "Mạng chậm", "chap_chon": "Chập chờn, hay rớt", "wifi_yeu": "Wi-Fi yếu", "ho_tro_lau": "Sửa chữa lâu", "gia_cao": "Giá cao",
                                                    "khong": "Không than gì"}),
    "tu_choi": ("Lý do chưa chọn FPT", {"con_han": "Còn hạn hợp đồng", "gia": "Giá cao hơn", "hai_long": "Hài lòng mạng cũ", "tung_dung": "Từng dùng FPT không ưng",
                                        "chu_nha": "Chủ nhà quyết", "ha_tang": "Hạ tầng chưa tới", "ngai_doi": "Ngại đổi, ngại thủ tục", "chua_can": "Chưa có nhu cầu"}),
    "chon_fpt": ("Lý do khách chọn FPT", {"gia": "Giá, ưu đãi tốt", "chat_luong": "Tốc độ, chất lượng", "gioi_thieu": "Người quen giới thiệu", "lap_nhanh": "Lắp nhanh",
                                          "kem": "Có camera, FPT Play", "chan_cu": "Chán mạng cũ", "tu_van": "Tư vấn tốt"}),
    "co_hoi": ("Cơ hội sắp tới", {"tro_moi": "Khu trọ mới", "dan_cu_moi": "Khu dân cư, chung cư mới", "nhap_hoc": "Mùa nhập học", "co_so_moi": "Cửa hàng, công ty mới",
                                  "dip_le": "Lễ, Tết, giải bóng đá"}),
    "vuong": ("Vướng hạ tầng", {"het_port": "Hết port", "khong_keo": "Không kéo được cáp", "chua_ha_tang": "Chưa có hạ tầng"}),
    "can_ho_tro": ("Cần hỗ trợ gì", {"chinh_sach": "Chính sách giá", "qua": "Quà tặng", "ky_thuat": "Kỹ thuật, hạ tầng", "them_nguoi": "Thêm người đi", "vat_dung": "Tờ rơi, vật dụng"}),
}

# khoá -> (nhãn, gợi ý, số ký tự tối đa)
CHU = {"da_chao": ("Gói, ưu đãi mình đã chào", "vd: gói Giga kèm FPT Play, tặng 1 tháng", 200),
       "doc_quyen": ("Chỗ chỉ cho một nhà mạng vào (nếu có)", "vd: dãy trọ đầu kiệt 12 chỉ cho Viettel", 200),
       "ghi_chu": ("Ghi chú thêm, đề xuất của trưởng phòng", "Điều gì lần sau nên làm khác?", 800)}

QUAN_TAM = {"qt_camera": "Camera", "qt_fpt_play": "FPT Play", "qt_mesh": "Wi-Fi Mesh"}

# một dòng giá đối thủ: khoá -> (nhãn, giá trị lớn nhất)
O_GIA = {"toc_do": ("Tốc độ (Mbps)", 100000), "gia": ("Giá tháng (nghìn đ)", 100000), "tra_truoc": ("Trả trước (tháng)", 60), "tang": ("Tặng (tháng)", 24),
         "phi_lap": ("Phí lắp (nghìn đ)", 100000)}
SO_DONG_GIA = 6
