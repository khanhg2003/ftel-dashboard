"""Đội AI thị trường, đợt 1 (CEO duyệt 08/12/2026): chạy lượt làm việc, ghi nhật ký THẬT, lưu phương án, soạn tin và GỬI THỬ qua Zalo.

Bảy tác nhân, làm theo `THU_TU` (số hiệu giữ nguyên để đọc được lượt cũ): 1 Thu số liệu · 6 Kiểm dữ liệu (`doi_ai_kiem`) · 5 Học bài học (`doi_ai_hoc`) ·
2 Lập phương án (AI tự gọi công cụ) · 3 Phản biện (luật + AI) · 7 Quản trị rủi ro (`doi_ai_rui_ro`) · 4 Điều phối (soạn tin, gửi thử). Chỉ tác nhân 2 và 3 gọi AI.
Chỉ Ban Giám đốc, tạm dừng / tiếp tục / dừng hẳn được (`doi_ai_lenh`). Đợt này KHÔNG tự gửi cho ai: tin chỉ đi khi BGĐ chọn đúng một người rồi bấm gửi thử.
Lượt chạy nằm ở luồng riêng của máy chủ, trang đọc nhật ký từ database để thấy đội đang làm tới đâu.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timedelta

from sqlalchemy import func, select

from app import tro_ly
from app.db import session_scope
from app.models import AiSuDung, AuditLog
from app.thi_truong import doi_ai_hoc as hoc
from app.thi_truong import doi_ai_kiem as kiem_du_lieu
from app.thi_truong import doi_ai_lenh as lenh
from app.thi_truong import doi_ai_ly_do as ly_do
from app.thi_truong import doi_ai_nao as nao
from app.thi_truong import doi_ai_rui_ro as rui_ro
from app.thi_truong import doi_ai_so_lieu as sl
from app.thi_truong import quyen
from app.thi_truong.models import TtDoiAi, TtDoiAiNk, dam_bao_bang
from app.thoi_gian import gio_viet_nam

TAC_NHAN = {1: "Thu số liệu", 2: "Lập phương án", 3: "Phản biện", 4: "Điều phối", 5: "Học bài học", 6: "Kiểm dữ liệu", 7: "Quản trị rủi ro"}
THU_TU = (1, 6, 5, 2, 3, 7, 4)
TOI_DA_NGAY = 8             # số lượt chạy mỗi ngày, để không tốn tiền AI ngoài ý muốn
TREO_PHUT = 8               # lượt "đang chạy" im quá chừng này là đã bị ngắt (máy chủ khởi động lại)
HAN_GOI = 150               # giây cho một lần gọi AI (chạy nền nên không bị giới hạn của trang)
_KHOA = threading.Lock()


class LoiDoiAi(ValueError):
    """Câu tiếng Việt hiện thẳng cho người dùng."""


def _chan(user) -> None:
    if not quyen.la_bgd(user):
        raise LoiDoiAi("Chỉ Ban Giám đốc dùng được đội AI thị trường.")


def _tac_nhan_dau() -> dict:
    return {str(i): {"tt": "cho", "chu": "Chờ tới lượt"} for i in TAC_NHAN}


# ------------------------------------------------------------------ ghi / đọc
def ghi(lan_id: int, tac_nhan: int, noi_dung: str, muc: str = "") -> None:
    """`muc`: "" việc thường | tra (gọi công cụ) | ai (đang chờ AI) | chuyen (giao việc) | dat | canh | loi. Màn hình tô và diễn theo mức này."""
    luc = gio_viet_nam()
    with session_scope() as s:
        s.add(TtDoiAiNk(lan_id=lan_id, luc=luc, tac_nhan=tac_nhan, muc=muc, noi_dung=noi_dung[:500]))
        r = s.get(TtDoiAi, lan_id)
        r.cap_nhat = luc


def trang_thai(lan_id: int, tac_nhan: int, tt: str, chu: str) -> None:
    """`tt`: cho | dang | xong | loi | chua."""
    with session_scope() as s:
        r = s.get(TtDoiAi, lan_id)
        d = json.loads(r.tac_nhan or "{}")
        d[str(tac_nhan)] = {"tt": tt, "chu": chu[:120]}
        r.tac_nhan, r.cap_nhat = json.dumps(d, ensure_ascii=False), gio_viet_nam()


def _bi_ngat(r: TtDoiAi) -> bool:
    return r.trang_thai in lenh.DANG_SONG and gio_viet_nam() - r.cap_nhat > timedelta(minutes=TREO_PHUT)


def moi_nhat() -> dict | None:
    """Lượt chạy gần nhất kèm nhật ký. Lượt bị ngắt được đổi sang "lỗi" ngay khi đọc."""
    dam_bao_bang()
    with session_scope() as s:
        r = s.execute(select(TtDoiAi).order_by(TtDoiAi.id.desc()).limit(1)).scalar_one_or_none()
        if r is None:
            return None
        if _bi_ngat(r):
            r.trang_thai = "loi"
            s.add(TtDoiAiNk(lan_id=r.id, luc=gio_viet_nam(), tac_nhan=1, muc="loi", noi_dung="Lượt chạy bị ngắt giữa chừng. Bấm cho chạy lại."))
            s.flush()
        nk = s.execute(select(TtDoiAiNk).where(TtDoiAiNk.lan_id == r.id).order_by(TtDoiAiNk.id)).scalars().all()
        ra = {"id": r.id, "tuan": r.tuan, "bat_dau": r.bat_dau, "trang_thai": r.trang_thai, "nguoi": r.nguoi, "nguon": r.nguon, "chi_phi": r.chi_phi_usd or 0.0,
              "tac_nhan": json.loads(r.tac_nhan or "{}"), "ket_qua": json.loads(r.ket_qua or "{}"),
              "nhat_ky": [{"luc": x.luc, "tac_nhan": x.tac_nhan, "ten": TAC_NHAN[x.tac_nhan], "muc": x.muc, "noi_dung": x.noi_dung} for x in nk]}
        het = gio_viet_nam() if r.trang_thai in lenh.DANG_SONG else r.cap_nhat
        troi = int((het - r.bat_dau).total_seconds())
    dk = lenh.doc(ra["id"])                                   # thời gian đang tạm dừng không tính vào thời gian làm việc
    ra["lenh"] = dk["lenh"]
    ra["giay"] = ra["ket_qua"].get("giay", max(0, troi - dk["tam_giay"]))
    return ra


def tao_lan(user, now: datetime) -> int:
    """Kiểm quyền, chặn chạy chồng và chạy quá số lượt trong ngày, rồi mở một lượt mới."""
    _chan(user)
    dam_bao_bang()
    with _KHOA, session_scope() as s:
        cuoi = s.execute(select(TtDoiAi).order_by(TtDoiAi.id.desc()).limit(1)).scalar_one_or_none()
        if cuoi is not None and cuoi.trang_thai in lenh.DANG_SONG and not _bi_ngat(cuoi):
            raise LoiDoiAi("Đội AI đang tạm dừng: bấm Tiếp tục hoặc Dừng hẳn trước." if cuoi.trang_thai == "tam_dung" else "Đội AI đang chạy, chờ xong rồi hãy cho chạy lại.")
        luc = gio_viet_nam()
        dau_ngay = luc.replace(hour=0, minute=0, second=0, microsecond=0)
        if s.execute(select(func.count()).select_from(TtDoiAi).where(TtDoiAi.bat_dau >= dau_ngay)).scalar() >= TOI_DA_NGAY:
            raise LoiDoiAi(f"Hôm nay đã chạy đủ {TOI_DA_NGAY} lượt. Mai chạy tiếp nhé.")
        r = TtDoiAi(tuan=sl.ngay_ke_hoach(now.date())[0], bat_dau=luc, cap_nhat=luc, trang_thai="chay", nguoi=user.username,
                    tac_nhan=json.dumps(_tac_nhan_dau(), ensure_ascii=False))
        s.add(r)
        s.add(AuditLog(username=user.username, action="di_thi_truong_ai_chay", detail=f"Tuần {r.tuan:%d/%m}"))
        s.flush()
        return r.id


# ------------------------------------------------------------------ chạy
def _moc_chi_phi() -> int:
    tro_ly._dam_bao_bang()
    with session_scope() as s:
        return int(s.execute(select(func.coalesce(func.max(AiSuDung.id), 0))).scalar() or 0)


def _chi_phi(tu_id: int, username: str) -> float:
    with session_scope() as s:
        return float(s.execute(select(func.coalesce(func.sum(AiSuDung.chi_phi_usd), 0))
                               .where(AiSuDung.id > tu_id, AiSuDung.username == username, AiSuDung.loai.like("tt_ai%"))).scalar() or 0)


def _hoi_that(ch: dict, username: str):
    def hoi_ai(messages, tools, vai):
        return tro_ly.hoi(messages, ch["model_nhan_xet"], ch["key"], username, f"tt_ai_{vai}", tools=tools, han=HAN_GOI, toi_da=12000, suy_nghi="low")
    return hoi_ai


def _bu_theo_luat(kho: dict, ds: list[dict], nk) -> list[dict]:
    """Phòng nào phương án AI không qua được soát thì bù bằng phương án theo luật, để không phòng nào bị bỏ trống."""
    thieu = set(kho["phong"]) - {p["phong"] for p in ds}
    if not thieu:
        return []
    bu = nao.theo_luat(kho, chi_phong=thieu, da={p["ma"] for p in ds})
    dat = [p for p, sai in zip(bu, nao.kiem(kho, ds + bu)[len(ds):]) if not sai]
    for p in dat:
        nk(3, f"Bù theo luật cho {p['phong']} vì phương án AI chưa đạt: {nao.mo_ta(kho, p)}")
    return dat


def _lap_phuong_an(kho: dict, hoi_ai, ly_do_khong_ai: str, nk, tt) -> tuple[list[dict], str]:
    """(phương án, nguồn "ai" | "luat"). AI lỗi giữa chừng thì chuyển sang luật, nói rõ trong nhật ký."""
    if hoi_ai is not None:
        try:
            ds = nao.lap_va_soat(kho, hoi_ai, nk, tt)
            if ds:
                return ds + _bu_theo_luat(kho, ds, nk), "ai"
            ly_do_khong_ai = "không phương án nào của AI qua được soát."
        except (tro_ly.LoiAI, ValueError) as e:
            ly_do_khong_ai = str(e)[:250]
    nk(2, f"Chưa dùng được AI: {ly_do_khong_ai} Chuyển sang lập theo luật cố định.", "canh")
    ds = nao.theo_luat(kho)
    for p in ds:
        nk(2, f"Lập theo luật: {nao.mo_ta(kho, p)}")
    nk(2, f"Chuyển {len(ds)} phương án cho Phản biện.", "chuyen")
    nk(3, f"Soát luật {len(ds)} phương án: mã phòng, phường, ngày, năng lực, con số.")
    loi = nao.kiem(kho, ds)
    for p, sai in zip(ds, loi):
        nk(3, f"Bỏ {nao.mo_ta(kho, p)}: {'; '.join(sai)}" if sai else f"Đạt: {nao.mo_ta(kho, p)}", "canh" if sai else "dat")
    ds = [p for p, sai in zip(ds, loi) if not sai]
    tt(2, "xong", f"{len(ds)} phương án theo luật")
    tt(3, "xong", "Chỉ soát bằng luật, không có AI")
    return ds, "luat"


def _bao_cao_gom(kho: dict, nk) -> None:
    """Nhật ký của tác nhân Thu số liệu: đã mở nguồn nào, mỗi phòng bán ở đâu."""
    for chu in kho["moc"]:
        nk(1, chu, "tra")
    for ma, p in sorted(kho["phong"].items()):
        nhat = p["phuong_ban_nhieu"][0] if p["phuong_ban_nhieu"] else None
        nk(1, f"{ma}: {p['hd_90_ngay']} hợp đồng 90 ngày" + (f", nhiều nhất {nhat['phuong']} ({nhat['so_hd']})" if nhat else ""))
    co_nk = sum(1 for x in kho["phuong"].values() if x["nhat_ky"])
    chan = sum(1 for x in kho["phuong"].values() if x["tt_nang_luc"] in ("het_port", "qua_tai"))
    nk(1, f"Gom số của {len(kho['phuong'])} phường và {len(kho['phong'])} phòng: {co_nk} phường có nhật ký, {chan} phường chưa nên đẩy bán.", "dat")
    nk(1, "Chuyển hồ sơ phường cho Kiểm dữ liệu.", "chuyen")


def _bao_cao_dieu_phoi(kq: dict, nk) -> None:
    ds = kq["phuong_an"]
    dem = {m: sum(1 for p in ds if p["tin_cay"] == m) for m in ("Khá", "Trung bình", "Thấp")}
    nk(4, f"Chấm độ tin cậy theo nguồn đang có: {dem['Khá']} khá, {dem['Trung bình']} trung bình, {dem['Thấp']} thấp.")
    tin = tin_zalo(kq)
    if tin:
        nk(4, f"Soạn tin Zalo cho {len(ds)} phương án: {len(tin)} tin, {sum(len(str(t)) for t in tin)} ký tự.", "dat")
    nk(4, "Chờ Ban Giám đốc bấm gửi thử, chưa gửi cho ai.")


def _ghi_co_diem_dung(lan_id: int):
    """`ghi` của một lượt: trước mỗi lần gọi AI và mỗi lần giao việc thì xem Ban Giám đốc có ra lệnh dừng không."""
    def nk(tac_nhan: int, chu: str, muc: str = "") -> None:
        if muc in ("ai", "chuyen"):
            lenh.diem_dung(lan_id, tac_nhan, ghi)
        ghi(lan_id, tac_nhan, chu, muc)
    return nk


def _lam(lan_id: int, now: datetime, hoi_ai, ly_do_khong_ai: str) -> tuple[str, dict]:
    """Bảy bước theo `THU_TU`. Trả (nguồn phương án, kết quả)."""
    nk = _ghi_co_diem_dung(lan_id)
    tt = lambda tac_nhan, ma, chu: trang_thai(lan_id, tac_nhan, ma, chu)                      # noqa: E731
    tt(1, "dang", "Đang gom số")
    nk(1, "Mở hợp đồng Internet, số Dịch vụ khách hàng, Kỹ thuật và port, nhật ký thị trường.", "tra")
    kho = sl.thu(now)
    if kho is None or not kho["phong"]:
        raise LoiDoiAi("Chưa có hợp đồng nào để lập kế hoạch.")
    _bao_cao_gom(kho, nk)
    tt(1, "xong", f"{len(kho['phuong'])} phường, {len(kho['phong'])} phòng")
    du_lieu_nghi = kiem_du_lieu.chay_buoc(kho, now.date(), nk, tt)
    bai = hoc.chay_buoc(kho, now.date(), nk, tt)
    ds, nguon = _lap_phuong_an(kho, hoi_ai, ly_do_khong_ai, nk, tt)
    ds = nao.hoan_chinh(kho, ds)
    nk(3, f"Giao {len(ds)} phương án cho Quản trị rủi ro.", "chuyen")
    ds = rui_ro.chay_buoc(kho, ds, nk, tt)
    for p in ds:
        p["ly_do_ds"] = ly_do.dong(kho, p)                                  # lý do theo từng khối, cho tin Zalo
    tt(4, "dang", "Đang soạn tin")
    con = [p for p in sorted(kho["phong"]) if p not in {x["phong"] for x in ds}]
    kq = {"tu": kho["ngay"][0].isoformat(), "den": kho["ngay"][-1].isoformat(), "moc": kho["moc"], "thieu": kho["thieu"], "phuong_an": ds, "chua_co": con,
          "kiem": du_lieu_nghi[:40], "bai_hoc": bai[:40]}
    _bao_cao_dieu_phoi(kq, nk)
    tt(4, "xong" if ds else "loi", "Tin đã soạn, chưa gửi" if ds else "Không có phương án để gửi")
    return nguon, kq


def chay(lan_id: int, now: datetime, username: str, hoi_ai=None, ly_do_khong_ai: str = "Trợ lý AI chưa bật.") -> None:
    """Một lượt làm việc trọn vẹn. Lỗi bất ngờ được ghi vào nhật ký, không làm treo trang."""
    bat_dau_luc = gio_viet_nam()
    moc = _moc_chi_phi()
    try:
        nguon, kq = _lam(lan_id, now, hoi_ai, ly_do_khong_ai)
        kq["giay"] = max(0, int((gio_viet_nam() - bat_dau_luc).total_seconds()) - lenh.doc(lan_id)["tam_giay"])
        _ket_thuc(lan_id, "xong", nguon, kq, _chi_phi(moc, username))          # ghi sau cùng: trang ngừng hỏi khi thấy "xong"
    except lenh.DaDung as e:
        ghi(lan_id, _tac_nhan_dang_lam(lan_id), f"{e} Lượt này không có phương án.", "canh")
        _ket_thuc(lan_id, "dung", "", {}, _chi_phi(moc, username))
    except Exception as e:                                                            # noqa: BLE001 - chạy nền: mọi lỗi phải thành chữ trong nhật ký
        chu = str(e) if isinstance(e, LoiDoiAi) else f"Lỗi khi chạy ({type(e).__name__}). Báo lại để kiểm tra."
        if not isinstance(e, LoiDoiAi):
            import logging
            logging.getLogger(__name__).exception("Đội AI thị trường lỗi ở lượt %s", lan_id)
        ghi(lan_id, 1, chu, "loi")
        _ket_thuc(lan_id, "loi", "", {}, _chi_phi(moc, username))


def _tac_nhan_dang_lam(lan_id: int) -> int:
    with session_scope() as s:
        d = json.loads(s.get(TtDoiAi, lan_id).tac_nhan or "{}")
    return next((i for i in reversed(THU_TU) if d.get(str(i), {}).get("tt") == "dang"), 1)


def _ket_thuc(lan_id: int, tt: str, nguon: str, ket_qua: dict, chi_phi: float) -> None:
    with session_scope() as s:
        r = s.get(TtDoiAi, lan_id)
        r.trang_thai, r.nguon, r.ket_qua, r.chi_phi_usd, r.cap_nhat = tt, nguon, json.dumps(ket_qua, ensure_ascii=False, default=str), chi_phi, gio_viet_nam()


def bat_dau(user, now: datetime, nen: bool = True) -> int:
    """Mở lượt mới và chạy (mặc định ở luồng riêng để trang không phải chờ). Trả mã lượt."""
    lan_id = tao_lan(user, now)
    try:
        ch = tro_ly.kiem_tra(user)
        hoi_ai, ly_do = _hoi_that(ch, user.username), ""
    except tro_ly.LoiAI as e:
        hoi_ai, ly_do = None, str(e)
    tham_so = (lan_id, now, user.username, hoi_ai, ly_do)
    if nen:
        threading.Thread(target=chay, args=tham_so, daemon=True, name=f"doi-ai-{lan_id}").start()
    else:
        chay(*tham_so)
    return lan_id


# ------------------------------------------------------------------ Điều phối: tin Zalo (đợt 1 chỉ gửi thử)
def _ngan(chu: str, n: int) -> str:
    return chu if len(chu) <= n else chu[:n - 1].rstrip() + "…"


def tin_zalo(kq: dict) -> list:
    """Một hay nhiều tin (mỗi tin không quá giới hạn của Zalo), không cắt ngang một phương án."""
    from app import ban_tin as bt
    ds = kq.get("phuong_an") or []
    if not ds:
        return []
    ngay = lambda iso: f"{iso[8:10]}/{iso[5:7]}"                                                  # noqa: E731
    dau = bt._Soan().them(f"KẾ HOẠCH ĐI THỊ TRƯỜNG {ngay(kq['tu'])}-{ngay(kq['den'])} (BẢN THỬ)", "b", bt.CO_TIEU_DE, "c_0072bc")
    goc = (os.environ.get("APP_URL") or "").strip().rstrip("/")
    cuoi = bt._Soan().them("\n\nBản gửi thử, chưa nhận lệnh trả lời.", bt.CO_NHO, "c_667789")
    if goc:
        cuoi.them(f"\nXem đủ: {goc}/dithitruong", bt.CO_NHO, "c_0072bc")
    khoi = []
    for i, p in enumerate(ds, 1):
        s = bt._Soan().them(f"\n\n{i}. {p['phong']} · {p['phuong']}{' · ' + p['pop'] if p.get('pop') else ''} · {p['ngay_chu']}", "b")
        s.them(f"\nViệc: {p['loai_ten']} ({', '.join(p['cach_ten']).lower()}).")
        ld = p.get("ly_do_ds")
        if ld:                                                  # lượt cũ chưa có lý do theo khối thì dùng câu "Vì" ngắn
            s.them(f"\nVì sao đi POP này: {ld['mo']}")
            for m in ld["muc"]:
                s.them(f"\n• {m['nhan']}: {_ngan(m['chu'], 330)}")
        else:
            s.them(f"\nVì: {_ngan(p['vi_sao'], 170)}")
        if p.get("rui_ro_muc") in ("cao", "vua") and not (ld and "Chưa rõ còn port" in p["rui_ro_ds"][0]):      # dòng Hạ tầng đã nói điều này
            s.them(f"\nLưu ý: {_ngan(p['rui_ro_ds'][0], 160)}", bt.CO_NHO, "c_667789")
        s.them(f"\nĐộ tin cậy: {p['tin_cay'].lower()}" + (f" (thiếu: {_ngan(', '.join(p['thieu']), 110)})" if p["thieu"] else ""), bt.CO_NHO, "c_667789")
        khoi.append(s)
    tin, hien = [], list(dau.phan)
    for k in [*khoi, cuoi]:
        if len("".join(c for c, _ in hien + k.phan)) > bt.TOI_DA_KY_TU and len(hien) > 1:
            tin.append(hien)
            hien = [("KẾ HOẠCH ĐI THỊ TRƯỜNG (tiếp)", ("b",))]
        hien = hien + k.phan
    tin.append(hien)
    ra = []
    for phan in tin:
        s = bt._Soan()
        s.phan = phan
        ra.append(s.xong())
    return ra


def nguoi_nhan_thu() -> list[dict]:
    """Người có thể nhận bản thử: người nhận loại Ban Giám đốc đang bật ở Quản trị → Bản tin Zalo. Không trả chat_id ra ngoài."""
    from app import ban_tin as bt
    return [{"label": r["ten"], "value": r["id"]} for r in bt.ds_nguoi_nhan("bgd", chi_bat=True)]


def gui_thu(user, lan_id: int, nguoi_nhan_id) -> str:
    from app import ban_tin as bt, zalo_bot
    _chan(user)
    lan = moi_nhat()
    if lan is None or lan["id"] != int(lan_id or 0) or lan["trang_thai"] != "xong":
        raise LoiDoiAi("Kế hoạch này không còn là bản mới nhất. Tải lại trang rồi gửi.")
    nguoi = next((r for r in bt.ds_nguoi_nhan("bgd", chi_bat=True) if str(r["id"]) == str(nguoi_nhan_id)), None)
    if nguoi is None:
        raise LoiDoiAi("Chọn người nhận bản thử.")
    tin = tin_zalo(lan["ket_qua"])
    if not tin:
        raise LoiDoiAi("Chưa có phương án nào để gửi.")
    try:
        for t in tin:
            zalo_bot.gui_tin_du_phong(str(nguoi["chat_id"]), t)
    except zalo_bot.LoiZalo as e:
        ghi(lan["id"], 4, f"Gửi thử cho {nguoi['ten']} không được: {e}", "loi")
        raise LoiDoiAi(f"Không gửi được: {e}") from None
    ghi(lan["id"], 4, f"Đã gửi thử {len(tin)} tin Zalo cho {nguoi['ten']}.")
    trang_thai(lan["id"], 4, "xong", f"Đã gửi thử cho {nguoi['ten']}"[:120])
    with session_scope() as s:
        s.add(AuditLog(username=user.username, action="di_thi_truong_ai_gui_thu", detail=f"{len(tin)} tin cho {nguoi['ten']}"[:200]))
    return f"Đã gửi {len(tin)} tin thử cho {nguoi['ten']}."
