import { defineConfig, js, ts } from '@rslint/core';

export default defineConfig([
  {
    ignores: ['src/client/**'],
    rules: {
      ...js.configs.recommended.rules,
      ...ts.configs.recommended.rules,
    },
  },
]);
