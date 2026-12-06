import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Vendoloop uses 5174 (frontend) and 8001 (Django) so it can run next to other projects.
    port: 5174,
    strictPort: true,
    // In dev, send /api/* to Django. In production a Vercel rewrite does the same job,
    // so the frontend and API always share one host (cookies + tenant lookup work).
    proxy: {
      '/api': { target: 'http://localhost:8001', changeOrigin: false },
    },
  },
})
