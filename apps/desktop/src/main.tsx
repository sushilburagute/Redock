import { IconContext } from '@phosphor-icons/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { applyTheme } from './lib/theme'
import { TooltipProvider } from './components/ui/tooltip'
import './styles.css'

applyTheme()
const queries = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } })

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
