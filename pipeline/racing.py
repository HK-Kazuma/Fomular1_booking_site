"""⑨ 走行ラインと縁石：コースの形から「曲率最小のライン」を求め、縁石を置く場所を決める。

縁石は、車がコースの端いっぱいを使う所に置かれている：
  ・コーナーの頂点（イン側）
  ・コーナーの入口・出口（アウト側）
そこで、走行ラインを求め、コーナー（前後40mを含む）でラインが端から0.6m以内に来る区間を縁石にする。

走行ライン（曲率最小）：中心線の各点を横に α だけずらした点 P = C + α·N を並べ、
  ・Σ |P(i-1) − 2P(i) + P(i+1)|²（曲がり具合の合計）が最小
  ・|α| ≤ 幅/2 − 1.3m（車の半幅＋余裕）
となる α を、範囲つきの最小二乗法で解く（レースのライン研究でよく使われる方法）。
N は track.js と同じ左右の向き（進行方向を右に90°回した向き）。
"""
import numpy as np
import scipy.sparse as sp
from scipy.optimize import lsq_linear

CAR_MARGIN = 1.3      # 車の半幅＋余裕(m)
EDGE = 0.6            # 端からこの距離(m)以内なら縁石を使っている
CORNER_K = 1 / 400    # 半径400m未満をコーナーとみなす
CORNER_PAD = 10       # コーナーの前後に何点（4m間隔）含めるか = 40m
BRIDGE = 0.5          # 立体交差の上には縁石を置かない


def side_vectors(line):
    t = np.roll(line, -1, 0) - np.roll(line, 1, 0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    return np.c_[t[:, 1], -t[:, 0]]


def racing_line(line, widths):
    """各点の横ずれ α（+ は N の向き）"""
    n = len(line)
    N = side_vectors(line)
    lim = np.maximum(widths / 2 - CAR_MARGIN, 0.5)
    i = np.arange(n)
    D = sp.csr_matrix((np.r_[np.ones(n), -2 * np.ones(n), np.ones(n)],
                       (np.r_[i, i, i], np.r_[(i - 1) % n, i, (i + 1) % n])), shape=(n, n))
    A = sp.vstack([D @ sp.diags(N[:, 0]), D @ sp.diags(N[:, 1])]).tocsr()
    b = np.r_[D @ line[:, 0], D @ line[:, 1]]
    res = lsq_linear(A, -b, bounds=(-lim, lim), method="trf", lsmr_tol="auto", max_iter=2000)
    return res.x, lim


def signed_curvature(line):
    d1 = np.roll(line, -1, 0) - np.roll(line, 1, 0)
    d2 = np.roll(line, -1, 0) - 2 * line + np.roll(line, 1, 0)
    return (d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / (np.linalg.norm(d1, axis=1) ** 3 / 4 + 1e-9)


def _runs(mask, gap=3, minlen=4):
    """円周上の True の連続区間を [始まりの点, 点の数] で返す。gap 点以下のすき間はつなぐ"""
    n = len(mask)
    if mask.all():
        return [[0, n]]
    if not mask.any():
        return []
    start = int(np.where(~mask)[0][0])
    runs, cur = [], None
    for k in range(n + 1):
        j = (start + k) % n
        if mask[j] and k < n:
            cur = [start + k, start + k] if cur is None else [cur[0], start + k]
        elif cur is not None:
            runs.append(cur)
            cur = None
    merged = []
    for r in runs:
        if merged and r[0] - merged[-1][1] <= gap:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    return [[r[0] % n, r[1] - r[0] + 1] for r in merged if r[1] - r[0] + 1 >= minlen]


def kerbs(line, widths, bridge):
    """縁石の区間：[[左右(+1/-1), 始まりの点, 点の数], ...] と、走行ラインの横ずれ α"""
    alpha, lim = racing_line(line, widths)
    k = signed_curvature(line)
    ks = np.convolve(np.r_[k[-3:], k, k[:3]], np.ones(7) / 7, "valid")     # 前後12mでならす
    corner = np.abs(ks) > CORNER_K
    wide = corner.copy()
    for s in range(1, CORNER_PAD + 1):
        wide |= np.roll(corner, s) | np.roll(corner, -s)
    at_edge = np.abs(alpha) > lim - EDGE
    out = []
    for side in (1, -1):
        m = at_edge & wide & (np.sign(alpha) == side) & (np.asarray(bridge) < BRIDGE)
        for _ in range(2):                       # 前後に8m延ばす（縁石は使う所より少し長い）
            m = m | np.roll(m, 1) | np.roll(m, -1)
        out += [[side, i0, ln] for i0, ln in _runs(m)]
    return out, alpha
