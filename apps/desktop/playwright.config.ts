import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { defineConfig } from '@playwright/test'

const token = 'playwright-only-interface-token'
const port = 47611

/** Runs the real service on made-up music and a made-up iPod, so nothing is mocked. */
export default defineConfig({
  testDir: 'e2e',
  fullyParallel: true,
  workers: 3,
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:1421',
    // Edge comes with Windows and uses the same engine as the app's window.
    channel: 'msedge',
    viewport: { width: 1280, height: 800 },
  },
  webServer: [
    {
      command: `uv run python -m redock --dev --sample 5000 --port ${port}`,
      cwd: '../../service',
      env: { REDOCK_DEV_TOKEN: token, REDOCK_DATA_DIR: join(tmpdir(), 'redock-e2e') },
      port,
      timeout: 120_000,
    },
    {
      // A production build, like the app's. React's development mode is several times slower.
      command: 'pnpm exec vite build --mode test --outDir dist-e2e && pnpm exec vite preview --outDir dist-e2e --port 1421 --strictPort',
      env: { VITE_REDOCK_TOKEN: token, VITE_REDOCK_PORT: String(port) },
      port: 1421,
    },
  ],
})
