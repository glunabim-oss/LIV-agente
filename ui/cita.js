'use strict';
/* La agenda viva: la ficha de una cita o de una tarea, su aviso cuando le toca, y como ha ido el dia o la semana.

     LivCita.arranca(manos)            una vez. manos = {pide(datos), cambia(), chat(id), obra(o), edita(t), calendario(n), dice(texto, botones)}
     LivCita.abre({clase, n, dia})     la ficha. `clase`: «cita» o «tarea»; `dia`: de que vez, en una que se repite
     LivCita.avisa(a)                  la tarjeta de un recordatorio: completada, o para mas tarde. Se queda hasta que se conteste
     LivCita.repasa()                  quita las tarjetas de lo que ya se ha contestado en otro aparato
     LivCita.balance(tramo, dia)       lo cumplido, lo postergado y lo que quedo sin hacer: «dia» o «semana»
     LivCita.cifras(c)                 las de hoy, en su boton de la agenda
     LivCita.marca(x)                  la clase de un bloque de la agenda segun como va
     LivCita.menu(x)                   lo que ofrece el boton derecho encima de una

   Los titulos, los sitios y las notas los pueden haber escrito otros: siempre como texto. */
const LivCita = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined && texto !== '') e.textContent = texto; return e; };
const boton = (clase, texto, hace) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = hace; return b; };
const llano = e => String((e && e.message) || 'No se ha podido hacer.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const mayus = s => s.charAt(0).toUpperCase() + s.slice(1);
const de_iso = t => { const [a, m, d] = String(t).split('-').map(Number); return new Date(a, m - 1, d); };
const dos = n => String(n).padStart(2, '0');
const iso = d => d.getFullYear() + '-' + dos(d.getMonth() + 1) + '-' + dos(d.getDate());
const CADA = 15000;                              // milisegundos entre dos repasos de las tarjetas
const AVISA = [[0, 'Sin aviso'], [5, '5 minutos antes'], [10, '10 minutos antes'], [30, '30 minutos antes'], [60, '1 hora antes'], [1440, 'El día antes']];
let manos = null, vista = null, cambiando = false, pedido = 0, ultimo = 0, bal = {tramo:'dia', dia:'', d:null, pedido:0};
const avisos = new Map();                        // clave -> {x, nodo}

const color = x => x.personal ? 'suya' : x.clase === 'tarea' ? 'hacer-ya' : x.entrega ? 'entrega' : 'cita';
const que_es = x => x.clase === 'tarea' ? 'Tarea' : x.entrega ? 'Entrega' : 'Cita';
const veces = n => n === 1 ? 'postergada 1 vez' : 'postergada ' + n + ' veces';
const clave = x => x.clase + '-' + x.n + '-' + (x.dia || '');
/* Lo que no se marco: de una entrega o una tarea se sabe que falta; de una cita que ya paso, no se sabe. */
const falta = x => x.pasada && !x.hecha && (x.entrega || x.clase === 'tarea');
const marca = x => (x.hecha ? ' ct-hecha' : falta(x) ? ' ct-tarde' : '') + (x.movida ? ' ct-movida' : '');

/* ---------- postergar: lo mismo en el aviso, en la ficha y en el balance ---------- */
function postergar(x, manda){
  const caja = crea('div', 'ct-pospon'), otro = crea('form', 'ct-otro'), dia = crea('input'), hora = crea('input');
  const va = (texto, como, dice) => { const b = boton('', texto, () => manda({como})); b.title = dice; return b; };
  if(x.hora || x.clase === 'tarea') caja.append(va('En 10 minutos', '10', 'Te aviso otra vez. Su hora no cambia'), va(x.hora ? '1 hora más tarde' : 'En 1 hora', '60', x.hora ? 'Cambia su hora' : 'Te aviso otra vez'));
  caja.append(va('Mañana', 'manana', x.hora ? 'Mañana a la misma hora' : 'Pasa a mañana'));
  const abre = boton('', 'Otro momento…', () => { otro.hidden = !otro.hidden; abre.setAttribute('aria-expanded', String(!otro.hidden)); if(!otro.hidden) dia.focus(); });
  abre.setAttribute('aria-expanded', 'false');
  const manana = new Date(); manana.setDate(manana.getDate() + 1);
  dia.type = 'date'; dia.value = iso(manana); dia.min = iso(new Date()); dia.required = true; dia.ariaLabel = 'Día';
  hora.type = 'time'; hora.value = x.hora || ''; hora.ariaLabel = 'Hora';
  const deja = crea('button', 'ct-si', 'Dejarla para entonces'); deja.type = 'submit';
  otro.hidden = true;
  otro.append(dia, hora, deja);
  otro.onsubmit = e => { e.preventDefault(); manda({como:'otro', para:dia.value, hora:hora.value}); };
  caja.append(abre, otro);
  return caja;
}
const de = x => ({clase:x.clase, n:x.n, dia:x.de || x.dia || ''});
/* Una orden. Lo que cambia se ve en la agenda y quita su tarjeta, si la habia. */
async function manda(x, datos){
  const r = await manos.pide({...de(x), ...datos});
  if(datos.que !== 'ver'){ quita_aviso(clave({...x, dia:x.de || x.dia})); manos.cambia(); if($('balHoja').open) trae_balance(); }
  return r;
}

/* ---------- la ficha ---------- */
function linea(titulo, ...dentro){ const p = crea('div', 'ct-linea'); p.append(crea('span', '', titulo), ...dentro); return p; }
function el_trabajo(f){
  const t = f.trabajo;
  if(!t) return null;
  if(!t.id) return linea('Trabajo', crea('p', 'callado', 'El chat donde se pidió está en otro de tus aparatos.'));
  const b = boton('ct-trabajo', '', () => { cierra(); manos.chat(t.id); });
  b.append(crea('b', '', t.titulo), ...(t.avance ? [crea('small', '', t.avance)] : []), crea('i', '', 'Abrir el trabajo'));
  return linea('Trabajo', b);
}
function pinta(dice, mal){
  const f = vista, caja = $('citaDentro');
  if(!f) return;
  cambiando = false;
  const alto = crea('div', 'ct-alto'), sello = crea('span', 'ct-clase ' + color(f), que_es(f)), h = crea('h2', '', f.titulo);
  h.id = 'citaTitulo';
  alto.append(sello);
  if(f.hecha) alto.append(crea('span', 'ct-sello si', '✓ Completada'));
  else if(falta(f)) alto.append(crea('span', 'ct-sello no', 'Sin hacer'));
  if(f.movida) alto.append(crea('span', 'ct-sello', mayus(veces(f.movida))));
  alto.append(boton('tr-liso', 'Cerrar', cierra));
  const cuando = crea('p', 'ct-cuando', mayus(f.cuando) + (f.repite ? ' · ' + f.repite : ''));
  const datos = crea('div', 'ct-datos');
  const mas = [el_trabajo(f),
    f.proyecto && linea('Proyecto', f.proyecto.n ? boton('ct-obra', f.proyecto.nombre, () => { cierra(); manos.obra(f.proyecto); }) : crea('p', '', f.proyecto.nombre)),
    f.lugar && linea('Dónde', crea('p', '', f.lugar)), f.notas && linea('Notas', crea('p', 'ct-notas', f.notas)),
    f.pasos.length && linea('Postergada', ...f.pasos.map(p => crea('p', '', p))),
    f.suena && linea('Aviso', crea('p', '', 'Te lo recuerdo a las ' + f.suena))];
  datos.append(...mas.filter(Boolean));
  const pie = crea('div', 'ct-pie'), estado = crea('p', 'ct-dice' + (mal ? ' mal' : ''), dice || ''), luego = postergar(f, d => haz({que:'pospon', ...d}));
  estado.setAttribute('role', 'status');
  luego.hidden = true;
  const orden = datos => haz(datos);
  if(f.hecha) pie.append(boton('', 'No estaba hecha', () => orden({que:'hecha', hecha:false})));
  else{
    const p = boton('', 'Postergar', () => { luego.hidden = !luego.hidden; p.setAttribute('aria-expanded', String(!luego.hidden)); });
    p.setAttribute('aria-expanded', 'false');
    pie.append(boton('lleno', 'Completada', () => orden({que:'hecha'})), p);
  }
  pie.append(boton('', 'Cambiar', () => { if(f.clase === 'tarea'){ cierra(); manos.edita(f.tarea); } else pinta_forma(); }));
  if(f.clase === 'cita') pie.append(boton('', 'Borrar', borra));
  if(f.calendario) pie.append(boton('ct-fuera', 'Pasarla a Outlook', () => manos.calendario(f.n)));
  caja.replaceChildren(alto, h, cuando, datos, pie, luego, estado);
}
async function haz(datos){
  try{
    const r = await manda(vista, datos);
    if(!r.ficha){ cierra(); return; }
    vista = r.ficha;
    pinta();
  }catch(e){ pinta(llano(e), true); }
}
async function borra(){
  const f = vista, solo = !!f.repite;
  try{ await manda(f, {que:'quita', solo}); }catch(e){ pinta(llano(e), true); return; }
  cierra();
  manos.dice((solo ? 'Quitada solo la de ese día: «' : 'Borrada: «') + f.titulo + '».', [{texto:'Deshacer', hace:async () => {
    try{ await manda(f, {que:'devuelve'}); manos.dice(''); }catch(e){ manos.dice(llano(e)); }
  }}]);
}
function pinta_forma(dice){
  cambiando = true;
  const f = vista, forma = crea('form', 'ct-forma'), campos = {};
  const pon = (texto, cual, tipo, valor, mas) => {
    const l = crea('label', mas && mas.clase || '', texto), i = crea(tipo === 'textarea' ? 'textarea' : 'input');
    if(tipo !== 'textarea') i.type = tipo;
    if(tipo === 'checkbox') i.checked = !!valor; else i.value = valor;
    Object.assign(i, (mas && mas.con) || {});
    campos[cual] = i; l.append(i); forma.append(l);
    return i;
  };
  const h = crea('h2', '', 'Cambiar ' + (f.entrega ? 'la entrega' : 'la cita'));
  h.id = 'citaTitulo';
  if(f.repite) forma.append(crea('p', 'callado ancha', 'Se repite ' + f.repite + ': cambian todas. Para mover solo esta, usa «Postergar».'));
  pon('Qué es', 'titulo', 'text', f.titulo, {clase:'ancha', con:{maxLength:200, required:true}});
  if(!f.repite) pon('Día', 'dia', 'date', f.dia, {con:{required:true}});
  pon('Hora', 'hora', 'time', f.hora);
  const dura = pon('Minutos que dura', 'dura', 'number', String(f.dura), {con:{min:1, max:1440}}), l = crea('label', '', 'Aviso'), avisa = crea('select');
  for(const [n, t] of AVISA.some(([n]) => n === f.avisa) ? AVISA : [...AVISA, [f.avisa, f.avisa + ' minutos antes']]){ const o = crea('option', '', t); o.value = String(n); avisa.append(o); }
  avisa.value = String(f.avisa); campos.avisa = avisa; l.append(avisa); forma.append(l);
  pon('Dónde', 'lugar', 'text', f.lugar, {clase:'ancha', con:{maxLength:200}});
  pon('Notas', 'notas', 'textarea', f.notas, {clase:'ancha', con:{maxLength:2000, rows:3}});
  const plazo = pon('Es una entrega: un plazo a esa hora', 'entrega', 'checkbox', f.entrega, {clase:'ct-casilla ancha'});
  pon('Es personal', 'personal', 'checkbox', f.personal, {clase:'ct-casilla ancha'});
  const mira = () => { dura.parentNode.hidden = plazo.checked; };
  plazo.onchange = mira; mira();
  const pie = crea('div', 'ct-pie ancha'), guarda = crea('button', 'lleno', 'Guardar'), estado = crea('p', 'ct-dice mal ancha', dice || '');
  guarda.type = 'submit'; estado.setAttribute('role', 'status');
  pie.append(guarda, boton('', 'Dejarla como estaba', () => pinta()));
  forma.append(pie, estado);
  forma.onsubmit = async e => {
    e.preventDefault();
    const lo = Object.fromEntries(Object.entries(campos).map(([k, i]) => [k, i.type === 'checkbox' ? i.checked : k === 'avisa' ? Number(i.value) : String(i.value).trim()]));
    if(lo.dura === '') delete lo.dura;
    guarda.disabled = true;
    try{ vista = (await manda(f, {que:'cambia', lo})).ficha; pinta('Guardado.'); }
    catch(e){ guarda.disabled = false; estado.textContent = llano(e); }
  };
  $('citaDentro').replaceChildren(h, forma);
  campos.titulo.focus();
}
async function abre(x){
  const n = ++pedido;
  let r;
  try{ r = await manos.pide({...de(x), que:'ver'}); }catch(e){ manos.dice(llano(e)); return false; }
  if(n !== pedido) return false;
  vista = r.ficha;
  pinta();
  const d = $('citaHoja');
  if(!d.open) d.showModal();
  return true;
}
function cierra(){ vista = null; pedido++; const d = $('citaHoja'); if(d.open) d.close(); }
/* Se va a ver otra cosa: lo que tapa se quita, menos lo que se esta escribiendo. */
function aparta(){
  if($('citaHoja').open && !cambiando) cierra();
  if($('balHoja').open) $('balHoja').close();
}

/* ---------- la tarjeta de un recordatorio ---------- */
function quita_aviso(k){
  const a = avisos.get(k);
  if(!a) return;
  avisos.delete(k);
  a.nodo.remove();
  $('citaAvisos').hidden = !avisos.size;
}
function avisa(a){
  const x = a.cita ? {...a.cita, clase:'cita'} : {...(a.cual || {}), clase:'tarea', n:a.tarea}, k = clave(x);
  if(!x.titulo) return false;                    // de una LIV anterior: se queda en lo que dice
  quita_aviso(k);
  const t = crea('section', 'ct-aviso ' + color(x)), alto = crea('div', 'ct-alto'), dice = crea('p', 'ct-dice mal'), pie = crea('div', 'ct-pie');
  t.setAttribute('role', 'alertdialog'); t.ariaLabel = que_es(x) + ': ' + x.titulo;
  dice.setAttribute('role', 'status');
  const orden = async datos => {
    for(const b of t.querySelectorAll('button')) b.disabled = true;
    try{ await manda(x, datos); quita_aviso(k); }
    catch(e){ for(const b of t.querySelectorAll('button')) b.disabled = false; dice.textContent = llano(e); }
  };
  const luego = postergar(x, d => orden({que:'pospon', ...d}));
  luego.hidden = true;
  const p = boton('', 'Postergar', () => { luego.hidden = !luego.hidden; p.setAttribute('aria-expanded', String(!luego.hidden)); });
  p.setAttribute('aria-expanded', 'false');
  const quita = boton('ct-quita', '×', () => quita_aviso(k));
  quita.title = 'Quitar este aviso. Sigue en tu agenda'; quita.ariaLabel = quita.title;
  alto.append(crea('span', 'ct-clase ' + color(x), que_es(x)), crea('b', 'ct-hora', x.hora || ''), quita);
  pie.append(boton('lleno', 'Completada', () => orden({que:'hecha'})), p, boton('', 'Ver', () => { quita_aviso(k); abre(x); }));
  t.append(alto, crea('h3', '', x.titulo), crea('p', 'ct-texto', a.texto), pie, luego, dice);
  avisos.set(k, {x, nodo:t});
  $('citaAvisos').append(t);
  $('citaAvisos').hidden = false;
  return true;
}
async function repasa(ahora = Date.now()){
  const f = vista && !vista.hecha && !cambiando ? vista : null;       // la ficha abierta tambien se puede contestar en otro aparato
  if(!avisos.size && !f || ahora - ultimo < CADA) return;
  ultimo = ahora;
  const van = [...avisos];
  let r;
  try{ r = await manos.pide({que:'siguen', son:[...van.map(([, a]) => a.x), ...(f ? [f] : [])].map(de)}); }catch(e){ return; }
  van.forEach(([k, a], i) => { if(r.siguen[i] === false && avisos.get(k) === a) quita_aviso(k); });
  if(!f || r.siguen[van.length] !== false || vista !== f || cambiando) return;
  let nueva = null;
  try{ nueva = (await manos.pide({...de(f), que:'ver'})).ficha; }catch(e){ /* ya no esta */ }
  if(vista !== f || cambiando) return;
  if(nueva){ vista = nueva; pinta(); }else cierra();
}

/* ---------- como ha ido ---------- */
const GRUPOS = [['sin_hacer', 'Sin hacer', 'no'], ['sin_marcar', '¿Se hicieron?', 'duda'], ['queda', 'Por delante', 'queda'], ['postergado', 'Postergado', 'luego'], ['cumplido', 'Cumplido', 'si']];
const EN_BARRA = [['cumplido', 'si', 'cumplida', 's'], ['postergado', 'luego', 'postergada', 's'], ['sin_hacer', 'no', 'sin hacer', ''], ['sin_marcar', 'duda', 'sin confirmar', ''], ['queda', 'queda', 'por delante', '']];
const dichas = (n, t, s) => n + ' ' + t + (n === 1 ? '' : s);
function fila(x, grupo){
  const li = crea('li', 'ct-fila'), b = boton('', '', () => abre({...x, dia:x.de})), hace = crea('span', 'ct-hace');
  const cuando = [bal.d.tramo === 'semana' ? corto(x.dia) : '', x.hora].filter(Boolean).join(' · ');
  b.append(crea('i', 'ct-punto ' + color(x)), crea('b', '', x.titulo),
    crea('small', '', [cuando, x.proyecto, x.a && 'ahora, ' + x.a, x.movida && grupo !== 'postergado' ? veces(x.movida) : ''].filter(Boolean).join(' · ')));
  if(grupo !== 'cumplido' && grupo !== 'postergado'){
    hace.append(boton('', 'Completada', e => orden(e, {que:'hecha'})));
    if(grupo === 'sin_hacer') hace.append(boton('', 'Para mañana', e => orden(e, {que:'pospon', como:'manana'})));
  }
  const orden = async (e, datos) => {
    e.currentTarget.disabled = true;
    try{ await manda(x, datos); }catch(f){ $('balDice').textContent = llano(f); e.target.disabled = false; }
  };
  li.append(b, hace);
  return li;
}
const corto = k => ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb'][de_iso(k).getDay()] + ' ' + de_iso(k).getDate();
function tira(d, clase){                         // cuanto hay de cada cosa, en una barra
  const barra = crea('div', clase), total = EN_BARRA.reduce((s, [k]) => s + (Array.isArray(d[k]) ? d[k].length : d[k]), 0);
  for(const [k, c] of EN_BARRA){
    const n = Array.isArray(d[k]) ? d[k].length : d[k];
    if(!n) continue;
    const s = crea('i', c); s.style.flexGrow = String(n); barra.append(s);
  }
  if(!total) barra.append(crea('i', 'nada'));
  return barra;
}
function pinta_balance(){
  const d = bal.d, caja = $('balDentro');
  $('balTitulo').textContent = d ? d.titulo : 'Cómo ha ido';
  for(const b of $('balTramos').children) b.setAttribute('aria-pressed', String(b.dataset.tramo === bal.tramo));
  if(!d){ caja.replaceChildren(crea('p', 'callado', 'Mirando tu agenda…')); return; }
  const contadas = d.cumplido.length + d.sin_hacer.length + d.postergado.length, alto = crea('div', 'ct-cuenta'), cifras = crea('div', 'ct-cifras');
  const grande = crea('p', 'ct-grande');
  grande.append(crea('b', '', String(d.cumplido.length)), crea('span', '', contadas ? (d.cumplido.length === 1 ? 'cumplida' : 'cumplidas') + ' de ' + contadas : 'cumplidas'));
  for(const [k, c, t, s] of EN_BARRA) if(d[k].length){ const n = d[k].length, e = crea('span', c); e.append(crea('b', '', String(n)), dichas(n, t, s).slice(String(n).length)); cifras.append(e); }
  alto.append(grande, tira(d, 'ct-barra'), cifras);
  const dentro = [alto];
  if(d.tramo === 'semana'){
    const dias = crea('div', 'ct-dias'), mayor = Math.max(1, ...d.dias.map(x => EN_BARRA.reduce((s, [k]) => s + x[k], 0)));
    for(const x of d.dias){
      const n = EN_BARRA.reduce((s, [k]) => s + x[k], 0), b = boton(x.dia === d.hoy ? 'es-hoy' : '', '', () => balance('dia', x.dia)), torre = tira(x, 'ct-torre');
      torre.style.height = n/mayor*100 + '%';
      const hueco = crea('span', 'ct-pozo'); hueco.append(torre);
      b.append(hueco, crea('b', '', n ? x.cumplido + '/' + n : '–'), crea('small', '', corto(x.dia)));
      b.title = corto(x.dia) + ': ' + (EN_BARRA.filter(([k]) => x[k]).map(([k, , t, s]) => dichas(x[k], t, s)).join(', ') || 'nada apuntado');
      dias.append(b);
    }
    dentro.push(dias);
  }
  for(const [k, titulo, c] of GRUPOS){
    if(!d[k].length) continue;
    const s = crea('section', 'ct-grupo ' + c), h = crea('h3', '', titulo + ' '), ul = crea('ul');
    h.append(crea('i', '', String(d[k].length)));
    ul.append(...d[k].map(x => fila(x, k)));
    s.append(h, ul); dentro.push(s);
  }
  if(dentro.length === 1 || !EN_BARRA.some(([k]) => d[k].length)) dentro.push(crea('p', 'callado', 'No había nada apuntado. Lo que marques como «Completada» o dejes para más tarde sale aquí.'));
  if(d.atrasadas) dentro.push(crea('p', 'callado', 'Además tienes ' + d.atrasadas + (d.atrasadas === 1 ? ' tarea atrasada' : ' tareas atrasadas') + ' de antes, en la lista de la agenda.'));
  caja.replaceChildren(...dentro);
}
async function trae_balance(){
  const n = ++bal.pedido;
  let d;
  $('balDice').textContent = '';
  try{ d = await manos.pide({que:'balance', tramo:bal.tramo, dia:bal.dia}); }catch(e){ $('balDice').textContent = llano(e); return; }
  if(n !== bal.pedido) return;
  bal.d = d;
  pinta_balance();
}
function balance(tramo, dia){
  bal.tramo = tramo === 'semana' ? 'semana' : 'dia';
  bal.dia = dia || '';
  if(!$('balHoja').open){ bal.d = null; $('balHoja').showModal(); }
  pinta_balance();
  return trae_balance();
}
function mueve(n){
  const f = bal.dia ? de_iso(bal.dia) : new Date();
  f.setDate(f.getDate() + n*(bal.tramo === 'semana' ? 7 : 1));
  return balance(bal.tramo, iso(f));
}
function cifras(c){
  const b = $('agBalance'), suyas = [['cumplido', 'si', '✓', 'cumplida', 's'], ['postergado', 'luego', '↷', 'postergada', 's'], ['sin_hacer', 'no', '!', 'sin hacer', '']].filter(([k]) => c && c[k]);
  b.replaceChildren(crea('span', '', 'Cómo va'), ...suyas.map(([k, clase, signo, t, s]) => { const i = crea('i', clase, signo + ' ' + c[k]); i.title = dichas(c[k], t, s); return i; }));
  b.title = 'Hoy: ' + (suyas.map(([k, , , t, s]) => dichas(c[k], t, s)).join(', ') || 'nada marcado todavía') + '. Clic: el día o la semana';
}

/* ---------- el boton derecho ---------- */
function menu(x){
  const hace = datos => async () => { try{ await manda(x, datos); }catch(e){ manos.dice(llano(e)); } };
  return [['Abrir', () => abre(x)], x.hecha ? ['No estaba hecha', hace({que:'hecha', hecha:false})] : ['Completada', hace({que:'hecha'})],
    ...(x.hecha ? [] : [['Dejarla para mañana', hace({que:'pospon', como:'manana'})]])];
}

function arranca(m){
  if(manos) return;
  manos = m;
  for(const id of ['citaHoja', 'balHoja']){
    const d = $(id);
    d.onclick = e => { if(e.target === d) d.close(); };      // fuera de la hoja
  }
  $('citaHoja').onclose = () => { vista = null; pedido++; };
  $('balCierra').onclick = () => $('balHoja').close();
  $('balAntes').onclick = () => mueve(-1);
  $('balDespues').onclick = () => mueve(1);
  $('balHoy').onclick = () => balance(bal.tramo);
  for(const b of $('balTramos').children) b.onclick = () => balance(b.dataset.tramo, bal.dia);
  $('agBalance').onclick = () => balance('dia');
  cifras(null);
}
return Object.freeze({arranca, abre, aparta, avisa, repasa, balance, cifras, marca, menu, color});
})();
