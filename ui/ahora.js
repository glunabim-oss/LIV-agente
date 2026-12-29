'use strict';
/* La «Sesión actual» de un chat de «Trabajar», a la derecha: que archivo tiene abierto el programa, que hace LIV ahora mismo,
   lo que ha ido haciendo y lo que lleva gastado. Los pasos se leen de la propia conversacion: pulsar uno lleva a su sitio.
     LivAhora.arranca(manos)   una vez. manos = {chat(), piezas(chat), turno(chat), ultimo(chat), como(chat), chatDelante()}
     LivAhora.trae(d, suyo)    lo que da el servidor de ese chat: {abierto, chat:{usd, empezo, veces}}
     LivAhora.pinta()          volver a pintar con lo que hay
   Una pieza de la conversacion que es un paso lleva `paso`: {ve, ok}. */
const LivAhora = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const FILAS = 5;
// Que hace un chat que no tiene un turno en marcha.
const QUIETO = {cola:['cola', 'En cola', 'Empieza solo cuando acabe otro trabajo.'], parada:['ojo', 'Sin empezar', 'LIV se cerró antes de llegar a este.'],
  cortada:['ojo', 'Sin acabar', 'LIV se cerró a mitad. Mira cómo quedó antes de repetirlo.'],
  sinclic:['ojo', 'Esperaba tu clic', 'LIV se cerró antes de que contestaras. No se hizo.'],
  singuardar:['ojo', 'Acabado, sin guardar', 'El disco no me deja escribir cómo acabó. Lo sigo intentando.'],
  nocabe:['ojo', 'Sin empezar', 'No he podido guardarlo en el disco, y no empiezo sin guardarlo.']};
let manos = null, dato = {}, de = '', reloj = null;

const dinero = usd => (usd < .995 ? usd.toFixed(3) : usd.toFixed(2)).replace('.', ',') + ' $';
function rato(s){
  s = Math.max(0, Math.round(s));
  return s < 60 ? s + ' s' : s < 3600 ? Math.floor(s / 60) + ' min ' + s % 60 + ' s' : Math.floor(s / 3600) + ' h ' + Math.floor(s % 3600 / 60) + ' min';
}
const esPermiso = k => /^permiso/.test(k.className);
// El nombre del programa ya esta arriba: aqui solo lo que hizo.
function sinPrograma(que){
  const s = $('tPrograma'), nombre = s && s.selectedOptions && s.selectedOptions[0] ? s.selectedOptions[0].textContent + ' · ' : '';
  if(!nombre || !que.startsWith(nombre)) return que;
  que = que.slice(nombre.length);
  return que[0].toUpperCase() + que.slice(1);
}
const pregunta = k => { const q = k.querySelector && k.querySelector('.pm-que'); return (q && q.textContent) || 'Hay algo que espera tu clic'; };

/* ---------- lo que ha hecho ---------- */
function pasos(piezas){
  const filas = [];
  for(const k of piezas){
    if(esPermiso(k)){ filas.push({que:pregunta(k), como:'espera', donde:k, veces:1}); continue; }
    if(k.maqueta){                                            // un modelo preparado: hecho si esta en SketchUp, y si no, queda
      const m = k.maqueta, dice = {puesta:', puesto en SketchUp', duda:': mira si está en SketchUp'}[m.como] || ', sin poner en SketchUp';
      filas.push({que:'«' + m.nombre + '»' + dice, como:m.como === 'puesta' ? 'bien' : 'queda', donde:k, veces:1});
      continue;
    }
    if(!k.paso) continue;
    const como = k.paso.ok ? 'bien' : 'mal', antes = filas[filas.length - 1], que = k.paso.ve.charAt(0).toUpperCase() + k.paso.ve.slice(1);
    if(antes && antes.que === que && antes.como === como){ antes.veces++; antes.donde = k; }
    else filas.push({que, como, donde:k, veces:1});
  }
  // Lo que espera un clic, delante; y de lo demas, lo ultimo primero.
  const de = como => filas.filter(f => f.como === como);
  return [...de('espera'), ...de('queda'), ...filas.filter(f => !['espera', 'queda'].includes(f.como)).reverse()];
}
const DICE = {bien:'Hecho', mal:'Falló', espera:'Espera tu clic', queda:'Pendiente'};
function renglon(f){
  const li = crea('li'), b = crea('button', 'ah-paso ' + f.como);
  b.type = 'button'; b.title = DICE[f.como] + ': ' + f.que + '. Ver en el chat';
  b.append(crea('i'), crea('span', '', sinPrograma(f.que) + (f.veces > 1 ? ' (' + f.veces + ' veces)' : '')));
  if(f.como !== 'bien') b.append(crea('em', '', {mal:'falló', espera:'tu clic', queda:'pendiente'}[f.como]));
  b.onclick = () => {
    manos.chatDelante();
    f.donde.scrollIntoView({block:'center', behavior:'smooth'});
    f.donde.classList.add('ah-mira');
    setTimeout(() => f.donde.classList.remove('ah-mira'), 1800);
  };
  li.append(b);
  return li;
}

/* ---------- que hace ahora ---------- */
function estado(chat, filas){
  const t = manos.turno(chat), espera = filas.filter(f => f.como === 'espera');
  if(t) return {clase:'va', dice:t.parando ? 'Parando…' : 'Trabajando', mas:t.paso ? 'Último paso: ' + sinPrograma(t.paso) : 'Pensando cómo hacerlo.', desde:t.desde};
  if(espera.length) return {clase:'ojo', dice:'Espera tu clic', mas:espera[0].que};
  const q = QUIETO[manos.como(chat)];
  if(q) return {clase:q[0], dice:q[1], mas:q[2]};
  return {clase:'', dice:'Sin nada en marcha', mas:'Dime qué sigue y me pongo.'};
}
function tic(){
  const t = manos.turno(manos.chat());
  if(!t){ clearInterval(reloj); reloj = null; return; }
  $('ahReloj').textContent = rato((performance.now() - t.desde) / 1000);
}

function pinta(){
  if(!manos) return;
  const chat = manos.chat();
  $('ahSesion').hidden = $('ahTitulo').hidden = !chat;
  if(!chat) $('taller').classList.remove('con-pasos');
  if(de !== chat){ dato = {}; de = chat; }                    // lo del anterior no vale para este
  $('ahArchivo').hidden = !dato.abierto;
  $('ahArchivo').replaceChildren(...(dato.abierto ? [crea('span', '', 'Abierto ahora'), crea('b', '', dato.abierto)] : []));
  if(!chat){ clearInterval(reloj); reloj = null; return; }
  const filas = pasos(manos.piezas(chat)), e = estado(chat, filas), t = manos.turno(chat);
  $('ahEstado').className = 'ah-estado ' + e.clase;
  $('ahDice').textContent = e.dice;
  $('ahMas').textContent = e.mas;
  $('ahReloj').hidden = !t;
  if(t){ if(!reloj) reloj = setInterval(tic, 1000); tic(); }
  $('ahActividad').hidden = !filas.length;
  $('taller').classList.toggle('con-pasos', !!filas.length);       // con trabajo hecho, sobran las preguntas de ejemplo
  $('ahPasos').replaceChildren(...filas.slice(0, FILAS).map(renglon));
  datos(t);
}

/* ---------- detalles y consumo ---------- */
function datos(t){
  const c = dato.chat, lleva = t && t.usd || 0, u = manos.ultimo(de), filas = [];
  if(c){
    filas.push(['Claude en este chat', dinero(c.usd + lleva)]);
    if(t && lleva) filas.push(['De eso, lo que hace ahora', dinero(lleva)]);
    else if(!t && u && u.usd) filas.push(['Lo último que pediste', dinero(u.usd)]);
    if(u && u.con) filas.push(['Ha pensado', u.con]);
    if(c.veces) filas.push(['Me has pedido', c.veces === 1 ? '1 cosa' : c.veces + ' cosas']);
    if(c.empezo) filas.push(['Empezó', c.empezo]);
  }
  $('ahGasto').textContent = c ? dinero(c.usd + lleva) : '';
  $('ahDatos').replaceChildren(...filas.flatMap(([que, cuanto]) => [crea('dt', '', que), crea('dd', '', cuanto)]));
}
function trae(d, suyo){
  if(!manos || (suyo || '') !== (manos.chat() || '')) return;
  de = suyo || '';
  dato = {abierto:d.abierto || '', chat:d.chat || null};
  pinta();
}
function arranca(m){ manos = m; pinta(); }
return Object.freeze({arranca, trae, pinta, rato});
})();
