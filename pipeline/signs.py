"""架空の看板の画像（1枚の画像に看板を並べた「アトラス」）。

実在の会社名・ロゴは使わない。名前はすべて作りもの（実在のスポンサーに似せた名前にもしない）。
色の組み合わせ（赤地に白、黒地に白、黄地に赤…）だけを、実際のピットビルの看板の雰囲気に合わせている。

  CELLS 個の看板を、横長（CELL_W × CELL_H ピクセル）で縦に並べる。cell_uv(i) で i 番目の看板の UV を返す。
"""
import io

from PIL import Image, ImageDraw, ImageFont

CELL_W, CELL_H = 1024, 64
CELLS = 16
PAD = 4                  # 上下の余白（縮小表示のとき、となりの看板の色がにじまないように）

# ガレージの上の看板（地の色, 字の色）。名前は作りもの
GARAGE_SIGNS = [
    ("ORVEX OIL", "#c8102e", "#ffffff"),
    ("KAMORI PLUG", "#ffffff", "#c8102e"),
    ("TOVANI TYRE", "#15181c", "#ffffff"),
    ("NEXARU", "#1d4fa0", "#ffffff"),
    ("SEIKURA MOTORS", "#ffffff", "#15181c"),
    ("LUMATIQ", "#f2c300", "#c8102e"),
    ("ZENTARO", "#15181c", "#f2c300"),
    ("MIRAKO LOGISTICS", "#eceeec", "#1d4fa0"),
    ("TAKAMIZU", "#c8102e", "#ffffff"),
    ("HAYANO RACING", "#15181c", "#ffffff"),
    ("GRIDVIEW", "#7a2fd6", "#ffffff"),
    ("OKUSORA DRIVE", "#0f6e5a", "#ffffff"),
]
# 2階の手すりの横断幕（白地に色の字を2回くり返す）
BANNERS = [
    ("NEXARU", "#1d4fa0"),
    ("ORVEX OIL", "#c8102e"),
    ("TOVANI TYRE", "#15181c"),
    ("LUMATIQ", "#d18f00"),
]
GARAGE_CELLS = list(range(len(GARAGE_SIGNS)))
BANNER_CELLS = list(range(len(GARAGE_SIGNS), len(GARAGE_SIGNS) + len(BANNERS)))

FONTS = ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf"]


def font(size):
    for f in FONTS:
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def draw_text(d, text, x0, x1, y0, y1, color):
    """(x0..x1, y0..y1) の真ん中に、はみ出さない大きさで字を書く"""
    size = int((y1 - y0) * 0.72)
    while size > 8:
        f = font(size)
        l, t, r, b = d.textbbox((0, 0), text, font=f)
        if r - l <= (x1 - x0) * 0.9:
            break
        size -= 2
    d.text(((x0 + x1 - (r - l)) / 2 - l, (y0 + y1 - (b - t)) / 2 - t), text, font=f, fill=color)


def atlas_jpeg():
    img = Image.new("RGB", (CELL_W, CELL_H * CELLS), "#eceeec")
    d = ImageDraw.Draw(img)
    for i, (name, bg, fg) in enumerate(GARAGE_SIGNS):
        y = i * CELL_H
        d.rectangle([0, y, CELL_W, y + CELL_H], fill=bg)
        draw_text(d, name, 0, CELL_W, y + PAD, y + CELL_H - PAD, fg)
    for j, (name, fg) in enumerate(BANNERS):
        y = BANNER_CELLS[j] * CELL_H
        d.rectangle([0, y, CELL_W, y + CELL_H], fill="#ffffff")
        for k in range(2):
            draw_text(d, name, CELL_W * k / 2, CELL_W * (k + 1) / 2, y + PAD + 6, y + CELL_H - PAD - 6, fg)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue(), img


# 芝生に立てる看板（横:縦 = 4:1。地の色, 字の色）。ホームストレートの横断幕・ピットウォール（web/js/scene/layout.js）と同じ名前・色
BOARD_SIGNS = [
    ("OKUSORA", "#1f9d55", "#ffffff"),
    ("NEXARU", "#1d5fa8", "#ffffff"),
]
BOARD_W, BOARD_H = 512, 128


def board_atlas_jpeg():
    """芝生の看板のアトラス（BOARD_W × BOARD_H の看板を縦に並べる）"""
    img = Image.new("RGB", (BOARD_W, BOARD_H * len(BOARD_SIGNS)), "#eceeec")
    d = ImageDraw.Draw(img)
    for i, (name, bg, fg) in enumerate(BOARD_SIGNS):
        y = i * BOARD_H
        d.rectangle([0, y, BOARD_W, y + BOARD_H], fill=bg)
        draw_text(d, name, 0, BOARD_W, y + PAD + 10, y + BOARD_H - PAD - 10, fg)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue(), img


# スタンドの上の広告塔（B 席の後ろ）の看板（横:縦 = 8:3）。白地に色の字（B 席の写真の雰囲気）。名前は作りもの
BILLBOARD_SIGNS = [
    ("KAMORI", "#ffffff", "#1d4fa0"),
    ("TOVANI", "#ffffff", "#15181c"),
    ("SEIKURA", "#ffffff", "#c8102e"),
    ("NEXARU", "#1d4fa0", "#ffffff"),
    ("LUMATIQ", "#ffffff", "#d18f00"),
    ("ORVEX", "#c8102e", "#ffffff"),
    ("MIRAKO", "#ffffff", "#0f6e5a"),
    ("ZENTARO", "#15181c", "#f2c300"),
]
BILL_W, BILL_H = 512, 192


def billboard_atlas_jpeg():
    """広告塔の看板のアトラス（BILL_W × BILL_H の看板を縦に並べる）。白地の看板は細い灰色の枠つき"""
    img = Image.new("RGB", (BILL_W, BILL_H * len(BILLBOARD_SIGNS)), "#eceeec")
    d = ImageDraw.Draw(img)
    for i, (name, bg, fg) in enumerate(BILLBOARD_SIGNS):
        y = i * BILL_H
        d.rectangle([0, y, BILL_W, y + BILL_H], fill=bg)
        if bg == "#ffffff":
            d.rectangle([3, y + PAD + 2, BILL_W - 4, y + BILL_H - PAD - 3], outline="#c9cdd0", width=3)
        draw_text(d, name, 0, BILL_W, y + PAD + 34, y + BILL_H - PAD - 34, fg)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue(), img


def billboard_uv(i):
    h = BILL_H * len(BILLBOARD_SIGNS)
    return (0.0, (i * BILL_H + PAD) / h, 1.0, ((i + 1) * BILL_H - PAD) / h)


def board_uv(i):
    h = BOARD_H * len(BOARD_SIGNS)
    return (0.0, (i * BOARD_H + PAD) / h, 1.0, ((i + 1) * BOARD_H - PAD) / h)


def cell_uv(i):
    """i 番目の看板の UV（左, 上, 右, 下）。上下の余白は使わない"""
    h = CELL_H * CELLS
    return (0.0, (i * CELL_H + PAD) / h, 1.0, ((i + 1) * CELL_H - PAD) / h)
