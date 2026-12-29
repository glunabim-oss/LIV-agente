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
  if(!r.ok){ const mal = Error(d.error || 'No se ha podido.'); mal.codigo = d.codigo; throw mal; }
  return d;
}
function pasa(clave){
  sessionStorage.setItem('liv-llave', clave);
  location.replace('/liv');
}
const comoSeLlama = () => /iPad/.test(navigator.userAgent) || /Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1 ? 'iPad'
  : /iPhone/.test(navigator.userAgent) ? 'iPhone' : /Android/.test(navigator.userAgent) ? (/Mobile/.test(navigator.userAgent) ? 'Teléfono' : 'Tablet') : 'Navegador';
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
$('cambia').onclick = () => { mal(''); pinta(true); };

(async () => {
  const dado = decodeURIComponent(location.hash.slice(1));
  if(dado){ $('codigo').value = dado; history.replaceState(null, '', '/'); }
  try{
    const e = await pide('estado');
    if(e.clave && !dado) pasa(e.clave);
    else pinta(!e.aparato || !!dado, e.aparato);
  }catch(x){ $('espera').textContent = x.message; }
})();
})();
