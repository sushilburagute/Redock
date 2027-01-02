import { CheckCircle, Play, Trash } from '@phosphor-icons/react'
import { useMemo, useState } from 'react'
import type { DuplicateGroup, Song } from '../../api/client'
import { lost, useBatchActions, useDuplicateActions, useDuplicates, useSongs, useStatus } from '../../api/queries'
import { Alert } from '../../components/Alert'
import { Cover } from '../../components/Cover'
import { ActionBar, Empty, Failed, Loading, Page } from '../../components/Page'
import { usePlayer } from '../../components/playerContext'
import { Tabs } from '../../components/Tabs'
import { Button } from '../../components/ui/button'
import { Dialog, DialogActions } from '../../components/ui/dialog'
import { cn } from '../../lib/cn'
import { gigabytes, length, number, songs as songCount } from '../../lib/format'
import { suggestKeep } from '../../lib/keep'
import { review } from '../../lib/review'
import { say } from '../../lib/toast'

type Kind = DuplicateGroup['kind']
const KINDS: { id: Kind; label: string; meaning: string; none: string }[] = [
  { id: 'same_recording', label: 'Same recording', meaning: 'The audio is the same in each of these, so Redock has marked the best copy to keep. Change any you disagree with, then remove the rest together.', none: 'No song is here twice' },
  { id: 'similar_audio', label: 'Similar audio', meaning: 'These sound alike but aren’t identical. Often it’s a remaster, an edit or another rip. All of them are kept until you mark one to remove.', none: 'No songs sound alike' },
  { id: 'same_title', label: 'Same title only', meaning: 'Same name and artist, but different audio. Most are live, acoustic or remix versions worth keeping. All of them are kept until you mark one to remove.', none: 'No titles repeat' },
]

interface Settled {
  key: string
  songs: Song[]
  keep: Song[]
  remove: Song[]
  why: string | null
}

export function DuplicatesPage() {
  const groups = useDuplicates()
  const allSongs = useSongs()
  const songs = allSongs.data
  const status = useStatus().data
  const { propose } = useDuplicateActions()
  const { decide } = useBatchActions()
  const [kind, setKind] = useState<Kind>('same_recording')
  /** What the owner changed: songs to remove, by group. Other groups follow the suggestion. */
  const [marked, setMarked] = useState<ReadonlyMap<string, ReadonlySet<string>>>(new Map())
  const [confirming, setConfirming] = useState(false)
  const byId = useMemo(() => new Map(songs?.map((song) => [song.id, song])), [songs])
  const waiting = status?.library?.waiting_to_be_heard ?? 0
  const chosen = KINDS.find((item) => item.id === kind)

  const shown = useMemo(() => (groups.data ?? []).filter((group) => group.kind === kind).flatMap((group): Settled[] => {
    const members = group.song_ids.flatMap((id) => byId.get(id) ?? [])
    if (members.length < 2) return []
    const key = group.song_ids.join()
    // Only identical audio is safe enough to suggest removing anything.
    const suggestion = kind === 'same_recording' ? suggestKeep(members) : null
    const gone = marked.get(key) ?? new Set(suggestion ? members.filter((song) => song !== suggestion.song).map((song) => song.id) : [])
    return [{ key, songs: members, keep: members.filter((song) => !gone.has(song.id)), remove: members.filter((song) => gone.has(song.id)), why: suggestion && !marked.has(key) ? suggestion.reason : null }]
  }), [groups.data, kind, byId, marked])
  const settled = shown.filter((group) => group.remove.length)
  const leaving = settled.flatMap((group) => group.remove)
  const frees = gigabytes(leaving.reduce((sum, song) => sum + song.size, 0))

  const missing = lost(groups, allSongs)
  const mark = (group: Settled, gone: Iterable<string>) => setMarked(new Map(marked).set(group.key, new Set(gone)))
  const remove = () => {
    propose.mutate(settled.map((group) => ({ keep: group.keep[0]?.id ?? '', remove: group.remove.map((song) => song.id) })), {
      onSuccess: ({ batch_id }) => decide.mutate({ id: batch_id, action: 'approve' }, {
        onSuccess: () => {
          setConfirming(false)
          say(`Removing ${songCount(leaving.length)}. You can undo it in Changes.`)
        },
        // It's saved but couldn't start, such as when a drive is unplugged. The review says why.
        onError: () => {
          setConfirming(false)
          review(batch_id)
        },
      }),
    })
  }

  return (
    <Page
      title="Duplicates"
      intro={
        waiting > 0
          ? status?.tools.fpcalc
            ? `Redock is still listening to ${songCount(waiting)}, so more may appear.`
            : 'Redock can only compare exact copies and titles. Install Chromaprint to compare songs by sound.'
          : undefined
      }
    >
      {missing.length ? <Failed title="Duplicates couldn’t be checked" of={missing} /> : !groups.data || !songs ? <Loading>Comparing your songs</Loading> : (
        <Tabs<Kind>
          label="Kind of duplicate"
          value={kind}
          onChange={setKind}
          tabs={KINDS.map(({ id, label }) => ({ id, label, count: groups.data?.filter((group) => group.kind === id).length ?? 0 }))}
        >
          {shown.length === 0 ? <Empty small tone="good" title={chosen?.none ?? ''} /> : (
            <>
              <div className="scroll-area min-h-0 flex-1 px-4 pb-4">
                <p className="max-w-[72ch] py-3 type-body">{chosen?.meaning}</p>
                <ul className="flex flex-col gap-3">
                  {shown.map((group) => <li key={group.key} className="[contain-intrinsic-size:auto_170px] [content-visibility:auto]"><Group group={group} onMark={(gone) => mark(group, gone)} /></li>)}
                </ul>
              </div>
              <ActionBar>
                <p className="mr-auto type-body">{leaving.length ? <><strong className="font-strong text-fg">{songCount(leaving.length)}</strong> marked to remove, which frees {frees}. Nothing has changed yet.</> : 'Nothing is marked to remove.'}</p>
                <Button disabled={!leaving.length} onClick={() => setConfirming(true)}><Trash size={14} />Remove {songCount(leaving.length)}</Button>
              </ActionBar>
            </>
          )}
        </Tabs>
      )}
      {confirming && (
        <Dialog wide title={`Remove ${songCount(leaving.length)}?`} onClose={() => setConfirming(false)}>
          <p className="mt-2">They move to Redock’s trash on your music drive, and leave the iPod. Playlists use the copy you keep. You can undo this in Changes.</p>
          <ul aria-label="What stays and what goes" className="scroll-area mt-3 max-h-[45vh] rounded-md border border-line bg-surface-1">
            {settled.map((group) => (
              <li key={group.key} className="space-y-1 border-b border-line-subtle px-3 py-2 last:border-0">
                {group.keep.map((song) => <Verdict key={song.id} song={song} keep />)}
                {group.remove.map((song) => <Verdict key={song.id} song={song} />)}
              </li>
            ))}
          </ul>
          {propose.error && <Alert tone="error" className="mt-3">{propose.error.message}</Alert>}
          <DialogActions>
            <Button variant="secondary" onClick={() => setConfirming(false)}>Go back</Button>
            <Button variant="danger" disabled={propose.isPending || decide.isPending} onClick={remove}>Remove {songCount(leaving.length)}</Button>
          </DialogActions>
        </Dialog>
      )}
    </Page>
  )
}

const about = (song: Song) => `${song.bitrate_kbps} kbps ${song.format.toUpperCase()}`

function Verdict({ song, keep = false }: { song: Song; keep?: boolean }) {
  return (
    <p className="flex items-center gap-2 type-ui">
      <span className={cn('flex w-20 shrink-0 items-center gap-1.5', keep ? 'text-success' : 'text-danger')}>{keep ? <CheckCircle weight="fill" size={14} /> : <Trash weight="fill" size={14} />}{keep ? 'Keep' : 'Remove'}</span>
      <span className={cn('min-w-0 truncate', keep ? 'text-fg' : 'text-fg-tertiary line-through')}>{song.title || 'No title'}</span>
      <span className="ml-auto min-w-0 shrink truncate type-meta text-fg-tertiary" title={song.path}>{song.path}, {about(song)}</span>
    </p>
  )
}

/** Every copy says outright whether it stays or goes. One always has to stay. */
function Group({ group, onMark }: { group: Settled; onMark: (gone: string[]) => void }) {
  const player = usePlayer()
  const { keepApart } = useDuplicateActions()
  const gone = group.remove.map((song) => song.id)
  return (
    <div className="overflow-hidden rounded-lg border border-line bg-surface-2">
      <ul>
        {group.songs.map((song) => {
          const leaves = gone.includes(song.id)
          const lastOne = !leaves && group.keep.length === 1
          const name = `${song.title || 'No title'} from ${song.album || 'no album'}`
          return (
            <li key={song.id} className={cn('grid grid-cols-[3px_10.5rem_auto_minmax(0,3fr)_minmax(0,3fr)_3rem_6.5rem_4rem_auto] items-center gap-x-3 border-b border-line-subtle py-2 pr-3', leaves && 'bg-danger/5')}>
              <span aria-hidden className={cn('h-full w-[3px] self-stretch', leaves ? 'bg-danger' : 'bg-success')} />
              <span role="group" aria-label={name} className="flex rounded-md bg-surface-1 p-0.5">
                <button type="button" aria-pressed={!leaves} onClick={() => onMark(gone.filter((id) => id !== song.id))} className={cn('flex h-6 flex-1 items-center justify-center gap-1 rounded-[5px] type-ui transition-colors ease-out', leaves ? 'text-fg-tertiary hover:text-fg' : 'bg-success/15 text-success')}>
                  <CheckCircle weight={leaves ? 'regular' : 'fill'} size={14} />Keep
                </button>
                <button
                  type="button"
                  aria-pressed={leaves}
                  // Removing the last one left means keeping another instead, if there is just one other.
                  disabled={lastOne && group.songs.length > 2}
                  title={lastOne && group.songs.length > 2 ? 'Keep another one first' : undefined}
                  onClick={() => onMark(lastOne ? [song.id] : [...gone, song.id])}
                  className={cn('flex h-6 flex-1 items-center justify-center gap-1 rounded-[5px] type-ui transition-colors ease-out disabled:opacity-35', leaves ? 'bg-danger/15 text-danger' : 'text-fg-tertiary hover:text-fg')}
                >
                  <Trash weight={leaves ? 'fill' : 'regular'} size={14} />Remove
                </button>
              </span>
              <span className={cn(leaves && 'opacity-45')}><Cover song={song} size={40} /></span>
              <span className={cn('min-w-0', leaves && 'opacity-60')}>
                <span className={cn('block truncate type-ui text-fg', leaves && 'line-through')} title={song.title}>{song.title || 'No title'}</span>
                <span className="block truncate type-meta text-fg-tertiary">{song.artist || 'No artist'}</span>
              </span>
              <span className={cn('min-w-0', leaves && 'opacity-60')}>
                <span className="block truncate type-ui" title={song.album}>{song.album || 'No album'}</span>
                <span className="block truncate type-meta text-fg-tertiary" title={song.path}>{song.path}</span>
              </span>
              <span className="text-right type-meta text-fg-tertiary">{length(song.duration_ms)}</span>
              <span className="text-right type-meta text-fg-tertiary">{about(song)}</span>
              <span className="text-right type-meta text-fg-tertiary">{song.plays === 1 ? '1 play' : `${number(song.plays)} plays`}</span>
              <Button variant="ghost" size="icon" title="Play" onClick={() => player.play(song, group.songs)} aria-label={`Play ${name}`}><Play /></Button>
            </li>
          )
        })}
      </ul>
      <div className="flex items-center gap-2 px-3 py-1.5">
        <p className="mr-auto type-meta text-fg-tertiary">{group.why ? `Keeping the one from ${group.keep[0]?.album || 'no album'}, because ${group.why}.` : group.remove.length ? `Removes ${group.remove.length} of ${group.songs.length}.` : 'Keeping all of these.'}</p>
        {group.remove.length > 0 && <Button variant="ghost" size="sm" onClick={() => onMark([])}>Keep all</Button>}
        <Button variant="ghost" size="sm" title="Redock won’t list these together again" disabled={keepApart.isPending} onClick={() => keepApart.mutate(group.songs.map((song) => song.id))}>Not duplicates</Button>
      </div>
    </div>
  )
}
