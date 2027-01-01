-- Redock's own data. Paths are relative to the library folder, with forward slashes.

CREATE TABLE setting (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
) STRICT;

CREATE TABLE library_root (
    id        INTEGER PRIMARY KEY,
    path      TEXT NOT NULL,
    volume_id TEXT NOT NULL,
    last_scan INTEGER
) STRICT;

CREATE TABLE track (
    id            INTEGER PRIMARY KEY,
    root_id       INTEGER NOT NULL REFERENCES library_root (id) ON DELETE CASCADE,
    path          TEXT NOT NULL,
    size          INTEGER NOT NULL,
    mtime_ns      INTEGER NOT NULL,
    -- Covers the audio only, so a tag edit or a move keeps the same identity.
    audio_hash    TEXT NOT NULL DEFAULT '',
    format        TEXT NOT NULL,
    supported     INTEGER NOT NULL DEFAULT 1,
    title         TEXT NOT NULL DEFAULT '',
    artist        TEXT NOT NULL DEFAULT '',
    album         TEXT NOT NULL DEFAULT '',
    album_artist  TEXT NOT NULL DEFAULT '',
    composer      TEXT NOT NULL DEFAULT '',
    genre         TEXT NOT NULL DEFAULT '',
    year          INTEGER NOT NULL DEFAULT 0,
    track_number  INTEGER NOT NULL DEFAULT 0,
    disc_number   INTEGER NOT NULL DEFAULT 0,
    compilation   INTEGER NOT NULL DEFAULT 0,
    duration_ms   INTEGER NOT NULL DEFAULT 0,
    bitrate_kbps  INTEGER NOT NULL DEFAULT 0,
    artwork_hash  TEXT NOT NULL DEFAULT '',
    -- Chromaprint values, little-endian 32-bit. NULL until worked out.
    fingerprint   BLOB,
    -- Set when a file can't be read, in words for the owner.
    problem       TEXT,
    -- Set when a scan of an online library no longer finds the file.
    missing_since INTEGER,
    UNIQUE (root_id, path)
) STRICT;

CREATE INDEX track_audio_hash ON track (audio_hash) WHERE audio_hash <> '';

CREATE TABLE device (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    model_number TEXT NOT NULL,
    generation   TEXT NOT NULL,
    firmware     TEXT NOT NULL,
    fingerprint  TEXT NOT NULL,
    last_read    INTEGER NOT NULL
) STRICT;

-- The iPod's library as last read, so it can be browsed while unplugged.
CREATE TABLE device_track (
    device_id     TEXT NOT NULL REFERENCES device (id) ON DELETE CASCADE,
    track_id      INTEGER NOT NULL,
    title         TEXT NOT NULL,
    artist        TEXT NOT NULL,
    album         TEXT NOT NULL,
    album_artist  TEXT NOT NULL,
    composer      TEXT NOT NULL,
    genre         TEXT NOT NULL,
    year          INTEGER NOT NULL,
    track_number  INTEGER NOT NULL,
    disc_number   INTEGER NOT NULL,
    compilation   INTEGER NOT NULL,
    duration_ms   INTEGER NOT NULL,
    bitrate_kbps  INTEGER NOT NULL,
    size          INTEGER NOT NULL,
    plays         INTEGER NOT NULL,
    pending_plays INTEGER NOT NULL,
    rating        INTEGER NOT NULL,
    kind          TEXT NOT NULL,
    has_artwork   INTEGER NOT NULL,
    location      TEXT NOT NULL,
    PRIMARY KEY (device_id, track_id)
) STRICT, WITHOUT ROWID;

CREATE TABLE track_link (
    device_id       TEXT NOT NULL,
    device_track_id INTEGER NOT NULL,
    track_id        INTEGER NOT NULL REFERENCES track (id) ON DELETE CASCADE,
    method          TEXT NOT NULL CHECK (method IN ('tags', 'audio')),
    PRIMARY KEY (device_id, device_track_id),
    UNIQUE (device_id, track_id),
    FOREIGN KEY (device_id, device_track_id)
        REFERENCES device_track (device_id, track_id) ON DELETE CASCADE
) STRICT, WITHOUT ROWID;
