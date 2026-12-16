// Hollow Floor blocky 3D library. Every story is a JSON scene assembled from these pieces.
// Everything is a pure function of time t, so any frame renders identically in any order (crash-safe, parallelizable).
import * as THREE from 'three';

// ---------- helpers ----------
const lerp = (a, b, k) => a + (b - a) * k;
const ease = k => k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
const clamp01 = k => Math.max(0, Math.min(1, k));
// deterministic noise: same t -> same value
const hash = n => { const s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };
const noise = t => { const i = Math.floor(t), f = t - i; return lerp(hash(i), hash(i + 1), f * f * (3 - 2 * f)); };

// keyframes: [[t, v1, v2, ...], ...] -> interpolated [v1, v2, ...]
export function kf(frames, t, smooth = true) {
  if (!frames || !frames.length) return null;
  if (t <= frames[0][0]) return frames[0].slice(1);
  for (let i = 1; i < frames.length; i++) {
    if (t <= frames[i][0]) {
      const [a, b] = [frames[i - 1], frames[i]];
      let k = (t - a[0]) / (b[0] - a[0]);
      if (smooth) k = ease(k);
      return a.slice(1).map((v, j) => lerp(v, b[j + 1], k));
    }
  }
  return frames[frames.length - 1].slice(1);
}

// faint grime/wear on every surface so blocks read as worn materials, not flat plastic (fixed seed: identical every render)
let dotTex = null;
const dot = () => dotTex || (dotTex = (() => {  // soft round sprite (dust, eye halos)
  const c = Object.assign(document.createElement('canvas'), { width: 32, height: 32 }), g = c.getContext('2d'), r = g.createRadialGradient(16, 16, 0, 16, 16, 16);
  r.addColorStop(0, 'rgba(255,255,255,1)'); r.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = r; g.fillRect(0, 0, 32, 32);
  return new THREE.CanvasTexture(c);
})());
let grime = null;
function grimeMap() {
  if (grime || typeof document === 'undefined') return grime;
  const S = 128, c = Object.assign(document.createElement('canvas'), { width: S, height: S }), g = c.getContext('2d'), img = g.createImageData(S, S);
  for (let i = 0; i < S * S; i++) {
    const x = i % S, y = (i / S) | 0, v = 228 + 27 * (0.55 * noise(x / 9 + hash(y * 0.37) * 0.3 + y / 11 * 7.1) + 0.45 * hash(i * 0.618)) - (x < 2 || y < 2 ? 40 : 0);
    img.data.set([v, v, v * 0.98, 255], i * 4);
  }
  g.putImageData(img, 0, 0);
  grime = new THREE.CanvasTexture(c); grime.colorSpace = THREE.SRGBColorSpace;
  return grime;
}
const mats = new Map();
// spec.look = 'flat': minimal 2D cartoon look (flat navy colours with soft light glows, no grime, white stick-figure people)
let FLAT = false;
const NIGHT = new THREE.Color('#1a2140');
function mat(color, opts = {}) {
  const key = (FLAT ? 'flat' : '') + color + JSON.stringify(opts);
  const { roughness, metalness, ...rest } = opts;
  // flat: every set colour is pulled toward one navy night palette (the reference reels never go pale or washed out)
  const night = () => new THREE.Color(color).lerp(NIGHT, 0.5);
  if (!mats.has(key)) mats.set(key, FLAT ? new THREE.MeshLambertMaterial({ color: night(), emissive: night().multiplyScalar(0.45), ...rest })  // a little self-light: flat shapes, never black blobs
    : new THREE.MeshStandardMaterial({ color, roughness: 0.9, metalness: 0, flatShading: true, map: grimeMap(), ...opts }));
  return mats.get(key);
}
function box(w, h, d, color, opts) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), typeof color === 'string' ? mat(color, opts) : color);
  m.castShadow = m.receiveShadow = true;
  return m;
}
const at = (obj, x, y, z) => (obj.position.set(x, y, z), obj);

// ---------- characters ----------
// One signature color per character (torso). kind: 'person' | 'shadow' (black silhouette, glowing eyes).
export function character({ color = '#3b82f6', skin = '#d8b48c', pants = '#2b2b33', kind = 'person', eyeColor = '#ff2020', scale = 1 } = {}) {
  const g = new THREE.Group();
  const shadow = kind === 'shadow';
  // shadow figures are unlit pure black so they always read as a silhouette, even under red light
  const black = new THREE.MeshBasicMaterial({ color: '#020203' });
  const body = shadow ? black : color, sk = shadow ? black : skin, pa = shadow ? black : pants;
  const limb = (w, h, col, px, py) => { const p = at(new THREE.Group(), px, py, 0); p.add(at(box(w, h, w, col), 0, -h / 2, 0)); g.add(p); return p; };
  const legs = [limb(0.22, 0.8, pa, -0.13, 0.8), limb(0.22, 0.8, pa, 0.13, 0.8)];
  g.add(at(box(0.6, 0.75, 0.32, body), 0, 1.18, 0));
  const arms = [limb(0.18, 0.7, body, -0.4, 1.52), limb(0.18, 0.7, body, 0.4, 1.52)];
  const head = at(new THREE.Group(), 0, 1.6, 0);
  head.add(at(box(0.5, 0.5, 0.5, sk), 0, 0.25, 0));
  const eyeMat = shadow ? new THREE.MeshBasicMaterial({ color: eyeColor, toneMapped: false }) : mat('#111');
  const eyes = [-0.11, 0.11].map(x => { const e = at(box(shadow ? 0.1 : 0.08, shadow ? 0.06 : 0.08, 0.02, eyeMat), x, 0.3, 0.26); e.castShadow = false; head.add(e); return e; });
  if (shadow) { // faint red glow around the eyes so the silhouette's edges read in the dark
    const glow = new THREE.PointLight(eyeColor, 0.8, 1.6, 2); glow.position.set(0, 0.3, 0.45); head.add(glow);
    if (typeof document !== 'undefined') {  // soft red halo in front of the eyes (bloom alone would wash pure red out to orange)
      const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: dot(), color: eyeColor, transparent: true, opacity: 0.55, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false }));
      halo.scale.set(0.55, 0.28, 1); halo.position.set(0, 0.3, 0.3); head.add(halo);
    }
  }
  const mouth = at(box(0.18, 0.04, 0.02, '#3a1f1f'), 0, 0.14, 0.26);
  if (!shadow) head.add(mouth);
  g.add(head);
  g.scale.setScalar(scale);
  return { group: g, legs, arms, head, eyes, mouth, shadow };
}

// Flat look: a white stick figure (round head, dot eyes, thin limbs) with a thin ink outline and one signature colour (cap or hair + scarf).
// Same joints as character(), so every pose and walk works unchanged. Shadow figures are black sticks with glowing eyes.
export function stick({ color = '#3b82f6', kind = 'person', eyeColor = '#ff2020', scale, hair, grin = true } = {}) {
  const g = new THREE.Group(), shadow = kind === 'shadow';
  scale ??= shadow ? 1.3 : 1;  // the monster towers over people unless the story sizes it
  const fill = new THREE.MeshBasicMaterial({ color: shadow ? '#04050a' : '#eef1f7' });
  const ink = new THREE.MeshBasicMaterial({ color: shadow ? '#000' : '#151a2b', side: THREE.BackSide });
  const tone = (c) => new THREE.MeshBasicMaterial({ color: c });
  const capsule = (r, len, m = fill) => { const o = new THREE.Group(); o.add(new THREE.Mesh(new THREE.CapsuleGeometry(r, len, 4, 10), m), new THREE.Mesh(new THREE.CapsuleGeometry(r + 0.016, len, 4, 10), ink)); return o; };
  const ball = (r, m = fill, seg = 24) => { const o = new THREE.Group(); o.add(new THREE.Mesh(new THREE.SphereGeometry(r, seg, seg / 2), m), new THREE.Mesh(new THREE.SphereGeometry(r + 0.014, seg, seg / 2), ink)); return o; };
  const limb = (r, len, px, py) => { const p = at(new THREE.Group(), px, py, 0); p.add(at(capsule(r, len), 0, -len / 2, 0)); g.add(p); return p; };
  const legs = [limb(0.032, 0.4, -0.05, 0.86), limb(0.032, 0.4, 0.05, 0.86)];
  const shins = legs.map(l => { const k = at(new THREE.Group(), 0, -0.42, 0); k.add(at(capsule(0.032, 0.4), 0, -0.2, 0)); l.add(k); return k; });  // knees, so sitting bends
  g.add(at(capsule(0.04, 0.5), 0, 1.15, 0));
  const arms = shadow ? [limb(0.024, 0.95, -0.06, 1.36), limb(0.024, 0.95, 0.06, 1.36)]  // monster: arms hang past the knees
    : [limb(0.028, 0.6, -0.06, 1.36), limb(0.028, 0.6, 0.06, 1.36)];
  const head = at(new THREE.Group(), 0, 1.66, 0), R = 0.2;  // head centred where the camera director aims face shots
  head.add(ball(R));
  const dark = tone(shadow ? eyeColor : '#141826');
  const eyes = [-0.075, 0.075].map(x => at(new THREE.Mesh(new THREE.SphereGeometry(shadow ? 0.03 : 0.024, 10, 6), dark), x, 0.03, R - 0.012));
  head.add(...eyes);
  if (shadow) {
    head.scale.set(0.92, 1.22, 0.92);  // a long, oval head
    eyes.forEach(e => e.scale.setScalar(1.4));
    const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: dot(), color: eyeColor, transparent: true, opacity: 0.7, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false }));
    halo.scale.set(0.55, 0.26, 1); halo.position.set(0, 0.03, R + 0.05); head.add(halo);
    if (grin) {  // a thin, too-wide white smile
      const smile = new THREE.Mesh(new THREE.TorusGeometry(0.11, 0.011, 6, 24, Math.PI * 0.8), new THREE.MeshBasicMaterial({ color: '#f4f1e8' }));
      smile.rotation.z = Math.PI * 1.1; smile.position.set(0, -0.02, R - 0.025); head.add(smile);
    }
  }
  const mouth = at(new THREE.Mesh(new THREE.BoxGeometry(0.07, 0.014, 0.01), dark), 0, -0.075, R - 0.01);
  if (!shadow) {
    head.add(mouth);
    // signature colour: a cap for some, hair + scarf for others (picked from the colour so a character always looks the same)
    const long = hair ?? (parseInt(color.replace('#', ''), 16) % 2 === 1);
    if (long) {
      const h = new THREE.Mesh(new THREE.SphereGeometry(R + 0.025, 24, 12, 0, Math.PI * 2, 0, Math.PI * 0.62), tone(new THREE.Color(color).multiplyScalar(0.5)));
      h.rotation.x = -1.0; head.add(h);  // tipped back: hair frames the face from above and behind
      const scarf = at(new THREE.Mesh(new THREE.TorusGeometry(0.07, 0.03, 6, 14), tone(color)), 0, 1.42, 0); scarf.rotation.x = Math.PI / 2; g.add(scarf);
    } else {
      const cap = new THREE.Mesh(new THREE.SphereGeometry(R + 0.02, 24, 12, 0, Math.PI * 2, 0, Math.PI * 0.45), tone(color));
      cap.rotation.x = -0.25; head.add(cap);
      head.add(at(new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.16, 0.02, 16, 1, false, -Math.PI / 2, Math.PI), tone(color)), 0, 0.08, 0.13));
    }
  }
  g.add(head);
  g.scale.setScalar(scale);
  return { group: g, legs, arms, head, eyes, mouth, shadow, shins, flat: true };
}

// spec: { path: [[t,x,z],...], face: [[t,deg],...], pose: [[t,'idle'|'walk'|'panic'|'still'|'point'|'sit'],...], look: [[t,yawDeg,pitchDeg]], visible: [[t,0|1]] }
function animateCharacter(c, spec, t) {
  const p = kf(spec.path, t, false) || [0, 0];
  const pPrev = kf(spec.path, t - 0.05, false) || p;
  const speed = Math.hypot(p[0] - pPrev[0], p[1] - pPrev[1]) / 0.05;
  c.group.position.set(p[0], spec.y || 0, p[1]);
  const face = spec.face && t >= spec.face[0][0] ? kf(spec.face, t) : null;  // before the first key: face the walking direction
  // facing: explicit keyframe, else direction of the last path segment that moved (pure function of t)
  let yaw = 0;
  for (let i = 1; i < (spec.path || []).length && spec.path[i - 1][0] < t; i++) {
    const [a, b] = [spec.path[i - 1], spec.path[i]];
    if (a[1] !== b[1] || a[2] !== b[2]) yaw = Math.atan2(b[1] - a[1], b[2] - a[2]);
  }
  c.group.rotation.y = face ? THREE.MathUtils.degToRad(face[0]) : yaw;
  if (c.flat) {  // a flat drawing shows faces: a back-facing turn is mirrored to the front (180 -> 0, 135 -> 45; profiles stay)
    const r = Math.atan2(Math.sin(c.group.rotation.y), Math.cos(c.group.rotation.y));
    if (Math.abs(r) > Math.PI / 2) c.group.rotation.y = Math.sign(r) * (Math.PI - Math.abs(r));
  }
  const pose = step(spec.pose, t) || (speed > 0.05 ? 'walk' : 'idle');
  const sw = pose === 'walk' ? Math.sin(t * 9) * 0.6 : 0;
  c.legs[0].rotation.x = sw; c.legs[1].rotation.x = -sw;
  c.arms[0].rotation.x = -sw; c.arms[1].rotation.x = sw;
  c.arms[0].rotation.z = c.arms[1].rotation.z = 0;
  if (pose === 'panic') { c.arms[0].rotation.x = c.arms[1].rotation.x = -2.6 + Math.sin(t * 30) * 0.15; c.group.position.x += Math.sin(t * 45) * 0.02; }
  if (pose === 'point') c.arms[1].rotation.x = -1.5;
  if (pose === 'sit') { c.legs[0].rotation.x = c.legs[1].rotation.x = -1.57; c.arms[0].rotation.x = c.arms[1].rotation.x = -0.35; c.group.position.y -= 0.32; }  // hips at couch-seat height
  if (pose === 'idle') c.group.position.y += Math.sin(t * 2) * 0.01;
  if (c.shins) c.shins.forEach((k, i) => { k.rotation.x = pose === 'sit' ? 1.57 : pose === 'walk' ? Math.max(0, (i ? -sw : sw)) * 0.9 : 0; });
  const look = kf(spec.look, t);
  c.head.rotation.set(look ? THREE.MathUtils.degToRad(look[1] || 0) : 0, look ? THREE.MathUtils.degToRad(look[0]) : 0, 0);
  const vis = step(spec.visible, t);
  c.group.visible = vis === null ? true : !!vis;
}
// step keyframes: value holds until the next key
function step(frames, t) { let v = null; for (const f of frames || []) if (t >= f[0]) v = f[1]; return v; }

// ---------- rooms ----------
// A closed box room. Walls face inward; the camera can sit inside. Tiled floor gives depth cues.
// holes: [{wall: 'back'|'left'|'right', at: offset along the wall from its center, w: 1.1, h: 2.3}] = doorways
export function room({ w = 6, d = 8, h = 3, wall = '#2b2b36', floor = ['#3a3530', '#332e2a'], ceiling = '#1c1c22', openFront = true, holes = [], walls = true } = {}) {
  const g = new THREE.Group();
  const nx = Math.ceil(w), nz = Math.ceil(d), tx = w / nx, tz = d / nz;  // tiles fit the room exactly (no overlap into neighbours)
  for (let x = 0; x < nx; x++) for (let z = 0; z < nz; z++)
    g.add(at(box(tx, 0.1, tz, floor[(x + z) % 2]), (x + 0.5) * tx - w / 2, -0.05, (z + 0.5) * tz - d / 2));
  if (!walls) return g;  // outdoor ground (street, yard): floor only
  g.add(at(box(w, 0.1, d, ceiling), 0, h + 0.05, 0));
  // a wall of length L along one axis, with optional doorways cut out
  const wallAlong = (L, place, cuts) => {
    let a = -L / 2;
    for (const c of [...cuts].sort((p, q) => p.at - q.at)) {
      const hw = (c.w ?? 1.1) / 2, hh = c.h ?? 2.3;
      if (c.at - hw > a) place(a, c.at - hw, 0, h);
      place(c.at - hw, c.at + hw, hh, h);  // lintel above the doorway
      a = c.at + hw;
    }
    if (a < L / 2) place(a, L / 2, 0, h);
  };
  const cut = side => holes.filter(o => o.wall === side);
  wallAlong(w, (a, b, y0, y1) => g.add(at(box(b - a, y1 - y0, 0.1, wall), (a + b) / 2, (y0 + y1) / 2, -d / 2)), cut('back'));
  wallAlong(d, (a, b, y0, y1) => g.add(at(box(0.1, y1 - y0, b - a, wall), -w / 2, (y0 + y1) / 2, (a + b) / 2)), cut('left'));
  wallAlong(d, (a, b, y0, y1) => g.add(at(box(0.1, y1 - y0, b - a, wall), w / 2, (y0 + y1) / 2, (a + b) / 2)), cut('right'));
  if (!openFront) g.add(at(box(w, h, 0.1, wall), 0, h / 2, d / 2));
  // baseboard trim: cheap detail that makes the blocks read as a real room
  g.add(at(box(w, 0.15, 0.12, '#15151b'), 0, 0.075, -d / 2 + 0.06));
  return g;
}

// ---------- props ----------
// Each returns { group, update?(t, spec) }. Positions/rotations come from the scene spec.
export const props = {
  door({ color = '#5a3d2b', frame = '#2a1d14', void: dark = true } = {}) {  // void=false when a real room is modeled behind it
    const g = new THREE.Group();
    g.add(at(box(0.12, 2.3, 0.2, frame), -0.56, 1.15, 0), at(box(0.12, 2.3, 0.2, frame), 0.56, 1.15, 0), at(box(1.24, 0.12, 0.2, frame), 0, 2.3, 0));
    if (dark) g.add(at(box(1.0, 2.2, 0.02, '#000'), 0, 1.1, -0.06)); // darkness behind the door
    const hinge = at(new THREE.Group(), -0.5, 0, 0);
    hinge.add(at(box(1.0, 2.2, 0.08, color), 0.5, 1.1, 0), at(box(0.08, 0.08, 0.12, '#c9a227', { metalness: 0.6 }), 0.88, 1.05, 0.05));
    g.add(hinge);
    return { group: g, update: (t, s) => { const o = kf(s.open, t); hinge.rotation.y = o ? -THREE.MathUtils.degToRad(o[0]) : 0; } };
  },
  // elevator doors: two panels that slide apart; open: [[t, 0..1], ...]. Panels sit just behind the wall so they vanish into it.
  liftdoor({ color = '#a9b0b8', frame = '#4a4f56' } = {}) {
    const g = new THREE.Group();
    g.add(at(box(0.1, 2.3, 0.16, frame), -0.62, 1.15, 0), at(box(0.1, 2.3, 0.16, frame), 0.62, 1.15, 0), at(box(1.34, 0.1, 0.16, frame), 0, 2.3, 0));
    const metal = { metalness: 0.5 };
    const l = at(box(0.58, 2.22, 0.05, color, metal), -0.29, 1.11, -0.1), r = at(box(0.58, 2.22, 0.05, color, metal), 0.29, 1.11, -0.1);
    g.add(l, r);
    return { group: g, update: (t, s) => { const o = (kf(s.open, t) || [0])[0]; l.position.x = -0.29 - o * 0.6; r.position.x = 0.29 + o * 0.6; } };
  },
  // an invisible light source (a TV screen's spill, a phone in the dark): flicker/off/red events work on it like a bulb
  glow({ color = '#8fb4ff' } = {}) { return { group: new THREE.Group(), light: { y: 0, color }, glass: null }; },
  bulb({ color = '#ffd9a0' } = {}) {
    const g = new THREE.Group();
    g.add(at(box(0.04, 0.4, 0.04, '#111'), 0, -0.2, 0));
    const glass = at(box(0.16, 0.2, 0.16, new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 2 })), 0, -0.5, 0);
    glass.castShadow = false; g.add(glass);
    return { group: g, light: { y: -0.6, color }, glass };
  },
  window({ w = 1.4, h = 1.2, glow = '#4a6fa5' } = {}) {
    const g = new THREE.Group();
    const pane = at(box(w, h, 0.04, mat(glow, { emissive: glow, emissiveIntensity: 0.6 })), 0, 0, 0);
    pane.castShadow = false;
    g.add(pane, at(box(w + 0.16, 0.08, 0.1, '#222'), 0, h / 2, 0), at(box(w + 0.16, 0.08, 0.1, '#222'), 0, -h / 2, 0),
      at(box(0.08, h, 0.1, '#222'), 0, 0, 0), at(box(w, 0.06, 0.1, '#222'), 0, 0, 0));
    return { group: g, pane };
  },
  bed({ sheet = '#6b7a8f' } = {}) {
    const g = new THREE.Group();
    g.add(at(box(1.4, 0.4, 2.1, '#3b2a20'), 0, 0.2, 0), at(box(1.3, 0.2, 2.0, sheet), 0, 0.5, 0), at(box(0.9, 0.15, 0.4, '#ddd'), 0, 0.66, -0.75), at(box(1.4, 0.9, 0.1, '#3b2a20'), 0, 0.45, -1.05));
    return { group: g };
  },
  table({ color = '#4a3526' } = {}) {
    const g = new THREE.Group();
    g.add(at(box(1.4, 0.08, 0.8, color), 0, 0.76, 0));
    for (const [x, z] of [[-0.62, -0.32], [0.62, -0.32], [-0.62, 0.32], [0.62, 0.32]]) g.add(at(box(0.08, 0.76, 0.08, color), x, 0.38, z));
    return { group: g };
  },
  chair({ color = '#4a3526' } = {}) {
    const g = new THREE.Group();
    g.add(at(box(0.5, 0.06, 0.5, color), 0, 0.45, 0), at(box(0.5, 0.55, 0.06, color), 0, 0.75, -0.22));
    for (const [x, z] of [[-0.2, -0.2], [0.2, -0.2], [-0.2, 0.2], [0.2, 0.2]]) g.add(at(box(0.05, 0.45, 0.05, color), x, 0.225, z));
    return { group: g };
  },
  tv({ glow = '#9fc4ff' } = {}) {
    const g = new THREE.Group();
    const screen = at(box(1.0, 0.6, 0.02, mat(glow, { emissive: glow, emissiveIntensity: 1.2 })), 0, 0, 0.06);
    screen.castShadow = false;
    g.add(at(box(1.1, 0.7, 0.1, '#111'), 0, 0, 0), screen);
    return { group: g, screen };
  },
  phone({ glow = '#cfe3ff' } = {}) {
    const g = new THREE.Group();
    const screen = at(box(0.14, 0.26, 0.01, mat(glow, { emissive: glow, emissiveIntensity: 1.5 })), 0, 0, 0.012);
    g.add(at(box(0.16, 0.3, 0.02, '#111'), 0, 0, 0), screen);
    return { group: g, screen };
  },
  crate({ color = '#5b4632', size = 0.6 } = {}) { return { group: at(new THREE.Group().add(at(box(size, size, size, color), 0, 0, 0)), 0, size / 2, 0) }; },
  shelf({ color = '#3b2a20' } = {}) {
    const g = new THREE.Group();
    g.add(at(box(0.08, 2, 0.4, color), -0.6, 1, 0), at(box(0.08, 2, 0.4, color), 0.6, 1, 0));
    for (const y of [0.1, 0.7, 1.3, 1.9]) g.add(at(box(1.2, 0.06, 0.4, color), 0, y, 0));
    return { group: g };
  },
  couch({ color = '#5b3a4a' } = {}) {
    const g = new THREE.Group();
    g.add(at(box(2.0, 0.45, 0.9, color), 0, 0.22, 0), at(box(2.0, 0.6, 0.22, color), 0, 0.75, -0.34),
      at(box(0.22, 0.35, 0.9, color), -0.95, 0.55, 0), at(box(0.22, 0.35, 0.9, color), 0.95, 0.55, 0),
      at(box(0.85, 0.12, 0.65, '#6e4a5c'), -0.45, 0.5, 0.05), at(box(0.85, 0.12, 0.65, '#6e4a5c'), 0.45, 0.5, 0.05));
    return { group: g };
  },
  lamp({ color = '#ffcf8a' } = {}) {
    const g = new THREE.Group();
    g.add(at(box(0.3, 0.05, 0.3, '#222'), 0, 0.025, 0), at(box(0.05, 1.4, 0.05, '#222'), 0, 0.7, 0));
    const glass = at(box(0.4, 0.3, 0.4, new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 1.2 })), 0, 1.5, 0);
    glass.castShadow = false; g.add(glass);
    return { group: g, light: { y: 1.4, color }, glass };
  },
  // a folded note: slides under doors via the generic "path" keyframes
  note() {
    const g = new THREE.Group();
    const paper = at(box(0.22, 0.01, 0.15, new THREE.MeshStandardMaterial({ color: '#f2efe6', emissive: '#f2efe6', emissiveIntensity: 0.25 })), 0, 0.01, 0);
    g.add(paper, at(box(0.14, 0.012, 0.012, '#333'), 0, 0.012, -0.02), at(box(0.1, 0.012, 0.012, '#333'), -0.02, 0.012, 0.02));
    return { group: g };
  },
  fridge({ color = '#c9ccd1' } = {}) {
    const g = new THREE.Group();
    g.add(at(box(0.8, 1.8, 0.7, color), 0, 0.9, 0), at(box(0.04, 0.4, 0.05, '#555'), 0.32, 1.2, 0.37));
    return { group: g };
  },
  plank({ color = '#8a6a44', len = 1.3, flat = false } = {}) {  // a board nailed across a door; flat=true lies on the floor (a crack)
    const g = new THREE.Group();
    if (flat) { g.add(at(box(len, 0.012, 0.09, color), 0, 0.006, 0)); return { group: g }; }
    g.add(at(box(len, 0.16, 0.04, color), 0, 0, 0));
    for (const x of [-len / 2 + 0.08, len / 2 - 0.08]) g.add(at(box(0.03, 0.03, 0.05, '#bbb', { metalness: 0.6 }), x, 0, 0.02));
    return { group: g };
  },
  coin() {
    const g = new THREE.Group();
    g.add(at(box(0.07, 0.015, 0.07, '#d4af37', { metalness: 0.7, roughness: 0.3 }), 0, 0.008, 0));
    return { group: g };
  },
  bottle({ color = '#5aa9e6' } = {}) {
    const g = new THREE.Group();
    g.add(at(box(0.08, 0.22, 0.08, color, { roughness: 0.2 }), 0, 0.11, 0), at(box(0.04, 0.05, 0.04, '#e8e8e8'), 0, 0.245, 0));
    return { group: g };
  },
  // a desk counter for night-shift scenes (gas station, hotel lobby, security desk)
  dryer({ color = '#d8dade', glow = '#2a3440' } = {}) {  // washer/dryer; "spin": [[t, turns/s]] tumbles the drum bar, 0 = still
    const g = new THREE.Group();
    const door = at(box(0.5, 0.5, 0.03, mat(glow, { emissive: glow, emissiveIntensity: 0.8 })), 0, 0.45, 0.385);
    door.castShadow = false;
    const bar = at(box(0.42, 0.07, 0.02, '#111'), 0, 0.45, 0.405);
    g.add(at(box(0.8, 0.85, 0.75, color), 0, 0.425, 0), at(box(0.62, 0.62, 0.02, '#555'), 0, 0.45, 0.376), door, bar,
      at(box(0.5, 0.06, 0.02, '#333'), 0, 0.8, 0.38));
    return { group: g, update: (t, s) => { const k = kf(s.spin, t, false); bar.rotation.z = k ? t * k[0] * 6.28 : 0; } };
  },
  counter({ color = '#2f3a40', top = '#556066' } = {}) {
    const g = new THREE.Group();
    g.add(at(box(2.4, 1.0, 0.7, color), 0, 0.5, 0), at(box(2.5, 0.06, 0.8, top), 0, 1.03, 0));
    return { group: g };
  },
};

// ---------- lights ----------
// Moody defaults: low ambient, cold moonlight, warm bulbs. Events can flicker, black out, or shift everything to red.
function lightRig(scene, spec) {
  const ambient = new THREE.HemisphereLight(spec.ambientColor ?? '#4a5070', spec.groundColor ?? '#0a0a0f', spec.ambient ?? 0.35);
  const moon = new THREE.DirectionalLight(spec.moonColor ?? '#8aa4ff', spec.moon ?? 0.35);
  moon.position.set(3, 8, 5); moon.castShadow = true; moon.shadow.mapSize.set(1024, 1024);
  Object.assign(moon.shadow.camera, { left: -8, right: 8, top: 8, bottom: -8 });
  scene.add(ambient, moon);
  return { ambient, moon, base: { ambient: ambient.intensity, moon: moon.intensity, ambientColor: ambient.color.clone() } };
}

// events: [{t, type:'red', dur}] [{t, until, type:'flicker', target?}] [{t, until, type:'blackout'}] [{t, type:'flash', color}]
function redAmount(events, t) {
  let r = 0;
  for (const e of events || []) if (e.type === 'red' && t >= e.t) r = Math.max(r, clamp01((t - e.t) / (e.ramp ?? 0.15)) * (e.until && t > e.until ? 0 : 1));
  return r;
}
function lightFactor(events, t, name) {
  let f = 1;
  for (const e of events || []) {
    if (t < e.t || (e.until !== undefined && t > e.until)) continue;
    if (e.type === 'blackout') f = 0.03;
    if (e.type === 'dim') f *= e.level ?? 0.35;  // lights low but the scene still readable
    if (e.type === 'off' && e.target === name) f = 0;  // one named light switched off (motion lights, a dying bulb)
    if (e.type === 'flicker' && (!e.target || e.target === name)) f *= noise(t * 18 + 7) > 0.45 ? 1 : 0.08 + noise(t * 40) * 0.2;
  }
  return f;
}

// ---------- depth helpers: room bounds, light shafts, contact shadows ----------
function roomBoxes(spec) {
  return (spec.rooms || [spec.room || {}]).map(r => {
    const w = r.w ?? 6, d = r.d ?? 8, x = r.pos?.[0] || 0, z = r.pos?.[1] || 0;
    return new THREE.Box3(new THREE.Vector3(x - w / 2, 0.2, z - d / 2), new THREE.Vector3(x + w / 2, (r.h ?? 3) - 0.2, z + d / 2));
  });
}
const roomOf = (boxes, p) => boxes.find(b => b.clone().expandByScalar(0.4).containsPoint(p));
let fadeTex = null;
const fade = () => fadeTex || (fadeTex = (() => {  // bright at the source, gone at the far end
  if (typeof document === 'undefined') return null;
  const c = document.createElement('canvas'); c.width = 4; c.height = 64; const g = c.getContext('2d');
  const gr = g.createLinearGradient(0, 0, 0, 64); gr.addColorStop(0, '#fff'); gr.addColorStop(1, '#000');  // canvas top = the cone's apex (v = 1)
  g.fillStyle = gr; g.fillRect(0, 0, 4, 64); return new THREE.CanvasTexture(c);
})());
// a soft additive cone of light (fog thickens it with distance): from = source, dir = where it points
function shaft(color, from, dir, len, r0, r1) {
  const geo = new THREE.CylinderGeometry(r0, r1, len, 20, 1, true); geo.translate(0, -len / 2, 0);  // apex at the origin, opening down -y
  const m = new THREE.MeshBasicMaterial({ color, alphaMap: fade(), transparent: true, opacity: 0.05, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide });
  const mesh = new THREE.Mesh(geo, m);
  mesh.position.copy(from); mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, -1, 0), dir.clone().normalize());
  mesh.castShadow = mesh.receiveShadow = false; return mesh;
}
// soft dark spot on the floor under things so they sit on it instead of floating
function blob(pos, size, opacity) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(size, size), new THREE.MeshBasicMaterial({ color: '#000', map: dot(), transparent: true, opacity, depthWrite: false }));
  m.rotation.x = -Math.PI / 2; m.position.set(pos.x, 0.012, pos.z); m.renderOrder = 1; return m;
}

// ---------- scene assembly ----------
export function buildScene(spec) {
  FLAT = spec.look === 'flat';
  if (FLAT) spec = { dust: 0, ...spec, fog: { ...(spec.fog || {}), density: (spec.fog?.density ?? 0.08) * 0.35 } };
  const scene = new THREE.Scene();
  const fogColor = new THREE.Color(spec.fog?.color ?? '#0b0b12');
  scene.background = fogColor.clone();
  scene.fog = new THREE.FogExp2(fogColor.clone(), spec.fog?.density ?? 0.08);
  const rig = lightRig(scene, spec.lights || {});
  if (FLAT) { rig.base.ambient *= 3; rig.base.moon *= 1.5; }  // flat drawings stay readable: navy shapes, never black blobs
  const boxes = roomBoxes(spec), rb = boxes.reduce((a, b) => a.union(b), new THREE.Box3());
  const me = (spec.characters || [])[0], mp = me?.path?.[0] ? new THREE.Vector3(me.path[0][1], 1, me.path[0][2]) : null;
  const main = (mp && roomOf(boxes, mp)) || boxes[0];  // the room the main character starts in
  const rc = main.getCenter(new THREE.Vector3()), rs = main.getSize(new THREE.Vector3());
  const half = Math.max(rs.x, rs.z) / 2 + 1.5;  // shadow camera hugs that room (was a fixed 16 m square)
  rig.moon.position.set(rc.x + 3, 8, rc.z + 5); rig.moon.target.position.set(rc.x, 0, rc.z); scene.add(rig.moon.target);
  Object.assign(rig.moon.shadow.camera, { left: -half, right: half, top: half, bottom: -half, near: 0.5, far: 25 });
  rig.moon.shadow.camera.updateProjectionMatrix();
  rig.moon.shadow.normalBias = 0.02; rig.moon.shadow.bias = -0.0004; rig.moon.shadow.radius = 3;  // radius only counts with PCF
  for (const r of spec.rooms || [spec.room || {}]) { const g = room(r); g.position.set(r.pos?.[0] || 0, 0, r.pos?.[1] || 0); scene.add(g); }

  const items = [], windowBeams = [];
  const bulbs = [];
  for (const p of spec.props || []) {
    const made = props[p.type](p);
    at(made.group, ...(p.pos || [0, 0, 0]));
    made.group.rotation.y = THREE.MathUtils.degToRad(p.rot || 0);
    if (p.scale) made.group.scale.setScalar(p.scale);
    scene.add(made.group);
    if (made.light) {
      const L = new THREE.PointLight(made.light.color, p.intensity ?? 6, p.range ?? 9, 1.6);
      L.position.set(p.pos[0], p.pos[1] + made.light.y, p.pos[2]);
      L.castShadow = !!p.shadow; if (L.castShadow) L.shadow.mapSize.set(512, 512);
      scene.add(L);
      // soft glow around the bulb (a bloom look without a costly bloom pass); follows the light's brightness and colour
      const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: dot(), color: made.light.color, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, opacity: 0.35 }));
      halo.position.copy(L.position); halo.scale.setScalar(0.9); scene.add(halo);
      const beam = p.type === 'bulb' && L.position.y > 1.8 ? shaft(made.light.color, L.position, new THREE.Vector3(0, -1, 0), L.position.y, 0.06, 1.3) : null;
      if (beam) scene.add(beam);
      bulbs.push({ L, halo, beam, glass: made.glass, name: p.name, base: L.intensity, color: new THREE.Color(made.light.color) });
    }
    items.push({ made, spec: p });
    const pb = new THREE.Box3().setFromObject(made.group), home = roomOf(boxes, pb.getCenter(new THREE.Vector3())), inside = !!home;
    if (p.type === 'window' && inside) {
      const from = pb.getCenter(new THREE.Vector3()), hc = home.getCenter(new THREE.Vector3());
      const dir = new THREE.Vector3(hc.x - from.x, 0, hc.z - from.z).normalize();
      dir.y = -0.55; dir.normalize();
      const beam = shaft(p.glow || '#4a6fa5', from, dir, 4.5, 0.45, 1.4);
      beam.userData.base = spec.shafts ?? 0.12; scene.add(beam); windowBeams.push(beam);
      if (dir.y < -0.1) {  // where the shaft lands: a soft pool of window light on the floor
        const hit = from.clone().addScaledVector(dir, -(from.y - 0.02) / dir.y);
        const pool = new THREE.Mesh(new THREE.PlaneGeometry(2.2, 1.6), new THREE.MeshBasicMaterial({ color: p.glow || '#4a6fa5', map: dot(), transparent: true, opacity: 0.25, blending: THREE.AdditiveBlending, depthWrite: false }));
        pool.rotation.x = -Math.PI / 2; pool.rotation.z = Math.atan2(dir.x, dir.z); pool.position.set(hit.x, 0.015, hit.z);
        pool.userData.base = 0.25 * (spec.shafts ?? 0.12) / 0.12; scene.add(pool); windowBeams.push(pool);
      }
    }
    if (inside && pb.min.y < 0.1 && !p.path && !['window', 'glow', 'note', 'coin', 'plank'].includes(p.type)) {
      const sz = pb.getSize(new THREE.Vector3());
      scene.add(blob(pb.getCenter(new THREE.Vector3()), Math.max(sz.x, sz.z) * 1.35, 0.5));
    }
  }
  const chars = (spec.characters || []).map(cs => { const c = (FLAT ? stick : character)(cs); scene.add(c.group); const b = blob(new THREE.Vector3(), 0.95, 0.6); scene.add(b); return { c, spec: cs, b }; });
  // dust drifting in the air: catches the light and gives depth (spec.dust: 0 = none, default 1)
  const nd = Math.round(260 * (spec.dust ?? 1)), dust = new THREE.BufferGeometry(), seeds = new Float32Array(nd * 3), dpos = new Float32Array(nd * 3);
  const box3 = rb.clone();
  for (let i = 0; i < nd * 3; i++) seeds[i] = hash(i * 1.37 + 0.5);
  dust.setAttribute('position', new THREE.BufferAttribute(dpos, 3));
  if (nd) scene.add(new THREE.Points(dust, new THREE.PointsMaterial({ color: '#cfc7b8', size: 0.014, transparent: true, opacity: 0.4, depthWrite: false, map: dot(), alphaTest: 0.01 })));
  const sz = box3.getSize(new THREE.Vector3());

  const red = new THREE.Color('#ff1a1a'), redFog = new THREE.Color('#2a0000');
  const tmp = new THREE.Color();
  function update(t) {
    const r = redAmount(spec.events, t), lf = lightFactor(spec.events, t, '*');
    rig.ambient.intensity = rig.base.ambient * lf * (1 - r * 0.5);
    rig.ambient.color.copy(rig.base.ambientColor).lerp(red, r);
    rig.moon.intensity = rig.base.moon * lf * (1 - r);
    for (const b of bulbs) {
      const f = lightFactor(spec.events, t, b.name);
      b.L.intensity = b.base * f * (1 + r * 0.5);
      b.L.color.copy(b.color).lerp(red, r);
      b.halo.material.color.copy(b.L.color); b.halo.material.opacity = 0.35 * Math.min(1, f);
      if (b.beam) { b.beam.material.color.copy(b.L.color); b.beam.material.opacity = (spec.shafts ?? 0.12) * 0.8 * Math.min(1, f); }
      tmp.copy(b.color).lerp(red, r);
      if (b.glass) { b.glass.material.color.copy(tmp); b.glass.material.emissive.copy(tmp); b.glass.material.emissiveIntensity = 2 * f; }
    }
    scene.background.copy(fogColor).lerp(redFog, r); if (scene.fog) scene.fog.color.copy(scene.background);
    for (const { made, spec: s } of items) {
      made.update?.(t, s);
      const p = kf(s.path, t);  // any prop can move: [[t, x, y, z], ...]
      if (p) made.group.position.set(p[0], p[1], p[2]);
      const rk = kf(s.rock, t);  // rocking tilt: [[t, radians], ...], 0 = still
      if (rk) made.group.rotation.x = Math.sin(t * 3.2) * rk[0];
      const v = step(s.visible, t);
      if (v !== null) made.group.visible = !!v;
    }
    for (const { c, spec: s, b } of chars) { animateCharacter(c, s, t); b.position.set(c.group.position.x, 0.012, c.group.position.z); b.visible = c.group.visible; }
    for (const w of windowBeams) w.material.opacity = w.userData.base * lf * (1 - r);
    for (let i = 0; i < nd; i++) {  // slow drift, wrapping inside the rooms; pure function of t
      const k = i * 3, f = (v, sp) => ((v + t * sp) % 1 + 1) % 1;
      dpos[k] = box3.min.x + sz.x * f(seeds[k], 0.004 + seeds[k + 1] * 0.006) + Math.sin(t * 0.5 + i) * 0.05;
      dpos[k + 1] = box3.min.y + sz.y * f(seeds[k + 1], -0.003 - seeds[k + 2] * 0.004);
      dpos[k + 2] = box3.min.z + sz.z * f(seeds[k + 2], 0.003);
    }
    dust.attributes.position.needsUpdate = true;
  }
  if (FLAT) scene.fog = null;  // the flat camera sits far back; colours stay clean
  // where(name): a character's or named prop's current position (after update), for the flat 2D camera
  const where = (name) => {
    const ch = chars.find(x => x.spec.id === name);
    if (ch) return { x: ch.c.group.position.x, y: ch.c.group.position.y + 1.66 * (ch.spec.scale || 1), z: ch.c.group.position.z, person: true, h: 1.9 * (ch.spec.scale || 1) };
    const it = items.find(x => x.spec.name === name);
    if (it) { const p = it.made.group.position; return { x: p.x, y: p.y + (it.spec.look_h ?? 1.0), z: p.z }; }
    return null;
  };
  return { scene, update, where, rooms: spec.rooms || [spec.room || {}] };
}

// ---------- camera ----------
// shots: [{t, from:[x,y,z], to?:[x,y,z], look:[x,y,z], lookTo?, fov?, shake?}] — a new shot is a hard cut.
export function cameraAt(cam, shots, t, duration) {
  let i = 0;
  for (let k = 0; k < shots.length; k++) if (t >= shots[k].t) i = k;
  const s = shots[i], end = shots[i + 1]?.t ?? duration;
  const k = ease(clamp01((t - s.t) / Math.max(0.001, end - s.t)));
  const P = s.to ? s.from.map((v, j) => lerp(v, s.to[j], k)) : s.from;
  const L = s.lookTo ? s.look.map((v, j) => lerp(v, s.lookTo[j], k)) : s.look;
  const sh = s.shake || 0;
  cam.position.set(P[0] + (noise(t * 13) - 0.5) * sh, P[1] + (noise(t * 17 + 3) - 0.5) * sh, P[2]);
  cam.lookAt(L[0] + (noise(t * 11 + 9) - 0.5) * sh * 0.5, L[1], L[2]);
  cam.fov = s.fov || 50; cam.updateProjectionMatrix();
  return i;
}

// Flat look camera: an orthographic, front-on view (a flat drawing, no perspective), slightly tilted down so the floor shows as a band.
// Each shot is framed by its template (how much of the frame height it fills), centred on its target, kept inside its room,
// with a slow push. No handheld shake (owner 2026-12-09).
const FRAME = { wide: [6.4, 6.0], push: [4.6, 3.2], face: [2.7, 2.45], low: [3.6, 3.3], insert: [2.3, 2.1], pov: [3.4, 3.1], ots: [3.4, 3.1], peephole: [2.8, 2.6] };
export function flatCamera(cam, spec, built, t) {
  const shots = spec.shots; let i = 0;
  for (let k = 0; k < shots.length; k++) if (t >= shots[k].t) i = k;
  const s = shots[i], end = shots[i + 1]?.t ?? spec.duration, k = ease(clamp01((t - s.t) / Math.max(0.001, end - s.t)));
  const tgt = built.where((s.tpl === 'pov' || s.tpl === 'ots') && s.at ? s.at : s.target);
  let cx, cy, cz, h;
  if (tgt && s.tpl) {
    const [h0, h1] = FRAME[s.tpl] || [3.4, 3.1];
    h = lerp(h0, h1, k) * (s.dist || 1);
    cx = tgt.x; cz = tgt.z;
    cy = s.tpl === 'wide' ? 1.35 : tgt.person && s.tpl === 'face' ? tgt.y - 0.1 * h : tgt.person ? tgt.y - 0.3 * h : tgt.y;
  } else {  // a hand-placed shot: frame what it looks at, as big as its lens would show it
    const L = s.lookTo ? s.look.map((v, j) => lerp(v, s.lookTo[j], k)) : s.look;
    const P = s.to ? s.from.map((v, j) => lerp(v, s.to[j], k)) : s.from;
    h = Math.max(1.2, 2 * Math.hypot(P[0] - L[0], P[1] - L[1], P[2] - L[2]) * Math.tan((s.fov || 50) * Math.PI / 360));
    [cx, cy, cz] = L;
  }
  const hw = h * cam.aspect / 2;
  const room = built.rooms.find(r => Math.abs(cx - (r.pos?.[0] || 0)) <= (r.w ?? 6) / 2 + 0.2 && Math.abs(cz - (r.pos?.[1] || 0)) <= (r.d ?? 8) / 2 + 0.2);
  if (room) {  // keep the frame inside the room's back wall so the picture never shows the void beside it
    const x0 = (room.pos?.[0] || 0) - (room.w ?? 6) / 2, x1 = x0 + (room.w ?? 6);
    cx = x1 - x0 > 2 * hw ? Math.min(Math.max(cx, x0 + hw), x1 - hw) : (x0 + x1) / 2;
    cz = Math.max(cz, (room.pos?.[1] || 0) - (room.d ?? 8) / 2 + 0.6);
  }
  cy = Math.max(cy, h * 0.32);  // never frame far below the floor
  const D = 30, tilt = 0.14;
  cam.left = -hw; cam.right = hw; cam.top = h / 2; cam.bottom = -h / 2;
  cam.near = D - 3.5; cam.far = D + 40;  // things more than 3.5 m in front of the subject are cut away (front walls, other rooms)
  cam.position.set(cx, cy + D * Math.sin(tilt), cz + D * Math.cos(tilt));
  cam.lookAt(cx, cy, cz); cam.updateProjectionMatrix();
  return i;
}

// ---------- 2D overlay: title card, word-by-word captions, end card, flashes, vignette ----------
// Safe area for Reels/TikTok/Shorts: keep text between 14% and 72% of height, 9% side margins.
export function drawOverlay(ctx, spec, t, W, H, mode) {
  const u = W / 1080, flat = spec.look === 'flat' || spec.look === 'pix';
  const vg = ctx.createRadialGradient(W / 2, H / 2, H * 0.25, W / 2, H / 2, H * 0.75);
  vg.addColorStop(0, 'rgba(0,0,0,0)'); vg.addColorStop(1, `rgba(0,0,0,${flat ? 0.45 : 0.75})`);
  ctx.fillStyle = vg; ctx.fillRect(0, 0, W, H);

  for (const e of spec.events || []) if (e.type === 'flash' && t >= e.t && t < e.t + 0.2) {
    ctx.fillStyle = e.color || 'rgba(255,40,40,1)'; ctx.globalAlpha = 1 - (t - e.t) / 0.2; ctx.fillRect(0, 0, W, H); ctx.globalAlpha = 1;
  }

  const font = (px) => `${px * u}px ${spec.font || "'HF Brand', 'Arial Black', sans-serif"}`;
  const wrap = (text, px, maxW) => {
    ctx.font = font(px); const lines = [];
    for (const para of text.split('\n')) { // '\n' forces a break
      let line = '';
      for (const w of para.split(' ')) { const tr = line ? line + ' ' + w : w; if (ctx.measureText(tr).width > maxW && line) { lines.push(line); line = w; } else line = tr; }
      if (line) lines.push(line);
    }
    return lines;
  };
  const stroke = (txt, x, y, fill) => { ctx.lineJoin = 'round'; ctx.lineWidth = 14 * u; ctx.strokeStyle = '#000'; ctx.strokeText(txt, x, y); ctx.fillStyle = fill; ctx.fillText(txt, x, y); };
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';

  if (mode === 'thumb') return drawThumb(ctx, spec, W, H, u, font, wrap, stroke);

  if (spec.title && !flat && t < (spec.title.until ?? 1.2)) {
    const a = clamp01(((spec.title.until ?? 1.2) - t) / 0.25);
    ctx.globalAlpha = a;
    const lines = wrap(spec.title.text.toUpperCase(), 110, W * 0.82);
    ctx.fillStyle = 'rgba(0,0,0,0.55)'; ctx.fillRect(0, H * 0.3 - lines.length * 70 * u, W, lines.length * 140 * u);
    lines.forEach((l, i) => stroke(l, W / 2, H * 0.3 + (i - (lines.length - 1) / 2) * 125 * u, i === lines.length - 1 ? '#ff2a2a' : '#fff'));
    ctx.globalAlpha = 1;
  }

  // peephole: round fish-eye window, everything else black
  for (const e of spec.events || []) if (e.type === 'peephole' && t >= e.t && t < e.until) {
    ctx.save();
    ctx.beginPath(); ctx.rect(0, 0, W, H); ctx.arc(W / 2, H * 0.42, W * 0.44, 0, Math.PI * 2, true); ctx.fillStyle = '#000'; ctx.fill('evenodd');
    const ring = ctx.createRadialGradient(W / 2, H * 0.42, W * 0.3, W / 2, H * 0.42, W * 0.44);
    ring.addColorStop(0, 'rgba(0,0,0,0)'); ring.addColorStop(1, 'rgba(0,0,0,0.9)');
    ctx.fillStyle = ring; ctx.fillRect(0, 0, W, H); ctx.restore();
  }

  // security-camera look: green tint, scanlines, REC dot and a timestamp label
  for (const e of spec.events || []) if (e.type === 'cctv' && t >= e.t && t < e.until) {
    ctx.save();
    ctx.globalCompositeOperation = 'saturation'; ctx.fillStyle = 'hsl(0,0%,50%)'; ctx.fillRect(0, 0, W, H);
    ctx.globalCompositeOperation = 'multiply'; ctx.fillStyle = 'rgb(150,230,170)'; ctx.fillRect(0, 0, W, H);
    ctx.globalCompositeOperation = 'source-over'; ctx.fillStyle = 'rgba(0,0,0,0.18)';
    for (let y = 0; y < H; y += 6 * u) ctx.fillRect(0, y, W, 2 * u);
    ctx.font = font(52); ctx.textAlign = 'left'; ctx.fillStyle = '#e8ffe8';
    ctx.fillText(e.label || 'CAM 4', 70 * u, H * 0.16);
    if (Math.floor(t * 2) % 2 === 0) { ctx.fillStyle = '#ff3030'; ctx.beginPath(); ctx.arc(W - 120 * u, H * 0.16, 18 * u, 0, Math.PI * 2); ctx.fill(); }
    ctx.fillStyle = '#e8ffe8'; ctx.textAlign = 'right'; ctx.fillText('REC', W - 150 * u, H * 0.16);
    ctx.restore(); ctx.textAlign = 'center';
  }

  if (flat) return drawFlat(ctx, spec, t, W, H, u, font, wrap);

  // Part 1 choice card: the viewer vote
  const cc = spec.choiceCard;
  if (cc && t >= cc.from) {
    const k = clamp01((t - cc.from) / 0.3);
    ctx.globalAlpha = k;
    ctx.fillStyle = 'rgba(0,0,0,0.72)'; ctx.fillRect(0, H * 0.14, W, H * 0.4);
    ctx.font = font(76);
    stroke((cc.prompt || 'What would you do?').toUpperCase(), W / 2, H * 0.2, '#fff');
    const bw = W * 0.38, bh = 170 * u, y = H * 0.27;
    [['1', cc.a, W * 0.29, '#ff2a2a'], ['2', cc.b, W * 0.71, '#3aa0ff']].forEach(([n, label, x, col]) => {
      ctx.fillStyle = col; ctx.globalAlpha = k * 0.9; ctx.fillRect(x - bw / 2, y, bw, bh); ctx.globalAlpha = k;
      ctx.font = font(96);
      const lw = ctx.measureText(label.toUpperCase()).width;
      ctx.font = font(96 * Math.min(1, (bw - 30 * u) / lw));  // long words (UPSTAIRS) shrink to fit the box
      stroke(label.toUpperCase(), x, y + bh / 2, '#fff');
    });
    ctx.font = font(64);
    stroke('COMMENT YOUR CHOICE', W / 2, H * 0.42, '#ffd23a');
    stroke(cc.footer || 'PART 2 TOMORROW', W / 2, H * 0.49, '#fff');
    ctx.globalAlpha = 1;
  }

  if (spec.endCard && t >= spec.endCard.from) {
    ctx.globalAlpha = clamp01((t - spec.endCard.from) / 0.3);
    ctx.fillStyle = 'rgba(0,0,0,0.6)'; ctx.fillRect(0, H * 0.36, W, H * 0.2);
    wrap(spec.endCard.text.toUpperCase(), 84, W * 0.82).forEach((l, i, arr) => stroke(l, W / 2, H * 0.46 + (i - (arr.length - 1) / 2) * 100 * u, i === arr.length - 1 ? '#ff2a2a' : '#fff'));
    ctx.globalAlpha = 1;
  }

  // FORMAT_GUIDE: series pill top-left and the stakes counter top-right, on screen the whole video (CCTV shots have their own labels)
  const cctvOn = (spec.events || []).some(e => e.type === 'cctv' && t >= e.t && t < e.until);
  if (!cctvOn) {
    ctx.save(); ctx.textAlign = 'left'; ctx.font = font(40);
    if (spec.pill) {
      const pw = ctx.measureText(spec.pill).width + 44 * u, py = H * 0.145;
      ctx.fillStyle = 'rgba(200,30,30,0.92)'; ctx.beginPath(); ctx.roundRect(W * 0.07, py - 30 * u, pw, 60 * u, 30 * u); ctx.fill();
      ctx.fillStyle = '#fff'; ctx.fillText(spec.pill, W * 0.07 + 22 * u, py + 2 * u);
    }
    const hs = (spec.hudSteps || []).filter(h => h.t <= t).pop();
    if (hs) {
      const since = t - hs.t, pop = hs.t > 0 && since < 0.35 ? 1 + 0.25 * (1 - since / 0.35) : 1;  // it jumps when the number changes
      ctx.font = font(56 * pop); ctx.textAlign = 'right';
      stroke(hs.text, W * 0.93, H * 0.145, hs.t > 0 && since < 0.6 ? '#ff2a2a' : '#ffd23a');
    }
    ctx.restore();
  }

  // captions are drawn LAST so no layer (peephole, cards, flashes, shadows) can ever cover them
  // captions: [{w, t0, t1, who?}] grouped into chunks of up to 3 words, breaking at sentence ends, pauses and speaker changes;
  // current word highlighted. No narrator: words without "who" are the main character's thoughts (italic), spoken words get a name tag.
  const words = spec.captions || [];
  if (words.length) {
    const cur = words.findIndex(w => t >= w.t0 && t < w.t1 + 0.25);
    if (cur >= 0) {
      const brk = (i) => /[.!?…]$/.test(words[i - 1].w) || words[i].t0 - words[i - 1].t1 > 0.4 || words[i].who !== words[i - 1].who;
      let start = 0;
      for (let i = 1, n = 1; i <= cur; i++, n++) {
        if (n >= 3 || brk(i)) { start = i; n = 0; }
      }
      let end = start + 1;
      while (end < words.length && end - start < 3 && !brk(end)) end++;
      const chunk = words.slice(start, end).filter(w => w.t0 <= t);
      const who = words[start].who;
      const full = chunk.map(w => w.w.toUpperCase()).join(' ');
      const cf = (px) => (who ? '' : 'italic ') + font(px);
      ctx.font = cf(84);  // owner: a touch smaller than 92
      const fit = Math.min(1, (W * 0.86) / ctx.measureText(full).width);  // long lines shrink to stay inside the safe margins
      ctx.font = cf(84 * fit);
      const fw = ctx.measureText(full).width;
      ctx.fillStyle = 'rgba(0,0,0,0.45)';  // soft backing so captions read over any shadow or red flash
      ctx.fillRect(W / 2 - fw / 2 - 28 * u, H * 0.62 - 62 * u, fw + 56 * u, 124 * u);
      if (who) {  // speaker's name tag, left-aligned on top of the caption box
        ctx.font = font(46); const tw = ctx.measureText(who).width + 36 * u, tx = W / 2 - fw / 2 - 28 * u;
        ctx.fillStyle = '#c81e1e'; ctx.fillRect(tx, H * 0.62 - 128 * u, tw, 66 * u);
        ctx.textAlign = 'left'; ctx.fillStyle = '#fff'; ctx.fillText(who, tx + 18 * u, H * 0.62 - 94 * u);
        ctx.font = cf(84 * fit);
      }
      let x = W / 2 - fw / 2;
      ctx.textAlign = 'left';
      for (const w of chunk) {
        const txt = w.w.toUpperCase(), active = t >= w.t0 && t < w.t1;
        const key = (spec.keywords || []).includes(w.w.toLowerCase().replace(/[^\w']/g, ''));
        stroke(txt, x, H * 0.62, active ? '#ffd23a' : key ? '#ff8a1e' : '#ffffff');  // spoken word yellow, stakes words orange
        x += ctx.measureText(txt + ' ').width;
      }
      ctx.textAlign = 'center';
    }
  }

}

// Flat look overlays, reverse-engineered from minimal 2D story reels: a HUD block top-left (red dot + series label, big counter),
// rule / note / phone cards, an A-or-B choice screen with a countdown ring, and karaoke captions
// (spoken words white, the current word yellow, the rest of the chunk dim). Captions are still drawn last.
function drawFlat(ctx, spec, t, W, H, u, font, wrap) {
  const YEL = '#ffc93c', RED = '#ff3b3b', NAVY = 'rgba(10,13,24,0.9)';
  const text = (txt, x, y, fill, lw = 9) => {  // white text with a thin ink edge and a soft dark glow behind it (readable on any frame)
    ctx.save(); ctx.lineJoin = 'round';
    ctx.shadowColor = 'rgba(0,0,0,0.7)'; ctx.shadowBlur = 24 * u; ctx.shadowOffsetY = 4 * u;
    ctx.lineWidth = lw * u; ctx.strokeStyle = '#0b0e18'; ctx.strokeText(txt, x, y);
    ctx.shadowColor = 'transparent'; ctx.fillStyle = fill; ctx.fillText(txt, x, y); ctx.restore();
  };
  const fitFont = (txt, px, maxW) => { ctx.font = font(px); const w = ctx.measureText(txt).width; if (w > maxW) ctx.font = font(px * maxW / w); };
  const fade = (t0, t1) => clamp01((t - t0) / 0.18) * clamp01((t1 - t) / 0.18);
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';

  if (spec.title && spec.look !== 'pix' && t < (spec.title.until ?? 1.2)) {  // pix: the narrator's first line is the hook, no title card over it
    ctx.globalAlpha = clamp01(((spec.title.until ?? 1.2) - t) / 0.25);
    const lines = wrap(spec.title.text.toUpperCase(), 100, W * 0.84);
    lines.forEach((l, i) => { ctx.font = font(100); text(l, W / 2, H * 0.3 + (i - (lines.length - 1) / 2) * 112 * u, i === lines.length - 1 ? YEL : '#fff'); });
    ctx.globalAlpha = 1;
  }

  // cards: {type:'card', kind:'rule'|'note'|'phone', t, until, n?, text?, title?, lines?, hi?}
  for (const e of spec.events || []) {
    const end = e.until ?? e.t + 3;
    if (e.type !== 'card' || t < e.t || t >= end) continue;
    const prevJoin = (spec.events || []).some(o => o !== e && o.type === 'card' && o.kind === e.kind && Math.abs((o.until ?? o.t + 3) - e.t) < 0.02);
    const nextJoin = (spec.events || []).some(o => o !== e && o.type === 'card' && o.kind === e.kind && Math.abs(o.t - end) < 0.02);
    // a card that hands over to the next of its kind (rule 1 -> 2 -> 3) swaps in place: no fade dip, no blink
    const a = (prevJoin ? 1 : clamp01((t - e.t) / 0.18)) * (nextJoin ? 1 : clamp01((end - t) / 0.18)), sc = prevJoin ? 1 : 0.9 + 0.1 * clamp01((t - e.t) / 0.18);
    ctx.save(); ctx.globalAlpha = a; ctx.translate(W / 2, H * 0.4); ctx.scale(sc, sc);  // below the HUD, above the captions
    if (e.kind === 'rule') {
      ctx.font = font(52); const label = `RULE #${e.n ?? 1}`, pw = ctx.measureText(label).width + 64 * u;
      ctx.fillStyle = '#e8352b'; ctx.beginPath(); ctx.roundRect(-pw / 2, -150 * u, pw, 84 * u, 42 * u); ctx.fill();
      ctx.fillStyle = '#fff'; ctx.fillText(label, 0, -106 * u);
      wrap((e.text || '').toUpperCase(), 92, W * 0.84).forEach((l, i) => { ctx.font = font(92); text(l, 0, 10 * u + i * 104 * u, '#fff8e8'); });
    } else if (e.kind === 'phone') {
      const pw = W * 0.72, ph = H * 0.36;
      ctx.fillStyle = '#0f121b'; ctx.strokeStyle = '#2b3042'; ctx.lineWidth = 12 * u;
      ctx.beginPath(); ctx.roundRect(-pw / 2, -ph / 2, pw, ph, 64 * u); ctx.fill(); ctx.stroke();
      ctx.fillStyle = '#1c2030'; ctx.fillRect(-pw / 2 + 24 * u, -ph / 2 + 90 * u, pw - 48 * u, 130 * u);
      ctx.fillStyle = YEL; ctx.beginPath(); const tx = -pw / 2 + 90 * u, ty = -ph / 2 + 155 * u;
      ctx.moveTo(tx, ty - 34 * u); ctx.lineTo(tx + 38 * u, ty + 30 * u); ctx.lineTo(tx - 38 * u, ty + 30 * u); ctx.fill();
      ctx.fillStyle = '#111'; ctx.font = font(40); ctx.fillText('!', tx, ty + 8 * u);
      ctx.textAlign = 'left'; ctx.fillStyle = '#fff'; ctx.font = font(44); ctx.fillText((e.title || 'EMERGENCY ALERT').toUpperCase(), tx + 64 * u, ty - 16 * u);
      ctx.fillStyle = '#9aa0b4'; ctx.font = font(28); ctx.fillText('now', tx + 64 * u, ty + 30 * u);
      let y = -ph / 2 + 300 * u;
      (e.lines || []).forEach((ln, i) => wrap(ln.toUpperCase(), 66, pw - 120 * u).forEach(l => { ctx.font = font(66); ctx.fillStyle = i ? YEL : '#fff'; ctx.fillText(l, -pw / 2 + 60 * u, y); y += 80 * u; }));
    } else {  // a paper note taped up: numbered rules, the current one marked with a yellow highlighter
      const pw = W * 0.78, ph = H * 0.34;
      ctx.rotate(-0.025);
      ctx.fillStyle = '#efe6cf'; ctx.shadowColor = 'rgba(0,0,0,0.5)'; ctx.shadowBlur = 30 * u; ctx.fillRect(-pw / 2, -ph / 2, pw, ph); ctx.shadowColor = 'transparent';
      ctx.fillStyle = 'rgba(214,204,170,0.85)'; ctx.fillRect(-90 * u, -ph / 2 - 26 * u, 180 * u, 52 * u);
      ctx.fillStyle = '#2b2a28'; fitFont((e.title || 'RULES').toUpperCase(), 62, pw * 0.8); ctx.fillText((e.title || 'RULES').toUpperCase(), 0, -ph / 2 + 80 * u);
      ctx.strokeStyle = '#2b2a28'; ctx.lineWidth = 4 * u; ctx.beginPath();
      for (let x = -150; x <= 150; x += 10) ctx.lineTo(x * u, -ph / 2 + 128 * u + Math.sin(x / 9) * 4 * u);
      ctx.stroke();
      ctx.textAlign = 'left'; let y = -ph / 2 + 200 * u;
      (e.lines || []).forEach((ln, i) => {
        const ls = wrap(`${i + 1}. ${ln}`.toUpperCase(), 46, pw - 110 * u);
        if (e.hi === i + 1) { ctx.fillStyle = 'rgba(255,214,74,0.8)'; ctx.fillRect(-pw / 2 + 44 * u, y - 30 * u, pw - 90 * u, ls.length * 58 * u + 4 * u); }
        ls.forEach(l => { ctx.font = font(46); ctx.fillStyle = '#2b2a28'; ctx.fillText(l, -pw / 2 + 55 * u, y); y += 58 * u; });
        y += 18 * u;
      });
    }
    ctx.restore(); ctx.textAlign = 'center'; ctx.globalAlpha = 1;
  }

  // speech bubbles: {type:'bubble', t, until, text} a spoken line drawn on screen, upper third (the caption still runs below)
  for (const e of spec.events || []) {
    if (e.type !== 'bubble' || t < e.t || t >= (e.until ?? e.t + 2.5)) continue;
    const a = fade(e.t, e.until ?? e.t + 2.5), lines = wrap(e.text, 52, W * 0.66), bw = W * 0.74, lh = 64 * u, bh = lines.length * lh + 60 * u;
    const BY = H * 0.31;  // under the story clock, above the caption
    const bx = (W - bw) / 2, by = BY - bh / 2, sc = 0.85 + 0.15 * clamp01((t - e.t) / 0.15);
    ctx.save(); ctx.globalAlpha = a; ctx.translate(W / 2, BY); ctx.scale(sc, sc); ctx.translate(-W / 2, -BY);
    ctx.shadowColor = 'rgba(0,0,0,0.5)'; ctx.shadowBlur = 20 * u; ctx.fillStyle = '#fbf7ee';
    ctx.beginPath(); ctx.roundRect(bx, by, bw, bh, 34 * u); ctx.fill();
    ctx.beginPath(); ctx.moveTo(W / 2 - 30 * u, by + bh - 2); ctx.lineTo(W / 2 + 10 * u, by + bh + 46 * u); ctx.lineTo(W / 2 + 34 * u, by + bh - 2); ctx.fill();
    ctx.shadowColor = 'transparent'; ctx.lineWidth = 5 * u; ctx.strokeStyle = '#0b0e18'; ctx.beginPath(); ctx.roundRect(bx, by, bw, bh, 34 * u); ctx.stroke();
    ctx.fillStyle = '#14182a'; ctx.font = font(52);
    lines.forEach((l, i) => ctx.fillText(l, W / 2, by + 30 * u + lh * (i + 0.5)));
    ctx.restore();
  }

  const cc = spec.choiceCard;  // the vote: a full A-or-B screen with a 5-second countdown ring
  if (cc && t >= cc.from) {
    const k = clamp01((t - cc.from) / 0.3), el = t - cc.from;
    ctx.save(); ctx.globalAlpha = k;
    ctx.fillStyle = NAVY; ctx.fillRect(0, 0, W, H);
    const cx = W / 2, cy = H * 0.215, r = 62 * u;
    ctx.lineWidth = 9 * u; ctx.strokeStyle = 'rgba(255,59,59,0.25)'; ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.stroke();
    ctx.strokeStyle = RED; ctx.beginPath(); ctx.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * (el < 5 ? 1 - (el % 1) : 0.02)); ctx.stroke();
    ctx.font = font(70); ctx.fillStyle = RED; ctx.fillText(String(Math.max(1, 5 - Math.floor(el))), cx, cy + 4 * u);
    ctx.setLineDash([16 * u, 14 * u]); ctx.lineWidth = 4 * u; ctx.strokeStyle = 'rgba(255,255,255,0.3)';
    ctx.beginPath(); ctx.moveTo(cx, H * 0.28); ctx.lineTo(cx, H * 0.5); ctx.stroke(); ctx.setLineDash([]);
    const pics = globalThis.HF_IMGS || {};
    [['A', cc.a, W * 0.27, YEL, pics[cc.aSrc]], ['B', cc.b, W * 0.73, '#fff', pics[cc.bSrc]]].forEach(([n, label, x, col, im], i) => {
      const s = 1 + 0.12 * clamp01(1 - (el - 0.15 * i) / 0.25);  // each letter pops in
      if (im) {  // a small picture of this choice, the letter as a badge on its corner
        const bw = W * 0.4, bh = H * 0.19, bx = x - bw / 2, by = H * 0.265, c = Math.max(bw / im.width, bh / im.height);
        ctx.save(); ctx.beginPath(); ctx.roundRect(bx, by, bw, bh, 26 * u); ctx.clip();
        ctx.drawImage(im, x - im.width * c / 2, by + bh / 2 - im.height * c / 2, im.width * c, im.height * c); ctx.restore();
        ctx.lineWidth = 7 * u; ctx.strokeStyle = col; ctx.beginPath(); ctx.roundRect(bx, by, bw, bh, 26 * u); ctx.stroke();
        ctx.font = font(110 * s); text(n, bx + 40 * u, by + 20 * u, col, 9);
      } else { ctx.font = font(230 * s); text(n, x, H * 0.35, col, 10); }
      fitFont(label.toUpperCase(), 76, W * 0.4); text(label.toUpperCase(), x, im ? H * 0.495 : H * 0.46, col);  // under the picture
    });
    fitFont((cc.prompt || 'What would you do?').toUpperCase(), 62, W * 0.86); text((cc.prompt || 'What would you do?').toUpperCase(), W / 2, cc.aSrc ? H * 0.56 : H * 0.535, '#fff');
    ctx.font = font(40); ctx.fillStyle = 'rgba(255,255,255,0.75)'; ctx.fillText(`COMMENT A OR B · ${(cc.footer || 'PART 2 TOMORROW').toUpperCase()}`, W / 2, H * 0.7);
    ctx.restore();
  }

  if (spec.endCard && t >= spec.endCard.from) {
    ctx.globalAlpha = clamp01((t - spec.endCard.from) / 0.3);
    ctx.fillStyle = NAVY; ctx.fillRect(0, 0, W, H);
    wrap(spec.endCard.text.toUpperCase(), 84, W * 0.82).forEach((l, i, arr) => { ctx.font = font(84); text(l, W / 2, H * 0.4 + (i - (arr.length - 1) / 2) * 100 * u, i === arr.length - 1 ? YEL : '#fff'); });
    ctx.globalAlpha = 1;
  }

  // HUD block top-left, the whole video: "● HOLLOW FLOOR · PART 1" over a big counter ("FLOOR 13") that steps on every scare
  if (!(spec.events || []).some(e => e.type === 'cctv' && t >= e.t && t < e.until)) {
    ctx.save(); ctx.textAlign = 'left';
    const x = W * 0.07; let y = H * 0.115;
    if (spec.pill) { ctx.fillStyle = RED; ctx.beginPath(); ctx.arc(x + 11 * u, y, 11 * u, 0, Math.PI * 2); ctx.fill(); ctx.font = font(32); text(spec.pill, x + 34 * u, y + 2 * u, '#fff', 5); }
    // pix: no counter; a story clock instead (events {type:'clock', t, text:'12:00 AM'}) that jumps as the hours pass
    const steps = spec.look === 'pix' ? (spec.events || []).filter(e => e.type === 'clock' && e.t <= t) : (spec.hudSteps || []).filter(h => h.t <= t), hs = steps.at(-1);
    if (hs) {
      const m = hs.text.match(/^(.*?)\s*([+-]?\d+)$/), label = m ? m[1] : '', num = m ? m[2] : hs.text, since = t - hs.t;
      const hot = hs.t > 0 && since < 0.6, pop = hs.t > 0 && since < 0.3 ? 1 + 0.2 * (1 - since / 0.3) : 1;
      y += 84 * u;
      ctx.font = font(50); text(label, x, y + 12 * u, '#fff', 6); let nx = x + (label ? ctx.measureText(label + ' ').width : 0);
      ctx.font = font(104 * pop); text(num, nx, y, hot ? RED : '#fff', 7);
      const prev = steps.at(-2);
      if (prev && since < 1.6) {  // "+1" / "-1" tag next to the counter for a moment, like a clock that jumps ahead
        const pm = prev.text.match(/([+-]?\d+)$/), d = pm && m ? Number(num) - Number(pm[1]) : 0;
        if (d) { nx += ctx.measureText(num + ' ').width; ctx.font = font(40); ctx.globalAlpha = clamp01((1.6 - since) / 0.3); text(`${d > 0 ? '+' : ''}${d}`, nx, y, YEL, 5); ctx.globalAlpha = 1; }
      }
    }
    if (spec.hudSub) { y += 70 * u; ctx.font = font(30); ctx.fillStyle = '#ff6a55'; ctx.fillText(spec.hudSub.toUpperCase(), x, y); }
    ctx.restore();
  }

  const words = spec.captions || [];  // karaoke captions, 2-3 words, lower middle (owner: 62% of height, 84 px, always on top)
  const cur = words.findIndex(w => t >= w.t0 && t < w.t1 + 0.25);
  if (cur < 0) return;
  const brk = (i) => /[.!?…]$/.test(words[i - 1].w) || words[i].t0 - words[i - 1].t1 > 0.4 || words[i].who !== words[i - 1].who;
  let start = 0;
  for (let i = 1, n = 1; i <= cur; i++, n++) if (n >= 3 || brk(i)) { start = i; n = 0; }
  let end = start + 1;
  while (end < words.length && end - start < 3 && !brk(end)) end++;
  const chunk = words.slice(start, end), who = words[start].who;
  const full = chunk.map(w => w.w.toUpperCase()).join(' ');
  fitFont(full, 84, W * 0.86);
  const px = parseFloat(ctx.font) / u, fw = ctx.measureText(full).width, cy = H * 0.62;
  const s = 1 + 0.07 * clamp01(1 - (t - chunk[0].t0) / 0.12);  // each new chunk pops in
  ctx.save(); ctx.translate(W / 2, cy); ctx.scale(s, s); ctx.translate(-W / 2, -cy);
  if (who) {
    ctx.font = font(38); const tw = ctx.measureText(who).width + 36 * u, tx = W / 2 - fw / 2;
    ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.roundRect(tx, cy - 112 * u, tw, 54 * u, 27 * u); ctx.fill();
    ctx.textAlign = 'left'; ctx.fillStyle = '#141826'; ctx.fillText(who, tx + 18 * u, cy - 84 * u);
  }
  ctx.textAlign = 'left'; ctx.font = font(px);
  let x = W / 2 - fw / 2;
  for (const w of chunk) {
    const txt = w.w.toUpperCase(), key = (spec.keywords || []).includes(w.w.toLowerCase().replace(/[^\w']/g, ''));
    const col = t >= w.t0 && t < w.t1 ? YEL : t >= w.t1 ? (key ? YEL : '#fff') : '#8b90a0';  // words still to come: grey
    text(txt, x, cy, col);
    x += ctx.measureText(txt + ' ').width;
  }
  ctx.restore(); ctx.textAlign = 'center';
}

// Thumbnail: same brand fonts/colors on every video. Dark scene frame, 2-4 big words (last one red), part badge, channel tag.
function drawThumb(ctx, spec, W, H, u, font, wrap, stroke) {
  const th = spec.thumb || {};
  const g = ctx.createLinearGradient(0, 0, 0, H);
  g.addColorStop(0, 'rgba(0,0,0,0.55)'); g.addColorStop(0.45, 'rgba(0,0,0,0.1)'); g.addColorStop(1, 'rgba(0,0,0,0.6)');
  ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  const lines = wrap((th.text || '').toUpperCase(), 150, W * 0.86);
  ctx.save(); ctx.shadowColor = 'rgba(255,30,30,0.85)'; ctx.shadowBlur = 40 * u;  // the one glowing red element
  lines.forEach((l, i) => { ctx.font = font(150); ctx.lineWidth = 20 * u; stroke(l, W / 2, H * 0.24 + i * 165 * u, i === lines.length - 1 ? '#ff2a2a' : '#ffffff'); });
  ctx.restore();
  if (th.badge) {
    ctx.font = font(64); const bw = ctx.measureText(th.badge).width + 60 * u;
    ctx.fillStyle = '#ff2a2a'; ctx.fillRect(W / 2 - bw / 2, H * 0.24 + lines.length * 165 * u, bw, 100 * u);
    ctx.fillStyle = '#fff'; ctx.fillText(th.badge, W / 2, H * 0.24 + lines.length * 165 * u + 52 * u);
  }
  ctx.font = font(44); ctx.fillStyle = 'rgba(255,255,255,0.8)'; ctx.fillText('HOLLOW FLOOR', W / 2, H * 0.9);
}
