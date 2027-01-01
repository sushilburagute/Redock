import { useState } from 'react'
import { Button } from './Button'

const inApp = '__TAURI_INTERNALS__' in window

/** Uses the Windows folder picker in the app, and a text box in a browser. */
export function FolderPicker({ label, name, current, busy, error, quiet, onChoose }: {
  label: string
  /** What the folder is for, such as "Music folder". */
  name: string
  current?: string
  busy: boolean
  error: Error | null
  quiet?: boolean
  onChoose: (path: string) => void
}) {
  const [typed, setTyped] = useState(current ?? '')

  const browse = async () => {
    const { open } = await import('@tauri-apps/plugin-dialog')
    const folder = await open({ directory: true, title: name, defaultPath: current })
    if (folder) onChoose(folder)
  }

  return (
    <div className="flex flex-col items-start gap-3">
      {inApp ? (
        <Button quiet={quiet} onClick={() => void browse()} disabled={busy}>{label}</Button>
      ) : (
        <form className="flex gap-2" onSubmit={(event) => { event.preventDefault(); onChoose(typed) }}>
          <input aria-label={name} value={typed} onChange={(event) => setTyped(event.target.value)} className="w-96 rounded-md border border-edge bg-face px-3 py-1.5 select-text" />
          <Button quiet={quiet} type="submit" disabled={!typed || busy}>{label}</Button>
        </form>
      )}
      {error && <p role="alert" className="text-hold">{error.message}</p>}
    </div>
  )
}
