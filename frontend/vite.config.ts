import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// /api is proxied to Django so the browser sees one origin (no CORS in dev).
const target = process.env.VITE_API_PROXY ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react()],
  server: { host: true, port: 5173, proxy: { '/api': { target, changeOrigin: true } } },
  test: { environment: 'node', include: ['src/**/*.test.{ts,tsx}'] },
})
