import { createPinia } from 'pinia'
import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'

// import "~/styles/element/index.scss";

// import ElementPlus from "element-plus";
// import all element css, uncommented next line
// import "element-plus/dist/index.css";

// or use cdn, uncomment cdn link in `index.html`

import { routes } from 'vue-router/auto-routes'
import App from './App.vue'

import '@fontsource-variable/inter'

import '~/styles/index.scss'

import 'uno.css'
// If you want to use ElMessage, import it.
import 'element-plus/theme-chalk/src/message.scss'
import 'element-plus/theme-chalk/src/message-box.scss'
import 'element-plus/theme-chalk/src/overlay.scss' // the modal class for message box

import '~/api' // configure the generated hey-api client (session auth + 401 redirect)

const app = createApp(App)

app.use(createPinia())
app.use(createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
}))
// app.use(ElementPlus)

app.mount('#app')
