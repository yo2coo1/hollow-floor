"""python -m tests.test_format  (FORMAT_GUIDE: pill, stakes counter, key words, share line)"""
import json
from hollowfloor import metadata, story

s = json.load(open("stories/0001_notes.json", encoding="utf-8"))
p1, p2 = story.scene_for(s, "part1"), story.scene_for(s, "part2A")
assert p1["pill"].endswith("PART 1") and p2["pill"].endswith("PART 2")
assert p1["hud"]["label"] == "FLOOR" and 9 <= p1["hud"]["from"] <= 13 and p2["hud"]["part"] == 2
assert all(c["label"].lower() in p1["keywords"] for c in (s["choices"]["A"], s["choices"]["B"]))
assert story.scene_for(dict(s, hud={"label": "HOUR", "from": 1, "step": 1}), "part1")["hud"]["label"] == "HOUR"
cap = metadata.post_text(s, "part1", "youtube", 1)["caption"]
assert any(l in cap for l in metadata.SHARE) and cap.rstrip().split("\n")[-1].startswith("#")
assert "Send this to Sam." in metadata.post_text(dict(s, share="Send this to Sam."), "part1", "tiktok", 1)["caption"]
print("format self-check: OK")
