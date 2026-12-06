import { createApp } from 'vue'
import { createPinia } from 'pinia'
import './styles/app.css'
import App from './App.vue'
import { router } from './router'
import { i18n } from './i18n'
import { initTelegram } from './composables/useTelegram'
import { vCount, vReveal } from './directives/reveal'
import { vTilt } from './directives/tilt'

initTelegram()
document.documentElement.lang = i18n.global.locale.value

// Консоль на телефоне только с ?debug=1
if (new URLSearchParams(location.search).has('debug')) {
  import(/* @vite-ignore */ 'https://cdn.jsdelivr.net/npm/eruda' as string).then((m) => m.default.init()).catch(() => {})
}

createApp(App).use(createPinia()).use(router).use(i18n).directive('reveal', vReveal).directive('count', vCount).directive('tilt', vTilt).mount('#app')
