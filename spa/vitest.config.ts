import path from 'node:path'
import { defineConfig } from 'vitest/config'

// Deliberately separate from vite.config.ts: unit tests need only the `~/`
// alias and a DOM-like environment. The app's vite config pulls in the Vue,
// router, UnoCSS and Element Plus plugins (and their dev-time `.d.ts`
// generation), none of which headless tests should touch — the suite is
// deliberately headless (issue #77), with no component mounting.
export default defineConfig({
  resolve: {
    alias: {
      '~/': `${path.resolve(import.meta.dirname, 'src')}/`,
    },
  },
  test: {
    environment: 'happy-dom',
  },
})
