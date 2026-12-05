"""Luật chống đi trùng: ô nào "đã đi", ai đang giữ, và màu của một ô đối với phòng đang đăng ký.

- "Đã đi" tính từ ĐIỂM GHI THẬT, không từ đăng ký: một buổi có từ `diem_toi_thieu` lượt hợp lệ trong một ô.
- Màu theo PHÒNG KHÁC: đỏ = đang giữ (ngày định đi hoặc những ngày tới) hoặc đã đi cách không quá `ngay_do` ngày (chung cư `ngay_do_chung_cu`); vàng = đã đi cách tới `ngay_vang` ngày; còn lại xanh.
- Chính phòng mình đã đi trong mốc đỏ: chỉ nhắc. Cùng một chiến dịch chi nhánh thì không tính trùng nhau.
- Chung cư là một toà (hai chỗ chấm cách <= 80 m là cùng một toà), không khoá cả ô chứa nó.
- Điểm ghi trong `ban_kinh_chung_cu` mét quanh chỗ chấm của chung cư trong buổi là điểm của toà đó, dù rơi sang ô bên cạnh (CEO duyệt 05/12/2026). Điểm đó không tính cho ô lưới, trừ khi ô thuộc khu chọn ô của chính buổi.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import func, select

from app.db import session_scope
from app.thi_truong import cai_dat, o_luoi
from app.thi_truong.models import TtBuoi, TtDiem, TtKhu, TtO, dam_bao_bang

DANG_GIU = ("giu", "cho_duyet")
GIU_TOI_THIEU_GIO = 2


def _khu_theo_buoi(s, buoi_ids: list[int]) -> dict[int, list[dict]]:
    """{buoi_id: [{id, ten, phuong, loai, lat, lon, trang_thai, o: set}]}"""
    if not buoi_ids:
        return {}
    khu = s.execute(select(TtKhu).where(TtKhu.buoi_id.in_(buoi_ids))).scalars().all()
    o_cua_khu: dict[int, set] = {}
    for r in s.execute(select(TtO).where(TtO.khu_id.in_([k.id for k in khu]))).scalars():
        o_cua_khu.setdefault(r.khu_id, set()).add(r.o)
    ra: dict[int, list[dict]] = {}
    for k in khu:
        ra.setdefault(k.buoi_id, []).append({"id": k.id, "ten": k.ten, "phuong": k.phuong, "loai": k.loai, "lat": k.lat, "lon": k.lon,
                                             "trang_thai": k.trang_thai, "ly_do": k.ly_do, "o": o_cua_khu.get(k.id, set())})
    return ra


def toa_cua_diem(khus: list[dict], o: str, lat: float | None, lon: float | None, ban_kinh: float) -> dict | None:
    """Chung cư (trong các khu của một buổi) mà điểm ghi thuộc về: toà gần nhất trong bán kính. Điểm đã xoá toạ độ (quá 6 tháng) thì theo ô chứa toà."""
    cc = [k for k in khus if k["loai"] == "chung_cu"]
    if lat is None or lon is None:
        return next((k for k in cc if o in k["o"]), None)
    gan = [(o_luoi.khoang_cach_m(lat, lon, k["lat"], k["lon"]), i) for i, k in enumerate(cc)]
    cach, i = min(gan, default=(None, None))
    return cc[i] if cach is not None and cach <= ban_kinh else None


def dem_diem(s, khu: dict[int, list[dict]], buoi_ids: list[int], ban_kinh: float) -> dict[int, dict]:
    """Điểm hợp lệ của từng buổi: {buoi_id: {"tong": số điểm, "o": {ô: số}, "cc": {khu_id: số}}}. Chỉ buổi có chung cư mới phải đọc toạ độ từng điểm."""
    ra = {i: {"tong": 0, "o": {}, "cc": {}} for i in buoi_ids}
    co_cc = {i for i in buoi_ids if any(k["loai"] == "chung_cu" for k in khu.get(i, []))}
    thuong = [i for i in buoi_ids if i not in co_cc]
    if thuong:
        q = select(TtDiem.buoi_id, TtDiem.o, func.count()).where(TtDiem.buoi_id.in_(thuong), TtDiem.hop_le.is_(True)).group_by(TtDiem.buoi_id, TtDiem.o)
        for buoi_id, o, n in s.execute(q):
            ra[buoi_id]["o"][o] = n
            ra[buoi_id]["tong"] += n
    if co_cc:
        for r in s.execute(select(TtDiem.buoi_id, TtDiem.o, TtDiem.lat, TtDiem.lon).where(TtDiem.buoi_id.in_(sorted(co_cc)), TtDiem.hop_le.is_(True))):
            d, cua_buoi = ra[r.buoi_id], khu[r.buoi_id]
            d["tong"] += 1
            toa = toa_cua_diem(cua_buoi, r.o, r.lat, r.lon, ban_kinh)
            if toa is not None:
                d["cc"][toa["id"]] = d["cc"].get(toa["id"], 0) + 1
            if toa is None or any(k["loai"] != "chung_cu" and r.o in k["o"] for k in cua_buoi):
                d["o"][r.o] = d["o"].get(r.o, 0) + 1
    return ra


def diem_cua_khu(khu: dict, dem: dict) -> list[int]:
    """Số điểm của từng đơn vị trong khu: khu chọn ô thì mỗi ô một số, chung cư thì một số cho cả toà."""
    if khu["loai"] == "chung_cu":
        return [dem["cc"].get(khu["id"], 0)]
    return [dem["o"].get(o, 0) for o in khu["o"]]


def _lan_cua_buoi(b, khus: list[dict], dem: dict, toi_thieu: int) -> list[dict]:
    """Các ô và toà nhà mà một buổi đã đi thật."""
    goc = {"buoi_id": b.id, "ngay": b.ngay, "phong": b.phong_code, "chien_dich": b.chien_dich or "", "lat": None, "lon": None}
    ra = []
    for o, n in dem["o"].items():
        if n < toi_thieu:
            continue
        trong = sorted((k for k in khus if o in k["o"]), key=lambda k: k["loai"] == "chung_cu")       # khu chọn ô đứng trước
        ten = trong[0]["ten"] if trong and trong[0]["loai"] != "chung_cu" else ""
        ra.append({**goc, "loai": "o", "o": o, "ten": ten, "phuong": trong[0]["phuong"] if trong else ""})
    for k in khus:
        if k["loai"] == "chung_cu" and dem["cc"].get(k["id"], 0) >= toi_thieu:
            ra.append({**goc, "loai": "cc", "o": next(iter(k["o"])), "lat": k["lat"], "lon": k["lon"], "ten": k["ten"], "phuong": k["phuong"]})
    return ra


def lan_di(tu: date, den: date, ch: dict | None = None) -> list[dict]:
    """Các lần ĐÃ ĐI thật trong [tu, den]: {buoi_id, ngay, phong, chien_dich, loai: "o"|"cc", o, lat, lon, ten, phuong}. Ô ngoài khu đã đăng ký thì ten, phuong rỗng."""
    dam_bao_bang()
    ch = ch or cai_dat.doc()
    with session_scope() as s:
        co_diem = select(TtDiem.buoi_id).where(TtDiem.hop_le.is_(True), TtDiem.ngay >= tu, TtDiem.ngay <= den)
        buoi = s.execute(select(TtBuoi.id, TtBuoi.ngay, TtBuoi.phong_code, TtBuoi.chien_dich).where(TtBuoi.id.in_(co_diem)).order_by(TtBuoi.id)).all()
        ids = [b.id for b in buoi]
        khu = _khu_theo_buoi(s, ids)
        dem = dem_diem(s, khu, ids, ch["ban_kinh_chung_cu"])
    return [v for b in buoi for v in _lan_cua_buoi(b, khu.get(b.id, []), dem[b.id], ch["diem_toi_thieu"])]


def da_tu_nha(ngay_buoi: date, co_diem: bool, now: datetime, ch: dict, tao_luc: datetime | None = None) -> bool:
    """Khu giữ mà tới giờ tự nhả của ngày đi vẫn chưa có điểm nào thì không còn giữ chỗ. Buổi được tạo muộn (BGĐ tạo sau giờ đó) được giữ ít nhất `GIU_TOI_THIEU_GIO` giờ."""
    if co_diem:
        return False
    han = datetime.combine(ngay_buoi, datetime.min.time()) + timedelta(hours=ch["gio_tu_nha"])
    if tao_luc is not None:
        han = max(han, tao_luc + timedelta(hours=GIU_TOI_THIEU_GIO))
    return now >= han


def dang_giu(tu: date, den: date, now: datetime, ch: dict) -> list[dict]:
    """Các khu đang giữ chỗ (kể cả chờ duyệt) của buổi trong [tu, den]."""
    dam_bao_bang()
    with session_scope() as s:
        buoi = s.execute(select(TtBuoi).where(TtBuoi.ngay >= tu, TtBuoi.ngay <= den, TtBuoi.huy_luc.is_(None))).scalars().all()
        ids = [b.id for b in buoi]
        khu = _khu_theo_buoi(s, ids)
        dem = dem_diem(s, khu, ids, ch["ban_kinh_chung_cu"])
    ra = []
    for b in buoi:
        for k in khu.get(b.id, []):
            if k["trang_thai"] not in DANG_GIU or da_tu_nha(b.ngay, any(diem_cua_khu(k, dem[b.id])), now, ch, b.tao_luc):
                continue
            ra.append({**k, "buoi_id": b.id, "ngay": b.ngay, "phong": b.phong_code, "chien_dich": b.chien_dich or ""})
    return ra


def cung_don_vi(a: dict, b: dict) -> bool:
    """Hai đơn vị (ô lưới hoặc toà chung cư) có phải cùng một chỗ."""
    if a["loai"] != b["loai"]:
        return False
    if a["loai"] == "o":
        return a["o"] == b["o"]
    return o_luoi.khoang_cach_m(a["lat"], a["lon"], b["lat"], b["lon"]) <= cai_dat.BAN_KINH_CHUNG_CU_M


def don_vi_cua_khu(khu: dict) -> list[dict]:
    if khu["loai"] == "chung_cu":
        return [{"loai": "cc", "o": next(iter(khu["o"])), "lat": khu["lat"], "lon": khu["lon"], "ten": khu["ten"]}]
    return [{"loai": "o", "o": o, "lat": None, "lon": None, "ten": khu["ten"]} for o in sorted(khu["o"])]


class BoiCanh:
    """Dữ liệu cần để chấm màu, đọc MỘT lần cho cả lượt (không hỏi database trong vòng lặp từng ô)."""

    def __init__(self, ngay: date, now: datetime, ch: dict | None = None):
        self.ch = ch or cai_dat.doc()
        self.ngay, self.now = ngay, now
        xa = max(self.ch["ngay_vang"], self.ch["ngay_do_chung_cu"], self.ch["ngay_do"])
        self.lan = lan_di(ngay - timedelta(days=xa), ngay, self.ch)
        self.giu = dang_giu(ngay, ngay + timedelta(days=self.ch["dang_ky_truoc_ngay"]), now, self.ch)
        self.giu_dv = [(g, d) for g in self.giu for d in don_vi_cua_khu(g) if g["o"]]

    def cham(self, dv: dict, phong: str, chien_dich: str = "") -> dict:
        """Màu của một đơn vị đối với `phong`: {mau: do|vang|xanh, ly_do, nhac}."""
        def khac(x):
            return x["phong"] != phong and not (chien_dich and x["chien_dich"] == chien_dich)
        moc_do = self.ch["ngay_do_chung_cu"] if dv["loai"] == "cc" else self.ch["ngay_do"]
        nhac = ""
        giu = [g for g, d in self.giu_dv if khac(g) and cung_don_vi(dv, d)]
        da = sorted((v for v in self.lan if cung_don_vi(dv, v)), key=lambda v: v["ngay"], reverse=True)
        cua_minh = [v for v in da if v["phong"] == phong and (self.ngay - v["ngay"]).days <= moc_do]
        if cua_minh:
            nhac = f"Phòng mình đã đi ngày {cua_minh[0]['ngay']:%d/%m}"
        if giu:
            g = min(giu, key=lambda x: x["ngay"])
            return {"mau": "do", "ly_do": f"{g['phong']} đang giữ cho ngày {g['ngay']:%d/%m}", "nhac": nhac}
        nguoi_khac = [v for v in da if khac(v)]
        if nguoi_khac:
            v = nguoi_khac[0]
            cach = (self.ngay - v["ngay"]).days
            ly_do = f"{v['phong']} đi ngày {v['ngay']:%d/%m} (cách {cach} ngày)"
            if cach <= moc_do:
                return {"mau": "do", "ly_do": ly_do, "nhac": nhac}
            if cach <= self.ch["ngay_vang"]:
                return {"mau": "vang", "ly_do": ly_do, "nhac": nhac}
        return {"mau": "xanh", "ly_do": "", "nhac": nhac}

    def ban_do(self, phong: str, chien_dich: str = "") -> list[dict]:
        """Mọi đơn vị cần tô trên bản đồ khi `phong` chọn khu: đỏ / vàng của phòng khác và "minh" (phòng mình đã đi trong mốc đỏ)."""
        ds: list[dict] = []
        for dv in [*self.lan, *(d for _, d in self.giu_dv)]:
            if any(cung_don_vi(dv, x) for x in ds):
                continue
            ds.append({k: dv[k] for k in ("loai", "o", "lat", "lon", "ten")})
        ra = []
        for dv in ds:
            kq = self.cham(dv, phong, chien_dich)
            if kq["mau"] != "xanh":
                ra.append({**dv, "mau": kq["mau"], "nhan": kq["ly_do"]})
            elif kq["nhac"]:
                ra.append({**dv, "mau": "minh", "nhan": kq["nhac"]})
        return ra
