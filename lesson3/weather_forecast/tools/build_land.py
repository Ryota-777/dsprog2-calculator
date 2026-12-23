"""周辺の国の陸地（Natural Earth）を日本付近だけ切り出して、経度・緯度のJSONにする"""
import json
import sys

from shapely.geometry import box, shape

SRC, OUT = sys.argv[1], sys.argv[2]
area = box(112, 18, 156, 50)
rings = []
for f in json.load(open(SRC, encoding="utf-8"))["features"]:
    g = shape(f["geometry"]).intersection(area)
    if g.is_empty:
        continue
    for p in getattr(g, "geoms", [g]):
        if p.geom_type != "Polygon" or p.area < 0.02:
            continue
        p = p.simplify(0.03, preserve_topology=True)
        rings.append([round(v, 3) for xy in p.exterior.coords for v in xy])
json.dump({"rings": rings}, open(OUT, "w"), separators=(",", ":"))
print(len(rings), "rings")
