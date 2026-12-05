"""Đọc file tải lên của khối Kỹ thuật và hạ tầng port cho "Đi thị trường" (giai đoạn 3). Hàm thuần, không đụng database.

Kỹ thuật: đúng các báo cáo xuất từ hệ thống, nhận ra bằng TÊN CỘT (không theo tên file): tồn triển khai, triển khai đúng hẹn, checklist lặp, checklist sau triển khai.
Hạ tầng: một bảng port theo POP (hoặc tập điểm): POP, tổng port, đã dùng, còn trống (hai trong ba là đủ), ngày chốt (không có cột thì lấy ngày người nạp chọn).
KHÔNG đọc tên, số điện thoại, địa chỉ hay ghi chú của khách; chỉ mã hợp đồng, ngày, phường / POP, tài khoản kỹ thuật viên.
File xuất từ hệ thống Kỹ thuật có phần định dạng mà openpyxl không mở được, nên đọc thẳng XML bên trong file .xlsx.
"""
from __future__ import annotations

import io
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import date

import pandas as pd

from app.dvkh.doc_file import bo_dau
from app.thi_truong.dia_ban import ma_pop

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_RID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
TOI_DA_GIAI_NEN = 250 * 1024 * 1024
TEN_LOAI = {"ton": "Tồn triển khai", "trien_khai": "Triển khai (đúng hẹn)", "checklist": "Checklist lặp", "checklist_sau_tk": "Checklist sau triển khai"}
# loại -> (cột bắt buộc để nhận ra, cột hợp đồng, các cột ngày theo thứ tự ưu tiên, cột kỹ thuật viên)
KIEU = {"ton": ({"Số HĐ", "TG tạo PTC", "Sale HĐ"}, "Số HĐ", ("TG tạo PTC",), "Nhân sự"),
        "trien_khai": ({"Số hợp đồng", "Số lần hẹn"}, "Số hợp đồng", ("Ngày hoàn tất PTC", "Ngày online"), "Nhân viên"),
        "checklist": ({"Số HĐ", "Số lần lặp"}, "Số HĐ", ("Tg tạo CL",), "Nhân viên"),
        "checklist_sau_tk": ({"Hợp đồng", "Ngày checklist"}, "Hợp đồng", ("Ngày checklist",), "Nhân viên")}
COT_PHUONG = ("quan/huyen", "quan / huyen", "quan huyen", "phuong/xa", "phuong / xa", "phuong xa", "phuong")
COT_POP = ("pop", "tap diem", "thong so tap diem", "ma tap diem")
COT_KT = ["loai", "so_hd", "ngay", "phuong", "pop", "ktv", "dung_hen"]
COT_PORT = {"pop": ("pop", "ma pop", "ten pop", "tap diem", "ma tap diem", "thong so tap diem"),
            "tong": ("tong port", "tong so port", "port lap dat", "so port", "dung luong", "port trien khai", "installed"),
            "dung": ("port su dung", "port da dung", "da dung", "port dang dung", "used"),
            "trong": ("port trong", "port con trong", "con trong", "trong", "free"),
            "ngay": ("ngay", "ngay chot", "thang", "date", "month")}


class LoiNguon(ValueError):
    """File không đọc được; câu chữ tiếng Việt để hiện thẳng cho người nạp."""


def _cot_o(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group():
        n = n * 26 + ord(ch) - 64
    return n - 1


def _doc_xlsx(du_lieu: bytes) -> list[list]:
    """Các dòng của sheet đầu tiên, đọc thẳng XML; ô trống là None."""
    z = zipfile.ZipFile(io.BytesIO(du_lieu))
    if sum(i.file_size for i in z.infolist()) > TOI_DA_GIAI_NEN:
        raise LoiNguon("File quá lớn.")
    chuoi = []
    if "xl/sharedStrings.xml" in z.namelist():
        chuoi = ["".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS)]
    sheet = ET.fromstring(z.read("xl/workbook.xml")).find("m:sheets", NS)[0]
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    dich = rels[sheet.get(_RID)].lstrip("/")
    ra = []
    for r in ET.fromstring(z.read(dich if dich.startswith("xl/") else "xl/" + dich)).iter("{%s}row" % NS["m"]):
        o = {}
        for c in r.findall("m:c", NS):
            v, t = c.find("m:v", NS), c.get("t")
            if t == "inlineStr":
                o[_cot_o(c.get("r"))] = "".join(x.text or "" for x in c.iter("{%s}t" % NS["m"]))
            elif v is not None:
                o[_cot_o(c.get("r"))] = chuoi[int(v.text)] if t == "s" else v.text
        ra.append([o.get(i) for i in range(max(o) + 1)] if o else [])
    return ra


def doc_bang(du_lieu: bytes, ten_file: str) -> pd.DataFrame:
    """File .xlsx (sheet đầu) hoặc .csv -> bảng chữ, dòng đầu là tên cột."""
    try:
        if ten_file.lower().endswith(".csv"):
            return pd.read_csv(io.BytesIO(du_lieu), dtype=str, encoding="utf-8-sig", sep=None, engine="python").fillna("")
        if not ten_file.lower().endswith(".xlsx"):
            raise LoiNguon("Chỉ nhận file .xlsx hoặc .csv.")
        dong = _doc_xlsx(du_lieu)
    except LoiNguon:
        raise
    except Exception as e:                                                   # noqa: BLE001 - mọi kiểu hỏng file đều báo một câu dễ hiểu
        raise LoiNguon(f"Không mở được file {ten_file}. Xuất lại file từ hệ thống rồi thử lại.") from e
    if not dong:
        return pd.DataFrame()
    cot = [str(c or "").strip() for c in dong[0]]
    return pd.DataFrame([(r + [None] * len(cot))[:len(cot)] for r in dong[1:]], columns=cot).fillna("")


def _ngay(s: pd.Series) -> pd.Series:
    """Ngày kiểu "03/11/2026 12:32:16" (ngày trước tháng), "2026-11-03", hoặc số sê-ri của Excel."""
    s = s.astype(str).str.strip()
    so = pd.to_numeric(s, errors="coerce")
    seri = pd.to_datetime("1899-12-30") + pd.to_timedelta(so.where((so > 30000) & (so < 80000)), unit="D")
    iso = s.str.match(r"^\d{4}-\d{2}-\d{2}")
    chu = pd.to_datetime(s.where(so.isna() & ~iso & s.ne("")), format="mixed", dayfirst=True, errors="coerce")
    chuan = pd.to_datetime(s.where(iso), format="mixed", errors="coerce")
    return seri.fillna(chu).fillna(chuan).dt.normalize()


def _tim_cot(cot, ten: tuple) -> str | None:
    theo = {bo_dau(c): c for c in cot}
    return next((theo[t] for t in ten if t in theo), None)


def loai_kt(cot) -> str | None:
    c = set(cot)
    return next((k for k, v in KIEU.items() if v[0] <= c), None)


def doc_ky_thuat(d: pd.DataFrame, ten_file: str) -> tuple[str, pd.DataFrame]:
    """(loại báo cáo, các việc `COT_KT`). phuong / pop chỉ có khi file có cột tương ứng (còn lại ghép theo mã hợp đồng ở bước lưu)."""
    loai = loai_kt(d.columns)
    if loai is None:
        raise LoiNguon(f"Không nhận ra {ten_file}: cần một trong các báo cáo {', '.join(TEN_LOAI.values()).lower()} xuất từ hệ thống Kỹ thuật.")
    _, c_hd, c_ngay, c_ktv = KIEU[loai]
    d = d.reset_index(drop=True)
    ngay = pd.Series(pd.NaT, index=d.index)
    for c in c_ngay:
        if c in d.columns:
            ngay = ngay.fillna(_ngay(d[c]))
    chu = lambda c: d[c].astype(str).str.strip() if c and c in d.columns else pd.Series([""] * len(d))      # noqa: E731
    ra = pd.DataFrame({"loai": loai, "so_hd": chu(c_hd).str.upper(), "ngay": ngay, "phuong": chu(_tim_cot(d.columns, COT_PHUONG)),
                       "pop": chu(_tim_cot(d.columns, COT_POP)).map(ma_pop), "ktv": chu(c_ktv),
                       "dung_hen": (chu("Đúng hẹn") == "1").astype(int) if loai == "trien_khai" and "Đúng hẹn" in d.columns else None})
    ra = ra[ra.so_hd.ne("") & ra.ngay.notna()].drop_duplicates(["so_hd", "ngay", "ktv"]).reset_index(drop=True)
    if ra.empty:
        raise LoiNguon(f"{ten_file}: không có dòng nào đủ mã hợp đồng và ngày.")
    return loai, ra[COT_KT]


def doc_port(d: pd.DataFrame, ngay_chon: date) -> tuple[pd.DataFrame, int]:
    """(bảng pop / tong / dung / trong / ngay đã cộng theo POP, số dòng bỏ qua vì không có mã POP hoặc số sai)."""
    cot = {k: _tim_cot(d.columns, v) for k, v in COT_PORT.items()}
    if cot["pop"] is None or sum(cot[k] is not None for k in ("tong", "dung", "trong")) < 2:
        raise LoiNguon("Bảng port cần cột POP (hoặc Tập điểm) và ít nhất hai trong ba cột: Tổng port, Port đã dùng, Port trống.")
    so = {k: pd.to_numeric(d[cot[k]].astype(str).str.replace(r"[.,](?=\d{3}\b)", "", regex=True), errors="coerce") if cot[k] else None for k in ("tong", "dung", "trong")}
    tong = so["tong"] if so["tong"] is not None else so["dung"] + so["trong"]
    trong = so["trong"] if so["trong"] is not None else tong - so["dung"]
    dung = so["dung"] if so["dung"] is not None else tong - trong
    ngay = _ngay(d[cot["ngay"]]) if cot["ngay"] else pd.Series(pd.NaT, index=d.index)
    ra = pd.DataFrame({"pop": d[cot["pop"]].map(ma_pop), "tong": tong, "dung": dung, "trong": trong, "ngay": ngay.fillna(pd.Timestamp(ngay_chon))})
    tot = ra["pop"].ne("") & ra.tong.notna() & ra.trong.notna() & (ra.trong >= 0) & (ra.dung >= 0) & (ra.trong <= ra.tong)
    bo = int((~tot).sum())
    ra = ra[tot]
    if ra.empty:
        raise LoiNguon("Không có dòng nào đủ mã POP (dạng DNGP123, QNMP044) và số port hợp lệ.")
    ra = ra[ra.ngay == ra.ngay.max()]                                      # nhiều ngày trong một file: chỉ lấy ngày mới nhất
    return ra.groupby(["pop", "ngay"], as_index=False)[["tong", "dung", "trong"]].sum(), bo


MAU_PORT = "POP,Tổng port,Port đã dùng,Port trống,Ngày chốt\nDNGP001,512,430,82,01/12/2026\nQNMP044,256,250,6,01/12/2026\n"
