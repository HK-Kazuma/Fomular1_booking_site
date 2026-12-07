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

# 国土地理院 シームレス空中写真（JPEG）。ズーム18で1ピクセル約0.5m
ORTHO_URL = "https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{z}/{x}/{y}.jpg"
ORTHO_ZOOM = 18
ORTHO_RES = 0.5         # ブラウザ用に切り直す写真の1ピクセルの大きさ(m)
ORTHO_CHUNK = 166       # 写真を切り分ける大きさ（地形グリッドのマス数。166×6m＝996m → 1992ピクセル四方）

OSM_API = "https://api.openstreetmap.org/api/0.6/map?bbox={w},{s},{e},{n}"

TERRAIN_SPACING = 6.0   # 地形グリッドの間隔(m)
TRACK_WIDTH = 13.0      # コース幅(m)。OSMのwidthタグが無いときの値
TRACK_SMOOTH = 6.0      # コース中心線をならす強さ（ガウスの標準偏差 m）。OSMの折れ線の角を消し、コーナーの形は残す
DIP_FILL = 32.0         # 路面の高さで、この半幅(m)より狭いくぼみは埋める（コースの下をくぐる地下道・橋の下の地面を拾わないように）
ELEV_SMOOTH = 16.0      # 路面の高さをならす強さ（ガウスの標準偏差 m）
PIT_WIDTH = 9.0

# スタンドの寸法（一般的な観客席の値）
SEAT_PITCH = 0.5        # 席の横幅(m)
ROW_DEPTH = 0.8         # 1列の奥行き(m)
ROW_RISE = 0.4          # 1列ごとの高さ上昇(m)。平らな所に建つスタンド
HILLSIDE_RISE = 0.15    # 斜面の観客席の最低限の上昇(m)。あとは地面に沿わせる
HILLSIDE_SLOPE = 0.08   # 1列(0.8m)あたり地面がこれ以上上がっていれば斜面の観客席とみなす
MAX_ROWS = 60
BLOCK_SEATS = 12        # 斜面のスタンドで高さをそろえる単位（12席＝6m）
SECTION_LEN = 24.0      # カーブしたスタンドを切り分ける長さ(m)。1エリア＝最大48席/列
EYE_HEIGHT = 1.2        # 段の上面から目までの高さ(m)

USER_AGENT = "GRIDVIEW-PoC/0.1 (personal study project)"
