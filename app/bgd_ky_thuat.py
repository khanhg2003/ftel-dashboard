"""Đọc file "Chỉ số DVKH 2026" cho ô Kỹ thuật của trang Tổng quan 4 khối.

File nặng khoảng 20 MB (giải nén gần 150 MB, phần lớn là danh sách từng ca) nên KHÔNG mở cả file: chỉ giải nén đúng sheet
"Chỉ số chung kĩ thuật theo chi nhánh", lấy dòng chi nhánh và dòng đội trưởng (bỏ từng block). Đây là số trong NGÀY và
sheet không ghi ngày, nên trang chỉ ghi giờ nạp.
"""
from __future__ import annotations

import io
import posixpath
import re
import unicodedata
import zipfile
from datetime import date, timedelta
from xml.etree import ElementTree as ET

from app import bgd_kho
from app.bgd_kho import LoiFile

KHOA = "bgd.ky_thuat"
TOI_DA_BYTE = 40 * 1024 * 1024
TOI_DA_PHAN = 80 * 1024 * 1024                  # một phần bên trong file sau khi giải nén
_N = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
COT = {"ten": "phòng/block", "ns": "số lg ns", "tk": "tk", "bt": "bt", "cll2": "cll2", "ty_cll2": "tỉ lệ cll2",
       "dung_hen": "đúng hẹn tk-bt", "rp_tk": "rp tk", "rp_bt": "rp bt", "loi_7n": "7 ngày tk-bt", "csat": "csat 1,2", "hang": "rank"}
PHAN_TRAM = ("ty_cll2", "dung_hen", "loi_7n")


def _chuan(v) -> str:
    return " ".join(unicodedata.normalize("NFC", str(v or "")).split()).lower()


def _xml(z: zipfile.ZipFile, ten: str):
    if z.getinfo(ten).file_size > TOI_DA_PHAN:
        raise LoiFile("File có phần quá lớn, không đọc được.")
    return ET.fromstring(z.read(ten))


def _duong_dan_sheet(z: zipfile.ZipFile) -> str:
    dich = {r.get("Id"): r.get("Target") for r in _xml(z, "xl/_rels/workbook.xml.rels")}
    for s in _xml(z, "xl/workbook.xml").iter(_N + "sheet"):
        if "thuật theo chi" in _chuan(s.get("name")):
            t = dich[s.get(_R + "id")]
            return t.lstrip("/") if t.startswith("/") else posixpath.join("xl", t)
    raise LoiFile('File không có sheet "Chỉ số chung kĩ thuật theo chi nhánh". Cần đúng file "Chỉ số DVKH 2026".')


def _dinh_dang(z: zipfile.ZipFile) -> list[str]:
    """Mã định dạng theo từng kiểu ô (chỉ dùng cho ô bị Google Sheet đổi thành ngày)."""
    st = _xml(z, "xl/styles.xml")
    ma = {f.get("numFmtId"): f.get("formatCode") for f in st.iter(_N + "numFmt")}
    xfs = st.find(_N + "cellXfs")
    return [] if xfs is None else [ma.get(x.get("numFmtId"), "") for x in xfs]


def _dong_sheet(noi_dung: bytes) -> list[dict]:
    """Mỗi dòng {chữ cái cột: (giá trị, định dạng)} của sheet kỹ thuật."""
    try:
        z = zipfile.ZipFile(io.BytesIO(noi_dung))
        duong = _duong_dan_sheet(z)
        chuoi = []
        if "xl/sharedStrings.xml" in z.namelist():
            chuoi = ["".join(t.text or "" for t in si.iter(_N + "t")) for si in _xml(z, "xl/sharedStrings.xml").iter(_N + "si")]
        kieu, goc = _dinh_dang(z), _xml(z, duong)
    except LoiFile:
        raise
    except Exception as e:
        raise LoiFile("Không mở được file. Hãy tải bản Excel (.xlsx) từ Google Sheet.") from e
    ra = []
    for row in goc.iter(_N + "row"):
        o = {}
        for c in row.findall(_N + "c"):
            v = c.find(_N + "v")
            chu = "".join(t.text or "" for t in c.iter(_N + "t")) if c.get("t") == "inlineStr" else (None if v is None else v.text)
            if chu is None or chu == "":
                continue
            if c.get("t") == "s":
                chu = chuoi[int(chu)]
            s = int(c.get("s") or 0)
            o[re.sub(r"\d", "", c.get("r") or "")] = (chu, kieu[s] if s < len(kieu) else "")
        ra.append(o)
    return ra


def _so(o: tuple[str, str] | None, phan_tram: bool = False) -> float | None:
    if o is None:
        return None
    chu, ma = o
    chu = chu.strip()
    try:
        if chu.endswith("%"):
            return round(float(chu[:-1].replace(",", ".")), 2)
        v = float(chu.replace(",", "."))
    except ValueError:
        return None
    if v > 10000 and ma and "d" in ma and "m" in ma:      # "13.08" bị đổi thành ngày 13/08: lấy đúng số đang hiện trên sheet
        d = date(1899, 12, 30) + timedelta(days=int(v))
        return float(f"{d.day}.{d.month:02d}" if "mm" in ma else f"{d.day}.{d.month}")
    return round(v * 100 if phan_tram and v <= 1 else v, 2)


def doc_file(noi_dung: bytes) -> dict:
    if len(noi_dung) > TOI_DA_BYTE:
        raise LoiFile("File lớn quá 40 MB.")
    dong = _dong_sheet(noi_dung)
    dau = next((i for i, d in enumerate(dong) if any(_chuan(v) == COT["ten"] for v, _ in d.values())), None)
    if dau is None:
        raise LoiFile('Sheet kỹ thuật không còn cột "PHÒNG/BLOCK": mẫu đã đổi.')
    cot = {_chuan(v): chu_cai for chu_cai, (v, _) in dong[dau].items()}
    thieu = [ten for k, ten in COT.items() if ten not in cot and k != "hang"]
    if thieu:
        raise LoiFile("Sheet kỹ thuật thiếu cột: " + ", ".join(thieu) + ".")

    def mot(d: dict) -> dict:
        ra = {k: _so(d.get(cot.get(ten)), k in PHAN_TRAM) for k, ten in COT.items() if k != "ten"}
        return {"ten": d.get(cot[COT["ten"]], ("", ""))[0].strip(), **ra}
    cac = [mot(d) for d in dong[dau + 1:] if d.get(cot[COT["ten"]])]
    la_cn = [i for i, x in enumerate(cac) if re.search(r"\b(DNG|QNM)-\d+$", x["ten"])]
    if not la_cn:
        raise LoiFile('Sheet kỹ thuật không có dòng chi nhánh (dạng "TIN DNG-01").')
    chi_nhanh = [cac[i] for i in la_cn]
    doi = [x for x in cac[la_cn[-1] + 1:] if x["bt"] is not None]
    return {"chi_nhanh": chi_nhanh, "doi": doi}


def luu(du_lieu: dict, ten_file: str, nguoi: str) -> None:
    bgd_kho.luu(KHOA, du_lieu, ten_file, nguoi, "bgd_nap_ky_thuat")


def doc() -> dict | None:
    return bgd_kho.doc(KHOA)
