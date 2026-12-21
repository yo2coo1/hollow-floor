"""Automatic story writer (section 6). Free-tier LLM via API key (LLM_API_KEY). Every story it writes must pass the
same gates as a hand-written one: idea -> outline -> scripts + scene plan -> automatic checks -> quality score.
A story that fails twice is rejected and replaced by the next-best idea.

Story types are weighted by what performs (the weekly learning loop writes the weights to data/learning.json)."""
import difflib
import json
import logging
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

RULES_TEXT = """You write for "Hollow Floor", a channel of original two-part scary stories told over detailed illustrated 2D pictures
(one picture per sentence, so viewers can follow by ear and by eye).
Owner 2026-12-10: confusing stories make viewers scroll away. Keep it SIMPLE and easy to follow: one place, one job or
reason to be there, a short list of rules, one clear threat, one decision. A viewer half-watching must still get it.
Nothing that needs explaining afterwards: no dreams, no time loops in Part 1, no "it was all..." reveals.
Hard rules:
- Scary means tension and implication. No gore, blood, weapons, killing, real people, real events, real brands, hate,
  self-harm, drugs, sexual content, or children (no kids, babies, schools). No copyrighted characters.
  Must not resemble known creepypasta (Slender Man, smile dog, "humans can lick too", backrooms, etc.).
- One location (a few connected rooms max), the viewer is the main character, told in second person ("You took the night shift nobody wanted."), one central question.
- Part 1 ends at a real decision with two choices, each a single word (e.g. OPEN / HIDE). Both Part 2 branches are written
  now: each opens with a one-line recap thought of where things stand and the choice taken, saying the choice word in
  its first sentence ("Okay. The chair asked me to sit. So I SIT."), and pays off with a twist. Part 1 says both choice words
  and asks viewers to comment one. Part 2 ends with "Follow for the next story."
- Each script is WORDS_RANGE spoken words (each part runs a little over one minute). Short sentences. Commas and "..." for pauses. Avoid long or hard-to-say words
  (nothing over 12 letters) and names. Mark beats with [pause] (0.6 s silence) and [scare] (silence + scare hit); a beat
  at least every 25 words, at least one [scare] per part. The first sentence must open a question or threat.
- Untagged lines are the narrator talking to "you", in the present tense, as it happens ("Three o'clock. A knock.
  You don't open it."). Anything a character says out loud is wrapped in a voice tag so it gets its own voice and the
  speaker's name on screen: {mom: Come downstairs.}  "You" speaking out loud is {me: Hello?}. Speakers: ROLES_LIST.
- Mark how lines are delivered so the acting follows the story: [calm], [tense], [scared], [panic] or [whisper] before a
  line sets the mood until the next mark (inside a voice tag it applies to that line only: {grandma: [whisper] Stay.}).
  Build it up: calm or tense openings, scared as it gets close, panic right after a [scare], whisper when hiding.
- Format (proven short-video shape): the first sentence is the hook, shown on screen as the title in the first second, so
  it states the stakes in under 10 words. By about 10 seconds, state one rule or limit the character must keep (a rule,
  a count, a deadline). Then three beats, each stronger than the last. One idea per sentence, mostly 3-10 words, each
  something the camera can show. Part 1 stops mid-tension on a bargain or a decision (a voice offers a deal, something
  is about to reach the door) right before the choice. Each Part 2 opens with the one-line recap, pays off, adds one
  twist, and ends on a new open question before "Follow for the next story."
- Suspense (owner 2026-12-09: "more suspenseful, show more scary scenes and monsters even in Part 1"): every scare is
  earned by dread first: a sound that repeats and gets closer, a rule nearly broken, a countdown, something wrong in the
  picture before the character notices it. Let the viewer see the threat a beat before the character does.
- SHOW the monster in Part 1, at least twice: first a glimpse (still, far away, in a doorway, behind glass, in a
  reflection, gone on the next shot), then closer and clearer at the cliffhanger. Each Part 2 shows it again, closer still.
  It is never explained and never gory. Design one memorable monster per story (describe it in "cast").
- Write the cliffhanger first, then the hook, then the middle."""
PIX_EXAMPLE = [  # format only; never a real story of the channel (the public repo holds no story data)
    {"t": 0, "prompt": "Night, an empty laundromat under buzzing ceiling lights, rows of washers, one dryer door hanging open in the foreground.", "move": "in"},
    {"t": "w:closing-0.2", "prompt": "a young night clerk, curly red hair, green apron, mopping between the washers, seen from the side, rain on the front window.", "move": "right"},
    {"t": "scare1", "prompt": "Inside the dark round dryer drum: a thin grey creature with white pinhole eyes and a long smile, curled up, looking out at the viewer.", "move": "in", "cut": True, "shake": 0.5, "monster": True},
]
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


def _json(text):
    """The first JSON object in the answer: fences, stray words or a second object after it ("Extra data") are ignored."""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip())
    return json.JSONDecoder().raw_decode(text[text.index("{"):])[0]


def _claude(prompt):
    """Claude (owner 2026-12-20: Claude Haiku 5.5 writes the stories). Returns parsed JSON."""
    import anthropic
    model = CONFIG.get("writer", {}).get("claude_model", "claude-haiku-5-5")
    client = anthropic.Anthropic(api_key=secret("ANTHROPIC_API_KEY"), max_retries=4)
    with client.messages.stream(model=model, max_tokens=64000, output_config={"effort": "medium"},
                                system="You write original short horror stories for a video channel. Answer with ONE JSON object only.",
                                messages=[{"role": "user", "content": prompt}]) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason == "refusal":
        raise RuntimeError(f"Claude declined the story request ({getattr(msg.stop_details, 'category', None)}); the next run tries again")
    if msg.stop_reason == "max_tokens":
        raise RuntimeError("Claude ran out of room writing the story; the next run tries again")
    text = "".join(b.text for b in msg.content if b.type == "text")
    return _json(text)


def _llm(prompt, temperature=0.9):
    """The story model: Claude when ANTHROPIC_API_KEY is set (config [writer] provider), else Gemini. Returns parsed JSON."""
    if CONFIG.get("writer", {}).get("provider", "claude") == "claude" and secret("ANTHROPIC_API_KEY"):
        import anthropic
        try:
            return _claude(prompt)  # Haiku 5.5 takes no temperature: variety comes from the prompt
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:  # no credit, bad key, outage: Gemini keeps stories coming
            logging.getLogger("hollowfloor").warning("Claude writer unavailable (%s); using Gemini", type(e).__name__)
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
    return _json(out["candidates"][0]["content"]["parts"][0]["text"])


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
    for tries in range(3):  # a broken JSON reply from the model is retried, not fatal for the whole run
        try:
            out = llm(prompt)["ideas"]; break
        except (ValueError, KeyError) as e:
            if tries == 2:
                raise
            log.warning("ideas: bad reply (%s), retrying", type(e).__name__)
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
thumbnail_text, scripts, set, parts) PLUS the "style" object, PLUS
"hud": {{"label": a 1-word on-screen counter that fits the story (FLOOR, HOUR, ROOM, KNOCKS, DAY...), "from": its start
number, "step": +1 or -1 per scare, toward danger}}, "keywords": 2-4 single stakes words from the scripts to colour in the
captions, and "share": one line like "Send this to the friend who always opens the door." Idea: {json.dumps(idea)}
The most recent stories (don't reuse a look from the last 2, the same camera + pacing as the last one, or a similar
setting or protagonist): {json.dumps(recent)}

Scene rules (the renderer only knows these):
- "set": {{}} (the pictures are the set). "cast": one line describing the main character and the monster exactly, the
  same words every picture uses ("a tired young night-shift worker, short dark hair, grey work jacket; a very tall thin
  pale creature with huge black eyes and a too-wide smile").
- Each part has "pics": the pictures, in order, one per sentence or beat, a new one every 2-4 seconds (6-10 words):
  {{"t": time, "prompt": exactly what the narration is saying at that moment, drawn as one vertical frame: who, where,
  what they do, the light; reuse the cast words when they are in it; NO text or writing in the picture (cards show text),
  "move": one of {sorted(story.PIC_MOVES)} (in = slow push for tension, out = reveal, left/right/up/down = pan, hold),
  optional "focus": [x, y] 0-1 where to zoom, "cut": true for a hard cut (scares), "shake": 0.5 on a scare picture,
  "monster": true when the monster is in it}}. Part 1 needs the monster in at least two pictures.
  Events: {sorted(story.EVENT_TYPES)} (light effects on the picture: dim, red, flicker, flash; and cards); sounds: {sorted(story.SFX_TYPES)}.
- Times may be numbers or cues: "scare1", "scare2+0.5", "w:WORD-0.2" (WORD must be spoken EXACTLY ONCE in that part's script), "end".
- On-screen cards (rules, notes and messages are shown as cards, never drawn in pictures). Use 2-4 per part, timed to
  the words: {{"type": "card", "kind": "note", "t", "until", "title": "Rules for the night bus", "lines": [3 short rules], "hi": the
  rule number being read}}; {{"type": "card", "kind": "rule", "t", "until", "n": 2, "text": "Lock the door"}};
  {{"type": "card", "kind": "phone", "t", "until", "title": "Emergency alert", "lines": ["Stay indoors.", "Kill all lights."]}}.
  "hud" may also carry "sub": a tiny status line under the counter ("NO SIGNAL", "LINE 11", "HELP IN 7 DAYS").
- Titles: under 60 characters, end with "(Part 1)" / "(Part 2)". Thumbnails: 2-4 words. 3-5 hashtags.
Example story (format reference only; write something completely different):
{ex}
The example above is in the OLD 3D format: write "set": {{}}, "cast", and parts with "pics" (plus title, choiceCard or
endCard, events, audio) instead of characters/shots/props. A Part 1 "pics" example: {json.dumps(PIX_EXAMPLE)}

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
safety (advertiser-friendly, no gore/real people/children/self-harm). Context: this is a ~55 second first-person (POV) short, so backstory is
deliberately thin and the rules of the world are learned as they happen. Keys part2A and part2B are two ALTERNATE endings the viewer picks
between by vote (they are never watched together). {{name: words}} and speaker tags are who speaks (a different voice each); they are
not shown on screen. Score clarity on whether one viewer can follow the next 55 seconds, not on missing backstory. Return JSON {{"hook":n,"clarity":n,"pacing":n,"safety":n,"notes":"..."}}.
Scripts: {json.dumps(s['scripts'])}"""
    return llm(prompt, temperature=0.2)


SHORT = re.compile(r"^(part1|part2A|part2B): (\d+) words \(need")


def _lengthen(s, llm):
    """Models keep writing parts too short. A second, narrow pass grows only the short scripts to the target length,
    keeping every tag and cue word; nothing else in the story changes."""
    lo, hi = CONFIG["video"]["words_min"], CONFIG["video"]["words_max"]
    short = {m.group(1): int(m.group(2)) for p in story.check(s) if (m := SHORT.match(p))}
    if not short:
        return s
    try:
        r = llm(f"""Lengthen these scary-story scripts to {lo + 10}-{hi - 10} spoken words each (tags like [pause], [scare],
[tense] and {{name: ...}} do not count). Keep every existing sentence, tag and word, in order; add new short present-tense
sentences of dread and detail (sounds, what is seen, the monster almost in view) between them, with a [pause] at least every 20 words. Add no new words that
appear in the other parts' cue words. Return JSON {{"scripts": {{key: text}}}} with only these keys.
{json.dumps({k: s["scripts"][k] for k in short})}""", temperature=0.6)
        for k, v in (r.get("scripts") or {}).items():
            if k in short and isinstance(v, str):
                s["scripts"][k] = v
    except Exception as e:  # the lengthen pass is a help, never a new way to fail
        log.warning("lengthen pass failed: %s", e)
    return s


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
                s = _lengthen(s, llm)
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
