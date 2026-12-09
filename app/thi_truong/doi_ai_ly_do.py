"""Lý do đi POP của từng phương án, viết cho người đọc tin Zalo (CEO 09/12/2026: đọc tin phải biết vì sao đi POP đó, dựa trên số của các khối).

Do CODE dựng từ hồ sơ số liệu (không dùng AI, nên số luôn đúng): một câu "đi để làm gì" rồi từng dòng theo khối Kinh doanh, Chăm sóc khách (Dịch vụ khách hàng), Hạ tầng (port, hộp cáp)
và Kỹ thuật (chỉ ghi khi đã có số). Khối nào chưa có số thì nói thẳng là chưa có, không bỏ trống để người đọc tưởng đã xét.
"""
from __future__ import annotations

import re

DA_TANG_RO = 7              # online 2 tháng đổi từ chừng này % mới nói tăng / giảm, dưới đó gọi là giữ ổn định


def _so(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def _pct(v) -> str:
    return f"{v:.0f}%".replace(".", ",")


def _pct_nho(v) -> str:
    """Tỷ lệ nhỏ hơn 1% thì giữ hai số lẻ, để "0,04%" không thành "0%"."""
    return (f"{v:.2f}%" if v < 1 else f"{v:.1f}%").replace(".", ",")


def _ten(x: dict) -> str:
    """"Phường Thanh Khê" -> "phường Thanh Khê" khi đứng giữa câu."""
    t = x["phuong"]
    return t[0].lower() + t[1:] if t.startswith(("Phường", "Xã")) else t


def _tuoi_dvkh(kho: dict) -> int | None:
    for chu in kho.get("thieu") or []:
        m = re.search(r"Dịch vụ khách hàng đã cũ (\d+) ngày", chu)
        if m:
            return int(m.group(1))
    return None


def _xu_huong(d) -> str:
    if d is None:
        return ""
    if d >= DA_TANG_RO:
        return f"; 2 tháng gần đây online tăng {_pct(d)}"
    if d <= -DA_TANG_RO:
        return f"; 2 tháng gần đây online giảm {_pct(abs(d))}"
    return "; 2 tháng gần đây online giữ ổn định"


def _kinh_doanh(x: dict, pop: dict | None) -> str:
    ra = []
    if pop:
        ra.append(f"POP có {_so(pop['hd_6_thang'])} hợp đồng trong 6 tháng, {_pct(pop['ty_le_online_pct'])} đã online{_xu_huong(pop['doi_online_2_thang_pct'])}.")
    if x["cn_ban_30_ngay"] is not None:
        ra.append(f"Cả {_ten(x)}: chi nhánh bán {_so(x['cn_ban_30_ngay'])} hợp đồng trong 30 ngày gần nhất (30 ngày trước đó {_so(x['cn_ban_30_truoc'] or 0)}).")
    elif x["hd_6_thang"]:
        ra.append(f"Cả {_ten(x)} có {_so(x['hd_6_thang'])} hợp đồng trong 6 tháng.")
    if x["so_ngay_chua_di"] is not None and x["so_ngay_chua_di"] >= 30:
        ra.append(f"Đã {x['so_ngay_chua_di']} ngày chưa có đội nào đi ở phường này.")
    return " ".join(ra) or "Chưa đủ số bán của POP này."


def _cham_soc(kho: dict, x: dict, pop: dict | None) -> str:
    d, tuoi = x["dvkh"], _tuoi_dvkh(kho)
    ra = []
    if pop and pop["roi_mang_luot"]:
        ra.append(f"POP có {_so(pop['roi_mang_luot'])} lượt khách rời mạng (cộng dồn các tháng đã nạp).")
    if d:
        ra.append(f"Cả {_ten(x)}: {_so(d['khieu_nai_tren_1000'])} khiếu nại trên 1.000 khách, rời mạng {_pct_nho(d['roi_mang_pct'])}" + (", đang cần giữ khách." if d["can_giu"] else "."))
    elif x["khu"] != "Đà Nẵng":
        ra.append("Quảng Nam chưa có số của khối Dịch vụ khách hàng.")
    if not ra:
        return "Chưa có số rời mạng, khiếu nại của POP và phường này."
    return " ".join(ra) + (f" (số chốt cách đây {tuoi} ngày, chỉ để tham khảo)" if tuoi and tuoi >= 35 else "")


def _ha_tang(pop: dict | None) -> str:
    port = pop and pop["port"]
    if not port:
        return "Chưa có số port của POP này. Hỏi Kỹ thuật còn chỗ lắp không trước khi hứa ngày lắp cho khách."
    chu = f"POP còn trống {_so(port['trong'])} / {_so(port['tong'])} port ({_pct(port['trong_pct'])})"
    chu += {"het_port": ", gần như hết chỗ lắp", "port_it": ", còn ít chỗ lắp"}.get(pop["tt_nang_luc"], "") + "."
    cum = (pop["cum_hop"] or [])[:2]
    if cum:
        chu += " Nơi còn nhiều port để đi trước: " + ", ".join(f"cụm hộp cáp {c['hop']} (còn {_so(c['trong'])} port)" for c in cum) + "."
    return chu


def _ky_thuat(pop: dict | None) -> str | None:
    """Chỉ ghi khi đã có số Kỹ thuật; chưa có thì bỏ dòng này, tin cậy đã nói thiếu."""
    tt = pop and pop["tt_nang_luc"]
    if tt == "qua_tai":
        return "Đang quá tải sự cố, chưa nên đẩy bán."
    if tt == "du":
        return "Sự cố và hợp đồng tồn trong mức bình thường, đủ điều kiện triển khai."
    return None


def _mo_dau(loai: str, x: dict, pop: dict | None) -> str:
    ly = []
    if loai == "giu_khach":
        if pop and pop["roi_mang_luot"]:
            ly.append("POP có nhiều khách rời mạng")
        if x["dvkh"] and x["dvkh"]["can_giu"]:
            ly.append("phường đang cần giữ khách")
        return "Đi chăm sóc khách đang dùng: " + (", ".join(ly) or "khách ở đây dễ rời mạng") + "."
    if loai == "thuong_hieu":
        if x["so_ngay_chua_di"] is not None and x["so_ngay_chua_di"] >= 30:
            ly.append(f"{x['so_ngay_chua_di']} ngày chưa có đội nào đi")
        if pop and pop["doi_online_2_thang_pct"] is not None and pop["doi_online_2_thang_pct"] <= -DA_TANG_RO:
            ly.append("online đang giảm")
        return "Đi phủ thương hiệu để giữ chỗ: " + (", ".join(ly) or "POP có nhiều khách mà ít người ghé") + "."
    if loai == "khao_sat":
        return "Đi khảo sát trước: chưa đủ số để chắc chắn, đi xem thực tế rồi mới quyết có bán."
    if pop and pop["hd_6_thang"]:
        ly.append("POP bán được nhiều hợp đồng")
    if pop and pop["port"] and pop["port"]["trong_pct"] >= 25:
        ly.append("còn chỗ lắp")
    if pop and pop["doi_online_2_thang_pct"] is not None and pop["doi_online_2_thang_pct"] >= DA_TANG_RO:
        ly.append("đà online đang tăng")
    return "Đi bán mới: " + (", ".join(ly) or "POP có khách tiềm năng") + "."


def dong(kho: dict, p: dict) -> dict:
    """{"mo": câu mở đầu, "muc": [{"nhan": tên khối, "chu": nội dung}]} cho một phương án (đã có `ma`, `pop`, `loai`)."""
    x = kho["phuong"][p["ma"]]
    pop = next((d for d in x["pop"] if d["ma_pop"] == p.get("pop")), None)
    muc = [{"nhan": "Kinh doanh", "chu": _kinh_doanh(x, pop)}, {"nhan": "Chăm sóc khách", "chu": _cham_soc(kho, x, pop)}, {"nhan": "Hạ tầng", "chu": _ha_tang(pop)}]
    kt = _ky_thuat(pop)
    if kt:
        muc.append({"nhan": "Kỹ thuật", "chu": kt})
    return {"mo": _mo_dau(p["loai"], x, pop), "muc": muc}
