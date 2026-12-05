import { defineConfig } from '@rsbuild/core';
import { pluginVue } from '@rsbuild/plugin-vue';
import { createRequire } from 'node:module';
import { VantResolver } from '@vant/auto-import-resolver';

const require = createRequire(import.meta.url);
const Components = require('unplugin-vue-components/rspack');
const AutoImport = require('unplugin-auto-import/rspack');

export default defineConfig({
  plugins: [pluginVue()],
  html: {
    title: 'EASL Field App',
  },
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        secure: false,
      },
    },
  },
  tools: {
    rspack: {
      plugins: [
        Components({ resolvers: [VantResolver()] }),
        AutoImport({
          imports: ['vue', 'vue-router', 'pinia'],
          resolvers: [VantResolver()],
          dts: true,
        }),
      ],
    },
  },
});
