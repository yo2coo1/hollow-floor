"""python -m tests.test_rerender: an approved video whose render artifact expired is rendered again and re-queued."""
from unittest import mock
from hollowfloor import db, pipeline

con = db.connect(":memory:")
con.execute("INSERT INTO stories (id, premise, status) VALUES (1, 'p', 'scheduled')")
con.execute("INSERT INTO videos (id, story_id, part, branch, file_path, status) VALUES (1, 1, 2, 'B', 'x.mp4', 'approved')")
con.execute("INSERT INTO posts (id, video_id, platform, status, attempts, error) VALUES (1, 1, 'youtube', 'failed', 3, "
            "'FileNotFoundError: artifact renders-9 not found (expired?) for out/story_0001/part2B.mp4')")
con.execute("INSERT INTO posts (id, video_id, platform, status) VALUES (2, 1, 'tiktok', 'blocked')")
con.commit()
assert pipeline.needs_render(con, pipeline.utcnow())
made = []
with mock.patch.object(pipeline, "render_part", lambda c, sid, s, key: made.append((sid, key, c.execute("SELECT status FROM videos WHERE id=1").fetchone()[0]))), \
        mock.patch.object(pipeline, "story_file", lambda sid: {}):
    pipeline.step_rerender(con)
    pipeline.step_rerender(con)  # nothing left: renders once only
assert made == [(1, "part2B", "pending")], made
assert tuple(con.execute("SELECT status, attempts, error FROM posts WHERE id=1").fetchone()) == ("queued", 0, None)
assert con.execute("SELECT status FROM posts WHERE id=2").fetchone()[0] == "blocked"
assert con.execute("SELECT status FROM videos WHERE id=1").fetchone()[0] == "approved"
print("rerender self-check: OK")
