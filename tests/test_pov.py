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
print("pov self-check: OK")
