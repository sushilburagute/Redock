import { ArrowLeft, ArrowRight, CheckCircle, Copy, DeviceMobile, FolderPlus, HardDrives, Tag, type Icon } from '@phosphor-icons/react'
import { useEffect, useState, type CSSProperties, type ReactNode } from 'react'
import { Meter } from '../../components/Meter'
import { Pane } from '../../components/Page'
import { Signature } from '../../components/Signature'
import { Button } from '../../components/ui/button'
import { cn } from '../../lib/cn'
import { finishIntro } from '../../lib/intro'

const SLIDES: { title: string; text: string; picture: () => ReactNode }[] = [
  {
    title: 'See your music and your iPod side by side',
    text: 'Redock reads your music folder and your iPod, then shows which songs are on both, which are only on one, and where their tags differ.',
    picture: Compare,
  },
  {
    title: 'Nothing changes until you approve it',
    text: 'Edits, syncs and removals wait in Changes, song by song. Untick anything you don’t want and approve the rest. You can undo it later.',
    picture: Approve,
  },
  {
    title: 'Tidy up what’s there, and what’s new',
    text: 'Redock checks new music before it goes in. It also finds duplicates, missing artwork and albums split in several pieces.',
    picture: Organize,
  },
  {
    title: 'Ask an assistant, if you like',
    text: 'Claude or Codex can answer questions about your library and suggest changes, but can’t approve them. This is optional. Connect it any time from the sidebar.',
    picture: AskAssistant,
  },
]

/** Four short slides. They move only when asked, and can be skipped from any of them. */
export function Introduction({ newHere }: { newHere: boolean }) {
  const [{ at, by }, setPlace] = useState({ at: 0, by: 0 })
  /** Slides move for a click. The keyboard changes them at once. */
  const show = (to: number, keyboard: boolean) => setPlace({ at: to, by: keyboard ? 0 : Math.sign(to - at) })
  const last = at === SLIDES.length - 1
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') finishIntro()
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
      if (step) setPlace((now) => ({ at: Math.max(0, Math.min(SLIDES.length - 1, now.at + step)), by: 0 }))
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])
  const slide = SLIDES[at]
  if (!slide) return null
  const Picture = slide.picture

  return (
    <Pane>
      <section aria-roledescription="carousel" aria-label="Introduction to Redock" className="flex min-h-0 flex-1 flex-col">
        <div aria-live="polite" className="grid min-h-0 flex-1 place-items-center overflow-y-auto px-10">
          <div key={at} role="group" aria-roledescription="slide" aria-label={`${at + 1} of ${SLIDES.length}`} style={{ '--step': `${by * 24}px` } as CSSProperties} className={cn('grid w-full max-w-[56rem] grid-cols-[minmax(0,1fr)_minmax(0,26rem)] items-center gap-12 py-8', by > 0 ? 'animate-onward' : by < 0 && 'animate-back')}>
            <div>
              <h1 className="type-display text-balance text-fg">{slide.title}</h1>
              <p className="mt-3 max-w-[44ch] type-body text-pretty">{slide.text}</p>
            </div>
            {/* The words say everything the picture shows. */}
            <div aria-hidden className="flex h-64 flex-col justify-center rounded-lg border border-line bg-surface-2 p-5"><Picture /></div>
          </div>
        </div>
        <footer className="grid h-[58px] shrink-0 grid-cols-[1fr_auto_1fr] items-center border-t border-line-subtle px-4">
          <Signature className="justify-self-start" />
          <div className="flex">
            {SLIDES.map(({ title }, index) => (
              <button key={title} type="button" aria-label={`Slide ${index + 1}: ${title}`} aria-current={index === at} onClick={(event) => show(index, event.detail === 0)} className="group grid size-6 place-items-center rounded-md">
                <span className={cn('h-2.5 w-[3px] rounded-[1px] transition-colors ease-out', index === at ? 'bg-fg' : 'bg-surface-4 group-hover:bg-fg-quaternary')} />
              </button>
            ))}
          </div>
          <div className="flex gap-2 justify-self-end">
            {!last && <Button variant="ghost" onClick={finishIntro}>Skip</Button>}
            {at > 0 && <Button variant="secondary" onClick={(event) => show(at - 1, event.detail === 0)}><ArrowLeft size={14} />Back</Button>}
            {/* One button throughout, so the focus stays put when its words change. */}
            <Button onClick={(event) => (last ? finishIntro() : show(at + 1, event.detail === 0))}>
              {last ? (newHere ? 'Choose your music folder' : 'Done') : 'Next'}{!last && <ArrowRight size={14} />}
            </Button>
          </div>
        </footer>
      </section>
    </Pane>
  )
}

function Line({ icon: Icon, name, value, tone }: { icon: Icon; name: string; value: string; tone?: string }) {
  return (
    <p className="flex h-9 items-center gap-2 border-t border-line-subtle first:border-0">
      <Icon className={cn('shrink-0 text-fg-tertiary', tone)} weight={tone ? 'fill' : 'regular'} />
      <span className="flex-1 type-ui text-fg">{name}</span>
      <span className="type-meta text-fg-tertiary">{value}</span>
    </p>
  )
}

function Compare() {
  return (
    <>
      <div className="mb-5 flex items-center justify-between">
        <HardDrives size={28} weight="light" className="text-fg-secondary" />
        <Meter fill lit={27} className="gap-[3px] [&_span]:h-4 [&_span]:w-1" />
        <DeviceMobile size={28} weight="light" className="text-fg-secondary" />
      </div>
      <Line icon={CheckCircle} tone="text-success" name="On both" value="1,458 songs" />
      <Line icon={HardDrives} name="Only in your library" value="69 songs" />
      <Line icon={DeviceMobile} name="Only on the iPod" value="42 songs" />
    </>
  )
}

const MOCK_BUTTON = 'flex h-[26px] items-center rounded-md px-2.5 type-ui'

function Approve() {
  const row = (ticked: boolean, title: string, before: string, after: string) => (
    <div className={cn('flex items-center gap-3 border-t border-line-subtle py-2.5', !ticked && 'opacity-50')}>
      <span className={cn('grid size-3.5 place-items-center rounded-[4px] border', ticked ? 'border-fg-tertiary bg-fg-tertiary' : 'border-line-strong')} />
      <span className="flex-1 type-ui text-fg">{title}</span>
      <span className="type-meta text-fg-tertiary line-through">{before}</span>
      <span className="type-meta text-fg">{after}</span>
    </div>
  )
  return (
    <>
      <p className="mb-3 type-section text-fg">Change artist of 3 songs</p>
      {row(true, 'Paper Boats', 'nadia okafor', 'Nadia Okafor')}
      {row(true, 'Slow Tide', 'N. Okafor', 'Nadia Okafor')}
      {row(false, 'Lamp Room', 'Nadia O', 'Nadia Okafor')}
      <div className="mt-3 flex justify-end gap-2">
        <span className={cn(MOCK_BUTTON, 'border border-line bg-fill text-fg')}>Reject</span>
        <span className={cn(MOCK_BUTTON, 'border border-brand-border bg-brand-muted text-fg')}>Approve 2 songs</span>
      </div>
    </>
  )
}

function Organize() {
  return (
    <>
      <Line icon={FolderPlus} name="Add music" value="12 ready, 2 you have" />
      <Line icon={Copy} name="Duplicates" value="20 to look at" />
      <Line icon={Tag} name="Split albums" value="43 albums" />
      <Line icon={Tag} name="No artwork" value="145 songs" />
      <Line icon={Tag} name="Artist spellings" value="10 artists" />
    </>
  )
}

function AskAssistant() {
  return (
    <div className="space-y-3">
      <p className="ml-auto w-fit max-w-[85%] rounded-lg bg-surface-4 px-3 py-2 type-ui text-fg">Which soundtracks are split into several albums?</p>
      <p className="max-w-[92%] type-body">Three are. I’ve suggested one album artist for each.</p>
      <div className="flex items-center gap-3 rounded-md border border-line bg-surface-1 px-3 py-2.5">
        <span className="flex-1 type-ui text-fg">3 changes from your assistant</span>
        <span className="type-meta text-fg-tertiary">Waiting for you</span>
      </div>
    </div>
  )
}
