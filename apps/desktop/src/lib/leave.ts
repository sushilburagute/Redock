/**
 * A ref for things that React takes away the moment they close. A copy that can't be
 * pressed or read out fades in their place, so no part of the app has to wait for it.
 */
export function fadesAway(element: HTMLElement | null) {
  if (!element) return
  return () => {
    const copy = element.cloneNode(true) as HTMLElement
    queueMicrotask(() => {
      if (element.isConnected) return
      copy.inert = true
      copy.ariaHidden = 'true'
      copy.style.animation = 'none'
      for (const one of copy.querySelectorAll<HTMLElement>('*')) one.style.animation = 'none'
      for (const one of copy.querySelectorAll('[id]')) one.removeAttribute('id')
      document.body.append(copy)
      const fade = copy.animate({ opacity: [1, 0] }, { duration: 150, easing: getComputedStyle(document.documentElement).getPropertyValue('--curve-out'), fill: 'forwards' })
      fade.onfinish = () => copy.remove()
    })
  }
}
