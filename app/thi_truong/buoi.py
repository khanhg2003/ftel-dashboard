"""Đăng ký, huỷ, duyệt buổi đi thị trường. Mọi kiểm tra quyền và luật nằm Ở ĐÂY (máy chủ), giao diện chỉ hiển thị.
Một khoá trong tiến trình bao "chấm màu rồi ghi" để hai trưởng phòng bấm cùng lúc không cùng giữ một ô (app chạy một tiến trình)."""
from __future__ import annotations

import threading
from datetime import date, datetime, timedelta

from sqlalchemy import func, select

from app.db import session_scope
from app.models import AuditLog
from app.thi_truong import cai_dat, danh_muc, luat, o_luoi, quyen
from app.thi_truong.models import TtBuoi, TtDiem, TtKhu, TtO, TtThanhVien, dam_bao_bang

_khoa = threading.Lock()
TOI_DA_THANH_VIEN = 40


class LoiDangKy(ValueError):
    """Lỗi hiện thẳng cho người dùng (câu tiếng Việt)."""


def _nhat_ky(s, nguoi: str, viec: str, chi_tiet: str) -> None:
    s.add(AuditLog(username=nguoi, action=viec, detail=chi_tiet[:200]))


def chuan_khu(khus: list[dict], ch: dict, chien_dich: str) -> list[dict]:
    """Kiểm và chuẩn hoá danh sách khu gửi từ trình duyệt."""
    phuong_hop_le = {p["gia_tri"] for p in danh_muc.ds_phuong()}
    if not khus:
        raise LoiDangKy("Chưa có khu nào. Chọn ô trên bản đồ rồi bấm “Thêm khu vào buổi”.")
    if not chien_dich and len(khus) > ch["khu_toi_da"]:
        raise LoiDangKy(f"Mỗi đội một buổi tối đa {ch['khu_toi_da']} khu.")
    ra, da_co, da_cc = [], set(), []
    for k in khus:
        ten = " ".join(str(k.get("ten") or "").split())[:120]
        loai = k.get("loai") if k.get("loai") in ("khu", "chung_cu") else "khu"
        if not ten:
            raise LoiDangKy("Mỗi khu cần một tên (tuyến đường, cụm tổ hoặc tên chung cư).")
        if k.get("phuong") not in phuong_hop_le:
            raise LoiDangKy(f"Khu “{ten}” chưa chọn phường.")
        if loai == "chung_cu":
            try:
                lat, lon = float(k["lat"]), float(k["lon"])
            except (KeyError, TypeError, ValueError):
                raise LoiDangKy(f"Chung cư “{ten}” chưa được chấm vị trí trên bản đồ.") from None
            if not o_luoi.trong_khung(lat, lon):
                raise LoiDangKy("Vị trí nằm ngoài khu vực Đà Nẵng.")
            if any(o_luoi.khoang_cach_m(lat, lon, a, b) <= cai_dat.BAN_KINH_CHUNG_CU_M for a, b in da_cc):
                raise LoiDangKy(f"Chung cư “{ten}” trùng vị trí với một khu khác trong cùng buổi.")
            da_cc.append((lat, lon))
            ra.append({"ten": ten, "phuong": k["phuong"], "loai": loai, "lat": lat, "lon": lon, "o": {o_luoi.o_cua(lat, lon)}, "ly_do": k.get("ly_do")})
            continue
        o = {str(x) for x in (k.get("o") or []) if o_luoi.o_hop_le(x)}
        if not o:
            raise LoiDangKy(f"Khu “{ten}” chưa chọn ô nào trên bản đồ.")
        if o & da_co:
            raise LoiDangKy("Hai khu trong cùng buổi đang chọn trùng ô.")
        da_co |= o
        ra.append({"ten": ten, "phuong": k["phuong"], "loai": loai, "lat": None, "lon": None, "o": o, "ly_do": k.get("ly_do")})
    tong = sum(len(k["o"]) for k in ra)
    if not chien_dich and tong > ch["o_toi_da"]:
        raise LoiDangKy(f"Đang chọn {tong} ô, mỗi đội một buổi tối đa {ch['o_toi_da']} ô.")
    return ra


def _kiem_ngay(user, ngay: date, now: datetime, ch: dict) -> None:
    hom_nay = now.date()
    if ngay < hom_nay:
        raise LoiDangKy("Không đăng ký cho ngày đã qua.")
    if ngay > hom_nay + timedelta(days=ch["dang_ky_truoc_ngay"]):
        raise LoiDangKy(f"Chỉ đăng ký trước tối đa {ch['dang_ky_truoc_ngay']} ngày.")
    if ngay == hom_nay and now.hour >= ch["gio_dang_ky"] and not quyen.la_bgd(user):
        raise LoiDangKy(f"Đã quá {ch['gio_dang_ky']}h nên không đăng ký được cho hôm nay. Nhờ Ban Giám đốc tạo giúp nếu cần.")


def _kiem_thanh_vien(phong: str, ngay: date, thanh_vien: list[str]) -> list[dict]:
    ds = {x["acc_norm"]: x for x in danh_muc.ds_sale(phong, ngay)}
    chon = [a for a in dict.fromkeys(thanh_vien or []) if a in ds]
    if not chon:
        raise LoiDangKy("Chưa chọn sale nào đi trong buổi.")
    if len(chon) > TOI_DA_THANH_VIEN:
        raise LoiDangKy(f"Một buổi tối đa {TOI_DA_THANH_VIEN} người.")
    with session_scope() as s:
        trung = s.execute(select(TtThanhVien.ho_ten).join(TtBuoi, TtBuoi.id == TtThanhVien.buoi_id)
                          .where(TtBuoi.ngay == ngay, TtBuoi.huy_luc.is_(None), TtThanhVien.acc_norm.in_(chon))).scalars().all()
    if trung:
        raise LoiDangKy(f"Đã có trong một buổi khác ngày {ngay:%d/%m}: {', '.join(sorted(set(trung)))}.")
    return [ds[a] for a in chon]


def xet_mau(khus: list[dict], phong: str, ngay: date, chien_dich: str, now: datetime) -> list[dict]:
    """Chấm màu từng đơn vị của các khu đang chọn: [{khu, mau, ly_do, nhac}] (chỉ những chỗ không xanh trơn)."""
    bc = luat.BoiCanh(ngay, now)
    ra = []
    for i, k in enumerate(khus):
        for dv in luat.don_vi_cua_khu(k):
            kq = bc.cham(dv, phong, chien_dich)
            if kq["mau"] != "xanh" or kq["nhac"]:
                ra.append({"khu": i, **kq})
    return ra


def tao_buoi(user, phong: str, ngay: date, thanh_vien: list[str], khus: list[dict], now: datetime, chien_dich: str = "") -> dict:
    """Tạo buổi đi. Trả {buoi_id, cho_duyet: [tên khu], canh_bao: [câu]}; ném `LoiDangKy` nếu không hợp lệ."""
    dam_bao_bang()
    ch = cai_dat.doc()
    if phong not in quyen.phong_cua(user):
        raise LoiDangKy("Tài khoản này không đăng ký được cho phòng đó.")
    if not quyen.la_bgd(user) and not ch["mo"]:
        raise LoiDangKy("Mục Đi thị trường đang tắt.")
    chien_dich = " ".join(str(chien_dich or "").split())[:80]
    if chien_dich and not quyen.la_bgd(user):
        raise LoiDangKy("Chỉ Ban Giám đốc tạo được chiến dịch chi nhánh.")
    _kiem_ngay(user, ngay, now, ch)
    ds_khu = chuan_khu(khus, ch, chien_dich)
    with _khoa:
        nguoi = _kiem_thanh_vien(phong, ngay, thanh_vien)
        mau = xet_mau(ds_khu, phong, ngay, chien_dich, now)
        cho_duyet, canh_bao = [], []
        for i, k in enumerate(ds_khu):
            cua_khu = [m for m in mau if m["khu"] == i]
            do = [m for m in cua_khu if m["mau"] == "do"]
            vang = [m for m in cua_khu if m["mau"] == "vang"]
            k["ly_do"] = " ".join(str(k.get("ly_do") or "").split())[:300] or None
            k["trang_thai"] = "giu"
            if ch["chan"] and (do or vang) and not k["ly_do"]:
                raise LoiDangKy(f"Khu “{k['ten']}” có ô {'đỏ' if do else 'vàng'} nên phải ghi lý do.")
            if ch["chan"] and do and not quyen.la_bgd(user):
                k["trang_thai"] = "cho_duyet"
                cho_duyet.append(k["ten"])
            for m in sorted({m["ly_do"] for m in do + vang if m["ly_do"]}):
                canh_bao.append(f"{k['ten']}: {m}.")
        with session_scope() as s:
            b = TtBuoi(ngay=ngay, phong_code=phong, chien_dich=chien_dich, tao_boi=user.username, tao_luc=now)
            s.add(b)
            s.flush()
            for k in ds_khu:
                khu = TtKhu(buoi_id=b.id, ten=k["ten"], phuong=k["phuong"], loai=k["loai"], lat=k["lat"], lon=k["lon"], ly_do=k["ly_do"], trang_thai=k["trang_thai"])
                s.add(khu)
                s.flush()
                s.add_all([TtO(khu_id=khu.id, o=o) for o in sorted(k["o"])])
            s.add_all([TtThanhVien(buoi_id=b.id, acc_norm=n["acc_norm"], ho_ten=n["ho_ten"]) for n in nguoi])
            _nhat_ky(s, user.username, "di_thi_truong_dang_ky", f"{phong} ngay {ngay:%d/%m}: {len(nguoi)} sale, {sum(len(k['o']) for k in ds_khu)} o")
            buoi_id = b.id
    return {"buoi_id": buoi_id, "cho_duyet": cho_duyet, "canh_bao": canh_bao}


def huy_buoi(user, buoi_id: int, now: datetime) -> None:
    dam_bao_bang()
    with _khoa, session_scope() as s:
        b = s.get(TtBuoi, int(buoi_id))
        if b is None or b.huy_luc is not None:
            raise LoiDangKy("Buổi này không còn.")
        if b.phong_code not in quyen.phong_cua(user):
            raise LoiDangKy("Tài khoản này không huỷ được buổi của phòng đó.")
        if s.execute(select(func.count()).select_from(TtDiem).where(TtDiem.buoi_id == b.id)).scalar():
            raise LoiDangKy("Buổi đã có điểm ghi ngoài đường nên không huỷ được.")
        b.huy_luc, b.huy_boi = now, user.username
        _nhat_ky(s, user.username, "di_thi_truong_huy", f"buoi {b.id} {b.phong_code} {b.ngay:%d/%m}")


def duyet_khu(user, khu_id: int, dong_y: bool, now: datetime) -> None:
    """BGĐ duyệt / từ chối một khu đang chờ vì có ô đỏ."""
    dam_bao_bang()
    if not quyen.la_bgd(user):
        raise LoiDangKy("Chỉ Ban Giám đốc duyệt được.")
    with _khoa, session_scope() as s:
        k = s.get(TtKhu, int(khu_id))
        if k is None or k.trang_thai != "cho_duyet":
            raise LoiDangKy("Khu này không còn chờ duyệt.")
        k.trang_thai, k.duyet_boi, k.duyet_luc = ("giu" if dong_y else "tu_choi"), user.username, now
        _nhat_ky(s, user.username, "di_thi_truong_duyet", f"khu {k.id} {'dong y' if dong_y else 'tu choi'}")


def ds_buoi(tu: date, den: date, now: datetime) -> list[dict]:
    """Các buổi chưa huỷ trong [tu, den] kèm khu, thành viên, số điểm; khu có thêm `hieu_luc`: da_di | giu | cho_duyet | tu_choi | tu_nha."""
    dam_bao_bang()
    ch = cai_dat.doc()
    with session_scope() as s:
        buoi = s.execute(select(TtBuoi).where(TtBuoi.ngay >= tu, TtBuoi.ngay <= den, TtBuoi.huy_luc.is_(None))
                         .order_by(TtBuoi.ngay, TtBuoi.phong_code, TtBuoi.id)).scalars().all()
        ids = [b.id for b in buoi]
        khu = luat._khu_theo_buoi(s, ids)
        tv: dict[int, list] = {}
        diem: dict[int, dict] = {}
        if ids:
            for r in s.execute(select(TtThanhVien).where(TtThanhVien.buoi_id.in_(ids))).scalars():
                tv.setdefault(r.buoi_id, []).append({"acc_norm": r.acc_norm, "ho_ten": r.ho_ten})
            for r in s.execute(select(TtDiem.buoi_id, TtDiem.o, func.count()).where(TtDiem.buoi_id.in_(ids), TtDiem.hop_le.is_(True)).group_by(TtDiem.buoi_id, TtDiem.o)):
                diem.setdefault(r[0], {})[r[1]] = r[2]
        ra = [{"id": b.id, "ngay": b.ngay, "phong": b.phong_code, "chien_dich": b.chien_dich or "", "tao_boi": b.tao_boi, "tao_luc": b.tao_luc} for b in buoi]
    for b in ra:
        d = diem.get(b["id"], {})
        b["thanh_vien"], b["so_diem"], b["khu"] = tv.get(b["id"], []), sum(d.values()), khu.get(b["id"], [])
        for k in b["khu"]:
            k["o_da_di"] = sum(1 for o in k["o"] if d.get(o, 0) >= ch["diem_toi_thieu"])
            co_diem = any(d.get(o) for o in k["o"])
            if k["trang_thai"] == "tu_choi":
                k["hieu_luc"] = "tu_choi"
            elif k["o_da_di"]:
                k["hieu_luc"] = "da_di"
            elif luat.da_tu_nha(b["ngay"], co_diem, now, ch, b["tao_luc"]):
                k["hieu_luc"] = "tu_nha"
            else:
                k["hieu_luc"] = k["trang_thai"]
    return ra


def buoi_cua_sale(acc_norm: str, ngay: date, now: datetime) -> dict | None:
    """Buổi (chưa huỷ) mà sale có tên trong ngày `ngay`."""
    return next((b for b in ds_buoi(ngay, ngay, now) if any(t["acc_norm"] == acc_norm for t in b["thanh_vien"])), None)
