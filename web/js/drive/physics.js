// 走行モードの車の動き。F1マシンのおおよその値（質量・出力・空気の力）で計算する。
// キーボードでも走れるように、ハンドルは「いまの速さで曲がれる限界」に対する割合で効かせる
import * as THREE from "three";
import { PIT_LIMIT_KMH } from "../scene/pitLayout.js";

export const SPEC = {
  mass: 800,            // kg（ドライバーこみ）
  power: 740e3,         // W（約1000馬力）
  drag: 0.93,           // N/(m/s)²。最高速が約330km/hになる値
  roll: 260,            // N
  wheelbase: 3.6,
  minRadius: 7.5,       // 一番小さく曲がれる半径(m)
  halfWidth: 1.0,
  halfLength: 2.75,
};
const G = 9.81;
// 使える力（重力の何倍か）。速いほどダウンフォースで増える
const GRIP = { side: (v) => 1.95 + 0.00042 * v * v, brake: (v) => 1.75 + 0.00046 * v * v, drive: (v) => 1.15 + 0.00022 * v * v };
const SURFACE = { road: { grip: 1, drag: 0 }, kerb: { grip: 0.9, drag: 0.4 }, grass: { grip: 0.42, drag: 5.5 } };
const STEP = 1 / 120;

// ピットレーンの制限速度（自動のリミッター）。線の手前から減速して、線の所で制限速度になるようにする
const PIT_SPEED = PIT_LIMIT_KMH / 3.6, PIT_BRAKE = 28;   // m/s、m/s²
function pitCap(where, ground, forward) {
  if (!where.inPit) return Infinity;
  const { limitFrom, limitTo } = ground.pit.limits, s = where.pit.s;
  if (s > limitTo) return forward ? Infinity : PIT_SPEED;
  if (s >= limitFrom || !forward) return PIT_SPEED;
  return Math.sqrt(PIT_SPEED ** 2 + 2 * PIT_BRAKE * (limitFrom - s));
}

export function createCarState() {
  return { x: 0, z: 0, heading: 0, vx: 0, vz: 0, yawRate: 0, steer: 0, speed: 0, accel: 0, side: 0, where: null, surface: "road", hit: 0 };
}

// input：throttle・brake（0〜1）、steer（-1 右 〜 1 左）
export function stepCar(car, input, ground, dt) {
  let left = Math.min(dt, 0.1);
  car.hit = 0;
  while (left > 1e-6) {
    const h = Math.min(STEP, left);
    left -= h;
    substep(car, input, ground, h);
  }
}

function substep(car, input, ground, h) {
  car.where = ground.locate(car.x, car.z, car.where?.index ?? -1, car.where ?? {});
  car.surface = ground.surface(car.where, car.x, car.z);
  const surf = SURFACE[car.surface];

  let fx = Math.sin(car.heading), fz = Math.cos(car.heading);
  let vf = car.vx * fx + car.vz * fz;
  const v = Math.abs(vf);

  // 前後の力
  let a = 0;
  const reversing = input.brake > 0 && input.throttle === 0 && vf < 0.6;
  if (reversing) a -= vf > -7 ? 5 * input.brake : 0;
  else if (input.brake > 0) a -= Math.sign(vf) * GRIP.brake(v) * G * surf.grip * input.brake;
  if (input.throttle > 0) {
    const limit = GRIP.drive(v) * G * surf.grip;
    a += Math.min(limit, SPEC.power / (SPEC.mass * Math.max(v, 1))) * input.throttle * (vf < -0.5 ? 2 : 1);
  }
  const resist = (SPEC.drag * v * v + SPEC.roll) / SPEC.mass + surf.drag * Math.min(1, v / 14) + (input.throttle === 0 && !reversing ? 1.2 : 0);
  a -= Math.sign(vf) * resist;
  const before = vf;
  vf += a * h;
  let cap = pitCap(car.where, ground, fx * car.where.tx + fz * car.where.tz >= 0);
  car.limited = cap < Infinity;
  if (car.limited) cap = Math.sqrt(Math.max(0, cap ** 2 - (car.vx * fz - car.vz * fx) ** 2));   // 横すべりの分も入れて制限速度まで
  if (Math.abs(vf) > cap) vf = Math.sign(vf) * Math.max(cap, Math.abs(before) - PIT_BRAKE * 1.25 * h);
  if (!reversing && input.throttle === 0 && before * vf < 0) vf = 0;   // 止まったら逆へ動き出さない
  car.accel += ((vf - before) / h - car.accel) * Math.min(1, h * 8);

  // 曲がる力：ブレーキ・加速と分け合う
  const used = Math.min(1, Math.abs(a) / (GRIP.brake(v) * G * surf.grip));
  const sideMax = GRIP.side(v) * G * surf.grip * Math.sqrt(1 - 0.55 * used * used);
  // ハンドルは少し遅れて付いてくる。戻すほうが速い
  const quick = Math.abs(input.steer) < Math.abs(car.steer) || input.steer * car.steer < 0 ? 9 : 4.8;
  car.steer += THREE.MathUtils.clamp(input.steer - car.steer, -quick * h, quick * h);
  const bend = Math.min(1 / SPEC.minRadius, (sideMax * 1.03) / Math.max(v * v, 1));
  const wantYaw = car.steer * bend * vf;
  car.yawRate += (wantYaw - car.yawRate) * Math.min(1, h * 11);
  car.heading += car.yawRate * h;

  // 横すべり：タイヤの力の分だけ、進む向きが車の向きに付いてくる
  const oldFx = fx, oldFz = fz;
  let vl = car.vx * fz - car.vz * fx;               // 左向きの速さ
  const wx = oldFx * vf + oldFz * vl, wz = oldFz * vf - oldFx * vl;
  fx = Math.sin(car.heading); fz = Math.cos(car.heading);
  vf = wx * fx + wz * fz;
  vl = wx * fz - wz * fx;
  const fix = THREE.MathUtils.clamp(-vl, -sideMax * h, sideMax * h);
  vl += fix;
  car.side += (fix / h - car.side) * Math.min(1, h * 8);
  car.vx = fx * vf + fz * vl;
  car.vz = fz * vf - fx * vl;
  car.x += car.vx * h;
  car.z += car.vz * h;

  collide(car, ground);
  car.speed = car.vx * Math.sin(car.heading) + car.vz * Math.cos(car.heading);
}

// 壁：横の位置を壁の内側に戻し、壁へ向かう速さを消して、こすった分だけ遅くする
function collide(car, ground) {
  const w = ground.rails(ground.locate(car.x, car.z, car.where.index, car.where));
  const rel = car.heading - Math.atan2(w.tx, w.tz);
  const reach = SPEC.halfWidth * Math.abs(Math.cos(rel)) + SPEC.halfLength * Math.abs(Math.sin(rel));
  const sg = w.lat > 0 ? 1 : -1;
  let over = Math.abs(w.lat) + reach - (sg > 0 ? w.left : w.right);
  if (over <= 0) return;
  if (w.soft) over = Math.min(over, 0.08);          // ピットの壁の始まりで、一度に大きく動かさない
  const nx = w.tz * sg, nz = -w.tx * sg;            // 壁へ向かう向き
  car.x -= nx * over; car.z -= nz * over;
  const into = car.vx * nx + car.vz * nz;
  if (into <= 0) return;
  car.hit = Math.max(car.hit, into);
  let along = car.vx * w.tx + car.vz * w.tz;
  along -= Math.sign(along) * Math.min(Math.abs(along), into * 0.45 + 0.02);
  car.vx = w.tx * along - nx * into * 0.12;
  car.vz = w.tz * along - nz * into * 0.12;
  // 車の向きも壁に沿わせる（刺さったまま動けなくならないように）
  const dir = Math.cos(rel) >= 0 ? 0 : Math.PI;
  const off = Math.atan2(Math.sin(dir - rel), Math.cos(dir - rel));
  car.heading += THREE.MathUtils.clamp(off, -0.05, 0.05);
}

// 速さ → ギア（1〜8）とエンジンの回転の割合（表示用）
const GEAR_TOP = [27, 38, 48, 58, 67, 76, 85, 97];
export function gearOf(speed, prev = 1) {
  if (speed < -0.3) return { gear: -1, rev: Math.min(1, -speed / 8) };
  let g = Math.max(1, prev);
  while (g < 8 && speed > GEAR_TOP[g - 1] * 0.985) g++;
  while (g > 1 && speed < GEAR_TOP[g - 2] * 0.90) g--;
  return { gear: g, rev: THREE.MathUtils.clamp(speed / GEAR_TOP[g - 1], 0.18, 1) };
}
