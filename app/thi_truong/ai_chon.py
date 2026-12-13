"""AI tự chọn POP đáng đi (CEO 11/12/2026: AI phải chọn thật, luật cố định không học được từ Nhật ký thị trường).

Máy gom số CÓ THẬT của TẤT CẢ POP trong khu (không lọc, không chấm điểm, không gửi kết luận theo luật) thành một bảng rồi AI tự chọn. Máy chỉ soát:
mã POP phải có trong bảng, câu nào có con số không nằm trong dòng của POP đó thì bỏ câu đó. Không gửi tên khách, tên nhân viên, số hợp đồng hay ghi chú
gõ tay của nhật ký. Số Dịch vụ khách hàng chỉ có khi người bấm là Ban Giám đốc.

Nhật ký thị trường 180 ngày của phường chính đi kèm từng POP (ký được bao nhiêu, khách chê gì, đối thủ giá nào, sau buổi đi bán thêm bao nhiêu),
nên trưởng phòng ghi càng nhiều thì AI càng có thêm căn cứ để chọn.

Chọn để KIẾM KHÁCH MỚI (CEO 11/12/2026): không gửi số chăm khách cũ (sắp hết trả trước, chờ lắp, huỷ, ngưng chưa thanh toán, nguy cơ rời).
AI chỉ nhận tên tiếng Việt (`cho_ai`), không bao giờ nhận tên biến trong code.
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
from app.thi_truong import goi_y_pop as gy
from app.thi_truong import ha_tang, khach_moi, nang_luc, nhat_ky, ty_le_phu
from app.thi_truong import ho_so_pop as hs
from app.thi_truong import nguon_dvkh as dv
from app.thi_truong import nhat_ky_tong_hop as nkth
from app.thi_truong import tri_nho_pop
from app.thoi_gian import gio_viet_nam

SO_CHON = 5
HAN_GIAY = 120
KHU = {"DNG": "Đà Nẵng", "QNM": "Quảng Nam"}
KHUNG = "Khung đo: 14 ngày, 90 ngày, 180 ngày, 13 tháng, 100 port, 100 hộ. Thứ tự: 1, 2, 3, 4, 5."

HE_THONG = ai.LOI_CHUNG + (
    f"Nhiệm vụ: tự chọn đúng {SO_CHON} POP có nhiều khả năng ký được KHÁCH MỚI nhất trong tuần tới, lấy từ tất cả POP trong du_lieu.pop, POP tiềm năng nhất xếp đầu. "
    + ai.KIEM_LAI +
    "Cách cân: lấy sức bán 90 ngày làm gốc (chỗ có nhu cầu thật); trong các POP bán khá, ưu tiên POP ở phường có tỷ lệ phủ thấp hơn tỷ lệ phủ chung (còn nhiều người chưa dùng FPT) "
    "khi du_lieu có tỷ lệ phủ; rồi mới xét chỗ còn lắp được, đối thủ và lý do khách chưa chọn FPT trong nhật ký, kết quả đội đã đi, phường lâu chưa đội nào đi. "
    "POP gần hết port hoặc kỹ thuật báo quá tải thì không chọn. "
    "Ở \"viec\" hãy gọi đúng phường nên đi trước, gọi tên cụ thể 2–3 hộp cáp con / tập điểm con ưu tiên nhất trong mục 'các hộp cáp con nhiều port trống nhất' (ví dụ DNGP133.0069/HO còn 8/16 port) để tổ sale biết chính xác hẻm cần đứng, và gợi cách chào theo cách khách mới ở đó đang trả tiền và combo đang kèm. "
    "Có phòng đi thì tính tới nơi phòng đó đang bán. Không bịa đặc điểm dân cư mà du_lieu không có. "
    "Người đọc phải hiểu ngay vì sao chỗ đó đáng đi: nói kết luận trước rồi mới đưa số, mỗi số kèm ý nghĩa của nó với việc kiếm khách mới. "
    "Con số trong câu nói về một POP phải chép từ chính dòng của POP đó; muốn so với cả khu thì dùng mức chung cả khu. "
    "Viết thành câu nói tự nhiên, viết hoa chữ đầu câu, phần trăm kèm dấu %; không chép tên mục kiểu \"bán mới 90 ngày: 244\" mà viết \"90 ngày qua bán 244 hợp đồng\". "
    "Không tự chỉ định phòng nào đi khi không được hỏi. "
    "Nếu có mục 'kinh nghiệm tích lũy Đà Nẵng' (quy tắc do Ban Giám đốc / Trưởng phòng dạy hoặc bài học tự rút ra), "
    "PHẢI tuân thủ khi chọn POP và đưa vào nhận định. "
    f"Khuôn: {{\"tom_tat\": 2 câu nói đợt này tìm khách mới ở đâu và vì sao, \"chon\": đúng {SO_CHON} mục {{\"pop\": mã POP, "
    "\"tieu_de\": một câu ngắn tối đa 12 chữ, không có số, trả lời vì sao chỗ này kiếm được khách mới, "
    "\"diem\": mảng 2-3 câu ngắn, mỗi câu một căn cứ gồm số và ý nghĩa, "
    "\"viec\": 1 câu đội tới đâu, chào ai, chào gì để có khách mới, \"luu_y\": 1 câu điều cản, không có thì chuỗi rỗng}, "
    "\"bo_qua\": 2-4 mục {\"pop\", \"vi_sao\": 1 câu dễ hiểu} là POP trông đáng đi nhưng bạn không chọn, "
    "\"nen_ghi_them\": 1 câu: đội nên ghi thêm gì vào nhật ký để lần sau chọn chắc hơn}.")

TEN = {                       # tên trong code -> tên AI đọc (và chép lại ra màn hình)
    "khu": "khu", "so_toi_ngay": "số tính tới ngày", "phong_di": "phòng đi", "ten": "tên", "so_nguoi_dang_ban": "số người đang bán",
    "muc_chung_ca_khu": "mức chung cả khu", "so_pop": "số POP trong khu", "ban_90_ngay_ca_khu": "bán mới 90 ngày cả khu", "roi_tren_100_port_muc_giua": "rời mạng trên 100 port ở mức giữa",
    "ban_30_ngay": "bán mới 30 ngày gần nhất", "ban_30_ngay_truoc_do": "bán mới 30 ngày trước đó", "ban_theo_thang": "bán mới theo tháng", "cac_phuong": "các phường trong POP",
    "kem_truyen_hinh_pct": "phần trăm khách mới kèm truyền hình", "kem_camera_pct": "phần trăm khách mới kèm camera", "tra_tung_thang_pct": "phần trăm khách mới trả từng tháng",
    "tu_dang_ky_online_pct": "phần trăm khách mới tự đăng ký online", "goi": "gói chọn nhiều nhất",
    "phu_pct": "tỷ lệ phủ của phường (phần trăm dân số đang dùng)", "phu_chung_pct": "tỷ lệ phủ chung của Đà Nẵng",
    "pop": "pop", "phuong": "phường", "ban_90_ngay": "bán mới 90 ngày", "ban_90_ngay_truoc_do": "bán mới 90 ngày trước đó", "doi_phan_tram": "bán tăng giảm phần trăm",
    "hang_theo_ban": "thứ hạng bán trong khu", "phong_di_ban_o_day_180_ngay": "phòng đi đã bán ở đây 180 ngày",
    "port_tong": "tổng port", "port_trong": "port trống", "port_trong_phan_tram": "phần trăm port còn trống", "hop_cap_het_cho": "số hộp cáp đã hết chỗ",
    "roi_mang_nam_nay": "rời mạng năm nay", "roi_tren_100_port": "rời mạng trên 100 port", "ly_do_roi_nhieu_nhat": "lý do rời nhiều nhất",
    "ky_thuat": "kỹ thuật", "nhan_xet": "đánh giá", "ly_do": "lý do", "khieu_nai": "khiếu nại của khách", "phuong_lan_di_cach_day_ngay": "đội đi phường này cách đây (ngày)",
    "nhat_ky_phuong": "nhật ký thị trường của phường", "so_buoi": "số buổi đã đi", "ho_gap": "số hộ đã gặp", "ky_nong": "ký ngay tại chỗ", "khach_quan_tam": "khách quan tâm",
    "thi_phan_phan_tram": "thị phần nhà mạng (phần trăm)", "hop_dong_phong_tao_14_ngay_sau_di": "hợp đồng phòng tạo trong 14 ngày sau buổi đi", "gia_doi_thu": "giá đối thủ",
    "mang": "nhà mạng", "toc_do_mbps": "tốc độ Mbps", "gia_nghin_dong": "giá (nghìn đồng)", "cach_da_lam": "cách đội đã làm", "khach_than_phien": "khách than phiền",
    "ly_do_chua_chon_fpt": "lý do chưa chọn FPT", "vuong_ha_tang": "vướng hạ tầng",
    "kinh_nghiem": "kinh nghiệm tích lũy Đà Nẵng",
    "top_hop_con": "các hộp cáp con nhiều port trống nhất", "trong": "port trống", "tong": "tổng port",
    "pct_trong": "phần trăm port trống", "cum_hop": "số hộp cùng cụm 200m", "cum_trong": "port trống cả cụm",
}


def cho_ai(x):
    """Đổi tên biến sang tiếng Việt trước khi gửi AI (khoá lạ như tên nhà mạng, câu chọn của nhật ký thì giữ nguyên)."""
    if isinstance(x, dict):
        return {TEN.get(k, k): cho_ai(v) for k, v in x.items()}
    return [cho_ai(v) for v in x] if isinstance(x, (list, tuple)) else x


def _gon(d: dict) -> dict:
    """Bỏ ô không có số (số 0 vẫn giữ: 0 khác với không biết)."""
    return {k: v for k, v in d.items() if v is not None and v != "" and v != {} and v != []}


def _pct(tu, mau) -> int | None:
    return None if not mau else round(tu * 100 / mau)


def _kinh_doanh(g: pd.DataFrame, den: date, phong: str) -> dict:
    """Chỉ những số nói lên tiềm năng khách mới."""
    tao, tao_truoc = hs.khung(g, den)
    gan, truoc = hs.ban_that(tao), hs.ban_that(tao_truoc)
    phuong = g.phuong[g.phuong != ""].value_counts()
    km = khach_moi.cua(g, den)
    cac = [_gon({"phuong": p["phuong"], "ban_90_ngay": p["ban_90"], "ban_30_ngay": p["ban_30"], "ban_30_ngay_truoc_do": p["ban_30_truoc"], "goi": p["goi"],
                 "kem_truyen_hinh_pct": p["play_pct"], "tra_tung_thang_pct": p["thang_pct"]}) for p in km["cac_phuong"]]
    ra = {"phuong": db.ten_dep(str(phuong.index[0])) if len(phuong) else "", "ban_90_ngay": len(gan), "ban_90_ngay_truoc_do": len(truoc),
          "ban_30_ngay": km["ban_30"], "ban_30_ngay_truoc_do": km["ban_30_truoc"], "ban_theo_thang": dict(km["theo_thang"]), "cac_phuong": cac if len(cac) > 1 else None,
          "kem_truyen_hinh_pct": _pct(int(gan.play.sum()), len(gan)), "kem_camera_pct": _pct(int(gan.cam.sum()), len(gan)),
          "tra_tung_thang_pct": dict(km["tra_tien"]).get(khach_moi.TRA_TIEN[0][0]), "tu_dang_ky_online_pct": km["dkol_pct"],
          "doi_phan_tram": round((len(gan) - len(truoc)) * 100 / len(truoc)) if len(truoc) >= db.DA_TANG_TOI_THIEU else None}
    if phong:
        ra["phong_di_ban_o_day_180_ngay"] = int(pd.concat([gan, truoc]).phong_code.eq(phong).sum())
    return ra


def _ha_tang_roi(pop: str, hop: pd.DataFrame, nl: dict | None) -> dict:
    h = hop[hop["pop"] == pop] if len(hop) else hop
    hop_pop = [{"ten": c["ten"], "trong": c["trong"], "tong": c["tong"], "pct_trong": c["pct_trong"],
                "cum_hop": c["cum_hop"], "cum_trong": c["cum_trong"]}
               for c in ha_tang.top_hop_pop(pop, hop, top=5)]
    port = {} if h.empty else {"port_tong": int(h.tong.sum()), "port_trong": int(h.trong.sum()), "port_trong_phan_tram": _pct(int(h.trong.sum()), int(h.tong.sum())),
                               "hop_cap_het_cho": int((h.trong <= 0).sum()), "top_hop_con": hop_pop}
    r = hs.roi_kem_muc(pop, hop)
    roi = {} if not r else {"roi_mang_nam_nay": r["tong"], "roi_tren_100_port": r["tren_100"],
                            "ly_do_roi_nhieu_nhat": [f"{gy.ly_do_ngan(nhan)} ({round(pct)}%)" for nhan, _, pct in r["ly_do"][:2]]}
    kt = (nl or {}).get("kt")
    return {**port, **roi, "ky_thuat": {"nhan_xet": nl["nhan"], "ly_do": kt["ly_do"]} if kt else None}


def _dvkh(g: pd.DataFrame) -> dict:
    """Khiếu nại cản việc bán mới. Chỉ gọi cho Ban Giám đốc."""
    yc = hs.yeu_cau_khach(g)
    return {"khieu_nai": yc["khieu_nai"] if yc else None}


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


def _them_phu(o: dict, phu: dict | None) -> None:
    """Tỷ lệ phủ của phường chính và từng phường trong POP (chỉ khi người bấm được xem số DVKH)."""
    for muc in [o, *(o.get("cac_phuong") or [])]:
        pct = ty_le_phu.cua(phu, muc.get("phuong") or "")
        if pct is not None:
            muc["phu_pct"] = pct


def _muc_chung(x: pd.DataFrame, dong: list[dict], den: date) -> dict:
    giua = sorted(r["roi_tren_100_port"] for r in dong if r.get("roi_tren_100_port") is not None)
    return _gon({"so_pop": len(dong), "ban_90_ngay_ca_khu": len(hs.ban_that(hs.khung(x, den)[0])), "roi_tren_100_port_muc_giua": giua[len(giua) // 2] if giua else None})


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
    phu = ty_le_phu.tinh(dv.bang(now.date())) if xem_dvkh else None
    dong = []
    for pop, g in x.groupby("pop"):
        o = _kinh_doanh(g, den, phong)
        lan = hs.lan_di_cua(o["phuong"], now) if o["phuong"] else None
        o.update(_ha_tang_roi(pop, hop, nang_luc.cua(nl_kq, "pop", pop)))
        o["phuong_lan_di_cach_day_ngay"] = ("chưa ghi nhận lần nào" if lan["so_ngay"] is None else lan["so_ngay"]) if lan else None
        o["nhat_ky_phuong"] = nk.get(dv.khoa(o["phuong"])) if o["phuong"] else None
        if xem_dvkh:
            o.update(_dvkh(g))
        _them_phu(o, phu)
        dong.append(_gon({"pop": pop, **o}))
    if not dong:
        return {}, {}
    dong.sort(key=lambda r: -r["ban_90_ngay"])
    for r in dong:
        r["hang_theo_ban"] = 1 + sum(1 for k in dong if k["ban_90_ngay"] > r["ban_90_ngay"])
    phong_di = {"ten": db.ten_phong().get(phong, phong), "so_nguoi_dang_ban": len(dd.nguoi_dang_ban(tat, phong, den))} if phong else None
    try:
        tri_nho_pop.tu_hoc_tu_nhat_ky(den, gio_viet_nam())
    except Exception:
        pass
    kn = tri_nho_pop.tom_tat_cho_ai(toi_da=10)
    chung = {**_muc_chung(x, dong, den), **({"phu_chung_pct": phu["chung"]} if any("phu_pct" in r for r in dong) else {})}
    du_lieu = _gon({"khu": KHU[khu], "so_toi_ngay": f"{den:%d/%m/%Y}", "phong_di": phong_di, "muc_chung_ca_khu": chung, "kinh_nghiem": kn, "pop": dong})
    dem = {"hop_dong": len(x), "pop": len(dong), "den": f"{den:%d/%m/%Y}", "pop_co_port": sum(1 for r in dong if "port_tong" in r),
           "pop_co_roi": sum(1 for r in dong if "roi_mang_nam_nay" in r), "pop_co_phu": sum(1 for r in dong if "phu_pct" in r), "nhat_ky": so_buoi, "dvkh": xem_dvkh}
    return du_lieu, dem


# ------------------------------------------------------------------ soát bài AI
def _hoa(c: str) -> str:
    return c[:1].upper() + c[1:]


def _loc(chu, bang: list, dai: int, ke_hoach: bool = False) -> tuple[str, int]:
    """(các câu đúng số, số câu đã bỏ)."""
    cau = [_hoa(c) for c in re.split(r"(?<=[.!?])\s+", ai.cat(chu, dai)) if c]
    giu = [c for c in cau if ai.dung(c, bang, ke_hoach)]
    return " ".join(giu), len(cau) - len(giu)


def _so_the(r: dict, phu_chung: float | None = None) -> dict:
    """Số hiện trên thẻ: máy đọc từ dữ liệu, không lấy từ chữ của AI."""
    so = {k: r.get(k) for k in ("phuong", "ban_90_ngay", "doi_phan_tram", "roi_mang_nam_nay", "port_trong", "port_tong", "phong_di_ban_o_day_180_ngay", "phu_pct", "top_hop_con")}
    return {**so, "phu_chung_pct": phu_chung}


def _muc(ds, ten: str) -> list[dict]:
    x = ds.get(ten) if isinstance(ds, dict) else None
    return [m for m in x if isinstance(m, dict)] if isinstance(x, list) else []


def _mot(pop: str, m: dict, dong: dict, bang: list, phu_chung: float | None) -> tuple[dict, int]:
    """(bài của một POP sau khi soát, số câu đã bỏ)."""
    tieu, a = _loc(m.get("tieu_de"), bang, 120)
    cau = [_hoa(ai.cat(x, 200)) for x in ai.mang(m.get("diem")) if isinstance(x, str)]
    diem = [c for c in cau if ai.dung(c, bang)][:3]
    viec, b = _loc(m.get("viec"), bang, 240, ke_hoach=True)
    luu_y, c = _loc(m.get("luu_y"), bang, 240)
    vi, d = _loc(m.get("vi_sao"), bang, 240)
    bo = a + b + c + d + sum(not ai.dung(x, bang) for x in cau)
    return {"pop": pop, "tieu_de": tieu, "diem": diem, "viec": viec, "luu_y": luu_y, "vi_sao": vi, "so": _so_the(dong, phu_chung)}, bo


def kiem_chon(j: dict | None, du_lieu: dict) -> dict | None:
    """Giữ POP có thật, bỏ câu sai số. None khi không còn POP nào dùng được."""
    dong = {r["pop"]: r for r in du_lieu.get("pop", [])}
    chung = [du_lieu.get("muc_chung_ca_khu"), du_lieu.get("phong_di"), du_lieu.get("kinh_nghiem"), KHUNG]
    chon, bo_qua, bo, co = [], [], 0, set()
    for nhom, ra in (("chon", chon), ("bo_qua", bo_qua)):
        for m in _muc(j, nhom):
            pop = str(m.get("pop") or "").strip().upper()
            if pop not in dong or pop in co or len(ra) >= SO_CHON:
                continue
            bai, n = _mot(pop, m, dong[pop], ai.bang_so([dong[pop], *chung]), (du_lieu.get("muc_chung_ca_khu") or {}).get("phu_chung_pct"))
            bo += n
            co.add(pop)
            ra.append(bai)
    if not chon:
        return None
    bang = ai.bang_so([*(dong[p] for p in co), *chung])
    tom, a = _loc(j.get("tom_tat"), bang, 600)
    them, b = _loc(j.get("nen_ghi_them"), bang, 240)
    return {"tom_tat": tom, "chon": chon, "bo_qua": [m for m in bo_qua if m["vi_sao"]], "nen_ghi_them": them, "bo": bo + a + b, "so_pop": len(dong)}


def chon(du_lieu: dict, user) -> dict:
    """Gọi AI chọn POP (cùng một bộ số thì dùng lại bài đã viết). Trả như `ai_pop.hoi_ai`."""
    khoa = ai.khoa_nho("chon_pop", tri_nho_pop.chu_ky_nho(), json.dumps(du_lieu, ensure_ascii=False, sort_keys=True, default=str))
    return ai.hoi_ai(user, khoa, HE_THONG, cho_ai(du_lieu), lambda j, _bang: kiem_chon(j, du_lieu), han=HAN_GIAY, toi_da=14000)
