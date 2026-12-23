import main


class FakeResponse:
    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data

    def raise_for_status(self):
        pass


def test_fetch_week(monkeypatch):
    """気象庁APIの週間予報から7日分の天気・気温が取り出せるか"""
    dates = [f"2026-12-{d:02d}T00:00:00+09:00" for d in range(23, 30)]
    fake = [
        {},
        {
            "timeSeries": [
                {
                    "timeDefines": dates,
                    "areas": [{
                        "area": {"name": "東京地方", "code": "130010"},
                        "weatherCodes": ["100", "201", "300", "400", "212", "110", "101"],
                        "pops": ["", "10", "80", "20", "30", "40", "50"],
                    }],
                },
                {
                    "timeDefines": dates,
                    "areas": [{
                        "area": {"name": "東京", "code": "44132"},
                        "tempsMin": ["", "3", "4", "5", "6", "7", "8"],
                        "tempsMax": ["", "10", "11", "12", "13", "14", "15"],
                    }],
                },
            ]
        },
    ]
    monkeypatch.setattr(main.requests, "get", lambda url, timeout=10: FakeResponse(fake))

    days, area_name = main.fetch_week("130000")

    assert area_name == "東京地方"
    assert len(days) == 7
    assert days[1] == {"date": "2026-12-24", "code": "201", "pop": "10", "min": "3", "max": "10"}


def test_find_pref():
    """地図の各都道府県の中の点をクリックすると、その県の地域コードになるか"""
    prefs = {
        p["code"]: {"rings": [main.ring_points(r) for r in p["rings"]]}
        for p in main.JAPAN_MAP["prefs"]
    }
    for p in main.JAPAN_MAP["prefs"]:
        x, y = p["label"]
        assert main.find_pref(prefs, x, y) == p["code"], p["name"]
    assert main.find_pref(prefs, 5, 5) is None   # 海の上


def test_radar_frame(monkeypatch):
    """雨雲のタイルを重ねて、日本付近の画像（PNG）が作れるか（通信なし）"""
    import io

    from PIL import Image

    import radar

    def fake_tile(frame, x, y):
        return Image.new("RGBA", (256, 256), (255, 40, 0, 255))   # 全部「強い雨」の色

    monkeypatch.setattr(radar, "fetch_tile", fake_tile)
    r = radar.Radar(main.JAPAN_MAP)
    r.frames = [{"basetime": "20261223014000", "validtime": "20261223014000", "member": "none",
                 "source": "nowc", "forecast": False}]
    img = Image.open(io.BytesIO(r.png(0)))
    assert img.size == (radar.WIDTH * radar.SCALE, radar.HEIGHT * radar.SCALE)
    assert radar.time_label("20261223014000") == "12月23日 10時40分"
