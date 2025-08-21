// Minimal service worker to avoid 404s during development
self.addEventListener('install', event => {
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener('fetch', event => {
  // Pass through - don't cache by default in dev
  event.respondWith(fetch(event.request));
});
