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
print("flat self-check: OK")
