import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// 後端 elens-backend 預設跑在 8000（ELENS_PORT 可改）
const backend = 'http://localhost:8000'

export default defineConfig({
  plugins: [vue()],
  // '/src' 由 Vite 以專案根目錄解析，不需要額外安裝 @types/node
  resolve: { alias: { '@': '/src' } },
  server: {
    port: 5173,
    // 本機開發：API 與 Swagger 代理到 backend
    proxy: { '/api': backend, '/docs': backend, '/openapi.json': backend },
  },
})
