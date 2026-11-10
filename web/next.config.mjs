/** @type {import('next').NextConfig} */
const nextConfig = {
  // the Docker image builds the self-contained server (DH_STANDALONE=1); a source checkout runs `next start` via `dh serve`
  output: process.env.DH_STANDALONE ? "standalone" : undefined,
  poweredByHeader: false,
};
export default nextConfig;
