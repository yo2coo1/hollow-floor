"""python -m tests.test_toon: the v2 (toon) episode format: quality gate, time references and the automatic camera plan."""
from hollowfloor import series, toon_build

cast = {w: {} for w in ("mara", "dev", "tess", "jonah")}
good = {
    "lines": [{"who": ["mara", "dev", "tess", "jonah"][i % 4], "say": "We should not be here right now okay"} for i in range(14)],
    "scenes": [{"t0": 0, "set": "classroom", "focus": "door", "stage": {"mara": {"at": [0, 0], "pose": "crouch"}}}],
    "overlay": {"choice": {"a": "HIDE", "b": "RUN"}, "cards": [{"text": "it can't", "key": "see"}]},
}
assert series.episode_problems(good, cast) == [], series.episode_problems(good, cast)
bad = {**good, "lines": good["lines"][:3] + [{"who": "zoe", "say": "There is blood everywhere"}],
       "overlay": {"choice": {"a": "run", "b": "run"}}, "scenes": [{"t0": 5, "set": "mall"}]}
probs = " | ".join(series.episode_problems(bad, cast))
for needle in ("lines (need", "unknown speaker", "content gate", "set 'mall'", "UPPERCASE", "first scene"):
    assert needle in probs, (needle, probs)

# time references: line starts/ends, spoken words, the end, with offsets
lines = [{"who": "mara", "t0": 0.4, "t1": 1.6}, {"who": "dev", "t0": 2.0, "t1": 3.5}]
words = [{"w": "Somebody's", "t0": 0.4, "t1": 0.9}, {"w": "radio?", "t0": 2.6, "t1": 3.1}]
r = toon_build.resolve({"a": "L1", "b": "L0e+0.4", "c": ["w:radio", "end-1"], "d": "door"}, lines, words, 3.5)
assert r == {"a": 2.0, "b": 2.0, "c": [2.6, 2.5], "d": "door"}, r

# camera plan: opens wide, cuts to speakers, never holds one shot longer than 3.5 s
lines = [{"who": "mara", "t0": 2.0, "t1": 3.0}, {"who": "dev", "t0": 3.2, "t1": 7.5}, {"who": "tess", "t0": 7.7, "t1": 8.5}]
shots = toon_build.auto_shots({}, lines, [{"t0": 0}], 12.0)
assert shots[0] == {"t": 0, "type": "wide"} and any(s.get("on") == "dev" and s["type"] == "close" for s in shots)
assert any(s["type"] == "react" for s in shots)  # the 4 s line gets a reaction cut
ts = [s["t"] for s in shots] + [12.0]
assert all(s.get("glide") for s in shots[1:]) and not shots[0].get("glide")  # only the scene start is a cut
assert all(b - a <= 3.51 for a, b in zip(ts, ts[1:])), ts
# a voice with no body (radio) never gets a close-up
rl = [{"who": "radio", "to": "mara", "t0": 2.0, "t1": 3.0}, {"who": "mara", "t0": 3.2, "t1": 4.0}]
rs = toon_build.auto_shots({"cast": {"radio": {"offscreen": True}, "mara": {}}}, rl, [{"t0": 0}], 6.0)
assert not any(s.get("on") == "radio" for s in rs), rs
# hallway: nobody is lit there, so only its authored cameras (never a close-up), and they alternate
hl = [{"who": "mara", "t0": 6.0, "t1": 7.0}, {"who": "dev", "t0": 7.2, "t1": 8.2}, {"who": "tess", "t0": 8.4, "t1": 9.4}]
hs = toon_build.auto_shots({}, hl, [{"t0": 0, "set": "classroom"}, {"t0": 5.0, "set": "hallway"}], 12.0)
assert not any(s["type"] in ("close", "react") for s in hs if s["t"] >= 5.0), hs
assert [s["type"] for s in hs if s["t"] >= 5.5][:2] != ["exit", "exit"], hs
# signs: classroom only, cast member, short lines, with a clue card; an offscreen voice needs its tag
sg = {**good, "scenes": [{"t0": 0, "set": "classroom", "focus": "door", "stage": {"mara": {"at": [0, 0]}},
      "holds": [{"who": "mara", "sign": ["DON'T", "ANSWER", "THE BELL AGAIN"], "t0": 1, "t1": 3}]}], "extra_cast": {"radio": {"offscreen": True}}}
sp = " | ".join(series.episode_problems(sg, cast))
for needle in ("1-3 lines of at most 8 letters", "clue card with a red key word", "radio is offscreen"):
    assert needle in sp, (needle, sp)
print("toon self-check: OK")
