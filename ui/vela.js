'use strict';
/* Mientras se habla con LIV desde una tablet o un celular:
   - la pantalla no se apaga: con ella apagada el navegador deja de oir a media frase;
   - si la persona se va a otra app o apaga la pantalla, el microfono se cierra: ni se queda oyendo ni gastando.
   En un ordenador no hace nada de esto: alli LIV se usa con su ventana detras de las demas.
     LivVela.empieza(seFue)   al abrir la conversacion. seFue(): lleva un rato fuera, hay que cerrar el microfono
     LivVela.acaba()          al colgar
     LivVela.sinMicro()       como dar permiso al microfono, segun donde este */
const LivVela = (() => {
const FUERA = window.LIV_FUERA || 15000;      // contestar un aviso y volver no la corta; irse, si
const app = typeof LivApp === 'undefined' ? null : LivApp;          // la app de Android: con lapiz o raton no se declara tactil, y su pagina no puede pedir la pantalla
const deMano = () => !!app || typeof matchMedia === 'function' && matchMedia('(pointer: coarse)').matches;
let vez = 0, seFue = null, luz = null, reloj = null, desde = 0;

const apaga = () => { if(app) app.despierta(false); if(luz){ luz.release().catch(() => {}); luz = null; } };
// El navegador la suelta solo al esconder la pagina: por eso se vuelve a pedir al volver.
function enciende(){
  if(app){ app.despierta(true); return; }
  if(!navigator.wakeLock || document.visibilityState === 'hidden') return;
  const mia = vez;
  navigator.wakeLock.request('screen').then(l => { if(mia === vez && seFue){ apaga(); luz = l; } else l.release().catch(() => {}); }, () => {});
}
function mira(){
  if(!seFue) return;
  clearTimeout(reloj);
  if(document.visibilityState === 'hidden'){ desde = desde || Date.now(); reloj = setTimeout(fuera, FUERA); }
  // Con la pagina escondida el navegador puede frenar el reloj: al volver se echa la cuenta.
  else if(desde && Date.now() - desde >= FUERA) fuera();
  else { desde = 0; enciende(); }
}
function fuera(){ const f = seFue; if(f) f(); }
function empieza(alIrse){
  acaba();
  if(!deMano()) return;
  seFue = alIrse;
  mira();
}
function acaba(){ vez++; seFue = null; desde = 0; clearTimeout(reloj); apaga(); }
if(document.addEventListener){
  document.addEventListener('visibilitychange', mira);
  document.addEventListener('freeze', fuera);           // la va a parar del todo: ahora o nunca
}

const sinMicro = () => app ? 'No tengo permiso para usar el micrófono. Dámelo en los Ajustes de Android: Aplicaciones, LIV, Permisos, Micrófono.' : deMano()
  ? 'No tengo permiso para usar el micrófono. En Chrome: ⋮, Configuración, Configuración de sitios, Micrófono, y permite la dirección de LIV. Si ya está permitida, '
    + 'mira en los ajustes de este aparato que Chrome pueda usar el micrófono.'
  : 'No tengo permiso para usar el micrófono. Dáselo a esta ventana en el candado de la barra de direcciones.';
return {empieza, acaba, deMano, sinMicro};
})();
