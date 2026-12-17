"""Helper for the scheduled Claude Code story writer on the owner's PC (uses the Claude plan, not a paid API).
Writes first-person POV beat stories (hollowfloor/pov_writer + pov_director), the channel's format since 2026-12-17.

Stories go to <data>/stories/inbox/; the cloud's inbox step gate-checks and queues them (pipeline.step_inbox).

  python scripts/pc_writer.py status <data_dir>         how many written stories wait (and inbox files)
  python scripts/pc_writer.py brief  <data_dir>         the POV writer's rules, beat list, example and recent stories
  python scripts/pc_writer.py check  <data_dir> <file>  tidy slips in place, print the gate's problems ("READY" = passes)
  python scripts/pc_writer.py screen <file>             what is on screen at each spoken line (for the continuity read)
<data_dir> is a checkout of the private data repo (stories/, data/hollowfloor.db).
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path


def _setup(data_dir):
    """Point the code at the data repo the way the cloud's symlinks do, on a throwaway copy of the database."""
    import hollowfloor.config as cfg
    data = Path(data_dir).resolve()
    cfg.ROOT = data
    from hollowfloor import db, story, pov_writer
    pov_writer.ROOT = data
    tmp = Path(tempfile.mkdtemp()) / "hf.db"
    shutil.copy(data / "data" / "hollowfloor.db", tmp)  # never write the real database (the cloud owns it)
    return db.connect(str(tmp)), story, pov_writer, data


def status(data_dir):
    con, _, _, data = _setup(data_dir)
    waiting = con.execute("SELECT COUNT(*) FROM stories WHERE status IN ('scripted','approved') "
                          "AND id NOT IN (SELECT story_id FROM videos WHERE part=1)").fetchone()[0]
    inbox = len(list((data / "stories" / "inbox").glob("*.json")))
    print(json.dumps({"waiting": waiting, "inbox": inbox, "total": waiting + inbox}))


def brief(data_dir):
    con, _, pw, _ = _setup(data_dir)
    recent = [{"premise": r[0], "title": r[1]} for r in con.execute("SELECT premise, title FROM stories ORDER BY id DESC LIMIT 8")]
    idea = {"premise": "(your own new idea: original, simple, one clear scare, not like the recent stories)"}
    print(pw._prompt(idea, recent))


def check(data_dir, file):
    con, story, pw, _ = _setup(data_dir)
    f = Path(file)
    s = json.loads(f.read_text(encoding="utf-8"))
    s["engine"] = "pov"
    pw._tidy(s); pw._pad(s)  # the same slip fixes the cloud writer makes
    s["scripts"] = pw._scripts(s)
    for k, v in (("idea", s.get("premise", "")), ("outline", []), ("story_type", "encounter"), ("thumbnail_text", "")):
        s.setdefault(k, v)
    f.write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")
    problems = story.all_problems(s, con)
    secs = {k: round(story.pov_seconds(story.episode_for(s, k)), 1) for k in story.POV_PARTS} if not problems else {}
    print(("READY " + json.dumps(secs)) if not problems else "\n".join(f"- {p}" for p in problems))
    return 0 if not problems else 1


def screen(file):
    from hollowfloor import pov_director, story
    s = json.loads(Path(file).read_text(encoding="utf-8"))
    for k in story.POV_PARTS:
        print(f"== {k}")
        for i, x in enumerate(pov_director.screen(story.episode_for(s, k))):
            print(f"{i:2d} [{x['see']}]\n   {x['who']}: {x['say']}")


if __name__ == "__main__":
    cmd, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 2 else (None, [])
    if cmd == "status":
        status(*args)
    elif cmd == "brief":
        brief(*args)
    elif cmd == "check" and len(args) == 2:
        sys.exit(check(*args))
    elif cmd == "screen":
        screen(*args)
    else:
        print(__doc__); sys.exit(2)
