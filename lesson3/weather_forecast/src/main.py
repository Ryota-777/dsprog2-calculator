import datetime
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


def fetch_offices():
    """地域リスト（offices: コード -> 地域情報）を取得する"""
    res = requests.get(AREA_URL, timeout=10)
    res.raise_for_status()
    return res.json()["offices"]


def fetch_week(code):
    """指定した地域コードの7日間の天気予報を取得する"""
    res = requests.get(FORECAST_URL.format(code=code), timeout=10)
    res.raise_for_status()
    data = res.json()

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


def main(page: ft.Page):
    page.title = "天気予報アプリ"
    page.padding = 20
    page.scroll = ft.ScrollMode.AUTO

    offices = fetch_offices()

    title = ft.Text("週間天気予報", size=26, weight=ft.FontWeight.BOLD)
    status = ft.Text("")
    cards = ft.Row(wrap=True, spacing=10, run_spacing=10)
    character, chara_image, chara_speech = character_view()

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

    page.add(title, dropdown, character, status, cards)
    show("130000")  # 最初は東京都を表示


if __name__ == "__main__":
    ft.run(main)
