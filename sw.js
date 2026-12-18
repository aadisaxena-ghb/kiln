// Network first for Kiln's own files (so deploys show up), cache first for CDN libraries and fonts.
const V = 'kiln-b-5', SHELL = ['./', 'index.html', 'style.css', 'app.js', 'pet.js', 'config.js', 'manifest.webmanifest', 'icon-192.png'];
const CDN = /^(cdn\.jsdelivr\.net|cdnjs\.cloudflare\.com|unpkg\.com|fonts\.(googleapis|gstatic)\.com)$/;
const keep = (r, x) => { if (x.ok || x.type === 'opaque') { const k = x.clone(); caches.open(V).then(c => c.put(r, k)); } return x; };
self.addEventListener('install', e => e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url), same = u.origin === location.origin;
  if (r.method !== 'GET' || (!same && !CDN.test(u.hostname))) return;
  e.respondWith(same
    ? fetch(r).then(x => keep(r, x)).catch(() => caches.match(r).then(m => m || caches.match('index.html')))
    : caches.match(r).then(m => m || fetch(r).then(x => keep(r, x))));
});
