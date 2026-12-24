"""F1マシン（model_f1_car.py）の塗装の画像を描く。1枚の画像に、横・上・翼・タイヤの面を並べた「アトラス」。

色の塗り分け・黄色の線・数字の位置は、参照画像（緑と濃紺のマシン）の横・上・前の図から読んだ。
実在の会社名・ロゴは使わない（signs.py と同じ方針）。名前はすべて作りもので、置く場所・大きさ・色だけを参照画像に合わせている。
名前を変えるときは、下の NAMES だけを直す。

車の座標：s … 前の車軸から後ろへの距離(m) / y … 左がプラス(m) / z … 路面からの高さ(m)
REGIONS は「面の名前 → 画像の中の四角と、その四角が表す s・y・z の範囲」。model_f1_car.py が UV を決めるのに使う。
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZE = 4096            # 描く大きさ（書き出すときに OUT_SIZE に縮める）
OUT_SIZE = 2048

GREEN = "#086b5d"
DARK, CARBON = "#11131c", "#17191d"
LIME, WHITE = "#c9e02a", "#f4f6f4"
WING_GREEN, WING_BLUE = "#5fc63f", "#4a9be6"
TYRE, TYRE_YELLOW = "#1b1c1e", "#f2d90f"

# 参照画像の文字の位置 → 作りものの名前
NAMES = {
    "title": "OKUSORA",        # 横腹・前の翼・後ろの翼の大きな字
    "wing": "nexaru",          # 前の翼の下の段・前の板
    "team": "GRIDVIEW",        # エンジンの覆い
    "airbox": "KAMORI",
    "pod": "ZENTARO",          # 横の張り出しの前
    "side": "LUMATIQ",
    "rear": "mirako",
    "oil": "Orvex",
    "endplate": "Seikura",
    "endplate_in": "TAKAMIZU",
    "rear_endplate": "hayano",
    "nose": ["LUMATIQ", "mirako", "HAYANO", "Seikura", "TOVANI", "ORVEX"],
    "nose_side": "MIRAKO TOKEI",
    "tub": "takamizu",
    "tyre": "TOVANI",
    "tyre2": "T ZERO",
}
NUMBER = "18"

# 面 → (画像の左, 上, 1m あたりのピクセル, 横の軸の範囲, 縦の軸の範囲)。縦は上の端の値 → 下の端の値
PPM = 700
S0, S1 = -1.36, 4.30
REGIONS = {
    "left":  dict(x=20, y=20, ppm=PPM, u=("s", S0, S1), v=("z", 1.16, 0.0)),
    "right": dict(x=20, y=860, ppm=PPM, u=("s", S1, S0), v=("z", 1.16, 0.0)),       # 右から見ると鼻先が右
    "top":   dict(x=20, y=1700, ppm=PPM, u=("s", S0, S1), v=("y", -0.82, 0.82)),    # 上から見て鼻先が左（画像の上が車の右）
    "fwing": dict(x=20, y=2880, ppm=PPM, u=("y", -1.02, 1.02), v=("s", -0.50, -1.34)),   # 前から見た向き（車の右が画面の左）
    "flap":  dict(x=1480, y=2880, ppm=PPM, u=("y", -0.60, 0.60), v=("c", 1.0, 0.0), h=130),   # 後ろの翼の上の段（前から見た向き）
    "flapb": dict(x=1480, y=3040, ppm=PPM, u=("y", 0.60, -0.60), v=("c", 1.0, 0.0), h=130),   # 同（後ろから見た向き）
    "fendL": dict(x=2360, y=2880, ppm=900, u=("s", -1.14, -0.52), v=("z", 0.56, 0.06)),
    "fendR": dict(x=2960, y=2880, ppm=900, u=("s", -0.52, -1.14), v=("z", 0.56, 0.06)),
    "rendL": dict(x=2360, y=3360, ppm=900, u=("s", 3.58, 4.20), v=("z", 0.92, 0.42)),
    "rendR": dict(x=2960, y=3360, ppm=900, u=("s", 4.20, 3.58), v=("z", 0.92, 0.42)),
    "wheel": dict(x=20, y=3490, ppm=790, u=("a", -0.37, 0.37), v=("b", 0.37, -0.37)),
    "carbon": dict(x=1480, y=3240, ppm=400, u=("a", 0, 1), v=("b", 1, 0), w=400, h=200),
}
for r in REGIONS.values():
    r.setdefault("w", abs(r["u"][2] - r["u"][1]) * r["ppm"])
    r.setdefault("h", abs(r["v"][2] - r["v"][1]) * r["ppm"])


def uv(region, a, b):
    """面の中の位置（横の軸の値 a・縦の軸の値 b）→ glTF ではなく Blender の UV（左下が 0,0）"""
    r = REGIONS[region]
    fx = (a - r["u"][1]) / (r["u"][2] - r["u"][1])
    fy = (b - r["v"][1]) / (r["v"][2] - r["v"][1])
    return (r["x"] + fx * r["w"]) / SIZE, 1 - (r["y"] + fy * r["h"]) / SIZE


# ── 塗り分けの線（参照画像の横の図・上の図から） ──
# 横：この線より上が緑。前半は鼻先〜運転席の横、後半はエンジンの覆いの下
SIDE_LINE_FRONT = [(-1.36, 0.27), (-1.0, 0.335), (-0.67, 0.385), (-0.2, 0.42), (0.24, 0.435), (0.62, 0.42), (1.05, 0.375)]
SIDE_LINE_REAR = [(1.55, 0.612), (1.75, 0.607), (2.2, 0.590), (2.86, 0.555)]
SIDE_GREEN_REAR = SIDE_LINE_REAR + [(3.0, 0.50), (3.15, 0.44), (3.35, 0.43), (3.7, 0.43)]
POD_GREEN = [(1.05, 0.375), (1.10, 0.43), (1.20, 0.47), (1.32, 0.53), (1.38, 0.59), (1.40, 0.64)]   # 張り出しの前の緑の丸い端
# 上：中心からこの距離より外が濃紺
TOP_EDGE = [(1.36, 0.80), (1.42, 0.66), (1.50, 0.54), (1.62, 0.42), (1.78, 0.365), (2.2, 0.355), (2.7, 0.32), (3.1, 0.26), (3.4, 0.19), (3.7, 0.14)]

F = "C:/Windows/Fonts/"
FONT_FILES = {
    "bold": [F + "arialbd.ttf", "DejaVuSans-Bold.ttf"],
    "black": [F + "ariblk.ttf", F + "arialbd.ttf", "DejaVuSans-Bold.ttf"],
    "round": [F + "bahnschrift.ttf", F + "arialbd.ttf", "DejaVuSans-Bold.ttf"],
    "serif": [F + "georgiab.ttf", "DejaVuSerif-Bold.ttf", F + "arialbd.ttf"],
    "ital": [F + "arialbi.ttf", F + "arialbd.ttf", "DejaVuSans-Bold.ttf"],
}


def font(kind, px):
    for f in FONT_FILES[kind]:
        try:
            return ImageFont.truetype(f, max(6, int(px)))
        except OSError:
            continue
    return ImageFont.load_default(size=max(6, int(px)))


class Painter:
    """面（REGIONS）の中に、車の座標(m)で描く"""

    def __init__(self):
        self.img = Image.new("RGB", (SIZE, SIZE), CARBON)
        self.d = ImageDraw.Draw(self.img)

    def px(self, region, a, b):
        u, v = uv(region, a, b)
        return u * SIZE, (1 - v) * SIZE

    def fill(self, region, color):
        r = REGIONS[region]
        self.d.rectangle([r["x"] - 9, r["y"] - 9, r["x"] + r["w"] + 9, r["y"] + r["h"] + 9], fill=color)

    def poly(self, region, pts, color):
        self.d.polygon([self.px(region, *p) for p in pts], fill=color)

    def line(self, region, pts, width_m, color):
        w = max(1, int(width_m * REGIONS[region]["ppm"]))
        self.d.line([self.px(region, *p) for p in pts], fill=color, width=w, joint="curve")

    def text(self, region, a, b, text, height, color, kind="bold", angle=0, stretch=1.0, max_w=None):
        """中心 (a, b) に、大文字の高さ height(m) の字を書く。angle は画像の中での反時計回りの角度"""
        ppm = REGIONS[region]["ppm"]
        f = font(kind, height * ppm * 1.38)
        l, t, r, btm = f.getbbox(text)
        w, h = r - l, btm - t
        layer = Image.new("L", (w + 8, h + 8), 0)
        ImageDraw.Draw(layer).text((4 - l, 4 - t), text, font=f, fill=255)
        k = stretch
        if max_w and w * k > max_w * ppm:
            k = max_w * ppm / w
        if k != 1.0:
            layer = layer.resize((max(1, int(layer.width * k)), layer.height), Image.LANCZOS)
        if angle:
            layer = layer.rotate(angle, expand=True, resample=Image.BICUBIC)
        x, y = self.px(region, a, b)
        self.img.paste(Image.new("RGB", layer.size, color), (int(x - layer.width / 2), int(y - layer.height / 2)), layer)


def side(p, r):
    """車の横（r＝left・right）。s・z で描くので、左右どちらから見ても字は読める向きになる"""
    p.fill(r, DARK)
    top = 1.2
    p.poly(r, SIDE_LINE_FRONT + [(1.05, top), (S0, top)], GREEN)
    p.poly(r, POD_GREEN + [(1.40, top), (1.0, top), (1.0, 0.375)], GREEN)
    p.poly(r, [(1.36, 0.618)] + SIDE_GREEN_REAR + [(S1, 0.43), (S1, top), (1.36, top)], GREEN)
    p.line(r, SIDE_LINE_FRONT[1:], 0.011, LIME)
    p.line(r, SIDE_LINE_REAR, 0.011, LIME)
    p.poly(r, [(S0, 0), (S0, top), (-1.17, top), (-1.10, 0)], DARK)               # 鼻先の黒
    p.poly(r, [(1.60, 0.965), (1.60, top), (2.22, top), (2.12, 0.975), (2.0, 0.93), (1.8, 0.915)], WHITE)   # 空気取り入れ口の白
    N = NAMES
    p.text(r, 1.86, 0.985, N["airbox"], 0.030, "#5b6266", "round")
    p.text(r, 2.24, 0.865, N["team"], 0.052, WHITE, "serif")
    p.text(r, 1.92, 0.725, N["side"], 0.040, WHITE, "round")
    p.text(r, 1.17, 0.552, N["pod"], 0.062, WHITE, "black", max_w=0.30)
    tilt = -7 if r == "left" else 7
    p.text(r, 1.80, 0.435, N["title"], 0.135, WHITE, "round", angle=tilt, stretch=1.12)
    p.text(r, 2.78, 0.632, N["rear"], 0.036, WHITE, "bold")
    p.text(r, 2.72, 0.432, N["oil"], 0.042, WHITE, "ital", angle=tilt / 2)
    a = 2.53 if r == "left" else 2.91
    for dx, c in ((-0.03, "#e23a35"), (0.03, "#3f86e0")):                           # 字の横の、赤と青の印（作りもの）
        p.poly(r, [(a + dx - 0.022, 0.470), (a + dx + 0.022, 0.470), (a + dx * 0.4 + 0.008, 0.412), (a + dx * 0.4 - 0.008, 0.412)], c)
    p.text(r, 3.09, 0.505, NUMBER, 0.125, LIME, "round")
    p.text(r, 0.36, 0.605, N["tub"], 0.030, WHITE, "bold", angle=tilt / -3)
    p.line(r, [(0.20, 0.535), (0.33, 0.52), (0.46, 0.535)], 0.012, "#cfe3dd")     # 翼の形の印（作りもの）
    p.line(r, [(0.24, 0.517), (0.33, 0.502), (0.42, 0.517)], 0.010, "#cfe3dd")
    p.text(r, -0.62, 0.330, N["nose_side"], 0.022, WHITE, "serif", angle=-tilt)
    p.text(r, 2.30, 0.20, "AIR KAMORI", 0.022, "#c9cdd0", "ital")
    p.text(r, 2.72, 0.19, "TAKAMIZU", 0.022, "#c9cdd0", "bold")


def top(p):
    p.fill("top", GREEN)
    for sg in (1, -1):
        edge = [(s, sg * y) for s, y in TOP_EDGE]
        p.poly("top", edge + [(3.7, sg * 0.84), (1.36, sg * 0.84)], DARK)
    p.poly("top", [(S0, 0.84), (-1.17, 0.84), (-1.17, -0.84), (S0, -0.84)], DARK)
    p.poly("top", [(1.60, 0.108), (2.02, 0.102), (2.16, 0.07), (2.2, 0), (2.16, -0.07), (2.02, -0.102), (1.60, -0.108)], WHITE)
    N = NAMES
    # 字は前から見て読める向き（参照画像の上の図では、字の頭が右＝後ろを向く）
    rows = [-0.98, -0.88, -0.80, -0.72, -0.64, -0.55]
    for s, name in zip(rows, reversed(N["nose"])):
        p.text("top", s, 0, name, 0.024, WHITE, "bold", angle=-90, max_w=None)
    p.text("top", -0.02, 0, NUMBER, 0.115, LIME, "round", angle=-90, stretch=1.25)
    p.poly("top", [(0.20, 0.035), (0.33, 0.035), (0.33, -0.035), (0.20, -0.035)], "#20262a")
    p.text("top", 0.46, 0, N["endplate_in"], 0.034, WHITE, "bold", angle=-90)
    p.text("top", 0.57, 0, N["wing"], 0.052, WHITE, "round", angle=-90, stretch=1.1)


def wings(p):
    # 前の翼：黒地に、下の段（前）へ細い字、上の段（後ろ）へ大きな字。左右の後退角に合わせて傾ける
    p.fill("fwing", CARBON)
    for sg in (1, -1):
        p.text("fwing", sg * 0.55, -0.832, NAMES["title"], 0.078, WHITE, "round", angle=sg * 20, stretch=1.45)
        p.text("fwing", sg * 0.55, -1.066, NAMES["wing"], 0.062, WHITE, "round", angle=sg * 19, stretch=1.35)
    # 後ろの翼の上の段：車の右半分が緑・左半分が青、両端は黒
    for r in ("flap", "flapb"):
        p.fill(r, CARBON)
        for y, c in ((-0.49, WING_GREEN), (0.49, WING_BLUE)):
            p.poly(r, [(y, 1.05), (0, 1.05), (0, -0.05), (y, -0.05)], c)
        p.text(r, 0, 0.5, NAMES["title"], 0.082, WHITE, "round", stretch=1.35)
    for r in ("fendL", "fendR"):
        p.fill(r, CARBON)
        p.text(r, -0.80, 0.215, NAMES["endplate"], 0.056, WHITE, "serif", max_w=0.36)
        a = -0.745
        for k in (-1, 1):                                                           # 角の形の印（作りもの）
            p.line(r, [(a, 0.34), (a + k * 0.012, 0.40), (a + k * 0.045, 0.435), (a + k * 0.05, 0.475)], 0.006, WHITE)
            p.line(r, [(a + k * 0.02, 0.415), (a + k * 0.018, 0.465)], 0.005, WHITE)
    for r in ("rendL", "rendR"):
        p.fill(r, CARBON)
        p.text(r, 3.93, 0.775, NAMES["rear_endplate"], 0.060, WHITE, "round", max_w=0.32)


def wheel(p):
    """車輪を外から見た面：黒いゴム・黄色の弧と名前・8本の黄色い線の入った黒いカバー"""
    r = REGIONS["wheel"]
    p.fill("wheel", TYRE)
    cx, cy = p.px("wheel", 0, 0)
    ppm = r["ppm"]

    def arc(rad, width, a0, a1, color):
        q = rad * ppm
        p.d.arc([cx - q, cy - q, cx + q, cy + q], a0, a1, fill=color, width=int(width * ppm))

    def disc(rad, color):
        q = rad * ppm
        p.d.ellipse([cx - q, cy - q, cx + q, cy + q], fill=color)

    # 黄色の弧（左右の2本）。すき間の上と下に名前
    arc(0.327, 0.016, -58, 38, TYRE_YELLOW)
    arc(0.327, 0.016, 142, 238, TYRE_YELLOW)
    def ring_text(text, mid, rad, h, flip=False):
        f = font("black", h * ppm * 1.38)
        widths = [f.getlength(c) for c in text]
        total = sum(widths) * 1.08
        ang = -total / 2 / (rad * ppm)
        for c, w in zip(text, widths):
            a = ang + w * 0.54 / (rad * ppm)
            ang += w * 1.08 / (rad * ppm)
            t = math.radians(mid) + (a if not flip else -a)
            layer = Image.new("L", (int(w) + 24, int(h * ppm * 2.2)), 0)
            ImageDraw.Draw(layer).text((layer.width / 2, layer.height / 2), c, font=f, fill=255, anchor="mm")
            deg = -math.degrees(t) - 90
            layer = layer.rotate(deg if not flip else deg + 180, expand=True, resample=Image.BICUBIC)
            x, y = cx + math.cos(t) * rad * ppm, cy + math.sin(t) * rad * ppm
            p.img.paste(Image.new("RGB", layer.size, TYRE_YELLOW), (int(x - layer.width / 2), int(y - layer.height / 2)), layer)

    ring_text(NAMES["tyre"], -90, 0.305, 0.034)
    ring_text(NAMES["tyre2"], 90, 0.305, 0.034, flip=True)
    disc(0.243, "#0c0d0f")
    disc(0.232, "#1d1f22")
    for k in range(8):
        a = math.radians(k * 45 + 90)
        ca, sa = math.cos(a), math.sin(a)
        r0, r1 = 0.125, 0.212
        w0, w1 = 0.003, 0.0075
        p.d.polygon([(cx + (ca * q - sa * w) * ppm, cy + (sa * q + ca * w) * ppm)
                     for q, w in ((r0, -w0), (r1, -w1), (r1, w1), (r0, w0))], fill=TYRE_YELLOW)
    disc(0.062, "#0a0b0c")
    disc(0.034, "#8d2420")
    disc(0.024, "#b9bcc0")


# ── 塗装の上に重ねる細部（文字を使わないので、どの環境でも同じに描ける） ──
SEAM, BOLT = (4, 8, 10, 150), (190, 200, 200, 120)
WEAVE_PX = 128         # 炭素繊維の織り目の画像の大きさ（繰り返して貼る）


def details():
    """外板の継ぎ目・点検口・留め具・タイヤの横の刻印。透明な画像に描いて返す（OUT_SIZE に縮めてから重ねる）"""
    p = Painter()
    p.img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    p.d = ImageDraw.Draw(p.img)

    def seam(region, pts, bolts=0):
        p.line(region, pts, 0.0042, SEAM)
        for (a0, b0), (a1, b1) in zip(pts, pts[1:]):
            n = int(math.hypot(a1 - a0, b1 - b0) / bolts) if bolts else 0
            for k in range(n):
                t = (k + 0.5) / n
                x, y = p.px(region, a0 + (a1 - a0) * t, b0 + (b1 - b0) * t)
                p.d.ellipse([x - 4, y - 4 - 9, x + 4, y + 4 - 9], fill=BOLT)

    for r in ("left", "right"):
        seam(r, [(-0.83, 0.16), (-0.80, 0.47)], 0.07)                              # 鼻先と車体の合わせ目
        seam(r, [(0.62, 0.64), (0.66, 0.46), (0.72, 0.20)])
        seam(r, [(1.66, 0.70), (2.02, 0.665), (2.60, 0.640), (3.05, 0.585), (3.40, 0.50)], 0.16)   # エンジンの覆いの下の縁
        seam(r, [(2.08, 0.92), (2.10, 0.78), (2.06, 0.668)])
        seam(r, [(2.47, 0.52), (2.45, 0.34), (2.40, 0.20)], 0.08)                    # 張り出しの後ろの合わせ目
        seam(r, [(0.04, 0.50), (0.16, 0.50), (0.16, 0.575), (0.04, 0.575), (0.04, 0.50)])            # 点検口
        seam(r, [(2.86, 0.33), (3.02, 0.33), (3.02, 0.40), (2.86, 0.40), (2.86, 0.33)])
    seam("top", [(-0.80, -0.12), (-0.80, 0.12)], 0.05)
    seam("top", [(0.10, -0.16), (0.10, 0.16)], 0.06)
    seam("top", [(0.66, -0.24), (0.70, 0), (0.66, 0.24)])
    for sg in (1, -1):
        seam("top", [(1.02, sg * 0.40), (1.40, sg * 0.42), (1.78, sg * 0.40)], 0.12)
        seam("top", [(2.10, sg * 0.10), (2.60, sg * 0.055), (3.40, sg * 0.03)], 0.18)
    # タイヤの横：細い輪の刻みと、カバーの縁の留め具
    cx, cy = p.px("wheel", 0, 0)
    ppm = REGIONS["wheel"]["ppm"]
    for rad, a in ((0.344, 70), (0.283, 60), (0.262, 50), (0.250, 90)):
        q = rad * ppm
        p.d.ellipse([cx - q, cy - q, cx + q, cy + q], outline=(120, 124, 128, a), width=2)
    for k in range(16):
        a = math.radians(k * 22.5 + 11.25)
        x, y = cx + math.cos(a) * 0.224 * ppm, cy + math.sin(a) * 0.224 * ppm
        p.d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(150, 154, 158, 170))
    return p.img.resize((OUT_SIZE, OUT_SIZE), Image.LANCZOS)


def weave(path):
    """炭素繊維の綾織り（2目ごとに1目ずれる斜めの筋）。1枚で 8×8 目"""
    n, c = 8, WEAVE_PX // 8
    img = Image.new("RGB", (WEAVE_PX, WEAVE_PX))
    px = img.load()
    for y in range(WEAVE_PX):
        for x in range(WEAVE_PX):
            i, j = x // c, y // c
            warp = (i + j) % 4 < 2                                   # 縦の糸が上か、横の糸が上か
            t = ((x if warp else y) % c + 0.5) / c                   # 糸の丸み
            v = (40 if warp else 25) + 9 * math.sin(math.pi * t)
            px[x, y] = (int(v * 0.94), int(v), int(v * 1.07))
    img.save(path)
    return path


# ── 遠くを走る車（f1-car-low.glb）の塗り分け：R＝車体の色、G＝差し色、B＝そのほかの明るさ ──
# 色は web/js/scene/cars.js が車ごとに掛ける。塗装の画像の下の空いた所に、画像の無い材質の色見本を並べる
MASK_SIZE = 1024
SWATCHES = {"tyre": (0, 0, 40), "carbon": (0, 0, 36), "gloss": (0, 0, 30), "dark": (0, 0, 14), "grey": (0, 0, 140), "chrome": (0, 0, 190), "steel": (0, 0, 110),
            "lime": (0, 255, 0), "light": (0, 0, 60), "helmet": (0, 0, 235), "helmet_band": (0, 255, 0), "visor": (0, 0, 12), "suit": (150, 0, 0)}


def swatch_uv(name):
    k = list(SWATCHES).index(name)
    return (760 + (k % 8) * 190 + 80) / SIZE, 1 - (3560 + (k // 8) * 190 + 80) / SIZE


def mask(livery, path):
    import numpy as np
    img = Image.open(livery).convert("RGB")
    d = ImageDraw.Draw(img)
    k = OUT_SIZE / SIZE
    for r in ("flap", "flapb"):                                      # 後ろの翼の緑と青は、車体の色にする
        q = REGIONS[r]
        a = np.asarray(img).copy()
        y0, y1, x0, x1 = (int(v * k) for v in (q["y"], q["y"] + q["h"], q["x"], q["x"] + q["w"]))
        box = a[y0:y1, x0:x1]
        colored = (box.max(2).astype(int) - box.min(2)) > 70
        box[colored] = [int(GREEN[i:i + 2], 16) for i in (1, 3, 5)]
        img = Image.fromarray(a)
    a = np.asarray(img).astype(float) / 255
    basis = np.array([[int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)] for c in (GREEN, LIME, WHITE)])
    w = np.clip(a.reshape(-1, 3) @ np.linalg.inv(basis), 0, 1).reshape(a.shape)
    out = Image.fromarray((w * 255).round().astype("uint8"))
    d = ImageDraw.Draw(out)
    for n, c in SWATCHES.items():
        u, v = swatch_uv(n)
        x, y = u * OUT_SIZE, (1 - v) * OUT_SIZE
        d.rectangle([x - 40, y - 40, x + 40, y + 40], fill=c)
    out.resize((MASK_SIZE, MASK_SIZE), Image.LANCZOS).save(path)
    return path


BASE = Path(__file__).resolve().parent / "car_livery_base.jpg"


def paint(path):
    """塗装の画像。文字は Windows の字体で描く。字体の無い環境では、前に描いた下地（car_livery_base.jpg）を使う"""
    if Path(F + "bahnschrift.ttf").exists():
        p = Painter()
        side(p, "left")
        side(p, "right")
        top(p)
        wings(p)
        wheel(p)
        p.fill("carbon", CARBON)
        p.img.resize((OUT_SIZE, OUT_SIZE), Image.LANCZOS).save(BASE, quality=92)
    img = Image.open(BASE).convert("RGBA")
    img.alpha_composite(details())
    img.convert("RGB").save(path, quality=92)
    return path


if __name__ == "__main__":
    import sys
    paint(sys.argv[1] if len(sys.argv) > 1 else "livery.jpg")
