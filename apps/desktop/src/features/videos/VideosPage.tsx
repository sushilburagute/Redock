import { ArrowClockwise, CheckCircle, FilmStrip, FolderOpen, HardDrives, PencilSimple } from '@phosphor-icons/react'
import { useState } from 'react'
import type { Video, VideoList } from '../../api/client'
import { lost, useActions, useStatus, useVideoActions, useVideos } from '../../api/queries'
import { FolderPicker } from '../../components/FolderPicker'
import { JobProgress } from '../../components/JobProgress'
import { ActionBar, Empty, Failed, Loading, Page } from '../../components/Page'
import { Table, TableHead } from '../../components/Table'
import { Tabs } from '../../components/Tabs'
import { Button } from '../../components/ui/button'
import { Checkbox } from '../../components/ui/check'
import { Dialog, DialogActions } from '../../components/ui/dialog'
import { Select } from '../../components/ui/select'
import { cn } from '../../lib/cn'
import { gigabytes, length, videos as videoCount } from '../../lib/format'
import { review } from '../../lib/review'
import { EditVideo } from './EditVideo'
import { KINDS, subtitleOf } from './names'
import { system } from '../../lib/system'

type View = 'send' | 'there' | 'problem'
type Quality = 'screen' | 'tv'
const QUALITY = 'video-quality'
const VIEWS: Record<View, string> = { send: 'Not on the iPod', there: 'On the iPod', problem: 'Problems' }
const QUALITIES = [['screen', 'iPod screen, smaller'], ['tv', 'TV quality, larger']] as const

const viewOf = (video: Video): View => (video.problem ? 'problem' : video.on_ipod ? 'there' : 'send')

/** Videos stay in their own folders. The iPod gets a copy it can play. */
export function VideosPage() {
  const found = useVideos()
  const job = useStatus().data?.jobs.find((one) => one.kind === 'videos')
  const { check, addFolder } = useVideoActions()
  const { cancel } = useActions()
  const [picked, setPicked] = useState<View | null>(null)
  const [choosing, setChoosing] = useState(false)
  if (lost(found).length) return <Page title="Videos"><Failed title="Your videos couldn’t be listed" of={[found]} /></Page>
  if (!found.data) return <Page title="Videos"><Loading>Looking up your videos</Loading></Page>
  const { folders, videos, last_result: last } = found.data
  const groups: Record<View, Video[]> = { send: [], there: [], problem: [] }
  for (const video of videos) groups[viewOf(video)].push(video)
  const views = (['send', 'there', 'problem'] as const).filter((view) => groups[view].length)
  const view = picked && groups[picked].length ? picked : views[0]
  const failed = last?.status === 'failed'
  const away = folders.every((folder) => !folder.online)

  return (
    <Page
      title="Videos"
      intro={folders.length ? `Your files stay as they are. Redock makes a copy the iPod can play, and deletes that copy from this ${system.computer} once it’s sent.` : undefined}
      actions={folders.length > 0 && !job && (
        <>
          <Button variant="ghost" onClick={() => setChoosing(true)}><FolderOpen size={14} />Folders</Button>
          {view && <Button variant="secondary" onClick={() => check.mutate()}>Check again</Button>}
        </>
      )}
    >
      {choosing && <Folders folders={folders} onClose={() => setChoosing(false)} />}
      {job ? (
        <div className="flex max-w-xl px-4 py-4"><JobProgress job={job} idle="Looking for videos" onStop={() => cancel.mutate(job.id)} /></div>
      ) : !folders.length ? (
        <Empty
          icon={FilmStrip}
          title="Put videos on your iPod"
          action={<FolderPicker label="Choose a folder" name="Video folder" busy={addFolder.isPending} error={addFolder.error} onChoose={(path) => addFolder.mutate(path)} />}
        >
          Choose a folder with films, TV shows or music videos. Redock only reads it.
        </Empty>
      ) : !view ? (
        <Empty {...(failed ? { tone: 'wrong' } : { icon: away ? HardDrives : FilmStrip })} title={failed ? 'The check stopped' : away ? 'These folders aren’t there' : 'No videos here yet'} action={<Button variant="secondary" onClick={() => check.mutate()}><ArrowClockwise size={14} />{failed ? 'Try again' : 'Check again'}</Button>}>
          {failed ? last.message : away ? 'Connect the drive they’re on, then check again.' : 'Add some to your folder, then check again.'}
        </Empty>
      ) : (
        <Tabs<View> label="Videos" value={view} onChange={setPicked} tabs={views.map((id) => ({ id, label: VIEWS[id], count: groups[id].length }))}>
          <List key={view} view={view} videos={groups[view]} />
        </Tabs>
      )}
    </Page>
  )
}

function List({ view, videos }: { view: View; videos: Video[] }) {
  const { send } = useVideoActions()
  const [quality, setQuality] = useState<Quality>(() => (localStorage.getItem(QUALITY) === 'tv' ? 'tv' : 'screen'))
  const [chosen, setChosen] = useState<ReadonlySet<number>>(new Set())
  const [editing, setEditing] = useState<Video | null>(null)
  const sending = view === 'send'
  const ticked = videos.filter((video) => chosen.has(video.id))
  const size = (video: Video) => (quality === 'tv' ? video.size_tv : video.size_screen)
  const toggle = (id: number) => {
    const next = new Set(chosen)
    if (!next.delete(id)) next.add(id)
    setChosen(next)
  }
  return (
    <>
      {editing && <EditVideo video={editing} onClose={() => setEditing(null)} />}
      <div className="scroll-area min-h-0 flex-1">
        <Table>
          <TableHead>
            <tr>
              <th className="w-10">{sending && <Checkbox aria-label="Every video" checked={ticked.length === videos.length} some={ticked.length > 0 && ticked.length < videos.length} onChange={(event) => setChosen(new Set(event.target.checked ? videos.map((video) => video.id) : []))} />}</th>
              <th className="w-[36%]">Video</th>
              <th className="w-28">Kind</th>
              <th>{view === 'problem' ? 'What’s wrong' : 'For the iPod'}</th>
              <th className="w-32 text-right">Length and size</th>
              <th className="w-14" />
            </tr>
          </TableHead>
          <tbody>
            {videos.map((video) => (
              <tr key={video.id} className="border-b border-line-subtle align-top [content-visibility:auto]">
                <td>
                  {sending && <Checkbox aria-label={video.title} checked={chosen.has(video.id)} onChange={() => toggle(video.id)} className="mt-0.5" />}
                  {view === 'there' && <CheckCircle weight="fill" role="img" aria-label="On the iPod" className="mt-px text-success" />}
                </td>
                <td>
                  <span className="block truncate type-ui text-fg" title={video.path}>{video.title}</span>
                  <span className="block truncate type-meta text-fg-tertiary">{subtitleOf(video)}</span>
                </td>
                <td>{KINDS[video.kind]}</td>
                <td>{video.problem ? <span className="text-warning">{video.problem}</span> : <Plan video={video} />}</td>
                <td className="text-right">
                  <span className="block">{video.duration_ms > 0 && length(video.duration_ms)}</span>
                  <span className="block type-meta text-fg-tertiary">{size(video) > 0 && `${video.ready ? '' : 'about '}${gigabytes(size(video))}`}</span>
                </td>
                <td className="text-right">{sending && <Button variant="ghost" size="icon" title="Edit details" aria-label={`Edit details of ${video.title}`} onClick={() => setEditing(video)}><PencilSimple /></Button>}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      </div>
      {sending && (
        <ActionBar>
          <p role={send.error ? 'alert' : 'status'} className={cn('mr-auto max-w-[52ch] type-body', send.error && 'text-danger')}>
            {send.error?.message ?? (ticked.length ? `${ticked.every((video) => video.ready) ? '' : 'About '}${gigabytes(ticked.reduce((sum, video) => sum + size(video), 0))} on the iPod. Converting a film can take a while.` : 'Tick the videos you want on your iPod.')}
          </p>
          <Select<Quality> label="Quality" value={quality} options={QUALITIES} onChange={(next) => { setQuality(next); localStorage.setItem(QUALITY, next) }} className="w-48" />
          <Button disabled={!ticked.length || send.isPending} onClick={() => send.mutate({ ids: ticked.map((video) => video.id), quality }, { onSuccess: ({ batch_id }) => review(batch_id) })}>Review {videoCount(ticked.length)}</Button>
        </ActionBar>
      )}
    </>
  )
}

function Plan({ video }: { video: Video }) {
  const notes = [
    `${video.width} × ${video.height}`,
    video.ready_copy !== null && 'a ready copy is listed too',
    video.loses_subtitles && 'subtitles are left out',
    video.audio_tracks > 1 && 'only the main sound track is kept',
  ].filter(Boolean)
  return (
    <>
      <span className="block">{video.ready ? 'Ready as it is' : 'Will be converted'}</span>
      <span className="block type-meta text-fg-tertiary">{notes.join(', ')}</span>
    </>
  )
}

function Folders({ folders, onClose }: { folders: VideoList['folders']; onClose: () => void }) {
  const { addFolder, removeFolder } = useVideoActions()
  return (
    <Dialog title="Video folders" onClose={onClose}>
      <ul className="my-3">
        {folders.map(({ path, online }) => (
          <li key={path} className="flex items-center gap-3 border-t border-line-subtle py-2 first:border-0">
            <span className="min-w-0 flex-1 break-all text-fg select-text">{path}{!online && <span className="block type-meta text-warning">Not connected</span>}</span>
            <Button variant="secondary" size="sm" aria-label={`Stop using ${path}`} disabled={removeFolder.isPending} onClick={() => removeFolder.mutate(path)}>Stop using</Button>
          </li>
        ))}
      </ul>
      <FolderPicker quiet label="Add a folder" name="Video folder" busy={addFolder.isPending} error={addFolder.error ?? removeFolder.error} onChoose={(path) => addFolder.mutate(path, { onSuccess: onClose })} />
      <DialogActions><Button onClick={onClose}>Done</Button></DialogActions>
    </Dialog>
  )
}
