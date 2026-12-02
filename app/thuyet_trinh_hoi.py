"""Hỏi thêm về một slide của "Thuyết trình AI" (chủ app 02/12/2026: câu trả lời phải được ĐỌC thành tiếng và kèm một slide bổ sung ngắn).

Trả lời bằng đúng bộ công cụ của Fox (`tro_ly_du_lieu`: mọi truy vấn và quyền đi qua `chay_cong_cu`, ở đây không tự viết truy vấn nào), kèm ngữ cảnh slide đang xem. AI viết
một lần: đoạn lời nói ngắn, rồi khối `===SLIDE===` gồm tiêu đề và vài gạch đầu dòng. Gạch đầu dòng chỉ được lên slide khi MỌI con số trong đó có trong số liệu đã đưa cho AI hoặc
công cụ đã trả về (`kiem_so`). Câu hỏi "vì sao" về một phòng thì code vẽ thêm biểu đồ ai tăng ai giảm so cùng kỳ (số do hệ thống tính).
"""
from __future__ import annotations

import json
import re

from app import thuyet_trinh as tt, thuyet_trinh_ve as ve, tro_ly, tro_ly_du_lieu as dl
from app.tro_ly_dieu_hanh_nd import kiem_so

TOI_DA_SU_THAT = 6000                        # cắt phần số liệu của slide đưa vào hỏi đáp
TOI_DA_Y = 4                                 # gạch đầu dòng của slide bổ sung
TOI_DA_CHU_Y = 130
TOI_DA_NGUOI_BIEU_DO = 8

Y_NGUYEN_NHAN = re.compile(r"vì sao|tại sao|do đâu|nguyên nhân|lý do|phân tích|vấn đề gì|sao lại|tại làm sao", re.I)
_VACH = re.compile(r"\n?[ \t]*[=#*\-]{2,}[ \t]*SLIDE[ \t]*[=#*\-]{2,}[ \t]*\n?", re.I)

LOI_DAN_NOI = (
    "\n\nĐANG THUYẾT TRÌNH BẰNG GIỌNG NÓI (quy định này GHI ĐÈ mọi quy định về độ dài và định dạng ở trên): trả lời bằng LỜI NÓI tự nhiên, liền mạch như một chuyên gia đang giải thích "
    "trước phòng họp. KHÔNG markdown, KHÔNG gạch đầu dòng trong phần nói, KHÔNG ngoặc đơn, KHÔNG ký hiệu % + = /; nói 'phần trăm', 'tăng', 'giảm'. Phần nói NGẮN, khoảng 50 đến 90 từ. "
    "Nói thẳng câu trả lời và nhận định của em trước (đáng lo hay đáng mừng, vì sao), rồi mới dẫn một đến ba con số làm chứng; không đọc lại những gì slide đang hiện. "
    "Câu hỏi 'vì sao / nguyên nhân / do đâu': trả lời bằng kết quả phân tích nguyên nhân (đã được tra sẵn bên dưới, hoặc TỰ gọi công cụ phan_tich_nguyen_nhan cho đúng phòng), nêu hai nguyên nhân lớn nhất kèm số, rồi việc nên làm. "
    "Câu hỏi giải thích một con số trên slide thì giải thích con số đó nghĩa là gì và vì sao quan trọng bằng chính số liệu của slide, chỉ gọi công cụ khi cần đào sâu hơn slide. "
    "TỰ tra số cần thiết rồi trả lời: TUYỆT ĐỐI không bảo người nghe 'cần phân tích thêm', 'cần dùng công cụ', 'hãy yêu cầu tra'; không nhắc tên công cụ. "
    "Chỉ khi tra rồi mà số liệu vẫn không cho biết thì nói 'số liệu chưa cho biết lý do'. Không nói 'slide' trừ khi người hỏi nhắc tới.\n"
    "SAU phần nói, xuống dòng và viết thêm một slide bổ sung ĐÚNG khuôn này (khuôn này không được đọc thành tiếng):\n"
    "===SLIDE===\nTiêu đề: <tối đa 8 từ>\n- <ý chính, tối đa 18 từ, có số liệu>\n- <ý chính>\n- <việc nên làm>\n"
    "Slide có 2 đến 4 ý, chỉ nêu điều MỚI so với slide đang xem, số viết bằng chữ số và phải chép đúng từ số liệu đã có.")


def _ngu_canh_slide(bai: dict, i: int) -> str:
    s = bai["slides"][i]
    so = json.dumps(s["su_that"], ensure_ascii=False, default=str)[:TOI_DA_SU_THAT]
    return (f"\n\nĐANG XEM SLIDE {i + 1}/{len(bai['slides'])}: {s['tieu_de']} (số liệu tới ngày {bai['ngay_hien']}).\nCác ý hiển thị trên slide:\n"
            + "\n".join(f"- {d}" for d in s["diem"]) + f"\nSố liệu của slide (JSON): {so}\nCâu hỏi 'cái này', 'phòng này', 'con số này' là nói về slide đang xem.")


def _phong_trong_cau(cau: str) -> str | None:
    """Mã phòng được nhắc trong câu hỏi (IBB5, "B5", tên phòng như Tam Kỳ); không có thì None."""
    from app.org import phong_order
    chu = cau.lower()
    m = re.search(r"\b(?:ibb|b)\s*(\d)\b", chu)
    ds = list(phong_order())
    if m:
        for x in ds:
            if x["code"].lower() == f"ibb{m.group(1)}":
                return x["code"]
    for x in sorted(ds, key=lambda x: -len(x["ten"])):
        if len(x["ten"]) >= 4 and x["ten"].lower() in chu:
            return x["code"]
    return None


def _phong_cua_cau(bai: dict, i: int, cau: str) -> str | None:
    """Phòng của câu hỏi: phòng nêu trong câu được ưu tiên, không có thì phòng chính của slide đang xem."""
    return _phong_trong_cau(cau) or ((bai["slides"][i].get("phong_chinh") or {}).get("ma"))


def _tra_san_nguyen_nhan(user, bai: dict, i: int, cau: str) -> str:
    """Câu hỏi "vì sao..." thì tra SẴN chẩn đoán nguyên nhân của phòng được nhắc (hoặc phòng chính của slide) và đưa vào ngữ cảnh: không phụ thuộc việc AI có tự gọi công cụ hay không."""
    code = _phong_cua_cau(bai, i, cau) if Y_NGUYEN_NHAN.search(cau) else None
    if not code:
        return ""
    from app.fox_nguyen_nhan import nguyen_nhan
    try:
        van_ban = nguyen_nhan(user, bai["ngay"], code)
    except Exception:
        return ""
    return (f"\n\nKẾT QUẢ PHÂN TÍCH NGUYÊN NHÂN ĐÃ TRA SẴN cho phòng {code} (đã tách theo người, nguồn hợp đồng, tuần, đầu vào - đầu ra; dùng để trả lời, không cần tra lại):\n{van_ban[:9000]}")


def lam_sach_noi(chu: str) -> str:
    """Chữ trả lời của AI -> chữ hiển thị và đọc: bỏ markdown, gộp dòng, không còn gạch đầu dòng."""
    from app.zalo_gia_ai import bo_markdown
    chu = bo_markdown(tro_ly.lam_sach(chu or ""))
    chu = re.sub(r"^\s*•\s*", "", chu, flags=re.M)
    chu = re.sub(r"\s*\n+\s*", " ", chu).strip()
    ten = re.escape(str(tro_ly.cau_hinh().get("ten") or "Fox"))
    return re.sub(rf"\s*[-—–]*\s*(?:{ten}|Fox)\.?\s*$", "", chu).strip()            # bỏ chữ ký nhân vật cuối câu trả lời


def tach(tho: str) -> tuple[str, str, list[str]]:
    """(phần nói, tiêu đề slide, các ý của slide) từ câu trả lời của AI; không có khối slide thì hai phần sau rỗng."""
    phan = _VACH.split(tho or "", maxsplit=1)
    if len(phan) == 1:
        return phan[0].strip(), "", []
    tieu_de, y = "", []
    for dong in phan[1].split("\n"):
        dong = dong.replace("**", "").strip()
        m = re.match(r"(?:#+\s*)?tiêu đề\s*[:：]\s*(.+)", dong, re.I)
        if m:
            tieu_de = m.group(1).strip(" .")
        elif re.match(r"(?:[-•*]|\d[.)])\s+", dong):
            y.append(re.sub(r"^(?:[-•*]|\d[.)])\s+", "", dong).strip())
    return phan[0].strip(), tieu_de, y


def y_da_kiem(y: list[str], nguon: dict) -> list[str]:
    """Chỉ giữ ý mà mọi con số trong đó có trong số liệu nguồn."""
    giu = [d for d in y if d and not re.search(r"đấu\s*nối", d, re.I) and kiem_so(d, tt.bang_kiem_so(nguon))]
    return [tt._cat(d, TOI_DA_CHU_Y) for d in giu[:TOI_DA_Y]]


def _bieu_do_nguoi(bai: dict, code: str) -> dict | None:
    """Ai tăng, ai giảm so cùng kỳ trong phòng `code` (những người chênh nhiều nhất), cùng quy tắc không xét trưởng phòng / người nghỉ / acc tạm như Báo cáo phòng."""
    import pandas as pd
    from app import bao_cao_phong as bcp
    try:
        ns = bcp.bang_nhan_su(bai["ngay"][:7], int(bai["ngay"][8:10]), code)
        ns = ns[ns["loai_dong"] == "data"]
        if "khong_xet" in ns:
            ns = ns[ns["khong_xet"].fillna("").eq("")]
        chenh = (pd.to_numeric(ns["online"], errors="coerce").fillna(0) - pd.to_numeric(ns["ck_online"], errors="coerce").fillna(0)).astype(int)
    except Exception:
        return None
    ds = sorted(((str(t), int(v)) for t, v in zip(ns["ho_ten"], chenh) if v), key=lambda x: -abs(x[1]))[:TOI_DA_NGUOI_BIEU_DO]
    ds.sort(key=lambda x: x[1])
    return ve.chenh_cung_ky([t for t, _ in ds], [v for _, v in ds]) if ds else None


def slide_bo_sung(bai: dict, i: int, cau: str, noi: str, tieu_de: str, y: list[str], nguon: dict) -> dict | None:
    """Slide ngắn cho câu vừa hỏi (chèn ngay sau slide đang xem). Không có ý nào qua kiểm số và cũng không có biểu đồ thì không tạo slide (chỉ đọc câu trả lời)."""
    goc = bai["slides"][i]
    cau_tra = [c.strip() for c in re.split(r"(?<=[.!?])\s+", noi) if re.search(r"\d", c)]
    diem = y_da_kiem(y, nguon) or y_da_kiem(cau_tra, nguon)
    code = _phong_cua_cau(bai, i, cau) if Y_NGUYEN_NHAN.search(cau) else None
    hinh = _bieu_do_nguoi(bai, code) if code else None
    if not diem and not hinh:
        return None
    if hinh:
        diem = diem or ["Biểu đồ: online của từng người trong phòng, hơn hoặc kém cùng kỳ tháng trước."]
    goc_so = goc.get("su_that_goc") or goc["su_that"]
    stt = sum(1 for s in bai["slides"] if s["id"].startswith("hoi_")) + 1
    ten = tieu_de or tt._cat(cau.strip().rstrip("?"), 60)
    return {"id": f"hoi_{stt}", "tieu_de": f"Hỏi thêm: {tt._cat(ten, 70)}", "kpi": [], "hinh": hinh, "bang": None, "diem": diem,
            "su_that": {"cau_hoi": cau.strip()[:200], "cau_tra_loi": noi, "slide_goc": goc_so}, "su_that_goc": goc_so, "loi_noi": noi, "nguon_loi": "hoi",
            "phong_chinh": {"ma": code, "ten": code} if code else goc.get("phong_chinh")}


def hoi(user, bai: dict, i: int, cau_hoi: str, lich_su: list[dict]) -> tuple[str, dict | None]:
    """Trả lời `cau_hoi` về slide thứ `i`: (lời trả lời để đọc, slide bổ sung hoặc None). Ném `tro_ly.LoiAI` (câu tiếng Việt) nếu AI không dùng được."""
    i = max(0, min(int(i), len(bai["slides"]) - 1))
    cau = cau_hoi.strip()[:500]
    co_dinh, thay_doi = dl.ngu_canh_chat(user, "/", {})
    tra_san = _tra_san_nguyen_nhan(user, bai, i, cau)
    tra_cuu: list[str] = []

    def chay(ten, tham_so):
        kq = dl.chay_cong_cu(user, ten, tham_so)
        tra_cuu.append(str(kq))
        return kq
    tho = tro_ly.chat(user, lich_su[-6:], cau, (co_dinh, thay_doi + _ngu_canh_slide(bai, i) + tra_san + LOI_DAN_NOI), dl.cong_cu(user), chay)
    noi, tieu_de, y = tach(tho)
    noi = lam_sach_noi(noi or " ".join(d.rstrip(".") + "." for d in y))
    goc = bai["slides"][i]
    nguon = {"slide": goc["su_that"], "diem": goc["diem"], "tra_san": tra_san, "cong_cu": tra_cuu, "ngay": bai["ngay_hien"]}
    return noi, slide_bo_sung(bai, i, cau, noi, tieu_de, y, nguon)
