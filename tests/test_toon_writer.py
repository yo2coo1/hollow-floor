"""python -m tests.test_toon_writer: a toon story is written (offline, canned model answers), gated, and turned into episodes."""
import copy
import json

from hollowfloor import series, story, toon_writer

CAST = {w: {"name": w.title(), "role": "kid", "flaw": "talks", "catch": "x", "look": {"top": "#fff"}, "voice": "am_liam", "sub": "#fff"}
        for w in ("mara", "dev", "tess", "jonah")}
cast = {w: {} for w in CAST}
assert series.episode_problems(toon_writer.EXAMPLE, cast) == [], series.episode_problems(toon_writer.EXAMPLE, cast)  # the example obeys its own gate

META = {"series": "The Bell", "slug": "The Bell!", "premise": "Four kids hear a school bell at one in the morning.", "rule": "It moves when the bell rings.",
        "choice_a": "hide", "choice_b": "run", "caption": "Hide or run? Comment.", "hashtags": ["#horror", "#scary", "#story"],
        "titles": {"part1A": "The bell rang at one (Part 1)", "part1B": "Nobody answers the bell (Part 1)", "part2A": "They hid (Part 2)", "part2B": "They ran (Part 2)"},
        "thumbs": {"part1A": "IT MOVES", "part1B": "THE BELL", "part2A": "STAY STILL", "part2B": "TOO LATE"}, "captions_part2": {"part2A": "h", "part2B": "r"}}


def fake_llm(prompt, temperature=0.9):
    if "You plan ONE new" in prompt:
        return copy.deepcopy(META)
    ep = copy.deepcopy(toon_writer.EXAMPLE)
    if "ENDS the story" in prompt:
        ep["overlay"].pop("choice"); ep["overlay"]["part"] = 2
    return ep


toon_writer._cast = lambda: copy.deepcopy(CAST)
s = toon_writer.write_story(fake_llm)
assert s["engine"] == "toon" and s["slug"] == "the_bell_" and set(s["parts"]) == {"part1", "part2A", "part2B"}
assert s["parts"]["part1"]["overlay"]["choice"]["a"] == "HIDE" and "choice" not in s["parts"]["part2A"]["overlay"]
assert story.all_problems(s) == [], story.all_problems(s)
ep = story.toon_episode_for(s, "part2B")
assert ep["overlay"]["chose"] == "RUN" and ep["cast"]["mara"]["voice"] == "am_liam" and ep["cast"]["mara"]["top"] == "#fff"
bad = copy.deepcopy(s); bad["parts"]["part1"]["overlay"]["choice"]["a"] = "WAIT"
assert any("match the Part 1 choice" in x for x in story.all_problems(bad))
print("toon writer self-check: OK")
