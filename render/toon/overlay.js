// On-screen layer for the toon format (see STYLE_BLUEPRINT.md section 2):
//   speaker-coloured subtitles mid-screen, the "PART N / You chose: X" card, clue cards, an optional time stamp,
//   and the end-of-part question. Everything is drawn on a 2D canvas over the finished 3D frame.
const FONT = "'HF Brand', 'Arial Black', sans-serif";
const ease = (x) => 1 - Math.pow(1 - Math.min(1, Math.max(0, x)), 3);
const pop = (t, t0, dur = 0.25) => { const k = Math.min(1, Math.max(0, (t - t0) / dur)); return k < 1 ? 0.6 + 0.4 * ease(k) + Math.sin(k * Math.PI) * 0.12 : 1; };

function roundRect(ctx, x, y, w, h, r) { ctx.beginPath(); ctx.roundRect(x, y, w, h, r); }

// Small black chip above the line for a voice you can't see ("POLICE RADIO"); it lands 6 frames after the line starts.
function tagChip(ctx, text, y, W) {
  const sz = Math.round(W * 0.034); ctx.save(); ctx.font = `${sz}px ${FONT}`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  const w = ctx.measureText(text).width + sz * 1.4, h = sz * 1.7;
  roundRect(ctx, W / 2 - w / 2, y - h / 2, w, h, h * 0.3); ctx.fillStyle = 'rgba(8,8,12,0.92)'; ctx.fill();
  ctx.fillStyle = '#ffffff'; ctx.fillText(text, W / 2, y + 1); ctx.restore();
}

// Words of the current line, shown 1-4 at a time like the reference ("It has all their" ... "voices now.").
// lines: [{ who, t0, t1, words: [{ w, t0, t1 }] }]; colors: { who: '#hex' }
function subtitles(ctx, lines, colors, t, W, H) {
  const line = lines.find(l => t >= l.t0 && t < l.t1 + 0.15);
  if (!line) return;
  const words = line.words?.length ? line.words : [{ w: line.text, t0: line.t0, t1: line.t1 }];
  const chunks = []; let cur = [];
  for (const w of words) { cur.push(w); if (cur.length >= 3 || /[.!?,]$/.test(w.w)) { chunks.push(cur); cur = []; } }
  if (cur.length) chunks.push(cur);
  const chunk = chunks.find((c, i) => t < (chunks[i + 1]?.[0].t0 ?? Infinity)) || chunks[chunks.length - 1];
  const text = chunk.map(w => w.w).join(' ');
  const size = Math.round(W * 0.072);
  ctx.save(); ctx.font = `${size}px ${FONT}`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  const s = pop(t, chunk[0].t0, 0.16), x = W / 2, y = H * 0.6;
  if (line.tag && t >= line.t0 + 0.25) tagChip(ctx, line.tag, y - size * 1.05, W);
  ctx.translate(x, y); ctx.scale(s, s);
  ctx.lineJoin = 'round'; ctx.lineWidth = size * 0.24; ctx.strokeStyle = 'rgba(12,10,20,0.95)'; ctx.strokeText(text, 0, 0);
  ctx.fillStyle = colors[line.who] || '#ffffff'; ctx.fillText(text, 0, 0);
  ctx.restore();
}

// "PART 5" + "You chose: WAIT" (top left, first few seconds)
function partCard(ctx, part, chose, t, W, H) {
  if (!part || t > 3.4) return;
  const a = Math.min(1, t / 0.2) * Math.min(1, (3.4 - t) / 0.3);
  ctx.save(); ctx.globalAlpha = a; ctx.textBaseline = 'alphabetic'; ctx.lineJoin = 'round';
  const big = Math.round(W * 0.085), x = W * 0.06, y = H * 0.085;
  ctx.font = `${big}px ${FONT}`; ctx.lineWidth = big * 0.18; ctx.strokeStyle = 'rgba(10,8,16,0.9)';
  ctx.strokeText(`PART ${part}`, x, y); ctx.fillStyle = '#ffffff'; ctx.fillText(`PART ${part}`, x, y);
  if (chose) {
    const sm = Math.round(W * 0.042); ctx.font = `${sm}px ${FONT}`; ctx.lineWidth = sm * 0.22;
    const pre = 'You chose: ', yy = y + sm * 1.45;
    ctx.strokeText(pre + chose, x, yy); ctx.fillStyle = '#ffffff'; ctx.fillText(pre, x, yy);
    ctx.fillStyle = '#ff3b3b'; ctx.fillText(chose, x + ctx.measureText(pre).width, yy);
  }
  ctx.restore();
}

// Clue card: white rounded pop-up near the top. { t0, t1, icon: 'Z', title: 'Sign at the door', text: "it's", key: 'Zoe' }
function clueCard(ctx, cards, t, W, H) {
  const c = (cards || []).find(c => t >= c.t0 && t < c.t1);
  if (!c) return;
  const fadeIn = Math.min(1, (t - c.t0) / 0.33), fadeOut = Math.min(1, (c.t1 - t) / 0.25);  // reference: ~8 frames in, ~6 out
  const s = pop(t, c.t0, 0.22), w = W * 0.66, h = W * 0.19, x = W * 0.06, y = H * 0.1;
  ctx.save(); ctx.globalAlpha = Math.min(fadeIn, fadeOut); ctx.translate(x + w / 2, y + h / 2); ctx.scale(s, s); ctx.translate(-w / 2, -h / 2);
  ctx.shadowColor = 'rgba(0,0,0,0.35)'; ctx.shadowBlur = W * 0.02; ctx.shadowOffsetY = W * 0.008;
  roundRect(ctx, 0, 0, w, h, W * 0.03); ctx.fillStyle = '#fbfaf6'; ctx.fill(); ctx.shadowColor = 'transparent';
  ctx.lineWidth = W * 0.006; ctx.strokeStyle = '#17151d'; ctx.stroke();
  const r = h * 0.17, cx = w * 0.08, cy = h * 0.3;
  ctx.beginPath(); ctx.arc(cx, cy, r, 0, 7); ctx.fillStyle = c.iconColor || '#ff6b9a'; ctx.fill(); ctx.stroke();
  ctx.fillStyle = '#17151d'; ctx.font = `${Math.round(r * 1.2)}px ${FONT}`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(c.icon || '!', cx, cy + 1);
  ctx.textAlign = 'left'; ctx.font = `${Math.round(h * 0.17)}px ${FONT}`; ctx.fillText(c.title, cx + r * 1.7, cy);
  let big = Math.round(h * 0.27); ctx.font = `${big}px ${FONT}`; const ty = h * 0.68;
  const need = ctx.measureText(c.text + ' ' + (c.key || '')).width, room = w * 0.9; if (need > room) { big = Math.floor(big * room / need); ctx.font = `${big}px ${FONT}`; }  // long cards shrink to fit
  ctx.fillText(c.text + ' ', w * 0.05, ty);
  if (c.key) { ctx.fillStyle = '#e0242b'; ctx.fillText(c.key, w * 0.05 + ctx.measureText(c.text + ' ').width, ty); }
  ctx.restore();
}

// Time stamp HUD: "FRIDAY · 1:15 AM" (top left, small, whole video)
function stamp(ctx, text, W, H) {
  if (!text) return;
  const sz = Math.round(W * 0.03); ctx.save(); ctx.font = `${sz}px ${FONT}`; ctx.textBaseline = 'top';
  const [day, time] = text.split('·').map(s => s.trim());
  ctx.lineWidth = sz * 0.25; ctx.strokeStyle = 'rgba(8,8,14,0.85)'; ctx.lineJoin = 'round';
  const x = W * 0.05, y = H * 0.035; ctx.strokeText(text, x, y);
  ctx.fillStyle = '#ffffff'; ctx.fillText(day + ' · ', x, y); ctx.fillStyle = '#ffd34d'; ctx.fillText(time || '', x + ctx.measureText(day + ' · ').width, y);
  ctx.restore();
}

// End of a part, like the reference: the last frame freezes and blurs (page.html), then the question and two pill
// buttons appear one after another ~0.3 s apart: headline, green A + reason, yellow OR, red B + reason, "Comment for Part N".
// { t0, a: 'RUN', b: 'FREEZE', next: 6, aWhy?: 'the exit is right behind it.', bWhy?: "it can't see. don't make a sound." }
function choiceCard(ctx, ch, t, W, H) {
  if (!ch || t < ch.t0) return;
  const d = t - ch.t0, STEP = 0.3, fade = (at, dur = 0.2) => ease((d - at) / dur);
  ctx.save(); ctx.fillStyle = `rgba(6,5,12,${0.35 * Math.min(1, d / 0.2)})`; ctx.fillRect(0, 0, W, H);
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.lineJoin = 'round';
  const text = (txt, x, y, col, size, a, stroke = true) => {
    ctx.globalAlpha = a; ctx.font = `${size}px ${FONT}`;
    if (stroke) { ctx.lineWidth = size * 0.2; ctx.strokeStyle = '#0b0a12'; ctx.strokeText(txt, x, y); }
    ctx.fillStyle = col; ctx.fillText(txt, x, y);
  };
  const fit = (txt, size, maxW) => { ctx.font = `${size}px ${FONT}`; const w = ctx.measureText(txt).width; return w > maxW ? Math.floor(size * maxW / w) : size; };
  const pill = (label, why, y, col, at) => {
    const a = fade(at), s = 0.85 + 0.15 * a, w = W * 0.8, h = H * 0.075;
    ctx.save(); ctx.globalAlpha = a; ctx.translate(W / 2, y); ctx.scale(s, s);
    ctx.shadowColor = 'rgba(0,0,0,0.4)'; ctx.shadowBlur = W * 0.02; ctx.shadowOffsetY = W * 0.008;
    roundRect(ctx, -w / 2, -h / 2, w, h, h / 2); ctx.fillStyle = col; ctx.fill(); ctx.shadowColor = 'transparent';
    ctx.lineWidth = W * 0.006; ctx.strokeStyle = 'rgba(255,255,255,0.85)'; ctx.stroke();
    ctx.restore();
    text(label, W / 2, y + h * 0.03, '#ffffff', Math.round(h * 0.55), a);
    if (why) { const sz = fit(why, Math.round(W * 0.042), W * 0.86); text(why, W / 2, y + h * 0.95, '#ffffff', sz, a); }
  };
  text('WHAT WOULD', W / 2, H * 0.2, '#ffffff', Math.round(W * 0.11), fade(0));
  text('YOU DO?', W / 2, H * 0.2 + W * 0.125, '#ffffff', Math.round(W * 0.11), fade(0));
  pill(ch.a, ch.aWhy, H * 0.43, '#1fae55', STEP);
  text('OR', W / 2, H * 0.565, '#ffd34d', Math.round(W * 0.07), fade(STEP * 2));
  pill(ch.b, ch.bWhy, H * 0.67, '#e23a3a', STEP * 3);
  const a4 = fade(STEP * 4), sz = Math.round(W * 0.055), pre = 'Comment for ', part = `Part ${ch.next}`, post = ' \u2193';
  ctx.font = `${sz}px ${FONT}`; ctx.textAlign = 'left';
  const w1 = ctx.measureText(pre).width, w2 = ctx.measureText(part).width, w3 = ctx.measureText(post).width, x0 = (W - w1 - w2 - w3) / 2, y = H * 0.82;
  text(pre, x0, y, '#ffffff', sz, a4); text(part, x0 + w1, y, '#ffd34d', sz, a4); text(post, x0 + w1 + w2, y, '#ffffff', sz, a4);
  ctx.restore();
}

export function drawToonOverlay(ctx, spec, t, W, H) {
  stamp(ctx, spec.stamp, W, H);
  partCard(ctx, spec.part, spec.chose, t, W, H);
  if (!(spec.choice && t >= spec.choice.t0)) clueCard(ctx, spec.cards, t, W, H);
  if (!(spec.choice && t >= spec.choice.t0)) subtitles(ctx, spec.lines || [], spec.colors || {}, t, W, H);
  choiceCard(ctx, spec.choice, t, W, H);
}
