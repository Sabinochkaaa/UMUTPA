import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'
import { VitePWA } from 'vite-plugin-pwa'

// Mini App открывается только по HTTPS: локально через туннель (cloudflared / ngrok).
export default defineConfig({
  plugins: [
    vue(),
    tailwindcss(),
    VitePWA({
      registerType: 'autoUpdate',
      // Манифест для экрана пожилого: «Добавить на экран Домой» → открывается как приложение.
      manifest: {
        name: 'Umutpa',
        short_name: 'Umutpa',
        description: 'Помощник для людей с деменцией и их семей',
        lang: 'kk',
        display: 'standalone',
        orientation: 'portrait',
        background_color: '#FBF8F2',
        theme_color: '#FBF8F2',
        start_url: '/',
        icons: [
          { src: '/app-icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: '/app-icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any maskable' },
        ],
      },
      workbox: { navigateFallbackDenylist: [/^\/api/, /^\/media/, /^\/tg/] },
    }),
  ],
  server: {
    host: true,
    allowedHosts: ['.trycloudflare.com', '.ngrok-free.app'],
    proxy: { '/api': 'http://localhost:8000', '/media': 'http://localhost:8000' },
  },
})
