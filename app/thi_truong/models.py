"""Bảng của "Đi thị trường" (tiền tố `tt_`). Mọi mốc giờ lưu theo GIỜ VIỆT NAM (không múi giờ), vì quy tắc 14h / 16h / theo ngày đều tính theo giờ VN."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, engine


class TtBuoi(Base):
    """Một buổi đi thị trường của một đội (một phòng có thể có nhiều đội trong một ngày)."""
    __tablename__ = "tt_buoi"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ngay: Mapped[date] = mapped_column(Date, index=True)
    phong_code: Mapped[str] = mapped_column(String(20), index=True)
    chien_dich: Mapped[str] = mapped_column(String(80), default="")      # tên chiến dịch chi nhánh ("" = buổi thường); cùng chiến dịch không tính đi trùng nhau
    tao_boi: Mapped[str] = mapped_column(String(60))
    tao_luc: Mapped[datetime] = mapped_column(DateTime)
    huy_luc: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    huy_boi: Mapped[str | None] = mapped_column(String(60), nullable=True)


class TtKhu(Base):
    """Một khu trong buổi: vài ô liền nhau (tuyến đường / cụm tổ) hoặc một chung cư (một điểm)."""
    __tablename__ = "tt_khu"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    buoi_id: Mapped[int] = mapped_column(Integer, index=True)
    ten: Mapped[str] = mapped_column(String(120))
    phuong: Mapped[str] = mapped_column(String(80))                      # đúng chữ trong file Internet (cột Quận/Huyện) để sau này ghép số bán
    loai: Mapped[str] = mapped_column(String(12))                        # khu | chung_cu
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)      # chỉ chung cư: vị trí toà nhà
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    ly_do: Mapped[str | None] = mapped_column(String(300), nullable=True)       # lý do khi đăng ký ô vàng / đỏ
    trang_thai: Mapped[str] = mapped_column(String(12), default="giu")   # giu | cho_duyet | tu_choi
    duyet_boi: Mapped[str | None] = mapped_column(String(60), nullable=True)
    duyet_luc: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class TtO(Base):
    """Ô lưới thuộc một khu."""
    __tablename__ = "tt_o"
    __table_args__ = (UniqueConstraint("khu_id", "o", name="uq_tt_o"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    khu_id: Mapped[int] = mapped_column(Integer, index=True)
    o: Mapped[str] = mapped_column(String(24), index=True)


class TtThanhVien(Base):
    """Sale được chọn đi trong buổi (mỗi người chỉ ở một buổi mỗi ngày)."""
    __tablename__ = "tt_thanh_vien"
    __table_args__ = (UniqueConstraint("buoi_id", "acc_norm", name="uq_tt_tv"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    buoi_id: Mapped[int] = mapped_column(Integer, index=True)
    acc_norm: Mapped[str] = mapped_column(String(80), index=True)
    ho_ten: Mapped[str] = mapped_column(String(120))


class TtLink(Base):
    """Link cá nhân của một sale. Mã trong link được TÍNH từ khoá bí mật của app (không lưu), gắn với điện thoại đầu tiên dùng nó; cấp link mới = tăng `phien`."""
    __tablename__ = "tt_link"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    acc_norm: Mapped[str] = mapped_column(String(80), unique=True)
    ho_ten: Mapped[str] = mapped_column(String(120))
    phong_code: Mapped[str] = mapped_column(String(20), index=True)
    phien: Mapped[int] = mapped_column(Integer, default=1)
    may_bam: Mapped[str | None] = mapped_column(String(64), nullable=True)      # SHA-256 của mã thiết bị
    may_luc: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    tao_boi: Mapped[str] = mapped_column(String(60))
    tao_luc: Mapped[datetime] = mapped_column(DateTime)


class TtDiem(Base):
    """Một lượt sale bấm "Ghi điểm". Sau 6 tháng toạ độ bị xoá (`lat`, `lon` = NULL), còn giữ ô và ngày."""
    __tablename__ = "tt_diem"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ma_may: Mapped[str] = mapped_column(String(48), unique=True)         # mã do điện thoại sinh: gửi lại (mất mạng) không ghi trùng
    buoi_id: Mapped[int] = mapped_column(Integer, index=True)
    ngay: Mapped[date] = mapped_column(Date, index=True)
    acc_norm: Mapped[str] = mapped_column(String(80), index=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    sai_so: Mapped[float | None] = mapped_column(Float, nullable=True)   # mét
    o: Mapped[str] = mapped_column(String(24), index=True)
    luc: Mapped[datetime] = mapped_column(DateTime, index=True)          # giờ bấm trên điện thoại (đổi ra giờ VN)
    nhan_luc: Mapped[datetime] = mapped_column(DateTime)                 # giờ máy chủ nhận
    hanh_dong: Mapped[str] = mapped_column(String(80), default="")       # sticker,gap_khach,tiem_nang,doi_thu
    doi_thu: Mapped[str] = mapped_column(String(40), default="")
    ghi_chu: Mapped[str | None] = mapped_column(Text, nullable=True)
    hop_le: Mapped[bool] = mapped_column(Boolean, default=True)
    canh_bao: Mapped[str] = mapped_column(String(120), default="")


class TtNguonNap(Base):
    """Mỗi lần nạp một file Kỹ thuật hoặc port hạ tầng (giai đoạn 3), để biết số tới ngày nào và gỡ được đúng lần nạp."""
    __tablename__ = "tt_nguon_nap"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    loai: Mapped[str] = mapped_column(String(20))                       # ton | trien_khai | checklist | checklist_sau_tk | port
    ten_file: Mapped[str] = mapped_column(String(200))
    nap_luc: Mapped[datetime] = mapped_column(DateTime)
    nap_boi: Mapped[str] = mapped_column(String(60))
    so_dong: Mapped[int] = mapped_column(Integer, default=0)
    so_khop: Mapped[int] = mapped_column(Integer, default=0)            # số dòng ghép được phường / POP
    tu: Mapped[date] = mapped_column(Date)
    den: Mapped[date] = mapped_column(Date)


class TtKtViec(Base):
    """Một việc kỹ thuật theo mã hợp đồng (không có dữ liệu khách ngoài mã hợp đồng)."""
    __tablename__ = "tt_kt_viec"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nap_id: Mapped[int] = mapped_column(Integer, index=True)
    loai: Mapped[str] = mapped_column(String(20), index=True)
    so_hd: Mapped[str] = mapped_column(String(30))
    ngay: Mapped[date] = mapped_column(Date, index=True)
    phuong: Mapped[str] = mapped_column(String(80), default="")         # khoá bỏ dấu ("phuong hoa khanh"); "" = không ghép được
    pop: Mapped[str] = mapped_column(String(10), default="")
    ktv: Mapped[str] = mapped_column(String(60), default="")            # tài khoản kỹ thuật viên (chỉ để đếm số người)
    dung_hen: Mapped[int | None] = mapped_column(Integer, nullable=True)


class TtPort(Base):
    """Port theo POP tại một ngày chốt."""
    __tablename__ = "tt_port"
    __table_args__ = (UniqueConstraint("ngay", "pop", name="uq_tt_port"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nap_id: Mapped[int] = mapped_column(Integer, index=True)
    ngay: Mapped[date] = mapped_column(Date, index=True)
    pop: Mapped[str] = mapped_column(String(10), index=True)
    tong: Mapped[int] = mapped_column(Integer)
    dung: Mapped[int] = mapped_column(Integer)
    trong: Mapped[int] = mapped_column(Integer)


class TtHaTang(Base):
    """Hộp cáp PON đọc từ map.fpt.net (xem `ha_tang.py`): ảnh chụp mới nhất của từng chi nhánh."""
    __tablename__ = "tt_ha_tang"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nap_id: Mapped[int] = mapped_column(Integer, index=True)
    nhanh: Mapped[str] = mapped_column(String(10), index=True)
    ngay: Mapped[date] = mapped_column(Date)
    ten: Mapped[str] = mapped_column(String(40))
    pop: Mapped[str] = mapped_column(String(10), index=True)
    tong: Mapped[int] = mapped_column(Integer)
    dung: Mapped[int] = mapped_column(Integer)
    trong: Mapped[int] = mapped_column(Integer)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)


class TtRoiPop(Base):
    """Rời mạng theo POP từ file tổng hợp của DVKH (xem `roi_pop.py`). `kieu` "thang": nhan = tình trạng hợp đồng; "ly_do": nhan = lý do, thang = 0."""
    __tablename__ = "tt_roi_pop"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nap_id: Mapped[int] = mapped_column(Integer, index=True)
    nam: Mapped[int] = mapped_column(Integer)
    kieu: Mapped[str] = mapped_column(String(8))
    pop: Mapped[str] = mapped_column(String(10), index=True)            # "" = lượt không ghi mã POP
    thang: Mapped[int] = mapped_column(Integer, default=0)              # 0 = không đọc được tháng, hoặc dòng lý do
    nhan: Mapped[str] = mapped_column(String(150))
    so: Mapped[int] = mapped_column(Integer)


class TtQuyet(Base):
    """Quyết định của Ban Giám đốc cho một đề xuất trong tuần (giai đoạn 4), kèm ảnh chụp số lúc quyết để đo lại sau."""
    __tablename__ = "tt_quyet"
    __table_args__ = (UniqueConstraint("tuan", "loai", "khu", "phuong", name="uq_tt_quyet"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tuan: Mapped[date] = mapped_column(Date, index=True)                 # thứ Hai của tuần
    loai: Mapped[str] = mapped_column(String(20))                        # giu_khach | chat_luong | ban_moi | ha_tang | thuong_hieu
    khu: Mapped[str] = mapped_column(String(5))                          # DNG | QNM
    phuong: Mapped[str] = mapped_column(String(80))                      # tên phường như `dia_ban` (không dấu như file Internet)
    quyet: Mapped[str] = mapped_column(String(10))                       # dong_y | bo_qua
    ghi_chu: Mapped[str | None] = mapped_column(String(300), nullable=True)
    nguoi: Mapped[str] = mapped_column(String(60))
    luc: Mapped[datetime] = mapped_column(DateTime, index=True)
    du_lieu: Mapped[str] = mapped_column(Text, default="")               # JSON: tên hiển thị, lý do, mục tiêu, số lúc quyết


class TtNhatKy(Base):
    """Nhật ký thị trường: trưởng phòng ghi lại cho từng khu sau buổi đi (CEO chốt 08/12/2026; quy tắc ở `nhat_ky.py`). Chỉ số đếm và đặc điểm chung, không có tên / SĐT khách.
    Số hay cộng gộp để thành cột, phần còn lại nằm trong `du_lieu` (JSON)."""
    __tablename__ = "tt_nhat_ky"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ngay: Mapped[date] = mapped_column(Date, index=True)
    phong_code: Mapped[str] = mapped_column(String(20), index=True)
    phuong: Mapped[str] = mapped_column(String(80))                      # đúng chữ trong file Internet, như `TtKhu.phuong`
    khu_ten: Mapped[str] = mapped_column(String(120))
    buoi_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    khu_id: Mapped[int | None] = mapped_column(Integer, nullable=True, unique=True)     # mỗi khu đã đăng ký đúng một nhật ký
    trang_thai: Mapped[str] = mapped_column(String(10), index=True)      # nhap | xong | khong_di
    ky_nong: Mapped[int | None] = mapped_column(Integer, nullable=True)
    data_khtn: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ho_ghe: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ho_gap: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ho_tu_van: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tiep_can: Mapped[str] = mapped_column(String(10), default="")        # de | thuong | kho
    tp_fpt: Mapped[int | None] = mapped_column(Integer, nullable=True)   # số hộ đã hỏi đang dùng từng nhà mạng
    tp_viettel: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tp_vnpt: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tp_khac: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tp_chua: Mapped[int | None] = mapped_column(Integer, nullable=True)
    du_lieu: Mapped[str] = mapped_column(Text, default="{}")
    tao_boi: Mapped[str] = mapped_column(String(60))
    tao_luc: Mapped[datetime] = mapped_column(DateTime)
    sua_boi: Mapped[str] = mapped_column(String(60))
    sua_luc: Mapped[datetime] = mapped_column(DateTime)


class TtDoiAi(Base):
    """Một lượt làm việc của Đội AI thị trường (`doi_ai.py`). `trang_thai`: chay | tam_dung | dung | xong | loi. `tac_nhan` và `ket_qua` là JSON."""
    __tablename__ = "tt_doi_ai"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tuan: Mapped[date] = mapped_column(Date, index=True)                 # thứ Hai của tuần được lập kế hoạch
    bat_dau: Mapped[datetime] = mapped_column(DateTime, index=True)
    cap_nhat: Mapped[datetime] = mapped_column(DateTime)                 # lần ghi gần nhất, để biết lượt chạy bị ngắt
    trang_thai: Mapped[str] = mapped_column(String(8))
    nguoi: Mapped[str] = mapped_column(String(60))
    nguon: Mapped[str] = mapped_column(String(8), default="")            # ai | luat (ai lập phương án)
    chi_phi_usd: Mapped[float] = mapped_column(Float, default=0.0)
    tac_nhan: Mapped[str] = mapped_column(Text, default="{}")
    ket_qua: Mapped[str] = mapped_column(Text, default="{}")


class TtDoiAiNk(Base):
    """Nhật ký làm việc của đội AI: mỗi dòng một việc đã làm THẬT."""
    __tablename__ = "tt_doi_ai_nk"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lan_id: Mapped[int] = mapped_column(Integer, index=True)
    luc: Mapped[datetime] = mapped_column(DateTime)
    tac_nhan: Mapped[int] = mapped_column(Integer)                       # 1..7 (`doi_ai.TAC_NHAN`)
    muc: Mapped[str] = mapped_column(String(8), default="")              # "" | canh (trả lại, cảnh báo) | loi
    noi_dung: Mapped[str] = mapped_column(String(500))


class TtDoiAiLenh(Base):
    """Lệnh của Ban Giám đốc cho một lượt đang chạy (`doi_ai_lenh.py`): "" (làm tiếp) | tam_dung | dung. `tam_giay` = tổng giây đã tạm dừng."""
    __tablename__ = "tt_doi_ai_lenh"
    lan_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lenh: Mapped[str] = mapped_column(String(10), default="")
    nguoi: Mapped[str] = mapped_column(String(60), default="")
    tam_tu: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)       # đang dừng từ lúc nào (đội đã thật sự dừng)
    tam_giay: Mapped[int] = mapped_column(Integer, default=0)


class TtDoiAiPhanHoi(Base):
    """Ban Giám đốc đồng ý hay bác một phương án của đội AI, để tác nhân "Học bài học" nhớ cho lượt sau. Chỉ lựa chọn có sẵn, không có chữ gõ tự do."""
    __tablename__ = "tt_doi_ai_phan_hoi"
    __table_args__ = (UniqueConstraint("lan_id", "phong", "ma", name="uq_tt_doi_ai_ph"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lan_id: Mapped[int] = mapped_column(Integer, index=True)
    phong: Mapped[str] = mapped_column(String(20))
    ma: Mapped[str] = mapped_column(String(90))                          # "KHU|tên phường" như hồ sơ
    y_kien: Mapped[str] = mapped_column(String(8))                       # dong_y | bac
    ly_do: Mapped[str] = mapped_column(String(20), default="")
    nguoi: Mapped[str] = mapped_column(String(60))
    luc: Mapped[datetime] = mapped_column(DateTime, index=True)


_da_tao = False


class TtNhac(Base):
    """Tin nhắc ghi nhật ký đã gửi (hoặc đang gửi): mỗi (khu, mốc, người nhận) một dòng nên không gửi trùng; quy tắc ở `nhac_nhat_ky.py`."""
    __tablename__ = "tt_nhac"
    __table_args__ = (UniqueConstraint("khu_id", "moc", "nguoi_nhan_id", name="uq_tt_nhac"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    khu_id: Mapped[int] = mapped_column(Integer, index=True)
    moc: Mapped[str] = mapped_column(String(8))                          # chieu | sang | bgd
    nguoi_nhan_id: Mapped[int] = mapped_column(Integer)
    ten_nguoi: Mapped[str] = mapped_column(String(120))
    luc: Mapped[datetime] = mapped_column(DateTime, index=True)          # UTC, lần thử gần nhất
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    so_lan: Mapped[int] = mapped_column(Integer, default=1)
    ly_do: Mapped[str | None] = mapped_column(String(200), nullable=True)


class TtKinhNghiem(Base):
    """Trí nhớ tích lũy của AI thị trường theo POP / Phường / Toàn DNG (từ BGĐ/TP dạy trực tiếp và tự học từ Nhật ký)."""
    __tablename__ = "tt_kinh_nghiem"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pham_vi: Mapped[str] = mapped_column(String(80), index=True)         # "CHUNG" | mã POP | tên phường
    loai: Mapped[str] = mapped_column(String(16), default="day_ai")      # day_ai | tu_hoc
    noi_dung: Mapped[str] = mapped_column(String(400))
    nguoi: Mapped[str] = mapped_column(String(60))
    luc: Mapped[datetime] = mapped_column(DateTime, index=True)
    hieu_luc: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


def dam_bao_bang() -> None:
    """Tạo các bảng `tt_*` nếu chưa có (mỗi tiến trình kiểm một lần)."""
    global _da_tao
    if not _da_tao:
        for bang in (TtBuoi, TtKhu, TtO, TtThanhVien, TtLink, TtDiem, TtNguonNap, TtKtViec, TtPort, TtHaTang, TtRoiPop, TtQuyet, TtNhatKy, TtDoiAi, TtDoiAiNk, TtDoiAiLenh, TtDoiAiPhanHoi, TtNhac, TtKinhNghiem):
            bang.__table__.create(engine, checkfirst=True)
        _da_tao = True
