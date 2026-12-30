'use strict';
/* La entrada: dar de alta este aparato con un codigo, o entrar con su PIN. Lo que abre la ventana (la clave de esta vez) se deja en
   sessionStorage, que es donde la busca puente.js, y no pasa por la direccion. */
(() => {
const $ = id => document.getElementById(id);
let alta = false;

async function pide(ruta, dato = {}){
  let r;
  try{ r = await fetch('/entra/' + ruta, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(dato)}); }
  catch(e){ throw Error('No llego al servidor. Comprueba que hay internet.'); }
  const d = await r.json().catch(() => ({}));
  // Recien dado de alta: no hay una version de antes de la que decir que se ha actualizado (puente.js, «estrena»).
  if(r.ok && ruta === 'alta') try{ localStorage.setItem('liv-version', ''); }catch(e){}
  if(!r.ok){ const mal = Error(d.error || 'No se ha podido.'); mal.codigo = d.codigo; throw mal; }
  return d;
}
function pasa(clave){
  sessionStorage.setItem('liv-llave', clave);
  location.replace('/liv');
}
const comoSeLlama = () => /iPad/.test(navigator.userAgent) || /Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1 ? 'iPad'
  : /iPhone/.test(navigator.userAgent) ? 'iPhone' : /Android/.test(navigator.userAgent) ? (/Mobile/.test(navigator.userAgent) ? 'Teléfono' : 'Tablet')
  : /X11; Linux/.test(navigator.userAgent) && navigator.maxTouchPoints > 0 ? 'Tablet' : 'Navegador';      // en una tablet, Chrome puede presentarse como un ordenador
function pinta(nueva, nombre){
  alta = nueva;
  $('titulo').textContent = nueva ? 'Dar de alta este aparato' : 'Hola de nuevo';
  $('dice').textContent = nueva ? 'Pon el código que te ha dado LIV en tu PC (Ajustes, «Nube») o el servidor, y elige un PIN para este aparato.' : 'Pon el PIN de este aparato' + (nombre ? ' («' + nombre + '»).' : '.');
  $('quePin').textContent = nueva ? 'Un PIN nuevo, de seis cifras o más' : 'PIN';
  for(const c of ['cajaCodigo', 'cajaNombre', 'cajaOtro']) $(c).hidden = !nueva;
  $('cambia').hidden = nueva;
  $('entra').textContent = nueva ? 'Dar de alta y entrar' : 'Entrar';
  $('nombre').value = $('nombre').value || comoSeLlama();
  $('espera').hidden = true; $('hoja').hidden = false;
  (nueva && !$('codigo').value ? $('codigo') : $('pin')).focus();
}
function mal(texto){ $('mal').textContent = texto; $('mal').hidden = !texto; }

$('hoja').onsubmit = async e => {
  e.preventDefault();
  mal('');
  const pin = $('pin').value.trim();
  if(alta && pin !== $('otro').value.trim()){ mal('Los dos PIN no son iguales.'); return; }
  $('entra').disabled = true;
  const zona = Intl.DateTimeFormat().resolvedOptions().timeZone || '';
  try{
    pasa((await pide(alta ? 'alta' : 'pin', alta ? {codigo:$('codigo').value, nombre:$('nombre').value, pin, zona} : {pin, zona})).clave);
  }catch(x){
    $('entra').disabled = false; $('pin').value = $('otro').value = '';
    if(x.codigo === 'APARATO_NO' && !alta) pinta(true);
    mal(x.message);
  }
};
// Como app: con su icono, a pantalla completa y sin las barras del navegador. Dentro de ella ya no se ofrece.
const app = typeof LivApp !== 'undefined';
const enApp = () => app || ['fullscreen', 'standalone'].some(x => matchMedia('(display-mode: ' + x + ')').matches) || navigator.standalone === true;
function ofrece(){
  const cual = comoSeLlama();
  if(enApp() || cual === 'Navegador') return;
  // En iPhone y iPad la app no comparte nada con Safari: lo que se diera de alta antes habria que repetirlo.
  $('comoApp').textContent = cual === 'iPad' || cual === 'iPhone'
    ? 'Hazlo antes de poner el código: en Safari, pulsa Compartir y «Añadir a pantalla de inicio» (si te pregunta, deja encendido «Abrir como app web»). Luego abre LIV desde su icono y pon ahí el código.'
    : 'Abre el menú del navegador (⋮) y pulsa «Instalar app» o «Añadir a pantalla de inicio». Si te da a elegir, «Instalar», no «Crear acceso directo»: ese se abre con la barra del navegador. Luego ábrela desde su icono.';
  $('app').hidden = false;
}
let dada = false;                                 // este servidor tiene su app de Android, y es la que se ofrece
let puesta = null;                                // lo que da el navegador cuando se deja instalar con un boton
addEventListener('beforeinstallprompt', e => {
  e.preventDefault();
  if(enApp() || dada) return;
  puesta = e;
  $('comoApp').textContent = 'Con su icono y a pantalla completa, como cualquier otra.';
  $('instala').hidden = $('app').hidden = false;
});
$('instala').onclick = async () => {
  if(!puesta) return;
  const e = puesta; puesta = null; $('instala').hidden = true;
  await e.prompt();
  if((await e.userChoice).outcome !== 'accepted') ofrece();
};
addEventListener('appinstalled', () => { $('instala').hidden = true; $('comoApp').textContent = 'Instalada. Ábrela desde su icono.'; });
ofrece();
/* La app de Android de este servidor: un programa, no el navegador. Se ofrece en lugar de la otra. */
function deAndroid(suyo){
  if(enApp() || !/Teléfono|Tablet/.test(comoSeLlama())) return;       // en una tablet, Chrome puede presentarse como un ordenador
  dada = true; puesta = null; $('instala').hidden = true;
  $('tituloApp').textContent = 'LIV para Android';
  $('comoApp').textContent = 'Se instala como un programa: sin navegador alrededor, y te dice los recordatorios en voz alta aunque esté cerrada. Descárgala, abre el archivo y pulsa «Instalar». La primera vez Android te pide permiso para instalar desde el navegador. '
    + (suyo ? 'Luego vuelve aquí, entra con tu PIN y ve a Ajustes, «Nube y tablet»: desde ahí se pasa este aparato a la app.' : 'Luego abre LIV desde su icono y pon ahí el código.');
  $('bajaApp').hidden = $('app').hidden = false;
}

$('cambia').onclick = () => { mal(''); pinta(true); };

(async () => {
  // Se entra tocando un aviso: se deja apuntado cual, y la ventana lo abre al llegar (avisa.js).
  const deAviso = id => { try{ if(id) sessionStorage.setItem('liv-abre', id); }catch(e){} };
  deAviso(new URLSearchParams(location.search || '').get('aviso'));
  if(location.search) history.replaceState(null, '', '/' + location.hash);
  if(app) addEventListener('liv-aviso', e => deAviso(String(e.detail)));
  if('serviceWorker' in navigator) navigator.serviceWorker.addEventListener('message', e => deAviso(e.data && e.data.aviso));
  const dado = decodeURIComponent(location.hash.slice(1));
  if(dado){ $('codigo').value = dado; history.replaceState(null, '', '/'); }
  try{
    const e = await pide('estado');
    if(e.app) deAndroid(e.aparato);
    if(e.clave && !dado) pasa(e.clave);
    else pinta(!e.aparato || !!dado, e.aparato);
  }catch(x){ $('espera').textContent = x.message; }
})();
})();
