import { createApp } from 'vue'

import App from './App.vue'
import './styles/main.css'

createApp(App).mount('#app')

// 只在正式版註冊：開發時 Vite 的模組不該被快取
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {
      // 註冊失敗只是沒有離線快取，App 照常可用
    })
  })
}
