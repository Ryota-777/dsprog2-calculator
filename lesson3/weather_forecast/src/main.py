import datetime
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import flet as ft
import requests

AREA_URL = "https://www.jma.go.jp/bosai/common/const/area.json"
FORECAST_URL = "https://www.jma.go.jp/bosai/forecast/data/forecast/{code}.json"

# 天気コードの1桁目でざっくり分類（1=晴れ, 2=くもり, 3=雨, 4=雪）
WEATHER_GROUP = {
    "1": ("☀️", "晴れ"),
    "2": ("☁️", "くもり"),
    "3": ("☔", "雨"),
    "4": ("⛄", "雪"),
}

# よく出る天気コードの詳しい名前（ないものは上の分類で表示）
WEATHER_DETAIL = {
    "100": "晴れ", "101": "晴れ時々くもり", "102": "晴れ一時雨", "103": "晴れ時々雨",
    "104": "晴れ一時雪", "110": "晴れ後時々くもり", "111": "晴れ後くもり",
    "112": "晴れ後一時雨", "113": "晴れ後時々雨", "114": "晴れ後雨",
    "200": "くもり", "201": "くもり時々晴れ", "202": "くもり一時雨", "203": "くもり時々雨",
    "204": "くもり一時雪", "210": "くもり後時々晴れ", "211": "くもり後晴れ",
    "212": "くもり後一時雨", "213": "くもり後時々雨", "214": "くもり後雨",
    "300": "雨", "301": "雨時々晴れ", "302": "雨時々止む", "303": "雨時々雪",
    "311": "雨後晴れ", "313": "雨後くもり",
    "400": "雪", "401": "雪時々晴れ", "402": "雪時々止む", "403": "雪時々雨",
    "411": "雪後晴れ", "413": "雪後くもり",
}

WEEKDAYS = "月火水木金土日"

# お天気キャラクター「そらまる」：天気コードの1桁目 -> (画像ファイル, セリフ)
ASSETS = Path(__file__).parent / "assets"
CHARACTER = {
    "1": ("sora_sunny.png", "今日は晴れ！おでかけ日和だよ☀️"),
    "2": ("sora_cloudy.png", "くもりだね…折りたたみ傘があると安心かも"),
    "3": ("sora_rainy.png", "雨だよ〜！傘を忘れずにね☔"),
    "4": ("sora_snowy.png", "雪だ！あったかくして出かけてね⛄"),
}

# 全国地図（タイルグリッドマップ）：都道府県 -> (地域コード, 列, 行)
# 1県を1マスにして、日本の形になるように並べている
JAPAN_TILES = {
    "北海道": ("016000", 12, 0),
    "青森": ("020000", 12, 1),
    "秋田": ("050000", 11, 2), "岩手": ("030000", 12, 2),
    "山形": ("060000", 11, 3), "宮城": ("040000", 12, 3),
    "石川": ("170000", 8, 4), "富山": ("160000", 9, 4), "新潟": ("150000", 10, 4),
    "福島": ("070000", 11, 4),
    "福井": ("180000", 7, 5), "岐阜": ("210000", 8, 5), "長野": ("200000", 9, 5),
    "群馬": ("100000", 10, 5), "栃木": ("090000", 11, 5), "茨城": ("080000", 12, 5),
    "島根": ("320000", 3, 6), "鳥取": ("310000", 4, 6), "兵庫": ("280000", 5, 6),
    "京都": ("260000", 6, 6), "滋賀": ("250000", 7, 6), "愛知": ("230000", 8, 6),
    "山梨": ("190000", 9, 6), "埼玉": ("110000", 10, 6), "東京": ("130000", 11, 6),
    "千葉": ("120000", 12, 6),
    "山口": ("350000", 2, 7), "広島": ("340000", 3, 7), "岡山": ("330000", 4, 7),
    "大阪": ("270000", 5, 7), "奈良": ("290000", 6, 7), "三重": ("240000", 7, 7),
    "静岡": ("220000", 8, 7), "神奈川": ("140000", 11, 7),
    "長崎": ("420000", 0, 8), "佐賀": ("410000", 1, 8), "福岡": ("400000", 2, 8),
    "愛媛": ("380000", 3, 8), "香川": ("370000", 4, 8), "和歌山": ("300000", 5, 8),
    "熊本": ("430000", 1, 9), "大分": ("440000", 2, 9), "高知": ("390000", 3, 9),
    "徳島": ("360000", 4, 9),
    "鹿児島": ("460100", 1, 10), "宮崎": ("450000", 2, 10),
    "沖縄": ("471000", 0, 11),
}
TILE = 46   # マスの大きさ
GAP = 3     # マスのすき間

# 地図のマスの色（天気コードの1桁目）
TILE_COLOR = {"1": "#FFE082", "2": "#CFD8DC", "3": "#90CAF9", "4": "#FFFFFF"}

_forecast_cache = {}  # 同じ地域を何度も取りに行かないように覚えておく


def fetch_offices():
    """地域リスト（offices: コード -> 地域情報）を取得する"""
    res = requests.get(AREA_URL, timeout=10)
    res.raise_for_status()
    return res.json()["offices"]


def fetch_forecast(code):
    """指定した地域コードの予報データ（JSON）を取得する"""
    if code not in _forecast_cache:
        res = requests.get(FORECAST_URL.format(code=code), timeout=10)
        res.raise_for_status()
        _forecast_cache[code] = res.json()
    return _forecast_cache[code]


def fetch_today_code(code):
    """今日の天気コードを取得する（[0] が今日・明日などの短期予報）"""
    try:
        return fetch_forecast(code)[0]["timeSeries"][0]["areas"][0]["weatherCodes"][0]
    except Exception:
        return ""


def fetch_week(code):
    """指定した地域コードの7日間の天気予報を取得する"""
    data = fetch_forecast(code)

    week = data[1]["timeSeries"]          # [1] が週間予報
    dates = week[0]["timeDefines"]
    weather = week[0]["areas"][0]          # 天気コード・降水確率
    temps = week[1]["areas"][0]            # 最低・最高気温

    days = []
    for i, date_str in enumerate(dates):
        days.append({
            "date": date_str[:10],
            "code": weather["weatherCodes"][i],
            "pop": weather["pops"][i],
            "min": temps["tempsMin"][i],
            "max": temps["tempsMax"][i],
        })
    return days, weather["area"]["name"]


def day_card(day):
    """1日分のカードを作る"""
    d = datetime.date.fromisoformat(day["date"])
    icon, group = WEATHER_GROUP.get(day["code"][:1], ("❓", "不明"))
    name = WEATHER_DETAIL.get(day["code"], group)

    t_max = f'{day["max"]}℃' if day["max"] else "-"
    t_min = f'{day["min"]}℃' if day["min"] else "-"
    pop = f'{day["pop"]}%' if day["pop"] else "-"

    return ft.Container(
        content=ft.Column(
            [
                ft.Text(f"{d.month}/{d.day}（{WEEKDAYS[d.weekday()]}）", weight=ft.FontWeight.BOLD),
                ft.Text(icon, size=36),
                ft.Text(name, size=12, text_align=ft.TextAlign.CENTER),
                ft.Text(t_max, color="#D32F2F", size=16),
                ft.Text(t_min, color="#1976D2", size=16),
                ft.Text(f"降水 {pop}", size=12),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=4,
        ),
        width=130,
        padding=12,
        border_radius=12,
        bgcolor="#EEF4FB",
    )


def character_view():
    """そらまる（画像＋ふきだし）の部品を作る"""
    image = ft.Image(src=(ASSETS / "sora_sunny.png").read_bytes(), width=140, height=140)
    speech = ft.Text("", size=16)
    bubble = ft.Container(
        content=speech,
        padding=14,
        border_radius=16,
        bgcolor="#FFFFFF",
        border=ft.Border.all(2, "#4D5B73"),
        width=300,
    )
    row = ft.Row([image, bubble], vertical_alignment=ft.CrossAxisAlignment.CENTER)
    return row, image, speech


def update_character(image, speech, weather_code):
    """今日の天気に合わせて、そらまるの絵とセリフを変える"""
    file_name, message = CHARACTER.get(weather_code[:1], CHARACTER["2"])
    image.src = (ASSETS / file_name).read_bytes()
    speech.value = f"そらまる「{message}」"


def japan_map(on_tile_click):
    """全国地図（都道府県のマスを並べたもの）を作る"""
    tiles = {}
    for name, (code, col, row) in JAPAN_TILES.items():
        mark = ft.Text("…", size=14)
        tile = ft.Container(
            content=ft.Column(
                [ft.Text(name, size=10, weight=ft.FontWeight.BOLD), mark],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=0,
            ),
            left=col * (TILE + GAP),
            top=row * (TILE + GAP),
            width=TILE,
            height=TILE,
            border_radius=6,
            bgcolor="#EEEEEE",
            border=ft.Border.all(1, "#B0BEC5"),
            tooltip=name,
            on_click=lambda e, c=code: on_tile_click(c),
        )
        tiles[code] = (tile, mark)
    stack = ft.Stack(
        [tile for tile, _ in tiles.values()],
        width=13 * (TILE + GAP),
        height=12 * (TILE + GAP),
    )
    return stack, tiles


def paint_tile(tile, mark, weather_code):
    """地図のマスを、今日の天気の色とアイコンにする"""
    group = weather_code[:1]
    tile.bgcolor = TILE_COLOR.get(group, "#EEEEEE")
    mark.value = WEATHER_GROUP.get(group, ("❓", ""))[0]


def main(page: ft.Page):
    page.title = "天気予報アプリ"
    page.padding = 20
    page.scroll = ft.ScrollMode.AUTO
    page.window.width = 1300
    page.window.height = 900

    offices = fetch_offices()

    title = ft.Text("週間天気予報", size=26, weight=ft.FontWeight.BOLD)
    status = ft.Text("")
    cards = ft.Row(wrap=True, spacing=10, run_spacing=10, width=600)
    character, chara_image, chara_speech = character_view()

    def highlight(code):
        """選んでいる県のマスだけ太い枠にする"""
        for c, (tile, _) in tiles.items():
            tile.border = ft.Border.all(3 if c == code else 1, "#E65100" if c == code else "#B0BEC5")

    def on_tile_click(code):
        dropdown.value = code
        show(code)

    map_view, tiles = japan_map(on_tile_click)
    map_note = ft.Text("全国の今日の天気（マスをクリックすると週間予報に切り替わります）", size=12)

    def show(code):
        status.value = "読み込み中…"
        cards.controls.clear()
        page.update()
        try:
            days, area_name = fetch_week(code)
        except Exception as ex:
            status.value = f"天気を取得できませんでした（{ex}）"
            page.update()
            return
        status.value = f"{offices[code]['name']}（{area_name}）の7日間の天気"
        cards.controls = [day_card(day) for day in days]
        update_character(chara_image, chara_speech, days[0]["code"])  # 今日の天気
        highlight(code)
        page.update()

    def load_map():
        """47都道府県の今日の天気をまとめて取得して、地図に色をぬる"""
        codes = list(tiles.keys())
        with ThreadPoolExecutor(max_workers=8) as pool:   # 8件ずつ同時に取りに行く
            results = list(pool.map(fetch_today_code, codes))
        for code, weather_code in zip(codes, results):
            tile, mark = tiles[code]
            paint_tile(tile, mark, weather_code)
        page.update()

    def on_pick(e):
        show(e.control.value)

    options = [ft.dropdown.Option(key=code, text=info["name"]) for code, info in offices.items()]
    dropdown = ft.Dropdown(
        label="地域を選択",
        options=options,
        value="130000",
        width=320,
        on_select=on_pick,
    )

    left = ft.Column([map_note, map_view])
    right = ft.Column([dropdown, character, status, cards])
    page.add(
        title,
        ft.Row([left, right], vertical_alignment=ft.CrossAxisAlignment.START, spacing=30),
    )
    show("130000")  # 最初は東京都を表示
    load_map()


if __name__ == "__main__":
    ft.run(main)
