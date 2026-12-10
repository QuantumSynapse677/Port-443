import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// The API runs on :8000; allowedHosts lets a phone open the app through an ngrok HTTPS tunnel (cameras need HTTPS).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173, allowedHosts: true, proxy: { "/api": "http://localhost:8000" } },
});
