import requests

AREA_URL = "https://www.jma.go.jp/bosai/common/const/area.json"

res = requests.get(AREA_URL)
data = res.json()

offices = data["offices"]
print(offices["130000"])