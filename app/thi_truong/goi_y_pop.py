"""Nhiều POP để phòng tự chọn, và việc cần chuẩn bị khi đi một POP (CEO 10/12/2026: không đưa một POP rồi bảo phòng đi, phải có nhiều lựa chọn kèm cơ sở).

`lua_chon` lấy các POP đã có mục đích của `pop_uu_tien.bang`, ưu tiên POP phòng đang bán, xen kẽ các mục đích để phòng so sánh; thiếu thì bù POP phòng bán nhiều nhất.
`viec_can_lam` là luật cố định (không dùng AI): mỗi việc đi kèm con số làm cơ sở.
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from app.bo_nho import nho
from app.thi_truong import doi_di as dd
from app.thi_truong import ha_tang, roi_pop
from app.thi_truong import ho_so_pop as hs
from app.thi_truong import dia_ban as db
from app.thi_truong import pop_uu_tien as pu

SO_LUA_CHON = 5
XET_MOI_MUC = 8              # trong mỗi mục đích, xét ngần này POP hạng cao rồi ưu tiên POP phòng bán nhiều (để mỗi phòng ra địa bàn của mình)
PHONG_TOI_THIEU = 5          # phòng bán từ ngần này hợp đồng trong 180 ngày ở POP thì coi là địa bàn phòng đang có
THU_TU_CHON = ("ban_moi", "giu_khach", "thuong_hieu", "ha_tang", "chat_luong")       # mục đích đi bán / chăm trước, mục đích "chưa bán" sau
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


def _xen_ke(rows: list[dict]) -> list[dict]:
    """Lấy lần lượt mỗi mục đích một POP (POP hạng cao trước)."""
    nhom = [sorted((r for r in rows if r["loai"] == k), key=lambda r: r["xep"]) for k in THU_TU_CHON]
    ra: list[dict] = []
    for i in range(max((len(n) for n in nhom), default=0)):
        ra += [n[i] for n in nhom if i < len(n)]
    return ra


def ly_do_ngan(nhan: str) -> str:
    """File ghi "Nhóm - lý do": chỉ giữ phần lý do cho dễ đọc."""
    chu = nhan.split(" - ", 1)[-1].strip()
    return "Không ghi lý do" if chu.lower() == "không có" else chu


def _uu_tien_quen(rows: list[dict], quen: pd.Series) -> list[dict]:
    """Xếp lại trong từng mục đích: trong các POP hạng cao nhất, POP phòng bán nhiều đứng trước."""
    ra = []
    for loai in THU_TU_CHON:
        top = sorted((r for r in rows if r["loai"] == loai), key=lambda r: r["xep"])[:XET_MOI_MUC]
        ra += [{**r, "xep": i} for i, r in enumerate(sorted(top, key=lambda r: -quen.get(r["pop"], 0)))]
    return ra


def vi_sao(loai: str, o: dict) -> str:
    tang = "" if o["doi_pct"] is None else f", {'tăng' if o['doi_pct'] >= 0 else 'giảm'} {abs(o['doi_pct'])}% so 90 ngày trước"
    if loai == "ban_moi":
        return f"Nhu cầu cao: {_so(o['ban_90'])} hợp đồng trong 90 ngày{tang}." + (" Còn port để lắp." if o["port_trong"] else "")
    if loai == "giu_khach":
        ly = f", nhiều nhất do “{ly_do_ngan(o['ly_do'])}”" if o["ly_do"] else ""
        return (f"Đang mất khách: {_so(o['roi'])} lượt rời mạng trong năm{ly}." if o["roi"] else "Khu này cần chăm và giữ khách trước.")
    if loai == "thuong_hieu":
        return f"Lâu chưa đội nào đi tới: {_so(o['ban_90'])} hợp đồng trong 90 ngày{tang}."
    if loai == "ha_tang":
        return "Nhu cầu cao nhưng gần hết port: đi để lập đề xuất hạ tầng, chưa đẩy bán."
    if loai == "chat_luong":
        return "Kỹ thuật đang quá tải: chăm khách và xử lý tồn trước, chưa đẩy bán."
    return f"Địa bàn phòng đang bán: {_so(o['ban_90'])} hợp đồng cả POP trong 90 ngày{tang}."


@nho("so_lieu", 300)
def _bang_pop(ngay_iso: str) -> list[dict]:
    return pu.bang(datetime.fromisoformat(f"{ngay_iso}T12:00:00"))["dong"]


def lua_chon(phong: str, now: datetime, so: int = SO_LUA_CHON, khu: str = "") -> list[dict]:
    """Tối đa `so` POP cho phòng (`phong` rỗng = cả chi nhánh) trong một khu (`khu` = "DNG" | "QNM", rỗng = cả hai), mỗi POP kèm vài số để so với nhau."""
    den = db.ngay_cuoi(now.date())
    if den is None:
        return []
    df = hs.hop_dong(den.isoformat())
    x = df[(df["pop"] != "") & df["pop"].str.startswith(khu)]          # mã POP mở đầu bằng khu: DNGP..., QNMP...
    gan, truoc = (hs.ban_that(d) for d in hs.khung(x, den))
    ban, ban_truoc = gan.groupby("pop").size(), truoc.groupby("pop").size()
    cua_phong = gan[gan.phong_code == phong].groupby("pop").size() if phong else None
    # bảng tách theo CN quản lý: vài hợp đồng Đà Nẵng nằm ở POP Quảng Nam (hoặc ngược lại) sinh thêm một dòng cùng mã POP, bỏ dòng lệch khu đó
    rows = [r for r in _bang_pop(now.date().isoformat()) if r["pop"].startswith(khu) and r["pop"].startswith(r["khu"])]
    if phong:
        quen = pd.concat([gan, truoc]).query("phong_code == @phong").groupby("pop").size()       # 180 ngày gần nhất
        rows = _uu_tien_quen([r for r in rows if quen.get(r["pop"], 0) >= PHONG_TOI_THIEU], quen)
    chon = [(r["pop"], r["loai"]) for r in _xen_ke(rows)][:so]
    if len(chon) < so:
        da = {p for p, _ in chon}
        nguon = cua_phong if phong else ban
        chon += [(p, "") for p, n in nguon.sort_values(ascending=False).items() if p not in da and (not phong or n >= PHONG_TOI_THIEU)][: so - len(chon)]
    hop, roi = ha_tang.doc_hop(), roi_pop.doc()
    ra = []
    for pop, loai in chon:
        phuong = x.phuong[(x["pop"] == pop) & (x.phuong != "")].mode()
        h = hop[hop["pop"] == pop] if len(hop) else hop
        r = roi_pop.cua_pop(pop) if len(roi) else None
        o = {"pop": pop, "loai": loai, "loai_ten": pu.TEN_NGAN.get(loai, "Địa bàn đang bán"), "phuong": db.ten_dep(str(phuong.iloc[0])) if len(phuong) else "",
             "ban_90": int(ban.get(pop, 0)), "doi_pct": round((ban.get(pop, 0) - ban_truoc.get(pop, 0)) * 100 / ban_truoc[pop]) if ban_truoc.get(pop, 0) >= db.DA_TANG_TOI_THIEU else None,
             "roi": r["tong"] if r else None, "ly_do": r["ly_do"][0][0] if r and r["ly_do"] else "",
             "port_trong": int(h.trong.sum()) if len(h) else None, "port_tong": int(h.tong.sum()) if len(h) else None,
             "phong_90": None if cua_phong is None else int(cua_phong.get(pop, 0))}
        o["vi_sao"] = vi_sao(loai, o)
        ra.append(o)
    return ra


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
