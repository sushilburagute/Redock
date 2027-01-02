import type { ReactNode } from 'react'
import { Footer } from './Footer'
import { Header } from './Header'

export function Frame({ children }: { children: ReactNode }) {
  return (
    <>
      <a href="#main" className="sr-only z-30 rounded-lg bg-brand px-4 py-2 text-white focus:not-sr-only focus:fixed focus:top-3 focus:left-3">Skip to the page</a>
      <Header />
      <main id="main">{children}</main>
      <Footer />
    </>
  )
}
