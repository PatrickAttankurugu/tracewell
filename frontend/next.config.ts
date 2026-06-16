import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Standalone output for a small, self-contained production Docker image.
  output: "standalone",
};

export default nextConfig;
