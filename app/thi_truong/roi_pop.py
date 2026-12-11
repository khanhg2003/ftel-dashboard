"""Rời mạng theo POP, đọc từ file Excel tổng hợp của khối Dịch vụ khách hàng ("Rơi mang POP <năm>.xlsx", nạp từ 09/12/2026).

File là hai bảng pivot "Count of POP" cùng một tập lượt rời mạng: (1) POP x tháng x tình trạng hợp đồng, (2) POP x lý do (cả kỳ, KHÔNG chia tháng).
Giữ đúng cách đếm của file: mọi tình trạng đều tính là một lượt rời mạng. Số đọc được phải khớp dòng "Grand Total" của từng bảng và hai bảng khớp nhau,
lệch thì từ chối file. Mỗi lần nạp thay toàn bộ số của năm đó (file luỹ kế). Số của DVKH nhưng ai vào được mục Đi thị trường cũng xem (Ban Giám đốc và trưởng phòng, CEO chốt 09/12/2026); chỉ Ban Giám đốc nạp. Không có dữ liệu khách.
"""
from __future__ import annotations

import re
from calendar import monthrange
from datetime import date

import pandas as pd
from sqlalchemy import delete, insert, text

from app.bo_nho import ghi, nho
from app.db import engine, session_scope
from app.models import AuditLog
from app.thi_truong import doc_nguon, models, nang_luc
from app.thi_truong.dia_ban import ma_pop
from app.thi_truong.doc_nguon import LoiNguon

LOAI_NAP = "roi_pop"
CHAM_DUT = "Đã chấm dứt hợp đồng"            # tên tình trạng dùng để nhận ra bảng theo tháng và để tách trong cửa sổ chi tiết
KHONG_LY_DO = "Không ghi lý do"
KHONG_TINH_TRANG = "Không ghi tình trạng"
_SAI_FILE = "Không phải file rời mạng theo POP: cần hai bảng đếm theo POP (một theo tháng và tình trạng, một theo lý do), mỗi bảng có dòng Grand Total."


def _chu(v) -> str:
    return str(v if v is not None else "").strip()


def _o(dong: list, j: int) -> str:
    return _chu(dong[j]) if j < len(dong) else ""


def _so_o(v: str) -> int:
    try:
        return int(round(float(v))) if v else 0
    except ValueError:
        raise LoiNguon(f'Ô số đếm có chữ "{v[:20]}", kiểm tra lại file.') from None


def _cot_thang(dau_thang: list, tieu_de: list) -> dict:
    """{cột: (tháng, tình trạng)}. Dòng trên ghi số tháng ở cột đầu của nhóm; bỏ cột "N Total" và Grand Total.
    Tháng không đọc được (file có nhóm "#VALUE!") ghi là 0, cột không tên tình trạng vẫn đếm."""
    ra, thang = {}, 0
    for j in range(1, max(len(dau_thang), len(tieu_de))):
        dau = _o(dau_thang, j)
        if dau.endswith("Total"):
            continue
        if dau:
            so = re.fullmatch(r"(\d{1,2})(?:\.0)?", dau)
            thang = int(so.group(1)) if so and 1 <= int(so.group(1)) <= 12 else 0
        ra[j] = (thang, _o(tieu_de, j) or KHONG_TINH_TRANG)
    return ra


def _mot_bang(dong: list[list], i: int, cot: dict) -> tuple[list[tuple], int]:
    """([(pop, khoá cột, số)], tổng) của bảng có dòng tiêu đề ở `i`, kiểm khớp dòng Grand Total. POP trống hoặc không đúng dạng ghi là ""."""
    ra, tong = [], 0
    for r in dong[i + 1:]:
        ten = _o(r, 0)
        if ten == "Grand Total":
            ghi_trong_file = _so_o(next((_chu(v) for v in reversed(r[1:]) if _chu(v)), ""))
            if ghi_trong_file != tong:
                raise LoiNguon(f"Cộng các dòng được {tong} nhưng Grand Total trong file ghi {ghi_trong_file}. Làm mới (Refresh) bảng trong Excel rồi lưu lại.")
            return ra, tong
        pop = ma_pop(ten)
        for j, khoa in cot.items():
            so = _so_o(_o(r, j))
            if so:
                ra.append((pop, khoa, so))
                tong += so
    raise LoiNguon(_SAI_FILE)


def _doc_csv(du_lieu: bytes) -> list[list]:
    """Đọc file CSV (UTF-8 / UTF-8-SIG / CP1258 / CP1252) thành danh sách dòng tương thích `_doc_xlsx`."""
    import csv
    import io
    text_data = None
    for enc in ("utf-8-sig", "utf-8", "cp1258", "cp1252"):
        try:
            text_data = du_lieu.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text_data is None:
        raise LoiNguon("Không đọc được bảng chữ trong file CSV. Hãy lưu lại dạng CSV UTF-8 hoặc .xlsx.")
    return list(csv.reader(io.StringIO(text_data)))


def doc_file(du_lieu: bytes, ten_file: str = "") -> dict:
    """{thang: DataFrame(pop, thang, tinh_trang, so), ly_do: DataFrame(pop, ly_do, so), tong}."""
    try:
        la_csv = ten_file.lower().endswith(".csv") or not du_lieu.startswith(b"PK")
        dong = _doc_csv(du_lieu) if la_csv else doc_nguon._doc_xlsx(du_lieu)
    except LoiNguon:
        raise
    except Exception as e:                                                   # noqa: BLE001 - mọi kiểu hỏng file đều báo một câu dễ hiểu
        raise LoiNguon("Không mở được file. Lưu lại dạng .xlsx hoặc .csv rồi thử lại.") from e
    theo_thang = theo_ly_do = None
    for i, r in enumerate(dong):
        if _o(r, 0) != "POP" or i == 0:
            continue
        if CHAM_DUT in [_chu(v) for v in r]:
            theo_thang = _mot_bang(dong, i, _cot_thang(dong[i - 1], r))
        elif any(_chu(v).lower().startswith("lý do") for v in dong[i - 1]):
            tieu = [_chu(v) for v in r]
            cuoi = tieu.index("Grand Total") if "Grand Total" in tieu else len(tieu)
            theo_ly_do = _mot_bang(dong, i, {j: tieu[j] or KHONG_LY_DO for j in range(1, cuoi)})     # cột lý do trống tên = không ghi lý do
    if theo_thang is None or theo_ly_do is None:
        raise LoiNguon(_SAI_FILE)
    if theo_thang[1] != theo_ly_do[1] or not theo_thang[1]:
        raise LoiNguon(f"Hai bảng trong file lệch nhau: theo tháng {theo_thang[1]}, theo lý do {theo_ly_do[1]}.")
    thang = pd.DataFrame([(p, k[0], k[1], s) for p, k, s in theo_thang[0]], columns=["pop", "thang", "tinh_trang", "so"])
    ly_do = pd.DataFrame(theo_ly_do[0], columns=["pop", "ly_do", "so"])
    if not thang.thang.gt(0).any() or not thang["pop"].ne("").any():
        raise LoiNguon(_SAI_FILE)
    return {"thang": thang.groupby(["pop", "thang", "tinh_trang"], as_index=False).so.sum(), "ly_do": ly_do.groupby(["pop", "ly_do"], as_index=False).so.sum(),
            "tong": theo_thang[1]}


def nam_cua(ten_file: str, nay) -> int:
    """Năm nằm ở TÊN file (trong bảng không có); tên không ghi năm thì lấy năm đang chạy."""
    nam = [int(x) for x in re.findall(r"(?<!\d)(20\d\d)(?!\d)", ten_file or "")]
    return nam[-1] if nam else nay.year


@ghi(nang_luc.NHOM)
def luu(du_lieu: bytes, ten_file: str, nguoi: str, now) -> str:
    models.dam_bao_bang()
    kq, nam = doc_file(du_lieu, ten_file), nam_cua(ten_file, now)
    thang, ly_do = kq["thang"], kq["ly_do"]
    dau, cuoi = int(thang.thang[thang.thang > 0].min()), int(thang.thang.max())
    if (nam, cuoi) > (now.year, now.month):
        raise LoiNguon(f"File có số tới tháng {cuoi}/{nam}, nằm ở tương lai. Đặt năm đúng vào tên file.")
    tu, den = date(nam, dau, 1), date(nam, cuoi, monthrange(nam, cuoi)[1])
    khong_pop = int(thang.so[thang["pop"] == ""].sum())
    T = models.TtRoiPop
    with session_scope() as s:
        s.execute(delete(T).where(T.nam == nam))
        nang_luc._bo_lan_nap_rong(s, LOAI_NAP, T)
        nap = models.TtNguonNap(loai=LOAI_NAP, ten_file=ten_file[:200], nap_luc=now, nap_boi=nguoi, so_dong=kq["tong"], so_khop=kq["tong"] - khong_pop, tu=tu, den=den)
        s.add(nap)
        s.flush()
        goc = {"nap_id": nap.id, "nam": nam}
        s.execute(insert(T), [{**goc, "kieu": "thang", "pop": r["pop"], "thang": int(r["thang"]), "nhan": r["tinh_trang"][:150], "so": int(r["so"])} for r in thang.to_dict("records")]
                  + [{**goc, "kieu": "ly_do", "pop": r["pop"], "thang": 0, "nhan": r["ly_do"][:150], "so": int(r["so"])} for r in ly_do.to_dict("records")])
        s.add(AuditLog(username=nguoi, action="di_thi_truong_nap", detail=f"{ten_file}: rời mạng POP năm {nam}, {kq['tong']} lượt"))
    so_pop = thang["pop"][thang["pop"] != ""].nunique()
    return (f"Rời mạng theo POP: lưu {_so(kq['tong'])} lượt của {so_pop} POP, tháng {dau} đến {cuoi}/{nam}."
            + (f" Trong đó {_so(khong_pop)} lượt không ghi mã POP nên không vào bảng POP." if khong_pop else ""))


def _so(v: int) -> str:
    return f"{v:,}".replace(",", ".")


@nho(nang_luc.NHOM, 300)
def doc() -> pd.DataFrame:
    models.dam_bao_bang()
    return pd.read_sql_query(text("SELECT nam, kieu, pop, thang, nhan, so FROM tt_roi_pop"), engine)


def _ky(df: pd.DataFrame) -> pd.Series:
    """"YYYY-MM" của từng dòng theo tháng, cùng dạng với kỳ của bảng địa bàn."""
    return df.nam.astype(str) + "-" + df.thang.astype(str).str.zfill(2)


def _chu_ky(ky: list[str]) -> str:
    chu = lambda k: f"{k[5:]}/{k[:4]}"                                                  # noqa: E731
    return f"tháng {chu(ky[0])}" if len(ky) == 1 else f"tháng {chu(ky[0])} đến {chu(ky[-1])}"


def theo_pop(cac_thang: list[str]) -> dict:
    """Cho bảng POP: {so: {pop: số lượt trong các tháng `cac_thang`}, ly_do: {pop: lý do nhiều nhất}, ky: chữ ghi khoảng tháng có số}.
    Không tháng nào trong `cac_thang` có số thì `so` rỗng và `ky` rỗng (bảng để trống, không ghi 0)."""
    df = doc()
    if df.empty:
        return {"so": {}, "ly_do": {}, "ky": ""}
    t = df[(df.kieu == "thang") & (df.thang > 0)]
    ky = _ky(t)
    trong = ky.isin(cac_thang)
    so = t[trong].groupby("pop").so.sum()
    co = set(ky)
    so = {p: int(so.get(p, 0)) for p in set(t["pop"]) - {""}} if trong.any() else {}      # POP có trong file mà kỳ này không rời ai là 0
    ld = df[(df.kieu == "ly_do") & (df.nam == df.nam.max()) & (df["pop"] != "")]
    nhieu = ld[ld.nhan != KHONG_LY_DO].sort_values(["so", "nhan"], ascending=[False, True]).drop_duplicates("pop")
    tong = ld.groupby("pop").so.sum()
    ly_do = {r.pop_: f"{r.nhan} ({r.so * 100 / tong[r.pop_]:.0f}%)" for r in nhieu.rename(columns={"pop": "pop_"}).itertuples()}
    return {"so": so, "ly_do": ly_do, "ky": _chu_ky(sorted(co & set(cac_thang))) if so else ""}


def cua_pop(pop: str, toi_da: int = 6) -> dict | None:
    """Một POP, năm mới nhất: {nam, thang: [{thang, cham_dut, khac}], tong, cham_dut, ly_do: [(lý do, số, %)], khong_ro_thang}; None khi file không có POP này."""
    df = doc()
    if df.empty:
        return None
    nam = int(df.nam.max())
    x = df[(df.nam == nam) & (df["pop"] == pop)]
    if x.empty:
        return None
    t = x[x.kieu == "thang"]
    cuoi = int(df.thang[(df.nam == nam) & (df.kieu == "thang")].max())
    cham = t[t.nhan == CHAM_DUT].groupby("thang").so.sum()
    moi = t.groupby("thang").so.sum()
    thang = [{"thang": m, "cham_dut": int(cham.get(m, 0)), "khac": int(moi.get(m, 0) - cham.get(m, 0))} for m in range(1, cuoi + 1)]
    tong = int(t.so.sum())
    ld = x[x.kieu == "ly_do"].sort_values(["so", "nhan"], ascending=[False, True])
    return {"nam": nam, "thang": thang, "tong": tong, "cham_dut": int(cham.sum()), "khong_ro_thang": int(moi.get(0, 0)),
            "ly_do": [(r.nhan, int(r.so), r.so * 100 / tong) for r in ld.head(toi_da).itertuples()]}


def tom_tat() -> dict | None:
    """Cho tab Nguồn dữ liệu: {so_pop, tong, khong_pop, den (ngày cuối tháng có số), ky}."""
    df = doc()
    t = df[(df.kieu == "thang")] if len(df) else df
    if t.empty:
        return None
    ky = sorted(set(_ky(t[t.thang > 0])))
    nam, thang = int(ky[-1][:4]), int(ky[-1][5:])
    return {"so_pop": t["pop"][t["pop"] != ""].nunique(), "tong": int(t.so.sum()), "khong_pop": int(t.so[t["pop"] == ""].sum()),
            "den": date(nam, thang, monthrange(nam, thang)[1]), "ky": _chu_ky(ky)}
