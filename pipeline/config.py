"""パイプライン全体で使う設定値。サーキットを増やすときはここを差し替える。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "cache"                      # ダウンロードしたデータの置き場（再実行時は再取得しない）
OUT = ROOT.parent / "web" / "assets"        # ブラウザが読むデータの出力先

CIRCUIT_ID = "suzuka"

# 取得範囲（コース全体＋周囲300mほど）。[西, 南, 東, 北] の経度・緯度
BBOX = (136.5170, 34.8350, 136.5480, 34.8520)

# メートル座標の原点（このサーキット中心が (0, 0) になる）
ORIGIN_LON = (BBOX[0] + BBOX[2]) / 2
ORIGIN_LAT = (BBOX[1] + BBOX[3]) / 2

# コース中心線（GitHub の bacinger/f1-circuits、MIT ライセンス）
TRACK_GEOJSON_URL = "https://raw.githubusercontent.com/bacinger/f1-circuits/master/circuits/jp-1962.geojson"

# 国土地理院 標高タイル（PNG形式）。5mメッシュが無い場所は10mメッシュで補う
DEM_SOURCES = [
    ("dem5a_png", 15),
    ("dem_png", 14),
]
GSI_TILE_URL = "https://cyberjapandata.gsi.go.jp/xyz/{name}/{z}/{x}/{y}.png"

OSM_API = "https://api.openstreetmap.org/api/0.6/map?bbox={w},{s},{e},{n}"

TERRAIN_SPACING = 6.0   # 地形グリッドの間隔(m)
TRACK_WIDTH = 13.0      # コース幅(m)。OSMのwidthタグが無いときの値
PIT_WIDTH = 9.0

# スタンドの寸法（一般的な観客席の値）
SEAT_PITCH = 0.5        # 席の横幅(m)
ROW_DEPTH = 0.8         # 1列の奥行き(m)
ROW_RISE = 0.4          # 1列ごとの高さ上昇(m)
MAX_ROWS = 40
SECTION_LEN = 24.0      # カーブしたスタンドを切り分ける長さ(m)。1エリア＝最大48席/列
EYE_HEIGHT = 1.2        # 段の上面から目までの高さ(m)

USER_AGENT = "GRIDVIEW-PoC/0.1 (personal study project)"
