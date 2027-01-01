import { useMemo, useRef, useState } from 'react'
import type { BatchDetail, BatchItem, BatchSummary, Job } from '../../api/client'
import { useActions, useBatch, useBatchActions, useBatches, useProposedCover, useSongs, useStatus } from '../../api/queries'
import { Button } from '../../components/Button'
import { Cover } from '../../components/Cover'
import { Dialog } from '../../components/Dialog'
import { Empty, Loading } from '../../components/Page'
import { FIELD_NAMES, TagText } from '../../components/TagText'
import { ago, gigabytes, number, songs as songCount } from '../../lib/format'
import { go, useRoute } from '../../lib/route'

const STATUS: Record<BatchSummary['status'], string> = {
  proposed: 'To review',
  rejected: 'Rejected',
  applying: 'Applying',
  applied: 'Applied',
  partial: 'Partly applied',
  waiting_for_ipod: 'Waiting for iPod',
  needs_recovery: 'Interrupted',
  undoing: 'Undoing',
  undone: 'Undone',
  undo_partial: 'Partly undone',
}
const NEEDS_YOU = new Set<BatchSummary['status']>(['proposed', 'partial', 'waiting_for_ipod', 'needs_recovery', 'undo_partial'])

export function ChangesPage() {
  const batches = useBatches()
  const { sendWaiting } = useBatchActions()
  const { detail } = useRoute()
  const chosen = detail ?? batches.data?.find((batch) => NEEDS_YOU.has(batch.status))?.id ?? batches.data?.[0]?.id ?? null
  const batch = useBatch(chosen)

  if (batches.error) return <Frame><Empty title="Your changes couldn’t be loaded">{batches.error.message}</Empty></Frame>
  if (!batches.data) return <Frame><Loading>Loading changes</Loading></Frame>
  if (!batches.data.length) {
    return (
      <Frame>
        <Empty title="No changes yet" action={<Button quiet onClick={() => go('library')}>Go to your library</Button>}>
          Choose songs in your library and edit their tags, or ask Claude to suggest something. Every change waits here for you to approve it, and you can undo it later.
        </Empty>
      </Frame>
    )
  }
  return (
    <Frame>
      <div className="grid min-h-0 flex-1 grid-cols-[17rem_minmax(0,1fr)]">
        <nav aria-label="Changes" className="scroll-area border-r border-line py-2">
          {batches.data.filter((item) => item.status === 'waiting_for_ipod').length > 1 && (
            <div className="border-b border-line px-4 pt-1 pb-3">
              <Button quiet disabled={sendWaiting.isPending} onClick={() => sendWaiting.mutate()}>Send all waiting to iPod</Button>
            </div>
          )}
          {batches.data.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-current={item.id === chosen}
              onClick={() => go('changes', item.id)}
              className={`block w-full px-4 py-2 text-left -outline-offset-2 ${item.id === chosen ? 'bg-lit-dim' : 'hover:bg-face-alt'}`}
            >
              <span className={`line-clamp-2 leading-snug ${NEEDS_YOU.has(item.status) ? 'font-semibold' : ''}`}>{item.title}</span>
              <span className={`text-sm ${NEEDS_YOU.has(item.status) && item.status !== 'proposed' ? 'text-hold' : 'text-ink-soft'}`}>
                {STATUS[item.status]}, {ago(item.finished ?? item.created)}
              </span>
            </button>
          ))}
        </nav>
        {batch.error ? <Empty title="This change couldn’t be loaded">{batch.error.message}</Empty> : batch.data ? <Review key={batch.data.id} batch={batch.data} /> : <Loading>Loading this change</Loading>}
      </div>
    </Frame>
  )
}

function Frame({ children }: { children: React.ReactNode }) {
  return <main className="mx-3 flex min-h-0 flex-1 flex-col overflow-hidden rounded-lg bg-face">{children}</main>
}

type Filter = 'all' | 'ticked' | 'unticked' | 'problems'

function Review({ batch: saved }: { batch: BatchDetail }) {
  const { select } = useBatchActions()
  // Ticks show here at once. They give way to the service's answer when the last one is in.
  const [ticks, setTicks] = useState<ReadonlyMap<number, boolean>>(new Map())
  const batch = useMemo(() => {
    if (!ticks.size) return saved
    const contents = saved.contents.map((item) => ({ ...item, selected: ticks.get(item.id) ?? item.selected }))
    const ticked = contents.filter((item) => item.selected)
    return { ...saved, contents, selected: ticked.length, removals: ticked.filter((item) => ['ipod_remove', 'trash_song'].includes(item.kind)).length }
  }, [saved, ticks])
  const waiting = useRef(0)
  const tick = (items: number[] | null, selected: boolean) => {
    setTicks((now) => new Map([...now, ...(items ?? saved.contents.map((item) => item.id)).map((id) => [id, selected] as const)]))
    waiting.current += 1
    void select.mutateAsync({ id: saved.id, items, selected }).catch(() => undefined).finally(() => {
      waiting.current -= 1
      if (!waiting.current) setTicks(new Map())
    })
  }
  const [filter, setFilter] = useState<Filter>('all')
  const open = batch.status === 'proposed'
  const problems = batch.contents.filter((item) => item.message).length
  const shown = batch.contents.filter((item) =>
    filter === 'ticked' ? item.selected : filter === 'unticked' ? !item.selected : filter === 'problems' ? item.message : true,
  )
  const filters: [Filter, string][] = [
    ['all', `All ${number(batch.items)}`],
    ...(batch.selected < batch.items ? ([['ticked', `Ticked ${number(batch.selected)}`], ['unticked', `Not ticked ${number(batch.items - batch.selected)}`]] as [Filter, string][]) : []),
    ...(problems ? ([['problems', `With problems ${number(problems)}`]] as [Filter, string][]) : []),
  ]
  return (
    <section aria-label={batch.title} className="flex min-h-0 flex-col">
      <header className="px-6 pt-5 pb-3">
        <h1 className="wide text-xl leading-tight font-semibold">{batch.title}</h1>
        <p className="mt-1 text-ink-soft">{describe(batch)}</p>
        {batch.overlaps.length > 0 && open && (
          <p role="alert" className="mt-2 border-l-4 border-hold pl-3">
            Another open change touches some of the same songs. Decide on that one first, or songs may be skipped.
          </p>
        )}
      </header>
      {filters.length > 1 && (
        <div role="group" aria-label="Which songs to show" className="flex gap-1 px-5 pb-2">
          {filters.map(([id, label]) => (
            <button key={id} type="button" aria-pressed={filter === id} onClick={() => setFilter(id)} className={`rounded-md px-2.5 py-0.5 ${filter === id ? 'bg-lit-dim font-semibold' : 'text-ink-soft hover:bg-face-alt'}`}>
              {label}
            </button>
          ))}
        </div>
      )}
      <div className="scroll-area min-h-0 flex-1 border-t border-line">
        <table className="narrow w-full table-fixed text-left">
          <thead className="sticky top-0 z-10 bg-face text-sm text-ink-soft shadow-[0_1px_0_var(--line)]">
            <tr>
              <th className="w-13 py-1.5 pl-6">
                {open && (
                  <input
                    type="checkbox"
                    aria-label="Every song"
                    checked={batch.selected === batch.items}
                    ref={(box) => { if (box) box.indeterminate = batch.selected > 0 && batch.selected < batch.items }}
                    onChange={(event) => tick(null, event.target.checked)}
                    className="size-4 accent-lit"
                  />
                )}
              </th>
              <th className="w-[30%] font-normal">Song</th>
              <th className="w-28 font-normal">Change</th>
              <th className="font-normal">{open ? 'Now' : 'Before'}</th>
              <th className="font-normal">After</th>
            </tr>
          </thead>
          {shown.map((item) => (
            <Row key={item.id} item={item} open={open} onToggle={(selected) => tick([item.id], selected)} />
          ))}
        </table>
      </div>
      {select.error && <p role="alert" className="px-6 py-2 text-hold">{select.error.message}</p>}
      <Decision batch={batch} settling={ticks.size > 0} />
    </section>
  )
}

function describe(batch: BatchDetail): string {
  const who = batch.source === 'claude' ? 'Claude suggested this' : 'You made this'
  const when = ago(batch.created)
  const undecided = batch.status === 'proposed' ? batch.contents.filter((item) => item.kind === 'ipod_edit' && !item.selected).length : 0
  const gaps = undecided && batch.contents.some((item) => item.kind === 'ipod_add' || item.kind === 'ipod_remove') ? ` Songs that would lose a tag or leave the iPod aren’t ticked.` : ''
  const adding = batch.contents.filter((item) => item.selected && item.kind === 'ipod_add')
  const copying = adding.length ? ` ${songCount(adding.length)} to copy to the iPod, ${gigabytes(adding.reduce((sum, item) => sum + item.size, 0))}.` : ''
  return `${who} ${when}.${copying}${gaps}`
}

const KIND_WORDS: Partial<Record<BatchItem['kind'], [change: string, now: string, after: string]>> = {
  ipod_add: ['Add', 'Only in your library', 'Also on the iPod'],
  ipod_remove: ['Remove', 'Only on the iPod', 'Copied to your library, then removed'],
  trash_song: ['Remove', 'In your library', 'In Redock’s trash, and off the iPod'],
  copy_to_library: ['Copy', 'Only on the iPod', 'Also in your library'],
}

function Row({ item, open, onToggle }: { item: BatchItem; open: boolean; onToggle: (selected: boolean) => void }) {
  const songs = useSongs().data
  const song = songs?.find((candidate) => candidate.id === item.song_id)
  const words = item.playlist ? describePlaylist(item.playlist) : item.kind === 'add_song' ? addingWords(item) : KIND_WORDS[item.kind]
  const fields = Object.keys(item.after)
  const rows = words ? 1 : fields.length
  const name = item.title || 'No title'
  return (
    <tbody className={`border-b border-line [content-visibility:auto] ${item.selected ? '' : 'opacity-55'}`}>
      {Array.from({ length: rows }, (_, index) => {
        const field = fields[index] ?? ''
        return (
          <tr key={field || item.kind} className="align-top">
            {index === 0 && (
              <>
                <td rowSpan={rows} className="py-2 pl-6">
                  {open && <input type="checkbox" aria-label={name} checked={item.selected} onChange={(event) => onToggle(event.target.checked)} className="mt-0.5 size-4 accent-lit" />}
                  {!open && item.selected && !item.message && settled(item) && <span role="img" aria-label="Done" className="text-contact">✓</span>}
                </td>
                <td rowSpan={rows} className="py-2 pr-4">
                  <span className="block truncate font-medium" title={name}>{name}</span>
                  <span className="block truncate text-sm text-ink-soft">{item.playlist ? 'Playlist' : item.artist || 'No artist'}</span>
                  {item.kind === 'trash_song' && <span className="block truncate text-sm text-ink-soft" title={String(item.after.kept ?? '')}>Keeping {String(item.after.kept ?? '')}</span>}
                  {item.message && <span className="block text-sm text-hold">{item.message}</span>}
                </td>
              </>
            )}
            <td className={`py-2 pr-3 ${['ipod_remove', 'trash_song'].includes(item.kind) ? 'font-semibold text-hold' : 'text-ink-soft'}`}>{words?.[0] ?? FIELD_NAMES[field] ?? field}</td>
            {words ? (
              <><td className="py-2 pr-4 text-ink-soft">{words[1]}</td><td className="py-2 pr-4">{words[2]}</td></>
            ) : field === 'cover' ? (
              <><td className="py-2 pr-4"><Cover song={item.before.cover ? song : undefined} size={56} /></td><td className="py-2 pr-4"><NewCover image={String(item.after.cover ?? '')} /></td></>
            ) : (
              <><td className="py-2 pr-4 break-words text-ink-soft"><TagText text={item.before[field]} /></td><td className="py-2 pr-4 break-words"><TagText text={item.after[field]} /></td></>
            )}
          </tr>
        )
      })}
    </tbody>
  )
}

const addingWords = (item: BatchItem): [string, string, string] => [
  'Add',
  'In the folder for new music',
  `${String(item.after.to)}${item.after.convert ? ', converted to MP3' : ''}`,
]

function describePlaylist({ name_before, name_after, added, removed, songs_before, songs_after, reordered, to_check, missing }: NonNullable<BatchItem['playlist']>): [string, string, string] {
  if (!name_after) return ['Delete', songCount(songs_before), 'Deleted here and on the iPod']
  const list = (names: string[]) => names.slice(0, 5).join('; ') + (names.length > 5 ? `; and ${names.length - 5} more` : '')
  const after = [
    songCount(songs_after),
    added.length && `Adds ${list(added)}`,
    removed.length && `Takes out ${list(removed)}`,
    reordered && 'Changes the order',
    to_check && `${songCount(to_check)} to check on the Playlists page`,
    missing && `${songCount(missing)} you don’t have`,
  ].filter(Boolean).join('. ')
  const before = name_before ? `${name_before !== name_after ? `“${name_before}”, ` : ''}${songCount(songs_before)}` : 'Doesn’t exist yet'
  return [name_before ? 'Change' : 'New', before, `${after}.`]
}

const settled = (item: BatchItem) => item.library !== 'original' && item.ipod !== 'original'

function NewCover({ image }: { image: string }) {
  const address = useProposedCover()
  const source = image ? address(image) : undefined
  return source ? <img src={source} alt="New cover" className="size-14 rounded-[3px] object-cover" /> : <span className="text-hold">No cover</span>
}

/** The one place a change is approved, continued or undone. */
function Decision({ batch, settling }: { batch: BatchDetail; settling: boolean }) {
  const { decide } = useBatchActions()
  const { cancel } = useActions()
  const job = useStatus().data?.jobs.find((item) => item.kind === 'batch')
  const [confirming, setConfirming] = useState<'approve' | 'undo' | null>(null)
  const act = (action: 'approve' | 'reject' | 'continue' | 'undo') => {
    setConfirming(null)
    decide.mutate({ id: batch.id, action })
  }
  const working = batch.status === 'applying' || batch.status === 'undoing'
  const canUndo = batch.can_undo && ['applied', 'partial', 'waiting_for_ipod', 'needs_recovery', 'undo_partial'].includes(batch.status)
  const canContinue = ['partial', 'waiting_for_ipod', 'needs_recovery', 'undo_partial'].includes(batch.status)

  return (
    <footer className="flex min-h-16 items-center gap-3 border-t border-line bg-face-alt px-6 py-3">
      {working && job ? <Working job={job} onStop={() => cancel.mutate(job.id)} /> : (
        <>
          <p role={decide.error ? 'alert' : 'status'} className={`mr-auto max-w-[62ch] ${decide.error ? 'text-hold' : ''}`}>
            {decide.error?.message ?? (batch.message || OUTCOME[batch.status])}
          </p>
          {batch.status === 'proposed' && (
            <>
              <Button quiet disabled={decide.isPending} onClick={() => act('reject')}>Reject</Button>
              <Button disabled={!batch.selected || settling || decide.isPending} onClick={() => (batch.removals ? setConfirming('approve') : act('approve'))}>
                Approve {countOf(batch)}
              </Button>
            </>
          )}
          {canUndo && <Button quiet disabled={decide.isPending} onClick={() => setConfirming('undo')}>Undo</Button>}
          {canContinue && <Button disabled={decide.isPending} onClick={() => act('continue')}>{batch.undoing ? 'Continue undoing' : batch.status === 'partial' ? 'Try again' : 'Continue'}</Button>}
        </>
      )}
      {confirming === 'approve' && (
        <Dialog title={`Remove ${songCount(batch.removals)}?`} onClose={() => setConfirming(null)}>
          <p className="mt-3">
            {batch.contents.some((item) => item.selected && item.kind === 'trash_song')
              ? 'The files move to Redock’s trash on your music drive, and leave the iPod. You can undo this until you empty the trash.'
              : 'Each one is copied to your library first. If the copy fails, the song stays on the iPod. You can undo this later.'}
          </p>
          <div className="mt-6 flex justify-end gap-3">
            <Button quiet onClick={() => setConfirming(null)}>Go back</Button>
            <Button onClick={() => act('approve')}>Approve {countOf(batch)}</Button>
          </div>
        </Dialog>
      )}
      {confirming === 'undo' && (
        <Dialog title="Undo this change?" onClose={() => setConfirming(null)}>
          <p className="mt-3">Redock puts back every song in “{batch.title}” as it was, in your library and on the iPod. Songs you changed again since are left alone.</p>
          <div className="mt-6 flex justify-end gap-3">
            <Button quiet onClick={() => setConfirming(null)}>Keep the change</Button>
            <Button onClick={() => act('undo')}>Undo {countOf(batch)}</Button>
          </div>
        </Dialog>
      )}
    </footer>
  )
}

/** A playlist isn't a song, so a batch with one in it counts changes. */
const countOf = (batch: BatchDetail) =>
  batch.contents.some((item) => item.kind === 'playlist') ? `${number(batch.selected)} ${batch.selected === 1 ? 'change' : 'changes'}` : songCount(batch.selected)

const OUTCOME: Partial<Record<BatchSummary['status'], string>> = {
  proposed: 'Nothing has changed yet.',
  applied: 'Everything here was changed and checked.',
  rejected: 'Nothing was changed.',
  partial: 'Some songs weren’t changed. The reason is beside each one.',
  undone: 'Everything was put back as it was.',
  undo_partial: 'Some songs weren’t put back. The reason is beside each one.',
}

function Working({ job, onStop }: { job: Job; onStop: () => void }) {
  return (
    <>
      <div className="flex-1">
        <p role="status">{job.message || 'Starting'}{job.total > 0 && `, ${number(job.done)} of ${number(job.total)}`}</p>
        <progress value={job.total ? job.done : undefined} max={job.total || undefined} aria-label="Progress" className="mt-1 h-1.5 w-full accent-lit" />
      </div>
      <Button quiet onClick={onStop}>Stop</Button>
    </>
  )
}
