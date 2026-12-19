"""⑬ メインスタンドの屋根と、V1 の後ろの建物：ホームストレートの写真と航空写真から作って .glb に書き出す。

  python model_main_stand.py   # → web/assets/models/main-grandstand.glb、models.json に登録

席（V1・V2 のスタンド）は予約の仕組み（stands.json）が作るので、ここでは作らない。足すのは席の「上と後ろ」だけ：
  大屋根（V2 の上）… 奥から前（コース側）へ張り出す薄い屋根。前ほど薄く少し高い。最後列の後ろ・屋根の下に窓の帯
  V2 の裏側（白い柱の並ぶ屋根の縁・庇と斜めの支柱・看板・塔と階段・石段と植え込み）… 形は v2_back.py
  V1 の後ろの建物（OSM の「VIP」、V2 の南東の先）と、その裏のパドックトンネルの入口 … 形は vip_suite.py
  手すり            … V2 の最前列の前
大屋根の寸法は写真からの目分量（屋根の高さ・張り出しなど）。

上から席を選ぶとき、大屋根は席を隠すので、そのスタンドを選んでいるあいだは隠す（models.json の hideWith）。
"""
import json

import numpy as np
from shapely.geometry import Polygon

import config as C
import ortho
import signs
import v2_back
import vip_suite
from blender_ref import Ground
from glb import Builder, Glb, srgb_to_linear

MODEL_ID = "main-grandstand"
NAME = "メインスタンド"
UPPER, LOWER = "V2", "V1"      # 屋根のかかる上のスタンド、その前の下のスタンド
VIP_NAME = "VIP"               # ガラスの建物（OSM の名前）

# 大屋根（V2 の最後列の上面からの高さ、V2 の最前列からの奥行き）
ROOF_FRONT, ROOF_BACK = -7.0, 23.0     # 前へ7m張り出し、最後列の1.4m後ろまで
ROOF_END_PAD = (1.5, 4.0)              # 北西の端・南東の端をどれだけ延ばすか
UNDER_BACK, UNDER_FRONT = 3.6, 5.7     # 屋根の裏の高さ（後ろ・前）
TOP_BACK, TOP_FRONT = 5.8, 6.2         # 屋根の上面の高さ（後ろ・前）。前ほど薄い

CONCOURSE = 0.3        # V1 の後ろの建物の前の通路＝V1 の最後列の上面＋これ

COLORS = {             # 画面の色・金属らしさ・ざらつき（屋根の上面は航空写真から）
    "soffit": ("#d3d7d9", 0.1, 0.6),
    "rib": ("#eceeed", 0.1, 0.5),
    "frame": ("#e4e6e5", 0.1, 0.5),
    "glass": ("#7ea3a6", 0.15, 0.15),
    "teal": ("#5fae9f", 0.1, 0.3),       # 下の階のガラスの手すりの帯
    "mullion": ("#dfe3e4", 0.1, 0.5),
    "panel": ("#a7adb1", 0.3, 0.45),     # 端のU字の金属の板
    "hull": ("#bcbfbe", 0.0, 0.85),      # 建物の下面・柱（コンクリート）
    "concrete": ("#d8d3c8", 0.0, 0.9),
    "dark": ("#3a3f44", 0.0, 0.7),
    "steel": ("#c3c8cb", 0.3, 0.4),      # 手すり
    **vip_suite.COLORS,
    **v2_back.COLORS,
}


class Frame:
    """スタンドに沿った座標：s＝長さ方向（南東が＋）、d＝V2 の最前列の線から奥（コースから離れる向き）"""

    def __init__(self, section):
        self.o = np.array(section["origin"])[[0, 2]]
        self.t = -np.array(section["u"])
        self.n = np.array(section["v"])

    def w(self, s, d):
        return self.o + self.t * s + self.n * d

    def sd(self, p):
        q = np.asarray(p) - self.o
        return float(q @ self.t), float(q @ self.n)


def main_roof(B_roof, B_base, frame, upper):
    """V2 の上の大屋根・最後列の後ろの窓の帯。後ろの縁と白い柱は v2_back.py"""
    s_all = []
    for sec in upper["sections"]:
        o = np.array(sec["origin"])[[0, 2]]
        s_all += [frame.sd(o)[0], frame.sd(o + np.array(sec["u"]) * sec["width"])[0]]
    s0, s1 = min(s_all) - ROOF_END_PAD[0], max(s_all) + ROOF_END_PAD[1]
    top = max(max(r) for sec in upper["sections"] for r in sec["rowTops"])     # 最後列の上面

    def y(d, back, front):
        f = (d - ROOF_BACK) / (ROOF_FRONT - ROOF_BACK)
        return top + back + (front - back) * f

    def p3(s, d, yy):
        x, z = frame.w(s, d)
        return [x, yy, z]

    corners = [(s0, ROOF_BACK), (s1, ROOF_BACK), (s1, ROOF_FRONT), (s0, ROOF_FRONT)]
    bottom = [p3(s, d, y(d, UNDER_BACK, UNDER_FRONT)) for s, d in corners]
    upper_face = [p3(s, d, y(d, TOP_BACK, TOP_FRONT)) for s, d in corners]
    B_roof.hexa("soffit", bottom, upper_face, top_mat="roof")

    # 最後列の後ろの壁の上から屋根の裏まで：窓の帯（スタンドのエリアごと）
    depth = upper["sections"][0]["rows"] * 0.8
    for sec in upper["sections"]:
        o = np.array(sec["origin"])[[0, 2]]
        sa, sb = sorted([frame.sd(o)[0], frame.sd(o + np.array(sec["u"]) * sec["width"])[0]])
        wall_top = max(sec["rowTops"][-1]) + 1.2
        y_under = y(depth, UNDER_BACK, UNDER_FRONT)
        c = frame.w((sa + sb) / 2, depth + 0.3)
        B_base.box("glass", [c[0], (wall_top + y_under) / 2, c[1]], (sb - sa, y_under - wall_top, 0.12), frame.t)
        for i in range(int((sb - sa) / 3.0) + 1):
            m = frame.w(sa + i * (sb - sa) / int((sb - sa) / 3.0), depth + 0.22)
            B_base.box("mullion", [m[0], (wall_top + y_under) / 2, m[1]], (0.15, y_under - wall_top, 0.15), frame.t)
    return lambda d: y(d, TOP_BACK, TOP_FRONT)           # 上面の高さ


def section_range(frame, sec):
    o = np.array(sec["origin"])[[0, 2]]
    return sorted([frame.sd(o)[0], frame.sd(o + np.array(sec["u"]) * sec["width"])[0]])


def vip_building(B_box, B_base, frame, lower, ground):
    """V1 の後ろの建物とパドックトンネルの入口。前の通路の高さは、その前の V1 の最後列に合わせる"""
    tops = [max(sec["rowTops"][-1]) for sec in lower["sections"]
            if section_range(frame, sec)[1] > vip_suite.S0 and section_range(frame, sec)[0] < vip_suite.S1 - 15]
    vip_suite.build_vip(B_box, B_base, frame, ground, max(tops) + CONCOURSE)


def stand_railings(B, upper):
    """V2 の最前列の前の腰壁（stands.js と同じ位置）の上の手すり"""
    for sec in upper["sections"]:
        o = np.array(sec["origin"])[[0, 2]]
        u, v = np.array(sec["u"]), np.array(sec["v"])
        a0 = sec["rowStart"][0] - 0.4
        a1 = sec["rowStart"][0] + sec["rowSeats"][0] * 0.5 + 0.4
        top = min(sec["rowTops"][0]) + 0.6
        B.railing("steel", o + u * a0 - v * 0.15, o + u * a1 - v * 0.15, top, top, height=1.0)


def build():
    stands = {s["id"]: s for s in json.loads((C.OUT / "stands.json").read_text(encoding="utf-8"))}
    st = json.loads((C.OUT / "structures.json").read_text(encoding="utf-8"))
    vip = next(b for b in st["buildings"] if b["name"] == VIP_NAME)
    upper, lower = stands[UPPER], stands[LOWER]
    frame = Frame(upper["sections"][0])
    ground, photo = Ground(), ortho.load()

    B_roof, B_box, B_base = Builder(), Builder(), Builder(up=v2_back.FLAT)
    roof_y = main_roof(B_roof, B_base, frame, upper)
    v2_back.build_v2_back(B_roof, B_base, frame, ground, roof_y)
    vip_building(B_box, B_base, frame, lower, ground)
    stand_railings(B_base, upper)

    def photo_color(poly, fallback):
        c = photo.roof_color(np.array(poly.exterior.coords)[:-1]) if photo else None
        return c or fallback

    glb = Glb()
    mats = {k: glb.material(k, srgb_to_linear(c), metallic=m, roughness=r) for k, (c, m, r) in COLORS.items()}
    roof_hex = "#4f7fb0"   # 屋根は色つき（写真の色は使わない）
    box_hex = "#3f8f7a"
    mats["roof"] = glb.material("roof", srgb_to_linear(roof_hex), metallic=0.2, roughness=0.5)
    mats["box_roof"] = glb.material("box_roof", srgb_to_linear(box_hex), roughness=0.7)
    atlas, _ = signs.atlas_jpeg()
    mats["signs"] = glb.material("signs", image=atlas, roughness=0.6, unlit=False)
    mats.update(vip_suite.materials(glb))
    mats.update(v2_back.materials(glb))
    counts = {}
    # ノードの名前は models.json の hideWith で使う（three.js が使えない記号 . : / [ ] は入れない）
    for name, B in (("roof-V2", B_roof), ("box-V1", B_box), ("structure", B_base)):
        for k, v in B.triangle_count().items():
            counts[k] = counts.get(k, 0) + v
        B.rename(mats)
        B.to_glb(glb, name)
    return glb, vip, counts, (roof_hex, box_hex)


def register(vip_id):
    path = C.OUT / "models" / "models.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"models": []}
    entry = {"id": MODEL_ID, "name": NAME, "file": f"{MODEL_ID}.glb", "replaces": [str(vip_id)],
             "replacesRoofs": [UPPER],
             "hideWith": {"roof-V2": [LOWER, UPPER]}}
    old = next((m for m in data["models"] if m["id"] == MODEL_ID), None)
    if old:
        entry = {**old, **entry}
    data["models"] = [m for m in data["models"] if m["id"] != MODEL_ID] + [entry]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    glb, vip, counts, colors = build()
    out = C.OUT / "models" / f"{MODEL_ID}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    glb.write(out)
    register(vip["id"])
    print(f"{NAME}: 三角形 {sum(counts.values())}（{', '.join(f'{k} {v}' for k, v in counts.items())}）")
    print(f"材質 {len(counts)}  屋根の色 {colors[0]}（ガラスの建物 {colors[1]}）  {out}  {out.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
