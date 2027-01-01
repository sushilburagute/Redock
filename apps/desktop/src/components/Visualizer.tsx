import { useEffect, useRef } from 'react'
import { tap } from '../lib/sound'
import { usePlayer } from './playerContext'

const LOWEST = 50
const HIGHEST = 11_000
const still = window.matchMedia('(prefers-reduced-motion: reduce)')

/**
 * Bars that follow the song being heard: bass on the left, treble on the right. Drawn
 * straight to a canvas, and only while something plays.
 */
export function Visualizer({ bars, width, height, className }: { bars: number; width: number; height: number; className?: string }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const { playing } = usePlayer()
  useEffect(() => {
    const element = canvas.current
    const paint = element?.getContext('2d')
    if (!element || !paint) return
    const sharp = window.devicePixelRatio || 1
    element.width = width * sharp
    element.height = height * sharp
    paint.scale(sharp, sharp)
    const levels = new Float32Array(bars)
    const slot = width / bars
    const wide = Math.max(1.5, slot * 0.6)
    let data = new Uint8Array(0)
    let frame = 0

    const draw = () => {
      const source = playing && !still.matches ? tap() : null
      if (source) {
        if (data.length !== source.frequencyBinCount) data = new Uint8Array(source.frequencyBinCount)
        source.getByteFrequencyData(data)
      }
      const perBin = source ? source.context.sampleRate / source.fftSize : 1
      let moving = false
      paint.clearRect(0, 0, width, height)
      paint.fillStyle = getComputedStyle(element).color
      for (let bar = 0; bar < bars; bar++) {
        let level = 0
        if (source) {
          // Each bar covers the same musical distance, as on a piano, not the same number of hertz.
          const from = LOWEST * (HIGHEST / LOWEST) ** (bar / bars)
          const to = LOWEST * (HIGHEST / LOWEST) ** ((bar + 1) / bars)
          const first = Math.floor(from / perBin)
          const last = Math.max(first, Math.ceil(to / perBin) - 1)
          for (let bin = first; bin <= last; bin++) level = Math.max(level, (data[bin] ?? 0) / 255)
          level = Math.max(0, (level - 0.25) / 0.75) ** 1.3
        }
        // Up at once with the beat, and down a little slower.
        const before = levels[bar] ?? 0
        levels[bar] = level > before ? level : before + (level - before) * 0.18
        if ((levels[bar] ?? 0) > 0.01) moving = true
        const tall = Math.max(wide, (levels[bar] ?? 0) * height)
        paint.beginPath()
        paint.roundRect(bar * slot + (slot - wide) / 2, (height - tall) / 2, wide, tall, wide / 2)
        paint.fill()
      }
      frame = source || moving ? requestAnimationFrame(draw) : 0
    }
    draw()
    return () => cancelAnimationFrame(frame)
  }, [bars, width, height, playing])
  return <canvas ref={canvas} aria-hidden style={{ width, height }} className={className} />
}
