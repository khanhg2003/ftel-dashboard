"""Việc cần chuẩn bị khi đi một POP. Luật cố định (không dùng AI): mỗi việc đi kèm con số làm cơ sở. Chọn POP nào là việc của AI (`ai_chon.py`)."""
from __future__ import annotations

from app.thi_truong import doi_di as dd
from app.thi_truong import ho_so_pop as hs

LECH_BAN_KEM = 5             # bán kèm thấp hơn mức chung từ ngần này điểm % thì nêu
NGOAI_CAO = 15               # % hợp đồng nơi khác bán vào đáng nêu

VIEC_THEO_LY_DO = (          # (chữ có trong lý do rời mạng của file, việc cần làm)
    ("chuyển địa điểm", "Hỏi khách sắp chuyển nhà để chuyển đường truyền sang chỗ mới. Hỏi thăm nhà mới có người dọn tới."),
    ("người thuê nhà", "Ghé chủ trọ, chủ nhà cho thuê: chào gói cho người thuê mới, xin lịch phòng trống."),
    ("ngưng kinh doanh", "Đi dọc các mặt bằng mới sang nhượng, mới mở: chào gói cho hộ kinh doanh."),
    ("4g", "Chuẩn bị so sánh với 4G, 5G: Wi-Fi nhiều máy cùng lúc, không giới hạn dung lượng."),
    ("thanh toán", "Chào gói cước thấp, ưu tiên trả trước; không chào trả sau cho khách từng nợ."),
    ("chất lượng", "Báo Kỹ thuật kiểm tuyến trước khi đi, mang theo cam kết thời gian xử lý."),
    ("cước cao", "Mang bảng giá gói thấp hơn và ưu đãi trả trước."),
    ("đi vắng", "Giới thiệu tạm ngưng dịch vụ thay vì huỷ."),
    ("nợ cước", "Soát nợ cước trước khi đi, nhắc khách đang dùng thanh toán."),
)


def _so(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def _le(v) -> str:
    return f"{v:g}".replace(".", ",")


def ly_do_ngan(nhan: str) -> str:
    """File ghi "Nhóm - lý do": chỉ giữ phần lý do cho dễ đọc."""
    chu = nhan.split(" - ", 1)[-1].strip()
    return "Không ghi lý do" if chu.lower() == "không có" else chu


def _viec_cua_phong(h: dict, them) -> None:
    """Việc của CẢ PHÒNG đi: chia nhóm, và chỉ phần hợp đồng của phòng (số cả POP là của mọi phòng)."""
    doi = h.get("doi")
    if not doi:
        return
    if doi["so_nhom"] and doi["phan_cong"]:
        khu = doi["phan_cong"]
        chia = f" cùng đi {khu[0]['khu']}" if len(khu) == 1 else ": " + "; ".join(f"nhóm {', '.join(map(str, p['nhom']))} {p['khu']}" for p in khu)
        them(f"{doi['ten']} đi cả phòng, chia {doi['so_nhom']} nhóm{chia}.",
             f"{doi['so_nguoi']} người của phòng có hợp đồng trong {dd.NGAY_SALE} ngày qua, khoảng {dd.NGUOI_MOT_NHOM} người một nhóm.")
    if doi["cho_lap_cua_phong"]:
        them(f"Trước khi đi, ai bán người đó gọi lại {doi['cho_lap_cua_phong']} khách của {doi['ten']} còn chờ lắp.",
             f"Cả POP chờ lắp quá {hs.CHO_QUA_NGAY} ngày: {h['lap']['cho']} hợp đồng, trong đó của {doi['ten']} là {doi['cho_lap_cua_phong']}.")
    if doi["sap_het_cua_phong"]:
        them(f"Chia cho các nhóm ghé {doi['sap_het_cua_phong']} khách của {doi['ten']} sắp hết trả trước để gia hạn.",
             f"Cả POP có {_so(h['het_han']['so'])} khách hết hạn trong {hs.GIA_HAN_NGAY} ngày tới, trong đó của {doi['ten']} là {doi['sap_het_cua_phong']}.")


def viec_can_lam(h: dict) -> list[dict]:
    """[{"viec": việc làm, "co_so": con số khiến phải làm}] theo thứ tự: chia đội, chuẩn bị trước khi đi, nói gì, mang gì."""
    ra: list[dict] = []
    them = lambda viec, co_so: ra.append({"viec": viec, "co_so": co_so})                                # noqa: E731
    lap, kd, port, roi = h["lap"], h["kd"], h["port"], h["roi"]
    _viec_cua_phong(h, them)
    if port and port["cum"] and not (h.get("doi") or {}).get("phan_cong"):
        them("Ưu tiên gõ cửa quanh các hộp còn nhiều port: " + ", ".join(f"{c['hop']} (còn {_so(c['trong'])})" for c in port["cum"][:3]) + ".",
             f"POP còn {_so(port['trong'])} / {_so(port['tong'])} port, {port['het']} hộp đã hết chỗ.")
    elif not port:
        them("Hỏi Hạ tầng còn chỗ lắp không trước khi hứa ngày lắp.", "Chưa có số port của POP này.")
    if lap["cham_pct"] is not None and lap["cham_chung"] is not None and lap["cham_pct"] >= max(10, lap["cham_chung"] + LECH_BAN_KEM):
        them("Hẹn ngày lắp rộng ra, đừng hứa lắp trong ngày.", f"{_le(lap['cham_pct'])}% hợp đồng ở đây lắp quá {hs.CHAM_NGAY} ngày (chung {_le(lap['cham_chung'])}%).")
    if kd["huy_lap_pct"] is not None and kd["huy_lap_chung"] is not None and kd["huy_lap_pct"] >= kd["huy_lap_chung"] + LECH_BAN_KEM:
        them("Chốt chắc ngày lắp, địa chỉ và số tiền phải đóng trước khi lên hợp đồng.", f"{_le(kd['huy_lap_pct'])}% hợp đồng huỷ trước khi lắp (chung {_le(kd['huy_lap_chung'])}%).")
    if roi:
        da = 0
        for nhan, so, pct in roi["ly_do"]:
            viec = next((v for chu, v in VIEC_THEO_LY_DO if chu in nhan.lower()), None)
            if viec and da < 2:
                them(viec, f"{_so(so)} lượt rời mạng ({_le(round(pct))}%) do: {ly_do_ngan(nhan)}.")
                da += 1
    kem = [(t, v, c) for t, v, c in (("FPT Play", kd["play_pct"], kd["play_chung"]), ("Camera", kd["cam_pct"], kd["cam_chung"])) if v is not None and c is not None and v <= c - LECH_BAN_KEM]
    if kem:
        them(f"Mang combo kèm {' và '.join(t for t, _, _ in kem)} để chào.", " · ".join(f"{t} bán kèm {_le(v)}% (toàn chi nhánh {_le(c)}%)" for t, v, c in kem) + ".")
    if kd["gia"]:
        them("Chuẩn bị chào đúng mức giá khách ở đây đang mua (giá niêm yết xem ở mục Tra cứu giá).", f"Mua nhiều nhất {hs.GIA_NGAY} ngày qua: " + ", ".join(f"{g} ({_le(round(p))}%)" for g, p in kd["gia"][:3]) + ".")
    if kd["ngoai_pct"] is not None and kd["ngoai_pct"] >= NGOAI_CAO:
        them("Phủ lại khu này: phát tờ rơi có số điện thoại sale phụ trách, ghé hộ mới.", f"{_le(kd['ngoai_pct'])}% hợp đồng 90 ngày ({kd['ngoai_so']}) do nơi khác bán vào.")
    dt = h["doi_thu"]
    if dt:
        them("Chuẩn bị câu so sánh với nhà mạng khách đang dùng nhiều.", "Hộ đã hỏi ở phường: " + ", ".join(f"{n} {p}%" for n, p in dt["phan"]) + f" ({dt['ho']} hộ).")
    else:
        them("Hỏi mỗi hộ đang dùng mạng nào rồi ghi vào Nhật ký.", "Phường này chưa có số thị phần.")
    return ra
