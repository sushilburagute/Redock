import { IconContext } from '@phosphor-icons/react'
import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { lastGood } from './api/queries'
import { App } from './App'
import { watchInput } from './lib/input'
import { noteProblem, watchForProblems } from './lib/problems'
import { applyTheme } from './lib/theme'
import { say } from './lib/toast'
import { TooltipProvider } from './components/ui/tooltip'
import './styles.css'

applyTheme()
watchForProblems()
watchInput()
const queries: QueryClient = new QueryClient({
  queryCache: new QueryCache({
    onError: (error, query) => {
      if (query.meta?.keep && lastGood(queries, query.queryKey[0]) !== undefined) say(`This page may be out of date. ${error.message}`, true)
    },
  }),
  mutationCache: new MutationCache({
    onError: (error, _sent, _result, mutation) => {
      noteProblem(`An action failed: ${error.message}`)
      if (mutation.meta?.tell) say(error.message, true)
    },
  }),
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
})

createRoot(document.getElementById('root') as HTMLElement).render(
  <StrictMode>
    <QueryClientProvider client={queries}>
      <IconContext.Provider value={{ weight: 'regular', size: 16 }}>
        <TooltipProvider delayDuration={400}>
          <App />
        </TooltipProvider>
      </IconContext.Provider>
    </QueryClientProvider>
  </StrictMode>,
)
