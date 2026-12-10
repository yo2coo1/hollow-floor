"""python -m tests.test_flat  (flat 2D look: config switch, card events checked before render)"""
import json
from hollowfloor import story
from hollowfloor.config import CONFIG

assert CONFIG["render"]["style"] == "flat"
s = json.load(open("stories/0001_notes.json", encoding="utf-8"))
ok = {"type": "card", "kind": "rule", "t": 1, "until": 2, "n": 1, "text": "Lock the door"}
bad = {"type": "card", "kind": "poster", "t": 1}
s["parts"]["part1"].setdefault("events", []).append(ok)
assert not [p for p in story.scene_problems(s) if "card" in p]
s["parts"]["part1"]["events"].append(bad)
assert [p for p in story.scene_problems(s) if "card" in p]
s["parts"]["part1"]["characters"] = [c for c in s["parts"]["part1"]["characters"] if c.get("kind") != "shadow"]
assert [p for p in story.scene_problems(s) if "monster" in p]  # Part 1 must show the monster
# illustrated look: parts carry pictures instead of a 3D set; the monster must be drawn in two Part 1 pictures
long = "A tired worker sits alone in a small glass booth at night, fog outside, one desk lamp on."
for k in ("part1", "part2A", "part2B"):
    s["parts"][k].update(props=[], events=[]); s["parts"][k]["pics"] = [{"t": 0, "prompt": long, "move": "in"}, {"t": 3, "prompt": long + " The monster grins.", "monster": True, "cut": True}]
s["set"] = {}
assert [p for p in story.scene_problems(s) if "monster" in p]  # only one monster picture
s["parts"]["part1"]["pics"].append({"t": 6, "prompt": long + " Its hand on the glass.", "monster": True, "move": "left"})
assert not story.scene_problems(s), story.scene_problems(s)
s["parts"]["part1"]["pics"][0]["move"] = "spin"
assert [p for p in story.scene_problems(s) if "move" in p]
assert story.scene_for(s, "part1")["pics"]  # an empty set still merges
print("flat self-check: OK")
