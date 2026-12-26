import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { viteSingleFile } from "vite-plugin-singlefile";
// singlefile puts everything in one HTML file, so anyone can open it with a double-click
export default defineConfig({ plugins: [react(), viteSingleFile()] });
