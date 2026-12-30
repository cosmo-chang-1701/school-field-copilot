import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [tailwindcss(), react()],
  server: {
    proxy: {
      // 字串簡寫會把 Host 改寫成目標位址，後端比對 Origin 時會誤擋區網 IP 開啟的頁面。
      "/api": { target: "http://127.0.0.1:8000", changeOrigin: false },
    },
  },
});
