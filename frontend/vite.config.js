import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Dev server on 5173 forwards the WebSocket and API to the Python backend on 8000.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/ws': { target: 'ws://127.0.0.1:8000', ws: true },
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
