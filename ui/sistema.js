'use strict';
/* El diagnostico de Monday: los tableros por areas, con quien se une cada uno, y lo que no coincide con la guia. Solo
   mira. Los nombres los escriben otras personas: entran siempre como texto. */
const LivSistema = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => {
  const e = document.createElement(tag);
  if(clase) e.className = clase;
  if(texto !== undefined) e.textContent = texto;
  return e;
};
const boton = (clase, texto, al) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = al; return b; };
const cuantos = (n, uno, varios) => n + ' ' + (n === 1 ? uno : varios);
const en_llano = e => String((e && e.message) || 'No se ha podido.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const v = {d:null, de:-1, elige:'', dice:'', pide:0, haciendo:false};
let manos = null;

/* ---------- los datos, en piezas ---------- */
function piezas(){                               // lo que nombra la guia; y los tableros de los que no habla
  const de = v.d.apartados.filter(a => a.es !== 'panel').map(a => ({k:'a' + a.t, n:a.t, area:a.area || 'Sin área', ids:a.tableros, es:a.es, efectos:a.efectos, donde:[a.t]}));
  const ya = new Set(de.flatMap(p => p.ids));
  const suyo = id => v.d.tableros.find(t => t.id === id);
  for(const p of de) p.donde.push(...p.ids.map(id => (suyo(id) || {}).n));
  const otros = v.d.tableros.filter(t => !ya.has(t.id)).map(t => ({k:'t' + t.id, n:t.n, area:'', ids:[t.id], es:'', efectos:[], donde:[t.n]}));
  return {de, otros};
}
const cosas = p => v.d.cosas.filter(c => p.donde.includes(c.donde));
const como = p => { const c = cosas(p); return !p.ids.length ? 'di-mal' : c.some(x => x.n === 'mal') ? 'di-mal' : c.length ? 'di-ojo' : 'di-bien'; };
const DICE = {'di-mal':'no coincide', 'di-ojo':'por mirar', 'di-bien':'bien'};
function unidos(p){                              // con que piezas se toca la elegida
  const ids = new Set();
  for(const t of v.d.tableros.filter(t => p.ids.includes(t.id))){
    for(const e of t.da) for(const x of e.a) ids.add(x.id);
    for(const x of t.recibe) ids.add(x.id);
  }
  return ids;
}

/* ---------- arriba ---------- */
function cifra(n, texto, pie, ojo){
  const c = crea('div', 'mo-cifra');
  c.append(crea('b', ojo ? 'mo-ojo' : '', String(n)), crea('span', '', texto), crea('i', '', pie));
  return c;
}
function pinta_cifras(){
  const {de, otros} = piezas(), hay = de.filter(p => p.ids.length).length, mal = v.d.cosas.filter(c => c.n === 'mal').length, ojo = v.d.cosas.length - mal;
  const efectos = de.flatMap(p => p.efectos), bien = efectos.filter(e => e.bien === true).length;
  const filas = [de.length ? cifra(hay + ' de ' + de.length, 'Localizados', 'de lo que dice tu guía', hay < de.length) : cifra(otros.length, 'Tableros', 'sin guía con que compararlos'),
    cifra(mal, 'No coinciden', de.length ? 'con tu guía, o están rotos' : 'están rotos', mal > 0), cifra(ojo, 'Por mirar', 'puede tener su motivo')];
  if(efectos.length) filas.push(cifra(bien + ' de ' + efectos.length, 'Automatizaciones', 'comprobadas por lo que hacen', bien < efectos.length));
  $('diCifras').replaceChildren(...filas);
}

/* ---------- el mapa ---------- */
function pieza(p, toca){
  const clase = como(p), b = boton('di-pieza ' + clase, undefined, () => { v.elige = v.elige === p.k ? '' : p.k; pinta(); });
  const filas = p.ids.reduce((n, id) => n + ((v.d.tableros.find(t => t.id === id) || {}).filas || 0), 0);
  b.setAttribute('aria-pressed', String(v.elige === p.k));
  if(toca && v.elige !== p.k && p.ids.some(id => toca.has(id))) b.className += ' di-unido';
  b.append(crea('b', '', p.n), crea('span', '', !p.ids.length ? 'no lo encuentro' : p.es === 'carpeta' ? cuantos(p.ids.length, 'tablero', 'tableros') : cuantos(filas, 'fila', 'filas')), crea('i', '', DICE[clase]));
  return b;
}
function pinta_mapa(){
  const {de, otros} = piezas(), elegida = [...de, ...otros].find(p => p.k === v.elige), toca = elegida && unidos(elegida), caja = $('diMapa');
  const areas = [...new Set(de.map(p => p.area))], out = [];
  const grupo = (titulo, suyas) => { const g = crea('div', 'di-area'); g.append(crea('h4', '', titulo), ...suyas.map(p => pieza(p, toca))); return g; };
  for(const a of areas) out.push(grupo(a, de.filter(p => p.area === a)));
  if(otros.length) out.push(grupo(de.length ? 'Tu guía no habla de ellos' : 'Tus tableros', otros));
  const donde = caja.scrollTop;
  caja.replaceChildren(...out);
  caja.scrollTop = donde;
}

/* ---------- lo que no cuadra, o un tablero por dentro ---------- */
function una_cosa(c, sin){
  const l = crea('li', 'di-cosa ' + (c.n === 'mal' ? 'di-mal' : 'di-ojo'));
  l.append(crea('i', '', c.n === 'mal' ? 'No coincide' : 'Por mirar'));
  if(!sin) l.append(crea('b', '', c.donde));
  l.append(crea('span', '', c.d));
  if(c.q) l.append(crea('span', 'di-quien', c.q.join(' · ')));
  return l;
}
function lista(titulo, filas){
  const u = crea('ul');
  u.append(...filas);
  return filas.length ? [crea('h4', '', titulo), u] : [];
}
const dos = (a, b) => { const l = crea('li', 'di-dos'); l.append(crea('b', '', a), crea('span', '', b)); return l; };
function por_dentro(p){
  const t = p.ids.length === 1 && v.d.tableros.find(x => x.id === p.ids[0]), out = [], n = x => x.n || 'un tablero que no veo';
  out.push(...lista('Lo que no cuadra', cosas(p).map(c => una_cosa(c, true))));
  out.push(...lista('Lo que Monday hace solo', p.efectos.map(e => dos(e.t, e.v))));
  if(!t){
    out.push(...lista('Dentro', p.ids.map(id => dos((v.d.tableros.find(x => x.id === id) || {}).n || id, ''))));
    return out;
  }
  out.push(...lista('Se une con', [...t.da.map(e => dos(e.a.map(n).join(', ') || 'ninguno', 'por la columna «' + e.n + '»')), ...t.recibe.map(x => dos(n(x), 'lo enlaza por «' + x.por + '»'))]));
  out.push(...lista('Trae de otros tableros', t.espejos.map(e => dos(e.n, e.de.map(x => n(x) + ': ' + x.c.join(', ')).join(' · ') || 'no se sabe de dónde'))));
  out.push(...lista('Lo calcula Monday', t.formulas.map(f => dos(f.n, f.dice || 'sin fórmula'))));
  if(t.sub.length) out.push(...lista('En sus subelementos', [dos(t.sub.join(', '), '')]));
  if(t.cuentas && t.cuentas.codigos) out.push(...lista('En sus filas', [dos(cuantos(t.cuentas.codigos, 'proyecto distinto', 'proyectos distintos'), t.cuentas.codigos_varias ? cuantos(t.cuentas.codigos_varias, 'con más de una fila', 'con más de una fila') : 'cada uno con una sola fila')]));
  out.push(...lista('Automatizaciones encendidas', t.autos === null ? [dos('Monday no deja verlas', '')] : t.autos.map(a => dos(a, ''))));
  return out;
}
function pinta_lado(){
  const {de, otros} = piezas(), p = [...de, ...otros].find(x => x.k === v.elige), caja = $('diLado');
  $('diTitulo').textContent = p ? p.n : 'Lo que no cuadra';
  $('diTodo').hidden = !p;
  if(p) caja.replaceChildren(...por_dentro(p));
  else{
    const u = crea('ul');
    u.append(...(v.d.cosas.length ? v.d.cosas.map(c => una_cosa(c)) : [crea('li', 'vacio', 'Todo coincide.')]));
    caja.replaceChildren(u);
  }
  caja.scrollTop = 0;
}

/* ---------- todo ---------- */
function pinta(va){
  if(va !== undefined) v.haciendo = va;
  const hay = !!(v.d && v.d.hecho);
  $('diEmpieza').hidden = hay;
  $('diHecho').hidden = !hay;
  $('diVa').disabled = $('diOtra').disabled = v.haciendo;
  $('diVa').textContent = v.haciendo ? 'Haciéndolo…' : 'Hacer el diagnóstico';
  $('diDice').textContent = v.dice;
  $('diDice').hidden = !v.dice;
  if(!hay) return;
  pinta_cifras(); pinta_mapa(); pinta_lado();
}
async function trae(){
  const n = ++v.pide;
  try{ const d = await manos.monday({hace:'sistema'}); if(n === v.pide){ v.d = d; v.de = d.hecho; v.elige = ''; pinta(); } }
  catch(e){ if(n === v.pide){ v.dice = en_llano(e); pinta(); } }
}
function pon(resumen, va){                       // llega con cada estado: solo se vuelve a pedir si hay uno nuevo
  pinta(va);
  if(v.de !== (resumen ? resumen.hecho : 0)){ v.de = resumen ? resumen.hecho : 0; trae(); }
}
async function informe(){
  v.dice = '';
  try{ v.dice = 'Guardado en ' + (await manos.monday({hace:'informe'})).ruta; }
  catch(e){ v.dice = en_llano(e); }
  pinta();
}
function arranca(m, empieza){
  manos = m;
  $('diVa').onclick = $('diOtra').onclick = () => { v.dice = ''; empieza(); };
  $('diGuarda').onclick = informe;
  $('diTodo').onclick = () => { v.elige = ''; pinta(); };
}
return Object.freeze({arranca, pon, _:{v, pinta, trae}});
})();
