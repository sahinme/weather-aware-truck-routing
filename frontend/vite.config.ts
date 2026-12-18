import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The Django API runs on :8000 in development; in production Django serves the build.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
  build: {
    chunkSizeWarningLimit: 1500,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('maplibre-gl')) return 'maplibre'
          if (id.includes('@mui') || id.includes('@emotion')) return 'mui'
          return undefined
        },
      },
    },
  },
})
