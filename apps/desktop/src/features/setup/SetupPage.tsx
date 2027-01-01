import { useActions } from '../../api/queries'
import { FolderPicker } from '../../components/FolderPicker'

/** The first thing anyone sees: one decision, and a promise about it. */
export function SetupPage() {
  const { chooseLibrary } = useActions()
  return (
    <main className="mx-3 flex min-h-0 flex-1 flex-col justify-center overflow-hidden rounded-lg bg-face px-[10%]">
      <h1 className="wide max-w-[16ch] text-[3.25rem] leading-[1.02] font-semibold tracking-tight">Where do you keep your music?</h1>
      <p className="mt-5 mb-7 max-w-[54ch] text-lg text-ink-soft">
        Choose the folder that holds your own copy of every song, on any drive. Redock reads it and compares it with your iPod. It changes nothing without your approval.
      </p>
      <FolderPicker label="Choose music folder" name="Music folder" busy={chooseLibrary.isPending} error={chooseLibrary.error} onChoose={(path) => chooseLibrary.mutate(path)} />
    </main>
  )
}
