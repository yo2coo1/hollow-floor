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


// You are in the back seat of a parked car at a gas station on a rainy night (not a long hall like the others).
// Car axis: -z is the front of the car. Your left window is at x = -0.75; the pumps and the shop are beyond it.
function car(o = {}) {
  const g = new THREE.Group(), outside = new THREE.Group(); g.add(outside);
  const box = (w, h, d, c, x, y, z, o = 0.004, parent = g) => { const m = rbox(w, h, d, c, Math.min(w, h, d) * 0.25, { outline: o }); m.position.set(x, y, z); parent.add(m); return m; };
  const BODY = '#232a3c', TRIM = '#39435e', SEAT = '#4a3b52';
  // both sides: door panel, sill, arm rest, pillars, roof rail
  for (const s of [-1, 1]) {
    box(0.09, 0.98, 2.6, BODY, s * 0.78, 0.49, 0);
    box(0.12, 0.05, 2.6, TRIM, s * 0.76, 0.99, 0);
    box(0.1, 0.08, 0.7, TRIM, s * 0.68, 0.72, -0.05);
    box(0.1, 0.72, 0.12, BODY, s * 0.78, 1.35, -0.72);    // middle pillar, ahead of your window
    box(0.1, 0.72, 0.2, BODY, s * 0.78, 1.35, 0.78);      // rear pillar
    box(0.14, 0.12, 2.6, BODY, s * 0.76, 1.74, 0);
  }
  const knob = mesh(new THREE.CylinderGeometry(0.014, 0.014, 0.07, 12), '#d7dbe6'); knob.position.set(-0.73, 1.05, -0.5); g.add(knob);
  const handle = box(0.03, 0.035, 0.16, '#aeb6c8', -0.715, 0.86, -0.42);
  box(1.6, 0.06, 2.7, '#3a4364', 0, 1.82, 0, 0);                      // roof
  box(1.6, 0.1, 2.7, '#171a26', 0, -0.05, 0, 0);                      // floor
  box(1.6, 0.9, 0.2, SEAT, 0, 0.55, 0.95); box(1.5, 0.24, 0.6, SEAT, 0, 0.3, 0.55);   // your bench
  for (const x of [-0.4, 0.4]) { box(0.54, 0.74, 0.2, SEAT, x, 0.67, -0.95); box(0.24, 0.16, 0.12, SEAT, x, 1.12, -0.96); }   // front seats + headrests
  box(1.6, 0.4, 0.4, '#1f2536', 0, 0.85, -1.75);                      // dashboard
  for (const x of [-0.76, 0.76]) box(0.09, 0.85, 0.1, BODY, x, 1.38, -1.72);   // windscreen pillars
  const wheel = mesh(new THREE.TorusGeometry(0.19, 0.026, 12, 36), '#14151c', { outline: 0.003 }); wheel.position.set(-0.4, 1.0, -1.5); wheel.rotation.x = -0.35; g.add(wheel);
  // glass: barely-there panes, with drops and runs on yours
  const drops = canvasTex(512, 320, (c, w, h) => { let r = 7; const rnd = () => (r = (r * 16807) % 2147483647) / 2147483647;
    c.fillStyle = 'rgba(150,180,230,0.07)'; c.fillRect(0, 0, w, h);
    for (let i = 0; i < 260; i++) { const x = rnd() * w, y = rnd() * h, s = 0.6 + rnd() * 1.9; c.fillStyle = 'rgba(210,228,255,0.5)'; c.beginPath(); c.ellipse(x, y, s * 0.8, s, 0, 0, 7); c.fill();
      if (i % 11 === 0) { c.strokeStyle = 'rgba(205,224,255,0.28)'; c.lineWidth = s * 0.9; c.beginPath(); c.moveTo(x, y - 24 - rnd() * 40); c.lineTo(x, y); c.stroke(); } } });
  for (const s of [-1, 1]) { const gl = new THREE.Mesh(new THREE.PlaneGeometry(1.5, 0.74), new THREE.MeshBasicMaterial({ map: drops, transparent: true, depthWrite: false }));
    gl.rotation.y = -s * Math.PI / 2; gl.position.set(s * 0.775, 1.37, 0.03); g.add(gl); }
  // ---- outside (left): wet ground, canopy with strip lights, two pumps, the lit shop
  const ground = mesh(new THREE.BoxGeometry(30, 0.1, 30), '#1a2031', { outline: 0 }); ground.position.set(-15.9, -0.35, 0); outside.add(ground);
  for (const [x, z, l] of [[-3.2, -1.4, 2.4], [-5.5, 1.6, 1.8], [-8, -0.5, 3]]) { const p = new THREE.Mesh(new THREE.PlaneGeometry(l * 0.5, 0.12), new THREE.MeshBasicMaterial({ color: '#8fb4e8', transparent: true, opacity: 0.3 })); p.rotation.x = -Math.PI / 2; p.position.set(x, -0.29, z); outside.add(p); }
  // the supermarket lot: lamp posts, painted bays, parked cars, the lit store
  const glow = (w, h, d, c, x, y, z) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshBasicMaterial({ color: c })); m.position.set(x, y, z); outside.add(m); };
  for (const [x, z] of [[-4.8, -3.6], [-4.8, 3.4]]) { box(0.14, 4, 0.14, '#c9cdd8', x, 1.7, z, 0.006, outside); glow(0.7, 0.12, 0.3, '#eaf4ff', x + 0.25, 3.7, z);
    const l = new THREE.PointLight('#cfe2ff', 14, 11, 1.3); l.position.set(x + 1, 3.1, z * 0.6); outside.add(l); }
  for (const z of [-7.5, -4.8, -2.1, 2.1, 4.8, 7.5]) glow(3, 0.01, 0.08, '#8d9cc4', -5.2, -0.29, z);
  const parked = (x, z, c, h = 0.55) => { const car = new THREE.Group(); car.position.set(x, 0, z); outside.add(car);
    const lit = (w, hh, d, col, px, y, pz) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, hh, d), new THREE.MeshBasicMaterial({ color: col })); m.position.set(px, y, pz); car.add(m); };
    box(2.6, h, 1.15, c, 0, h / 2 - 0.05, 0, 0.008, car); box(1.5, 0.45, 1.05, c, -0.15, h + 0.15, 0, 0.008, car); lit(1.1, 0.24, 1.07, '#27406a', -0.15, h + 0.17, 0);
    for (const dx of [-0.85, 0.85]) for (const dz of [-0.55, 0.55]) box(0.5, 0.46, 0.18, '#101218', dx, -0.07, dz, 0.004, car);
    for (const dz of [-0.38, 0.38]) lit(0.04, 0.1, 0.18, '#ff5a4a', 1.31, h * 0.6, dz); return car; };
  parked(-5.3, -2.3, '#1f6f6a', 1.15); const pink = parked(-5.4, 3.6, '#8b3a52'), blue = parked(-5.2, -6.2, '#3f5a9a'); parked(-5.3, 6.3, '#6b6f7c');
  const late = parked(-5.3, -3.9, '#c9a23a'); late.visible = false;
  // a car driving past with its headlights on, only during the time lapse
  const passer = parked(-7.4, 0, '#8a8f9e'); passer.rotation.y = Math.PI / 2; passer.visible = false;
  const beam = new THREE.PointLight('#fff2c8', 0, 6, 1.2); beam.position.set(0, 0.5, 0); passer.add(beam);
  for (const dz of [-0.38, 0.38]) { const m = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.16, 0.24), new THREE.MeshBasicMaterial({ color: '#fff6d8' })); m.position.set(-1.33, 0.35, dz); passer.add(m); }
  // opts.lapse = [t0, t1]: cars leave and arrive much faster than life
  const lapse = (t) => { if (!o.lapse) return; const [t0, t1] = o.lapse, k = (t - t0) / (t1 - t0), on = k > 0 && k < 1, clamp = (v) => Math.max(0, Math.min(1, v));
    pink.position.set(-5.4 + 1.6 * clamp((k - 0.1) * 6), 0, 3.6 + 12 * clamp((k - 0.28) * 4)); pink.visible = pink.position.z < 14;
    blue.visible = k < 0.55;
    // a yellow car pulls into the middle of the view, stays a while, then backs out again; the pink bay gets a new one
    late.visible = on && k > 0.18 && k < 0.92; const inn = clamp((k - 0.18) * 7), out = clamp((k - 0.68) * 5);
    late.position.set(-6.4, 0, 11 - 10.6 * inn + 12 * out);
    passer.visible = on; beam.intensity = on ? 7 : 0; if (on) passer.position.set(-7.4, 0, 16 - 32 * ((k * 3) % 1)); };
  for (const z of [1.5, 2.1]) { box(0.55, 0.3, 0.4, '#aeb6c8', -7.6, 0.45, z - 3.9, 0.006, outside); box(0.06, 0.5, 0.06, '#aeb6c8', -7.4, 0.15, z - 3.9, 0.003, outside); }   // carts
  box(1.5, 3.9, 14, '#4a5378', -10.6, 1.65, 0, 0.012, outside);
  box(0.5, 0.18, 14.2, '#2f7d5b', -9.75, 2.2, 0, 0.008, outside);   // the awning
  const win = new THREE.Mesh(new THREE.PlaneGeometry(9.4, 1.85), new THREE.MeshBasicMaterial({ color: '#ffe0a0' })); win.rotation.y = Math.PI / 2; win.position.set(-9.83, 1.0, -2.2); outside.add(win);
  for (let z = -6.9; z < 2.6; z += 1.18) box(0.06, 1.9, 0.07, '#2a2f45', -9.8, 1.0, z, 0, outside);
  for (let z = -6.3; z < 2; z += 1.18) box(0.04, 0.35, 0.8, '#b5764f', -9.81, 0.3, z, 0, outside);   // shelves behind the glass
  const sign = texPlane(5.2, 0.82, canvasTex(1024, 160, (c, w, h) => { c.fillStyle = '#10301f'; c.fillRect(0, 0, w, h); c.fillStyle = '#d9ffb0'; c.font = "80px 'HF Brand'"; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText('FRESHWAY MARKET', w / 2, h / 2 + 6); }), { emissive: 0.95 });
  sign.rotation.y = Math.PI / 2; sign.position.set(-9.75, 2.85, -0.4); outside.add(sign);
  // rain: short bright streaks outside the glass, falling (positions come from t, so renders are repeatable)
  const N = 420, pos = new Float32Array(N * 6), geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const rain = new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: '#a9c6f5', transparent: true, opacity: 0.5 })); rain.frustumCulled = false; g.add(rain);   // rain stays put while the lot swings past
  box(0.08, 2.1, 1.0, '#ffe7b0', -9.79, 0.7, 2.7, 0.006, outside);   // the shop door
  // your other hand, reaching for the door's lock knob. keys [[t, 0..1]]
  const hand = new THREE.Group(); g.add(hand);
  const arm = mesh(new THREE.CylinderGeometry(0.04, 0.078, 1, 18), o.sleeve ?? '#c2497a', { outline: 0.0035 }); hand.add(arm);
  const palm = mesh(new THREE.SphereGeometry(0.037, 20, 14), '#e9c19c', { outline: 0.003 }); hand.add(palm);
  const fingers = [-0.02, 0, 0.02].map(dz => { const f = mesh(new THREE.CapsuleGeometry(0.0095, 0.04, 6, 10), '#e9c19c', { outline: 0.002 }); f.rotation.z = Math.PI / 2; hand.add(f); return [f, dz]; });
  const cuff = mesh(new THREE.CylinderGeometry(0.046, 0.046, 0.04, 18), '#1d2747', { outline: 0.003 }); hand.add(cuff);
  // knuckles on your window: a small ring on the glass on the very frames he touches it. opts.ripple = { at: [t], point: [y, z] }
  const ring = new THREE.Mesh(new THREE.RingGeometry(0.075, 0.09, 32), new THREE.MeshBasicMaterial({ color: '#e8f2ff', transparent: true, depthWrite: false })); ring.rotation.y = Math.PI / 2; g.add(ring);
  const from = V(-0.02, 0.2, 0.0), to = V(-0.655, 1.045, -0.49);
  const key = (keys, t) => { if (!keys?.length) return null; if (t <= keys[0][0]) return keys[0].slice(1);
    for (let i = 1; i < keys.length; i++) if (t < keys[i][0]) { const a = keys[i - 1], b = keys[i]; let k = (t - a[0]) / (b[0] - a[0]); k = k * k * (3 - 2 * k); return a.slice(1).map((v, j) => v + (b[j + 1] - v) * k); }
    return keys[keys.length - 1].slice(1); };
  const rear = new THREE.PointLight('#ffd9b8', 0, 3.2, 1.3); rear.position.set(-0.4, 1.35, 0.5); g.add(rear);   // lights faces while the camera sits behind the seats
  if (o.lights) for (const [col, power, dist, x, y, z] of o.lights) { const l = new THREE.PointLight(col, power, dist, 1.3); l.position.set(x, y, z); g.add(l); }   // extra lights for cover art
  if (o.cover) { const [cx, cy, cz] = o.cover, w = new THREE.Group(); w.position.set(cx, cy, cz); w.rotation.set(0, Math.PI / 2, 0.06); g.add(w);   // cover art: a big walkie held in both fists
    const part = (m, x, y, z) => { m.position.set(x, y, z); w.add(m); return m; };
    part(rbox(0.13, 0.25, 0.055, '#2e3038', 0.022, { outline: 0.005 }), 0, 0, 0);
    part(new THREE.Mesh(new THREE.BoxGeometry(0.088, 0.06, 0.012), new THREE.MeshBasicMaterial({ color: '#a8ffd0' })), 0, 0.05, 0.028);
    part(mesh(new THREE.CylinderGeometry(0.012, 0.015, 0.14, 12), '#14151a', { outline: 0.003 }), 0.038, 0.19, 0);
    part(mesh(new THREE.SphereGeometry(0.012, 12, 8), '#ff4a3a', { outline: 0, emissive: '#ff4a3a' }), -0.04, 0.11, 0.03);
    for (const [dx, dy] of [[-0.062, -0.045], [0.062, -0.08]]) { part(mesh(new THREE.SphereGeometry(0.047, 24, 16), '#e9c19c', { outline: 0.004 }), dx, dy, 0.018);
      for (let i = 0; i < 3; i++) { const f = part(mesh(new THREE.CapsuleGeometry(0.014, 0.05, 6, 10), '#e9c19c', { outline: 0.003 }), dx * 0.35, dy + 0.028 - i * 0.029, 0.045); f.rotation.z = Math.PI / 2; } } }
  const place = (t) => {
    lapse(t);
    if (o.rear) rear.intensity = 0.8 * Math.max(0, Math.min(1, (o.rear - t) / 0.8));
    const dv = key(o.drive, t); if (dv) { outside.rotation.y = dv[0]; outside.position.z = -dv[1]; }   // driving in and swinging into the bay
    const rp = o.ripple, at = rp?.at.find(x => t >= x - 0.001 && t < x + 0.2); ring.visible = at !== undefined;
    if (ring.visible) { const a = Math.max(0, t - at) / 0.2; ring.position.set(-0.772, rp.point[0], rp.point[1]); ring.scale.setScalar(0.7 + a * 0.9); ring.material.opacity = 0.9 * (1 - a); }
    const k = key(o.hand, t)?.[0] ?? 0; hand.visible = k > 0.02;
    const h = from.clone().lerp(to, k), d = h.clone().sub(from), len = d.length() || 0.01;
    arm.position.copy(from).addScaledVector(d, 0.5); arm.scale.y = len; arm.quaternion.setFromUnitVectors(V(0, 1, 0), d.clone().normalize());
    cuff.position.copy(h).addScaledVector(d, -0.04 / len); cuff.quaternion.copy(arm.quaternion); palm.position.copy(h); for (const [f, dz] of fingers) f.position.set(h.x - 0.035, h.y + 0.008, h.z + dz);
  };
  const update = (t) => { place(t); for (let i = 0; i < N; i++) { const ahead = i % 3 === 0, x = ahead ? ((i * 0.618) % 1) * 6 - 3 : -1.0 - ((i * 0.618) % 1) * 5.5, z = ahead ? -2.1 - ((i * 0.377) % 1) * 5 : ((i * 0.377) % 1) * 9 - 4.5, boost = o.lapse ? 14 * Math.max(0, Math.min(t, o.lapse[1]) - o.lapse[0]) : 0, y = 3 - ((t * 5 + boost + i * 0.137 * 3.3) % 3.3);
    pos.set([x, y, z, x, y - 0.16, z + 0.012], i * 6); } geo.attributes.position.needsUpdate = true; };
  const dome = new THREE.PointLight('#ffcf9a', 0.5, 2.2, 1.6); dome.position.set(0.25, 1.65, -0.35); g.add(dome);
  const fill = new THREE.PointLight('#8ea6e8', 1.3, 2.6, 1.4); fill.position.set(0.1, 1.0, -0.2); g.add(fill);   // the door and seats read instead of going black
  return { group: g, lamps: [], shades: [], spots: [], bg: '#0a1024', fog: ['#10193a', 9, 30], update };
}

export const PLACES = {
  car,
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
