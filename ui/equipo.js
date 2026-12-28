'use strict';
/* El panel «Tu PC»: resumen, procesos, y voz y servicios.

     LivEquipo.arranca(manos)   una vez. manos = {pide(cuerpo), resumen(), pantalla(), archivo(id), escucha(), ajuste(cual), apunte(datos), hayVoz()}
     LivEquipo.entra()          al abrir el panel
     LivEquipo.ve(cual)         una de las tres vistas
     LivEquipo.sistema(s)       lo ultimo medido (lo pinta tablero.js; aqui solo se saca lo que conviene decir)
     LivEquipo.servicios(filas) con que piensa, oye y habla
     LivEquipo.logo(nombre)     el dibujo de un programa: su logo o su inicial

   Los nombres de programas y los titulos de ventanas entran como texto. De una ventana se dice solo su numero, que
   le ha dado antes este PC. */
const LivEquipo = (() => {
const $ = id => document.getElementById(id);
const NS = 'http://www.w3.org/2000/svg';
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const boton = (clase, texto, al) => { const b = crea('button', clase, texto); b.type = 'button'; if(al) b.onclick = al; return b; };
const en_llano = (e, si) => String((e && e.message) || si).replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const plano = t => String(t || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const coma = (n, d) => n.toFixed(d).replace('.', ',');
const pesa = mb => mb >= 1024 ? coma(mb/1024, 1) + ' GB' : Math.round(mb) + ' MB';
const tanto = n => n > 0 && n < 1 ? '<1 %' : Math.round(n) + ' %';
const LLENA = .8, CADA = 2500, MINUTO = 60000;
const v = {ver:'resumen', d:null, busca:'', orden:'mem', elegido:'', fondo:false, dice:'', reloj:0, series:new Map(), mem:0, va:false};
let manos = null;

/* ---------- los programas, por su dibujo ---------- */
const LOGOS = [[/revit/, 'revit.svg'], [/autocad/, 'autocad.svg'], [/sketchup/, 'sketchup.svg'], [/blender/, 'blender.svg'], [/^opera/, 'opera.svg'],
  [/whatsapp/, 'whatsapp.svg'], [/^cype/, 'cype.png'], [/bimcollab/, 'bimcollab.png'], [/dalux/, 'dalux.png'], [/monday/, 'monday.png'], [/gmail/, 'gmail.svg']];
function logo(nombre, inicial){
  const caja = crea('b', 'pc-dibujo'), cual = LOGOS.find(([es]) => es.test(plano(nombre)));
  if(cual){ const img = crea('img'); img.src = '/logo-' + cual[1]; img.alt = ''; caja.append(img); }
  else caja.textContent = inicial || (String(nombre).trim()[0] || '·').toUpperCase();
  return caja;
}

/* ---------- lo que dice LIV al lado ---------- */
function apunta(){
  const mayor = v.d && v.d.apps && !v.busca ? [...v.d.apps].sort((a, b) => b.mem - a.mem)[0] : null;
  manos.apunte(v.ver === 'voz' ? {voz:manos.hayVoz()} : v.ver === 'procesos' ? {mayor:mayor ? {nombre:mayor.nombre, exe:mayor.exe} : null} : {mem:v.mem});
}
function sistema(s){
  const m = s && s.mem;
  v.mem = m && m.total ? Math.round(100*m.usada/m.total) : 0;
  if(v.ver === 'resumen' && manos) apunta();
}

/* ---------- los procesos ---------- */
const visible = () => v.ver === 'procesos' && !document.hidden && $('pcLista').offsetParent !== null;
async function trae(){
  if(v.va) return;
  v.va = true;
  try{
    const d = await manos.pide({});
    v.d = d; v.dice = d.nada || '';
    const ahora = Date.now();
    for(const u of [...d.apps, ...d.fondo]){
      const s = v.series.get(u.exe) || [];
      s.push([ahora, u.mem]);
      while(s.length && ahora - s[0][0] > MINUTO) s.shift();
      v.series.set(u.exe, s);
    }
    for(const [exe, s] of v.series) if(ahora - s[s.length - 1][0] > MINUTO) v.series.delete(exe);
  }catch(e){ v.dice = en_llano(e, 'No he podido mirar los programas.'); }
  finally{ v.va = false; }
  if(v.ver === 'procesos'){ pinta(); apunta(); }
}
function lista(cuales){
  const busca = plano(v.busca).trim();
  return cuales.filter(u => !busca || plano(u.nombre + ' ' + u.exe).includes(busca))
    .sort((a, b) => (b[v.orden] || 0) - (a[v.orden] || 0) || b.mem - a.mem);
}
const filas = new Map();                          // se reutilizan: asi no parpadean ni pierden el foco en cada medida
function fila(u, techo, con_gpu){
  let f = filas.get(u.exe);
  if(!f){
    f = {li:crea('li', 'pc-proc'), b:crea('b'), s:crea('small'), cpu:crea('span', 'pc-n'), mem:crea('span', 'pc-n'), raya:crea('i', 'pc-raya'), gpu:crea('span', 'pc-n')};
    const de = crea('div', 'de');
    de.append(f.b, f.s);
    f.li.append(de, f.cpu, f.mem, f.raya, f.gpu);
    f.li.tabIndex = 0;
    f.li.onclick = () => { v.elegido = u.exe; v.hecho = ''; pinta(); };
    f.li.onkeydown = e => { if(e.key === 'Enter') f.li.onclick(); };
    filas.set(u.exe, f);
  }
  f.b.textContent = u.nombre;
  f.s.textContent = u.ventanas.length > 1 ? u.ventanas.length + ' ventanas' : u.ventanas.length ? u.ventanas[0].titulo : u.cuantos > 1 ? u.cuantos + ' procesos' : '';
  f.li.title = u.exe;
  f.cpu.textContent = v.d.midiendo ? '…' : tanto(u.cpu);
  f.mem.textContent = pesa(u.mem);
  f.raya.style.setProperty('--w', Math.max(2, 100*u.mem/techo).toFixed(1) + '%');
  f.gpu.textContent = u.gpu === null || !con_gpu ? '' : tanto(u.gpu);
  if(u.exe === v.elegido) f.li.setAttribute('aria-current', 'true'); else f.li.removeAttribute('aria-current');
  return f.li;
}
function pon_filas(caja, lis){                    // solo se mueve lo que ha cambiado de sitio
  const hay = [...caja.children];
  if(hay.length !== lis.length || hay.some((x, i) => x !== lis[i])) caja.replaceChildren(...lis);
}
function pinta(){
  const d = v.d, dice = $('pcDice');
  dice.textContent = v.dice || (d ? '' : 'Mirando qué hay abierto…');
  if(!d){ dice.hidden = false; pinta_uno(null); return; }
  const apps = lista(d.apps), fondo = lista(d.fondo), techo = Math.max(1, ...d.apps.map(u => u.mem), ...d.fondo.map(u => u.mem));
  $('pcLista').dataset.gpu = d.con_gpu ? 'si' : 'no';
  for(const b of $('pcOrden').children) if(b.dataset.orden) b.setAttribute('aria-pressed', String(b.dataset.orden === v.orden));
  if(!v.elegido && d.apps.length) v.elegido = lista(d.apps).concat(d.apps)[0].exe;
  pon_filas($('pcApps'), apps.map(u => fila(u, techo, d.con_gpu)));
  // Sin permiso para mirar las ventanas no se sabe cual es una aplicacion: van todos juntos, abiertos.
  const abierto = v.fondo || !!v.busca || !d.ver;
  $('pcFondoAbre').hidden = !fondo.length || !!v.busca || !d.ver;
  $('pcFondoAbre').textContent = (v.fondo ? 'Ocultar los' : 'Ver los') + ' procesos en segundo plano (' + (d.fondo.length + d.mas) + ')';
  $('pcFondoAbre').setAttribute('aria-expanded', String(v.fondo));
  $('pcFondo').hidden = !abierto;
  pon_filas($('pcFondo'), abierto ? fondo.map(u => fila(u, techo, d.con_gpu)) : []);
  if(!v.dice) dice.textContent = !d.ver && !d.nada ? 'No miro tus ventanas, así que salen todos juntos. Se cambia en «Resumen».' : v.busca && !apps.length && !fondo.length ? 'No hay nada abierto que se llame así.' : '';
  dice.hidden = !dice.textContent;
  pinta_uno([...d.apps, ...d.fondo].find(u => u.exe === v.elegido) || null);
}
function traza(serie){
  const g = document.createElementNS(NS, 'svg'), linea = document.createElementNS(NS, 'path'), area = document.createElementNS(NS, 'path');
  g.setAttribute('viewBox', '0 0 240 60'); g.setAttribute('preserveAspectRatio', 'none'); g.setAttribute('class', 'pc-traza'); g.setAttribute('aria-hidden', 'true');
  linea.setAttribute('class', 'linea'); area.setAttribute('class', 'area');
  if(serie.length > 1){
    const fin = serie[serie.length - 1][0], valores = serie.map(p => p[1]), alto = Math.max(...valores), bajo = Math.min(...valores);
    const hueco = Math.max(alto - bajo, alto*.04, 1), medio = (alto + bajo)/2;      // que un temblor de nada no parezca una montana
    const puntos = serie.map(([t, m]) => [240 - 240*(fin - t)/MINUTO, 30 - 44*(m - medio)/hueco]);
    const d = puntos.map(([x, y], i) => (i ? 'L' : 'M') + x.toFixed(1) + ' ' + y.toFixed(1)).join('');
    linea.setAttribute('d', d);
    area.setAttribute('d', d + ' L240 60 L' + puntos[0][0].toFixed(1) + ' 60 Z');
  }
  g.append(area, linea);
  return g;
}
let pintado = '';
function pinta_uno(u){
  const caja = $('pcUno');
  if(!u){ pintado = ''; caja.replaceChildren(crea('p', 'callado', v.elegido ? 'Ya no está abierto.' : 'Elige un programa para ver lo que usa.')); return; }
  const firma = JSON.stringify([u.exe, u.nombre, u.ventanas, u.archivo, v.hecho]);
  if(firma !== pintado){                          // los botones no se rehacen en cada medida
    pintado = firma;
    const cabeza = crea('div', 'pc-quien');
    cabeza.append(logo(u.nombre), crea('h3', '', u.nombre));
    const partes = [cabeza, crea('span', 'pc-esta', u.ventanas.length ? 'En ejecución' : 'En segundo plano')];
    if(u.ventanas.length){
      const ul = crea('ul', 'pc-suyas');
      for(const x of u.ventanas.slice(0, 8)){ const li = crea('li'); li.append(boton('ca-liso', x.titulo, () => ve_ventana(x.asa))); li.title = 'Traerla delante: ' + x.titulo; ul.append(li); }
      partes.push(crea('h4', '', u.ventanas.length === 1 ? 'Ventana' : 'Ventanas'), ul);
    }
    const memoria = crea('div', 'pc-memoria'), numeros = crea('div', 'pc-usa');
    memoria.id = 'pcMemoria'; numeros.id = 'pcUsa';
    partes.push(numeros, memoria);
    if(u.ventanas.length) partes.push(boton('nueva-tarea', 'Ir a la ventana', () => ve_ventana(u.ventanas[0].asa)));
    if(u.archivo){
      const b = boton('pc-otro', 'Ver su archivo', () => manos.archivo(u.archivo.id));
      b.title = u.archivo.nombre + ' · ' + u.archivo.donde;
      partes.push(b);
    }
    if(u.ventanas.length) partes.push(crea('p', 'pc-ojo', 'Antes de cerrarlo, mira que esté guardado. Yo no cierro programas desde aquí.'));
    const p = crea('p', 'callado', v.hecho || ''); p.hidden = !v.hecho; p.setAttribute('role', 'status');
    partes.push(p);
    caja.replaceChildren(...partes);
    partes.memoria = memoria; partes.numeros = numeros;
    pinta_uno.partes = partes;
  }
  const {memoria, numeros} = pinta_uno.partes, dicho = crea('div');
  dicho.append(crea('span', '', 'Uso de memoria'), crea('b', '', pesa(u.mem)));
  memoria.replaceChildren(dicho, traza(v.series.get(u.exe) || []), crea('small', '', 'Último minuto'));
  numeros.textContent = [v.d.midiendo ? '' : 'Procesador ' + tanto(u.cpu), u.gpu === null ? '' : 'Gráfica ' + tanto(u.gpu), u.cuantos > 1 ? u.cuantos + ' procesos' : ''].filter(Boolean).join(' · ');
}
async function ve_ventana(asa){
  try{ v.hecho = (await manos.pide({ve:asa})).dice; }
  catch(e){ v.hecho = en_llano(e, 'No he podido traerla.'); }
  if(v.ver === 'procesos') pinta();
  return v.hecho;
}

/* ---------- con que funciona ---------- */
const SERVICIOS = {cerebro:['Asistente', 'clave'], 'oído':['Reconocimiento de voz', 'oye'], voz:['Voz', 'voz'], internet:['Internet', '']};
function servicios(todas){
  const voz = (todas || []).find(f => f.t === 'voz'), equipo = (todas || []).find(f => f.t === 'equipo');
  $('pcVoz').textContent = voz ? voz.v : '—';
  $('pcEscucha').hidden = !manos || !manos.hayVoz();
  if(equipo){
    if($('pcCpu')) $('pcCpu').textContent = equipo.cpu || '';
    if($('pcGrafica')) $('pcGrafica').textContent = equipo.grafica || '';
  }
  const lis = (todas || []).filter(f => f.t !== 'equipo' && f.t !== 'voz').map(f => {
    const [titulo, ajuste] = SERVICIOS[f.t] || [f.t[0].toUpperCase() + f.t.slice(1), ''];
    const li = crea('li', ajuste ? 'pc-lleva' : ''), dicho = f.t === 'internet' ? (f.v === 'sí' ? 'Conectado' : 'Sin conexión') : f.t === 'cerebro' ? 'Claude · ' + f.v : f.v;
    li.append(crea('b', '', titulo), crea('span', 'que', dicho));
    if(ajuste){ li.tabIndex = 0; li.title = 'Cambiarlo en Ajustes'; li.onclick = () => manos.ajuste(ajuste); li.onkeydown = e => { if(e.key === 'Enter') li.onclick(); }; }
    return li;
  });
  const firma = JSON.stringify(todas || []);
  if(firma === servicios.firma) return;
  servicios.firma = firma;
  $('sentidos').replaceChildren(...lis);
}

function ve(cual){
  if(!['resumen', 'procesos', 'voz'].includes(cual)) return;
  v.ver = cual;
  $('tPc').dataset.ver = cual;
  for(const b of $('pcVer').children) b.setAttribute('aria-pressed', String(b.dataset.ver === cual));
  apunta();
  if(cual === 'procesos'){ pinta(); trae(); }
  else if(cual === 'resumen') manos.resumen();
}
function entra(){ $('pcEscucha').hidden = !manos.hayVoz(); ve(v.ver); }
async function haz(que){                          // el paso que propone LIV en su columna
  if(que === 'voz') return manos.escucha();
  if(que === 'procesos') return ve('procesos');
  const mayor = v.d && v.d.apps.find(u => u.exe === que);
  if(mayor && mayor.ventanas.length){ v.elegido = mayor.exe; pinta(); await ve_ventana(mayor.ventanas[0].asa); }
}
function arranca(m){
  if(manos) return;
  manos = m;
  $('tPc').dataset.ver = v.ver;
  for(const b of $('pcVer').children) b.onclick = () => ve(b.dataset.ver);
  for(const b of $('pcOrden').children) if(b.dataset.orden) b.onclick = () => { v.orden = b.dataset.orden; pinta(); };
  $('pcBusca').oninput = () => { v.busca = $('pcBusca').value; pinta(); };
  $('pcFondoAbre').onclick = () => { v.fondo = !v.fondo; pinta(); if(v.fondo && $('pcFondoAbre').scrollIntoView) $('pcFondoAbre').scrollIntoView({block:'start', behavior:'smooth'}); };
  $('pcPantalla').onclick = () => manos.pantalla();
  $('pcEscucha').onclick = () => manos.escucha();
  $('pcCambiaVoz').onclick = () => manos.ajuste('voz');
  $('pcGasto').onclick = () => manos.ajuste('gasto');
  $('pcDetalle').onclick = () => { const e = $('equipo'); e.hidden = !e.hidden; $('pcDetalle').textContent = e.hidden ? 'Ver detalles del equipo' : 'Ocultar detalles'; };
  setInterval(() => { if(visible()) trae(); }, CADA);
}
return Object.freeze({arranca, entra, ve, haz, sistema, servicios, logo, ventana:ve_ventana, LLENA, _:{v, pesa, tanto, trae, pinta}});
})();
