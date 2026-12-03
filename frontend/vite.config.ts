/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// 개발 서버의 /api 요청은 백엔드(`uv run agent-adoption serve --port 8000`)로 넘긴다.
// 다른 주소면 환경변수 API_TARGET으로 바꾼다.
const apiTarget = process.env.API_TARGET ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  build: {
    // 작은 글꼴 조각이 CSS에 base64로 박히면(기본 4KB 미만) 첫 화면이 쓰지도 않는 글자를 받는다.
    // 파일로 두면 브라우저가 화면에 나온 글자의 조각만 받는다.
    assetsInlineLimit: 0,
  },
  server: {
    port: 5173,
    proxy: {
      "/api": { target: apiTarget, changeOrigin: true },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
