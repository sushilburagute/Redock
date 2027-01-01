-- Playlists live here. The iPod gets a copy of each one, holding the songs it has.

CREATE TABLE playlist (
    id                 TEXT PRIMARY KEY,
    name               TEXT NOT NULL,
    created            INTEGER NOT NULL,
    -- Where it came from, if it follows a Spotify playlist.
    spotify_uri        TEXT,
    -- The iPod's copy: a 64-bit number, kept as text. NULL until it has one.
    device_playlist_id TEXT,
    -- The iPod's copy as Redock last saw it: a JSON list of its song IDs.
    device_songs       TEXT NOT NULL DEFAULT '[]'
) STRICT;

CREATE UNIQUE INDEX playlist_spotify ON playlist (spotify_uri) WHERE spotify_uri IS NOT NULL;

CREATE TABLE playlist_song (
    playlist_id     TEXT NOT NULL REFERENCES playlist (id) ON DELETE CASCADE,
    position        INTEGER NOT NULL,
    -- A library song, or NULL for one that is only on the iPod.
    track_id        INTEGER,
    device_track_id INTEGER,
    title           TEXT NOT NULL,
    artist          TEXT NOT NULL,
    -- Set when the song is here because the Spotify playlist has it.
    spotify_uri     TEXT,
    PRIMARY KEY (playlist_id, position)
) STRICT, WITHOUT ROWID;

-- Songs of a Spotify playlist that aren't in Redock's copy of it.
CREATE TABLE spotify_unmatched (
    playlist_id TEXT NOT NULL REFERENCES playlist (id) ON DELETE CASCADE,
    uri         TEXT NOT NULL,
    position    INTEGER NOT NULL,
    title       TEXT NOT NULL,
    artist      TEXT NOT NULL,
    album       TEXT NOT NULL,
    duration_ms INTEGER NOT NULL,
    -- The closest library song, when it needs the owner's eye. NULL when it's missing.
    track_id    INTEGER,
    PRIMARY KEY (playlist_id, uri)
) STRICT, WITHOUT ROWID;

-- The owner's own answers, so the same question isn't asked twice.
CREATE TABLE spotify_choice (
    uri      TEXT PRIMARY KEY,
    -- The library song it is, or NULL for "none of them".
    track_id INTEGER
) STRICT, WITHOUT ROWID;

CREATE TABLE not_duplicate (
    first_hash  TEXT NOT NULL,
    second_hash TEXT NOT NULL,
    PRIMARY KEY (first_hash, second_hash)
) STRICT, WITHOUT ROWID;

CREATE TABLE album_rule (
    album        TEXT PRIMARY KEY,
    album_artist TEXT NOT NULL
) STRICT, WITHOUT ROWID;

-- SQLite can't change a CHECK in place, so the table is rebuilt with the new kinds.
CREATE TABLE batch_item_new (
    id              INTEGER PRIMARY KEY,
    batch_id        INTEGER NOT NULL REFERENCES batch (id) ON DELETE CASCADE,
    kind            TEXT NOT NULL CHECK (kind IN (
        'edit_song', 'ipod_edit', 'ipod_add', 'ipod_remove', 'copy_to_library',
        'trash_song', 'add_song', 'playlist')),
    track_id        INTEGER,
    device_track_id INTEGER,
    playlist_id     TEXT,
    title           TEXT NOT NULL,
    artist          TEXT NOT NULL,
    before          TEXT NOT NULL DEFAULT '{}',
    after           TEXT NOT NULL DEFAULT '{}',
    selected        INTEGER NOT NULL DEFAULT 1,
    library_state   TEXT NOT NULL CHECK (library_state IN ('none', 'original', 'changed')),
    ipod_state      TEXT NOT NULL CHECK (ipod_state IN ('none', 'original', 'changed')),
    message         TEXT NOT NULL DEFAULT '',
    path            TEXT NOT NULL DEFAULT '',
    size            INTEGER NOT NULL DEFAULT 0,
    mtime_ns        INTEGER NOT NULL DEFAULT 0,
    original_sha    TEXT NOT NULL DEFAULT '',
    changed_sha     TEXT NOT NULL DEFAULT '',
    ipod_before     TEXT NOT NULL DEFAULT '{}'
) STRICT;

INSERT INTO batch_item_new (id, batch_id, kind, track_id, device_track_id, title, artist,
    before, after, selected, library_state, ipod_state, message, path, size, mtime_ns,
    original_sha, changed_sha, ipod_before)
SELECT id, batch_id, kind, track_id, device_track_id, title, artist, before, after, selected,
    library_state, ipod_state, message, path, size, mtime_ns, original_sha, changed_sha,
    ipod_before
FROM batch_item;

DROP TABLE batch_item;
ALTER TABLE batch_item_new RENAME TO batch_item;
CREATE INDEX batch_item_batch ON batch_item (batch_id);
CREATE INDEX batch_item_track ON batch_item (track_id);
