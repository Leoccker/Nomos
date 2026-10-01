import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [tailwindcss()],
  server: { proxy: { '/api': 'http://api:8000', '/health': 'http://api:8000' } },
})
