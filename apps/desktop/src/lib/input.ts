let keyboard = false

/** Remembers what was used last, the keyboard or the pointer. */
export function watchInput() {
  window.addEventListener('keydown', () => { keyboard = true }, true)
  window.addEventListener('pointerdown', () => { keyboard = false }, true)
}

/** A ref for menus. What the keyboard opens, often many times a day, is there at once. */
export function atOnce(element: HTMLElement | null) {
  if (element && keyboard) element.dataset.atOnce = ''
}
