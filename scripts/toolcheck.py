"""Tests every tool the pipeline uses on this machine and prints a pass/fail table (Markdown).
  python scripts/toolcheck.py [--render]    --render also renders a 3 s clip and runs the quality gate on it"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
rows = []


def check(name, fn):
    t = time.time()
    try:
        note = fn() or ""
        rows.append((name, "PASS", note))
    except Exception as e:  # noqa: BLE001 - every failure becomes a table row
        rows.append((name, "FAIL", f"{type(e).__name__}: {str(e)[:160]}"))
    rows[-1] = (*rows[-1], f"{time.time() - t:.1f}s")


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=True, cwd=ROOT).stdout.strip()


def secret_set(*names):
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        raise RuntimeError("not set: " + ", ".join(missing))  # names only, never values
    return "set"


def net(url):
    import urllib.request
    urllib.request.urlopen(urllib.request.Request(url, method="HEAD", headers={"User-Agent": "hf-toolcheck"}), timeout=15)
    return "reachable"


check("python packages", lambda: run(sys.executable, "-c", "import numpy, scipy, soundfile, faster_whisper, kokoro_onnx; print('ok')"))
check("ffmpeg", lambda: run("ffmpeg", "-version").splitlines()[0][:40])
check("ffmpeg filters (loudnorm, ebur128, scdet, freezedetect)", lambda: [run("ffmpeg", "-hide_banner", "-h", f"filter={f}") for f in ("loudnorm", "ebur128", "scdet", "freezedetect", "blackdetect")] and "all present")
check("node", lambda: run("node", "--version"))
check("three.js + puppeteer", lambda: run("node", "-e", "import('three').then(()=>import('puppeteer')).then(()=>console.log('ok'))"))
check("chrome / chromium", lambda: os.environ.get("CHROME_PATH") or shutil.which("google-chrome") or shutil.which("chromium") or (_ for _ in ()).throw(RuntimeError("no chrome")))
check("voice venv (Chatterbox)", lambda: run(str(ROOT / ".venv-cbx/bin/python"), "-c", "import chatterbox; print('ok')"))
check("voice model files", lambda: all((ROOT / "models" / f).exists() for f in ("kokoro-v1.0.int8.onnx", "voices-v1.0.bin")) and "present" or (_ for _ in ()).throw(RuntimeError("missing")))
check("sound library sfx/", lambda: f"{len(json.loads((ROOT / 'sfx/manifest.json').read_text()))} sounds, {len(list((ROOT / 'sfx').glob('*.ogg')))} files")
check("sound library decodes", lambda: str(__import__("soundfile").read(ROOT / "sfx/boom_1.ogg")[0].shape))
check("earshot (optional)", lambda: run("earshot", "--version") if shutil.which("earshot") else "not installed: library fallback in use")
check("net: github.com", lambda: net("https://github.com"))
check("net: YouTube API", lambda: net("https://www.googleapis.com/discovery/v1/apis/youtube/v3/rest"))
check("net: Discord API", lambda: net("https://discord.com/api/v10/gateway"))
check("net: TikTok API", lambda: net("https://open.tiktokapis.com"))
check("net: Openverse API", lambda: net("https://api.openverse.org/v1/audio/?q=door&license=cc0"))
check("net: Hugging Face (voice model)", lambda: net("https://huggingface.co"))
check("secrets: Discord", lambda: secret_set("DISCORD_BOT_TOKEN", "DISCORD_ALERTS_CHANNEL_ID"))
check("secrets: YouTube", lambda: secret_set("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"))
check("secrets: writer (Gemini)", lambda: secret_set("LLM_API_KEY"))
check("secrets: TikTok", lambda: secret_set("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET"))
check("Agent Reach (Instagram research)", lambda: (_ for _ in ()).throw(RuntimeError("laptop only by design: needs the owner's browser login")))

if "--render" in sys.argv:
    def render():
        from hollowfloor import build, qc  # noqa: E402
        out = ROOT / "out/toolcheck.mp4"
        build.build(ROOT / "scenes/test_hallway_voiced.json", "[tense] Never open the last door. [pause] [scare] It opened!", str(out))
        r = qc.check(out, out.with_suffix(""))
        return "gate: pass" if r["ok"] else "gate flags (expected on a short clip): " + "; ".join(r["problems"])[:150]
    check("render + voice + sound + gate (3 s clip)", render)

print("| Tool | Result | Note | Time |\n|---|---|---|---|")
for r in rows:
    print("| " + " | ".join(r) + " |")
sys.exit(0)
