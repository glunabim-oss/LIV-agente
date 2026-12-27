'use strict';
/* El panel de Monday: el estado de la empresa de un vistazo, lo que pide atencion, quien va cargado, que hacen sus
   agentes, y lo que LIV sabe de como esta montado.

     LivMonday.arranca(manos)   una vez, al abrir
     LivMonday.trae()           pedirlo y pintarlo; mientras algo este en marcha se vuelve a pedir solo

   Lo unico que cambia Monday desde aqui es «Guardar en Monday», en una tarea y a mano: su estado, quien la lleva o su
   fecha. Lo demas se le pide a LIV, que lo ensena antes. Los nombres de las tareas, los
   tableros y la gente los escriben otros: van solo como texto. */
const LivMonday = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => {
  const e = document.createElement(tag);
  if(clase) e.className = clase;
  if(texto !== undefined) e.textContent = texto;
  return e;
};
const boton = (clase, texto, al) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = al; return b; };
const cuantas = (n, una, varias) => n + ' ' + (n === 1 ? una : varias);
const en_llano = e => String((e && e.message) || 'No se ha podido.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const RONDA = 1500, DE_UNA = 60;
const v = {d:null, ver:'todo', mira:null, toca:'', lado:'tableros', edita:'', dice:'', ronda:0, pide:0, tope:DE_UNA};
let manos = null;

function hace(s){
  if(!s) return '';
  const d = new Date(s*1000), hoy = new Date(), dos = n => String(n).padStart(2, '0'), hora = dos(d.getHours()) + ':' + dos(d.getMinutes());
  return d.toDateString() === hoy.toDateString() ? 'hoy a las ' + hora : 'el ' + d.getDate() + '/' + (d.getMonth() + 1) + ' a las ' + hora;
}

/* ---------- pedir y mandar ---------- */
function toma(d){
  if(!d || typeof d.conectado !== 'boolean') return;
  v.d = d;
  pinta(false, true);
  clearTimeout(v.ronda);
  if(d.va) v.ronda = setTimeout(() => { if(manos.cual() === 'monday') trae(); }, RONDA);
}
async function trae(){
  const n = ++v.pide;
  try{ const d = await manos.escena({cual:'monday', ...v.mira}); if(n === v.pide) toma(d); }
  catch(e){ if(n === v.pide){ v.dice = en_llano(e); pinta(); } }
}
async function manda(cuerpo, al_ir_bien){
  const n = ++v.pide;
  v.dice = '';
  try{ const d = await manos.monday({...cuerpo, ...v.mira}); if(al_ir_bien) al_ir_bien(); if(n === v.pide) toma(d); return true; }
  catch(e){ v.dice = en_llano(e); pinta(); return false; }
}

/* ---------- lo de arriba ---------- */
function pinta_va(){
  const va = v.d && v.d.va;
  $('mVa').hidden = !va;
  if(!va) return;
  $('mVaDice').textContent = va.paso + (va.de ? ' · ' + va.n + ' de ' + va.de : '');
  $('mVaBarra').max = va.de || 1;
  if(va.de) $('mVaBarra').value = va.n; else $('mVaBarra').removeAttribute('value');
}
const FILTROS = {
  tarde:['Atrasadas', a => a.tarde > 0], pronto:['Vencen esta semana', a => a.pronto], sin:['Sin responsable', a => a.sin], quieta:['Paradas', a => a.quieta > 0],
};
function pinta_cifras(){
  const e = v.d.estado, f = e.tableros, suma = k => f.reduce((n, x) => n + (x[k] || 0), 0), caja = $('mCifras');
  const abiertas = f.reduce((n, x) => n + (x.mide ? x.total - x.hechas : 0), 0);
  const una = (n, texto, pie, ver) => {
    const c = ver ? boton('mo-cifra', undefined, () => { v.ver = v.ver === ver && !v.mira ? 'todo' : ver; entra(null); }) : crea('div', 'mo-cifra');
    if(ver) c.setAttribute('aria-pressed', String(!v.mira && v.ver === ver));
    c.append(crea('b', n && (ver === 'tarde' || ver === 'fallan') ? 'mo-ojo' : '', String(n)), crea('span', '', texto), crea('i', '', pie));
    return c;
  };
  // Con la foto de hace una semana se dice si va a mas o a menos; sin ella, que significa la cifra.
  const va = (n, k, si_no) => { const q = e.antes ? n - e.antes[k] : null; return q === null ? si_no : q === 0 ? 'igual que hace ' + e.antes.hace + ' días' : Math.abs(q) + (q > 0 ? ' más' : ' menos') + ' que hace ' + e.antes.hace + ' días'; };
  const filas = [una(abiertas, 'Abiertas', va(abiertas, 'abiertas', 'en ' + cuantas(f.length, 'tablero', 'tableros'))),
    una(suma('atrasadas'), 'Atrasadas', va(suma('atrasadas'), 'atrasadas', 'su fecha ya pasó'), 'tarde'), una(suma('pronto'), 'Vencen pronto', 'en ' + v.d.dias + ' días', 'pronto'),
    una(suma('sin'), 'Sin responsable', va(suma('sin'), 'sin', 'nadie las lleva'), 'sin'),
    una(suma('paradas'), 'Paradas', va(suma('paradas'), 'paradas', v.d.parada + ' días sin tocar'), 'quieta')];
  if(e.fallan){
    const c = una(e.fallan.n, 'Automatizaciones', 'con fallo en ' + v.d.dias + ' días');
    if(e.fallan.n){ c.title = e.fallan.porque.map(p => p.d + ' (' + p.c + ')').join('\n'); c.firstChild.className = 'mo-ojo'; }
    filas.push(c);
  }
  caja.replaceChildren(...filas);
}

/* ---------- las tareas: lo que pide atencion, o un tablero o una persona por dentro ---------- */
const el_tablero = id => v.d.mapa.tableros.find(t => t.id === id);
function por_que(a){                             // lo que mas pesa de una tarea, en dos palabras
  if(a.tarde) return ['mo-ojo', cuantas(a.tarde, 'día', 'días') + ' tarde'];
  if(a.pronto) return ['mo-pronto', cuando(a.dia)];
  if(a.quieta) return ['mo-quieta', a.quieta + ' días parada'];
  return ['mo-quieta', a.dia ? cuando(a.dia) : a.sin ? 'sin responsable' : ''];
}
function cuando(dia){
  const [an, m, d] = dia.split('-').map(Number), f = new Date(an, m - 1, d), h = new Date(), n = Math.round((f - new Date(h.getFullYear(), h.getMonth(), h.getDate()))/86400000);
  return n === 0 ? 'vence hoy' : n === 1 ? 'vence mañana' : 'vence el ' + d + '/' + m;
}
function editor(a){                              // cambiar una tarea con la mano: solo se manda lo que cambia
  const t = el_tablero(a.t), forma = crea('form', 'mo-lee'), va = crea('button', 'lleno', 'Guardar en Monday'), pie = crea('div', 'hacer'), cambios = {};
  const fila = (texto, campo) => { const l = crea('label', 'mo-cual'); l.append(crea('span', '', texto), campo); forma.append(l); };
  const lista = (primera, opciones, elegida, que) => {
    const s = crea('select');
    for(const [valor, texto] of [...(primera ? [['', primera]] : []), ...opciones]){ const op = crea('option', '', texto); op.value = valor; op.selected = valor === elegida; s.append(op); }
    s.onchange = () => { if(s.value && s.value !== elegida) cambios[que] = s.value; else delete cambios[que]; va.disabled = !Object.keys(cambios).length; };
    return s;
  };
  const col = id => (t ? t.elegibles : []).find(c => c.id === id), estado = col(t && t.papel.estado), fecha = col(t && t.papel.fecha);
  forma.id = 'mCambia';
  va.type = 'submit'; va.disabled = true;
  if(estado){
    const hay = estado.estados.some(e => e.n === a.estado);
    fila('Estado', lista(hay ? '' : a.estado || 'Sin estado', estado.estados.map(e => [e.n, e.n]), hay ? a.estado : '', 'estado'));
  }
  if(t && t.papel.persona) fila('Responsable', lista(a.quien || 'Nadie', v.d.mapa.gente.map(g => [g.id, g.nombre + (g.agente ? ' (agente)' : '')]), '', 'quien'));
  if(a.quien.includes(', ')) forma.append(crea('p', 'callado', 'Si eliges a alguien, sustituye a los que hay.'));
  if(fecha && fecha.dia){
    const i = crea('input');
    i.type = 'date'; i.value = a.dia;
    i.onchange = () => { if(i.value && i.value !== a.dia) cambios.dia = i.value; else delete cambios.dia; va.disabled = !Object.keys(cambios).length; };
    fila('Fecha', i);
  }
  pie.append(va, boton('', 'Pedir otra cosa a LIV', () => manos.escribe('En Monday, con la tarea «' + a.nombre + '» del tablero «' + a.tablero + '»: ')),
    boton('', 'Cancelar', () => { v.toca = ''; pinta(); }));
  forma.append(pie);
  forma.onsubmit = async e => {
    e.preventDefault();
    if(!Object.keys(cambios).length || va.disabled) return;
    va.disabled = true; va.textContent = 'Guardando…';
    if(await manda({hace:'cambia', tablero:a.t, tarea:a.id, ...cambios}, () => { v.toca = ''; })) return;
    va.disabled = false; va.textContent = 'Guardar en Monday';
  };
  return forma;
}
function una_tarea(a, sin){                      // `sin`: lo que ya dice el titulo no se repite en cada fila
  const li = crea('li', 'mo-tarea'), que = crea('div', 'mo-que'), [clase, texto] = por_que(a), mano = crea('div', 'mo-mano');
  que.append(crea('b', '', a.nombre), crea('span', '', [sin === 'tablero' ? '' : a.tablero, sin === 'tablero' ? '' : a.estado, sin === 'persona' ? '' : a.quien || 'sin responsable'].filter(Boolean).join(' · ')));
  const b = boton('', 'Cambiar', () => { v.toca = v.toca === a.id ? '' : a.id; pinta(); });
  b.setAttribute('aria-expanded', String(v.toca === a.id));
  mano.append(b);
  if(a.url) mano.append(boton('', 'Abrir', () => manda({hace:'abre', tarea:a.id})));
  li.append(que, crea('span', clase, texto), mano);
  if(v.toca === a.id) li.append(editor(a));
  return li;
}
function pinta_tareas(){
  const e = v.d.estado, dentro = v.mira && v.d.dentro, filtro = dentro ? null : FILTROS[v.ver], de = dentro && (dentro.tablero ? el_tablero(dentro.tablero) : null);
  const todas = dentro ? dentro.tareas : filtro ? e.atencion.filter(filtro[1]) : e.atencion;
  $('mAtencionTitulo').textContent = dentro ? (de ? de.nombre : dentro.persona) : filtro ? filtro[0] : 'Piden atención';
  $('mAtencionCuenta').textContent = todas.length ? String(dentro || filtro ? todas.length : e.hay) : '';
  $('mTodas').hidden = !filtro && !dentro;
  $('mTodas').textContent = dentro ? 'Volver a lo que pide atención' : 'Ver todas';
  let filas;
  if(de){                                        // un tablero va por estados, en el orden que tienen en Monday
    const c = de.elegibles.find(x => x.id === de.papel.estado), orden = c ? c.estados.map(x => x.n) : [], por = new Map();
    for(const n of [...orden, '']) por.set(n, []);
    for(const a of todas.slice(0, v.tope)){ if(!por.has(a.estado)) por.set(a.estado, []); por.get(a.estado).push(a); }
    filas = [...por].filter(([, suyas]) => suyas.length).flatMap(([n, suyas]) => [crea('li', 'mo-grupo', (n || 'Sin estado') + ' · ' + suyas.length), ...suyas.map(a => una_tarea(a, 'tablero'))]);
  }else filas = todas.slice(0, v.tope).map(a => una_tarea(a, dentro ? 'persona' : ''));
  if(!filas.length) filas.push(crea('li', 'vacio', dentro ? 'No tiene tareas abiertas.' : e.tableros.some(f => f.mide) ? (filtro ? 'Ninguna.' : 'Nada atrasado, ni a punto de vencer, ni parado, ni sin responsable.')
    : 'En estos tableros no sé qué está terminado, así que no puedo decir qué va tarde. Dímelo a la derecha, en «Ajustar».'));
  if(todas.length > v.tope){
    const li = crea('li', 'mo-mas');
    li.append(boton('', 'Ver más', () => { v.tope += DE_UNA; pinta(); }));
    filas.push(li);
  }
  $('mAtencion').replaceChildren(...filas);
}
function entra(que){                             // un tablero o una persona por dentro; sin nada, lo que pide atencion
  v.mira = que; v.toca = ''; v.tope = DE_UNA;
  $('mAtencion').scrollTop = 0;
  if(que) trae(); else pinta();
}

/* ---------- el lado: tableros, personas, agentes y lo que se sabe ---------- */
function nota(de, cual, texto, vacia, nombre){
  const clave = de + ':' + cual, caja = crea('div', 'mo-nota');
  if(v.edita !== clave){
    const b = boton(texto ? '' : 'mo-falta', texto || vacia, () => { v.edita = clave; pinta(true); const t = $('mEdita'); if(t) t.focus(); });
    b.title = 'Corregir';
    caja.append(b);
    return caja;
  }
  const forma = crea('form'), t = crea('textarea'), pie = crea('div', 'hacer'), va = crea('button', 'lleno', 'Guardar');
  t.id = 'mEdita'; t.maxLength = 1200; t.rows = 3; t.value = texto;
  t.setAttribute('aria-label', nombre);
  va.type = 'submit';
  pie.append(va, boton('', 'Cancelar', () => { v.edita = ''; pinta(); }));
  forma.append(t, pie);
  forma.onsubmit = async e => {
    e.preventDefault();
    const dicho = t.value;
    v.edita = '';
    if(!await manda({hace:'nota', de, cual, nota:dicho})){ v.edita = clave; pinta(); $('mEdita').value = dicho; }
  };
  caja.append(forma);
  return caja;
}
function barra(f){                               // de sus tareas: hechas, atrasadas y las demas
  const b = crea('div', 'mo-barra');
  b.setAttribute('aria-hidden', 'true');
  if(!f || !f.mide || !f.total) return b;
  for(const [clase, n] of [['mo-hechas', f.hechas], ['mo-tarde', f.atrasadas]]) if(n){ const t = crea('i', clase); t.style.flexGrow = String(n); b.append(t); }
  const resto = f.total - f.hechas - f.atrasadas;
  if(resto > 0){ const t = crea('i'); t.style.flexGrow = String(resto); b.append(t); }
  return b;
}
function lectura(t){                             // que columna es cual, y que estados son «terminado»
  const forma = crea('form', 'mo-lee'), papel = {...t.papel}, caja = crea('div', 'mo-hechos'), pie = crea('div', 'hacer'), va = crea('button', 'lleno', 'Guardar');
  const pinta_estados = () => {
    const c = t.elegibles.find(x => x.id === papel.estado), es = c ? c.estados : [];
    caja.replaceChildren(...(es.length ? [crea('span', '', 'Está terminada cuando dice:')] : []), ...es.map(e => {
      const l = crea('label'), i = crea('input');
      i.type = 'checkbox'; i.checked = e.hecho; i.value = e.n;
      l.append(i, crea('span', '', e.n));
      return l;
    }));
  };
  for(const [que, texto] of [['estado', 'El estado'], ['fecha', 'La fecha de entrega'], ['persona', 'El responsable']]){
    const l = crea('label', 'mo-cual'), s = crea('select');
    for(const c of [{id:'', n:'Ninguna columna'}, ...t.elegibles.filter(x => x.tipo === que)]){ const op = crea('option', '', c.n); op.value = c.id; op.selected = c.id === papel[que]; s.append(op); }
    s.onchange = () => { papel[que] = s.value; if(que === 'estado') pinta_estados(); };
    l.append(crea('span', '', texto), s);
    forma.append(l);
  }
  forma.id = 'mEdita';
  va.type = 'submit';
  pinta_estados();
  pie.append(va, boton('', 'Cancelar', () => { v.edita = ''; pinta(); }));
  forma.append(caja, pie);
  forma.onsubmit = async e => {
    e.preventDefault();
    const hechos = [...caja.children].map(l => l.children[0]).filter(i => i && i.checked).map(i => i.value);
    v.edita = '';
    if(!await manda({hace:'lee', tablero:t.id, papel, hechos})) v.edita = 'lee:' + t.id;
  };
  return forma;
}
const LADO = {
  tableros(){
    const como = {}, m = v.d.mapa;
    for(const f of (v.d.estado || {tableros:[]}).tableros) como[f.id] = f;
    const orden = [...m.tableros].sort((a, b) => b.sigue - a.sigue);
    const out = [crea('p', 'callado', 'Los marcados son los que vigilo. Elige los importantes para la empresa.')];
    const ul = crea('ul');
    for(const t of orden){
      const f = como[t.id], li = crea('li', 'mo-tablero'), l = crea('label'), c = crea('input'), de = crea('div', 'mo-que');
      c.type = 'checkbox'; c.checked = t.sigue;
      c.setAttribute('aria-label', 'Vigilar ' + t.nombre);
      c.onchange = () => manda({hace:'sigue', tablero:t.id, si:c.checked});
      l.append(c);
      de.append(t.sigue && f ? boton('mo-entra', t.nombre, () => entra({ver_tablero:t.id})) : crea('b', '', t.nombre), crea('span', '', !t.sigue ? t.espacio + ' · ' + cuantas(t.cuantas, 'tarea', 'tareas') : !f ? 'Sin mirar todavía'
        : f.mide ? f.hechas + ' de ' + f.total + ' terminadas' + (f.atrasadas ? ' · ' + cuantas(f.atrasadas, 'atrasada', 'atrasadas') : '')
        : cuantas(f.total, 'tarea', 'tareas') + ' · no sé cuáles están terminadas'));
      if(t.sigue) de.append(barra(f));
      const mano = crea('div', 'mo-mano');
      if(t.sigue) mano.append(boton('', 'Ajustar', () => { v.edita = v.edita === 'lee:' + t.id ? '' : 'lee:' + t.id; pinta(true); }));
      mano.append(boton('', 'Abrir', () => manda({hace:'abre', tablero:t.id})));
      li.append(l, de, mano);
      if(v.edita === 'lee:' + t.id) li.append(lectura(t));
      ul.append(li);
    }
    if(m.sin_leer) out.push(crea('p', 'callado', 'Hay ' + m.sin_leer + ' tableros más que no he leído a fondo, para no agotar las consultas de tu cuenta.'));
    out.push(ul);
    return out;
  },
  personas(){
    const c = (v.d.estado || {carga:[]}).carga;
    if(!c.length) return [crea('p', 'callado', 'En los tableros que vigilo no veo tareas abiertas con responsable.')];
    const ul = crea('ul'), tope = c[0].c;
    for(const p of c){
      const li = crea('li', 'mo-persona'), b = crea('div', 'mo-barra'), i = crea('i', 'mo-tarde'), r = crea('i', 'mo-carga'), aire = crea('i', 'mo-aire');
      i.style.flexGrow = String(p.tarde); r.style.flexGrow = String(p.c - p.tarde); aire.style.flexGrow = String(tope - p.c);
      b.setAttribute('aria-hidden', 'true');
      b.append(...[[i, p.tarde], [r, p.c - p.tarde], [aire, tope - p.c]].filter(x => x[1] > 0).map(x => x[0]));
      li.append(boton('mo-entra', p.n, () => entra({ver_persona:p.n})), crea('span', '', cuantas(p.c, 'abierta', 'abiertas') + (p.tarde ? ', ' + p.tarde + ' tarde' : '')), b);
      ul.append(li);
    }
    return [ul];
  },
  agentes(){
    const a = v.d.mapa.agentes;
    const pie = crea('p', 'callado', 'Monday no deja ver sus instrucciones ni pararlos desde fuera: eso se hace en su web. Sí puedo ver lo que cambian y encargarles algo mencionándolos en una tarea.');
    if(!a.length) return [crea('p', 'callado', 'No veo agentes en tu cuenta. Puede que actúen con el nombre de una persona, o que tu llave no deje verlos.'), pie];
    const ul = crea('ul');
    for(const g of a){
      const li = crea('li', 'mo-agente');
      li.append(crea('b', '', g.nombre), crea('span', '', g.n ? cuantas(g.n, 'cambio', 'cambios') + ' en ' + v.d.dias + ' días, el último ' + hace(g.ultima) + ' · ' + g.donde.join(', ')
        : 'Ningún cambio en ' + v.d.dias + ' días en los tableros que vigilo' + (g.en.length ? ' · está en ' + g.en.join(', ') : '')),
        nota('agente', g.id, g.nota, 'No sé qué hace. Cuéntamelo', 'Qué hace ' + g.nombre));
      ul.append(li);
    }
    return [ul, pie];
  },
  saber(){
    const m = v.d.mapa, faltan = m.tableros.filter(t => !t.nota).length + m.agentes.filter(a => !a.nota).length;
    const pie = crea('div', 'hacer');
    pie.append(boton('lleno', 'Que me pregunte', () => manos.di('Aprende cómo trabajo en mi Monday: mira el mapa, anota lo que esté claro y pregúntame lo que no')),
      boton('', 'Recorrerlo otra vez', () => manda({hace:'aprender'})));
    const ul = crea('ul');
    for(const t of [...m.tableros].sort((a, b) => b.sigue - a.sigue)){
      const li = crea('li', 'mo-saber');
      li.append(crea('b', '', t.nombre), crea('span', '', [t.columnas.slice(0, 8).join(', '), t.automatismos && t.automatismos.length ? cuantas(t.automatismos.length, 'automatización activa', 'automatizaciones activas') : ''].filter(Boolean).join(' · ')),
        nota('tablero', t.id, t.nota, 'Para qué sirve: sin anotar', 'Para qué sirve ' + t.nombre));
      ul.append(li);
    }
    return [crea('p', 'callado', 'Recorrido ' + hace(m.hecho) + '. ' + (faltan ? 'Me falta saber para qué sirven o qué hacen ' + faltan + '.' : 'Sé para qué sirve todo.')), pie,
      crea('h4', '', 'Cómo funciona todo junto'), nota('general', '', m.general, 'Las fases de un trabajo, quién aprueba, qué pasa de un tablero a otro', 'Cómo funciona tu Monday'),
      crea('h4', '', 'Cada tablero'), ul];
  },
};
function pinta_lado(){
  for(const b of $('mLados').children) b.setAttribute('aria-pressed', String(b.dataset.lado === v.lado));
  const caja = $('mLado'), donde = caja.scrollTop;
  caja.replaceChildren(...LADO[v.lado]());
  caja.scrollTop = donde;
}

/* ---------- todo ---------- */
function pinta(fuerza, viene){
  const d = v.d, m = d && d.mapa, e = d && d.estado;
  $('mDice').textContent = v.dice || (d && d.falla ? d.falla.dice : '');
  $('mDice').hidden = !$('mDice').textContent;
  if(!d) return;
  pinta_va();
  $('mNota').textContent = !d.conectado ? 'Aún no está conectado.' : e ? 'Mirado ' + hace(e.visto) + (e.mal.length ? '. No he podido leer: ' + e.mal.join(', ') : '') + '.' : m ? 'Falta mirar cómo va.' : 'Todavía no lo conozco.';
  $('mFrases').hidden = !m;
  $('mEmpieza').hidden = !!m;
  $('mTodo').hidden = !m;
  if(!m){
    $('mEmpiezaTitulo').textContent = d.conectado ? 'Déjame conocer tu Monday' : 'Conecta tu Monday';
    $('mEmpiezaDice').textContent = d.conectado
      ? 'Recorro tus espacios, tableros, columnas, estados, personas, agentes y automatizaciones. Solo miro: no cambio nada, y se queda en este PC. Tarda unos minutos.'
      : 'Con tu llave puedo ver tus tableros, decirte cómo va la empresa y hacer cambios que apruebas tú.';
    $('mEmpiezaVa').textContent = d.conectado ? 'Conocer mi Monday' : 'Ir a Conexiones';
    $('mEmpiezaVa').hidden = !!d.va;
    return;
  }
  // Mientras se escribe una nota no se toca su lado: se perderia lo escrito.
  if(fuerza || !(v.edita && $('mEdita'))) pinta_lado();
  $('mRutinas').checked = d.rutinas;
  $('mParte').hidden = !d.rutinas;
  $('mCifras').hidden = !e;
  // Con una tarea a medio cambiar, la lista espera: si no, se perderia lo elegido.
  if(e){ pinta_cifras(); if(!(v.toca && $('mCambia') && viene)) pinta_tareas(); }
  else $('mAtencion').replaceChildren(crea('li', 'vacio', d.va ? 'Mirando tus tableros…' : 'Elige a la derecha los tableros que quieres que vigile.'));
}

function arranca(m){
  manos = m;
  $('mEmpiezaVa').onclick = () => { if(v.d && v.d.conectado) manda({hace:'aprender'}); else manos.conexion('monday'); };
  $('mPara').onclick = () => manda({hace:'para'});
  $('mAlDia').onclick = () => manda({hace:'mirar'});
  $('mResumen').onclick = () => manos.di('¿Cómo va la empresa en Monday? Dime lo que más urge');
  $('mTodas').onclick = () => { if(!v.mira) v.ver = 'todo'; entra(null); };
  for(const b of $('mLados').children) b.onclick = () => { v.lado = b.dataset.lado; v.edita = ''; pinta(); $('mLado').scrollTop = 0; };
  $('mRutinas').onchange = () => manda({hace:'rutinas', si:$('mRutinas').checked});
  $('mParte').onclick = () => manos.di('Ponme una rutina los días laborables a las 8:30: mira cómo va Monday y dime lo atrasado, lo que no tiene responsable y las automatizaciones que fallan');
}

return Object.freeze({arranca, trae, _:{v, toma, pinta}});
})();
