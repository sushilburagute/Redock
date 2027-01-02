const RELEASES = 'https://api.github.com/repos/sushilburagute/Redock/releases?per_page=10'

interface GitHubRelease {
  tag_name: string
  draft: boolean
  published_at: string
  assets: { name: string; browser_download_url: string; size: number }[]
}

/** `size` is in megabytes, as Windows and GitHub count them. */
export interface File {
  url: string
  size: number
}

export interface Release {
  version: string
  date: string
  windows: File
  mac: File
}

/**
 * The newest release, early versions included, which GitHub's own "latest" link leaves out.
 * Runs while the site is built. Without both files the build fails, and the old site stays up.
 */
export async function newestRelease(): Promise<Release> {
  const token = process.env.GITHUB_TOKEN
  const response = await fetch(RELEASES, { headers: { Accept: 'application/vnd.github+json', ...(token && { Authorization: `Bearer ${token}` }) } })
  if (!response.ok) throw new Error(`GitHub answered ${response.status} when asked for the releases`)
  const release = ((await response.json()) as GitHubRelease[]).find(({ draft }) => !draft)
  const file = (ending: string): File | undefined => {
    const asset = release?.assets.find(({ name }) => name.endsWith(ending))
    return asset && { url: asset.browser_download_url, size: Math.round(asset.size / 1024 / 1024) }
  }
  const [windows, mac] = [file('_x64-setup.exe'), file('_aarch64.dmg')]
  if (!release || !windows || !mac) throw new Error('The newest release has no file for Windows or for Mac')
  return { version: release.tag_name.replace(/^v/, ''), date: release.published_at, windows, mac }
}
