import { useMemo, useState } from 'react'
import type { NewSong, Song } from '../../api/client'
import { useActions, useIntake, useIntakeActions, useSongs, useStatus } from '../../api/queries'
import { Button } from '../../components/Button'
import { FolderPicker } from '../../components/FolderPicker'
import { Empty, Loading, Page } from '../../components/Page'
import { usePlayer } from '../../components/playerContext'
import { Tabs } from '../../components/Tabs'
import { ago, length, number, songs as songCount } from '../../lib/format'
import { go } from '../../lib/route'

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
  if (intake.error) return <Page title="Add music"><Empty title="The folder couldn’t be read">{intake.error.message}</Empty></Page>
  if (!intake.data) return <Page title="Add music"><Loading>Loading</Loading></Page>
  const { inbox, online, checked, last_result: last } = intake.data
  const groups: Record<View, NewSong[]> = { add: [], have: [], problem: [], busy: [] }
  for (const song of intake.data.songs) groups[VIEW_OF[song.decision]].push(song)
  const views = (['add', 'have', 'problem', 'busy'] as const).filter((view) => groups[view].length)
  const view = picked && groups[picked].length ? picked : views[0]
  const change = (
    <FolderPicker label="Change folder" name="Folder for new music" quiet current={inbox ?? undefined} busy={chooseFolder.isPending} error={chooseFolder.error} onChoose={(path) => chooseFolder.mutate(path)} />
  )

  return (
    <Page
      title="Add music"
      intro={inbox ? <>Put new albums and songs in <span className="break-all select-text">{inbox}</span>. Redock checks them for copies you already have, damage and missing tags before anything is added.</> : undefined}
      actions={online && !job && <Button onClick={() => check.mutate()}>{checked ? 'Check again' : 'Check for new music'}</Button>}
    >
      {job ? (
        <div className="flex max-w-xl items-center gap-3 px-6 py-4">
          <div className="flex-1">
            <p role="status">{job.message || 'Looking through the folder'}{job.total > 0 && `, ${number(job.done)} of ${number(job.total)}`}</p>
            <progress value={job.total ? job.done : undefined} max={job.total || undefined} aria-label="Progress" className="mt-1 h-1.5 w-full accent-lit" />
          </div>
          <Button quiet onClick={() => cancel.mutate(job.id)}>Stop</Button>
        </div>
      ) : !online ? (
        <Empty title="This folder isn’t there" action={change}>Connect the drive it’s on, or choose another folder.</Empty>
      ) : !checked || !view ? (
        <Empty title={checked ? 'Nothing new to add' : last?.status === 'failed' ? 'The check stopped' : 'Not checked yet'} action={change}>
          {last?.status === 'failed' ? last.message : checked ? `Checked ${ago(checked)}. Add some music to the folder, then check again.` : 'Checking only reads the folder. You’ll see what Redock would do with each song.'}
        </Empty>
      ) : (
        <Tabs<View>
          label="New songs"
          value={view}
          onChange={setPicked}
          tabs={views.map((id) => ({ id, count: groups[id].length, label: { add: 'Ready to add', have: 'You may have these', problem: 'Problems', busy: 'Still downloading' }[id] }))}
        >
          {view === 'busy' ? (
            <div className="scroll-area px-6 py-4">
              <p className="max-w-[68ch] text-ink-soft">These changed in the last two minutes, so they may still be downloading. Check again in a moment.</p>
              <ul className="narrow mt-3">{groups.busy.map((song) => <li key={song.source} className="truncate py-0.5">{song.source}</li>)}</ul>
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
        <table className="narrow w-full table-fixed text-left">
          <thead className="sticky top-0 z-10 bg-face text-sm text-ink-soft shadow-[0_1px_0_var(--line)]">
            <tr>
              <th className="w-13 py-1.5 pl-6">
                <input type="checkbox" aria-label="Every song" checked={sources.length === songs.length} ref={(box) => { if (box) box.indeterminate = sources.length > 0 && sources.length < songs.length }} onChange={(event) => setChosen(new Set(event.target.checked ? songs.map((song) => song.source) : []))} className="size-4 accent-lit" />
              </th>
              <th className="w-[34%] font-normal">Song</th>
              <th className="font-normal">{view === 'add' ? 'Goes to' : view === 'have' ? 'You have' : 'What’s wrong'}</th>
              <th className="w-36 text-right font-normal">Length and quality</th>
              <th className="w-20" />
            </tr>
          </thead>
          <tbody>
            {songs.map((song) => {
              const match = library.get(song.match_song_id ?? '')
              return (
                <tr key={song.source} className="border-b border-line align-top [content-visibility:auto]">
                  <td className="py-2 pl-6"><input type="checkbox" aria-label={song.title || song.source} checked={chosen.has(song.source)} onChange={() => toggle(song.source)} className="mt-0.5 size-4 accent-lit" /></td>
                  <td className="py-2 pr-4">
                    <span className="block truncate font-medium" title={song.source}>{song.title || song.source}</span>
                    <span className="block truncate text-sm text-ink-soft">{[song.artist, song.album].filter(Boolean).join(', ') || 'No artist or album'}</span>
                  </td>
                  <td className="py-2 pr-4">
                    {view === 'add' ? (
                      <>
                        <span className="block truncate" title={song.target}>{song.target}</span>
                        <span className="block text-sm text-ink-soft">{[song.genre || 'No genre', song.convert && 'converted to MP3'].filter(Boolean).join(', ')}</span>
                      </>
                    ) : (
                      <>
                        <span className={`block ${view === 'problem' ? 'text-hold' : ''}`}>{song.reason}</span>
                        {match && <span className="block truncate text-sm text-ink-soft" title={match.path}>{match.path}</span>}
                      </>
                    )}
                  </td>
                  <td className="py-2 text-right">
                    <span className="block">{song.duration_ms > 0 && length(song.duration_ms)}</span>
                    <span className="block text-sm text-ink-soft">{song.bitrate_kbps > 0 && `${song.bitrate_kbps} kbps `}{song.format.toUpperCase()}</span>
                    {match && <span className="block text-sm text-ink-soft">Yours: {length(match.duration_ms)}, {match.bitrate_kbps} kbps</span>}
                  </td>
                  <td className="py-1.5 pr-4 text-right">{match && <button type="button" onClick={() => player.play(match)} aria-label={`Play your copy of ${match.title}`} className="rounded-md px-2 py-1 text-lit hover:underline">Play</button>}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <footer className="flex min-h-16 items-center gap-3 border-t border-line bg-face-alt px-6 py-3">
        <p role={error ? 'alert' : undefined} className={`mr-auto max-w-[58ch] ${error ? 'text-hold' : 'text-ink-soft'}`}>
          {error?.message ?? { add: 'Originals move to _Originals in the same folder. You can undo this later.', have: 'Setting a song aside moves it to _Duplicates, out of the way.', problem: 'Fix the tags or download these again. Setting them aside moves them to _Problems.' }[view]}
        </p>
        {view !== 'add' && <Button quiet disabled={!sources.length || setAside.isPending} onClick={() => setAside.mutate(sources)}>Set {songCount(sources.length)} aside</Button>}
        {view !== 'problem' && (
          <Button disabled={!sources.length || add.isPending} onClick={() => add.mutate(sources, { onSuccess: ({ batch_id }) => go('changes', batch_id) })}>
            {view === 'have' ? `Add ${songCount(sources.length)} anyway` : `Review ${songCount(sources.length)}`}
          </Button>
        )}
      </footer>
    </>
  )
}
