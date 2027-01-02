/** The words and keys that differ between Windows and a Mac. The app's own window names its system. */
const ON_MAC = navigator.userAgent.includes('Macintosh')

export const system = ON_MAC
  ? { mac: true, name: 'macOS', computer: 'Mac', files: 'Finder', key: (letter: string) => `⌘${letter}` }
  : { mac: false, name: 'Windows', computer: 'PC', files: 'File Explorer', key: (letter: string) => `Ctrl ${letter}` }
