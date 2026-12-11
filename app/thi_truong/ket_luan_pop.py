"""Nên đi POP này không (CEO 10/12/2026: tra một POP phải biết nên đi hay không, vì sao, đi để làm gì).

Luật cố định, ai cũng kiểm lại được bằng chính số trong hồ sơ (`ho_so_pop.ho_so`). Nhãn NÊN ĐI / CÂN NHẮC chỉ hiện cho POP AI CHƯA chọn (CEO 11/12/2026: AI chọn
thứ 1 mà trang ghi "Cân nhắc" là mâu thuẫn); POP AI đã chọn thì chỉ giữ phần điều cần lưu ý, và câu chặn nếu hết chỗ lắp / Kỹ thuật quá tải.
Cộng điểm cho lý do nên đi, trừ điểm cho điều cản; hết port hoặc Kỹ thuật quá tải thì chưa nên đi dù điểm cao. Chỉ xét việc KIẾM KHÁCH MỚI (CEO 11/12/2026):
gia hạn trả trước, rời mạng, cảnh báo khách cũ không phải lý do đi thị trường.
"""
from __future__ import annotations

from datetime import date

from app.bo_nho import nho
from app.thi_truong import ho_so_pop as hs

NEN, CAN_NHAC, CHUA = "nen", "can_nhac", "chua"
TEN = {NEN: "NÊN ĐI", CAN_NHAC: "CÂN NHẮC", CHUA: "CHƯA NÊN ĐI"}
DIEM_NEN, DIEM_CAN_NHAC = 5, 2
POP_CO_BAN = 10              # POP bán dưới chừng này trong 90 ngày không tính vào mốc so sánh
TANG_RO, GIAM_RO = 10, -15   # % bán 90 ngày so với 90 ngày trước
PORT_RONG_PCT, PORT_RONG_SO = 20, 100
PORT_IT_PCT = 10
PORT_HET_PCT, PORT_HET_SO = 5, 20
NGOAI_CAO = 15
CHO_LAP_NHIEU = 10
HUY_LAP_LECH = 5
LAU_NGAY, MOI_DI_NGAY = 30, 14
HET_CHO = "Chưa nên đi bán mới: hết chỗ lắp, cần đề xuất mở rộng hạ tầng trước."


def _so(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def _le(v) -> str:
    return f"{v:g}".replace(".", ",")


@nho("so_lieu", 300)
def moc_ban(den: date, khu: str = "") -> list[int]:
    """Số bán 90 ngày của từng POP có bán trong khu (`khu` = "DNG" | "QNM"), nhiều trước: để biết một POP đứng ở đâu."""
    df = hs.hop_dong(den.isoformat())
    gan = hs.ban_that(hs.khung(df[(df["pop"] != "") & df["pop"].str.startswith(khu)], den)[0])
    return sorted((int(n) for n in gan.groupby("pop").size() if n >= POP_CO_BAN), reverse=True)


def _nhu_cau(h: dict, moc: list[int], pro: list, con: list) -> bool:
    """Lý do về nhu cầu; trả True nếu đáng đẩy bán."""
    ban, doi = h["kd"]["ban_90"], h["kd"]["doi_pct"]
    hang = 1 + sum(1 for n in moc if n > ban)
    o_khu = f" ở {h['khu']}" if h.get("khu") else ""
    vi_tri = f"{_so(ban)} hợp đồng trong 90 ngày, đứng {hang}/{max(hang, len(moc))} POP{o_khu}" if moc else f"{_so(ban)} hợp đồng trong 90 ngày"
    tot = False
    if moc and ban >= POP_CO_BAN and hang <= len(moc) / 4:
        pro.append((3, f"Nhu cầu cao: {vi_tri}."))
        tot = True
    elif moc and ban >= POP_CO_BAN and hang <= len(moc) / 2:
        pro.append((2, f"Nhu cầu khá: {vi_tri}."))
        tot = True
    elif moc and hang > len(moc) * 3 / 4:
        con.append((2, f"Nhu cầu thấp: {vi_tri}."))
    if doi is not None and doi >= TANG_RO:
        pro.append((1, f"Đang tăng: +{doi}% so 90 ngày trước."))
    elif doi is not None and doi <= GIAM_RO:
        con.append((1, f"Đang giảm: {abs(doi)}% so 90 ngày trước."))
    return tot


def _ha_tang(h: dict, pro: list, con: list) -> str:
    """Lý do về port; trả câu chặn nếu hết chỗ lắp."""
    p = h["port"]
    if not p or not p["tong"]:
        return ""
    pct = p["trong"] * 100 / p["tong"]
    if pct < PORT_HET_PCT or p["trong"] < PORT_HET_SO:
        con.append((3, f"Gần hết chỗ lắp: còn {_so(p['trong'])} / {_so(p['tong'])} port."))
        return HET_CHO
    if pct < PORT_IT_PCT:
        con.append((1, f"Port sắp hết: còn {_so(p['trong'])} port ({pct:.0f}%)."))
    elif pct >= PORT_RONG_PCT and p["trong"] >= PORT_RONG_SO:
        pro.append((1, f"Còn chỗ lắp: {_so(p['trong'])} port trống ({pct:.0f}%)."))
    return ""


def _van_hanh(h: dict, pro: list, con: list) -> None:
    kd, cho, lan = h["kd"], h["lap"]["cho"], h.get("lan_di")
    if kd["ngoai_pct"] is not None and kd["ngoai_pct"] >= NGOAI_CAO:
        pro.append((1, f"Nơi khác đang bán vào {_le(kd['ngoai_pct'])}% hợp đồng: cần phủ lại địa bàn."))
    if cho >= CHO_LAP_NHIEU:
        con.append((1, f"Cả POP (mọi phòng) còn {_so(cho)} hợp đồng chờ lắp quá {hs.CHO_QUA_NGAY} ngày."))
    if kd["huy_lap_pct"] is not None and kd["huy_lap_chung"] is not None and kd["huy_lap_pct"] >= kd["huy_lap_chung"] + HUY_LAP_LECH:
        con.append((1, f"Huỷ trước khi lắp cao: {_le(kd['huy_lap_pct'])}% (chung {_le(kd['huy_lap_chung'])}%)."))
    if lan and lan["so_ngay"] is not None and lan["so_ngay"] < MOI_DI_NGAY:
        con.append((2, f"Đội vừa đi phường này {lan['so_ngay']} ngày trước."))
    elif lan and (lan["so_ngay"] is None or lan["so_ngay"] >= LAU_NGAY):
        pro.append((1, "Chưa ghi nhận đội nào đi phường này." if lan["so_ngay"] is None else f"Đã {lan['so_ngay']} ngày chưa đội nào đi phường này."))


def ket_luan(h: dict, moc: list[int]) -> dict:
    """{"muc", "ten", "diem", "ung_ho": [câu], "can": [câu], "muc_dich", "chac", "thay_vao"}."""
    pro: list = []
    con: list = []
    ban_tot = _nhu_cau(h, moc, pro, con)
    chan = _ha_tang(h, pro, con)
    if h.get("nang_luc") == "het_port" and not chan:                         # cùng nguồn với danh sách POP: POP chưa có hộp cáp vẫn có thể hết port theo bảng nạp
        chan = HET_CHO
        con.append((3, "Hết port theo số hạ tầng đã nạp."))
    _van_hanh(h, pro, con)
    if h.get("nang_luc") == "qua_tai":
        chan = "Chưa nên đi bán mới: Kỹ thuật đang quá tải ở đây."
        con.append((3, "Kỹ thuật đang quá tải ở POP này."))
    diem = sum(w for w, _ in pro) - sum(w for w, _ in con)
    muc = CHUA if chan else NEN if diem >= DIEM_NEN else CAN_NHAC if diem >= DIEM_CAN_NHAC else CHUA
    thieu = [t for t, v in (("port", h["port"]), ("rời mạng", h["roi"])) if not v]
    thay = chan or ("" if muc != CHUA else "Để sau: ưu tiên POP khác có nhiều lý do hơn.")
    return {"muc": muc, "ten": TEN[muc], "diem": diem, "ung_ho": [c for _, c in sorted(pro, key=lambda x: -x[0])], "can": [c for _, c in sorted(con, key=lambda x: -x[0])],
            "muc_dich": "bán mới" if ban_tot and not chan else "khảo sát", "thay_vao": thay, "chan": chan,
            "chac": "Đủ số port và rời mạng" if not thieu else f"Chắc ít hơn vì chưa có số {', '.join(thieu)}"}
