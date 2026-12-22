// On-screen layer for the POV format: a small story clock at the top, small speaker-coloured captions mid-screen,
// and the end card ("WHAT WOULD YOU DO?" + two option buttons + "PART 2 · FOLLOW").
//   spec: { clock: [[t, 'WAX MUSEUM', '10:00 PM']], colors: { who: '#hex' }, lines, choice: { t0, a, b, next } }
const FONT = "'HF Brand', 'Arial Black', sans-serif";
const ease = (x) => 1 - Math.pow(1 - Math.min(1, Math.max(0, x)), 3);

function clock(ctx, keys, t, W, H) {
  let cur = null; for (const k of keys || []) if (t >= k[0]) cur = k; if (!cur) return;
  const sz = Math.round(W * 0.028 * (cur[3] || 1)); ctx.save(); ctx.font = `${sz}px ${FONT}`; ctx.textAlign = 'center'; ctx.textBaseline = 'top';
  const text = `${cur[1]} · ${cur[2]}`, y = H * 0.03;
  ctx.lineJoin = 'round'; ctx.lineWidth = sz * 0.3; ctx.strokeStyle = 'rgba(8,8,14,0.8)'; ctx.strokeText(text, W / 2, y);
  ctx.fillStyle = '#ffffff'; ctx.fillText(text, W / 2, y); ctx.restore();
}

// 1-4 words at a time, from the word timings, in the speaker's colour
function captions(ctx, lines, colors, t, W, H) {
  const line = lines.find(l => t >= l.t0 - 0.05 && t < l.t1 + 0.25);
  if (!line) return;
  const words = line.words?.length ? line.words : [{ w: line.text, t0: line.t0, t1: line.t1 }];
  const chunks = []; let cur = [];
  for (const w of words) { cur.push(w); if (cur.length >= 4 || /[.!?,—…]$/.test(w.w)) { chunks.push(cur); cur = []; } }
  if (cur.length) chunks.push(cur);
  const chunk = chunks.find((c, i) => t < (chunks[i + 1]?.[0].t0 ?? Infinity)) || chunks[chunks.length - 1];
  const text = chunk.map(w => w.w).join(' ');
  const size = Math.round(W * 0.05);
  ctx.save(); ctx.font = `${size}px ${FONT}`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  const k = Math.min(1, (t - chunk[0].t0 + 0.05) / 0.12), s = 0.85 + 0.15 * ease(k);
  ctx.translate(W / 2, H * 0.6); ctx.scale(s, s);
  ctx.lineJoin = 'round'; ctx.lineWidth = size * 0.26; ctx.strokeStyle = 'rgba(10,8,18,0.95)'; ctx.strokeText(text, 0, 0);
  ctx.fillStyle = colors[line.who] || '#ffffff'; ctx.fillText(text, 0, 0);
  ctx.restore();
}

function button(ctx, x, y, w, h, fill, text, size) {
  ctx.beginPath(); ctx.roundRect(x - w / 2, y - h / 2, w, h, h * 0.22); ctx.fillStyle = fill; ctx.fill();
  ctx.lineWidth = size * 0.12; ctx.strokeStyle = 'rgba(255,255,255,0.85)'; ctx.stroke();
  ctx.font = `${size}px ${FONT}`; const tw = ctx.measureText(text).width; if (tw > w * 0.92) ctx.font = `${Math.floor(size * w * 0.92 / tw)}px ${FONT}`;   // long options shrink to fit
  ctx.fillStyle = '#ffffff'; ctx.fillText(text, x, y + 1);
}

function choiceCard(ctx, ch, t, W, H) {
  if (!ch || t < ch.t0) return;
  const k = ease((t - ch.t0) / 0.3);
  ctx.save(); ctx.fillStyle = `rgba(8,8,16,${0.62 * k})`; ctx.fillRect(0, 0, W, H);
  ctx.globalAlpha = k; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.lineJoin = 'round';
  const big = Math.round(W * 0.085), y = H * 0.4;
  ctx.font = `${big}px ${FONT}`; ctx.lineWidth = big * 0.18; ctx.strokeStyle = '#0b0a12';
  for (const [i, l] of ['WHAT WOULD', 'YOU DO?'].entries()) { ctx.strokeText(l, W / 2, y + i * big * 1.05); ctx.fillStyle = '#ffffff'; ctx.fillText(l, W / 2, y + i * big * 1.05); }
  let qy = y + big * 1.9;
  if (ch.q) {   // the dilemma in one line or two, small, under the title
    const qs = Math.round(W * 0.036); ctx.font = `${qs}px ${FONT}`; ctx.lineWidth = qs * 0.25;
    const words = ch.q.split(' '), rows = ['']; for (const w of words) { const r = rows[rows.length - 1]; if (ctx.measureText(r + ' ' + w).width > W * 0.82 && r) rows.push(w); else rows[rows.length - 1] = (r ? r + ' ' : '') + w; }
    rows.forEach((r, i) => { ctx.strokeText(r, W / 2, qy + i * qs * 1.3); ctx.fillStyle = '#e8e8f0'; ctx.fillText(r, W / 2, qy + i * qs * 1.3); });
    qy += rows.length * qs * 1.3;
  }
  const bs = Math.round(W * 0.045), bw = W * 0.86, bh = bs * 2.1, by = qy + bh * 0.9;
  button(ctx, W / 2, by, bw, bh, '#d8262f', ch.a, bs);
  button(ctx, W / 2, by + bh * 1.35, bw, bh, '#2756d8', ch.b, bs);
  const sm = Math.round(W * 0.034); ctx.font = `${sm}px ${FONT}`; ctx.fillStyle = '#ffd34d';
  ctx.fillText(ch.tag || `PART ${ch.next || 2}  ·  FOLLOW`, W / 2, by + bh * 2.55);
  ctx.restore();
}

function endCard(ctx, ec, t, W, H) {   // Part 2: what you chose, THE END, and a reason to follow
  if (!ec || t < ec.t0) return;
  const k = ease((t - ec.t0) / 0.3);
  ctx.save(); ctx.fillStyle = `rgba(8,8,16,${0.7 * k})`; ctx.fillRect(0, 0, W, H);
  ctx.globalAlpha = k; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.lineJoin = 'round';
  const sm = Math.round(W * 0.04), big = Math.round(W * 0.1), y = H * 0.42;
  if (ec.chose) { ctx.font = `${sm}px ${FONT}`; ctx.fillStyle = '#e8e8f0'; ctx.fillText(`YOU CHOSE: ${ec.chose}`, W / 2, y - big * 1.1); }
  ctx.font = `${big}px ${FONT}`; ctx.lineWidth = big * 0.18; ctx.strokeStyle = '#0b0a12';
  ctx.strokeText(ec.title || 'THE END?', W / 2, y); ctx.fillStyle = '#ffffff'; ctx.fillText(ec.title || 'THE END?', W / 2, y);
  ctx.font = `${sm}px ${FONT}`; ctx.fillStyle = '#ffd34d'; ctx.fillText(ec.tag || 'FOLLOW FOR THE NEXT STORY', W / 2, y + big * 1.2);
  ctx.restore();
}

export function drawThumb(ctx, th, W, H) {   // thumbnail: grade + vignette, 2-4 huge words low in the safe zone (clear of TikTok/Shorts buttons), PART badge
  ctx.save(); ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.lineJoin = 'round';
  const v = ctx.createRadialGradient(W / 2, H * 0.42, W * 0.35, W / 2, H * 0.42, H * 0.7); v.addColorStop(0, 'rgba(0,0,0,0)'); v.addColorStop(1, 'rgba(20,0,0,0.65)');
  ctx.fillStyle = v; ctx.fillRect(0, 0, W, H);   // dark red edges pull the eye to the face
  const g = ctx.createLinearGradient(0, H * 0.5, 0, H * 0.9); g.addColorStop(0, 'rgba(0,0,0,0)'); g.addColorStop(1, 'rgba(0,0,0,0.8)');
  ctx.fillStyle = g; ctx.fillRect(0, H * 0.5, W, H * 0.4);
  const words = (th.text || '').toUpperCase().split(' ').filter(Boolean), rows = [];
  for (const w of words) { const r = rows[rows.length - 1]; if (!r || (r + ' ' + w).length > 9) rows.push(w); else rows[rows.length - 1] = r + ' ' + w; }
  const longest = Math.max(...rows.map(r => r.length), 1), big = Math.round(Math.min(W * 0.17, W * 0.94 / (longest * 0.78)));
  ctx.font = `${big}px ${FONT}`; ctx.lineWidth = big * 0.22; ctx.strokeStyle = '#080808';
  rows.forEach((r, i) => { const y = H * 0.7 + (i - (rows.length - 1) / 2) * big * 1.05, last = i === rows.length - 1;
    ctx.strokeText(r, W / 2, y); ctx.shadowColor = last ? 'rgba(255,30,30,0.9)' : 'rgba(0,0,0,0)'; ctx.shadowBlur = big * 0.35;
    ctx.fillStyle = last ? '#ff3b3b' : '#ffffff'; ctx.fillText(r, W / 2, y); ctx.shadowBlur = 0; });
  if (th.badge) { const s = Math.round(W * 0.05); ctx.font = `${s}px ${FONT}`; const w = ctx.measureText(th.badge).width + s * 1.8;
    ctx.beginPath(); ctx.roundRect(W / 2 - w / 2, H * 0.13 - s, w, s * 2, s * 0.5); ctx.fillStyle = '#d8262f'; ctx.fill(); ctx.lineWidth = s * 0.12; ctx.strokeStyle = '#fff'; ctx.stroke(); ctx.fillStyle = '#fff'; ctx.fillText(th.badge, W / 2, H * 0.13 + 1); }
  // series mark: every thumbnail carries the channel name, so the profile grid reads as one show
  const st = th.style || 'frame', m = Math.round(W * 0.03); ctx.font = `${m}px ${FONT}`; ctx.fillStyle = 'rgba(255,255,255,0.85)'; ctx.lineWidth = m * 0.25; ctx.strokeStyle = '#000';
  if (st === 'frame') { ctx.lineWidth = W * 0.022; ctx.strokeStyle = '#c4161c'; ctx.strokeRect(W * 0.011, W * 0.011, W * 0.978, H - W * 0.022); }
  if (st === 'bar') { ctx.fillStyle = '#000'; ctx.fillRect(0, H * 0.9, W, H * 0.1); ctx.fillStyle = '#c4161c'; ctx.fillRect(0, H * 0.9, W, H * 0.006); }
  ctx.font = `${m}px ${FONT}`; ctx.fillStyle = st === 'bar' ? '#ffffff' : 'rgba(255,255,255,0.85)'; ctx.textAlign = 'center';
  const tag = 'HOLLOW FLOOR' + (th.ep ? ' · EP ' + th.ep : ''), ty = st === 'bar' ? H * 0.95 : H * 0.955;
  if (st !== 'bar') ctx.strokeText(tag, W / 2, ty); ctx.fillText(tag, W / 2, ty);
  ctx.restore();
}

export function drawPovOverlay(ctx, spec, t, W, H) {
  const end = (spec.choice && t >= spec.choice.t0) || (spec.endCard && t >= spec.endCard.t0);
  if (!end) clock(ctx, spec.clock, t, W, H);
  if (!end) captions(ctx, spec.lines || [], spec.colors || {}, t, W, H);
  choiceCard(ctx, spec.choice, t, W, H);
  endCard(ctx, spec.endCard, t, W, H);
}
