import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import svgr from 'vite-plugin-svgr'
import { visualizer } from 'rollup-plugin-visualizer'
import { compression } from 'vite-plugin-compression2'
import { VitePWA } from 'vite-plugin-pwa'
import path from 'path'
import { hushApiProxyTarget } from './e2e/hush-port'

export default defineConfig({
  plugins: [
    react(),
    svgr(),
    compression({
      algorithm: 'gzip',
      threshold: 1024,
      deleteOriginalAssets: false,
    }),
    visualizer({
      open: false,
      gzipSize: true,
      brotliSize: true,
      filename: 'stats.html',
      emitFile: false,
    }),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['favicon.svg', 'icons/*.png'],
      manifest: {
        name: '审计系统 v6',
        short_name: '审计系统',
        description: '智能审计工作平台 — 高效的企业审计管理系统',
        theme_color: '#1677ff',
        background_color: '#ffffff',
        display: 'standalone',
        scope: '/',
        start_url: '/',
        icons: [
          { src: '/icons/icon-192x192.png', sizes: '192x192', type: 'image/png' },
          { src: '/icons/icon-512x512.png', sizes: '512x512', type: 'image/png' },
          {
            src: '/icons/icon-512x512.png',
            sizes: '512x512',
            type: 'image/png',
            purpose: 'maskable',
          },
        ],
        shortcuts: [
          {
            name: '新建审计项目',
            short_name: '新建项目',
            description: '快速创建新的审计项目',
            url: '/projects/new',
            icons: [{ src: '/icons/icon-192x192.png', sizes: '192x192' }],
          },
          {
            name: '知识库搜索',
            short_name: '知识库',
            description: '搜索审计知识库',
            url: '/knowledge',
            icons: [{ src: '/icons/icon-192x192.png', sizes: '192x192' }],
          },
        ],
      },
      workbox: {
        maximumFileSizeToCacheInBytes: 3 * 1024 * 1024,
        globPatterns: ['**/*.{js,css,html,ico,png,svg,woff2}'],
        navigateFallback: '/index.html',
        navigateFallbackDenylist: [/^\/api/],
        runtimeCaching: [
          {
            urlPattern: /^https?:\/\/.*\/api\/v1\/.*/i,
            handler: 'NetworkFirst',
            options: {
              cacheName: 'api-cache',
              expiration: { maxEntries: 100, maxAgeSeconds: 60 * 5 },
              cacheableResponse: { statuses: [0, 200] },
              networkTimeoutSeconds: 10,
            },
          },
          {
            urlPattern: /^https?:\/\/.*\/api\/v1\/knowledge\/.*/i,
            handler: 'StaleWhileRevalidate',
            options: {
              cacheName: 'knowledge-cache',
              expiration: { maxEntries: 50, maxAgeSeconds: 60 * 60 * 24 },
              cacheableResponse: { statuses: [0, 200] },
            },
          },
          {
            urlPattern: /\.(?:png|jpg|jpeg|svg|gif|webp)$/,
            handler: 'CacheFirst',
            options: {
              cacheName: 'image-cache',
              expiration: { maxEntries: 60, maxAgeSeconds: 60 * 60 * 24 * 30 },
              cacheableResponse: { statuses: [0, 200] },
            },
          },
        ],
        cleanupOutdatedCaches: true,
        skipWaiting: true,
        clientsClaim: true,
      },
      devOptions: { enabled: false },
    }),
  ],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 5173,
    host: '127.0.0.1',
    proxy: {
      '/api': {
        // R-H25：目标端口不再写死。它与 e2e 的 globalSetup 共用 frontend/e2e/hush-port.ts 那一处供数，
        // 默认值仍是 http://localhost:8000（现有开发流程零变化）；换端口只准 HUSH_API_PORT=… 一处换。
        target: hushApiProxyTarget(),
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    target: 'es2020',
    chunkSizeWarningLimit: 1200,
    sourcemap: false,
    minify: 'esbuild',
    cssCodeSplit: true,
    reportCompressedSize: true,
    commonjsOptions: {
      transformMixedEsModules: true,
    },
    modulePreload: {
      resolveDependencies: (url, deps) => {
        return deps.filter(
          (dep) =>
            dep.includes('vendor-react') ||
            dep.includes('vendor-antd') ||
            dep.includes('index-')
        )
      },
    },
    rollupOptions: {
      output: {
        manualChunks(id) {
          // 业务模块分割 - 按功能模块独立打包（路由级 lazy import 已自动分割）
          if (id.includes('/src/modules/')) {
            const moduleMatch = id.match(/\/src\/modules\/([^/]+)\//)
            if (moduleMatch) {
              return `module-${moduleMatch[1]}`
            }
          }

          // 公共组件分割
          if (id.includes('/src/components/common/')) {
            return 'common-components'
          }

          // 工具函数分割
          if (id.includes('/src/utils/') || id.includes('/src/hooks/')) {
            return 'common-utils'
          }

          // node_modules 依赖分割
          if (!id.includes('node_modules')) return

          // Ant Design 全家桶合并为一个 chunk，避免循环依赖
          if (
            id.includes('antd') ||
            id.includes('@ant-design') ||
            id.includes('@rc-component') ||
            id.includes('rc-')
          ) {
            return 'vendor-antd'
          }

          if (id.includes('react-markdown') || id.includes('remark-') || id.includes('mdast') || id.includes('unist') || id.includes('micromark') || id.includes('decode-named') || id.includes('hast-') || id.includes('property-information') || id.includes('space-separated-tokens') || id.includes('comma-separated-tokens') || id.includes('vfile')) {
            return 'vendor-markdown'
          }
          if (id.includes('react-dom') || id.includes('react-router') || id.includes('scheduler') || id.includes('use-sync-external-store') || id.includes('react/') || id.includes('react')) {
            return 'vendor-react'
          }
          if (id.includes('recharts') || id.includes('d3-shape') || id.includes('d3-scale')) {
            return 'vendor-charts'
          }
          if (id.includes('dayjs') || id.includes('zustand') || id.includes('axios') || id.includes('zod')) {
            return 'vendor-utils'
          }
          if (id.includes('web-vitals')) {
            return 'vendor-metrics'
          }
        },
        chunkFileNames: 'assets/js/[name]-[hash].js',
        entryFileNames: 'assets/js/[name]-[hash].js',
        assetFileNames(assetInfo) {
          const ext = assetInfo.names?.[0]?.split('.').pop() ?? ''
          if (['css'].includes(ext)) return 'assets/css/[name]-[hash].[ext]'
          if (['woff', 'woff2', 'ttf', 'otf', 'eot'].includes(ext)) return 'assets/fonts/[name]-[hash].[ext]'
          if (['png', 'jpg', 'jpeg', 'gif', 'svg', 'webp', 'ico'].includes(ext)) return 'assets/img/[name]-[hash].[ext]'
          return 'assets/[name]-[hash].[ext]'
        },
      },
    },
  },
  test: {
    coverage: {
      provider: 'v8',
      reporter: ['text', 'json', 'html'],
      reportsDirectory: './coverage',
      exclude: ['node_modules/', 'e2e/', 'dist/'],
    },
  },
})
