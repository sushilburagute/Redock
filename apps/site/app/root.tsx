import interUrl from 'inter-ui/variable/InterVariable.woff2?url'
import type { ReactNode } from 'react'
import { Links, Meta, Outlet, Scripts, ScrollRestoration } from 'react-router'
import './app.css'

/** Runs before the page is drawn, so the right download button is there from the start. iPads say they're Macs, but have a touch screen. */
const SYSTEM = `if(/Macintosh/.test(navigator.userAgent)&&!navigator.maxTouchPoints)document.documentElement.dataset.system='mac'`

/** Google Analytics, on the real site only. Previews and local copies measure nothing. */
const MEASURE = `if(location.hostname==='redock.sush.dev'){window.dataLayer=window.dataLayer||[];window.gtag=function(){dataLayer.push(arguments)};gtag('js',new Date());gtag('config','G-ZW529C0N9V');var s=document.createElement('script');s.async=true;s.src='https://www.googletagmanager.com/gtag/js?id=G-ZW529C0N9V';document.head.appendChild(s)}`

export function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <head>
        <meta charSet="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <meta name="theme-color" content="#08090a" />
        <script dangerouslySetInnerHTML={{ __html: SYSTEM }} />
        <script dangerouslySetInnerHTML={{ __html: MEASURE }} />
        <link rel="icon" href="/favicon.svg" type="image/svg+xml" />
        <link rel="preload" href={interUrl} as="font" type="font/woff2" crossOrigin="anonymous" />
        <Meta />
        <Links />
      </head>
      <body>
        {children}
        <ScrollRestoration />
        <Scripts />
      </body>
    </html>
  )
}

export default function App() {
  return <Outlet />
}
