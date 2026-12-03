/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// GitHub Pages serves the site from /<repository>/.
export default defineConfig({
  base: process.env.SITE_BASE ?? "/",
  plugins: [react()],
  test: { environment: "jsdom" },
});
