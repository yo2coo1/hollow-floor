// Detailed toon sets. Each returns { group, lights[], spots{} } where spots are named world positions for staging.
import * as THREE from 'three';
import { mesh, rbox, mat, canvasTex, texPlane, textTex } from './toon.js';

const at = (o, x = 0, y = 0, z = 0) => (o.position.set(x, y, z), o);
const FONT = "'HF Brand', 'Arial Black', sans-serif";

function tileTex(base = '#c9ccd6', line = '#a6aab8', n = 8) {
  return canvasTex(512, 512, (g, w, h) => {
    g.fillStyle = base; g.fillRect(0, 0, w, h);
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {  // faint per-tile variation so the floor isn't plastic
      const v = ((i * 7 + j * 13) % 5) / 5; g.fillStyle = `rgba(255,255,255,${0.03 + v * 0.04})`; g.fillRect(i * w / n, j * h / n, w / n, h / n);
    }
    g.strokeStyle = line; g.lineWidth = 3;
    for (let i = 0; i <= n; i++) { g.beginPath(); g.moveTo(i * w / n, 0); g.lineTo(i * w / n, h); g.stroke(); g.beginPath(); g.moveTo(0, i * h / n); g.lineTo(w, i * h / n); g.stroke(); }
  }, { repeat: [3, 4] });
}

// A wall (plane-ish box) along x with rectangular holes; built from boxes so outlines stay clean.
function wallWithHoles(width, height, holes, color, thick = 0.12) {
  const g = new THREE.Group();
  const xs = [-width / 2, ...holes.flatMap(h => [h.x - h.w / 2, h.x + h.w / 2]), width / 2];
  for (let i = 0; i < xs.length - 1; i++) {
    const a = xs[i], b = xs[i + 1], hole = holes.find(h => Math.abs(h.x - h.w / 2 - a) < 1e-6);
    if (hole) {  // around a hole: below and above
      if (hole.y0 > 0) g.add(at(rbox(b - a, hole.y0, thick, color, 0.005, { outline: 0 }), (a + b) / 2, hole.y0 / 2, 0));
      g.add(at(rbox(b - a, height - hole.y1, thick, color, 0.005, { outline: 0 }), (a + b) / 2, (hole.y1 + height) / 2, 0));
    } else if (b - a > 1e-6) g.add(at(rbox(b - a, height, thick, color, 0.005, { outline: 0 }), (a + b) / 2, height / 2, 0));
  }
  return g;
}

function desk(top = '#c59a6a', legs = '#9aa3b4') {
  const g = new THREE.Group();
  g.add(at(rbox(1.1, 0.05, 0.6, top, 0.02), 0, 0.74, 0));
  g.add(at(rbox(1.0, 0.18, 0.5, '#7e8798', 0.02, { outline: 0.008 }), 0, 0.62, -0.02));  // book tray
  for (const [x, z] of [[-0.5, -0.25], [0.5, -0.25], [-0.5, 0.25], [0.5, 0.25]])
    g.add(at(mesh(new THREE.CylinderGeometry(0.018, 0.018, 0.72, 10), legs, { outline: 0.006 }), x, 0.36, z));
  return g;
}
function chair(seat = '#3c5aa8', legs = '#9aa3b4') {
  const g = new THREE.Group();
  g.add(at(rbox(0.42, 0.04, 0.4, seat, 0.02), 0, 0.44, 0));
  const back = at(rbox(0.42, 0.3, 0.04, seat, 0.02), 0, 0.68, -0.19); back.rotation.x = -0.08; g.add(back);
  for (const [x, z] of [[-0.19, -0.17], [0.19, -0.17], [-0.19, 0.17], [0.19, 0.17]])
    g.add(at(mesh(new THREE.CylinderGeometry(0.014, 0.014, 0.44, 8), legs, { outline: 0.005 }), x, 0.22, z));
  for (const x of [-0.19, 0.19]) g.add(at(mesh(new THREE.CylinderGeometry(0.014, 0.014, 0.3, 8), legs, { outline: 0.005 }), x, 0.6, -0.2));
  return g;
}
function clock() {
  const g = new THREE.Group();
  const face = canvasTex(256, 256, (c, w) => {
    c.fillStyle = '#f4f2ea'; c.beginPath(); c.arc(128, 128, 124, 0, 7); c.fill();
    c.fillStyle = '#26242c'; for (let i = 0; i < 12; i++) { const a = i / 12 * Math.PI * 2; c.fillRect(128 + Math.sin(a) * 100 - 4, 128 - Math.cos(a) * 100 - 10, 8, 20); }
    c.strokeStyle = '#1b1a20'; c.lineCap = 'round';
    c.lineWidth = 10; c.beginPath(); c.moveTo(128, 128); c.lineTo(128 + 52 * Math.sin(0.5), 128 - 52 * Math.cos(0.5)); c.stroke();  // ~1 o'clock
    c.lineWidth = 6; c.beginPath(); c.moveTo(128, 128); c.lineTo(128 + 86 * Math.sin(5.2), 128 - 86 * Math.cos(5.2)); c.stroke();
  });
  const rim = mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.05, 40), '#1d1c22'); rim.rotation.x = Math.PI / 2; g.add(rim);
  const f = new THREE.Mesh(new THREE.CircleGeometry(0.18, 40), new THREE.MeshStandardMaterial({ map: face, roughness: 0.6 })); at(f, 0, 0, 0.027); g.add(f);
  return g;
}
function noticeBoard() {
  const g = new THREE.Group();
  g.add(rbox(1.3, 0.9, 0.04, '#7a5636', 0.01));
  const cork = texPlane(1.2, 0.8, canvasTex(512, 340, (c, w, h) => {
    c.fillStyle = '#b8895a'; c.fillRect(0, 0, w, h);
    const cols = ['#f5e6a8', '#e9b8c8', '#b9d4ef', '#f3f1ea', '#c8e2b4', '#d9c8ef'];
    for (let i = 0; i < 9; i++) {
      const x = 20 + (i % 3) * 165 + (i * 17) % 20, y = 18 + Math.floor(i / 3) * 106 + (i * 11) % 14;
      c.save(); c.translate(x + 60, y + 42); c.rotate(((i * 37) % 9 - 4) * 0.02);
      c.fillStyle = cols[i % cols.length]; c.fillRect(-60, -42, 120, 84);
      c.fillStyle = 'rgba(40,40,50,0.45)'; for (let l = 0; l < 5; l++) c.fillRect(-48, -28 + l * 13, 70 + ((i + l) * 23) % 26, 4);
      c.fillStyle = '#c33'; c.beginPath(); c.arc(0, -36, 5, 0, 7); c.fill(); c.restore();
    }
  }));
  at(cork, 0, 0, 0.022); g.add(cork);
  return g;
}
function lightPanel(on = false) {
  const g = new THREE.Group();
  g.add(rbox(1.2, 0.05, 0.6, '#d9dbe2', 0.01, { outline: 0.008 }));
  const p = new THREE.Mesh(new THREE.PlaneGeometry(1.1, 0.5), new THREE.MeshStandardMaterial({ color: on ? '#ffffff' : '#9ea4b8', emissive: on ? '#e8f0ff' : '#000000', emissiveIntensity: on ? 2.2 : 0, roughness: 0.4 }));
  p.rotation.x = Math.PI / 2; at(p, 0, -0.027, 0); g.add(p);
  return g;
}
function exitSign() {
  const tex = textTex([['EXIT', '#e9fff0', 92]], { w: 320, h: 128, bg: '#1d8a4a' });
  const g = new THREE.Group();
  g.add(rbox(0.56, 0.24, 0.08, '#156e3a', 0.01));
  const face = texPlane(0.52, 0.2, tex, { emissive: 1.6 }); at(face, 0, 0, 0.041); g.add(face);
  return g;
}
function poster(lines, { w = 0.62, h = 0.86, head = '#c0392b' } = {}) {
  const tex = canvasTex(310, 430, (c, W, H) => {
    c.fillStyle = '#f3f1ea'; c.fillRect(0, 0, W, H);
    c.fillStyle = head; c.fillRect(0, 0, W, 86);
    c.fillStyle = '#fff'; c.font = `40px ${FONT}`; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(lines[0], W / 2, 45);
    c.fillStyle = '#23222a'; c.font = `30px ${FONT}`; c.textAlign = 'left';
    lines.slice(1).forEach((l, i) => c.fillText(l, 24, 140 + i * 64));
  });
  return texPlane(w, h, tex);
}
function chalkboard() {
  const g = new THREE.Group();
  g.add(rbox(2.6, 1.15, 0.06, '#5a4630', 0.015));
  const board = texPlane(2.45, 1.0, canvasTex(980, 400, (c, w, h) => {
    c.fillStyle = '#2f4a3c'; c.fillRect(0, 0, w, h);
    c.fillStyle = 'rgba(255,255,255,0.06)'; for (let i = 0; i < 30; i++) c.fillRect((i * 97) % w, (i * 61) % h, 140, 22);  // old erasing smudges
    c.fillStyle = 'rgba(240,240,230,0.85)'; c.font = `46px ${FONT}`; c.fillText('Mon. homework: ch. 7', 60, 90);
    c.font = '38px sans-serif'; c.fillText('x + 7 = 22    3x = 18', 60, 170);
  }));
  at(board, 0, 0, 0.032); g.add(board);
  const tray = rbox(2.4, 0.04, 0.09, '#5a4630', 0.01); at(tray, 0, -0.56, 0.06); g.add(tray);
  return g;
}

// Night classroom: the front wall has the door (with a narrow window) and the EXIT sign above it; the hall behind is lit.
// The camera usually sits low near the back looking at the door. Spots: door, window, kids[], hall.
export function classroom({ doorOpen = 0 } = {}) {
  const g = new THREE.Group(), W = 7.2, D = 8.5, H = 3.0, wall = '#8b90ac', lower = '#6d7293';
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(W, D), new THREE.MeshStandardMaterial({ map: tileTex(), roughness: 0.55 }));
  floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; g.add(floor);
  const ceil = new THREE.Mesh(new THREE.PlaneGeometry(W, D), mat('#a7acc0')); ceil.rotation.x = Math.PI / 2; at(ceil, 0, H, 0); g.add(ceil);
  const doorX = -0.6, doorW = 1.0, doorH = 2.15;
  const front = wallWithHoles(W, H, [{ x: doorX, w: doorW, y0: 0, y1: doorH }], wall); at(front, 0, 0, -D / 2); g.add(front);
  const back = wallWithHoles(W, H, [], wall); at(back, 0, 0, D / 2); g.add(back);
  for (const s of [-1, 1]) { const side = wallWithHoles(D, H, s < 0 ? [{ x: 0.5, w: 2.4, y0: 1.0, y1: 2.3 }] : [], wall); side.rotation.y = s * Math.PI / 2; at(side, s * W / 2, 0, 0); g.add(side); }
  // two-tone wall: darker lower band + a chair rail, on the front and right walls
  const band = (len) => { const b = rbox(len, 1.0, 0.02, lower, 0.002, { outline: 0 }); return b; };
  g.add(at(band(W), 0, 0.5, -D / 2 + 0.07)); { const r = band(D); r.rotation.y = -Math.PI / 2; at(r, W / 2 - 0.07, 0.5, 0); g.add(r); }
  g.add(at(rbox(W, 0.05, 0.05, '#2a2c3a', 0.01, { outline: 0 }), 0, 1.0, -D / 2 + 0.09));
  // door frame + door with a narrow window
  const frame = '#33395a';
  for (const s of [-1, 1]) g.add(at(rbox(0.08, doorH + 0.08, 0.2, frame, 0.01), doorX + s * (doorW / 2 + 0.04), doorH / 2, -D / 2));
  g.add(at(rbox(doorW + 0.16, 0.08, 0.2, frame, 0.01), doorX, doorH + 0.04, -D / 2));
  const hinge = at(new THREE.Group(), doorX - doorW / 2, 0, -D / 2 + 0.02); g.add(hinge);
  const doorG = new THREE.Group(); at(doorG, doorW / 2, 0, 0); hinge.add(doorG);
  const leaf = wallWithHoles(doorW - 0.04, doorH - 0.02, [{ x: 0.12, w: 0.2, y0: 1.05, y1: 1.85 }], '#4e5b8e', 0.05); at(leaf, 0, 0, 0); doorG.add(leaf);
  const glass = new THREE.Mesh(new THREE.PlaneGeometry(0.2, 0.8), new THREE.MeshStandardMaterial({ color: '#dfe9ff', transparent: true, opacity: 0.12, roughness: 0.05 })); at(glass, 0.12, 1.45, 0); doorG.add(glass);
  const handle = rbox(0.06, 0.3, 0.05, '#c7ccd8', 0.02); at(handle, 0.36, 1.0, 0.06); doorG.add(handle);
  const lever = rbox(0.2, 0.035, 0.04, '#c7ccd8', 0.015); at(lever, 0.28, 0.98, 0.1); doorG.add(lever);
  hinge.rotation.y = -doorOpen * 1.6;
  const exit = exitSign(); at(exit, doorX, doorH + 0.32, -D / 2 + 0.1); g.add(exit);
  // the lit hallway behind the door
  const hall = new THREE.Group(); at(hall, doorX, 0, -D / 2 - 1.3); g.add(hall);
  const hf = new THREE.Mesh(new THREE.PlaneGeometry(4, 2.6), mat('#d7dbe6')); hf.rotation.x = -Math.PI / 2; hall.add(hf);
  const hw = new THREE.Mesh(new THREE.PlaneGeometry(4, 3), new THREE.MeshStandardMaterial({ color: '#e6e9f2', emissive: '#c9d4ff', emissiveIntensity: 0.3 })); at(hw, 0, 1.5, -1.25); hall.add(hw);
  for (let i = 0; i < 5; i++) { const lk = rbox(0.38, 1.8, 0.4, '#5d74b4', 0.015, { outline: 0.008 }); at(lk, -1.0 + i * 0.4, 0.9, -1.0); hall.add(lk); }
  const hallLight = new THREE.PointLight('#eaf1ff', 9, 7, 1.6); at(hallLight, 0, 2.5, 0); hall.add(hallLight);
  // light spilling under and through the door: a soft bright fan on the floor + a low light just inside
  const spill = new THREE.Mesh(new THREE.PlaneGeometry(2.2, 2.6), new THREE.MeshBasicMaterial({ map: canvasTex(256, 256, (c, w, h) => {
    const gr = c.createRadialGradient(w / 2, 0, 4, w / 2, 0, h * 0.95); gr.addColorStop(0, 'rgba(235,242,255,0.85)'); gr.addColorStop(0.35, 'rgba(200,215,255,0.28)'); gr.addColorStop(1, 'rgba(160,180,255,0)');
    c.fillStyle = gr; c.fillRect(0, 0, w, h); }), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
  spill.rotation.x = -Math.PI / 2; at(spill, doorX, 0.005, -D / 2 + 1.3); g.add(spill);
  const doorGlow = new THREE.SpotLight('#dfe8ff', 26, 7, 0.75, 0.9, 1.4); at(doorGlow, doorX, 0.25, -D / 2 - 0.3); doorGlow.target.position.set(doorX, 0, -D / 2 + 3); doorGlow.castShadow = true; doorGlow.shadow.mapSize.set(1024, 1024); doorGlow.shadow.bias = -0.002;
  g.add(doorGlow, doorGlow.target);
  // furniture: rows of desks + chairs (some pushed out), teacher desk, chalkboard, notice board, clock, poster
  for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++) {
    const x = -2.3 + c * 2.3 + (r % 2) * 0.05, z = -1.2 + r * 1.7;
    if (c === 1) continue;  // the middle aisle: where the kids hide and the camera sits
    const d = desk(); at(d, x, 0, z); d.rotation.y = ((r * 3 + c) % 3 - 1) * 0.03; g.add(d);
    const ch = chair(['#3c5aa8', '#a8433c', '#3c8a5a'][(r + c) % 3]); at(ch, x + ((r + c) % 2 ? 0.12 : -0.1), 0, z + 0.55); ch.rotation.y = Math.PI + ((r * 5 + c) % 3 - 1) * 0.18; g.add(ch);
  }
  const board = chalkboard(); board.rotation.y = -Math.PI / 2; at(board, W / 2 - 0.05, 1.55, -1.0); g.add(board);
  const nb = noticeBoard(); at(nb, 1.9, 1.7, -D / 2 + 0.09); g.add(nb);
  const ck = clock(); at(ck, 0.75, 2.45, -D / 2 + 0.1); g.add(ck);
  const ps = poster(['NIGHT DRILL', '1  LOCK', '2  LIGHTS OFF', '3  STAY LOW', '4  NO SOUND']); at(ps, 0.55, 1.55, -D / 2 + 0.08); g.add(ps);
  const switchPlate = rbox(0.09, 0.14, 0.02, '#e6e6ea', 0.01, { outline: 0.006 }); at(switchPlate, doorX + 0.75, 1.25, -D / 2 + 0.08); g.add(switchPlate);
  for (const [x, z] of [[-1.6, -2.4], [1.6, -2.4], [-1.6, 0.6], [1.6, 0.6], [-1.6, 3.0], [1.6, 3.0]]) { const lp = lightPanel(false); at(lp, x, H - 0.03, z); g.add(lp); }
  // window with blinds on the left wall: the only other (cold) light source
  const blinds = canvasTex(256, 256, (c, w, h) => { for (let i = 0; i < 16; i++) { c.fillStyle = i % 2 ? '#c9d2ee' : '#8f9cc8'; c.fillRect(0, i * 16, w, 9); } });
  const bl = texPlane(2.4, 1.3, blinds, { emissive: 0.25 }); bl.rotation.y = Math.PI / 2; at(bl, -W / 2 + 0.02, 1.65, 0.5); g.add(bl);
  const moon = new THREE.DirectionalLight('#7f93d8', 0.9); moon.position.set(-6, 4, 1.5); moon.target.position.set(1, 0, 0); moon.castShadow = true;
  Object.assign(moon.shadow.camera, { left: -5, right: 5, top: 5, bottom: -5, near: 0.5, far: 20 }); moon.shadow.mapSize.set(2048, 2048); moon.shadow.bias = -0.0015; moon.shadow.radius = 4;
  g.add(moon, moon.target);
  const amb = new THREE.HemisphereLight('#959cc4', '#3b3d55', 1.6); g.add(amb);
  const fill = new THREE.DirectionalLight('#9aa6e6', 0.6); fill.position.set(2, 3, 5); g.add(fill);  // soft fill from behind the camera so faces read
  const dz = -D / 2;
  return { group: g, door: hinge, doorX, doorZ: dz, bg: '#0d0f1c', fog: ['#151a33', 7, 16], bounds: { x: [-W / 2 + 0.3, W / 2 - 0.3], z: [-D / 2 + 0.3, D / 2 - 0.3] },
    cams: {
      wide: { pos: [0.2, 0.78, 1.9], look: [doorX + 0.1, 1.0, dz], fov: 72 },
      door: { pos: [0.75, 0.7, 0.85], look: [doorX, 1.3, dz], fov: 64 },
      window: { pos: [doorX + 0.1, 1.35, dz + 1.25], look: [doorX + 0.12, 1.42, dz - 0.15], fov: 55 },
      pov: { pos: [0.1, 0.62, 0.4], look: [doorX, 0.9, dz], fov: 70 },
      room: { pos: [-2.9, 2.4, -3.6], look: [0.3, 0.4, 0.5], fov: 74 },
    },
    spots: {
    door: new THREE.Vector3(doorX, 1.2, -D / 2), window: new THREE.Vector3(doorX + 0.12, 1.45, -D / 2 - 0.35), hall: new THREE.Vector3(doorX, 0, -D / 2 - 1.3),
    hide: new THREE.Vector3(0, 0, -1.2), back: new THREE.Vector3(0, 0, 2.5) } };
}

// Long school hallway (along -z): lockers on both sides, bright ceiling tubes, an EXIT door backlit at the far end.
// props: ['hat', 'radio'] lie on the floor mid-way (story clues). Spots: exit, near, mid, far, props.
export function hallway({ length = 22, props = [] } = {}) {
  const g = new THREE.Group(), W = 3.2, H = 3.0, L = length, wall = '#d9dce6', lower = '#c7b98f';
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(W, L), new THREE.MeshStandardMaterial({ map: tileTex('#b9bdcc', '#9a9fb0', 6), roughness: 0.5, metalness: 0 }));
  floor.material.map.repeat.set(2, 14); floor.rotation.x = -Math.PI / 2; at(floor, 0, 0, -L / 2); floor.receiveShadow = true; g.add(floor);
  const ceil = new THREE.Mesh(new THREE.PlaneGeometry(W, L), mat('#e6e8ef')); ceil.rotation.x = Math.PI / 2; at(ceil, 0, H, -L / 2); g.add(ceil);
  for (const s of [-1, 1]) {
    const w = wallWithHoles(L, H, s > 0 ? [{ x: -L / 2 + 6, w: 1.0, y0: 0, y1: 2.15 }, { x: -L / 2 + 14, w: 1.0, y0: 0, y1: 2.15 }] : [], wall);
    w.rotation.y = s * Math.PI / 2; at(w, s * W / 2, 0, -L / 2); g.add(w);
    const band = rbox(0.02, 1.0, L, lower, 0.002, { outline: 0 }); at(band, s * (W / 2 - 0.07), 0.5, -L / 2); g.add(band);
    const rail = rbox(0.04, 0.05, L, '#2b2d3a', 0.01, { outline: 0 }); at(rail, s * (W / 2 - 0.08), 1.0, -L / 2); g.add(rail);
  }
  // lockers down the left wall, with vents and a few doors ajar
  for (let i = 0; i < Math.floor(L / 0.42) - 2; i++) {
    const lk = new THREE.Group(), z = -0.6 - i * 0.42;
    lk.add(rbox(0.42, 1.85, 0.42, '#5b72b2', 0.012, { outline: 0.004 }));
    for (let v = 0; v < 3; v++) lk.add(at(rbox(0.22, 0.02, 0.01, '#3c4f86', 0.004, { outline: 0 }), 0, 0.72 - v * 0.05, 0.215));
    lk.add(at(rbox(0.03, 0.09, 0.02, '#c9ced8', 0.008, { outline: 0 }), 0.15, 0.05, 0.22));
    lk.rotation.y = Math.PI / 2; at(lk, -W / 2 + 0.25, 0.93, z); g.add(lk);
  }
  // side doors on the right wall
  for (const z of [-6, -14]) {
    const d = rbox(0.06, 2.1, 0.96, '#4e5b8e', 0.01); at(d, W / 2 - 0.05, 1.05, z); g.add(d);
    const win = new THREE.Mesh(new THREE.PlaneGeometry(0.2, 0.6), new THREE.MeshStandardMaterial({ color: '#1a1d2c', roughness: 0.2 })); win.rotation.y = -Math.PI / 2; at(win, W / 2 - 0.09, 1.45, z + 0.2); g.add(win);
  }
  // ceiling tubes: emissive panels down the middle, each with a soft light every few metres
  for (let z = -1.5; z > -L + 1; z -= 2.6) {
    const p = new THREE.Mesh(new THREE.PlaneGeometry(0.5, 1.3), new THREE.MeshStandardMaterial({ color: '#ffffff', emissive: '#eef3ff', emissiveIntensity: 1.4 }));
    p.rotation.x = Math.PI / 2; at(p, 0, H - 0.01, z); g.add(p);
    g.add(at(rbox(0.6, 0.04, 1.4, '#cfd3de', 0.01, { outline: 0.004 }), 0, H - 0.01, z));
  }
  for (let z = -2; z > -L; z -= 5.2) { const l = new THREE.PointLight('#e9efff', 3.2, 7.5, 1.6); at(l, 0, H - 0.35, z); g.add(l); }
  // the EXIT door at the far end, blown-out light behind it (the silhouette stands in front of this)
  const end = wallWithHoles(W, H, [{ x: 0, w: 1.6, y0: 0, y1: 2.2 }], wall); at(end, 0, 0, -L); g.add(end);
  const glow = new THREE.Mesh(new THREE.PlaneGeometry(1.6, 2.2), new THREE.MeshBasicMaterial({ color: '#f4f7ff' })); at(glow, 0, 1.1, -L - 0.3); g.add(glow);
  for (const s of [-1, 1]) g.add(at(rbox(0.1, 2.3, 0.2, '#4f69b3', 0.01), s * 0.85, 1.12, -L + 0.05));
  g.add(at(rbox(1.8, 0.1, 0.2, '#4f69b3', 0.01), 0, 2.25, -L + 0.05));
  const ex = exitSign(); at(ex, 0, 2.6, -L + 0.12); g.add(ex);
  const back = new THREE.SpotLight('#f2f5ff', 22, 12, 0.55, 0.8, 1.3); at(back, 0, 1.6, -L - 0.5); back.target.position.set(0, 0, -L + 8); back.castShadow = true; back.shadow.mapSize.set(1024, 1024); g.add(back, back.target);
  // floor clues
  const mid = -L * 0.55;
  if (props.includes('hat')) {
    const hat = new THREE.Group();
    hat.add(mesh(new THREE.CylinderGeometry(0.13, 0.15, 0.08, 24), '#1d2238'));
    hat.add(at(mesh(new THREE.CylinderGeometry(0.17, 0.17, 0.015, 24), '#151a2c'), 0.04, -0.04, 0.05));
    hat.add(at(rbox(0.05, 0.04, 0.01, '#d6b54a', 0.005, { outline: 0 }), 0, 0.01, 0.14));
    hat.rotation.z = 0.25; at(hat, -0.45, 0.06, mid); g.add(hat);
  }
  if (props.includes('radio')) {
    const r = new THREE.Group(); r.add(rbox(0.07, 0.16, 0.04, '#22232b', 0.012));
    r.add(at(mesh(new THREE.CylinderGeometry(0.006, 0.006, 0.08, 6), '#22232b'), 0.02, 0.12, 0));
    r.add(at(mesh(new THREE.SphereGeometry(0.008, 8, 6), '#ff2a2a', { emissive: '#ff2a2a', outline: 0 }), -0.02, 0.07, 0.022));
    r.rotation.set(-Math.PI / 2, 0, 0.8); at(r, 0.35, 0.025, mid + 0.3); g.add(r);
    const red = new THREE.PointLight('#ff2a2a', 0.15, 0.8); at(red, 0.35, 0.1, mid + 0.3); g.add(red);
  }
  g.add(new THREE.HemisphereLight('#a9b2d8', '#4a4d63', 0.75));
  return { group: g, bg: '#7f88ad', fog: ['#8d96bb', 9, L + 14], bounds: { x: [-W / 2 + 0.45, W / 2 - 0.3], z: [-L + 0.5, 1.5] },
    cams: {
      wide: { pos: [0.25, 1.05, 0.9], look: [0, 1.15, -L], fov: 64 },
      far: { pos: [0, 1.1, -L * 0.4], look: [0, 1.3, -L], fov: 52 },
      props: { pos: [0.1, 0.7, mid + 1.7], look: [-0.05, 0.05, mid], fov: 60 },
      exit: { pos: [0, 1.25, -L * 0.62], look: [0, 1.3, -L], fov: 45 },
    },
    spots: { exit: new THREE.Vector3(0, 1.3, -L), near: new THREE.Vector3(0, 0, -1.5), mid: new THREE.Vector3(0, 0, mid), far: new THREE.Vector3(0, 0, -L + 2.5), props: new THREE.Vector3(0, 0.05, mid), door: new THREE.Vector3(0, 1.3, -L) } };
}


// ---------------------------------------------------------------- basement with a staircase (story 1, ghost meter)
// Basement room x -2.2..2.2, z -0.6..4.6 (level floor); a 1.5 m wide stairwell climbs to -z (12 steps, 0.2 rise, 0.28 run)
// to a landing at y 2.4 with a wooden door in the back wall (z -4.3). Spots: meter, bottom, top, door. Cameras: wide, run, meter, top, down.
// opts: { meterAt: [x,y,z], timeline: { meter: [[t, level 0-5]], burst: t, bulb: [[t, 0..1]], glow: 0|1 } }
const STEP = { n: 12, rise: 0.2, run: 0.28, z0: -0.6 }, LAND_Y = STEP.n * STEP.rise, LAND_Z = STEP.z0 - STEP.n * STEP.run, BZ = -4.3;
export const basementFloorY = (x, z) => z >= STEP.z0 ? 0 : z <= LAND_Z ? LAND_Y : STEP.rise * (Math.floor((STEP.z0 - z) / STEP.run) + 1);

function blockTex() {
  return canvasTex(256, 256, (g, w, h) => {
    g.fillStyle = '#5d6068'; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 900; i++) { g.fillStyle = `rgba(${i % 2 ? 255 : 0},${i % 2 ? 255 : 0},${i % 2 ? 255 : 0},0.04)`; g.fillRect((i * 37) % w, (i * 91) % h, 3, 3); }
    g.strokeStyle = '#3d3f46'; g.lineWidth = 3;
    for (let r = 0; r < 4; r++) { const y = r * h / 4; g.beginPath(); g.moveTo(0, y); g.lineTo(w, y); g.stroke();
      for (let c = 0; c < 2; c++) { const x = (c + (r % 2) * 0.5) * w / 2; g.beginPath(); g.moveTo(x, y); g.lineTo(x, y + h / 4); g.stroke(); } }
  }, { repeat: [3, 1.5] });
}

export function basement({ meterAt = [0, 1.05, 0.7], timeline = {} } = {}) {
  const g = new THREE.Group(), W = 4.4, H = 2.7, SW = 0.75, FZ = 4.6, tl = timeline;
  const wallMat = new THREE.MeshStandardMaterial({ map: blockTex(), roughness: 0.95 });
  const plane = (w, h, x, y, z, ry = 0, m = wallMat) => { const p = new THREE.Mesh(new THREE.PlaneGeometry(w, h), m); p.rotation.y = ry; at(p, x, y, z); p.receiveShadow = true; g.add(p); return p; };
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(W, FZ - STEP.z0), new THREE.MeshStandardMaterial({ color: '#4a4c53', roughness: 0.9 }));
  floor.rotation.x = -Math.PI / 2; at(floor, 0, 0, (FZ + STEP.z0) / 2); floor.receiveShadow = true; g.add(floor);
  const ceil = new THREE.Mesh(new THREE.PlaneGeometry(W, FZ - STEP.z0), mat('#5a5d68')); ceil.rotation.x = Math.PI / 2; at(ceil, 0, H, (FZ + STEP.z0) / 2); g.add(ceil);
  plane(FZ - STEP.z0, H, -W / 2, H / 2, (FZ + STEP.z0) / 2, Math.PI / 2); plane(FZ - STEP.z0, H, W / 2, H / 2, (FZ + STEP.z0) / 2, -Math.PI / 2);
  plane(W, H, 0, H / 2, FZ, Math.PI);
  // front wall of the basement either side of the stairwell mouth
  for (const s of [-1, 1]) plane(W / 2 - SW, H, s * (SW + (W / 2 - SW) / 2), H / 2, STEP.z0);
  // stairwell: two side walls, a sloped ceiling, the stairs and the landing
  const SL = STEP.z0 - BZ, slope = Math.atan2(H + 0.3 - 0, 0) || 0;
  for (const s of [-1, 1]) { const w = plane(SL, LAND_Y + H, s * SW, (LAND_Y + H) / 2, (STEP.z0 + BZ) / 2, -s * Math.PI / 2); w.scale.set(1, 1, 1); }
  const ceilTop = LAND_Y + 2.5, sc = new THREE.Mesh(new THREE.PlaneGeometry(2 * SW, Math.hypot(SL, ceilTop - H)), mat('#34363d'));
  sc.rotation.x = Math.PI / 2 + Math.atan2(ceilTop - H, SL); at(sc, 0, (H + ceilTop) / 2, (STEP.z0 + BZ) / 2); g.add(sc);
  for (let i = 0; i < STEP.n; i++) {
    const y = STEP.rise * (i + 1), z = STEP.z0 - STEP.run * (i + 0.5);
    g.add(at(rbox(2 * SW, STEP.rise, STEP.run, i % 2 ? '#8a6a45' : '#7a5b3a', 0.012, { outline: 0.004 }), 0, y - STEP.rise / 2, z));
  }
  g.add(at(rbox(2 * SW, LAND_Y, -BZ + LAND_Z, '#6d5034', 0.01, { outline: 0.004 }), 0, LAND_Y / 2, (LAND_Z + BZ) / 2));
  { const bm = new THREE.MeshStandardMaterial({ color: '#4c3a28', roughness: 0.9 }), top = LAND_Y + 2.5;  // the wall at the top, with the doorway cut out
    for (const sx of [-1, 1]) plane(0.275, top, sx * 0.6125, top / 2, BZ, 0, bm);
    plane(0.95, top - (LAND_Y + 2.0), 0, (top + LAND_Y + 2.0) / 2, BZ, 0, bm); }
  // the door at the top (hinge group so stage.js can swing it: spec.door [[t, 0..1]])
  const dw = 0.95, dh = 2.0, hinge = at(new THREE.Group(), -dw / 2, LAND_Y, BZ + 0.05); g.add(hinge);
  const leaf = rbox(dw, dh, 0.06, '#6a4a2c', 0.01, { outline: 0.006 }); at(leaf, dw / 2, dh / 2, 0); hinge.add(leaf);
  for (let k = 1; k < 4; k++) hinge.add(at(rbox(0.012, dh - 0.1, 0.07, '#3d2a18', 0.002, { outline: 0 }), k * dw / 4, dh / 2, 0));
  hinge.add(at(mesh(new THREE.SphereGeometry(0.04, 12, 10), '#c7b27a', { outline: 0.004 }), dw - 0.12, 1.0, 0.06));
  for (const s of [-1, 1]) g.add(at(rbox(0.07, dh + 0.1, 0.12, '#33271a', 0.01), s * (dw / 2 + 0.035), LAND_Y + dh / 2, BZ + 0.05));
  g.add(at(rbox(dw + 0.14, 0.07, 0.12, '#33271a', 0.01), 0, LAND_Y + dh + 0.03, BZ + 0.05));
  const behind = new THREE.Mesh(new THREE.PlaneGeometry(dw + 0.5, dh + 0.5), new THREE.MeshBasicMaterial({ color: '#ffe9bd' })); at(behind, 0, LAND_Y + dh / 2, BZ - 0.12); g.add(behind);  // light of the house behind the door
  // dressing: pipes, a water heater, crates, a shelf, a hanging bulb
  for (const [x, y] of [[-1.7, 2.35], [-1.5, 2.45], [1.6, 2.4]]) { const pipe = mesh(new THREE.CylinderGeometry(0.05, 0.05, FZ - STEP.z0, 10), '#7b5d49', { outline: 0.004 }); pipe.rotation.x = Math.PI / 2; at(pipe, x, y, (FZ + STEP.z0) / 2); g.add(pipe); }
  g.add(at(mesh(new THREE.CylinderGeometry(0.34, 0.34, 1.35, 18), '#8e949c', { outline: 0.006 }), -1.75, 0.68, 3.4));
  for (const [x, z, r] of [[1.7, 3.6, 0.2], [1.55, 2.8, -0.3], [1.8, 2.15, 0.1], [-0.9, 4.2, 0.4]]) { const c = rbox(0.6, 0.5, 0.5, '#8c6b44', 0.015, { outline: 0.005 }); c.rotation.y = r; at(c, x, 0.25, z); g.add(c); }
  g.add(at(rbox(0.5, 1.6, 1.4, '#58442f', 0.01), 2.0, 0.8, 0.9));
  const cord = new THREE.Mesh(new THREE.CylinderGeometry(0.004, 0.004, 0.7, 4), mat('#111')); at(cord, 0, H - 0.35, 2.0); g.add(cord);
  const bulbM = new THREE.MeshBasicMaterial({ color: '#ffd9a0' }), bulb = new THREE.Mesh(new THREE.SphereGeometry(0.06, 12, 10), bulbM); at(bulb, 0, H - 0.75, 2.0); g.add(bulb);
  const bulbL = new THREE.PointLight('#ffb866', 7, 10, 1.5); at(bulbL, 0, H - 0.8, 2.0); bulbL.castShadow = true; bulbL.shadow.mapSize.set(1024, 1024); bulbL.shadow.bias = -0.002; g.add(bulbL);
  const stairL = new THREE.PointLight('#ffcf8a', 2.2, 6, 1.6); at(stairL, 0, LAND_Y + 1.8, -2.2); g.add(stairL);  // light leaking from the house at the top
  // a pale cellar window behind the ghost's spot: the silhouette stands in front of it
  const win = new THREE.Mesh(new THREE.PlaneGeometry(1.5, 2.3), new THREE.MeshBasicMaterial({ color: '#5f78b0' })); at(win, 0, 1.2, FZ - 0.02); win.rotation.y = Math.PI; g.add(win);
  const winL = new THREE.PointLight('#8fa8e8', 1.6, 6, 1.6); at(winL, 0, 1.5, FZ - 0.5); g.add(winL);
  g.add(new THREE.HemisphereLight('#7f86a8', '#2f2c33', 1.7));
  // the ghost meter: a black box with five lights (green green yellow orange red) and a small screen
  const meter = new THREE.Group(); at(meter, ...meterAt); meter.rotation.y = Math.PI; g.add(meter);  // its lights face -z (toward the stairs and whoever holds it)
  meter.add(rbox(0.19, 0.3, 0.06, '#15161b', 0.015, { outline: 0.005 }));
  meter.add(at(rbox(0.1, 0.05, 0.01, '#1f3a2a', 0.004, { outline: 0 }), 0, 0.1, 0.033));
  meter.add(at(mesh(new THREE.CylinderGeometry(0.006, 0.006, 0.16, 6), '#15161b'), 0.07, 0.22, 0));
  const COLS = ['#35e06a', '#35e06a', '#ffd23f', '#ff8a2f', '#ff2d2d'], lamps = COLS.map((c, i) => {
    const m = new THREE.MeshBasicMaterial({ color: c }), l = new THREE.Mesh(new THREE.SphereGeometry(0.018, 10, 8), m); at(l, 0, 0.045 - i * 0.04, 0.034); meter.add(l); return m; });
  const glow = new THREE.PointLight('#35e06a', 0.6, 1.5, 2); at(glow, 0, 0.0, 0.2); meter.add(glow);
  const sparks = Array.from({ length: 22 }, (_, k) => { const m = new THREE.Mesh(new THREE.SphereGeometry(0.012, 6, 5), new THREE.MeshBasicMaterial({ color: '#ffd27a', transparent: true })); m.visible = false; g.add(m);
    const a = k * 2.399, v = 0.8 + (k % 5) * 0.35; return { m, vx: Math.cos(a) * v, vy: 0.5 + (k % 4) * 0.5, vz: Math.sin(a) * v * 0.7 + 0.5 }; });
  const kf = (arr, t, def = 0) => { let v = def; for (const [k, val] of arr || []) if (t >= k) v = val; return v; };
  function update(t) {
    const burst = tl.burst ?? 1e9, dead = t >= burst + 0.5, level = dead ? 0 : kf(tl.meter, t, 0);
    const rate = 2 + level * 3.2, tick = (Math.sin(t * rate * 6.283) > 0.1) ? 1 : 0.55;
    lamps.forEach((m, i) => { const on = i < Math.ceil(level) && !dead; m.color.set(COLS[i]).multiplyScalar(on ? tick : 0.06); });
    glow.intensity = dead ? 0 : (level > 0 ? 0.7 * tick : 0.1); glow.color.set(COLS[Math.max(0, Math.min(4, Math.ceil(level) - 1))]);
    const k = t - burst;
    sparks.forEach((s, i) => { s.m.visible = k >= 0 && k < 0.55; if (s.m.visible) { s.m.position.set(meterAt[0] + s.vx * k, meterAt[1] + s.vy * k - 3.2 * k * k, meterAt[2] + s.vz * k); s.m.material.opacity = 1 - k / 0.55; } });
    if (k >= 0 && k < 0.12) { glow.intensity = 6; glow.color.set('#ffb35c'); }
    const b = kf(tl.bulb, t, 1); bulbL.intensity = 7 * b; stairL.intensity = 2.2 * b; bulbM.color.set('#ffd9a0').multiplyScalar(0.15 + 0.85 * b);
    behind.visible = !(tl.hideBehind && t >= tl.hideBehind);
  }
  return { group: g, door: hinge, bg: '#050508', fog: ['#0a0a10', 6, 14], floorY: basementFloorY, update,
    bounds: { x: [-2.0, 2.0], z: [-4.1, 4.4], y: LAND_Y + 2.2 },
    cams: {
      wide: { pos: [0, 0.95, 1.9], look: [0, 1.3, -2.2], fov: 72 },
      run: { pos: [0, 1.0, 0.6], look: [0, 2.6, -4.0], fov: 70 },
      up: { pos: [0.55, 0.9, -0.1], look: [-0.05, LAND_Y - 0.25, -3.1], fov: 70 },
      meter: { pos: [0, 1.1, 1.25], look: [meterAt[0], meterAt[1], meterAt[2]], fov: 42 },
      top: { pos: [0, LAND_Y + 1.1, -3.2], look: [0.05, LAND_Y + 1.05, BZ], fov: 82 },
      down: { pos: [0.1, LAND_Y + 1.35, -3.6], look: [0, 1.4, 3.6], fov: 58 },
    },
    spots: { meter: new THREE.Vector3(...meterAt), door: new THREE.Vector3(0, LAND_Y + 1.1, BZ), bottom: new THREE.Vector3(0, 1.0, 3.0), top: new THREE.Vector3(0, LAND_Y + 1.1, -3.9),
             stairs: new THREE.Vector3(0, 1.2, -2.2), down: new THREE.Vector3(0, 0.9, 3.4) } };
}

export const SETS = { classroom, hallway, basement };
