import { VinylRecord } from '@phosphor-icons/react'
import { memo, useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from 'react'
import { useMedia } from '../../api/queries'
import { useCoverColor } from '../../components/coverColor'
import { cn } from '../../lib/cn'
import type { Group } from '../../lib/songs'
import { spreadDone, spreadIsDue } from '../../lib/spread'
import { getLook } from '../../lib/theme'
import { AlbumBack } from './AlbumBack'
import { place, settle, type Spring } from './motion'

/** Covers drawn on each side of the middle. The rest don't exist until they're near. */
const EACH_SIDE = 7
const DRAG_START = 5
/** Milliseconds the covers stay in one pile before they spread out. */
const PILE = 350
const still = window.matchMedia('(prefers-reduced-motion: reduce)')
/** Where the owner was, for when they come back to this page. */
let lastAlbum = ''

const albumId = (album: Group) => album.key
const clamp = (value: number, last: number) => Math.max(0, Math.min(last, value))

/**
 * Covers are moved by writing their transform straight to the page, once a frame. React
 * only hears about it when another album reaches the middle.
 */
export function CoverFlow({ albums, fresh }: { albums: Group[]; /** These aren't about to be replaced. */ fresh: boolean }) {
  const last = albums.length - 1
  const id = useId()
  const stage = useRef<HTMLDivElement>(null)
  const slider = useRef<HTMLInputElement>(null)
  const [size, setSize] = useState(280)
  const [start] = useState(() => {
    const before = albums.findIndex((album) => albumId(album) === lastAlbum)
    if (before >= 0) return before
    // A few albums in, so that there are covers on both sides to spread out.
    return spreadIsDue() && getLook().spread ? Math.min(EACH_SIDE, Math.floor(last / 2)) : 0
  })
  const [middle, setMiddle] = useState(start)
  /** Where the covers last came to a stop. Only that one is made ready to turn over. */
  const [rest, setRest] = useState(start)
  const [open, setOpen] = useState(false)
  const spring = useRef<Spring>({ at: start, speed: 0 })
  const target = useRef(start)
  const frame = useRef(0)
  const drag = useRef<{ x: number; from: number; moved: boolean; last: number; time: number; speed: number } | null>(null)
  const sizeRef = useRef(size)
  /** How far apart the covers are: 0 is one pile, and 1 is where they belong. */
  const spread = useRef(1)

  const draw = useCallback(() => {
    const { at } = spring.current
    for (const element of stage.current?.querySelectorAll<HTMLElement>('[data-index]') ?? []) {
      const distance = Number(element.dataset.index) - at
      element.style.transform = place(distance * spread.current, sizeRef.current)
      element.style.zIndex = String(1000 - Math.round(Math.abs(distance) * 10))
    }
    if (slider.current) slider.current.value = String(at)
    setMiddle(Math.round(at))
  }, [])

  const run = useCallback(() => {
    if (frame.current) return
    let before = performance.now()
    const step = (now: number) => {
      // After a pause, such as a hidden window, carry on from here instead of leaping.
      const seconds = Math.min(0.05, Math.max(0, now - before) / 1000)
      before = now
      spring.current = still.matches ? { at: target.current, speed: 0 } : settle(spring.current, target.current, seconds)
      draw()
      const arrived = spring.current.at === target.current && spring.current.speed === 0
      frame.current = arrived ? 0 : requestAnimationFrame(step)
      if (arrived) setRest(Math.round(spring.current.at))
    }
    frame.current = requestAnimationFrame(step)
  }, [draw])

  const goTo = useCallback((index: number) => {
    target.current = clamp(Math.round(index), last)
    setOpen(false)
    run()
  }, [last, run])

  useEffect(() => () => cancelAnimationFrame(frame.current), [])

  // A search or a scan can leave fewer albums than before.
  useEffect(() => {
    if (target.current > last) {
      target.current = last
      run()
    }
  }, [last, run])

  useLayoutEffect(() => {
    const element = stage.current
    if (!element) return
    const observer = new ResizeObserver(([entry]) => {
      if (!entry) return
      const { width, height } = entry.contentRect
      sizeRef.current = Math.round(Math.max(220, Math.min(400, height * 0.62, width * 0.42)))
      setSize(sizeRef.current)
      draw()
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [draw])

  // New covers need their place before they're seen.
  useLayoutEffect(draw)

  // Once for each new music folder, the covers start as one pile and spread out from the middle.
  useLayoutEffect(() => {
    if (!fresh || !spreadIsDue()) return
    if (still.matches || !getLook().spread) return spreadDone()
    spread.current = 0
    draw()
    const began = performance.now()
    let before = began
    let now: Spring = { at: 0, speed: 0 }
    const step = (time: number) => {
      // A moment as a pile first, which also lets the covers arrive.
      if (time - began > PILE) {
        now = settle(now, 1, Math.min(0.05, Math.max(0, time - before) / 1000), 8)
        spread.current = now.at
        draw()
      }
      before = time
      if (now.at === 1) spreadDone()
      else frame = requestAnimationFrame(step)
    }
    let frame = requestAnimationFrame(step)
    return () => {
      cancelAnimationFrame(frame)
      spread.current = 1
    }
  }, [fresh, draw])

  // React listens for the wheel without being able to stop the page from scrolling.
  useEffect(() => {
    const element = stage.current
    if (!element) return
    let wheel = target.current
    let settleSoon: ReturnType<typeof setTimeout>
    let quiet = true
    const onWheel = (event: WheelEvent) => {
      if ((event.target as Element).closest('[data-album-back]')) return
      event.preventDefault()
      if (quiet) wheel = target.current
      quiet = false
      const amount = Math.abs(event.deltaX) > Math.abs(event.deltaY) ? event.deltaX : event.deltaY
      wheel = clamp(wheel + (event.deltaMode === 1 ? amount * 33 : amount) / 100, last)
      target.current = wheel
      setOpen(false)
      run()
      clearTimeout(settleSoon)
      settleSoon = setTimeout(() => {
        quiet = true
        goTo(wheel)
      }, 130)
    }
    element.addEventListener('wheel', onWheel, { passive: false })
    return () => {
      clearTimeout(settleSoon)
      element.removeEventListener('wheel', onWheel)
    }
  }, [goTo, last, run])

  const onPointerDown = (event: PointerEvent) => {
    if (event.button !== 0 || (event.target as Element).closest('[data-album-back], input')) return
    drag.current = { x: event.clientX, from: spring.current.at, moved: false, last: event.clientX, time: event.timeStamp, speed: 0 }
  }
  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    const now = drag.current
    if (!now) return
    if (!now.moved) {
      if (Math.abs(event.clientX - now.x) < DRAG_START) return
      now.moved = true
      event.currentTarget.setPointerCapture(event.pointerId)
      setOpen(false)
    }
    const perAlbum = size * 0.42
    now.speed = (now.last - event.clientX) / perAlbum / Math.max(1, event.timeStamp - now.time)
    now.last = event.clientX
    now.time = event.timeStamp
    target.current = clamp(now.from + (now.x - event.clientX) / perAlbum, last)
    run()
  }
  const onPointerUp = (event: PointerEvent) => {
    const now = drag.current
    drag.current = null
    if (now?.moved) {
      // A flick carries on a little further.
      const held = event.timeStamp - now.time > 60
      goTo(target.current + (held ? 0 : now.speed * 260))
      return
    }
    if (!now || event.type === 'pointercancel') return
    // The cover that was pressed, worked out here because covers overlap in depth.
    const cover = (event.target as Element).closest<HTMLElement>('[data-index]')
    if (!cover) return setOpen(false)
    const index = Number(cover.dataset.index)
    if (index === Math.round(target.current)) setOpen((was) => !was)
    else goTo(index)
  }

  const onKeyDown = (event: KeyboardEvent) => {
    if (event.target !== event.currentTarget) return
    const now = Math.round(target.current)
    const to = { ArrowLeft: now - 1, ArrowUp: now - 1, ArrowRight: now + 1, ArrowDown: now + 1, PageUp: now - 10, PageDown: now + 10, Home: 0, End: last }[event.key]
    if (to !== undefined) {
      event.preventDefault()
      goTo(to)
    } else if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      setOpen(!open)
    } else if (event.key.length === 1 && /\S/.test(event.key) && !event.ctrlKey && !event.metaKey && !event.altKey) {
      // Typing a letter goes to the next artist that starts with it.
      const starts = (album: Group) => album.detail.toLowerCase().startsWith(event.key.toLowerCase())
      const artist = albums[now]?.detail
      const after = albums.findIndex((album, index) => index > now && album.detail !== artist && starts(album))
      const found = after >= 0 ? after : albums.findIndex(starts)
      if (found >= 0) goTo(found)
    }
  }

  const close = useCallback(() => {
    setOpen(false)
    stage.current?.focus()
  }, [])

  const album = albums[clamp(middle, last)]
  useEffect(() => { if (album) lastAlbum = albumId(album) }, [album])
  // Only where the covers stop, so flicking past a hundred albums doesn't flash a hundred colours.
  const color = useCoverColor(albums[clamp(rest, last)]?.songs.find((song) => song.has_artwork && song.in_library))
  const from = Math.max(0, middle - EACH_SIDE)
  const near = albums.slice(from, middle + EACH_SIDE + 1)

  return (
    <div style={color} className={cn('flex min-h-0 flex-1 flex-col transition-colors duration-500', color && 'cover-wash')}>
      <div
        ref={stage}
        role="listbox"
        aria-label="Albums"
        aria-orientation="horizontal"
        aria-activedescendant={`${id}-${middle}`}
        tabIndex={0}
        onKeyDown={onKeyDown}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        className="group relative min-h-0 flex-1 touch-none overflow-hidden outline-none"
        style={{ perspective: size * 3.2, '--cover': `${size}px` } as CSSProperties}
      >
        {near.map((one, offset) => {
          const index = from + offset
          return (
            <Sleeve
              key={one.key}
              id={`${id}-${index}`}
              album={one}
              index={index}
              total={albums.length}
              middle={index === middle}
              open={open && index === middle}
              ready={index === middle && index === rest}
            />
          )
        })}
        {/* Over the other covers while one is turned. Fading each of them would show the ones behind. */}
        <div aria-hidden className={cn('pointer-events-none absolute inset-0 z-[1500] bg-surface-1 transition-opacity will-change-[opacity] duration-[420ms]', open ? 'opacity-80' : 'opacity-0')} />
        {album && (open || rest === middle) && <AlbumBack key={album.key} album={album} open={open} onClose={close} />}
      </div>
      <div className="relative z-10 flex shrink-0 flex-col items-center px-6 pb-5">
        <div aria-live="polite" className="h-11 max-w-full text-center">
          <p className="truncate type-section text-fg">{album?.name || <em className="font-normal text-fg-tertiary">No album</em>}</p>
          <p className="truncate type-ui font-normal text-fg-tertiary">{album?.detail || 'No artist'}</p>
        </div>
        <input
          ref={slider}
          type="range"
          aria-label="Position among the albums"
          aria-valuetext={album ? `${album.name || 'No album'}, ${album.detail}` : undefined}
          min={0}
          max={Math.max(1, last)}
          step="any"
          defaultValue={start}
          onChange={(event) => {
            target.current = Number(event.target.value)
            setOpen(false)
            run()
          }}
          onPointerUp={() => goTo(target.current)}
          onKeyUp={() => goTo(target.current)}
          style={{ '--at': `${last ? (middle / last) * 100 : 0}%` } as CSSProperties}
          className="mt-3 w-full max-w-lg"
        />
      </div>
    </div>
  )
}

const Sleeve = memo(function Sleeve({ id, album, index, total, middle, open, ready: turnable }: {
  id: string
  album: Group
  index: number
  total: number
  middle: boolean
  open: boolean
  ready: boolean
}) {
  const media = useMedia()
  const song = album.songs.find((one) => one.has_artwork && one.in_library)
  const small = song && media(song.id, 'cover/small')
  const large = song && media(song.id, 'cover/large')
  const [ready, setReady] = useState(false)
  return (
    <div
      id={id}
      role="option"
      aria-selected={middle}
      aria-posinset={index + 1}
      aria-setsize={total}
      aria-label={`${album.name || 'No album'}, ${album.detail || 'No artist'}`}
      data-index={index}
      className="absolute top-[calc(50%-var(--cover)*0.58)] left-[calc(50%-var(--cover)/2)] size-(--cover) will-change-transform"
    >
      <div
        className={cn('sleeve size-full transition-transform duration-[420ms] ease-[cubic-bezier(0.3,0,0.1,1)] backface-hidden', turnable && 'will-change-transform')}
        style={open ? { transform: 'rotateY(180deg)' } : undefined}
      >
        {small ? (
          // The small cover shows at once, and the large one fades in over it.
          <span className="relative block size-full bg-surface-3 bg-cover" style={{ backgroundImage: `url("${small}")` }}>
            <img src={large} alt="" draggable={false} decoding="async" onLoad={() => setReady(true)} className={cn('absolute inset-0 size-full object-cover transition-opacity duration-200', !ready && 'opacity-0')} />
          </span>
        ) : (
          <span className="flex size-full flex-col items-center justify-center gap-3 border border-line bg-surface-3 p-5 text-center">
            <VinylRecord weight="light" size={44} className="text-fg-quaternary" />
            <span className="line-clamp-3 type-section font-ui text-fg-secondary">{album.name || 'No album'}</span>
          </span>
        )}
      </div>
      {middle && <span aria-hidden className={cn('pointer-events-none absolute -inset-1 rounded-[3px] border-2 border-brand opacity-0', !open && 'group-focus-visible:opacity-100')} />}
    </div>
  )
})
