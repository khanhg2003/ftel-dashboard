"""Tư vấn triển khai: mỗi phòng bán hàng một POP chính và một POP dự phòng mỗi ngày (giai đoạn 1, CEO chốt 05/12/2026; cách tính theo bản "AI Thị trường 2027" CEO đưa).

Điểm phù hợp của một cặp (phòng, POP + phường): lịch sử bán của phòng ở đó trong 90 ngày (29), sức bán gần đây của phòng so phòng mạnh nhất tại đó (9), tỷ lệ online (9),
nhu cầu của POP trong 28 ngày so POP đứng đầu khu vực (22), phần nhu cầu thuộc phường đó (11), 7 ngày gần nhất so 7 ngày trước (5), và nếu phường đã có lần đi
thì ưu tiên chỗ ít đi trong 7 ngày trước (5). NĂNG LỰC xét trước (`nang_luc.py`): POP hết port, POP hoặc phường đang quá tải kỹ thuật bị loại; POP port còn ít bị trừ
điểm; chỉ ghi "Đủ điều kiện" khi có đủ số Kỹ thuật và port còn mới, còn lại ghi "Khảo sát trước".
POP đã gợi ý cho phòng khác trong cùng ngày bị loại; POP vừa gợi ý 1-4 ngày trước bị hạ ưu tiên để xoay vòng.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

import pandas as pd

from app.org import phong_all
from app.thi_truong import buoi, cai_dat, luat, nang_luc
from app.thi_truong.dia_ban import TEN_KHU, ten_dep
from app.phan_tich import ten_xa

LOAI_BAN_HANG = ("IBB", "DIABAN")
SO_NGAY_CHON = (1, 3, 5, 7)
PHAT_LAP = ((2, 35), (4, 18))            # đã gợi ý cách tối đa chừng này ngày thì trừ chừng này điểm ưu tiên
TRU_PORT_IT = 10


def phong_ban_hang() -> list[str]:
    return sorted(p["code"] for p in phong_all() if p["loai"] in LOAI_BAN_HANG and p.get("active", True))


def _cong(d: pd.DataFrame, khoa: list[str]) -> dict:
    """{khoá: (số hợp đồng tạo, số đã online)}."""
    if d.empty:
        return {}
    g = d.groupby(khoa).online.agg(["size", "sum"])
    return {k if isinstance(k, tuple) else (k,): (int(r["size"]), int(r["sum"])) for k, r in g.iterrows()}


def thong_ke(df: pd.DataFrame, den: date, phong: list[str]) -> dict:
    """Mọi phép cộng cần cho việc chấm, tính một lần cho cả lịch (hàm thuần)."""
    moc = lambda n: pd.Timestamp(den - timedelta(days=n))              # noqa: E731
    d = df[(df.ngay_tao > moc(90)) & df.phong.isin(set(phong))]
    het = df[df.ngay_tao > moc(90)]                                    # nhu cầu của POP tính cả hợp đồng đơn vị khác bán
    gan, tuan, truoc = het[het.ngay_tao > moc(28)], het[het.ngay_tao > moc(7)], het[(het.ngay_tao > moc(14)) & (het.ngay_tao <= moc(7))]
    site = ["khu", "phuong", "pop"]
    co = lambda x: x[(x.phuong != "") & (x["pop"] != "")]              # noqa: E731
    tong = d.groupby("phong").size()
    return {"phong": sorted(tong[tong >= 3].index), "site": sorted(_cong(co(d), site)),
            "cung": _cong(co(d), ["phong", *site]), "cung_gan": _cong(co(d[d.ngay_tao > moc(28)]), ["phong", *site]),
            "phuong": _cong(d[d.phuong != ""], ["phong", "khu", "phuong"]), "mang": _cong(d[d["pop"] != ""], ["phong", "khu", "pop"]),
            "cau": _cong(co(gan), site), "cau_pop": _cong(gan[gan["pop"] != ""], ["khu", "pop"]),
            "tuan": _cong(tuan[tuan["pop"] != ""], ["khu", "pop"]), "tuan_truoc": _cong(truoc[truoc["pop"] != ""], ["khu", "pop"])}


def _lua_chon(tk: dict, luot: dict | None) -> list[dict]:
    """Mọi cặp (phòng, địa điểm) đủ căn cứ, kèm điểm (chưa trừ phạt lặp). `luot` = {phường: số lượt đi 7 ngày trước} hoặc None khi chưa có lịch sử đi."""
    dinh_pop: dict[str, int] = {}
    for (khu, _pop), (n, _) in tk["cau_pop"].items():
        dinh_pop[khu] = max(dinh_pop.get(khu, 0), n)
    dinh_phong: dict[tuple, int] = {}
    for (_p, khu, phuong, pop), (n, _) in tk["cung_gan"].items():
        dinh_phong[(khu, phuong, pop)] = max(dinh_phong.get((khu, phuong, pop), 0), n)
    ra = []
    for phong in tk["phong"]:
        for khu, phuong, pop in tk["site"]:
            cung = tk["cung"].get((phong, khu, phuong, pop), (0, 0))
            o_phuong, mang = tk["phuong"].get((phong, khu, phuong), (0, 0)), tk["mang"].get((phong, khu, pop), (0, 0))
            if cung[0] < 2 and max(o_phuong[0], mang[0]) < 8:
                continue
            ra.append(_cham(tk, phong, (khu, phuong, pop), cung, o_phuong, mang, dinh_pop, dinh_phong, luot))
    return ra


def _cham(tk: dict, phong: str, site: tuple, cung: tuple, o_phuong: tuple, mang: tuple, dinh_pop: dict, dinh_phong: dict, luot: dict | None) -> dict:
    khu, phuong, pop = site
    cau, cau_pop = tk["cau"].get(site, (0, 0))[0], tk["cau_pop"].get((khu, pop), (0, 0))[0]
    tuan, tuan_truoc = tk["tuan"].get((khu, pop), (0, 0))[0], tk["tuan_truoc"].get((khu, pop), (0, 0))[0]
    gan = tk["cung_gan"].get((phong, *site), (0, 0))[0]
    hop = min(1.0, (cung[0] + .13 * min(30, o_phuong[0]) + .11 * min(24, mang[0])) / 20)
    ty_le = cung[1] / cung[0] if cung[0] >= 5 else (o_phuong[1] / o_phuong[0] if o_phuong[0] else .65)
    da = max(0.0, min(1.0, .5 + (tuan - tuan_truoc) / max(6, tuan + tuan_truoc)))
    diem = (29 * hop + 9 * math.sqrt(gan / (dinh_phong.get(site) or 1)) + 9 * ty_le + 22 * math.sqrt(cau_pop / (dinh_pop.get(khu) or 1))
            + 11 * math.sqrt(cau / (cau_pop or 1)) + 5 * da)
    nang = 85
    so_luot = None
    if luot is not None:
        so_luot = luot.get(phuong, 0)
        diem, nang = diem + 5 / (1 + so_luot), nang + 5
    return {"phong": phong, "khu": khu, "phuong": phuong, "pop": pop, "diem": int(diem * 100 / nang + .5), "cau": cau, "cau_pop": cau_pop,
            "tuan": tuan, "tuan_truoc": tuan_truoc, "cung": cung, "o_phuong": o_phuong, "mang": mang, "so_luot": so_luot}


def _ly_do(c: dict, ngay_truoc: date | None, da_dang_ky: list[str]) -> list[str]:
    ra = [f"POP trong 28 ngày: {c['cau_pop']} hợp đồng, trong đó {c['cau']} ở phường này. 7 ngày gần nhất {c['tuan']}, 7 ngày trước đó {c['tuan_truoc']}."]
    if c["mang"][0]:
        ra.append(f"{c['phong']} tại POP trong 90 ngày: {c['mang'][0]} hợp đồng, {c['mang'][1]} đã online." + (f" Riêng phường này: {c['cung'][0]}." if c["cung"][0] else ""))
    else:
        ra.append(f"{c['phong']} có {c['o_phuong'][0]} hợp đồng tại phường trong 90 ngày, chưa bán ở POP này.")
    if c["so_luot"]:
        ra.append(f"Phường đã có {c['so_luot']} lượt đi trong 7 ngày trước.")
    if da_dang_ky:
        ra.append(f"Đã có phòng đăng ký đi phường này trong ngày: {', '.join(da_dang_ky)}.")
    if ngay_truoc:
        ra.append(f"POP này đã được gợi ý ngày {ngay_truoc:%d/%m} trong lịch đang xem.")
    return ra


def xet_nang_luc(chon: list[dict], nl_phuong: dict | None, nl_pop: dict | None) -> tuple[list[dict], dict]:
    """Bỏ chỗ không đủ sức triển khai, gắn đánh giá và ghi chú năng lực. Trả (lựa chọn còn lại, {POP bị loại: lý do})."""
    con, bo = [], {}
    for c in chon:
        po, ph = nang_luc.cua(nl_pop, "pop", c["pop"]), nang_luc.cua(nl_phuong, "phuong", c["phuong"])
        chan = po if po and po["tt"] in ("qua_tai", "het_port") else ph if ph and ph["tt"] == "qua_tai" else None
        if chan:
            bo[c["pop"]] = chan["nhan"].lower()
            continue
        tt, port = po["tt"] if po else "chua_du", (po or {}).get("port")
        c = {**c, "danh_gia": nang_luc.NHAN[tt] if tt in ("du", "port_it") else nang_luc.NHAN["chua_du"], "diem": c["diem"] - (TRU_PORT_IT if tt == "port_it" else 0),
             "ghi_nl": [f"Port POP còn {port['trong']} / {port['tong']} ({port['ty']:.0f}%)."] if port else []}
        con.append(c)
    return con, bo


def xep_ngay(chon: list[dict], phong: list[str], ngay: date, da_goi: dict, dang_ky: dict) -> dict:
    """Chia một ngày: mỗi phòng một POP chính và một dự phòng, không hai phòng chung POP. `da_goi` = {(khu, pop): ngày đã gợi ý}, `dang_ky` = {phường: [phòng đã đăng ký]}."""
    def uu_tien(c):
        truoc = da_goi.get((c["khu"], c["pop"]))
        cach = (ngay - truoc).days if truoc else 999
        return c["diem"] - next((tru for toi, tru in PHAT_LAP if cach <= toi), 0)
    xep = sorted(chon, key=lambda c: (-uu_tien(c), -c["diem"], -c["cung"][0], -c["cau"], c["phong"], c["pop"]))
    chinh, du_phong, dung = {}, {}, set()
    for kho in (chinh, du_phong):
        for c in xep:
            if c["phong"] in kho or (c["khu"], c["pop"]) in dung or (kho is du_phong and c["phong"] not in chinh):
                continue
            kho[c["phong"]] = c
            dung.add((c["khu"], c["pop"]))
    dong = []
    for p, c in sorted(chinh.items()):
        dp = du_phong.get(p)
        dong.append({"ngay": ngay.isoformat(), "ngay_hien": f"{ngay:%d/%m}", "phong": p, "pop": c["pop"], "phuong": c["phuong"], "phuong_nhan": ten_dep(c["phuong"]),
                     "khu": TEN_KHU[c["khu"]], "diem": c["diem"], "danh_gia": c.get("danh_gia", nang_luc.NHAN["chua_du"]),
                     "du_phong": f"{dp['pop']} · {ten_dep(dp['phuong'])}" if dp else "",
                     "ly_do": _ly_do(c, da_goi.get((c["khu"], c["pop"])), dang_ky.get(c["phuong"], [])) + c.get("ghi_nl", [])})
    return {"dong": dong, "chua_xep": [p for p in phong if p not in chinh]}


def _luot_di(ngay: date, lan: list[dict]) -> dict | None:
    """{phường: số lượt đi trong 7 ngày trước `ngay`}; None khi chưa từng ghi nhận lần đi nào."""
    if not lan:
        return None
    ra: dict[str, int] = {}
    for v in lan:
        if v["phuong"] and 0 < (ngay - v["ngay"]).days <= 7:
            ra[ten_xa(v["phuong"])] = ra.get(ten_xa(v["phuong"]), 0) + 1
    return ra


def lap_lich(df: pd.DataFrame, den: date, bat_dau: date, so_ngay: int, khu: str, now) -> dict:
    """Lịch gợi ý `so_ngay` ngày từ `bat_dau`. `df` = `dia_ban.doc(den)`; khu "" là cả hai."""
    nl_phuong, nl_pop = (nang_luc.bang(den, now.date(), cap) for cap in ("phuong", "pop"))
    bo: dict = {}
    d = df[df.khu == khu] if khu else df
    tk = thong_ke(d, den, phong_ban_hang())
    lan = luat.lan_di(bat_dau - timedelta(days=60), bat_dau + timedelta(days=so_ngay), cai_dat.doc())
    ngays = [bat_dau + timedelta(days=i) for i in range(so_ngay)]
    buoi_ds = buoi.ds_buoi(ngays[0], ngays[-1], now)
    da_goi: dict = {}
    dong, chua = [], set()
    for ngay in ngays:
        dang_ky: dict[str, list] = {}
        for b in (x for x in buoi_ds if x["ngay"] == ngay):
            for k in b["khu"]:
                if k.get("phuong"):
                    dang_ky.setdefault(ten_xa(k["phuong"]), []).append(b["phong"])
        chon, bo_ngay = xet_nang_luc(_lua_chon(tk, _luot_di(ngay, lan)), nl_phuong, nl_pop)
        bo.update(bo_ngay)
        kq = xep_ngay(chon, tk["phong"], ngay, da_goi, dang_ky)
        for x in kq["dong"]:
            da_goi[(next(k for k, v in TEN_KHU.items() if v == x["khu"]), x["pop"])] = ngay
        dong += kq["dong"]
        chua |= set(kq["chua_xep"])
    return {"dong": dong, "chua_xep": sorted(chua), "den": den, "tu": den - timedelta(days=89), "bo": bo, "nang_luc": nang_luc.chu_moc(nl_pop)}
