"""Routes for playlists and for settling duplicates. Interface only.

Saving a playlist in the editor is the owner's approval, so it is applied at once. It is
still a batch, and can be undone from Changes.
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from redock.api.common import App
from redock.batches.service import NotAllowedError
from redock.batches.store import Batch
from redock.platform.words import SYSTEM
from redock.playlists.store import Playlist

router = APIRouter()


class PlaylistSong(BaseModel):
    song_id: str
    title: str
    artist: str
    from_spotify: bool


class SpotifyUnmatched(BaseModel):
    uri: str
    title: str
    artist: str
    album: str
    duration_ms: int
    closest_song_id: str | None
    """A library song that might be it. Null when it's simply missing."""


class PlaylistInfo(BaseModel):
    id: str
    name: str
    on_ipod: bool
    from_spotify: bool
    songs: list[PlaylistSong]
    unmatched: list[SpotifyUnmatched]


class PlaylistList(BaseModel):
    playlists: list[PlaylistInfo]


class PlaylistDraft(BaseModel):
    id: str | None = None
    """Null makes a new playlist."""
    name: str
    song_ids: list[str]


class PlaylistFile(BaseModel):
    filename: str
    """Its ending says what kind it is: .m3u8, .m3u, .pls, .csv or .txt."""
    text: str = Field(max_length=10_000_000)


class FoundSong(BaseModel):
    title: str
    artist: str
    song_id: str | None
    """The library song it seems to be. Null when the owner doesn't have it."""
    sure: bool
    why: str
    """What to look at, when it isn't sure."""


class FoundPlaylist(BaseModel):
    name: str
    songs: list[FoundSong]


class Saved(BaseModel):
    batch_id: int


class ExportTo(BaseModel):
    folder: str


class Exported(BaseModel):
    path: str


class Answer(BaseModel):
    uri: str
    song_id: str | None
    """Null means none of the owner's songs is this one."""


class DuplicateChoice(BaseModel):
    keep: str
    remove: list[str]


class DuplicateChoices(BaseModel):
    groups: list[DuplicateChoice]


class NotDuplicates(BaseModel):
    song_ids: list[str]


def _info(playlist: Playlist) -> PlaylistInfo:
    return PlaylistInfo(
        id=playlist.id,
        name=playlist.name,
        on_ipod=playlist.device_playlist_id is not None,
        from_spotify=playlist.spotify_uri is not None,
        songs=[
            PlaylistSong(
                song_id=f"m{s.track_id}" if s.track_id is not None else f"i{s.device_track_id}",
                title=s.title,
                artist=s.artist,
                from_spotify=s.spotify_uri is not None,
            )
            for s in playlist.songs
        ],
        unmatched=[
            SpotifyUnmatched(
                uri=u["uri"],
                title=u["title"],
                artist=u["artist"],
                album=u["album"],
                duration_ms=u["duration_ms"],
                closest_song_id=None if u["track_id"] is None else f"m{u['track_id']}",
            )
            for u in playlist.unmatched
        ],
    )


def _apply(app: App, batch: Batch) -> Saved:
    try:
        app.batches.approve(batch.id)
    except NotAllowedError as error:
        app.batches.reject(batch.id)
        raise HTTPException(409, str(error)) from error
    return Saved(batch_id=batch.id)


def _master(song_id: str) -> int:
    if song_id[:1] != "m" or not song_id[1:].isdigit():
        raise HTTPException(422, "Only songs in your library can be used here.")
    return int(song_id[1:])


@router.get("/playlists")
def list_playlists(app: App) -> PlaylistList:
    return PlaylistList(playlists=[_info(p) for p in app.batches.playlists.all()])


@router.post("/playlists", status_code=202)
def save_playlist(draft: PlaylistDraft, app: App) -> Saved:
    propose = app.batches.propose
    try:
        before = app.batches.playlists.get(draft.id) if draft.id else None
        # Keep what is known about songs that stay, such as coming from Spotify.
        known = {
            (f"m{s.track_id}" if s.track_id is not None else f"i{s.device_track_id}"): s
            for s in (before.songs if before else ())
        }
        new = list(dict.fromkeys(i for i in draft.song_ids if i not in known))
        known.update(zip(new, propose.entries(new), strict=True))
        songs = [known[song_id] for song_id in draft.song_ids]
        verb = "Change" if before else "Make"
        batch = propose.playlist(
            f"{verb} the playlist {draft.name}", "you", draft.id, draft.name, songs
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return _apply(app, batch)


@router.post("/playlists/read")
def read_playlist_file(file: PlaylistFile, app: App) -> FoundPlaylist:
    """Find a playlist file's songs in the library. Saving it is a separate step."""
    try:
        name, found = app.playlists.find(file.filename, file.text)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return FoundPlaylist(
        name=name,
        songs=[
            FoundSong(
                title=song.title,
                artist=song.artist,
                song_id=None if song.track_id is None else f"m{song.track_id}",
                sure=song.sure,
                why=song.why,
            )
            for song in found
        ],
    )


@router.delete("/playlists/{playlist_id}", status_code=202)
def delete_playlist(playlist_id: str, app: App) -> Saved:
    playlist = app.batches.playlists.get(playlist_id)
    if playlist is None:
        raise HTTPException(404, "That playlist no longer exists.")
    batch = app.batches.propose.delete_playlist(
        f"Delete the playlist {playlist.name}", "you", playlist_id
    )
    return _apply(app, batch)


@router.post("/playlists/{playlist_id}/export")
def export_playlist(playlist_id: str, to: ExportTo, app: App) -> Exported:
    try:
        return Exported(path=str(app.playlists.export(playlist_id, Path(to.folder))))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except OSError as error:
        raise HTTPException(409, f"{SYSTEM} couldn't write to that folder.") from error


@router.post("/playlists/{playlist_id}/answers", status_code=202)
def answer_spotify(playlist_id: str, answer: Answer, app: App) -> Saved | None:
    track_id = None if answer.song_id is None else _master(answer.song_id)
    try:
        batch = app.playlists.answer(playlist_id, answer.uri, track_id)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return _apply(app, batch) if batch else None


@router.post("/batches/duplicates", status_code=201)
def propose_removing_duplicates(choices: DuplicateChoices, app: App) -> Saved:
    count = sum(len(group.remove) for group in choices.groups)
    title = f"Remove {count} duplicate{'' if count == 1 else 's'}"
    try:
        batch = app.batches.propose.remove_duplicates(
            title,
            "you",
            [(_master(g.keep), [_master(s) for s in g.remove]) for g in choices.groups],
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return Saved(batch_id=batch.id)


@router.post("/duplicates/dismissed", status_code=204)
def keep_apart(songs: NotDuplicates, app: App) -> None:
    app.keep_apart([_master(song_id) for song_id in songs.song_ids[:100]])


@router.post("/batches/waiting/continue", status_code=202)
def continue_waiting(app: App) -> None:
    """Send everything that was waiting for the iPod, oldest first."""
    try:
        app.batches.resume_waiting()
    except NotAllowedError as error:
        raise HTTPException(409, str(error)) from error
