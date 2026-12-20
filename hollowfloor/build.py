"""Glue: narration -> word timings -> scene times resolved -> audio mix -> video.
Scene JSON may use time references instead of numbers anywhere a time goes:
  "scare1", "scare1-0.8"   marker from the script's [scare] tags
  "w:knocking+0.3"         when that word is first spoken (Whisper timing)
  "end", "end+1.2"         when narration ends"""
import json
import re
import zlib
import subprocess
from pathlib import Path

from . import audio, director, sound, voice
from .config import CONFIG, ROOT

REF = re.compile(r"^(?:(scare\d+|end)|w:([\w']+))([+-]\d+(?:\.\d+)?)?$")


def resolve(obj, markers, words):
    def t_of(s):
        m = REF.match(s)
        if not m:
            return s
        if m.group(1):
            # a cue past the script's last [scare] (scene says scare2, script has one) lands on the last scare
            scares = sorted((k for k in markers if k.startswith("scare")), key=lambda k: int(k[5:]))
            base = markers.get(m.group(1), markers[scares[-1]] if scares and m.group(1) != "end" else markers.get("end"))
        else:
            hits = [w["t0"] for w in words if re.sub(r"[^\w']", "", w["w"]).lower() == m.group(2).lower()]
            if not hits:
                raise KeyError(f"word '{m.group(2)}' not found in narration")
            base = hits[0]
        return round(base + float(m.group(3) or 0), 3)
    if isinstance(obj, dict):
        return {k: resolve(v, markers, words) for k, v in obj.items()}
    if isinstance(obj, list):
        return [resolve(v, markers, words) for v in obj]
    return t_of(obj) if isinstance(obj, str) else obj


def snap_cuts(shots, hits, duration, lo=0.5, hi=4.0, reach=1.2):
    """Hard cuts timed to sound: moves the nearest cut onto each scare hit when every shot stays lo..hi s long.
    -> the hits that could not get a cut (the quality gate reports them)."""
    missed = []
    for h in hits:
        best = None
        for i in range(1, len(shots)):
            d = abs(shots[i]["t"] - h)
            prev, nxt = shots[i - 1]["t"], shots[i + 1]["t"] if i + 1 < len(shots) else duration
            if d <= reach and lo <= h - prev <= hi and lo <= nxt - h <= hi and (best is None or d < best[0]):
                best = (d, i)
        if best:
            shots[best[1]]["t"] = h
        else:
            missed.append(h)
    return missed


NEXT_MOVE = {"in": "left", "left": "in", "right": "in", "out": "right", "hold": "in", "up": "in", "down": "in"}


def split_long_pics(pics, duration, hi=3.8):
    """A picture held too long goes on with a new camera move on the same picture (the eye gets a fresh beat)."""
    pics = sorted(pics, key=lambda p: p["t"]); out = []
    for p, end in zip(pics, [q["t"] for q in pics[1:]] + [duration]):
        out.append(p)
        n = int((end - p["t"]) // hi)
        for k in range(1, n + 1):
            t = round(p["t"] + (end - p["t"]) * k / (n + 1), 3)
            out.append({**p, "t": t, "t0": p.get("t0", p["t"]), "move": NEXT_MOVE.get(out[-1].get("move", "in"), "in"), "cut": False, "shake": 0})
    return out


def build(scene_path, script, out_mp4, scale=1.0, attempt=0):
    """scene_path: a scene JSON file or an already-loaded scene dict."""
    v = {**CONFIG["voice"]}
    if v["engine"] == "inworld":  # this is the old (v1/flat) path: its Part 1s were voiced by Chatterbox, so Part 2 and later stories keep that voice and pace; POV stories use pov_build with Inworld
        v["engine"] = "chatterbox"
    out = Path(out_mp4); work = out.with_suffix("")
    work.mkdir(parents=True, exist_ok=True)
    narr = work / "narration.wav"
    cache = work / "narration.json"  # a retry re-uses the voice (the slow part, ~15 min on CPU) when the script is unchanged
    key = {"script": script, "engine": v["engine"], "voice": v["voice_id"]}
    c = json.loads(cache.read_text()) if cache.exists() and narr.exists() else {}
    if c.get("key") == key:
        r = c["r"]
    else:
        r = voice.speak(script, narr, engine=v["engine"], voice=v["voice_id"], rate=v["rate"], pitch=v["pitch"], roles=v.get("roles"))
        cache.write_text(json.dumps({"key": key, "r": {"markers": r["markers"], "seconds": r["seconds"]}}))
    words = voice.word_times(narr, script)
    markers = {**r["markers"], "end": r["seconds"]}
    raw = scene_path if isinstance(scene_path, dict) else json.loads(Path(scene_path).read_text())
    scene = resolve(raw, markers, words)
    # owner 2026-11-16: every part clears TikTok's 1-minute line; a short part holds its last frame (choice/end card) longer
    scene["duration"] = max(scene["duration"], CONFIG["video"]["min_seconds"])
    if scene.get("pics"):  # illustrated look: one picture per narrated beat; the cuts are the picture changes
        scene["look"] = "pix"; scene["pics"] = split_long_pics(scene["pics"], scene["duration"])
        scene["shots"] = [{"t": p["t"]} for p in scene["pics"]]
    else:
        scene = director.apply(scene)
    sv3 = CONFIG.get("sound", {}).get("engine") == "v3"
    fps = scene.get("fps") or CONFIG.get("render", {}).get("fps", 24)
    scares = sorted(t for k, t in markers.items() if k.startswith("scare"))
    co = CONFIG.get("render", {}).get("cold_open", 0)
    if co and scares and scene["duration"] > 20:
        # strong first second: flash forward to a scare for a moment, then a hard cut back to the start.
        # Which scare varies per story so openings don't all look alike.
        pick = scares[zlib.crc32(str(scene.get("name", "")).encode()) % len(scares)]
        scene["coldOpen"] = {"at": round(pick + 0.08, 3), "len": co}
    if sv3:
        splan = sound.plan(scene, markers, fps, salt=attempt)  # a retry gets other takes and bed offsets
        splan["uncut_hits"] = snap_cuts(scene["shots"], splan["hits"], scene["duration"])
    scene["captions"] = words
    if scene.get("hud"):  # the counter steps on every scare; Part 2 carries on from where Part 1 stopped
        h = scene.pop("hud"); step = h.get("step", -1)
        if h.get("sub"):
            scene["hudSub"] = h["sub"]
        n = h["from"] + (step * h.get("p1_scares", len(scares)) if h["part"] == 2 else 0)
        scene["hudSteps"] = [{"t": 0, "text": f'{h["label"]} {n}'}] + [
            {"t": round(t + 0.08, 3), "text": f'{h["label"]} {n + step * (i + 1)}'} for i, t in enumerate(scares)]
    r_cfg = CONFIG.get("render", {})
    scene.setdefault("look", r_cfg.get("style", "film"))  # "flat" = minimal 2D cartoon (stick figures, HUD, karaoke captions); "film" = the 3D v1/v3 look
    flat = scene["look"] in ("flat", "pix")
    scene.setdefault("quality", {"aa": True, "shadows": "off" if flat else r_cfg.get("shadows", "basic"), "scale": r_cfg.get("flat_scale", 1.0) if flat else r_cfg.get("scale", 0.75)})
    scene.setdefault("fps", r_cfg.get("fps", 24))
    if r_cfg.get("blur_samples", 1) > 1 and not flat:  # flat cartoons stay crisp (and it saves 4x on moving shots)  # motion blur: subframes over a 180-degree shutter, never across a cut
        scene.setdefault("blur", {"samples": r_cfg["blur_samples"], "shutter": r_cfg.get("shutter", 0.5)})
    (work / "scene.resolved.json").write_text(json.dumps(scene, indent=1))
    mix = work / "mix.wav"
    if sv3:
        sound.mix(narr, mix, splan, voice_meta=f'{v["engine"]}:{v["voice_id"]}')
    else:
        audio.mix(narr, mix, duration=scene["duration"], events=scene.get("audio", []), voice_meta=f'{v["engine"]}:{v["voice_id"]}')
    subprocess.run(["node", str(ROOT / "render/render.js"), str(work / "scene.resolved.json"), str(out), "--audio", str(mix), "--scale", str(scale)], check=True)
    last = max((t for k, t in markers.items() if k.startswith("scare")), default=scene["duration"] / 2)
    # thumbnails A/B: a scene may pick its own moments ("thumbAt": ["w:steps+0.2", "scare1-0.5"]), else the tensest frames
    thumbs = scene.get("thumbAt") or [last + 0.35, last - 1.0]
    return {"video": str(out), "seconds": scene["duration"], "markers": markers, "words": len(words), "thumbs": thumbs}
