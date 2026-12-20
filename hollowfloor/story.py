"""Story format, automatic quality gates (section 6.5 + 13) and database storage.

A story file (stories/NNNN_slug.json) holds everything: premise, choices, three scripts (Part 1, Part 2 A, Part 2 B),
titles/caption/hashtags, and one scene plan per part. The writer can be a person, this session, or the cloud LLM:
every story passes the same gates before anything is rendered."""
import difflib
import json
import zlib
import re

from . import db
from .config import CONFIG, ROOT

TAG = re.compile(r"\[(pause|scare)\]")
# Content gate (section 13): words that should never appear in a Hollow Floor script.
BANNED = ["blood", "gore", "kill", "killed", "murder", "suicide", "corpse", "dead body", "stab", "knife", "gun", "shoot",
          "rape", "naked", "sex", "child", "kid", "baby", "toddler", "school", "drug", "cocaine", "terrorist", "nazi",
          "slur", "self-harm", "cut myself", "hang", "noose"]
# Famous creepypasta premises we must not echo (originality gate). Matched by similarity to our premise.
KNOWN = ["a smiling dog picture that drives people insane", "a tall faceless man in a suit stalks children in the woods",
         "a killer with a carved smile says go to sleep", "soviet scientists keep prisoners awake with a gas",
         "a cave explorer finds a passage that should not exist", "a children's tv show only some people remember",
         "a dog licks your hand under the bed but the dog is in the other room humans can lick too",
         "an endless yellow office maze of backrooms", "a creature that only moves when you are not looking",
         "a man in the window at night who smiles", "a voicemail from yourself in the future",
         "a doll that moves every night closer to your bed", "a babysitter gets calls from inside the house"]


# Character dialogue: "{mom: Come downstairs.}" is read in that character's voice ([voice.roles] in config.toml).
ROLE = re.compile(r"\{(\w+):\s*([^}]*)\}")
# Delivery from that point on: "[scared] Who's there?" (voice.MOOD_STYLE). Not spoken, not counted as words.
MOODS = ("calm", "tense", "scared", "panic", "whisper")
MOOD = re.compile(r"\[(" + "|".join(MOODS) + r")\]\s*")


def plain(text):
    """The script as spoken: dialogue and mood tags removed, the words kept."""
    return MOOD.sub("", ROLE.sub(r"\2", text))


def words(text):
    return TAG.sub(" ", plain(text)).split()


def check(story, con=None):
    """Returns a list of problems; empty means it passes. Rejected stories get one rewrite, then are replaced (section 6.5)."""
    p = []
    v = CONFIG["video"]
    parts = {"part1": story["scripts"]["part1"], "part2A": story["scripts"]["part2A"], "part2B": story["scripts"]["part2B"]}
    roles = CONFIG["voice"].get("roles", {})
    for name, raw in parts.items():
        unknown = sorted({r for r, _ in ROLE.findall(raw) if r not in roles})
        if unknown:
            p.append(f"{name}: no voice for speaker(s) {unknown}; use one of {sorted(roles)}")
        if raw.count("{") != len(ROLE.findall(raw)) or raw.count("}") != raw.count("{"):
            p.append(f"{name}: malformed dialogue tag (use {{role: words}})")
        s = plain(raw)
        n = len(words(s))
        if not v["words_min"] <= n <= v["words_max"]:
            p.append(f"{name}: {n} words (need {v['words_min']}-{v['words_max']})")
        # a beat ([pause] or [scare]) at least every ~25 spoken words = every ~8-10 s at our pace
        gaps = [len(seg.split()) for seg in TAG.split(s)[::2]]
        if max(gaps) > 30:
            p.append(f"{name}: {max(gaps)} words without a beat (max 30)")
        if "[scare]" not in s:
            p.append(f"{name}: no [scare] beat")
        long = [w for w in words(s) if len(re.sub(r"\W", "", w)) > 12]
        if long:
            p.append(f"{name}: long words the voice may stumble on: {long}")
        low = " " + re.sub(r"[^a-z\- ]", " ", s.lower()) + " "
        hit = [b for b in BANNED if f" {b} " in low]
        if hit:
            p.append(f"{name}: content gate words {hit}")
    first = TAG.split(plain(parts["part1"]))[0].split(".")[0]
    if not re.search(r"\?|every (night|morning|day|time)|someone|something|never|don't|shouldn't|wasn't|nobody|no one|wrong|again|one more|keeps|appear", first.lower()):
        p.append("part1: first sentence doesn't open a question or threat (end it with '?' or use a word like "
                 "'someone', 'something', 'never', 'wrong', 'again', 'nobody', 'keeps')")
    a, b2 = story["choices"]["A"]["label"], story["choices"]["B"]["label"]
    for b, lab in (("part2A", a), ("part2B", b2)):
        # the writer is told to recap live ("Okay. The chair asked me to sit. So I'm sitting."), so a recap is the choice
        # taken named in the opening words; the old "Last time..." openings still count
        start = plain(parts[b]).lower()
        if not (start.startswith(("last time", "previously", "yesterday"))
                or re.search(rf"\b{re.escape(lab.lower())}", " ".join(start.split()[:30]))):
            p.append(f"{b}: must open with a one-line recap that names the choice taken ('{lab}')")
    for lab in (a, b2):
        if not re.fullmatch(r"[A-Za-z]{2,10}", lab):
            p.append(f"choice label '{lab}' must be one short word")
        if lab.lower() not in parts["part1"].lower():
            p.append(f"part1 never says the choice '{lab}'")
    if a.lower() == b2.lower():
        p.append("both choices have the same label")
    if story["choices"].get("default") not in ("A", "B"):
        p.append("choices.default must be A or B")
    from .metadata import versions
    for k, t in story["titles"].items():
        for v, title in versions(t).items():
            if len(title) > 60:
                p.append(f"title {k}{v} over 60 chars")
            if not title.endswith("(Part 1)" if k == "part1" else "(Part 2)"):
                p.append(f"title {k}{v} must end with {'(Part 1)' if k == 'part1' else '(Part 2)'}")
    for k, t in story.get("thumbs", {}).items():
        for v, text in versions(t).items():
            if not 2 <= len(text.split()) <= 4:
                p.append(f"thumbnail {k}{v} needs 2-4 words: '{text}'")
    tags = story["hashtags"]
    if not 3 <= len(tags) <= 5:
        p.append("need 3-5 hashtags")
    prem = story["premise"].lower()
    for k in KNOWN:
        if difflib.SequenceMatcher(None, prem, k).ratio() > 0.6:
            p.append(f"premise too close to known story: {k}")
    if con is not None:
        for (old,) in con.execute("SELECT premise FROM stories"):
            if difflib.SequenceMatcher(None, prem, old.lower()).ratio() > 0.7:
                p.append(f"premise too close to an earlier story: {old}")
    return p


def save(con, story):
    """Stores a passing story and its three scripts; status becomes 'scripted'. Returns story id."""
    from .metadata import versions
    c = story["choices"]
    sid = con.execute(
        "INSERT INTO stories (premise, story_type, genre, title, caption, hashtags, thumbnail_text, idea, outline,"
        " choice_a, choice_b, default_choice, status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?, 'idea')",
        (story["premise"], story["story_type"], CONFIG["channel"]["genre"], versions(story["titles"]["part1"])["A"], story["caption"],
         " ".join(story["hashtags"]), story["thumbnail_text"], story["idea"], json.dumps(story["outline"]),
         c["A"]["label"], c["B"]["label"], c["default"])).lastrowid
    for part, branch, key in ((1, "", "part1"), (2, "A", "part2A"), (2, "B", "part2B")):
        con.execute("INSERT INTO scripts (story_id, part, branch, text, word_count, voice_settings) VALUES (?,?,?,?,?,?)",
                    (sid, part, branch, story["scripts"][key], len(words(story["scripts"][key])), json.dumps(CONFIG["voice"])))
    con.commit()
    db.set_story_status(con, sid, "scripted")
    return sid


def cue_problems(story):
    """Scene cues like "w:knocked" bind to the FIRST time a word is spoken. Flag cues whose word repeats (ambiguous)
    or never appears, so a writer can't silently time a shot to the wrong line."""
    p = []
    for key, scene in story["parts"].items():
        spoken = [re.sub(r"[^\w']", "", w).lower() for w in words(story["scripts"][key])]
        for word in sorted(set(re.findall(r'"w:([\w\']+)', json.dumps(scene)))):
            n = spoken.count(word.lower())
            if n != 1:
                p.append(f"{key}: cue word '{word}' is spoken {n} times (must be exactly once)")
        have = plain(story["scripts"][key]).count("[scare]")
        need = max([int(x) for x in re.findall(r'"scare(\d+)', json.dumps(scene))] or [0])
        if need > have:
            p.append(f"{key}: the scene uses scare{need} but the script has only {have} [scare] beat(s); add one")
    return p


def scene_for(story, key):
    """Merges the shared set with one part's scene. Part props with a set prop's name override that prop."""
    s = json.loads(json.dumps(story["set"]))
    part = json.loads(json.dumps(story["parts"][key]))
    by_name = {p.get("name"): p for p in s.setdefault("props", []) if p.get("name")}
    for p in part.pop("props", []):
        if p.get("name") in by_name:
            by_name[p["name"]].update(p)
        else:
            s["props"].append(p)
    s.update(part)
    s["name"] = f'{story["slug"]}_{key}'
    style = story.get("style") or {}
    look = CONFIG.get("looks", {}).get(style.get("look"))
    if look:  # the story's own colors; set.lights/fog keep their intensities
        lights, fog = s.setdefault("lights", {}), s.setdefault("fog", {})
        lights.update(ambientColor=look["ambient_color"], moonColor=look["moon_color"])
        lights.setdefault("ambient", look["ambient"]); lights.setdefault("moon", look["moon"])
        fog["color"] = look["fog_color"]; fog.setdefault("density", look["fog_density"])
    if style:
        s["style"] = {k: style.get(k) for k in ("camera", "pacing", "look", "setting")}
    # FORMAT_GUIDE: series pill, a stakes counter that moves with the scares, and key words coloured in the captions
    s["pill"] = f"HOLLOW FLOOR · PART {1 if key == 'part1' else 2}"
    s["hud"] = dict(story.get("hud") or {"label": "FLOOR", "from": 9 + zlib.crc32(story["slug"].encode()) % 5, "step": -1})
    s["hud"].update(part=1 if key == "part1" else 2, p1_scares=story["scripts"]["part1"].count("[scare]"))
    s["keywords"] = [story["choices"][k]["label"].lower() for k in ("A", "B")] + [w.lower() for w in story.get("keywords", [])]
    return s


PROP_TYPES = {"door", "bulb", "window", "bed", "table", "chair", "tv", "phone", "crate", "shelf", "couch", "lamp", "note", "fridge", "counter", "coin", "bottle", "plank", "liftdoor", "glow", "dryer"}
SHOT_TPLS = {"wide", "push", "face", "ots", "low", "insert", "peephole", "pov"}
EVENT_TYPES = {"flicker", "blackout", "dim", "off", "red", "flash", "peephole", "cctv", "card", "clock", "bubble"}  # clock/bubble: story clock and spoken lines (pix look)
CARD_KINDS = {"rule", "note", "phone"}  # flat look on-screen cards
SFX_TYPES = {"footsteps", "creak", "hit", "buzz", "knock", "ring"}
try:  # v3: any sound in the sfx/ library may be cued by name too (door_slam, phone_vibrate, chain, ...)
    SFX_TYPES |= {k for k, v in json.loads((ROOT / "sfx" / "manifest.json").read_text()).items() if not v["bed"]}
except FileNotFoundError:
    pass


PIC_MOVES = {"in", "out", "left", "right", "up", "down", "hold"}


def scene_problems(story):
    """Catches scene plans the renderer can't build (unknown props, shot targets that don't exist, bad templates)."""
    p = []
    set_props = {x.get("name") for x in story["set"].get("props", []) if x.get("name")}
    for x in story["set"].get("props", []):
        if x.get("type") not in PROP_TYPES:
            p.append(f"set: unknown prop type '{x.get('type')}'")
    pix = all((story["parts"].get(k) or {}).get("pics") for k in ("part1", "part2A", "part2B"))  # illustrated look: pictures, no 3D set
    if not pix and not story["set"].get("rooms"):
        p.append("set: needs at least one room")
    for key in ("part1", "part2A", "part2B"):
        sc = story["parts"].get(key)
        if not sc:
            p.append(f"{key}: missing scene"); continue
        names = set(set_props) | {x.get("name") for x in sc.get("props", []) if x.get("name")} | {c["id"] for c in sc.get("characters", [])}
        for x in sc.get("props", []):
            if x.get("name") not in set_props and x.get("type") not in PROP_TYPES:
                p.append(f"{key}: unknown prop '{x.get('name')}' / type '{x.get('type')}'")
        for c in sc.get("characters", []):
            if not c.get("path"):
                p.append(f"{key}: character '{c.get('id')}' has no path")
        for e in sc.get("events", []):
            if e.get("type") not in EVENT_TYPES:
                p.append(f"{key}: unknown event '{e.get('type')}'")
            elif e["type"] == "card" and (e.get("kind") not in CARD_KINDS or not (e.get("text") or e.get("lines"))):
                p.append(f"{key}: a card needs a kind in {sorted(CARD_KINDS)} and text (rule) or lines (note, phone)")
        for a in sc.get("audio", []):
            if a.get("type") not in SFX_TYPES:
                p.append(f"{key}: unknown sound '{a.get('type')}'")
            if a.get("type") in ("footsteps", "buzz") and "until" not in a:
                p.append(f"{key}: sound '{a['type']}' needs an \"until\" time (when it stops)")
        if pix:  # one picture per narrated beat; the monster must be drawn at least twice in Part 1 (owner 2026-12-09)
            pics = sc["pics"]
            if pics[0].get("t") != 0:
                p.append(f"{key}: the first picture must start at t=0")
            for i, x in enumerate(pics):
                if len(str(x.get("prompt", ""))) < 40:
                    p.append(f"{key}: picture {i} needs a full prompt (what is seen, who, where, light)")
                if x.get("move", "in") not in PIC_MOVES:
                    p.append(f"{key}: picture {i} move must be one of {sorted(PIC_MOVES)}")
            if key == "part1" and sum(bool(x.get("monster")) for x in pics) < 2:
                p.append('part1: show the monster in at least two pictures ("monster": true)')
            if key == "part1" and not sc.get("choiceCard"):
                p.append("part1: needs a choiceCard (the viewer vote)")
            if key != "part1" and not sc.get("endCard"):
                p.append(f"{key}: needs an endCard")
            continue
        shots = sc.get("shots", [])
        if not shots or shots[0].get("t") != 0:
            p.append(f"{key}: first shot must start at t=0")
        for s in shots:
            if "tpl" in s:
                if s["tpl"] not in SHOT_TPLS:
                    p.append(f"{key}: unknown shot template '{s['tpl']}'")
                if s["tpl"] in ("ots", "pov") and "at" not in s:
                    p.append(f"{key}: a '{s['tpl']}' shot needs \"at\" (what the camera looks at)")
                for k in ("target", "at"):
                    if k in s and s[k] not in names:
                        p.append(f"{key}: shot {k} '{s[k]}' is not a prop name or character id")
            elif "from" not in s or "look" not in s:
                p.append(f"{key}: a shot needs either tpl+target or from+look")
        if key == "part1" and not sc.get("choiceCard"):
            p.append("part1: needs a choiceCard (the viewer vote)")
        if key == "part1" and not any(c.get("kind") == "shadow" for c in sc.get("characters", [])):
            p.append('part1: the monster must be seen in Part 1 (a character with "kind": "shadow"; owner 2026-12-09)')
        if key != "part1" and not sc.get("endCard"):
            p.append(f"{key}: needs an endCard")
    return p


STYLE_KEYS = ("setting", "time", "look", "camera", "pacing", "protagonist")


def style_problems(story):
    """Every story declares its own look, camera, pacing, setting and protagonist (owner 2026-11-16: each video distinct)."""
    st, p = story.get("style") or {}, []
    for k in STYLE_KEYS:
        if not str(st.get(k, "")).strip():
            p.append(f"style.{k} is missing")
    if st.get("look") and st["look"] not in CONFIG.get("looks", {}):
        p.append(f"style.look '{st['look']}' must be one of {sorted(CONFIG.get('looks', {}))}")
    for k in ("camera", "pacing"):
        if st.get(k) and st[k] not in CONFIG["styles"][k]:
            p.append(f"style.{k} '{st[k]}' must be one of {sorted(CONFIG['styles'][k])}")
    tw, kinds = st.get("twists") or {}, CONFIG["styles"]["twist"]
    for b in ("A", "B"):
        if tw.get(b) not in kinds:
            p.append(f"style.twists.{b} must be one of {sorted(kinds)}")
    if tw.get("A") and tw.get("A") == tw.get("B"):
        p.append("the two endings use the same twist kind")
    return p


def recent_stories(story, n=4, root=None):
    """The n stories before this one (by file order), for the variety gate; for a new story, the newest n."""
    from .config import ROOT
    files = sorted((root or ROOT / "stories").glob("[0-9]*.json"))
    mine = [i for i, f in enumerate(files) if json.loads(f.read_text(encoding="utf-8")).get("slug") == story.get("slug")]
    files = files[:mine[0]] if mine else files
    return [json.loads(f.read_text(encoding="utf-8")) for f in files[-n:]]


def variety_problems(story, recent):
    """No two neighbours look, move or feel alike."""
    st, p = story.get("style") or {}, []
    sim = lambda a, b: difflib.SequenceMatcher(None, str(a).lower(), str(b).lower()).ratio()
    for i, old in enumerate(reversed(recent)):  # i = 0 is the story just before
        o = old.get("style") or {}
        if not o:
            continue
        if i < 2 and st.get("look") == o.get("look"):
            p.append(f"look '{st.get('look')}' was used by one of the last 2 stories ({old['slug']})")
        if i < 1 and st.get("camera") == o.get("camera") and st.get("pacing") == o.get("pacing"):
            p.append(f"same camera + pacing as the story before ({old['slug']})")
        if sim(st.get("setting"), o.get("setting")) > 0.6:
            p.append(f"setting too close to {old['slug']}: '{o.get('setting')}'")
        if i < 3 and sim(st.get("protagonist"), o.get("protagonist")) > 0.6:
            p.append(f"protagonist too close to {old['slug']}: '{o.get('protagonist')}'")
        if i < 2:
            for b, kind in ((st.get("twists") or {})).items():
                if kind in (o.get("twists") or {}).values():
                    p.append(f"ending {b} reuses twist '{kind}' from {old['slug']}")
    if recent and story.get("story_type") == recent[-1].get("story_type"):
        p.append(f"same story type as the story before ({recent[-1].get('story_type')})")
    return p


HINT = re.compile(r"\b(it|he|him|tall|thing|something|someone|angry)\b", re.I)


def _line_of(ref, lines):
    """Which line a time reference belongs to: "L3+0.5" -> 3, "w:lot" -> first line that says it; None for plain seconds."""
    if isinstance(ref, str):
        m = re.match(r"L(\d+)", ref)
        if m:
            return int(m.group(1))
        m = re.match(r"w:([\w']+)", ref)
        if m:
            return next((i for i, l in enumerate(lines) if m.group(1).lower() in re.findall(r"[\w']+", l["say"].lower())), None)
    return None


def pov_problems(ep, beats=False):
    """Gate for a first-person POV episode (render/pov, no narrator): "you" speak as one of the cast."""
    p, cast, lines, pov = [], ep.get("cast", {}), ep.get("lines", []), ep.get("pov", {})
    you = ep.get("you")
    if you not in cast:
        p.append("pov: 'you' must name the cast member the camera is")
    elif cast[you].get("look"):
        p.append(f"pov: {you} is the camera and can't also have a body (look)")
    if not lines:
        p.append("pov: no lines")
    if not any(l.get("who") == you for l in lines):
        p.append("pov: you never speak (no narrator, so your lines carry the context)")
    for i, l in enumerate(lines):
        if l.get("who") not in cast:
            p.append(f"line {i}: speaker '{l.get('who')}' is not in the cast")
        if l.get("mood") and l["mood"] not in MOODS:
            p.append(f"line {i}: unknown mood '{l['mood']}'")
        low = " " + re.sub(r"[^a-z\- ]", " ", l.get("say", "").lower()) + " "
        hit = [b for b in BANNED if f" {b} " in low]
        if hit:
            p.append(f"line {i}: content gate words {hit}")
    for who, c in cast.items():
        if who != you and not c.get("voice"):
            p.append(f"pov: {who} has no voice")
    if beats:  # the director makes the walk, the light and the hiding; check the monster rule on the beats
        dos = [b.get("do") for b in ep.get("beats", [])]
        hint = next((i for i, l in enumerate(lines) if l.get("who") != "monster" and HINT.search(l.get("say", ""))), None)
        for b in ep.get("beats", []):
            if b.get("do") == "appear":
                at = _line_of(f"w:{b.get('on', '')}", lines)
                if at is not None and (hint is None or at < hint or (at == hint and lines[at].get("who") == "monster")):
                    p.append(f"pov: {b.get('who')} appears at line {at} before the story hints at it")
        if "resume" not in dos and any(c.get("kind") == "monster" for c in cast.values()) and "appear" not in dos:
            p.append("pov: the monster is in the cast but never appears")
        return p
    if not pov.get("walk"):
        p.append("pov: no walk path (the camera must move like a handheld take)")
    if not any(b[1] for b in pov.get("beam", [[0, 1]])):
        p.append("pov: the flashlight is never on")
    ch = ep.get("overlay", {}).get("choice") or {}
    if not (ch.get("a") and ch.get("b")):
        p.append("pov: Part 1 needs the A/B choice card")
    # the monster is never shown before the story hints at it (a line about it, or a sound before it)
    hint = next((i for i, l in enumerate(lines) if l.get("who") != "monster" and HINT.search(l.get("say", ""))), None)
    for who, c in cast.items():
        if c.get("kind") != "monster":
            continue
        hide = (pov.get("stage", {}).get(who) or {}).get("hide")
        shown = next((k[0] for k in hide or [] if not k[1]), None) if hide else 0
        at = _line_of(shown, lines)
        if shown == 0 or at is None:
            p.append(f"pov: {who} must stay hidden until a line reveals it (hide: [[0, 1], [\"L<n>\"|\"w:word\", 0]])")
        elif hint is None or at <= hint:
            p.append(f"pov: {who} appears at line {at} before the story hints at it")
    return p


POV_PARTS = ("part1", "part2A", "part2B")


def episode_for(story, key):
    """One part of a POV story as a beat episode for pov_build (shared cast/place + that part's beats and card)."""
    ep = {k: story[k] for k in ("you", "cast", "place") if k in story}
    ep.update(json.loads(json.dumps(story["parts"][key])))
    ep["title"], ep["salt"] = f"{story.get('slug', 'pov')}_{key}", zlib.crc32(f"{story.get('slug')}{key}".encode()) % 1000
    if key == "part1":
        c = story["choices"]
        ep["choice"] = {"q": story["parts"]["part1"].get("question", ""), "a": f"A: {c['A']['label'].upper()}", "b": f"B: {c['B']['label'].upper()}", "next": 2}
        ep.pop("question", None)
    else:
        ep["endCard"] = {"chose": story["choices"][key[-1]]["label"].upper(), "title": "THE END?"}
    ep.setdefault("tail", 1.6)
    ep.setdefault("card_seconds", 5.0 if key == "part1" else 4.0)
    return ep


def pov_seconds(ep):
    """Estimated length of a beat episode before voicing: silent beats + [voice] secs_per_word a spoken word + the end card."""
    from . import pov_director
    t = 0.0
    for ln in pov_director.lines(ep):
        t += ln.get("at", ln.get("gap", 0.25)) + CONFIG["voice"].get("secs_per_word", 0.31) * len(ln.get("say", "").split())  # measured per engine
    return t + ep.get("tail", 1.6) + ep.get("card_seconds", 4.0)


def pov_story_problems(story, con=None):
    """Gate for a whole POV story (engine "pov"): each part's beats, the monster rule, lengths, and the post texts."""
    from . import pov_director
    p, v = [], CONFIG["video"]
    places = CONFIG.get("pov", {}).get("places", ["museum"])
    if story.get("place", {}).get("kind") not in places:
        p.append(f"place.kind must be one of {places}")
    for who, c in story.get("cast", {}).items():
        if c.get("kind") == "monster" and (c.get("form", "grin") not in pov_director.MONSTER_FORMS or c.get("body", "tall") not in pov_director.MONSTER_BODIES):
            p.append(f"cast.{who}: monster form must be one of {sorted(pov_director.MONSTER_FORMS)} and body one of {sorted(pov_director.MONSTER_BODIES)}")
    for key in POV_PARTS:
        if key not in story.get("parts", {}):
            p.append(f"{key}: missing"); continue
        ep = episode_for(story, key)
        beats = ep.get("beats", [])
        for i, b in enumerate(beats):
            if "do" in b and b["do"] not in pov_director.SECS:
                p.append(f"{key} beat {i}: unknown beat '{b['do']}' (use one of {sorted(pov_director.SECS)})")
            elif "do" not in b and not (b.get("who") and b.get("say")):
                p.append(f"{key} beat {i}: a line needs who and say")
        if any(("do" in b and b["do"] not in pov_director.SECS) or ("do" not in b and not (b.get("who") and b.get("say"))) for b in beats):
            continue
        ep["lines"] = pov_director.lines(ep)
        p += [f"{key}: {x}" for x in pov_problems(ep, beats=True)]
        secs = pov_seconds(ep)
        if not 62 <= secs <= 75:
            p.append(f"{key}: about {secs:.0f} s (need {62}-{75}); add or cut lines and silent beats")
        dos = [b.get("do") for b in beats]
        if key == "part1":
            if dos[:1] != ["arrive"]:
                p.append("part1: must start with arrive")
            if "appear" not in dos:
                p.append("part1: the monster never appears (appear beat)")
            if not story["parts"]["part1"].get("question"):
                p.append("part1: needs a question (the dilemma under WHAT WOULD YOU DO?)")
        elif dos[:1] != ["resume"]:
            p.append(f"{key}: must start with resume (Part 2 picks up exactly where Part 1 ended)")
        need = {"appear": ("who", "on"), "meet": ("who",), "taken": (), "resume": ("who", "by"), "sound": ("name",)}
        for i, b in enumerate(beats):
            for k in need.get(b.get("do"), ()):
                if k not in b:
                    p.append(f"{key} beat {i}: {b['do']} needs '{k}'")
            if b.get("do") == "appear" and b.get("on") and not any(b["on"].lower() in re.findall(r"[\w']+", l["say"].lower()) for l in ep["lines"]):
                p.append(f"{key} beat {i}: appear on '{b['on']}' but no line says that word")
    for lab in (story["choices"]["A"]["label"], story["choices"]["B"]["label"]):
        if not 1 <= len(lab.split()) <= 3 or len(lab) > 16:
            p.append(f"choice label '{lab}' must be 1-3 short words")
    from .metadata import versions
    for k, t in story.get("titles", {}).items():
        for vv, title in versions(t).items():
            if len(title) > 60:
                p.append(f"title {k}{vv} over 60 chars")
            if not title.endswith("(Part 1)" if k == "part1" else "(Part 2)"):
                p.append(f"title {k}{vv} must end with {'(Part 1)' if k == 'part1' else '(Part 2)'}")
    if not 3 <= len(story.get("hashtags", [])) <= 5:
        p.append("need 3-5 hashtags")
    t1 = story.get("titles", {}).get("part1")
    if isinstance(t1, dict) and len({str(v).lower() for v in t1.values()}) < 2:
        p.append("the two Part 1 titles (A and B) must be different")
    prem = story.get("premise", "").lower()
    for k in KNOWN:
        if difflib.SequenceMatcher(None, prem, k).ratio() > 0.6:
            p.append(f"premise too close to known story: {k}")
    if con is not None:
        for (old,) in con.execute("SELECT premise FROM stories"):
            if difflib.SequenceMatcher(None, prem, old.lower()).ratio() > 0.7:
                p.append(f"premise too close to an earlier story: {old}")
    return p


POV_SOUNDS = {"thump", "knock", "knock_hollow", "door_creak", "door_slam", "floor_creak", "glass_knock", "window", "boom"}


def toon_story_problems(story, con=None):
    """Gate for a whole toon story (engine "toon"): every part passes series.episode_problems, plus the post texts."""
    from . import series
    p, cast = [], {w: c for w, c in story.get("cast", {}).items() if not w.startswith("_")}
    parts = story.get("parts", {})
    for key in ("part1", "part2A", "part2B"):
        if key not in parts:
            p.append(f"missing {key}"); continue
        p += [f"{key}: {x}" for x in series.episode_problems(parts[key], cast, final=key != "part1")]
    ch = (parts.get("part1", {}).get("overlay") or {}).get("choice") or {}
    labs = {k: story.get("choices", {}).get(k, {}).get("label", "") for k in ("A", "B")}
    if ch and (labs["A"].upper(), labs["B"].upper()) != (ch.get("a"), ch.get("b")):
        p.append("choices must match the Part 1 choice card")
    from .metadata import versions
    for k, t in story.get("titles", {}).items():
        for vv, title in versions(t).items():
            if len(title) > 60:
                p.append(f"title {k}{vv} over 60 chars")
            if not title.endswith("(Part 1)" if k == "part1" else "(Part 2)"):
                p.append(f"title {k}{vv} must end with {'(Part 1)' if k == 'part1' else '(Part 2)'}")
    if not 3 <= len(story.get("hashtags", [])) <= 5:
        p.append("need 3-5 hashtags")
    t1 = story.get("titles", {}).get("part1")
    if isinstance(t1, dict) and len({str(v).lower() for v in t1.values()}) < 2:
        p.append("the two Part 1 titles (A and B) must be different")
    for k, t in story.get("thumbs", {}).items():
        for vv, text in versions(t).items():
            if not 2 <= len(str(text).split()) <= 4:
                p.append(f"thumbnail {k}{vv} needs 2-4 words: '{text}'")
    prem = story.get("premise", "").lower()
    for k in KNOWN:
        if difflib.SequenceMatcher(None, prem, k).ratio() > 0.6:
            p.append(f"premise too close to known story: {k}")
    if con is not None:
        for (old,) in con.execute("SELECT premise FROM stories"):
            if difflib.SequenceMatcher(None, prem, old.lower()).ratio() > 0.7:
                p.append(f"premise too close to an earlier story: {old}")
    return p


def toon_episode_for(story, key):
    """One part of a toon story as an episode for toon_build (the story's cast + that part's lines/scenes)."""
    ep = json.loads(json.dumps(story["parts"][key]))
    ep["cast"] = {w: {**c["look"], "voice": c["voice"], "pitch": c.get("pitch", 1.0), "sub": c["sub"]} for w, c in story["cast"].items() if not w.startswith("_")}
    if key != "part1":
        ep.setdefault("overlay", {})["chose"] = story["choices"][key[-1]]["label"].upper()
    return ep


def all_problems(story, con=None, recent=None):
    if story.get("engine") == "toon":
        return toon_story_problems(story, con)
    if story.get("engine") == "pov":  # a whole POV story from the writer
        return pov_story_problems(story, con)
    if "pov" in story or "beats" in story:  # one POV episode file (hollowfloor/pov_build.py)
        if "beats" in story:
            from . import pov_director
            story = dict(story, lines=pov_director.lines(story))
        return pov_problems(story, beats="beats" in story)
    recent = recent_stories(story) if recent is None else recent
    return check(story, con) + cue_problems(story) + scene_problems(story) + style_problems(story) + variety_problems(story, recent)
