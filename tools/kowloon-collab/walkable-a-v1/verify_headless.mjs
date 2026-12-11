#!/usr/bin/env node
// 区間A rev2 ヘッドレス検証: index.html から RECTS/floorAt/ROUTE の実コードを抽出して実行する。
// ロジック検証のみ。実ブラウザ描画・実機fps・ロード時間・ピークメモリは未確認。
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const html = readFileSync(join(here, 'index.html'), 'utf8');
const start = html.indexOf('const K1F');
const end = html.indexOf('let pitch');
if (start < 0 || end < 0) throw new Error('extraction markers not found');
const routeLine = html.match(/const ROUTE = .*;/)[0];
// player は floorAt が参照する。抽出コード内の START/player 定義をそのまま使う。
const code = html.slice(start, end) + routeLine +
  '\n;({RECTS, R, floorAt, ROUTE, START, player, K1F, XF, STEP_Y1, STEP_Y0, N_RISER, RISER, TREAD});';
const M = eval(code);
const { RECTS, R, floorAt, ROUTE, START, player } = M;
const out = {};

// --- 静的チェック: 証拠モードで切替ごとのマテリアル生成がないこと ---
const applyBody = html.slice(html.indexOf('function applyToggles'),
                             html.indexOf("for (const id of ['tglEst'"));
out.evidence_material_alloc_in_toggle = /new THREE\.MeshStandardMaterial/.test(applyBody);
out.evidence_materials_shared_once = /const evMats = \{\}/.test(html);
out.est_off_overlay = /walkOverlay\.visible = !est/.test(html);
out.est_off_note = html.includes('estOffNote') && html.includes('確定部分だけを歩いている');

// --- 歩行シミュレーション（ビューアと同じ軸別判定・速度・眼高平滑化） ---
function simulate(route, dt = 1 / 60) {
  Object.assign(player, { x: route[0][0], y: route[0][1], z: floorAt(route[0][0], route[0][1]), yaw: Math.PI });
  let eyeZ = player.z + 1.6, path = 0, maxEyeDz = 0, maxFootDz = 0, prev = { ...player };
  let wp = 1, guard = 0;
  while (wp < route.length && guard++ < 60 * 300) {
    const [tx, ty] = route[wp];
    const dx = tx - player.x, dy = ty - player.y, d = Math.hypot(dx, dy);
    if (d < 0.25) { wp++; continue; }
    const targetYaw = Math.atan2(dx, dy);
    let dyaw = targetYaw - player.yaw;
    while (dyaw > Math.PI) dyaw -= 2 * Math.PI;
    while (dyaw < -Math.PI) dyaw += 2 * Math.PI;
    player.yaw += Math.max(-2.2 * dt, Math.min(2.2 * dt, dyaw));
    const sp = 1.2 * dt, sin = Math.sin(player.yaw), cos = Math.cos(player.yaw);
    const mx = sin * sp, my = cos * sp;
    let z = floorAt(player.x + mx, player.y);
    if (z !== null) { player.x += mx; player.z = z; }
    z = floorAt(player.x, player.y + my);
    if (z !== null) { player.y += my; player.z = z; }
    const newEye = eyeZ + (player.z + 1.6 - eyeZ) * Math.min(1, dt * 10);
    maxEyeDz = Math.max(maxEyeDz, Math.abs(newEye - eyeZ)); eyeZ = newEye;
    maxFootDz = Math.max(maxFootDz, Math.abs(player.z - prev.z));
    path += Math.hypot(player.x - prev.x, player.y - prev.y);
    prev = { ...player };
  }
  return { reached: wp >= route.length, end: [player.x, player.y, player.z].map(v => +v.toFixed(3)),
           path_m: +path.toFixed(2), seconds: +(guard * dt).toFixed(1),
           max_eye_dz_per_frame_m: +maxEyeDz.toFixed(4),
           max_foot_dz_per_frame_m: +maxFootDz.toFixed(4) };
}
out.auto_route = simulate(ROUTE);
out.reverse_route = simulate([...ROUTE].reverse());

// --- 衝突プローブ: 中心から各方向へ押し続け、停止位置の壁面距離を測る ---
function probe(x, y, dx, dy, steps = 4000) {
  Object.assign(player, { x, y, z: floorAt(x, y), yaw: 0 });
  for (let i = 0; i < steps; i++) {
    const z = floorAt(player.x + dx, player.y + dy);
    if (z === null) break;
    player.x += dx; player.y += dy; player.z = z;
  }
  return [player.x, player.y];
}
const s = 0.005;
out.collision_probes = {
  K1_west_wall:  { stop: probe(-11.2, 30, -s, 0), wall_face_x: -12.0, frame_face_x: -11.97 },
  K1_east_wall:  { stop: probe(-11.2, 30, +s, 0), wall_face_x: -10.4 },
  XK2_north_wall:{ stop: probe(-20, 19.74, 0, +s), wall_face_y: 20.54 },
  XK2_south_wall:{ stop: probe(-20, 19.74, 0, -s), wall_face_y: 18.94 },
  terminus:      { stop: probe(-26, 19.74, -s, 0), sign_face_x: -27.94 },
  deck_north:    { stop: probe(-11.2, 44.5, 0, +s), parapet_face_y: 47.7 },
  deck_west:     { stop: probe(-11.2, 44.5, -s, 0), curb_face_x: -21.7 },
  deck_east:     { stop: probe(-11.2, 44.5, +s, 0), curb_face_x: -0.3 },
  deck_south_off_entrance: { stop: probe(-16, 44.5, 0, -s), deck_edge_y: 39.7 },
};
for (const v of Object.values(out.collision_probes))
  v.stop = v.stop.map(n => +n.toFixed(3));
// 実効クリアランス（中心-壁面）: K1西壁で代表測定
// 最も張り出した造作（扉枠 -11.97）に対して R=0.3。壁面 -12.0 に対しては 0.33。
out.effective_clearance_to_frame_m = +(out.collision_probes.K1_west_wall.stop[0] - (-11.97)).toFixed(3);
out.effective_clearance_to_wall_m = +(out.collision_probes.K1_west_wall.stop[0] - (-12.0)).toFixed(3);
out.nominal_radius_m = R;
// 壁沿い滑り: 西壁に押し付けながら南へ
{
  Object.assign(player, { x: -11.67, y: 36, z: M.K1F, yaw: Math.PI });
  const y0 = player.y;
  for (let i = 0; i < 2000; i++) {
    let z = floorAt(player.x - s, player.y); if (z !== null) { player.x -= s; player.z = z; }
    z = floorAt(player.x, player.y - s); if (z !== null) { player.y -= s; player.z = z; }
  }
  out.wall_slide_south_m = +(y0 - player.y).toFixed(2);
}

// --- 床連続性: 中心線スキャン。跳びは蹴上位置のみ・大きさ=RISERであること ---
{
  let gaps = 0, jumps = [], prevZ = null, samples = 0;
  const pts = [];
  for (let y = 44.5; y >= 19.74; y -= 0.01) pts.push([-11.2, y]);
  for (let x = -11.2; x >= -27.2; x -= 0.01) pts.push([x, 19.74]);
  Object.assign(player, { x: -11.2, y: 44.5, z: M.K1F, yaw: Math.PI });
  for (const [x, y] of pts) {
    const z = floorAt(x, y); samples++;
    if (z === null) { gaps++; continue; }
    if (prevZ !== null && Math.abs(z - prevZ) > 0.001)
      jumps.push({ at: [x, +y.toFixed(2)], dz: +(z - prevZ).toFixed(4) });
    prevZ = z; player.z = z;
  }
  out.centreline = { samples, gaps, jumps };
}
// 踏面中央の床高が視覚踏面上面と一致すること
out.tread_alignment = [];
for (let i = 0; i < M.N_RISER; i++) {
  const y = M.STEP_Y1 - (i + 0.5) * M.TREAD;
  Object.assign(player, { x: -11.2, y, z: M.K1F, yaw: Math.PI });
  out.tread_alignment.push({ tread: i + 1, y: +y.toFixed(3),
    floor_z: +floorAt(-11.2, y).toFixed(4),
    visual_top_z: +(M.K1F - (i + 1) * M.RISER).toFixed(4) });
}
out.step_params = { risers: M.N_RISER, riser_m: +M.RISER.toFixed(4), tread_m: M.TREAD,
  run_m: +(M.STEP_Y1 - M.STEP_Y0).toFixed(2),
  slope_deg: +(Math.atan2(M.K1F - M.XF, M.STEP_Y1 - M.STEP_Y0) * 180 / Math.PI).toFixed(1),
  total_diff_m: +(M.K1F - M.XF).toFixed(3) };

// --- 連結性: 縮小矩形の和集合を格子BFSし、開始→終点が同一成分か ---
{
  const cell = 0.05, seen = new Set(), key = (x, y) => `${x},${y}`;
  const inside = (x, y) => RECTS.some(r => x >= r.x0 + R && x <= r.x1 - R && y >= r.y0 + R && y <= r.y1 - R);
  const q = [[START.x, START.y]]; seen.add(key(Math.round(START.x / cell), Math.round(START.y / cell)));
  let cells = 0;
  while (q.length) {
    const [x, y] = q.pop(); cells++;
    for (const [dx, dy] of [[cell,0],[-cell,0],[0,cell],[0,-cell]]) {
      const nx = x + dx, ny = y + dy, k = key(Math.round(nx / cell), Math.round(ny / cell));
      if (!seen.has(k) && inside(nx, ny)) { seen.add(k); q.push([nx, ny]); }
    }
  }
  out.connectivity = { grid_cell_m: cell, reachable_cells: cells,
    terminus_reachable: seen.has(key(Math.round(-27.2 / cell), Math.round(19.74 / cell))),
    deck_west_reachable: seen.has(key(Math.round(-21 / cell), Math.round(44 / cell))) };
}
// 廊下中心可動幅
out.corridor_centre_range_m = +((RECTS[1].x1 - R) - (RECTS[1].x0 + R)).toFixed(2);

console.log(JSON.stringify(out, null, 1));
const fail = [];
if (!out.auto_route.reached || !out.reverse_route.reached) fail.push('route');
if (out.centreline.gaps) fail.push('floor gaps');
if (out.centreline.jumps.some(j => Math.abs(Math.abs(j.dz) - M.RISER) > 0.001)) fail.push('non-riser jump');
if (out.centreline.jumps.length !== M.N_RISER) fail.push('jump count ' + out.centreline.jumps.length);
if (Math.abs(out.effective_clearance_to_frame_m - R) > 0.01) fail.push('clearance');
if (!out.connectivity.terminus_reachable) fail.push('connectivity');
if (out.evidence_material_alloc_in_toggle) fail.push('evidence alloc');
if (out.tread_alignment.some(t => Math.abs(t.floor_z - t.visual_top_z) > 0.0001)) fail.push('tread alignment');
if (fail.length) { console.error('FAIL:', fail.join(', ')); process.exit(1); }
console.error('ALL CHECKS PASS');
