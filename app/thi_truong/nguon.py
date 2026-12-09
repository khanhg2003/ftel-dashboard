"""Tình trạng từng nguồn của bức tranh địa bàn (tab "Nguồn dữ liệu"): đang dùng gì, số tới ngày nào, còn thiếu gì."""
from __future__ import annotations

from datetime import date

import pandas as pd
from sqlalchemy import text

from app.db import engine
from app.thi_truong import dia_ban as db
from app.thi_truong import ha_tang, nang_luc, nguon_dvkh, roi_pop


def _hoi(sql: str):
    try:
        with engine.connect() as c:
            return c.execute(text(sql)).first()
    except Exception:                                        # bảng chưa được tạo ở máy này
        return None


def _ngay(v) -> str:
    return f"{pd.to_datetime(v):%d/%m/%Y}" if v is not None else "–"


def _so(v) -> str:
    return f"{int(v):,}".replace(",", ".")


def _dong(nguon: str, trang_thai: str, den: str, ghi_chu: str) -> dict:
    return {"nguon": nguon, "trang_thai": trang_thai, "den": den, "ghi_chu": ghi_chu}


def _kinh_doanh(den: date | None) -> dict:
    t = db.tom_tat(db.doc(den), "", "") if den else None
    ghi = f"{_so(t['tao'])} hợp đồng tạo trong {db.SO_THANG} tháng, {t['co_pop']:.0f}% có mã POP." if t else ""
    return _dong("Kinh doanh: hợp đồng Internet", "Đang dùng" if t else "Chưa có", _ngay(den), ghi)


def _di_thi_truong() -> dict:
    di = _hoi("SELECT (SELECT COUNT(*) FROM tt_buoi), (SELECT COUNT(*) FROM tt_diem)")
    return _dong("Lịch sử đi thị trường", "Đang ghi trong app" if di and di[0] else "Chưa có", "–",
                 f"{di[0]} buổi đăng ký, {di[1]} điểm ghi. File lịch sử cũ: chờ nạp." if di else "Chờ file lịch sử.")


def _dvkh(kq: dict | None) -> dict:
    ten = "Dịch vụ khách hàng: yêu cầu, rời mạng, công nợ"
    if kq is None:
        return _dong(ten, "Chưa có", "–", "Nạp file DVKH ở khối Dịch vụ khách hàng.")
    cuoi = max(v[1] if isinstance(v, tuple) else v for v in kq["moc"].values() if v)
    so = sum(1 for x in kq["phuong"].values() if x["diem"] is not None)
    return _dong(ten, "Đang dùng, số cũ" if kq["cu"] else "Đang dùng", _ngay(cuoi), nguon_dvkh.chu_moc(kq) + f" Chấm được {so} phường.")


def _dang_dung(den: date, nay: date) -> str:
    return "Đang dùng, số cũ" if (nay - den).days > nang_luc.cai()["cu_sau_ngay"] else "Đang dùng"


def _ky_thuat(nay: date) -> dict:
    """Ngày số là của loại báo cáo CŨ NHẤT, cùng cách `nang_luc` xét "số cũ"."""
    ten = "Kỹ thuật: tồn triển khai, đúng hẹn, sự cố"
    viec = nang_luc.doc_viec()
    if viec.empty:
        return _dong(ten, "Chưa có", "–", "Tải các báo cáo Kỹ thuật của Đà Nẵng, Quảng Nam ở ô nạp bên dưới.")
    cuoi = viec.groupby("loai").ngay.max()
    den = cuoi.min().date()
    co = ", ".join(f"{v.lower()} (tới {cuoi[k]:%d/%m})" for k, v in nang_luc.doc_nguon.TEN_LOAI.items() if k in cuoi.index)
    thieu = "" if set(cuoi.index) & set(nang_luc.SU_CO) else " Chưa có báo cáo sự cố (checklist) nên chưa nơi nào được ghi Đủ điều kiện."
    khop = (viec.phuong != "").mean() * 100
    return _dong(ten, _dang_dung(den, nay), _ngay(den), f"Đã có {co}. {khop:.0f}% việc ghép được phường.{thieu}")


def _port(nay: date) -> dict:
    ten = "Hạ tầng: port theo POP"
    p = nang_luc.doc_port_moi()
    if p.empty:
        return _dong(ten, "Chưa có", "–", "Tải file .har xuất từ map.fpt.net, hoặc bảng port theo POP, ở ô nạp bên dưới.")
    den = p.ngay.max().date()
    nhanh = ", ".join(f"{x['ten']} ({_so(x['so_hop'])} hộp, {x['ngay']:%d/%m})" for x in ha_tang.tom_tat())
    return _dong(ten, _dang_dung(den, nay), _ngay(den),
                 f"{_so(len(p))} POP, còn trống {_so(p.trong.sum())} / {_so(p.tong.sum())} port." + (f" Từ map.fpt.net: {nhanh}." if nhanh else ""))


def _roi_pop(nay: date) -> dict:
    ten = "Dịch vụ khách hàng: rời mạng theo POP"
    x = roi_pop.tom_tat()
    if x is None:
        return _dong(ten, "Chưa có", "–", "Tải file rời mạng theo POP ở ô nạp bên dưới.")
    ghi = f"{_so(x['tong'])} lượt của {x['so_pop']} POP, {x['ky']}." + (f" {_so(x['khong_pop'])} lượt không ghi mã POP." if x["khong_pop"] else "")
    return _dong(ten, _dang_dung(x["den"], nay), _ngay(x["den"]), ghi)


def nguon(nay: date) -> list[dict]:
    return [_kinh_doanh(db.ngay_cuoi(nay)), _di_thi_truong(), _dvkh(nguon_dvkh.bang(nay)), _ky_thuat(nay), _port(nay), _roi_pop(nay)]
