import type { NextConfig } from "next";
import path from "node:path";
import { fileURLToPath } from "node:url";

if (process.env.NODE_ENV === "production" && process.env.TRAVERSE_ENV === "development") {
  throw new Error("Production builds refuse TRAVERSE_ENV=development.");
}

const nextConfig: NextConfig = {
  output: "standalone",
  devIndicators: false,
  turbopack: { root: path.dirname(fileURLToPath(import.meta.url)) },
};

export default nextConfig;
