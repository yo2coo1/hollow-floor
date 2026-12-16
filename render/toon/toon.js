// Hollow Floor v2 "toon" look: smooth rounded 3D characters with big eyes, soft shading, thin outlines,
// detailed rooms, one-light horror lighting and a wide low fisheye lens (see STYLE_BLUEPRINT.md).
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

// ---------------------------------------------------------------- materials
const mats = new Map();
export function mat(color, opts = {}) {
  const key = color + JSON.stringify(opts);
  if (!mats.has(key)) mats.set(key, new THREE.MeshStandardMaterial({ color, roughness: 0.82, metalness: 0, ...opts }));
  return mats.get(key);
}

// Inverted-hull outline: the back faces of a slightly inflated copy, drawn dark. Thickness is in world units.
const outlineMats = new Map();
function outlineMat(width = 0.0058, color = '#14121c') {
  const key = width + color;
  if (!outlineMats.has(key)) outlineMats.set(key, new THREE.ShaderMaterial({
    uniforms: { w: { value: width }, c: { value: new THREE.Color(color) } },
    vertexShader: `uniform float w;
      void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.0); vec3 n = normalize(normalMatrix * normal);
        mv.xyz += n * w * clamp(-mv.z, 0.4, 12.0); gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `uniform vec3 c; void main(){ gl_FragColor = vec4(c, 1.0); }`,
    side: THREE.BackSide,
  }));
  return outlineMats.get(key);
}

export function mesh(geo, color, { outline = 0.0058, shadow = true, emissive = null, opts = {} } = {}) {
  const m = new THREE.Mesh(geo, emissive ? mat(color, { emissive, emissiveIntensity: 1, ...opts }) : mat(color, opts));
  m.castShadow = shadow; m.receiveShadow = true;
  if (outline) { const o = new THREE.Mesh(geo, outlineMat(outline)); o.raycast = () => {}; m.add(o); }
  return m;
}

const at = (o, x = 0, y = 0, z = 0) => (o.position.set(x, y, z), o);
const capsule = (r, len, color, o) => mesh(new THREE.CapsuleGeometry(r, len, 8, 20), color, o);
const sphere = (r, color, o, seg = 32) => mesh(new THREE.SphereGeometry(r, seg, Math.round(seg * 0.75)), color, o);
export const rbox = (w, h, d, color, r = 0.03, o) => mesh(new RoundedBoxGeometry(w, h, d, 3, Math.min(r, w / 2.1, h / 2.1, d / 2.1)), color, o);

// ---------------------------------------------------------------- canvas textures (posters, signs, tiles)
export function canvasTex(w, h, draw, { repeat = null } = {}) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  if (repeat) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(...repeat); }
  return t;
}
export function texPlane(w, h, tex, { emissive = 0, outline = 0, rough = 0.9 } = {}) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshStandardMaterial({
    map: tex, roughness: rough, emissive: emissive ? 0xffffff : 0x000000, emissiveMap: emissive ? tex : null, emissiveIntensity: emissive }));
  m.receiveShadow = true;
  return m;
}
const FONT = "'HF Brand', 'Arial Black', sans-serif";
export function textTex(lines, { w = 512, h = 256, bg = '#f2efe6', fg = '#1b1b22', size = 64, accent = null, align = 'center', pad = 24, font = FONT } = {}) {
  return canvasTex(w, h, (g) => {
    g.fillStyle = bg; g.fillRect(0, 0, w, h);
    g.textAlign = align; g.textBaseline = 'middle';
    const step = h / (lines.length + 1);
    lines.forEach((l, i) => {
      const [txt, col, sz] = Array.isArray(l) ? l : [l, fg, size];
      g.fillStyle = col || fg; g.font = `${sz || size}px ${font}`;
      g.fillText(txt, align === 'center' ? w / 2 : pad, step * (i + 1));
    });
    if (accent) { g.fillStyle = accent; g.fillRect(0, 0, w, h * 0.22); }
  });
}

// ---------------------------------------------------------------- characters
// A rounded toy-like kid: capsule limbs, ball hands, big sphere eyes that do the acting, painted brows and a mouth that opens.
// Proportions are in metres for a ~1.25 m tall kid. Every joint is a Group so poses are plain rotations.
export function character({ top = '#e86fa8', pants = '#2f3a63', skin = '#f0c9a4', hair = '#4a2e20', hairStyle = 'bob',
                            glasses = false, shoes = '#24242c', scale = 1, sleeves = true, eye = '#1a1414', name = '' } = {}) {
  const root = new THREE.Group(); root.name = name;
  const hips = at(new THREE.Group(), 0, 0.62, 0); root.add(hips);
  const pelvis = sphere(0.135, pants); pelvis.scale.set(1.15, 0.7, 0.9); hips.add(pelvis);

  const spine = at(new THREE.Group(), 0, 0.04, 0); hips.add(spine);
  const torso = capsule(0.15, 0.2, top); torso.scale.set(1.05, 1, 0.78); at(torso, 0, 0.2, 0); spine.add(torso);

  const neck = at(new THREE.Group(), 0, 0.47, 0); spine.add(neck);
  const headG = at(new THREE.Group(), 0, 0.16, 0); neck.add(headG);
  const head = sphere(0.17, skin, { outline: 0.0038 }, 48); head.scale.set(1, 1.02, 0.96); headG.add(head);
  const nose = sphere(0.026, skin, { outline: 0.0026 }); at(nose, 0, -0.01, 0.165); headG.add(nose);
  // ears
  for (const s of [-1, 1]) { const e = sphere(0.035, skin, { outline: 0.0026 }); e.scale.set(0.6, 1, 0.8); at(e, s * 0.168, 0.0, -0.01); headG.add(e); }

  // eyes: big white spheres sitting on the face, pupils that can look around and shrink with fear
  const eyes = [];
  for (const s of [-1, 1]) {
    const socket = at(new THREE.Group(), s * 0.062, 0.035, 0.122); headG.add(socket);
    const white = sphere(0.058, '#fbfbf7', { outline: 0.0032 }); socket.add(white);
    const pupil = sphere(0.022, eye, { outline: 0, shadow: false }); at(pupil, 0, 0, 0.05); socket.add(pupil);
    const glint = sphere(0.006, '#ffffff', { outline: 0, shadow: false, emissive: '#ffffff' }); at(glint, 0.008, 0.01, 0.07); socket.add(glint);
    const lid = new THREE.Mesh(new THREE.SphereGeometry(0.061, 32, 24, 0, Math.PI * 2, 0, Math.PI * 0.5), mat(skin));
    lid.rotation.x = -Math.PI / 2 - 0.9; socket.add(lid);  // top lid: rotate down to blink / squint
    eyes.push({ socket, pupil, lid, s });
    if (glasses) {
      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.066, 0.011, 12, 48), new THREE.MeshBasicMaterial({ color: '#141318' })); at(ring, 0, 0, 0.046); socket.add(ring);
      const lens = new THREE.Mesh(new THREE.CircleGeometry(0.072, 32), new THREE.MeshStandardMaterial({ color: '#dfefff', transparent: true, opacity: 0.07, roughness: 0.1, depthWrite: false }));
      at(lens, 0, 0, 0.07); socket.add(lens);
    }
  }
  if (glasses) { const bridge = capsule(0.008, 0.012, '#1b1a21', { outline: 0 }); bridge.rotation.z = Math.PI / 2; at(bridge, 0, 0.05, 0.178); headG.add(bridge); }

  const brows = [];
  for (const s of [-1, 1]) {
    const b = capsule(0.009, 0.05, hair, { outline: 0 }); b.rotation.z = Math.PI / 2; at(b, s * 0.062, 0.118, 0.152); headG.add(b); brows.push({ b, s });
  }
  // mouth: a dark rounded slot that opens (scale.y) with speech; teeth hint on top
  const mouthG = at(new THREE.Group(), 0, -0.075, 0.152); headG.add(mouthG);
  const mouth = sphere(0.032, '#3a1418', { outline: 0, shadow: false }); mouth.scale.set(1, 0.18, 0.4); mouthG.add(mouth);

  // hair
  const hairG = new THREE.Group(); headG.add(hairG);
  const cap = new THREE.Mesh(new THREE.SphereGeometry(0.184, 48, 32, 0, Math.PI * 2, 0, Math.PI * 0.44), mat(hair));
  cap.castShadow = true; cap.add(new THREE.Mesh(cap.geometry, outlineMat(0.0038)));
  if (hairStyle === 'bob' || hairStyle === 'long') {
    cap.rotation.x = -0.32; at(cap, 0, 0.012, -0.012); hairG.add(cap);
    const back = sphere(0.18, hair, { outline: 0.0038 }); back.scale.set(1.02, hairStyle === 'long' ? 1.35 : 1.0, 0.8); at(back, 0, hairStyle === 'long' ? -0.09 : -0.04, -0.06); hairG.add(back);
    for (const s of [-1, 1]) { const side = capsule(0.05, hairStyle === 'long' ? 0.22 : 0.1, hair, { outline: 0.0032 }); at(side, s * 0.15, -0.07, 0.02); hairG.add(side); }
  } else if (hairStyle === 'bun') {
    cap.rotation.x = -0.5; at(cap, 0, 0.01, -0.02); hairG.add(cap);
    const bun = sphere(0.075, hair, { outline: 0.0032 }); at(bun, 0, 0.19, -0.06); hairG.add(bun);
  } else if (hairStyle === 'curls') {
    cap.rotation.x = -0.5; at(cap, 0, 0.012, -0.02); hairG.add(cap);
    for (let i = 0; i < 16; i++) {
      const a = (i / 16) * Math.PI * 2, r = 0.15;
      const c = sphere(0.05 + (i % 3) * 0.006, hair, { outline: 0.0026 }, 16);
      at(c, Math.cos(a) * r * 0.95, 0.1 + Math.sin(i * 1.7) * 0.03, Math.sin(a) * r * 0.9 - 0.03); if (c.position.z > 0.09) c.position.y += 0.05; hairG.add(c);
    }
  } else if (hairStyle === 'cap') {
    cap.material = mat(hair); cap.rotation.x = -0.1; at(cap, 0, 0.03, 0); hairG.add(cap);
    const brim = mesh(new THREE.CylinderGeometry(0.13, 0.13, 0.015, 32, 1, false, -Math.PI / 2, Math.PI), hair); at(brim, 0, 0.09, 0.13); hairG.add(brim);
  } else {  // short
    cap.rotation.x = -0.55; at(cap, 0, 0.012, -0.02); hairG.add(cap);
  }

  if (hairStyle !== 'cap') {
    const nape = sphere(0.176, hair, { outline: 0.0038 }); nape.scale.set(1.0, 0.92, 0.75); at(nape, 0, -0.005, -0.055); hairG.add(nape);
  }
  // arms: shoulder -> elbow -> hand (ball)
  const arms = [];
  for (const s of [-1, 1]) {
    const shoulder = at(new THREE.Group(), s * 0.19, 0.36, 0); spine.add(shoulder);
    const upper = capsule(0.052, 0.17, sleeves ? top : skin); at(upper, 0, -0.11, 0); shoulder.add(upper);
    const elbow = at(new THREE.Group(), 0, -0.22, 0); shoulder.add(elbow);
    const fore = capsule(0.046, 0.14, sleeves ? top : skin); at(fore, 0, -0.09, 0); elbow.add(fore);
    const hand = sphere(0.047, skin, { outline: 0.0032 }); at(hand, 0, -0.19, 0); elbow.add(hand);
    shoulder.rotation.z = s * 0.12;
    arms.push({ shoulder, elbow, hand, s });
  }
  // legs: hip -> knee -> foot
  const legs = [];
  for (const s of [-1, 1]) {
    const hip = at(new THREE.Group(), s * 0.085, -0.03, 0); hips.add(hip);
    const thigh = capsule(0.07, 0.17, pants); at(thigh, 0, -0.13, 0); hip.add(thigh);
    const knee = at(new THREE.Group(), 0, -0.27, 0); hip.add(knee);
    const shin = capsule(0.062, 0.15, pants); at(shin, 0, -0.12, 0); knee.add(shin);
    const foot = rbox(0.11, 0.07, 0.2, shoes, 0.035, { outline: 0.0032 }); at(foot, 0, -0.25, 0.04); knee.add(foot);
    legs.push({ hip, knee, foot, s });
  }
  root.scale.setScalar(scale);
  return { root, hips, spine, neck, headG, eyes, brows, mouth, mouthG, arms, legs, hairG, base: { hipsY: 0.62 } };
}

// Poses: plain joint angles. A pose is applied, then per-frame acting (look, blink, talk, breathe) is layered on top.
export const POSES = {
  stand: {},
  crouch: { hipsY: 0.3, spineX: 0.35, neckX: -0.3, hipX: [-1.9, -1.7], kneeX: [2.3, 2.2], footX: [-0.4, -0.4], shoulderX: [-0.7, -0.5], elbowX: [-1.2, -1.3], shoulderZ: [0.05, -0.05] },
  crouchLow: { hipsY: 0.24, spineX: 0.5, neckX: -0.45, hipX: [-2.1, -2.0], kneeX: [2.5, 2.45], footX: [-0.4, -0.4], shoulderX: [-1.0, -0.9], elbowX: [-1.4, -1.5], shoulderZ: [0.25, -0.25] },
  sitFloor: { hipsY: 0.13, spineX: -0.05, neckX: 0.05, hipX: [-1.35, -1.25], kneeX: [1.55, 1.6], footX: [-0.2, -0.2], shoulderX: [-0.5, -0.4], elbowX: [-1.0, -1.1], shoulderZ: [0.2, -0.2] },
  window: { hipsY: 0.62, spineX: 0.05, shoulderX: [-1.2, -1.2], elbowX: [-0.9, -0.9], shoulderZ: [0.25, -0.25] },  // holding something up
  walk: {},
};
const lerp = (a, b, k) => a + (b - a) * k;
export function pose(c, name, k = 1, prev = 'stand') {
  const P = POSES[name] || {}, Q = POSES[prev] || {};
  const g = (key, i) => { const v = P[key], w = Q[key]; const pv = Array.isArray(v) ? v[i] : (v ?? 0), qv = Array.isArray(w) ? w[i] : (w ?? 0); return lerp(qv, pv, k); };
  c.hips.position.y = lerp(Q.hipsY ?? c.base.hipsY, P.hipsY ?? c.base.hipsY, k);
  c.spine.rotation.x = g('spineX'); c.neck.rotation.x = g('neckX');
  c.legs.forEach((l, i) => { l.hip.rotation.x = g('hipX', i); l.knee.rotation.x = g('kneeX', i); l.foot.rotation.x = g('footX', i); });
  c.arms.forEach((a, i) => { a.shoulder.rotation.x = g('shoulderX', i); a.elbow.rotation.x = g('elbowX', i); a.shoulder.rotation.z = a.s * 0.12 + g('shoulderZ', i); });
}

// Per-frame acting on top of the pose.
//   look: world point the head turns to (eyes follow further), talk: 0..1 mouth open, fear: 0..1 (wide eyes, small pupils, raised brows)
export function act(c, t, { look = null, talk = 0, fear = 0.3, blinkSeed = 0, breathe = 1, walkPhase = null } = {}) {
  c.headG.rotation.set(0, 0, 0);  // rebuilt every frame (look and acting add to it)
  if (look) {
    const hp = new THREE.Vector3(); c.headG.getWorldPosition(hp);
    const d = new THREE.Vector3().subVectors(look, hp);
    const parentQ = new THREE.Quaternion(); c.headG.parent.getWorldQuaternion(parentQ);
    d.applyQuaternion(parentQ.invert());
    const yaw = Math.atan2(d.x, d.z), pitch = Math.atan2(d.y, Math.hypot(d.x, d.z));
    c.headG.rotation.set(-THREE.MathUtils.clamp(pitch, -0.6, 0.5) * 0.8, THREE.MathUtils.clamp(yaw, -1.2, 1.2) * 0.75, 0);
    const ey = THREE.MathUtils.clamp(yaw * 0.25, -0.35, 0.35), ep = THREE.MathUtils.clamp(pitch * 0.25, -0.3, 0.3);
    for (const e of c.eyes) { e.pupil.position.set(Math.sin(ey) * 0.05, Math.sin(ep) * 0.05, Math.cos(ey) * 0.05); }
  }
  const ps = 1 - fear * 0.35;
  for (const e of c.eyes) e.pupil.scale.setScalar(ps);
  // blink every ~3.5 s, desynced per character
  const bt = (t + blinkSeed * 1.37) % 3.6, blink = bt < 0.12 ? Math.sin(bt / 0.12 * Math.PI) : 0;
  const open = -Math.PI / 2 - 0.9 - fear * 0.25;  // fear lifts the lids
  for (const e of c.eyes) { e.lid.visible = blink > 0.02; e.lid.rotation.x = lerp(open, -0.05, blink); }
  for (const b of c.brows) { b.b.position.y = 0.118 + fear * 0.02; b.b.rotation.z = Math.PI / 2 + b.s * (0.05 + fear * 0.25); }
  c.mouth.scale.set(1 - talk * 0.25, 0.18 + talk * 0.75, 0.4);
  // body acting: a speaker nods and bobs with the voice; everyone sways a little so nobody looks frozen
  const sway = Math.sin(t * 0.7 + blinkSeed * 2.1) * 0.025 + Math.sin(t * 1.9 + blinkSeed) * 0.01;
  c.headG.rotation.x += talk * 0.07 * Math.sin(t * 8.5) + Math.sin(t * 1.3 + blinkSeed) * 0.02;
  c.headG.rotation.z = sway + talk * 0.04 * Math.sin(t * 5.1 + 1.3);
  c.spine.rotation.z = sway * 0.5;
  if (talk > 0.05) for (const a of c.arms) a.elbow.rotation.x += -talk * 0.25 * (0.5 + 0.5 * Math.sin(t * 6 + a.s));
  c.spine.position.y = 0.04 + Math.sin(t * 2.4 + blinkSeed) * 0.004 * breathe;
  if (walkPhase !== null) {
    const s = Math.sin(walkPhase), s2 = Math.sin(walkPhase + Math.PI);
    c.legs[0].hip.rotation.x = s * 0.55; c.legs[1].hip.rotation.x = s2 * 0.55;
    c.legs[0].knee.rotation.x = Math.max(0, -s) * 0.8; c.legs[1].knee.rotation.x = Math.max(0, -s2) * 0.8;
    c.arms[0].shoulder.rotation.x = s2 * 0.45; c.arms[1].shoulder.rotation.x = s * 0.45;
    c.hips.position.y = c.base.hipsY + Math.abs(Math.cos(walkPhase)) * 0.02;
  }
}

// The monster: a tall featureless black silhouette with a long coat. Never lit, never detailed.
export function shade({ height = 2.3 } = {}) {
  const g = new THREE.Group(), black = new THREE.MeshBasicMaterial({ color: '#050407' });
  const coat = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.36, height * 0.62, 24), black); at(coat, 0, height * 0.31, 0);
  const chest = new THREE.Mesh(new THREE.CapsuleGeometry(0.21, height * 0.18, 6, 16), black); at(chest, 0, height * 0.7, 0);
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.15, 24, 18), black); head.scale.set(1, 1.15, 1); at(head, 0, height * 0.9, 0);
  for (const s of [-1, 1]) { const arm = new THREE.Mesh(new THREE.CapsuleGeometry(0.06, height * 0.42, 6, 12), black); at(arm, s * 0.27, height * 0.55, 0); arm.rotation.z = s * 0.06; g.add(arm); }
  g.add(coat, chest, head);
  return g;
}
