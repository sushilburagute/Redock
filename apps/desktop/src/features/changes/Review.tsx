import { ArrowCounterClockwise, CaretDown, CaretUp, Check, CheckCircle, Trash, X } from '@phosphor-icons/react'
import { useMemo, useRef, useState } from 'react'
import type { BatchDetail, BatchItem, BatchSummary } from '../../api/client'
import { useActions, useBatchActions, useProposedCover, useSongs, useStatus } from '../../api/queries'
import { Alert } from '../../components/Alert'
import { BatchProgress } from '../../components/BatchProgress'
import { Cover } from '../../components/Cover'
import { Toolbar } from '../../components/Page'
import { Table, TableHead } from '../../components/Table'
import { FIELD_NAMES, TagText } from '../../components/TagText'
import { Button } from '../../components/ui/button'
import { Checkbox } from '../../components/ui/check'
import { Dialog, DialogActions } from '../../components/ui/dialog'
import { Tooltip } from '../../components/ui/tooltip'
import { NextSteps } from '../recovery/NextSteps'
import { cn } from '../../lib/cn'
import { ago, gigabytes, number, songs as songCount, videos as videoCount } from '../../lib/format'
import { go } from '../../lib/route'
import { say } from '../../lib/toast'
import { STATUS, toneOf } from './status'
import { isSync, roomFor, SyncPreview, type Part } from './SyncPreview'

type Filter = 'all' | 'ticked' | 'unticked' | 'problems'

/** Everything about one change, and what can be done with it. Used on a page and beside one. */
export function Review({ batch: saved, order = [], waiting: waitingForIPod = 0, onClose }: {
  batch: BatchDetail
  /** The other changes, for stepping through them. */
  order?: number[]
  waiting?: number
  /** Given when this is shown beside a page. */
  onClose?: () => void
}) {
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
  const [part, setPart] = useState<Part | null>(null)
  const ipod = useStatus().data?.ipod
  const room = roomFor(batch, ipod)
  const open = batch.status === 'proposed'
  const problems = batch.contents.filter((item) => item.message).length
  const shown = batch.contents.filter((item) => !part || part.holds(item)).filter((item) =>
    filter === 'ticked' ? item.selected : filter === 'unticked' ? !item.selected : filter === 'problems' ? item.message : true,
  )
  const filters: [Filter, string][] = [
    ['all', `All ${number(batch.items)}`],
    ...(batch.selected < batch.items ? ([['ticked', `Ticked ${number(batch.selected)}`], ['unticked', `Not ticked ${number(batch.items - batch.selected)}`]] as [Filter, string][]) : []),
    ...(problems ? ([['problems', `With problems ${number(problems)}`]] as [Filter, string][]) : []),
  ]
  return (
    <section aria-label={batch.title} className="flex min-h-0 flex-col">
      <Decision batch={batch} settling={ticks.size > 0} order={order} waiting={waitingForIPod} fits={room?.fits !== false} onClose={onClose} />
      <div className="space-y-2 px-4 py-3">
        <p className="max-w-[66ch] type-body text-fg-tertiary">{describe(batch)}</p>
        {batch.overlaps.length > 0 && open && <Alert tone="warning">Another open change touches some of the same songs. Decide on that one first, or songs may be skipped.</Alert>}
        {open && isSync(batch) && <SyncPreview batch={batch} room={room} part={part} onPart={setPart} />}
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
              <th className="w-[30%]">{onlyVideos(batch) ? 'Video' : 'Song'}</th>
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
  const who = batch.source === 'claude' ? 'An assistant suggested this' : 'You made this'
  const when = ago(batch.created)
  const undecided = batch.status === 'proposed' ? batch.contents.filter((item) => item.kind === 'ipod_edit' && !item.selected).length : 0
  const gaps = undecided && batch.contents.some((item) => item.kind === 'ipod_add' || item.kind === 'ipod_remove') ? ` Songs that would lose a tag or leave the iPod aren’t ticked.` : ''
  return `${who} ${when}.${gaps}`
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
  const words = item.playlist ? describePlaylist(item.playlist) : item.kind === 'add_song' ? addingWords(item) : item.after.video ? videoWords(item) : item.kind === 'ipod_add' && item.after.convert ? convertingWords(item) : KIND_WORDS[item.kind]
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
                  <span className="block truncate type-meta text-fg-tertiary">{item.playlist ? 'Playlist' : item.artist || (item.after.video ? '' : 'No artist')}</span>
                  {item.kind === 'trash_song' && item.after.kept && <span className="block truncate type-meta text-fg-tertiary" title={String(item.after.kept ?? '')}>Keeping {String(item.after.kept ?? '')}</span>}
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

const videoWords = (item: BatchItem): [string, string, string] => [
  item.after.fits ? 'Add' : 'Convert and add',
  'In your video folder',
  `${{ movie: 'A film', tv_show: 'A TV show', music_video: 'A music video' }[String(item.after.video)] ?? 'A video'} on the iPod, ${item.after.fits ? '' : 'about '}${gigabytes(item.size)}`,
]

const convertingWords = (item: BatchItem): [string, string, string] => ['Convert and add', `Only in your library, as ${String(item.after.convert)}`, `An MP3 copy on the iPod, about ${gigabytes(item.size)}`]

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
function Decision({ batch, settling, order, waiting, fits, onClose }: { batch: BatchDetail; settling: boolean; order: number[]; waiting: number; fits: boolean; onClose?: () => void }) {
  const { decide, forget } = useBatchActions()
  const { cancel } = useActions()
  const job = useStatus().data?.jobs.find((item) => item.kind === 'batch')
  const [confirming, setConfirming] = useState<'approve' | 'undo' | 'delete' | null>(null)
  const act = (action: 'approve' | 'reject' | 'continue' | 'undo') => {
    setConfirming(null)
    decide.mutate({ id: batch.id, action })
  }
  const erase = () => {
    setConfirming(null)
    forget.mutate(batch.id, {
      onSuccess: () => {
        say('Deleted from Changes')
        if (onClose) onClose()
        else go('changes')
      },
    })
  }
  const canDelete = ['proposed', 'rejected', 'applied', 'partial', 'undone'].includes(batch.status)
  /** Taking these out of the history gives something up, so they ask first. */
  const losesUndo = batch.can_undo && ['applied', 'partial'].includes(batch.status)
  const working = batch.status === 'applying' || batch.status === 'undoing'
  const canUndo = batch.can_undo && ['applied', 'partial', 'waiting_for_ipod', 'needs_recovery', 'undo_partial'].includes(batch.status)
  const canContinue = ['partial', 'waiting_for_ipod', 'needs_recovery', 'undo_partial'].includes(batch.status)

  const at = order.indexOf(batch.id)
  const { sendWaiting } = useBatchActions()
  const problem = decide.error ?? forget.error
  const tone = problem ? 'error' : ({ good: 'success', ask: 'info', warning: 'warning', bad: 'error', quiet: 'info' } as const)[toneOf(batch.status)]

  return (
    <>
      <Toolbar>
        <h1 className="mr-auto truncate type-title text-fg" title={batch.title}>{batch.title}</h1>
        {order.length > 1 && <><Tooltip text="Newer change"><Button variant="ghost" size="icon" aria-label="Newer change" disabled={at <= 0} onClick={() => go('changes', order[at - 1])}><CaretUp size={14} weight="bold" /></Button></Tooltip>
        <Tooltip text="Older change"><Button variant="ghost" size="icon" aria-label="Older change" disabled={at < 0 || at >= order.length - 1} onClick={() => go('changes', order[at + 1])}><CaretDown size={14} weight="bold" /></Button></Tooltip></>}
        {canDelete && <Tooltip text="Delete from Changes"><Button variant="ghost" size="icon" aria-label="Delete from Changes" disabled={forget.isPending} onClick={() => (losesUndo ? setConfirming('delete') : erase())}><Trash size={14} /></Button></Tooltip>}
        {!working && (
          <>
            {waiting > 1 && batch.status === 'waiting_for_ipod' && <Button variant="secondary" disabled={sendWaiting.isPending} onClick={() => sendWaiting.mutate()}>Send all {number(waiting)} waiting</Button>}
            {batch.status === 'proposed' && (
              <>
                <Button variant="secondary" disabled={decide.isPending} onClick={() => act('reject')}><X size={14} />Reject</Button>
                <Button disabled={!batch.selected || !fits || settling || decide.isPending} onClick={() => (batch.removals ? setConfirming('approve') : act('approve'))}><Check size={14} weight="bold" />Approve {countOf(batch)}</Button>
              </>
            )}
            {canUndo && <Button variant="secondary" disabled={decide.isPending} onClick={() => setConfirming('undo')}><ArrowCounterClockwise size={14} />Undo</Button>}
            {canContinue && <Button disabled={decide.isPending} onClick={() => act('continue')}>{batch.undoing ? 'Continue undoing' : batch.status === 'partial' ? 'Try again' : 'Continue'}</Button>}
          </>
        )}
        {onClose && <Button variant="ghost" size="icon" aria-label="Close" onClick={onClose}><X size={14} /></Button>}
      </Toolbar>
      <div className="px-4 pt-3">
        {working && job ? <div className="rounded-md border border-line bg-surface-2 p-3"><BatchProgress job={job} onStop={() => cancel.mutate(job.id)} /></div> : (
          <Alert tone={tone}>{problem?.message ?? (batch.message || OUTCOME[batch.status] || STATUS[batch.status])}</Alert>
        )}
        {!working && <NextSteps steps={batch.steps} />}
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
      {confirming === 'delete' && (
        <Dialog title="Delete this from Changes?" onClose={() => setConfirming(null)}>
          <p className="mt-3">The change itself stays as it is, in your library and on the iPod. You won’t be able to undo it any more.</p>
          <DialogActions>
            <Button variant="secondary" onClick={() => setConfirming(null)}>Keep it</Button>
            <Button variant="danger" onClick={erase}>Delete</Button>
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

const onlyVideos = (batch: BatchDetail) => batch.contents.every((item) => item.after.video)

/** A playlist isn't a song, so a batch with one in it counts changes. */
const countOf = (batch: BatchDetail) =>
  batch.contents.some((item) => item.kind === 'playlist') ? `${number(batch.selected)} ${batch.selected === 1 ? 'change' : 'changes'}` : onlyVideos(batch) ? videoCount(batch.selected) : songCount(batch.selected)

const OUTCOME: Partial<Record<BatchSummary['status'], string>> = {
  proposed: 'Nothing has changed yet.',
  applied: 'Everything here was changed and checked.',
  rejected: 'Nothing was changed.',
  partial: 'Some songs weren’t changed. The reason is beside each one.',
  undone: 'Everything was put back as it was.',
  undo_partial: 'Some songs weren’t put back. The reason is beside each one.',
}
