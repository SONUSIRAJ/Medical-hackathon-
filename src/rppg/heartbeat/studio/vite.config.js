import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import basicSsl from '@vitejs/plugin-basic-ssl';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const LAN_KEY_PATH = path.resolve(__dirname, '../../../../backend/runtime_data/certs/lan-key.pem');
const LAN_CERT_PATH = path.resolve(__dirname, '../../../../backend/runtime_data/certs/lan-cert.pem');

export default defineConfig(({ mode }) => {
  const useHttps = mode !== 'http';
  const hasLanCert = fs.existsSync(LAN_KEY_PATH) && fs.existsSync(LAN_CERT_PATH);
  const httpsConfig = useHttps
    ? hasLanCert
      ? {
          key: fs.readFileSync(LAN_KEY_PATH),
          cert: fs.readFileSync(LAN_CERT_PATH)
        }
      : true
    : undefined;

  return {
    base: './',
    plugins: [
      react(),
      tailwindcss(),
      ...(useHttps && !hasLanCert ? [basicSsl()] : [])
    ],
    build: {
      outDir: '../pulse-studio',
      emptyOutDir: true
    },
    server: {
      host: '0.0.0.0',
      port: 5173,
      strictPort: true,
      https: httpsConfig,
      proxy: {
        '/api': {
          target: 'https://127.0.0.1:8123',
          changeOrigin: true,
          secure: false,
          ws: true
        },
        '/ws': {
          target: 'https://127.0.0.1:8123',
          changeOrigin: true,
          secure: false,
          ws: true
        }
      }
    },
    worker: {
      format: 'es'
    }
  };
});
