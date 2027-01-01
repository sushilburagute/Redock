import { useState } from 'react'
import { Button } from '../../components/ui/button'
import { Dialog, DialogActions } from '../../components/ui/dialog'
import { Input } from '../../components/ui/input'

export function NameDialog({ title, action, start = '', error, onClose, onSave }: {
  title: string
  action: string
  start?: string
  error: Error | null
  onClose: () => void
  onSave: (name: string) => void
}) {
  const [name, setName] = useState(start)
  return (
    <Dialog title={title} onClose={onClose}>
      <form className="mt-4" onSubmit={(event) => { event.preventDefault(); onSave(name) }}>
        <label className="block">
          <span className="type-meta text-fg-tertiary">Name</span>
          {/* eslint-disable-next-line jsx-a11y/no-autofocus -- the dialog exists to ask for this */}
          <Input autoFocus value={name} maxLength={200} onChange={(event) => setName(event.target.value)} className="mt-1 w-full" />
        </label>
        {error && <p role="alert" className="mt-3 text-danger">{error.message}</p>}
        <DialogActions>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={!name.trim() || name.trim() === start}>{action}</Button>
        </DialogActions>
      </form>
    </Dialog>
  )
}
