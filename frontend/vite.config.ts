import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// /api is proxied to Django so the browser sees one origin (no CORS in dev).
const target = process.env.VITE_API_PROXY ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react()],
  server: { host: true, port: 5173, proxy: { '/api': { target, changeOrigin: true } } },
  build: {
    rollupOptions: {
      output: {
        /**
         * Keep the entry chunk small enough that the next dependency still fits the 300 KB
         * per-screen budget in CLAUDE.md.
         *
         * The point is NOT caching, it is that a farmer reading a list should not download the
         * form stack. zod and react-hook-form are 36 KB gzip between them and are used only on
         * screens with a form; left in the entry chunk, rollup hoisted them there because several
         * lazy routes share them, so every read-only screen paid for them. Split out, they load
         * with the first form the farmer opens and never on a screen without one.
         *
         * Anything grouped here must be needed by EVERY screen, or it belongs in its own chunk.
         */
        manualChunks(id: string) {
          if (!id.includes('node_modules')) return undefined
          if (/[\\/]node_modules[\\/](react|react-dom|scheduler|react-router|react-router-dom|@remix-run)[\\/]/.test(id))
            return 'vendor-react'
          if (/[\\/]node_modules[\\/](zod|react-hook-form|@hookform)[\\/]/.test(id)) return 'vendor-forms'
          if (/[\\/]node_modules[\\/](i18next|react-i18next|i18next-browser-languagedetector)[\\/]/.test(id))
            return 'vendor-i18n'
          if (/[\\/]node_modules[\\/]@tanstack[\\/]/.test(id)) return 'vendor-query'
          return undefined
        },
      },
    },
  },
  test: { environment: 'node', include: ['src/**/*.test.{ts,tsx}'], setupFiles: ['src/test-setup.ts'] },
})
