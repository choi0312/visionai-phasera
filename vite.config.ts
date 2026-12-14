import { defineConfig } from "vite";
import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";

const proxy = { "/api": "http://127.0.0.1:8781" };
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5187,
    proxy,
    fs: {
      deny: [
        ".env",
        ".env.*",
        "**/*.{crt,pem}",
        "**/.git/**",
        "**/.local/**",
        "**/.venv/**",
        "**/server/**",
      ],
    },
    watch: { ignored: ["**/.local/**", "**/.venv/**", "**/server/**"] },
  },
  preview: { proxy },
  resolve: { alias: { "@": path.resolve(__dirname, "./src") } },
});
