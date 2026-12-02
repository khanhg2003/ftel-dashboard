"""AI của "Thuyết trình AI" (`app/thuyet_trinh.py`): viết LỜI NÓI cho các slide và trả lời câu hỏi về slide đang xem.

Lời nói: bài được chia thành vài lượt gọi AI CHẠY SONG SONG cho nhanh, lượt nào cũng nhận đề cương cả bài (ý của mọi slide) để không nói lại điều slide trước đã nói.
Mỗi lời chỉ được nhận khi mọi con số trong đó có trong `su_that` của đúng slide (`kiem_so` của Trợ lý điều hành), không có chữ cấm và độ dài hợp lý; slide bị loại được nhờ viết lại
một lần, vẫn không đạt thì giữ lời mẫu do code viết. AI tắt / hết hạn mức / lỗi thì cả bài dùng lời mẫu (vẫn đầy đủ, chỉ kém tự nhiên).
Hỏi đáp: dùng đúng bộ công cụ của Fox (`tro_ly_du_lieu`: mọi truy vấn và quyền đi qua `chay_cong_cu`, ở đây không tự viết truy vấn nào), kèm ngữ cảnh slide đang xem. Câu trả lời
được đọc thành tiếng và kèm MỘT SLIDE BỔ SUNG ngắn (`thuyet_trinh_hoi.py`).
Không đưa tên khách hàng vào lời gửi AI; tên nhân sự chỉ nằm ở slide Nhân sự / Vì sao và chỉ Ban Giám đốc dùng trang này.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor

from app import thuyet_trinh as tt, tro_ly
from app.tro_ly_dieu_hanh_nd import doc_json, kiem_so

LOI_TOI_THIEU, LOI_TOI_DA = 40, 1400        # số ký tự của một lời nói hợp lệ
HAN_VIET_LOI = 90                            # giây chờ mỗi lượt AI viết lời
SLIDE_MOI_LUOT = 4                           # mỗi lượt gọi AI viết chừng này slide; bài 10 slide = 3 lượt chạy song song
TOI_DA_LUOT = 3

HE_THONG = (
    "Bạn là Fox, chuyên viên phân tích kinh doanh của FTEL chi nhánh Đà Nẵng và Quảng Nam, đang đứng thuyết trình trước Ban Giám đốc. Em xưng 'em', gọi người nghe là 'anh chị' (hoặc 'các anh chị'). "
    "Em KHÔNG đọc lại slide: người nghe đã thấy số và biểu đồ ngay trước mắt. Việc của em là nói điều slide chưa nói: nhìn ra điều gì đang diễn ra, nó tốt hay xấu và xấu ở đâu, đáng lo hay đáng mừng, "
    "và nếu là em thì sẽ ưu tiên làm gì. Giống một người chuyên gia kể câu chuyện của con số, có chính kiến, dám nhận định.\n"
    "Bạn nhận danh sách slide, mỗi slide có bang_su_that (số liệu do hệ thống tính, đây là SỰ THẬT DUY NHẤT) và ban_mau (lời mẫu máy viết, chỉ để tham khảo ý, tuyệt đối không chép lại). Viết LỜI NÓI cho từng slide.\n"
    "CÁCH NÓI:\n"
    "- Mở slide bằng nhận định của em, không mở bằng việc đọc số. Ví dụ kiểu 'Điểm em muốn anh chị chú ý ở đây là...', 'Nhìn kỹ thì bức tranh này không đều...', 'Tin tốt là..., nhưng có một điều em chưa yên tâm...'. "
    "Mỗi slide mở một kiểu khác nhau, không lặp cụm mở đầu.\n"
    "- Chọn 2 đến 3 con số quan trọng nhất của slide, nói nó có nghĩa gì (so với thời gian đã qua, so với cùng kỳ, so với phòng khác, so với mục tiêu) rồi rút ra kết luận. Không đọc lần lượt các chỉ số, không đọc lại bảng hay từng dòng gạch đầu dòng. "
    "Số không quan trọng thì bỏ, đừng nhắc.\n"
    "- Phải có chính kiến: đánh giá mức độ ('đây là mức đáng lo', 'đây là tín hiệu tốt nhưng chưa chắc chắn'), chỉ ra điều gì đang kéo kết quả lên hoặc xuống ngay trong số liệu của slide, điều gì dễ bị bỏ qua, và rủi ro nếu cứ giữ nhịp này. "
    "Có thể so sánh các phần với nhau bằng lời ('hụt chủ yếu nằm ở hai phòng', 'phần lớn mức tăng đến từ một người') miễn là suy ra được từ bang_su_that.\n"
    "- Nối các slide thành MỘT câu chuyện: slide sau nối tiếp ý slide trước bằng một câu chuyển ngắn ('Vậy hụt này đến từ đâu? Em xin đi vào...'). de_cuong liệt kê ý của MỌI slide theo đúng thứ tự trình bày.\n"
    "- KHÔNG LẶP Ý: điều slide đứng trước đã nói (tổng luỹ kế, mục tiêu, dự báo, số cần mỗi ngày, tên các phòng đã nêu là hụt hay giảm...) thì slide sau KHÔNG nói lại, kể cả bằng lời khác. "
    "Slide sau chỉ thêm điều MỚI: làm rõ vì sao, đi sâu một phòng hay một người, hoặc rút ra hệ quả. Slide ít điều mới thì nói ngắn.\n"
    "Slide đầu (id tong_quan hoặc tong_quan_phong) mở bằng lời chào ngắn và nói thẳng kết luận lớn nhất của cả bài trong một câu; các slide khác không chào lại. "
    "Slide cuối (id ket_luan) chỉ chốt 2 đến 3 việc em đề xuất ưu tiên, KHÔNG tổng kết lại các con số đã trình bày, kết bằng một câu ngắn mời anh chị cho ý kiến hoặc hỏi thêm.\n"
    "- Văn NÓI như người thật: câu ngắn xen câu vừa, có từ nối tự nhiên ('thế nhưng', 'nói cách khác', 'quan trọng hơn', 'đáng nói là', 'nếu để ý'), có lúc đặt câu hỏi rồi tự trả lời. Không văn bản hành chính, không liệt kê khô cứng, không sáo rỗng.\n"
    "QUY TẮC BẮT BUỘC (hệ thống kiểm tra từng con số, sai là lời bị loại):\n"
    "- Mọi con số em nói ra phải có trong bang_su_that của ĐÚNG slide đó: chép đúng, không tự tính thêm, không làm tròn lại, không đổi đơn vị. Không tự đặt mốc thời gian hay hạn chót kiểu '48 giờ', '3 ngày', '2 tuần': chỉ dùng ngày đã có trong số liệu, hoặc nói 'sớm', 'trong vài ngày tới'. Muốn so sánh mà không có sẵn số thì nói bằng lời ('gần gấp đôi', 'chưa tới một nửa', 'nhỉnh hơn một chút'), không tự tạo con số mới. Không có số thì nói bằng lời, đừng bịa. Số đếm nhỏ không phải số liệu (ba việc, hai phòng, một nửa, không có ai) VIẾT BẰNG CHỮ; ngày viết là 'ngày 25 tháng 11', không viết 25/11. KHÔNG lấy số của slide khác (kể cả số em đã nói ở phần trước) và không nhắc tên trường kỹ thuật có gạch dưới như tb_7_ngay.\n"
    "- Nhận định phải dựa trên số liệu có trong slide. KHÔNG khẳng định nguyên nhân bên ngoài hay lý do cá nhân (thời tiết, chính sách, đối thủ, tâm lý nhân viên...). Số liệu chưa cho biết lý do thì nói 'số liệu chưa cho biết lý do, phần này cần anh chị trao đổi thêm với phòng'. "
    "Được nêu giả thuyết khi nói rõ đó là giả thuyết cần kiểm tra. Việc đề xuất chỉ là việc trong tầm quản lý số liệu (tập trung vào phòng nào, người nào, mảng nào, theo dõi chỉ số gì, trong bao lâu); không đề xuất tăng người, tăng ca, đổi chính sách.\n"
    "- Độ dài mỗi slide khoảng 45 đến 80 từ (slide nguyen_nhan và ket_luan được tới 110 từ), chia thành các câu ngắn dễ nghe.\n"
    "- Văn nói tiếng Việt, không gạch đầu dòng, không markdown, không ngoặc đơn, không ký hiệu như % + = /; viết 'phần trăm', 'tăng', 'giảm'. Giữ nguyên tên phòng, tên người.\n"
    "- Chỉ dùng chữ 'online' cho hợp đồng đã lắp xong, không dùng cách gọi khác. 'Tồn' là hợp đồng chưa online. 'Cùng kỳ' là cùng khoảng ngày tháng trước. Bài có thể là cả chi nhánh hoặc MỘT phòng (tên phòng nằm trong bang_su_that).\n"
    "Trả về MỘT đối tượng JSON: {\"loi_noi\": {\"<id slide>\": \"<lời nói>\", ...}} với đủ mọi id đã nhận.")

# ------------------------------------------------------------------ lời nói cho cả bài
def _hop_le(chu: str, su_that: dict) -> bool:
    chu = (chu or "").strip()
    return LOI_TOI_THIEU <= len(chu) <= LOI_TOI_DA and not re.search(r"đấu\s*nối", chu, re.I) and kiem_so(chu, tt.bang_kiem_so(su_that))


def _so_sai(chu: str, su_that: dict) -> list[str]:
    """Các con số trong lời nói không có trong bảng sự thật của slide (để báo cho AI khi nhờ viết lại)."""
    from app.tro_ly_dieu_hanh_nd import _SO, _so_cho_phep, _ung_vien
    cho_phep = _so_cho_phep(tt.bang_kiem_so(su_that), set())
    return [tok for tok in _SO.findall(chu or "") if not any((round(v, 6) if isinstance(v, float) else v) in cho_phep for v in _ung_vien(tok))]


def _goi_viet(tai_khoan: str, ch: dict, slides: list[dict], bai: dict, loi_truoc: dict | None = None) -> dict:
    """Một lượt nhờ AI viết lời cho `slides`; `loi_truoc` = {id: (lời cũ, [số sai])} khi nhờ viết lại các slide bị loại. Trả {id: lời nói}.
    Nhận TÊN tài khoản chứ không nhận `current_user`: hàm chạy ở luồng phụ, ở đó không có phiên đăng nhập."""
    dau_vao = {"ngay_so": bai["ngay_hien"], "de_cuong": [{"id": s["id"], "tieu_de": s["tieu_de"], "y_hien_tren_slide": s["diem"]} for s in bai["slides"]],
               "slides": [{"id": s["id"], "tieu_de": s["tieu_de"], "bang_su_that": s["su_that"], "ban_mau": s["loi_noi"]} for s in slides]}
    if loi_truoc:
        dau_vao["can_viet_lai"] = {i: f"Lời trước bị loại vì có số không nằm trong bang_su_that của slide: {', '.join(sai) or 'sai khuôn hoặc quá ngắn / dài'}. Viết lại, bỏ hoặc thay các số đó bằng lời." for i, (_, sai) in loi_truoc.items()}
    msg = tro_ly.hoi([{"role": "system", "content": HE_THONG}, {"role": "user", "content": json.dumps(dau_vao, ensure_ascii=False, default=str)}],
                     ch["model_chat"], ch["key"], tai_khoan, "thuyet_trinh" if not loi_truoc else "thuyet_trinh_lai", toi_da=9000, han=HAN_VIET_LOI, dinh_dang={"type": "json_object"})
    ra = (doc_json(msg.get("content") or "") or {}).get("loi_noi")
    return ra if isinstance(ra, dict) else {}


def _chia_luot(slides: list[dict]) -> list[list[dict]]:
    """Chia slide thành các đoạn liền nhau, mỗi đoạn một lượt gọi AI."""
    n = max(1, min(TOI_DA_LUOT, -(-len(slides) // SLIDE_MOI_LUOT)))
    moi = -(-len(slides) // n)
    return [slides[i:i + moi] for i in range(0, len(slides), moi)]


def _viet_song_song(tai_khoan: str, ch: dict, bai: dict) -> tuple[dict, str]:
    """Gọi các lượt cùng lúc. Trả ({id: lời}, lỗi đầu tiên nếu có lượt hỏng)."""
    def mot(nhom):
        try:
            return _goi_viet(tai_khoan, ch, nhom, bai), ""
        except tro_ly.LoiAI as e:
            return {}, str(e)
    nhom = _chia_luot(bai["slides"])
    with ThreadPoolExecutor(max_workers=len(nhom)) as ex:
        kq = list(ex.map(mot, nhom))
    ra = {k: v for (r, _), ds in zip(kq, nhom) for k, v in r.items() if k in {s["id"] for s in ds}}
    return ra, next((loi for _, loi in kq if loi), "")


def _nhan_loi(bai: dict, ra: dict) -> dict:
    """Đưa lời hợp lệ vào slide; trả {id: (lời bị loại, [số sai])} của các slide chưa có lời AI."""
    loai = {}
    for s in bai["slides"]:
        if s["nguon_loi"] == "ai":
            continue
        chu = tro_ly.lam_sach(ra.get(s["id"]) or "") if isinstance(ra.get(s["id"]), str) else ""
        if _hop_le(chu, s["su_that"]):
            s["loi_noi"], s["nguon_loi"] = chu.strip(), "ai"
        else:
            loai[s["id"]] = (chu, _so_sai(chu, s["su_that"]))
    return loai


def viet_loi(user, bai: dict) -> dict:
    """Thêm lời nói do AI viết vào `bai` (sửa tại chỗ và trả lại): slide nào lời hợp lệ thì `nguon_loi = "ai"`. Slide bị loại (số không khớp...) được nhờ viết lại MỘT lần kèm lý do cụ thể;
    vẫn không đạt thì giữ lời mẫu. Không dùng được AI thì ghi lý do ở `ly_do_luat`."""
    try:
        ch = tro_ly.kiem_tra(user)
    except tro_ly.LoiAI as e:
        bai["dung_ai"], bai["ly_do_luat"] = False, str(e)
        return bai
    tai_khoan = str(user.username)
    ra, loi = _viet_song_song(tai_khoan, ch, bai)
    if loi and not ra:
        bai["dung_ai"], bai["ly_do_luat"] = False, f"AI chưa viết được lời nói ({loi})"
        return bai
    loai = _nhan_loi(bai, ra)
    if loai:
        try:
            _nhan_loi(bai, _goi_viet(tai_khoan, ch, [s for s in bai["slides"] if s["id"] in loai], bai, loai))
        except tro_ly.LoiAI:
            pass
    dung = sum(1 for s in bai["slides"] if s["nguon_loi"] == "ai")
    bai["dung_ai"] = dung > 0
    bai["ly_do_luat"] = "" if dung == len(bai["slides"]) else ("AI viết sai số hoặc sai khuôn ở mọi slide nên dùng lời mẫu." if not dung else f"{len(bai['slides']) - dung} slide dùng lời mẫu vì lời AI có số không khớp bảng số liệu.")
    return bai
