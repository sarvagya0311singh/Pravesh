import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'

const repoRoot = path.resolve(import.meta.dirname, '..')

export default defineConfig(({ mode }) => {
  // Read the repo-root .env (shared with the backend). The '' prefix loads every variable,
  // not only VITE_*; these stay in this config and are never exposed to browser code.
  // Variables already set in the shell (e.g. by `make frontend`) take precedence.
  const env = loadEnv(mode, repoRoot, '')
  const frontendPort = Number(env.FRONTEND_PORT || 5180)
  const apiPort = Number(env.API_PORT || 8000)

  return {
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: { '@': path.resolve(import.meta.dirname, './src') },
    },
    server: {
      port: frontendPort,
      // Fail loudly if the port is taken instead of silently moving to another one.
      strictPort: true,
      // The API runs natively (`make backend`). The browser calls /api on the Vite server and
      // Vite forwards it, so there are no CORS issues and no hard-coded API URL.
      proxy: {
        '/api': { target: `http://localhost:${apiPort}`, changeOrigin: true },
        // Uploaded covers in development (local storage, D-028b)
        '/media': { target: `http://localhost:${apiPort}`, changeOrigin: true },
      },
    },
    test: {
      globals: true,
      environment: 'jsdom',
      setupFiles: ['./src/test/setup.ts'],
      css: false,
    },
  }
})
