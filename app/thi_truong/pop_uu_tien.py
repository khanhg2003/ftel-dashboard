"""Bảng "POP nên đi trước" (CEO 09/12/2026: việc phòng nào đi POP nào không quan trọng, hệ thống phải lọc, phân tích và chỉ ra POP đáng đi, đi để làm gì).

Mỗi POP nhận nhiều nhất MỘT mục đích, theo đúng thứ tự xét của `de_xuat.chon_loai` (năng lực trước, rồi cần gì, rồi mới xếp ưu tiên):
1. Kỹ thuật quá tải mà POP đáng quan tâm -> xử lý chất lượng, chưa đẩy bán.  2. Cần giữ khách -> chăm sóc.  3. Tiềm năng cao: hết port thì đề xuất hạ tầng, còn port thì đẩy bán mới.
4. Phường chính ở Đà Nẵng lâu chưa ai đi, số online không tăng -> phủ thương hiệu.
"Cần giữ khách" của POP: số rời mạng của POP (file DVKH theo POP) trên 100 hợp đồng đã online trong 6 tháng, từ `GIU_GAP` lần mức giữa của các POP trở lên (mẫu số chỉ là chỉ số
so sánh giữa các POP, KHÔNG phải tỷ lệ rời mạng thật vì file không có số khách của POP); hoặc phường chính đang cần giữ khách theo số DVKH. Số DVKH, điểm Cần đi chỉ có theo phường,
nên POP mượn số của phường chính (phường có nhiều hợp đồng của POP nhất). Cụm hộp cáp: các ô ~200 m còn nhiều port (`diem_den.cum_hop`).
Phòng bán nhiều nhất chỉ là gợi ý phụ. Không đọc tên khách hàng.
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from app.thi_truong import ban_do_nhiet, de_xuat, diem_den, nang_luc, roi_pop
from app.thi_truong import dia_ban as db
from app.thi_truong import diem_phuong as dp
from app.thi_truong import nguon_dvkh as dv

GIU_GAP = 1.5               # chỉ số rời mạng từ ngần này lần mức giữa của các POP là cần giữ khách
GIU_TOI_THIEU = 30          # và POP phải có ít nhất ngần này lượt rời mạng trong kỳ, tránh POP nhỏ lọt vào vì mẫu số bé
THU_TU = ("ban_moi", "giu_khach", "ha_tang", "chat_luong", "thuong_hieu")        # thứ tự các mục đích trong bảng
TEN_NGAN = {"ban_moi": "Đẩy bán mới", "giu_khach": "Giữ khách", "ha_tang": "Nâng cấp hạ tầng", "chat_luong": "Xử lý chất lượng trước", "thuong_hieu": "Phủ thương hiệu"}
VIEC = {"ban_moi": "Sale gõ cửa, bán tại chỗ.", "giu_khach": "Dịch vụ khách hàng cùng Sale ghé chăm sóc khách đang dùng.",
        "ha_tang": "Trưởng phòng gửi đề xuất đầu tư hạ tầng (mục Soạn email có mẫu), chưa đi bán.",
        "chat_luong": "Kỹ thuật cùng Dịch vụ khách hàng xử lý sự cố và hợp đồng tồn trước, chưa đi bán.",
        "thuong_hieu": "Sale phủ thương hiệu, phát tờ rơi, ghi nhật ký."}


def _giua(v: list[float]) -> float | None:
    v = sorted(x for x in v if x is not None)
    return None if not v else (v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2)


def chon_muc_dich(x: dict, c: dict) -> str | None:
    """`x` = {"kd": dòng POP, "nl": năng lực POP | None, "giu": bool, "can": dòng Cần đi của phường chính | None}."""
    kd, nl, can = x["kd"], x.get("nl"), x.get("can")
    tiem, tt = kd["diem"] or 0, (nl["tt"] if nl else "chua_du")
    if tt == "qua_tai" and (x["giu"] or tiem >= c["tiem_nang_chat_luong"]):
        return "chat_luong"
    if x["giu"]:
        return "giu_khach"
    if tiem >= c["tiem_nang"] and tt != "qua_tai":
        return "ha_tang" if tt == "het_port" else "ban_moi"
    lau = can is not None and (can["so_ngay"] is None or can["so_ngay"] >= c["lau_ngay"])
    if lau and kd["diem"] is not None and tt not in ("qua_tai", "het_port") and (kd["da_tang"] is None or kd["da_tang"] <= 0):
        return "thuong_hieu"
    return None


def _khoa_xep(loai: str, x: dict) -> tuple:
    kd, nl, can = x["kd"], x.get("nl"), x.get("can")
    if loai == "giu_khach":
        return (-(x["roi_chi_so"] or 0), -kd["tao"])
    if loai == "chat_luong":
        return (-(((nl or {}).get("kt") or {}).get("su_co_ty") or 0), -(kd["diem"] or 0))
    if loai == "thuong_hieu":
        return (-(can["so_ngay"] if can["so_ngay"] is not None else 9999), -kd["tao"])
    return (-(kd["diem"] or 0), -kd["tao"])


def _le(v, n: int = 1) -> str:
    return de_xuat._le(v, n)


def ly_do(x: dict, trung_vi: float | None, ky: str) -> list[str]:
    kd, nl, can = x["kd"], x.get("nl"), x.get("can")
    ra = [f"Kinh doanh: {kd['tao']} hợp đồng tạo trong {db.SO_THANG} tháng, {kd['online_lua']} hợp đồng trong số đó đã online (tỷ lệ {_le(kd['ty_le'])}%)."
          + (f" Tiềm năng {kd['diem']} / 100, hạng {kd['hang']}." if kd["diem"] is not None else " Chưa đủ mẫu để chấm tiềm năng.")
          + ("" if kd["da_tang"] is None else f" Online 2 tháng gần nhất {'tăng' if kd['da_tang'] >= 0 else 'giảm'} {_le(abs(kd['da_tang']))}%.")]
    if x["roi_so"] is not None:
        ra.append(f"Rời mạng ({ky}): {x['roi_so']} lượt trong cả POP, tức {_le(x['roi_chi_so'], 0)} lượt trên 100 hợp đồng đã online trong {db.SO_THANG} tháng"
                  + (f" (mức giữa của các POP: {_le(trung_vi, 0)})" if trung_vi is not None else "") + (f". Lý do nhiều nhất: {x['roi_ly_do']}." if x.get("roi_ly_do") else "."))
    else:
        ra.append("Rời mạng: chưa có số theo POP này.")
    if x.get("dv_giu"):
        ra.append(f"Phường chính {kd['doi_ung']} đang cần giữ khách theo số Dịch vụ khách hàng.")
    kt, port = (nl or {}).get("kt"), (nl or {}).get("port")
    ra.append(f"Năng lực: {nl['nhan'] if nl else 'chưa có số Kỹ thuật và port'}." + (" " + " ".join(kt["ly_do"]) if kt and kt["ly_do"] else "")
              + (f" Port còn {port['trong']} / {port['tong']} ({_le(port['ty'], 0)}%)." if port else ""))
    if can is not None:
        ra.append("Đi thị trường: phường chính chưa ghi nhận lần đi nào." if can["so_ngay"] is None else
                  f"Đi thị trường: phường chính lần gần nhất cách {can['so_ngay']} ngày ({', '.join(can['phong_cuoi'])}).")
    return ra


def xep(rows: list[dict], nl_kq: dict | None, roi: dict | None, dvkh: dict | None, can: dict, hop: pd.DataFrame | None, c: dict, ky: str = "") -> list[dict]:
    """Hàm thuần: `rows` = `dia_ban.bang(df, "pop", ...)`. Trả các POP đã có mục đích, xếp theo `THU_TU` rồi theo khoá của từng mục đích; `xep` là hạng trong mục đích."""
    so = (roi or {}).get("so") or {}
    ld = (roi or {}).get("ly_do") or {}
    chi_so = {r["khoa"]: (so[r["ten"]] * 100 / r["online_lua"] if r["ten"] in so and r["ten"].startswith(r["khu"]) and r["online_lua"] else None) for r in rows}
    trung_vi = _giua([chi_so[r["khoa"]] for r in rows if r["online_lua"] >= db.MAU_TOI_THIEU])
    cu = (bool(dvkh and dvkh["cu"]), bool((nl_kq or {}).get("kt_cu")), bool((nl_kq or {}).get("port_cu")))
    ten_phong = db.ten_phong()
    ung: dict[str, list] = {k: [] for k in THU_TU}
    for kd in rows:
        dnang = kd["khu"] == "DNG"
        k_phuong = dv.khoa(kd["doi_ung"]) if kd["doi_ung"] else ""
        d = dv.cua_phuong(dvkh, kd["doi_ung"]) if dnang and kd["doi_ung"] else None
        cs = chi_so[kd["khoa"]]
        roi_so = so.get(kd["ten"]) if kd["ten"].startswith(kd["khu"]) else None
        giu_roi = bool(cs is not None and trung_vi and roi_so and roi_so >= GIU_TOI_THIEU and cs >= GIU_GAP * trung_vi)
        dv_giu = bool(d and d["can_giu"])
        x = {"kd": kd, "nl": nang_luc.cua(nl_kq, "pop", kd["ten"]), "can": can.get(k_phuong) if dnang else None, "giu": giu_roi or dv_giu, "dv_giu": dv_giu,
             "roi_so": roi_so, "roi_chi_so": cs, "roi_ly_do": ld.get(kd["ten"], "") if roi_so is not None else ""}
        loai = chon_muc_dich(x, c)
        if loai:
            ung[loai].append(x)
    ra = []
    for loai in THU_TU:
        for i, x in enumerate(sorted(ung[loai], key=lambda x: (*_khoa_xep(loai, x), x["kd"]["ten"])), 1):
            kd, nl = x["kd"], x["nl"]
            port = (nl or {}).get("port")
            cum = diem_den.cum_hop(hop, "", kd["ten"])
            ra.append({"khoa": kd["khoa"], "khu": kd["khu"], "khu_ten": kd["khu_ten"], "pop": kd["ten"], "phuong_chinh": kd["doi_ung"], "so_phuong": kd["so_doi_ung"],
                       "loai": loai, "loai_ten": TEN_NGAN[loai], "viec": VIEC[loai], "xep": i, "diem": kd["diem"], "tao": kd["tao"], "online_lua": kd["online_lua"], "ty_le": kd["ty_le"],
                       "da_tang": kd["da_tang"], "roi_so": x["roi_so"], "roi_chi_so": None if x["roi_chi_so"] is None else round(x["roi_chi_so"]),
                       "port_trong": port["trong"] if port else None, "port_tong": port["tong"] if port else None, "nang_luc": nl["nhan"] if nl else "Khảo sát trước",
                       "tin_cay": de_xuat._tin_cay("ban_moi" if loai == "thuong_hieu" else loai, x, cu[0] and x["dv_giu"], *cu[1:]), "phong": ten_phong.get(kd["phong_chinh"], kd["phong_chinh"]) or "–",
                       "cum": cum, "cum_chu": ", ".join(f"{k['hop']} ({k['trong']})" for k in cum), "ly_do": ly_do(x, trung_vi, (roi or {}).get("ky") or "kỳ có số"),
                       "ghi_giu": "dvkh" if x["dv_giu"] else ("roi" if loai == "giu_khach" else "")})
    return ra


def bang(now: datetime) -> dict:
    """{"moc": câu ghi ngày số các nguồn, "dong": các POP có mục đích, "dem": {mục đích: số POP}}."""
    den = db.ngay_cuoi(now.date())
    if den is None:
        return {"moc": "Chưa có hợp đồng nào để phân tích.", "dong": [], "dem": {}}
    df, dvkh = db.doc(den), dv.bang(now.date())
    nl = nang_luc.bang(den, now.date(), "pop")
    can = {dv.khoa(x["phuong"]): x for x in (dp.bang_diem(now) or {}).get("phuong", [])}
    roi = roi_pop.theo_pop([str(m) for m in pd.period_range(db.tu_ngay(den), den, freq="M")])
    dong = xep(db.bang(df, "pop", "", "", den), nl, roi, dvkh, can, ban_do_nhiet.hop_theo_phuong(), de_xuat.cai(), roi["ky"])
    moc = (f"Hợp đồng tới {den:%d/%m/%Y}. " + (dv.chu_moc(dvkh) if dvkh else "Chưa có số Dịch vụ khách hàng.") + " " + nang_luc.chu_moc(nl)
           + (f" Rời mạng theo POP: {roi['ky']}." if roi["ky"] else " Chưa có số rời mạng theo POP."))
    return {"moc": moc, "dong": dong, "dem": {k: sum(1 for r in dong if r["loai"] == k) for k in THU_TU}}
