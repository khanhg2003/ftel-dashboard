"""Đọc file "QUẢN LÝ NHÂN SỰ DNG (realtime)" của khối Hành chính nhân sự cho trang Tổng quan 4 khối.

File có CCCD, số điện thoại, địa chỉ, tài khoản ngân hàng của nhân viên: app CHỈ lấy số gộp (quân số, vào / nghỉ, định biên,
thâm niên), không lưu file, không lưu tên hay bất kỳ thông tin cá nhân nào. Số lấy đúng từ các sheet tổng hợp của file
(`BC NHÂN SỰ`, `QUOTA`), không tính lại công thức của HR; riêng nghỉ theo tháng đếm từ cột "Ngày nghỉ việc" của `DS OUT`.
"""
from __future__ import annotations

import io
import json
from datetime import date, datetime

from sqlalchemy import select

from app.db import session_scope
from app.models import AuditLog, CaiDat
from app.thoi_gian import gio_viet_nam

KHOA = "bgd.nhan_su"
TOI_DA_BYTE = 10 * 1024 * 1024
THAM_NIEN = (("<3T", "Dưới 3 tháng"), ("3T-6T", "3–6 tháng"), ("6T-12T", "6–12 tháng"), ("12T-24T", "1–2 năm"), (">24T", "Trên 2 năm"))
NHOM_TONG = ("Total FTEL", "Total DNG")


class LoiFile(ValueError):
    """File không đúng mẫu: câu báo hiện thẳng cho người dùng."""


def _chu(v) -> str:
    return "" if v is None else str(v).strip()


def _so(v) -> float:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    try:
        return float(_chu(v).replace(",", "."))
    except ValueError:
        return 0.0


def _dong_sheet(wb, ten: str, toi_da: int = 400, cot: int = 32) -> list[tuple]:
    if ten not in wb.sheetnames:
        raise LoiFile(f'File không có sheet "{ten}". Cần đúng file "Quản lý nhân sự DNG (realtime)".')
    ws = wb[ten]
    ws.reset_dimensions()                      # file xuất từ Google Sheet ghi sai kích thước trang
    return [tuple(r) + (None,) * (cot - len(r)) for r in ws.iter_rows(max_row=toi_da, max_col=cot, values_only=True)]


def _tim(dong: list[tuple], chu: str, tu: int = 0) -> tuple[int, int]:
    """(dòng, cột) của ô đầu tiên chứa `chu` (không phân biệt hoa thường) tính từ dòng `tu`."""
    for i in range(tu, len(dong)):
        for j, v in enumerate(dong[i]):
            if chu.lower() in _chu(v).lower():
                return i, j
    raise LoiFile(f'Không thấy mục "{chu}" trong file: mẫu báo cáo đã đổi.')


def _den_dong_tong(dong: list[tuple], tu: int, nhan: str) -> tuple[list[tuple], tuple]:
    """(các dòng dữ liệu, dòng tổng) từ dòng `tu` tới dòng có ô đúng bằng `nhan`."""
    for i in range(tu, len(dong)):
        if any(_chu(v).upper() == nhan for v in dong[i][:3]):
            return dong[tu:i], dong[i]
    raise LoiFile(f'Không thấy dòng "{nhan}" trong file: mẫu báo cáo đã đổi.')


def _khoi(bc: list[tuple]) -> tuple[list[dict], dict, str | None]:
    h, k = _tim(bc, "KHỐI")
    dong, tong = _den_dong_tong(bc, h + 2, "TỔNG")

    def doc(r, ten):
        return {"ten": ten, "dau_nam": int(_so(r[k + 1])), "hien_tai": int(_so(r[k + 2])), "tang": int(_so(r[k + 3])),
                "vao": int(_so(r[k + 4])), "nghi": int(_so(r[k + 5])), "tor": round(_so(r[k + 6]) * 100, 1)}
    ngay = bc[h + 1][k + 2]
    return ([doc(r, _chu(r[k])) for r in dong if _chu(r[k])], doc(tong, "Tổng"),
            ngay.date().isoformat() if isinstance(ngay, (datetime, date)) else None)


def _tham_nien(bc: list[tuple]) -> list[dict]:
    h, _ = _tim(bc, "THÂM NIÊN NHÂN SỰ HIỆN")
    _, tong = _den_dong_tong(bc, h + 2, "TỔNG DNG")
    cot = {_chu(v).replace(" ", ""): j for j, v in enumerate(bc[h + 1])}
    thieu = [m for m, _ in THAM_NIEN if m not in cot]
    if thieu:
        raise LoiFile("Bảng thâm niên thiếu cột " + ", ".join(thieu) + ".")
    return [{"ten": ten, "so": int(_so(tong[cot[m]]))} for m, ten in THAM_NIEN]


def _phong(bc: list[tuple]) -> tuple[list[dict], dict]:
    """Bảng vào / nghỉ theo bộ phận và tỷ trọng người nghỉ làm chưa tới 3 tháng."""
    h, _ = _tim(bc, "THÂM NIÊN NHÂN SỰ OU")
    cot_ten = next(j for j, v in enumerate(bc[h]) if _chu(v) == "Bộ phận")
    dong, tong = _den_dong_tong(bc, h + 2, "TỔNG")
    ra = [{"ten": _chu(r[cot_ten]), "hien_tai": int(_so(r[cot_ten + 2])), "nghi": int(_so(r[cot_ten + 4])),
           "tor": round(_so(r[cot_ten + 5]) * 100, 1)} for r in dong if _chu(r[cot_ten])]
    nghi = int(_so(tong[cot_ten + 4]))
    moi = int(_so(tong[cot_ten + 6]))
    return ra, {"nghi": nghi, "duoi_3t": moi}


def _dinh_bien(wb) -> dict:
    q = _dong_sheet(wb, "QUOTA", toi_da=40, cot=24)
    h, _ = _tim(q, "Đơn vị")
    cot = {_chu(v): j for j, v in enumerate(q[h]) if _chu(v)}
    if "Total DNG" not in cot:
        raise LoiFile('Sheet QUOTA thiếu cột "Total DNG".')

    def dong(nhan: str):
        for r in q[h + 1:]:
            if nhan.lower() in f"{_chu(r[0])} {_chu(r[1])}".lower():
                return r
        raise LoiFile(f'Sheet QUOTA thiếu dòng "{nhan}".')
    pd_, chenh, hoc, sau = dong("phê duyệt"), dong("thừa"), dong("Học việc"), dong("Quota 2027")
    hien = q[q.index(chenh) - 1]               # dòng số hiện tại đứng ngay trên dòng thừa / thiếu
    t = cot["Total DNG"]
    nhom = [{"ten": ten, "chenh": int(_so(chenh[j]))} for ten, j in cot.items()
            if ten not in NHOM_TONG and ten not in ("Đơn vị", "Thời điểm") and int(_so(chenh[j]))]
    return {"phe_duyet": int(_so(pd_[t])), "hien_tai": int(_so(hien[t])), "hoc_viec": int(_so(hoc[t])),
            "nam_sau": int(_so(sau[t])), "nhom": sorted(nhom, key=lambda x: x["chenh"])}


def _nghi_theo_thang(wb, nam: int) -> list[int]:
    d = _dong_sheet(wb, "DS OUT", toi_da=3000, cot=30)
    h, _ = _tim(d, "Ngày nghỉ việc")
    j = next(j for j, v in enumerate(d[h]) if "ngày nghỉ việc" in _chu(v).lower())
    ra = [0] * 12
    for r in d[h + 1:]:
        if isinstance(r[j], (datetime, date)) and r[j].year == nam:
            ra[r[j].month - 1] += 1
    return ra


def doc_file(noi_dung: bytes) -> dict:
    import openpyxl
    if len(noi_dung) > TOI_DA_BYTE:
        raise LoiFile("File lớn quá 10 MB.")
    try:
        wb = openpyxl.load_workbook(io.BytesIO(noi_dung), data_only=True, read_only=True)
    except Exception as e:
        raise LoiFile("Không mở được file. Hãy tải bản Excel (.xlsx) từ Google Sheet.") from e
    try:
        bc = _dong_sheet(wb, "BC NHÂN SỰ")
        khoi, tong, ngay = _khoi(bc)
        phong, nghi_moi = _phong(bc)
        nam = int((ngay or gio_viet_nam().date().isoformat())[:4])
        return {"ngay": ngay, "nam": nam, "khoi": khoi, "tong": tong, "tham_nien": _tham_nien(bc), "phong": phong,
                "nghi_moi": nghi_moi, "dinh_bien": _dinh_bien(wb), "nghi_thang": _nghi_theo_thang(wb, nam)}
    finally:
        wb.close()


def luu(du_lieu: dict, ten_file: str, nguoi: str) -> None:
    goi = {**du_lieu, "nap_luc": gio_viet_nam().strftime("%d/%m/%Y %H:%M"), "nap_boi": nguoi}
    with session_scope() as s:
        r = s.get(CaiDat, KHOA)
        if r is None:
            r = CaiDat(khoa=KHOA)
            s.add(r)
        r.gia_tri, r.updated_by = json.dumps(goi, ensure_ascii=False), nguoi
        s.add(AuditLog(username=nguoi, action="bgd_nap_nhan_su", detail=f"{ten_file[:150]} · số ngày {du_lieu.get('ngay')}"))


def doc() -> dict | None:
    with session_scope() as s:
        v = s.execute(select(CaiDat.gia_tri).where(CaiDat.khoa == KHOA)).scalar_one_or_none()
    return json.loads(v) if v else None
