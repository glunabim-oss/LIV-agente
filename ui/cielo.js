'use strict';
/* El tiempo: lo de arriba, junto al reloj, y su panel con el informe entero.

     LivCielo.arranca(manos)   una vez. manos = {abre(), busca(ciudad), pon(sitio), quita()}
     LivCielo.pinta(t)         lo que se sabe del tiempo (o null, sin ciudad); lo llama tablero.js
     LivCielo.entra()          al abrir el panel: el cielo se pone en marcha

   Es lo unico de los paneles que sale del PC: el nombre de la ciudad, y solo si la persona la escribe. Hasta entonces
   no se pide nada. A Claude le llega solo cuando se le pregunta por el tiempo, y la casilla lo dice.

   El cielo del panel es el de esa ciudad a esa hora: el sol o la luna donde estan, las nubes que hay, y la lluvia, la
   nieve, la niebla o la tormenta si las hay. Se dibuja solo mientras se mira. */
const LivCielo = (() => {
const $ = id => document.getElementById(id);
const NS = 'http://www.w3.org/2000/svg';
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const boton = (clase, texto, titulo, al) => { const b = crea('button', clase, texto); b.type = 'button'; if(titulo) b.title = titulo; b.onclick = al; return b; };
const traza = (tag, datos) => { const e = document.createElementNS(NS, tag); for(const k in datos) e.setAttribute(k, datos[k]); return e; };
const dos = n => String(n).padStart(2, '0');
const es = n => typeof n === 'number' && Number.isFinite(n);
const entre = (n, a, b) => Math.min(b, Math.max(a, n));
const coma = n => String(Math.round(n*10)/10).replace('.', ',');
const mayuscula = s => s ? s.charAt(0).toUpperCase() + s.slice(1) : '';

const NUBE = 'M7 15.5h10a4 4 0 0 0 .7-7.94A6 6 0 0 0 6.2 8.6 3.5 3.5 0 0 0 7 15.5z';
const DIBUJOS = {
  sol:['M12 8a4 4 0 1 0 0 8a4 4 0 0 0 0-8z', 'M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8'],
  luna:['M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z'],
  nubes:['M7 18.5h10a4 4 0 0 0 .7-7.94A6 6 0 0 0 6.2 11.6 3.5 3.5 0 0 0 7 18.5z'],
  claros:['M9.2 7.6A3.6 3.6 0 0 1 15.9 9.1', 'M12.5 2.2v1.7M6.6 4.6l1.2 1.2M18.4 4.6l-1.2 1.2',
          'M8 19.5h9a3.6 3.6 0 0 0 .6-7.15A5.4 5.4 0 0 0 7.3 13.3 3.1 3.1 0 0 0 8 19.5z'],
  niebla:['M4 8h16M7 12h13M4 16h14M8 20h8'],
  lluvia:[NUBE, 'M8.5 18l-1 3M12.5 18l-1 3M16.5 18l-1 3'],
  nieve:[NUBE, 'M8 18.6v.01M12 20.6v.01M16 18.6v.01M10 22v.01M14 22v.01'],
  tormenta:[NUBE, 'M13 16.5l-2.5 3h3L11.5 23'],
};
function dibujo(tipo){
  const s = traza('svg', {viewBox:'0 0 24 24', class:'dib', 'aria-hidden':'true'});
  for(const d of DIBUJOS[tipo] || DIBUJOS.nubes) s.append(traza('path', {d}));
  return s;
}

let manos = null, datos = null, antes = '';
const SIN_CIUDAD = () => ({abierto:false, lugares:null, dice:'', busca:false, texto:''});
let clima = SIN_CIUDAD();                     // la casilla de la ciudad: abierta o no, y lo que ha encontrado

/* ---------- la ciudad ---------- */
async function busca_ciudad(texto){
  const ciudad = String(texto || '').replace(/\s+/g, ' ').trim();
  if(ciudad.length < 2 || clima.busca) return;
  Object.assign(clima, {busca:true, dice:'', lugares:null, texto:ciudad});
  repinta();
  try{
    const r = await manos.busca(ciudad);
    clima.lugares = (r && r.lugares) || [];
    if(!clima.lugares.length) clima.dice = 'No encuentro ninguna ciudad que se llame así.';
  }catch(e){ clima.dice = (e && e.message) || 'No he podido buscarla.'; }
  clima.busca = false;
  repinta();
}
function casilla(t){                          // escribir la ciudad, y elegir entre las que se llaman asi
  const f = crea('form', 'busca'), campo = crea('input'), ir = boton('', clima.busca ? 'buscando…' : 'buscar', 'Buscar esa ciudad', null);
  campo.type = 'text'; campo.maxLength = 60; campo.placeholder = 'tu ciudad'; campo.autocomplete = 'off';
  campo.spellcheck = false; campo.value = clima.texto; campo.setAttribute('aria-label', 'Tu ciudad');
  ir.type = 'submit'; ir.disabled = clima.busca;
  f.append(campo, ir);
  f.onsubmit = e => { e.preventDefault(); busca_ciudad(campo.value); };
  const caja = crea('div', 'ci-ciudad');
  caja.append(crea('p', 'callado', 'Dime tu ciudad y te enseño el tiempo que hace. Su nombre viaja a Open-Meteo, un servicio de internet; a Claude, solo si me preguntas por el tiempo.'), f);
  if(clima.dice) caja.append(crea('p', 'callado cae', clima.dice));
  for(const l of clima.lugares || []){
    const b = boton('sitio', undefined, 'Usar ' + l.nombre, () => { clima = SIN_CIUDAD(); manos.pon({nombre:l.nombre, lat:l.lat, lon:l.lon}); });
    b.append(crea('b', '', l.nombre), crea('span', '', l.zona || ''));
    caja.append(b);
  }
  if(t) caja.append(boton('mas', 'cancelar', 'Dejar la ciudad como está', () => { clima = SIN_CIUDAD(); repinta(); }));
  return caja;
}

/* ---------- las fechas, en la hora de esa ciudad ---------- */
function que_dia(fecha, corto){               // '2026-12-25' -> «hoy», o el dia de la semana
  const [a, m, d] = String(fecha).split('-').map(Number), hoy = new Date();
  if(a === hoy.getFullYear() && m === hoy.getMonth() + 1 && d === hoy.getDate()) return 'hoy';
  return new Date(a, m - 1, d).toLocaleDateString('es-ES', {weekday:corto ? 'short' : 'long'}).replace('.', '');
}
const minutos = hora => { const [h, m] = String(hora || '').split(':').map(Number); return es(h) && es(m) ? h*60 + m : null; };
function ahora_alli(t){                       // que hora es alli, en minutos desde medianoche
  const d = new Date();
  return es(t && t.desfase) ? ((d.getTime()/60000 + t.desfase/60) % 1440 + 1440) % 1440 : d.getHours()*60 + d.getMinutes();
}

/* ---------- las piezas del informe ---------- */
const RUMBOS = ['N', 'NE', 'E', 'SE', 'S', 'SO', 'O', 'NO'];
const LARGOS = ['norte', 'noreste', 'este', 'sureste', 'sur', 'suroeste', 'oeste', 'noroeste'];
const rumbo = g => Math.round(((g % 360) + 360) % 360/45) % 8;
const uv_dice = n => n < 3 ? 'bajo' : n < 6 ? 'moderado' : n < 8 ? 'alto' : n < 11 ? 'muy alto' : 'extremo';
const uv_manda = n => n < 3 ? 'sin peligro' : n < 8 ? 'ponte protector solar' : 'evita el sol del mediodía';

function suave(p){                            // una curva que pasa por todos los puntos
  let d = 'M' + p[0].map(n => n.toFixed(1)).join(' ');
  for(let i = 1; i < p.length; i++){
    const [x0, y0] = p[i - 1], [x1, y1] = p[i], m = (x0 + x1)/2;
    d += ' C' + [m, y0, m, y1, x1, y1].map(n => n.toFixed(1)).join(' ');
  }
  return d;
}
function por_horas(t){
  const h = t.horas || [];
  if(h.length < 6) return null;
  const caja = crea('div', 'ci-horas'), min = Math.min(...h.map(x => x.grados)), max = Math.max(...h.map(x => x.grados));
  const alto = g => 78 - (g - min)/Math.max(max - min, 4)*58, p = h.map((x, i) => [(i + .5)*10, alto(x.grados)]);
  const curva = traza('svg', {viewBox:'0 0 ' + h.length*10 + ' 100', preserveAspectRatio:'none', class:'ci-curva', 'aria-hidden':'true'}), linea = suave(p);
  curva.append(traza('path', {class:'ci-area', d:linea + ' L' + p.at(-1)[0] + ' 100 L' + p[0][0] + ' 100 Z'}), traza('path', {class:'ci-linea', d:linea}));
  const lista = crea('ol', 'ci-tramos'), dice = crea('p', 'ci-dice');
  const cuenta = x => x.hora + ' · ' + x.grados + '°' + (x.dice ? ' · ' + x.dice : '') + (es(x.lluvia) ? ' · lluvia ' + x.lluvia + ' %' : '') + (es(x.viento) ? ' · viento ' + x.viento + ' km/h' : '');
  const reposo = () => { dice.textContent = t.aviso || 'Las próximas 24 horas'; };
  h.forEach((x, i) => {
    const li = crea('li', i % 3 === 0 ? 'ci-marca' : ''), punto = crea('i', 'ci-punto');
    li.title = cuenta(x);
    li.style.setProperty('--y', (alto(x.grados)/100).toFixed(3));
    punto.append(crea('b', '', x.grados + '°'));
    li.append(punto);
    if(es(x.lluvia) && x.lluvia >= 10){ const gota = crea('i', 'ci-gota'); gota.style.setProperty('--h', x.lluvia + '%'); li.append(gota); }
    if(i % 3 === 0) li.append(dibujo(x.dibujo), crea('span', '', i ? x.hora : 'ahora'));
    li.onpointerenter = () => { dice.textContent = cuenta(x); };
    lista.append(li);
  });
  lista.onpointerleave = reposo;
  reposo();
  const zona = crea('div', 'ci-grafica');
  zona.append(curva, lista);
  caja.append(dice, zona);
  return caja;
}
function semana(t){
  const dias = t.dias || [];
  if(!dias.length) return null;
  const caja = crea('section', 'panel ci-semana'), lista = crea('ul', 'ci-dias');
  const min = Math.min(...dias.map(d => d.min)), max = Math.max(...dias.map(d => d.max)), ancho = Math.max(max - min, 1);
  for(const d of dias){
    const li = crea('li', es(d.lluvia) && d.lluvia >= 40 ? 'ci-moja' : ''), barra = crea('i', 'ci-barra'), nombre = que_dia(d.fecha);
    li.title = [d.dice, 'máxima ' + d.max + '°', 'mínima ' + d.min + '°', es(d.lluvia) ? 'lluvia ' + d.lluvia + ' %' : '', es(d.mm) && d.mm > 0 ? coma(d.mm) + ' mm' : '',
                es(d.rachas) ? 'rachas de ' + d.rachas + ' km/h' : ''].filter(Boolean).join(' · ');
    barra.style.setProperty('--desde', ((d.min - min)/ancho*100).toFixed(1) + '%');
    barra.style.setProperty('--hasta', ((max - d.max)/ancho*100).toFixed(1) + '%');
    const dia = crea('b', '', mayuscula(nombre));
    dia.append(crea('small', '', Number(String(d.fecha).slice(8, 10)) || ''));
    li.append(dia, dibujo(d.dibujo), crea('em', '', es(d.lluvia) ? d.lluvia + ' %' : ''), crea('span', 'ci-min', d.min + '°'), barra, crea('span', 'ci-max', d.max + '°'));
    lista.append(li);
  }
  caja.append(crea('h3', '', 'La semana'), lista);
  return caja;
}
function tesela(titulo, grande, unidad, dice, grafico){
  const c = crea('section', 'panel ci-dato'), n = crea('p', 'ci-n', grande);
  if(unidad) n.append(crea('small', '', unidad));
  const letra = crea('div');
  letra.append(crea('h3', '', titulo), n);
  c.append(letra);
  if(grafico) c.append(grafico);
  c.append(crea('p', 'ci-que', dice));
  return c;
}
function anillo(parte, texto){                // de 0 a 1
  const s = traza('svg', {viewBox:'0 0 64 64', class:'ci-anillo', 'aria-hidden':'true'}), largo = 2*Math.PI*26;
  s.append(traza('circle', {cx:32, cy:32, r:26, class:'ci-via'}),
           traza('circle', {cx:32, cy:32, r:26, class:'ci-va', transform:'rotate(-90 32 32)', 'stroke-dasharray':(largo*entre(parte, 0, 1)).toFixed(1) + ' ' + largo.toFixed(1)}));
  if(texto){ const e = traza('text', {x:32, y:37, 'text-anchor':'middle'}); e.textContent = texto; s.append(e); }
  return s;
}
function brujula(grados){                     // la flecha va hacia donde sopla
  const s = traza('svg', {viewBox:'0 0 64 64', class:'ci-brujula', 'aria-hidden':'true'});
  s.append(traza('circle', {cx:32, cy:32, r:28, class:'ci-via'}));
  for(let i = 0; i < 24; i++) s.append(traza('path', {d:'M32 6v' + (i % 6 ? 3 : 6), transform:'rotate(' + i*15 + ' 32 32)', class:i % 6 ? 'ci-raya' : 'ci-raya ci-fuerte'}));
  const n = traza('text', {x:32, y:21, 'text-anchor':'middle'}); n.textContent = 'N';
  s.append(n, traza('path', {d:'M32 50V26M25 33l7-8 7 8', transform:'rotate(' + (grados + 180) + ' 32 34)', class:'ci-flecha'}));
  return s;
}
function arco(parte){                         // el sol en su camino: 0 al salir, 1 al ponerse
  const s = traza('svg', {viewBox:'0 0 100 56', class:'ci-arco', 'aria-hidden':'true'}), x = entre(parte, 0, 1), a = Math.PI*(1 - x);
  s.append(traza('path', {d:'M8 48A42 42 0 0 1 92 48', class:'ci-via'}), traza('path', {d:'M2 48H98', class:'ci-raya'}));
  if(x > 0) s.append(traza('path', {d:'M8 48A42 42 0 0 1 ' + (50 + 42*Math.cos(a)).toFixed(1) + ' ' + (48 - 42*Math.sin(a)).toFixed(1), class:'ci-va'}));
  if(parte >= 0 && parte <= 1) s.append(traza('circle', {cx:(50 + 42*Math.cos(a)).toFixed(1), cy:(48 - 42*Math.sin(a)).toFixed(1), r:5, class:'ci-sol'}));
  return s;
}
function detalles(t){
  const caja = crea('div', 'ci-datos'), hoy = (t.dias || [])[0] || {}, sale = minutos(hoy.sale), pone = minutos(hoy.pone), ya = ahora_alli(t);
  if(es(t.viento)) caja.append(tesela('Viento', String(t.viento), 'km/h', [es(t.rumbo) ? 'del ' + LARGOS[rumbo(t.rumbo)] : '', es(t.rachas) ? 'hasta ' + t.rachas : ''].filter(Boolean).join(' · '),
                                      es(t.rumbo) ? brujula(t.rumbo) : null));
  if(es(hoy.mm) || es(hoy.lluvia)) caja.append(tesela('Lluvia hoy', coma(hoy.mm || 0), 'mm', es(hoy.lluvia) ? 'probabilidad ' + hoy.lluvia + ' %' : '', es(hoy.lluvia) ? anillo(hoy.lluvia/100, '') : null));
  if(es(hoy.uv)) caja.append(tesela('Índice UV', String(hoy.uv), uv_dice(hoy.uv), uv_manda(hoy.uv), anillo(hoy.uv/11, '')));
  if(es(t.humedad)) caja.append(tesela('Humedad', String(t.humedad), '%', es(t.nubes) ? 'nubes ' + t.nubes + ' %' : '', anillo(t.humedad/100, '')));
  if(sale !== null && pone !== null && pone > sale){
    const luz = pone - sale, queda = Math.round(pone - ya);
    caja.append(tesela('Atardece', hoy.pone, '', 'sale ' + hoy.sale + (queda > 0 && ya >= sale ? ' · quedan ' + Math.floor(queda/60) + ' h ' + dos(queda % 60) : ' · ' + Math.floor(luz/60) + ' h ' + dos(luz % 60) + ' de luz'),
                       arco((ya - sale)/luz)));
  }
  if(es(t.presion)) caja.append(tesela('Presión', String(t.presion), 'hPa', t.presion >= 1020 ? 'alta: tiempo estable' : t.presion <= 1005 ? 'baja: tiempo revuelto' : 'normal', anillo((t.presion - 970)/80, '')));
  return caja.children.length ? caja : null;
}
function informe(t){
  const cielo = crea('section', 'ci-cielo'), lienzo = crea('canvas', 'ci-lienzo'), ahora = crea('div', 'ci-ahora'), hoy = (t.dias || [])[0];
  lienzo.setAttribute('aria-hidden', 'true');
  const dicho = crea('div');
  dicho.append(crea('strong', '', mayuscula(t.dice) || 'Ahora'),
               crea('span', '', [es(t.siente) ? 'sensación ' + t.siente + '°' : '', hoy ? 'máxima ' + hoy.max + '° · mínima ' + hoy.min + '°' : ''].filter(Boolean).join(' · ')));
  ahora.append(crea('b', 'ci-grados', t.grados + '°'), dicho);
  cielo.append(lienzo, ahora);
  const horas = por_horas(t);
  if(horas) cielo.append(horas);
  escena(lienzo, t);
  return [cielo, semana(t), detalles(t)].filter(Boolean);
}
function pie(t){
  const fuente = crea('a', 'mas', 'Open-Meteo.com'), leido = t.cuando ? new Date(t.cuando*1000) : null;
  // La licencia de los datos pide decir de quien son, con enlace, junto a donde se ensenan.
  fuente.href = 'https://open-meteo.com/'; fuente.target = '_blank'; fuente.rel = 'noopener noreferrer';
  fuente.title = 'Datos del tiempo de Open-Meteo.com (CC BY 4.0)' + (leido ? ', leídos a las ' + dos(leido.getHours()) + ':' + dos(leido.getMinutes()) : '');
  return [boton('mas', 'Cambiar ciudad', 'Poner otra ciudad', () => { clima = {...SIN_CIUDAD(), abierto:true}; repinta(); }),
          boton('mas', 'Quitar', 'Quitar la ciudad: no se vuelve a pedir nada', () => { clima = SIN_CIUDAD(); manos.quita(); }), fuente];
}
function pinta(t){
  datos = t || null;
  const visto = JSON.stringify([datos, clima]);
  if(visto === antes) return;                 // la ventana refresca cada dos segundos: lo que se escribe no se pierde
  antes = visto;
  const hay = !!t && es(t.grados), arriba = $('clima');
  arriba.hidden = false;
  arriba.replaceChildren(...(hay ? [dibujo(t.dibujo), crea('b', '', t.grados + '°'), crea('span', '', t.dice || '')] : [dibujo('claros'), crea('span', '', 'El tiempo')]));
  arriba.title = hay ? 'Ver el informe del tiempo en ' + t.lugar : t ? 'El tiempo en ' + t.lugar : 'Poner mi ciudad y ver el tiempo';
  $('tiempoDonde').textContent = t ? t.lugar : 'sin ciudad';
  $('tiempoPie').replaceChildren(...(t && !clima.abierto ? pie(t) : []));
  if(!t || clima.abierto){ quieto(); $('tiempo').replaceChildren(casilla(t)); return; }
  if(!hay){ quieto(); $('tiempo').replaceChildren(crea('p', 'callado' + (t.fallo ? ' cae' : ''), t.fallo || 'Preguntando qué tiempo hace en ' + t.lugar + '…')); return; }
  $('tiempo').replaceChildren(...informe(t));
}
const repinta = () => pinta(datos);

/* ---------- el cielo ----------
   Un lienzo con el cielo de esa hora. Los sitios salen de una cuenta fija y no al azar: al llegar otro pronostico las
   nubes no saltan. Sin movimiento, si el sistema lo pide asi. */
let v = null, vuelta = 0;
const azar = n => { const x = Math.sin(n*127.1 + 311.7)*43758.5453; return x - Math.floor(x); };
const mezcla = (a, b, k) => a.map((n, i) => n + (b[i] - n)*k);
const tinta = (c, a = 1) => 'rgba(' + c.map(n => Math.round(n)).join(',') + ',' + a + ')';
const NOCHE = [[4, 14, 38], [16, 48, 104]], DIA = [[10, 84, 196], [118, 190, 246]], ALBA = [[28, 62, 140], [250, 178, 130]], GRIS = [[62, 84, 112], [140, 162, 186]];

function escena(lienzo, t){
  const hoy = (t.dias || [])[0] || {}, d = t.dibujo;
  v = {lienzo, t, sale:minutos(hoy.sale) ?? 420, pone:minutos(hoy.pone) ?? 1200,
       nubes:es(t.nubes) ? t.nubes/100 : {sol:.05, luna:.1, claros:.45}[d] ?? .9,
       lluvia:d === 'lluvia' || d === 'tormenta' ? (/fuerte|violento|densa/.test(t.dice) || d === 'tormenta' ? 1 : /débil|llovizna/.test(t.dice) ? .35 : .65) : 0,
       nieve:d === 'nieve' ? 1 : 0, niebla:d === 'niebla' ? 1 : 0, rayos:d === 'tormenta', viento:es(t.viento) ? t.viento : 5, sprite:null, w:0, h:0};
  marcha();
}
function quieto(){ v = null; if(vuelta){ cancelAnimationFrame(vuelta); vuelta = 0; } }
const se_ve = () => !!v && document.body && document.body.dataset.escena === 'tiempo';
function marcha(){
  if(vuelta || !v || typeof v.lienzo.getContext !== 'function' || !se_ve()) return;
  const parado = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
  let ultimo = 0;
  const cuadro = ms => {
    vuelta = 0;
    if(!se_ve()) return;
    if(ms - ultimo > 30){ ultimo = ms; cielo(parado ? 0 : ms/1000); }        // treinta por segundo le sobran
    if(!parado) vuelta = requestAnimationFrame(cuadro);
  };
  vuelta = requestAnimationFrame(cuadro);
}
function algodon(){                           // una nube blanda, dibujada una vez
  const c = document.createElement('canvas'); c.width = 320; c.height = 160;
  const g = c.getContext('2d');
  for(let i = 0; i < 26; i++){
    const x = 60 + azar(i)*200, r = 26 + azar(i + 50)*36*(1 - Math.abs(x - 160)/190), y = 98 - azar(i + 90)*34*(1 - Math.abs(x - 160)/160), m = g.createRadialGradient(x, y, 0, x, y, r);
    m.addColorStop(0, 'rgba(255,255,255,.42)'); m.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = m; g.fillRect(x - r, y - r, r*2, r*2);
  }
  return c;
}
function halo(g, x, y, r, color, fuerza){
  const m = g.createRadialGradient(x, y, 0, x, y, r);
  m.addColorStop(0, tinta(color, fuerza)); m.addColorStop(.35, tinta(color, fuerza*.35)); m.addColorStop(1, tinta(color, 0));
  g.fillStyle = m; g.fillRect(x - r, y - r, r*2, r*2);
}
function cielo(s){
  const e = v.lienzo, caja = e.getBoundingClientRect(), doble = Math.min(window.devicePixelRatio || 1, 2), w = caja.width, h = caja.height;
  if(w < 2 || h < 2) return;
  if(e.width !== Math.round(w*doble) || e.height !== Math.round(h*doble)){ e.width = Math.round(w*doble); e.height = Math.round(h*doble); }
  const g = e.getContext('2d');
  g.setTransform(doble, 0, 0, doble, 0, 0);
  const ya = ahora_alli(v.t), de_dia = ya >= v.sale && ya <= v.pone, cerca = Math.min(Math.abs(ya - v.sale), Math.abs(ya - v.pone));
  const luz = de_dia ? entre(.35 + cerca/140, 0, 1) : entre(.35 - cerca/110, 0, 1), alba = entre(1 - cerca/75, 0, 1)*(1 - v.nubes*.6), tapa = entre((v.nubes - .45)/.55, 0, 1)*(.35 + .65*luz);
  let [alto, bajo] = [0, 1].map(i => mezcla(mezcla(mezcla(NOCHE[i], DIA[i], luz), ALBA[i], alba*.8), GRIS[i].map(n => n*(.3 + .7*luz)), tapa*.75));
  const fondo = g.createLinearGradient(0, 0, 0, h);
  fondo.addColorStop(0, tinta(alto)); fondo.addColorStop(.85, tinta(bajo));
  g.fillStyle = fondo; g.fillRect(0, 0, w, h);
  if(luz < .5) for(let i = 0; i < 130; i++){  // las estrellas, si se ven
    const brilla = (1 - luz*2)*(1 - v.nubes*.9)*(.35 + .65*Math.abs(Math.sin(s*(.4 + azar(i)) + i)));
    g.fillStyle = tinta([255, 255, 255], brilla); g.beginPath(); g.arc(azar(i + 7)*w, azar(i + 301)*h*.7, .5 + azar(i + 77)*1.1, 0, 7); g.fill();
  }
  // El sol o la luna, por donde van: salen por la izquierda y se ponen por la derecha.
  const noche = 1440 - (v.pone - v.sale), parte = de_dia ? (ya - v.sale)/(v.pone - v.sale) : ((ya - v.pone + 1440) % 1440)/noche;
  const x = w*(.66 + .28*parte), y = h*(.46 - .28*Math.sin(Math.PI*parte)), se_nota = 1 - entre(tapa*1.25, 0, 1);
  if(de_dia){
    halo(g, x, y, h*.95, mezcla([255, 236, 190], [255, 170, 110], alba), .75*se_nota);
    halo(g, x, y, h*.2*(1 + .03*Math.sin(s*.8)), [255, 250, 232], se_nota);
    g.fillStyle = tinta([255, 253, 244], se_nota); g.beginPath(); g.arc(x, y, h*.055, 0, 7); g.fill();
  }else{
    halo(g, x, y, h*.5, [170, 205, 255], .4*se_nota);
    const r = h*.05;
    g.fillStyle = tinta([238, 245, 255], se_nota); g.beginPath(); g.arc(x, y, r, 0, 7); g.fill();
    g.fillStyle = tinta([150, 178, 216], .3*se_nota); for(const [a, b, c] of [[-.3, -.2, .24], [.25, .3, .3], [.3, -.35, .16]]){ g.beginPath(); g.arc(x + a*r, y + b*r, c*r, 0, 7); g.fill(); }
  }
  if(!v.sprite) v.sprite = algodon();
  const cuantas = Math.round(2 + v.nubes*15), corre = 3 + v.viento*.55;
  for(let i = 0; i < cuantas; i++){
    const lejos = .45 + azar(i + 11)*.75, ancho = h*1.15*lejos, van = w + ancho*2, nx = (azar(i + 21)*van + s*corre*lejos) % van - ancho;
    g.globalAlpha = (.3 + .5*v.nubes)*(.35 + .65*luz)*(v.lluvia ? .5 : v.nieve ? .65 : 1);      // si llueve, nubes oscuras
    g.drawImage(v.sprite, nx, h*(azar(i + 31)*.42 - .1), ancho, ancho*.5);
  }
  g.globalAlpha = 1;
  // La sierra, en tres planos: cada vez mas cerca y mas oscura.
  for(let k = 0; k < 3; k++){
    const color = mezcla(mezcla(bajo, [6, 34, 82], .38 + k*.24), [2, 12, 34], (1 - luz)*.35);
    g.fillStyle = tinta(color); g.beginPath(); g.moveTo(0, h);
    for(let i = 0; i <= 90; i++){
      const p = i/90, sube = Math.sin(p*7 + k*2.1)*.5 + Math.sin(p*17 + k*4.7)*.24 + Math.sin(p*41 + k*1.3)*.1 + Math.abs(Math.sin(p*11 + k*3))*.35;
      g.lineTo(p*w, h*(.62 + k*.1) - sube*h*(.115 - k*.025));
    }
    g.lineTo(w, h); g.closePath(); g.fill();
  }
  if(v.niebla || v.nubes > .85) for(let i = 0; i < 6; i++){
    const f = (v.niebla ? .5 : .13)*(.5 + .5*luz), ny = h*(.36 + i*.09), m = g.createLinearGradient(0, ny - h*.12, 0, ny + h*.12);
    m.addColorStop(0, 'rgba(226,236,247,0)'); m.addColorStop(.5, tinta([226, 236, 247], f*(.6 + .4*Math.sin(s*.25 + i*1.7)))); m.addColorStop(1, 'rgba(226,236,247,0)');
    g.fillStyle = m; g.fillRect(0, ny - h*.12, w, h*.24);
  }
  if(v.lluvia){
    const cae = entre(v.viento/60, 0, .6);
    g.strokeStyle = 'rgba(214,232,252,.55)'; g.lineWidth = 1.1; g.beginPath();
    for(let i = 0; i < 60 + v.lluvia*260; i++){
      const lejos = .5 + azar(i + 5)*.5, largo = 9 + 15*lejos, gy = (azar(i + 400)*h*1.2 + s*620*lejos) % (h*1.2) - h*.1, gx = (azar(i + 900)*w*1.3 + gy*cae) % (w*1.3) - w*.1;
      g.moveTo(gx, gy); g.lineTo(gx - largo*cae*-1, gy + largo);
    }
    g.stroke();
  }
  if(v.nieve){
    g.fillStyle = 'rgba(255,255,255,.88)';
    for(let i = 0; i < 170; i++){
      const lejos = .4 + azar(i + 5)*.6, fy = (azar(i + 400)*h*1.1 + s*46*lejos) % (h*1.1) - 6, fx = (azar(i + 900)*w + Math.sin(s*.7 + i)*14 + s*v.viento*lejos) % w;
      g.beginPath(); g.arc(fx, fy, 1 + 2.1*lejos, 0, 7); g.fill();
    }
  }
  if(v.rayos){                                // un resplandor de vez en cuando, sin parpadeos seguidos
    const p = s % 9;
    if(p < .5){ g.fillStyle = 'rgba(232,242,255,' + (.34*(1 - p/.5)).toFixed(3) + ')'; g.fillRect(0, 0, w, h); }
  }
}

function arranca(m){
  manos = m;
  $('clima').onclick = () => manos.abre();
  if(typeof document.addEventListener === 'function') document.addEventListener('visibilitychange', marcha);
}
return Object.freeze({arranca, pinta, entra:marcha, _:Object.freeze({que_dia, rumbo, uv_dice, minutos, suave, RUMBOS})});
})();
