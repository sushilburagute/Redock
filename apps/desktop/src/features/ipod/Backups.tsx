import { useState } from 'react'
import type { Backup } from '../../api/client'
import { useActions, useBackupActions, useBackups, useStatus } from '../../api/queries'
import { Button } from '../../components/Button'
import { Dialog } from '../../components/Dialog'
import { FolderPicker } from '../../components/FolderPicker'
import { Empty, Loading } from '../../components/Page'
import { gigabytes, number, songs as songCount } from '../../lib/format'

const when = (backup: Backup) =>
  backup.created ? new Date(backup.created * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : 'Unknown date'

export function Backups() {
  const backups = useBackups()
  const status = useStatus().data
  const { chooseFolder, backUp, restore } = useBackupActions()
  const { cancel } = useActions()
  const [restoring, setRestoring] = useState<Backup | null>(null)
  const job = status?.jobs.find((item) => item.kind === 'backup' || item.kind === 'restore')
  const connected = status?.ipod?.connected && status.ipod.supported

  if (backups.error) return <Empty title="Your backups couldn’t be listed">{backups.error.message}</Empty>
  if (!backups.data) return <Loading>Looking for backups</Loading>
  const { folder, online, last_result: result } = backups.data
  const problem = backUp.error ?? restore.error
  const picker = (label: string, quiet: boolean) => (
    <FolderPicker label={label} name="Backup folder" quiet={quiet} current={folder ?? undefined} busy={chooseFolder.isPending} error={chooseFolder.error} onChoose={(path) => chooseFolder.mutate(path)} />
  )

  if (!folder) {
    return (
      <Empty title="Choose where to keep backups" action={picker('Choose backup folder', false)}>
        A backup holds everything on the iPod: songs, videos, playlists, plays and ratings. Pick a folder on a drive with as much free space as the iPod uses, outside your music library.
      </Empty>
    )
  }
  return (
    <div className="scroll-area min-h-0 flex-1 px-6 py-5">
      <div className="flex flex-wrap items-start gap-3">
        <Button disabled={!connected || !online || Boolean(job) || backUp.isPending} onClick={() => backUp.mutate()}>Back up now</Button>
        {picker('Change folder', true)}
      </div>
      <p className={`mt-3 select-text ${online ? 'text-ink-soft' : 'text-hold'}`}>
        {online ? `Kept in ${folder}. Only new and changed files are copied each time.` : `${folder} isn’t there. Connect its drive, or choose another folder.`}
      </p>
      {job ? (
        <div className="mt-4 flex max-w-xl items-center gap-3">
          <div className="flex-1">
            <p role="status">{job.message || 'Starting'}{job.total > 0 && `, ${number(job.done)} of ${number(job.total)}`}</p>
            <progress value={job.total ? job.done : undefined} max={job.total || undefined} aria-label="Progress" className="mt-1 h-1.5 w-full accent-lit" />
          </div>
          <Button quiet onClick={() => cancel.mutate(job.id)}>Stop</Button>
        </div>
      ) : problem ? (
        <p role="alert" className="mt-4 text-hold">{problem.message}</p>
      ) : result && (
        <p role="status" className={`mt-4 ${result.status === 'failed' ? 'text-hold' : ''}`}>{result.message}</p>
      )}

      {backups.data.backups.length > 0 && (
        <table className="mt-6 w-full max-w-4xl text-left">
          <thead className="text-sm text-ink-soft [&_th]:pb-1.5">
            <tr><th className="font-normal">Made</th><th className="font-normal">iPod</th><th className="text-right font-normal">Songs and videos</th><th className="text-right font-normal">Size</th><th /></tr>
          </thead>
          <tbody>
            {backups.data.backups.map((backup) => (
              <tr key={backup.id} className="border-t border-line">
                <td className="py-2">
                  {when(backup)}
                  {backup.before_restore && <span className="block text-sm text-ink-soft">Made before a restore</span>}
                </td>
                <td>{backup.device_name}</td>
                <td className="text-right">{number(backup.songs)}</td>
                <td className="text-right">{gigabytes(backup.size_bytes)}</td>
                <td className="py-1.5 text-right">
                  {!backup.complete ? <span className="text-hold">Damaged</span> : connected && !backup.this_ipod ? <span className="text-ink-soft">Another iPod</span> : (
                    <Button quiet disabled={!connected || Boolean(job)} aria-label={`Restore the backup from ${when(backup)}`} onClick={() => setRestoring(backup)}>Restore</Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {restoring && (
        <Dialog title="Restore this backup?" onClose={() => setRestoring(null)}>
          <p className="mt-3">
            The iPod goes back to how it was on {when(restoring)}, with {songCount(restoring.songs)}. Anything added to it since is removed, and newer plays and ratings are lost. Your library on this PC isn’t touched.
          </p>
          <p className="mt-3">Redock backs up the iPod as it is now first. Keep it connected until this finishes.</p>
          <div className="mt-6 flex justify-end gap-3">
            <Button quiet onClick={() => setRestoring(null)}>Cancel</Button>
            <Button onClick={() => { restore.mutate(restoring.id); setRestoring(null) }}>Restore the iPod</Button>
          </div>
        </Dialog>
      )}
    </div>
  )
}
