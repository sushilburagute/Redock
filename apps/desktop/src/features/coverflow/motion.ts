/** Where a cover sits when it is `distance` places from the middle. */
export function place(distance: number, size: number): string {
  const side = Math.max(-1, Math.min(1, distance))
  // The middle cover has room around it. The rest stand close together, turned to face it.
  const x = side * size * 0.62 + (distance - side) * size * 0.27
  const z = -Math.abs(side) * size * 0.62
  return `translate3d(${x.toFixed(2)}px,0,${z.toFixed(2)}px) rotateY(${(-side * 62).toFixed(2)}deg)`
}

export interface Spring {
  at: number
  speed: number
}

/**
 * One step of a spring that never overshoots, worked out exactly instead of in small
 * steps. It moves the same at 60 and 144 frames a second, and after a dropped frame.
 */
export function settle({ at, speed }: Spring, target: number, seconds: number, stiffness = 13): Spring {
  const away = at - target
  const push = (speed + stiffness * away) * seconds
  const fade = Math.exp(-stiffness * seconds)
  const next = { at: target + (away + push) * fade, speed: (speed - stiffness * push) * fade }
  return Math.abs(next.at - target) < 0.0005 && Math.abs(next.speed) < 0.005 ? { at: target, speed: 0 } : next
}
