import { MusicNotes } from '@phosphor-icons/react'
import { useActions } from '../../api/queries'
import { FolderPicker } from '../../components/FolderPicker'
import { Pane } from '../../components/Page'
import { Signature } from '../../components/Signature'
import { Button } from '../../components/ui/button'
import { replayIntro } from '../../lib/intro'

/** One decision, and a promise about it. */
export function SetupPage() {
  const { chooseLibrary } = useActions()
  return (
    <Pane>
      <div className="m-auto max-w-[35rem] p-6">
        <MusicNotes weight="light" size={32} className="text-fg-quaternary" />
        <h1 className="mt-4 type-title text-fg">Where do you keep your music?</h1>
        <p className="mt-1.5 mb-5 type-body text-pretty">
          Choose the folder that holds your own copy of every song, on any drive. Redock reads it and compares it with your iPod. It changes nothing without your approval.
        </p>
        <FolderPicker label="Choose music folder" name="Music folder" busy={chooseLibrary.isPending} error={chooseLibrary.error} onChoose={(path) => chooseLibrary.mutate(path)} />
      </div>
      <footer className="flex h-[58px] shrink-0 items-center justify-between border-t border-line-subtle px-4">
        <Signature />
        <Button variant="ghost" onClick={replayIntro}>See the introduction</Button>
      </footer>
    </Pane>
  )
}
