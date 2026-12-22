// Builds a toon scene from a spec and animates it per frame. Spec (all times in seconds):
// {
//   set: 'classroom', setOpts: {}, focus: 'door',                       // where everyone looks by default (a set spot or [x,y,z])
//   cast:  { mara: { top, pants, skin, hair, hairStyle, glasses } },
//   stage: { mara: { at: [x, z], face: 'door' | radians, pose: 'crouch' } },
//   moves: [{ who, t0, t1, to: [x, z], pose: 'walk' | 'sneak', end: 'stand' }],
//   poses: [{ who, t, pose }],                                           // change pose in place (0.35 s blend)
//   lines: [{ who, to, t0, t1, words: [{ w, t0, t1 }] }],                // speech: drives talking heads + who looks at whom
//   env: [0..1 per frame], envFps: 24,                                   // loudness of the voice track, for the mouth
//   holds: [{ who, sign: ['IT', 'HEARS', 'YOU'], t0, t1 }],   // arms up with the sign between t0 and t1 (no times = the whole scene)
//   monster: { at: [x, z], show: [[t, 0|1]], move: [[t, x, z]] },
//   door: [[t, 0..1]],                                                    // door open amount
//   shots: [{ t, type: 'close'|'over'|'wide'|'insert'|'pov', on, from, spot, fov, push, shake, glide: s, sweep }],  // glide = eased slide from the previous shot, sweep = bend the path past a point/spot
//   fx: [{ t, type: 'flash'|'red', dur }]
// }
import * as THREE from 'three';
import { character, pose, act, shade } from './toon.js';
import { SETS } from './sets.js';

const V = (a) => new THREE.Vector3(...a);
const smooth = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
const stepVal = (kf, t, def) => { let v = def; for (const k of kf || []) if (t >= k[0]) v = k.length > 2 ? k.slice(1) : k[1]; return v; };
function lerpKf(kf, t, def = 0) {
  if (!kf?.length) return def;
  if (t <= kf[0][0]) return kf[0][1];
  for (let i = 1; i < kf.length; i++) if (t < kf[i][0]) { const [t0, a] = kf[i - 1], [t1, b] = kf[i]; return a + (b - a) * smooth((t - t0) / (t1 - t0)); }
  return kf[kf.length - 1][1];
}

function signMesh(lines) {
  const c = document.createElement('canvas'); c.width = 256; c.height = 320; const g = c.getContext('2d');
  g.fillStyle = '#f6f4ec'; g.fillRect(0, 0, 256, 320); g.fillStyle = '#16151b'; g.textAlign = 'center'; g.textBaseline = 'middle';
  const n = lines.length; lines.forEach((l, i) => { let px = l.length > 5 ? 52 : 74; g.font = `${px}px 'HF Brand'`; const w = g.measureText(l).width; if (w > 170) { px = Math.floor(px * 170 / w); g.font = `${px}px 'HF Brand'`; } g.fillText(l, 128, 320 * (i + 1) / (n + 1)); });
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
  return new THREE.Mesh(new THREE.PlaneGeometry(0.3, 0.38), new THREE.MeshBasicMaterial({ map: tex, color: '#b9b9c4' }));
}

export function buildToon(spec, aspect) {
  const scene = new THREE.Scene();
  const set = SETS[spec.set || 'classroom'](spec.setOpts || {});
  scene.background = new THREE.Color(set.bg || '#0d0f1c'); if (set.fog) scene.fog = new THREE.Fog(...set.fog);
  scene.add(set.group);
  const spot = (s) => Array.isArray(s) ? V(s) : (set.spots[s] || set.spots.door).clone();
  const cam = new THREE.PerspectiveCamera(62, aspect, 0.05, 60); scene.add(cam);
  // soft fill that travels with the lens so faces read even when the scene's light is behind them
  const fill = new THREE.PointLight('#d6dcff', spec.camFill ?? 1.4, 4, 1.6); fill.position.set(0.25, 0.3, 0.2); cam.add(fill);

  // cast
  const C = {}, info = {};
  for (const [who, look] of Object.entries(spec.cast || {})) {
    const c = character({ ...look, name: who }); scene.add(c.root); C[who] = c;
    const s = (spec.stage || {})[who] || { at: [0, 0] };
    const ry = typeof s.face === 'number' ? s.face : null;
    info[who] = { home: s.at, face: s.face ?? spec.focus ?? 'door', ry, pose: s.pose || 'stand', seed: Object.keys(C).length };
  }
  // hold-up signs: the sign shows (and the arms go up) only between t0 and t1, so a kid can swap signs by hand
  const holds = (spec.holds || []).map(h => { const m = signMesh(h.sign); C[h.who].spine.add(m); m.position.set(0, 0.4, 0.24); m.visible = false; return { ...h, m, t0: h.t0 ?? 0, t1: h.t1 ?? 1e9 }; });
  const poseEvents = [...(spec.poses || []), ...holds.flatMap(h => [{ who: h.who, t: h.t0, pose: 'window' }, { who: h.who, t: h.t1, pose: info[h.who].pose }])].sort((a, b) => a.t - b.t);
  let monster = null;
  if (spec.monster) { monster = shade(spec.monster); scene.add(monster); }

  const posAt = (who, t) => {  // ground position + whether walking
    let p = info[who].home.slice(), walking = null;
    for (const m of (spec.moves || []).filter(m => m.who === who)) {
      if (t >= m.t1) p = m.to.slice();
      else if (t >= m.t0) { const k = smooth((t - m.t0) / (m.t1 - m.t0)); p = [p[0] + (m.to[0] - p[0]) * k, p[1] + (m.to[1] - p[1]) * k]; walking = m; break; }
    }
    return { p, walking };
  };
  const poseAt = (who, t) => {
    const ev = poseEvents.filter(e => e.who === who && e.t <= t);
    const last = ev[ev.length - 1], prev = ev[ev.length - 2];
    if (!last) return { name: info[who].pose, prev: info[who].pose, k: 1 };
    return { name: last.pose, prev: prev ? prev.pose : info[who].pose, k: smooth((t - last.t) / 0.35) };
  };
  const speaking = (t) => (spec.lines || []).find(l => t >= l.t0 && t < l.t1);
  const env = (t) => { const e = spec.env; if (!e?.length) return 0.6; const i = Math.floor(t * (spec.envFps || 24)); return e[Math.min(e.length - 1, Math.max(0, i))]; };
  const headPos = (who) => { const v = new THREE.Vector3(); C[who].headG.getWorldPosition(v); return v; };
  const fwd = (who) => new THREE.Vector3(0, 0, 1).applyQuaternion(C[who].root.quaternion);

  function placeCast(t) {
    for (const h of holds) h.m.visible = t >= h.t0 + 0.15 && t < h.t1 - 0.1;
    for (const who of Object.keys(C)) {
      const c = C[who], { p, walking } = posAt(who, t);
      c.root.position.set(p[0], set.floorY ? set.floorY(p[0], p[1]) : 0, p[1]);  // stairs: stand on the step under you
      let ry = info[who].ry;
      if (walking) ry = Math.atan2(walking.to[0] - info[who].home[0], walking.to[1] - info[who].home[1]);
      else if (ry === null) { const f = spot(info[who].face); ry = Math.atan2(f.x - p[0], f.z - p[1]); }
      c.root.rotation.y = ry;
      const ps = poseAt(who, t); pose(c, walking ? 'stand' : ps.name, walking ? 1 : ps.k, ps.prev);
      c.root.updateMatrixWorld(true);
    }
  }

  // ---- camera director: shots describe intent ("close on mara"), positions come from where the cast actually is
  function frameShot(shot, t, fallback = false) {
    const d = t - shot.t, push = shot.push ?? 0.06, shake = shot.shake ?? 0.6;
    let pos, look, fov = shot.fov;
    if (shot.type === 'close' || shot.type === 'react') {
      const h = headPos(shot.on), f = fwd(shot.on), right = new THREE.Vector3(f.z, 0, -f.x);
      const dist = (shot.type === 'react' ? 1.35 : 1.05) - Math.min(d, 4) * push * 0.5;
      pos = h.clone().addScaledVector(f, dist).addScaledVector(right, 0.14).add(new THREE.Vector3(0, -0.06, 0));
      look = h.clone().add(new THREE.Vector3(0, -0.09, 0)); fov = fov || 56;
    } else if (shot.type === 'over') {   // over the shoulder of `from`, looking at `on` (a cast member or a spot)
      const a = headPos(shot.from), b = C[shot.on] ? headPos(shot.on) : spot(shot.on);
      const dir = b.clone().sub(a).setY(0).normalize(), right = new THREE.Vector3(dir.z, 0, -dir.x);
      pos = a.clone().addScaledVector(dir, -0.8 + Math.min(d, 4) * push * 0.3).addScaledVector(right, 0.42).add(new THREE.Vector3(0, 0.12, 0));
      look = b; fov = fov || 64;
    } else {                              // wide / insert / pov: authored cameras that belong to the set
      const c = spec.cams?.[shot.spot || shot.type] || set.cams[shot.spot || shot.type] || set.cams.wide;
      const p0 = V(c.pos), l = V(c.look), toward = l.clone().sub(p0).normalize();
      pos = p0.addScaledVector(toward, Math.min(d, 4) * push); look = l; fov = fov || c.fov || 72;
    }
    // keep the lens inside the room, and never let another kid block the face we're filming
    const b = set.bounds; if (b) { pos.x = Math.min(b.x[1], Math.max(b.x[0], pos.x)); pos.z = Math.min(b.z[1], Math.max(b.z[0], pos.z)); pos.y = Math.min(b.y || 2.6, Math.max(0.3, pos.y)); }
    if ((shot.type === 'close' || shot.type === 'react' || shot.type === 'over') && C[shot.on] && !fallback) {
      const target = headPos(shot.on), ray = new THREE.Raycaster(pos, target.clone().sub(pos).normalize(), 0.05, pos.distanceTo(target) - 0.2);
      const blockers = Object.entries(C).filter(([w]) => w !== shot.on && w !== shot.from).map(([, c]) => c.root);
      if (ray.intersectObjects(blockers, true).length) return frameShot({ ...shot, type: shot.type === 'over' ? 'close' : 'react', from: null }, t, true);
    }
    // handheld drift: small, slow, deterministic
    const n = (k) => Math.sin(t * (0.9 + k * 0.37) + k * 2.1) * 0.5 + Math.sin(t * (2.3 + k * 0.11) + k) * 0.25;
    pos.add(new THREE.Vector3(n(1), n(2) * 0.6, n(3) * 0.5).multiplyScalar(0.012 * shake));
    return { pos, look, fov };
  }
  // A shot with `glide: seconds` is not a cut: the lens slides from where the previous shot is (it keeps tracking its
  // subject) to this shot, eased, and lands already framed. `sweep: [x,y,z] | spot` bends the path past a neutral surface
  // (lockers, wall) like the reference reel, so the move reads as one continuous dolly instead of a pan through air.
  const smoother = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * x * (x * (x * 6 - 15) + 10); };
  function frameAt(shots, i, t) {
    const shot = shots[i], a = shot.glide && i > 0 ? Math.min(1, (t - shot.t) / shot.glide) : 1;
    const to = frameShot(shot, t);
    if (a >= 1) return to;
    const from = frameAt(shots, i - 1, t), k = smoother(a);
    const mix = (p, q) => { const w = shot.sweep ? V(Array.isArray(shot.sweep) ? shot.sweep : spot(shot.sweep).toArray()) : null;
      if (!w) return p.clone().lerp(q, k);   // quadratic bezier through the sweep point (pulled halfway so the lens only brushes past it)
      const c = p.clone().add(q).multiplyScalar(0.5).lerp(w, 0.5); return p.clone().multiplyScalar((1 - k) * (1 - k)).addScaledVector(c, 2 * (1 - k) * k).addScaledVector(q, k * k); };
    return { pos: mix(from.pos, to.pos), look: from.look.clone().lerp(to.look, k), fov: from.fov + (to.fov - from.fov) * k };
  }

  function update(t) {
    placeCast(t); set.update?.(t);
    const shots = spec.shots?.length ? spec.shots : [{ t: 0, type: 'wide' }];
    let si = 0; shots.forEach((s, i) => { if (s.t <= t) si = i; });
    const shot = shots[si], fr = frameAt(shots, si, t);
    cam.fov = fr.fov; cam.position.copy(fr.pos); cam.lookAt(fr.look); cam.updateProjectionMatrix();
    const line = speaking(t), camPos = cam.position.clone(), focus = spot(spec.focus || 'door');
    for (const who of Object.keys(C)) {
      const i = info[who];
      let look = focus;
      if (line && line.who === who) look = line.to && C[line.to] ? headPos(line.to) : (shot.on === who && shot.type === 'close' ? camPos : focus);
      else if (line && C[line.who] && (spec.listen ?? true)) look = headPos(line.who);
      if (spec.lookAt?.[who]) look = spot(stepVal(spec.lookAt[who], t, spec.focus || 'door'));
      const talk = line && line.who === who ? env(t) : 0;
      const { walking } = posAt(who, t);
      act(C[who], t, { look, talk, fear: spec.fear?.[who] ?? 0.55, blinkSeed: i.seed, walkPhase: walking ? t * 9 : null });
    }
    if (set.door && spec.door) set.door.rotation.y = -lerpKf(spec.door, t) * 1.6;
    if (monster) {
      monster.visible = !!stepVal(spec.monster.show, t, 1);
      const m = spec.monster.move?.length ? spec.monster.move : [[0, ...spec.monster.at]];
      let x = m[0][1], z = m[0][2];
      for (let k = 1; k < m.length; k++) if (t >= m[k - 1][0]) { const f = smooth((t - m[k - 1][0]) / Math.max(0.01, m[k][0] - m[k - 1][0])); x = m[k - 1][1] + (m[k][1] - m[k - 1][1]) * f; z = m[k - 1][2] + (m[k][2] - m[k - 1][2]) * f; }
      monster.position.set(x, 0, z);
    }
    let flash = 0, red = 0;
    for (const e of spec.fx || []) {
      const k = (t - e.t) / (e.dur || 0.4); if (k < 0 || k > 1) continue;
      if (e.type === 'flash') flash = Math.max(flash, (1 - k) * 0.9); else red = Math.max(red, Math.sin(k * Math.PI) * 0.8);
    }
    return { flash, red };
  }
  return { scene, cam, update, cast: C, set };
}
