"""Máy chủ khởi động bằng serve.py: lỗi ở đây làm sập cả app mà test giao diện không bắt được."""
from __future__ import annotations

import sys

import serve


def test_serve_main_chay_toi_buoc_mo_cong(monkeypatch):
    mo = []
    monkeypatch.setattr(sys, "argv", ["serve.py", "--host", "127.0.0.1"])
    monkeypatch.setattr(serve, "bat_ghi_log", lambda: None)
    monkeypatch.setattr(serve, "serve", lambda app, **kw: mo.append(kw["port"]))
    serve.main()
    assert mo == [8050]
