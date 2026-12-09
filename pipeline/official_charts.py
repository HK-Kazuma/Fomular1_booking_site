"""公式の座席表PDF（鈴鹿サーキット F1日本GP 公式サイトの「座席表」）から、
席種ごとのブロック・列数・席数を読み取って pipeline/official/seat_charts.json に書き出す。

PDF 自体は公式の著作物なのでリポジトリには入れない。ダウンロードしたものを置いたフォルダを渡す：
  python official_charts.py <PDFを置いたフォルダ>        （f1_v1.pdf, f1_b2.pdf, … が入っているフォルダ）
PDFの入手元：https://www.suzukacircuit.jp/f1/ticket/images/seat/pdf/f1_<席種>.pdf
  （席種：v1 v2 a1 a2 b1 b2 c d e g h i m o p q1 q2 r s）
必要なもの：poppler-utils の pdftotext（-bbox で文字の位置を読む）

読み取り方：
  ・「Ａブロック」などの見出しの位置と、「3列」の列ラベル・「1→8」「1-2」の席番号の範囲を位置つきで取り、
    いちばん近い見出し（その上にあるもの）のブロックに割り当てる
  ・席数 ＝ 席番号の範囲の長さの合計。席の欠け（「1-2 11-12」のような途中が無い列）もそのまま数える
  ・公式の図は「略図」。ブロックのスタンド上の位置までは分からない（並び順だけ）
"""
import json
import re
import subprocess
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

OUT = Path(__file__).resolve().parent / "official" / "seat_charts.json"
WORD = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>')
RANGE = re.compile(r"^(\d{1,3})\s*[→\-－–~〜]\s*(\d{1,3})$")


def _words(pdf: Path):
    html = subprocess.run(["pdftotext", "-bbox", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    for page in html.split("<page ")[1:]:
        yield [(float(a), float(b), float(c), float(d), unicodedata.normalize("NFKC", t))
               for a, b, c, d, t in WORD.findall(page)]


def _join_ranges(words):
    """「1」「→」「12」のように文字がばらけているPDF（O席など）を「1→12」にまとめる。"""
    ARROW = "→-－–~〜"
    lines = defaultdict(list)
    for w in words:
        lines[round(w[1])].append(w)
    out = []
    for y in sorted(lines):
        ws = sorted(lines[y], key=lambda w: w[0])
        i = 0
        while i < len(ws):
            x0, y0, x1, y1, t = ws[i]
            # 数字 + 矢印だけの語 + 数字（または「1→」「→12」の組み合わせ）を1語に
            while i + 1 < len(ws):
                n = ws[i + 1][4]
                if (t[-1:] in ARROW and re.fullmatch(r"\d{1,3}", n)) or \
                   (re.fullmatch(r"\d{1,3}", t) and n and n[0] in ARROW and len(n) <= 5) or \
                   (re.fullmatch(r"\d{1,3}[" + ARROW + r"]", t) and re.fullmatch(r"\d{1,3}", n)) or \
                   (re.fullmatch(r"\d{1,3}", t) and n in tuple(ARROW)):
                    t, x1 = t + n, ws[i + 1][2]
                    i += 1
                    continue
                break
            out.append((x0, y0, x1, y1, t))
            i += 1
    return out


def parse_page(words):
    words = _join_ranges(words)
    heads = [(x0, y0, x1, y1, t[:-4]) for x0, y0, x1, y1, t in words if t.endswith("ブロック") and len(t) <= 6]
    if not heads:
        return {}
    blocks = defaultdict(lambda: {"rows": set(), "ranges": defaultdict(list)})

    def owner(x, y):
        best = None
        for hx0, hy0, hx1, hy1, name in heads:
            if hy0 > y:
                continue                                   # 見出しは列より上にある
            cost = abs((hx0 + hx1) / 2 - x) + 0.05 * (y - hy0)
            if best is None or cost < best[0]:
                best = (cost, name)
        return best[1]

    for x0, y0, x1, y1, t in words:
        xc = (x0 + x1) / 2
        m = re.fullmatch(r"(\d{1,2})列", t)
        if m:
            blocks[owner(xc, y0)]["rows"].add(int(m.group(1)))
            continue
        m = RANGE.match(t)
        if m and y0 > min(h[1] for h in heads):
            a, b = int(m.group(1)), int(m.group(2))
            if 0 < a <= b <= 40:
                blocks[owner(xc, y0)]["ranges"][round(y0)].append((a, b))
    out = {}
    for name, b in blocks.items():
        per_row = [sum(e - s + 1 for s, e in r) for r in b["ranges"].values()]
        out[name] = {"rows": max(b["rows"], default=0), "rowCount": len(per_row), "seats": sum(per_row),
                     "maxSeatsPerRow": max(per_row, default=0)}
    return out


def parse_pdf(pdf: Path):
    blocks = {}
    for page in _words(pdf):
        for name, v in parse_page(page).items():
            if name in blocks:                              # 同じ名前が別ページ（段違い）に出るとき
                key = name
                while key in blocks:
                    key += "'"
                name = key
            blocks[name] = v
    return blocks


def main(folder: Path):
    out = {}
    for pdf in sorted(folder.glob("f1_*.pdf")):
        stand = pdf.stem[3:].upper()
        blocks = parse_pdf(pdf)
        out[stand] = {
            "source": f"https://www.suzukacircuit.jp/f1/ticket/images/seat/pdf/{pdf.name}",
            "blocks": blocks,
            "blockCount": len(blocks),
            "maxRows": max((b["rows"] for b in blocks.values()), default=0),
            "seats": sum(b["seats"] for b in blocks.values()),
        }
        print(f"{stand:3s} ブロック{len(blocks):3d}  最大列 {out[stand]['maxRows']:2d}  席数 {out[stand]['seats']:6d}")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("->", OUT)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("."))
