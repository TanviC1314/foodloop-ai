import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // The client always calls /api; nginx does the same job in Docker.
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
