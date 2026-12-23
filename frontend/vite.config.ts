import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    // The installed phone worker only intercepts /assets. A new directory
    // lets the next page load past that worker.
    assetsDir: "cabinet",
    modulePreload: {
      // In WebKit a failed HTML modulepreload can keep failing on reload
      // without another request. Let the entry module import its dependencies.
      resolveDependencies: (_file, deps, { hostType }) => hostType === "html" ? [] : deps,
    },
  },
  server: {
    host: "0.0.0.0",
    port: 43123,
    strictPort: true,
    allowedHosts: true,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:43124",
        changeOrigin: true,
      },
    },
  },
})
