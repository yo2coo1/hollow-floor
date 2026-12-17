"""Automatic story writer (section 6). Free-tier LLM via API key (LLM_API_KEY). Every story it writes must pass the
same gates as a hand-written one: idea -> outline -> scripts + scene plan -> automatic checks -> quality score.
A story that fails twice is rejected and replaced by the next-best idea.

Story types are weighted by what performs (the weekly learning loop writes the weights to data/learning.json)."""
import difflib
import json
import random
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import db, story
from .config import CONFIG, ROOT, get_logger, secret

log = get_logger("writer")
EXAMPLE = ROOT / "stories/0001_notes.json"
LEARN = ROOT / "data/learning.json"

RULES_TEXT = """You write for "Hollow Floor", a channel of original two-part scary stories animated in simple blocky 3D.
Hard rules:
- Scary means tension and implication. No gore, blood, weapons, killing, real people, real events, real brands, hate,
  self-harm, drugs, sexual content, or children (no kids, babies, schools). No copyrighted characters.
  Must not resemble known creepypasta (Slender Man, smile dog, "humans can lick too", backrooms, etc.).
- One location (a few connected rooms max), one protagonist told in first person ("I"), one central question.
- Part 1 ends at a real decision with two choices, each a single word (e.g. OPEN / HIDE). Both Part 2 branches are written
  now: each opens with a one-line recap thought of where things stand and the choice taken, saying the choice word in
  its first sentence ("Okay. The chair asked me to sit. So I SIT."), and pays off with a twist. Part 1 says both choice words
  and asks viewers to comment one. Part 2 ends with "Follow for the next story."
- Each script is WORDS_RANGE spoken words (each part runs a little over one minute). Short sentences. Commas and "..." for pauses. Avoid long or hard-to-say words
  (nothing over 12 letters) and names. Mark beats with [pause] (0.6 s silence) and [scare] (silence + scare hit); a beat
  at least every 25 words, at least one [scare] per part. The first sentence must open a question or threat.
- There is NO narrator. Untagged lines are the main character thinking out loud, live, in the present tense, as it
  happens ("Okay. Someone's at the door. Don't open it."), never retelling it afterwards ("Last night, I heard...").
  Anything said out loud is wrapped in a voice tag so it gets its own voice and the speaker's name on screen:
  {mom: Come downstairs.}  The main character speaking out loud is {me: Hello?}. Speakers available: ROLES_LIST.
- Mark how lines are delivered so the acting follows the story: [calm], [tense], [scared], [panic] or [whisper] before a
  line sets the mood until the next mark (inside a voice tag it applies to that line only: {grandma: [whisper] Stay.}).
  Build it up: calm or tense openings, scared as it gets close, panic right after a [scare], whisper when hiding.
- Write the cliffhanger first, then the hook, then the middle."""
RULES = RULES_TEXT.replace("ROLES_LIST", ", ".join(sorted(CONFIG["voice"].get("roles", {})))).replace(
    "WORDS_RANGE", f'{CONFIG["video"]["words_min"]}-{CONFIG["video"]["words_max"]}')

# Owner 2026-11-16: "I want creativity... not something that we're spamming online." Every story must feel made, not stamped out.
CRAFT = f"""Craft (this channel is built for a community that finds the stories satisfying, not for volume):
- Give the story its own world: a specific place with texture (the hum of a heater, a sticker on the fridge, the smell of
  bleach), a protagonist whose job, age or habit shapes how they react, and one memorable image nobody else would use.
- Use the length for build-up and character, not padding: plant a small human detail early that pays off in the twist.
- Open with the strangest true fact of the story in the first sentence (it is the hook: viewers decide in 1-3 seconds).
- Give the night its own hour (11:40, 1:15, 4:50...). Most horror defaults to 3 AM; this channel has used it enough.
- Add a "style" object that decides how the episode looks and moves. Pick what serves THIS story and differs from the
  recent ones: {{"setting": a short place description, "time": "night", "dusk", "dawn", "day", "storm"...,
  "look": one of {sorted(CONFIG.get('looks', {}))}, "camera": one of {sorted(CONFIG['styles']['camera'])},
  "pacing": one of {sorted(CONFIG['styles']['pacing'])}, "protagonist": who they are in a few words,
  "twists": {{"A": kind, "B": kind}}}}. Twist kinds (the two endings differ, and neither repeats the last 2 stories):
  {json.dumps(CONFIG['styles']['twist'])}.
  Camera: handheld = nervous and close, uneasy = slight drift, drifting = slow and dreamlike, locked = still, watched, CCTV-like.
  Pacing: slow-burn = long held shots and dread, steady = default, frantic = quick cuts for panic stories."""


def _llm(prompt, temperature=0.9):
    """Gemini API (Google AI Studio free tier). Returns parsed JSON."""
    key = secret("LLM_API_KEY")
    if not key:
        raise RuntimeError("LLM_API_KEY is empty: the story writer needs a free Gemini API key")
    # "latest" aliases never go stale (2026-11-30: gemini-2.5-flash was closed to new keys); busy = try again, then the next model
    models = CONFIG.get("writer", {}).get("models", ["gemini-flash-latest", "gemini-3.8-flash", "gemini-flash-lite-latest"])
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"}}
    out, last = None, None
    for attempt in range(3):
        for m in models:
            req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                                         data=json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json", "x-goog-api-key": key})
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    out = json.loads(r.read()); break
            except urllib.error.HTTPError as e:
                if e.code not in (404, 429, 500, 503):
                    raise
                last = f"{m}: HTTP {e.code}"
            except (TimeoutError, urllib.error.URLError) as e:  # a busy model can stall instead of answering 503
                last = f"{m}: {type(e).__name__}"
        if out:
            break
        time.sleep(30 * (attempt + 1))
    if not out:
        raise RuntimeError(f"Gemini busy or unavailable ({last}); the next run tries again")
    text = out["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(re.sub(r"^```(?:json)?|```$", "", text.strip()))


def _examples(exclude_type=None):
    """A hand-checked example story, preferably of a different type, so new stories don't all copy one template."""
    files = sorted((ROOT / "stories").glob("*.json")) or [EXAMPLE]
    pool = [f for f in files if json.loads(f.read_text(encoding="utf-8")).get("story_type") != exclude_type] or files
    return random.choice(pool).read_text(encoding="utf-8")


def _owner_notes(con):
    """Reasons the owner gave when declining videos in Discord (section 14b: 'use it to improve the next video')."""
    fb = json.loads(db.kv_get(con, "owner_feedback", "[]"))
    return [f["reason"] for f in fb if f.get("reason")][-8:]


def _weights():
    types = CONFIG["channel"]["story_types"]
    learned = json.loads(LEARN.read_text()).get("type_weights", {}) if LEARN.exists() else {}
    return {t: learned.get(t, 1.0) for t in types}


def ideas(con, llm=_llm, n=10):
    """Section 6.1: 10 ideas, scored for hook strength, ease to animate in blocky 3D, and originality."""
    used = [r[0] for r in con.execute("SELECT premise FROM stories")]
    recent = [r[0] for r in con.execute("SELECT story_type FROM stories ORDER BY id DESC LIMIT 3")]
    w = _weights()
    for t in recent:  # rotate: recently used types count for less this time
        if t in w:
            w[t] = round(w[t] * 0.5, 2)
    prompt = f"""{RULES}

Give {n} new story ideas as JSON: {{"ideas": [{{"premise": "...", "story_type": one of {list(w)}, "cliffhanger": "...",
"choice_a": "ONEWORD", "choice_b": "ONEWORD", "hook": 0-10, "animatable": 0-10, "originality": 0-10}}]}}.
Favor these story types (higher weight = more): {json.dumps(w)}.
Animatable means: one or two rooms, few characters, props like doors, notes, phones, lamps, beds, TVs, windows.
Do NOT reuse any of these premises: {json.dumps(used[-60:])}
The channel owner rejected earlier videos for these reasons; avoid repeating them: {json.dumps(_owner_notes(con))}"""
    out = llm(prompt)["ideas"]
    fresh = [i for i in out if not any(difflib.SequenceMatcher(None, i["premise"].lower(), u.lower()).ratio() > 0.6 for u in used)]
    return sorted(fresh, key=lambda i: i["hook"] * 1.4 + i["animatable"] + i["originality"] * 1.2 + random.random(), reverse=True)


def _write_prompt(idea, problems=None):
    ex = _examples(idea.get("story_type"))
    recent = [{"slug": r.get("slug"), "type": r.get("story_type"), **(r.get("style") or {})} for r in story.recent_stories({})]
    fix = f"\n\nYour previous attempt had these problems; fix all of them:\n- " + "\n- ".join(problems) if problems else ""
    lo, hi = CONFIG["video"]["words_min"], CONFIG["video"]["words_max"]
    mid = (lo + hi) // 2 + 5
    return f"""{RULES}

{CRAFT}

Write the full story for this idea as ONE JSON object with exactly the same structure as the example below
(slug, story_type, premise, idea, outline, choices, titles A/B, thumbs A/B, caption, captions_part2, hashtags,
thumbnail_text, scripts, set, parts) PLUS the "style" object. Idea: {json.dumps(idea)}
The most recent stories (don't reuse a look from the last 2, the same camera + pacing as the last one, or a similar
setting or protagonist): {json.dumps(recent)}

Scene rules (the renderer only knows these):
- prop types: {sorted(story.PROP_TYPES)}; shot templates: {sorted(story.SHOT_TPLS)} (each shot: {{"t", "tpl", "target", optional "at", "side", "dist", "fov", "shake"}});
  events: {sorted(story.EVENT_TYPES)}; sounds: {sorted(story.SFX_TYPES)}.
- Times may be numbers or cues: "scare1", "scare2+0.5", "w:WORD-0.2" (WORD must be spoken EXACTLY ONCE in that part's script), "end".
- Characters: one protagonist "me" with one signature color; shadow figures use "kind": "shadow". Rooms open toward +z;
  doors on walls need a matching "holes" entry in the room if anything is visible through them.
- A part can animate a set prop by listing {{"name": <prop name>, ...}} in its "props": "path" [[t,x,y,z]], "visible" [[t,0|1]],
  door "open" [[t,degrees]], and "rock" [[t,radians]] (a chair or prop tilting back and forth; 0.05-0.2, 0 = still);
  a "dryer" (washer/dryer, door faces +z) takes "spin" [[t,turns per second]] (about 1 = running, 0 = stopped).
- A new shot at least every 3-4 seconds (about every 10 words). Use "red" + "flash" events and a "hit" sound on the big scare.
- Titles: under 60 characters, end with "(Part 1)" / "(Part 2)". Thumbnails: 2-4 words. 3-5 hashtags.
Example story (format reference only; write something completely different):
{ex}

LENGTH (the most common reason stories are rejected): each of scripts.part1, scripts.part2A and scripts.part2B must be
{lo}-{hi} spoken words, not counting [pause]/[scare]/mood tags. Aim for about {mid} words each: write the part, count the
words, and add sentences until it is long enough. Under {lo} words is rejected.{fix}"""


def _add_beats(raw, most=22):
    """Puts a [pause] at a sentence end once ~22 words have gone by without a beat (the gate allows 30)."""
    out, since = [], 0
    for sent in re.split(r"(?<=[.?!])\s+", raw.strip()):
        n = len(story.words(sent))
        inside = "".join(out).count("{") > "".join(out).count("}")  # never split a dialogue tag
        if since and since + n > most and not inside and not re.match(r"\[(pause|scare)\]", sent):
            out.append("[pause] "); since = 0
        out.append(sent + " ")
        beats = re.split(r"\[(?:pause|scare)\]", sent)
        since = len(story.words(beats[-1])) if len(beats) > 1 else since + n
    return "".join(out).strip()


def _vary(s):
    """Mechanical slips fixed by code before the gate (they made every idea fail on 2026-12-16): a look or camera+pacing
    reused from the story before, a misspelled twist kind, a buzz/footsteps with no end. Only how the video is shot
    changes here; a twist that is really reused still goes back to the writer."""
    import difflib, hashlib
    st = s.setdefault("style", {})
    recent = [r.get("style") or {} for r in story.recent_stories(s)]
    pick = lambda opts, avoid: next((o for o in sorted(opts, key=lambda o: hashlib.sha1(f"{s.get('slug')}{o}".encode()).hexdigest())
                                     if o not in avoid), None)
    looks = CONFIG.get("looks", {})
    if looks and (st.get("look") not in looks or st.get("look") in [r.get("look") for r in recent[-2:]]):
        st["look"] = pick(looks, {r.get("look") for r in recent[-2:]}) or st.get("look")
    for k in ("camera", "pacing"):
        if st.get(k) not in CONFIG["styles"][k]:
            st[k] = pick(CONFIG["styles"][k], set())
    if recent and (st.get("camera"), st.get("pacing")) == (recent[-1].get("camera"), recent[-1].get("pacing")):
        st["pacing"] = pick(CONFIG["styles"]["pacing"], {st.get("pacing")})
    kinds = list(CONFIG["styles"]["twist"])
    for b, kind in list((st.get("twists") or {}).items()):
        if kind not in kinds:
            close = difflib.get_close_matches(str(kind).lower().replace(" ", "-"), kinds, n=1, cutoff=0.6)
            if close:
                st["twists"][b] = close[0]
    for part in (s.get("parts") or {}).values():
        for a in part.get("audio", []) if isinstance(part, dict) else []:
            if a.get("type") in ("footsteps", "buzz") and "until" not in a and isinstance(a.get("t"), (int, float)):
                a["until"] = round(a["t"] + (1.5 if a["type"] == "footsteps" else 2.5), 2)  # same as the audio default
    return s


def _repair(s, llm, con=None):
    """Gemini can't count words (parts land at 150-175 when 185+ is needed) and whole-story rewrites break other parts.
    Fix each part on its own: show it only that part's failed checks and its exact word count, keep a fix only if it is
    better. Beats are added by code."""
    _vary(s)
    lo, hi = CONFIG["video"]["words_min"], CONFIG["video"]["words_max"]
    mid = (lo + hi) // 2 + 5
    cues = sorted(set(re.findall(r"w:([A-Za-z']+)", json.dumps(s.get("parts", {})))))
    labels = [s["choices"][k]["label"] for k in ("A", "B")]

    def judge(name):
        mine = [p for p in story.all_problems(s, con) if p.split(":")[0].split()[0] == name]
        n = len(story.words(s["scripts"][name]))
        return mine, (len(mine), max(lo - n, n - hi, 0))

    for name in ("part1", "part2A", "part2B"):
        s["scripts"][name] = _add_beats(s["scripts"][name])
        mine, best = judge(name)
        for _ in range(3):
            if not mine:
                break
            raw = s["scripts"][name]
            n = len(story.words(raw))
            size = (f"add about {mid - n} words of build-up, sensory detail and live thoughts in the middle" if n < lo else
                    f"cut about {n - mid} words" if n > hi else "keep the length")
            out = llm(f"""{RULES}

Fix this one script ({name}) so it passes these checks:
{chr(10).join('- ' + p for p in mine)}
It is {n} spoken words now (not counting [pause], [scare] or mood marks); it must be {lo}-{hi}, so {size}.
Keep the story and the tag style ([pause], [scare], mood marks, {{role: words}}). {"Say both choice words " + str(labels) + " as now." if name == "part1" else "Keep the opening recap."}
These words must each be spoken exactly once: {cues}. Return JSON {{"text": "the whole fixed script"}}.
Script: {raw}""", temperature=0.7)
            new = out.get("text") if isinstance(out, dict) else None
            if not isinstance(new, str) or not new.strip():
                continue
            s["scripts"][name] = _add_beats(new)
            got, score_ = judge(name)
            if score_ < best:
                mine, best = got, score_
            else:
                s["scripts"][name] = raw
    return s


def score(s, llm=_llm):
    """Section 6.5: second-pass review for hook, clarity, pacing and safety (1-10)."""
    prompt = f"""You are a strict editor for a scary-story shorts channel. Score this story 1-10 on hook, clarity, pacing,
safety (advertiser-friendly, no gore/real people/children/self-harm). Return JSON {{"hook":n,"clarity":n,"pacing":n,"safety":n,"notes":"..."}}.
Scripts: {json.dumps(s['scripts'])}"""
    return llm(prompt, temperature=0.2)


def write_one(con, llm=_llm, min_score=7):
    """Returns a saved story id, trying ideas in order until one passes every gate (each idea gets one rewrite)."""
    for idea in ideas(con, llm)[:5]:
        problems = None
        for attempt in range(3):
            try:
                s = _repair(llm(_write_prompt(idea, problems), temperature=0.8), llm, con)
            except Exception as e:
                problems = [f"invalid JSON or API error: {e}"]
                continue
            try:
                problems = story.all_problems(s, con)
            except Exception as e:  # a malformed answer (missing "parts", a choice without "B"...) is just a failed attempt
                problems = [f"the JSON did not match the example's structure ({type(e).__name__}: {e}); copy its structure exactly"]
            if not problems:
                q = score(s, llm)
                low = [k for k in ("hook", "clarity", "pacing", "safety") if q.get(k, 0) < min_score]
                if not low:
                    s.setdefault("quality", q)
                    s["set"]["director_v"] = 2  # unreviewed story: let the director widen clamped shots and dodge blocking characters
                    n = (con.execute("SELECT COALESCE(MAX(id),0) FROM stories").fetchone()[0] or 0) + 1
                    path = ROOT / f"stories/{n:04d}_{re.sub(r'[^a-z0-9]+', '_', s['slug'].lower())[:30]}.json"
                    path.write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")
                    sid = story.save(con, s)
                    con.execute("UPDATE stories SET quality_scores=? WHERE id=?", (json.dumps(q), sid)); con.commit()
                    log.info("wrote story %s: %s", sid, s["premise"][:80])
                    return sid, path
                problems = [f"editor scored {k} {q.get(k)} (<{min_score}): {q.get('notes', '')}" for k in low]
            log.warning("idea '%s' attempt %d failed: %s", idea["premise"][:60], attempt + 1, problems[:3])
        db.log_error(con, "writer", f"rejected idea after 3 tries: {idea['premise'][:120]} :: {problems[:3]}")
    raise RuntimeError("no idea passed the gates")
