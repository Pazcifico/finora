import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => ({
  plugins: [react(), ...(mode === "portfolio" ? [{
    name: "finora-portfolio",
    transformIndexHtml: {
      order: "pre" as const,
      handler: (html: string) => html.replace("/src/main.tsx", "/src/portfolioMain.tsx")
        .replace("</head>", `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'none'; base-uri 'none'; form-action 'none'"></head>`),
    },
  }] : [])],
  ...(mode === "portfolio" ? { publicDir: "portfolio-public", build: { outDir: "dist-portfolio" } } : {}),
  server: {
    port: 5173,
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/setupTests.ts",
    coverage: {
      reportsDirectory: "./coverage/vitest",
      include: ["src/**"],
      exclude: ["**/*.test.*", "**/setupTests.ts"],
    },
  },
}));
