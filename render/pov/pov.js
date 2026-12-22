// First-person POV look (one continuous handheld take): you are the camera, your own sleeve and hand hold the flashlight,
// and its beam is a light attached to that hand, so nothing lights up by itself. Characters and shapes come from toon.js.
// Spec (times in seconds; every key list is [[t, ...values]], smoothly eased between keys, held after the last):
// {
//   set: 'museum' | 'hospital' | 'subway' | 'motel' | 'school' (places.js), setOpts: {},
//   walk:  [[t, x, z]],                 your position on the floor, straight lines between keys (eye height is fixed)
//   look:  [[t, yawDeg, pitchDeg]],     where you look (yaw 0 = down the hall, -z); put keys ~0.5 s apart for a quick pan
//   shake: [[t, 0..1]],                 extra handheld shake (running)
//   jolts: [t],                         a flinch: quick kick of the view that settles in ~0.4 s
//   beam:  [[t, 0|1]],                  flashlight on/off
//   leftHand: [[t, 'none'|'held'|'empty']],  'held' = her hand in yours, 'empty' = your open hand, raised and looked at
//   cast:  { who: { look: {...character()}, dress?, scale?, kind?: 'monster', form?: MONSTER_FORMS, body?: MONSTER_BODIES } },
//   stage: { who: { at: [x, z], face?: radians, hide?: [[t, 0|1]] } },
//   moves: [{ who, t0, t1, to: [x, z], run? }],
//   lines: [{ who, t0, t1, words: [{ w, t0, t1 }] }], env: [0..1 per frame], envFps,
//   grabs: [{ who, by, t }],            `by` takes `who` by the shoulder from time t (who then moves with by)
//   fx: [{ t, type: 'flash'|'red', dur }]
//   lamps: [[t, 0..1]],                 the hall's lamps (stepped): 1 on, 0 dead; the director writes flicker as quick steps
//   moves[].jumps: n                    move in n sudden jumps instead of a smooth slide (the wax one, in the dark)
// }
import * as THREE from 'three';
import { character, act, pose, mesh, mat, rbox, canvasTex, texPlane } from '/render/toon/toon.js';
import { PLACES, MONSTER_LOOK } from '/render/pov/places.js';

const V = (...a) => new THREE.Vector3(...a);
const smooth = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
const D = Math.PI / 180;
function kf(keys, t, def) {   // eased interpolation of [[t, ...vals]]
  if (!keys?.length) return def;
  if (t <= keys[0][0]) return keys[0].slice(1);
  for (let i = 1; i < keys.length; i++) if (t < keys[i][0]) {
    const a = keys[i - 1], b = keys[i], k = smooth((t - a[0]) / (b[0] - a[0]));
    return a.slice(1).map((v, j) => typeof v === 'number' ? v + (b[j + 1] - v) * k : v);
  }
  return keys[keys.length - 1].slice(1);
}
function lin(keys, t, def) {   // straight-line interpolation (walking at a steady pace between keys)
  if (!keys?.length) return def;
  if (t <= keys[0][0]) return keys[0].slice(1);
  for (let i = 1; i < keys.length; i++) if (t < keys[i][0]) { const a = keys[i - 1], b = keys[i], k = (t - a[0]) / (b[0] - a[0]); return a.slice(1).map((v, j) => v + (b[j + 1] - v) * k); }
  return keys[keys.length - 1].slice(1);
}
const step = (keys, t, def) => { let v = def; for (const k of keys || []) if (t >= k[0]) v = k[1]; return v; };
// like step, but each change fades in over r seconds: light changes read as one take, not as hard cuts (boss chat 2026-12-20)
const glide = (keys, t, def, r) => { let v = def, p = def, t0 = -1e9; for (const k of keys || []) if (t >= k[0]) { p = v; v = k[1]; t0 = k[0]; } return p + (v - p) * Math.min(1, (t - t0) / r); };
// smooth deterministic noise, -1..1
const noise = (t, s) => Math.sin(t * (1.1 + s * 0.31) + s * 2.3) * 0.55 + Math.sin(t * (2.7 + s * 0.17) + s) * 0.3 + Math.sin(t * (5.3 + s * 0.07) + s * 4.1) * 0.15;

// ---------------------------------------------------------------- the museum hall
// A long gallery down -z: warm tiled floor, green walls with cream wainscot, brass sconces, blue night windows,
// wax figures on plinths behind velvet ropes on both sides. Abandoned: most lamps dead, dust sheets, cobwebs, a fallen post.
function museum({ length = 50 } = {}) {
  const g = new THREE.Group(), W = 6.4, H = 3.5;
  const tiles = canvasTex(256, 256, (c, w, h) => {
    c.fillStyle = '#a06a52'; c.fillRect(0, 0, w, h); c.fillStyle = '#ece2cc';
    c.fillRect(0, 0, w / 2, h / 2); c.fillRect(w / 2, h / 2, w / 2, h / 2);
    c.strokeStyle = 'rgba(40,20,10,0.5)'; c.lineWidth = 4; c.strokeRect(0, 0, w, h); c.strokeRect(0, 0, w / 2, h / 2); c.strokeRect(w / 2, h / 2, w / 2, h / 2);
  }, { repeat: [W / 1.6, length / 1.6] });
  const floor = texPlane(W, length, tiles, { rough: 0.7 }); floor.rotation.x = -Math.PI / 2; floor.position.set(0, 0, -length / 2 + 3); g.add(floor);
  const runner = mesh(new THREE.BoxGeometry(1.5, 0.012, length - 1), '#8c4046', { outline: 0 }); runner.position.set(0, 0.006, -length / 2 + 3); g.add(runner);
  const ceil = mesh(new THREE.BoxGeometry(W, 0.1, length), '#ece6da', { outline: 0 }); ceil.position.set(0, H, -length / 2 + 3); g.add(ceil);
  for (let z = 2; z > -length + 3; z -= 4) { const beam = rbox(W, 0.22, 0.3, '#a89a86', 0.04); beam.position.set(0, H - 0.12, z); g.add(beam); }
  for (const s of [-1, 1]) {
    const wall = mesh(new THREE.BoxGeometry(0.2, H, length), '#5f9a83', { outline: 0 }); wall.position.set(s * (W / 2 + 0.1), H / 2, -length / 2 + 3); g.add(wall);
    const wain = mesh(new THREE.BoxGeometry(0.08, 1.1, length), '#efe3c6', { outline: 0.004 }); wain.position.set(s * (W / 2 - 0.02), 0.55, -length / 2 + 3); g.add(wain);
    const rail = rbox(0.12, 0.08, length, '#8a5a35', 0.03); rail.position.set(s * (W / 2 - 0.04), 1.12, -length / 2 + 3); g.add(rail);
  }
  // end wall with a big dark doorway (where the thud comes from, and later the tall one)
  const endZ = -length + 3;
  for (const s of [-1, 1]) { const p = mesh(new THREE.BoxGeometry(W / 2 - 0.8, H, 0.2), '#5f9a83', { outline: 0 }); p.position.set(s * (W / 4 + 0.4), H / 2, endZ); g.add(p); }
  const lintel = mesh(new THREE.BoxGeometry(1.6, H - 2.7, 0.2), '#5f9a83', { outline: 0 }); lintel.position.set(0, 2.7 + (H - 2.7) / 2, endZ); g.add(lintel);
  const dark = mesh(new THREE.PlaneGeometry(1.6, 2.7), '#0b0d18', { outline: 0, shadow: false }); dark.position.set(0, 1.35, endZ - 0.4); g.add(dark);
  const sign = texPlane(1.3, 0.32, canvasTex(512, 128, (c, w, h) => { c.fillStyle = '#2a1f17'; c.fillRect(0, 0, w, h); c.fillStyle = '#f2d48a'; c.font = "54px 'HF Brand'"; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText('HALL OF FIGURES', w / 2, h / 2 + 2); }), { emissive: 0.25 });
  sign.position.set(0, 3.08, endZ + 0.12); g.add(sign);
  // entrance behind you: double doors with a glass fan light showing the night
  const back = mesh(new THREE.BoxGeometry(W, H, 0.2), '#5f9a83', { outline: 0 }); back.position.set(0, H / 2, 3.1); g.add(back);
  for (const s of [-1, 1]) { const d = rbox(0.75, 2.5, 0.08, '#7b3a22', 0.03); d.position.set(s * 0.39, 1.25, 2.98); g.add(d); }

  // hanging lamps down the middle: cord + warm dome shade
  for (let z = 0.5; z > -length + 5; z -= 6) {
    const cord = mesh(new THREE.CylinderGeometry(0.008, 0.008, 0.7, 6), '#222', { outline: 0 }); cord.position.set(0, H - 0.35, z); g.add(cord);
    const dome = mesh(new THREE.SphereGeometry(0.26, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2), '#3c6b58', { outline: 0.004 }); dome.material = mat('#3c6b58', { side: THREE.DoubleSide }); dome.position.set(0, H - 0.72, z); g.add(dome);
    const bulb = mesh(new THREE.SphereGeometry(0.08, 16, 10), '#5a5448', { outline: 0, shadow: false }); bulb.position.set(0, H - 0.76, z); g.add(bulb);   // dead bulbs
  }
  // windows high on the right wall: blue night outside
  const night = canvasTex(128, 256, (c, w, h) => { const gr = c.createLinearGradient(0, 0, 0, h); gr.addColorStop(0, '#1d2f6b'); gr.addColorStop(1, '#4c6fb3'); c.fillStyle = gr; c.fillRect(0, 0, w, h); c.fillStyle = '#eef2ff'; c.beginPath(); c.arc(w * 0.68, h * 0.25, 10, 0, 7); c.fill(); c.strokeStyle = '#2b2118'; c.lineWidth = 8; c.strokeRect(0, 0, w, h); c.beginPath(); c.moveTo(w / 2, 0); c.lineTo(w / 2, h); c.moveTo(0, h / 2); c.lineTo(w, h / 2); c.stroke(); });
  for (let z = -2; z > endZ + 2; z -= 8) { const win = texPlane(0.9, 1.25, night, { emissive: 0.9 }); win.rotation.y = -Math.PI / 2; win.position.set(W / 2 - 0.01, 2.35, z); g.add(win); }

  // sconces: brass + glowing shade (lights are added by the caller, few for speed)
  const lamps = [], shades = []; let n = 0;
  for (let z = 0; z > endZ + 2; z -= 6) for (const s of [-1, 1]) {
    const lit = n++ % 3 === 0;   // only every third sconce still works
    const shade = mesh(new THREE.CylinderGeometry(0.09, 0.16, 0.2, 20), lit ? '#ffd690' : '#6b604c', lit ? { emissive: '#ffb851', outline: 0.004 } : { outline: 0.004 });
    shade.position.set(s * (W / 2 - 0.12), 2.45, z - (s > 0 ? 3 : 0)); g.add(shade);
    if (lit) { shade.material = shade.material.clone(); shades.push(shade); lamps.push(shade.position.clone().add(V(-s * 0.35, -0.1, 0))); }
  }
  // cobwebs in the top corners: thin pale threads fanning out from the corner
  const web = new THREE.LineBasicMaterial({ color: '#cfd3d8', transparent: true, opacity: 0.55 });
  for (let z = -4; z > endZ + 2; z -= 7.3) for (const s of [-1, 1]) {
    const pts = [], cx = s * (W / 2 - 0.02), cy = H - 0.02;
    for (let k = 0; k <= 5; k++) { const a = (k / 5) * Math.PI / 2; pts.push(V(cx, cy, z), V(cx - s * Math.cos(a) * 0.6, cy - Math.sin(a) * 0.6, z + (k % 2) * 0.05)); }
    for (const r of [0.2, 0.38, 0.55]) for (let k = 0; k < 5; k++) { const a = (k / 5) * Math.PI / 2, b = ((k + 1) / 5) * Math.PI / 2; pts.push(V(cx - s * Math.cos(a) * r, cy - Math.sin(a) * r, z), V(cx - s * Math.cos(b) * r, cy - Math.sin(b) * r, z)); }
    g.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(pts), web));
  }

  // plinths, velvet ropes and the figures' spots
  const spots = [];
  for (let z = -2.5, i = 0; z > endZ + 3; z -= 3.2, i++) for (const s of [-1, 1]) {
    const x = s * 2.15;
    const pl = rbox(1.0, 0.35, 1.0, '#e6dcc4', 0.04); pl.position.set(x, 0.175, z); g.add(pl);
    const plate = texPlane(0.36, 0.12, canvasTex(256, 84, (c, w, h) => { c.fillStyle = '#b8954d'; c.fillRect(0, 0, w, h); c.fillStyle = '#2b2118'; c.font = "30px 'HF Brand'"; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(`NO. ${i * 2 + (s > 0 ? 2 : 1)}`, w / 2, h / 2); }));
    plate.position.set(x - s * 0.505, 0.2, z); plate.rotation.y = -s * Math.PI / 2; g.add(plate);
    spots.push({ x, z, s });
  }
  for (const s of [-1, 1]) {
    const xr = s * 1.45;
    for (let z = -0.8; z > endZ + 2; z -= 3.2) {
      const post = mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.9, 12), '#c9a14a'); post.position.set(xr, 0.45, z); g.add(post);
      const knob = mesh(new THREE.SphereGeometry(0.06, 14, 10), '#e0b85a'); knob.position.set(xr, 0.92, z); g.add(knob);
      const base = mesh(new THREE.CylinderGeometry(0.14, 0.16, 0.04, 16), '#a8843a'); base.position.set(xr, 0.02, z); g.add(base);
      const rope = mesh(new THREE.TorusGeometry(1.6, 0.025, 8, 24, Math.PI), '#9b1730', { outline: 0.003 });
      rope.rotation.set(0, Math.PI / 2, Math.PI); rope.scale.set(1, 0.18, 1); rope.position.set(xr, 0.86, z - 1.6); g.add(rope);
    }
  }
  // a fallen rope post lying across the tiles
  const fallen = mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.9, 12), '#a88a45'); fallen.rotation.set(0, 0.4, Math.PI / 2); fallen.position.set(1.1, 0.05, -9.4); g.add(fallen);
  return { group: g, lamps, shades, spots, bg: '#070912', fog: ['#0b0f1e', 7, 30] };
}

// wax figures on the plinths: varied period clothes, stiff poses, never tall or in a black suit (that's the monster)
const FIGS = [
  { top: '#b23a48', pants: '#2b2e4a', hair: '#e8e0d0', hairStyle: 'short', pose: [-0.2, -1.2] },
  { top: '#e4c35a', pants: '#e4c35a', hair: '#5a3520', hairStyle: 'long', dress: true, pose: [0, 0] },
  { top: '#3b5ba5', pants: '#d8d1c0', hair: '#2a1c14', hairStyle: 'short', pose: [-1.3, 0] },
  { top: '#7d4f9e', pants: '#7d4f9e', hair: '#c4782f', hairStyle: 'bun', dress: true, pose: [-0.5, -0.5] },
  { top: '#2f7f7a', pants: '#3a2a20', hair: '#141414', hairStyle: 'cap', pose: [0, -1.2] },
  { top: '#f0efe8', pants: '#24242c', hair: '#8a8a8a', hairStyle: 'short', pose: [-1.2, -1.2] },
  { top: '#c96b2e', pants: '#4a3a2a', hair: '#3b2414', hairStyle: 'curls', pose: [-0.3, 0] },
  { top: '#9fb7d8', pants: '#9fb7d8', hair: '#e2c070', hairStyle: 'bob', dress: true, pose: [0, -0.8] },
];

// a person 1.7 m tall from the kid rig: grown-up scale, optional long skirt over the legs
function person(look, { dress = false, scale = 1.36 } = {}) {
  const c = character({ skin: '#f1cfae', shoes: '#2a2228', ...look });
  if (dress) {
    const skirt = mesh(new THREE.CylinderGeometry(0.16, 0.34, 0.62, 28, 1, true), look.top, { outline: 0.004 });
    skirt.material = mat(look.top, { side: THREE.DoubleSide }); skirt.position.set(0, -0.27, 0); c.hips.add(skirt);
    for (const l of c.legs) l.knee.visible = false;
  }
  c.mouthG.scale.setScalar(1.35);   // a grown-up's mouth reads from further away
  c.root.scale.setScalar(scale);
  return c;
}

// the tall one: impossibly tall and thin, black suit, grey wax skin, a long melted smile
// the monster: one per story set, never the same twice running (owner 2026-12-20). form = the face, body = the build.
export const MONSTER_FORMS = ['grin', 'blank', 'eyes', 'hollow'], MONSTER_BODIES = ['tall', 'hunched'];
function tallOne(look = MONSTER_LOOK.museum, form = 'grin', body = 'tall') {
  look = { ...MONSTER_LOOK.museum, ...look };
  const skin = look.skin;
  const c = character({ top: look.top, pants: look.pants, skin, hair: '#151518', hairStyle: 'short', eye: '#050505', shoes: '#0b0b0d' });
  c.root.scale.set(...(body === 'hunched' ? [1.8, 1.6, 1.8] : [1.05, 2.05, 1.05]));   // ~2.6 m and thin, or bent over and broad
  c.headG.scale.set(1.0, 0.62, 1.0);    // undo most of the stretch on the head, keep it a little long
  // hollow black eyes with a pin-point of cold light in each (bloom makes them glow in the dark)
  for (const e of c.eyes) { e.socket.scale.setScalar(0.95); e.socket.children[0].material = mat('#08070a', { roughness: 1 }); e.pupil.material = mat('#fff4d6', { emissive: '#fff1c4', emissiveIntensity: 3 }); }
  for (const a of c.arms) a.shoulder.scale.set(0.9, body === 'hunched' ? 1.9 : 1.3, 0.9);   // arms too long for him, hands hanging past the knees
  // cracks in the wax: thin dark seams over the brow and down one cheek
  for (const [x, y, r, l] of [[-0.03, 0.1, 0.5, 0.09], [0.05, 0.12, -0.3, 0.07], [0.085, -0.02, 0.15, 0.1]]) { const k = mesh(new THREE.BoxGeometry(0.006, l, 0.006), '#3b342c', { outline: 0, shadow: false }); k.position.set(x, y, 0.14); k.rotation.z = r; c.headG.add(k); }
  for (const b of c.brows) { b.b.material = mat('#1a1a1e'); b.b.scale.set(1.6, 1.5, 1.6); }   // heavy brows, set angry in update()
  // the long melted smile: a wide black crescent, ends sinking into the cheeks, grey wax drips running off it
  const grin = new THREE.Mesh(new THREE.TorusGeometry(0.1, 0.024, 10, 40, Math.PI), mat('#0a0405'));
  grin.rotation.set(-0.25, 0, Math.PI); grin.scale.set(1.4, 0.75, 1); grin.position.set(0, -0.0, 0.15); c.headG.add(grin);
  const teeth = new THREE.Mesh(new THREE.TorusGeometry(0.1, 0.009, 8, 40, Math.PI), mat('#e3dcc2'));   // a thin row of yellowed teeth along the grin
  teeth.rotation.copy(grin.rotation); teeth.scale.set(1.36, 0.82, 1); teeth.position.set(0, 0.006, 0.168); c.headG.add(teeth);
  for (const k of c.headG.children) if (Math.abs(k.position.z - 0.165) < 0.002) k.visible = false;   // no nose: melted away
  for (const [x, l] of [[-0.075, 0.03], [0.03, 0.022], [0.09, 0.045]]) { const d = mesh(new THREE.CapsuleGeometry(0.009, l, 4, 8), '#8a8478', { outline: 0.0015 }); d.position.set(x, -0.07 - l / 2 + Math.abs(x) * 0.25, 0.15 - Math.abs(x) * 0.25); c.headG.add(d); }
  c.mouthG.position.set(0, -0.07, 0.15);
  // a grey neck and a white collar, so the head sits on the body instead of floating over the dark suit
  const neck = mesh(new THREE.CylinderGeometry(0.06, 0.07, 0.16, 16), skin, { outline: 0.003 }); neck.position.set(0, 0.06, 0); c.neck.add(neck);
  const collar = mesh(new THREE.CylinderGeometry(0.085, 0.1, 0.04, 18), look.collar, { outline: 0.003 }); collar.position.set(0, -0.01, 0); c.neck.add(collar);
  c.mouth.material = mat('#0a0405');
  // the other faces replace the melted grin
  const face = c.headG.children.filter(k => k.position.z > 0.12);   // grin, teeth, cracks, drips
  if (form !== 'grin') for (const k of face) k.visible = false;
  if (form === 'blank') {   // no face at all: smooth skin, one seam down the middle
    for (const e of c.eyes) e.socket.visible = false;
    for (const b of c.brows) b.b.visible = false;
    c.mouthG.visible = false;
    const seam = mesh(new THREE.BoxGeometry(0.005, 0.2, 0.005), '#2a2622', { outline: 0, shadow: false }); seam.position.set(0, 0.0, 0.158); c.headG.add(seam);
  } else if (form === 'eyes') {   // too many eyes, all open, all lit, no mouth
    c.mouthG.visible = false;
    for (const [x, y, r] of [[-0.06, -0.05, 0.022], [0.065, -0.06, 0.018], [0, -0.09, 0.02], [-0.03, 0.1, 0.016], [0.04, 0.11, 0.019], [0.1, 0.02, 0.014], [-0.1, 0.03, 0.015]]) {
      const pit = mesh(new THREE.SphereGeometry(r, 14, 10), '#08070a', { outline: 0.002 }); pit.position.set(x, y, 0.15 - Math.abs(x) * 0.2); pit.scale.z = 0.5; c.headG.add(pit);
      const glint = new THREE.Mesh(new THREE.SphereGeometry(r * 0.35, 10, 8), mat('#fff4d6', { emissive: '#fff1c4', emissiveIntensity: 3 })); glint.position.set(x, y, 0.16 - Math.abs(x) * 0.2); c.headG.add(glint);
    }
  } else if (form === 'hollow') {   // a long black open mouth that never closes
    const gape = mesh(new THREE.SphereGeometry(0.06, 20, 14), '#050304', { outline: 0.002 }); gape.scale.set(0.8, 1.6, 0.35); gape.position.set(0, -0.06, 0.15); c.headG.add(gape);
    c.mouthG.visible = false; c.gape = gape;
  }
  c.form = form; c.body = body;
  return c;
}

// ---------------------------------------------------------------- your arms (attached to the camera)
function arms(sleeve = '#2c3b66', skin = '#e9c19c') {
  const right = new THREE.Group(), left = new THREE.Group();
  const build = (grp, s) => {
    const fore = mesh(new THREE.CapsuleGeometry(0.055, 0.42, 8, 18), sleeve, { outline: 0.0035 }); fore.rotation.x = Math.PI / 2; fore.position.set(0, 0, 0.28); grp.add(fore);
    const cuff = mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.05, 18), '#1d2747', { outline: 0.003 }); cuff.rotation.x = Math.PI / 2; cuff.position.set(0, 0, 0.04); grp.add(cuff);
    const hand = new THREE.Group(); grp.add(hand);
    const palm = mesh(new THREE.SphereGeometry(0.05, 24, 18), skin, { outline: 0.003 }); palm.scale.set(1.05, 0.85, 1.15); hand.add(palm);
    const fingers = [];
    for (let i = 0; i < 4; i++) { const f = mesh(new THREE.CapsuleGeometry(0.0145, 0.04, 6, 10), skin, { outline: 0.0022 }); f.position.set(-0.03 + i * 0.02, 0.0, -0.045); f.rotation.x = Math.PI / 2; hand.add(f); fingers.push(f); }
    const thumb = mesh(new THREE.CapsuleGeometry(0.016, 0.035, 6, 10), skin, { outline: 0.0022 }); thumb.position.set(-s * 0.045, 0.02, -0.015); thumb.rotation.set(0.6, 0, s * 0.9); hand.add(thumb);
    hand.position.set(0, 0, -0.035);
    return { hand, fingers, thumb };
  };
  const R = build(right, 1), L = build(left, -1);
  // flashlight in the right fist: a yellow torch along the view, fingers curled round the grip, thumb on top
  const torch = new THREE.Group(); R.hand.add(torch);
  const body = mesh(new THREE.CylinderGeometry(0.024, 0.024, 0.24, 20), '#e3a923', { outline: 0.003 }); body.rotation.x = Math.PI / 2; body.position.set(0, 0, -0.04); torch.add(body);
  const head = mesh(new THREE.CylinderGeometry(0.046, 0.028, 0.08, 24), '#2b2b31', { outline: 0.003 }); head.rotation.x = Math.PI / 2; head.position.set(0, 0, -0.19); torch.add(head);
  const lens = mesh(new THREE.CircleGeometry(0.04, 24), '#fffbe8', { outline: 0, shadow: false, emissive: '#fffbe8' }); lens.position.set(0, 0, -0.231); lens.rotation.y = Math.PI; torch.add(lens);
  // the beam you can see in the air: a faint additive cone, so it is always clear the light comes from your hand
  const coneGeo = new THREE.ConeGeometry(1.5, 6, 32, 1, true); coneGeo.translate(0, -3, 0); coneGeo.rotateX(-Math.PI / 2);
  const cone = new THREE.Mesh(coneGeo, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    uniforms: { a: { value: 0.2 } },
    vertexShader: 'varying float vz; varying vec3 vn, vv; void main(){ vz = -position.z / 6.0; vec4 mv = modelViewMatrix * vec4(position,1.0); vv = normalize(-mv.xyz); vn = normalize(normalMatrix * normal); gl_Position = projectionMatrix * mv; }',
    fragmentShader: 'uniform float a; varying float vz; varying vec3 vn, vv; void main(){ float edge = pow(abs(dot(vn, vv)), 1.5); gl_FragColor = vec4(vec3(1.0, 0.93, 0.75) * a * edge * (1.0 - vz) * (1.0 - vz), 1.0); }' }));
  cone.position.set(0, 0, -0.23); torch.add(cone);
  R.hand.remove(R.thumb); R.fingers.forEach(f => R.hand.remove(f));
  const fist = R.hand.children[0]; fist.scale.set(1.05, 1.0, 1.2);
  for (let i = 0; i < 4; i++) { const f = mesh(new THREE.CapsuleGeometry(0.0155, 0.035, 6, 10), '#e9c19c', { outline: 0.0022 }); f.rotation.z = Math.PI / 2; f.position.set(-0.03, -0.028 + i * 0.0, -0.05 + i * 0.027); f.position.y = -0.03; R.hand.add(f); }
  const th = mesh(new THREE.CapsuleGeometry(0.016, 0.04, 6, 10), '#e9c19c', { outline: 0.0022 }); th.rotation.x = Math.PI / 2; th.position.set(-0.012, 0.04, -0.06); R.hand.add(th);
  torch.position.set(0, 0.0, 0);
  // her hand in your left hand while she pulls you along: her fingers over yours, her green sleeve running out of frame
  const her = new THREE.Group(); L.hand.add(her);
  const hp = mesh(new THREE.SphereGeometry(0.045, 20, 14), '#f3d3b5', { outline: 0.003 }); hp.scale.set(1.1, 0.8, 1.1); hp.position.set(0.01, 0.035, -0.02); her.add(hp);
  const hs = mesh(new THREE.CapsuleGeometry(0.042, 0.12, 8, 16), '#3f7d4e', { outline: 0.0035 }); hs.position.set(-0.07, -0.04, 0.03); hs.rotation.set(0.4, 0, 0.9); her.add(hs);
  her.visible = false;
  return { right, left, R, L, torch, lens, cone, her };
}

// ---------------------------------------------------------------- build + per-frame update
export function buildPov(spec, aspect) {
  const scene = new THREE.Scene();
  const set = (PLACES[spec.set] || museum)(spec.setOpts || {});
  scene.background = new THREE.Color(set.bg); scene.fog = new THREE.Fog(...set.fog); scene.add(set.group);
  // bright toy-diorama light: cool sky fill + warm bounce, a few warm sconce lights, the flashlight on top
  const amb = new THREE.HemisphereLight('#a9b6e0', '#6a4a36', spec.ambient ?? 0.9); scene.add(amb);
  const moon = new THREE.DirectionalLight('#9fb4ff', 0.55); moon.position.set(6, 8, 2); scene.add(moon);
  const lampL = [];   // [light, full intensity]
  if (spec.endLight !== false) { const l = new THREE.PointLight('#ffc27a', 2.5, 16, 1.2); l.position.set(0, 2.6, -38); scene.add(l); lampL.push([l, 2.5]); }   // the last working lamp, by the far door
  for (const p of set.lamps) { const l = new THREE.PointLight('#ffcf8f', 2.2, 7, 1.4); l.position.copy(p); scene.add(l); lampL.push([l, 2.2]); }

  const figs = [];
  set.spots.forEach((sp, i) => {
    if ((spec.emptyPlinths || []).includes(i)) return;
    if ((spec.sheeted ?? [3, 8, 13, 18, 22]).includes(i)) {   // a figure under a dust sheet
      const sh = mesh(new THREE.CylinderGeometry(0.22, 0.48, 1.75, 20, 1), '#d9d6cc', { outline: 0.004 }); sh.position.set(sp.x, 0.35 + 0.875, sp.z); scene.add(sh);
      const top = mesh(new THREE.SphereGeometry(0.24, 18, 12), '#d9d6cc', { outline: 0.004 }); top.position.set(sp.x, 0.35 + 1.78, sp.z); scene.add(top);
      return;
    }
    const f = FIGS[i % FIGS.length], c = person({ top: f.top, pants: f.pants, hair: f.hair, hairStyle: f.hairStyle, skin: '#ecd2b4' }, { dress: f.dress });
    c.root.position.set(sp.x, 0.35, sp.z); c.root.rotation.y = -sp.s * Math.PI / 2 + sp.s * 0.35; scene.add(c.root);
    pose(c, 'stand'); c.arms.forEach((a, k) => { a.shoulder.rotation.x = f.pose[k]; a.elbow.rotation.x = f.pose[k] * 0.5; });
    act(c, 0, { fear: 0.0, blinkSeed: i, breathe: 0 }); for (const e of c.eyes) e.lid.visible = false;   // wax: eyes open, no breath
    figs.push(c);
  });

  const cam = new THREE.PerspectiveCamera(spec.fov ?? 100, aspect, 0.03, 60); scene.add(cam);
  const A = arms(spec.sleeve, spec.handSkin); cam.add(A.right); cam.add(A.left);
  if (spec.prop === 'walkie') {   // your fist holds a walkie-talkie instead of the flashlight
    for (const k of A.torch.children) k.visible = false;
    const w = new THREE.Group(); A.right.add(w); A.walkie = w; w.position.set(-0.004, 0.055, -0.06); w.rotation.set(-0.15, 0.25, 0.08);
    const b = rbox(0.072, 0.15, 0.038, '#2e3038', 0.012, { outline: 0.003 }); w.add(b);
    const scr = rbox(0.05, 0.034, 0.008, '#9fe3b4', 0.003, { outline: 0 }); scr.position.set(0, 0.035, 0.02); w.add(scr);
    for (let k = 0; k < 3; k++) { const sl = rbox(0.046, 0.006, 0.006, '#0d0e12', 0.002, { outline: 0 }); sl.position.set(0, -0.01 - k * 0.014, 0.02); w.add(sl); }
    const ant = mesh(new THREE.CylinderGeometry(0.007, 0.009, 0.09, 10), '#14151a', { outline: 0.002 }); ant.position.set(0.022, 0.115, 0); w.add(ant);
    const led = mesh(new THREE.SphereGeometry(0.006, 8, 6), '#ff4a3a', { outline: 0, shadow: false, emissive: '#ff4a3a' }); led.position.set(-0.022, 0.066, 0.02); w.add(led); A.led = led;
  }
  const beam = new THREE.SpotLight('#fff1cf', spec.beamPower ?? 14, 22, 0.42, 0.5, 0.9);
  beam.castShadow = true; beam.shadow.mapSize.set(1024, 1024); beam.shadow.bias = -0.0005;
  A.torch.add(beam); const tgt = new THREE.Object3D(); tgt.position.set(0, 0, -5); A.torch.add(tgt); beam.target = tgt; beam.position.set(0, 0, -0.17);
  const glow = new THREE.PointLight('#fff1cf', 0.25, 1.2); glow.position.set(0, 0, -0.3); A.torch.add(glow);   // the hand catches a little of its own light

  // cast
  const C = {}, info = {};
  for (const [who, c] of Object.entries(spec.cast || {})) {
    const ch = c.kind === 'monster' ? tallOne({ ...(MONSTER_LOOK[spec.set] || MONSTER_LOOK.museum), ...(c.look || {}) }, c.form, c.body) : person(c.look || {}, { dress: c.dress, scale: c.scale ?? 1.36 });
    scene.add(ch.root); C[who] = ch;
    if (c.adult) {   // a grown man's face on the toon rig: longer head, small eyes, heavy brows, stubble, broad shoulders
      ch.headG.scale.set(0.93, 1.1, 0.95); ch.spine.scale.x = 1.14; ch.mouthG.position.z += 0.008;
      for (const e of ch.eyes) e.socket.scale.multiplyScalar(0.68);
      for (const b of ch.brows) b.b.scale.multiplyScalar(1.3);
      const jaw = mesh(new THREE.SphereGeometry(0.1718, 32, 16, 0, Math.PI * 2, Math.PI * 0.69, Math.PI * 0.31), '#b98a70', { outline: 0 }); ch.headG.add(jaw);
      const sm = new THREE.Mesh(new THREE.TorusGeometry(0.06, 0.0085, 8, 32, Math.PI * 0.8), mat('#2a0f10')); sm.rotation.z = Math.PI * 1.1; sm.visible = false;
      sm.position.copy(ch.mouthG.position); sm.position.y += 0.035; sm.position.z += 0.01; ch.headG.add(sm); ch.smile = sm;
    }
    if (c.walkie) { const w = rbox(0.065, 0.13, 0.035, '#2e3038', 0.012, { outline: 0.003 }); w.position.set(0, -0.23, 0.02); ch.arms[0].elbow.add(w);
      const a = mesh(new THREE.CylinderGeometry(0.006, 0.008, 0.08, 8), '#14151a', { outline: 0.002 }); a.position.set(0.018, 0.095, 0); w.add(a); }
    if (c.bag) {   // a paper grocery bag in his other arm
      const bag = rbox(0.2, 0.26, 0.14, '#b98a56', 0.015, { outline: 0.004 }); bag.position.set(0.17, 0.27, 0.17); ch.spine.add(bag);
      const fold = rbox(0.21, 0.035, 0.15, '#96693c', 0.006, { outline: 0.003 }); fold.position.set(0.17, 0.405, 0.17); ch.spine.add(fold);
      ch.arms[1].shoulder.visible = true;
    }
    const st = (spec.stage || {})[who] || { at: [0, -5] };
    info[who] = { home: st.at, face: st.face, hide: st.hide, seed: Object.keys(C).length * 3 };
  }
  const posAt = (who, t) => {
    let p = info[who].home.slice(), moving = null;
    for (const m of (spec.moves || []).filter(m => m.who === who)) {
      if (t >= m.t1) p = m.to.slice();
      else if (t >= m.t0) { let k = (t - m.t0) / (m.t1 - m.t0); if (m.jumps) k = Math.floor(k * m.jumps) / m.jumps; const e = m.ease === false || m.jumps ? k : smooth(k); p = [p[0] + (m.to[0] - p[0]) * e, p[1] + (m.to[1] - p[1]) * e]; moving = m; break; }
    }
    return { p, moving };
  };
  const speaking = (t) => (spec.lines || []).find(l => t >= l.t0 && t < l.t1);
  const env = (t) => { const e = spec.env; if (!e?.length) return 0.5; return e[Math.min(e.length - 1, Math.max(0, Math.floor(t * (spec.envFps || 24))))]; };

  const camPos = new THREE.Vector3();
  function update(t) {
    // ---- you: position, walking bob, handheld sway, pans, flinches
    const [x, z] = lin(spec.walk, t, [0, 0]);
    const [x2, z2] = lin(spec.walk, t + 0.05, [0, 0]);
    const speed = Math.hypot(x2 - x, z2 - z) / 0.05;                     // m/s
    let stride = Math.min(1, speed / 1.4); const run = Math.min(1, Math.max(0, (speed - 2) / 2.5));
    const shake = Math.max(run, kf(spec.shake, t, [0])[0]);
    // footfalls come from the builder (the same list places the step sounds): phase = PI per step, lowest at each footfall
    const S = spec.steps || []; let si = -1; while (si + 1 < S.length && S[si + 1] <= t) si++;
    let phase = 0;
    if (si >= 0 && si + 1 < S.length && S[si + 1] - S[si] < 0.9) phase = Math.PI * (si + (t - S[si]) / (S[si + 1] - S[si]));
    else if (si >= 0 && t - S[si] < 0.45) phase = Math.PI * (si + (t - S[si]) / 0.55);   // the last step settles
    else stride = 0;
    const bobY = Math.abs(Math.sin(phase)) * (0.035 * Math.max(stride, 0.4 * (phase > 0)) + 0.05 * run);
    const [yaw, pitch] = kf(spec.look, t, [0, 0]);
    let jy = 0, jp = 0, jz = 0;
    for (const j of spec.jolts || []) { const d = t - j; if (d >= 0 && d < 0.6) { const e = Math.exp(-d * 9) * Math.sin(d * 30); jp += e * 4; jy += e * 1.5; jz += Math.exp(-d * 8) * 0.06; } }
    const sw = 1 + shake * 3;
    const ny = noise(t, 1) * 1.3 * sw + Math.sin(phase / 2) * 0.6 * stride, np = noise(t, 2) * 1.0 * sw, nr = noise(t, 3) * 0.8 * sw + Math.sin(phase / 2) * 1.2 * stride;
    camPos.set(x + noise(t, 4) * 0.01, (spec.eye ?? 1.62) + bobY + noise(t, 5) * 0.006 * sw, z + jz);
    cam.position.copy(camPos);
    cam.rotation.set(0, 0, 0, 'YXZ');
    cam.rotation.y = -(yaw + ny + jy) * D; cam.rotation.x = (pitch + np - jp) * D; cam.rotation.z = nr * D * 0.6;
    cam.fov = spec.fov ?? 100;
    // cine: [[t, x, y, z, yaw, pitch, fov, mix]] a camera outside your head; mix 1 = there, 0 = your eyes
    const ci = kf(spec.cine, t, null), mix = ci ? ci[6] : 0;
    if (mix > 0) { const L = (a, b) => a + (b - a) * mix;
      cam.position.set(L(camPos.x, ci[0]), L(camPos.y, ci[1] + noise(t, 5) * 0.008), L(camPos.z, ci[2])); camPos.copy(cam.position);
      cam.rotation.y = -(L(yaw, ci[3]) + ny * 0.5) * D; cam.rotation.x = (L(pitch, ci[4]) + np * 0.5) * D; cam.fov = L(cam.fov, ci[5]); }
    A.right.visible = mix < 0.05; cam.updateProjectionMatrix();

    // ---- your hands: flashlight held forward-right, lags the view a touch and bobs with the steps; the left hand per spec
    const lag = (k) => noise(t - 0.15, k) * 0.012 * sw;
    A.right.position.set(0.16 + lag(6), -0.2 + lag(7) - bobY * 0.3 + Math.sin(phase) * 0.012 * (stride + run), -0.42);
    A.right.rotation.set(-0.07 + lag(8) * 2 + run * 0.25 * Math.sin(phase), -0.1 + lag(9) * 2, 0.1);
    const lh = step(spec.leftHand, t, 'none');
    if (A.led) { const talking = (spec.lines || []).some(l => l.who === 'walkie' && t >= l.t0 - 0.12 && t < l.t1 + 0.1);   // the walkie lights up and lifts when it speaks
      A.led.scale.setScalar(talking ? 1.8 + 0.8 * Math.sin(t * 30) : 1); if (talking) { A.right.position.x -= 0.045; A.right.position.y += 0.035; } }
    A.left.visible = lh !== 'none'; A.her.visible = lh === 'held';
    if (lh === 'held') {   // her hand in yours, low on the left, tugged with each running step
      A.left.position.set(-0.2, -0.27 + Math.sin(phase) * 0.02, -0.46); A.left.rotation.set(0.25 + Math.sin(phase) * 0.06, -0.3, -0.25);
      A.L.fingers.forEach(f => { f.scale.set(1, 1, 0.7); f.rotation.set(Math.PI / 2, 0, 0); });
    } else if (lh === 'empty') {   // brought up in front of you, palm up, open: nothing in it
      const k = smooth((t - (spec.leftHand.find(k => k[1] === 'empty')?.[0] ?? t)) / 0.35);
      A.left.position.set(-0.08, -0.45 + 0.27 * k + Math.sin(phase) * 0.012, -0.4); A.left.rotation.set(0.35, 0.12, Math.PI * k);
      A.L.fingers.forEach((f, i) => { f.scale.set(1, 1, 1.25); f.rotation.set(Math.PI / 2, 0, (i - 1.5) * 0.22); });
    }
    beam.intensity = spec.prop !== 'walkie' && step(spec.beam, t, 1) ? (spec.beamPower ?? 14) : 0;
    set.update?.(t); A.lens.visible = beam.intensity > 0; A.cone.visible = beam.intensity > 0; glow.intensity = beam.intensity ? 0.25 : 0;

    // ---- the lamps: the story's power level, and one sconce that never quite stops stuttering
    const power = glide(spec.lamps, t, 1, 0.25);
    lampL.forEach(([l, full], i) => {
      const idle = i === 1 && Math.sin(t * 2.1) > 0.82 && Math.sin(t * 37) > 0 ? 0.25 : 1;   // a short buzzing dip every few seconds
      l.intensity = full * power * idle; const sh = set.shades[i - (spec.endLight !== false ? 1 : 0)];
      if (sh) sh.material.emissiveIntensity = power * idle;
    });
    amb.intensity = (spec.ambient ?? 0.9) * (0.22 + 0.78 * power); moon.intensity = 0.55 * (0.35 + 0.65 * power);   // the room's fill dies with its lamps: then only your beam and the night windows

    // ---- the cast
    const line = speaking(t);
    for (const [who, c] of Object.entries(C).sort((a, b) => (spec.cast[b[0]].kind === 'monster') - (spec.cast[a[0]].kind === 'monster'))) {
      const i = info[who];
      c.root.visible = !!step(i.hide ? i.hide.map(([a, v]) => [a, 1 - v]) : null, t, 1);
      let { p, moving } = posAt(who, t);
      const grab = (spec.grabs || []).filter(g => g.who === who && t >= g.t && !(t >= g.until)).pop();   // until: pulled free
      if (grab) {   // held by the shoulder: she stays just in front of him, a little to his left, and moves with him
        const q = posAt(grab.by, t).p, ry = C[grab.by].root.rotation.y;
        p = [q[0] + Math.sin(ry) * 0.35 - Math.cos(ry) * 0.55, q[1] + Math.cos(ry) * 0.35 + Math.sin(ry) * 0.55]; moving = posAt(grab.by, t).moving;
        if (moving) moving = { ...moving, facing: 'cam' };
      }
      c.root.position.set(p[0], (spec.stage || {})[who]?.y ?? 0, p[1]);
      const toCam = Math.atan2(camPos.x - p[0], camPos.z - p[1]);
      let ry = i.face ?? toCam;
      if (moving && !moving.facing) ry = Math.atan2(moving.to[0] - p[0], moving.to[1] - p[1]) || ry;
      if (moving?.facing === 'cam') ry = toCam;
      const fk = (spec.faces || []).filter(f => f.who === who && t >= f.t).pop(); if (fk) ry = fk.face === 'cam' ? toCam : fk.face;
      c.root.rotation.y = ry;
      pose(c, 'stand'); c.root.updateMatrixWorld(true);
      // lip sync: the mouth opens only inside the speaker's spoken words, by the loudness of the voice; round words narrow it
      let talk = 0, round = false;
      if (line && line.who === who) {   // the mouth follows the voice itself (its loudness this frame); the word only shapes it
        const e = env(t); talk = e < 0.08 ? 0 : e;
        const w = (line.words || []).find(w => t >= w.t0 && t < w.t1);
        round = !!w && /^[^aei]*[ouw][^aei]*$/i.test(w.w.replace(/[^a-z]/gi, ''));
      }
      const fear = c === C.monster ? 0 : (spec.fear?.[who] ?? 0.8);
      act(c, t, { look: camPos.clone(), talk, fear, blinkSeed: i.seed, walkPhase: moving && !moving.jumps ? t * (moving.run ? 14 : 8) : null });
      if (spec.cast[who].sit) { c.legs.forEach(l => { l.hip.rotation.x = -1.45; l.knee.rotation.x = 1.45; l.foot.rotation.x = 0; });
        c.arms.forEach(a => { a.shoulder.rotation.x = spec.cast[who].sit === 'wheel' ? -0.95 : -0.35; a.elbow.rotation.x = -0.75; });
        const tn = kf(spec.turn?.[who], t, [0, 0]); c.spine.rotation.y = tn[0]; c.neck.rotation.y = tn[1]; c.headG.rotation.y = 0; }
      const lean = kf(spec.lean?.[who], t, null); if (lean) { c.spine.rotation.x = lean[0]; c.neck.rotation.x = -lean[0] * 0.6; }
      if (spec.cast[who].bag) { const b = c.arms[1]; b.shoulder.rotation.x = -0.45; b.elbow.rotation.x = -1.5; }
      if (spec.cast[who].walkie) { c.arms[0].shoulder.rotation.x = -0.45; c.arms[0].elbow.rotation.x = -1.5; }
      const arm = c.arms[0]; arm.shoulder.rotation.y = 0; arm.shoulder.scale.setScalar(1);
      const tap = spec.tap?.who === who ? spec.tap : null;   // knuckles on the glass: aimed so the hand is ON the pane on each tap time
      if (tap) {
        const T = tap.at, up = smooth((t - T[0] + 0.45) / 0.3) * (1 - smooth((t - T[T.length - 1] - 0.3) / 0.4));
        if (up > 0) {
          let pull = 1; for (const x of T) { const d = t - x; pull = Math.min(pull, d >= -0.001 && d < 0.085 ? 0 : d < 0 ? Math.min(1, -d / 0.14) : Math.min(1, (d - 0.085) / 0.12)); }
          const rest = arm.shoulder.quaternion.clone(); arm.elbow.rotation.x = -0.5 * up + arm.elbow.rotation.x * (1 - up);
          c.root.updateMatrixWorld(true);
          const S = arm.shoulder.getWorldPosition(new THREE.Vector3()), H = arm.hand.getWorldPosition(new THREE.Vector3());
          const P = new THREE.Vector3(tap.point[0] - 0.13 * pull, tap.point[1], tap.point[2]);
          const q = arm.shoulder.parent.getWorldQuaternion(new THREE.Quaternion()).invert();
          const aim = new THREE.Quaternion().setFromUnitVectors(H.clone().sub(S).applyQuaternion(q).normalize(), P.clone().sub(S).applyQuaternion(q).normalize()).multiply(rest);
          arm.shoulder.quaternion.copy(rest).slerp(aim, up);
          arm.shoulder.scale.setScalar(1 + (Math.min(1.45, Math.max(0.75, P.distanceTo(S) / H.distanceTo(S))) - 1) * up);
          c.root.updateMatrixWorld(true);
          if (spec.debugTap && T.some(x => Math.abs(t - x) < 0.02)) console.log('tap', t, arm.hand.getWorldPosition(new THREE.Vector3()).toArray().map(v => v.toFixed(3)).join());
        }
      }
      if (c.smile) { const v = kf(spec.smile?.[who], t, [0])[0]; c.smile.visible = v > 0.03 && talk < 0.08; c.mouth.visible = !c.smile.visible; c.smile.scale.set(1.0 + 0.35 * v, 0.2 + 0.75 * v, 1); }
      if (who in (spec.reach || {}) && t >= spec.reach[who]) { const a = c.arms[0]; a.shoulder.rotation.x = -1.3; a.elbow.rotation.x = -0.2; }
      if (spec.cast[who].kind === 'monster') {   // fixed grin, stiff jerky stride
        c.mouth.scale.set(1.6, 0.15 + talk * 0.7, 0.5);
        for (const b of c.brows) { b.b.rotation.z = Math.PI / 2 + b.s * 0.45; b.b.position.y = 0.1; }   // angry
        for (const e of c.eyes) { e.pupil.scale.setScalar(0.45); e.lid.visible = false; }   // no lids: the hollows never blink
        const tw = Math.floor(t / 0.7), r = Math.sin(tw * 12.9898) * 43758.5453 % 1;   // the head snaps to a new tilt now and then, wrong-angled
        c.headG.rotation.z = (Math.abs(r) > 0.55 ? Math.sign(r) * 0.38 : 0.12) + Math.sin(t * 40) * 0.01;
        if (c.body === 'hunched') { c.spine.rotation.x = 0.55; c.neck.rotation.x = -0.5; }   // bent over, face still up at you
        if (c.gape) c.gape.scale.y = 1.6 + talk * 0.5;
        const held = (spec.grabs || []).find(g => g.by === who && t >= g.t && !(t >= g.until));
        if (held) { const a = c.arms[0]; a.shoulder.rotation.x = -0.6; a.shoulder.rotation.z = -0.4; a.elbow.rotation.x = -0.25; }   // hand on her shoulder
      } else if (round) c.mouth.scale.x *= 0.6;
    }

    let flash = 0, red = 0;
    for (const e of spec.fx || []) {
      const k = (t - e.t) / (e.dur || 0.4); if (k < 0 || (k > 1 && e.type !== 'black')) continue;
      if (e.type === 'black') { flash = Math.min(flash, -1.2 * Math.min(1, k * 3)); continue; }   // fade to black and stay
      if (e.type === 'flash') flash = Math.max(flash, (1 - k) * 0.6); else red = Math.max(red, Math.sin(k * Math.PI) * 0.7);
    }
    return { flash, red };
  }
  // thumbnail finder: where the monster's face sits on screen at time t (NDC x,y; d = metres), or null if it's not in view
  function probe(t) {
    const fx = update(t); cam.updateMatrixWorld(true);
    const m = Object.entries(C).find(([w]) => spec.cast[w].kind === 'monster'); if (!m || !m[1].root.visible) return null;
    const head = m[1].headG, p = head.getWorldPosition(new THREE.Vector3()), d = p.distanceTo(cam.position);
    const n = p.clone().project(cam); if (n.z > 1 || Math.abs(n.x) > 0.85 || n.y < -0.3 || n.y > 0.85) return null;
    const fwd = new THREE.Vector3(0, 0, 1).applyQuaternion(head.getWorldQuaternion(new THREE.Quaternion()));   // does the face point at us?
    const face = fwd.dot(cam.position.clone().sub(p).normalize());
    return { x: n.x, y: n.y, d, face, flash: fx.flash, red: fx.red };
  }
  return { scene, cam, update, probe };
}
