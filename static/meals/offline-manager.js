(function () {
  "use strict";
  const DB_NAME = "ghar-ka-khana";
  const DB_VERSION = 1;
  const QUEUE_STORE = "queue";
  const CACHE_STORE = "snapshots";
  const badge = document.getElementById("sync-status");

  function createRequestId() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") return window.crypto.randomUUID();
    const bytes = new Uint8Array(16);
    if (window.crypto && typeof window.crypto.getRandomValues === "function") {
      window.crypto.getRandomValues(bytes);
    } else {
      for (let i = 0; i < bytes.length; i += 1) bytes[i] = Math.floor(Math.random() * 256);
    }
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  }

  function openDb() {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open(DB_NAME, DB_VERSION);
      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains(QUEUE_STORE)) {
          db.createObjectStore(QUEUE_STORE, { keyPath: "id" });
        }
        if (!db.objectStoreNames.contains(CACHE_STORE)) {
          db.createObjectStore(CACHE_STORE, { keyPath: "key" });
        }
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  }

  async function store(storeName, mode, action) {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const transaction = db.transaction(storeName, mode);
      const request = action(transaction.objectStore(storeName));
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
      transaction.oncomplete = () => db.close();
      transaction.onerror = () => reject(transaction.error);
    });
  }

  async function csrfToken() {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  async function updateBadge() {
    if (!badge) return;
    const count = await store(QUEUE_STORE, "readonly", (items) => items.count());
    badge.classList.toggle("offline", !navigator.onLine);
    badge.classList.toggle("pending", count > 0);
    badge.textContent = !navigator.onLine ? "Offline" : count ? `Sync pending · ${count}` : "Online";
  }

  async function cacheSnapshot(key, value) {
    return store(CACHE_STORE, "readwrite", (items) => items.put({ key, value, savedAt: Date.now() }));
  }

  async function clearPrivateCache() {
    await store(CACHE_STORE, "readwrite", (items) => items.delete("dashboard"));
    const cacheNames = await caches.keys();
    for (const cacheName of cacheNames.filter((name) => name.startsWith("ghar-ka-khana-"))) {
      const cache = await caches.open(cacheName);
      const requests = await cache.keys();
      await Promise.all(requests.filter((request) => {
        const path = new URL(request.url).pathname;
        return path === "/ledger/" || path === "/dispatch/";
      }).map((request) => cache.delete(request)));
    }
  }

  async function getSnapshot(key) {
    const result = await store(CACHE_STORE, "readonly", (items) => items.get(key));
    return result && result.value;
  }

  async function enqueue(endpoint, payload, kind) {
    const id = payload.client_request_id || createRequestId();
    const item = {
      id, endpoint, payload: { ...payload, client_request_id: id }, kind,
      userId: window.KHANA_USER_ID || "public", createdAt: Date.now()
    };
    await store(QUEUE_STORE, "readwrite", (items) => items.put(item));
    await updateBadge();
    if (navigator.onLine) flush();
    return id;
  }

  async function flush() {
    if (!navigator.onLine) return;
    const queue = await store(QUEUE_STORE, "readonly", (items) => items.getAll());
    for (const item of queue.sort((a, b) => a.createdAt - b.createdAt)) {
      if (["assignment", "payment"].includes(item.kind) && item.userId !== (window.KHANA_USER_ID || "public")) continue;
      try {
        const response = await fetch(item.endpoint, {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-CSRFToken": await csrfToken() },
          body: JSON.stringify(item.payload)
        });
        const contentType = response.headers.get("content-type") || "";
        if (!response.ok || !contentType.includes("application/json")) {
          if (response.status === 401 || response.status === 403 || !navigator.onLine) break;
          console.warn("Queued action was rejected; keeping it for retry.", item.kind, response.status);
          break;
        }
        const result = await response.json();
        if (!result.ok) {
          console.warn("Queued action needs attention and was retained.", item.kind, result.error);
          if (response.status === 409) {
            document.dispatchEvent(new CustomEvent("khana:sync-conflict", { detail: { ...item, error: result.error } }));
          }
          break;
        }
        await store(QUEUE_STORE, "readwrite", (items) => items.delete(item.id));
        document.dispatchEvent(new CustomEvent("khana:sync-success", { detail: { ...item, result } }));
      } catch (error) {
        console.info("Offline queue will retry when the connection is restored.", error);
        break;
      }
    }
    await updateBadge();
  }

  async function warmSnapshots() {
    if (!navigator.onLine) return;
    const snapshotUrls = [["menu", "/api/menu/"]];
    if (window.KHANA_USER_ID && window.KHANA_USER_ID !== "public") {
      snapshotUrls.push(["dashboard", "/api/dashboard/"]);
    }
    for (const [key, url] of snapshotUrls) {
      try {
        const response = await fetch(url, { credentials: "same-origin" });
        if (response.ok && (response.headers.get("content-type") || "").includes("application/json")) {
          await cacheSnapshot(key, await response.json());
        }
      } catch (error) {
        console.info(`Could not refresh ${key} snapshot.`, error);
      }
    }
  }

  async function flushNotifications() {
    if (!navigator.onLine || !window.KHANA_USER_ID || window.KHANA_USER_ID === "public") return;
    try {
      await fetch("/api/notifications/flush/", {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRFToken": await csrfToken() }
      });
    } catch (error) {
      console.info("WhatsApp outbox will retry on the next connection.", error);
    }
  }

  document.querySelectorAll("[data-en][data-ur]").forEach((element) => {
    if (document.documentElement.lang === "ur") element.textContent = element.dataset.ur;
  });
  window.KhanaOffline = { enqueue, flush, cacheSnapshot, getSnapshot, updateBadge, clearPrivateCache, createRequestId };
  window.addEventListener("online", () => { updateBadge(); flush(); warmSnapshots(); flushNotifications(); });
  window.addEventListener("offline", updateBadge);
  window.addEventListener("load", () => { updateBadge(); flush(); warmSnapshots(); flushNotifications(); });
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch((error) => console.warn("Service worker registration failed.", error));
  }
})();
