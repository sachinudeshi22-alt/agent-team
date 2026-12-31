import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// SITE=1 builds the read-only copy that lib/site.py puts online.
const site = !!process.env.SITE;
export default defineConfig({ plugins: [react()], define: { __SITE__: site }, ...(site && { base: './', build: { outDir: '../docs/room', emptyOutDir: true } }) });
