import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

// Second line of defence after React's escaping: even if markup got into the
// page, the browser would refuse inline scripts and any request to another site.
// A <meta> tag because Pages cannot set headers. Build only, because the dev
// server needs an inline script for hot reload.
const contentSecurityPolicy: Plugin = {
  name: "content-security-policy",
  apply: "build",
  transformIndexHtml: () => [
    {
      tag: "meta",
      attrs: {
        "http-equiv": "Content-Security-Policy",
        content: "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'",
      },
      injectTo: "head-prepend", // it only covers what comes after it
    },
  ],
};

// strictPort: fail if 3000 is taken, instead of quietly moving to 3001.
const server = { port: 3000, strictPort: true };

export default defineConfig({
  plugins: [react(), contentSecurityPolicy],
  base: "./", // relative paths work at / locally and at /ai-news-agent/ on Pages
  appType: "mpa", // a missing file is a 404, as on Pages, not index.html
  server,
  preview: server,
});
