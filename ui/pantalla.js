'use strict';
/* Pantalla completa en tablet y celular. Instalada como app, LIV ya se abre sin la barra del navegador; si el icono quedo como un acceso
   directo, arriba sale una banda con la direccion. Este boton la quita, y se recuerda: la vez siguiente basta con tocar la pantalla. */
const LivPantalla = (() => {
const LLAVE = 'liv-entera';
const guarda = v => { try{ v ? localStorage.setItem(LLAVE, '1') : localStorage.removeItem(LLAVE); }catch(e){} };
const guardada = () => { try{ return localStorage.getItem(LLAVE) === '1'; }catch(e){ return false; } };
const conBarra = () => document.fullscreenEnabled && matchMedia('(pointer: coarse)').matches
  && !matchMedia('(display-mode: standalone)').matches;
const pon = () => document.documentElement.requestFullscreen({navigationUI:'hide'}).then(() => true, () => false);
let boton = null;

function pinta(){
  const entera = !!document.fullscreenElement;
  boton.hidden = !entera && !conBarra();
  boton.title = entera ? 'Salir de pantalla completa' : 'Pantalla completa, sin la barra del navegador';
  boton.setAttribute('aria-label', boton.title);
  boton.setAttribute('aria-pressed', String(entera));
}
async function pulsa(){
  if(document.fullscreenElement){ guarda(false); await document.exitFullscreen(); }
  else if(await pon()) guarda(true);
  pinta();
}
function conecta(b){
  boton = b;
  b.onclick = pulsa;
  document.addEventListener('fullscreenchange', pinta);
  pinta();
  // El navegador solo lo concede con un toque de la persona: vale el primero, y si fue en el propio boton ya se encarga el.
  if(guardada() && conBarra()) document.addEventListener('click', e => {
    if(!document.fullscreenElement && !b.contains(e.target)) pon();
  }, {once:true});
}
return {conecta};
})();
if(typeof document !== 'undefined' && document.getElementById('entera')) LivPantalla.conecta(document.getElementById('entera'));
