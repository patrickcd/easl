import { defineConfig } from '@rsbuild/core';
import { pluginVue } from '@rsbuild/plugin-vue';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const Components = require('unplugin-vue-components/rspack');
const AutoImport = require('unplugin-auto-import/rspack');

export default defineConfig({
  plugins: [pluginVue()],
  html: {
    title: 'EASL Internal Dashboard',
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
        Components(),
        AutoImport({
          imports: ['vue', 'vue-router', 'pinia'],
          dts: true,
        }),
      ],
    },
  },
});
