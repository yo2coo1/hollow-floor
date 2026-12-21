"""Quality gate run on every render before it may post. check(mp4, work_dir) -> {"ok", "problems", "measures"}.
Uses ffmpeg filters and the stems/soundplan the v3 mixer writes next to the render (work_dir)."""
import json
import os
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from .config import CONFIG, ROOT

FF = os.environ.get("FFMPEG_PATH", "ffmpeg")


def _ff(args):
    return subprocess.run([FF, "-hide_banner", "-nostats", *args], capture_output=True, text=True).stderr


def assert_short(mp4):
    """Owner 2026-12-20: nothing over [video] max_seconds (60 s) is ever posted; a longer YouTube upload is not a Short.
    Every upload path calls this right before sending the file."""
    ff = os.environ.get("FFMPEG_PATH", FF)
    probe = str(Path(ff).with_name("ffprobe" + (".exe" if os.name == "nt" else ""))) if Path(ff).is_absolute() else "ffprobe"
    out = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)], capture_output=True, text=True)
    secs = float(out.stdout.strip() or "nan")
    if not secs <= CONFIG["video"]["max_seconds"]:  # nan (unreadable) fails too
        raise RuntimeError(f"{Path(mp4).name} is {secs:.1f}s, over the {CONFIG['video']['max_seconds']}s limit: not posted")
    return secs


def _spans(log, start, end):
    a = [float(x) for x in re.findall(rf"{start}:\s*([\d.]+)", log)]
    b = [float(x) for x in re.findall(rf"{end}:\s*([\d.]+)", log)]
    return list(zip(a, b + [1e9] * (len(a) - len(b))))


def _inside(t, spans, pad=0.0):
    return any(a - pad <= t <= b + pad for a, b in spans)


def audio_checks(mp4, work, plan, m, probs):
    log = _ff(["-i", str(mp4), "-map", "0:a", "-af", "ebur128=peak=true", "-f", "null", "-"])
    m["lufs"] = float(re.findall(r"I:\s*(-?[\d.]+) LUFS", log)[-1])
    m["true_peak"] = float(re.findall(r"Peak:\s*(-?[\d.]+) dBFS", log)[-1])
    if abs(m["lufs"] + 14) > 1.5:
        probs.append(f"loudness {m['lufs']} LUFS (target -14)")
    if m["true_peak"] > -0.5:
        probs.append(f"clipping: true peak {m['true_peak']} dBTP")
    planned = [tuple(s) for s in plan.get("silences", [])]
    log = _ff(["-i", str(mp4), "-map", "0:a", "-af", "silencedetect=noise=-50dB:d=1.2", "-f", "null", "-"])
    dur = plan.get("duration", 1e9)
    long = [s for s in _spans(log, "silence_start", "silence_end") if s[0] < dur - 2 and not _inside(s[0], planned, 0.2)]
    if long:
        probs.append(f"unplanned silence at {', '.join(f'{a:.1f}s' for a, _ in long)}")
    # pops: a sample-to-sample jump far above its surroundings. In the effects stem anywhere away from the planned
    # transients (cues, hits); in the voice only where a line starts from silence (a consonant inside a word is not a
    # click, and with no ambience bed the voice's surroundings are near zero, owner 2026-12-10)
    def spikes(f):
        x, sr = sf.read(work / f, dtype="float32")
        x = x.mean(axis=1) if x.ndim > 1 else x
        d = np.abs(np.diff(x)); w = int(0.05 * sr)
        local = np.convolve(d, np.ones(w) / w, mode="same") + 1e-4
        return x, sr, np.where((d > 0.08) & (d > 25 * local))[0]
    try:  # a planned sound's own crackle (lamp_hum, zaps) is not a pop: excuse spikes for the sample's whole length
        lens = {n: max(x.get("seconds", 0.25) for x in v.get("takes", [{}])) for n, v in json.loads((ROOT / "sfx" / "manifest.json").read_text()).items()}
    except (OSError, ValueError):
        lens = {}
    cues = [(c["t"], max(0.25, lens.get(c.get("name"), 0.25) - 0.02)) for c in plan.get("cues", [])]
    _, sr, i = spikes("stem_fx.wav")
    pops = [k / sr for k in i if not any(c - 0.25 < k / sr < c + n for c, n in cues)]
    xv, sr, i = spikes("stem_voice.wav")
    pops += [k / sr for k in i if np.sqrt(np.mean(xv[max(0, k - int(0.008 * sr)):k] ** 2)) < 0.003]
    pops.sort()
    m["pops"] = len(pops)
    if pops:
        probs.append(f"{len(pops)} audio pop(s), first at {pops[0]:.2f}s")
    # narration over effects: in speech, the voice stays well above the effects
    v, ssr = sf.read(work / "stem_voice.wav", dtype="float32")
    f, _ = sf.read(work / "stem_fx.wav", dtype="float32")
    hop = int(0.1 * ssr)  # 100 ms windows
    rv = np.array([np.sqrt(np.mean(v[i:i + hop] ** 2)) for i in range(0, len(v) - hop, hop)])
    rf = np.array([np.sqrt(np.mean(f[i:i + hop] ** 2)) for i in range(0, len(f) - hop, hop)])[:len(rv)]
    speech = rv > rv.max() * 0.1
    if speech.any():
        m["voice_over_fx_db"] = round(float(np.median(20 * np.log10((rv[speech] + 1e-9) / (rf[speech] + 1e-6)))), 1)
        if m["voice_over_fx_db"] < 8:
            probs.append(f"narration only {m['voice_over_fx_db']} dB over the effects (need 8)")
    return rv, speech


def video_checks(mp4, scene, plan, m, probs):
    p = subprocess.run([str(Path(FF).with_name("ffprobe" + (".exe" if os.name == "nt" else ""))) if Path(FF).is_absolute() else "ffprobe",
                        "-v", "error", "-show_entries", "format=duration:stream=width,height", "-of", "json", str(mp4)], capture_output=True, text=True)
    info = json.loads(p.stdout)
    m["seconds"] = round(float(info["format"]["duration"]), 2)
    v = CONFIG["video"]
    if not v["min_seconds"] - 0.5 <= m["seconds"] <= v["max_seconds"]:
        probs.append(f"length {m['seconds']}s (need {v['min_seconds']}-{v['max_seconds']})")
    wh = [(s["width"], s["height"]) for s in info["streams"] if "width" in s]
    if not wh or wh[0] != (v["width"], v["height"]):
        probs.append(f"size {wh} (need {v['width']}x{v['height']})")
    dark = [(e["t"], e.get("until", e["t"] + 1)) for e in scene.get("events", []) if e["type"] in ("blackout", "off")]
    dark += scene.get("dark_spans", [])  # first-person stories: the director's lamp-out moments are planned darkness
    log = _ff(["-i", str(mp4), "-vf", "blackdetect=d=0.4:pix_th=0.05", "-an", "-f", "null", "-"])
    black = [s for s in _spans(log, "black_start", "black_end") if not _inside(s[0], dark, 0.3)]
    if black:
        probs.append(f"black frames at {', '.join(f'{a:.1f}s' for a, _ in black)}")
    log = _ff(["-i", str(mp4), "-vf", "freezedetect=n=-45dB:d=2.5", "-an", "-f", "null", "-"])
    frozen = [s for s in _spans(log, "freeze_start", "freeze_end") if s[0] < m["seconds"] - 5 and not _inside(s[0], dark, 0.3)]  # the end card may hold
    if frozen:
        probs.append(f"frozen picture at {', '.join(f'{a:.1f}s' for a, _ in frozen)}")
    # strong first second: not dark, not flat, already moving
    log = _ff(["-t", "1", "-i", str(mp4), "-vf", "signalstats,metadata=print", "-an", "-f", "null", "-"])
    y = [float(x) for x in re.findall(r"YAVG=([\d.]+)", log)]
    dif = [float(x) for x in re.findall(r"YDIF=([\d.]+)", log)]
    m["first_second_luma"] = round(float(np.mean(y)), 1) if y else 0
    m["first_second_motion"] = round(float(np.mean(dif[1:])), 2) if len(dif) > 1 else 0
    if m["first_second_luma"] < 12:  # near black; a red-lit or night opening sits at 15-25
        probs.append(f"first second too dark (luma {m['first_second_luma']})")
    if m["first_second_motion"] < 0.3:
        probs.append("first second is static")
    # sound on picture: a hard cut within 2 frames of every scare hit
    fps = scene.get("fps", 24)
    log = _ff(["-i", str(mp4), "-vf", "scdet=threshold=8", "-an", "-f", "null", "-"])
    cuts = [float(x) for x in re.findall(r"lavfi\.scd\.time:\s*([\d.]+)", log)]
    cuts += [float(j) for j in scene.get("jolts", [])]  # one-take POV: a scare lands on a flinch of the camera, not on a cut
    late = [h for h in plan.get("hits", []) if not any(abs(c - h) <= 2.01 / fps for c in cuts)]
    m["hits"], m["hits_on_cut"] = len(plan.get("hits", [])), len(plan.get("hits", [])) - len(late)
    if late:
        probs.append(f"scare hit without a cut at {', '.join(f'{h:.2f}s' for h in late)}")


def caption_checks(scene, rv, speech, hop_s, m, probs):
    words = scene.get("captions", [])
    if not words:
        probs.append("no captions"); return
    on = 0
    for w in words:
        i0, i1 = int(max(0, w["t0"] - 0.25) / hop_s), int((w["t1"] + 0.25) / hop_s) + 1
        on += bool(speech[i0:i1].any())
    m["captions_in_speech"] = round(on / len(words), 3)
    if m["captions_in_speech"] < 0.9:
        probs.append(f"captions off the narration: only {m['captions_in_speech']:.0%} of words land on speech")
    bad = sum(1 for a, b in zip(words, words[1:]) if b["t0"] < a["t0"])
    if bad:
        probs.append(f"{bad} caption(s) out of order")


def lamp_dark(lamps, duration):
    """[(from, to)] seconds where the first-person lamps are at power <= 0.1 (until they come back up, or the end)."""
    lamps = sorted(lamps)
    return [(t, next((t2 for t2, p2 in lamps if t2 > t and p2 > 0.1), duration) + 0.5) for t, p in lamps if p <= 0.1]


def check(mp4, work):
    work = Path(work)
    scene = json.loads((work / "scene.resolved.json").read_text())
    pp = work / "scene.pov.json"
    if scene.get("engine") == "pov" and pp.exists():  # the lamps at power <= 0.1 are planned darkness (a taking, the lights dying)
        scene["dark_spans"] = lamp_dark(json.loads(pp.read_text()).get("lamps", []), scene["duration"])
    plan_p = work / "soundplan.json"
    plan = json.loads(plan_p.read_text()) if plan_p.exists() else {"duration": scene["duration"]}
    m, probs = {}, []
    video_checks(mp4, scene, plan, m, probs)
    if plan_p.exists():
        rv, speech = audio_checks(mp4, work, plan, m, probs)
        caption_checks(scene, rv, speech, 0.1, m, probs)
    r = {"ok": not probs, "problems": probs, "measures": m}
    (work / "qc.json").write_text(json.dumps(r, indent=1))
    return r


if __name__ == "__main__":
    import sys
    print(json.dumps(check(sys.argv[1], sys.argv[2]), indent=1))
