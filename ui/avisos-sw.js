'use strict';
/* Lo unico de LIV que el navegador despierta con ella cerrada: ensena el aviso que llega del servidor y, al tocarlo, abre LIV
   en lo suyo: le dice a la ventana que aviso era, y ella pregunta que ensenar. No guarda nada ni se mete en lo que la pagina pide. */
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
const BOTONES = {hecha:'Hecha', luego:'En 10 minutos'};
const ventanas = () => self.clients.matchAll({type:'window', includeUncontrolled:true});
// Safari retira el permiso a quien recibe un aviso y no lo ensena.
const DE_APPLE = /AppleWebKit/.test(self.navigator.userAgent) && !/Chrome|Chromium|Edg/.test(self.navigator.userAgent);

self.addEventListener('push', e => {
  let d = {};
  try{ d = e.data.json(); }catch(x){}
  const texto = String(d.texto || 'Tienes un aviso. Abre LIV para verlo.'), id = String(d.id || 'liv');
  e.waitUntil(ventanas().then(hay => {
    if(!DE_APPLE && !/^prueba_/.test(id) && hay.some(v => v.visibilityState === 'visible' && new URL(v.url).pathname === '/liv')) return;      // ya lo esta viendo dentro
    return self.registration.showNotification(String(d.titulo || 'LIV'), {body:texto, tag:id, icon:'/icono-liv-192.png', badge:'/icono-aviso.png', lang:'es',
      actions:(Array.isArray(d.botones) ? d.botones : []).filter(b => BOTONES[b]).map(b => ({action:b, title:BOTONES[b]}))});
  }));
});
/* Un boton del aviso. Repetirlo no hace nada de mas: con la red floja, o LIV reiniciandose, se vuelve a probar. */
async function contesta(id, hace){
  let mal = 'No llego a LIV. Tócalo para abrirla.';
  for(const espera of [0, 2000, 8000]){
    if(espera) await new Promise(r => setTimeout(r, espera));
    try{
      const r = await fetch('/entra/aviso', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({id, hace})});
      if(r.ok) return;
      if(r.status < 500){ mal = (await r.json().catch(() => ({}))).error || mal; break; }
    }catch(x){}
  }
  await self.registration.showNotification('No lo he podido apuntar', {body:mal, tag:id, icon:'/icono-liv-192.png', badge:'/icono-aviso.png', lang:'es'});
}
self.addEventListener('notificationclick', e => {
  e.notification.close();
  if(BOTONES[e.action]) return e.waitUntil(contesta(String(e.notification.tag || ''), e.action));
  const id = String(e.notification.tag || ''), va = /^prueba_|^liv$|^$/.test(id) ? '' : id;
  e.waitUntil(ventanas().then(hay => {
    const v = hay.find(x => new URL(x.url).pathname === '/liv') || hay[0];
    if(!v) return self.clients.openWindow(va ? '/?aviso=' + encodeURIComponent(va) : '/');
    if(va) v.postMessage({aviso:va});
    return v.focus();
  }));
});
