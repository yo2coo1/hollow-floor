"""python -m tests.test_no_burst: a backlog of overdue YouTube posts goes out one per run, hours apart, never in a burst."""
from datetime import datetime, timedelta, timezone
from unittest import mock
from hollowfloor import db, pipeline

con = db.connect(":memory:")
for i in range(1, 4):
    con.execute("INSERT INTO stories (id, premise, status) VALUES (?, ?, 'scheduled')", (i, f"p{i}"))
    con.execute("INSERT INTO videos (id, story_id, part, file_path, status) VALUES (?, ?, 1, 'x.mp4', 'approved')", (i, i))
    con.execute("INSERT INTO posts (id, video_id, platform, title, caption, scheduled_at, status) VALUES (?, ?, 'youtube', 't', 'c', '2026-01-01T00:00:00+00:00', 'queued')", (i, i))
con.commit()
now = datetime(2026, 1, 2, 12, tzinfo=timezone.utc)
with mock.patch.dict(pipeline.P, youtube_privacy="public", min_hours_between_posts=3), mock.patch.object(pipeline.discord, "paused", return_value=False), \
        mock.patch.object(pipeline, "platform_ready", return_value=(True, "")):
    posted = lambda: con.execute("SELECT COUNT(*) FROM posts WHERE status='posted'").fetchone()[0]
    pipeline.step_post(con, now, dry_run=True); assert posted() == 1
    pipeline.step_post(con, now + timedelta(minutes=22), dry_run=True); assert posted() == 1  # backup run 22 min later: waits
    pipeline.step_post(con, now + timedelta(hours=5), dry_run=True); assert posted() == 2     # next slot
print("no-burst self-check: OK")
