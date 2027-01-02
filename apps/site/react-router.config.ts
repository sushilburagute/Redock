import type { Config } from '@react-router/dev/config'

/** Every page is written out as plain HTML when the site is built, so it needs no server. Then finish.mjs names the files. */
export default {
  ssr: false,
  prerender: ['/', '/guide', '/guide/mac', '/guide/assistants', '/download', '/privacy', '/404'],
} satisfies Config
