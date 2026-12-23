"""雨雲レーダー：気象庁の降水ナウキャストの画像を日本地図に重ねる"""
import datetime
import io
import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from PIL import Image, ImageDraw

TIMES_URL = "https://www.jma.go.jp/bosai/jmatile/data/nowc/targetTimes_N1.json"
TILE_URL = ("https://www.jma.go.jp/bosai/jmatile/data/nowc/"
            "{basetime}/none/{validtime}/surf/hrpns/{z}/{x}/{y}.png")

ZOOM = 5                         # 地図タイルのズームレベル（5で日本全体が4×3枚）
TILES_X = range(26, 30)
TILES_Y = range(11, 14)
LON_MIN, LON_MAX = 122.5, 148.5  # 切り取る範囲
LAT_MIN, LAT_MAX = 23.8, 46.2

# 降水の強さの色（気象庁の配色）
LEGEND = [
    ("#F2F2FF", "1未満"), ("#A0D2FF", "1〜5"), ("#218CFF", "5〜10"), ("#0041FF", "10〜20"),
    ("#FAF500", "20〜30"), ("#FF9900", "30〜50"), ("#FF2800", "50〜80"), ("#B40068", "80以上"),
]

JST = datetime.timezone(datetime.timedelta(hours=9))
_tile_cache = {}


def merc_px(lon, lat, z=ZOOM):
    """経度・緯度を、メルカトル図法の地図タイル全体での画素位置にする"""
    n = 256 * 2 ** z
    x = (lon + 180) / 360 * n
    lat_r = math.radians(lat)
    y = (1 - math.log(math.tan(lat_r) + 1 / math.cos(lat_r)) / math.pi) / 2 * n
    return x, y


ORIGIN_X, ORIGIN_Y = TILES_X.start * 256, TILES_Y.start * 256
CROP_X0, CROP_Y0 = merc_px(LON_MIN, LAT_MAX)
CROP_X1, CROP_Y1 = merc_px(LON_MAX, LAT_MIN)
CROP = tuple(round(v) for v in (CROP_X0 - ORIGIN_X, CROP_Y0 - ORIGIN_Y,
                                CROP_X1 - ORIGIN_X, CROP_Y1 - ORIGIN_Y))
WIDTH, HEIGHT = CROP[2] - CROP[0], CROP[3] - CROP[1]


def fetch_times(count=7, step=2):
    """直近の観測時刻を古い順に返す（step=2 なら10分おき）"""
    res = requests.get(TIMES_URL, timeout=10)
    res.raise_for_status()
    times = res.json()[: (count - 1) * step + 1: step]   # 新しい順に並んでいる
    return [t["validtime"] for t in reversed(times)]


def to_jst_label(validtime):
    """'20261222071000'（世界時）-> '12/22 16:10'（日本時間）"""
    t = datetime.datetime.strptime(validtime, "%Y%m%d%H%M%S").replace(tzinfo=datetime.timezone.utc)
    t = t.astimezone(JST)
    return f"{t.month}/{t.day} {t.hour:02d}:{t.minute:02d}"


def fetch_tile(validtime, x, y):
    key = (validtime, x, y)
    if key not in _tile_cache:
        url = TILE_URL.format(basetime=validtime, validtime=validtime, z=ZOOM, x=x, y=y)
        res = requests.get(url, timeout=10)
        res.raise_for_status()
        _tile_cache[key] = Image.open(io.BytesIO(res.content)).convert("RGBA")
    return _tile_cache[key]


def radar_layer(validtime):
    """ある時刻の雨雲の画像（日本付近を切り取ったもの）を作る"""
    mosaic = Image.new("RGBA", (256 * len(TILES_X), 256 * len(TILES_Y)), (0, 0, 0, 0))
    jobs = [(x, y) for x in TILES_X for y in TILES_Y]
    with ThreadPoolExecutor(max_workers=6) as pool:
        tiles = list(pool.map(lambda xy: fetch_tile(validtime, *xy), jobs))
    for (x, y), tile in zip(jobs, tiles):
        mosaic.paste(tile, ((x - TILES_X.start) * 256, (y - TILES_Y.start) * 256))
    return mosaic.crop(CROP)


def lonlat_rings(japan_map):
    """全国地図のデータ（画面座標）を経度・緯度に戻す"""
    p = japan_map["proj"]
    rings = []
    for pref in japan_map["prefs"]:
        sx, sy = p["okinawa_shift"] if pref["id"] == 47 else (0, 0)
        for flat in pref["rings"]:
            pts = []
            for x, y in zip(flat[0::2], flat[1::2]):
                lon = x / (p["cos"] * p["scale"]) + p["minx"] - p["pad"] - sx
                lat = p["maxy"] + p["pad"] - y / p["scale"] - sy
                pts.append((lon, lat))
            rings.append(pts)
    return rings


def to_crop_px(lon, lat):
    x, y = merc_px(lon, lat)
    return x - ORIGIN_X - CROP[0], y - ORIGIN_Y - CROP[1]


def base_layers(japan_map):
    """背景（海と陸）と、上に重ねる県境の線の画像を作る"""
    base = Image.new("RGBA", (WIDTH, HEIGHT), "#DCEBF5")
    lines = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    db, dl = ImageDraw.Draw(base), ImageDraw.Draw(lines)
    for ring in lonlat_rings(japan_map):
        pts = [to_crop_px(lon, lat) for lon, lat in ring]
        db.polygon(pts, fill="#F7F7F2")
        dl.line(pts + [pts[0]], fill=(90, 100, 110, 200), width=1)
    return base, lines


def radar_frame(validtime, base, lines):
    """背景 + 雨雲 + 県境 を重ねた1枚の画像（PNGのバイト列）"""
    img = Image.alpha_composite(base, radar_layer(validtime))
    img = Image.alpha_composite(img, lines)
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


def base_preview_png(japan_map):
    """読み込み前に出しておく、雨雲なしの地図"""
    base, lines = base_layers(japan_map)
    buf = io.BytesIO()
    Image.alpha_composite(base, lines).convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


def load_frames(japan_map, count=7):
    """直近1時間ぶん（10分おき）の雨雲の画像をまとめて作る -> [(時刻ラベル, PNG), ...]"""
    base, lines = base_layers(japan_map)
    return [(to_jst_label(t), radar_frame(t, base, lines)) for t in fetch_times(count)]


if __name__ == "__main__":   # 単体で試すとき：python radar.py で radar_test.png を作る
    jm = json.loads((Path(__file__).parent / "assets" / "japan_map.json").read_text(encoding="utf-8"))
    label, png = load_frames(jm, count=1)[-1]
    Path("radar_test.png").write_bytes(png)
    print(label, WIDTH, HEIGHT)
