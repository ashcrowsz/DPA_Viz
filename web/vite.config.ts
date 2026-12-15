import {defineConfig} from 'vite';

// No React plugin: its Babel peer conflicts with the Astryx CLI. esbuild compiles JSX directly.
export default defineConfig({
  esbuild: {jsx: 'automatic'},
  build: {outDir: 'dist', chunkSizeWarningLimit: 2000},
});
