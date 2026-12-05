import { createApp } from 'vue';
import { createPinia } from 'pinia';
import { Locale } from 'vant';
import enUS from 'vant/es/locale/lang/en-US';
import router from './router';
import App from './App.vue';
import 'vant/lib/index.css';
import './index.css';

Locale.use('en-US', enUS);

const pinia = createPinia();
const app = createApp(App);

app.use(pinia);
app.use(router);
app.mount('#root');
