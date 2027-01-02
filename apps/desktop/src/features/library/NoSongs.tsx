import { ArrowsClockwise, HardDrives, MusicNotes, VinylRecord } from '@phosphor-icons/react'
import { useActions, useStatus } from '../../api/queries'
import { Empty, Loading } from '../../components/Page'
import { Button } from '../../components/ui/button'

/** Why there is nothing in the library to show, and what to do about it. */
export function NoSongs({ of }: { of: 'songs' | 'albums' }) {
  const status = useStatus().data
  const { scan } = useActions()
  if (status?.jobs.some((job) => job.kind === 'scan')) return <Loading>Reading your music folder</Loading>
  if (status?.library && !status.library.online) {
    return <Empty icon={HardDrives} title="Your music drive isn’t connected">Connect the drive that has {status.library.path}. Your {of} appear here on their own.</Empty>
  }
  if (status?.last_scan_problem) {
    return <Empty tone="wrong" title="Your music folder couldn’t be read" action={<Button onClick={() => scan.mutate()}><ArrowsClockwise size={14} />Scan again</Button>}>{status.last_scan_problem}</Empty>
  }
  return (
    <Empty
      icon={of === 'songs' ? MusicNotes : VinylRecord}
      title={of === 'songs' ? 'No songs in this folder yet' : 'No albums yet'}
      action={<Button onClick={() => scan.mutate()}><ArrowsClockwise size={14} />Scan again</Button>}
    >
      Redock looks for MP3, M4A and FLAC files. Add some to your music folder, then scan it again.
    </Empty>
  )
}
