import path from 'node:path'
import Vue from '@vitejs/plugin-vue'

import Unocss from 'unocss/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
import Components from 'unplugin-vue-components/vite'
import { defineConfig } from 'vite'

import VueRouter from 'vue-router/vite'

const djangoDev = 'http://localhost:8000'

// https://vitejs.dev/config/
export default defineConfig({
  resolve: {
    alias: {
      '~/': `${path.resolve(import.meta.dirname, 'src')}/`,
    },
  },

  css: {
    preprocessorOptions: {
      scss: {
        additionalData: `@use "~/styles/element/index.scss" as *;`,
      },
    },
  },

  optimizeDeps: {
    // The resolver injects these style imports when the theming page is first opened.
    include: [
      'element-plus/es/components/table/style/index',
      'element-plus/es/components/table-column/style/index',
    ],
  },

  build: {
    // Emit hashed assets to dist/static/ so the built index.html references
    // /static/... and Django's collectstatic (STATICFILES_DIRS points at
    // spa/dist/static) serves them — the same layout the rsbuild apps use.
    // Dev is unaffected: assets are still served from the vite dev server.
    assetsDir: 'static',
  },

  server: {
    // Proxy Django-served paths so `pnpm dev` works against a local backend.
    proxy: {
      '/api': djangoDev,
      '/attachments': djangoDev,
      '/easldb': djangoDev,
      '/field': djangoDev,
      '/login': djangoDev,
      '/logout': djangoDev,
      '/media': djangoDev,
      // Django-served pages still linked from the SPA (reports) until they
      // are migrated. Regex keys so they don't shadow the SPA's own /tasks,
      // /notes, /clients and /projects routes.
      '/reports': djangoDev,
      '/static': djangoDev,
    },
  },

  plugins: [
    Vue(),

    VueRouter({
      extensions: ['.vue', '.md'],
      dts: 'src/typed-router.d.ts',
    }),

    Components({
      // allow auto load markdown components under `./src/components/`
      extensions: ['vue', 'md'],
      // allow auto import and register components used in markdown
      include: [/\.vue$/, /\.vue\?vue/, /\.md$/],
      resolvers: [
        ElementPlusResolver({
          importStyle: 'sass',
        }),
      ],
      dts: 'src/components.d.ts',
    }),

    // https://github.com/antfu/unocss
    // see uno.config.ts for config
    Unocss(),
  ],

  ssr: {
    // TODO: workaround until they support native ESM
    noExternal: ['element-plus'],
  },
})
