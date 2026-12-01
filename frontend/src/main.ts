import { createApp } from 'vue'
import App from './App.vue'
import { initializeI18n } from './i18n'
import { router } from './router'
import { initializeEnergyStore } from './stores/energy'
import './styles/main.css'

initializeI18n()
initializeEnergyStore()

createApp(App).use(router).mount('#app')
