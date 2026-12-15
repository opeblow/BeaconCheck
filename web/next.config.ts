import type { NextConfig } from "next";

if (process.env.NODE_ENV === "production" && process.env.TRAVERSE_ENV === "development") {
  throw new Error("Production builds refuse TRAVERSE_ENV=development.");
}

const nextConfig: NextConfig = {
  output: "standalone",
  devIndicators: false,
};

export default nextConfig;
