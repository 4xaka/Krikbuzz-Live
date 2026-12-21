const cacheName='krikbuzz-shell-v1';
const shell=['/','/app.js','/style.css','/stadium.webp','/icon.svg','/400Regular.woff','/700Bold.woff','/manifest.webmanifest'];
self.addEventListener('install',e=>e.waitUntil(caches.open(cacheName).then(c=>c.addAll(shell)).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('krikbuzz-shell-')&&k!==cacheName).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{
  const url=new URL(e.request.url);
  if(url.origin!==location.origin || !shell.includes(url.pathname)) return;
  e.respondWith(fetch(e.request).catch(()=>caches.match(url.pathname)));
});
self.addEventListener('notificationclick',e=>{
  e.notification.close();
  e.waitUntil(clients.matchAll({type:'window'}).then(tabs=>tabs.length?tabs[0].focus():clients.openWindow('/')));
});
