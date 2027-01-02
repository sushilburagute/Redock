/** Opens a site in the browser. The app only allows the ones in `capabilities/main.json`. */
export function openSite(url: string) {
  if ('__TAURI_INTERNALS__' in window) void import('@tauri-apps/plugin-opener').then(({ openUrl }) => openUrl(url))
  else window.open(url, '_blank', 'noreferrer')
}
