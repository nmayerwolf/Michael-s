import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));

/** @type {import('next').NextConfig} */
const nextConfig = {
  // Fija la raiz de Turbopack en /web (evita tomar un package-lock de otra carpeta).
  turbopack: { root: here },
};
export default nextConfig;
