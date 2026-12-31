'use strict';
/* Las empresas de la persona: sus proyectos separados por empresa, y la hoja donde se ponen.

     LivEmpresas.arranca(manos)   una vez. manos = {manda(cuerpo) -> si ha ido, filtra(id), dice() -> por que no}
     LivEmpresas.barra(v, o)      los botones de arriba: todas, cada una y las que no tienen
     LivEmpresas.vale(p, o)       si ese proyecto entra en la que se mira
     LivEmpresas.grupos(v, son, fila)   los renglones de la lista, cada empresa con su titulo
     LivEmpresas.cual(f)          el desplegable de un proyecto, y por que se sabe; vacio si no lleva empresas
     LivEmpresas.nombre(f)        como se llama la suya
     LivEmpresas.logo(f)          con que formato sale, si no es el suyo
     LivEmpresas.codigo(p)        su codigo, si su nombre no lo lleva ya
     LivEmpresas.elige(sel, id)   llena el desplegable del formulario

   De quien es cada uno lo decide el servidor, por datos fijos. Lo que no se sabe sale aparte, para decirlo con un clic. */
const LivEmpresas = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const boton = (clase, texto, al) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = al; return b; };
const SIN = 'sin';
let manos = null, vista = null, hoja = null, seguro = '', reloj = 0;
const hay = () => (vista && vista.empresas) || [];
const punto = color => { const p = crea('i', 'em-punto'); p.dataset.color = String(color); return p; };
const mias = () => hay().filter(e => !e.de);                    // las principales; las demas son solo un formato de una de ellas
const logo = f => f && f.suya && f.suya !== f.empresa ? (hay().find(e => e.id === f.suya) || {nombre:''}).nombre : '';
const nombre = f => (hay().find(e => e.id === (f && f.empresa)) || {nombre:''}).nombre;
const palabras = t => (String(t || '').toLowerCase().match(/[a-z0-9]+/g) || []).join(' ');
const codigo = p => p.codigo && !(' ' + palabras(p.nombre) + ' ').includes(' ' + palabras(p.codigo) + ' ') ? p.codigo : '';      // si ya va en el nombre, no se repite
const vale = (p, o) => !hay().length || !o.empresa || (o.empresa === SIN ? !p.empresa : p.empresa === o.empresa);

function barra(v, o){
  vista = v;
  const caja = document.getElementById('caEmpresas'), todos = ((v && v.proyectos) || []).filter(p => p.donde === o.donde);
  if(o.empresa && o.empresa !== SIN && !hay().some(e => e.id === o.empresa)) manos.filtra('');      // la han quitado
  const una = (id, texto, n, color) => {
    const b = boton('em-boton', undefined, () => manos.filtra(id));
    if(color) b.append(punto(color));
    b.append(crea('span', '', texto), crea('em', '', String(n)));
    b.setAttribute('aria-pressed', String((o.empresa || '') === id));
    return b;
  };
  const sin = todos.filter(p => !p.empresa).length;
  caja.hidden = !v || !(v.proyectos || []).length && !hay().length;
  caja.replaceChildren(...(hay().length ? [una('', 'Todas', todos.length), ...mias().map(e => una(e.id, e.nombre, todos.filter(p => p.empresa === e.id).length, e.color)),
    ...(sin || o.empresa === SIN ? [una(SIN, 'Sin empresa', sin)] : [])] : []), boton('em-pon', hay().length ? 'Empresas…' : 'Separar por empresa', abre));
  if(hoja && hoja.open) pinta_hoja();
}
// Los de una empresa van seguidos, con su nombre delante. Los que no se sabe, al final y con un boton por empresa.
function grupos(v, son, fila){
  if(!hay().length) return son.map(fila);
  const salen = [], titulo = (texto, n, color) => { const li = crea('li', 'em-grupo'); if(color) li.append(punto(color)); li.append(crea('b', '', texto), crea('span', '', String(n))); return li; };
  for(const e of mias()){
    const suyos = son.filter(p => p.empresa === e.id);
    if(suyos.length) salen.push(titulo(e.nombre, suyos.length, e.color), ...suyos.map(fila));
  }
  const sin = son.filter(p => !hay().some(e => e.id === p.empresa));
  if(sin.length) salen.push(titulo('Sin empresa: di de cuál es', sin.length), ...sin.map(p => {
    const li = fila(p), pon = crea('div', 'em-di');
    pon.append(...hay().map(e => { const b = boton('em-boton', undefined, x => { x.stopPropagation(); manos.manda({empresa:e.id, de:p.n}); });
      const m = mias().find(x => x.id === e.de);
      b.append(punto((m || e).color), crea('span', '', e.nombre)); if(m) b.append(crea('em', '', 'formato'));
      b.title = '«' + p.nombre + '» es de ' + (m ? m.nombre + ' y sale con el formato de ' + e.nombre : e.nombre); return b; }));
    li.append(pon);
    return li;
  }));
  return salen;
}
function elige(sel, id, vacio, solo){
  const van = mias().flatMap(e => [e, ...(solo ? [] : hay().filter(f => f.de === e.id).map(f => ({id:f.id, nombre:e.nombre + ' · formato ' + f.nombre})))]);
  sel.replaceChildren(...[{id:'', nombre:vacio || 'Sin empresa'}, ...van].map(e => { const o = crea('option', '', e.nombre); o.value = e.id; return o; }));
  sel.value = id || '';
}
function cual(f){
  if(!f || !hay().length) return [];
  const sel = crea('select', 'em-cual');
  sel.setAttribute('aria-label', 'De qué empresa es «' + f.nombre + '»');
  elige(sel, f.suya || f.empresa);
  sel.onchange = () => manos.manda({empresa:sel.value, de:f.n});
  return [sel, crea('p', 'callado', f.empresa_como || 'No lo sé todavía. Elígela y no vuelvo a preguntarlo.')];
}

/* ---------- la hoja donde se ponen ---------- */
async function manda(cuerpo){
  const dice = hoja.querySelector ? hoja.querySelector('.em-dice') : null, va = await manos.manda({empresas:cuerpo});
  if(dice){ dice.hidden = va; dice.textContent = va ? '' : manos.dice(); }
  return va;
}
function pinta_hoja(){
  const ul = hoja.lista, de = hoja.monday;
  ul.replaceChildren(...hay().map(e => {
    const li = crea('li'), campo = crea('input'), va = seguro === e.id;
    campo.type = 'text'; campo.value = e.nombre; campo.maxLength = 30; campo.autocomplete = 'off'; campo.setAttribute('aria-label', 'Nombre de la empresa');
    campo.onchange = () => { if(campo.value.trim() && campo.value.trim() !== e.nombre) manda({cambia:e.id, nombre:campo.value}); else campo.value = e.nombre; };
    const quita = boton('em-quita', va ? '¿Quitarla?' : 'Quitar', () => {
      clearTimeout(reloj);
      if(va){ seguro = ''; manda({quita:e.id}); return; }
      seguro = e.id; reloj = setTimeout(() => { seguro = ''; pinta_hoja(); }, 4000); pinta_hoja();
    });
    quita.title = 'Sus proyectos se quedan, sin empresa';
    const es = crea('select'), otras = mias().filter(m => m.id !== e.id);      // principal, o solo el formato de otra
    es.setAttribute('aria-label', 'Qué es «' + e.nombre + '»');
    es.append(...[{id:'', t:'Principal'}, ...otras.map(m => ({id:m.id, t:'Formato de ' + m.nombre}))].map(m => { const o = crea('option', '', m.t); o.value = m.id; return o; }));
    es.value = e.de || '';
    es.onchange = async () => { if(!await manda({formato:e.id, de:es.value})) es.value = e.de || ''; };
    li.append(punto((mias().find(m => m.id === e.de) || e).color), campo, es, quita);
    return li;
  }));
  de.parentNode.hidden = !(vista && vista.con_monday && hay().length);
  elige(de, vista && vista.empresa_monday, 'De ninguna en concreto', true);
}
function abre(){
  if(!hoja){
    hoja = crea('dialog', 'pm-edita em-hoja');
    hoja.setAttribute('aria-label', 'Tus empresas');
    const nueva = crea('form', 'em-nueva'), campo = crea('input'), monday = crea('label', 'em-monday'), pie = crea('div', 'pm-acaba'), dice = crea('p', 'em-dice cae');
    campo.type = 'text'; campo.maxLength = 200; campo.autocomplete = 'off'; campo.placeholder = 'Hidrotec, Acme, Estudio Ruiz'; campo.setAttribute('aria-label', 'Empresas nuevas');
    const anade = crea('button', 'em-anade', 'Añadir'); anade.type = 'submit';
    nueva.append(campo, anade);
    nueva.onsubmit = async e => { e.preventDefault(); const van = campo.value.split(/[,;\n]/).map(x => x.trim()).filter(Boolean); if(van.length && await manda({pon:van})) campo.value = ''; };
    hoja.lista = crea('ul', 'em-lista');
    hoja.monday = crea('select');
    hoja.monday.onchange = () => manda({monday:hoja.monday.value});
    monday.append(crea('span', '', 'Los proyectos de tu Monday son'), hoja.monday);
    dice.hidden = true; dice.setAttribute('role', 'alert');
    pie.append(boton('em-lista-ya', 'Listo', () => hoja.close()));
    hoja.append(crea('h3', '', 'Tus empresas'),
      crea('p', 'callado', 'Escríbelas separadas por comas. Un proyecto es de una empresa si su carpeta está dentro de otra con ese nombre, si viene de Monday o si tú lo dices. Si dos pistas no coinciden, no elijo: te lo pregunto. Una subcontratada que solo pone su logo es «Formato de» la principal: sus proyectos son de la principal.'),
      nueva, dice, hoja.lista, monday, pie);
    document.body.append(hoja);
  }
  seguro = '';
  pinta_hoja();
  if(!hoja.open) hoja.showModal();
}
return Object.freeze({arranca:m => { manos = m; }, barra, vale, grupos, cual, nombre, logo, codigo, elige, hay:() => hay().length > 0, SIN});
})();
