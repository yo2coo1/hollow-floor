"""Sound design v3: shot list -> sound list -> mix. Sounds come from the Earshot library in sfx/ (see scripts/make_sfx_library.py
and CREDITS.md); a few electrical hums stay synthesized in audio.py.
  plan(scene, markers, fps)  -> the sound list: beds, cues (each placed by its measured sync point), planned silences
  mix(voice_wav, out_wav, plan, duration) -> mix.wav, plus stems for the quality gate and soundplan.json"""
import json
import math
import re
import zlib
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfilt

from . import audio
from .config import CONFIG, ROOT

SR = audio.SR
LIB = ROOT / "sfx"
SILENCE = 0.7          # planned silence before each scare hit (s)
STEP_PERIOD = math.pi / 9  # render/lib.js swings legs with sin(9t): one foot plant every pi/9 s
LEGACY = {"creak": ["floor_creak", "door_creak"], "knock": ["knock", "knock_hollow"], "ring": ["phone_ring"]}
SURFACES = [(r"home|house|apartment|cabin|attic|bedroom|kitchen|hallway|cottage|farmhouse|church", "step_wood"),
            (r"snow|ice|frozen", "step_snow"), (r"forest|woods|trail|camp", "step_twigs"), (r"gravel|road|lot|farm|field", "step_gravel"),
            (r"office|hospital|store|mall|school|station|lab|hotel|motel|laundromat|lobby|elevator|bathroom|pool", "step_tile"),
            (r"street|parking|garage|basement|tunnel|warehouse|depot|rink|bridge|platform", "step_concrete")]
BEDS = {"storm": ["bed_rain", "bed_wind"], "snow": ["bed_wind"], "sodium": ["bed_city"], "neon": ["bed_city"],
        "moonlit": ["bed_room", "bed_wind"], "fluorescent": ["bed_room"], "candle": ["bed_room"], "dawn": ["bed_room"]}


def _manifest():
    return json.loads((LIB / "manifest.json").read_text())


def _pick(name, key):
    """Deterministic take for a cue: the same video always gets the same sounds, neighbours get different takes."""
    takes = _manifest()[name]["takes"]
    return takes[zlib.crc32(key.encode()) % len(takes)]


def _load(file):
    x, sr = sf.read(LIB / file, dtype="float32")
    if x.ndim > 1:
        x = x.mean(axis=1)
    if sr != SR:
        g = math.gcd(sr, SR)
        x = resample_poly(x, SR // g, sr // g).astype(np.float32)
    return x


def surface(setting):
    for pat, name in SURFACES:
        if re.search(r"\b(?:" + pat + r")s?\b", setting or "", re.I):  # whole words; indoor rooms win over the street outside
            return name
    return "step_wood"


def _kf(frames, t):
    """Linear keyframe value (render/lib.js kf with smooth=false)."""
    if not frames:
        return None
    if t <= frames[0][0]:
        return frames[0][1:]
    for a, b in zip(frames, frames[1:]):
        if a[0] <= t <= b[0]:
            k = (t - a[0]) / max(1e-6, b[0] - a[0])
            return [u + (v - u) * k for u, v in zip(a[1:], b[1:])]
    return frames[-1][1:]


def _step(frames, t):
    v = None
    for f in frames or []:
        if t >= f[0]:
            v = f[1]
    return v


def _cam(shots, t, duration):
    i = max(k for k, s in enumerate(shots) if t >= s["t"]) if shots else 0
    s = shots[i]; end = shots[i + 1]["t"] if i + 1 < len(shots) else duration
    k = min(1, max(0, (t - s["t"]) / max(1e-3, end - s["t"])))
    k = k * k * (3 - 2 * k)
    return [a + (b - a) * k for a, b in zip(s["from"], s.get("to") or s["from"])]


def footsteps(scene, duration, step_name):
    """Foot plants of every walking character, so steps land on the picture. Louder when the camera is close."""
    cues = []
    shots = [s for s in scene.get("shots", []) if "from" in s]
    for c in scene.get("characters", []):
        path = c.get("path") or []
        shadow = c.get("kind") == "shadow"
        for k in range(int(duration / STEP_PERIOD) + 1):
            t = (math.pi / 2 + k * math.pi) / 9
            if t >= duration:
                break
            p, q = _kf(path, t), _kf(path, t - 0.05)
            if p is None or _step(c.get("visible"), t) == 0:
                continue
            speed = math.hypot(p[0] - q[0], p[1] - q[1]) / 0.05
            pose = _step(c.get("pose"), t) or ("walk" if speed > 0.05 else "idle")
            if pose != "walk":
                continue
            d = math.dist(_cam(shots, t, duration), [p[0], 0.1, p[1]]) if shots else 3
            gain = min(0.55, 1.4 / (1 + d)) * (1.3 if shadow else 1)
            cues.append({"t": round(t, 3), "name": step_name, "gain": round(gain, 3), "pitch": 0.8 if shadow else 1.0,
                         "why": f"{c.get('id')} foot plant"})
    return cues


# FORMAT_GUIDE "foley carries the horror": a prop that visibly moves on screen with nothing cued near it gets its sound
# (door swings, chairs rocking, a dryer starting). Only real on-screen motion, so foley never adds story the picture lacks.
MOTION_FOLEY = {"open": {"door": "door_creak", "liftdoor": "door_open", "window": "window", "fridge": "door_open"},
                "rock": {"*": "floor_creak", "bed": "bed_creak"}, "spin": {"dryer": "thump"}}


def shot_foley(scene, cues, duration):
    out = []
    for prop in scene.get("props", []):
        for key, by_type in MOTION_FOLEY.items():
            name = by_type.get(prop.get("type")) or by_type.get("*")
            kf = prop.get(key)
            if not name or not isinstance(kf, list):
                continue
            for (t0, v0), (t1, v1) in zip(kf, kf[1:]):
                if abs(v1 - v0) < (5 if key == "open" else 0.03) or t1 - t0 > 6:
                    continue  # still, or too slow to be heard
                if not any(abs(c["t"] - t0) < 0.6 for c in cues + out) and 0 <= t0 < duration:
                    out.append({"t": round(t0, 3), "name": name, "gain": 0.4, "why": f"{prop.get('name', prop.get('type'))} moves on screen"})
    return out


def plan(scene, markers, fps=24, salt=0):
    style = scene.get("style") or {}
    duration = scene["duration"]
    step_name = surface(style.get("setting", ""))
    cues, hums = [], []
    for a in scene.get("audio", []):  # the writer's own sound cues
        kind, t = a["type"], a["t"]
        if kind == "footsteps":
            for i, tt in enumerate(np.arange(t, a["until"], a.get("every", 0.55))):
                cues.append({"t": round(float(tt), 3), "name": step_name, "gain": a.get("gain", 0.3), "why": "footsteps cue"})
        elif kind == "buzz":
            hums.append({"t": t, "until": min(a["until"], t + 1.0), "gain": min(0.03, a.get("gain", 0.05))})  # owner 2026-12-09: a long buzz is the annoying noise; a short flicker only
        elif kind == "hit":
            pass  # hits come from the scare markers below, layered and with silence before them
        else:
            names = LEGACY.get(kind, [kind])
            cues.append({"t": t, "name": names[int(t * 10) % len(names)], "gain": min(0.9, a.get("gain", 0.4) * 1.6), "why": f"{kind} cue"})
    cues += footsteps(scene, duration, step_name)
    cues += shot_foley(scene, cues, duration)
    for e in scene.get("events", []):
        if e["type"] == "flicker":
            hums.append({"t": e["t"], "until": min(e["until"], e["t"] + 1.0), "gain": 0.03})
            cues.append({"t": e["t"], "name": "switch", "gain": 0.35, "why": "light flickers"})
        elif e["type"] in ("blackout", "off"):
            cues.append({"t": e["t"], "name": "switch", "gain": 0.5, "why": "lights go out"})
            cues.append({"t": e["t"] + 0.02, "name": "thump", "gain": 0.6, "why": "lights go out"})
    silences = []
    for k, t in sorted(markers.items()):
        if not k.startswith("scare"):
            continue
        t = round(round(t * fps) / fps, 4)  # on a frame, so the hit and the cut land together
        s0 = max(0.0, t - SILENCE)
        silences.append([round(s0, 3), t])
        rise = "rise_reverse" if int(t) % 2 else "rise_air"
        cues.append({"t": round(s0, 3), "name": rise, "gain": 0.5, "why": f"build into {k}", "ends_at_sync": True})
        cues.append({"t": t, "name": "boom", "gain": 1.0, "why": f"{k} hit", "hit": True})
        cues.append({"t": t, "name": ["timpani", "bass_drum", "door_slam"][int(t) % 3], "gain": 0.7, "why": f"{k} hit layer", "hit": True})
    if scene.get("coldOpen"):  # the flash-forward opens on a hit and leaves on a whoosh into the cut
        L = scene["coldOpen"]["len"]
        cues.append({"t": 0.0, "name": "boom", "gain": 0.6, "why": "cold open hit", "hit": True})
        cues.append({"t": L, "name": "whoosh_low", "gain": 0.45, "why": "cut back from the cold open"})
    # drop cues that land inside a planned silence (except the hits that end it)
    cues = [c for c in cues if c.get("hit") or c.get("ends_at_sync") or not any(a <= c["t"] < b for a, b in silences)]
    look = (style.get("look") or "moonlit")
    use_beds = CONFIG.get("sound", {}).get("beds", True)
    beds = list(BEDS.get(look, ["bed_room"])) if use_beds else []
    if use_beds and re.search(r"rain|storm", style.get("setting", ""), re.I) and "bed_rain" not in beds:
        beds.append("bed_rain")
    if not use_beds and markers.get("end") and duration - markers["end"] > 0.5:  # near silence: the hold after the last word is meant
        silences.append([round(markers["end"] - 0.6, 3), duration])  # "end" includes the 0.4 s pad after the last word
    if CONFIG.get("sound", {}).get("drone", False):  # owner 2026-12-09: no constant drone under the story (it was the annoying background noise)
        beds.append("bed_drone")
    shots = scene.get("shots", [])
    shot_list = [{"t": sh["t"], "until": shots[i + 1]["t"] if i + 1 < len(shots) else duration, "tpl": sh.get("tpl"), "target": sh.get("target"),
                  "sounds": [c["name"] for c in cues if sh["t"] <= c["t"] < (shots[i + 1]["t"] if i + 1 < len(shots) else duration)],
                  "silence": any(sh["t"] <= b and a < (shots[i + 1]["t"] if i + 1 < len(shots) else duration) for a, b in silences)}
                 for i, sh in enumerate(shots)]
    return {"salt": salt, "duration": duration, "surface": step_name, "shots": shot_list, "beds": beds, "hums": hums, "cues": sorted(cues, key=lambda c: c["t"]),
            "silences": silences, "hits": sorted({c["t"] for c in cues if c.get("hit") and c["t"] > 0})}


def _place(buf, x, t, gain):
    s = int(round(t * SR))
    if s < 0:
        x, s = x[-s:], 0
    x = x[: max(0, len(buf) - s)]
    buf[s:s + len(x)] += x * gain


def _envelope(v, win=0.05, release=0.35):
    """Voice level 0..1 with fast attack and slow release: drives the ducking."""
    n = int(win * SR)
    rms = np.sqrt(np.convolve(v * v, np.ones(n) / n, mode="same"))
    on = np.clip((20 * np.log10(rms + 1e-9) + 45) / 15, 0, 1).astype(np.float32)  # -45 dB -> 0, -30 dB -> 1
    a = math.exp(-1 / (release * SR))
    out = np.empty_like(on); y = 0.0
    for i, x in enumerate(on[::40]):  # follower at SR/40, then held
        y = x if x > y else a ** 40 * y + (1 - a ** 40) * x
        out[i * 40:(i + 1) * 40] = y
    return out


def _soft_edges(v, quiet=1e-3, gap=0.03, ramp=0.006):
    """Each voice line starts and ends on a short fade: a clip that begins mid-wave clicks, and with no ambience under
    the voice (owner 2026-12-10) nothing hides it."""
    loud = np.abs(v) > quiet
    edges = np.flatnonzero(np.diff(loud.astype(np.int8)))
    r = int(ramp * SR); g = int(gap * SR); out = v.copy()
    for e in edges:
        if loud[e + 1] and not loud[max(0, e - g):e + 1].any():  # a start after a gap
            k = min(r, len(v) - e - 1); out[e + 1:e + 1 + k] *= np.linspace(0, 1, k, dtype=np.float32)
        elif loud[e] and not loud[e + 1:e + 1 + g].any():  # an end before a gap
            k = min(r, e + 1); out[e + 1 - k:e + 1] *= np.linspace(1, 0, k, dtype=np.float32)
    return out


def mix(voice_wav, out_wav, p, voice_meta=None):
    voice, sr = sf.read(voice_wav, dtype="float32")
    assert sr == SR, sr
    if voice.ndim > 1:
        voice = voice.mean(axis=1)
    n = int(p["duration"] * SR)
    v = np.zeros(n, np.float32); v[:min(n, len(voice))] = voice[:n]
    v = _soft_edges(v)
    t = np.arange(n) / SR
    duck = _envelope(v)

    bed = np.zeros(n, np.float32)
    seed = zlib.crc32(f"{p.get('salt', 0)}{p['duration']}".encode())
    for i, name in enumerate(p["beds"]):
        x = _load(_pick(name, f"{seed}{name}")["file"])
        x = sosfilt(butter(4, 4500, fs=SR, output="sos"), x).astype(np.float32)  # beds sit soft under the voice: no hiss, no crackle spikes
        L = min(len(x) // 4, SR // 10)  # make the loop seamless: crossfade its end into its start (a bare repeat clicks)
        if L > 0:
            r = np.linspace(0, 1, L, dtype=np.float32)
            x = np.concatenate([x[:L] * r + x[-L:] * (1 - r), x[L:-L]])
        off = (seed >> (i * 3)) % max(1, len(x) - SR)  # start somewhere different in the loop each video
        x = np.roll(x, -off)
        x = np.tile(x, n // len(x) + 1)[:n]
        x = x / (np.sqrt(np.mean(x ** 2)) + 1e-9)
        if name == "bed_drone":
            x *= 0.035 * (0.6 + 0.8 * t / p["duration"])  # tension rises through the part
        else:
            x *= 0.035 if i == 0 else 0.02  # quiet room tone; foley and silence carry the fear
        bed += x
    for h in p["hums"]:
        _place(bed, audio.buzz(h["until"] - h["t"]), h["t"], h["gain"])
    bed *= audio._env(n, 1.5, 1.0) * (1 - 0.7 * duck)  # about -10 dB under the voice

    fx = np.zeros(n, np.float32); hits = np.zeros(n, np.float32)
    for c in p["cues"]:
        take = _pick(c["name"], f"{p.get('salt', 0)}{c['name']}{c['t']}")
        x = _load(take["file"])
        if c.get("pitch", 1.0) != 1.0:
            x = resample_poly(x, 100, int(100 * c["pitch"])).astype(np.float32)
        sync = take["sync"] / c.get("pitch", 1.0)
        at = c["t"] - sync  # a riser's peak lands where the silence starts
        x = x / (np.abs(x).max() + 1e-9)
        _place(hits if c.get("hit") else fx, x, at, c["gain"] * 0.5)
    fx = (fx * 0.8 + audio._room(fx) * 0.35) * (1 - 0.4 * duck)
    hits = hits * 0.85 + audio._room(hits, 1.2) * 0.4

    # planned silence: everything but the voice falls away (60 ms fades) right before each hit
    gate = np.ones(n, np.float32)
    f = int(0.06 * SR)
    for a, b in p["silences"]:
        s, e = int(a * SR), int(b * SR)
        gate[s:e] = 0.03
        gate[max(0, s - f):s] = np.minimum(gate[max(0, s - f):s], np.linspace(1, 0.03, s - max(0, s - f)))
    amb = (bed + fx) * gate

    out = v + amb + hits
    peak = max(1e-6, np.abs(out).max())
    g = 0.95 / peak
    raw = Path(out_wav).with_suffix(".raw.wav")
    sf.write(raw, np.stack([out * g, out * g], axis=1), SR)
    gain_db = audio.loudness_gain(raw)
    stems = Path(out_wav).parent
    sf.write(stems / "stem_voice.wav", v * g * 10 ** (gain_db / 20), SR)
    sf.write(stems / "stem_fx.wav", (amb + hits) * g * 10 ** (gain_db / 20), SR)
    audio.finish(raw, out_wav, gain_db)
    used = sorted({c["name"] for c in p["cues"]} | set(p["beds"]))
    man = _manifest()
    (stems / "soundplan.json").write_text(json.dumps(p, indent=1))
    Path(out_wav).with_suffix(".sources.json").write_text(json.dumps({
        "voice": voice_meta or "unknown",
        "library": {k: {"source": man[k].get("earshot_sound") or man[k].get("source"), "licence": man[k]["licence"]} for k in used},
        "synthesized": "electrical hum: hollowfloor/audio.py (numpy)" if p["hums"] else None}, indent=1))
    return out_wav
