import { defineConfig, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';

/** The Python server owns API routes and the existing canonical .html URLs.
 * Vite compiles the React shell in development without permanently editing
 * any HTML page. Production output replaces assets/react-shell.js in place.
 */
function monadDevelopmentEntry(): Plugin {
  return {
    name: 'monad-react-development-entry',
    apply: 'serve',
    transformIndexHtml(html) {
      return html.replace(
        /(<script\s+type="module"\s+src=")[^"\n]*assets\/react-shell\.js(?:\?[^"\n]*)?("\s*><\/script>)/g,
        '$1/documentation/src/main.tsx$2',
      );
    },
  };
}

export default defineConfig({
  plugins: [react(), monadDevelopmentEntry()],
  // Library-mode CommonJS React bundles must not leave Node process.env
  // references in browser assets; otherwise every React page fails at load.
  define: {'process.env.NODE_ENV': JSON.stringify('production')},
  base: '/documentation/',
  server: {
    host: '127.0.0.1',
    port: 5173,
    proxy: {
      '/__api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        configure(proxy) {
          // serve.py intentionally requires same-origin, loopback-only writes.
          // The dev server is another loopback port; make the proxy identify
          // itself to the API rather than disabling the backend's origin gate.
          const events = proxy as unknown as {
            on: (name: string, callback: (request: { setHeader: (key: string, value: string) => void },
              incoming: { method?: string; headers: { origin?: string } }) => void) => void;
          };
          events.on('proxyReq', (request, incoming) => {
            if (incoming.method === 'POST' && incoming.headers.origin === 'http://127.0.0.1:5173') {
              request.setHeader('Origin', 'http://127.0.0.1:8000');
            }
          });
        },
      },
      '/__live': 'http://127.0.0.1:8000',
    },
  },
  build: {
    outDir: 'assets',
    emptyOutDir: false,
    sourcemap: true,
    target: 'es2022',
    lib: {
      entry: 'src/main.tsx',
      name: 'MonadShell',
      formats: ['es'],
      fileName: () => 'react-shell.js',
      cssFileName: 'react-shell',
    },
  },
});
