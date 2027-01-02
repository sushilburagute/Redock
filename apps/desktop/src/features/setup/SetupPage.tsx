import { MusicNotes } from '@phosphor-icons/react'
import { useActions } from '../../api/queries'
import { FolderPicker } from '../../components/FolderPicker'
import { Empty, Pane } from '../../components/Page'
import { Signature } from '../../components/Signature'
import { Button } from '../../components/ui/button'
import { replayIntro } from '../../lib/intro'

/** One decision, and a promise about it. */
export function SetupPage() {
  const { chooseLibrary } = useActions()
  return (
    <Pane>
      <Empty
        heading="h1"
        icon={MusicNotes}
        title="Where do you keep your music?"
        action={<FolderPicker label="Choose music folder" name="Music folder" busy={chooseLibrary.isPending} error={chooseLibrary.error} onChoose={(path) => chooseLibrary.mutate(path)} />}
      >
        Choose the folder that holds your own copy of every song, on any drive. Redock reads it and compares it with your iPod. It changes nothing without your approval.
      </Empty>
      <footer className="flex h-[58px] shrink-0 items-center justify-between border-t border-line-subtle px-4">
        <Signature />
        <Button variant="ghost" onClick={replayIntro}>See the introduction</Button>
      </footer>
    </Pane>
  )
}
