import { useState } from 'react'
import { Button } from './ui/button'
import { Input } from './ui/input'

const inApp = '__TAURI_INTERNALS__' in window

/** Uses the system's folder picker in the app, and a text box in a browser. */
export function FolderPicker({ label, name, current, busy, error, quiet = false, onChoose }: {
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
    <div className="flex flex-col items-start gap-2">
      {inApp ? (
        <Button variant={quiet ? 'secondary' : 'primary'} onClick={() => void browse()} disabled={busy}>{label}</Button>
      ) : (
        <form className="flex max-w-full gap-2" onSubmit={(event) => { event.preventDefault(); onChoose(typed) }}>
          <Input aria-label={name} value={typed} onChange={(event) => setTyped(event.target.value)} className="w-96 min-w-0 shrink" />
          <Button variant={quiet ? 'secondary' : 'primary'} type="submit" disabled={!typed || busy}>{label}</Button>
        </form>
      )}
      {error && <p role="alert" className="type-body text-danger">{error.message}</p>}
    </div>
  )
}
