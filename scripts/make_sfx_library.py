"""Builds the sound library in sfx/ with Earshot (pip install earshot; MIT, its sounds are free for commercial use).
Run on any machine that has Earshot; the cloud only reads the files. Safe to re-run: existing files are kept.
  python scripts/make_sfx_library.py [--force]"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "sfx"
TAKES = 4
# name -> (earshot sound, seconds or None, takes). Beds are seamless 40 s loops.
LIB = {
    # beds
    "bed_room": ("room_tone/quiet", 40, 2), "bed_rain": ("rain/window", 40, 2), "bed_wind": ("wind/window", 40, 2),
    "bed_city": ("city/distant", 40, 2), "bed_drone": ("drone/dark", 40, 2),
    # footsteps per surface
    "step_wood": ("step/floorboard", None, 6), "step_concrete": ("step/concrete", None, 6), "step_tile": ("step/tile", None, 6),
    "step_gravel": ("step/pebbles", None, 4), "step_snow": ("step/powder", None, 6), "step_twigs": ("step/twigs", None, 4),
    # foley
    "door_open": ("door/opening", None, TAKES), "door_creak": ("door/creak", None, TAKES), "door_shut": ("door/shut", None, TAKES),
    "door_slam": ("door/slam", None, TAKES), "knock": ("door/knock", None, TAKES), "knock_hollow": ("knock/hollow", None, TAKES),
    "floor_creak": ("floor/creak", None, TAKES), "lock": ("lock/key", None, 3), "glass_knock": ("glass/knock", None, 3),
    "phone_vibrate": ("phone/vibrate", None, 3), "phone_ring": ("phone/ring", None, 2), "clock": ("clock/mechanical", None, 2),
    "chain": ("chain/rattle", None, 3), "bulb_burst": ("bulb/burst", None, 3), "bed_creak": ("bed/creak", None, 2),
    "window": ("window/open", None, 2), "drawer": ("drawer/slide", None, 3), "gasp": ("gasp/breath", None, 3),
    "heartbeat": ("heart/beat", None, 2), "switch": ("switch/heater", None, 3), "owl": ("owl/hoot", None, 2),
    # hits, risers, transitions
    "boom": ("boom/heavy", None, TAKES), "timpani": ("timpani/hit", None, 3), "bass_drum": ("bass_drum/orchestral", None, 3),
    "swell": ("swell/gong", None, 3), "rise_air": ("rise/air", None, 3), "rise_reverse": ("rise/reverse", None, 3),
    "whoosh_low": ("whoosh/low", None, 3), "whoosh_heavy": ("whoosh/heavy", None, 3), "thunder": ("thunder/crack", None, 3),
    "thump": ("thump/soft", None, 3),
}


def onset(x, sr):
    """Sync point = the loudest moment (argmax |s|), as the sound designer's rule: place every sound by its measured peak."""
    a = np.abs(x if x.ndim == 1 else x.mean(axis=1))
    return round(float(a.argmax()) / sr, 4), round(float(20 * np.log10(a.max() + 1e-9)), 2)


def main(force=False):
    OUT.mkdir(exist_ok=True)
    man_p = OUT / "manifest.json"
    man = json.loads(man_p.read_text()) if man_p.exists() and not force else {}
    ver = subprocess.run(["earshot", "--version"], capture_output=True, text=True).stdout.strip()
    for name, (sound, dur, n) in LIB.items():
        files = [OUT / f"{name}_{i}.ogg" for i in range(1, n + 1)]
        if not force and all(f.exists() for f in files) and name in man:
            continue
        tmp = OUT / f"_{name}.wav"
        cmd = ["earshot", "make", "--sound", sound, "--n", str(n), "--seed", "7", "--mono", "-o", str(tmp)]
        if dur:
            cmd += ["--dur", str(dur)]
        subprocess.run(cmd, check=True, capture_output=True)
        takes = []
        for i, f in enumerate(files, 1):
            src = OUT / (f"_{name}_{i}.wav" if n > 1 else f"_{name}.wav")
            x, sr = sf.read(src, dtype="float32")
            # ffmpeg, not soundfile: libsndfile crashes writing long Vorbis files
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-c:a", "libvorbis", "-q:a", "5", str(f)], check=True)
            src.unlink()
            t, pk = onset(x, sr)
            takes.append({"file": f.name, "seconds": round(len(x) / sr, 3), "sync": t, "peak_db": pk})
        man[name] = {"earshot_sound": sound, "seed": 7, "takes": takes, "bed": bool(dur), "source": ver,
                     "licence": "Earshot output, free for commercial use (Earshot code: MIT, github.com/Leonxlnx/earshot)"}
        print(name, len(takes))
    man_p.write_text(json.dumps(man, indent=1))


if __name__ == "__main__":
    main("--force" in sys.argv)
