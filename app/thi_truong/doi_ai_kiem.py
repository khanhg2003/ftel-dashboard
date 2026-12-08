"""Tác nhân "Kiểm dữ liệu" của Đội AI thị trường: tìm số đứt quãng, đột biến, vô lý và nhật ký đáng ngờ TRƯỚC khi AI dùng.

Chạy bằng luật cố định, không dùng AI: rẻ, chạy lại ra đúng kết quả cũ và giải thích được vì sao nghi. "Nặng" thì chặn dùng (phường chỉ được khảo sát,
nhật ký không vào hồ sơ), "nhẹ" thì chỉ nhắc người xem. Tác nhân này KHÔNG sửa dữ liệu trong database.
Thêm nguồn mới (ví dụ Dịch vụ khách hàng) = thêm một hàm `_kiem_...` rồi gọi ở `kiem`.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from app.thi_truong import doi_ai_so_lieu as sl

NGAY_TRE = 3                   # hợp đồng chậm hơn chừng này ngày so với hôm nay
GIAM_CHI_NHANH_PCT = 40        # cả chi nhánh giảm từ chừng này trong 30 ngày là nghi thiếu file
DOT_BIEN_PCT = 60              # một phường tăng / giảm từ chừng này
DOT_BIEN_TOI_THIEU = 20        # ... và 30 ngày trước phải có ít nhất chừng này hợp đồng
KHONG_PHUONG_PCT = 10          # hợp đồng không ghép được phường
HO_GHE_TOI_DA = 300            # hộ ghé trong một khu, một buổi
KY_PCT_NGHI, KY_TOI_THIEU_HO = 50, 10
SO_BAN_NGHI = "Số hợp đồng có thể thiếu hoặc sai."
SO_NK = ("ho_ghe", "ho_gap", "ho_tu_van", "ky_nong", "data_khtn")


def _loi(muc: str, chu: str, ma: str = "") -> dict:
    return {"muc": muc, "chu": chu, "ma": ma}


def _kiem_hop_dong(kho: dict, nay: date) -> list[dict]:
    """Cả chi nhánh: số về chậm, ngày trống, sụt bất thường, hợp đồng không ghép được phường."""
    import pandas as pd
    den, df, ra = kho["den"], kho["hop_dong"], []
    if (nay - den).days > NGAY_TRE:
        ra.append(_loi("nhe", f"Hợp đồng mới tới {den:%d/%m}, chậm {(nay - den).days} ngày. Kiểm lại việc nạp file."))
    moc = pd.Timestamp(den)
    moi = df[(df.ngay_tao > moc - timedelta(days=30)) & (df.ngay_tao <= moc)]
    cu = df[(df.ngay_tao > moc - timedelta(days=60)) & (df.ngay_tao <= moc - timedelta(days=30))]
    co = {d.date() for d in moi.ngay_tao.dropna()}
    trong = [den - timedelta(days=i) for i in range(29, -1, -1) if den - timedelta(days=i) not in co]
    if trong:
        ra.append(_loi("nang", f"{len(trong)} ngày trong 30 ngày qua không có hợp đồng nào ({', '.join(f'{d:%d/%m}' for d in trong[:5])}). Có thể thiếu file."))
    if len(cu) and (len(cu) - len(moi)) * 100 / len(cu) >= GIAM_CHI_NHANH_PCT:
        ra.append(_loi("nang", f"Hợp đồng cả chi nhánh 30 ngày giảm mạnh: {len(cu)} xuống {len(moi)}. Kiểm đã nạp đủ file chưa."))
    if len(moi):
        thieu = round(float((moi.phuong == "").mean()) * 100)
        if thieu >= KHONG_PHUONG_PCT:
            ra.append(_loi("nhe", f"{thieu}% hợp đồng 30 ngày không ghép được phường, số theo phường đang thấp hơn thật."))
    return ra


def _vo_ly(x: dict) -> str:
    ngoai = lambda v: v is not None and not 0 <= v <= 100                                              # noqa: E731
    if (x["da_online_6_thang"] or 0) > (x["hd_6_thang"] or 0):
        return "số đã online nhiều hơn số hợp đồng"
    if ngoai(x["ty_le_online_pct"]) or ngoai(x["noi_khac_ban_vao_pct"]) or ngoai((x["dvkh"] or {}).get("roi_mang_pct")):
        return "có tỷ lệ nằm ngoài 0 đến 100%"
    port = x["port"]
    if port and not 0 <= port["trong"] <= port["tong"]:
        return "port trống nhiều hơn tổng port"
    return ""


def _kiem_phuong(kho: dict) -> list[dict]:
    ra = []
    for ma, x in kho["phuong"].items():
        sai = _vo_ly(x)
        if sai:
            ra.append(_loi("nang", f"{x['phuong']}: {sai}.", ma))
        cu, moi = x["cn_ban_30_truoc"], x["cn_ban_30_ngay"]
        if cu is not None and moi is not None and cu >= DOT_BIEN_TOI_THIEU and abs(moi - cu) * 100 / cu >= DOT_BIEN_PCT:
            ra.append(_loi("nhe", f"{x['phuong']}: bán đột biến, 30 ngày trước {cu}, 30 ngày gần nhất {moi}. Nên hỏi lại trước khi tin.", ma))
    return ra


def _kiem_nhat_ky(kho: dict) -> tuple[list[dict], set]:
    """(điều nghi, mã các nhật ký nghi). Số bị nghi không vào hồ sơ phường và không dùng để rút bài học."""
    ra, nghi = [], set()
    for x in kho["ds_nk"]:
        ten = f"{x['phong_code']} {x['ngay']:%d/%m} {kho['phuong'][x['ma']]['phuong']}"
        if (x["ho_ghe"] or 0) > HO_GHE_TOI_DA:
            ra.append(_loi("nang", f"Nhật ký {ten}: ghé {x['ho_ghe']} hộ trong một buổi, cao bất thường.", x["ma"]))
            nghi.add(x["id"])
        elif (x["ho_gap"] or 0) >= KY_TOI_THIEU_HO and (x["ky_nong"] or 0) * 100 / x["ho_gap"] > KY_PCT_NGHI:
            ra.append(_loi("nang", f"Nhật ký {ten}: ký {x['ky_nong']} trên {x['ho_gap']} hộ gặp, cao bất thường.", x["ma"]))
            nghi.add(x["id"])
    khoa = lambda x: (x["phong_code"], *(x[k] for k in SO_NK))                                         # noqa: E731
    lap = Counter(khoa(x) for x in kho["ds_nk"] if x["ho_gap"])
    for (phong, *_), n in ((k, n) for k, n in lap.items() if n > 1):
        ra.append(_loi("nang", f"{phong}: {n} nhật ký có các con số giống hệt nhau, nên kiểm có chép lại không."))
    nghi |= {x["id"] for x in kho["ds_nk"] if lap.get(khoa(x), 0) > 1}
    return ra, nghi


def kiem(kho: dict, nay: date) -> list[dict]:
    """Soát rồi ÁP DỤNG vào `kho`: đánh dấu phường nghi, bỏ nhật ký nghi khỏi hồ sơ. Trả các điều cần xem, nặng trước."""
    chung = _kiem_hop_dong(kho, nay)
    phuong = _kiem_phuong(kho)
    nhat_ky, nghi = _kiem_nhat_ky(kho)
    for x in phuong:
        kho["phuong"][x["ma"]]["canh_bao_du_lieu"].append(x["chu"])
    kho["nghi"] = {x["ma"] for x in phuong if x["muc"] == "nang"}
    kho["so_ban_nghi"] = any(x["muc"] == "nang" for x in chung)
    if kho["so_ban_nghi"]:
        kho["thieu"].append(SO_BAN_NGHI)
    for ma in {x["ma"] for x in kho["ds_nk"] if x["id"] in nghi}:
        kho["phuong"][ma]["nhat_ky"] = sl.nhat_ky_phuong([x for x in kho["ds_nk"] if x["ma"] == ma and x["id"] not in nghi])
    kho["ds_nk"] = [x for x in kho["ds_nk"] if x["id"] not in nghi]
    return sorted(chung + phuong + nhat_ky, key=lambda x: x["muc"] != "nang")


def chay_buoc(kho: dict, nay: date, ghi, trang_thai) -> list[dict]:
    """Một bước của lượt chạy: soát, ghi nhật ký làm việc, đặt trạng thái. `ghi(tác nhân, chữ, mức)`."""
    trang_thai(6, "dang", "Đang soát số")
    ghi(6, f"Soát hợp đồng 60 ngày, số của {len(kho['phuong'])} phường và {len(kho['ds_nk'])} nhật ký.", "tra")
    for chu in list(kho["thieu"]):
        ghi(6, chu, "canh")
    ds = kiem(kho, nay)
    for x in ds[:12]:
        ghi(6, x["chu"], "canh" if x["muc"] == "nang" else "")
    nang = sum(1 for x in ds if x["muc"] == "nang")
    if len(ds) > 12:
        ghi(6, f"Còn {len(ds) - 12} điều nữa, xem ở phần Kiểm dữ liệu bên dưới.")
    ghi(6, f"Soát xong: {nang} điều nghiêm trọng, {len(ds) - nang} điều nên để ý." if ds else "Soát xong: không thấy số bất thường.", "dat")
    ghi(6, "Chuyển hồ sơ đã soát cho Học bài học.", "chuyen")
    trang_thai(6, "xong", f"{nang} nghiêm trọng, {len(ds) - nang} để ý")
    return ds
