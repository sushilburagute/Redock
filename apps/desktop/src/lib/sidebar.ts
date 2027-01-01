import { useCallback, useEffect, useState } from 'react'

const KEY = 'sidebar'

/** Whether the sidebar shows its labels. Ctrl+B switches it, and the choice is kept. */
export function useSidebar() {
  const [open, setOpen] = useState(() => localStorage.getItem(KEY) !== 'collapsed')
  useEffect(() => localStorage.setItem(KEY, open ? 'open' : 'collapsed'), [open])
  const toggle = useCallback(() => setOpen((now) => !now), [])
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === 'b') {
        event.preventDefault()
        toggle()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [toggle])
  return { open, toggle }
}
