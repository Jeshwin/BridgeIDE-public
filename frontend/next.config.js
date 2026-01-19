/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'standalone',
  reactStrictMode: true,
  // Allow connections to backend services
  async rewrites() {
    return [
      {
        source: '/api/racketeer/:path*',
        destination: 'http://racketeer:3333/:path*',
      },
      {
        source: '/api/doorman/:path*',
        destination: 'http://doorman:3334/:path*',
      },
      {
        source: '/api/foundry/:path*',
        destination: 'http://foundry:3335/:path*',
      },
    ];
  },
};

module.exports = nextConfig;
