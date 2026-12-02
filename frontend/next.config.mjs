/** @type {import('next').NextConfig} */

// The five frontend/public/*.html files are archived single-file prototypes that keep
// bookings, payments and sessions in browser memory (docs/audits/ARCHIVE_PARITY_AUDIT_2026-11-26.md).
// Redirects run before Next.js serves /public files, so these URLs now land on the real,
// API-backed routes instead of exposing simulated checkout and owner dashboards.
const legacyPrototypeRedirects = [
  ['/public-marketplace.html', '/'],
  ['/interactive-marketplace.html', '/'],
  ['/customer-portal.html', '/customer-portal'],
  ['/vendor-portal.html', '/vendor-portal'],
  ['/owner-admin-portal.html', '/owner-admin-portal'],
].map(([source, destination]) => ({ source, destination, permanent: false }));

const nextConfig = {
  reactStrictMode: true,
  output: 'standalone',
  async redirects() {
    return legacyPrototypeRedirects;
  },
};

export default nextConfig;
