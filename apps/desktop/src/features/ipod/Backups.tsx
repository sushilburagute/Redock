import { Archive } from '@phosphor-icons/react'
import { useState } from 'react'
import type { Backup } from '../../api/client'
import { lost, useActions, useBackupActions, useBackups, useStatus } from '../../api/queries'
import { Button } from '../../components/ui/button'
import { Dialog, DialogActions } from '../../components/ui/dialog'
import { FolderPicker } from '../../components/FolderPicker'
import { JobProgress } from '../../components/JobProgress'
import { Empty, Failed, Loading } from '../../components/Page'
import { Table, TableHead } from '../../components/Table'
import { cn } from '../../lib/cn'
import { gigabytes, number, songs as songCount } from '../../lib/format'
import { system } from '../../lib/system'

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

  if (lost(backups).length) return <Failed small title="Your backups couldn’t be listed" of={[backups]} />
  if (!backups.data) return <Loading>Looking for backups</Loading>
  const { folder, online, last_result: result } = backups.data
  const problem = backUp.error ?? restore.error
  const picker = (label: string, quiet: boolean) => (
    <FolderPicker label={label} name="Backup folder" quiet={quiet} current={folder ?? undefined} busy={chooseFolder.isPending} error={chooseFolder.error} onChoose={(path) => chooseFolder.mutate(path)} />
  )

  if (!folder) {
    return (
      <Empty small icon={Archive} title="Choose where to keep backups" action={picker('Choose backup folder', false)}>
        A backup holds everything on the iPod: songs, videos, playlists, plays and ratings. Pick a folder on a drive with as much free space as the iPod uses, outside your music library.
      </Empty>
    )
  }
  return (
    <div className="scroll-area min-h-0 flex-1 py-4">
      <div className="flex flex-wrap items-start gap-2 px-4">
        <Button disabled={!connected || !online || Boolean(job) || backUp.isPending} onClick={() => backUp.mutate()}>Back up now</Button>
        {picker('Change folder', true)}
      </div>
      <p className={cn('mt-3 px-4 type-body select-text', !online && 'text-warning')}>
        {online ? `Kept in ${folder}. Only new and changed files are copied each time.` : `${folder} isn’t there. Connect its drive, or choose another folder.`}
      </p>
      {job ? (
        <div className="mt-4 flex max-w-xl px-4">
          <JobProgress job={job} onStop={() => cancel.mutate(job.id)} />
        </div>
      ) : problem ? (
        <p role="alert" className="mt-4 px-4 type-body text-danger">{problem.message}</p>
      ) : result && (
        <p role="status" className={cn('mt-4 px-4 type-body', result.status === 'failed' && 'text-danger')}>{result.message}</p>
      )}

      {backups.data.backups.length > 0 && (
        <Table className="mt-5">
          <TableHead>
            <tr><th>Made</th><th>iPod</th><th className="text-right">Songs and videos</th><th className="text-right">Size</th><th /></tr>
          </TableHead>
          <tbody>
            {backups.data.backups.map((backup) => (
              <tr key={backup.id} className="border-b border-line-subtle">
                <td className="text-fg">
                  {when(backup)}
                  {backup.before_restore && <span className="block type-meta text-fg-tertiary">Made before a restore</span>}
                </td>
                <td>{backup.device_name}</td>
                <td className="text-right">{number(backup.songs)}</td>
                <td className="text-right">{gigabytes(backup.size_bytes)}</td>
                <td className="text-right">
                  {!backup.complete ? <span className="text-warning">Damaged</span> : connected && !backup.this_ipod ? <span className="text-fg-tertiary">Another iPod</span> : (
                    <Button variant="secondary" size="sm" disabled={!connected || Boolean(job)} aria-label={`Restore the backup from ${when(backup)}`} onClick={() => setRestoring(backup)}>Restore</Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
      {restoring && (
        <Dialog title="Restore this backup?" onClose={() => setRestoring(null)}>
          <p className="mt-3">
            The iPod goes back to how it was on {when(restoring)}, with {songCount(restoring.songs)}. Anything added to it since is removed, and newer plays and ratings are lost. Your library on this {system.computer} isn’t touched.
          </p>
          <p className="mt-3">Redock backs up the iPod as it is now first. Keep it connected until this finishes.</p>
          <DialogActions>
            <Button variant="secondary" onClick={() => setRestoring(null)}>Cancel</Button>
            <Button variant="danger" onClick={() => { restore.mutate(restoring.id); setRestoring(null) }}>Restore the iPod</Button>
          </DialogActions>
        </Dialog>
      )}
    </div>
  )
}
