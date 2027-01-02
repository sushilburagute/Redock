import { useEffect, useRef } from 'react'

/** A page from docs/, with its copy buttons working. */
export function Prose({ html, className = '' }: { html: string; className?: string }) {
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const element = box.current
    const copy = async (event: MouseEvent) => {
      const button = event.target instanceof Element && event.target.closest<HTMLButtonElement>('[data-copy]')
      if (!button) return
      const text = button.parentElement?.querySelector('code')?.textContent ?? ''
      button.textContent = await navigator.clipboard.writeText(text).then(() => 'Copied', () => 'Select it to copy')
      setTimeout(() => { button.textContent = 'Copy' }, 2000)
    }
    element?.addEventListener('click', copy)
    return () => element?.removeEventListener('click', copy)
  }, [])
  return <div ref={box} className={`prose ${className}`} dangerouslySetInnerHTML={{ __html: html }} />
}
