"""python -m tests.test_writer — exercises the writer's gates with a fake LLM (no API key needed)."""
import copy, json, tempfile
from pathlib import Path
from hollowfloor import db, story, writer

story.recent_stories = lambda *a, **k: []  # isolate from the real stories/ folder (the variety gate would compare against them)

base = json.load(open("stories/0011_guestbook.json", encoding="utf-8"))
base["parts"]["part1"]["characters"].append({"id": "it", "kind": "shadow", "path": [[0, 0, -2]], "visible": [[0, 0]]})  # new stories must show the monster in Part 1
calls = {"write": 0, "lengthen": 0}

def fake(prompt, temperature=0.9):
    if "the whole fixed script" in prompt:  # the repair pass fixes only the failing part
        calls["lengthen"] += 1
        part = next(k for k in ("part1", "part2A", "part2B") if f"script ({k})" in prompt)
        return {"text": base["scripts"][part]}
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
    if calls["write"] == 1:  # first draft: script faults (repaired part by part) and a too-long title (needs a rewrite)
        s["scripts"]["part1"] = "Too short. [scare]"
        s["scripts"]["part2A"] += " {alien: Hello.}"
        s["titles"]["part1"] = "x" * 70 + " (Part 1)"
    else:
        assert "previous attempt had these problems" in prompt  # the rewrite sees the gate failures
    return s

con = db.connect(":memory:")
writer.ROOT = Path(tempfile.mkdtemp())  # don't write into the real stories/ folder
(writer.ROOT / "stories").mkdir()
sid, path = writer.write_one(con, llm=fake)
assert calls["write"] == 2 and calls["lengthen"] == 2 and path.exists()

# beats: a 40-word stretch gets a [pause] at a sentence end, never inside a dialogue tag
long = " ".join(["One two three four five six seven eight nine ten."] * 4) + " {mom: Come here. Now.} Done."
fixed = writer._add_beats(long)
assert "[pause]" in fixed and max(len(g.split()) for g in story.TAG.split(story.plain(fixed))[::2]) <= 30
assert "{mom: Come here. Now.}" in fixed

# recap gate: a live recap naming the choice passes; one that never names it fails
s = copy.deepcopy(base)
lab = s["choices"]["A"]["label"]
s["scripts"]["part2A"] = f"Okay. I chose to {lab.lower()}. " + s["scripts"]["part2A"].split(".", 1)[1]
assert not [p for p in story.check(s) if p.startswith("part2A: must open")]
s["scripts"]["part2A"] = "Okay. Here we go. " + s["scripts"]["part2A"].split(".", 2)[2].replace(lab.lower(), "x").replace(lab, "x")
assert [p for p in story.check(s) if p.startswith("part2A: must open")]
assert con.execute("SELECT status FROM stories WHERE id=?", (sid,)).fetchone()[0] == "scripted"
assert con.execute("SELECT COUNT(*) FROM scripts WHERE story_id=?", (sid,)).fetchone()[0] == 3
print("writer self-check: OK")

# scare cues: the gate flags a scene cue past the script's last [scare]; the build falls back to the last scare
from hollowfloor import build
s = copy.deepcopy(base)
s["parts"]["part1"].setdefault("events", []).append({"t": "scare9", "type": "flash"})
assert any("uses scare9" in p for p in story.cue_problems(s))
assert build.resolve({"t": "scare2+0.5"}, {"scare1": 10.0, "end": 60.0}, []) == {"t": 10.5}
assert build.resolve("end", {"end": 60.0}, []) == 60.0
print("scare cue self-check: OK")

# a buzz/footsteps sound with no "until" is flagged by the gate and still mixes (short default span)
import numpy as np, soundfile as sf
from hollowfloor import audio
s = copy.deepcopy(base)
s["parts"]["part1"].setdefault("audio", []).append({"type": "buzz", "t": 1.0})
assert any("needs an \"until\"" in p for p in story.scene_problems(s))
tmp = Path(tempfile.mkdtemp())
sf.write(str(tmp / "v.wav"), np.zeros(audio.SR * 5, np.float32), audio.SR)
audio.mix(tmp / "v.wav", tmp / "m.wav", events=[{"type": "buzz", "t": 1.0}, {"type": "footsteps", "t": 2.0}])
print("sound span self-check: OK")

# an ots/pov shot with no "at" is flagged by the gate and still builds (looks straight ahead)
from hollowfloor import director
s = copy.deepcopy(base)
sc = s["parts"]["part1"]
who = sc["characters"][0]["id"]
sc["shots"].append({"t": 5.0, "tpl": "pov", "target": who})
assert any('needs "at"' in p for p in story.scene_problems(s))
cam = director.camera(sc["shots"][-1], sc, 6.0)
assert len(cam["look"]) == 3
print("shot at self-check: OK")

# mechanical slips are fixed by code before the gate: reused look / camera+pacing, misspelled twist, buzz with no end
from hollowfloor.config import CONFIG
s = copy.deepcopy(base)
prev = {"look": "sodium", "camera": "handheld", "pacing": "steady"}
orig_recent = story.recent_stories
story.recent_stories = lambda st, n=4, root=None: [{"slug": "before", "style": prev}]
try:
    s["style"].update(look="sodium", camera="handheld", pacing="steady", twists={"A": "Followed Home", "B": "loop"})
    s["parts"]["part1"].setdefault("audio", []).append({"type": "buzz", "t": 3.0})
    writer._vary(s)
    st = s["style"]
    assert st["look"] != "sodium" and st["look"] in CONFIG["looks"]
    assert (st["camera"], st["pacing"]) != ("handheld", "steady") and st["pacing"] in CONFIG["styles"]["pacing"]
    assert st["twists"] == {"A": "followed-home", "B": "loop"}
    assert s["parts"]["part1"]["audio"][-1]["until"] == 5.5
    assert not [p for p in story.variety_problems(s, story.recent_stories(s)) if "look" in p or "camera" in p]
finally:
    story.recent_stories = orig_recent
print("vary self-check: OK")
