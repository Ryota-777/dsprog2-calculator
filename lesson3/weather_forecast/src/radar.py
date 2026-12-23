"""雨雲レーダー：気象庁の降水ナウキャストの画像を、暗い色の地図に重ねる"""
import datetime
import io
import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from PIL import Image, ImageDraw

ASSETS = Path(__file__).parent / "assets"
TIMES_PAST_URL = "https://www.jma.go.jp/bosai/jmatile/data/nowc/targetTimes_N1.json"    # 過去3時間
TIMES_FCST_URL = "https://www.jma.go.jp/bosai/jmatile/data/nowc/targetTimes_N2.json"    # 1時間先まで
TILE_URL = ("https://www.jma.go.jp/bosai/jmatile/data/nowc/"
            "{basetime}/none/{validtime}/surf/hrpns/{z}/{x}/{y}.png")

ZOOM = 5                          # 地図タイルのズームレベル（5なら日本付近が4×3枚）
TILES_X = range(26, 30)
TILES_Y = range(11, 14)
LON_MIN, LON_MAX = 119.0, 150.0   # 切り取る範囲（韓国・中国の海岸も入るように）
LAT_MIN, LAT_MAX = 22.5, 47.0
SCALE = 2                         # 線をくっきりさせるため2倍の大きさで描く

# 色（tenki.jp のような暗い地図）
SEA = "#36434D"
LAND = "#6B7175"
JAPAN = "#7B8186"
BORDER = (255, 255, 255, 150)

# 降水の強さ（mm/h）の色：気象庁の配色。強い順
LEGEND = [
    ("#B40068", "80〜"), ("#FF2800", "50〜80"), ("#FF9900", "30〜50"), ("#FAF500", "20〜30"),
    ("#0041FF", "10〜20"), ("#218CFF", "5〜10"), ("#A0D2FF", "1〜5"), ("#F2F2FF", "〜1"),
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
_x0, _y0 = merc_px(LON_MIN, LAT_MAX)
_x1, _y1 = merc_px(LON_MAX, LAT_MIN)
CROP = tuple(round(v) for v in (_x0 - ORIGIN_X, _y0 - ORIGIN_Y, _x1 - ORIGIN_X, _y1 - ORIGIN_Y))
WIDTH, HEIGHT = CROP[2] - CROP[0], CROP[3] - CROP[1]     # 元の大きさ（画像はこの SCALE 倍）


# ---------------- 時刻 ----------------

def fetch_frames():
    """過去3時間と1時間先までの時刻を、古い順に返す
    -> [{"basetime": ..., "validtime": ..., "forecast": bool}, ...]"""
    past = requests.get(TIMES_PAST_URL, timeout=10).json()
    fcst = requests.get(TIMES_FCST_URL, timeout=10).json()
    frames = [{"basetime": t["basetime"], "validtime": t["validtime"], "forecast": False}
              for t in reversed(past)]
    frames += [{"basetime": t["basetime"], "validtime": t["validtime"], "forecast": True}
               for t in sorted(fcst, key=lambda t: t["validtime"])]
    return frames


def to_jst(validtime):
    t = datetime.datetime.strptime(validtime, "%Y%m%d%H%M%S").replace(tzinfo=datetime.timezone.utc)
    return t.astimezone(JST)


def time_label(validtime):
    """'20261223014000'（世界時）-> '12月23日 10時40分'（日本時間）"""
    t = to_jst(validtime)
    return f"{t.month}月{t.day}日 {t.hour}時{t.minute:02d}分"


def short_label(validtime):
    t = to_jst(validtime)
    return f"{t.month}/{t.day} {t.hour:02d}:{t.minute:02d}"


# ---------------- 雨雲の画像 ----------------

def fetch_tile(basetime, validtime, x, y):
    key = (basetime, validtime, x, y)
    if key not in _tile_cache:
        url = TILE_URL.format(basetime=basetime, validtime=validtime, z=ZOOM, x=x, y=y)
        res = requests.get(url, timeout=10)
        res.raise_for_status()
        _tile_cache[key] = Image.open(io.BytesIO(res.content)).convert("RGBA")
    return _tile_cache[key]


def radar_layer(frame):
    """ある時刻の雨雲の画像（切り取って SCALE 倍にしたもの）"""
    mosaic = Image.new("RGBA", (256 * len(TILES_X), 256 * len(TILES_Y)), (0, 0, 0, 0))
    jobs = [(x, y) for x in TILES_X for y in TILES_Y]
    with ThreadPoolExecutor(max_workers=6) as pool:
        tiles = list(pool.map(lambda xy: fetch_tile(frame["basetime"], frame["validtime"], *xy), jobs))
    for (x, y), tile in zip(jobs, tiles):
        mosaic.paste(tile, ((x - TILES_X.start) * 256, (y - TILES_Y.start) * 256))
    return mosaic.crop(CROP).resize((WIDTH * SCALE, HEIGHT * SCALE), Image.NEAREST)


# ---------------- 背景の地図 ----------------

def to_img_px(lon, lat):
    x, y = merc_px(lon, lat)
    return (x - ORIGIN_X - CROP[0]) * SCALE, (y - ORIGIN_Y - CROP[1]) * SCALE


def japan_lonlat_rings(japan_map):
    """全国地図のデータ（画面座標）を経度・緯度に戻す"""
    p = japan_map["proj"]
    rings = []
    for pref in japan_map["prefs"]:
        sx, sy = p["okinawa_shift"] if pref["id"] == 47 else (0, 0)
        for flat in pref["rings"]:
            rings.append([
                (x / (p["cos"] * p["scale"]) + p["minx"] - p["pad"] - sx,
                 p["maxy"] + p["pad"] - y / p["scale"] - sy)
                for x, y in zip(flat[0::2], flat[1::2])
            ])
    return rings


def base_layers(japan_map):
    """背景（海・周りの国・日本）と、上に重ねる県境の線の画像を作る"""
    size = (WIDTH * SCALE, HEIGHT * SCALE)
    base = Image.new("RGBA", size, SEA)
    lines = Image.new("RGBA", size, (0, 0, 0, 0))
    db, dl = ImageDraw.Draw(base), ImageDraw.Draw(lines)

    land = json.loads((ASSETS / "asia_land.json").read_text())
    for flat in land["rings"]:
        db.polygon([to_img_px(lon, lat) for lon, lat in zip(flat[0::2], flat[1::2])], fill=LAND)

    for ring in japan_lonlat_rings(japan_map):
        pts = [to_img_px(lon, lat) for lon, lat in ring]
        db.polygon(pts, fill=JAPAN)
        dl.line(pts + [pts[0]], fill=BORDER, width=1)
    return base, lines


def to_png(img):
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


class Radar:
    """時刻の一覧と、時刻ごとの画像を覚えておく"""

    def __init__(self, japan_map):
        self.base, self.lines = base_layers(japan_map)
        self.frames = []
        self._png = {}

    def preview_png(self):
        return to_png(Image.alpha_composite(self.base, self.lines))

    def refresh(self):
        """最新の時刻一覧を取り直す（画像は必要になったときに作る）"""
        self.frames = fetch_frames()
        self._png.clear()

    def latest_index(self):
        """観測の最新（予報ではない最後）の位置"""
        return max(i for i, f in enumerate(self.frames) if not f["forecast"])

    def png(self, i):
        """i番目の時刻の画像（背景＋雨雲＋県境）。一度作ったら覚えておく"""
        if i not in self._png:
            img = Image.alpha_composite(self.base, radar_layer(self.frames[i]))
            self._png[i] = to_png(Image.alpha_composite(img, self.lines))
        return self._png[i]
