const SITE = 'https://redock.sush.dev'

/** What search engines and shared links show for a page. */
export function describe(path: string, title: string, description: string) {
  return [
    { title },
    { name: 'description', content: description },
    { tagName: 'link', rel: 'canonical', href: SITE + path },
    { property: 'og:type', content: 'website' },
    { property: 'og:site_name', content: 'Redock' },
    { property: 'og:title', content: title },
    { property: 'og:description', content: description },
    { property: 'og:url', content: SITE + path },
    { property: 'og:image', content: `${SITE}/social.png` },
    { property: 'og:image:width', content: '1280' },
    { property: 'og:image:height', content: '640' },
    { property: 'og:image:alt', content: 'Redock: organize and sync your iPod Classic' },
    { name: 'twitter:card', content: 'summary_large_image' },
  ]
}
