/** What can be chosen for how Redock looks. The colours themselves are in themes.css. */

export type Mode = 'match' | 'dark' | 'light'

export const MODES = ['match', 'dark', 'light'] as const
/** Each has a dark and a light side in themes.css. `redock` is what's there without one. */
export const THEMES = [
  ['redock', 'Redock'],
  ['github', 'GitHub'],
  ['onedark', 'One Dark'],
  ['dracula', 'Dracula'],
  ['tokyo', 'Tokyo Night'],
  ['catppuccin', 'Catppuccin'],
] as const
/** `theme` keeps the accent the theme came with. */
export const ACCENTS = [
  ['theme', 'From the theme'],
  ['indigo', 'Indigo'],
  ['blue', 'Blue'],
  ['teal', 'Teal'],
  ['purple', 'Purple'],
  ['pink', 'Pink'],
  ['graphite', 'Graphite'],
] as const
export type Theme = (typeof THEMES)[number][0]
export type Accent = (typeof ACCENTS)[number][0]

export interface Look {
  mode: Mode
  theme: Theme
  accent: Accent
  /** Whether the player, albums and Cover Flow take on the colour of the cover. */
  covers: boolean
  /** Whether Cover Flow spreads its covers out when a new music folder is ready. */
  spread: boolean
}
