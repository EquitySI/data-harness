/** @type {import('next').NextConfig} */
const nextConfig = {
  // the Docker image builds the self-contained server (DTH_STANDALONE=1); a source checkout runs `next start` via `dth web`
  output: process.env.DTH_STANDALONE || process.env.DH_STANDALONE ? "standalone" : undefined,
  outputFileTracingIncludes: { "/*": ["./address.mjs"] },      // src/dth/webstack.py starts the server of the image with it
  poweredByHeader: false,
};
export default nextConfig;
