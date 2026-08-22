import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5175,
    // Same-origin in the browser, so there is no CORS story to explain.
    proxy: { "/api": { target: "http://127.0.0.1:8002", changeOrigin: true } },
  },
});
