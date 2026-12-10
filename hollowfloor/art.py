"""Pictures for the illustrated look: one detailed 2D still per narrated beat, drawn by an image model.

Owner 2026-12-10: AI images, cheapest model, hard cap per month (config [art] month_cap, $20 since 2026-12-10); every paid call is
counted in the kv table before the next one is allowed. Pictures are cached in the private data repo (stories/art/<slug>/),
so a re-render never pays twice. Each story first gets a character sheet; every later picture is drawn with it as a
reference, so the same faces come back in every shot.
"""
import base64, hashlib, json, logging, time, urllib.error, urllib.request
from datetime import datetime, timezone
from .config import CONFIG, ROOT, secret
from . import db

log = logging.getLogger("art")
CFG = CONFIG.get("art", {})
PRICE = CFG.get("price", 0.0336)  # $ per picture (Gemini Flash-Lite Image, 1K) - owner approved 2026-12-10
STYLE = CFG.get("style", "")


class Budget(Exception):
    pass


def _month():
    return datetime.now(timezone.utc).strftime("%Y-%m")


def spent(con):
    return float(db.kv_get(con, f"art_spend_{_month()}", 0) or 0)


def _charge(con):
    cap = CFG.get("month_cap", 40.0)
    if spent(con) + PRICE > cap:
        raise Budget(f"art budget reached: ${spent(con):.2f} of ${cap:.2f} this month")
    db.kv_set(con, f"art_spend_{_month()}", round(spent(con) + PRICE, 4))


def _call(prompt, refs=()):
    """One picture as PNG bytes. refs: PNG bytes of reference pictures (the character sheet)."""
    parts = [{"inlineData": {"mimeType": "image/png", "data": base64.b64encode(r).decode()}} for r in refs] + [{"text": prompt}]
    body = {"contents": [{"parts": parts}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "9:16"}}}
    last = None
    for model in CFG.get("models", ["gemini-3.1-flash-lite-image"]):
        for attempt in range(3):
            req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                         data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": secret("ART_API_KEY") or secret("LLM_API_KEY") or ""})
            try:
                r = json.load(urllib.request.urlopen(req, timeout=180))
                for p in r["candidates"][0]["content"]["parts"]:
                    if "inlineData" in p:
                        return base64.b64decode(p["inlineData"]["data"])
                last = RuntimeError(f"{model}: no picture in the answer")
            except urllib.error.HTTPError as e:
                last = RuntimeError(f"{model}: HTTP {e.code} {e.read()[:200]!r}")
                if e.code not in (429, 500, 503):
                    break
            except (TimeoutError, urllib.error.URLError, KeyError, IndexError) as e:
                last = e
            time.sleep(4 * (attempt + 1))
    raise last


def picture(con, slug, prompt, refs=(), name=None):
    """Cached picture path (relative to ROOT, as the render page loads it). Pays only on a cache miss."""
    full = f"{STYLE}\n{prompt}".strip()
    h = hashlib.sha1((full + "".join(hashlib.sha1(r).hexdigest() for r in refs)).encode()).hexdigest()[:12]
    path = ROOT / "stories" / "art" / slug / f"{name or 'p'}_{h}.png"
    if not path.exists():
        _charge(con)  # counted before the call: a failed call may still be billed
        png = _call(full, refs)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png)
        log.info("art: %s (month spend $%.2f)", path.name, spent(con))
    return path.relative_to(ROOT).as_posix()


def for_part(con, s, part):
    """Fills in src for every picture of a story part. The cast sheet is made once per story and reused."""
    pics = s["parts"][part].get("pics", [])
    refs = []
    if s.get("cast"):
        sheet = picture(con, s["slug"], "Character reference sheet, plain dark background, full body, front view, side by side, "
                        "no text: " + s["cast"], name="cast")
        refs = [(ROOT / sheet).read_bytes()]
    for i, p in enumerate(pics):
        p["src"] = picture(con, s["slug"], p["prompt"], refs, name=f"{part}_{i:02d}")
    return pics


if __name__ == "__main__":  # self-check: the budget stops paying at the cap, the cache never pays twice
    import tempfile
    from pathlib import Path
    con = db.connect(":memory:")
    calls = []
    _call = lambda prompt, refs=(): calls.append(prompt) or b"png"  # noqa: E731  (fake model)
    ROOT = Path(tempfile.mkdtemp())  # noqa: F811
    CFG["month_cap"] = PRICE * 2.5
    a = picture(con, "t", "a door"); b = picture(con, "t", "a door")
    assert a == b and len(calls) == 1, "cache must not pay twice"
    picture(con, "t", "a hall")
    try:
        picture(con, "t", "a stair"); raise AssertionError("cap not enforced")
    except Budget:
        pass
    assert len(calls) == 2 and abs(spent(con) - PRICE * 2) < 1e-6
    print("art self-check: OK")
