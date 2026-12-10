// Illustrated look ("pix"): one detailed still per narrated beat, moved like a camera (slow push, pull, pan),
// joined by short cross-dissolves, hard cuts on scares. Seek-style: drawPix(t) depends only on t.
// spec.pics: [{t, src, move?: 'in'|'out'|'left'|'right'|'up'|'down'|'hold', focus?: [x, y] (0-1), cut?: true, shake?: s}]
const MOVES = {  // [zoom start, zoom end, pan x start, pan x end, pan y start, pan y end] (pan in fractions of the spare margin)
  in: [1.04, 1.16, 0, 0, 0, 0], out: [1.16, 1.04, 0, 0, 0, 0], hold: [1.06, 1.09, 0, 0, 0, 0],
  left: [1.14, 1.14, 0.8, -0.8, 0, 0], right: [1.14, 1.14, -0.8, 0.8, 0, 0],
  up: [1.14, 1.14, 0, 0, 0.8, -0.8], down: [1.14, 1.14, 0, 0, -0.8, 0.8],
};
const XF = 0.35;  // cross-dissolve length (s)
const ease = (u) => u * u * (3 - 2 * u);
const clamp01 = (x) => Math.max(0, Math.min(1, x));

export async function loadPics(spec) {
  const imgs = {};
  await Promise.all([...new Set(spec.pics.map(p => p.src))].map(src => new Promise((ok, bad) => {
    const im = new Image(); im.onload = () => { imgs[src] = im; ok(); }; im.onerror = () => bad(new Error('picture missing: ' + src)); im.src = '/' + src;
  })));
  return imgs;
}

function paint(ctx, im, p, t, t1, W, H) {
  const [z0, z1, x0, x1, y0, y1] = MOVES[p.move || 'in'] || MOVES.in;
  const u = ease(clamp01((t - p.t) / Math.max(0.5, t1 - p.t)));
  const z = z0 + (z1 - z0) * u, cover = Math.max(W / im.width, H / im.height) * z;
  const w = im.width * cover, h = im.height * cover, [fx, fy] = p.focus || [0.5, 0.5];
  // centre on the focus point, slide by the pan (a share of the spare margin), never past the picture's edge
  let x = W / 2 - fx * w + ((w - W) / 2) * (x0 + (x1 - x0) * u), y = H / 2 - fy * h + ((h - H) / 2) * (y0 + (y1 - y0) * u);
  x = Math.min(0, Math.max(W - w, x)); y = Math.min(0, Math.max(H - h, y));
  if (p.shake && t - p.t < p.shake) {  // a short jolt on a scare only, decaying to still
    const k = (1 - (t - p.t) / p.shake) * 14 * W / 1080;
    x += Math.sin(t * 91) * k; y += Math.cos(t * 77) * k;
  }
  ctx.drawImage(im, x, y, w, h);
}

export function drawPix(ctx, spec, imgs, t, W, H) {
  const P = spec.pics;
  let i = 0; while (i + 1 < P.length && P[i + 1].t <= t) i++;
  const end = (k) => (P[k + 1] ? P[k + 1].t + XF : spec.duration);
  ctx.imageSmoothingQuality = 'high';
  ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H);
  const a = P[i].cut || i === 0 ? 1 : clamp01((t - P[i].t) / XF);
  if (a < 1) paint(ctx, imgs[P[i - 1].src], P[i - 1], t, end(i - 1), W, H);
  ctx.globalAlpha = a; paint(ctx, imgs[P[i].src], P[i], t, end(i), W, H); ctx.globalAlpha = 1;
  for (const e of spec.events || []) {  // light events act on the picture: dim, red wash, flicker
    const until = e.until ?? e.t + 1;
    if (t < e.t || t >= until) continue;
    if (e.type === 'dim') { ctx.fillStyle = `rgba(0,0,0,${0.55 * (e.level ?? 0.7)})`; ctx.fillRect(0, 0, W, H); }
    if (e.type === 'red') { ctx.save(); ctx.globalCompositeOperation = 'multiply'; ctx.globalAlpha = clamp01((t - e.t) / (e.ramp || 0.1)) * 0.8; ctx.fillStyle = '#ff3030'; ctx.fillRect(0, 0, W, H); ctx.restore(); }
    if (e.type === 'flicker' && Math.sin(t * 53) * Math.sin(t * 17.3) > 0.3) { ctx.fillStyle = 'rgba(0,0,0,0.55)'; ctx.fillRect(0, 0, W, H); }
    if (e.type === 'off') { ctx.fillStyle = 'rgba(0,0,0,0.35)'; ctx.fillRect(0, 0, W, H); }
  }
}
