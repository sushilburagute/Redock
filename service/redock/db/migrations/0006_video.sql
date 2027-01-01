-- Videos in the folders the owner chose. The files stay where they are and never change.
CREATE TABLE video (
    id       INTEGER PRIMARY KEY,
    path     TEXT NOT NULL UNIQUE,
    size     INTEGER NOT NULL,
    mtime_ns INTEGER NOT NULL,
    -- What FFprobe said about it, as JSON. Empty when it couldn't be read.
    facts    TEXT NOT NULL DEFAULT '{}',
    problem  TEXT,
    missing  INTEGER NOT NULL DEFAULT 0,
    -- How it's filed on the iPod. A guess until the owner changes it.
    kind     TEXT NOT NULL CHECK (kind IN ('movie', 'tv_show', 'music_video')),
    title    TEXT NOT NULL,
    artist   TEXT NOT NULL DEFAULT '',
    show     TEXT NOT NULL DEFAULT '',
    season   INTEGER NOT NULL DEFAULT 0,
    episode  INTEGER NOT NULL DEFAULT 0
) STRICT;
