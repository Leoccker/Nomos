import { defineConfig } from 'vite'

export default defineConfig({
  server: { proxy: { '/api': 'http://api:8000', '/health': 'http://api:8000' } },
})
