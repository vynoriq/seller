import { defineConfig } from 'vite';

export default defineConfig({
  base: '/',
  build: { outDir: '../vynoriq_seller/web', emptyOutDir: true, target: 'es2022', sourcemap: false },
  server: { proxy: { '/api': 'http://127.0.0.1:8730' } },
});
