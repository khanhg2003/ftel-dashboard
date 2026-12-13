"""Trí nhớ tích lũy của AI thị trường theo POP / Phường / Toàn DNG.

Gồm hai nguồn:
1. BGĐ / Trưởng phòng dạy trực tiếp (`day_ai`): ghi nhận đặc thù thực địa, cảnh báo tạm thời hoặc quy luật khu vực.
2. Tự học từ Nhật ký thị trường + kết quả bán 14 ngày sau buổi đi (`tu_hoc`), giúp AI nhớ bài qua từng tuần.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta

from sqlalchemy import desc, func, or_, select

from app.db import session_scope
from app.thi_truong import models


def luu_kinh_nghiem(pham_vi: str, noi_dung: str, nguoi: str, now, loai: str = "day_ai") -> int:
    """Lưu một dòng kinh nghiệm mới vào `tt_kinh_nghiem`. Trả về `id` dòng mới."""
    models.dam_bao_bang()
    pv = str(pham_vi or "CHUNG").strip()[:80] or "CHUNG"
    nd = " ".join(str(noi_dung or "").split())[:400]
    if not nd:
        raise ValueError("Chưa nhập nội dung cần dạy cho AI.")
    with session_scope() as s:
        row = models.TtKinhNghiem(pham_vi=pv, loai=loai, noi_dung=nd, nguoi=str(nguoi or "")[:60], luc=now, hieu_luc=True)
        s.add(row)
        s.flush()
        return int(row.id)


def xoa_kinh_nghiem(kn_id: int, nguoi: str, la_bgd: bool = False) -> bool:
    """Ẩn (xoá mềm) một dòng kinh nghiệm nếu là BGĐ hoặc chính người tạo."""
    models.dam_bao_bang()
    with session_scope() as s:
        row = s.get(models.TtKinhNghiem, int(kn_id))
        if not row or not row.hieu_luc:
            return False
        if not la_bgd and row.nguoi != nguoi:
            return False
        row.hieu_luc = False
        return True


def sua_kinh_nghiem(kn_id: int, noi_dung: str, nguoi: str, now, la_bgd: bool = False) -> bool:
    """Chỉnh sửa nội dung một dòng kinh nghiệm nếu là BGĐ hoặc chính người tạo."""
    models.dam_bao_bang()
    nd = " ".join(str(noi_dung or "").split())[:400]
    if not nd:
        return False
    with session_scope() as s:
        row = s.get(models.TtKinhNghiem, int(kn_id))
        if not row or not row.hieu_luc:
            return False
        if not la_bgd and row.nguoi != nguoi:
            return False
        row.noi_dung = nd
        row.luc = now
        return True


def _to_dict(r: models.TtKinhNghiem) -> dict:
    return {
        "id": r.id, "pham_vi": r.pham_vi, "loai": r.loai,
        "noi_dung": r.noi_dung, "nguoi": r.nguoi, "luc": f"{r.luc:%d/%m/%Y}",
    }


def doc_kinh_nghiem(pop: str = "", phuong: str = "", toi_da: int = 12) -> list[dict]:
    """Đọc các dòng kinh nghiệm còn hiệu lực cho (POP, Phường, CHUNG), mới nhất trước."""
    models.dam_bao_bang()
    pham_vis = ["CHUNG"]
    if pop:
        pham_vis.append(pop.strip())
    if phuong:
        pham_vis.append(phuong.strip())
    with session_scope() as s:
        rows = s.execute(
            select(models.TtKinhNghiem)
            .where(models.TtKinhNghiem.hieu_luc.is_(True), or_(*[models.TtKinhNghiem.pham_vi == p for p in pham_vis]))
            .order_by(desc(models.TtKinhNghiem.id))
            .limit(toi_da)
        ).scalars().all()
        return [_to_dict(r) for r in rows]


def doc_tat_ca(nhom: str = "", tu_khoa: str = "", toi_da: int = 60) -> list[dict]:
    """Đọc toàn bộ kho trí nhớ còn hiệu lực theo nhóm (`chung`, `khu_vuc`, `tu_hoc`) hoặc từ khoá."""
    models.dam_bao_bang()
    with session_scope() as s:
        q = select(models.TtKinhNghiem).where(models.TtKinhNghiem.hieu_luc.is_(True))
        if nhom == "chung":
            q = q.where(models.TtKinhNghiem.pham_vi == "CHUNG", models.TtKinhNghiem.loai == "day_ai")
        elif nhom == "khu_vuc":
            q = q.where(models.TtKinhNghiem.pham_vi != "CHUNG", models.TtKinhNghiem.loai == "day_ai")
        elif nhom == "tu_hoc":
            q = q.where(models.TtKinhNghiem.loai == "tu_hoc")
        if tu_khoa and tu_khoa.strip():
            kw = f"%{tu_khoa.strip()}%"
            q = q.where(or_(models.TtKinhNghiem.pham_vi.ilike(kw), models.TtKinhNghiem.noi_dung.ilike(kw)))
        rows = s.execute(q.order_by(desc(models.TtKinhNghiem.id)).limit(toi_da)).scalars().all()
        return [_to_dict(r) for r in rows]


def dem_theo_nhom() -> dict[str, int]:
    """Đếm số bài nhớ còn hiệu lực theo 3 nhóm: chung, khu_vuc, tu_hoc."""
    models.dam_bao_bang()
    with session_scope() as s:
        rows = s.execute(
            select(models.TtKinhNghiem.pham_vi, models.TtKinhNghiem.loai, func.count())
            .where(models.TtKinhNghiem.hieu_luc.is_(True))
            .group_by(models.TtKinhNghiem.pham_vi, models.TtKinhNghiem.loai)
        ).all()
    kq = {"chung": 0, "khu_vuc": 0, "tu_hoc": 0}
    for pham_vi, loai, n in rows:
        if loai == "tu_hoc":
            kq["tu_hoc"] += int(n)
        elif pham_vi == "CHUNG":
            kq["chung"] += int(n)
        else:
            kq["khu_vuc"] += int(n)
    kq["tong"] = kq["chung"] + kq["khu_vuc"] + kq["tu_hoc"]
    return kq


def tom_tat_cho_ai(pop: str = "", phuong: str = "", toi_da: int = 8) -> list[str]:
    """Danh sách câu kinh nghiệm sạch đưa vào prompt AI."""
    if pop or phuong:
        ds = doc_kinh_nghiem(pop, phuong, toi_da=toi_da)
    else:
        chung = doc_tat_ca("chung", toi_da=max(4, toi_da // 2))
        khac = [r for r in doc_tat_ca(toi_da=toi_da) if r["pham_vi"] != "CHUNG"]
        ds = (chung + khac)[:toi_da]
    return [f"[{r['pham_vi']}] {r['noi_dung']}" for r in ds]


def chu_ky_nho(pop: str = "", phuong: str = "") -> str:
    """Chữ ký ngắn của trí nhớ hiện tại: hễ dạy thêm hoặc xoá thì cache AI tự hết hiệu lực ngay."""
    ds = doc_kinh_nghiem(pop, phuong, toi_da=20) if (pop or phuong) else doc_tat_ca(toi_da=40)
    raw = "|".join(f"{r['id']}:{r['noi_dung']}" for r in ds)
    return hashlib.sha1(raw.encode()).hexdigest()[:12] if raw else "0"


def tu_hoc_tu_nhat_ky(den: date, now) -> int:
    """Quét nhật ký thị trường đã qua >= 14 ngày để rút bài học tự động (tối đa 5 buổi mỗi lượt).
    So sánh số bán 14 ngày sau buổi đi với 14 ngày trước buổi đi ở phường đó. Trả về số bài học mới thêm."""
    models.dam_bao_bang()
    from app.thi_truong import ho_so_pop as hs
    moc_tu = den - timedelta(days=90)
    moc_den = den - timedelta(days=14)
    with session_scope() as s:
        nks = s.execute(
            select(models.TtNhatKy)
            .where(models.TtNhatKy.ngay >= moc_tu, models.TtNhatKy.ngay <= moc_den, models.TtNhatKy.trang_thai == "da_gui")
            .order_by(desc(models.TtNhatKy.ngay))
            .limit(30)
        ).scalars().all()
        da_co = set(s.execute(
            select(models.TtKinhNghiem.pham_vi, models.TtKinhNghiem.noi_dung)
            .where(models.TtKinhNghiem.loai == "tu_hoc", models.TtKinhNghiem.hieu_luc.is_(True))
        ).all())
    if not nks:
        return 0

    df = hs.ban_that(hs.hop_dong(den.isoformat()))
    them = 0
    for nk in nks:
        if them >= 5:
            break
        phuong = (nk.phuong or "").strip()
        if not phuong:
            continue
        dau = f"Buổi {nk.ngay:%d/%m}"
        if any(pv == phuong and nd.startswith(dau) for pv, nd in da_co):
            continue
        sub = df[df.phuong == phuong]
        ngay_ts = sub.tao.dt.date
        sau = int(((ngay_ts > nk.ngay) & (ngay_ts <= nk.ngay + timedelta(days=14))).sum())
        truoc = int(((ngay_ts >= nk.ngay - timedelta(days=14)) & (ngay_ts < nk.ngay)).sum())
        du = json.loads(nk.du_lieu) if nk.du_lieu else {}
        ly_do = ", ".join((du.get("ly_do_chua_chon") or [])[:2])
        chu = f"{dau} ({nk.phong_code}): gặp {nk.ho_gap or 0} hộ, ký nóng {nk.ky_nong or 0}; 14 ngày sau đi bán {sau} ca (14 ngày trước {truoc} ca)"
        if ly_do:
            chu += f"; khách hay ngại: {ly_do}"
        luu_kinh_nghiem(phuong, chu + ".", "he_thong", now, loai="tu_hoc")
        da_co.add((phuong, chu + "."))
        them += 1
    return them
