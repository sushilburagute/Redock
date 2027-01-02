import { Desktop, Moon, Sun, type Icon } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import { Button } from '../../components/ui/button'
import { Checkbox } from '../../components/ui/check'
import { cn } from '../../lib/cn'
import { ACCENTS, THEMES, type Mode, type Theme } from '../../lib/looks'
import { go } from '../../lib/route'
import { spreadNext } from '../../lib/spread'
import { system } from '../../lib/system'
import { setLook, useLook, useSide } from '../../lib/theme'

const MODES: { id: Mode; label: string; icon: Icon }[] = [
  { id: 'match', label: `Match ${system.name}`, icon: Desktop },
  { id: 'dark', label: 'Dark', icon: Moon },
  { id: 'light', label: 'Light', icon: Sun },
]
const FOCUS = 'has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-brand'

export function Appearance() {
  const { mode, theme, accent, covers, spread } = useLook()
  const side = useSide()
  const own = theme === 'redock' ? undefined : theme
  return (
    <div className="space-y-6">
      <Choices title="Light or dark">
        <div className="flex flex-wrap gap-2">
          {MODES.map(({ id, label, icon: Icon }) => (
            <label key={id} className={cn('group flex h-[30px] items-center gap-1.5 rounded-md border px-2.5 type-ui transition-colors ease-out', FOCUS, mode === id ? 'border-brand-border bg-brand-muted text-fg' : 'border-line bg-fill hover:border-line-strong hover:bg-fill-hover hover:text-fg')}>
              <input type="radio" name="mode" value={id} checked={mode === id} onChange={() => setLook({ mode: id })} className="sr-only" />
              <Icon weight={mode === id ? 'fill' : 'regular'} className={mode === id ? '' : 'text-fg-tertiary group-hover:text-fg'} />
              {label}
            </label>
          ))}
        </div>
      </Choices>
      <Choices title="Theme" note="Each has a dark and a light side.">
        <div className="grid max-w-[40rem] grid-cols-[repeat(auto-fill,minmax(11rem,1fr))] gap-3">
          {THEMES.map(([id, label]) => (
            <label key={id} className={cn('rounded-lg border p-1.5 transition-colors ease-out', FOCUS, theme === id ? 'border-brand bg-brand-muted' : 'border-line hover:border-line-strong')}>
              <input type="radio" name="theme" value={id} checked={theme === id} onChange={() => setLook({ theme: id })} className="sr-only" />
              <Preview side={side} theme={id} />
              <span className={cn('block px-1 pt-1.5 type-ui', theme === id && 'text-fg')}>{label}</span>
            </label>
          ))}
        </div>
      </Choices>
      <Choices title="Accent color" note="For buttons, selected rows and links.">
        <div className="flex flex-wrap gap-2">
          {ACCENTS.map(([id, label]) => (
            <label key={id} className={cn('flex h-[30px] items-center gap-2 rounded-md border px-2.5 type-ui transition-colors ease-out', FOCUS, accent === id ? 'border-brand-border bg-brand-muted text-fg' : 'border-line bg-fill hover:border-line-strong hover:bg-fill-hover hover:text-fg')}>
              <input type="radio" name="accent" value={id} checked={accent === id} onChange={() => setLook({ accent: id })} className="sr-only" />
              <span aria-hidden data-theme={own} data-accent={id === 'theme' ? undefined : id} className={cn(side, 'size-3.5 rounded-full bg-brand')} />
              {label}
            </label>
          ))}
        </div>
      </Choices>
      <Choices title="Album covers">
        <label htmlFor="cover-colors" className="flex w-fit items-start gap-2 type-ui text-fg">
          <Checkbox id="cover-colors" checked={covers} onChange={(event) => setLook({ covers: event.target.checked })} className="mt-px" />
          <span>Use colors from album covers<span className="block type-meta text-fg-tertiary">In the player, in Cover Flow and at the top of an album</span></span>
        </label>
        <div className="mt-3 flex items-start gap-4">
          <label htmlFor="cover-spread" className="flex w-fit items-start gap-2 type-ui text-fg">
            <Checkbox id="cover-spread" checked={spread} onChange={(event) => setLook({ spread: event.target.checked })} className="mt-px" />
            <span>Spread the covers out when your music is ready<span className="block type-meta text-fg-tertiary">In Cover Flow, once for each new music folder</span></span>
          </label>
          <Button variant="secondary" size="sm" disabled={!spread} onClick={() => { spreadNext(); go('coverflow') }}>Show me</Button>
        </div>
      </Choices>
    </div>
  )
}

function Choices({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <fieldset>
      <legend className="type-section text-fg">{title}</legend>
      {note && <p className="mt-0.5 type-body text-fg-tertiary">{note}</p>}
      <div className="mt-2.5">{children}</div>
    </fieldset>
  )
}

/** A tiny Redock in the theme's own colours. */
function Preview({ side, theme }: { side: 'dark' | 'light'; theme: Theme }) {
  return (
    <span aria-hidden data-theme={theme === 'redock' ? undefined : theme} className={cn(side, 'flex h-[84px] gap-1 overflow-hidden rounded-[5px] border border-line bg-canvas p-1')}>
      <span className="w-9 shrink-0 space-y-1.5 p-1">
        <span className="block h-1 w-full rounded-full bg-fg-secondary" />
        <span className="block h-1 w-4/5 rounded-full bg-fg-quaternary" />
        <span className="block h-1 w-full rounded-full bg-fg-quaternary" />
      </span>
      <span className="flex flex-1 flex-col gap-1.5 rounded-[3px] border border-line-subtle bg-surface-1 p-1.5">
        <span className="block h-1.5 w-2/5 rounded-full bg-fg" />
        <span className="block h-3 rounded-[2px] bg-brand-muted" />
        <span className="block h-1 w-4/5 rounded-full bg-fg-tertiary" />
        <span className="mt-auto flex items-center gap-1">
          <span className="h-2.5 w-7 rounded-[2px] bg-brand" />
          <span className="ml-auto size-1.5 rounded-full bg-success" />
          <span className="size-1.5 rounded-full bg-warning" />
          <span className="size-1.5 rounded-full bg-danger" />
        </span>
      </span>
    </span>
  )
}
