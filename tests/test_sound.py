"""Self-check for sound v3 planning and cuts timed to hits. python -m tests.test_sound"""
import math

from hollowfloor import build, sound

# cut snapping: the nearest cut moves onto the hit; an impossible hit is reported
shots = [{"t": 0}, {"t": 3.0}, {"t": 6.5}, {"t": 9.0}]
missed = build.snap_cuts(shots, [6.0, 30.0], 12.0)
assert [s["t"] for s in shots] == [0, 3.0, 6.0, 9.0], shots
assert missed == [30.0], missed

scene = {"duration": 20.0, "style": {"look": "storm", "setting": "an empty parking garage"},
         "shots": [{"t": 0, "from": [0, 1.6, 3], "look": [0, 1, 0]}, {"t": 10, "from": [0, 1.6, 3], "look": [0, 1, 0]}],
         "characters": [{"id": "me", "path": [[0, 0, 0], [2, 0, 0], [5, 0, -3]]}],
         "events": [{"type": "flicker", "t": 4, "until": 5}],
         "audio": [{"type": "knock", "t": 8.0}, {"type": "knock", "t": 11.6}]}
p = sound.plan(scene, {"scare1": 12.01}, fps=24)
assert p["surface"] == "step_concrete" and "bed_rain" in p["beds"] and "bed_drone" not in p["beds"], p  # no constant drone (owner 2026-12-09)
assert all(h["until"] - h["t"] <= 1.0 for h in p["hums"]), p  # buzz only as a short flicker
steps = [c["t"] for c in p["cues"] if c["name"] == "step_concrete"]
assert steps and all(2 < t < 5 for t in steps), steps  # only while walking (path moves from 2 s to 5 s)
assert all(abs(((t * 9 - math.pi / 2) / math.pi) - round((t * 9 - math.pi / 2) / math.pi)) < 0.01 for t in steps)  # on foot plants
hit = round(12.01 * 24) / 24
assert p["silences"] == [[round(hit - sound.SILENCE, 3), round(hit, 4)]], p["silences"]
assert not any(c["name"] == "knock" and c["t"] == 11.6 for c in p["cues"]), "a cue inside the planned silence must be dropped"
assert any(c["name"] == "knock" for c in p["cues"]) and any(c["name"] == "boom" and c.get("hit") for c in p["cues"])
assert sound.plan(scene, {"scare1": 12.01}, salt=1)["salt"] == 1
print("sound self-check: OK")
# motion foley: a door that swings on screen with no cue gets a creak; a still door and an already-cued swing do not
sc = {"props": [{"name": "d", "type": "door", "open": [[1.0, 0], [1.8, 80]]}, {"name": "e", "type": "door", "open": [[0, 0], [9, 0]]}]}
from hollowfloor import sound as _s
assert [c["name"] for c in _s.shot_foley(sc, [], 60)] == ["door_creak"]
assert _s.shot_foley(sc, [{"t": 1.2, "name": "knock"}], 60) == []
print("motion foley self-check: OK")
