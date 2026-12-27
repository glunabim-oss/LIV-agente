'use strict';
/* LIV en video: lo que se ve de ella son clips grabados desde su dibujo (ui/clip-*.webm), y aqui se
   decide cual toca. Espera, escucha, piensa y habla; y habla solo mientras suena su voz: en cuanto
   calla, para, aunque el turno siga abierto.

   Los labios no calcan las palabras: los clips de hablar son siempre los mismos movimientos.

   Los clips empiezan y acaban en el mismo cuadro, el dibujo: por eso uno sigue a otro sin que se
   note. Los de hablar van recortados a lo que habla, y ahi, como cuando hay que cortar a medias (deja
   de hablar, le hablas), lo tapa que el nuevo entre fundido encima.

   Hacia fuera es una figura mas de LivCara (ver LivCara.cuerpo en ui/cara.js): recibe el estado y
   cuanto suena la voz, y nada mas. Si los clips no llegan o no se pueden ver, sigue el retrato. */
const LivVideo = (() => {
/* Que clips hay para cada cosa. Si hay varios, se turnan. El primero de la espera es el que hace falta
   para ocupar el sitio del retrato; los demas se suman segun llegan, y mientras, espera. */
const CLIPS = {
  espera: ['/clip-espera.webm', '/clip-espera2.webm', '/clip-oye.webm'],
  oye:    ['/clip-oye.webm'],
  piensa: ['/clip-piensa.webm'],
  habla:  ['/clip-habla.webm', '/clip-habla2.webm'],
};
// Lo que hace si se lo piden. Los nombres son los de GESTOS en nucleo/herramientas.py.
const GESTOS = {
  asiente: '/clip-asiente.webm',
  sonrie:  '/clip-sonrie.webm',
};
const SUENA = .035;                      // por debajo de esto, su voz no suena
const CALLA = .32;                       // segundos sin sonar para darla por callada: entre palabras no se para
const FUNDE = .18;                       // lo que tarda un clip en entrar encima de otro
const PULSO = 40;                        // cada cuanto se mira si toca cambiar, en milesimas

const caja = document.getElementById('clips');
const CALMA = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const videos = {};                       // ruta -> <video>, los que ya se pueden ver
let fase = 'espera', nivel = 0, sono = -9, gesto = '';
let puesto = null, que = '', capa = 0, cambio = -9, viva = false;
const reloj = () => performance.now()/1000;

const suena = () => fase === 'habla' && reloj() - sono < CALLA;
// Lo que tendria que estar haciendo ahora mismo. Con el turno abierto pero sin voz, espera; y si aun no
// ha empezado a sonar, sigue pensando: pasar por la espera serian dos cambios seguidos.
function toca(){
  if(gesto) return gesto;
  const quiere = fase === 'habla' ? (suena() ? 'habla' : sono < 0 && que === 'piensa' ? 'piensa' : 'espera') : fase;
  return listos(quiere).length ? quiere : 'espera';
}
const listos = cual => (GESTOS[cual] ? [GESTOS[cual]] : CLIPS[cual] || []).filter(ruta => videos[ruta]);
// El siguiente de los suyos: si hay mas de uno, no el que se acaba de ver.
function escoge(cual){
  const hay = listos(cual), otros = hay.filter(ruta => videos[ruta] !== puesto);
  const de = otros.length ? otros : hay;
  return videos[de[Math.floor(Math.random()*de.length)]] || null;
}
function anda(video){
  if(document.hidden || CALMA && que === 'espera') return;       // con «menos movimiento», en espera se queda quieta
  const va = video.play();
  if(va && va.catch) va.catch(() => {});                         // la corto otro cambio: no pasa nada
}
function pon(cual){
  const nuevo = escoge(cual);
  if(!nuevo) return;
  const antes = puesto;
  if(nuevo === antes && !antes.ended){ que = cual; return; }      // ya se esta viendo: que siga
  que = cual;
  try{ nuevo.currentTime = 0; }catch(e){}
  if(nuevo !== antes){
    puesto = nuevo; cambio = reloj();
    nuevo.style.transition = 'none'; nuevo.style.opacity = antes ? '0' : '1'; nuevo.style.zIndex = String(++capa);
    void nuevo.offsetWidth;                                       // que el fundido salga de cero
    nuevo.style.transition = 'opacity ' + FUNDE + 's linear'; nuevo.style.opacity = '1';
    // El de debajo sigue hasta quedar tapado: parado a medio fundir se notaria.
    // Y se rebobina ya, para que al volver no asome por donde iba.
    if(antes) setTimeout(() => {
      if(puesto === antes) return;
      antes.pause(); antes.style.opacity = '0';
      try{ antes.currentTime = 0; }catch(e){}
    }, FUNDE*1000 + 60);
  }
  anda(nuevo);
}
function mira(){
  if(!viva || document.hidden || reloj() - cambio < FUNDE + .08) return;
  const cual = toca();
  if(cual !== que) pon(cual);
}
function acaba(video){                                            // ha llegado al final: otra vez, u otro de los suyos
  if(video !== puesto) return;
  gesto = '';
  pon(toca());
}

const motor = Object.freeze({
  estado(nueva){
    if(nueva === 'habla' && fase !== 'habla') sono = -9;          // lo que sonara antes no era su voz
    fase = nueva;
    mira();
  },
  voz(v){
    nivel = Math.max(0, Math.min(1, +v || 0));
    if(fase === 'habla' && nivel > SUENA) sono = reloj();
    mira();
  },
  gesto(nombre){
    if(!motor.puede(nombre)) return false;
    gesto = nombre;
    mira();
    return true;
  },
  puede: nombre => viva && !CALMA && !!GESTOS[nombre] && listos(nombre).length > 0,
  mira(){}, atiende(){}, clava(){},                               // un clip no se vuelve a mirar nada
  cabeza: () => ({giro: 0, cabeceo: 0, ladeo: 0, ojos: 0, grados: 0}),
  boca: () => que === 'habla' ? nivel : 0,
});

/* ---------- traerlos ----------
   Enteros, y de ahi se ven: volver al principio es entonces inmediato. */
async function trae(ruta){
  const r = await fetch(ruta);
  if(!r.ok) throw new Error(ruta);
  const video = document.createElement('video');
  video.muted = true; video.playsInline = true; video.preload = 'auto'; video.disablePictureInPicture = true;
  video.setAttribute('aria-hidden', 'true'); video.tabIndex = -1;
  video.style.opacity = '0';
  await new Promise((si, no) => {
    video.addEventListener('canplaythrough', si, {once: true});
    video.addEventListener('error', () => no(new Error(ruta)), {once: true});
    r.blob().then(trozo => { video.src = URL.createObjectURL(trozo); caja.appendChild(video); video.load(); }, no);
  });
  video.addEventListener('ended', () => acaba(video));
  videos[ruta] = video;
}
function ocupa(){
  if(typeof LivCara !== 'object' || !LivCara.cuerpo(motor)) return;
  viva = true;
  pon(toca());
  document.body.dataset.video = '';                               // la hoja de estilos la ensena y quita el retrato
  setInterval(mira, PULSO);
}
async function arranca(){
  if(!caja || typeof fetch !== 'function') return;
  // Un clic en ella la calla, como en el retrato: se le pasa al lienzo de debajo, que es quien lo atiende.
  caja.addEventListener('click', () => { const retrato = document.getElementById('nucleo'); if(retrato) retrato.click(); });
  document.addEventListener('visibilitychange', () => {
    if(!puesto) return;
    if(document.hidden) puesto.pause(); else anda(puesto);
  });
  try{ await trae(CLIPS.espera[0]); }catch(e){ return; }          // sin el, el retrato de siempre
  ocupa();
  for(const ruta of new Set([...CLIPS.habla, ...CLIPS.oye, ...CLIPS.piensa, ...CLIPS.espera.slice(1), ...Object.values(GESTOS)])){
    try{ await trae(ruta); }catch(e){}                            // el que falte se queda en espera
  }
}
arranca();

return Object.freeze({
  lista: () => viva,
  que: () => que,                                                 // que se esta viendo: para las pruebas
  CLIPS, GESTOS,
});
})();
