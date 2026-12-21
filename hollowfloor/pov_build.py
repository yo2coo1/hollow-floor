"""First-person POV episode builder: dialogue -> per-line voices -> word timings -> one continuous take (render/pov).

Episode JSON (no narrator: "you" are the camera and speak as one of the cast; "you": "guard" names that role):
  cast:   {who: {voice, pitch, speed, sub (caption colour), look: {...}, dress?, kind?: 'monster', form?, body?}}
  lines:  [{who, say, mood?, gap? | at?}]       at = fixed start time (seconds or a reference)
  pov:    {walk, look, shake, jolts, beam, leftHand, stage, moves, faces, grabs, reach, fx, ...}  (see render/pov/pov.js)
  sound:  {beds: [...], cues: [{name, t, gain, hit?}], surface: 'step_tile', step_gain}
  overlay: {clock: [[t, place, time]], choice: {a, b, next, t0?}}
Times anywhere may be numbers or references: "L3" start of line 3, "L3e" its end, "w:word" first time it's spoken,
"end" end of the last line, each with an optional +/- offset ("L3e+0.4").
Footfalls are computed here from the walk path and passed to both the picture (head bob) and the sound (steps),
so every step you hear is a step you see.
"""
import json
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from . import pov_director, sound
from .config import CONFIG, ROOT
from .toon_build import SR, resolve, synth_lines


def _smooth(x):
    x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)


def kf(keys, t):
    """Same eased key interpolation as pov.js kf()."""
    if t <= keys[0][0]:
        return keys[0][1:]
    for a, b in zip(keys, keys[1:]):
        if t < b[0]:
            k = _smooth((t - a[0]) / (b[0] - a[0]))
            return [va + (vb - va) * k for va, vb in zip(a[1:], b[1:])]
    return keys[-1][1:]


def lin(keys, t):
    """Same straight-line interpolation as pov.js lin() (the walk path)."""
    if t <= keys[0][0]:
        return keys[0][1:]
    for a, b in zip(keys, keys[1:]):
        if t < b[0]:
            k = (t - a[0]) / (b[0] - a[0])
            return [va + (vb - va) * k for va, vb in zip(a[1:], b[1:])]
    return keys[-1][1:]


def footfalls(walk, duration, dt=1 / 240):
    """Step times along the walk: a step every ~0.55 s walking, ~0.3 s running, none while standing."""
    steps, phase, last = [], 0.0, None
    for i in range(int(duration / dt)):
        t = i * dt
        a, b = lin(walk, t), lin(walk, t + dt)
        v = float(np.hypot(b[0] - a[0], b[1] - a[1]) / dt)
        if v < 0.25:
            phase = 0.0; continue
        rate = 1.8 if v < 1.8 else 1.8 + min(1.6, (v - 1.8) * 0.9)  # steps per second
        phase += rate * dt
        if phase >= 1 or last is None:
            if last is None or t - last > 0.2:
                steps.append(round(t, 3)); last = t
            phase = 0.0 if phase < 1 else phase - 1
    return steps


def best_frames(scene):
    """Moments (seconds, best first) where the monster's face is big, facing us, near the middle and lit: free, no AI. [] if it never shows."""
    try:
        r = subprocess.run(["node", str(ROOT / "render/render.js"), str(scene), "x", "--best"], capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        return []
    m = re.search(r"^BEST (.*)$", r.stdout, re.M)
    return [c["t"] for c in json.loads(m[1])] if m else []


def build(ep_path, out_mp4, scale=1.0, still=None):
    ep = json.loads(Path(ep_path).read_text(encoding="utf-8"))
    out = Path(out_mp4); work = out.with_suffix(""); work.mkdir(parents=True, exist_ok=True)
    if "beats" in ep:  # written as story beats: the director lays out the lines, then the camera from the voiced timings
        ep["lines"] = pov_director.lines(ep)
    track, lines, words, end = synth_lines(ep, work)
    if "beats" in ep:
        ep["pov"], ep["sound"], ep["overlay"] = pov_director.stage(ep, lines)
    R = lambda o: resolve(o, lines, words, end)
    ov = R(ep.get("overlay", {}))
    ov["colors"] = {who: c.get("sub", "#ffffff") for who, c in ep["cast"].items()}
    tail = ep.get("tail", 0.8)
    card = ov.get("choice") or ov.get("endCard")
    if card:
        card.setdefault("t0", round(end + tail, 2))
    duration = round(max((card or {}).get("t0", end) + ep.get("card_seconds", 3.5), end + 1.0), 2)
    pov = R(ep.get("pov", {}))
    steps = footfalls(pov["walk"], duration) if pov.get("walk") else []
    # mouth movement: loudness of the voice track per frame; pov.js opens the mouth only inside the speaker's words
    x, _ = sf.read(track, dtype="float32")
    fps = CONFIG.get("render", {}).get("fps", 24)
    hop = SR // fps
    env = [float(np.sqrt(np.mean(x[i:i + hop] ** 2))) for i in range(0, len(x), hop)]
    peak = max(1e-6, float(np.percentile(env, 95)))
    env = [round(min(1.0, e / peak) ** 0.7, 3) for e in env]
    cast = {who: {k: c[k] for k in ("look", "dress", "kind", "scale", "form", "body") if k in c} for who, c in ep["cast"].items() if who != ep.get("you")}
    spec = {"engine": "pov", "duration": duration, "fps": fps, **pov, "steps": steps, "cast": cast,
            "lines": lines, "env": env, "envFps": fps, "overlay": ov, "exposure": ep.get("exposure", 1.5),
            "quality": ep.get("quality", {"scale": 1, "bloom": True})}
    (work / "scene.pov.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
    if still is not None:
        subprocess.run(["node", str(ROOT / "render/render.js"), str(work / "scene.pov.json"), str(out), "--still", str(still[0]), still[1]], check=True, timeout=900)
        return {"still": still[1]}
    # sound: quiet room tone, a footstep on every footfall, the story's cues; hits get a short planned silence before them
    snd = R(ep.get("sound", {}))
    surf = snd.get("surface", "step_tile")
    cues = [{"name": surf, "t": t, "gain": snd.get("step_gain", 0.32)} for t in steps]
    for c in snd.get("cues", []):  # {"until", "every"}: a run of the same sound (his pounding steps)
        if "until" in c:
            cues += [{**{k: v for k, v in c.items() if k not in ("until", "every")}, "t": round(float(t), 3)} for t in np.arange(c["t"], c["until"], c.get("every", 0.4))]
        else:
            cues.append(c)
    hits = [c["t"] for c in cues if c.get("hit")]
    plan = {"duration": duration, "beds": snd.get("beds", ["bed_room"]), "hums": [], "cues": sorted(cues, key=lambda c: c["t"]),
            "silences": [[round(h - 0.45, 3), round(h, 3)] for h in hits], "hits": hits, "salt": ep.get("salt", 0)}
    mix = work / "mix.wav"
    sound.mix(track, mix, plan, voice_meta="chatterbox: per-line roles")
    # what the quality gate reads: captions (word timings), jolts (a POV scare lands on a flinch, not on a cut)
    (work / "scene.resolved.json").write_text(json.dumps({"duration": duration, "fps": fps, "captions": words, "events": [],
                                                          "jolts": spec.get("jolts", []), "engine": "pov"}, indent=1), encoding="utf-8")
    subprocess.run(["node", str(ROOT / "render/render.js"), str(work / "scene.pov.json"), str(out), "--audio", str(mix), "--scale", str(scale)], check=True, timeout=3000)  # a hung renderer fails the step in 50 min instead of holding the line for hours
    j = spec.get("jolts") or [2.0]  # thumbnails: the first scare's face, and the last scare a moment later
    thumbs = [round(min(j[0] + 0.8, end), 2), round(min(j[-1] + 2.5, end), 2)]
    best = best_frames(work / "scene.pov.json")  # the monster's best close-up beats the scare-time guess above
    if best:
        thumbs = (best + thumbs)[:2]
    return {"video": str(out), "seconds": duration, "lines": len(lines), "work": str(work), "thumbs": thumbs, "cover": thumbs[0]}


if __name__ == "__main__":
    import sys
    print(build(sys.argv[1], sys.argv[2], *( [float(sys.argv[3])] if len(sys.argv) > 3 else [])))
