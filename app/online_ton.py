"""Liên kết Theo dõi Online (app/online_ca.py) với Nhập tồn (app/nhap_ton.py) - chủ app chốt 12/10/2026, để hai nơi cùng một sự thật:

- Ca có mốc "Hẹn thi công" đúng NGÀY đang xem (theo Nhập tồn) mà chưa có ca trong Theo dõi Online thì phải nhắc sale xếp khung giờ (`hen_cho_ngay`),
  (chỉ nhắc, không còn tính vào số ca "thiếu giờ": cảnh báo đó đã bỏ cùng liên kết với bảng số, 13/10/2026).
- Sale thêm ca vào một ngày nhưng Nhập tồn đang hẹn / trả về NGÀY KHÁC thì PHẢI hỏi lại trước (`xung_dot`); đồng ý thì ca được thêm và ngày hẹn
  ở Nhập tồn tự đổi theo (`dong_bo_hen`). Chưa có mốc nào ở Nhập tồn thì tự điền Hẹn thi công theo ngày của ca (không cần hỏi).
- GHI CHÚ liên kết HAI CHIỀU (chủ app 13/10/2026, để sale khỏi nhập lại): ghi chú của ca ở Theo dõi Online và "Ghi chú tình trạng" ở Nhập tồn là CÙNG MỘT chữ.
  Sửa bên nào thì bên kia đổi theo (`ca_sang_ton` / `online_ca.ghi_chu_tu_ton`, bản ghi sau cùng thắng). Ca mới tạo mà không gõ ghi chú thì lấy sẵn ghi chú Nhập tồn;
  gõ ghi chú riêng cho ca mới khi Nhập tồn đã có chữ thì NỐI vào cuối (`gop_ghi_chu`) để không xoá lịch sử tình trạng đã ghi. Mã không có trong tồn thì bỏ qua.
- Dời ca sang ngày khác thì Nhập tồn tự đổi ngày hẹn theo ngày mới. Ca bấm "Đã online" thì phương án ở Nhập tồn thành "Đã triển khai" (chờ file
  Internet về); bỏ "Đã online" thì trả về "Đang chờ triển khai" (chỉ khi phương án đang là Đã triển khai).
HĐ không còn trong danh sách tồn (đã online theo file, hoặc mã lạ) thì bỏ qua, không báo lỗi. Ghi vào Nhập tồn luôn đi qua `nhap_ton.luu` nên
cũng có nhật ký như sale tự sửa ở trang Nhập tồn.
"""
from __future__ import annotations

from datetime import date

import pandas as pd
from sqlalchemy import select

from app import bao_cao_ngay as bc
from app import nhap_ton as nt
from app.db import session_scope
from app.models import OnlineCa, TonTheoDoi

PA_CHO = "Đang chờ triển khai"


def noi_ton(phong: list[str]) -> bool:
    """Phòng có nối Nhập tồn không. Nhóm IBB8 (Phòng Online) từng KHÔNG nối (chốt 10/11/2026), nay nối khi `rules.yml` → `phong_online.nhap_ton` bật (CEO 18/12/2026):
    mọi hàm dưới đây bỏ qua khi không nối."""
    from app import phong_online as po
    return bc.PHONG_ONLINE not in phong or po.nhap_ton_bat()


def tu_dong(phong: list[str]) -> bool:
    """Nhóm IBB8: điền ngày triển khai (Hẹn thi công) ở Nhập tồn là ca TỰ HIỆN ở Theo dõi Online, không phải bấm "Thêm tất cả" (CEO 18/12/2026). Phòng khác (IBB7) giữ cách cũ."""
    return bc.PHONG_ONLINE in phong and noi_ton(phong)


def _moc(mas) -> dict[str, dict]:
    """Mốc đang ghi ở Nhập tồn của các mã: {ma: {loai, ngay (date | None), pa}}."""
    nt.dam_bao_bang()
    mas = list(mas)
    if not mas:
        return {}
    with session_scope() as s:
        return {r.hop_dong: {"loai": r.loai_moc, "ngay": r.ngay_moc, "pa": r.phuong_an}
                for r in s.execute(select(TonTheoDoi).where(TonTheoDoi.hop_dong.in_(mas))).scalars()}


def ghi_chu_ton(mas, phong: list[str] | None = None) -> dict[str, str]:
    """Ghi chú tình trạng đang có ở Nhập tồn của các mã (chỉ mã đã có chữ)."""
    mas = list(mas)
    if not mas or (phong is not None and not noi_ton(phong)):
        return {}
    nt.dam_bao_bang()
    with session_scope() as s:
        return {r.hop_dong: r.ghi_chu for r in s.execute(select(TonTheoDoi).where(TonTheoDoi.hop_dong.in_(mas))).scalars() if r.ghi_chu}


def gop_ghi_chu(co_san: str, moi: str) -> str:
    """Ghi chú của ca mới: bỏ trống thì lấy sẵn chữ Nhập tồn; có gõ thì nối vào cuối chữ đã có (không xoá lịch sử). Quá dài thì giữ riêng chữ vừa gõ."""
    co_san, moi = (co_san or "").strip(), (moi or "").strip()
    if not moi or moi in co_san:
        return co_san
    if not co_san:
        return moi
    gop = f"{co_san} · {moi}"
    return gop if len(gop) <= nt.GHI_CHU_TOI_DA else moi


def ca_sang_ton(ma: str, ghi_chu: str, phong: list[str], ai: str) -> None:
    """Chép ghi chú của ca sang "Ghi chú tình trạng" ở Nhập tồn (giống chữ thì thôi). HĐ không còn trong tồn thì bỏ qua."""
    if not noi_ton(phong):
        return
    gc = (ghi_chu or "").strip()
    if gc == ghi_chu_ton([ma]).get(ma, ""):
        return
    try:
        nt.luu(ma, {"ghi_chu": gc}, list(phong), ai, ghi_ten=ai)
    except nt.LoiNhapTon:
        return


def _ton(phong: list[str]):
    if not noi_ton(phong):
        return pd.DataFrame(columns=["hop_dong"])
    return nt.ton_cua(list(phong))


def hen_cho_ngay(phong: list[str], ngay: date) -> dict[str, list[dict]]:
    """Ca hẹn thi công đúng `ngay` theo Nhập tồn mà CHƯA có ca ở Theo dõi Online hôm đó: {acc_norm: [{ma, ton}]}. Bỏ ca đã chọn Huỷ / Đã triển khai."""
    ton = _ton(phong)
    if ton.empty:
        return {}
    nt.dam_bao_bang()
    with session_scope() as s:
        hen = {r.hop_dong: r.phuong_an for r in s.execute(select(TonTheoDoi).where(TonTheoDoi.loai_moc == "hen", TonTheoDoi.ngay_moc == ngay)).scalars()}
        # ca đã dời sang ngày khác (doi_mai) không còn trên bảng nên KHÔNG tính là "đã có ca": Nhập tồn hẹn lại đúng ngày đó thì phải nhắc (chủ app 13/10/2026)
        co = set(s.execute(select(OnlineCa.ma_hd).where(OnlineCa.ngay == ngay, OnlineCa.phong_code.in_(phong), OnlineCa.trang_thai != "doi_mai")).scalars())
    ton = ton[ton.hop_dong.isin([m for m, pa in hen.items() if pa not in (nt.PA_HUY, nt.PA_DA_TRIEN_KHAI)]) & ~ton.hop_dong.isin(co)]
    ton = ton.assign(acc=nt._acc(ton)[1]) if len(ton) else ton
    out: dict[str, list[dict]] = {}
    for r in ton.sort_values("so_ngay_cho", ascending=False).itertuples():
        out.setdefault(r.acc, []).append({"ma": r.hop_dong, "ton": int(r.so_ngay_cho or 0)})
    return out


def xung_dot(mas, ngay: date, phong: list[str]) -> list[dict]:
    """Mã (còn tồn) mà Nhập tồn đang hẹn / trả về vào NGÀY KHÁC `ngay`: [{ma, loai, ngay: iso}]. Mã chưa có mốc hoặc đã khớp ngày thì không xung đột."""
    mas = list(mas)
    if not mas:
        return []
    ton = _ton(phong)
    con = set(ton.hop_dong) if not ton.empty else set()
    moc = _moc(m for m in mas if m in con)
    return [{"ma": m, "loai": x["loai"], "ngay": x["ngay"].isoformat()} for m, x in moc.items()
            if x["ngay"] is not None and x["loai"] in ("hen", "tra_ve") and (x["loai"] != "hen" or x["ngay"] != ngay)]


def lech_ngay(ca: list[dict], ngay: date, phong: list[str]) -> dict[str, dict]:
    """Ca đang trên bảng mà Nhập tồn ghi ngày hẹn khác ngày của ca: {ma: {loai, ngay: iso}} (để hiện nhãn lệch trên thẻ)."""
    return {x["ma"]: {"loai": x["loai"], "ngay": x["ngay"]} for x in xung_dot([c["ma"] for c in ca], ngay, phong)}


def dong_bo_hen(mas, ngay: date, phong: list[str], ai: str) -> int:
    """Đặt mốc Hẹn thi công `ngay` ở Nhập tồn cho các mã (bỏ qua mã đã khớp hoặc không còn tồn). Trả số mã đã sửa."""
    mas = list(mas)
    if not mas or not noi_ton(phong):
        return 0
    moc = _moc(mas)
    n = 0
    for ma in mas:
        x = moc.get(ma)
        if x and x["loai"] == "hen" and x["ngay"] == ngay:
            continue
        try:
            nt.luu(ma, {"loai_moc": "hen", "ngay_moc": ngay.isoformat()}, list(phong), ai, ghi_ten=ai)
            n += 1
        except nt.LoiNhapTon:
            continue                                      # đã online theo file hoặc mã không có trong tồn
    return n


def dong_bo_tt(ma: str, tt: str, phong: list[str], ai: str) -> None:
    """Ca đổi trạng thái: Đã online -> phương án "Đã triển khai"; bỏ Đã online -> về "Đang chờ triển khai" nếu đang là Đã triển khai."""
    if not noi_ton(phong):
        return
    x = _moc([ma]).get(ma)
    if tt == "da_online":
        pa = nt.PA_DA_TRIEN_KHAI
    elif x and x["pa"] == nt.PA_DA_TRIEN_KHAI:
        pa = PA_CHO
    else:
        return
    if x and x["pa"] == pa:
        return
    try:
        nt.luu(ma, {"phuong_an": pa}, list(phong), ai, ghi_ten=ai)
    except nt.LoiNhapTon:
        return


# ------------------------------------------------------------------ nhóm IBB8: ca tự hiện từ Nhập tồn (CEO 18/12/2026)
AI_TU_DONG = "Nhập tồn (tự động)"
_TRE_TU_DONG = 15                                   # giây: nhịp tự nạp của bảng không được kéo theo một lượt đọc Nhập tồn mỗi lần
_lan_cuoi: dict[tuple, float] = {}


def tu_tao_ca(phong: list[str], ngay: date, ai: str = AI_TU_DONG) -> int:
    """HĐ mà Nhập tồn hẹn thi công đúng `ngay` (từ hôm nay tới ngày xa nhất) mà chưa có ca thì tạo ca ở khung "Chưa hẹn giờ" cho đúng người bán, ghi chú lấy từ Nhập tồn.
    Bỏ HĐ đã chọn Huỷ / Đã triển khai (cùng luật `hen_cho_ngay`). Chỉ nhóm IBB8. Trả số ca đã tạo."""
    from app import online_ca as oc
    if not tu_dong(phong) or not bc.hom_nay() <= ngay <= bc.ngay_xa_nhat():
        return 0
    n = 0
    for acc, ds in hen_cho_ngay(phong, ngay).items():
        try:
            n += len(oc.them_nhieu(" ".join(x["ma"] for x in ds), acc, "chua", phong, ai, ngay, xac_nhan=True, tu_dong=True)["them"])
        except oc.LoiOnline:
            continue                                  # người đó không còn trong danh sách nhân sự đang làm, hoặc mã đã có ca
    return n


def go_ca_da_huy(phong: list[str], ma: str | None = None, ai: str = AI_TU_DONG) -> int:
    """Ca còn sống (Dự kiến / Đang triển khai, từ hôm nay trở đi) của HĐ mà Nhập tồn đã chọn phương án Huỷ thì ẨN (xoá phiếu) để không tính vào số chờ / đã online
    (CEO 18/12/2026). Ca đã online thì giữ. Chỉ nhóm IBB8. `ma`: chỉ một HĐ. Trả số ca đã ẩn."""
    from app.auth import ghi_log_cho
    if not tu_dong(phong):
        return 0
    nt.dam_bao_bang()
    with session_scope() as s:
        huy = select(TonTheoDoi.hop_dong).where(TonTheoDoi.phuong_an == nt.PA_HUY)
        if ma:
            huy = huy.where(TonTheoDoi.hop_dong == ma)
        rows = s.execute(select(OnlineCa).where(OnlineCa.ma_hd.in_(huy), OnlineCa.phong_code.in_(phong), OnlineCa.ngay >= bc.hom_nay(),
                                                OnlineCa.trang_thai.in_(("du_kien", "dang_lam")))).scalars().all()
        dau = [(r.ma_hd, r.ngay) for r in rows]
        for r in rows:
            s.delete(r)
    for m, d in dau:
        ghi_log_cho(ai, "online_xoa", f"{m} {d:%d/%m/%Y} ONLINE (Nhập tồn đã chọn Huỷ)")
    return len(dau)


def dong_bo_tu_ton(phong: list[str], ngay: date, ep: bool = False) -> None:
    """Ẩn ca đã huỷ + tạo ca còn thiếu từ Nhập tồn cho `ngay`. Không ném lỗi (không được làm hỏng mục / bảng đang nạp). `ep=False`: nhiều lần gọi liền nhau chỉ chạy một lần mỗi `_TRE_TU_DONG` giây."""
    import logging
    import time
    if not tu_dong(phong):
        return
    khoa = (tuple(phong), ngay)
    if not ep and time.monotonic() - _lan_cuoi.get(khoa, -1e9) < _TRE_TU_DONG:
        return
    _lan_cuoi[khoa] = time.monotonic()
    try:
        go_ca_da_huy(phong)
        nap_moc_tu_ca(phong)
        tu_tao_ca(phong, ngay)
    except Exception:                                  # noqa: BLE001
        logging.getLogger(__name__).exception("Không đồng bộ được ca từ Nhập tồn")


def huy_theo_ca(ma: str, phong: list[str], ai: str) -> None:
    """Sale bấm "Hủy ca" ở Theo dõi Online: nhóm IBB8 thì phương án ở Nhập tồn thành Huỷ (nếu không, ca sẽ tự hiện lại vì Nhập tồn vẫn hẹn ngày đó)."""
    if not tu_dong(phong):
        return
    try:
        nt.luu(ma, {"phuong_an": nt.PA_HUY}, list(phong), ai, ghi_ten=ai)
    except nt.LoiNhapTon:
        return                                         # không còn trong tồn (đã online theo file): không có gì để huỷ ở Nhập tồn


def _ca_song(phong: list[str], mas=None) -> set[str]:
    """Mã HĐ đang có ca CÒN SỐNG (không phải đã dời đi) từ hôm nay trở đi ở Theo dõi Online."""
    with session_scope() as s:
        q = select(OnlineCa.ma_hd).where(OnlineCa.phong_code.in_(phong), OnlineCa.trang_thai != "doi_mai", OnlineCa.ngay >= bc.hom_nay())
        if mas is not None:
            q = q.where(OnlineCa.ma_hd.in_(list(mas)))
        return set(s.execute(q).scalars())


def trong_ton(phong: list[str], mas) -> set[str]:
    """Trong các mã, những mã ĐANG là hợp đồng tồn của nhóm (đã có dòng ở Nhập tồn). Phòng không tự động thì rỗng."""
    if not tu_dong(phong):
        return set()
    ton = _ton(phong)
    return set(ton.hop_dong) & set(mas) if not ton.empty else set()


def nap_moc_tu_ca(phong: list[str], ai: str = AI_TU_DONG) -> int:
    """HĐ phát sinh đã có ca rồi mới vào tồn (file Internet sau): Nhập tồn chưa có mốc thì ghi Hẹn thi công theo ngày của ca, khỏi nhắc "chưa điền ngày" oan
    và để hai nơi cùng một sự thật. Chỉ ghi khi Nhập tồn CHƯA có mốc nào (đã có thì Nhập tồn là gốc). Trả số HĐ đã ghi."""
    if not tu_dong(phong):
        return 0
    ton = _ton(phong)
    if ton.empty:
        return 0
    with session_scope() as s:
        ca = s.execute(select(OnlineCa.ma_hd, OnlineCa.ngay).where(OnlineCa.phong_code.in_(phong), OnlineCa.ma_hd.in_(list(ton.hop_dong)),
                                                                    OnlineCa.trang_thai.in_(("du_kien", "dang_lam")), OnlineCa.ngay >= bc.hom_nay())
                       .order_by(OnlineCa.ngay)).all()
    moc, n = _moc([m for m, _ in ca]), 0
    for ma, ngay in dict(reversed(ca)).items():            # ngày sớm nhất thắng
        x = moc.get(ma)
        if x and x["loai"] and x["ngay"]:
            continue
        n += dong_bo_hen([ma], ngay, phong, ai)
    return n


def ca_theo_phuong_an(ma: str, phong: list[str], ai: str) -> int:
    """Sale chọn phương án "Đã triển khai" ở Nhập tồn thì ca còn sống của HĐ đó thành "Đã online" (chiều ngược của `dong_bo_tt`), khỏi bấm hai nơi. Trả số ca đã đổi."""
    from app import online_ca as oc
    if not tu_dong(phong) or (_moc([ma]).get(ma) or {}).get("pa") != nt.PA_DA_TRIEN_KHAI:
        return 0
    with session_scope() as s:
        ids = list(s.execute(select(OnlineCa.id).where(OnlineCa.ma_hd == ma, OnlineCa.phong_code.in_(phong), OnlineCa.ngay >= bc.hom_nay(),
                                                       OnlineCa.trang_thai.in_(("du_kien", "dang_lam")))).scalars())
    for i in ids:
        oc.doi_trang_thai(i, "da_online", phong, ai)
    return len(ids)


def roi_ton(phong: list[str], ca: list[dict]) -> list[int]:
    """Id ca (Dự kiến / Đang triển khai) mà HĐ ĐÃ TỪNG ở Nhập tồn (có dòng ghi) nhưng nay không còn trong tồn: thường là đã online theo file Internet, cũng có thể đã huỷ.
    Không tự đổi trạng thái (đoán sai là đếm sai số online), chỉ để trình duyệt nhắc sale xác nhận. HĐ phát sinh chưa từng vào tồn thì không nhắc.
    File tồn chưa nạp (rỗng) thì không nhắc, vì khi đó mọi HĐ đều "không còn trong tồn". Chỉ nhóm IBB8."""
    if not tu_dong(phong):
        return []
    song = [c for c in ca if c.get("tt") in ("du_kien", "dang_lam")]
    ton = _ton(phong)
    if not song or ton.empty:
        return []
    nt.dam_bao_bang()
    with session_scope() as s:
        tung = set(s.execute(select(TonTheoDoi.hop_dong).where(TonTheoDoi.hop_dong.in_([c["ma"] for c in song]))).scalars())
    con = set(ton.hop_dong)
    return [c["id"] for c in song if c["ma"] in tung and c["ma"] not in con]


def can_nhap(phong: list[str], ngay: date) -> dict[str, list[dict]]:
    """CẢNH BÁO: HĐ tồn của nhóm mà Nhập tồn chưa có ngày triển khai (`vi` = "chua"), hoặc đã hẹn mà quá ngày vẫn chưa online (`vi` = "qua"): {acc: [{ma, ton, vi}]}.
    Bỏ HĐ đã chọn Huỷ / Đã triển khai và HĐ ghi mốc Trả về (đã có hạn riêng ở Nhập tồn). Chỉ nhóm IBB8, chỉ khi xem hôm nay hoặc ngày sau."""
    if not tu_dong(phong) or ngay < bc.hom_nay():
        return {}
    ton = _ton(phong)
    if ton.empty:
        return {}
    moc, hom, out = _moc(ton.hop_dong), bc.hom_nay(), {}
    co_ca = _ca_song(phong, ton.hop_dong)                  # HĐ phát sinh đã xếp ca rồi mới vào tồn: đã có ngày, không nhắc
    ton = ton[~ton.hop_dong.isin(co_ca)]
    for r in ton.assign(acc=nt._acc(ton)[1]).sort_values("so_ngay_cho", ascending=False).itertuples():
        x = moc.get(r.hop_dong) or {}
        if x.get("pa") in (nt.PA_HUY, nt.PA_DA_TRIEN_KHAI) or (x.get("loai") == "tra_ve" and x.get("ngay")):
            continue
        if x.get("loai") == "hen" and x.get("ngay"):
            if x["ngay"] >= hom:
                continue
            vi = "qua"
        else:
            vi = "chua"
        out.setdefault(r.acc, []).append({"ma": r.hop_dong, "ton": int(r.so_ngay_cho or 0), "vi": vi})
    return out
