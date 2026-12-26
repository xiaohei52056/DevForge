import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
export default defineConfig({
  plugins: [vue()],
  base: '/DevForge/',
  server: {host:'127.0.0.1', port:5173, proxy: {
    '/DevForge/api': {target:'http://127.0.0.1:8787', rewrite: (path: string) => path.replace(/^\/DevForge/, '')},
    '/api': 'http://127.0.0.1:8787',
  }},
  build: {chunkSizeWarningLimit:900},
})
