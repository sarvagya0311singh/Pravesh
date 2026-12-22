import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { loadEnv } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'
import { defineConfig } from 'vitest/config'

const repoRoot = path.resolve(import.meta.dirname, '..')

export default defineConfig(({ mode }) => {
  // Read the repo-root .env (shared with the backend). The '' prefix loads every variable,
  // not only VITE_*; these stay in this config and are never exposed to browser code.
  // Variables already set in the shell (e.g. by `make frontend`) take precedence.
  const env = loadEnv(mode, repoRoot, '')
  const frontendPort = Number(env.FRONTEND_PORT || 5180)
  const apiPort = Number(env.API_PORT || 8000)
  // The site's public address, for the share image in index.html (it must be absolute).
  // SITE_URL wins; on Vercel the production URL is used automatically. Locally it stays
  // empty and the tag points at /og-image.png on the same site.
  const siteUrl = (
    env.SITE_URL ||
    (env.VERCEL_PROJECT_PRODUCTION_URL ? `https://${env.VERCEL_PROJECT_PRODUCTION_URL}` : '')
  ).replace(/\/+$/, '')

  return {
    plugins: [
      {
        name: 'pravesh-site-url',
        transformIndexHtml: (html: string) => html.replaceAll('%SITE_URL%', siteUrl),
      },
      react(),
      tailwindcss(),
      // The check-in scanner as an installable app (D-056). The service worker precaches the
      // built app shell (and the QR decoder's .wasm) and keeps the last ticket public keys.
      // It never caches other API answers: scans are always checked live.
      VitePWA({
        registerType: 'autoUpdate',
        injectRegister: 'script-defer',
        includeAssets: ['favicon.svg', 'apple-touch-icon.png'],
        manifest: {
          name: 'Pravesh Scanner',
          short_name: 'Scanner',
          description: 'Check in tickets at the door for Pravesh events.',
          id: '/scan',
          start_url: '/scan',
          scope: '/',
          display: 'standalone',
          orientation: 'portrait',
          background_color: '#0e0d0b',
          theme_color: '#0e0d0b',
          icons: [
            { src: '/pwa-192.png', sizes: '192x192', type: 'image/png' },
            { src: '/pwa-512.png', sizes: '512x512', type: 'image/png' },
            {
              src: '/pwa-maskable-512.png',
              sizes: '512x512',
              type: 'image/png',
              purpose: 'maskable',
            },
          ],
        },
        workbox: {
          globPatterns: ['**/*.{js,css,html,svg,png,woff2,wasm}'],
          // The share image is for link previews only; the app never shows it.
          globIgnores: ['og-image.png'],
          // The ZXing decoder (~1 MB) is precached so the scanner opens without a network.
          maximumFileSizeToCacheInBytes: 4 * 1024 * 1024,
          navigateFallback: '/index.html',
          navigateFallbackDenylist: [/^\/api\//, /^\/media\//],
          runtimeCaching: [
            {
              urlPattern: ({ url }) => url.pathname === '/api/tickets/public-keys',
              handler: 'NetworkFirst',
              options: {
                cacheName: 'ticket-public-keys',
                networkTimeoutSeconds: 3,
                expiration: { maxEntries: 1, maxAgeSeconds: 30 * 24 * 60 * 60 },
              },
            },
          ],
        },
      }),
    ],
    resolve: {
      alias: { '@': path.resolve(import.meta.dirname, './src') },
    },
    server: {
      port: frontendPort,
      // Fail loudly if the port is taken instead of silently moving to another one.
      strictPort: true,
      // Lets a phone reach the dev server through a cloudflared quick tunnel (HTTPS, which
      // phone cameras require). See README "Try the scanner on a phone".
      allowedHosts: ['.trycloudflare.com'],
      // The API runs natively (`make backend`). The browser calls /api on the Vite server and
      // Vite forwards it, so there are no CORS issues and no hard-coded API URL.
      proxy: {
        '/api': { target: `http://localhost:${apiPort}`, changeOrigin: true },
        // Uploaded covers in development (local storage, D-028b)
        '/media': { target: `http://localhost:${apiPort}`, changeOrigin: true },
      },
    },
    // `make frontend-preview`: the built app (with the PWA) on the usual port, same proxy and
    // allowed hosts as the dev server (Vite's preview reuses server.proxy and allowedHosts).
    preview: { port: frontendPort, strictPort: true },
    test: {
      globals: true,
      environment: 'jsdom',
      setupFiles: ['./src/test/setup.ts'],
      css: false,
      // findBy* waits up to 5s (src/test/setup.ts); a test gets room for a few such waits
      // when the machine is busy (the default 5s would end it during the first).
      testTimeout: 15_000,
    },
  }
})
