"""Renders one part with the current engine into out/v3test/ and runs the quality gate. Nothing is posted or saved to the DB.
  python scripts/test_v3.py <story_json> <part key>   e.g. stories/0022_model_home.json part2B"""
import json
import sys
import time
from pathlib import Path

from hollowfloor import build, qc, story
from hollowfloor.config import ROOT

s = json.loads(Path(sys.argv[1]).read_text())
key = sys.argv[2]
out = ROOT / "out" / "v3test" / f"{s['slug']}_{key}.mp4"
out.parent.mkdir(parents=True, exist_ok=True)
t0 = time.time()
r = build.build(story.scene_for(s, key), s["scripts"][key], str(out))
print("built in", round(time.time() - t0), "s")
print(json.dumps(qc.check(out, out.with_suffix("")), indent=1))
