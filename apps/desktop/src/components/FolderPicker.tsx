import { useState } from 'react'
import { useActions } from '../api/queries'
import { Button } from './Button'

const inApp = '__TAURI_INTERNALS__' in window

/** Uses the Windows folder picker in the app, and a text box in a browser. */
export function FolderPicker({ label, current }: { label: string; current?: string }) {
  const { chooseLibrary } = useActions()
  const [typed, setTyped] = useState(current ?? '')

  const browse = async () => {
    const { open } = await import('@tauri-apps/plugin-dialog')
    const folder = await open({ directory: true, title: 'Choose your music folder', defaultPath: current })
    if (folder) chooseLibrary.mutate(folder)
  }

  return (
    <div className="flex flex-col items-start gap-3">
      {inApp ? (
        <Button onClick={() => void browse()} disabled={chooseLibrary.isPending}>{label}</Button>
      ) : (
        <form className="flex gap-2" onSubmit={(event) => { event.preventDefault(); chooseLibrary.mutate(typed) }}>
          <input aria-label="Music folder" value={typed} onChange={(event) => setTyped(event.target.value)} className="w-96 rounded-md border border-edge bg-face px-3 py-1.5 select-text" />
          <Button type="submit" disabled={!typed || chooseLibrary.isPending}>{label}</Button>
        </form>
      )}
      {chooseLibrary.error && <p role="alert" className="text-hold">{chooseLibrary.error.message}</p>}
    </div>
  )
}
