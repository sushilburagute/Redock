import { CheckCircle, DownloadSimple, MinusCircle, Question } from '@phosphor-icons/react'
import { useState } from 'react'
import type { FoundPlaylist } from '../../api/client'
import { usePlaylistActions, useSongs } from '../../api/queries'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/ui/button'
import { Checkbox } from '../../components/ui/check'
import { Dialog, DialogActions } from '../../components/ui/dialog'
import { Input } from '../../components/ui/input'
import { cn } from '../../lib/cn'
import { number, songs as songCount } from '../../lib/format'

/** Brings in a playlist file from another program, after showing which songs it found. */
export function ImportPlaylist({ onDone }: { onDone: (name: string) => void }) {
  const { read } = usePlaylistActions()
  return (
    <>
      <label className="flex h-[30px] flex-1 items-center justify-center gap-1.5 rounded-md border border-line bg-fill px-3 type-ui whitespace-nowrap text-fg transition-colors ease-out hover:border-line-strong hover:bg-fill-hover has-focus-visible:outline-2 has-focus-visible:outline-brand">
        <DownloadSimple size={14} className="shrink-0" />Import
        <input
          type="file"
          aria-label="Import a playlist file"
          accept=".m3u8,.m3u,.pls,.csv,.txt,.tsv"
          className="sr-only"
          onChange={(event) => {
            const file = event.target.files?.[0]
            // So the same file can be chosen again.
            event.target.value = ''
            if (file) read.mutate(file)
          }}
        />
      </label>
      {read.error && (
        <Dialog title="That playlist couldn’t be read" onClose={() => read.reset()}>
          <Alert tone="error" className="mt-3">{read.error.message}</Alert>
          <p className="mt-3">Redock reads M3U8, M3U and PLS files, CSV files of Spotify playlists, and playlists that iTunes exports as text.</p>
          <DialogActions><Button onClick={() => read.reset()}>OK</Button></DialogActions>
        </Dialog>
      )}
      {read.data && <Found found={read.data} onClose={() => read.reset()} onDone={onDone} />}
    </>
  )
}

function Found({ found, onClose, onDone }: { found: FoundPlaylist; onClose: () => void; onDone: (name: string) => void }) {
  const { save } = usePlaylistActions()
  const library = useSongs().data
  const [name, setName] = useState(found.name)
  const [ticked, setTicked] = useState<ReadonlySet<number>>(() => new Set(found.songs.flatMap((song, index) => (song.sure ? [index] : []))))
  const sure = found.songs.filter((song) => song.sure).length
  const missing = found.songs.filter((song) => !song.song_id).length
  const unsure = found.songs.length - sure - missing
  const ids = found.songs.flatMap((song, index) => (song.song_id && ticked.has(index) ? [song.song_id] : []))
  const toggle = (index: number) => {
    const next = new Set(ticked)
    if (!next.delete(index)) next.add(index)
    setTicked(next)
  }
  return (
    <Dialog title="Import playlist" onClose={onClose}>
      <form onSubmit={(event) => { event.preventDefault(); save.mutate({ id: null, name: name.trim(), songIds: ids }, { onSuccess: () => { onClose(); onDone(name.trim()) } }) }}>
        <label htmlFor="import-name" className="mt-3 block type-meta text-fg-tertiary">Name</label>
          <Input id="import-name" value={name} maxLength={200} onChange={(event) => setName(event.target.value)} className="mt-1 w-full" />
        <p className="mt-3">
          {sure === found.songs.length ? `You have all ${songCount(sure)}.` : `You have ${number(sure)} of ${songCount(found.songs.length)}.`}
          {unsure > 0 && ` ${number(unsure)} may be another version, so tick the ones you want.`}
        </p>
        <ul aria-label="Songs in the file" className="scroll-area mt-2 max-h-72 rounded-md border border-line bg-surface-1 p-1.5">
          {found.songs.map((song, index) => {
            const match = library?.find((one) => one.id === song.song_id)
            const Icon = song.sure ? CheckCircle : song.song_id ? Question : MinusCircle
            return (
              <li key={index} className="[content-visibility:auto]">
                <label className={cn('flex items-center gap-2.5 rounded-md px-2 py-1', song.song_id && 'hover:bg-surface-2')}>
                  <Checkbox aria-label={song.title} disabled={!song.song_id} checked={ticked.has(index)} onChange={() => toggle(index)} />
                  <span className="min-w-0 flex-1">
                    <span className={cn('block truncate type-ui', song.song_id ? 'text-fg' : 'text-fg-tertiary')}>{song.title} <span className="font-normal text-fg-tertiary">{song.artist}</span></span>
                    {!song.sure && <span className="block truncate type-meta text-fg-tertiary">{song.song_id ? `${song.why} Yours: ${match?.title ?? ''}, ${match?.artist ?? ''}` : 'You don’t have this song'}</span>}
                  </span>
                  <Icon weight="fill" className={cn('shrink-0', song.sure ? 'text-success' : song.song_id ? 'text-warning' : 'text-fg-quaternary')} />
                </label>
              </li>
            )
          })}
        </ul>
        {save.error && <Alert tone="error" className="mt-3">{save.error.message}</Alert>}
        <DialogActions>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={!ids.length || !name.trim() || save.isPending}>Import {songCount(ids.length)}</Button>
        </DialogActions>
      </form>
    </Dialog>
  )
}
