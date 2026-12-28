'use strict';
/* Elegir un tablero de Monday: por areas, con buscador, y sin los que la persona haya ocultado. Y elegir cuales se
   ocultan. Ocultar es solo de LIV: en Monday no cambia nada, y LIV los sigue conociendo.

     LivElige.arranca({ve(id), oculta(id,si)})
     LivElige.pon(lista, cual)      los tableros ({id,nombre,area,de,cuantas,oculto}) y el que se esta viendo
     LivElige.abre(boton, eligiendo)

   Los nombres los escriben otros: van solo como texto. */
const LivElige = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const boton = (clase, texto, al) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = al; return b; };
const llano = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const ORDEN = ['Comercial', 'Finanzas', 'Operaciones', 'Dirección'], OTROS = 'Otros tableros';
const v = {lista:[], cual:'', busca:'', eligiendo:false, desde:null, abierta:false, dice:''};
let manos = null;

const lugar = a => ORDEN.includes(a) ? ORDEN.indexOf(a) : a === OTROS ? 99 : 50;
function por_areas(){
  const van = llano(v.busca).split(/\s+/).filter(Boolean), areas = new Map();
  for(const t of v.lista){
    if(t.oculto && !v.eligiendo && t.id !== v.cual) continue;
    const dicho = llano([t.nombre, t.area, t.de].join(' '));
    if(!van.every(p => dicho.includes(p))) continue;
    const a = t.area || OTROS;
    if(!areas.has(a)) areas.set(a, []);
    areas.get(a).push(t);
  }
  const asi = (a, b) => (a.de ? 1 : 0) - (b.de ? 1 : 0) || String(a.de || '').localeCompare(String(b.de || ''), 'es') || a.nombre.localeCompare(b.nombre, 'es', {numeric:true});
  return [...areas].sort((a, b) => lugar(a[0]) - lugar(b[0]) || a[0].localeCompare(b[0], 'es')).map(([n, suyos]) => [n, suyos.sort(asi)]);
}
function fila(t){
  if(!v.eligiendo){
    const b = boton('el-uno', undefined, () => { cierra(); manos.ve(t.id); });
    b.append(crea('b', '', t.nombre), crea('span', '', t.cuantas ? String(t.cuantas) : ''));
    b.title = t.nombre;
    if(t.id === v.cual) b.setAttribute('aria-current', 'true');
    return b;
  }
  const l = crea('label', 'el-uno'), c = crea('input');
  c.type = 'checkbox'; c.checked = !t.oculto;
  c.onchange = async () => {
    const si = !c.checked;
    c.disabled = true; v.dice = '';
    try{ await manos.oculta(t.id, si); t.oculto = si; }
    catch(e){ c.checked = !t.oculto; v.dice = String((e && e.message) || 'No se ha podido.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, ''); }
    c.disabled = false; pinta_pie();
  };
  l.append(c, crea('b', '', t.nombre)); l.title = t.nombre;
  return l;
}
const ocultos = () => v.lista.filter(t => t.oculto).length;
function pinta_pie(){
  const n = ocultos(), dice = crea('span', v.dice ? 'pr-mal' : 'callado', v.dice || (v.eligiendo ? 'Lo que quites deja de salir aquí y en «Áreas». En Monday no cambia nada.' : n ? n === 1 ? 'Hay 1 oculto.' : 'Hay ' + n + ' ocultos.' : ''));
  dice.setAttribute('role', 'status');
  $('mtListaPie').replaceChildren(dice, v.eligiendo ? boton('lleno', 'Listo', cierra) : boton('', 'Elegir cuáles se ven', () => { v.eligiendo = true; pinta(); }));
}
function pinta(){
  const cajas = por_areas().map(([n, suyos]) => {
    const s = crea('section', 'el-area'); s.append(crea('h4', '', n));
    let de = '';
    for(const t of suyos){
      if((t.de || '') !== de){ de = t.de || ''; if(de) s.append(crea('p', 'el-carpeta', de)); }
      s.append(fila(t));
    }
    return s;
  });
  $('mtLista').replaceChildren(...(cajas.length ? cajas : [crea('p', 'vacio', v.busca ? 'Ningún tablero se llama así.' : 'Todavía no conozco ningún tablero.')]));
  $('mtListaTitulo').textContent = v.eligiendo ? 'Qué tableros se ven' : 'Tableros';
  pinta_pie();
}
function pon(lista, cual){
  v.lista = lista; v.cual = cual;
  const t = lista.find(x => x.id === cual), b = $('mtElige');
  b.replaceChildren(crea('b', '', t ? t.nombre : 'Elegir tablero'), crea('span', '', t ? t.de || t.area || t.espacio || '' : ''), crea('i', '', ''));
  b.setAttribute('aria-label', 'Tablero: ' + (t ? t.nombre : 'ninguno') + '. Elegir otro');
}
function coloca(){
  const caja = $('mtTableros');
  if(!v.desde.getBoundingClientRect) return;
  const r = v.desde.getBoundingClientRect();
  caja.style.left = Math.max(12, Math.min(r.left, innerWidth - caja.offsetWidth - 12)) + 'px';
  const bajo = innerHeight - r.bottom - 18, cabe = bajo >= 300;
  caja.style.maxHeight = (cabe ? bajo : innerHeight - 24) + 'px';
  caja.style.top = (cabe ? r.bottom + 6 : 12) + 'px';
}
function abre(desde, eligiendo){
  if(v.abierta){ cierra(); return; }
  Object.assign(v, {desde, eligiendo:!!eligiendo, busca:'', dice:'', abierta:true});
  $('mtListaBusca').value = '';
  pinta();
  const caja = $('mtTableros');
  caja.hidden = false;
  if(caja.showPopover) caja.showPopover();
  coloca();
  desde.setAttribute('aria-expanded', 'true');
  $('mtListaBusca').focus();
}
function cierra(){
  if(!v.abierta) return;
  v.abierta = false;
  const caja = $('mtTableros');
  if(caja.hidePopover) caja.hidePopover();
  caja.hidden = true;
  v.desde.setAttribute('aria-expanded', 'false');
  if(v.desde.isConnected !== false) v.desde.focus();
}
function tecla(e){
  if(e.key === 'Escape'){ e.preventDefault(); e.stopPropagation(); cierra(); return; }
  const todas = [...$('mtLista').querySelectorAll('button,input')], i = todas.indexOf(document.activeElement);
  if(e.key === 'Enter' && e.target === $('mtListaBusca')){ e.preventDefault(); if(!v.eligiendo && v.busca && todas.length) todas[0].click(); return; }
  const va = e.key === 'ArrowDown' ? i + 1 : e.key === 'ArrowUp' ? i - 1 : null;
  if(va === null) return;
  e.preventDefault();
  if(va < 0) $('mtListaBusca').focus(); else if(todas[va]) todas[va].focus();
}
function arranca(m){
  manos = m;
  $('mtElige').onclick = () => abre($('mtElige'));
  $('mtListaBusca').oninput = () => { v.busca = $('mtListaBusca').value.trim(); pinta(); };
  $('mtTableros').onkeydown = tecla;
  document.addEventListener('pointerdown', e => { if(v.abierta && !$('mtTableros').contains(e.target) && !v.desde.contains(e.target)) cierra(); }, true);
  window.addEventListener('resize', () => { if(v.abierta) coloca(); });
}
return Object.freeze({arranca, pon, abre, cierra, _:v});
})();
