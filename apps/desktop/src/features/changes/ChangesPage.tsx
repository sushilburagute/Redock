import { ArrowCounterClockwise, CaretDown, CaretUp, Check, CheckCircle, X } from '@phosphor-icons/react'
import { useMemo, useRef, useState } from 'react'
import type { BatchDetail, BatchItem, BatchSummary } from '../../api/client'
import { useActions, useBatch, useBatchActions, useBatches, useProposedCover, useSongs, useStatus } from '../../api/queries'
import { Button } from '../../components/ui/button'
import { Cover } from '../../components/Cover'
import { Dialog, DialogActions } from '../../components/ui/dialog'
import { JobProgress } from '../../components/JobProgress'
import { Empty, Loading, Page, Pane, Toolbar } from '../../components/Page'
import { Table, TableHead } from '../../components/Table'
import { FIELD_NAMES, TagText } from '../../components/TagText'
import { Checkbox } from '../../components/ui/check'
import { cn } from '../../lib/cn'
import { Tooltip } from '../../components/ui/tooltip'
import { Alert } from '../../components/Alert'
import { ChangeLog } from './ChangeLog'
import { NEEDS_YOU, STATUS, toneOf } from './status'
import { ago, gigabytes, number, songs as songCount } from '../../lib/format'
import { go, useRoute } from '../../lib/route'

export function ChangesPage() {
  const batches = useBatches()
  const { detail } = useRoute()
  const chosen = detail ?? batches.data?.find((batch) => NEEDS_YOU.has(batch.status))?.id ?? batches.data?.[0]?.id ?? null
  const batch = useBatch(chosen)

  if (batches.error) return <Page title="Changes"><Empty wrong title="Your changes couldn’t be loaded">{batches.error.message}</Empty></Page>
  if (!batches.data) return <Page title="Changes"><Loading>Loading changes</Loading></Page>
  if (!batches.data.length) {
    return (
      <Page title="Changes">
        <Empty title="No changes yet" action={<Button variant="secondary" onClick={() => go('library')}>Go to your library</Button>}>
          Choose songs in your library and edit their tags, or ask Claude to suggest something. Every change waits here for you to approve it, and you can undo it later.
        </Empty>
      </Page>
    )
  }
  return (
    <Pane>
      <div className="grid min-h-0 flex-1 grid-cols-[17rem_minmax(0,1fr)] grid-rows-[minmax(0,1fr)] @min-[64rem]:grid-cols-[21rem_minmax(0,1fr)]">
        <ChangeLog batches={batches.data} chosen={chosen} onChoose={(id) => go('changes', id)} />
        {batch.error ? <Empty wrong title="This change couldn’t be loaded">{batch.error.message}</Empty> : batch.data ? <Review key={batch.data.id} batch={batch.data} order={batches.data.map((item) => item.id)} waiting={batches.data.filter((item) => item.status === 'waiting_for_ipod').length} /> : <Loading>Loading this change</Loading>}
      </div>
    </Pane>
  )
}

type Filter = 'all' | 'ticked' | 'unticked' | 'problems'

function Review({ batch: saved, order, waiting: waitingForIPod }: { batch: BatchDetail; order: number[]; waiting: number }) {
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
      <Decision batch={batch} settling={ticks.size > 0} order={order} waiting={waitingForIPod} />
      <div className="space-y-2 px-4 py-3">
        <p className="max-w-[66ch] type-body text-fg-tertiary">{describe(batch)}</p>
        {batch.overlaps.length > 0 && open && <Alert tone="warning">Another open change touches some of the same songs. Decide on that one first, or songs may be skipped.</Alert>}
        {select.error && <Alert tone="error">{select.error.message}</Alert>}
      </div>
      {filters.length > 1 && (
        <div role="group" aria-label="Which songs to show" className="flex gap-0.5 px-2.5 pb-2">
          {filters.map(([id, label]) => (
            <button key={id} type="button" aria-pressed={filter === id} onClick={() => setFilter(id)} className={cn('h-[26px] rounded-md px-2 type-ui transition-colors ease-out', filter === id ? 'bg-surface-3 text-fg' : 'text-fg-tertiary hover:text-fg')}>
              {label}
            </button>
          ))}
        </div>
      )}
      <div className="scroll-area min-h-0 flex-1 border-t border-line-subtle">
        <Table>
          <TableHead>
            <tr>
              <th className="w-10">
                {open && (
                  <Checkbox
                    aria-label="Every song"
                    checked={batch.selected === batch.items}
                    some={batch.selected > 0 && batch.selected < batch.items}
                    onChange={(event) => tick(null, event.target.checked)}
                  />
                )}
              </th>
              <th className="w-[30%]">Song</th>
              <th className="w-28">Change</th>
              <th>{open ? 'Now' : 'Before'}</th>
              <th>After</th>
            </tr>
          </TableHead>
          {shown.map((item) => (
            <Row key={item.id} item={item} open={open} onToggle={(selected) => tick([item.id], selected)} />
          ))}
        </Table>
      </div>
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
    <tbody className={`border-b border-line-subtle [content-visibility:auto] ${item.selected ? '' : 'opacity-55'}`}>
      {Array.from({ length: rows }, (_, index) => {
        const field = fields[index] ?? ''
        return (
          <tr key={field || item.kind} className="align-top">
            {index === 0 && (
              <>
                <td rowSpan={rows}>
                  {open && <Checkbox aria-label={name} checked={item.selected} onChange={(event) => onToggle(event.target.checked)} className="mt-0.5" />}
                  {!open && item.selected && !item.message && settled(item) && <CheckCircle weight="fill" role="img" aria-label="Done" className="mt-px text-success" />}
                </td>
                <td rowSpan={rows}>
                  <span className="block truncate type-ui text-fg" title={name}>{name}</span>
                  <span className="block truncate type-meta text-fg-tertiary">{item.playlist ? 'Playlist' : item.artist || 'No artist'}</span>
                  {item.kind === 'trash_song' && <span className="block truncate type-meta text-fg-tertiary" title={String(item.after.kept ?? '')}>Keeping {String(item.after.kept ?? '')}</span>}
                  {item.message && <span className="block type-meta text-warning">{item.message}</span>}
                </td>
              </>
            )}
            <td className={['ipod_remove', 'trash_song'].includes(item.kind) ? 'font-strong text-danger' : 'text-fg-tertiary'}>{words?.[0] ?? FIELD_NAMES[field] ?? field}</td>
            {words ? (
              <><td className="text-fg-tertiary">{words[1]}</td><td>{words[2]}</td></>
            ) : field === 'cover' ? (
              <><td><Cover song={item.before.cover ? song : undefined} size={56} /></td><td><NewCover image={String(item.after.cover ?? '')} /></td></>
            ) : (
              <><td className="break-words text-fg-tertiary"><TagText text={item.before[field]} /></td><td className="break-words text-fg"><TagText text={item.after[field]} /></td></>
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
  return source ? <img src={source} alt="New cover" className="size-14 rounded-[4px] object-cover" /> : <span className="text-fg-tertiary italic">No cover</span>
}

/** The one place a change is approved, continued or undone. */
function Decision({ batch, settling, order, waiting }: { batch: BatchDetail; settling: boolean; order: number[]; waiting: number }) {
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

  const at = order.indexOf(batch.id)
  const { sendWaiting } = useBatchActions()
  const tone = decide.error ? 'error' : ({ good: 'success', ask: 'info', warning: 'warning', bad: 'error', quiet: 'info' } as const)[toneOf(batch.status)]

  return (
    <>
      <Toolbar>
        <h1 className="mr-auto truncate type-title text-fg" title={batch.title}>{batch.title}</h1>
        <Tooltip text="Newer change"><Button variant="ghost" size="icon" aria-label="Newer change" disabled={at <= 0} onClick={() => go('changes', order[at - 1])}><CaretUp size={14} weight="bold" /></Button></Tooltip>
        <Tooltip text="Older change"><Button variant="ghost" size="icon" aria-label="Older change" disabled={at < 0 || at >= order.length - 1} onClick={() => go('changes', order[at + 1])}><CaretDown size={14} weight="bold" /></Button></Tooltip>
        {!working && (
          <>
            {waiting > 1 && batch.status === 'waiting_for_ipod' && <Button variant="secondary" disabled={sendWaiting.isPending} onClick={() => sendWaiting.mutate()}>Send all {number(waiting)} waiting</Button>}
            {batch.status === 'proposed' && (
              <>
                <Button variant="secondary" disabled={decide.isPending} onClick={() => act('reject')}><X size={14} />Reject</Button>
                <Button disabled={!batch.selected || settling || decide.isPending} onClick={() => (batch.removals ? setConfirming('approve') : act('approve'))}><Check size={14} weight="bold" />Approve {countOf(batch)}</Button>
              </>
            )}
            {canUndo && <Button variant="secondary" disabled={decide.isPending} onClick={() => setConfirming('undo')}><ArrowCounterClockwise size={14} />Undo</Button>}
            {canContinue && <Button disabled={decide.isPending} onClick={() => act('continue')}>{batch.undoing ? 'Continue undoing' : batch.status === 'partial' ? 'Try again' : 'Continue'}</Button>}
          </>
        )}
      </Toolbar>
      <div className="px-4 pt-3">
        {working && job ? <JobProgress job={job} onStop={() => cancel.mutate(job.id)} /> : (
          <Alert tone={tone}>{decide.error?.message ?? (batch.message || OUTCOME[batch.status] || STATUS[batch.status])}</Alert>
        )}
      </div>
      {confirming === 'approve' && (
        <Dialog title={`Remove ${songCount(batch.removals)}?`} onClose={() => setConfirming(null)}>
          <p className="mt-3">
            {batch.contents.some((item) => item.selected && item.kind === 'trash_song')
              ? 'The files move to Redock’s trash on your music drive, and leave the iPod. You can undo this until you empty the trash.'
              : 'Each one is copied to your library first. If the copy fails, the song stays on the iPod. You can undo this later.'}
          </p>
          <DialogActions>
            <Button variant="secondary" onClick={() => setConfirming(null)}>Go back</Button>
            <Button variant="danger" onClick={() => act('approve')}>Approve {countOf(batch)}</Button>
          </DialogActions>
        </Dialog>
      )}
      {confirming === 'undo' && (
        <Dialog title="Undo this change?" onClose={() => setConfirming(null)}>
          <p className="mt-3">Redock puts back every song in “{batch.title}” as it was, in your library and on the iPod. Songs you changed again since are left alone.</p>
          <DialogActions>
            <Button variant="secondary" onClick={() => setConfirming(null)}>Keep the change</Button>
            <Button onClick={() => act('undo')}>Undo {countOf(batch)}</Button>
          </DialogActions>
        </Dialog>
      )}
    </>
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
