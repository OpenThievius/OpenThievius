// SPDX-License-Identifier: AGPL-3.0-or-later
import { svelte } from '@sveltejs/vite-plugin-svelte';
import { defineConfig } from 'vite';

import tauriConfig from './tauri.conf.json';

export default defineConfig({
  plugins: [svelte()],
  define: { __LAUNCHER_VERSION__: JSON.stringify(tauriConfig.version) },
  clearScreen: false,
  server: {
    host: '127.0.0.1',
    port: 1420,
    strictPort: true,
    watch: {
      ignored: ['**/src-tauri/**', '**/target/**']
    }
  }
});
