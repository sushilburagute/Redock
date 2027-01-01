import { useEffect, useMemo, useState, type FormEvent } from 'react'
import type { Song, TagValue } from '../../api/client'
import { useBatchActions } from '../../api/queries'
import { Button } from '../../components/Button'
import { Cover } from '../../components/Cover'
import { Dialog } from '../../components/Dialog'
import { FIELD_NAMES } from '../../components/TagText'
import { songs as songCount } from '../../lib/format'
import { go } from '../../lib/route'

const TEXT = ['title', 'artist', 'album', 'album_artist', 'composer', 'genre'] as const
const NUMBERS = ['year', 'track_number', 'disc_number'] as const
type Field = (typeof TEXT)[number] | (typeof NUMBERS)[number]

/** Describes a change to one or more songs. Nothing happens until it's approved. */
export function TagEditor({ songs, onClose }: { songs: Song[]; onClose: () => void }) {
  const { edit } = useBatchActions()
  const [typed, setTyped] = useState<Partial<Record<Field, string>>>({})
  const [cover, setCover] = useState<File | null | undefined>(undefined)
  const preview = useMemo(() => (cover ? URL.createObjectURL(cover) : null), [cover])
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])

  const shared = (field: Field): string | null => {
    const values = new Set(songs.map((song) => song[field] || ''))
    return values.size === 1 ? String([...values][0]) : null
  }
  const changes: Record<string, TagValue> = {}
  for (const field of TEXT) {
    const value = typed[field]
    if (value !== undefined && value.trim() !== shared(field)) changes[field] = value.trim()
  }
  for (const field of NUMBERS) {
    const value = typed[field]
    if (value !== undefined && value !== shared(field)) changes[field] = Number(value || 0)
  }
  const fields = [...Object.keys(changes), ...(cover === undefined ? [] : ['cover'])]
  const only = songs.length === 1 ? songs[0] : undefined

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const what = fields.map((field) => (FIELD_NAMES[field] ?? field).toLowerCase()).join(', ')
    edit.mutate(
      {
        title: `Change ${what} of ${only ? `“${only.title || 'one song'}”` : songCount(songs.length)}`,
        songIds: songs.map((song) => song.id),
        changes,
        cover,
      },
      { onSuccess: (batch) => go('changes', batch.id) },
    )
  }

  const input = (field: Field, number = false) => {
    const now = shared(field)
    return (
      <label key={field} className={`block ${field === 'title' || field === 'artist' ? 'col-span-3' : number ? '' : 'col-span-3 sm:col-span-3'}`}>
        <span className="text-sm text-ink-soft">{FIELD_NAMES[field]}</span>
        <input
          value={typed[field] ?? now ?? ''}
          placeholder={now === null ? 'Different in each song' : ''}
          inputMode={number ? 'numeric' : undefined}
          disabled={field === 'title' && !only}
          onChange={(event) => setTyped({ ...typed, [field]: number ? event.target.value.replace(/\D/g, '').slice(0, 4) : event.target.value })}
          className={`mt-0.5 w-full rounded-md border bg-face px-2.5 py-1.5 select-text placeholder:text-ink-soft placeholder:italic disabled:opacity-50 ${field in changes ? 'border-lit ring-1 ring-lit' : 'border-edge'}`}
        />
      </label>
    )
  }

  return (
    <Dialog title={only ? `Edit “${only.title || 'song'}”` : `Edit ${songCount(songs.length)}`} onClose={onClose}>
      <form onSubmit={submit} className="mt-4">
        <div className="flex gap-5">
          <div className="w-28 shrink-0">
            {preview ? (
              <img src={preview} alt="The new cover" className="size-28 rounded-[3px] object-cover" />
            ) : (
              <Cover song={cover === null ? undefined : songs.find((song) => song.has_artwork)} size={112} />
            )}
            <label className="mt-2 block rounded-md border border-edge py-1 text-center text-sm hover:bg-face-alt has-focus-visible:outline-2 has-focus-visible:outline-lit">
              Choose cover
              <input type="file" accept="image/jpeg,image/png" className="sr-only" onChange={(event) => setCover(event.target.files?.[0] ?? undefined)} />
            </label>
            {cover === undefined ? (
              songs.some((song) => song.has_artwork) && <button type="button" onClick={() => setCover(null)} className="mt-1 w-full text-sm text-ink-soft hover:text-ink hover:underline">Remove cover</button>
            ) : (
              <button type="button" onClick={() => setCover(undefined)} className="mt-1 w-full text-sm text-ink-soft hover:text-ink hover:underline">Keep the old one</button>
            )}
          </div>
          <div className="grid min-w-0 flex-1 grid-cols-3 gap-x-3 gap-y-2.5">
            {TEXT.map((field) => input(field))}
            {NUMBERS.map((field) => input(field, true))}
          </div>
        </div>
        {edit.error && <p role="alert" className="mt-4 text-hold">{edit.error.message}</p>}
        <div className="mt-6 flex items-center justify-end gap-3">
          <p className="mr-auto text-sm text-ink-soft">You’ll see every change before it happens.</p>
          <Button quiet onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={!fields.length || edit.isPending}>Review changes</Button>
        </div>
      </form>
    </Dialog>
  )
}
