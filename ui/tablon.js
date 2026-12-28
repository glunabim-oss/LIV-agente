'use strict';
/* Un tablero de Monday entero, como se ve alli: grupos, columnas y colores. La web de Monday no se deja poner dentro
   de otra ventana, asi que esto lo pinta LIV con lo que da su API; y la de verdad se abre al lado con un boton.

     LivTablon.arranca(manos)      una vez
     LivTablon.tableros(lista,gente)  los que hay para elegir, y quien puede llevar una tarea
     LivTablon.abre(id,tarea,entera)  ensenar ese (y senalar una tarea, o abrirla entera al lado); siempre lo vuelve a pedir
     LivTablon.cual()              el que se esta viendo: {id, nombre}
     LivTablon.trae()              pedir el que haya, si no esta o lleva un rato

   Pulsar una celda la cambia en Monday en el momento: es la mano de la persona, igual que alli. Lo que escriben otros
   (tareas, estados, nombres) va solo como texto. */
const LivTablon = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const boton = (clase, texto, al) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = al; return b; };
const en_llano = e => String((e && e.message) || 'No se ha podido.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const RATO = 60000, CAMBIAN = ['status', 'date', 'people', 'numbers', 'text', 'long_text', 'checkbox'];
const v = {id:'', d:null, lista:[], gente:[], busca:'', celda:'', plegados:new Set(), todas:new Set(), ancho:0, pide:0, visto:0, dice:'', senala:'', menu:null, yendo:false, colores:{}, f:null};    // `f`: la tarea abierta al lado
let manos = null;

/* ---------- pedirlo ---------- */
async function trae(ya){
  if(!v.id){ const t = v.lista.find(x => x.sigue) || v.lista[0]; if(!t) return pinta(); v.id = t.id; }
  if(!ya && v.d && v.d.id === v.id && Date.now() - v.visto < RATO) return pinta();
  const n = ++v.pide, id = v.id, busca = v.busca;
  v.yendo = true; v.dice = '';
  pinta();
  try{
    const d = await manos.tabla({tablero:id, busca});
    if(n !== v.pide) return;
    v.d = d; v.visto = Date.now(); v.celda = '';
    colorea(d.filas);
  }catch(e){ if(n !== v.pide) return; v.dice = en_llano(e); }
  v.yendo = false;
  pinta();
  if(v.senala){ const f = $('mEntero').querySelector && $('mEntero').querySelector('.mt-esta'); if(f) f.scrollIntoView({block:'center'}); }
}
async function mas(b){
  const n = v.pide;
  b.disabled = true; b.textContent = 'Trayendo…';
  try{
    const d = await manos.tabla({tablero:v.id, sigue:v.d.sigue});
    if(n !== v.pide) return;
    const ya = new Set(v.d.filas.map(f => f.id));
    v.d.filas.push(...d.filas.filter(f => !ya.has(f.id))); v.d.sigue = d.sigue;
    colorea(d.filas);
  }catch(e){ v.dice = en_llano(e); }
  pinta();
}
function abre(id, tarea, entera){
  if(String(id) !== v.id){ v.f = null; v.d = null; v.busca = ''; $('mtBusca').value = ''; v.plegados.clear(); }
  v.id = String(id); v.senala = String(tarea || ''); v.celda = '';
  if(v.senala && v.busca){ v.busca = ''; $('mtBusca').value = ''; }
  const va = trae(true);
  if(entera && v.senala) ve_ficha(v.senala);
  return va;
}

/* ---------- una tarea entera, al lado ---------- */
async function ve_ficha(id, nombre){
  const f = v.f = {id:String(id), tablero:v.id, nombre:nombre || '', d:null, mal:'', campo:v.f && v.f.id === String(id) ? v.f.campo : null, manda:false};
  pinta();
  try{ const d = await manos.tabla({tablero:f.tablero, ficha:f.id}); f.d = d; colorea([d.fila]); f.nombre = d.fila.nombre; }
  catch(e){ f.mal = en_llano(e); }
  if(v.f === f) pinta();
}
function cierra_ficha(){ v.f = null; v.celda = ''; pinta(); }
async function publica(f){
  const escribe = f.campo.value.trim();
  if(!escribe || f.manda) return;
  f.manda = true; f.mal = ''; pinta_ficha();
  try{ f.d = await manos.tabla({tablero:f.tablero, tarea:f.id, nombre:f.nombre, escribe}); f.campo.value = ''; }
  catch(e){ f.mal = en_llano(e); }
  f.manda = false;
  if(v.f === f) pinta_ficha();
}
const cuando = t => { const c = new Date(t); return isNaN(c) ? '' : c.toLocaleDateString('es', {day:'numeric', month:'short', ...(c.getFullYear() === new Date().getFullYear() ? {} : {year:'numeric'})}) + ', ' + c.toLocaleTimeString('es', {hour:'2-digit', minute:'2-digit'}); };
function escrito(u, dentro){
  const e = crea(dentro ? 'div' : 'li', 'mt-fdice');
  e.append(crea('b', '', u.quien || 'Alguien'), crea('small', '', ' · ' + cuando(u.cuando)));
  if(u.dice) e.append(crea('p', '', u.dice));
  if(u.archivos.length) e.append(crea('small', '', 'Archivos: ' + u.archivos.join(', ')));
  e.append(...u.respuestas.map(r => escrito(r, true)));
  return e;
}
function subtarea(s){
  const li = crea('li', 'mt-fsub'), que = crea('div', '', s.nombre), b = crea('b', s.estado.color ? 'mt-color' : '', s.estado.t || 'Sin estado');
  const mas = [s.quien, /^\d{4}-\d\d-\d\d$/.test(s.dia) ? s.dia.slice(8) + '/' + s.dia.slice(5, 7) + '/' + s.dia.slice(0, 4) : ''].filter(Boolean).join(' · ');
  if(mas) que.append(crea('small', '', mas));
  if(s.estado.color) b.style.backgroundColor = s.estado.color;
  li.append(que, b);
  return li;
}
function pinta_ficha(){
  const caja = $('mtFicha'), f = v.f;
  caja.hidden = !f;
  if(!f) return caja.replaceChildren();
  const arriba = crea('div', 'mt-farriba'), x = boton('mt-fcierra', '×', cierra_ficha), abajo = [], y = caja.scrollTop, estaba = f.campo && document.activeElement === f.campo;
  x.setAttribute('aria-label', 'Cerrar la tarea');
  arriba.append(crea('h3', '', f.nombre || 'Trayendo la tarea…'), x);
  if(f.mal){ const p = crea('p', 'callado', f.mal); p.setAttribute('role', 'alert'); abajo.push(p); }
  if(f.d){
    const fila = f.d.fila, mano = crea('div', 'mt-fmano'), d = v.d && v.d.id === f.tablero ? v.d : null;
    const g = d && d.grupos.find(z => z.id === fila.grupo);
    if(g && g.n) mano.append(crea('span', 'callado', g.n));
    mano.append(boton('', 'Pedir a LIV', () => manos.escribe('En Monday, con la tarea «' + fila.nombre + '» del tablero «' + (d ? d.nombre : '') + '»: ')));
    if(fila.url) mano.append(boton('', 'Abrir en Monday', () => al_lado(fila.url)));
    abajo.push(mano);
    for(const c of d ? d.columnas : []){
      const z = fila.celdas[c.id], tiene = z && (z.t || z.si || (z.archivos || []).length);
      if(!tiene && c.tipo !== 'file' && !CAMBIAN.includes(c.tipo)) continue;
      const dato = crea('div', 'mt-fdato');
      dato.append(crea('span', '', c.n), celda(fila, c, 'f'));
      abajo.push(dato);
    }
    if(f.d.subtareas.length){
      const t = crea('h4', '', 'Subtareas'), l = crea('ul');
      t.append(crea('i', '', String(f.d.subtareas.length)));
      l.append(...f.d.subtareas.map(subtarea));
      abajo.push(t, l);
    }
    abajo.push(crea('h4', '', 'Actualizaciones'));
    if(!f.campo){ f.campo = crea('textarea'); f.campo.maxLength = 5000; f.campo.placeholder = 'Escribir una actualización…'; f.campo.setAttribute('aria-label', 'Escribir una actualización'); }
    const forma = crea('form', 'mt-fescribe'), pie = crea('div'), b = crea('button', '', f.manda ? 'Publicando…' : 'Publicar');
    b.type = 'submit'; b.disabled = f.manda || !f.campo.value.trim(); f.campo.disabled = f.manda;
    f.campo.oninput = () => { b.disabled = !f.campo.value.trim(); };
    forma.onsubmit = e => { e.preventDefault(); return publica(f); };
    pie.append(crea('span', '', 'La verá quien pueda ver la tarea.'), b);
    forma.append(f.campo, pie);
    const l = crea('ul');
    l.append(...(f.d.escrito.length ? f.d.escrito.map(u => escrito(u)) : [crea('li', 'mt-fdice callado', 'Nadie ha escrito nada todavía.')]));
    abajo.push(forma, l);
  }
  caja.replaceChildren(arriba, ...abajo);
  caja.scrollTop = y;
  if(estaba && !f.campo.disabled) f.campo.focus();
}
const colorea = filas => { for(const f of filas) for(const [c, x] of Object.entries(f.celdas)) if(x.color) (v.colores[c] = v.colores[c] || {})[x.t] = x.color; };

/* ---------- cambiar una celda ---------- */
async function guarda(f, c, que, td){
  v.celda = '';
  td.replaceChildren(crea('span', 'mt-callada', 'Guardando…'));
  v.dice = '';
  try{ cambia_fila(f, await que()); }
  catch(e){ v.dice = en_llano(e); }
  pinta();
}
function cambia_fila(f, d){
  const i = v.d ? v.d.filas.findIndex(x => x.id === f.id) : -1;
  if(i >= 0 && d && d.fila){ v.d.filas[i] = d.fila; colorea([d.fila]); }
  if(v.f && v.f.d && v.f.id === f.id && d && d.fila) v.f.d.fila = d.fila;
}
const pon = (f, c, valor, td) => guarda(f, c, () => manos.tabla({tablero:v.id, tarea:f.id, nombre:f.nombre, columna:c.id, valor}), td);
const cierra = () => { if(v.celda){ v.celda = ''; pinta(); } };
/* Elegir un estado o una persona. No es la lista del navegador: esa tapa de gris el color de la opcion por la que se
   pasa, y no se sabe cual se esta eligiendo. Aqui cada una lleva siempre su color y solo una va senalada. */
function menu(f, c, x, td, ancla){
  const caja = crea('div', 'mt-menu'), de_estado = c.tipo === 'status', puestos = de_estado ? [x.t] : x.t.split(', ');
  const hay = de_estado ? (c.estados || []).map(e => [e, e, e]) : v.gente.map(g => [g.id, g.nombre + (g.agente ? ' (agente)' : ''), g.nombre]);
  const solo = puestos.length === 1, todas = hay.map(([valor, texto, nombre]) => {
    const suya = puestos.includes(nombre), color = de_estado && ((c.tonos || {})[texto] || (v.colores[c.id] || {})[texto]);
    const b = boton('mt-opcion' + (color ? ' mt-color' : ''), undefined, () => { if(suya && solo) cierra(); else pon(f, c, valor, td); });
    if(color) b.style.backgroundColor = color;
    b.append(crea('span', '', texto), crea('i', '', suya ? '✓' : ''));
    b.setAttribute('role', 'option'); b.setAttribute('aria-selected', String(suya));
    b.onpointerenter = () => b.focus({preventScroll:true});      // raton y teclado senalan la misma: nunca hay dos
    return b;
  });
  caja.setAttribute('role', 'listbox'); caja.setAttribute('aria-label', c.n + ' de ' + f.nombre); caja.setAttribute('popover', 'manual');
  caja.append(...(todas.length ? todas : [crea('p', 'callado', de_estado ? 'Esta columna no tiene estados.' : 'Todavía no conozco a tu gente de Monday.')]));
  caja.onkeydown = e => {
    const i = todas.indexOf(document.activeElement), n = todas.length;
    let va = -1;
    if(e.key === 'Escape' || e.key === 'Tab'){ e.preventDefault(); e.stopPropagation(); cierra(); return; }
    if(e.key === 'ArrowDown') va = (i + 1) % n; else if(e.key === 'ArrowUp') va = (i + n - 1) % n; else if(e.key === 'Home') va = 0; else if(e.key === 'End') va = n - 1;
    else if(e.key.length === 1 && e.key !== ' ') for(let k = 1; k <= n && va < 0; k++) if(hay[(i + k + n) % n][1].toLowerCase().startsWith(e.key.toLowerCase())) va = (i + k + n) % n;
    if(va >= 0 && n){ e.preventDefault(); e.stopPropagation(); todas[va].focus(); }
  };
  return {caja, ancla, foco:todas[Math.max(0, hay.findIndex(h => puestos.includes(h[2])))] || caja};
}
function coloca(){                                // debajo de su celda; si no cabe, encima. Si la celda deja de verse, se cierra
  const {caja, ancla} = v.menu, r = ancla.getBoundingClientRect(), marco = ancla.closest('.mt-caja,.mt-ficha').getBoundingClientRect();
  if(r.bottom < marco.top || r.top > marco.bottom) return cierra();
  caja.style.minWidth = Math.max(r.width, 190) + 'px';
  const alto = caja.offsetHeight, bajo = innerHeight - r.bottom - 12, arriba = bajo < alto && r.top - 12 > bajo;
  caja.style.maxHeight = Math.max(120, arriba ? r.top - 12 : bajo) + 'px';
  caja.style.left = Math.max(8, Math.min(r.left, innerWidth - caja.offsetWidth - 8)) + 'px';
  caja.style.top = (arriba ? Math.max(8, r.top - 4 - caja.offsetHeight) : r.bottom + 4) + 'px';
}
function editor(f, c, x, td, clave){
  const campo = crea('input');
  campo.type = c.tipo === 'date' ? 'date' : 'text';
  campo.value = c.tipo === 'date' ? x.t.slice(0, 10) : x.t;
  campo.onkeydown = e => { if(e.key === 'Enter'){ e.preventDefault(); if(campo.value !== x.t && (campo.value || c.tipo.includes('text'))) pon(f, c, campo.value, td); else cierra(); } };
  if(c.tipo === 'date') campo.onchange = () => { if(/^\d{4}-\d\d-\d\d$/.test(campo.value) && campo.value >= '2000') campo.dataset.listo = '1'; };
  campo.setAttribute('aria-label', c.n + ' de ' + f.nombre);
  // Al salir de una fecha elegida se guarda; de lo demas, se deja como estaba.
  campo.onblur = () => { if(v.celda !== clave) return; if(campo.dataset.listo && campo.value !== x.t.slice(0, 10)) pon(f, c, campo.value, td); else cierra(); };
  const al_tecla = campo.onkeydown;
  campo.onkeydown = e => { if(e.key === 'Escape'){ e.stopPropagation(); cierra(); } else if(al_tecla) al_tecla(e); };
  return campo;
}
function archivos(f, c, x, td){
  const caja = crea('div', 'mt-archivos'), entrada = crea('input'), b = boton('mt-pone', 'Subir', () => entrada.click());
  for(const n of (x.archivos || []).slice(0, 3)){ const s = crea('span', '', n); s.title = n; caja.append(s); }
  if((x.archivos || []).length > 3) caja.append(crea('span', '', 'y ' + (x.archivos.length - 3) + ' más'));
  entrada.type = 'file'; entrada.hidden = true;
  entrada.onchange = () => { const a = entrada.files && entrada.files[0]; if(a) guarda(f, c, () => manos.archivo({tablero:v.id, tarea:f.id, columna:c.id}, a), td); };
  b.setAttribute('aria-label', 'Subir un archivo a ' + c.n + ' de ' + f.nombre);
  caja.append(b, entrada);
  return caja;
}
// 4500000 se lee 4.500.000. Lo que no sea un numero pelado (con su moneda, un porcentaje) se deja como viene.
const con_puntos = t => /^-?\d+(\.\d+)?$/.test(t) ? t.replace('.', ',').replace(/\d+/, n => n.replace(/\B(?=(\d{3})+$)/g, '.')) : t;
function celda(f, c, donde){
  const x = f.celdas[c.id] || {t:''}, td = crea('td', 'mt-' + c.tipo), clave = (donde || '') + f.id + '|' + c.id;
  if(c.tipo === 'file'){ td.append(archivos(f, c, x, td)); return td; }
  const de_lista = c.tipo === 'status' || c.tipo === 'people', abierta = v.celda === clave;
  if(abierta && !de_lista){
    const campo = editor(f, c, x, td, clave);
    td.append(campo);
    td.className += ' mt-abierta';
    setTimeout(() => { campo.focus(); try{ if(campo.showPicker && campo.type !== 'text') campo.showPicker(); }catch(e){} }, 0);
    return td;
  }
  if(c.tipo === 'checkbox'){
    const i = crea('input');
    i.type = 'checkbox'; i.checked = !!x.si;
    i.setAttribute('aria-label', c.n + ' de ' + f.nombre);
    i.onchange = () => pon(f, c, i.checked ? 'si' : 'no', td);
    td.append(i);
    return td;
  }
  const texto = c.tipo === 'date' && /^\d{4}-\d\d-\d\d/.test(x.t) ? x.t.slice(8, 10) + '/' + x.t.slice(5, 7) + '/' + x.t.slice(0, 4) : c.tipo === 'numbers' ? con_puntos(x.t) : x.t;
  if(!CAMBIAN.includes(c.tipo)){ td.append(crea('span', '', texto)); td.title = x.t; return td; }
  const b = boton('mt-valor', undefined, () => { v.celda = clave; pinta(); });
  b.append(crea('span', '', texto));
  b.title = x.t || 'Poner ' + c.n;
  b.setAttribute('aria-label', c.n + ': ' + (texto || 'vacío') + '. Cambiar');
  if(c.tipo === 'status' && x.color){ b.style.backgroundColor = x.color; b.className += ' mt-color'; }
  td.append(b);
  if(de_lista){ b.setAttribute('aria-haspopup', 'listbox'); b.setAttribute('aria-expanded', String(abierta)); }
  if(abierta){
    const m = v.menu = menu(f, c, x, td, b);
    td.append(m.caja);
    td.className += ' mt-abierta';
    b.onclick = cierra;
    setTimeout(() => { if(v.menu !== m) return; if(m.caja.showPopover) m.caja.showPopover(); coloca(); if(v.menu === m) m.foco.focus({preventScroll:true}); }, 0);
  }
  return td;
}

/* ---------- que quepa sin moverse de lado ---------- */
// De cada tipo: lo menos con que se lee, lo mas que merece, y cuanto importa si hay que elegir.
const MEDIDA = {status:[84, 170, 6], people:[88, 180, 5], date:[88, 120, 5], file:[118, 300, 4], numbers:[74, 140, 4],
  long_text:[96, 320, 3], text:[84, 260, 3], checkbox:[54, 90, 2]}, OTRA = [80, 200, 1];
const lleno = (c, filas) => filas.some(f => { const x = f.celdas[c.id]; return x && (x.t || x.si || (x.archivos || []).length); });
function pide_ancho(c, filas){                    // lo que ocuparia lo suyo en un renglon, entre su minimo y su maximo
  const [poco, mucho] = MEDIDA[c.tipo] || OTRA;
  let n = 0, palabra = 0;                        // `palabra`: lo que no se puede partir (un importe, un nombre)
  for(const f of filas){
    const x = f.celdas[c.id];
    if(!x) continue;
    if(c.tipo !== 'file' && c.tipo !== 'date' && x.t) palabra = Math.max(palabra, ...(c.tipo === 'numbers' ? con_puntos(x.t) : x.t).split(/\s+/).map(p => p.length));
    n = Math.max(n, c.tipo === 'file' ? (x.archivos || []).slice(0, 2).join('').length*6.6 + 84 : c.tipo === 'date' ? 82 : ((c.tipo === 'numbers' ? con_puntos(x.t || '') : x.t) || '').length*7.4 + 20);
  }
  // El titulo puede ir en dos renglones, pero su palabra mas larga entera.
  const titulo = Math.max(...c.n.split(/\s+/).map(p => p.length))*7.4 + 18;
  const menos = Math.min(150, Math.max(poco, titulo, palabra*7.4 + 14));
  return {menos, mas:Math.max(menos, Math.min(mucho, n, 1e4))};
}
/* Reparte `ancho` entre las columnas. Si no caben ni apretadas, se guardan las que menos dicen: primero las que estan
   vacias, luego por lo que importa su tipo. Las guardadas se ensenan con un boton. */
function reparte(columnas, filas, ancho, todas){
  const largo = Math.max(0, ...filas.map(f => f.nombre.length))*7.3 + 34;
  const nombre = {menos:Math.min(210, Math.max(150, largo)), mas:Math.min(380, Math.max(180, largo))};
  let van = columnas.map((c, i) => ({c, i, ...pide_ancho(c, filas), vale:(lleno(c, filas) ? 10 : 0) + (MEDIDA[c.tipo] || OTRA)[2]}));
  const suma = (k, l) => l.reduce((n, x) => n + x[k], nombre[k]);
  if(!todas){
    const fuera = [...van].sort((a, b) => a.vale - b.vale || b.i - a.i);
    while(van.length > 1 && suma('menos', van) > ancho){ const q = fuera.shift(); van = van.filter(x => x !== q); }
  }
  const menos = suma('menos', van), mas = suma('mas', van), partes = [nombre, ...van];
  const cuanto = mas > menos ? Math.max(0, Math.min(1, (ancho - menos)/(mas - menos))) : 1;
  // Lo que sobra se reparte en proporcion; en enteros, y el pico para el nombre.
  const estira = Math.max(1, ancho/Math.max(1, mas));
  const px = partes.map(x => Math.floor((x.menos + (x.mas - x.menos)*cuanto)*(cuanto === 1 ? estira : 1)));
  const total = px.reduce((a, b) => a + b, 0);
  if(total < ancho) px[0] += ancho - total;
  return {columnas:van.map(x => x.c), px, faltan:columnas.length - van.length, cabe:menos <= ancho};
}

/* ---------- pintarlo ---------- */
function al_lado(url){                           // la web de verdad, en su ventana, ocupando la derecha de la pantalla
  if(!/^https:\/\/[a-z0-9-]+\.monday\.com\//i.test(url || '')){ v.dice = 'No tengo su dirección en Monday.'; return pinta(); }
  const s = window.screen, ancho = Math.round(s.availWidth*.6);
  window.open(url, '_blank', 'popup,noopener,noreferrer,width=' + ancho + ',height=' + s.availHeight + ',left=' + ((s.availLeft || 0) + s.availWidth - ancho) + ',top=' + (s.availTop || 0));
}
function grupo(g, filas, columnas){
  const cuerpo = crea('tbody'), tr = crea('tr', 'mt-grupo'), th = crea('th'), plegado = v.plegados.has(g.id);
  const b = boton('', (plegado ? '▸ ' : '▾ ') + (g.n || 'Sin grupo'), () => { if(plegado) v.plegados.delete(g.id); else v.plegados.add(g.id); pinta(); });
  b.setAttribute('aria-expanded', String(!plegado));
  if(g.color) b.style.color = g.color;
  th.append(b, crea('i', '', String(filas.length)));
  th.scope = 'rowgroup';
  const resto = crea('td'); resto.colSpan = columnas.length;
  tr.append(th, resto);
  cuerpo.append(tr);
  if(!plegado) for(const f of filas){
    const fila = crea('tr', f.id === v.senala ? 'mt-esta' : ''), nombre = crea('th', 'mt-nombre'), que = crea('div');
    nombre.scope = 'row';
    if(g.color) nombre.style.borderLeftColor = g.color;
    const n = boton('mt-abre', undefined, () => ve_ficha(f.id, f.nombre)); n.append(crea('span', '', f.nombre)); n.title = f.nombre;
    que.append(n);
    nombre.append(que);
    fila.append(nombre, ...columnas.map(c => celda(f, c)));
    cuerpo.append(fila);
  }
  return cuerpo;
}
function pinta(){
  v.menu = null;
  pinta_ficha();
  const d = v.d && v.d.id === v.id ? v.d : null, elige = $('mtElige'), caja = $('mtTabla'), mas_columnas = $('mtColumnas');
  $('mtDice').textContent = v.dice; $('mtDice').hidden = !v.dice;
  elige.replaceChildren(...v.lista.map(t => { const o = crea('option', '', t.nombre + (t.espacio ? ' · ' + t.espacio : '')); o.value = t.id; o.selected = t.id === v.id; return o; }));
  elige.value = v.id;
  $('mtAlDia').disabled = v.yendo; $('mtAlDia').textContent = v.yendo ? 'Mirando…' : 'Actualizar';
  if(!d){ mas_columnas.hidden = true; caja.replaceChildren(crea('p', 'vacio', v.yendo ? 'Trayendo el tablero de Monday…' : v.lista.length ? 'No he podido traerlo.' : 'Todavía no conozco ningún tablero.')); return; }
  const ancho = Math.floor(caja.clientWidth || 0), todas = v.todas.has(d.id);
  const r = ancho ? reparte(d.columnas, d.filas, ancho, todas) : {columnas:d.columnas, px:null, faltan:0, cabe:true};
  v.ancho = ancho;
  mas_columnas.hidden = !r.faltan && !(todas && !r.cabe);
  mas_columnas.textContent = r.faltan ? 'Ver ' + (r.faltan === 1 ? 'una columna' : r.faltan + ' columnas') + ' más' : 'Ajustar a la pantalla';
  mas_columnas.title = r.faltan ? 'No caben: ' + d.columnas.filter(c => !r.columnas.includes(c)).map(c => c.n).join(', ') : '';
  const tabla = crea('table', 'mt'), cab = crea('thead'), tr = crea('tr'), primera = crea('th', 'mt-nombre', 'Tarea'), x = caja.scrollLeft, y = caja.scrollTop;
  if(r.px){
    const ajuste = crea('colgroup');
    ajuste.append(...r.px.map(n => { const c = crea('col'); c.style.width = n + 'px'; return c; }));
    tabla.append(ajuste);
    tabla.style.width = r.px.reduce((a, b) => a + b, 0) + 'px';
  }
  tr.append(primera, ...r.columnas.map(c => { const th = crea('th', 'mt-' + c.tipo, c.n); th.scope = 'col'; th.title = c.n; th.replaceChildren(crea('span', '', c.n)); return th; }));
  cab.append(tr); tabla.append(cab);
  const por = new Map(d.grupos.map(g => [g.id, []]));
  for(const f of d.filas){ if(!por.has(f.grupo)) por.set(f.grupo, []); por.get(f.grupo).push(f); }
  for(const [id, filas] of por) if(filas.length || !d.busca && !d.sigue) tabla.append(grupo(d.grupos.find(g => g.id === id) || {id, n:'', color:''}, filas, r.columnas));
  const abajo = [];
  if(!d.filas.length) abajo.push(crea('p', 'vacio', d.busca ? 'Ninguna tarea con «' + d.busca + '».' : 'Este tablero no tiene tareas.'));
  if(d.sigue){ const b = boton('mt-mas', 'Traer más tareas', () => mas(b)); abajo.push(b); }
  if(d.de_mas) abajo.push(crea('p', 'callado', 'Tiene ' + d.de_mas + ' columnas más, que se ven en Monday.'));
  caja.replaceChildren(tabla, ...abajo);
  caja.scrollLeft = x; caja.scrollTop = y;
}
function tableros(lista, gente){
  v.lista = [...lista].sort((a, b) => b.sigue - a.sigue);
  v.gente = gente;
}
function arranca(m){
  manos = m;
  $('mtElige').onchange = () => m.ve($('mtElige').value);
  // Pulsar fuera de la lista abierta la cierra. Se espera a que el clic llegue a lo que se ha pulsado: si es otra
  // celda, se abre esa y aqui ya no hay nada que cerrar.
  document.addEventListener('click', e => { const abierta = v.menu; if(abierta && !abierta.caja.contains(e.target)) setTimeout(() => { if(v.menu === abierta) cierra(); }, 0); }, true);
  document.addEventListener('scroll', e => { if(v.menu && e.target !== v.menu.caja) coloca(); }, true);
  window.addEventListener('resize', () => { if(v.menu) coloca(); });
  $('mtAlDia').onclick = () => { trae(true); if(v.f && !v.f.manda) ve_ficha(v.f.id, v.f.nombre); };
  $('mtColumnas').onclick = () => { if(!v.todas.delete(v.id)) v.todas.add(v.id); $('mtTabla').scrollLeft = 0; pinta(); };
  // Al cambiar de tamano la ventana se vuelve a repartir; con una celda abierta no, que se perderia lo escrito.
  if(typeof ResizeObserver === 'function') new ResizeObserver(() => { if(v.d && !v.celda && Math.abs($('mtTabla').clientWidth - v.ancho) > 1) pinta(); }).observe($('mtTabla'));
  $('mtFuera').onclick = () => { const t = v.lista.find(x => x.id === v.id); al_lado(v.d && v.d.id === v.id && v.d.url || t && t.url); };
  $('mtForma').onsubmit = e => { e.preventDefault(); v.busca = $('mtBusca').value.trim(); v.senala = ''; trae(true); };
  $('mtBusca').oninput = () => { if(!$('mtBusca').value && v.busca){ v.busca = ''; trae(true); } };
}
const cual = () => ({id:v.id, nombre:(v.lista.find(t => t.id === v.id) || {}).nombre || ''});
return Object.freeze({arranca, tableros, abre, trae, cual, _:{v, pinta, reparte, ve_ficha}});
})();
