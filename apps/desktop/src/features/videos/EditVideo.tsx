import { useState, type ReactNode } from 'react'
import type { Video } from '../../api/client'
import { useVideoActions } from '../../api/queries'
import { Button } from '../../components/ui/button'
import { Dialog, DialogActions } from '../../components/ui/dialog'
import { Input } from '../../components/ui/input'
import { Select } from '../../components/ui/select'
import { KINDS } from './names'

const OPTIONS = (['movie', 'tv_show', 'music_video'] as const).map((kind) => [kind, KINDS[kind]] as const)

/** What the iPod calls a video, and which of its menus it goes in. */
export function EditVideo({ video, onClose }: { video: Video; onClose: () => void }) {
  const { describe } = useVideoActions()
  const { kind, title, artist, show, season, episode } = video
  const [now, setNow] = useState({ kind, title, artist, show, season, episode })
  const change = (next: Partial<typeof now>) => setNow({ ...now, ...next })
  const tv = now.kind === 'tv_show'
  const whole = (text: string) => Number(text.replace(/\D/g, '').slice(0, 3))
  return (
    <Dialog title="Edit details" onClose={onClose}>
      <form onSubmit={(event) => { event.preventDefault(); describe.mutate({ id: video.id, details: now }, { onSuccess: onClose }) }}>
        <div className="mt-4 grid grid-cols-2 gap-3">
          <Field id="video-kind" label="Kind" wide><Select id="video-kind" value={now.kind} options={OPTIONS} onChange={(next) => change({ kind: next })} className="w-full" /></Field>
          <Field id="video-title" label="Title" wide><Input id="video-title" maxLength={300} value={now.title} onChange={(event) => change({ title: event.target.value })} className="w-full" /></Field>
          {tv ? (
            <>
              <Field id="video-show" label="Show" wide><Input id="video-show" maxLength={300} value={now.show} onChange={(event) => change({ show: event.target.value })} className="w-full" /></Field>
              <Field id="video-season" label="Season"><Input id="video-season" inputMode="numeric" value={now.season || ''} onChange={(event) => change({ season: whole(event.target.value) })} className="w-full" /></Field>
              <Field id="video-episode" label="Episode"><Input id="video-episode" inputMode="numeric" value={now.episode || ''} onChange={(event) => change({ episode: whole(event.target.value) })} className="w-full" /></Field>
            </>
          ) : (
            <Field id="video-artist" label="Artist" wide><Input id="video-artist" maxLength={300} value={now.artist} onChange={(event) => change({ artist: event.target.value })} className="w-full" /></Field>
          )}
        </div>
        <p className="mt-3 type-meta text-fg-tertiary">Only Redock and the iPod’s copy use these. Your file keeps its name.</p>
        {describe.error && <p role="alert" className="mt-2 text-danger">{describe.error.message}</p>}
        <DialogActions>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={!now.title.trim() || (tv && !now.show.trim()) || describe.isPending}>Save</Button>
        </DialogActions>
      </form>
    </Dialog>
  )
}

function Field({ id, label, wide = false, children }: { id: string; label: string; wide?: boolean; children: ReactNode }) {
  return <div className={wide ? 'col-span-2' : undefined}><label htmlFor={id} className="mb-1 block type-ui">{label}</label>{children}</div>
}
