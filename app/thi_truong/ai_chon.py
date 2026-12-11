"""AI tự chọn POP đáng đi (CEO 11/12/2026: AI phải chọn thật, luật cố định không học được từ Nhật ký thị trường).

Máy gom số CÓ THẬT của TẤT CẢ POP trong khu (không lọc, không chấm điểm, không gửi kết luận theo luật) thành một bảng rồi AI tự chọn. Máy chỉ soát:
mã POP phải có trong bảng, câu nào có con số không nằm trong dòng của POP đó thì bỏ câu đó. Không gửi tên khách, tên nhân viên, số hợp đồng hay ghi chú
gõ tay của nhật ký. Số Dịch vụ khách hàng chỉ có khi người bấm là Ban Giám đốc.

Nhật ký thị trường 180 ngày của phường chính đi kèm từng POP (ký được bao nhiêu, khách chê gì, đối thủ giá nào, sau buổi đi bán thêm bao nhiêu),
nên trưởng phòng ghi càng nhiều thì AI càng có thêm căn cứ để chọn.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta

import pandas as pd

from app.bo_nho import nho
from app.thi_truong import ai_pop as ai
from app.thi_truong import dia_ban as db
from app.thi_truong import doi_di as dd
from app.thi_truong import ha_tang, nang_luc, nhat_ky
from app.thi_truong import ho_so_pop as hs
from app.thi_truong import nguon_dvkh as dv
from app.thi_truong import nhat_ky_tong_hop as nkth

SO_CHON = 5
HAN_GIAY = 120
KHU = {"DNG": "Đà Nẵng", "QNM": "Quảng Nam"}
KHUNG = "Khung đo: 7 ngày, 14 ngày, 60 ngày, 90 ngày, 180 ngày, 13 tháng, 100 port, 100 hộ. Thứ tự: 1, 2, 3, 4, 5."

HE_THONG = ai.LOI_CHUNG + (
    f"Nhiệm vụ: tự chọn đúng {SO_CHON} POP đáng cho đội kinh doanh đi thị trường nhất trong tuần tới, lấy từ TẤT CẢ POP trong du_lieu.pop, POP nên đi nhất xếp đầu. "
    "Không có công thức cho sẵn, bạn tự cân: nhu cầu và đà tăng giảm, chỗ lắp còn lại, khách đang mất và khách sắp hết trả trước, nơi khác bán vào, việc đang tắc "
    "(chờ lắp, huỷ trước khi lắp), phường lâu chưa đội nào đi, và nhất là kết quả thật trong nhat_ky (ký được bao nhiêu, khách chê gì, đối thủ giá nào). "
    "Đừng chỉ chọn theo số bán lớn nhất. POP gần hết port hoặc ky_thuat báo quá tải thì đừng chọn để đẩy bán mới; nếu vẫn chọn để chăm khách thì nói rõ. Có phong_di thì tính tới nơi phòng đó đang bán. "
    "Con số trong câu nói về một POP phải chép từ chính dòng của POP đó; muốn so với cả khu thì dùng muc_chung_ca_khu. "
    f"Khuôn: {{\"tom_tat\": 2-3 câu nói đợt này nên đánh vào đâu và vì sao, \"chon\": đúng {SO_CHON} mục {{\"pop\": mã POP, \"muc_dich\": tối đa 5 chữ, "
    "\"vi_sao\": 2 câu nối số của nhiều khối, \"viec\": 1 câu đội làm gì ở đó, \"luu_y\": 1 câu điều cản, không có thì chuỗi rỗng}, "
    "\"bo_qua\": 2-4 mục {\"pop\", \"vi_sao\": 1 câu} là POP trông đáng đi nhưng bạn không chọn, "
    "\"nen_ghi_them\": 1 câu: đội nên ghi thêm gì vào nhật ký để lần sau chọn chắc hơn}.")


def _gon(d: dict) -> dict:
    """Bỏ ô không có số (số 0 vẫn giữ: 0 khác với không biết)."""
    return {k: v for k, v in d.items() if v is not None and v != "" and v != {} and v != []}


def _pct(tu, mau) -> int | None:
    return None if not mau else round(tu * 100 / mau)


def _kinh_doanh(g: pd.DataFrame, den: date, phong: str) -> dict:
    tao, tao_truoc = hs.khung(g, den)
    gan, truoc = hs.ban_that(tao), hs.ban_that(tao_truoc)
    cho = tao[tao.online.isna() & tao.huy.isna() & (tao.tao <= pd.Timestamp(den) - pd.Timedelta(days=hs.CHO_QUA_NGAY))]
    da_lap = g[g.online.notna()]
    tinh_trang = da_lap.tinh_trang.value_counts()
    phuong = g.phuong[g.phuong != ""].value_counts()
    ra = {"phuong": db.ten_dep(str(phuong.index[0])) if len(phuong) else "", "ban_90_ngay": len(gan), "ban_90_ngay_truoc_do": len(truoc),
          "doi_phan_tram": round((len(gan) - len(truoc)) * 100 / len(truoc)) if len(truoc) >= db.DA_TANG_TOI_THIEU else None,
          "online_trong_so_do": int(tao.online.notna().sum()), "huy_truoc_khi_lap": int(tao.huy_lap.sum()), "cho_lap_qua_7_ngay": len(cho),
          "noi_khac_ban_vao_phan_tram": _pct(int((~gan.cn_ban.fillna("").str.match("^(DNG|QNM)")).sum()), len(gan)),
          "kem_play_phan_tram": _pct(int(gan.play.sum()), len(gan)), "kem_camera_phan_tram": _pct(int(gan.cam.sum()), len(gan)),
          "sap_het_tra_truoc_60_ngay": hs.sap_het_han(g, den)["so"], "khach_da_lap": len(da_lap),
          "khach_da_cham_dut": int(tinh_trang.get("Đã chấm dứt hợp đồng", 0)), "khach_ngung_chua_thanh_toan": int(tinh_trang.get("Ngưng vì lý do thanh toán", 0))}
    if phong:
        ra["phong_di_ban_o_day_180_ngay"] = int(pd.concat([gan, truoc]).phong_code.eq(phong).sum())
    return ra


def _ha_tang_roi(pop: str, hop: pd.DataFrame, nl: dict | None) -> dict:
    h = hop[hop["pop"] == pop] if len(hop) else hop
    port = {} if h.empty else {"port_tong": int(h.tong.sum()), "port_trong": int(h.trong.sum()), "port_trong_phan_tram": _pct(int(h.trong.sum()), int(h.tong.sum())),
                               "hop_cap_het_cho": int((h.trong <= 0).sum())}
    r = hs.roi_kem_muc(pop, hop)
    roi = {} if not r else {"roi_mang_nam_nay": r["tong"], "roi_tren_100_port": r["tren_100"],
                            "ly_do_roi_nhieu_nhat": [f"{nhan.split(' - ', 1)[-1]} ({round(pct)}%)" for nhan, _, pct in r["ly_do"][:2]]}
    kt = (nl or {}).get("kt")
    return {**port, **roi, "ky_thuat": {"nhan_xet": nl["nhan"], "ly_do": kt["ly_do"]} if kt else None}


def _dvkh(g: pd.DataFrame) -> dict:
    """Chỉ gọi cho Ban Giám đốc."""
    cb, yc = hs.canh_bao_khach(g), hs.yeu_cau_khach(g)
    return {"khach_co_nguy_co_roi": cb["nguy_co"] if cb else None, "khieu_nai": yc["khieu_nai"] if yc else None}


def _nhat_ky(den: date, nay: date) -> tuple[dict[str, dict], int]:
    """({khoá phường: số gộp của các buổi đã đi}, tổng số buổi hoàn tất 180 ngày)."""
    ds = nhat_ky.ds(nay - timedelta(days=hs.NHAT_KY_NGAY))
    if not ds:
        return {}, 0
    df = db.doc(den)
    nhom: dict[str, list] = {}
    for x in ds:
        nhom.setdefault(dv.khoa(nkth.ten_phuong(x["phuong"])), []).append(x)
    ra = {}
    for k, cac in nhom.items():
        t = nkth.tong(cac)
        sau = [n for n in (nkth.sau_buoi(x, df, den)[14] for x in cac) if n is not None]
        chon = {ten: dict(nkth.dem_chon(cac, ma)[:3]) for ma, ten in (("cach_lam", "cach_da_lam"), ("than_phien", "khach_than_phien"),
                                                                     ("tu_choi", "ly_do_chua_chon_fpt"), ("vuong", "vuong_ha_tang"))}
        gia = [_gon({"mang": g["mang"], "toc_do_mbps": g.get("toc_do"), "gia_nghin_dong": g.get("gia")}) for g in nkth.bang_gia(cac)[:3]]
        ra[k] = _gon({"so_buoi": len(cac), "ho_gap": t["ho_gap"], "ky_nong": t["ky_nong"], "khach_quan_tam": t["data_khtn"],
                      "thi_phan_phan_tram": {ten: _pct(t["thi_phan"][ma], t["da_hoi"]) for ma, ten in nkth.mau.NHA_MANG.items() if t["thi_phan"][ma]},
                      "hop_dong_phong_tao_14_ngay_sau_di": sum(sau) if sau else None, "gia_doi_thu": gia, **chon})
    return ra, len(ds)


def _muc_chung(x: pd.DataFrame, dong: list[dict], den: date) -> dict:
    gan = hs.ban_that(hs.khung(x, den)[0])
    giua = sorted(r["roi_tren_100_port"] for r in dong if r.get("roi_tren_100_port") is not None)
    return _gon({"so_pop": len(dong), "ban_90_ngay_ca_khu": len(gan), "kem_play_phan_tram": _pct(int(gan.play.sum()), len(gan)),
                 "kem_camera_phan_tram": _pct(int(gan.cam.sum()), len(gan)), "roi_tren_100_port_muc_giua": giua[len(giua) // 2] if giua else None})


@nho("so_lieu", 300)
def bang_pop(khu: str, phong: str, gio_iso: str, xem_dvkh: bool) -> tuple[dict, dict]:
    """(bảng số gửi AI, số đếm để ghi lên terminal). Bảng rỗng khi khu chưa có hợp đồng."""
    now = datetime.fromisoformat(gio_iso)
    den = db.ngay_cuoi(now.date())
    if den is None:
        return {}, {}
    tat = hs.hop_dong(den.isoformat())
    x = tat[(tat["pop"] != "") & tat["pop"].str.startswith(khu)]          # mã POP mở đầu bằng khu: DNGP..., QNMP...
    hop, nl_kq = ha_tang.doc_hop(), nang_luc.bang(den, now.date(), "pop")
    nk, so_buoi = _nhat_ky(den, now.date())
    dong = []
    for pop, g in x.groupby("pop"):
        o = _kinh_doanh(g, den, phong)
        lan = hs.lan_di_cua(o["phuong"], now) if o["phuong"] else None
        o.update(_ha_tang_roi(pop, hop, nang_luc.cua(nl_kq, "pop", pop)))
        o["phuong_lan_di_cach_day_ngay"] = ("chưa ghi nhận lần nào" if lan["so_ngay"] is None else lan["so_ngay"]) if lan else None
        o["nhat_ky_phuong"] = nk.get(dv.khoa(o["phuong"])) if o["phuong"] else None
        if xem_dvkh:
            o.update(_dvkh(g))
        dong.append(_gon({"pop": pop, **o}))
    if not dong:
        return {}, {}
    dong.sort(key=lambda r: -r["ban_90_ngay"])
    for r in dong:
        r["hang_theo_ban"] = 1 + sum(1 for k in dong if k["ban_90_ngay"] > r["ban_90_ngay"])
    phong_di = {"ten": db.ten_phong().get(phong, phong), "so_nguoi_dang_ban": len(dd.nguoi_dang_ban(tat, phong, den))} if phong else None
    du_lieu = _gon({"khu": KHU[khu], "so_toi_ngay": f"{den:%d/%m/%Y}", "phong_di": phong_di, "muc_chung_ca_khu": _muc_chung(x, dong, den), "pop": dong})
    dem = {"hop_dong": len(x), "pop": len(dong), "den": f"{den:%d/%m/%Y}", "pop_co_port": sum(1 for r in dong if "port_tong" in r),
           "pop_co_roi": sum(1 for r in dong if "roi_mang_nam_nay" in r), "nhat_ky": so_buoi, "dvkh": xem_dvkh}
    return du_lieu, dem


# ------------------------------------------------------------------ soát bài AI
def _loc(chu, bang: list, dai: int, ke_hoach: bool = False) -> tuple[str, int]:
    """(các câu đúng số, số câu đã bỏ)."""
    cau = [c for c in re.split(r"(?<=[.!?])\s+", ai.cat(chu, dai)) if c]
    giu = [c for c in cau if ai.dung(c, bang, ke_hoach)]
    return " ".join(giu), len(cau) - len(giu)


def _so_the(r: dict) -> dict:
    """Số hiện trên thẻ: máy đọc từ dữ liệu, không lấy từ chữ của AI."""
    return {k: r.get(k) for k in ("phuong", "ban_90_ngay", "doi_phan_tram", "roi_mang_nam_nay", "port_trong", "port_tong", "phong_di_ban_o_day_180_ngay")}


def _muc(ds, ten: str) -> list[dict]:
    x = ds.get(ten) if isinstance(ds, dict) else None
    return [m for m in x if isinstance(m, dict)] if isinstance(x, list) else []


def kiem_chon(j: dict | None, du_lieu: dict) -> dict | None:
    """Giữ POP có thật, bỏ câu sai số. None khi không còn POP nào dùng được."""
    dong = {r["pop"]: r for r in du_lieu.get("pop", [])}
    chung = [du_lieu.get("muc_chung_ca_khu"), du_lieu.get("phong_di"), KHUNG]
    chon, bo_qua, bo, co = [], [], 0, set()
    for nhom, ra in (("chon", chon), ("bo_qua", bo_qua)):
        for m in _muc(j, nhom):
            pop = str(m.get("pop") or "").strip().upper()
            if pop not in dong or pop in co or len(ra) >= SO_CHON:
                continue
            bang = ai.bang_so([dong[pop], *chung])
            vi, a = _loc(m.get("vi_sao"), bang, 400)
            viec, b = _loc(m.get("viec"), bang, 240, ke_hoach=True)
            luu_y, c = _loc(m.get("luu_y"), bang, 240)
            bo += a + b + c
            co.add(pop)
            ra.append({"pop": pop, "muc_dich": ai.cat(m.get("muc_dich"), 40), "vi_sao": vi, "viec": viec, "luu_y": luu_y, "so": _so_the(dong[pop])})
    if not chon:
        return None
    bang = ai.bang_so([*(dong[p] for p in co), *chung])
    tom, a = _loc(j.get("tom_tat"), bang, 600)
    them, b = _loc(j.get("nen_ghi_them"), bang, 240)
    return {"tom_tat": tom, "chon": chon, "bo_qua": [m for m in bo_qua if m["vi_sao"]], "nen_ghi_them": them, "bo": bo + a + b, "so_pop": len(dong)}


def chon(du_lieu: dict, user) -> dict:
    """Gọi AI chọn POP (cùng một bộ số thì dùng lại bài đã viết). Trả như `ai_pop.hoi_ai`."""
    khoa = ai.khoa_nho("chon_pop", json.dumps(du_lieu, ensure_ascii=False, sort_keys=True, default=str))
    return ai.hoi_ai(user, khoa, HE_THONG, du_lieu, lambda j, _bang: kiem_chon(j, du_lieu), han=HAN_GIAY, toi_da=14000)
