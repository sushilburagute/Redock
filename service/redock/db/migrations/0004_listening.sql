-- What the iPod knows about listening, beyond how often each song was played.
ALTER TABLE device_track ADD COLUMN last_played INTEGER NOT NULL DEFAULT 0;
ALTER TABLE device_track ADD COLUMN skips INTEGER NOT NULL DEFAULT 0;

-- The iPod only keeps totals, so Redock keeps what was new at each read. Songs are named,
-- not numbered, because other programs can renumber them.
CREATE TABLE listening (
    device_id   TEXT NOT NULL,
    read_at     INTEGER NOT NULL,
    title       TEXT NOT NULL,
    artist      TEXT NOT NULL,
    duration_ms INTEGER NOT NULL,
    plays       INTEGER NOT NULL
) STRICT;

CREATE INDEX listening_read_at ON listening (read_at);
