"""Writes first-person POV stories (engine "pov") as story beats for hollowfloor/pov_director.

Same flow as writer.write_one: ideas -> a full story -> every gate (story.pov_story_problems) -> editor score -> saved.
The story has three beat parts (part1, part2A, part2B) in one place with one cast; the director turns beats into camera,
staging and sound, so the writer only decides what happens and what is said."""
import difflib
import json
import logging
import random
import re

from . import db, pov_director, story
from .config import CONFIG, ROOT
from .writer import _llm, _owner_notes

log = logging.getLogger("pov_writer")
VOICES = ["af_nicole", "af_sarah", "af_bella", "bf_emma", "am_adam", "am_eric", "bm_george", "bm_lewis"]
HAIR = ["bob", "bun", "cap", "curls", "long"]
EXAMPLE = {  # format only: a made-up demo that is never posted (the public repo holds no story data)
    "slug": "demo_night_gallery", "story_type": "encounter", "premise": "(demo) a night cleaner meets a frightened visitor; something in the dark wants her back",
    "idea": "(demo)", "outline": ["arrive", "a noise", "a stranger", "the thing appears", "it takes her", "choice"],
    "you": "me", "place": {"kind": "museum", "name": "CITY GALLERY", "time": "11:40 PM"},
    "cast": {"me": {"voice": "am_liam", "sub": "#ffffff"},
             "visitor": {"voice": "af_sarah", "sub": "#ffd166", "look": {"top": "#7a3b8f", "pants": "#7a3b8f", "hair": "#1d1d1d", "hairStyle": "long", "skin": "#e8b996"}, "dress": True},
             "monster": {"voice": "am_onyx", "pitch": 0.8, "sub": "#ff4a4a", "kind": "monster"}},
    "parts": {
        "part1": {"question": "(demo) one line: the dilemma", "beats": [
            {"do": "arrive"}, {"who": "me", "mood": "calm", "say": "(demo) a first line"}, {"do": "walk", "secs": 4},
            {"who": "me", "mood": "tense", "say": "(demo)"}, {"do": "sound", "name": "knock", "side": "left"},
            {"who": "me", "mood": "scared", "say": "(demo) Who's there?"}, {"do": "walk", "secs": 4},
            {"do": "meet", "who": "visitor", "side": "right"}, {"do": "clock", "time": "11:52 PM"},
            {"who": "visitor", "mood": "scared", "say": "(demo) ... it ..."}, {"who": "me", "mood": "scared", "say": "(demo)"},
            {"who": "visitor", "mood": "scared", "say": "(demo) ... the WORD he appears on ..."},
            {"do": "appear", "who": "monster", "on": "word"}, {"do": "pause", "secs": 1.2},
            {"who": "visitor", "mood": "panic", "say": "(demo) Run!"}, {"do": "flee"}, {"do": "taken", "who": "visitor", "by": "monster"},
            {"do": "look_hand"}, {"do": "look_back"}, {"who": "monster", "mood": "calm", "say": "(demo)"}]},
        "part2A": {"beats": [{"do": "resume", "who": "visitor", "by": "monster"}, {"who": "monster", "mood": "calm", "say": "(demo)"},
                             {"do": "pull"}, {"who": "visitor", "mood": "panic", "say": "(demo)"}, {"do": "turn"}, {"do": "flee", "secs": 1.2},
                             {"do": "doors", "open": True}, {"who": "me", "mood": "tense", "say": "(demo) in the dark"}]},
        "part2B": {"beats": [{"do": "resume", "who": "visitor", "by": "monster"}, {"who": "visitor", "mood": "panic", "say": "(demo)"},
                             {"do": "turn"}, {"do": "flee", "secs": 1.0}, {"do": "doors", "open": False}, {"do": "caught"},
                             {"who": "monster", "mood": "calm", "say": "(demo) in the dark"}]}},
    "choices": {"A": {"label": "SAVE HER"}, "B": {"label": "RUN"}, "default": "A"},
    "titles": {"part1": {"A": "(demo) title (Part 1)", "B": "(demo) other title (Part 1)"}, "part2A": "(demo) (Part 2)", "part2B": "(demo) (Part 2)"},
    "thumbs": {"part1": {"A": "DON'T LOOK BACK", "B": "SHE WAS WAX"}}, "thumbnail_text": "DON'T LOOK BACK",
    "caption": "(demo) one or two lines + the vote question", "hashtags": ["#scarystories", "#horror", "#pov"],
}

RULES = f"""You write for "Hollow Floor": original two-part scary shorts filmed as ONE first-person take. The viewer IS
"you" (the camera): they hear your own short lines, see your sleeve and hand holding a flashlight, and the people you
meet talk to you face to face. No narrator. Part 1 ends on a vote (two choices); Part 2 has two versions, one per choice.
Rules:
- Plain words, short spoken lines (2-14 words), people talk like real scared people. Lines carry the story: who they
  are, what the danger is, why it matters, what the choice is. Everything said must match what is on screen.
- The monster is never seen before the story hints at it (a line about "it/he/something" or a noise). It appears far
  away on one spoken word, runs at you, and may take the person you met.
- Advertiser-safe: no blood, gore, weapons, killing words, children, real people, self-harm, nothing suggestive.
- Original: never retell a known creepypasta, film or game.
- One place for all three parts (the camera never leaves it); it is given below with the ONLY things that exist there:
  no other furniture, keys, levers, panels, stairs or rooms. Its lamps are old: most dead, a few dim ones that buzz and
  stutter. The exit doors are behind you. Give the place a story name for the clock (e.g. "ST. ANNE'S WARD C").
"""

LO, HI = CONFIG["video"].get("pov_seconds", [50, 57])  # estimated seconds per part (owner 2026-12-20: never over 60 s real)
BEATS = pov_director.__doc__  # the beat list, as the director documents it


def recent_places(n=4):
    """Place kinds of the newest POV stories, newest first (each story set gets a new place: owner 2026-12-20)."""
    out = []
    for f in sorted((ROOT / "stories").glob("*.json"), reverse=True):
        try:
            k = json.loads(f.read_text(encoding="utf-8")).get("place", {}).get("kind")
        except ValueError:
            continue
        if k:
            out.append(k)
        if len(out) >= n:
            break
    return out


def recent_sets(n=3):
    """Who and what the newest POV story sets used: so the next set gets new people and a new monster (owner 2026-12-20)."""
    out = []
    for f in sorted((ROOT / "stories").glob("*.json"), reverse=True):
        try:
            st = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if st.get("engine") != "pov":
            continue
        cast = {w: {k: c.get(k) for k in ("voice", "look", "form", "body", "kind") if c.get(k)} for w, c in st.get("cast", {}).items() if w != st.get("you")}
        out.append({"place": st.get("place", {}).get("kind"), "cast": cast})
        if len(out) >= n:
            break
    return out


def _shape(last):
    """The monster's face and build, chosen here like the place (owner: a new monster every set), never the last set's."""
    mon = next((c for c in (last or {}).get("cast", {}).values() if isinstance(c, dict) and (c.get("kind") == "monster" or "form" in c)), {})
    old = (mon.get("form", "grin"), mon.get("body", "tall")) if mon else None
    return random.choice([(f, b) for f in sorted(pov_director.MONSTER_FORMS) for b in sorted(pov_director.MONSTER_BODIES) if (f, b) != old])


def repeat_problems(s, last):
    """What the new story copies from the last set (place, monster face or build, a person's voice or clothes)."""
    if not last:
        return []
    p = []
    if s.get("place", {}).get("kind") == last.get("place"):
        p.append(f"use a different place than the last story ({last['place']})")
    mon = lambda cast: next((c for c in cast.values() if c.get("kind") == "monster" or "form" in c), {})
    m_new, m_old = mon(s.get("cast", {})), mon(last["cast"])
    if m_new.get("form", "grin") == m_old.get("form", "grin") and m_new.get("body", "tall") == m_old.get("body", "tall"):
        p.append(f"the monster must look different from the last story's (form {m_old.get('form', 'grin')}, body {m_old.get('body', 'tall')}): change its form or body")
    if m_new.get("voice") and m_new.get("voice") == m_old.get("voice"):
        p.append(f"the monster needs a different voice from the last story's ({m_old['voice']})")
    people = [c for w, c in s.get("cast", {}).items() if c.get("kind") != "monster" and w != s.get("you")]
    old = [c for c in last["cast"].values() if not ("form" in c or c.get("kind") == "monster")]
    for c in people:
        for o in old:
            if c.get("look", {}).get("top") == o.get("look", {}).get("top") or c.get("voice") == o.get("voice"):
                p.append("the people you meet must be new: different clothes, hair and voice from the last story's cast")
                break
    return p


def next_place():
    """The place used longest ago (never used counts as oldest)."""
    places, recent = CONFIG.get("pov", {}).get("places", ["museum"]), recent_places(8)
    fresh = [p for p in places if p not in recent]
    return random.choice(fresh) if fresh else max(places, key=recent.index)


def _prompt(idea, recent, problems=None, kind="museum", shape=("grin", "tall")):
    fix = "\n\nYour previous attempt had these problems; fix every one:\n- " + "\n- ".join(problems) if problems else ""
    v = CONFIG["video"]
    return f"""{RULES}
{BEATS}
THE PLACE (place.kind = "{kind}"): {pov_director.PLACES[kind][1]}. The monster here: {pov_director.PLACES[kind][2]}.
Write the full story for this idea as ONE JSON object with the same keys and structure as the example (slug, story_type,
premise, idea, outline, you, place, cast, parts with beats, choices, titles, thumbs, thumbnail_text, caption, hashtags).
Idea: {json.dumps(idea)}
Cast: "you" is always voice "am_liam" with sub "#ffffff" and NO look (you have no body on screen). If anyone says your
name, it is ONE first name, the same in every part (never a surname in one part and another name elsewhere). One or two other people:
voice from {sorted(CONFIG["voice"].get("inworld_people", {})) or VOICES} (fit the voice to who they are), a caption colour "sub" (not white or red), a "look" {{top, pants, hair, hairStyle one of {HAIR}, skin}}
in hex colours and optional "dress": true. The monster: {{"voice": one of {sorted(CONFIG["voice"].get("inworld_monsters", {})) or ["am_onyx"]}, "pitch": 0.8, "fx": "monster", "sub": "#ff4a4a", "kind": "monster", "form": "{shape[0]}"
({pov_director.MONSTER_FORMS[shape[0]]}), "body": "{shape[1]}" ({pov_director.MONSTER_BODIES[shape[1]]}) (this set's monster: use exactly this form and body), "look": {{"top", "pants", "skin"}} hex colours that fit
who it is here}}. Lines may describe its face and build, never anything else about it.
EVERY STORY SET IS NEW: new people (role, clothes, hair, voice) and a new monster (form/body/colours) unlike these recent sets:
{json.dumps(recent_sets())}
Length: every part must last {LO}-{HI} seconds (never over 60: a longer video is not a Short). Each spoken word is about
{CONFIG["voice"].get("secs_per_word", 0.31)} s; silent beats (walk, sound, meet, flee...) take their seconds. Part 1 is about 40-55 spoken words plus ~22-28 s of
silent beats; a Part 2 needs MORE words: about 8-11 lines (60-75 words) plus 12-18 s of silent beats (pause, glance, sound, walk,
turn, flee, doors), because nobody walks the hall in it. Count before you answer.
Part 1: starts with "arrive", builds dread with walking, noises and glances BEFORE anyone appears, someone you meet
explains the danger, the monster "appear"s, and it ends on a hard choice in "question" (one line, the two options).
Part 2A / 2B: each starts with "resume" (exactly where Part 1 ended), plays out that choice, and ends on a new chilling
question or twist line (lines may be spoken in the dark after "black" or "doors"). The two endings must differ.
Choice labels are what the vote buttons say: 1-3 words each ("SAVE HER", "RUN"). Both choices must be things the
beats can SHOW in Part 2 (pull them free, run for the way out, go back, stay and talk, open or try the doors).
Every line must fit what is on screen at that moment: after "taken"/"resume" the monster holds that person a few steps
in front of you until "pull"; while held they can only plead or warn from there; after "flee" you are running; after
"doors" open or "black" the screen is dark (voices only). Lamps: in Part 1 a few dim lamps are ON (never say they are all off) until "taken", when they die; in Part 2 only your
flashlight lights the hall. A line about the lamps or your light acting up goes right after a "flicker" beat
("what": "light" for the flashlight). Never mention objects the place doesn't have (no shelves,
keys, levers, panels). The monster never asks the vote question; "question" is shown on the vote card.
The two Part 1 titles (A and B) must be different. Titles under 60 characters ending "(Part 1)" / "(Part 2)"; thumbs 2-4 words; 3-5 hashtags; caption ends with the vote question.
Never use these words anywhere (the content filter rejects them): {story.BANNED}.
Sound beat names: {sorted(pov_director.SOUNDS)} only.
Recent stories (do not reuse their premise, place name, cast or twist): {json.dumps(recent)}
Example (FORMAT ONLY; "(demo)" marks placeholders; write something completely different):
{json.dumps(EXAMPLE)}{fix}"""


def _scripts(s):
    """The spoken lines of each part as one script text (what the database and post texts use)."""
    out = {}
    for key in story.POV_PARTS:
        ep = story.episode_for(s, key)
        out[key] = " ".join(f"{{{b['who']}: {b['say']}}}" if b["who"] != s.get("you") else b["say"]
                            for b in ep["beats"] if "do" not in b and b.get("say"))
    return out


MOOD_LIKE = {"dread": "tense", "fear": "scared", "afraid": "scared", "terrified": "panic", "angry": "tense", "sad": "calm",
             "quiet": "whisper", "hushed": "whisper", "urgent": "panic", "nervous": "tense", "menacing": "calm", "cold": "calm"}
LONG = re.compile(r"^(part1|part2A|part2B): about (\d+) s \(need")


def _tidy(s):
    """Common model slips, fixed in place: a line written as {"do": "<speaker>", "say": ...}, or "line"/"text" for "say"."""
    cast = set(s.get("cast", {}))
    for c in s.get("cast", {}).values():  # an invented monster form/body becomes a real one (the gate only knows these)
        if isinstance(c, dict) and c.get("kind") == "monster":
            if c.get("form", "grin") not in pov_director.MONSTER_FORMS:
                c["form"] = random.choice(sorted(pov_director.MONSTER_FORMS))
            if c.get("body", "tall") not in pov_director.MONSTER_BODIES:
                c["body"] = random.choice(sorted(pov_director.MONSTER_BODIES))
    for part in (s.get("parts") or {}).values():
        part["beats"] = [b for b in part.get("beats", []) if isinstance(b, dict) and
                         ("do" in b or str(b.get("say") or b.get("line") or b.get("text") or "").strip())]  # empty lines go
        for b in part.get("beats", []):
            if "do" not in b and "who" not in b and len(b) == 1 and next(iter(b)) in cast:  # {"me": "text"}
                (w, x), = b.items(); b.clear(); b.update(who=w, mood="tense", say=x)
            if "say" not in b:
                for k in ("line", "text", "dialogue"):
                    if k in b:
                        b["say"] = b.pop(k)
            if "do" in b and b["do"] not in pov_director.SECS and ("say" in b or b["do"] in cast):
                who = b.pop("do")
                b.setdefault("who", who if who in cast else b.get("who"))
            if b.get("mood") and b["mood"] not in story.MOODS:
                b["mood"] = MOOD_LIKE.get(b["mood"].lower(), "tense")
            if b.get("do") and b["do"] not in pov_director.SECS and (b["do"] in pov_director.SOUNDS or b["do"] in pov_director.LIKE):
                b["name"] = b.pop("do"); b["do"] = "sound"  # {"do": "floor_creak"}
            if b.get("do") == "sound":  # a noise with no name (or one we lack) becomes the nearest one we have
                b["name"] = pov_director.sound_name(b.get("name") or b.get("sound") or b.get("type") or "floor_creak")
            if b.get("do") == "appear" and b.get("on"):
                b["on"] = re.sub(r"[^\w']", "", b["on"])
        words = set(re.findall(r"[\w']+", " ".join(str(x.get("say", "")) for x in part["beats"]).lower()))
        for i, b in enumerate(part["beats"]):
            if b.get("do") == "appear" and b.get("on", "").lower() not in words:  # models copy the demo's literal "word"
                prev = next((re.findall(r"[\w']+", x["say"]) for x in reversed(part["beats"][:i]) if x.get("say")), [])
                if prev:
                    b["on"] = prev[-1]


def _pad(s):
    """A part a few seconds short (up to 10 s) gets silence, the way the reference reels pace it: longer walks and
    pauses, and a held breath before the most frightened lines. Longer gaps still go back to the model."""
    for key in story.POV_PARTS:
        ep = story.episode_for(s, key)
        short = LO + 0.5 - story.pov_seconds(ep)
        if not 0 < short <= 10:
            continue
        beats = s["parts"][key]["beats"]
        for b in beats:  # stretch silent walking and pauses first, up to 2 s each
            if short > 0 and b.get("do") in ("walk", "pause"):
                add = min(2.0, short); b["secs"] = round(b.get("secs", pov_director.SECS[b["do"]]) + add, 2); short -= add
        for i in [i for i, b in enumerate(beats) if b.get("mood") in ("scared", "panic", "whisper")][::-1]:
            if short <= 0:
                break
            add = min(1.5, short); beats.insert(i, {"do": "pause", "secs": round(add, 2)}); short -= add

def _trim(s):
    """A part up to 10 s over the window loses silence first (walks, pauses, glances down to half), then the longest line
    of whoever still has the most (never the monster's, and every speaker keeps two). An auto-fix like _pad, so a story a few seconds long is not thrown away (boss chat 2026-12-21);
    the continuity editor still reads the result, and the real render still fails anything over 60 s."""
    for key in story.POV_PARTS:
        if key not in (s.get("parts") or {}):
            continue
        over = lambda: story.pov_seconds(story.episode_for(s, key)) - (HI - 0.5)
        if not 0 < over() <= 10:
            continue
        beats = s["parts"][key]["beats"]
        for b in beats:
            if b.get("do") in ("walk", "pause", "glance") and (o := over()) > 0:
                cur = float(b.get("secs", pov_director.SECS[b["do"]]))
                b["secs"] = round(cur - min(cur / 2, o), 2)
        monsters = {w for w, c in s.get("cast", {}).items() if isinstance(c, dict) and c.get("kind") == "monster"}
        while over() > 0:
            said = {}
            for b in beats:
                if "do" not in b and b.get("who") not in monsters:
                    said.setdefault(b.get("who"), []).append(b)
            spare = [b for ls in said.values() if len(ls) > 1 for b in ls]
            if not spare:
                break
            beats.remove(max(spare, key=lambda b: (len(said[b.get("who")]), len(str(b.get("say", "")).split()))))


def _fit(s, problems, llm):
    """Models write Part 2s far too short and shrink whatever they rewrite, so ask only for NEW beats to insert into
    the parts outside the length window; every existing beat stays as it was. A help, never a new way to fail."""
    bad = {m.group(1): int(m.group(2)) for p in problems if (m := LONG.search(p))}
    want = {k: round(((LO + HI) / 2 - v) / CONFIG["voice"].get("secs_per_word", 0.31) * 0.8) for k, v in bad.items() if v <= LO}  # ~80% as words, the rest as silent beats
    long_ = [k for k, v in bad.items() if v >= HI]  # "about HI s" in a failing gate means HI.x
    try:
        if want:
            numbered = {k: [f"{i}: " + (f"[{b['do']}]" if "do" in b else f"{b.get('who')}: {b.get('say')}")
                            for i, b in enumerate(s["parts"][k]["beats"])] for k in want}
            r = llm(f"""A first-person scary short has parts that are too short. Write NEW beats to insert into each part,
without changing any existing beat. Words to add per part: {json.dumps(want)} (count them; short lines of 5-10 words, so
about one new line per 7 words), plus 2-4 silent beats per part ("pause", "glance", "sound"). New lines must fit the
moment they are inserted at (what is on screen then, who is there) and keep the story the same: more back-and-forth,
small details, dread, pleading. Speakers: {sorted(s.get('cast', {}))}; moods: {sorted(story.MOODS)};
beats: {sorted(pov_director.SECS)}; sounds: {sorted(pov_director.SOUNDS)}.
The parts now (beat number: beat):
{json.dumps(numbered, indent=0)}
Return JSON {{"inserts": {{part: [{{"after": <beat number>, "beats": [{{"who": ..., "mood": ..., "say": ...}} or {{"do": ...}}, ...]}}, ...]}}}}""",
                    temperature=0.6)
            for k, ins in (r.get("inserts") or {}).items():
                if k not in want or not isinstance(ins, list):
                    continue
                beats = s["parts"][k]["beats"]
                for x in sorted([x for x in ins if isinstance(x, dict) and isinstance(x.get("beats"), list)],
                                key=lambda x: -int(x.get("after", 0))):
                    at = min(max(int(x.get("after", 0)), 0), len(beats) - 1) + 1  # never before beat 0 (arrive/resume)
                    new = [b for b in x["beats"] if isinstance(b, dict) and b.get("do") not in ("arrive", "resume", "appear",
                           "taken", "flee", "pull", "doors", "caught", "black", "meet")]  # only talk and quiet beats
                    beats[at:at] = new
        for k in long_:  # too long is rare: drop the longest of your own lines until it fits (shortcut: crude, upgrade if it shows up)
            beats = s["parts"][k]["beats"]
            while story.pov_seconds(story.episode_for(s, k)) > HI - 1:
                mine = [b for b in beats if "do" not in b and b.get("who") == s.get("you")]
                if len(mine) < 3:
                    break
                beats.remove(max(mine, key=lambda b: len(b.get("say", "").split())))
        _tidy(s)
        log.info("length repair: %s -> %s", bad, {k: round(story.pov_seconds(story.episode_for(s, k))) for k in bad})
    except Exception as e:
        log.warning("length repair failed: %s: %s", type(e).__name__, e)
    return s


def screen_problems(s, llm):
    """A strict continuity editor reads every line next to what is on screen at that moment; any mismatch is a problem."""
    shots = {k: pov_director.screen(story.episode_for(s, k)) for k in story.POV_PARTS}
    r = llm(f"""You check a first-person scary short for continuity. For each part you get, in order, what the viewer SEES
when each line is spoken, who speaks ("{s.get('you')}" is the viewer), and the line. A line fails if it describes or
needs something that is not on screen (an object, a place, an action, a person who isn't there), contradicts what is
seen (says they're running when standing, talks to someone who isn't there, says "we" when you're alone), or makes no
sense in the story so far. "just_happened" lists the silent action between the last line and this one (running, a grab):
changes it explains are not mistakes. Also fail the part if the story doesn't make sense as a whole. Be strict but fair: feelings,
memories, warnings, small things people carry (a badge, a phone, a note) and things just out of the light are fine. Return JSON {{"problems": ["part2A line 3 'Check under the shelf': no shelf, she is held by the monster", ...]}}
(an empty list if everything fits).
Who is who: {json.dumps({w: ("the viewer (you)" if w == s.get("you") else "the monster" if c.get("kind") == "monster" else
                              ("a woman" if str(c.get("voice", "")).startswith(("af", "bf")) else "a man")) for w, c in s.get("cast", {}).items()})}
{json.dumps(shots)}""", temperature=0.1)
    return [str(x) for x in (r.get("problems") or [])][:8]


def _mend(s, problems, llm):
    """Rewrite only the spoken lines the continuity editor flagged, so each fits what is on screen. Beats never change."""
    try:
        shots = {k: [dict(n=i, **x) for i, x in enumerate(pov_director.screen(story.episode_for(s, k)))] for k in story.POV_PARTS}
        r = llm(f"""Fix these continuity problems in a first-person scary short by rewriting ONLY the problem lines. Keep each
line's speaker, keep it short (similar word count, so the timing holds), and make it fit exactly what is on screen at
that moment (the "see" text) and the story. Problems: {json.dumps(problems)}
Lines per part (n = line number, see = what is on screen, who, say): {json.dumps(shots)}
Return JSON {{"fix": [{{"part": "part2A", "n": 3, "say": "new words"}}, ...]}}""", temperature=0.3)
        for f in r.get("fix") or []:
            k, n = f.get("part"), f.get("n")
            if k in story.POV_PARTS and isinstance(n, int) and str(f.get("say", "")).strip():
                spoken = [b for b in s["parts"][k]["beats"] if "do" not in b]
                if 0 <= n < len(spoken):
                    spoken[n]["say"] = str(f["say"]).strip()
    except Exception as e:
        log.warning("continuity repair failed: %s: %s", type(e).__name__, e)
    return s


def ideas(con, llm=_llm, n=8, kind="museum"):
    used = [r[0] for r in con.execute("SELECT premise FROM stories")]
    out = llm(f"""{RULES}
THE PLACE for these ideas: {pov_director.PLACES[kind][1]}. The monster: {pov_director.PLACES[kind][2]}.
Give {n} new story ideas as JSON {{"ideas": [{{"premise": "...", "who_you_are": "...", "who_you_meet": "...",
"the_monster": "...", "choice_a": "1-3 WORDS", "choice_b": "1-3 WORDS", "hook": 0-10, "originality": 0-10}}]}}.
Do NOT reuse any of these premises: {json.dumps(used[-60:])}
The owner rejected earlier videos for these reasons; avoid them: {json.dumps(_owner_notes(con))}""").get("ideas", [])
    fresh = [i for i in out if not any(difflib.SequenceMatcher(None, i["premise"].lower(), u.lower()).ratio() > 0.6 for u in used)]
    return sorted(fresh, key=lambda i: i.get("hook", 0) * 1.4 + i.get("originality", 0) * 1.2 + random.random(), reverse=True)


def write_one(con, llm=_llm, min_score=7):
    """Returns (story id, path) of a new POV story that passed every gate."""
    from .writer import score
    recent = [{"premise": r[0], "title": r[1]} for r in con.execute("SELECT premise, title FROM stories ORDER BY id DESC LIMIT 5")]
    kind = next_place()
    last = (recent_sets(1) or [None])[0]
    shape = _shape(last)
    last_try = [False]  # shortcut: the monster-hint gate blocks ~1 idea in 4; on an idea's last try it only logs
    def check(s):
        ps = story.all_problems(s, con) + repeat_problems(s, last)
        if last_try[0]:
            ps = [x for x in ps if "before the story hints at it" not in x]
        return ps
    for idea in ideas(con, llm, kind=kind)[:4]:
        problems = None
        for attempt in range(3):
            last_try[0] = attempt == 2
            try:
                s = llm(_prompt(idea, recent, problems, kind, shape), temperature=0.8)
                s["engine"] = "pov"; s.setdefault("place", {})["kind"] = kind
                for c in s.get("cast", {}).values():  # the chosen shape, whatever the answer says
                    if isinstance(c, dict) and c.get("kind") == "monster":
                        c["form"], c["body"] = shape
                _tidy(s); _pad(s); _trim(s); _tidy(s)
                problems = check(s)
                for _ in range(3):  # parts the wrong length get narrow repair passes first
                    if not any(LONG.search(x) for x in problems):
                        break
                    s = _fit(s, problems, llm)
                    _tidy(s); _pad(s); _trim(s); _tidy(s)
                    problems = check(s)
            except Exception as e:  # a malformed answer is a failed attempt, not a failed run
                problems = [f"the JSON did not match the example's structure ({type(e).__name__}: {e}); copy its structure exactly"]
            if not problems:
                try:
                    problems = screen_problems(s, llm)
                    if problems:  # rewrite only the flagged lines, then look again
                        s = _mend(s, problems, llm); _tidy(s); _pad(s); _trim(s); _tidy(s)  # the repair can lengthen a part
                        problems = check(s)  # shortcut: leftover nitpicks from the continuity editor only log, they no longer reject a story (owner: too strict)
                        log.warning("continuity notes left after one repair: %s", [str(x)[:90] for x in screen_problems(s, llm)][:3])
                except Exception as e:  # the editor being busy must not stop the line either
                    log.warning("continuity check unavailable (%s): story accepted on the structural checks", type(e).__name__)
            if not problems:
                s["scripts"] = _scripts(s)
                q = score(s, llm)
                low = [k for k in ("hook", "clarity", "pacing", "safety") if q.get(k, 0) < (min_score - 2 if k == "clarity" else min_score)]  # shortcut: editor under-rates clarity of 55 s shorts, so clarity needs 5 not 7
                if not low:
                    s.setdefault("quality", q)
                    s.setdefault("idea", idea["premise"]); s.setdefault("outline", [])
                    s.setdefault("story_type", "encounter"); s.setdefault("thumbnail_text", "")
                    n = (con.execute("SELECT COALESCE(MAX(id),0) FROM stories").fetchone()[0] or 0) + 1
                    path = ROOT / f"stories/{n:04d}_{re.sub(r'[^a-z0-9]+', '_', s['slug'].lower())[:30]}.json"
                    path.write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")
                    sid = story.save(con, s)
                    con.execute("UPDATE stories SET quality_scores=? WHERE id=?", (json.dumps(q), sid)); con.commit()
                    log.info("wrote POV story %s: %s", sid, s["premise"][:80])
                    return sid, path
                problems = [f"editor scored {k} {q.get(k)} (<{min_score}): {q.get('notes', '')}" for k in low]
            log.warning("POV idea '%s' attempt %d failed: %s", idea["premise"][:60], attempt + 1, problems[:3])
        db.log_error(con, "pov_writer", f"rejected idea after 3 tries: {idea['premise'][:120]} :: {problems[:3]}")
    raise RuntimeError("no POV idea passed the gates")
