"""Autonomous toon stories: one idea -> a recurring-cast story with Part 1 and both Part 2 branches (A and B) written up
front, exactly like the POV stories, so plan / render / post / vote in pipeline.py work unchanged (engine "toon").
The cast lives in stories/cast.json (data repo). Every part passes series.episode_problems before it is kept."""
import json
import re
from pathlib import Path

from . import series, story
from .config import CONFIG, ROOT, get_logger

log = get_logger("toon_writer")

# format reference only: a made-up demo that is never posted (the public repo holds no story data)
EXAMPLE = {
    "series": "Demo", "premise": "A demo part.", "rule": "It only moves when the bell rings.", "part": 1,
    "lines": [{"who": w, "say": s} for w, s in [
        ("jonah", "Did the school bell just ring?"), ("tess", "It's one in the morning. Bells don't ring at one."),
        ("dev", "Then why are all our phones dead?"), ("mara", "Okay. Nobody panic."),
        ("jonah", "You're whispering really loud, Mara."), ("mara", "Because I'm scared, Jonah!"),
        ("tess", "Where's Mr. Hale? He said he'd be right back."), ("dev", "That was an hour ago."),
        ("jonah", "Guys. Something just slid under the door."), ("jonah", "It's a note. It says don't answer the bell."),
        ("tess", "That's Mr. Hale's handwriting."), ("dev", "I'm just gonna look."), ("mara", "Dev. Don't. Move."),
        ("dev", "There's someone at the end of the hall."), ("tess", "It's way too tall to be Mr. Hale."),
        ("mara", "It moves when the bell rings.")]],
    "scenes": [
        {"t0": 0, "set": "classroom", "focus": "door",
         "stage": {"mara": {"at": [0.35, 0.15], "pose": "crouch"}, "dev": {"at": [-0.55, -0.35], "pose": "crouchLow"},
                   "tess": {"at": [-1.35, -0.6], "pose": "crouch"}, "jonah": {"at": [0.95, -0.5], "pose": "crouchLow"}},
         "holds": [{"who": "jonah", "sign": ["DON'T", "ANSWER", "BELL"], "t0": "L9", "t1": "L9e+0.4",
                    "card": {"icon": "!", "title": "Note under the door", "text": "don't answer the", "key": "bell"}}]},
        {"t0": "L13", "set": "hallway", "focus": "exit", "exposure": 0.95,
         "stage": {"mara": {"at": [0.4, 5]}, "dev": {"at": [-0.4, 5]}, "tess": {"at": [1.0, 5]}, "jonah": {"at": [-1.0, 5]}},
         "monster": {"at": [0, -20.4], "show": [[0, 1]], "move": [[0, 0, -20.4], ["L15", 0, -12]]}}],
    "fx": [{"t": "L15", "type": "flash", "dur": 0.35}], "sfx": [{"t": "L0", "type": "ring"}, {"t": "L8", "type": "knock"}],
    "overlay": {"part": 1, "stamp": "FRIDAY · 1:15 AM",
                "cards": [{"t0": "L15", "t1": "L15e+0.4", "icon": "?", "title": "The rule", "text": "it moves when the", "key": "bell rings"}],
                "choice": {"a": "HIDE", "b": "RUN", "next": 2, "aWhy": "it only moves when the bell rings.", "bWhy": "the exit is down that hall."}},
}

META_PROMPT = """You plan ONE new two-part scary short for "Hollow Floor": four kids (the cast below), dialogue only, a scary RULE
the viewers can work out, a cliffhanger told as a picture, and a vote between two one-word options at the end of Part 1.
Return JSON: {{"series": "2-3 word name", "slug": "lower_snake_case", "premise": "one sentence", "rule": "the rule of the threat, one sentence",
"story_type": "encounter", "choice_a": "ONEWORD", "choice_b": "ONEWORD",
"titles": {{"part1A": "... (Part 1)", "part1B": "... (Part 1)", "part2A": "... (Part 2)", "part2B": "... (Part 2)"}},
"thumbs": {{"part1A": "2-4 WORDS", "part1B": "2-4 WORDS", "part2A": "2-4 WORDS", "part2B": "2-4 WORDS"}},
"caption": "one-line hook for the post that names both choices", "captions_part2": {{"part2A": "hook", "part2B": "hook"}},
"hashtags": ["#horror", "...3-5 total"], "default": "A"}}.
Titles max 60 chars. Choices are single UPPERCASE words, 2-10 letters, different. Original: not a copy of any known creator's story.
Do NOT reuse or closely echo any of these premises: {used}
CAST: {cast}"""


def _cast():
    p = ROOT / "stories/cast.json"
    if not p.exists():
        raise FileNotFoundError("stories/cast.json (the recurring cast) is missing from the data repo")
    return {w: c for w, c in json.loads(p.read_text(encoding="utf-8")).items() if not w.startswith("_")}


def _scripts(s):
    return {k: " ".join(l["say"] for l in ep["lines"]) for k, ep in s["parts"].items()}


def meta_problems(m):
    p = []
    for k in ("series", "slug", "premise", "rule", "caption", "choice_a", "choice_b", "titles", "thumbs", "hashtags"):
        if not m.get(k):
            p.append(f"missing {k}")
    return p


def write_story(llm, used=(), tries=3):
    """-> a whole toon story dict (not yet saved) that passed every gate. llm(prompt, temperature) -> parsed JSON."""
    cast = _cast()
    brief = series._cast_brief(cast)
    meta, problems = None, ["no attempt"]
    for _ in range(tries):
        try:
            meta = llm(META_PROMPT.format(used=json.dumps(list(used)[-40:]), cast=brief) +
                       ("\nFix these problems from your last try:\n- " + "\n- ".join(problems) if problems != ["no attempt"] else ""), temperature=0.9)
            problems = meta_problems(meta)
        except Exception as e:
            problems = [f"malformed answer ({type(e).__name__}: {e})"]
        if not problems:
            break
    else:
        raise RuntimeError(f"story plan failed: {problems}")
    a, b = meta["choice_a"].upper(), meta["choice_b"].upper()
    sj = {"series": meta["series"], "premise": meta["premise"], "rule": meta["rule"]}
    p1 = series.write_valid_part(sj, 1, None, [], cast, EXAMPLE, llm)
    p1["overlay"]["choice"].update(a=a, b=b, next=2)
    parts = {"part1": p1}
    for key, lab in (("part2A", a), ("part2B", b)):
        parts[key] = series.write_valid_part(sj, 2, lab, [p1], cast, EXAMPLE, llm, final=True)
        parts[key]["overlay"].pop("choice", None)
    t = meta["titles"]
    s = {"engine": "toon", "slug": re.sub(r"[^a-z0-9_]+", "_", meta["slug"].lower())[:30], "premise": meta["premise"], "rule": meta["rule"],
         "series": meta["series"], "story_type": meta.get("story_type", "encounter"), "idea": meta["premise"], "outline": [], "thumbnail_text": "",
         "cast": cast, "parts": parts, "caption": meta["caption"], "hashtags": meta["hashtags"][:5],
         "captions_part2": meta.get("captions_part2", {}),
         "choices": {"A": {"label": a.capitalize()}, "B": {"label": b.capitalize()}, "default": meta.get("default", "A") if meta.get("default") in ("A", "B") else "A"},
         "titles": {"part1": {"A": t["part1A"], "B": t["part1B"]}, "part2A": {"A": t["part2A"], "B": t["part2A"]}, "part2B": {"A": t["part2B"], "B": t["part2B"]}}}
    th = meta["thumbs"]
    s["thumbs"] = {"part1": {"A": th["part1A"], "B": th["part1B"]}, "part2A": th["part2A"], "part2B": th["part2B"]}
    s["scripts"] = _scripts(s)
    return s


def write_one(con, llm=None):
    """Writes, gates and saves one toon story; returns (story id, path)."""
    from .writer import _llm
    llm = llm or _llm
    used = [r[0] for r in con.execute("SELECT premise FROM stories")]
    problems = None
    for attempt in range(3):
        s = write_story(llm, used)
        problems = story.all_problems(s, con)
        if not problems:
            n = (con.execute("SELECT COALESCE(MAX(id),0) FROM stories").fetchone()[0] or 0) + 1
            path = ROOT / f"stories/{n:04d}_{s['slug']}.json"
            path.write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")
            sid = story.save(con, s)
            log.info("wrote toon story %s: %s", sid, s["premise"][:80])
            return sid, path
        log.warning("toon story attempt %d failed: %s", attempt + 1, problems[:3])
        used = used + [s["premise"]]
    raise RuntimeError(f"no toon story passed the gates: {problems[:4]}")
