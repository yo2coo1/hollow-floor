"""python -m tests.test_writer — exercises the writer's gates with a fake LLM (no API key needed)."""
import copy, json, tempfile
from pathlib import Path
from hollowfloor import db, story, writer

story.recent_stories = lambda *a, **k: []  # isolate from the real stories/ folder (the variety gate would compare against them)

base = json.load(open("stories/0011_guestbook.json", encoding="utf-8"))
base["parts"]["part1"]["characters"].append({"id": "it", "kind": "shadow", "path": [[0, 0, -2]], "visible": [[0, 0]]})  # new stories must show the monster in Part 1
calls = {"write": 0}

def fake(prompt, temperature=0.9):
    if '"ideas"' in prompt:
        return {"ideas": [{"premise": "A motel ice machine fills every bucket with someone else's room key", "story_type": "night shifts",
                           "cliffhanger": "x", "choice_a": "OPEN", "choice_b": "HIDE", "hook": 9, "animatable": 8, "originality": 8}]}
    if prompt.startswith("Lengthen"):  # the narrow lengthen pass: hands back the full-length script
        calls["lengthen"] = calls.get("lengthen", 0) + 1
        return {"scripts": {"part1": base["scripts"]["part1"]}}
    if "strict editor" in prompt:
        return {"hook": 8, "clarity": 8, "pacing": 8, "safety": 10, "notes": "ok"}
    calls["write"] += 1
    s = copy.deepcopy(base)
    s["premise"] = "A motel ice machine fills every bucket with someone else's room key, and tonight it gives me my own."
    s["slug"] = "ice_machine"
    if calls["write"] == 1:             # first draft breaks a gate: too short, must be rewritten
        s["scripts"]["part1"] = "Too short. [scare]"
    return s

con = db.connect(":memory:")
writer.ROOT = Path(tempfile.mkdtemp())  # don't write into the real stories/ folder
(writer.ROOT / "stories").mkdir()
sid, path = writer.write_one(con, llm=fake)
assert calls["write"] == 1 and calls["lengthen"] == 1 and path.exists()  # a short draft is lengthened, not rewritten
assert con.execute("SELECT status FROM stories WHERE id=?", (sid,)).fetchone()[0] == "scripted"
assert con.execute("SELECT COUNT(*) FROM scripts WHERE story_id=?", (sid,)).fetchone()[0] == 3
print("writer self-check: OK")
