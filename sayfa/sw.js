// Uygulama olarak yüklenebilmesi için basit servis çalışanı; veriler her zaman ağdan gelir.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", e => e.respondWith(fetch(e.request)));
