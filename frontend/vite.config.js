import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath } from 'node:url'

// public/ 目录的绝对路径，供测试期的资源别名使用（见下方 test.alias）。
const publicDir = fileURLToPath(new URL('./public', import.meta.url))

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
  base: process.env.VITE_BASE_PATH || '/',
  plugins: [vue()],
  build: {
    chunkSizeWarningLimit: 750,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules/three')) {
            return 'vendor-three'
          }
          if (id.includes('node_modules/echarts') || id.includes('node_modules/zrender')) {
            return 'vendor-echarts'
          }
          if (id.includes('node_modules/')) {
            return 'vendor-core'
          }
        },
      },
    },
  },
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
    environmentOptions: {
      jsdom: {
        // 默认基地址是 file://，会让相对地址解析出 file:// 形式的 URL。
        // 给一个 http 基地址，使这类地址只是普通远端资源（jsdom 默认不取）。
        url: 'http://localhost/',
      },
    },
    // 把根路径资源映射到 public/。
    //
    // 组件里写 <img src="/logo.png">：开发与构建时 Vite 从 public/ 提供该文件，
    // 但测试期没有 dev server，Vite 会按文件系统根去解析，得到
    // file:///logo.png 并抛 "The argument 'filename' must be a file URL
    // object..."，导致整个测试文件在收集阶段就失败——注意失败发生在 import 期，
    // 与断言无关，看起来像"这个组件不能被测试"。
    //
    // 用别名统一处理，而不是逐个组件改写路径：Layout.vue 等同样用了这种写法，
    // 否则每加一个组件测试都会再踩一次。
    alias: [
      {
        find: /^\/([^/]+\.(?:png|jpe?g|gif|svg|webp|ico|mp4|webm|mp3|wav))$/,
        replacement: `${publicDir}/$1`,
      },
    ],
  }
})
