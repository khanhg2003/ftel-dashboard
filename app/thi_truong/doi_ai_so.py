"""Sổ của Đội AI thị trường (CEO bảo làm 09/12/2026): bảng điểm từng lượt và trí nhớ đội đang dùng, để biết đội có khá lên thật không.

Chỉ ĐỌC. Điểm của một lượt tính lại từ nhật ký làm việc thật nên lượt cũ cũng có điểm; đổi câu "Soát luật N phương án" hay "Trả lại phương án" ở
`doi_ai_nao.lap_va_soat` (và "Gửi AI phản biện", "Đạt:", "Bỏ phương án", "Soát xong") thì phải sửa ở đây (test chạy trọn một lượt sẽ báo). Trí nhớ lấy đúng như lượt chạy kế tiếp sẽ thấy: gom số, kiểm dữ liệu, rồi học.
Chuyến "đã đi" chỉ tính khi có nhật ký thị trường của đúng phòng, đúng phường trong tuần kế hoạch (nhật ký quá 90 ngày không còn tính).
"""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy import select

from app.db import session_scope
from app.thi_truong import doi_ai_hoc as hoc
from app.thi_truong import doi_ai_kiem as kiem
from app.thi_truong import doi_ai_so_lieu as sl
from app.thi_truong.models import TtDoiAi, TtDoiAiNk, TtDoiAiPhanHoi, dam_bao_bang

SO_LUOT = 30
SO_DOI = 10
_SOAT = re.compile(r"Soát luật (\d+) phương án")
_TRA = "Trả lại phương án"
_GUI = "Gửi AI phản biện"
_XONG_VONG = (_TRA, "Đạt: ", "Bỏ phương án", "Soát xong")
LOAI_LOI = (
    ("Sai con số", ("không có trong hồ sơ", "con số không khớp")),
    ("Chép tên kỹ thuật", ("tên kỹ thuật",)),
    ("Giao lại chỗ đã bị bác", ("đã bác",)),
    ("Dựa vào số đang bị nghi", ("đang bị nghi sai",)),
    ("Đẩy bán chỗ chưa đủ năng lực", ("không được đẩy bán",)),
    ("Hai phòng trùng phường", ("đã giao cho phòng khác",)),
    ("Dùng chữ không được phép", ("không được phép",)),
    ("Thiếu hoặc sai mục bắt buộc", ("ngoài tuần", "không hợp lệ", "Chưa có cách làm", "Thiếu lý do", "không có trong dữ liệu", "Mã phòng", "đã có một phương án")),
)
LOI_KHAC = "Phản biện chê lý do chọn"
NHO_DOI = ("đã bác", "đang bị nghi sai")         # câu trả lại cho thấy ý kiến cũ hay kiểm dữ liệu đã đổi phương án


def loai_loi(ly_do: str) -> list[str]:
    return [ten for ten, doan in LOAI_LOI if any(d in ly_do for d in doan)] or [LOI_KHAC]


def cham_ai(dong: list[str]) -> dict | None:
    """Điểm của AI từ nhật ký tác nhân Phản biện: nộp mấy phương án, mấy cái đạt ngay vòng đầu, bị bắt lỗi mấy lần, lỗi gì. None khi AI chưa soát xong vòng nào.

    Chỉ tính vòng AI soát xong; vòng soát phương án theo luật hay vòng AI lỗi giữa chừng không tính. Lượt AI hỏng hết vẫn có điểm, nếu không bảng sẽ đẹp hơn thật."""
    vong, nop, bi, cho_soat, cho_ai = 0, 0, [], 0, False
    for chu in dong:
        m = _SOAT.match(chu)
        if m:
            cho_soat, cho_ai = int(m[1]), False
            continue
        if chu.startswith(_GUI):
            cho_ai = True
            continue
        if cho_ai and chu.startswith(_XONG_VONG):
            vong, cho_ai = vong + 1, False
            nop = cho_soat if vong == 1 else nop
        if chu.startswith(_TRA):
            bi.append((vong, chu.split(": ", 1)[-1]))
    if not vong:
        return None
    return {"nop": nop, "dat_ngay": max(0, nop - sum(1 for v, _ in bi if v == 1)), "bi_bat": len(bi), "loi": Counter(t for _, ly_do in bi for t in loai_loi(ly_do))}


def _doc_luot() -> tuple[list[dict], dict, dict]:
    """(các lượt mới nhất trước, {lượt: nhật ký Phản biện}, {lượt: Counter ý kiến}). Đọc một lần, không hỏi database theo từng lượt."""
    dam_bao_bang()
    with session_scope() as s:
        luot = [{"id": r.id, "tuan": r.tuan, "luc": r.bat_dau, "trang_thai": r.trang_thai, "nguon": r.nguon, "chi_phi": r.chi_phi_usd or 0.0,
                 "kq": json.loads(r.ket_qua or "{}")} for r in s.execute(select(TtDoiAi).order_by(TtDoiAi.id.desc()).limit(SO_LUOT)).scalars()]
        ids = [x["id"] for x in luot]
        nk: dict[int, list] = {}
        for r in s.execute(select(TtDoiAiNk).where(TtDoiAiNk.lan_id.in_(ids), TtDoiAiNk.tac_nhan == 3).order_by(TtDoiAiNk.id)).scalars():
            nk.setdefault(r.lan_id, []).append(r.noi_dung)
        yk: dict[int, Counter] = {}
        for r in s.execute(select(TtDoiAiPhanHoi).where(TtDoiAiPhanHoi.lan_id.in_(ids))).scalars():
            yk.setdefault(r.lan_id, Counter())[r.y_kien] += 1
    return luot, nk, yk


def _chuyen_da_di(kho: dict | None, lan: dict) -> dict:
    """{(tuần, phòng, mã phường): kết luận đo} của các phương án đã đi thật trong một lượt."""
    ra = {}
    for p in (lan["kq"].get("phuong_an") or []) if kho else []:
        ngay = [x["ngay"] for x in kho["ds_nk"]
                if x["phong_code"] == p["phong"] and x["ma"] == p["ma"] and lan["tuan"] <= x["ngay"] <= lan["tuan"] + timedelta(days=6)]
        if ngay:
            ra[(lan["tuan"], p["phong"], p["ma"])] = hoc.do_chuyen_di(kho, p["phong"], p["ma"], min(ngay))[0]
    return ra


def _dong_luot(lan: dict, dong: list[str], yk: Counter, di: dict) -> dict:
    pa = lan["kq"].get("phuong_an") or []
    ai = cham_ai(dong)
    giay = lan["kq"].get("giay")
    return {"id": lan["id"], "luc": lan["luc"], "trang_thai": lan["trang_thai"], "nguon": lan["nguon"], "so_pa": len(pa), "ai": ai,
            "bu_luat": sum(1 for p in pa if p.get("nguon") == "luat") if ai else None, "chi_phi": lan["chi_phi"], "phut": None if giay is None else round(giay / 60, 1),
            "dong_y": yk.get("dong_y", 0), "bac": yk.get("bac", 0), "da_di": len(di), "tot": sum(1 for v in di.values() if v == "tot")}


def _dang_cam(kho: dict | None, nay) -> list[dict]:
    """Các cặp phòng, phường đang bị cấm giao lại vì Ban Giám đốc bác."""
    ten = (kho or {}).get("phuong") or {}
    return [{"phong": phong, "phuong": (ten.get(ma) or {}).get("phuong") or ma.split("|")[-1], "ly_do": hoc.LY_DO.get(ly_do, ly_do), "luc": luc.date(),
             "het": luc.date() + timedelta(days=hoc.BAC_NGAY)}
            for phong, ma, y_kien, ly_do, luc in hoc.y_kien_gan_day(nay) if y_kien == "bac"]


def so_cua_doi(now: datetime) -> dict:
    """Toàn bộ cho trang Trí nhớ đội AI.

    {"luot": [dòng mới nhất trước], "chuyen": {(tuần, phòng, mã): kết luận} không đếm trùng giữa các lượt, "bai_hoc": [bài kèm "phuong"], "cam": [...],
     "doi": [(lúc, câu)], "so_nhat_ky": số nhật ký đội đang dùng, "bo_nhat_ky": số nhật ký bị loại vì nghi sai}
    """
    nay = now.date()
    kho = sl.thu(now)
    bai, bo = [], 0
    if kho:
        truoc = len(kho["ds_nk"])
        kiem.kiem(kho, nay)
        bo = truoc - len(kho["ds_nk"])
        bai = [{**b, "phuong": kho["phuong"][b["ma"]]["phuong"]} for b in hoc.hoc(kho, nay)]
    luot, nk, yk = _doc_luot()
    chuyen, dong, doi = {}, [], []
    for lan in luot:
        di = _chuyen_da_di(kho, lan)
        chuyen.update(di)
        dong.append(_dong_luot(lan, nk.get(lan["id"], []), yk.get(lan["id"], Counter()), di))
        doi += [(lan["luc"], c) for c in nk.get(lan["id"], []) if c.startswith((_TRA, "Bỏ ")) and any(d in c for d in NHO_DOI)]
    return {"luot": dong, "chuyen": chuyen, "bai_hoc": sorted(bai, key=lambda b: b["ngay"], reverse=True), "cam": _dang_cam(kho, nay), "doi": doi[:SO_DOI],
            "so_nhat_ky": len(kho["ds_nk"]) if kho else 0, "bo_nhat_ky": bo}
