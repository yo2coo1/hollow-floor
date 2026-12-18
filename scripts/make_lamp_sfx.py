"""Own-made sounds for dying lamps and the wax monster (procedural, no samples): lamp_zap, lamp_hum, lamps_die, wax_creak.
Writes sfx/<name>_<n>.ogg and adds them to sfx/manifest.json.  Run: python scripts/make_lamp_sfx.py"""
import json
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

SR = 48000
LIB = Path(__file__).resolve().parents[1] / "sfx"


def bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], "bandpass", fs=SR, output="sos"), x)


def mains(n, rng, hz=60.0):
    """The buzz of a failing bulb: mains harmonics with a rough, slightly wandering edge."""
    t = np.arange(n) / SR
    f = hz * (1 + 0.004 * np.sin(2 * np.pi * 0.7 * t + rng.uniform(0, 6)))
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = sum(np.sin(k * ph) / k ** 0.8 for k in range(1, 24))
    return np.tanh(2.5 * x / 4) * (0.6 + 0.4 * bp(rng.standard_normal(n), 2, 8, 1))


def zap(rng):
    n = int(SR * rng.uniform(0.14, 0.22))
    env = np.exp(-np.arange(n) / (SR * 0.045))
    arc = bp(rng.standard_normal(n), 1500, 9000) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 120 * np.arange(n) / SR)))
    x = 0.7 * arc * env + 0.5 * mains(n, rng) * env ** 0.5
    for _ in range(rng.integers(3, 7)):  # sharp sparks
        i = rng.integers(0, n // 2); x[i:i + 40] += rng.uniform(0.6, 1.0) * np.hanning(40) * rng.choice([-1, 1])
    return x


def hum(rng, secs=1.6):
    n = int(SR * secs)
    x = mains(n, rng)
    gate = np.ones(n)
    for _ in range(rng.integers(5, 9)):  # the bulb catching and dropping
        i, w = rng.integers(0, n - 4000), rng.integers(800, 4000); gate[i:i + w] *= rng.uniform(0.0, 0.3)
    gate = np.convolve(gate, np.ones(96) / 96, "same")
    crackle = bp(rng.standard_normal(n), 2000, 8000) * (rng.random(n) < 0.004) * 4
    fade = np.minimum(1, np.minimum(np.arange(n), n - np.arange(n)) / (SR * 0.05))
    return (0.6 * x * gate + crackle * gate) * fade


def die(rng):
    """Power giving out: the buzz sags and drops in pitch, a last pop, then nothing."""
    n = int(SR * 1.4); t = np.arange(n) / SR
    f = 60 * (1 - 0.55 * (t / t[-1]) ** 2)
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.tanh(2 * sum(np.sin(k * ph) / k for k in range(1, 18)) / 3) * (1 - t / t[-1]) ** 1.5
    i = int(SR * 0.95); p = bp(rng.standard_normal(3000), 80, 3000) * np.exp(-np.arange(3000) / 500)
    x[i:i + 3000] += 1.2 * p
    return 0.8 * x


def creak(rng, i=[0]):
    """Stiff wax bending: a library floor creak slowed down, with Earshot knuckle cracks (bone-dry snaps) on top."""
    import subprocess, tempfile
    from scipy.signal import resample_poly
    i[0] += 1
    c, sr = sf.read(LIB / f"floor_creak_{i[0]}.ogg", dtype="float32")
    c = resample_poly(c if c.ndim == 1 else c.mean(1), 10, 7)  # 0.7x: lower and slower
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["earshot", "make", "knuckles cracking", "--seed", str(i[0]), "-o", f"{d}/k.wav"], check=True, capture_output=True)
        k, ksr = sf.read(f"{d}/k.wav", dtype="float32")
    k = resample_poly(k if k.ndim == 1 else k.mean(1), 4, 3)  # 0.75x: heavier joints
    n = max(len(c), len(k) + 4000); x = np.zeros(n)
    x[:len(c)] += c / np.abs(c).max() * 0.8
    x[4000:4000 + len(k)] += k / np.abs(k).max() * 0.9
    return x


MAKE = {"lamp_zap": (zap, 3, "electric arc: band-passed noise gated at 120 Hz over a 60 Hz buzz, spark clicks"),
        "lamp_hum": (hum, 2, "failing-bulb mains buzz (60 Hz harmonics, soft clip) gated on/off, sparse crackle"),
        "lamps_die": (die, 2, "mains buzz sagging in pitch and level, a last pop"),
        "wax_creak": (creak, 3, "floor_creak take at 0.7x + Earshot knuckles/crack (seed = take) at 0.75x")}


def main():
    man = json.loads((LIB / "manifest.json").read_text())
    for name, (fn, k, recipe) in MAKE.items():
        takes = []
        for i in range(k):
            x = fn(np.random.default_rng(100 + i)).astype(np.float32)
            x = x / np.abs(x).max() * 10 ** (-1.5 / 20)
            f = f"{name}_{i + 1}.ogg"; sf.write(LIB / f, x, SR)
            onset = int(np.argmax(np.abs(x) > 0.1))
            takes.append({"file": f, "seconds": round(len(x) / SR, 3), "sync": round(onset / SR, 4), "peak_db": -1.5})
        man[name] = {"recipe": recipe, "takes": takes, "bed": False, "source": "scripts/make_lamp_sfx.py (procedural, no samples)",
                     "licence": "own-made (procedural synthesis), free for commercial use"}
        print(name, [t["seconds"] for t in takes])
    (LIB / "manifest.json").write_text(json.dumps(man, indent=2))


if __name__ == "__main__":
    main()
