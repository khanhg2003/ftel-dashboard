"""Nhật ký thị trường (CEO chốt 08/12/2026): sau buổi đi, trưởng phòng tổng hợp lại cho TỪNG KHU, làm kho dữ liệu cho việc đề xuất cách bán sau này.

- Ghi: trưởng phòng cho phòng mình, Ban Giám đốc cho mọi phòng. Đọc: mọi người vào được mục này xem nhật ký của MỌI phòng. Kiểm ở đây (máy chủ).
- Khu đã đăng ký thì phòng, ngày, phường lấy từ database, không tin trình duyệt. Đi không đăng ký vẫn ghi được ("nhật ký ngoài lịch").
- "Lưu nháp" nhận ô còn trống; "Hoàn tất" chỉ bắt buộc hộ gặp được, khách quan tâm và thị phần khi có gặp được hộ nào (CEO 10/12/2026: nhập thật ít để người ta chịu nhập;
  số hợp đồng bán đã có trong file, các ô còn lại ghi thêm được nhưng không bắt buộc).
- Không lưu tên hay số điện thoại khách: chuỗi số dài trong ô chữ bị che (`diem.sach_ghi_chu`).
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta

from sqlalchemy import select

from app.db import session_scope
from app.thi_truong import buoi as bm
from app.thi_truong import cai_dat, danh_muc, quyen
from app.thi_truong import nhat_ky_mau as mau
from app.thi_truong.diem import sach_ghi_chu
from app.thi_truong.models import TtBuoi, TtDiem, TtKhu, TtNhatKy, TtThanhVien, dam_bao_bang

SO_NGAY_CHO = 30            # khu của buổi cũ hơn chừng này không còn nhắc ghi
NGOAI_LICH_TOI_DA = 60      # nhật ký ngoài lịch lùi tối đa (ngày)
SO_LON_NHAT = 5000
COT_SO = (*mau.KET_QUA, *mau.NHA_MANG)


class LoiNhatKy(ValueError):
    """Lỗi hiện thẳng cho người dùng; `buoc` = bước của form cần sửa (1 đến 4)."""

    def __init__(self, chu: str, buoc: int = 1):
        super().__init__(chu)
        self.buoc = buoc


def _so(v, nhan: str, buoc: int, toi_da: int = SO_LON_NHAT) -> int | None:
    chu = str("" if v is None else v).strip().replace(".", "").replace(",", "")
    if not chu:
        return None
    if not chu.isdigit() or int(chu) > toi_da:
        raise LoiNhatKy(f"Ô “{nhan}” cần là một số từ 0 đến {toi_da}.", buoc)
    return int(chu)


def _chon(tho: dict) -> dict:
    """Chỉ giữ mã có trong danh mục; ô không chọn gì thì bỏ."""
    ra = {}
    for khoa, (_, ds) in mau.CHON.items():
        v = [x for x in dict.fromkeys(tho.get(khoa) or []) if x in ds]
        if v:
            ra[khoa] = v
    return ra


def _gia(dong: list[dict]) -> list[dict]:
    """Dòng giá đối thủ: bỏ dòng trống; dòng có số mà chưa chọn nhà mạng thì nhắc."""
    ra = []
    for i, d in enumerate(dong[: mau.SO_DONG_GIA]):
        so = {k: _so(d.get(k), nhan, 2, toi_da) for k, (nhan, toi_da) in mau.O_GIA.items()}
        qua = sach_ghi_chu(d.get("qua"), 120)
        if not qua and all(v is None for v in so.values()):
            continue
        if d.get("mang") not in mau.DOI_THU:
            raise LoiNhatKy(f"Dòng giá thứ {i + 1} chưa chọn nhà mạng.", 2)
        ra.append({"mang": d["mang"], **{k: v for k, v in so.items() if v is not None}, **({"qua": qua} if qua else {})})
    return ra


def _het_han(tho: dict, ngay: date) -> dict:
    hop_le = {*cac_thang_toi(ngay), "chua_ro"}
    ra = {k: _so(v, "Số hộ hết hạn", 3) for k, v in (tho or {}).items() if k in hop_le}
    return {k: v for k, v in ra.items() if v}


def cac_thang_toi(ngay: date, so: int = 12) -> list[str]:
    """`so` tháng kể từ tháng của `ngay`, dạng "2027-01"."""
    dau = ngay.year * 12 + ngay.month - 1
    return [f"{(dau + i) // 12}-{(dau + i) % 12 + 1:02d}" for i in range(so)]


def _kiem_logic(cot: dict) -> None:
    thu_tu = (("ho_gap", "ho_ghe"), ("ho_tu_van", "ho_gap"), ("ky_nong", "ho_tu_van"))
    for nho_, lon in thu_tu:
        if cot[nho_] is not None and cot[lon] is not None and cot[nho_] > cot[lon]:
            raise LoiNhatKy(f"“{mau.KET_QUA[nho_][0]}” ({cot[nho_]}) không thể nhiều hơn “{mau.KET_QUA[lon][0]}” ({cot[lon]}).", 1)
    da_hoi = sum(cot[k] or 0 for k in mau.NHA_MANG)
    if cot["ho_gap"] is not None and da_hoi > cot["ho_gap"]:
        raise LoiNhatKy(f"Thị phần đang cộng thành {da_hoi} hộ, nhiều hơn số hộ gặp được ({cot['ho_gap']}).", 2)


def _kiem_hoan_tat(cot: dict) -> None:
    thieu = [mau.KET_QUA[k][0] for k in mau.BAT_BUOC if cot[k] is None]
    if thieu:
        raise LoiNhatKy(f"Còn thiếu: {', '.join(thieu)}. Không có thì ghi số 0.", 1)
    if cot["ho_gap"] and not sum(cot[k] or 0 for k in mau.NHA_MANG):
        raise LoiNhatKy("Chưa ghi hộ nào đang dùng mạng gì (phần Thị phần).", 2)


def chuan(tho: dict, ngay: date, hoan_tat: bool) -> tuple[dict, dict]:
    """Dữ liệu form -> (giá trị các cột, phần JSON). Hàm thuần."""
    so = tho.get("so") or {}
    cot = {k: _so(so.get(k), mau.KET_QUA[k][0] if k in mau.KET_QUA else mau.NHA_MANG[k], 1 if k in mau.KET_QUA else 2) for k in COT_SO}
    chon = tho.get("chon") or {}
    tiep_can = chon.get("tiep_can") if chon.get("tiep_can") in mau.TIEP_CAN else ""
    _kiem_logic(cot)
    if hoan_tat:
        _kiem_hoan_tat(cot)
    them: dict = _chon(chon)
    for khoa, (_, _, dai) in mau.CHU.items():
        v = sach_ghi_chu((tho.get("chu") or {}).get(khoa), dai)
        if v:
            them[khoa] = v
    for khoa, nhan in mau.QUAN_TAM.items():
        v = _so(so.get(khoa), nhan, 3)
        if v:
            them[khoa] = v
    if chon.get("quay_lai") in mau.QUAY_LAI:
        them["quay_lai"] = chon["quay_lai"]
    if chon.get("quay_lai_thang") in cac_thang_toi(ngay):
        them["quay_lai_thang"] = chon["quay_lai_thang"]
    gia, het_han = _gia(tho.get("gia") or []), _het_han(tho.get("thang"), ngay)
    if gia:
        them["gia"] = gia
    if het_han:
        them["het_han"] = het_han
    return {**cot, "tiep_can": tiep_can}, them


# ------------------------------------------------------------------ đọc
def _ra_dict(r: TtNhatKy) -> dict:
    cot = ("id", "ngay", "phong_code", "phuong", "khu_ten", "buoi_id", "khu_id", "trang_thai", "tiep_can", "tao_boi", "tao_luc", "sua_boi", "sua_luc", *COT_SO)
    try:
        them = json.loads(r.du_lieu or "{}")
    except ValueError:
        them = {}
    return {**{c: getattr(r, c) for c in cot}, "them": them}


def ds(tu: date | None = None, trang_thai: tuple = ("xong",)) -> list[dict]:
    """Nhật ký của mọi phòng, mới nhất trước."""
    dam_bao_bang()
    dk = [TtNhatKy.trang_thai.in_(trang_thai)]
    if tu:
        dk.append(TtNhatKy.ngay >= tu)
    with session_scope() as s:
        return [_ra_dict(r) for r in s.execute(select(TtNhatKy).where(*dk).order_by(TtNhatKy.ngay.desc(), TtNhatKy.id.desc())).scalars()]


def mot(nk_id: int) -> dict | None:
    dam_bao_bang()
    with session_scope() as s:
        r = s.get(TtNhatKy, int(nk_id))
        return _ra_dict(r) if r else None


def duoc_sua(user, phong: str) -> bool:
    return phong in quyen.phong_cua(user) and (quyen.la_bgd(user) or cai_dat.doc()["mo"])


def can_ghi(user, now: datetime) -> list[dict]:
    """Khu cần ghi của phòng mình."""
    return chua_ghi(set(quyen.phong_cua(user)), now)


def chua_ghi(cac_phong: set[str], now: datetime) -> list[dict]:
    """Khu đã đăng ký (tới hôm nay, trong `SO_NGAY_CHO` ngày) của các phòng mà chưa có nhật ký hoàn tất. Khu bị từ chối không tính."""
    if not cac_phong:
        return []
    nay = now.date()
    buoi = [b for b in bm.ds_buoi(nay - timedelta(days=SO_NGAY_CHO), nay, now) if b["phong"] in cac_phong]
    co = {x["khu_id"]: x for x in ds(nay - timedelta(days=SO_NGAY_CHO), ("nhap", "xong", "khong_di")) if x["khu_id"]}
    ra = []
    for b in sorted(buoi, key=lambda b: (b["ngay"], b["id"]), reverse=True):
        for k in b["khu"]:
            nk = co.get(k["id"])
            if k["hieu_luc"] == "tu_choi" or (nk and nk["trang_thai"] != "nhap"):
                continue
            ra.append({"khu_id": k["id"], "nk_id": nk["id"] if nk else None, "ngay": b["ngay"], "phong": b["phong"], "khu_ten": k["ten"], "phuong": k["phuong"],
                       "so_sale": len(b["thanh_vien"]), "so_diem": b["so_diem"]})
    return ra


def tu_dong(buoi_id: int | None) -> dict:
    """Số app đã có về buổi đó (cả buổi): số sale, điểm tính, số lần bấm "Gặp khách" / "Khách tiềm năng", giờ đầu và cuối."""
    if not buoi_id:
        return {}
    dam_bao_bang()
    with session_scope() as s:
        diem = [(d.hanh_dong or "", d.luc) for d in s.execute(select(TtDiem).where(TtDiem.buoi_id == int(buoi_id), TtDiem.hop_le.is_(True)).order_by(TtDiem.luc)).scalars()]
        nguoi = s.execute(select(TtThanhVien.id).where(TtThanhVien.buoi_id == int(buoi_id))).scalars().all()
    dem = lambda k: sum(1 for h, _ in diem if k in h.split(","))                                              # noqa: E731
    return {"so_sale": len(nguoi), "so_diem": len(diem), "gap_khach": dem("gap_khach"), "tiem_nang": dem("tiem_nang"),
            "gio_dau": f"{diem[0][1]:%H:%M}" if diem else "", "gio_cuoi": f"{diem[-1][1]:%H:%M}" if diem else ""}


def ngu_canh(user, nk_id: int | None = None, khu_id: int | None = None, now: datetime | None = None) -> dict:
    """Thông tin cố định của một nhật ký để dựng form: {nk_id, khu_id, buoi_id, ngay, phong, phuong, khu_ten, cu (nhật ký đã lưu hoặc None), sua (được sửa không)}."""
    dam_bao_bang()
    with session_scope() as s:
        r = s.get(TtNhatKy, int(nk_id)) if nk_id else None
        if r is None and khu_id:
            r = s.execute(select(TtNhatKy).where(TtNhatKy.khu_id == int(khu_id))).scalar_one_or_none()
        cu = _ra_dict(r) if r else None
        goc = None
        if cu is None and khu_id:
            k = s.get(TtKhu, int(khu_id))
            b = s.get(TtBuoi, k.buoi_id) if k else None
            if k is None or b is None or b.huy_luc is not None or k.trang_thai == "tu_choi" or b.ngay > (now or datetime.now()).date():
                raise LoiNhatKy("Khu này không ghi nhật ký được (đã huỷ, bị từ chối hoặc chưa tới ngày đi).")
            goc = {"khu_id": k.id, "buoi_id": b.id, "ngay": b.ngay, "phong": b.phong_code, "phuong": k.phuong, "khu_ten": k.ten}
    if cu is not None:
        goc = {"khu_id": cu["khu_id"], "buoi_id": cu["buoi_id"], "ngay": cu["ngay"], "phong": cu["phong_code"], "phuong": cu["phuong"], "khu_ten": cu["khu_ten"]}
    if goc is None:
        raise LoiNhatKy("Không tìm thấy nhật ký này.")
    return {**goc, "nk_id": cu["id"] if cu else None, "cu": cu, "sua": duoc_sua(user, goc["phong"])}


def _goc_ngoai_lich(user, goc: dict, now: datetime) -> dict:
    phong, khu_ten = goc.get("phong"), " ".join(str(goc.get("khu_ten") or "").split())[:120]
    try:
        ngay = date.fromisoformat(str(goc.get("ngay"))[:10])
    except ValueError:
        raise LoiNhatKy("Chưa chọn ngày đi.") from None
    if not phong:
        raise LoiNhatKy("Chưa chọn phòng.")
    if not duoc_sua(user, phong):
        raise LoiNhatKy("Tài khoản này không ghi được cho phòng đó.")
    if ngay > now.date() or ngay < now.date() - timedelta(days=NGOAI_LICH_TOI_DA):
        raise LoiNhatKy(f"Ngày đi phải từ {NGOAI_LICH_TOI_DA} ngày trước tới hôm nay.")
    if goc.get("phuong") not in {p["gia_tri"] for p in danh_muc.ds_phuong()}:
        raise LoiNhatKy("Chưa chọn phường / xã.")
    if not khu_ten:
        raise LoiNhatKy("Điền tên khu (tuyến đường, cụm tổ, chung cư).")
    return {"khu_id": None, "buoi_id": None, "ngay": ngay, "phong": phong, "phuong": goc["phuong"], "khu_ten": khu_ten, "nk_id": None}


# ------------------------------------------------------------------ ghi
def _ghi(user, g: dict, cot: dict, them: dict, trang_thai: str, now: datetime) -> int:
    with session_scope() as s:
        r = s.get(TtNhatKy, g["nk_id"]) if g.get("nk_id") else None
        if r is None and g.get("khu_id"):
            r = s.execute(select(TtNhatKy).where(TtNhatKy.khu_id == g["khu_id"])).scalar_one_or_none()
        if r is None:
            r = TtNhatKy(ngay=g["ngay"], phong_code=g["phong"], phuong=g["phuong"], khu_ten=g["khu_ten"], buoi_id=g["buoi_id"], khu_id=g["khu_id"], tao_boi=user.username, tao_luc=now)
            s.add(r)
        for k, v in cot.items():
            setattr(r, k, v)
        r.du_lieu, r.trang_thai, r.sua_boi, r.sua_luc = json.dumps(them, ensure_ascii=False), trang_thai, user.username, now
        s.flush()
        bm._nhat_ky(s, user.username, "di_thi_truong_nhat_ky", f"{r.phong_code} {r.ngay:%d/%m} {r.khu_ten} ({trang_thai})")
        return r.id


def luu(user, goc: dict, tho: dict, hoan_tat: bool, now: datetime) -> int:
    """Lưu một nhật ký. `goc` = {"nk_id"} | {"khu_id"} | {"phong", "ngay", "phuong", "khu_ten"} (ngoài lịch). Trả mã nhật ký."""
    if goc.get("nk_id") or goc.get("khu_id"):
        g = ngu_canh(user, goc.get("nk_id"), goc.get("khu_id"), now)
        if not g["sua"]:
            raise LoiNhatKy("Tài khoản này chỉ xem được nhật ký của phòng đó.")
    else:
        g = _goc_ngoai_lich(user, goc, now)
    da_xong = bool((g.get("cu") or {}).get("trang_thai") == "xong")
    cot, them = chuan(tho, g["ngay"], hoan_tat or da_xong)          # đã hoàn tất rồi thì sửa vẫn phải đủ
    return _ghi(user, g, cot, them, "xong" if hoan_tat or da_xong else "nhap", now)


def khong_di(user, khu_id: int, now: datetime) -> None:
    """Đánh dấu khu đã đăng ký nhưng không đi, để hết nhắc."""
    g = ngu_canh(user, khu_id=khu_id, now=now)
    if not g["sua"]:
        raise LoiNhatKy("Tài khoản này không ghi được cho phòng đó.")
    if (g["cu"] or {}).get("trang_thai") == "xong":
        raise LoiNhatKy("Khu này đã có nhật ký hoàn tất.")
    _ghi(user, g, {}, (g["cu"] or {}).get("them", {}), "khong_di", now)
