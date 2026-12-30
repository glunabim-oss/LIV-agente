'use strict';
/* LIV en un telefono: que lo que se mira ocupe la pantalla.

     LivCelular.si()          si la ventana es la de un telefono
     LivCelular.ficha(que)    se ha abierto una cosa de la lista (un correo): ocupa el sitio de la lista; sin nada, vuelve la lista
     LivCelular.atras()       un paso atras; `false` si ya no queda ninguno. Es tambien el boton de Android (lo llama la app)
     LivCelular.arranca(m)    una vez. m = {vuelve(), escena()}

   Deja dicho en <body> lo que celular.css necesita: `celular`, `teclado` (con el teclado puesto, donde se escribe), `mas`
   (el resto de los modulos, desplegado) y `ficha`. */
const LivCelular = (() => {
const $ = id => document.getElementById(id);
const CABE = '(max-width:719px),(max-width:959px) and (max-height:480px)', TAPA = 120, GIRO = 40, BARRAS = 140;      // px: menos no es un teclado, ni un giro; lo que un movil gasta en barras, como mucho
const mide = typeof matchMedia === 'function' ? matchMedia(CABE) : {matches:false};
const en = document.body && document.body.dataset || {};
const pon = (que, valor) => { if(valor) en[que] = valor; else delete en[que]; };
let manos = null, espera = 0, vuelta = 0;
const posturas = [];                                                                        // de pie, tumbado: lo mas alto que se ha visto en cada una

const si = () => 'celular' in en;
function ficha(que){ pon('ficha', que); }

/* ---------- el teclado ---------- */
const escribe = e => !!e && (e.isContentEditable || e.tagName === 'TEXTAREA'
  || e.tagName === 'INPUT' && !/^(checkbox|radio|range|button|file|color|submit)$/.test(e.type));
const queda = () => typeof visualViewport === 'object' && visualViewport ? visualViewport.height*visualViewport.scale : innerHeight;
function teclado(){
  // La anchura puede bailar un punto al salir el teclado (1080 / 2,75 no es entero): eso no es girarlo.
  let postura = posturas.find(p => Math.abs(p.ancho - innerWidth) <= GIRO);
  const donde = document.activeElement;
  if(!postura){
    posturas.push(postura = {ancho:innerWidth, alto:0});
    // Medidas nuevas con algo a medio escribir (se cambia el tamano de letra, se gira): puede que el teclado ya este. Lo dice la pantalla.
    if(escribe(donde) && typeof screen === 'object' && Math.abs(screen.width - innerWidth) <= GIRO) postura.alto = screen.height - BARRAS;
  }
  postura.alto = Math.max(postura.alto, queda());
  const abierto = si() && escribe(donde) && postura.alto - queda() > TAPA;
  // Mientras se puede escribir se vuelve a mirar: el aviso de que ha cambiado el alto puede llegar antes que el alto.
  clearTimeout(vuelta);
  if(si() && escribe(donde)) vuelta = setTimeout(teclado, 500);
  const era = en.teclado;
  pon('teclado', !abierto ? '' : donde.id === 'busca' ? 'busca' : 'si');
  if(!abierto || era === en.teclado) return;
  clearTimeout(espera);                                                                     // que lo que se escribe no quede debajo
  espera = setTimeout(() => { if(document.activeElement === donde && donde.id !== 'busca' && donde.scrollIntoView) donde.scrollIntoView({block:'center'}); }, 60);
}

/* ---------- un paso atras ---------- */
const se_ve = e => !!e && !e.hidden && e.offsetParent !== null;
function atras(){
  const hojas = [...document.querySelectorAll('dialog[open]')], hoja = hojas[hojas.length - 1];
  if(hoja){
    if(hoja.className.includes('pestillo')) return false;                                   // sin el PIN no se entra
    if(hoja.dispatchEvent(new Event('cancel', {cancelable:true})) && hoja.open) hoja.close();
    return true;
  }
  if($('ajustes').open){ $('ajustes').open = false; return true; }
  if(en.mas){ pon('mas', ''); return true; }
  if(!manos) return false;
  for(const id of ['tareaCancela', 'rCierra', 'correoVuelve']) if(se_ve($(id))){ $(id).click(); return true; }
  const vuelve = [...document.querySelectorAll('.tema .cu-atras')].find(se_ve);
  if(vuelve){ vuelve.click(); return true; }
  if(manos.escena() === 'ella') return false;
  manos.vuelve();
  return true;
}

function cabe(){
  pon('celular', mide.matches ? 'si' : '');
  if(!mide.matches){ pon('mas', ''); pon('ficha', ''); }
  teclado();
}
function arranca(m){
  if(manos) return;
  manos = m;
  $('temasMas').onclick = () => { pon('mas', en.mas ? '' : 'si'); $('temasMas').setAttribute('aria-expanded', String(!!en.mas)); };
  document.addEventListener('click', e => {
    if(en.mas && !(e.target.closest && e.target.closest('#temasMas'))){ pon('mas', ''); $('temasMas').setAttribute('aria-expanded', 'false'); }
  });
  $('correoVuelve').onclick = () => ficha('');
  // En el navegador, el gesto de volver de Android es el del historial: se le da siempre un paso que dar.
  if(typeof LivApp === 'undefined' && typeof matchMedia === 'function' && matchMedia('(pointer: coarse)').matches){
    history.pushState({liv:1}, '');
    addEventListener('popstate', () => { if(atras()) history.pushState({liv:1}, ''); });
  }
}
if(mide.addEventListener) mide.addEventListener('change', cabe);
if(typeof visualViewport === 'object' && visualViewport) visualViewport.addEventListener('resize', teclado);
if(typeof addEventListener === 'function') addEventListener('resize', teclado);
document.addEventListener('focusin', () => setTimeout(teclado, 0));
document.addEventListener('focusout', () => setTimeout(teclado, 0));
cabe();
return Object.freeze({si, ficha, atras, arranca});
})();
