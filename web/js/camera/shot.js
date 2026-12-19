// カメラワーク（look.json の shots）を、時間 → カメラの位置・注視点・画角に直す。
//
// キーは { t, pos, target, lens }。t は 0〜1（全体の長さに対する割合）、pos・target は m、lens は 35mm判の焦点距離（mm）。
// 位置と注視点はそれぞれ曲線（Catmull-Rom）でつなぐので、キーの所で折れ曲がらない。
// 全体の時間にはイーズイン／アウトをかけ、動き出しと止まる所をゆっくりにする（急に回らない）。
// 向きは「位置から注視点を見る」で決めるので、カメラが傾いたり裏返ったりしない。
import * as THREE from "three";

// ゆっくり動き出し、ゆっくり止まる（5次のスムーズステップ。速さも加速度も両端で 0）
export const easeInOut = (t) => t * t * t * (t * (6 * t - 15) + 10);

// 焦点距離（mm）→ 縦の画角（度）。three.js の setFocalLength と同じ式（フィルム幅 35mm、横長なら高さは 35/縦横比）
export function lensToFov(lens, aspect) {
  const filmHeight = 35 / Math.max(aspect, 1);
  return THREE.MathUtils.radToDeg(2 * Math.atan(filmHeight / 2 / lens));
}

// keys の "current" / "seat" を実際の値に置き換えてから渡す。
//   resolved: [{ t, pos: Vector3, target: Vector3, fov }]
export function createShotPath(resolved) {
  const keys = [...resolved].sort((a, b) => a.t - b.t);
  const posCurve = new THREE.CatmullRomCurve3(keys.map((k) => k.pos), false, "centripetal");
  const tgtCurve = new THREE.CatmullRomCurve3(keys.map((k) => k.target), false, "centripetal");
  const n = keys.length - 1;
  // 時間 u（0〜1）→ 曲線の上の位置（キー i〜i+1 のあいだなら (i + 割合) / n）
  function curveParam(u) {
    for (let i = 0; i < n; i++) {
      const a = keys[i].t, b = keys[i + 1].t;
      if (u <= b || i === n - 1) {
        const f = b > a ? THREE.MathUtils.clamp((u - a) / (b - a), 0, 1) : 1;
        return { s: (i + f) / n, i, f };
      }
    }
    return { s: 1, i: n - 1, f: 1 };
  }
  // 時間 t（0〜1、イーズ前）の姿勢
  function sample(t, out = { pos: new THREE.Vector3(), target: new THREE.Vector3(), fov: 35 }) {
    const u = easeInOut(THREE.MathUtils.clamp(t, 0, 1));
    const { s, i, f } = curveParam(u);
    posCurve.getPoint(s, out.pos);
    tgtCurve.getPoint(s, out.target);
    // 画角はキーのあいだをなめらかに（スムーズステップ）
    const w = f * f * (3 - 2 * f);
    out.fov = keys[i].fov + (keys[i + 1].fov - keys[i].fov) * w;
    return out;
  }
  return { sample, keys };
}

// カメラの向き：位置から注視点を見る。真下を見ているあいだ（トップ画面）は「画面の上」が決まらず、
// ふつうの lookAt だと急にくるっと回ってしまう。そこで、前のコマの「画面の上」を引き継ぎ、
// 水平に近づくほど空の方向（真上）へ寄せる。最後は傾き（ロール）のない向きになる。
//   state … { up: Vector3 }（コマをまたいで持つ）。最初は今のカメラの「画面の上」
const _m = new THREE.Matrix4();
const _dir = new THREE.Vector3();
const _up = new THREE.Vector3();
const WORLD_UP = new THREE.Vector3(0, 1, 0);
export function orient(camera, pos, target, state) {
  _dir.subVectors(target, pos).normalize();
  const vertical = Math.abs(_dir.y);                  // 1 = 真下（真上）を見ている
  const w = THREE.MathUtils.smoothstep(vertical, 0.75, 0.98);
  _up.copy(WORLD_UP).multiplyScalar(1 - w).addScaledVector(state.up, w);
  if (_up.lengthSq() < 1e-6) _up.copy(state.up);
  _m.lookAt(pos, target, _up.normalize());
  camera.quaternion.setFromRotationMatrix(_m);
  state.up.set(0, 1, 0).applyQuaternion(camera.quaternion);
}
export const orientState = (camera) => ({ up: new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion) });
