import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

const aiApiTarget = process.env.VITE_AI_API_TARGET || 'http://127.0.0.1:8000'
const javaApiTarget = process.env.VITE_JAVA_API_TARGET || 'http://127.0.0.1:8080'

const preserveSseHeaders = (proxyRes, req) => {
  if (req.url && req.url.includes('/stream')) {
    proxyRes.headers['cache-control'] = 'no-cache'
    proxyRes.headers.connection = 'keep-alive'
    delete proxyRes.headers['content-encoding']
  }
}

export default defineConfig({
  plugins: [vue()],
  server: {
    proxy: {
      '/api/v1': {
        target: aiApiTarget,
        changeOrigin: true,
        configure: (proxy, options) => {
          proxy.on('error', (err) => {
            console.log('AI proxy error:', err)
          })
          proxy.on('proxyReq', (proxyReq, req) => {
            console.log('AI proxy request:', req.method, req.url, '->', options.target + req.url)
          })
          proxy.on('proxyRes', preserveSseHeaders)
        }
      },
      '/api': {
        target: javaApiTarget,
        changeOrigin: true,
        configure: (proxy, options) => {
          proxy.on('error', (err) => {
            console.log('Java proxy error:', err)
          })
          proxy.on('proxyReq', (proxyReq, req) => {
            console.log('Java proxy request:', req.method, req.url, '->', options.target + req.url)
          })
          proxy.on('proxyRes', preserveSseHeaders)
        }
      }
    }
  },
  test: {
    environment: 'jsdom',
  }
})
