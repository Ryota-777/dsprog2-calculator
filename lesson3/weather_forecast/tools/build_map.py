"""都道府県のGeoJSONを、アプリで描ける画面座標のJSONに変換する"""
import json
import math
import sys

from shapely.geometry import Polygon, shape
from shapely.affinity import translate

SRC, OUT = sys.argv[1], sys.argv[2]
W = 620                      # 地図の横幅(px)
COS = math.cos(math.radians(36))
OKINAWA_SHIFT = (6.5, 14.5)  # 沖縄を左上の枠に移す量（経度, 緯度）

feats = json.load(open(SRC, encoding="utf-8"))["features"]


def office_code(pref_id):
    return {1: "016000", 46: "460100", 47: "471000"}.get(pref_id, f"{pref_id:02d}0000")


prefs = []
for f in feats:
    pid = f["properties"]["id"]
    name = f["properties"]["nam_ja"]
    geom = shape(f["geometry"])
    polys = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]
    if pid == 13:   # 東京：小笠原などの遠い島は除く
        polys = [p for p in polys if p.centroid.y > 33.8]
    if pid == 46:   # 鹿児島：奄美より南の小島は除く
        polys = [p for p in polys if p.centroid.y > 27]
    biggest = max(polys, key=lambda p: p.area)
    polys = [p for p in polys if p.area > 0.004 or p is biggest]
    if pid == 47:
        polys = [translate(p, *OKINAWA_SHIFT) for p in polys]
        biggest = max(polys, key=lambda p: p.area)
    prefs.append((pid, name, polys, biggest))

minx = min(p.bounds[0] for _, _, ps, _ in prefs for p in ps)
maxx = max(p.bounds[2] for _, _, ps, _ in prefs for p in ps)
miny = min(p.bounds[1] for _, _, ps, _ in prefs for p in ps)
maxy = max(p.bounds[3] for _, _, ps, _ in prefs for p in ps)
pad = 0.2
scale = W / ((maxx - minx + 2 * pad) * COS)
H = int((maxy - miny + 2 * pad) * scale)


def to_px(lon, lat):
    return (round((lon - minx + pad) * COS * scale, 1), round((maxy + pad - lat) * scale, 1))


out = {"width": W, "height": H, "prefs": []}
for pid, name, polys, biggest in sorted(prefs):
    rings = []
    for p in polys:
        p = p.simplify(0.012, preserve_topology=True)
        if p.is_empty or not isinstance(p, Polygon):
            continue
        pts = [to_px(x, y) for x, y in p.exterior.coords]
        if len(pts) >= 4:
            rings.append([v for xy in pts for v in xy])
    lp = biggest.representative_point()
    out["prefs"].append({
        "id": pid,
        "name": name,
        "code": office_code(pid),
        "label": list(to_px(lp.x, lp.y)),
        "rings": rings,
    })

# 沖縄の枠
oki = [p for pid, _, ps, _ in prefs if pid == 47 for p in ps]
ox0, oy0 = to_px(min(p.bounds[0] for p in oki) - 0.3, max(p.bounds[3] for p in oki) + 0.3)
ox1, oy1 = to_px(max(p.bounds[2] for p in oki) + 0.3, min(p.bounds[1] for p in oki) - 0.3)
out["okinawa_box"] = [ox0, oy0, ox1, oy1]
# 画面座標 -> 経度・緯度 に戻すための情報（雨雲レーダーの地図で使う）
out["proj"] = {"minx": minx, "maxy": maxy, "pad": pad, "cos": COS, "scale": scale,
               "okinawa_shift": list(OKINAWA_SHIFT)}

json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(W, H, len(out["prefs"]), sum(len(r) for p in out["prefs"] for r in p["rings"]) // 2, "points")
