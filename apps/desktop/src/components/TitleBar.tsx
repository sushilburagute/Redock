import { CopySimple, Minus, SidebarSimple, Square, X } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { cn } from '../lib/cn'
import { system } from '../lib/system'
import { PlayerBar } from './Player'
import { Button } from './ui/button'
import { Tooltip } from './ui/tooltip'

const inApp = '__TAURI_INTERNALS__' in window

/** Replaces the title bar. On a Mac the system's own buttons sit over its left end. Everything that isn't a button moves the window. */
export function TitleBar({ sidebar }: { sidebar?: { open: boolean; toggle: () => void } }) {
  const name = sidebar?.open ? 'Collapse sidebar' : 'Expand sidebar'
  return (
    <header className={cn('grid h-11 shrink-0 grid-cols-[minmax(9.5rem,1fr)_minmax(0,46rem)_minmax(8.5rem,1fr)] items-center', system.mac && 'grid-cols-[minmax(13rem,1fr)_minmax(0,46rem)_minmax(3rem,1fr)] pl-[72px]')}>
      <div className="flex h-full items-center">
      {sidebar && (
        <Tooltip text={name} keys={system.key('B')}>
          <Button variant="ghost" size="icon" aria-label={name} aria-expanded={sidebar.open} onClick={sidebar.toggle} className="ml-3">
            <SidebarSimple />
          </Button>
        </Tooltip>
      )}
      <span data-tauri-drag-region className="flex h-full flex-1 items-center px-2 type-ui text-fg-tertiary">
        Redock<span className="pointer-events-none ml-2 type-mono text-[11px] whitespace-nowrap max-[1120px]:hidden text-fg-quaternary">{'// sush.dev'}</span>
      </span>
      </div>
      {sidebar ? <PlayerBar /> : <span data-tauri-drag-region className="h-full" />}
      <div data-tauri-drag-region className="flex h-full justify-end">{inApp && !system.mac && <WindowControls />}</div>
    </header>
  )
}

const CONTROL = 'grid h-9 w-11 place-items-center text-fg-tertiary transition-colors ease-out -outline-offset-2'

function WindowControls() {
  const [full, setFull] = useState(false)
  useEffect(() => {
    let stop: (() => void) | undefined
    let gone = false
    void import('@tauri-apps/api/window').then(async ({ getCurrentWindow }) => {
      const current = getCurrentWindow()
      const check = async () => setFull(await current.isMaximized())
      await check()
      const unlisten = await current.onResized(() => void check())
      if (gone) unlisten()
      else stop = unlisten
    })
    return () => {
      gone = true
      stop?.()
    }
  }, [])
  const act = (action: 'minimize' | 'toggleMaximize' | 'close') => () =>
    void import('@tauri-apps/api/window').then(({ getCurrentWindow }) => getCurrentWindow()[action]())
  return (
    <div className="flex self-start">
      <button type="button" aria-label="Minimize" onClick={act('minimize')} className={`${CONTROL} hover:bg-surface-3 hover:text-fg`}><Minus size={14} /></button>
      <button type="button" aria-label={full ? 'Restore' : 'Maximize'} onClick={act('toggleMaximize')} className={`${CONTROL} hover:bg-surface-3 hover:text-fg`}>
        {full ? <CopySimple size={14} /> : <Square size={14} />}
      </button>
      <button type="button" aria-label="Close" onClick={act('close')} className={`${CONTROL} hover:bg-window-close hover:text-white`}><X size={14} /></button>
    </div>
  )
}
