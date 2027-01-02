import { ArrowClockwise, FolderPlus, HardDrives, Play } from '@phosphor-icons/react'
import { useMemo, useState } from 'react'
import type { NewSong, Song } from '../../api/client'
import { lost, useActions, useIntake, useIntakeActions, useSongs, useStatus } from '../../api/queries'
import { Button } from '../../components/ui/button'
import { FolderPicker } from '../../components/FolderPicker'
import { JobProgress } from '../../components/JobProgress'
import { ActionBar, Empty, Failed, Loading, Page } from '../../components/Page'
import { usePlayer } from '../../components/playerContext'
import { Table, TableHead } from '../../components/Table'
import { Checkbox } from '../../components/ui/check'
import { cn } from '../../lib/cn'
import { Tabs } from '../../components/Tabs'
import { ago, length, songs as songCount } from '../../lib/format'
import { review } from '../../lib/review'

type View = 'add' | 'have' | 'problem' | 'busy'
const VIEW_OF: Record<NewSong['decision'], View> = { add: 'add', duplicate: 'have', similar: 'have', problem: 'problem', busy: 'busy' }

/** New music arrives here. Redock sorts it out; the owner decides what goes in. */
export function IntakePage() {
  const intake = useIntake()
  const songs = useSongs().data
  const job = useStatus().data?.jobs.find((item) => item.kind === 'intake')
  const { check, chooseFolder } = useIntakeActions()
  const { cancel } = useActions()
  const [picked, setPicked] = useState<View | null>(null)
  const byId = useMemo(() => new Map(songs?.map((song) => [song.id, song])), [songs])
  if (lost(intake).length) return <Page title="Add music"><Failed title="The folder couldn’t be read" of={[intake]} /></Page>
  if (!intake.data) return <Page title="Add music"><Loading>Opening your folder for new music</Loading></Page>
  const { inbox, online, checked, last_result: last } = intake.data
  const groups: Record<View, NewSong[]> = { add: [], have: [], problem: [], busy: [] }
  for (const song of intake.data.songs) groups[VIEW_OF[song.decision]].push(song)
  const views = (['add', 'have', 'problem', 'busy'] as const).filter((view) => groups[view].length)
  const view = picked && groups[picked].length ? picked : views[0]
  const stopped = last?.status === 'failed'
  const change = (
    <FolderPicker label="Change folder" name="Folder for new music" quiet current={inbox ?? undefined} busy={chooseFolder.isPending} error={chooseFolder.error} onChoose={(path) => chooseFolder.mutate(path)} />
  )

  return (
    <Page
      title="Add music"
      intro={inbox ? <>Put new albums and songs in <span className="break-all text-fg select-text">{inbox}</span>. Redock checks them for copies you already have, damage and missing tags before anything is added.</> : undefined}
      actions={online && !job && <Button variant={checked && view ? 'secondary' : 'primary'} onClick={() => check.mutate()}>{checked ? 'Check again' : 'Check for new music'}</Button>}
    >
      {job ? (
        <div className="flex max-w-xl px-4 py-4">
          <JobProgress job={job} idle="Looking through the folder" onStop={() => cancel.mutate(job.id)} />
        </div>
      ) : !online ? (
        <Empty icon={HardDrives} title="This folder isn’t there" action={change}>Connect the drive it’s on, or choose another folder.</Empty>
      ) : !checked || !view ? (
        <Empty {...(stopped ? { tone: 'wrong' } : checked ? { tone: 'good' } : { icon: FolderPlus })} title={stopped ? 'The check stopped' : checked ? 'Nothing new to add' : 'Not checked yet'} action={stopped ? <div className="flex flex-col items-start gap-2"><Button variant="secondary" onClick={() => check.mutate()}><ArrowClockwise size={14} />Try again</Button>{change}</div> : change}>
          {stopped ? last.message : checked ? `Checked ${ago(checked)}. Add some music to the folder, then check again.` : 'Checking only reads the folder. You’ll see what Redock would do with each song.'}
        </Empty>
      ) : (
        <Tabs<View>
          label="New songs"
          value={view}
          onChange={setPicked}
          tabs={views.map((id) => ({ id, count: groups[id].length, label: { add: 'Ready to add', have: 'You may have these', problem: 'Problems', busy: 'Still downloading' }[id] }))}
        >
          {view === 'busy' ? (
            <div className="scroll-area px-4 py-3">
              <p className="max-w-[66ch] type-body">These changed in the last two minutes, so they may still be downloading. Check again in a moment.</p>
              <ul className="mt-3">{groups.busy.map((song) => <li key={song.source} className="truncate py-0.5">{song.source}</li>)}</ul>
            </div>
          ) : (
            <Choices key={`${view}-${checked}`} view={view} songs={groups[view]} library={byId} />
          )}
        </Tabs>
      )}
    </Page>
  )
}

/** One kind of song and what can be done with it. Ready ones start ticked, others don't. */
function Choices({ view, songs, library }: { view: 'add' | 'have' | 'problem'; songs: NewSong[]; library: Map<string, Song> }) {
  const { add, setAside } = useIntakeActions()
  const player = usePlayer()
  const [chosen, setChosen] = useState<ReadonlySet<string>>(new Set(view === 'add' ? songs.map((song) => song.source) : []))
  const sources = songs.map((song) => song.source).filter((source) => chosen.has(source))
  const toggle = (source: string) => {
    const next = new Set(chosen)
    if (!next.delete(source)) next.add(source)
    setChosen(next)
  }
  const error = add.error ?? setAside.error
  return (
    <>
      <div className="scroll-area min-h-0 flex-1">
        <Table>
          <TableHead>
            <tr>
              <th className="w-10">
                <Checkbox aria-label="Every song" checked={sources.length === songs.length} some={sources.length > 0 && sources.length < songs.length} onChange={(event) => setChosen(new Set(event.target.checked ? songs.map((song) => song.source) : []))} />
              </th>
              <th className="w-[34%]">Song</th>
              <th>{view === 'add' ? 'Goes to' : view === 'have' ? 'You have' : 'What’s wrong'}</th>
              <th className="w-44 text-right">Length and quality</th>
              <th className="w-14" />
            </tr>
          </TableHead>
          <tbody>
            {songs.map((song) => {
              const match = library.get(song.match_song_id ?? '')
              return (
                <tr key={song.source} className="border-b border-line-subtle align-top [content-visibility:auto]">
                  <td><Checkbox aria-label={song.title || song.source} checked={chosen.has(song.source)} onChange={() => toggle(song.source)} className="mt-0.5" /></td>
                  <td>
                    <span className="block truncate type-ui text-fg" title={song.source}>{song.title || song.source}</span>
                    <span className="block truncate type-meta text-fg-tertiary">{[song.artist, song.album].filter(Boolean).join(', ') || 'No artist or album'}</span>
                  </td>
                  <td>
                    {view === 'add' ? (
                      <>
                        <span className="block truncate" title={song.target}>{song.target}</span>
                        <span className="block type-meta text-fg-tertiary">{[song.genre || 'No genre', song.convert && 'converted to MP3'].filter(Boolean).join(', ')}</span>
                      </>
                    ) : (
                      <>
                        <span className={cn('block', view === 'problem' && 'text-warning')}>{song.reason}</span>
                        {match && <span className="block truncate type-meta text-fg-tertiary" title={match.path}>{match.path}</span>}
                      </>
                    )}
                  </td>
                  <td className="text-right">
                    <span className="block">{song.duration_ms > 0 && length(song.duration_ms)}</span>
                    <span className="block type-meta text-fg-tertiary">{song.bitrate_kbps > 0 && `${song.bitrate_kbps} kbps `}{song.format.toUpperCase()}</span>
                    {match && <span className="block type-meta text-fg-tertiary">Yours: {length(match.duration_ms)}, {match.bitrate_kbps} kbps</span>}
                  </td>
                  <td className="text-right">{match && <Button variant="ghost" size="icon" title="Play your copy" onClick={() => player.play(match)} aria-label={`Play your copy of ${match.title}`}><Play /></Button>}</td>
                </tr>
              )
            })}
          </tbody>
        </Table>
      </div>
      <ActionBar>
        <p role={error ? 'alert' : undefined} className={cn('mr-auto max-w-[58ch] type-body', error && 'text-danger')}>
          {error?.message ?? { add: 'Originals move to _Originals in the same folder. You can undo this later.', have: 'Setting a song aside moves it to _Duplicates, out of the way.', problem: 'Fix the tags or download these again. Setting them aside moves them to _Problems.' }[view]}
        </p>
        {view !== 'add' && <Button variant="secondary" disabled={!sources.length || setAside.isPending} onClick={() => setAside.mutate(sources)}>Set {songCount(sources.length)} aside</Button>}
        {view !== 'problem' && (
          <Button disabled={!sources.length || add.isPending} onClick={() => add.mutate(sources, { onSuccess: ({ batch_id }) => review(batch_id) })}>
            {view === 'have' ? `Add ${songCount(sources.length)} anyway` : `Review ${songCount(sources.length)}`}
          </Button>
        )}
      </ActionBar>
    </>
  )
}
