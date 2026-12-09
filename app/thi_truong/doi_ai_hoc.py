"""Tác nhân "Học bài học" của Đội AI thị trường: biến kết quả các buổi đã đi và ý kiến Ban Giám đốc thành bài học cho lượt sau.

Mô hình AI không tự nhớ gì giữa hai lượt. "Thông minh dần" ở đây là: mỗi lượt tính lại bài học từ database rồi đặt vào hồ sơ phường để AI đọc, và biến ý kiến
"bác" thành luật cứng trong `BAC_NGAY` ngày. Đo kết quả chuyến đi: hợp đồng phòng đó bán ở phường `SAU_NGAY` ngày sau so với `SAU_NGAY` ngày trước, rồi so với đà
chung cả chi nhánh cùng khoảng (để mùa bán lên xuống không bị tính thành công hay lỗi của chuyến đi). Số ít thì nói "chưa đủ để kết luận", không đoán.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import select

from app.db import session_scope
from app.models import AuditLog
from app.thi_truong import quyen
from app.thi_truong.models import TtDoiAiPhanHoi, dam_bao_bang
from app.thoi_gian import gio_viet_nam

SAU_NGAY = 14
IT_HOP_DONG = 5                # trước + sau ít hơn chừng này thì chưa kết luận
CHENH_TOI_THIEU, CHENH_PCT = 3, 30
BAC_NGAY = 28                  # phương án bị bác thì không giao lại phòng đó vào phường đó trong chừng này ngày
BAI_MOI_PHUONG = 4
Y_KIEN = {"dong_y": "đồng ý", "bac": "bác"}
LY_DO = {"khong_hop": "phòng không hợp địa bàn này", "vua_di": "vừa đi gần đây", "ly_do_yeu": "lý do chưa thuyết phục",
         "thieu_nguoi": "phòng không đủ người hoặc thời gian", "khac": "lý do khác"}


# ------------------------------------------------------------------ ý kiến Ban Giám đốc
def ghi_phan_hoi(user, lan_id: int, phong: str, ma: str, y_kien: str, ly_do: str = "", luc: datetime | None = None) -> None:
    """Ghi (hoặc đổi) ý kiến cho một phương án. Chỉ Ban Giám đốc; "bác" phải chọn lý do."""
    if not quyen.la_bgd(user):
        raise ValueError("Chỉ Ban Giám đốc cho ý kiến phương án.")
    if y_kien not in Y_KIEN:
        raise ValueError("Ý kiến không hợp lệ.")
    if y_kien == "bac" and ly_do not in LY_DO:
        raise ValueError("Chọn lý do trước khi bác, để đội rút kinh nghiệm.")
    dam_bao_bang()
    luc = luc or gio_viet_nam()
    with session_scope() as s:
        r = s.execute(select(TtDoiAiPhanHoi).where(TtDoiAiPhanHoi.lan_id == lan_id, TtDoiAiPhanHoi.phong == phong, TtDoiAiPhanHoi.ma == ma)).scalar_one_or_none()
        if r is None:
            r = TtDoiAiPhanHoi(lan_id=lan_id, phong=phong, ma=ma)
            s.add(r)
        r.y_kien, r.ly_do, r.nguoi, r.luc = y_kien, ly_do if y_kien == "bac" else "", user.username, luc
        s.add(AuditLog(username=user.username, action="di_thi_truong_ai_y_kien", detail=f"{Y_KIEN[y_kien]} {phong} {ma.split('|')[-1]}"[:200]))


def phan_hoi_cua(lan_id: int) -> dict:
    """{(phòng, mã phường): (ý kiến, lý do)} của một lượt."""
    dam_bao_bang()
    with session_scope() as s:
        return {(r.phong, r.ma): (r.y_kien, r.ly_do) for r in s.execute(select(TtDoiAiPhanHoi).where(TtDoiAiPhanHoi.lan_id == lan_id)).scalars()}


def y_kien_gan_day(nay: date) -> list[tuple]:
    """Ý kiến mới nhất cho mỗi (phòng, phường) trong `BAC_NGAY` ngày."""
    dam_bao_bang()
    tu = datetime.combine(nay - timedelta(days=BAC_NGAY), datetime.min.time())
    with session_scope() as s:
        ds = s.execute(select(TtDoiAiPhanHoi).where(TtDoiAiPhanHoi.luc >= tu).order_by(TtDoiAiPhanHoi.luc, TtDoiAiPhanHoi.id)).scalars().all()
        moi = {(r.phong, r.ma): (r.y_kien, r.ly_do, r.luc) for r in ds}
    return [(phong, ma, *v) for (phong, ma), v in moi.items()]


# ------------------------------------------------------------------ đo chuyến đi
def _dem(df, tu: date, den: date) -> int:
    import pandas as pd
    return int(((df.ngay_tao >= pd.Timestamp(tu)) & (df.ngay_tao <= pd.Timestamp(den))).sum())


def do_chuyen_di(kho: dict, phong: str, ma: str, ngay: date) -> tuple[str, str]:
    """(kết luận "tot" | "kem" | "nhu_chung" | "chua_du" | "cho", câu mô tả) cho một ngày một phòng đi một phường."""
    if ngay + timedelta(days=SAU_NGAY) > kho["den"]:
        return "cho", f"Chờ đủ {SAU_NGAY} ngày để đo (sau {ngay + timedelta(days=SAU_NGAY):%d/%m})."
    df = kho["hop_dong"]
    khu, phuong = ma.split("|", 1)
    cua = df[(df.khu == khu) & (df.phuong == phuong) & (df.phong == phong)]
    truoc_tu, truoc_den = ngay - timedelta(days=SAU_NGAY), ngay - timedelta(days=1)
    sau_tu, sau_den = ngay + timedelta(days=1), ngay + timedelta(days=SAU_NGAY)
    truoc, sau = _dem(cua, truoc_tu, truoc_den), _dem(cua, sau_tu, sau_den)
    so = f"{SAU_NGAY} ngày sau phòng bán {sau} hợp đồng ở đây, {SAU_NGAY} ngày trước {truoc}"
    if truoc + sau < IT_HOP_DONG:
        return "chua_du", so + ": số còn ít, chưa kết luận được."
    cn_truoc, cn_sau = _dem(df, truoc_tu, truoc_den), _dem(df, sau_tu, sau_den)
    ky_vong = truoc * cn_sau / cn_truoc if cn_truoc else truoc
    nguong = max(CHENH_TOI_THIEU, ky_vong * CHENH_PCT / 100)
    if sau - ky_vong >= nguong:
        return "tot", so + ": tăng hơn đà chung của chi nhánh."
    if ky_vong - sau >= nguong:
        return "kem", so + ": kém đà chung của chi nhánh."
    return "nhu_chung", so + ": chưa khác rõ so với đà chung của chi nhánh."


def _tu_nhat_ky(kho: dict) -> list[dict]:
    """Mỗi (ngày, phòng, phường) đã đi thành một bài: số ghi được tại chỗ rồi số bán sau đó."""
    gop: dict[tuple, dict] = {}
    for x in kho["ds_nk"]:
        g = gop.setdefault((x["ngay"], x["phong_code"], x["ma"]), {"ho_gap": 0, "ky_nong": 0, "data_khtn": 0})
        for k in g:
            g[k] += x[k] or 0
    ra = []
    for (ngay, phong, ma), g in sorted(gop.items(), reverse=True):
        loai, chu = do_chuyen_di(kho, phong, ma, ngay)
        dau = f"{phong} đi {kho['phuong'][ma]['phuong']} ngày {ngay:%d/%m}: gặp {g['ho_gap']} hộ, ký tại chỗ {g['ky_nong']}, thu {g['data_khtn']} data."
        ra.append({"ma": ma, "phong": phong, "ngay": ngay, "loai": loai, "chu": f"{dau} {chu}"})
    return ra


def hoc(kho: dict, nay: date) -> list[dict]:
    """Rút bài học rồi ÁP DỤNG vào `kho`: thêm vào hồ sơ phường, đặt `kho["bac"]` = {(phòng, mã): lý do}. Trả các bài học."""
    bai = _tu_nhat_ky(kho)
    for phong, ma, y_kien, ly_do, luc in y_kien_gan_day(nay):
        if ma not in kho["phuong"]:
            continue
        chu = f"Ban Giám đốc {Y_KIEN[y_kien]} giao {kho['phuong'][ma]['phuong']} cho {phong} ({luc:%d/%m})"
        if y_kien == "bac":
            kho["bac"][(phong, ma)] = LY_DO.get(ly_do, LY_DO["khac"])
            chu += f": {kho['bac'][(phong, ma)]}"
        bai.append({"ma": ma, "phong": phong, "ngay": luc.date(), "loai": y_kien, "chu": chu + "."})
    for b in bai:
        ho_so = kho["phuong"][b["ma"]]["bai_hoc"]
        if len(ho_so) < BAI_MOI_PHUONG:
            ho_so.append(b["chu"])
    kho["bai_hoc"] = bai
    return bai


def chay_buoc(kho: dict, nay: date, ghi, trang_thai) -> list[dict]:
    trang_thai(5, "dang", "Đang đo các buổi cũ")
    ghi(5, f"Đọc {len(kho['ds_nk'])} nhật ký đã qua soát và ý kiến Ban Giám đốc {BAC_NGAY} ngày gần nhất.", "tra")
    bai = hoc(kho, nay)
    for b in bai[:10]:
        ghi(5, b["chu"], "canh" if b["loai"] in ("kem", "bac") else "dat" if b["loai"] == "tot" else "")
    if len(bai) > 10:
        ghi(5, f"Còn {len(bai) - 10} bài học nữa, xem ở phần Bài học bên dưới.")
    if not bai:
        ghi(5, "Chưa có bài học nào: chưa có nhật ký và chưa có ý kiến. Đội sẽ khá lên khi có hai thứ này.", "canh")
    ghi(5, "Chuyển hồ sơ kèm bài học cho Lập phương án.", "chuyen")
    trang_thai(5, "xong", f"{len(bai)} bài học")
    return bai
