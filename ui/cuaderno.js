'use strict';
/* El panel del cuaderno. Se lee de izquierda a derecha: de quien es cada proyecto, como va y que lleva puesto,
   unidos con hilos. Un clic en cualquier tarjeta abre su ficha, y ahi mismo se apunta o se escribe. Detras hay
   archivos de texto de este PC.

   No habla con el servidor: el puente le presta las manos. Escenas.js lo llama cuando toca.
     LivCuaderno.arranca(manos)   una vez, al abrir
     LivCuaderno.trae()           pedir las notas y la elegida

   Lo que pone en una nota entra siempre como texto (textContent), nunca como pagina. */
const LivCuaderno = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, ...dentro) => {
  const e = document.createElement(tag);
  if(clase) e.className = clase;
  for(const d of dentro) if(d !== undefined && d !== null && d !== '') e.append(typeof d === 'string' ? texto_(d) : d);
  return e;
};
const texto_ = t => { const e = document.createElement('span'); e.textContent = t; return e; };
const pon_texto = (tag, clase, t) => { const e = document.createElement(tag); if(clase) e.className = clase; e.textContent = t; return e; };
const dibuja = (tag, datos, ...dentro) => {
  const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for(const k of Object.keys(datos || {})) e.setAttribute(k, String(datos[k]));
  e.append(...dentro);
  return e;
};
const boton = (clase, al, ...dentro) => { const b = crea('button', clase, ...dentro); b.type = 'button'; b.onclick = al; return b; };
const llano = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
const en_llano = (e, si_no) => String((e && e.message) || si_no).replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const cuantas = (n, una, varias) => n + ' ' + (n === 1 ? una : varias);
const siglas = nombre => {
  const p = String(nombre || '').replace(/[^\p{L}\p{N} ]/gu, ' ').trim().split(/\s+/).filter(Boolean);
  return ((p[0] || '·')[0] + (p.length > 1 ? p[p.length - 1][0] : '')).toUpperCase();
};
const RONDA = 1500;
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const el_dia = iso => { const [a, m, d] = iso.split('-').map(Number); return new Date(a, m - 1, d); };
const dia = iso => { const d = el_dia(iso); return d.getDate() + ' ' + MESES[d.getMonth()] + (d.getFullYear() === new Date().getFullYear() ? '' : ' ' + d.getFullYear()); };
const faltan = iso => { const h = new Date(); return Math.round((el_dia(iso) - new Date(h.getFullYear(), h.getMonth(), h.getDate()))/86400000); };
const plazo = iso => { const n = faltan(iso); return n === 0 ? 'es hoy' : n === 1 ? 'es mañana' : n > 0 ? 'faltan ' + n + ' días' : 'pasó hace ' + cuantas(-n, 'día', 'días'); };

const v = {vista:null, elegida:null, vez:null, busca:'', todos:false, edita:false, borra:false, nueva:false, dice:'', pedido:0, mandando:false, cambia:false, ronda:0};
let manos = null;

/* ---------- los dibujos ---------- */
// De que es un equipo se sabe por su nombre. Lo que no se reconoce lleva una caja.
const DIBUJOS = [
  [/caldera|calentador|quemador|calefactor/, ['M12 3c1 3.5 5 5.5 5 10a5 5 0 0 1-10 0c0-2 1-3.200 2-4 .3 1.500 1 2.200 1.800 2.500C10.500 8.500 11 5.500 12 3z']],
  [/enfriadora|chiller|vrv|vrf|split|condensad|evaporad|aerotermia|bomba de calor|daikin|frio/, ['M12 3v18M4.200 7.500l15.600 9M19.800 7.500l-15.600 9', 'M9.500 4.500 12 7l2.500-2.500M9.500 19.500 12 17l2.500 2.500']],
  [/extractor|ventilador|fancoil|turbina/, ['M12 12c-1-3-1-7 2-8 3 0 3 4-2 8zM12 12c3-1 7-1 8 2 0 3-4 3-8-2zM12 12c1 3 1 7-2 8-3 0-3-4 2-8zM12 12c-3 1-7 1-8-2 0-3 4-3 8 2z']],
  [/bomba|valvula|estanque|deposito|agua|hidraul/, ['M12 3.500c3 4 5.500 6.800 5.500 10.200a5.500 5.500 0 0 1-11 0C6.500 10.300 9 7.500 12 3.500z']],
  [/\buta\b|\buma\b|manejadora|recuperador|difusor|rejilla|ducto|conducto|climatizador|filtro/, ['M3 8h10.500a2.500 2.500 0 1 0-2.500-2.500M3 12h15a2.700 2.700 0 1 1-2.700 2.700M3 16h7.500a2.300 2.300 0 1 1-2.300 2.300']],
];
const CAJA = ['M12 3.500 20 8v8l-8 4.500L4 16V8zM4 8l8 4.500L20 8M12 12.500v8'], IDEA = ['M9 17.500h6M10 20.500h4M12 3.500a6 6 0 0 0-3.500 10.900c.6.5.9 1.200.9 2.100h5.200c0-.9.3-1.600.9-2.100A6 6 0 0 0 12 3.500z'];
function icono(n){
  const suyo = n.clase === 'tema' ? IDEA : (DIBUJOS.find(([que]) => que.test(llano(n.nombre))) || [0, CAJA])[1];
  return crea('i', 'cu-icono cu-' + n.clase, dibuja('svg', {viewBox:'0 0 24 24', 'aria-hidden':'true'}, ...suyo.map(d => dibuja('path', {d}))));
}
// Cuanto lleva hecho: el aro se llena. Sin tareas no hay nada que medir.
function aro(o, r){
  const largo = 2*Math.PI*r, lado = 2*r + 8, hecho = o.total ? o.hechas/o.total : 0;
  const t = dibuja('text', {x:lado/2, y:lado/2, dy:'.36em', 'text-anchor':'middle'});
  t.textContent = Math.round(hecho*100) + '%';
  return dibuja('svg', {class:'cu-aro', viewBox:'0 0 ' + lado + ' ' + lado, width:lado, height:lado, role:'img', 'aria-label':o.hechas + ' de ' + o.total + ' tareas hechas'},
    dibuja('circle', {cx:lado/2, cy:lado/2, r}),
    ...(hecho ? [dibuja('circle', {class:'cu-lleno', cx:lado/2, cy:lado/2, r, 'stroke-dasharray':(largo*hecho).toFixed(1) + ' ' + largo.toFixed(1), transform:'rotate(-90 ' + lado/2 + ' ' + lado/2 + ')'})] : []), t);
}

/* ---------- pedir y mandar ---------- */
const la = () => (v.vista && v.vista.ficha) || null;
const nota = id => v.vista.notas.find(n => n.id === id);
const obra = id => v.vista.obras.find(o => o.id === id);
function toma(d){
  if(!d || !Array.isArray(d.notas)) return;
  const antes = la();
  // Con una nota a medio escribir, lo que llegue no la pisa: al guardar se comprueba si cambio.
  if(v.edita && antes && d.ficha && d.ficha.id === antes.id) d = {...d, ficha:antes};
  else if(!d.ficha || !antes || d.ficha.id !== antes.id){ v.edita = false; v.borra = false; v.dice = ''; $('cuApunte').value = ''; $('cuFicha').scrollTop = 0; }
  v.vista = d;
  v.vez = d.vez;
  v.elegida = d.ficha ? d.ficha.id : null;
  if(d.ficha) v.nueva = false;
  pinta();
  // Mientras llegan los de Monday se mira como va; al acabar, se deja de mirar.
  clearTimeout(v.ronda);
  if(d.monday && d.monday.va) v.ronda = setTimeout(() => { if(manos.cual() === 'cuaderno') trae(); }, RONDA);
}
async function trae(){
  const n = ++v.pedido;
  try{
    const d = await manos.escena({cual:'cuaderno', n:v.elegida, visto:v.vez});
    if(n === v.pedido) toma(d);
  }catch(e){ if(n === v.pedido){ v.dice = en_llano(e, 'No se han podido leer las notas.'); pinta(); } }
}
async function manda(cuerpo){
  if(v.mandando) return false;
  v.mandando = true; v.dice = '';
  ++v.pedido;
  try{
    const d = await manos.cuaderno(cuerpo);
    v.edita = false; v.borra = false;
    toma(d);
    return true;
  }catch(e){ v.dice = en_llano(e, 'No se ha podido hacer.'); pinta(); return false; }
  finally{ v.mandando = false; }
}
const a_medias = () => v.edita && $('cuTexto').value !== (la() || {}).libre;
function abre(id){
  if(a_medias()){ v.dice = 'Tienes esta nota a medio escribir: guárdala o cancela antes de abrir otra.'; pinta(); return; }
  v.edita = false; v.nueva = false; v.dice = '';
  v.elegida = id;
  return trae();
}
function al_principio(){
  if(a_medias()){ v.dice = 'Tienes esta nota a medio escribir: guárdala o cancela.'; pinta(); return; }
  v.elegida = null; v.edita = false; v.nueva = false; v.borra = false; v.dice = '';
  if(v.vista) v.vista = {...v.vista, ficha:null};
  pinta();
}

/* ---------- las tarjetas ---------- */
const TONO = {marcha:'En marcha', pausa:'En pausa', cerrado:'Cerrado'};
function tarjeta(o){                             // un proyecto: como se llama, como va, para cuando y cuanto lleva
  const linea = crea('span', 'cu-linea', pon_texto('span', 'cu-estado', o.estado ? o.estado[0].toUpperCase() + o.estado.slice(1) : TONO[o.tono]));
  if(o.dia && o.tono !== 'cerrado') linea.append(pon_texto('span', faltan(o.dia) < 0 ? 'cu-ojo' : '', 'Entrega ' + dia(o.dia)));
  if(o.tarde) linea.append(pon_texto('span', 'cu-ojo', cuantas(o.tarde, 'atrasada', 'atrasadas')));
  const b = boton('cu-obra cu-' + o.tono, () => abre(o.id), crea('span', 'cu-dentro', pon_texto('b', '', o.nombre), linea), o.total ? aro(o, 17) : null);
  b.title = o.nombre;
  return b;
}
function cosa(n, pie){                           // un equipo o un criterio, con su dibujo
  const b = boton('cu-cosa', () => abre(n.id), icono(n), crea('span', 'cu-dentro', pon_texto('b', '', n.nombre), pie ? pon_texto('span', 'cu-pie', pie) : null));
  b.title = n.nombre;
  return b;
}
function cliente(n){
  const b = boton('cu-cliente', () => abre(n.id), pon_texto('i', 'cu-sigla', siglas(n.nombre)), pon_texto('b', '', n.nombre));
  b.title = n.nombre;
  return b;
}

/* ---------- todo junto: cliente, proyecto y equipos, con sus hilos ---------- */
let hilos = [], piezas = null;
function pinta_todo(){
  const d = v.vista, busca = llano(v.busca), casa = o => [o.nombre, (nota(o.cliente) || {}).nombre, ...o.con.map(i => (nota(i) || {}).nombre)].some(t => llano(t).includes(busca));
  const van = d.obras.filter(o => (v.todos || busca || o.tono !== 'cerrado') && (!busca || casa(o)));
  const cerrados = d.obras.filter(o => o.tono === 'cerrado').length, grupos = new Map();
  for(const o of van){ if(!grupos.has(o.cliente)) grupos.set(o.cliente, []); grupos.get(o.cliente).push(o); }
  // Un cliente sin proyectos a la vista sale si se busca, o al verlo todo.
  for(const n of d.notas) if(n.clase === 'cliente' && !grupos.has(n.id) && (busca ? llano(n.nombre).includes(busca) : v.todos)) grupos.set(n.id, []);
  piezas = {obras:new Map(), clientes:new Map(), cosas:new Map()};
  const filas = [...grupos].map(([id, suyas]) => {
    const c = id && nota(id) ? cliente(nota(id)) : pon_texto('span', 'cu-nadie', 'Sin cliente');
    if(id) piezas.clientes.set(id, c);
    return crea('div', 'cu-grupo', c, crea('div', 'cu-suyas', ...suyas.map(o => { const t = tarjeta(o); piezas.obras.set(o.id, t); return t; })));
  });
  const usos = new Map(d.notas.filter(n => n.clase === 'equipo' || n.clase === 'tema').map(n => [n.id, d.obras.filter(o => o.con.includes(n.id)).length]));
  const cosas = [...usos].filter(([id, n]) => van.some(o => o.con.includes(id)) || (busca ? llano(nota(id).nombre).includes(busca) : !n || v.todos))
    .map(([id, n]) => { const t = cosa(nota(id), n > 1 ? 'En ' + n + ' proyectos' : ''); piezas.cosas.set(id, t); return t; });
  hilos = [];
  for(const o of van){
    if(piezas.clientes.has(o.cliente)) hilos.push({de:piezas.clientes.get(o.cliente), a:piezas.obras.get(o.id), son:[o.cliente, o.id]});
    for(const i of o.con) if(piezas.cosas.has(i)) hilos.push({de:piezas.obras.get(o.id), a:piezas.cosas.get(i), son:[o.id, i]});
  }
  for(const [id, e] of [...piezas.obras, ...piezas.clientes, ...piezas.cosas]){ e.onpointerenter = () => senala(id); e.onpointerleave = () => senala(null); e.onfocus = () => senala(id); e.onblur = () => senala(null); }
  $('cuGrupos').replaceChildren(...filas);
  $('cuCosas').replaceChildren(...cosas);
  $('cuCabezas').hidden = !filas.length && !cosas.length;
  $('cuVacio').hidden = !!(filas.length || cosas.length);
  $('cuVacio').textContent = busca ? 'Nada se llama así.' : d.obras.length ? 'No hay proyectos en marcha. Pulsa «Todos» para ver los cerrados.'
    : 'Aquí saldrá cada proyecto con su cliente y sus equipos. Apunta uno en «Proyectos», tráelos de Monday aquí debajo, o dile a LIV: «apunta que Hidrotec quiere los informes en PDF».';
  $('cuMarcha').setAttribute('aria-pressed', String(!v.todos));
  $('cuTodos').setAttribute('aria-pressed', String(v.todos));
  $('cuFiltro').hidden = !cerrados;
  hila();
}
// El hilo entero de una tarjeta: de un proyecto, su cliente y sus equipos; de un cliente o un equipo, sus proyectos y lo que llevan.
function senala(id){
  const con = new Set();
  if(id){
    con.add(id);
    const suyas = piezas.obras.has(id) ? [id] : v.vista.obras.filter(o => o.cliente === id || o.con.includes(id)).map(o => o.id);
    for(const x of suyas){ con.add(x); const o = obra(x); if(o.cliente && (x === id || o.con.includes(id))) con.add(o.cliente); if(x === id || o.cliente === id) for(const i of o.con) con.add(i); }
  }
  $('cuLienzo').classList.toggle('cu-mira', !!id);
  for(const [x, e] of [...piezas.obras, ...piezas.clientes, ...piezas.cosas]) e.classList.toggle('cu-cerca', con.has(x));
  for(const h of hilos) if(h.raya) h.raya.classList.toggle('cu-cerca', con.has(h.son[0]) && con.has(h.son[1]));
}
// Los equipos se ponen a la altura de los proyectos que los llevan, y se tienden los hilos.
function hila(){
  const caja = $('cuLienzo').getBoundingClientRect(), centro = e => { const r = e.getBoundingClientRect(); return r.top - caja.top + r.height/2; };
  if(!piezas || !caja.width) return;
  const estrecho = getComputedStyle($('cuCosas')).position !== 'absolute', cosas = [...piezas.cosas].map(([id, e]) => {
    const suyas = v.vista.obras.filter(o => o.con.includes(id) && piezas.obras.has(o.id)).map(o => centro(piezas.obras.get(o.id)));
    return {e, alto:e.getBoundingClientRect().height, y:suyas.length ? suyas.reduce((a, b) => a + b, 0)/suyas.length : 1e6};
  }).sort((a, b) => a.y - b.y);
  let fin = 0;
  for(const c of cosas){
    if(estrecho){ c.e.style.top = ''; continue; }
    const y = Math.max(fin, c.y === 1e6 ? fin + 10 : c.y - c.alto/2);
    c.e.style.top = Math.round(y) + 'px';
    fin = y + c.alto + 10;
  }
  // Si se han ido acumulando hacia abajo, se suben lo que quepa.
  const tope = Math.max($('cuGrupos').getBoundingClientRect().height, 0);
  if(!estrecho && fin - 10 > tope){
    let suelo = Math.max(tope, cosas.reduce((n, c) => n + c.alto + 10, -10));
    for(const c of [...cosas].reverse()){ const y = Math.min(parseFloat(c.e.style.top), suelo - c.alto); c.e.style.top = Math.round(y) + 'px'; suelo = y - 10; }
    fin = Math.max(tope, cosas.reduce((n, c) => n + c.alto + 10, 0));
  }
  $('cuLienzo').style.minHeight = estrecho ? '' : Math.ceil(fin) + 'px';
  const svg = $('cuHilos'), alto = $('cuLienzo').getBoundingClientRect().height;
  svg.setAttribute('viewBox', '0 0 ' + caja.width + ' ' + alto);
  svg.setAttribute('width', caja.width); svg.setAttribute('height', alto);
  svg.replaceChildren(...(estrecho ? [] : hilos.map(h => {
    const a = h.de.getBoundingClientRect(), b = h.a.getBoundingClientRect();
    const x1 = a.right - caja.left, y1 = a.top - caja.top + a.height/2, x2 = b.left - caja.left, y2 = b.top - caja.top + b.height/2, m = (x2 - x1)*.5;
    h.raya = dibuja('path', {class:'cu-hilo', d:'M' + x1.toFixed(1) + ' ' + y1.toFixed(1) + 'C' + (x1 + m).toFixed(1) + ' ' + y1.toFixed(1) + ' ' + (x2 - m).toFixed(1) + ' ' + y2.toFixed(1) + ' ' + x2.toFixed(1) + ' ' + y2.toFixed(1)});
    return h.raya;
  })));
}

/* ---------- una ficha ---------- */
function enlaza(nombre, dicho){
  const id = la() && la().salen[llano(nombre)];
  if(!id) return null;
  const b = boton('cu-enlace', () => abre(id));
  b.textContent = dicho;
  return b;
}
const lee = (caja, crudo) => { LivFormato.pinta(caja, crudo, enlaza); return caja; };
function parte(titulo, clase, ...dentro){ return crea('section', 'cu-parte ' + (clase || ''), pon_texto('h4', '', titulo), ...dentro); }
function pinta_ficha(){
  const f = la(), w = f.vista, o = obra(f.id), izq = [], der = [];
  const cabeza = crea('div', 'cu-titular', f.clase === 'cliente' ? pon_texto('i', 'cu-sigla', siglas(f.nombre)) : o ? null : icono(f));
  const dueno = o && nota(o.cliente), nombre = crea('div', 'cu-dentro', pon_texto('h3', '', f.nombre));
  cabeza.append(nombre);
  if(o){
    if(o.total) cabeza.append(crea('div', 'cu-dato', aro(o, 27), crea('span', '', pon_texto('b', '', o.hechas + ' de ' + o.total), 'tareas hechas')));
    if(o.dia) cabeza.append(crea('div', 'cu-dato' + (o.tono !== 'cerrado' && faltan(o.dia) < 0 ? ' cu-ojo' : ''), crea('span', '', pon_texto('b', '', dia(o.dia)), o.tono === 'cerrado' ? 'entrega' : plazo(o.dia))));
    const bajo = crea('p', 'cu-linea cu-' + o.tono, pon_texto('span', 'cu-estado', o.estado ? o.estado[0].toUpperCase() + o.estado.slice(1) : TONO[o.tono]), w.codigo ? pon_texto('span', '', w.codigo) : null);
    if(dueno){ const b = boton('cu-enlace', () => abre(dueno.id)); b.textContent = dueno.nombre; bajo.append(b); }
    nombre.append(bajo);
    if(w.que) nombre.append(pon_texto('p', 'cu-que', w.que));
  }else nombre.append(pon_texto('p', 'cu-linea', {cliente:'Cliente', equipo:'Equipo', tema:'Criterio', proyecto:'Proyecto'}[f.clase] + (w.obras.length ? (f.clase === 'cliente' ? ' · ' : ' · en ') + cuantas(w.obras.length, 'proyecto', 'proyectos') : '')));

  if(w.faltan && w.faltan.length) izq.push(parte('Lo que falta', '', crea('ul', 'cu-faltan', ...w.faltan.map(t => {
    const tarde = t.dia && faltan(t.dia) < 0;
    return crea('li', '', crea('span', 'cu-dentro', pon_texto('b', '', t.que), t.mas ? pon_texto('span', 'cu-pie', t.mas) : null),
      t.alta ? pon_texto('em', 'cu-alta', 'Urgente') : null, t.dia ? pon_texto('em', tarde ? 'cu-ojo' : '', (tarde ? 'Era el ' : '') + dia(t.dia)) : null);
  }))));
  if(!o && w.obras.length) izq.push(parte(f.clase === 'cliente' ? 'Sus proyectos' : 'Dónde se ha usado', '', crea('div', 'cu-rejilla', ...w.obras.map(i => tarjeta(obra(i))))));
  if(w.pasado && w.pasado.length) izq.push(parte('Lo que ha pasado', '', crea('ol', 'cu-tiempo', ...w.pasado.map(a =>
    crea('li', a.junta ? 'cu-junta' : '', pon_texto('em', '', dia(a.dia) + (a.junta ? ' · reunión' : '')), pon_texto('p', '', a.texto))))));
  if(w.apuntes.length) izq.push(parte('Apuntes', '', crea('div', 'cu-papeles', ...w.apuntes.map(a => crea('div', 'cu-papel', lee(document.createElement('p'), a.texto), pon_texto('em', '', dia(a.dia)))))));
  if(w.resto) izq.push(parte('Escrito a mano', '', lee(crea('div', 'cu-lee'), w.resto)));
  // La nota de un proyecto que lleva LIV en otro PC, o que ya no esta: tal cual.
  if(!o && f.clase === 'proyecto') izq.unshift(parte('La nota', '', lee(crea('div', 'cu-lee'), f.texto)));
  if(w.con && w.con.length) der.push(parte('Qué lleva', '', crea('div', 'cu-pila', ...w.con.map(c => cosa(nota(c.id), c.porque)))));
  if(w.gente.length) der.push(parte('Quién', '', crea('ul', 'cu-gente', ...w.gente.map(g => crea('li', '', pon_texto('i', 'cu-sigla', siglas(g.nombre)), crea('span', 'cu-dentro', pon_texto('b', '', g.nombre), g.es ? pon_texto('span', 'cu-pie', g.es) : null))))));
  if(w.datos && w.datos.length) der.push(parte('En Monday', '', crea('dl', 'cu-datos', ...w.datos.flatMap(([k, t]) => [pon_texto('dt', '', k), pon_texto('dd', '', t)]))));
  if(!izq.length) izq.push(pon_texto('p', 'cu-vacio', 'Todavía no hay nada apuntado aquí. Escríbelo abajo, o díselo a LIV.'));
  $('cuFicha').replaceChildren(cabeza, crea('div', 'cu-cols' + (der.length ? '' : ' cu-sola'), crea('div', 'cu-col', ...izq), ...(der.length ? [crea('div', 'cu-col', ...der)] : [])));
  $('cuFicha').hidden = v.edita;
  $('cuEscribe').hidden = !v.edita;
  $('cuApunta').hidden = v.edita;
  $('cuApunte').placeholder = f.proyecto ? 'Apuntar en su bitácora…' : 'Apuntar algo…';
  $('cuHace').hidden = v.edita;
  $('cuWeb').hidden = !f.web;
  $('cuQuita').hidden = !!f.proyecto || !!f.monday;
  $('cuQuita').textContent = v.borra ? 'Pulsa otra vez para quitarla' : 'Quitar';
  $('cuQuita').classList.toggle('seguro', v.borra);
}

/* ---------- de donde salen los de Monday ---------- */
const hace = s => { const m = Math.round((Date.now()/1000 - s)/60); return m < 2 ? 'ahora mismo' : m < 60 ? 'hace ' + m + ' min' : m < 1440 ? 'hace ' + Math.round(m/60) + ' h' : 'hace ' + Math.round(m/1440) + ' días'; };
function pinta_monday(){
  const m = v.vista.monday, elige = !!m && !m.sin_mapa && !m.va && (v.cambia || (!m.tablero && !m.no));
  $('cuMonday').hidden = !m;
  if(!m) return;
  $('cuMondayElige').hidden = !elige;
  $('cuMondayHace').hidden = elige || !!m.sin_mapa || m.va;
  $('cuMondayTrae').hidden = !m.tablero;
  $('cuMondayDeja').hidden = !v.cambia;
  $('cuMondayCambia').textContent = m.tablero ? 'Cambiar' : 'Traer mis proyectos de Monday';
  $('cuMondayDice').textContent = m.sin_mapa ? 'Para traer tus proyectos de Monday, primero deja que LIV lo recorra: está en la pestaña «Monday».'
    : m.va ? 'Trayendo tus proyectos de Monday…' : m.mal ? 'De Monday no he podido traer lo último: ' + m.mal
    : m.tablero && !elige ? cuantas(m.cuantos, 'proyecto', 'proyectos') + ' de Monday, de «' + m.tablero.nombre + '»' + (m.visto ? ', ' + hace(m.visto) : '') + '.' : '';
  $('cuMondayDice').hidden = !$('cuMondayDice').textContent;
  if(!elige || $('cuMondayCual').puesto === m.tableros.length) return;
  $('cuMondayCual').puesto = m.tableros.length;   // no se rehace mientras se esta eligiendo
  $('cuMondayCual').replaceChildren(...[...m.tableros, ...(m.tablero ? [{id:'', nombre:'No traer proyectos de Monday'}] : [])].map(t => {
    const o = pon_texto('option', '', t.nombre + (t.espacio ? ' (' + t.espacio + ')' : ''));
    o.value = t.id;
    return o;
  }));
  $('cuMondayCual').value = m.tablero ? m.tablero.id : m.sugerido || (m.tableros[0] || {id:''}).id;
}

function pinta(){
  const d = v.vista, f = la();
  const mal = d && !v.dice && !f && !v.nueva && d.mal.length ? 'No se ha podido escribir en ' + d.mal.map(n => '«' + n + '»').join(', ') + '. Si está abierta en otro programa, ciérrala.' : v.dice;
  $('cuDice').hidden = !mal;
  $('cuDice').textContent = mal;
  $('cuNota').hidden = !f;
  $('cuNueva').hidden = !!f || !v.nueva;
  $('cuTodo').hidden = !!f || v.nueva;
  $('cuAtras').hidden = !f && !v.nueva;
  $('cuFondo').hidden = !!f || v.nueva;
  $('cuMandos').hidden = !!f || v.nueva;
  if(!d) return;
  $('cuDonde').textContent = d.carpeta;
  $('cuDonde').title = d.carpeta;
  pinta_monday();
  const elige = $('cuProyecto'), puesto = elige.value;
  elige.replaceChildren(...['', ...d.proyectos].map(p => { const o = pon_texto('option', '', p || 'Ninguno'); o.value = p; return o; }));
  elige.value = puesto;
  if(f) pinta_ficha();
  else if(!v.nueva) pinta_todo();
}

function arranca(m){
  manos = m;
  $('cuBusca').oninput = () => { v.busca = $('cuBusca').value; if(v.vista) pinta_todo(); };
  $('cuMarcha').onclick = () => { v.todos = false; pinta(); };
  $('cuTodos').onclick = () => { v.todos = true; pinta(); };
  $('cuAtras').onclick = al_principio;
  $('cuCarpeta').onclick = () => manda({que:'carpeta', id:v.elegida});
  $('cuOtra').onclick = () => { v.nueva = true; v.dice = ''; pinta(); $('cuNuevaNombre').focus(); };
  $('cuNueva').onsubmit = async e => {
    e.preventDefault();
    if(await manda({que:'apunta', clase:$('cuClase').value, nombre:$('cuNuevaNombre').value, texto:$('cuNuevaTexto').value, proyecto:$('cuProyecto').value}))
      $('cuNuevaNombre').value = $('cuNuevaTexto').value = $('cuProyecto').value = '';
  };
  $('cuCancela').onclick = al_principio;
  $('cuApunta').onsubmit = async e => {
    e.preventDefault();
    const texto = $('cuApunte').value.trim();
    if(texto && la() && await manda({que:'apunta', id:la().id, texto})) $('cuApunte').value = '';
  };
  $('cuEdita').onclick = () => { v.edita = true; v.borra = false; v.dice = ''; $('cuTexto').value = la().libre; pinta(); $('cuTexto').focus(); };
  $('cuDeja').onclick = () => { v.edita = false; v.dice = ''; trae(); };
  $('cuEscribe').onsubmit = e => { e.preventDefault(); return manda({que:'guarda', id:la().id, sello:la().sello, texto:$('cuTexto').value}); };
  $('cuWeb').onclick = () => manda({que:'monday_abre', id:la().id});
  $('cuMondayTrae').onclick = () => manda({que:'monday_trae', id:v.elegida});
  $('cuMondayCambia').onclick = () => { v.cambia = true; $('cuMondayCual').puesto = 0; pinta(); };
  $('cuMondayDeja').onclick = () => { v.cambia = false; pinta(); };
  $('cuMondayElige').onsubmit = async e => { e.preventDefault(); if(await manda({que:'monday', tablero:$('cuMondayCual').value, id:v.elegida})){ v.cambia = false; pinta(); } };
  $('cuAbre').onclick = () => manda({que:'abre', id:la().id});
  $('cuQuita').onclick = () => { if(!v.borra){ v.borra = true; pinta(); return; } return manda({que:'quita', id:la().id}); };
  if(typeof ResizeObserver === 'function') new ResizeObserver(() => { if(v.vista && !la() && !v.nueva) hila(); }).observe($('cuTodo'));
}
return Object.freeze({arranca, trae});
})();
