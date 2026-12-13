"use strict";
const CACHE_NAME = "ghar-ka-khana-v7";
const APP_ASSETS = [
  "/",
  "/order/",
  "/manifest.json",
  "/static/meals/site.css?v=7",
  "/static/meals/offline-manager.js?v=3",
  "/static/meals/order.js?v=3",
  "/static/meals/dispatch.js?v=3",
  "/static/meals/ledger.js?v=3",
  "/static/meals/icon.svg",
  "/static/meals/logo.jpg"
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_ASSETS)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))))
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;

  if (url.pathname === "/api/menu/") {
    event.respondWith(
      fetch(request).then(async (response) => {
        if (response.ok) {
          const cache = await caches.open(CACHE_NAME);
          await cache.put(request, response.clone());
        }
        return response;
      }).catch(() => caches.match(request))
    );
    return;
  }
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/admin/")) return;
  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request).then(async (response) => {
        if (response.ok && ["/", "/order/", "/ledger/", "/dispatch/"].includes(url.pathname)) {
          const cache = await caches.open(CACHE_NAME);
          await cache.put(request, response.clone());
        }
        return response;
      }).catch(() => caches.match(request).then((cached) => cached || caches.match("/")))
    );
    return;
  }
  if (url.pathname.startsWith("/static/")) {
    event.respondWith(caches.match(request).then((cached) => cached || fetch(request)));
  }
});
