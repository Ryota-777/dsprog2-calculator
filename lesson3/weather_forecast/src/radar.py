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
JMATILE = "https://www.jma.go.jp/bosai/jmatile/data"
# 雨雲の動き（降水ナウキャスト）：過去3時間〜1時間先、5分おき
NOWC_PAST_URL = JMATILE + "/nowc/targetTimes_N1.json"
NOWC_FCST_URL = JMATILE + "/nowc/targetTimes_N2.json"
# 今後の雨（解析雨量・降水短時間予報）：過去12時間（30分おき）〜15時間先（1時間おき）
RASRF_URL = JMATILE + "/rasrf/targetTimes.json"
TILE_URLS = {
    "nowc": JMATILE + "/nowc/{basetime}/none/{validtime}/surf/hrpns/{z}/{x}/{y}.png",
    "rasrf": JMATILE + "/rasrf/{basetime}/{member}/{validtime}/surf/rasrf/{z}/{x}/{y}.png",
}
KIND_NAME = {"nowc": "雨雲の動き", "rasrf": "1時間雨量"}

# 地図タイルのズームレベル。気象庁の雨雲の画像は 4・6・8 などの偶数レベルにだけ中身がある
ZOOM = 6
TILES_X = range(53, 59)           # 日本付近を 6×6 枚で覆う
TILES_Y = range(22, 28)
LON_MIN, LON_MAX = 119.0, 150.0   # 切り取る範囲（韓国・中国の海岸も入るように）
LAT_MIN, LAT_MAX = 22.5, 47.0
SCALE = 1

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

def _frame(t, source, forecast, member="none"):
    return {"basetime": t["basetime"], "validtime": t["validtime"], "member": t.get("member", member),
            "source": source, "forecast": forecast}


def fetch_frames():
    """表示する時刻を、古い順に並べて返す
      12時間前〜3時間前 : 今後の雨（30分おき）
      3時間前〜1時間先  : 雨雲の動き（10分おき）
      1時間先〜15時間先 : 今後の雨（1時間おき）"""
    past = requests.get(NOWC_PAST_URL, timeout=10).json()          # 新しい順
    fcst = sorted(requests.get(NOWC_FCST_URL, timeout=10).json(), key=lambda t: t["validtime"])
    nowc = [_frame(t, "nowc", False) for t in reversed(past[::2])]   # 10分おき（最新は必ず入る）
    nowc += [_frame(t, "nowc", True) for t in fcst[1::2]]            # 10分後〜60分後

    before, after = [], []
    try:
        ras = [t for t in requests.get(RASRF_URL, timeout=10).json() if "rasrf" in t["elements"]]
        seen = {}
        for t in ras:                     # 同じ時刻が複数あるときは、新しい発表を使う
            v = t["validtime"]
            if v not in seen or t["basetime"] > seen[v]["basetime"]:
                seen[v] = t
        for v, t in sorted(seen.items()):
            if t["basetime"] == v and v < nowc[0]["validtime"]:
                before.append(_frame(t, "rasrf", False))
            elif t["basetime"] != v and v > nowc[-1]["validtime"]:
                after.append(_frame(t, "rasrf", True))
    except Exception:
        pass                              # 取れなかったら、雨雲の動きだけ表示する
    return before + nowc + after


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

def fetch_tile(frame, x, y):
    key = (frame["source"], frame["basetime"], frame["member"], frame["validtime"], x, y)
    if key not in _tile_cache:
        url = TILE_URLS[frame["source"]].format(z=ZOOM, x=x, y=y, **frame)
        res = requests.get(url, timeout=10)
        res.raise_for_status()
        _tile_cache[key] = Image.open(io.BytesIO(res.content)).convert("RGBA")
    return _tile_cache[key]


def radar_layer(frame):
    """ある時刻の雨雲の画像（切り取って SCALE 倍にしたもの）"""
    mosaic = Image.new("RGBA", (256 * len(TILES_X), 256 * len(TILES_Y)), (0, 0, 0, 0))
    jobs = [(x, y) for x in TILES_X for y in TILES_Y]
    with ThreadPoolExecutor(max_workers=8) as pool:
        tiles = list(pool.map(lambda xy: fetch_tile(frame, *xy), jobs))
    for (x, y), tile in zip(jobs, tiles):
        mosaic.paste(tile, ((x - TILES_X.start) * 256, (y - TILES_Y.start) * 256))
    layer = mosaic.crop(CROP)
    if SCALE != 1:
        layer = layer.resize((WIDTH * SCALE, HEIGHT * SCALE), Image.NEAREST)
    return layer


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
        dl.line(pts + [pts[0]], fill=BORDER, width=2)
    return base, lines


def to_png(img):
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


def frame_key(f):
    return (f["source"], f["basetime"], f["member"], f["validtime"])


class Radar:
    """時刻の一覧と、時刻ごとの画像を覚えておく"""

    def __init__(self, japan_map):
        self.base, self.lines = base_layers(japan_map)
        self.frames = []
        self._png = {}            # frame_key -> PNG

    def preview_png(self):
        return to_png(Image.alpha_composite(self.base, self.lines))

    def refresh(self):
        """最新の時刻一覧を取り直す。前に作った画像で、まだ使うものは残しておく"""
        frames = fetch_frames()
        keep = {frame_key(f) for f in frames}
        self._png = {k: v for k, v in self._png.items() if k in keep}
        self.frames = frames

    def latest_index(self):
        """観測の最新（予報ではない最後）の位置"""
        return max(i for i, f in enumerate(self.frames) if not f["forecast"])

    def ready(self, i):
        """i番目の画像がもう作ってあるか"""
        return frame_key(self.frames[i]) in self._png

    def png(self, i):
        """i番目の時刻の画像（背景＋雨雲＋県境）。一度作ったら覚えておく"""
        f = self.frames[i]
        key = frame_key(f)
        if key not in self._png:
            img = Image.alpha_composite(self.base, radar_layer(f))
            self._png[key] = to_png(Image.alpha_composite(img, self.lines))
        return self._png[key]
