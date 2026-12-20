"""Hollow Floor v2 episode builder (STYLE_BLUEPRINT.md): dialogue -> per-line voices -> timings -> camera plan -> toon video.

Episode JSON (one part of a series):
  cast:    {who: {top, pants, skin, hair, hairStyle, glasses, voice, pitch, speed, sub, offscreen}}   (sub = subtitle colour;
           offscreen = a voice with no body, e.g. a radio: no character, no close-ups; give its lines a tag: "POLICE RADIO")
  lines:   [{who, to?, say, mood?, gap?, shot?}]   spoken in order; gap = silence before the line (default 0.25 s,
           negative = cut in early / interrupt); mood = calm|tense|scared|panic|whisper; shot = force a camera
  scenes:  [{t0: "L0", set, setOpts, focus, stage, moves, poses, door, monster, exposure, lookAt}]
  scenes[].holds: [{who, sign: ["IT", "HEARS", "YOU"], t0, t1, card?: {icon, title, text, key}}]  sign held up between t0 and t1,
           card = its clue card, synced to the sign
  shots / fx / sfx / overlay.cards: optional; times may be numbers or references:
           "L3" start of line 3, "L3e" its end, "w:radio" first time a word is spoken, "end" end of the last line,
           each with an optional +/- offset ("L3e+0.4")
  overlay: {part, chose, stamp, cards, choice: {a, b, next, aWhy?, bWhy?}}   (choice card appears after the last line)
"""
import json
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from . import audio, voice
from .config import CONFIG, ROOT

SR = voice.SR
GLIDE = 0.7  # seconds a camera glide takes (the reel: 0.5-1 s)
REF = re.compile(r"^(?:L(\d+)(e?)|w:([\w']+)|(end))([+-]\d+(?:\.\d+)?)?$")


def synth_lines(ep, work):
    """Each line in its speaker's voice; returns the joined track, line timings and word timings."""
    v = CONFIG["voice"]
    roles = {who: {"voice": c.get("voice", "am_liam"), "speed": c.get("speed", 1.0), "pitch": c.get("pitch", 1.0), **({"fx": c["fx"]} if c.get("fx") else {})} for who, c in ep["cast"].items()}
    clips, timeline, words, t = [], [], [], 0.35
    for i, ln in enumerate(ep["lines"]):
        mood = f"[{ln['mood']}] " if ln.get("mood") else ""
        f = work / f"line{i:02d}.wav"
        key = json.dumps([ln["who"], mood, ln["say"], roles[ln["who"]], voice.engine_now()])
        if not (f.exists() and f.with_suffix(".key").exists() and f.with_suffix(".key").read_text(encoding="utf-8") == key):  # reuse a voiced line
            voice.speak(f"{{{ln['who']}: {mood}{ln['say']}}}", f, engine=voice.engine_now(), voice=v["voice_id"], roles=roles)
            f.with_suffix(".key").write_text(key, encoding="utf-8")
        raw, _ = sf.read(f, dtype="float32")
        x = voice._trim(raw)
        loud = np.where(np.abs(raw) > 0.01)[0]
        lead = max(0, int(loud[0]) - 600) / SR if len(loud) else 0.0  # what _trim cut from the front
        t = float(ln["at"]) if "at" in ln else max(0.0, t + (ln.get("gap", 0.25) if i else 0))  # "at": fixed start time
        dur = len(x) / SR
        clips.append((t, x))
        ws = voice.word_times(f, ln["say"])
        offs = t - lead  # word times are relative to the untrimmed clip
        line_words = [{"w": w["w"], "t0": round(w["t0"] + offs, 3), "t1": round(w["t1"] + offs, 3)} for w in ws]
        timeline.append({"who": ln["who"], "to": ln.get("to"), "tag": ln.get("tag"), "t0": round(t, 3), "t1": round(t + dur, 3), "words": line_words})
        words += line_words
        t += dur
    n = int((t + 0.5) * SR)
    track = np.zeros(n, np.float32)
    for t0, x in clips:
        a = int(t0 * SR); track[a:a + len(x)] += x[: n - a]
    track = track / max(1e-6, np.abs(track).max()) * 0.9
    sf.write(work / "dialogue.wav", track, SR)
    return work / "dialogue.wav", timeline, words, t


def resolve(obj, lines, words, end):
    def t_of(s):
        m = REF.match(s)
        if not m:
            return s
        if m.group(1) is not None:
            ln = lines[int(m.group(1))]
            base = ln["t1"] if m.group(2) else ln["t0"]
        elif m.group(3):
            hits = [w["t0"] for w in words if re.sub(r"[^\w']", "", w["w"]).lower() == m.group(3).lower()]
            if not hits:
                raise KeyError(f"word '{m.group(3)}' is never spoken")
            base = hits[0]
        else:
            base = end
        return round(base + float(m.group(5) or 0), 3)
    if isinstance(obj, dict):
        return {k: resolve(v, lines, words, end) for k, v in obj.items()}
    if isinstance(obj, list):
        return [resolve(v, lines, words, end) for v in obj]
    return t_of(obj) if isinstance(obj, str) else obj


def auto_shots(ep, lines, scenes, duration):
    """Camera plan from the dialogue, like the reference: open wide on each new set, then mostly close-ups of whoever
    talks, an over-the-shoulder every few lines, a reaction when a line runs long. Never more than 3.5 s per shot."""
    shots, starts, hall = [], {round(s["t0"], 3) for s in scenes}, 0
    scene_set = lambda t: ([s.get("set") for s in sorted(scenes, key=lambda s: s["t0"]) if s["t0"] <= t] or ["classroom"])[-1]
    for s in scenes:
        shots.append({"t": s["t0"], "type": "wide"})
    off = {w for w, c in (ep.get("cast") or {}).items() if c.get("offscreen")}  # voices with no body (a radio): no close-ups
    for i, ln in enumerate(lines):
        if ln["who"] in off:
            if ln.get("to") in (ep.get("cast") or {}) and ln["to"] not in off:
                shots.append({"t": ln["t0"], "type": "react", "on": ln["to"]})
            continue
        if ln.get("shot"):
            shots.append({"t": ln["t0"], **ln["shot"]}); continue
        if scene_set(ln["t0"]) == "hallway":  # nobody is lit in the hallway set: only its authored cameras, alternating
            hall += 1
            shots.append({"t": ln["t0"], "type": ("exit", "far")[hall % 2]}); continue
        in_open = any(0 <= ln["t0"] - s < 1.4 for s in starts)
        if in_open:
            continue  # let the establishing wide breathe
        listener = ln.get("to") or next((l["who"] for l in lines[i + 1:] if l["who"] != ln["who"]), None)
        # mostly the speaker's face; every few lines hold on the listener instead (a reaction), like the reference
        if i % 4 == 3 and listener and ln["t1"] - ln["t0"] < 2.2:
            shots.append({"t": ln["t0"], "type": "react", "on": listener})
        else:
            shots.append({"t": ln["t0"], "type": "close", "on": ln["who"]})
        if ln["t1"] - ln["t0"] > 3.2 and listener:
            shots.append({"t": round(ln["t0"] + (ln["t1"] - ln["t0"]) / 2, 3), "type": "react", "on": listener})
    shots.sort(key=lambda s: s["t"])
    # like the reference reel: a cut only where the location changes (scene start); inside a set the lens glides to the
    # next speaker and lands as they start talking, so each move begins a beat before the line
    for k, s in enumerate(shots):
        if k and s["t"] not in starts and not s.get("cut"):
            s["t"] = round(max(shots[k - 1]["t"] + GLIDE + 0.1, s["t"] - GLIDE * 0.5), 3)
            s["glide"] = GLIDE
    shots.sort(key=lambda s: s["t"])
    out = []
    for k, s in enumerate(shots):  # fill long gaps (silence, the choice card) with a slow wide push
        out.append(s)
        nxt = shots[k + 1]["t"] if k + 1 < len(shots) else duration
        t = s["t"] + 3.5
        while nxt - t > 0.5:
            out.append({"t": round(t, 3), "type": "wide", "push": 0.12, "glide": GLIDE * 1.4}); t += 3.5
    return out


def build_episode(ep_path, out_mp4, scale=1.0, still=None, cast=None):
    ep = json.loads(Path(ep_path).read_text(encoding="utf-8")) if not isinstance(ep_path, dict) else ep_path
    if cast and not ep.get("cast"):  # the recurring cast (stories/cast.json): look + voice + subtitle colour
        ep["cast"] = {who: {**c["look"], "voice": c["voice"], "pitch": c.get("pitch", 1.0), "sub": c["sub"]} for who, c in cast.items() if not who.startswith("_")}
    ep["cast"] = {**ep.get("cast", {}), **{w: {"voice": "am_liam", **c} for w, c in (ep.get("extra_cast") or {}).items()}}
    out = Path(out_mp4); work = out.with_suffix(""); work.mkdir(parents=True, exist_ok=True)
    track, lines, words, end = synth_lines(ep, work)
    for ln, src in zip(lines, ep["lines"]):
        if src.get("shot"):
            ln["shot"] = src["shot"]
    duration = max(round(end + 4.0, 2), CONFIG["video"]["min_seconds"])
    scenes = resolve(ep["scenes"], lines, words, end)
    for s in scenes:
        s["t0"] = float(s.get("t0", 0))
    ov = resolve(ep.get("overlay", {}), lines, words, end)
    for sc in scenes:  # a hold-up sign with a "card" gets its clue card for exactly as long as the sign is up
        for h in sc.get("holds", []):
            if h.get("card"):
                ov.setdefault("cards", []).append({"t0": h["t0"], "t1": h["t1"], **h["card"]})
    ov["colors"] = {who: c.get("sub", "#ffffff") for who, c in ep["cast"].items()}
    if ov.get("choice"):
        ov["choice"].setdefault("t0", round(max(end + 0.5, duration - 3.5), 2))  # the end card is the very last thing: it holds the final 3.5 s
    shots = resolve(ep["shots"], lines, words, end) if ep.get("shots") else auto_shots(ep, lines, scenes, duration)
    if not shots or shots[0]["t"] > 0:
        shots.insert(0, {"t": 0, "type": "wide"})
    # mouth movement: loudness of the voice track per frame (the speaking line decides whose mouth it is)
    x, _ = sf.read(track, dtype="float32")
    fps = CONFIG.get("render", {}).get("fps", 24)
    hop = SR // fps
    env = [float(np.sqrt(np.mean(x[i:i + hop] ** 2))) for i in range(0, len(x), hop)]
    peak = max(1e-6, float(np.percentile(env, 95)))
    env = [round(min(1.0, e / peak) ** 0.7, 3) for e in env]
    spec = {"engine": "toon", "duration": duration, "fps": fps,
            "cast": {who: {k: c[k] for k in ("top", "pants", "skin", "hair", "hairStyle", "glasses", "shoes") if k in c} for who, c in ep["cast"].items() if not c.get("offscreen")},
            "scenes": scenes, "lines": lines, "env": env, "envFps": fps, "shots": shots,
            "fx": resolve(ep.get("fx", []), lines, words, end), "overlay": ov, "exposure": ep.get("exposure", 1.35),
            "quality": ep.get("quality") or CONFIG.get("render", {}).get("toon_quality", {"ao": True, "bloom": True, "shadows": "soft"})}
    (work / "scene.toon.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
    # what the quality gate (qc.py) reads: word timings as captions; the glides are not cuts, so no cut events
    (work / "scene.resolved.json").write_text(json.dumps({"duration": duration, "fps": fps, "captions": words, "events": [], "jolts": [], "engine": "toon"}), encoding="utf-8")
    mix = work / "mix.wav"
    audio.mix(track, mix, duration=duration, events=resolve(ep.get("sfx", []), lines, words, end), voice_meta="chatterbox:dialogue")
    cmd = ["node", str(ROOT / "render/render.js"), str(work / "scene.toon.json"), str(out), "--audio", str(mix), "--scale", str(scale)]
    if still is not None:
        cmd = ["node", str(ROOT / "render/render.js"), str(work / "scene.toon.json"), str(out), "--still", str(still[0]), still[1]]
    subprocess.run(cmd, check=True)
    thumbs = [round(lines[min(2, len(lines) - 1)]["t0"] + 0.3, 2), round(lines[-1]["t0"] + 0.3, 2)]  # a face mid-conversation, and the last beat
    return {"video": str(out), "seconds": duration, "lines": len(lines), "spec": str(work / "scene.toon.json"), "work": str(work), "thumbs": thumbs}
