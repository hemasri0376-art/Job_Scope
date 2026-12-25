import fs from "node:fs";
import path from "node:path";
import type { NextConfig } from "next";

const hasFullExplorer =
  fs.existsSync(path.join(process.cwd(), "public/data/explorer-index.json")) &&
  fs.existsSync(path.join(process.cwd(), "public/data/explorer"));

const explorerMode =
  process.env.NEXT_PUBLIC_EXPLORER_MODE ?? (hasFullExplorer ? "full" : "aggregate");

const nextConfig: NextConfig = {
  output: "export",
  images: {
    unoptimized: true,
  },
  env: {
    NEXT_PUBLIC_EXPLORER_MODE: explorerMode,
  },
};

export default nextConfig;
