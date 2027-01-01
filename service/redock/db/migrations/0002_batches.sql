-- Every change is a batch of items. An item has a library side and an iPod side, and
-- each side is either as it was ("original") or as proposed ("changed"). Applying and
-- undoing both mean moving sides to the batch's target.

CREATE TABLE batch (
    id          INTEGER PRIMARY KEY,
    title       TEXT NOT NULL,
    source      TEXT NOT NULL CHECK (source IN ('you', 'claude')),
    status      TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN (
        'proposed', 'rejected', 'applying', 'applied', 'partial', 'waiting_for_ipod',
        'needs_recovery', 'undoing', 'undone', 'undo_partial')),
    target      TEXT NOT NULL DEFAULT 'changed' CHECK (target IN ('original', 'changed')),
    message     TEXT NOT NULL DEFAULT '',
    -- The iPod this was proposed for. Empty if none had been read yet.
    device_id   TEXT NOT NULL DEFAULT '',
    created     INTEGER NOT NULL,
    finished    INTEGER,
    -- 0 once the files needed to undo it have been cleared to save space.
    can_undo    INTEGER NOT NULL DEFAULT 1
) STRICT;

CREATE TABLE batch_item (
    id              INTEGER PRIMARY KEY,
    batch_id        INTEGER NOT NULL REFERENCES batch (id) ON DELETE CASCADE,
    kind            TEXT NOT NULL CHECK (kind IN (
        'edit_song', 'ipod_edit', 'ipod_add', 'ipod_remove', 'copy_to_library')),
    track_id        INTEGER,
    device_track_id INTEGER,
    -- Shown in lists, and kept even if the song is later forgotten.
    title           TEXT NOT NULL,
    artist          TEXT NOT NULL,
    -- JSON objects holding only the fields that change.
    before          TEXT NOT NULL DEFAULT '{}',
    after           TEXT NOT NULL DEFAULT '{}',
    selected        INTEGER NOT NULL DEFAULT 1,
    library_state   TEXT NOT NULL CHECK (library_state IN ('none', 'original', 'changed')),
    ipod_state      TEXT NOT NULL CHECK (ipod_state IN ('none', 'original', 'changed')),
    -- Why the item isn't where it should be, for the owner.
    message         TEXT NOT NULL DEFAULT '',

    -- The library file when this was proposed. If it differs, the item is skipped.
    path            TEXT NOT NULL DEFAULT '',
    size            INTEGER NOT NULL DEFAULT 0,
    mtime_ns        INTEGER NOT NULL DEFAULT 0,
    -- SHA-256 of the whole file before and after. Written before the file is touched.
    original_sha    TEXT NOT NULL DEFAULT '',
    changed_sha     TEXT NOT NULL DEFAULT '',
    -- What the iPod held before: tags, or a removed song's plays, rating and playlists.
    ipod_before     TEXT NOT NULL DEFAULT '{}'
) STRICT;

CREATE INDEX batch_item_batch ON batch_item (batch_id);
CREATE INDEX batch_item_track ON batch_item (track_id);
