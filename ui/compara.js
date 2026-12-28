'use strict';
/* El antes y el despues de un cambio en un plano, dibujado: lo que se borra, lo que cambia de capa, lo que se queda y lo
   que no ha quedado como se esperaba. Sale en la tarjeta del permiso (como quedara), al acabar (como ha quedado de verdad)
   y en la hoja de los planos cambiados.
     LivCompara.arranca({pide})     una vez
     LivCompara.pieza(cual)         el dibujo, para colgarlo donde haga falta. Se trae cuando se ve */
const LivCompara = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const TONO = {queda:'--cv-queda', capa:'--cv-capa', borra:'--cv-borra', mal:'--cv-borra'};
const DICE = {borra:['se borra', 'se borran'], capa:['cambia de capa', 'cambian de capa'], queda:['se queda', 'se quedan'], mal:['no cuadra', 'no cuadran']};
const HECHO = {capa:['cambió de capa', 'cambiaron de capa'], queda:['sigue', 'siguen'], mal:['no cuadra', 'no cuadran']};
const CERCA = 60;                                             // lo mas que se amplia
let manos = null;
const miles = n => String(n).replace(/\B(?=(\d{3})+$)/g, ' ');

/* ---------- que se ve en cada lado ---------- */
// «Después» es solo lo que se ha vuelto a leer del plano. Si no lo hay, lo otro es lo previsto (lo de antes sin lo que se va a
// borrar), y se llama asi: nunca se ensena como si estuviera hecho.
function lado(d, cual){
  if(cual === 'antes') return d.antes;
  if(d.despues) return d.despues;
  const sin = x => Object.fromEntries(Object.entries(x || {}).filter(([g]) => g !== 'borra'));
  return {grupos:sin(d.antes.grupos), cuenta:sin(d.antes.cuenta), mide:d.mide_despues};
}
const orden = ['queda', 'capa', 'borra', 'mal'];               // lo que hay que mirar, encima

/* ---------- pintar ---------- */
function caminos(l){
  const out = {};
  for(const g of orden){
    const suyo = l.grupos[g];
    if(!suyo) continue;
    const p = new Path2D();
    for(const linea of [...(suyo.lineas || []), ...(suyo.bordes || []), ...(suyo.cajas || [])]){
      p.moveTo(linea[0], linea[1]);
      for(let i = 2; i < linea.length; i += 2) p.lineTo(linea[i], linea[i + 1]);
    }
    out[g] = p;
  }
  return out;
}
/** @param {{l:object, ps:object, hoja:number[]}} x @param {{k:number, x:number, y:number}} mira cuanto se amplia y que punto queda en el centro */
function dibuja(lienzo, x, mira){
  const g = lienzo.getContext && lienzo.getContext('2d'), ancho = lienzo.clientWidth, alto = lienzo.clientHeight;
  if(!g || !ancho || !alto) return;
  const fino = window.devicePixelRatio || 1;
  lienzo.width = Math.round(ancho * fino); lienzo.height = Math.round(alto * fino);
  const pasa = escala(lienzo, x.hoja) * mira.k, estilo = getComputedStyle(lienzo);
  // En un plano la Y crece hacia arriba.
  g.setTransform(pasa * fino, 0, 0, -pasa * fino, (ancho / 2 - mira.x * pasa) * fino, (alto / 2 + mira.y * pasa) * fino);
  for(const que of orden){
    if(!x.ps[que]) continue;
    g.strokeStyle = estilo.getPropertyValue(TONO[que]).trim();
    g.lineWidth = (que === 'queda' ? .8 : 1.5) / pasa;
    g.stroke(x.ps[que]);
  }
  g.lineWidth = 2 / pasa;                                     // un objeto suelto entre miles no se ve: se rodea
  g.strokeStyle = estilo.getPropertyValue(TONO.mal).trim();
  for(const [cx, cy, r] of x.l.aros || []){ g.beginPath(); g.arc(cx, cy, Math.max(r * 1.15, 13 / pasa), 0, Math.PI * 2); g.stroke(); }
}
const escala = (lienzo, hoja) => Math.min(lienzo.clientWidth / hoja[0], lienzo.clientHeight / hoja[1]);
const entero = hoja => ({k:1, x:hoja[0] / 2, y:hoja[1] / 2});

/* ---------- la figura ---------- */
function leyenda(d, cual){
  const l = lado(d, cual), ya = cual === 'despues' && !!d.despues, ul = crea('ul', 'cv-leyenda');
  for(const g of ['mal', 'borra', 'capa', 'queda']){
    const n = (l.cuenta || {})[g];
    if(!n) continue;
    const li = crea('li', g);
    li.append(crea('i'), crea('span', '', miles(n) + ' ' + ((ya ? HECHO : DICE)[g] || DICE[g])[n === 1 ? 0 : 1]));
    ul.append(li);
  }
  return ul;
}
// Al llegar, el dibujo empuja lo de abajo: quien estaba mirando el final (los botones del permiso) lo sigue viendo.
function sinEmpujar(caja, hace){
  const hilo = caja.closest && caja.closest('#hablado'), alFinal = hilo && hilo.scrollHeight - hilo.scrollTop - hilo.clientHeight < 40;
  hace();
  if(alFinal) hilo.scrollTop = hilo.scrollHeight;
}
function arma(caja, d, grande){
  const lados = {}, botones = {}, lienzo = crea('canvas', 'cv-lienzo'), pie = crea('div', 'cv-pie'), mide = crea('p', 'cv-mide');
  const cambia = d.antes.cuenta && (d.antes.cuenta.borra || d.antes.cuenta.capa), nombre = {antes:'Antes', despues:d.despues ? 'Después' : 'Previsto'}, notas = crea('div', 'cv-notas');
  let cual = d.despues || d.sin_lectura ? 'despues' : cambia ? 'antes' : 'despues', mira = entero(d.hoja);
  const suyo = () => lados[cual] || (lados[cual] = (l => ({l, ps:caminos(l), hoja:d.hoja}))(lado(d, cual)));
  const pinta = () => { if(typeof Path2D === 'function') dibuja(lienzo, suyo(), mira); };
  function pon(otro){
    cual = otro;
    for(const [c, b] of Object.entries(botones)) b.setAttribute('aria-pressed', String(c === cual));
    pie.replaceChildren(leyenda(d, cual));
    const de = cual === 'antes' ? '' : d.despues ? 'Leído del plano después del cambio.' : d.sin_lectura ? '' : 'Es lo previsto: todavía no se ha hecho.';
    const suyos = (cual === 'antes' || !d.despues ? d.antes : d.despues).avisos || [];
    notas.replaceChildren(...[de, ...suyos].filter(Boolean).map(x => crea('p', 'cv-nota', x)));
    lienzo.setAttribute('aria-label', nombre[cual] + ': ' + pie.textContent);
    pinta();
  }
  const cabeza = crea('div', 'cv-cabeza'), grupo = crea('div', 'cv-lados');
  grupo.setAttribute('role', 'group'); grupo.setAttribute('aria-label', 'Qué ver');
  for(const c of ['antes', 'despues']){ const b = botones[c] = crea('button', '', nombre[c]); b.type = 'button'; b.onclick = () => pon(c); grupo.append(b); }
  cabeza.append(grupo);
  if(!grande){
    const b = crea('button', 'tr-liso cv-ver', 'Ver en grande');
    b.type = 'button'; b.onclick = () => enGrande(d);
    cabeza.append(b);
  }
  lienzo.setAttribute('role', 'img');
  const a = d.antes.mide, prev = d.mide_despues, z = d.despues && d.despues.mide;
  mide.textContent = !a ? '' : z ? 'Medía ' + a + ' y ahora mide ' + z + (prev && prev !== z ? '. Lo previsto era ' + prev : '')
    : prev && prev !== a ? 'Medía ' + a + '. Previsto: ' + prev : 'Mide ' + a + (prev ? ', y no cambia' : '');
  caja.replaceChildren(cabeza, ...(d.sin_lectura ? [crea('p', 'cv-ojo', 'Sin lectura posterior: no he podido volver a leer el plano. Lo que ves es lo previsto, no lo que hay.')] : []), lienzo, pie, mide, notas);
  if(typeof ResizeObserver === 'function') new ResizeObserver(pinta).observe(lienzo);
  pon(cual);
  if(grande) mueve(lienzo, d.hoja, () => mira, m => { mira = m; pinta(); });
}

/* ---------- en grande: rueda y arrastrar ---------- */
function mueve(lienzo, hoja, que, pon){
  const punto = (ev, m) => {
    const r = lienzo.getBoundingClientRect(), pasa = escala(lienzo, hoja) * m.k;
    return [m.x + (ev.clientX - r.left - r.width / 2) / pasa, m.y - (ev.clientY - r.top - r.height / 2) / pasa];
  };
  const acerca = (ev, veces) => {
    const m = que(), [x, y] = punto(ev, m), k = Math.min(CERCA, Math.max(1, m.k * veces)), f = m.k / k;
    pon(k === 1 ? entero(hoja) : {k, x:x + (m.x - x) * f, y:y + (m.y - y) * f});
  };
  let coge = null;
  lienzo.onwheel = ev => { ev.preventDefault(); acerca(ev, Math.exp(-ev.deltaY * .0015)); };
  lienzo.ondblclick = () => pon(entero(hoja));
  lienzo.onpointerdown = ev => { coge = punto(ev, que()); lienzo.setPointerCapture(ev.pointerId); lienzo.classList.add('cogido'); };
  lienzo.onpointermove = ev => {
    if(!coge) return;
    const m = que(), [x, y] = punto(ev, m);
    pon({...m, x:m.x + coge[0] - x, y:m.y + coge[1] - y});
  };
  lienzo.onpointerup = lienzo.onpointercancel = () => { coge = null; lienzo.classList.remove('cogido'); };
}
function enGrande(d){
  $('cvTitulo').textContent = d.que + (d.titulo ? ' · ' + d.titulo : '');
  $('cvHoja').showModal();                                    // abierta antes de pintar: el lienzo ya sabe lo que mide
  arma($('cvDentro'), d, true);
}

/* ---------- traerlo ---------- */
function pieza(cual){
  const caja = crea('div', 'cv');
  caja.append(crea('p', 'cv-nota', 'Trayendo el dibujo…'));
  const trae = async () => {
    try{ const d = await manos.pide(cual); sinEmpujar(caja, () => arma(caja, d, false)); }
    catch(e){ caja.replaceChildren(crea('p', 'cv-nota', e.message || 'No he podido traer el dibujo.')); }
  };
  // En un chat largo, cada uno se trae al llegar a el.
  if(typeof IntersectionObserver !== 'function'){ trae(); return caja; }
  const ojo = new IntersectionObserver(ve => { if(ve.some(v => v.isIntersecting)){ ojo.disconnect(); trae(); } });
  ojo.observe(caja);
  return caja;
}
function arranca(m){ manos = m; $('cvCierra').onclick = () => $('cvHoja').close(); $('cvHoja').onclose = () => $('cvDentro').replaceChildren(); }
return Object.freeze({arranca, pieza, _:{lado, leyenda}});
})();
