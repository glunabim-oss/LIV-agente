'use strict';
/* Lo unico de LIV que el navegador despierta con ella cerrada: ensena el aviso que llega del servidor y, al tocarlo, abre LIV
   en lo suyo: le dice a la ventana que aviso era, y ella pregunta que ensenar. No guarda nada ni se mete en lo que la pagina pide. */
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
const ventanas = () => self.clients.matchAll({type:'window', includeUncontrolled:true});
// Safari retira el permiso a quien recibe un aviso y no lo ensena.
const DE_APPLE = /AppleWebKit/.test(self.navigator.userAgent) && !/Chrome|Chromium|Edg/.test(self.navigator.userAgent);

self.addEventListener('push', e => {
  let d = {};
  try{ d = e.data.json(); }catch(x){}
  const texto = String(d.texto || 'Tienes un aviso. Abre LIV para verlo.'), id = String(d.id || 'liv');
  e.waitUntil(ventanas().then(hay => {
    if(!DE_APPLE && !/^prueba_/.test(id) && hay.some(v => v.visibilityState === 'visible' && new URL(v.url).pathname === '/liv')) return;      // ya lo esta viendo dentro
    return self.registration.showNotification(String(d.titulo || 'LIV'), {body:texto, tag:id, icon:'/icono-liv-192.png', badge:'/icono-aviso.png', lang:'es'});
  }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const id = String(e.notification.tag || ''), va = /^prueba_|^liv$|^$/.test(id) ? '' : id;
  e.waitUntil(ventanas().then(hay => {
    const v = hay.find(x => new URL(x.url).pathname === '/liv') || hay[0];
    if(!v) return self.clients.openWindow(va ? '/?aviso=' + encodeURIComponent(va) : '/');
    if(va) v.postMessage({aviso:va});
    return v.focus();
  }));
});
