import { SlidersHorizontal } from '@phosphor-icons/react'
import { Popover } from 'radix-ui'
import type { CSSProperties } from 'react'
import { cn } from '../lib/cn'
import { BANDS, FLAT, MOST, PITCHES, PRESETS, presetOf, response, withBand, type Preset } from '../lib/equalizer'
import { atOnce } from '../lib/input'
import { setEqualizer, useEqualizer } from '../lib/sound'
import { Button } from './ui/button'
import { Checkbox } from './ui/check'
import { MENU } from './ui/menu'
import { Select } from './ui/select'

const CUSTOM = 'custom'
const short = (hertz: number) => (hertz < 1000 ? String(hertz) : `${hertz / 1000}k`)
const spoken = (hertz: number) => (hertz < 1000 ? `${hertz} hertz` : `${hertz / 1000} kilohertz`)
const signed = (gain: number) => (gain > 0 ? `+${gain}` : String(gain).replace('-', '−'))

/** Opens the equalizer. Lit while it's changing the sound. */
export function EqualizerButton() {
  const { on } = useEqualizer()
  return (
    <Popover.Root>
      <Popover.Trigger asChild>
        <Button variant="ghost" size="icon" aria-label={on ? 'Equalizer, on' : 'Equalizer, off'} className={cn('size-8', on && 'text-brand-strong')}>
          <SlidersHorizontal weight={on ? 'fill' : 'regular'} />
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content ref={atOnce} aria-label="Equalizer" sideOffset={6} collisionPadding={8} className={cn(MENU, 'origin-(--radix-popover-content-transform-origin) max-h-none w-[25rem] p-4 type-body text-fg-secondary')}>
          <Controls />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}

function Controls() {
  const { on, gains } = useEqualizer()
  const preset = presetOf(gains)
  const options = PRESETS.map(([id, label]) => [id, label] as const)
  return (
    <>
      <div className="flex items-center justify-between gap-3">
        <label htmlFor="equalizer-on" className="flex items-center gap-2 type-section text-fg">
          <Checkbox id="equalizer-on" checked={on} onChange={(event) => setEqualizer({ on: event.target.checked })} />
          Equalizer
        </label>
        <Select<Preset | typeof CUSTOM>
          label="Preset"
          value={preset ?? CUSTOM}
          options={preset ? options : [...options, [CUSTOM, 'Your own']]}
          // Picking one is a wish to hear it.
          onChange={(id) => { const chosen = PRESETS.find(([one]) => one === id); if (chosen) setEqualizer({ on: true, gains: chosen[2] }) }}
          className="w-40"
        />
      </div>
      <Curve gains={gains} on={on} />
      <div className="mt-2 flex justify-between">
        {BANDS.map((hertz, band) => {
          const gain = gains[band] ?? 0
          const at = ((gain + MOST) / (2 * MOST)) * 100
          return (
            <div key={hertz} className="flex w-8 flex-col items-center gap-1 type-meta">
              <span aria-hidden className={gain ? 'text-fg' : 'text-fg-tertiary'}>{signed(gain)}</span>
              <input
                type="range"
                aria-label={spoken(hertz)}
                aria-orientation="vertical"
                aria-valuetext={`${signed(gain)} decibels`}
                min={-MOST}
                max={MOST}
                step={0.5}
                value={gain}
                onChange={(event) => setEqualizer({ on: true, gains: withBand(gains, band, Number(event.target.value)) })}
                onDoubleClick={() => setEqualizer({ gains: withBand(gains, band, 0) })}
                style={{ '--from': `${Math.min(at, 50)}%`, '--to': `${Math.max(at, 50)}%` } as CSSProperties}
                className={cn('upright h-28', !on && 'opacity-45')}
              />
              <span aria-hidden className="text-fg-tertiary">{short(hertz)}</span>
            </div>
          )
        })}
      </div>
      <div className="mt-3 flex items-end justify-between gap-4">
        <p className="type-meta text-pretty text-fg-tertiary">Changes what you hear in Redock. Your files and iPod stay as they are.</p>
        <Button variant="secondary" size="sm" disabled={preset === 'flat'} onClick={() => setEqualizer({ gains: FLAT })}>Reset</Button>
      </div>
    </>
  )
}

const WIDE = 360
const TALL = 56

/** What the bands add up to, from the lowest pitch to the highest. */
function Curve({ gains, on }: { gains: readonly number[]; on: boolean }) {
  // Neighbouring bands add up, so the line can rise past what one slider allows.
  const most = MOST * 1.5
  const points = PITCHES.map((hertz, step) => {
    const level = Math.max(-most, Math.min(most, response(gains, hertz)))
    return `${((step / (PITCHES.length - 1)) * WIDE).toFixed(1)},${((1 - level / most) * (TALL / 2)).toFixed(1)}`
  })
  return (
    <svg aria-hidden viewBox={`0 0 ${WIDE} ${TALL}`} className="mt-3 block w-full overflow-visible rounded-md bg-surface-1">
      <line x1={0} x2={WIDE} y1={TALL / 2} y2={TALL / 2} className="stroke-line" />
      <polyline points={points.join(' ')} fill="none" strokeWidth={2} strokeLinejoin="round" className={on ? 'stroke-brand-strong' : 'stroke-fg-quaternary'} />
    </svg>
  )
}
