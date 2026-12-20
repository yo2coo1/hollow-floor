"""Hollow Floor v2 series format (STYLE_BLUEPRINT.md): a story runs as numbered parts, viewers vote between parts,
and every part is a dialogue-only episode for the recurring cast (stories/cast.json in the data repo).

episode_problems() is the quality gate every written part must pass before it is rendered."""
import re

SETS = {"classroom": {"spots": {"door", "window", "hall", "hide", "back"}, "cams": {"wide", "door", "window", "pov", "room"}},
        "hallway": {"spots": {"exit", "near", "mid", "far", "props", "door"}, "cams": {"wide", "far", "props", "exit"}}}
POSES = {"stand", "crouch", "crouchLow", "sitFloor", "window"}
MOODS = {"calm", "tense", "scared", "panic", "whisper"}
SHOT_TYPES = {"close", "react", "over", "wide", "insert", "pov"}
GORE = re.compile(r"\b(blood|bloody|gore|guts|corpse|dead body|stab|stabbed|decapitat|kill(?:ed|ing)? (?:him|her|them))\b", re.I)


def words(s):
    return len(re.findall(r"[A-Za-z0-9']+", s))


def episode_problems(ep, cast, final=False):
    """Returns a list of problems (empty = good to render). final = the last part of a story: it ends, no vote."""
    p = []
    cast = {**cast, **(ep.get("extra_cast") or {})}  # extra_cast: voices with no body, e.g. {"radio": {"offscreen": true, "sub": "#4ade80"}}
    lines = ep.get("lines") or []
    if not 10 <= len(lines) <= 26:
        p.append(f"{len(lines)} lines (need 10-26 short lines)")
    total = sum(words(l.get("say", "")) for l in lines)
    if not 90 <= total <= 175:
        p.append(f"{total} spoken words (need 90-175 for a 60-75 s part)")
    who_said = set()
    for i, l in enumerate(lines):
        if l.get("who") not in cast:
            p.append(f"line {i}: unknown speaker {l.get('who')!r} (cast: {sorted(cast)})")
        who_said.add(l.get("who"))
        n = words(l.get("say", ""))
        if n == 0 or n > 14:
            p.append(f"line {i}: {n} words (keep every line 1-14 words, punchy)")
        if l.get("mood") and l["mood"] not in MOODS:
            p.append(f"line {i}: mood {l['mood']!r} not in {sorted(MOODS)}")
        if l.get("to") and l["to"] not in cast:
            p.append(f"line {i}: 'to' {l['to']!r} is not in the cast")
        if GORE.search(l.get("say", "")):
            p.append(f"line {i}: content gate (no gore or killing on screen): {l['say']!r}")
    if len(who_said & {w for w, c in cast.items() if not c.get("offscreen")}) < 3:
        p.append("at least 3 of the cast must speak")
    if lines and len(lines) > 2 and all(l.get("who") == lines[0].get("who") for l in lines[:3]):
        p.append("the opening needs back-and-forth, not one speaker")
    scenes = ep.get("scenes") or []
    if not 1 <= len(scenes) <= 2:
        p.append(f"{len(scenes)} scenes (need 1-2: one location change at most)")
    for k, sc in enumerate(scenes):
        s = sc.get("set")
        if s not in SETS:
            p.append(f"scene {k}: set {s!r} not in {sorted(SETS)}"); continue
        if sc.get("focus") and not isinstance(sc["focus"], list) and sc["focus"] not in SETS[s]["spots"]:
            p.append(f"scene {k}: focus {sc['focus']!r} not a spot of {s} ({sorted(SETS[s]['spots'])})")
        stage = sc.get("stage") or {}
        if set(stage) - set(cast):
            p.append(f"scene {k}: stage names not in cast: {sorted(set(stage) - set(cast))}")
        for who, st in stage.items():
            if st.get("pose", "stand") not in POSES:
                p.append(f"scene {k}: {who} pose {st.get('pose')!r} not in {sorted(POSES)}")
            at = st.get("at")
            if not (isinstance(at, list) and len(at) == 2 and all(isinstance(v, (int, float)) for v in at)):
                p.append(f"scene {k}: {who} needs at: [x, z]")
    if scenes and scenes[0].get("t0", 0) not in (0, "L0"):
        p.append("the first scene must start at 0")
    ov = ep.get("overlay") or {}
    ch = ov.get("choice") or {}
    if final and ch:
        p.append("this part ENDS the story: no overlay.choice")
    for side in () if final else ("a", "b"):
        if not re.fullmatch(r"[A-Z]{2,10}", str(ch.get(side, ""))):
            p.append(f"choice {side}: one UPPERCASE word, 2-10 letters")
    if ch.get("a") and ch.get("a") == ch.get("b"):
        p.append("the two choices must differ")
    for side in ("aWhy", "bWhy"):
        if len(str(ch.get(side, ""))) > 45:
            p.append(f"choice {side}: one short line, max 45 characters")
    for k, sc in enumerate(scenes):
        for h in sc.get("holds") or []:
            sign = h.get("sign") or []
            if sc.get("set") != "classroom":
                p.append(f"scene {k}: signs only in the classroom (the hallway has no lit faces)")
            if h.get("who") not in cast or not 1 <= len(sign) <= 3 or any(len(str(x)) > 8 for x in sign):
                p.append(f"scene {k}: a sign needs a cast member and 1-3 lines of at most 8 letters")
            if not (h.get("card") or {}).get("key"):
                p.append(f"scene {k}: a sign needs a clue card with a red key word")
    if sum(len(sc.get("holds") or []) for sc in scenes) > 2:
        p.append("at most 2 signs")
    for who, c in cast.items():
        if c.get("offscreen") and not any(l.get("tag") for l in lines if l.get("who") == who):
            p.append(f"{who} is offscreen: its lines need a tag (e.g. \"POLICE RADIO\")")
    cards = ov.get("cards") or []
    if len(cards) > 2:
        p.append("at most 2 clue cards")
    for c in cards:
        if not c.get("key") or words(c.get("text", "") + " " + c.get("key", "")) > 6:
            p.append("clue card: a short text plus a red key word (6 words max)")
    for sh in ep.get("shots") or []:
        if sh.get("type") not in SHOT_TYPES:
            p.append(f"shot type {sh.get('type')!r} not in {sorted(SHOT_TYPES)}")
    return p


# ---------------------------------------------------------------- writer (Gemini, see writer._llm)
import json  # noqa: E402

GUIDE = """You write one part of a vertical horror-comedy series for Shorts/Reels/TikTok. The style is proven by a series with
200K likes per part: four kids, dialogue only (NO narrator), short punchy lines, a scary rule to figure out, one joke
inside the fear, a character making an understandable bad choice that makes viewers yell at the screen, a clue shown
on screen, and a cliffhanger told as a PICTURE (e.g. the silhouette now standing between them and the exit).
Viewers vote between parts: the part ends on two one-word options.

HARD RULES
- 14-24 lines, every line 1-14 words, 110-160 spoken words in total (a 60-75 s part). At least 3 kids speak.
- Line 0 is the hook: the strangest true fact of the moment, said out loud, in the first 2 seconds.
- Stay in character (cast below): show flaws through what they DO and say, not by repeating catchphrases.
  Use at most ONE catchphrase in the whole part, and never the same one as the previous part. Add one funny line.
- The hook (line 0) is a concrete, specific, visual fact ("The bell just rang. It's one in the morning."), never a
  vague feeling or a comparison.
- No gore, no blood, no deaths on screen, no real people or brands. Scary, not graphic.
- "gap" = silence before a line in seconds (default 0.25; 1-2 s before a big beat; -0.1 = cuts in).
- mood: calm | tense | scared | panic | whisper.
- End on the choice: overlay.choice {a, b, aWhy, bWhy} = two different UPPERCASE single words, each with a one-line reason shown under its button (max 40 characters, lowercase, e.g. "the exit is right behind it.").
- 1-2 clue cards: {t0, t1, icon, title, text, key} where key is the red word(s), max 6 words total.

STAGING (the renderer only knows these)
- Sets and their spots / cameras:
  classroom: kids crouch between desks around x -1.4..1.0, z -0.7..0.3, facing the door at x -0.6, z -4.25 (a narrow window,
    lit hallway behind it). spots: door, window, hall, hide, back. cameras: wide, door, window, pov, room.
  hallway: a long school corridor seen from one end; the EXIT is at the far end (z -22). Put the kids at z 5 (off screen)
    when the hallway is only what they SEE through the door. spots: exit, near, mid, far, props. cameras: wide, far, props, exit.
    setOpts.props may include "hat", "radio" (clues lying on the floor). monster: {at: [0, -20.4]} = the tall silhouette;
    monster.move: [[t, x, z], ...] makes it jump closer (keep x 0, z between -20.4 and -6).
- scenes: [{t0, set, focus, stage: {who: {at: [x, z], pose}}, moves, poses, door, monster, setOpts, exposure}];
  at most 2 scenes: the room, then (once) the hallway they walk into or see; that one location change is the only cut
  (it goes through 4 black frames). Everything else is the camera gliding between speakers. The first scene starts at 0.
  poses: stand, crouch, crouchLow, sitFloor. moves: [{who, t0, t1, to: [x, z]}] walks someone (e.g. to the door at [-0.45, -3.55]).
  door: [[t, 0..1]] opens the classroom door. Hallway scenes use exposure 0.95.
- Times can be numbers or references: "L3" = start of line 3, "L3e" = its end, "w:radio" = when that word is spoken,
  "end", each with an optional offset ("L3e+0.4").
- A line may force a camera: "shot": {"type": "exit"|"far"|"props"|"wide"|"door"|"window"|"pov"|"close"|"react", "on": who, "push": 0.2}.
  Hallway lines need a hallway camera (exit, far, props, wide) because the kids are not in that set.
- Hold-up signs (the reference's best trick, use 1-2): scenes[].holds = [{who, sign: ["DON'T", "ANSWER", "BELL"], t0, t1,
  card: {icon, title, text, key}}]. The kid raises the sign between t0 and t1 (a short time reference like "L9" to "L9e+0.5"),
  max 3 lines of max 7 letters, and the clue card appears for exactly that time. Signs only in the classroom scene.
- A voice with no body (a radio, an intercom): extra_cast: {"radio": {"offscreen": true, "sub": "#4ade80"}} at the top level,
  and give each of its lines "tag": "POLICE RADIO". It never counts as one of the 3 speaking kids.
- sfx: [{t, type}] with type ring | knock | creak | hit | footsteps | buzz. fx: [{t, type: flash|red, dur}] on the big scare.
- overlay: {part, chose (the option viewers picked for this part, omit for part 1), stamp ("FRIDAY · 1:15 AM" style), cards, choice}.

The vote card at the end is automatic (frozen blurred frame, green and red buttons with your aWhy/bWhy reasons).
Return ONE JSON object with exactly the structure of the example (series, premise, rule, part, lines, scenes, fx, sfx, overlay)."""


def _cast_brief(cast):
    return json.dumps({w: {k: c[k] for k in ("name", "role", "flaw", "catch")} for w, c in cast.items() if not w.startswith("_")}, indent=1)


def write_part(series_json, n, chose, prev_parts, cast, example, llm=None, problems=None, final=False):
    """series_json: {series, premise, rule}; prev_parts: earlier part JSONs (their lines are the story so far)."""
    from .writer import _llm
    llm = llm or _llm
    story_so_far = [{"part": p["part"], "chose": (p.get("overlay") or {}).get("chose"), "lines": [f"{l['who']}: {l['say']}" for l in p["lines"]],
                     "choice": (p.get("overlay") or {}).get("choice")} for p in prev_parts]
    fix = "\n\nYour previous attempt had these problems; fix all of them:\n- " + "\n- ".join(problems) if problems else ""
    prompt = f"""{GUIDE}

CAST (always these four):
{_cast_brief(cast)}

SERIES: {json.dumps(series_json)}
STORY SO FAR: {json.dumps(story_so_far)}
Write PART {n}. {'Viewers chose: ' + chose + '. Open on the consequence of that choice right away.' if chose else 'This is the first part: establish the place, the rule and the threat fast.'}
{'This part ENDS the story: resolve the rule with a twist, no choice card, overlay.choice must be left out.' if final else ''}
Each part must escalate: the threat gets closer or a new rule is learned. Don't repeat a line from earlier parts.

Example part (format reference only; write something new):
{json.dumps(example, ensure_ascii=False)}{fix}"""
    return llm(prompt, temperature=0.85)


def write_valid_part(series_json, n, chose, prev_parts, cast, example, llm=None, tries=3, final=False):
    problems = None
    for _ in range(tries):
        try:
            ep = write_part(series_json, n, chose, prev_parts, cast, example, llm, problems, final)
            problems = episode_problems(ep, {w: c for w, c in cast.items() if not w.startswith("_")}, final)
        except Exception as e:  # malformed answer: one failed try
            ep, problems = None, [f"the JSON did not match the example's structure ({type(e).__name__}: {e})"]
        if not problems:
            ep["part"] = n
            ep.setdefault("overlay", {})["part"] = n
            if chose:
                ep["overlay"]["chose"] = chose
            return ep
    raise RuntimeError(f"part {n} failed the gate after {tries} tries: {problems[:4]}")
