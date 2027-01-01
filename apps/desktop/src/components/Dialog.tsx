import { useEffect, useRef, type ReactNode } from 'react'

/** The browser's own dialog, which keeps focus inside and closes with Escape. */
export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const element = dialog.current
    element?.showModal()
    return () => element?.close()
  }, [])
  return (
    <dialog
      ref={dialog}
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      className="m-auto max-h-[92vh] w-[40rem] max-w-[calc(100vw-2rem)] overflow-auto rounded-xl bg-face p-6 text-ink shadow-2xl backdrop:bg-black/45"
    >
      <h2 className="wide text-xl font-semibold">{title}</h2>
      {children}
    </dialog>
  )
}
