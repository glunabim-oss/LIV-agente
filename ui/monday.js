'use strict';
/* El panel de Monday: el estado de la empresa de un vistazo, lo que pide atencion, quien va cargado, que hacen sus
   agentes, y lo que LIV sabe de como esta montado.

     LivMonday.arranca(manos)   una vez, al abrir
     LivMonday.trae()           pedirlo y pintarlo; mientras algo este en marcha se vuelve a pedir solo
     LivMonday.mira(id, tarea)  ensenar ese tablero entero (ui/tablon.js), al volver a pedirlo

   Lo que cambia Monday desde aqui lo hace la persona con su mano: una tarea (estado, responsable o fecha), un agente
   (lanzarlo, pausarlo, sus instrucciones) o meter y sacar a LIV como agente. Lo demas se le pide a LIV, que lo ensena antes. Los nombres de las tareas, los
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
const v = {d:null, vista:'areas', ver:'todo', mira:null, toca:'', lado:'tableros', segura:'', edita:'', dice:'', ronda:0, pide:0, tope:DE_UNA, viene:[]};    // `viene`: por donde se ha ido entrando, para volver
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
  if(d.va || d.agentes && (d.agentes.va || d.agentes.liv.va)) v.ronda = setTimeout(() => { if(manos.cual() === 'monday') pide(); }, RONDA);
}
async function pide(){
  const n = ++v.pide;
  try{ const d = await manos.escena({cual:'monday', ...v.mira}); if(n === v.pide) toma(d); }
  catch(e){ if(n === v.pide){ v.dice = en_llano(e); pinta(); } }
}
function trae(){
  if(v.vista === 'tablero' && v.d && v.d.mapa) LivTablon.trae();
  if(v.vista === 'cambios' && v.d && v.d.mapa) LivCambios.trae();
  return pide();
}
/* Los tableros piden todo el ancho: ella pasa a la cabecera. Las areas llevan su columna, como los demas paneles. */
function ancho(){
  const si = manos.cual() === 'monday' && v.vista !== 'areas' && !!(v.d && v.d.mapa);
  if(si) document.body.dataset.ancho = 'si'; else delete document.body.dataset.ancho;
}
function vista(cual){
  v.vista = cual;
  pinta();
  if(cual === 'tablero') LivTablon.trae();
  if(cual === 'cambios') LivCambios.trae();
}
function mira(id, tarea, entera){
  const ahora = LivTablon.cual();
  if(v.vista !== 'tablero') v.viene.push({vista:v.vista, y:$('arLista').scrollTop});
  else if(ahora.id && ahora.id !== String(id)) v.viene.push(ahora);
  v.viene = v.viene.slice(-20);
  v.vista = 'tablero'; pinta(); LivTablon.abre(id, tarea, entera);
}
function vuelve(){
  const de = v.viene.pop();
  if(!de) return;
  if(!de.vista){ pinta(); LivTablon.abre(de.id); return; }
  vista(de.vista);
  if(de.vista === 'areas') $('arLista').scrollTop = de.y;
}
function pestana(cual){                          // la mano de la persona: empieza camino nuevo, pero de «Tableros» tambien se vuelve
  if(cual === 'tablero'){ if(v.vista !== 'tablero') v.viene = [{vista:v.vista, y:$('arLista').scrollTop}]; }
  else v.viene = [];
  vista(cual);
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
  $('mVa').hidden = !va || v.vista === 'tablero' && !!v.d.mapa;     // con el tablero delante no lo empuja
  if(!va) return;
  $('mVaDice').textContent = va.paso + (va.de ? ' · ' + va.n + ' de ' + va.de : '');
  $('mVaBarra').max = va.de || 1;
  if(va.de) $('mVaBarra').value = va.n; else $('mVaBarra').removeAttribute('value');
}
/* ---------- su guia ---------- */
async function da_guia(a, b){
  const n = ++v.pide;
  v.dice = ''; b.disabled = true; b.textContent = 'Leyéndola…';
  try{ const d = await manos.guia(a); if(n === v.pide) toma(d); }
  catch(e){ v.dice = en_llano(e); pinta(); }
}
function guia(){
  const g = v.d.guia, entrada = crea('input'), pie = crea('div', 'hacer');
  const elige = boton('', g ? 'Cambiarla' : 'Darle mi guía', () => entrada.click());
  entrada.type = 'file'; entrada.accept = '.pdf,.docx,.md,.txt'; entrada.hidden = true;
  entrada.setAttribute('aria-label', 'Tu guía de Monday');
  entrada.onchange = () => { const a = entrada.files && entrada.files[0]; if(a) da_guia(a, elige); };
  if(g) pie.append(boton('lleno', 'Compararla con mis tableros', () => manos.di('Lee mi guía de Monday y compárala con el mapa de mis tableros. Dime solo lo que ya no coincide, y propón las notas de para qué sirve cada uno')));
  pie.append(elige, entrada);
  if(g) pie.append(boton('', 'Quitarla', () => manda({hace:'guia_fuera'})));
  return [crea('h4', '', 'Tu guía de uso'), crea('p', 'callado', g ? '«' + g.nombre + '», ' + cuantas(g.partes, 'apartado', 'apartados') + (g.reglas ? ' y ' + cuantas(g.reglas, 'regla', 'reglas') + ' que compruebo antes de cada cambio' : '') + '. La leo antes de tocar un tablero. Si algo ya no coincide, sigo lo que hay en Monday y te lo digo.'
    : 'Si tienes un manual de cómo se trabaja en tu Monday, dámelo (PDF, Word o texto): qué se rellena, en qué orden y qué mueve cada estado.'), pie];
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

/* ---------- las tareas: lo que pide atencion, o una persona por dentro ---------- */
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
  que.append(crea('b', '', a.nombre), crea('span', '', [a.tablero, a.estado, sin === 'persona' ? '' : a.quien || 'sin responsable'].filter(Boolean).join(' · ')));
  const b = boton('', 'Cambiar', () => { v.toca = v.toca === a.id ? '' : a.id; pinta(); });
  b.setAttribute('aria-expanded', String(v.toca === a.id));
  mano.append(b);
  if(a.url) mano.append(boton('', 'Abrir', () => manda({hace:'abre', tarea:a.id})));
  li.append(que, crea('span', clase, texto), mano);
  if(v.toca === a.id) li.append(editor(a));
  return li;
}
function pinta_tareas(){
  if(v.mira && v.mira.ver_agente) return pinta_agente();
  const e = v.d.estado, dentro = v.mira && v.d.dentro, filtro = dentro ? null : FILTROS[v.ver];
  const todas = dentro ? dentro.tareas : filtro ? e.atencion.filter(filtro[1]) : e.atencion;
  $('mAtencionTitulo').textContent = dentro ? dentro.persona : filtro ? filtro[0] : 'Piden atención';
  $('mAtencionCuenta').textContent = todas.length ? String(dentro || filtro ? todas.length : e.hay) : '';
  $('mTodas').hidden = !filtro && !dentro;
  $('mTodas').textContent = dentro ? 'Volver a lo que pide atención' : 'Ver todas';
  const filas = todas.slice(0, v.tope).map(a => una_tarea(a, dentro ? 'persona' : ''));
  if(!filas.length) filas.push(crea('li', 'vacio', dentro ? 'No tiene tareas abiertas.' : e.tableros.some(f => f.mide) ? (filtro ? 'Ninguna.' : 'Nada atrasado, ni a punto de vencer, ni parado, ni sin responsable.')
    : 'En estos tableros no sé qué está terminado, así que no puedo decir qué va tarde. Dímelo a la derecha, en «Ajustar».'));
  if(todas.length > v.tope){
    const li = crea('li', 'mo-mas');
    li.append(boton('', 'Ver más', () => { v.tope += DE_UNA; pinta(); }));
    filas.push(li);
  }
  $('mAtencion').replaceChildren(...filas);
}
function entra(que){                             // una persona o un agente por dentro; sin nada, lo que pide atencion
  v.mira = que; v.toca = ''; v.segura = ''; v.tope = DE_UNA;
  $('mAtencion').scrollTop = 0;
  pinta();
  if(que) trae();
}

/* ---------- un agente por dentro ---------- */
const ESTADO_DE = {ACTIVE:'Activo', INACTIVE:'Pausado', ARCHIVED:'Archivado', FAILED:'Con un fallo'};
function espera_boton(clase, texto, mientras, cuerpo){
  const b = boton(clase, texto, async () => { b.disabled = true; b.textContent = mientras; if(!await manda(cuerpo)) pinta(true); });
  return b;
}
function segura(cual, texto, pregunta, cuerpo){  // lo que gasta o no tiene vuelta se pregunta una vez, ahi mismo
  if(v.segura !== cual) return [boton('', texto, () => { v.segura = cual; pinta(true); })];
  const si = espera_boton('lleno', 'Sí', 'Un momento…', cuerpo), va = si.onclick;
  si.onclick = () => { v.segura = ''; va(); };
  return [crea('span', 'callado', pregunta), si, boton('', 'No', () => { v.segura = ''; pinta(true); })];
}
function llave(){
  const forma = crea('form', 'mo-lee'), i = crea('input'), pie = crea('div', 'hacer'), va = crea('button', 'lleno', 'Guardar la llave');
  forma.id = 'mEdita'; forma.className = 'mo-lee mo-llave';
  i.type = 'password'; i.autocomplete = 'off'; i.maxLength = 3000; i.placeholder = 'Pega aquí su «API token»';
  i.setAttribute('aria-label', 'La llave del agente LIV');
  va.type = 'submit';
  pie.append(va, boton('', 'Cancelar', () => { v.edita = ''; pinta(); }));
  forma.append(crea('p', 'callado', 'En Monday: Agentes → «Trae tu propio agente» → «Custom agent», con el nombre LIV y sin dirección. Copia el «API token» que sale al final.'), i, pie);
  forma.onsubmit = async e => { e.preventDefault(); const dicha = i.value.trim(); if(!dicha) return; i.value = ''; va.disabled = true; if(await manda({hace:'liv_pega', llave:dicha}, () => { v.edita = ''; })) return; va.disabled = false; };
  return forma;
}
function escrito(clave, titulo, texto, cuerpo, mas = []){  // unas instrucciones: se leen, y se cambian enteras
  const li = crea('li', 'mo-agente');
  if(v.toca !== clave){
    li.append(crea('p', 'mo-texto', texto || 'No tiene, o Monday no las deja ver.'));
    const pie = crea('div', 'hacer');
    pie.append(boton('', 'Cambiar', () => { v.toca = clave; pinta(); }), ...mas);
    li.append(pie);
    return li;
  }
  const forma = crea('form', 'mo-nota'), t = crea('textarea'), pie = crea('div', 'hacer'), va = crea('button', 'lleno', 'Guardar en Monday');
  forma.id = 'mCambia'; t.value = texto; t.rows = 14; t.maxLength = 20000; va.type = 'submit';
  t.setAttribute('aria-label', titulo);
  pie.append(va, boton('', 'Cancelar', () => { v.toca = ''; pinta(); }));
  forma.append(t, pie);
  forma.onsubmit = async e => {
    e.preventDefault();
    if(!t.value.trim() || t.value === texto || va.disabled) return;
    va.disabled = true; va.textContent = 'Guardando…';
    if(await manda({...cuerpo, texto:t.value}, () => { v.toca = ''; })) return;
    va.disabled = false; va.textContent = 'Guardar en Monday';
  };
  li.append(forma);
  return li;
}
function pinta_agente(){
  const d = v.d.agentes, a = d.dentro, filas = [], grupo = (t, ...k) => filas.push(crea('li', 'mo-grupo', t), ...k), nada = t => crea('li', 'vacio', t);
  const conocido = d.lista.find(x => x.id === v.mira.ver_agente);
  $('mAtencionTitulo').textContent = a ? a.nombre : conocido ? conocido.nombre : 'Agente';
  $('mAtencionCuenta').textContent = '';
  $('mTodas').hidden = false; $('mTodas').textContent = 'Volver a lo que pide atención';
  if(!a || a.id !== v.mira.ver_agente){ $('mAtencion').replaceChildren(nada(d.falla_dentro || 'Mirándolo por dentro…')); return; }
  const orden = que => ({hace:'agente', agente:a.id, que}), arriba = crea('li', 'mo-agente'), pie = crea('div', 'hacer');
  arriba.append(crea('span', a.estado === 'ACTIVE' ? 'mo-activo' : 'mo-quieta', a.corriendo ? 'Trabajando ahora' : ESTADO_DE[a.estado] || a.estado));
  for(const t of [a.papel, a.dice, a.meta]) if(t) arriba.append(crea('p', 'mo-texto', t));
  if(a.estado === 'ACTIVE') pie.append(...segura('lanzar', 'Lanzarlo ahora', 'Trabajará una vez y gasta créditos de tu Monday. ¿Lo lanzo?', orden('lanzar')), espera_boton('', 'Pausarlo', 'Pausando…', orden('pausar')));
  else pie.append(...segura('activar', 'Activarlo', 'Volverá a actuar solo y a gastar créditos de tu Monday. ¿Lo activo?', orden('activar')));
  pie.append(boton('', 'Mejorarlo con LIV', () => manos.escribe('Mira por dentro el agente de Monday «' + a.nombre + '» y mejora sus instrucciones para que: ')));
  arriba.append(pie);
  filas.push(arriba);
  grupo('Instrucciones', escrito('ins', 'Instrucciones de ' + a.nombre, a.instrucciones, orden('instrucciones')));
  if(a.trabajos && a.trabajos.length) for(const j of a.trabajos){
    const suyo = {...orden('trabajo'), trabajo:j.id};
    grupo('Trabajo: ' + j.nombre + (j.va ? '' : ' (apagado)') + (j.cuando.length ? ' · salta con: ' + j.cuando.join('; ') : ''),
      escrito('job:' + j.id, 'Instrucciones de ' + j.nombre, j.instrucciones, suyo, [espera_boton('', j.va ? 'Apagar este trabajo' : 'Encender este trabajo', 'Un momento…', {...suyo, encendido:!j.va})]));
  }
  grupo('Últimas veces', ...(!a.veces ? [nada('Tu cuenta no deja verlas.')] : !a.veces.length ? [nada('Todavía ninguna.')] : a.veces.map(r => {
    const li = crea('li', 'mo-tarea'), que = crea('div', 'mo-que');
    que.append(crea('b', '', r.que || 'Sin título'), crea('span', '', [hace(r.cuando), r.desde, r.gasta === null ? '' : r.gasta + ' créditos', r.mal ? r.porque : ''].filter(Boolean).join(' · ')));
    li.append(que, crea('span', r.mal || r.espera ? 'mo-ojo' : 'mo-quieta', r.como));
    return li;
  })));
  grupo('Tableros', nada(!a.en ? 'Tu cuenta no deja verlos.' : a.en.map(e => e.n + (e.escribe ? '' : ' (solo lee)')).join(', ') || 'Ninguno.'));
  $('mAtencion').replaceChildren(...filas);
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
    const orden = m.tableros.filter(t => t.sigue || !t.oculto).sort((a, b) => b.sigue - a.sigue);
    const out = [crea('p', 'callado', 'Los marcados son los que vigilo. Elige los importantes para la empresa.')];
    const ul = crea('ul');
    for(const t of orden){
      const f = como[t.id], li = crea('li', 'mo-tablero'), l = crea('label'), c = crea('input'), de = crea('div', 'mo-que');
      c.type = 'checkbox'; c.checked = t.sigue;
      c.setAttribute('aria-label', 'Vigilar ' + t.nombre);
      c.onchange = () => manda({hace:'sigue', tablero:t.id, si:c.checked});
      l.append(c);
      de.append(boton('mo-entra', t.nombre, () => mira(t.id)), crea('span', '', !t.sigue ? t.espacio + ' · ' + cuantas(t.cuantas, 'tarea', 'tareas') : !f ? 'Sin mirar todavía'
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
    const d = v.d.agentes || {lista:[]}, del_mapa = v.d.mapa.agentes, out = [], ul = crea('ul');
    if(d.falla) out.push(crea('p', 'callado', 'No puedo verlos por dentro: ' + d.falla));
    else if(!d.lista.length && d.va) out.push(crea('p', 'callado', 'Pidiéndole a Monday tus agentes…'));
    // Los que da su API, con lo que se les ha visto hacer en los tableros; y los que solo se conocen por el mapa.
    const filas = [...d.lista.map(a => [a, del_mapa.find(g => g.id === a.usuario)]), ...del_mapa.filter(g => !d.lista.some(a => a.usuario === g.id)).map(g => [null, g])];
    if(!filas.length && !out.length) return [crea('p', 'callado', 'No veo agentes en tu cuenta.')];
    for(const [a, g] of filas){
      const li = crea('li', 'mo-agente'), que = crea('div', 'mo-de-agente');
      que.append(a ? boton('mo-entra', a.nombre, () => entra({ver_agente:a.id})) : crea('b', '', g.nombre));
      if(a) que.append(crea('span', a.estado === 'ACTIVE' ? 'mo-activo' : 'mo-quieta', a.corriendo ? 'Trabajando' : ESTADO_DE[a.estado] || a.estado));
      li.append(que);
      if(a && (a.papel || a.dice)) li.append(crea('span', '', [a.papel, a.dice].filter(Boolean).join('. ').slice(0, 220)));
      if(g) li.append(crea('span', '', g.n ? cuantas(g.n, 'cambio', 'cambios') + ' en ' + v.d.dias + ' días, el último ' + hace(g.ultima) + ' · ' + g.donde.join(', ')
        : 'Ningún cambio en ' + v.d.dias + ' días en los tableros que vigilo' + (g.en.length ? ' · está en ' + g.en.join(', ') : '')),
        nota('agente', g.id, g.nota, 'Añadir una nota mía', 'Nota de ' + g.nombre));
      ul.append(li);
    }
    return [...out, ul];
  },
  liv(){
    const l = v.d.agentes.liv, out = [], p = t => crea('p', 'callado', t);
    if(l.va) out.push(p(l.va + '…'));
    if(!l.dentro){
      const pie = crea('div', 'hacer');
      out.push(crea('h4', '', 'LIV dentro de tu Monday'), p('Entra como un agente más, con su nombre. En los tableros que elijas podrán asignarle tareas o nombrarla con @LIV, y lo que conteste allí lo firma ella.'),
        p('Miro si tengo encargos cada ' + l.cada + ' minutos, mientras esté abierta en este PC. No hago ninguno hasta que tú me lo digas.'));
      if(l.huerfana){
        out.push(p('En tu Monday ya hay un agente «LIV», pero no tengo su llave, y Monday solo la enseña una vez. Hay que quitarlo y volver a entrar.'));
        pie.append(...segura('sale', 'Quitar ese agente', 'Se borra de tu Monday. ¿Seguro?', {hace:'liv_sale'}));
      }else pie.append(espera_boton('lleno', 'Meter a LIV en Monday', 'Entrando, tarda hasta un minuto…', {hace:'liv_entra'}),
        boton('', 'Ya la creé allí', () => { v.edita = v.edita === 'llave' ? '' : 'llave'; pinta(true); }));
      out.push(pie);
      if(v.edita === 'llave') out.push(llave());
      return out;
    }
    if(l.dice) out.push(p(l.dice));
    out.push(...remoto(l));
    out.push(crea('h4', '', 'Me han encargado'));
    if(!l.encargos.length) out.push(p(l.tableros.length ? 'Nada pendiente.' : 'Elige abajo en qué tableros entro.'));
    else{
      const ul = crea('ul');
      for(const x of l.encargos){
        const li = crea('li', 'mo-agente'), pie = crea('div', 'hacer');
        li.append(crea('b', '', x.nombre || 'Una tarea'), crea('span', '', [x.donde, x.como === 'asignada' ? 'me la han asignado' : 'me nombra ' + (x.quien || 'alguien'), hace(x.llego)].join(' · ')));
        if(x.texto) li.append(crea('p', 'mo-texto', x.texto));
        // Solo el numero: lo que pone la tarea lo ha escrito otra gente, y no puede ir como si lo dijera la persona.
        pie.append(boton('lleno', 'Hazlo', () => manos.di('Haz el encargo n.º ' + x.n + ' de Monday')), boton('', 'Dejarlo', () => manda({hace:'liv_deja', n:x.n})));
        if(x.url) pie.append(boton('', 'Abrir', () => manda({hace:'liv_abre', n:x.n})));
        li.append(pie); ul.append(li);
      }
      out.push(ul);
    }
    if(l.tableros.length) out.push(p((l.falla ? 'No he podido mirar: ' + l.falla : l.visto ? 'Mirado ' + hace(l.visto) + '. Miro cada ' + l.cada + ' minutos.' : 'Aún no he mirado.')));
    out.push(crea('h4', '', 'En qué tableros entro'));
    const caja = crea('div', 'mo-hechos mo-sitios'), suyos = new Map(l.tableros.map(t => [t.id, t]));
    for(const t of [...v.d.mapa.tableros].sort((a, b) => suyos.has(b.id) - suyos.has(a.id) || b.sigue - a.sigue)){
      const fila = crea('label'), i = crea('input');
      i.type = 'checkbox'; i.checked = suyos.has(t.id); i.disabled = !!l.va;
      i.onchange = async () => { i.disabled = true; if(!await manda({hace:'liv_tablero', tablero:t.id, si:i.checked})) pinta(true); };
      fila.append(i, crea('span', '', t.nombre + (suyos.has(t.id) && suyos.get(t.id).lee ? ' (solo puedo leer: no es tuyo)' : '')));
      caja.append(fila);
    }
    const pie = crea('div', 'hacer');
    if(l.tableros.length) pie.append(boton('', 'Mirar ahora', () => manda({hace:'liv_mira'})));
    pie.append(...segura('sale', 'Quitar a LIV de Monday', 'El agente se borra de tu Monday. ¿Seguro?', {hace:'liv_sale'}));
    out.push(caja, pie);
    return out;
  },
  saber(){
    const m = v.d.mapa, faltan = m.tableros.filter(t => !t.nota).length;
    const pie = crea('div', 'hacer');
    pie.append(boton(v.d.guia ? '' : 'lleno', 'Que me pregunte', () => manos.di('Aprende cómo trabajo en mi Monday: mira el mapa, anota lo que esté claro y pregúntame lo que no')),
      boton('', 'Recorrerlo otra vez', () => manda({hace:'aprender'})));
    const ul = crea('ul');
    for(const t of [...m.tableros].sort((a, b) => b.sigue - a.sigue)){
      const li = crea('li', 'mo-saber');
      li.append(crea('b', '', t.nombre), crea('span', '', [t.columnas.slice(0, 8).join(', '), t.automatismos && t.automatismos.length ? cuantas(t.automatismos.length, 'automatización activa', 'automatizaciones activas') : ''].filter(Boolean).join(' · ')),
        nota('tablero', t.id, t.nota, 'Para qué sirve: sin anotar', 'Para qué sirve ' + t.nombre));
      ul.append(li);
    }
    return [crea('p', 'callado', 'Recorrido ' + hace(m.hecho) + '. ' + (faltan ? 'Me falta saber para qué sirven ' + cuantas(faltan, 'tablero', 'tableros') + '.' : 'Sé para qué sirve todo.')), pie, ...guia(),
      crea('h4', '', 'Cómo funciona todo junto'), nota('general', '', m.general, 'Las fases de un trabajo, quién aprueba, qué pasa de un tablero a otro', 'Cómo funciona tu Monday'),
      crea('h4', '', 'Cada tablero'), ul];
  },
};
const HILO = {nuevo:'leyéndolo', espera:'espera tu «hazlo» en Monday', pregunta:'espera que me contestes', haciendo:'haciéndolo', hecho:'hecho', dejado:'no se hizo', fallo:'no salió: míralo'};
// Pedirle cosas a LIV escribiendo en Monday, y aprobarlas alli.
function remoto(l){
  const r = l.remoto, out = [crea('h4', '', 'Pedírmelo desde la tablet o el móvil')], caja = crea('div', 'mo-hechos'), fila = crea('label'), i = crea('input');
  i.type = 'checkbox'; i.checked = r.si;
  i.onchange = async () => { i.disabled = true; if(!await manda({hace:'liv_remoto', si:i.checked})) pinta(true); };
  fila.append(i, crea('span', '', 'Atenderme desde Monday'));
  caja.append(fila);
  out.push(caja, crea('p', 'callado', 'Escribe @LIV en un comentario de una tarea. Te contesto ahí con lo que voy a cambiar, y lo hago cuando respondes «hazlo». Solo te hago caso a ti, y solo en esa tarea. Este PC tiene que estar encendido y conmigo abierta.'));
  if(r.si && r.falla) out.push(crea('p', 'callado', 'No he podido mirar: ' + r.falla));
  if(!r.hilos.length) return out;
  const ul = crea('ul');
  for(const h of r.hilos){
    const li = crea('li', 'mo-agente');
    li.append(crea('b', '', h.nombre || 'Una tarea'), crea('span', '', [h.donde, HILO[h.estado] || h.estado, hace(h.toca)].join(' · ')));
    if(h.dicho) li.append(crea('p', 'mo-texto', h.dicho));
    if(['nuevo', 'espera', 'pregunta'].includes(h.estado)){
      const pie = crea('div', 'hacer');
      pie.append(boton('', 'Dejarlo', () => manda({hace:'liv_remoto_deja', padre:h.padre})));
      li.append(pie);
    }
    ul.append(li);
  }
  return [...out, ul];
}
function pinta_lado(){
  const n = v.d.agentes ? v.d.agentes.liv.encargos.length : 0;
  for(const b of $('mLados').children){ b.setAttribute('aria-pressed', String(b.dataset.lado === v.lado)); if(b.dataset.lado === 'liv') b.textContent = n ? 'LIV · ' + n : 'LIV'; }
  const caja = $('mLado'), donde = caja.scrollTop;
  caja.replaceChildren(...LADO[v.lado]());
  caja.scrollTop = donde;
}

/* ---------- todo ---------- */
/* ---------- por areas ---------- */
const VISTAS = {areas:'Áreas', resumen:'Resumen', sistema:'Diagnóstico', cambios:'Cambios'};
const TONO = {Comercial:'comercial', Finanzas:'finanzas', Operaciones:'operaciones', 'Dirección':'direccion'};
const DIBUJO = {
  comercial:'M8 8V6.500A1.500 1.500 0 0 1 9.500 5h5A1.500 1.500 0 0 1 16 6.500V8M3.500 8h17v11h-17zM3.500 13h17', finanzas:'M4 20V10M10 20V4M16 20v-8M21 20H3',
  operaciones:'M12 3l8 4.500v9L12 21l-8-4.500v-9zM12 12l8-4.500M12 12v9M12 12L4 7.500', direccion:'M3 20h18M5 20V9l7-5 7 5v11M10 20v-6h4v6', '':'M4 5h16v14H4zM4 10h16M10 10v9',
};
function dibujo(tono){
  const NS = 'http://www.w3.org/2000/svg', s = document.createElementNS(NS, 'svg'), p = document.createElementNS(NS, 'path');
  s.setAttribute('class', 'dib'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); p.setAttribute('d', DIBUJO[tono]); s.append(p);
  return s;
}
const llano = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
function renglon(texto, pie, ojo, al, titulo){
  const b = boton('ar-fila', undefined, al);
  if(titulo) b.title = titulo;
  b.append(crea('b', '', texto), crea('span', ojo ? 'mo-ojo' : '', pie), crea('i', '', '›'));
  return b;
}
function pinta_areas(){
  const a = v.d.areas || {areas:[], mio:{tareas:[], total:0, yo:''}, espacio:''}, busca = llano($('arBusca').value).split(/\s+/).filter(Boolean);
  const vale = (...que) => { const t = llano(que.join(' ')); return busca.every(p => t.includes(p)); };
  const abre = t => mira(t.id), cajas = [];
  for(const area of a.areas){
    const filas = [];
    for(const f of area.filas){
      if(f.es === 'panel'){
        if(vale(f.n, area.n)) filas.push(renglon(f.n, 'en su web', false, () => manda({hace:'abre_monday'}), 'Es un panel de Monday: se ve en su web'));
        continue;
      }
      const dentro = f.es === 'carpeta' ? f.tableros.filter(t => vale(t.n, f.n, area.n)) : f.tableros;
      if(f.es === 'carpeta' && dentro.length){
        const abierta = busca.length > 0 || v.carpeta === f.n, tarde = dentro.reduce((n, t) => n + t.tarde, 0);
        const c = renglon(f.n, tarde ? cuantas(tarde, 'atrasada', 'atrasadas') : cuantas(dentro.length, 'tablero', 'tableros'), tarde, () => { v.carpeta = v.carpeta === f.n ? '' : f.n; pinta_areas(); });
        c.setAttribute('aria-expanded', String(abierta));
        filas.push(c);
        if(abierta) for(const t of dentro){ const r = renglon(t.n, t.tarde ? cuantas(t.tarde, 'atrasada', 'atrasadas') : '', t.tarde, () => abre(t)); r.className += ' ar-dentro'; filas.push(r); }
      }else if(f.es !== 'carpeta' && vale(f.n, area.n)){
        const t = f.tableros[0];
        filas.push(renglon(f.n, t.tarde ? cuantas(t.tarde, 'atrasada', 'atrasadas') : t.cuantas ? String(t.cuantas) : '', t.tarde, () => abre(t)));
      }
    }
    if(!filas.length) continue;
    const tono = TONO[area.n] || '', s = crea('section', 'panel ar-area' + (tono ? ' ar-' + tono : '')), h = crea('h3'), marco = crea('span', 'ar-dibujo');
    marco.append(dibujo(tono)); h.append(marco, crea('span', '', area.n)); s.append(h, ...filas);
    cajas.push(s);
  }
  if(!cajas.length) cajas.push(crea('p', 'vacio', busca.length ? 'Ningún tablero se llama así. Con «Ctrl + K» busco también en tareas y proyectos.' : 'Todavía no he recorrido tus tableros.'));
  const n = a.ocultos || 0, fuera = crea('p', 'ar-ocultos callado', n ? n === 1 ? 'Hay 1 tablero oculto. ' : 'Hay ' + n + ' tableros ocultos. ' : '');
  if(a.areas.length && !busca.length){ const b = boton('ver-mas', 'Elegir cuáles se ven', () => { LivElige.pon(v.d.mapa.tableros, LivTablon.cual().id); LivElige.abre(b, true); }); fuera.append(b); cajas.push(fuera); }
  $('arLista').replaceChildren(...cajas);
  const m = a.mio, van = m.tareas.filter(t => vale(t.nombre, t.tablero)).slice(0, 8);
  $('arMioCuantas').textContent = m.total || '';
  $('arMio').replaceChildren(...(van.length ? van.map(t => { const li = crea('li'); li.append(renglon(t.nombre, [t.tablero, t.tarde ? cuantas(t.tarde, 'día', 'días') + ' tarde' : t.dia ? cuando(t.dia) : ''].filter(Boolean).join(' · '), t.tarde, () => mira(t.t, t.id, true))); return li; })
    : [crea('li', 'vacio', busca.length && m.total ? 'Nada tuyo se llama así.' : m.yo ? 'No llevas ninguna tarea abierta en los tableros que sigo.' : 'Pulsa «Volver a mirar Monday» y sabré cuáles son tuyas.')]));
}
function pinta(fuerza, viene){
  ancho();
  const d = v.d, m = d && d.mapa, e = d && d.estado;
  $('mDice').textContent = v.dice || (d && d.falla ? d.falla.dice : '');
  $('mDice').hidden = !$('mDice').textContent;
  if(!d) return;
  pinta_va();
  $('mNota').textContent = !d.conectado ? 'Aún no está conectado.' : e ? 'Mirado ' + hace(e.visto) + (e.mal.length ? '. No he podido leer: ' + e.mal.join(', ') : '') + '.' : m ? 'Falta mirar cómo va.' : 'Todavía no lo conozco.';
  $('mFrases').hidden = !m;
  $('mEmpieza').hidden = !!m;
  $('mVistas').hidden = !m;
  $('mTodo').hidden = !m || v.vista !== 'resumen';
  $('mAreas').hidden = !m || v.vista !== 'areas';
  if(m && v.vista === 'areas') pinta_areas();
  $('mEntero').hidden = !m || v.vista !== 'tablero';
  const de = v.viene.at(-1);
  $('mtAtras').hidden = !de;
  if(de) $('mtAtras').title = $('mtAtras').textContent = 'Volver a ' + (de.vista ? VISTAS[de.vista] : '«' + de.nombre + '»');
  $('mSistema').hidden = !m || v.vista !== 'sistema';
  $('mCambios').hidden = !m || v.vista !== 'cambios';
  if(m && v.vista === 'sistema') LivSistema.pon(d.sistema, !!d.va);
  for(const b of $('mVistas').children) b.setAttribute('aria-pressed', String(b.dataset.vista === v.vista));
  if(!m){
    $('mEmpiezaTitulo').textContent = d.conectado ? 'Déjame conocer tu Monday' : 'Conecta tu Monday';
    $('mEmpiezaDice').textContent = d.conectado
      ? 'Recorro tus espacios, tableros, columnas, estados, personas, agentes y automatizaciones. Solo miro: no cambio nada, y se queda en este PC. Tarda unos minutos.'
      : 'Con tu llave puedo ver tus tableros, decirte cómo va la empresa y hacer cambios que apruebas tú.';
    $('mEmpiezaVa').textContent = d.conectado ? 'Conocer mi Monday' : 'Ir a Conexiones';
    $('mEmpiezaVa').hidden = !!d.va;
    return;
  }
  LivTablon.tableros(m.tableros, m.gente);
  // Mientras se escribe una nota no se toca su lado: se perderia lo escrito.
  if(fuerza || !(v.edita && $('mEdita'))) pinta_lado();
  $('mRutinas').checked = d.rutinas;
  $('mParte').hidden = !d.rutinas;
  $('mCifras').hidden = !e;
  // Con una tarea a medio cambiar, la lista espera: si no, se perderia lo elegido.
  if(e) pinta_cifras();
  if(e || v.mira && v.mira.ver_agente){ if(!(v.toca && $('mCambia') && viene)) pinta_tareas(); }
  else $('mAtencion').replaceChildren(crea('li', 'vacio', d.va ? 'Mirando tus tableros…' : 'Elige a la derecha los tableros que quieres que vigile.'));
}

function arranca(m){
  manos = m;
  LivTablon.arranca(m);
  LivElige.arranca({ve:id => mira(id), oculta:async (id, si) => toma(await manos.monday({hace:'oculta', tablero:id, si}))});
  $('mtAtras').onclick = vuelve;
  LivCambios.arranca(m);
  LivSistema.arranca(m, () => manda({hace:'diagnosticar'}));
  for(const b of $('mVistas').children) b.onclick = () => pestana(b.dataset.vista);
  $('mEmpiezaVa').onclick = () => { if(v.d && v.d.conectado) manda({hace:'aprender'}); else manos.conexion('monday'); };
  $('mPara').onclick = () => manda({hace:'para'});
  $('arBusca').oninput = () => { if(v.d) pinta_areas(); };
  $('arAgenda').onclick = () => manos.agenda();
  $('arPagos').onclick = () => manos.di('¿Qué pagos de clientes están pendientes en Monday? Dime proyecto, cuota y lo que se debe');
  $('arUrge').onclick = () => vista('resumen');
  $('arMira').onclick = () => manda({hace:'mirar'});
  $('mAlDia').onclick = () => manda({hace:'mirar'});
  $('mResumen').onclick = () => manos.di('¿Cómo va la empresa en Monday? Dime lo que más urge');
  $('mTodas').onclick = () => { if(!v.mira) v.ver = 'todo'; entra(null); };
  for(const b of $('mLados').children) b.onclick = () => { v.lado = b.dataset.lado; v.edita = ''; v.segura = ''; pinta(); $('mLado').scrollTop = 0; };
  $('mRutinas').onchange = () => manda({hace:'rutinas', si:$('mRutinas').checked});
  $('mParte').onclick = () => manos.di('Ponme una rutina los días laborables a las 8:30: mira cómo va Monday y dime lo atrasado, lo que no tiene responsable y las automatizaciones que fallan');
}

return Object.freeze({arranca, trae, mira, _:{v, toma, pinta}});
})();
