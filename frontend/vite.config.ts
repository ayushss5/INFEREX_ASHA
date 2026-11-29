import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: "autoUpdate",
      manifest: {
        name: "Bolo ASHA", short_name: "Bolo ASHA", lang: "hi", start_url: "/", display: "standalone",
        background_color: "#FBF6EC", theme_color: "#22306B", icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml" }],
      },
      workbox: {
        // app shell + fonts are precached; the voice API itself is never cached (no offline AI is claimed)
        globPatterns: ["**/*.{js,css,html,woff2,svg}"],
        globIgnores: ["**/*vietnamese*", "**/*latin-ext*"],
        navigateFallback: "/index.html",
        navigateFallbackDenylist: [/^\/api\//, /^\/demo-audio\//],
        runtimeCaching: [
          { urlPattern: ({ url }) => !url.searchParams.has("service_check") &&
              /^\/api\/(capabilities|languages\/|demo\/|incentives|workers|visits$)/.test(url.pathname),
            handler: "NetworkFirst", options: { cacheName: "bolo-data", networkTimeoutSeconds: 4 } },
          { urlPattern: ({ url, request }) => !request.headers.has("range") &&
              (url.pathname.startsWith("/demo-audio/") ||
                (url.pathname.startsWith("/api/speak/") && url.searchParams.get("demo") === "1")),
            handler: "CacheFirst", options: { cacheName: "bolo-audio", expiration: { maxEntries: 200 } } },
        ],
      },
    }),
  ],
  server: { proxy: { "/api": "http://127.0.0.1:8080", "/demo-audio": "http://127.0.0.1:8080" } },
  test: { environment: "jsdom", include: ["tests/**/*.test.{ts,tsx}"], setupFiles: ["tests/setup.ts"] },
});
