"""python -m tests.test_pov  (first-person POV episodes: gate + footfalls)"""
import copy
from hollowfloor import pov_build, story

ep = {"you": "me", "cast": {"me": {"voice": "am_liam"}, "her": {"voice": "af_nicole", "look": {}}, "monster": {"voice": "am_onyx", "kind": "monster"}},
      "lines": [{"who": "me", "say": "Hello?"}, {"who": "her", "say": "He is coming."}, {"who": "her", "say": "Run now!"}],
      "pov": {"walk": [[0, 0, 0], [4, 0, -5]], "beam": [[0, 1]], "stage": {"monster": {"hide": [[0, 1], ["w:run", 0]]}}},
      "overlay": {"choice": {"a": "A: STAY", "b": "B: RUN"}}}
assert story.all_problems(ep) == [], story.all_problems(ep)
early = copy.deepcopy(ep); early["pov"]["stage"]["monster"]["hide"] = [[0, 1], ["L0", 0]]
assert any("before the story hints" in x for x in story.all_problems(early))
never = copy.deepcopy(ep); del never["pov"]["stage"]["monster"]
assert any("must stay hidden" in x for x in story.all_problems(never))
body = copy.deepcopy(ep); body["cast"]["me"]["look"] = {"top": "#000"}
assert any("camera" in x for x in story.all_problems(body))
# footfalls: none while standing, ~0.55 s apart walking, closer when running
steps = pov_build.footfalls([[0, 0, 0], [1, 0, 0], [5, 0, -5], [6, 0, -5], [8, 0, -14]], 8)
assert not [t for t in steps if t < 0.9] and not [t for t in steps if 5.05 < t < 5.9]
walk = [b - a for a, b in zip(steps, steps[1:]) if b < 5]; run = [b - a for a, b in zip(steps, steps[1:]) if a > 6.1]
assert 0.45 < sum(walk) / len(walk) < 0.65 and sum(run) / len(run) < 0.42, (walk, run)

# director: beats -> lines with the right gaps, then a consistent take from (fake) voiced timings
from hollowfloor import pov_director as D
def fake_timeline(lines):
    t, out = 0.0, []
    for l in lines:
        t = l.get("at", t + l.get("gap", 0.25)); d = 0.31 * len(l["say"].split())
        out.append({"who": l["who"], "t0": t, "t1": t + d, "words": [{"w": w, "t0": t + i * 0.31, "t1": t + (i + 1) * 0.31} for i, w in enumerate(l["say"].split())]})
        t += d
    return out
S = lambda w, x: {"who": w, "mood": "tense", "say": x}
p1 = {"you": "me", "salt": 3, "beats": [{"do": "arrive"}, S("me", "First night here."), {"do": "walk", "secs": 4}, {"do": "sound", "name": "scrape", "side": "right"},
      S("me", "Hello?"), {"do": "walk", "secs": 3}, {"do": "meet", "who": "her", "side": "left"}, S("her", "It is coming for us."),
      S("her", "We have no time left."), {"do": "appear", "who": "monster", "on": "time"}, {"do": "pause", "secs": 1}, S("her", "Run!"),
      {"do": "flee"}, {"do": "taken", "who": "her", "by": "monster"}, {"do": "look_hand"}, {"do": "look_back"}, S("monster", "Too late.")]}
ls = D.lines(p1)
assert ls[0]["at"] == 1.3 and ls[1]["gap"] == 6.85 and ls[2]["gap"] == 5.25, ls[:3]
tl = fake_timeline(ls)
pov, snd, ov = D.stage(p1, tl)
ts = [k[0] for k in pov["walk"]]
assert ts == sorted(ts) and [k[0] for k in pov["look"]] == sorted(k[0] for k in pov["look"])
assert max(k[2] for k in pov["walk"]) <= 2.45, "never through the doors"
assert len([c for c in snd["cues"] if c.get("hit")]) == 2 and len(pov["jolts"]) >= 2
assert any(c["name"] == "floor_creak" for c in snd["cues"]), "unknown sound mapped to one we have"
assert pov["stage"]["monster"]["hide"][1][0] >= tl[3]["t0"] and pov["stage"]["monster"]["hide"][1][0] < tl[3]["t1"], "he appears on the word, not before"
p2 = {"you": "me", "beats": [{"do": "resume", "who": "her", "by": "monster"}, S("monster", "You came back."), {"do": "pull"}, S("her", "Go!"),
      {"do": "turn"}, {"do": "flee", "secs": 1.2}, {"do": "doors", "open": True}, S("her", "We made it.")]}
pov, snd, ov = D.stage(p2, fake_timeline(D.lines(p2)))
assert pov["grabs"][0].get("until"), "pulled free"
assert any(f["type"] == "black" for f in pov["fx"])
from hollowfloor import pov_writer as W
from hollowfloor.config import CONFIG as _C
assert set(_C["pov"]["places"]) <= set(D.PLACES), "every configured place is described to the writer"
_rp = W.recent_places
W.recent_places = lambda n=4: ["school", "museum", "motel", "subway", "hospital"][:n]
assert W.next_place() == "hospital", "the place used longest ago comes next"
W.recent_places = lambda n=4: ["museum"]
assert W.next_place() != "museum", "never the same place twice running"
W.recent_places = _rp
assert "hospital ward" in D.screen({"you": "me", "place": {"kind": "hospital"}, "beats": [S("me", "Hello?")]})[0]["see"]
_old = {"place": "museum", "cast": {"her": {"voice": "af_bella", "look": {"top": "#3366aa", "hair": "#222"}}, "monster": {"form": "grin", "body": "tall"}}}
_new = {"you": "me", "place": {"kind": "museum"}, "cast": {"me": {}, "her": {"voice": "af_bella", "look": {"top": "#3366aa"}}, "monster": {"kind": "monster", "form": "grin"}}}
assert len(W.repeat_problems(_new, _old)) == 3, "same place, same monster, same person are all flagged"
_new = {"you": "me", "place": {"kind": "subway"}, "cast": {"me": {}, "him": {"voice": "am_adam", "look": {"top": "#aa7733", "hair": "#ddd"}}, "monster": {"kind": "monster", "form": "eyes", "body": "hunched"}}}
assert W.repeat_problems(_new, _old) == [] and W.repeat_problems(_new, None) == []
# owner 2026-12-20: never over 60 s (a longer upload is a normal YouTube video, not a Short)
assert _C["video"]["max_seconds"] <= 60 and _C["video"]["pov_seconds"][1] < 60
_s = {"you": "me", "parts": {"part1": {"beats": [{"do": "appear", "who": "monster", "on": "word"}, {"who": "me", "say": "Run now"}]}}}
_s["parts"]["part1"]["beats"].reverse(); W._tidy(_s)
assert _s["parts"]["part1"]["beats"][1]["on"] == "now", "a demo 'word' becomes the last spoken word before it"
# auto-trim: a part a few seconds over the window comes back inside it (silence first, then your longest lines), no LLM call
import copy
from hollowfloor import pov_writer as _pw
from hollowfloor.writer import _json
_s = copy.deepcopy(_pw.EXAMPLE)
_b = _s["parts"]["part1"]["beats"]
_len = lambda: story.pov_seconds(story.episode_for(_s, "part1"))
_b.insert(1, {"do": "walk", "secs": 3.0})
while _len() < _pw.HI + 3:  # 3-5 s over: inside what the auto-trim takes on
    _b.insert(2, {"who": _s["you"], "mood": "tense", "say": "Keep going."})
_pw._trim(_s)
assert _pw.LO <= _len() <= _pw.HI - 0.4, _len()
assert _b[1]["secs"] < 3.0, "silence is trimmed first"
assert _json('{"a": 1}\n{"b": 2}') == {"a": 1} and _json('Sure:\n```json\n{"a": {"b": 2}}\n```') == {"a": {"b": 2}}  # "Extra data"
_old = {"cast": {"m": {"kind": "monster", "form": "blank", "body": "tall"}}}
assert all(_pw._shape(_old) != ("blank", "tall") for _ in range(40)), "the code picks a monster shape unlike the last set's"
assert "use exactly this form and body" in _pw._prompt({"premise": "x"}, [], kind="museum", shape=("eyes", "hunched"))
# the monster-hint gate checks the line the appear beat follows, not the first line that happens to share its word
_ep = {"cast": {"me": {}, "monster": {"kind": "monster", "voice": "x"}}, "you": "me", "beats": [
    {"who": "me", "mood": "calm", "say": "Just one more door here."},
    {"do": "walk", "secs": 1}, {"who": "me", "mood": "tense", "say": "Something is standing there, by the door."},
    {"do": "appear", "who": "monster", "on": "door"}]}
_ep["lines"] = D.lines(_ep)
assert not [x for x in story.pov_problems(_ep, beats=True) if "hints" in x], story.pov_problems(_ep, beats=True)
_ep["beats"].insert(0, {"do": "appear", "who": "monster", "on": "door"}); _ep["beats"].pop()
_ep["lines"] = D.lines(_ep)
assert [x for x in story.pov_problems(_ep, beats=True) if "hints" in x]
# Part 2 screen notes never say the monster is behind you while you face it
_sc = D.screen({"you": "me", "beats": [{"do": "resume", "who": "ann", "by": "monster"}, {"who": "me", "say": "Ann!"},
    {"do": "pull"}, {"who": "ann", "say": "Thank you."}, {"do": "turn"}, {"who": "me", "say": "Run!"}]})
assert "near the way out" in _sc[0]["see"] and "right behind" not in _sc[1]["see"] and "right behind you" in _sc[2]["see"], _sc
from hollowfloor import qc  # planned darkness (the lamps dying) must not fail the black/frozen picture checks
assert qc.lamp_dark([[0, 1], [10, 0.05], [10.8, 1], [24.0, 0]], 50) == [(10, 11.3), (24.0, 50.5)], qc.lamp_dark([[0, 1], [10, 0.05], [10.8, 1], [24.0, 0]], 50)
print("pov self-check: OK")
