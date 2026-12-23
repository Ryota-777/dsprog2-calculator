import datetime
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import flet as ft
import flet.canvas as cv
import requests

import radar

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

# 全国地図：都道府県の境界線を画面の座標にしたデータ（tools/build_map.py で作成）
# 元データ：dataofjapan/land（https://github.com/dataofjapan/land）
JAPAN_MAP = json.loads((Path(__file__).parent / "assets" / "japan_map.json").read_text(encoding="utf-8"))

# 地図の色（天気コードの1桁目）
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


def ring_points(flat):
    """[x1, y1, x2, y2, ...] を [(x1, y1), (x2, y2), ...] にする"""
    return list(zip(flat[0::2], flat[1::2]))


def path_elements(rings):
    """境界線の点の並びから、キャンバスに描く Path の部品を作る"""
    elements = []
    for pts in rings:
        elements.append(cv.Path.MoveTo(*pts[0]))
        elements += [cv.Path.LineTo(x, y) for x, y in pts[1:]]
        elements.append(cv.Path.Close())
    return elements


def fill_paint(color):
    return ft.Paint(color=color, style=ft.PaintingStyle.FILL)


def line_paint(selected=False):
    if selected:
        return ft.Paint(color="#E65100", style=ft.PaintingStyle.STROKE, stroke_width=2.5)
    return ft.Paint(color="#78909C", style=ft.PaintingStyle.STROKE, stroke_width=0.8)


def point_in_ring(x, y, pts):
    """点(x, y)が多角形の中にあるか（レイキャスティング法）"""
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def find_pref(prefs, x, y):
    """クリックした位置にある都道府県の地域コードを返す（なければ None）"""
    for code, info in prefs.items():
        if any(point_in_ring(x, y, pts) for pts in info["rings"]):
            return code
    return None


def japan_map(on_pref_click):
    """都道府県の境界線入りの全国地図を作る"""
    prefs = {}
    fills, lines = [], []
    for p in JAPAN_MAP["prefs"]:
        rings = [ring_points(r) for r in p["rings"]]
        fill = cv.Path(elements=path_elements(rings), paint=fill_paint("#EEEEEE"))
        line = cv.Path(elements=path_elements(rings), paint=line_paint())
        prefs[p["code"]] = {"name": p["name"], "rings": rings, "fill": fill, "line": line}
        fills.append(fill)
        lines.append(line)

    x0, y0, x1, y1 = JAPAN_MAP["okinawa_box"]   # 沖縄は左上の枠に移して描いている
    box = cv.Rect(x0, y0, x1 - x0, y1 - y0, paint=ft.Paint(color="#90A4AE", style=ft.PaintingStyle.STROKE))

    canvas = cv.Canvas(fills + lines + [box], width=JAPAN_MAP["width"], height=JAPAN_MAP["height"])

    # カーソルを合わせたときに出す県名のラベル
    hover_text = ft.Text("", size=18, weight=ft.FontWeight.BOLD)
    hover_label = ft.Container(
        content=hover_text,
        padding=ft.Padding.symmetric(horizontal=10, vertical=4),
        border_radius=8,
        bgcolor="#FFFFFF",
        border=ft.Border.all(2, "#E65100"),
        visible=False,
    )

    def on_tap(e):
        code = find_pref(prefs, e.local_position.x, e.local_position.y)
        if code:
            on_pref_click(code)

    def on_hover(e):
        x, y = e.local_position.x, e.local_position.y
        code = find_pref(prefs, x, y)
        if code is None:
            if hover_label.visible:
                hover_label.visible = False
                hover_label.update()
            return
        info = prefs[code]
        icon = WEATHER_GROUP.get(info.get("today", "")[:1], ("", ""))[0]
        hover_text.value = f"{info['name']} {icon}".strip()
        # カーソルの右上に出す（右端では左側に出す）
        hover_label.left = x + 14 if x < JAPAN_MAP["width"] - 160 else x - 160
        hover_label.top = max(y - 44, 0)
        hover_label.visible = True
        hover_label.update()

    def on_exit(e):
        hover_label.visible = False
        hover_label.update()

    detector = ft.GestureDetector(
        content=canvas,
        on_tap_down=on_tap,
        on_hover=on_hover,
        on_exit=on_exit,
        hover_interval=40,
        mouse_cursor=ft.MouseCursor.CLICK,
    )
    view = ft.Stack([detector, hover_label], width=JAPAN_MAP["width"], height=JAPAN_MAP["height"])
    return view, canvas, prefs


def map_legend():
    """地図の色の説明"""
    items = []
    for group, color in TILE_COLOR.items():
        items.append(ft.Container(width=14, height=14, bgcolor=color, border=ft.Border.all(1, "#78909C")))
        items.append(ft.Text(WEATHER_GROUP[group][1], size=12))
    return ft.Row(items, spacing=6)


def main(page: ft.Page):
    page.title = "天気予報アプリ"
    page.padding = 20
    page.scroll = ft.ScrollMode.AUTO
    page.window.width = 820
    page.window.height = 900

    offices = fetch_offices()

    title = ft.Text("週間天気予報", size=26, weight=ft.FontWeight.BOLD)
    status = ft.Text("")
    cards = ft.Row(wrap=True, spacing=10, run_spacing=10, width=600)
    character, chara_image, chara_speech = character_view()

    def highlight(code):
        """選んでいる県の境界線だけ太いオレンジにして、一番上に描く"""
        for c, info in prefs.items():
            info["line"].paint = line_paint(selected=(c == code))
        if code in prefs:
            line = prefs[code]["line"]
            canvas.shapes.remove(line)
            canvas.shapes.insert(-1, line)   # 沖縄の枠の手前に移す

    def on_pref_click(code):
        dropdown.value = code
        show(code)

    map_view, canvas, prefs = japan_map(on_pref_click)
    map_note = ft.Text("", size=12)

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
        codes = list(prefs.keys())
        with ThreadPoolExecutor(max_workers=8) as pool:   # 8件ずつ同時に取りに行く
            results = list(pool.map(fetch_today_code, codes))
        for code, weather_code in zip(codes, results):
            prefs[code]["fill"].paint = fill_paint(TILE_COLOR.get(weather_code[:1], "#EEEEEE"))
            prefs[code]["today"] = weather_code
        map_note.value = "全国の今日の天気（県にカーソルを合わせると県名、クリックで週間予報）"
        page.update()

    map_loaded = False

    # ---- 雨雲レーダー ----
    rdr = radar.Radar(JAPAN_MAP)
    RADAR_W = 640
    RADAR_H = round(radar.HEIGHT * RADAR_W / radar.WIDTH)
    radar_state = {"index": 0, "playing": False}

    # gapless_playback=True：画像を差し替えるとき、前の画像を出したままにする（点滅しない）
    radar_image = ft.Image(src=rdr.preview_png(), width=RADAR_W, height=RADAR_H, gapless_playback=True)

    # 地図の左上：日時（予報のときは「予報」の札も出す）
    radar_time = ft.Text("", size=18, weight=ft.FontWeight.BOLD, color="#FFFFFF")
    radar_fcst_tag = ft.Container(
        content=ft.Text("予報", size=12, weight=ft.FontWeight.BOLD, color="#FFFFFF"),
        bgcolor="#E65100", padding=ft.Padding.symmetric(horizontal=6, vertical=2),
        border_radius=4, visible=False,
    )
    radar_kind = ft.Text("", size=12, color="#CFD8DC")
    time_badge = ft.Container(
        content=ft.Row([radar_time, radar_fcst_tag, radar_kind], spacing=8, tight=True),
        bgcolor="#DD111111", padding=ft.Padding.symmetric(horizontal=12, vertical=6),
        border_radius=6, left=10, top=10,
    )

    # 地図の右下：降水の強さの色の説明
    legend_box = ft.Container(
        content=ft.Column(
            [ft.Text("(mm/h)", size=10, color="#FFFFFF")]
            + [ft.Row([ft.Container(width=12, height=12, bgcolor=color),
                       ft.Text(text, size=10, color="#FFFFFF")], spacing=4)
               for color, text in radar.LEGEND],
            spacing=2,
        ),
        bgcolor="#DD111111", padding=8, border_radius=6, right=10, bottom=10,
    )
    radar_view = ft.Stack([radar_image, time_badge, legend_box], width=RADAR_W, height=RADAR_H)

    radar_note = ft.Text("", size=12)
    radar_slider = ft.Slider(min=0, max=1, divisions=1, value=0, width=RADAR_W)
    slider_marks = ft.Stack(width=RADAR_W, height=16)

    def frame_text(i):
        f = rdr.frames[i]
        return radar.short_label(f["validtime"]) + ("（予報）" if f["forecast"] else "")

    def show_frame(i):
        """i番目の時刻の雨雲を表示する"""
        if not rdr.frames:
            return
        i = max(0, min(i, len(rdr.frames) - 1))
        radar_state["index"] = i
        if not rdr.ready(i):
            radar_time.value = radar.time_label(rdr.frames[i]["validtime"])
            radar_kind.value = "読み込み中…"
            radar_slider.value = i
            page.update()
        png = rdr.png(i)                      # まだなら気象庁から取ってきて作る
        if radar_state["index"] != i:         # 待っている間に別の時刻が選ばれた
            return
        f = rdr.frames[i]
        radar_image.src = png
        radar_time.value = radar.time_label(f["validtime"])
        radar_fcst_tag.visible = f["forecast"]
        radar_kind.value = radar.KIND_NAME[f["source"]]
        radar_slider.value = i
        time_picker.value = str(i)
        page.update()

    def stop_play():
        radar_state["playing"] = False
        play_button.icon = ft.Icons.PLAY_ARROW
        play_button.tooltip = "再生"
        play_status.value = "⏸ 停止中"
        play_status.color = "#607D8B"

    def play_loop():
        """動画のように、1コマずつ順番に進めて、最後まで行ったら最初に戻る"""
        while radar_state["playing"]:
            nxt = (radar_state["index"] + 1) % len(rdr.frames)
            show_frame(nxt)                           # 準備がまだなら、ここで取ってくる
            time.sleep(float(speed_picker.value))

    def on_play(e):
        if not rdr.frames:
            return
        if radar_state["playing"]:
            stop_play()
            page.update()
        else:
            radar_state["playing"] = True
            play_button.icon = ft.Icons.PAUSE
            play_button.tooltip = "一時停止"
            play_status.value = "▶ 再生中"
            play_status.color = "#2E7D32"
            page.update()
            page.run_thread(play_loop)

    def jump(i):
        stop_play()
        show_frame(i)

    radar_slider.on_change = lambda e: jump(int(e.control.value))
    first_button = ft.IconButton(icon=ft.Icons.SKIP_PREVIOUS, tooltip="いちばん前へ",
                                 on_click=lambda e: jump(0))
    prev_button = ft.IconButton(icon=ft.Icons.CHEVRON_LEFT, tooltip="前の時刻",
                                on_click=lambda e: jump(radar_state["index"] - 1))
    play_button = ft.IconButton(icon=ft.Icons.PLAY_ARROW, tooltip="再生", on_click=on_play)
    next_button = ft.IconButton(icon=ft.Icons.CHEVRON_RIGHT, tooltip="次の時刻",
                                on_click=lambda e: jump(radar_state["index"] + 1))
    now_button = ft.OutlinedButton("現在", icon=ft.Icons.MY_LOCATION,
                                   on_click=lambda e: jump(rdr.latest_index()))
    def on_pick_time(e):
        i = int(e.control.value)
        if i != radar_state["index"]:          # プログラムが値を書き換えただけのときは無視
            jump(i)

    time_picker = ft.Dropdown(label="時刻を選ぶ", width=200, options=[], on_select=on_pick_time)
    play_status = ft.Text("⏸ 停止中", size=13, weight=ft.FontWeight.BOLD, color="#607D8B")
    radar_progress = ft.ProgressBar(width=RADAR_W, value=0, visible=False)
    speed_picker = ft.Dropdown(
        label="再生速度", width=120, value="0.15",
        options=[ft.dropdown.Option(key="0.4", text="ゆっくり"),
                 ft.dropdown.Option(key="0.15", text="ふつう"),
                 ft.dropdown.Option(key="0.06", text="速い")],
    )

    radar_panel = ft.Column(
        [
            radar_view,
            ft.Column([radar_slider, slider_marks], spacing=0),
            radar_progress,
            ft.Row([first_button, prev_button, play_button, next_button, now_button,
                    time_picker, speed_picker],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=4),
            ft.Row([play_status, radar_note], spacing=16),
        ],
        visible=False,
    )

    def prefetch():
        """全部の時刻の画像を先に作っておく（現在に近い時刻から順に）"""
        latest = rdr.latest_index()
        order = sorted(range(len(rdr.frames)), key=lambda i: abs(i - latest))
        todo = [i for i in order if not rdr.ready(i)]
        if not todo:
            return
        radar_progress.visible = True
        for k, i in enumerate(todo, 1):
            try:
                rdr.png(i)
            except Exception:
                pass
            radar_progress.value = k / len(todo)
            radar_note.value = f"画像を準備中… {k}/{len(todo)}（準備中も操作できます）"
            page.update()
        radar_progress.visible = False

    def update_radar():
        """最新の時刻一覧を取り直して、画面のスライダーや一覧を作り直す"""
        frames = rdr.frames
        was_latest = not frames or radar_state["index"] >= rdr.latest_index()
        current = frames[radar_state["index"]]["validtime"] if frames else None
        rdr.refresh()
        n = len(rdr.frames)
        radar_slider.max = radar_slider.divisions = n - 1
        time_picker.options = [ft.dropdown.Option(key=str(i), text=frame_text(i)) for i in range(n)]
        latest = rdr.latest_index()
        slider_marks.controls = [
            ft.Text(radar.short_label(rdr.frames[0]["validtime"]), size=11, left=0),
            ft.Text("現在", size=11, weight=ft.FontWeight.BOLD, left=RADAR_W * latest / (n - 1) - 12),
            ft.Text(radar.short_label(rdr.frames[-1]["validtime"]), size=11, right=0),
        ]
        # 「現在」を見ていたら新しい現在へ。過去や予報を見ていたら同じ時刻のまま
        valids = [f["validtime"] for f in rdr.frames]
        idx = latest if was_latest or current not in valids else valids.index(current)
        if not radar_state["playing"]:
            show_frame(idx)
        else:
            radar_state["index"] = idx
        prefetch()
        now = datetime.datetime.now(radar.JST)
        radar_note.value = (f"最終更新 {now.hour}:{now.minute:02d}（5分ごとに自動で最新にします）"
                            "　約12時間前〜15時間先を表示")
        page.update()

    def radar_auto_update():
        """アプリを開いている間、裏で5分ごとに最新の雨雲を取ってくる"""
        while True:
            try:
                update_radar()
            except Exception as ex:
                radar_note.value = f"雨雲の取得に失敗しました（{ex}）。5分後にもう一度試します"
                page.update()
            time.sleep(300)

    def on_mode_change(e):
        """「週間予報」「全国地図モード」「雨雲レーダー」を切り替える"""
        nonlocal map_loaded
        selected = e.control.selected[0]
        map_panel.visible = selected == "map"
        right.visible = selected in ("week", "map")
        radar_panel.visible = selected == "radar"
        if selected != "radar":
            stop_play()                      # ほかのモードに移ったら再生を止める
        page.window.width = 1340 if selected == "map" else 820
        page.update()
        if selected == "map" and not map_loaded:   # 地図は初めて開いたときだけ読み込む
            map_note.value = "全国の天気を読み込み中…"
            page.update()
            load_map()
            map_loaded = True
        if selected == "radar" and not rdr.frames:  # まだ取れていないとき
            radar_note.value = "雨雲の画像を読み込み中…"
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

    mode = ft.SegmentedButton(
        segments=[
            ft.Segment(value="week", label=ft.Text("週間予報")),
            ft.Segment(value="map", label=ft.Text("全国地図モード")),
            ft.Segment(value="radar", label=ft.Text("雨雲レーダー")),
        ],
        selected=["week"],
        on_change=on_mode_change,
    )

    map_panel = ft.Column([map_note, map_legend(), map_view], visible=False)
    right = ft.Column([dropdown, character, status, cards])
    page.add(
        ft.Row([title, mode], spacing=30, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ft.Row([map_panel, right, radar_panel], vertical_alignment=ft.CrossAxisAlignment.START, spacing=30),
    )
    show("130000")  # 最初は東京都を表示
    page.run_thread(radar_auto_update)   # 雨雲レーダーのデータは裏で取ってくる


if __name__ == "__main__":
    ft.run(main)
