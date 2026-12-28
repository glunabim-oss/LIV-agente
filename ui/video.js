'use strict';
/* LIV en video: lo que se ve de ella son clips grabados desde su dibujo (ui/clip-*.webm), y aqui se
   decide cual toca. Espera, escucha, piensa y habla; y habla solo mientras suena su voz: en cuanto
   calla, para, aunque el turno siga abierto.

   Los labios no calcan las palabras: los clips de hablar son siempre los mismos movimientos.

   Los clips empiezan y acaban en el mismo cuadro, el dibujo: por eso uno sigue a otro sin que se
   note. Los de hablar van recortados a lo que habla, y ahi, como cuando hay que cortar a medias (deja
   de hablar, le hablas), lo tapa que el nuevo entre fundido encima.

   Se la ve de cerca (el rostro) o de cuerpo entero, y para eso hay dos juegos de clips. De medio cuerpo
   es el de cuerpo entero, mas cerca: lo recorta la hoja de estilos. Lo normal es que vaya cambiando sola de
   plano, segun lo que hace (ver «de un plano a otro»); en Ajustes, o pidiendoselo, se la deja en uno. Lo
   elegido se recuerda; lo que de verdad cabe en la ventana lo dice la hoja de estilos (--toma).

   Tambien se la puede ver como tinta de luz (tinta.js): entonces los clips se paran y pinta ella.

   Hacia fuera es una figura mas de LivCara (ver LivCara.cuerpo en ui/cara.js): recibe el estado y
   cuanto suena la voz, y nada mas. Si los clips no llegan o no se pueden ver, sigue el retrato. */
const LivVideo = (() => {
/* Que clips hay para cada cosa, de cerca y de cuerpo entero. Si hay varios, se turnan. El primero de la
   espera de cerca es el que hace falta para ocupar el sitio del retrato, y el de cuerpo entero, para que se
   pueda elegir; los demas se suman segun llegan. Para lo que no hay clip, espera. */
const CLIPS = {
  rostro: {
    espera: ['/clip-espera.webm', '/clip-espera2.webm', '/clip-oye.webm'],
    oye:    ['/clip-oye.webm'],
    piensa: ['/clip-piensa.webm'],
    habla:  ['/clip-habla.webm', '/clip-habla2.webm'],
  },
  cuerpo: {
    espera: ['/clip-cuerpo-espera.webm'],
    habla:  ['/clip-cuerpo-habla.webm'],
  },
};
// Lo que hace si se lo piden, se la este viendo como se la este viendo. Los nombres son los de GESTOS en
// nucleo/herramientas.py.
const GESTOS = {
  asiente: '/clip-asiente.webm',
  sonrie:  '/clip-sonrie.webm',
  saluda:  '/clip-cuerpo-saluda.webm',
  gira:    '/clip-cuerpo-gira.webm',
  baila:   '/clip-cuerpo-baila.webm',
};
const PLANOS = ['rostro', 'medio', 'entero'], VISTAS = ['varia', ...PLANOS, 'tinta'], RECUERDO = 'liv-vista';
const COLORES = ['azul', 'natural'], RECUERDO_COLOR = 'liv-tono';
// Cuando va cambiando de plano: cuanto aguanta cada uno, en segundos, y en que orden van.
const AGUANTA = {espera: 20, habla: 9}, ORDEN = {espera: ['entero', 'medio', 'rostro'], habla: ['medio', 'rostro', 'entero']};
const MINIMO_PLANO = 2.5;                // lo que dura un plano como poco, aunque cambie lo que hace
const APAGA = .24;                       // lo que tarda en apagarse para cambiar (.corta, en cara.css)
const DE_CUERPO = /^\/clip-cuerpo-/;     // los que la muestran entera
const MINIMO = 100;                      // puntos de alto de la lente para que un gesto de cuerpo se vea
const SUENA = .035;                      // por debajo de esto, su voz no suena
const CALLA = .32;                       // segundos sin sonar para darla por callada: entre palabras no se para
const FUNDE = .18;                       // lo que tarda un clip en entrar encima de otro
const SONRIE = [55, 110];                 // en espera, cada cuantos segundos se le escapa una sonrisa
const PULSO = 40;                        // cada cuanto se mira si toca cambiar, en milesimas

const caja = document.getElementById('clips'), selector = document.getElementById('encuadres');
const colores = document.getElementById('colores');
const CALMA = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const videos = {};                       // ruta -> <video>, los que ya se pueden ver
let fase = 'espera', nivel = 0, sono = -9, gesto = '';
let puesto = null, que = '', visto = '', capa = 0, cambio = -9, viva = false;
let color = COLORES[0], elegido = VISTAS[0], plano = 'rostro', leido = -9, caben = false;
let encuadre = 'rostro', desde = -9, momento = '', corte = '', a_donde = '';
const reloj = () => performance.now()/1000;

const suena = () => fase === 'habla' && reloj() - sono < CALLA;
// Lo que tendria que estar haciendo ahora mismo. Con el turno abierto pero sin voz, espera; y si aun no
// ha empezado a sonar, sigue pensando: pasar por la espera serian dos cambios seguidos.
function toca(){
  if(gesto) return gesto;
  const quiere = fase === 'habla' ? (suena() ? 'habla' : sono < 0 && que === 'piensa' ? 'piensa' : 'espera') : fase;
  return listos(quiere).length ? quiere : 'espera';
}
const listos = cual => (GESTOS[cual] ? [GESTOS[cual]] : CLIPS[plano][cual] || []).filter(ruta => videos[ruta]);
const entera = () => !!videos[CLIPS.cuerpo.espera[0]];           // si ya hay con que verla de cuerpo entero
// Lo que la hoja de estilos deja ver: en una ventana pequena, o junto a un panel, el rostro, se elija lo que se elija.
function lee_plano(){
  leido = reloj();
  const lente = entera() && typeof document.querySelector === 'function' && document.querySelector('.lente');
  const toma = lente ? String(getComputedStyle(lente).getPropertyValue('--toma') || '').trim() : '';
  caben = !!lente && String(getComputedStyle(lente).getPropertyValue('--planos') || '').trim() === 'si';
  plano = toma === 'medio' || toma === 'entero' ? 'cuerpo' : 'rostro';
}
// El siguiente de los suyos: si hay mas de uno, no el que se acaba de ver.
function escoge(cual){
  const hay = listos(cual), otros = hay.filter(ruta => videos[ruta] !== puesto);
  const de = otros.length ? otros : hay;
  return videos[de[Math.floor(Math.random()*de.length)]] || null;
}
function anda(video){
  if(document.hidden || elegido === 'tinta' || CALMA && que === 'espera') return;       // con «menos movimiento», en espera se queda quieta
  const va = video.play();
  if(va && va.catch) va.catch(() => {});                         // la corto otro cambio: no pasa nada
}
function pon(cual){
  const nuevo = escoge(cual);
  if(!nuevo) return;
  const antes = puesto;
  que = cual; visto = GESTOS[cual] ? cual : plano + ' ' + cual;
  if(nuevo === antes && !antes.ended) return;                     // ya se esta viendo: que siga
  try{ nuevo.currentTime = 0; }catch(e){}
  if(nuevo !== antes){
    const funde = corte ? 0 : FUNDE;                             // apagada no hay nada que fundir
    puesto = nuevo; cambio = reloj();
    nuevo.style.transition = 'none'; nuevo.style.opacity = antes ? '0' : '1'; nuevo.style.zIndex = String(++capa);
    void nuevo.offsetWidth;                                       // que el fundido salga de cero
    nuevo.style.transition = 'opacity ' + funde + 's linear'; nuevo.style.opacity = '1';
    // Los clips no traen fondo: el de debajo asomaria por donde el nuevo no llega, asi que se va tambien, con
    // la mitad del nuevo ya dentro. Sigue hasta el final: parado a medio fundir se notaria. Y se rebobina ya,
    // para que al volver no asome por donde iba.
    if(antes){
      antes.style.transition = 'opacity ' + funde + 's linear ' + funde/2 + 's'; antes.style.opacity = '0';
      setTimeout(() => {
        if(puesto === antes) return;
        antes.pause();
        try{ antes.currentTime = 0; }catch(e){}
      }, FUNDE*1500 + 60);
    }
  }
  anda(nuevo);
}
let sonrisa = 0;
function mira(){
  if(!viva || document.hidden || elegido === 'tinta') return;
  if(fase !== 'espera' || !sonrisa) sonrisa = reloj() + SONRIE[0] + Math.random()*(SONRIE[1] - SONRIE[0]);
  else if(reloj() > sonrisa && !gesto && elegido === 'varia' && motor.puede('sonrie')){ sonrisa = 0; gesto = 'sonrie'; }
  if(reloj() - leido > .15) lee_plano();
  if(dirige() || reloj() - cambio < FUNDE*1.5 + .08) return;
  const cual = toca();
  if((GESTOS[cual] ? cual : plano + ' ' + cual) !== visto) pon(cual);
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
    if(elegido === 'tinta') return LivTinta.destello();                // la tinta no tiene cuerpo: decir que si es encenderse
    gesto = nombre;
    mira();
    return true;
  },
  puede: nombre => viva && !CALMA && (elegido !== 'tinta' || nombre === 'asiente') && !!GESTOS[nombre] && listos(nombre).length > 0,
  // Si, con la lente tan grande como esta ahora, ese gesto se veria.
  cabe: nombre => elegido === 'tinta' || !DE_CUERPO.test(GESTOS[nombre] || '') || caja.clientHeight >= MINIMO,
  encuadre: nombre => (entera() || elegido === 'tinta' || nombre === 'tinta' && hay_tinta()) && (nombre === undefined ? elegido : elige(nombre, true)),
  color: nombre => nombre === undefined ? color : pinta(nombre, true),
  mira(){}, atiende(){}, clava(){},                               // un clip no se vuelve a mirar nada
  cabeza: () => ({giro: 0, cabeceo: 0, ladeo: 0, ojos: 0, grados: 0}),
  boca: () => que === 'habla' ? nivel : 0,
});

/* ---------- cuanto se ve de ella ---------- */
const recuerda = (donde, que) => { try{ localStorage.setItem(donde, que); }catch(e){} };     // sin sitio, vale hasta cerrar
const hay_tinta = () => typeof LivTinta === 'object' && LivTinta.hay();
function elige(nombre, guarda){
  if(!VISTAS.includes(nombre) || nombre === 'tinta' && !hay_tinta()) return elegido;
  const antes = elegido, de = document.body.dataset;
  elegido = nombre;
  if(guarda) recuerda(RECUERDO, nombre);
  if(selector) selector.value = nombre;
  if(hay_tinta()) LivTinta.pon(nombre === 'tinta');
  if(nombre === 'tinta'){                                           // no espera a los clips: ella no los necesita
    enciende();
    gesto = '';
    if(puesto) puesto.pause();
    de.vista = 'tinta';
    encuadra('rostro');                                           // en la lente, tambien junto a un panel
    return elegido;
  }
  if(antes === 'tinta'){
    delete de.vista; delete de.encuadre; delete de.lado;          // y si aun no hay clips, el retrato
    if(puesto) anda(puesto);
  }
  if(viva && entera()){
    enciende();
    de.vista = nombre;
    encuadra(nombre !== 'varia' ? nombre : CALMA ? 'medio' : ORDEN.espera[0]);
  }
  return elegido;
}
// Con esto la hoja de estilos le da su forma a la lente, y a lo que dice, su sitio.
function encuadra(nombre){
  encuadre = nombre; desde = reloj();
  document.body.dataset.encuadre = nombre;
  if(elegido === 'varia' || nombre !== 'rostro') document.body.dataset.lado = ''; else delete document.body.dataset.lado;
  leido = -9; mira();
}

/* ---------- de un plano a otro ----------
   Va cambiando sola, y con motivo: se acerca para escuchar y pensar, se aparta al empezar a hablar, para que se
   le vean las manos, y si la cosa se alarga, hablando o en espera, pasa al siguiente. Un gesto se hace donde se
   vea. Donde solo cabe su rostro (una ventana pequena, junto a un panel) no cambia nada. */
function conviene(){
  if(gesto) return !DE_CUERPO.test(GESTOS[gesto]) ? 'rostro' : encuadre === 'rostro' || gesto !== 'saluda' ? 'entero' : encuadre;
  const ahora = fase === 'habla' ? (suena() ? 'habla' : '') : fase === 'espera' ? 'espera' : 'cerca';
  if(!ahora) return encuadre;                                     // entre frases, o antes de la primera: se queda como esta
  const lleva = reloj() - desde;
  if(lleva < MINIMO_PLANO) return encuadre;
  const empieza = ahora !== momento;
  momento = ahora;
  if(ahora === 'cerca') return 'rostro';
  if(ahora === 'habla' && empieza) return encuadre === 'rostro' ? 'medio' : encuadre;
  const orden = ORDEN[ahora];
  return lleva < AGUANTA[ahora] ? encuadre : orden[(orden.indexOf(encuadre) + 1) % orden.length];
}
// Dice si hay un cambio a medias: mientras se apaga, el clip no cambia.
function dirige(){
  if(corte === 'apaga'){
    if(reloj() - desde < APAGA) return true;
    corte = 'enciende';
    encuadra(a_donde);
    return true;
  }
  if(corte === 'enciende'){                                       // se enciende cuando ya esta el clip que toca
    const cual = toca();
    if(reloj() - desde > 1 || visto === (GESTOS[cual] ? cual : plano + ' ' + cual) && reloj() - cambio > .03) enciende();
    return false;
  }
  if(elegido !== 'varia' || CALMA || !caben) return false;
  const nombre = conviene();
  if(nombre === encuadre) return false;
  corte = 'apaga'; a_donde = nombre; desde = reloj();
  document.body.classList.add('corta');
  return true;
}
function enciende(){ if(corte){ corte = ''; document.body.classList.remove('corta'); } }

/* ---------- de que color ----------
   Son los mismos clips: en azul, que es lo normal, pasan por un filtro con los tonos de su retrato. */
function pinta(nombre, guarda){
  if(!COLORES.includes(nombre)) return color;
  color = nombre;
  if(guarda) recuerda(RECUERDO_COLOR, nombre);
  if(colores) colores.value = nombre;
  document.body.dataset.color = nombre;
  return color;
}
function tine(){
  const tabla = typeof LivCara.tabla === 'function' && LivCara.tabla();
  if(tabla) ['r', 'g', 'b'].forEach((c, k) => {
    const donde = document.getElementById('azul-' + c), valores = [];
    for(let v = 0; v < 256; v += 5) valores.push((tabla[v*3 + k]/255).toFixed(3));
    if(donde) donde.setAttribute('tableValues', valores.join(' '));
  });
}

/* ---------- traerlos ----------
   Enteros, y de ahi se ven: volver al principio es entonces inmediato. */
async function trae(ruta){
  const r = await fetch(ruta);
  if(!r.ok) throw new Error(ruta);
  const video = document.createElement('video');
  video.muted = true; video.playsInline = true; video.preload = 'auto'; video.disablePictureInPicture = true;
  video.setAttribute('aria-hidden', 'true'); video.tabIndex = -1;
  video.style.opacity = '0';
  if(DE_CUERPO.test(ruta)) video.className = 'cuerpo';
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
  tine();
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
  try{ await trae(CLIPS.rostro.espera[0]); }catch(e){ return; }          // sin el, el retrato de siempre
  ocupa();
  // Primero los de como se la va a ver; de cuerpo entero, en cuanto hay con que.
  const cuerpo = [...CLIPS.cuerpo.espera, ...CLIPS.cuerpo.habla], c = CLIPS.rostro;
  const cerca = [...c.habla, ...c.oye, ...c.piensa, ...c.espera.slice(1)];
  const orden = elegido === 'rostro' ? [...cerca, ...cuerpo] : [...cuerpo, ...cerca];
  for(const ruta of new Set([...orden, ...Object.values(GESTOS)])){
    try{ await trae(ruta); }catch(e){ continue; }                 // para el que falte, espera
    if(ruta === CLIPS.cuerpo.espera[0]) elige(elegido);
  }
}
const recordado = donde => { try{ return localStorage.getItem(donde); }catch(e){ return null; } };
elige(recordado(RECUERDO) || VISTAS[0]);
pinta(recordado(RECUERDO_COLOR) || COLORES[0]);
if(!COLORES.includes(document.body.dataset.color)) pinta(COLORES[0]);   // lo recordado ya no existe
if(selector) selector.addEventListener('change', () => elige(selector.value, true));
if(colores) colores.addEventListener('change', () => pinta(colores.value, true));
arranca();

return Object.freeze({
  lista: () => viva,
  que: () => que,                                                 // que se esta viendo: para las pruebas
  plano: () => plano,
  CLIPS, GESTOS, VISTAS,
});
})();
