"""Bản đồ nhiệt theo POP ở tab Tổng quan "Đi thị trường" (CEO duyệt 08/12/2026, đợt 1).

Hợp đồng chỉ ghi mã POP, không có toạ độ: vùng của một POP là các ô lưới (~200 m) có hộp cáp của POP đó (`ha_tang`); ô có hộp của nhiều POP thuộc POP nhiều hộp nhất.
POP chưa có hộp thì không vẽ được và phải được nói rõ cho người xem. Số của từng POP lấy từ `dia_ban.bang`, không tính lại.
Số đếm và điểm tô thang xanh dương (năm nhóm gần đều nhau, không phải đánh giá tốt xấu); đà tăng chênh không quá 7% là đi ngang (cùng quy ước xu hướng của DVKH);
port đậm nhạt theo % còn trống, còn ít / hết theo ngưỡng của `nang_luc.xet_port`.
"""
from __future__ import annotations

from bisect import bisect_right

import pandas as pd

from app.bo_nho import nho
from app.thi_truong import ha_tang, nang_luc, o_luoi

CHI_SO = (("online", "Online"), ("tao", "Hợp đồng tạo"), ("ty_le", "Tỷ lệ online"), ("da_tang", "Đà tăng"), ("diem", "Tiềm năng"), ("port", "% port trống"))
XANH = ("#C6DBEF", "#9ECAE1", "#6BAED6", "#3182BD", "#08519C")
TOT, GIUA, XAU, KHONG = "#04843F", "#E0A100", "#C8372D", "#9AA7B6"
DI_NGANG = 7
MUC_DA_TANG = ((TOT, f"Tăng trên {DI_NGANG}%"), (GIUA, "Đi ngang"), (XAU, f"Giảm trên {DI_NGANG}%"))
MUC_PORT = {"it": (GIUA, "Còn ít port"), "het": (XAU, "Hết port")}


@nho(nang_luc.NHOM, 300)
def o_cua_pop() -> dict[str, list[str]]:
    """{POP: [mã ô]} từ hộp cáp đã nạp."""
    df = ha_tang.doc_hop()
    if df.empty:
        return {}
    df = df.assign(o=[o_luoi.o_cua(a, b) for a, b in zip(df.lat, df.lon)])
    dem = df.groupby(["o", "pop"]).size().reset_index(name="n").sort_values(["n", "pop"], ascending=[False, True]).drop_duplicates("o")
    return {p: sorted(g.o) for p, g in dem.groupby("pop")}


def _mau_so(gia_tri: dict[str, float | None]) -> tuple[dict[str, str], list[tuple]]:
    """Năm nhóm gần đều nhau. Trả ({POP: màu}, [(màu, thấp nhất, cao nhất)] của các nhóm có POP)."""
    co = sorted(v for v in gia_tri.values() if v is not None)
    moc = [co[len(co) * k // 5] for k in range(1, 5)] if co else []
    nhom = {p: None if v is None else bisect_right(moc, v) for p, v in gia_tri.items()}
    giai = []
    for i, mau in enumerate(XANH):
        trong = [gia_tri[p] for p, n in nhom.items() if n == i]
        if trong:
            giai.append((mau, min(trong), max(trong)))
    return {p: KHONG if n is None else XANH[n] for p, n in nhom.items()}, giai


def _mau(chi_so: str, ds: list[str], dong: dict, port: dict) -> tuple[dict[str, str], list[tuple]]:
    """(màu từng POP, chú giải). Mục chú giải là (màu, nhãn) cho mức đánh giá, (màu, thấp, cao) cho thang đậm nhạt."""
    if chi_so == "da_tang":
        v = {p: (dong.get(p) or {}).get("da_tang") for p in ds}
        return {p: KHONG if x is None else TOT if x > DI_NGANG else XAU if x < -DI_NGANG else GIUA for p, x in v.items()}, list(MUC_DA_TANG)
    if chi_so == "port":                                    # đậm nhạt theo % còn trống; chỗ còn ít / hết theo ngưỡng thì tô vàng / đỏ
        c = nang_luc.cai()
        xet = {p: nang_luc.xet_port(port[p][1], port[p][0], c) for p in ds if p in port}
        du = {p: round(x["ty"], 1) for p, x in xet.items() if x and x["muc"] == "con"}
        mau, giai = _mau_so({p: du.get(p) for p in ds})
        mau.update({p: MUC_PORT[x["muc"]][0] for p, x in xet.items() if x and x["muc"] in MUC_PORT})
        return mau, [*giai, *MUC_PORT.values()]
    return _mau_so({p: (dong.get(p) or {}).get(chi_so) for p in ds})


def tinh(rows: list[dict], port: pd.DataFrame, chi_so: str, them_pop_chi_co_port: str | None = None) -> dict:
    """Số liệu để vẽ. `rows` = `dia_ban.bang(df, "pop", ...)`. `them_pop_chi_co_port` khác None (tiền tố khu, "" = cả hai) thì vẽ cả POP có hạ tầng mà chưa có hợp đồng.
    Trả {pop: {POP: {mau, dong, port}}, o: [[ô, POP]], giai, co_hop, so_ve, thieu, phu}; `phu` = % hợp đồng tạo nằm ở POP vẽ được."""
    if chi_so not in dict(CHI_SO):
        chi_so = CHI_SO[0][0]
    dong: dict = {}
    for r in rows:                                          # một POP có thể có hợp đồng ở cả hai khu: giữ dòng nhiều hợp đồng hơn
        if r["ten"] not in dong or r["tao"] > dong[r["ten"]]["tao"]:
            dong[r["ten"]] = r
    so_port = {p: (int(trong), int(tong)) for p, trong, tong in zip(port["pop"], port["trong"], port["tong"])}
    o_pop = o_cua_pop()
    ds = set(dong)
    if them_pop_chi_co_port is not None:
        ds |= {p for p in o_pop if p.startswith(them_pop_chi_co_port)}
    ve = sorted(p for p in ds if p in o_pop)
    mau, giai = _mau(chi_so, ve, dong, so_port)
    tong = sum(r["tao"] for r in rows)
    trong_ve = sum(r["tao"] for r in rows if r["ten"] in o_pop)
    return {"pop": {p: {"mau": mau[p], "dong": dong.get(p), "port": so_port.get(p)} for p in ve}, "o": [[o, p] for p in ve for o in o_pop[p]], "giai": giai,
            "co_hop": bool(o_pop), "so_ve": len(ve), "thieu": len(set(dong) - set(o_pop)), "phu": trong_ve * 100 / tong if tong else None}
