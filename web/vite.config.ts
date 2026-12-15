import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
export default defineConfig({
  plugins: [vue()],
  server: {
    proxy: Object.fromEntries(
      ["ask", "file-search", "search", "traces", "source", "info", "runs"].map((x) => [
        "/" + x,
        "http://127.0.0.1:8765",
      ]),
    ),
  },
});

