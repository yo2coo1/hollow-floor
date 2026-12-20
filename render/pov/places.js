// More POV places, all the same shape as the museum hall (so every story beat works in each): one long space down -z,
// the way out (double doors) behind you at z = 3, a dark doorway at the far end, lamps along it, props on both sides.
// Each returns { group, lamps, shades, spots: [], bg, fog } like museum() in pov.js. Keep these cheap: the cloud renders on CPU.
import * as THREE from 'three';
import { mesh, rbox, canvasTex, texPlane } from '/render/toon/toon.js';

const V = (...a) => new THREE.Vector3(...a);

// the tall one's outfit in each place (pov.js tallOne): never like the people you meet
export const MONSTER_LOOK = {
  museum: { top: '#121217', pants: '#121217', skin: '#b5ad9b', collar: '#d9d4c8' },       // the wax porter
  hospital: { top: '#dcdcd2', pants: '#dcdcd2', skin: '#a9b0a6', collar: '#9fb8b0' },     // the night orderly, coat gone grey
  subway: { top: '#1d2740', pants: '#1d2740', skin: '#9fa39c', collar: '#c9a34a' },       // the last conductor
  motel: { top: '#7a1f24', pants: '#2a1a18', skin: '#b3a691', collar: '#d8c08a' },        // the night clerk in a bellhop jacket
  school: { top: '#5a5e55', pants: '#5a5e55', skin: '#a8a395', collar: '#3d4038' },       // the janitor in grey overalls
};

function shell(o) {
  const { length = 50, W = o.W ?? 6.4, H = o.H ?? 3.4 } = o, g = new THREE.Group(), endZ = -length + 3, mid = -length / 2 + 3;
  const floor = texPlane(W, length, canvasTex(256, 256, o.floorTex, { repeat: [W / (o.tile ?? 1.6), length / (o.tile ?? 1.6)] }), { rough: 0.75 });
  floor.rotation.x = -Math.PI / 2; floor.position.set(0, 0, mid); g.add(floor);
  const ceil = mesh(new THREE.BoxGeometry(W, 0.1, length), o.ceil, { outline: 0 }); ceil.position.set(0, H, mid); g.add(ceil);
  for (const s of [-1, 1]) {
    const wall = mesh(new THREE.BoxGeometry(0.2, H, length), o.wall, { outline: 0 }); wall.position.set(s * (W / 2 + 0.1), H / 2, mid); g.add(wall);
    if (o.lower) { const lw = mesh(new THREE.BoxGeometry(0.08, 1.0, length), o.lower, { outline: 0.004 }); lw.position.set(s * (W / 2 - 0.02), 0.5, mid); g.add(lw); }
  }
  // far end: wall with a dark doorway and a sign over it
  for (const s of [-1, 1]) { const p = mesh(new THREE.BoxGeometry(W / 2 - 0.8, H, 0.2), o.wall, { outline: 0 }); p.position.set(s * (W / 4 + 0.4), H / 2, endZ); g.add(p); }
  const lintel = mesh(new THREE.BoxGeometry(1.6, H - 2.6, 0.2), o.wall, { outline: 0 }); lintel.position.set(0, 2.6 + (H - 2.6) / 2, endZ); g.add(lintel);
  const dark = mesh(new THREE.PlaneGeometry(1.6, 2.6), '#07080e', { outline: 0, shadow: false }); dark.position.set(0, 1.3, endZ - 0.4); g.add(dark);
  const sign = texPlane(1.5, 0.3, canvasTex(512, 104, (c, w, h) => { c.fillStyle = o.signBg ?? '#1c1c1c'; c.fillRect(0, 0, w, h); c.fillStyle = o.signFg ?? '#f2f2f2'; c.font = "50px 'HF Brand'"; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(o.sign, w / 2, h / 2 + 2); }), { emissive: 0.35 });
  sign.position.set(0, Math.min(H - 0.25, 2.95), endZ + 0.12); g.add(sign);
  // the way out behind you
  const back = mesh(new THREE.BoxGeometry(W, H, 0.2), o.wall, { outline: 0 }); back.position.set(0, H / 2, 3.1); g.add(back);
  for (const s of [-1, 1]) { const d = rbox(0.75, 2.4, 0.08, o.door ?? '#5a4636', 0.03); d.position.set(s * 0.39, 1.2, 2.98); g.add(d); }
  // lamps: ceiling panels (or wall lamps), every third still working; lit ones get their own material so they can flicker
  const lamps = [], shades = []; let n = 0;
  for (let z = 0; z > endZ + 2; z -= o.lampEvery ?? 5) {
    const lit = n++ % 3 === 0;
    const sh = o.wallLamps
      ? mesh(new THREE.CylinderGeometry(0.09, 0.15, 0.22, 16), lit ? o.lampOn : '#5b554a', lit ? { emissive: o.lampGlow, outline: 0.004 } : { outline: 0.004 })
      : mesh(new THREE.BoxGeometry(0.5, 0.05, 1.4), lit ? o.lampOn : '#6f706a', lit ? { emissive: o.lampGlow, outline: 0.003 } : { outline: 0.003 });
    const side = o.wallLamps ? (n % 2 ? -1 : 1) : 0;
    sh.position.set(side * (W / 2 - 0.12), o.wallLamps ? 2.3 : H - 0.06, z); g.add(sh);
    if (lit) { sh.material = sh.material.clone(); shades.push(sh); lamps.push(sh.position.clone().add(V(-side * 0.35, -0.25, 0))); }
  }
  for (let z = -1.5, i = 0; z > endZ + 2.5; z -= o.propEvery ?? 3.2, i++) for (const s of [-1, 1]) o.prop(g, s * (W / 2), z, s, i, W);
  return { group: g, lamps, shades, spots: [], bg: o.bg ?? '#06070c', fog: o.fog ?? ['#0a0c14', 6, 28] };
}

const checker = (a, b) => (c, w, h) => { c.fillStyle = a; c.fillRect(0, 0, w, h); c.fillStyle = b; c.fillRect(0, 0, w / 2, h / 2); c.fillRect(w / 2, h / 2, w / 2, h / 2); c.strokeStyle = 'rgba(0,0,0,0.25)'; c.lineWidth = 3; c.strokeRect(0, 0, w, h); };
const doorWithPlate = (g, x, z, s, color, label) => {
  const d = rbox(0.06, 2.1, 0.95, color, 0.02); d.position.set(x - s * 0.05, 1.05, z); g.add(d);
  const knob = mesh(new THREE.SphereGeometry(0.035, 10, 8), '#c9a34a'); knob.position.set(x - s * 0.1, 1.0, z + 0.32); g.add(knob);
  if (label) { const p = texPlane(0.26, 0.12, canvasTex(128, 60, (c, w, h) => { c.fillStyle = '#c9a34a'; c.fillRect(0, 0, w, h); c.fillStyle = '#1a1410'; c.font = "40px 'HF Brand'"; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(label, w / 2, h / 2 + 2); })); p.position.set(x - s * 0.09, 1.65, z); p.rotation.y = -s * Math.PI / 2; g.add(p); }
};

export const PLACES = {
  // a long hospital ward corridor: pale green walls, gurneys and curtains along the sides, a nurses' sign at the end
  hospital: (o = {}) => shell({ ...o, wall: '#9fc2b3', lower: '#d8dccf', ceil: '#e6e8e0', floorTex: checker('#cfd3c6', '#b9beb0'), sign: 'WARD C', signBg: '#1f3d36', signFg: '#e8f0ea',
    door: '#6f8f86', lampOn: '#f4f7ee', lampGlow: '#e8f2ff', prop: (g, x, z, s, i) => {
      if (i % 2 === 0) {   // a gurney against the wall, a sheet over it
        const bed = rbox(0.7, 0.12, 1.9, '#e9ebe4', 0.04); bed.position.set(x - s * 0.55, 0.85, z); g.add(bed);
        for (const dz of [-0.8, 0.8]) for (const dx of [-0.28, 0.28]) { const leg = mesh(new THREE.CylinderGeometry(0.02, 0.02, 0.8, 8), '#8d9290'); leg.position.set(x - s * 0.55 + dx, 0.4, z + dz); g.add(leg); }
      } else {   // a hanging curtain
        const cur = mesh(new THREE.BoxGeometry(0.04, 2.0, 1.6), '#b9d3c6', { outline: 0.003 }); cur.position.set(x - s * 0.9, 1.15, z); g.add(cur);
      }
    } }),
  // an empty underground platform: white tiles, a row of pillars, benches, the yellow edge line, a black tunnel at the end
  subway: (o = {}) => shell({ ...o, W: 7.0, wall: '#d9d6c8', lower: '#2f5d8a', ceil: '#8c8a80', floorTex: (c, w, h) => { c.fillStyle = '#8f8b80'; c.fillRect(0, 0, w, h); c.fillStyle = '#e3c23a'; c.fillRect(w * 0.8, 0, w * 0.2, h); }, tile: 7.0,
    sign: 'PLATFORM 4', signBg: '#173a63', signFg: '#ffffff', door: '#7d7f84', lampOn: '#f6f3e4', lampGlow: '#fff6dc', lampEvery: 4.5, prop: (g, x, z, s, i) => {
      if (s > 0) { if (i % 2 === 0) { const p = rbox(0.4, 3.4, 0.4, '#c7c2b2', 0.03); p.position.set(1.6, 1.7, z); g.add(p); } return; }   // pillars in a row
      if (i % 2 === 0) { const b = rbox(0.45, 0.45, 1.6, '#6b4a33', 0.04); b.position.set(x + 0.4, 0.23, z); g.add(b); }   // benches by the wall
      else { const m = texPlane(1.0, 0.7, canvasTex(160, 112, (c, w, h) => { c.fillStyle = '#e7e1cf'; c.fillRect(0, 0, w, h); c.fillStyle = '#173a63'; c.fillRect(8, 8, w - 16, 26); c.fillStyle = '#9b2b2b'; for (let k = 0; k < 4; k++) c.fillRect(14, 46 + k * 14, w - 28, 4); })); m.rotation.y = Math.PI / 2; m.position.set(x + 0.02, 1.7, z); g.add(m); }   // a faded route map
    } }),
  // a motel's upstairs hallway: patterned carpet, numbered doors on both sides, wall lamps
  motel: (o = {}) => shell({ ...o, W: 3.2, H: 2.8, wall: '#c9b48a', lower: '#7b5c3e', ceil: '#d8cfb8', tile: 0.8,
    floorTex: (c, w, h) => { c.fillStyle = '#5c2a2e'; c.fillRect(0, 0, w, h); c.strokeStyle = '#c9a34a'; c.lineWidth = 6; c.beginPath(); c.moveTo(w / 2, 10); c.lineTo(w - 10, h / 2); c.lineTo(w / 2, h - 10); c.lineTo(10, h / 2); c.closePath(); c.stroke(); },
    sign: 'ROOMS 20-40', signBg: '#3a1e14', signFg: '#f0d48a', door: '#6b4a33', wallLamps: true, lampOn: '#ffd690', lampGlow: '#ffb851', lampEvery: 3, propEvery: 2.6,
    prop: (g, x, z, s, i) => doorWithPlate(g, x, z, s, '#8a5a35', String(20 + i * 2 + (s > 0 ? 1 : 0))) }),
  // a school corridor at night: lockers on both sides, classroom doors, a trophy case
  school: (o = {}) => shell({ ...o, W: 4.6, wall: '#d6d2c2', lower: '#8a9a6a', ceil: '#e3e0d6', floorTex: checker('#cfc8b8', '#a8a090'), sign: 'GYM', signBg: '#5a1a1a', signFg: '#f2e6c8',
    door: '#5a6a7a', lampOn: '#f4f4ea', lampGlow: '#eef4ff', prop: (g, x, z, s, i) => {
      if (i % 3 === 2) { doorWithPlate(g, x, z, s, '#7a5a3a', `${100 + i}`); return; }
      for (let k = -1; k <= 1; k++) { const l = rbox(0.45, 1.8, 0.5, s > 0 ? '#3d6b8f' : '#8f3d3d', 0.02); l.position.set(x - s * 0.23, 0.9, z + k * 0.52); g.add(l);
        const vent = mesh(new THREE.BoxGeometry(0.01, 0.12, 0.3), '#1a1a1a', { outline: 0 }); vent.position.set(x - s * 0.47, 1.6, z + k * 0.52); g.add(vent); }
    } }),
};

export const PLACE_KINDS = ['museum', ...Object.keys(PLACES)];
