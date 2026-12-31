'use strict';
/* Los avisos en este aparato con LIV cerrada. Solo en la LIV del servidor: a la del PC no le hacen falta.
     LivAvisa.conecta({pide, aviso})   una vez, al abrir. `pide`: habla con el servidor; `aviso`: ensena algo con botones
     LivAvisa.tocados(abre)            `abre(id)` con el aviso por el que se ha entrado, y con los que se toquen despues. Da si hay uno ya
     LivAvisa.seccion({pide, crea, uno, avisa})   el apartado en Ajustes, «Nube y tablet» */
const LivAvisa = (() => {
const LLAVE = 'liv-avisos';
const guardado = () => { try{ return localStorage.getItem(LLAVE); }catch(e){ return '1'; } };
const guarda = v => { try{ localStorage.setItem(LLAVE, v); }catch(e){} };
/* En la app de Android los recibe ella, sin navegador (android/). Le contesta con el suceso «liv-app». */
const app = typeof LivApp === 'undefined' ? null : LivApp;
const deApp = (llave, pregunta) => new Promise((bien, mal) => {
  const acaba = e => {
    removeEventListener('liv-app', acaba); clearTimeout(tarda);
    if(!e || e.detail.error) mal(Error(e ? e.detail.error : 'Android no contesta. Vuelve a probar.')); else bien({...e.detail, toJSON:() => e.detail});
  };
  const tarda = setTimeout(acaba, 170000);
  addEventListener('liv-app', acaba);
  app.suscribe(llave, pregunta);
});
const puede = () => app ? app.puede() : 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
const deApple = () => /iPad|iPhone/.test(navigator.userAgent) || /Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1;
const bytes = t => Uint8Array.from(atob(t.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - t.length % 4) % 4)), c => c.charCodeAt(0));
const igual = (a, b) => a && a.byteLength === b.length && new Uint8Array(a).every((x, i) => x === b[i]);
const PORQUE_NO = () => app ? 'Este aparato no tiene los servicios de Google, que son quienes reparten los avisos.' : deApple() ? 'En iPhone y iPad solo se puede con LIV instalada: ábrela en Safari, pulsa Compartir y «Añadir a pantalla de inicio», y entra desde su icono.' : 'Este navegador no deja recibir avisos con LIV cerrada.';

async function suscribe(llave, pregunta = false){
  if(app) return deApp(llave, pregunta);
  await navigator.serviceWorker.register('/avisos-sw.js');
  const casa = await navigator.serviceWorker.ready, firma = bytes(llave);
  let suya = await casa.pushManager.getSubscription();
  if(suya && !igual(suya.options && suya.options.applicationServerKey, firma)){ await suya.unsubscribe(); suya = null; }
  return suya || casa.pushManager.subscribe({userVisibleOnly:true, applicationServerKey:firma});
}
async function sena(suya){
  const h = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(suya.endpoint)));
  return [...h].slice(0, 8).map(x => x.toString(16).padStart(2, '0')).join('');
}
/* Lo llama siempre un clic: sin el, el navegador no pregunta. */
async function pon(pide, estado, texto = true){
  if(!puede()) throw Error(PORQUE_NO());
  if(app){
    const suya = await suscribe(estado.llave, true);
    guarda('1');
    return pide({avisos:{pon:suya.toJSON(), texto, app:true}});
  }
  const permiso = await Notification.requestPermission();
  if(permiso !== 'granted') throw Error(permiso === 'denied' ? 'El navegador tiene los avisos de LIV bloqueados. Permítelos en los ajustes del sitio (el icono junto a la dirección, o los ajustes de la app) y vuelve a pulsar.' : 'Sin tu permiso no puedo avisarte aquí.');
  let suya;
  try{ suya = await suscribe(estado.llave); }
  catch(e){ throw Error('El navegador no ha podido ponerlos. Comprueba que hay internet y vuelve a probar.'); }
  guarda('1');
  return pide({avisos:{pon:suya.toJSON(), texto}});
}
async function quita(pide){
  guarda('0');
  if(app) app.olvida();
  try{ const casa = await navigator.serviceWorker.getRegistration('/'), suya = casa && await casa.pushManager.getSubscription(); if(suya) await suya.unsubscribe(); }catch(e){}
  return pide({avisos:{quita:true}});
}
/* El navegador cambia a veces la direccion de sus avisos, o el servidor su llave: al abrir LIV se ponen al dia. */
async function repasa(pide, estado){
  if(!estado.puesto || !puede() || !app && Notification.permission !== 'granted') return;
  const suya = await suscribe(estado.llave);
  if(await sena(suya) !== estado.a) await pide({avisos:{pon:suya.toJSON(), texto:estado.texto, app:!!app}});
}
async function barre(){
  if(document.visibilityState !== 'visible') return;
  if(app){ app.barre(); return; }
  try{ const casa = await navigator.serviceWorker.getRegistration('/'); if(casa) for(const n of await casa.getNotifications()) n.close(); }catch(e){}
}
/* Se queda apuntado hasta que se ha abierto: si en medio hay que poner el PIN, se abre despues. */
const TOCADO = 'liv-abre', OTRA_VEZ = [2000, 4000, 8000, 15000, 30000, 60000];      // recien despierto, un aparato tarda en tener red
function tocados(abre){
  // `abre` dice true si ya esta, false si hay que entrar antes, y null si no habia red: entonces se prueba otra vez, salvo que se haya tocado otro.
  let ultimo = '';
  const uno = async (id, vez = 0) => {
    ultimo = id;
    try{ sessionStorage.setItem(TOCADO, id); }catch(e){}
    const como = await abre(id, vez >= OTRA_VEZ.length);
    if(ultimo !== id) return;
    if(como) try{ sessionStorage.removeItem(TOCADO); }catch(e){}
    else if(como === null) setTimeout(() => { if(ultimo === id) uno(id, vez + 1); }, OTRA_VEZ[vez]);
  };
  if('serviceWorker' in navigator) navigator.serviceWorker.addEventListener('message', e => { if(e.data && typeof e.data.aviso === 'string') uno(e.data.aviso); });
  if(app) addEventListener('liv-aviso', e => uno(String(e.detail)));
  let ya = '';
  try{ ya = sessionStorage.getItem(TOCADO) || ''; }catch(e){}
  if(ya) uno(ya);
  return !!ya;
}
const NUEVA = 'liv-app-vista';
function vieja(ultima, aviso){               // se dice una vez por cada version
  let vista = '';
  try{ vista = localStorage.getItem(NUEVA) || ''; }catch(e){}
  if(!app || !ultima || app.version() >= ultima || vista === String(ultima)) return false;
  const deja = () => { try{ localStorage.setItem(NUEVA, String(ultima)); }catch(e){} aviso(''); };
  aviso('Hay una versión nueva de la app de Android. Se baja y se instala encima: no pierdes nada.', [{texto:'Descargarla', hace:() => { deja(); location.href = '/LIV.apk'; }}, {texto:'Ahora no', hace:deja}]);
  return true;
}
/* Por que un aviso no sonaria ahora mismo, y el boton que lo arregla. Lo sabe la app; las de antes de la 4 no. */
const MUDO = {
  apagados:['Las notificaciones de LIV están apagadas en los ajustes de Android.', 'Abrir ese ajuste'],
  canal:['El sonido de los avisos de LIV está quitado en los ajustes de Android.', 'Abrir ese ajuste'],
  silencio:['Este aparato está en silencio: ni suenan ni te los digo.', 'Abrir el sonido'],
  vibrar:['Este aparato está en vibrar: vibran, pero ni suenan ni te los digo.', 'Abrir el sonido'],
  molestar:['Este aparato está en «No molestar»: ni suenan ni te los digo.', 'Abrir el sonido'],
  volumen:['El volumen de las notificaciones está a cero, aunque el aparato no esté en silencio. Mientras siga así, sueno con el volumen de la alarma.', 'Subirlo'],
};
const mudo = () => { const que = app && app.mudo ? app.mudo() : ''; return MUDO[que] ? que : ''; };
const CALLA = 'liv-mudo';
function sin_sonido(aviso){                  // lo que nadie ha puesto a proposito se dice una vez; el silencio lo pone la persona
  const que = mudo();
  let dicho = '';
  try{ dicho = localStorage.getItem(CALLA) || ''; if(dicho && dicho !== que) localStorage.removeItem(CALLA); }catch(e){}
  if(!['apagados', 'canal', 'volumen'].includes(que) || dicho === que) return;
  const deja = () => { try{ localStorage.setItem(CALLA, que); }catch(e){} aviso(''); };
  aviso(MUDO[que][0], [{texto:MUDO[que][1], hace:() => { deja(); app.suena(que); }}, {texto:'Ahora no', hace:deja}]);
}
async function conecta({pide, aviso}){
  if(!puede()) return;
  document.addEventListener('visibilitychange', barre);
  barre();
  let estado;
  try{ const d = await pide({}); estado = d.avisos; if(vieja(d.app, aviso)) return; }catch(e){ return; }
  if(!estado) return;
  // Google ha cambiado la ficha de este aparato: se pide otra sin molestar a la persona, que ya dijo que si.
  if(app && !estado.puesto && guardado() === '1'){ app.olvida(); return suscribe(estado.llave).then(s => pide({avisos:{pon:s.toJSON(), texto:true, app:true}})).catch(() => {}); }
  if(estado.puesto){ sin_sonido(aviso); return repasa(pide, estado).catch(() => {}); }
  if(guardado() || !app && (Notification.permission === 'denied' || !matchMedia('(pointer: coarse)').matches)) return;      // se ofrece una vez, y en la tablet o el telefono
  aviso('¿Te aviso en este aparato aunque LIV esté cerrada? Recordatorios, citas y cuando acabe algo largo que me pidas.', [
    {texto:'Sí, avísame', hace:async () => { aviso('Un momento: los estoy poniendo. Si acabas de encender el aparato puede tardar un minuto.'); try{ await pon(pide, estado); aviso('Puesto. Se cambia en Ajustes, «Nube y tablet».'); }catch(e){ aviso(e.message); } }},
    {texto:'Ahora no', hace:() => { guarda('0'); aviso(''); }}]);
}

function seccion({estado, crea, uno, haz}){
  const s = crea('section');
  s.append(crea('h3', '', 'Avisos en este aparato'));
  if(!puede() && !estado.puesto){ s.append(crea('p', 'callado', PORQUE_NO())); return s; }
  const pie = crea('div', 'pr-botones');
  if(!estado.puesto){
    s.append(crea('p', 'callado', 'Te llegan aunque LIV esté cerrada: recordatorios, citas, correos nuevos, y cuando acabo algo largo o necesito tu clic. Van cifrados: quien los reparte (Google o Apple) no puede leerlos.'));
    pie.append(uno('Avisarme aquí', () => haz(p => pon(p, estado), 'Poniéndolos…'), true));
  }else{
    s.append(crea('p', '', estado.texto ? 'Puestos. Se lee de qué se trata, también con el aparato bloqueado si él lo permite.' : 'Puestos, sin decir de qué se trata hasta que abras LIV.'),
      crea('p', 'callado', estado.noche ? 'De 22:00 a 7:00 solo suenan recordatorios, citas y lo que me pediste. Lo demás espera a la mañana.' : 'Suenan a cualquier hora.'));
    pie.append(uno('Mandar uno de prueba', () => haz(p => p({avisos:{prueba:true}}), 'Mandándolo…'), true),
      uno(estado.texto ? 'No decir de qué se trata' : 'Decir de qué se trata', () => haz(p => p({avisos:{texto:!estado.texto}}), 'Guardándolo…')),
      uno(estado.noche ? 'Que suenen también de noche' : 'Que de noche esperen', () => haz(p => p({avisos:{noche:!estado.noche}}), 'Guardándolo…')),
      uno('Quitarlos', () => haz(quita, 'Quitándolos…')));
  }
  if(app && estado.puesto){
    const si = app.habla(), que = mudo();
    s.append(crea('p', 'callado', !si ? 'Los recordatorios suenan, pero no te los digo en voz alta.' : 'Los recordatorios te los digo en voz alta aunque LIV esté cerrada. Con el aparato en silencio, en vibrar o en «No molestar», no.'
      + (!que && app.callado() ? ' Ahora mismo está así: súbele el sonido para oírme.' : '')));
    if(que){ s.append(crea('p', 'mal', MUDO[que][0])); pie.append(uno(MUDO[que][1], () => app.suena(que))); }
    pie.append(uno(si ? 'No decirlos en voz alta' : 'Decirlos en voz alta', () => haz(p => { app.ponHabla(!si); return p({}); }, 'Guardándolo…')));
  }
  s.append(pie);
  return s;
}
return Object.freeze({conecta, seccion, tocados});
})();
