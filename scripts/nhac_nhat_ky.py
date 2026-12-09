"""Một lượt nhắc ghi Nhật ký thị trường; đồng hồ trên máy chủ gọi mỗi 15 phút (`deploy/may_chu.sh`).
`--kho` = chỉ in các tin đang tới lượt, không gửi, không ghi gì."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.thi_truong import nhac_nhat_ky  # noqa: E402
from app.thoi_gian import gio_viet_nam  # noqa: E402

if __name__ == "__main__":
    kho = "--kho" in sys.argv[1:]
    kq = nhac_nhat_ky.chay(kho=kho)
    if kho:
        for t in kq["tin"]:
            print(f"--- {t['moc']} -> {t['nguoi']}\n{t['chu']}")
        print(f"{len(kq['tin'])} tin đang tới lượt.")
    elif kq["gui"] or kq["loi"]:
        print(f"{gio_viet_nam():%d/%m %H:%M} gửi {kq['gui']} tin, lỗi {kq['loi']}")
