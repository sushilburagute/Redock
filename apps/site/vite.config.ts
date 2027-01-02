import { reactRouter } from '@react-router/dev/vite'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

export default defineConfig({
  // Separate pages, so the preview answers a wrong address as Vercel does.
  appType: 'mpa',
  plugins: [tailwindcss(), reactRouter()],
  // The colors come from the app, which is outside this folder.
  server: { host: '127.0.0.1', port: 1430, strictPort: true, fs: { allow: ['..', '../../node_modules'] } },
  preview: { host: '127.0.0.1', port: 1430, strictPort: true },
})
