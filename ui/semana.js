'use strict';
/* La agenda por horas: de lunes a viernes, y el fin de semana si tiene algo.

     LivSemana.arranca(manos)   una vez. manos = {escena(datos), cita(n, dia), tarea(t), elige(dia), obra(e), mia(a), pendientes()}
     LivSemana.trae(dia)        la semana de ese dia; sin dia, la que se estuviera viendo
     LivSemana.mueve(n)         semanas adelante o atras; con 0, la de hoy

   Cada cosa, un bloque de su color: citas en azul, tareas en morado, entregas en ambar y lo
   personal, sea cita o tarea, en verde. Los textos los escribe la
   persona, u otros en Monday: van siempre como texto. */
const LivSemana = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const dos = n => String(n).padStart(2, '0');
const iso = d => d.getFullYear() + '-' + dos(d.getMonth() + 1) + '-' + dos(d.getDate());
const de_iso = t => { const [a, m, d] = String(t).split('-').map(Number); return new Date(a, m - 1, d); };
const minutos = h => { const [a, b] = String(h).split(':').map(Number); return a*60 + (b || 0); };
const DIAS = ['lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom'];
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const CORTA = 30, UNA_HORA = 60;                 // minutos: lo que ocupa una tarea, y una cita sin hora de acabar
let manos = null, dia = '', d = null, pedido = 0, puesta = '';

/* Los que se pisan van uno al lado de otro. Da a cada bloque su carril y cuantos hay en su grupo. */
function carriles(bloques){
  const orden = [...bloques].sort((a, b) => a.de - b.de || b.a - a.a);
  let grupo = [], fin = -1;
  const cierra = () => { const n = Math.max(0, ...grupo.map(b => b.carril + 1)); for(const b of grupo) b.carriles = n; grupo = []; };
  for(const b of orden){
    if(b.de >= fin){ cierra(); fin = -1; }
    const libres = grupo.filter(x => x.a > b.de).map(x => x.carril);
    b.carril = 0;
    while(libres.includes(b.carril)) b.carril++;
    grupo.push(b); fin = Math.max(fin, b.a);
  }
  cierra();
  return orden;
}
function rotulo(lunes, ultimo){
  const a = lunes.getDate(), b = ultimo.getDate(), m = MESES[lunes.getMonth()], n = MESES[ultimo.getMonth()];
  return a + (m === n ? '' : ' ' + m) + ' – ' + b + ' ' + n + ' ' + ultimo.getFullYear();
}
const de_quien = (clase, x) => (x.entrega ? 'entrega' : clase) + (x.personal ? ' suya' : '') + LivCita.marca({...x, clase:clase === 'cita' ? 'cita' : 'tarea'});
function bloque(clase, hora, texto, titulo, al, menu){
  const b = crea('button', 'ev ' + clase);
  b.type = 'button'; b.title = titulo; b.onclick = e => { if(e && e.stopPropagation) e.stopPropagation(); al(); };
  if(hora) b.append(crea('em', '', hora));
  b.append(crea('b', '', texto));
  if(menu) b.opciones = menu;
  return b;
}
function pinta(){
  if(!d) return;
  const claves = Object.keys(d.dias), entregas = Array.isArray(d.entregas) ? d.entregas : [], tareas = d.tareas || {};
  const algo = k => (d.dias[k] || []).length || (tareas[k] || []).length || entregas.some(e => e.dia === k);
  const hasta = algo(claves[6]) ? 7 : algo(claves[5]) ? 6 : 5, ve = claves.slice(0, LivCelular.si() ? 7 : hasta);      // en un telefono es una tira, y caben los siete
  $('mesNombre').textContent = rotulo(de_iso(ve[0]), de_iso(ve[ve.length - 1]));
  const con_hora = {}, sueltas = {};
  let de = 9, a = 18;
  for(const k of ve){
    const ev = [];
    con_hora[k] = []; sueltas[k] = [];
    const suyo = c => () => LivCita.menu({...c, clase:'cita'});
    for(const c of d.dias[k] || []){
      if(!c.hora){ sueltas[k].push(bloque(de_quien('cita', c), '', c.titulo, c.dicho || c.titulo, () => manos.cita(c.n, c.dia), suyo(c))); continue; }
      const ini = minutos(c.hora), fin = c.fin ? Math.max(minutos(c.fin), ini + CORTA) : Math.min(ini + UNA_HORA, 1440);
      ev.push({de:ini, a:fin, hecha:c.hecha, nodo:bloque(de_quien('cita', c), c.hora + (c.fin ? ' – ' + c.fin : ''), c.titulo + (c.lugar ? ' · ' + c.lugar : ''), c.dicho || c.titulo, () => manos.cita(c.n, c.dia), suyo(c))});
    }
    for(const t of tareas[k] || []){
      const n = bloque(de_quien('hacer-ya', t) + (t.prioridad === 'alta' ? ' prisa' : ''), t.hora || '', t.texto, t.dicho || t.texto, () => manos.tarea(t), () => LivCita.menu({...t, clase:'tarea', titulo:t.texto, dia:t.para}));
      if(t.hora) ev.push({de:minutos(t.hora), a:Math.min(minutos(t.hora) + CORTA, 1440), hecha:t.hecha, nodo:n}); else sueltas[k].push(n);
    }
    for(const e of entregas.filter(e => e.dia === k)) sueltas[k].push(bloque('entrega', '', e.nombre, 'Entrega de «' + e.nombre + '»', () => manos.obra(e)));
    con_hora[k] = carriles(ev);
    for(const b of ev){ de = Math.min(de, Math.floor(b.de/60)); a = Math.max(a, Math.ceil(b.a/60)); }
  }
  const largo = (a - de)*60, cabeza = crea('div', 'sem-cab'), todo = crea('div', 'sem-todo'), horas = crea('div', 'sem-horas');
  cabeza.append(crea('span')); todo.append(crea('span', 'sem-de', 'Todo el día'));
  const regla = crea('div', 'sem-regla');
  for(let h = de; h < a; h++){ const s = crea('span', '', dos(h) + ':00'); s.style.top = (h - de)*60/largo*100 + '%'; regla.append(s); }
  horas.append(regla);
  const ahora = new Date(), hoy = iso(ahora), va = ahora.getHours()*60 + ahora.getMinutes();
  for(const [i, k] of ve.entries()){
    const f = de_iso(k), c = crea('button', 'sem-dia' + (k === hoy ? ' es-hoy' : '') + (k === dia ? ' elegido' : '') + (algo(k) ? ' con-algo' : ''));
    c.type = 'button'; c.append(crea('span', '', DIAS[i]), crea('b', '', String(f.getDate())));
    c.setAttribute('aria-pressed', String(k === dia));
    c.onclick = () => elige(k);
    cabeza.append(c);
    const s = crea('div', 'sem-suelta' + (k === dia ? ' elegido' : '')); s.append(...sueltas[k]); todo.append(s);
    const col = crea('div', 'sem-col' + (k === hoy ? ' es-hoy' : ''));
    col.style.backgroundSize = '100% ' + 100/(a - de) + '%';
    for(const b of con_hora[k]){
      b.nodo.style.top = (b.de - de*60)/largo*100 + '%';
      b.nodo.style.height = (b.a - b.de)/largo*100 + '%';
      if(b.a - b.de <= CORTA) b.nodo.className += ' breve';
      b.nodo.style.left = b.carril/b.carriles*100 + '%';
      b.nodo.style.width = 100/b.carriles + '%';
      col.append(b.nodo);
    }
    if(k === hoy && va >= de*60 && va <= a*60){ const raya = crea('i', 'sem-ahora'); raya.style.top = (va - de*60)/largo*100 + '%'; col.append(raya); }
    col.onclick = () => elige(k);
    horas.append(col);
  }
  todo.hidden = !ve.some(k => sueltas[k].length);
  const caja = $('semanaRejilla');
  caja.style.setProperty('--dias', String(ve.length));
  caja.style.setProperty('--horas', String(a - de));
  const arriba = crea('div', 'sem-arriba');      // los dias y lo que no tiene hora no se van al bajar
  arriba.append(cabeza, todo);
  caja.replaceChildren(arriba, horas);
  // Si no cabe el dia entero, se abre por la primera hora con algo, y no se mueve sola despues.
  const firma = ve[0] + de + '-' + a;
  if(firma !== puesta){
    puesta = firma;
    const primera = Math.min(...ve.flatMap(k => con_hora[k].filter(b => !b.hecha).map(b => b.de)), va >= de*60 && ve.includes(hoy) ? va : Infinity);
    caja.scrollTop = Number.isFinite(primera) ? Math.max(0, (primera/60 - de - .5))*44 : 0;
  }
  pinta_mias();
}
/* Lo suyo en Monday. Solo se ensena: abrirla lleva a su tarea, y cambiarla se hace alli, con lo que pide su guia. */
function pinta_mias(){
  const m = d.mio, caja = $('misTareas');
  $('pMias').hidden = !m || !m.yo;
  if($('pMias').hidden) return;
  $('misCuantas').textContent = m.total || '';
  const filas = m.tareas.slice(0, 6).map(a => {
    const li = crea('li'), b = crea('button', 'mia');
    b.type = 'button'; b.onclick = () => manos.mia(a);
    b.append(crea('b', '', a.nombre), crea('span', a.tarde ? 'mo-ojo' : '', [a.tablero, a.tarde ? a.tarde + (a.tarde === 1 ? ' día tarde' : ' días tarde') : a.dia ? corto(a.dia) : ''].filter(Boolean).join(' · ')));
    li.append(b);
    return li;
  });
  caja.replaceChildren(...(filas.length ? filas : [crea('li', 'vacio', 'No llevas ninguna tarea abierta en los tableros que sigo.')]));
}
const corto = k => { const f = de_iso(k); return f.getDate() + ' ' + MESES[f.getMonth()]; };
function elige(k){ dia = k; pinta(); manos.elige(k); }

async function trae(cual){
  if(cual) dia = cual;
  if(!dia) dia = iso(new Date());
  const n = ++pedido;
  let got;
  try{ got = await manos.escena({cual:'semana', dia}); }catch(e){ return; }        // sin respuesta se queda lo que habia
  if(n !== pedido || !got || !got.dias) return;
  d = got;
  pinta();
}
function mueve(n){
  const f = n ? de_iso(dia || iso(new Date())) : new Date();
  f.setDate(f.getDate() + 7*n);
  dia = iso(f);
  manos.elige(dia);
  return trae();
}
function arranca(m){ if(!manos) manos = m; }
return Object.freeze({arranca, trae, mueve, dia:() => dia, _:{carriles, rotulo}});
})();
