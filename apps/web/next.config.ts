import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Production-safe: no external image domains until provenance-backed sources are confirmed
  images: {
    remotePatterns: [],
  },
  // Strict mode for catching React issues early
  reactStrictMode: true,
};

export default nextConfig;
