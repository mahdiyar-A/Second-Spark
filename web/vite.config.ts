import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { '/api': process.env.API_URL ?? 'http://localhost:8000' } },
  preview: { proxy: { '/api': process.env.API_URL ?? 'http://localhost:8000' } },
  test: { include: ['tests/**/*.test.ts'] },
})
