"""Đổi file ranh phường tải từ OpenStreetMap (Overpass, `out geom`) thành `assets/ranh_phuong.json` cho bản đồ nhiệt.

    python -I -X utf8 scripts/ranh_phuong.py <file tải về> assets/ranh_phuong.json

Câu hỏi đã dùng (CEO cho phép tải 08/12/2026):
    area["boundary"="administrative"]["admin_level"="4"]["name"="Thành phố Đà Nẵng"]->.a;
    rel(area.a)["boundary"="administrative"]["admin_level"="6"]; out geom;
Rút gọn THEO TỪNG ĐOẠN đường (đoạn chung của hai phường rút giống nhau) rồi mới ghép vòng, để hai phường kề nhau không hở mép.
Dữ liệu © OpenStreetMap contributors (giấy phép ODbL), bản đồ phải ghi nguồn.
"""
from __future__ import annotations

import json
import math
import sys

SAI_SO = 0.00012          # độ, khoảng 13 m


def _cach(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = 0.0 if not (dx or dy) else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def rut(diem: list) -> list:
    """Douglas-Peucker, giữ nguyên hai đầu."""
    giu, cho = {0, len(diem) - 1}, [(0, len(diem) - 1)]
    while cho:
        i, j = cho.pop()
        if j - i < 2:
            continue
        k = max(range(i + 1, j), key=lambda n: _cach(diem[n], diem[i], diem[j]))
        if _cach(diem[k], diem[i], diem[j]) > SAI_SO or diem[i] == diem[j]:
            giu.add(k)
            cho += [(i, k), (k, j)]
    return [diem[n] for n in sorted(giu)]


def ghep(doan: list[list]) -> list[list]:
    """Nối các đoạn có chung đầu mút thành những vòng khép kín."""
    vong, con = [], [list(d) for d in doan]
    while con:
        v = con.pop()
        while v[0] != v[-1]:
            for i, d in enumerate(con):
                if v[-1] in (d[0], d[-1]):
                    v += (d if d[0] == v[-1] else d[::-1])[1:]
                    con.pop(i)
                    break
            else:
                raise ValueError("ranh hở, không khép được vòng")
        vong.append(v)
    return vong


def doi(du_lieu: dict) -> dict:
    phuong = []
    for r in du_lieu["elements"]:
        doan = [rut([[round(p["lat"], 5), round(p["lon"], 5)] for p in m["geometry"]]) for m in r["members"] if m["type"] == "way" and m.get("role") == "outer"]
        vong = [v for v in ghep(doan) if len(v) >= 4]
        if vong:
            phuong.append({"ten": r["tags"]["name"], "vong": vong})
    return {"nguon": "© OpenStreetMap contributors, ODbL", "moc": du_lieu["osm3s"]["timestamp_osm_base"][:10], "phuong": sorted(phuong, key=lambda x: x["ten"])}


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        ra = doi(json.load(f))
    with open(sys.argv[2], "w", encoding="utf-8", newline="\n") as f:
        json.dump(ra, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(ra['phuong'])} phường, xã; {sum(len(v) for p in ra['phuong'] for v in p['vong'])} điểm; số OpenStreetMap ngày {ra['moc']}")
