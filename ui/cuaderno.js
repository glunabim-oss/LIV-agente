'use strict';
/* El panel del cuaderno: la lista de notas, el mapa de como se enlazan, y la nota elegida, que se lee,
   se apunta y se escribe aqui mismo. Las notas son archivos de texto de este PC.

   No habla con el servidor: el puente le presta las manos. Escenas.js lo llama cuando toca.
     LivCuaderno.arranca(manos)   una vez, al abrir
     LivCuaderno.trae()           pedir las notas y la elegida

   Lo que pone en una nota entra siempre como texto (textContent), nunca como pagina. */
const LivCuaderno = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => {
  const e = document.createElement(tag);
  if(clase) e.className = clase;
  if(texto !== undefined) e.textContent = texto;
  return e;
};
const dibuja = (tag, datos) => {
  const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for(const k of Object.keys(datos || {})) e.setAttribute(k, String(datos[k]));
  return e;
};
const llano = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
const en_llano = (e, si_no) => String((e && e.message) || si_no).replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const CLASES = [['proyecto', 'Proyectos'], ['cliente', 'Clientes'], ['equipo', 'Equipos'], ['tema', 'Temas']];
const EN_MAPA = 220;                             // notas que se dibujan: las mas enlazadas
const CON_NOMBRE = 70;                           // con mas, solo llevan nombre las principales y la senalada

const v = {vista:null, elegida:null, vez:null, busca:'', edita:false, borra:false, nueva:false, dice:'', pedido:0, mandando:false};
let manos = null;

/* ---------- pedir y mandar ---------- */
const la = () => (v.vista && v.vista.ficha) || null;
function toma(d){
  if(!d || !Array.isArray(d.notas)) return;
  const antes = la();
  // Con una nota a medio escribir, lo que llegue no la pisa: al guardar se comprueba si cambio.
  if(v.edita && antes && d.ficha && d.ficha.id === antes.id) d = {...d, ficha:antes};
  else if(!d.ficha || !antes || d.ficha.id !== antes.id){ v.edita = false; v.borra = false; v.dice = ''; $('cuApunte').value = ''; }
  v.vista = d;
  v.vez = d.vez;
  v.elegida = d.ficha ? d.ficha.id : null;
  if(d.ficha) v.nueva = false;
  pinta();
}
async function trae(){
  const n = ++v.pedido;
  try{
    const d = await manos.escena({cual:'cuaderno', n:v.elegida, visto:v.vez});
    if(n === v.pedido) toma(d);
  }catch(e){ if(n === v.pedido){ v.dice = en_llano(e, 'No se han podido leer las notas.'); pinta(); } }
}
async function manda(cuerpo){
  if(v.mandando) return false;
  v.mandando = true; v.dice = '';
  ++v.pedido;
  try{
    const d = await manos.cuaderno(cuerpo);
    v.edita = false; v.borra = false;
    toma(d);
    return true;
  }catch(e){ v.dice = en_llano(e, 'No se ha podido hacer.'); pinta(); return false; }
  finally{ v.mandando = false; }
}
function abre(id){
  if(v.edita && !v.borra && $('cuTexto').value !== (la() || {}).libre && id !== v.elegida){
    v.dice = 'Tienes esta nota a medio escribir: guárdala o cancela antes de abrir otra.'; pinta(); return;
  }
  v.edita = false; v.nueva = false; v.dice = '';
  v.elegida = id;
  return trae();
}
function al_mapa(){
  v.elegida = null; v.edita = false; v.nueva = false; v.borra = false; v.dice = '';
  if(v.vista) v.vista = {...v.vista, ficha:null};
  pinta();
}

/* ---------- la lista ---------- */
function pinta_lista(){
  const d = v.vista, filas = [], busca = llano(v.busca);
  for(const [clase, titulo] of CLASES){
    const suyas = d.notas.filter(n => n.clase === clase && (!busca || llano(n.nombre).includes(busca)))
                         .sort((a, b) => a.nombre.localeCompare(b.nombre, 'es'));
    if(!suyas.length) continue;
    filas.push(crea('li', 'cu-clase', titulo));
    for(const n of suyas){
      const li = crea('li', 'cu-nota' + (n.id === v.elegida ? ' elegida' : ''));
      const b = crea('button', '');
      b.type = 'button';
      b.append(crea('span', 'cu-punto cu-' + clase), crea('span', 'que', n.nombre));
      b.title = n.nombre;
      b.onclick = () => abre(n.id);
      li.append(b);
      filas.push(li);
    }
  }
  if(!filas.length) filas.push(crea('li', 'vacio', busca ? 'Ninguna nota se llama así.' :
    'Aquí saldrá una nota por cada proyecto y cliente que tengas en «Proyectos», y las que se vayan apuntando.'));
  $('cuLista').replaceChildren(...filas);
  $('cuCuenta').textContent = d.notas.length || '';
}

/* ---------- el mapa ---------- */
/* Cada nota tira de las que enlaza y empuja a las demas. Siempre sale igual con las mismas notas: con pocas
   se prueban varios comienzos y se queda el que menos lineas cruza. */
function coloca(nodos, pares){
  let mejor = null;
  for(let giro = 0; giro < (nodos.length <= 60 ? 6 : 1); giro++){
    asienta(nodos, pares, giro);
    const c = nodos.length <= 60 ? cruces(pares) : 0;
    if(!mejor || c < mejor.c) mejor = {c, son:nodos.map(a => [a.x, a.y])};
    if(!mejor.c) break;
  }
  if(mejor) nodos.forEach((a, i) => { [a.x, a.y] = mejor.son[i]; });
}
function cruces(pares){
  const lado = (a, b, c) => Math.sign((b.x - a.x)*(c.y - a.y) - (b.y - a.y)*(c.x - a.x));
  let n = 0;
  for(let i = 0; i < pares.length; i++) for(let j = i + 1; j < pares.length; j++){
    const [a, b] = pares[i], [c, d] = pares[j];
    if(a !== c && a !== d && b !== c && b !== d && lado(a, b, c) !== lado(a, b, d) && lado(c, d, a) !== lado(c, d, b)) n++;
  }
  return n;
}
function asienta(nodos, pares, giro){
  const n = nodos.length;
  // De salida, cada una junto a la que la enlaza: desde la mas enlazada hacia fuera.
  const une = new Map(nodos.map(a => [a, []]));
  for(const [a, b] of pares){ une.get(a).push(b); une.get(b).push(a); }
  const puestas = new Set(), orden = [...nodos].sort((a, b) => une.get(b).length - une.get(a).length);
  let isla = 0;
  for(const raiz of orden){
    if(puestas.has(raiz)) continue;
    const g0 = isla*2.4, r0 = isla ? 150 + 30*Math.sqrt(isla) : 0;
    raiz.x = r0*Math.cos(g0); raiz.y = r0*Math.sin(g0); isla++;
    puestas.add(raiz);
    for(const cola = [raiz]; cola.length;){
      const a = cola.shift(), hijas = une.get(a).filter(b => !puestas.has(b)), haz = a === raiz ? 6.283 : 2.4, hacia = a === raiz ? giro*1.1 : Math.atan2(a.y - raiz.y, a.x - raiz.x) - haz/2;
      hijas.forEach((b, i) => {
        const g = hacia + haz*(i + .5)/hijas.length + giro*.35*(i % 2 ? 1 : -1);
        b.x = a.x + 90*Math.cos(g); b.y = a.y + 90*Math.sin(g);
        puestas.add(b); cola.push(b);
      });
    }
  }
  const vueltas = n > 120 ? 130 : 260, largo = 92;
  for(let k = 0; k < vueltas; k++){
    const calor = 18*(1 - k/vueltas) + .4;
    for(const a of nodos){ a.fx = -a.x*.035; a.fy = -a.y*.05; }
    for(let i = 0; i < n; i++) for(let j = i + 1; j < n; j++){
      const a = nodos[i], b = nodos[j], dx = a.x - b.x || .01*(i - j), dy = a.y - b.y || .01, d2 = Math.max(60, dx*dx*.45 + dy*dy), f = 5200/d2;
      a.fx += dx*f/Math.sqrt(d2)*3; a.fy += dy*f/Math.sqrt(d2)*3; b.fx -= dx*f/Math.sqrt(d2)*3; b.fy -= dy*f/Math.sqrt(d2)*3;
    }
    for(const [a, b] of pares){
      const dx = b.x - a.x, dy = b.y - a.y, d = Math.sqrt(dx*dx + dy*dy) || 1, f = (d - largo)*.07;
      a.fx += dx/d*f; a.fy += dy/d*f; b.fx -= dx/d*f; b.fy -= dy/d*f;
    }
    for(const a of nodos){
      const m = Math.sqrt(a.fx*a.fx + a.fy*a.fy) || 1, p = Math.min(m, calor);
      a.x += a.fx/m*p; a.y += a.fy/m*p;
    }
  }
}
// `centro`: el id de la nota elegida; el mapa es entonces el de lo que la rodea.
function mapa(svg, centro){
  const d = v.vista, vecinos = d.notas.map(() => []);
  for(const [a, b] of d.enlaces) if(vecinos[a] && vecinos[b]){ vecinos[a].push(b); vecinos[b].push(a); }
  let van = d.notas.map((_, i) => i);
  if(centro){ const c = d.notas.findIndex(n => n.id === centro); van = c < 0 ? [] : [c, ...vecinos[c].slice(0, 24)]; }
  else if(van.length > EN_MAPA) van = van.sort((a, b) => vecinos[b].length - vecinos[a].length).slice(0, EN_MAPA);
  const huella = JSON.stringify([centro || '', svg.clientWidth, svg.clientHeight, van.map(i => d.notas[i].id), d.enlaces]);
  if(svg.huella === huella) return;
  svg.huella = huella;
  const de = new Map(), nodos = van.map(i => { const x = {i, nota:d.notas[i], une:vecinos[i].length, x:0, y:0}; de.set(i, x); return x; });
  const pares = d.enlaces.filter(([a, b]) => de.has(a) && de.has(b)).map(([a, b]) => [de.get(a), de.get(b)]);
  coloca(nodos, pares);
  const W = svg.clientWidth || 800, H = svg.clientHeight || 500, mx = centro ? 60 : 90, my = centro ? 26 : 40;
  const xs = nodos.map(a => a.x), ys = nodos.map(a => a.y);
  const x0 = Math.min(0, ...xs), x1 = Math.max(0, ...xs), y0 = Math.min(0, ...ys), y1 = Math.max(0, ...ys);
  let z = Math.min(1.7, (W - 2*mx)/Math.max(1, x1 - x0), (H - 2*my)/Math.max(1, y1 - y0));
  // Lo que sobra a lo ancho se aprovecha: los nombres van tumbados.
  const ancho = centro ? 1 : Math.max(1, Math.min(1.6, (W - 2*mx)/Math.max(1, x1 - x0)/z));
  for(const a of nodos) a.x *= ancho;
  let tx = W/2 - ancho*(x0 + x1)/2*z, ty = H/2 - (y0 + y1)/2*z;
  svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
  const rayas = pares.map(([a, b]) => { const e = dibuja('line', {class:'cu-raya'}); e.une = [a, b]; return e; });
  const todos = nodos.length <= CON_NOMBRE;
  const bolas = nodos.map(a => {
    const r = Math.min(13, 5 + 1.5*Math.sqrt(a.une)) + (a.nota.id === centro ? 3 : 0);
    const nombre = a.nota.nombre.length > 30 ? a.nota.nombre.slice(0, 29).trimEnd() + '…' : a.nota.nombre;
    const g = dibuja('g', {class:'cu-bola cu-' + a.nota.clase + (a.nota.id === centro ? ' cu-centro' : '') +
      ((todos && !centro) || a.nota.id === centro || (!centro && a.nota.clase === 'proyecto') || (!centro && a.une > 4) ? '' : ' cu-muda')});
    const t = dibuja('text', {y:r + 15}), titulo = dibuja('title');
    t.textContent = nombre; titulo.textContent = a.nota.nombre;
    g.rotulo = t;
    g.append(titulo, dibuja('circle', {r:r + 8, class:'cu-tacto'}), dibuja('circle', {r}), t);
    g.de = a;
    g.onclick = () => { if(!svg.arrastrado && a.nota.id !== centro) abre(a.nota.id); };
    g.onpointerenter = () => senala(a);
    g.onpointerleave = () => senala(null);
    return g;
  });
  function senala(a){
    svg.setAttribute('class', a ? 'cu-mira' : '');
    const con = new Set(a ? [a.i, ...vecinos[a.i]] : []);
    for(const g of bolas) g.classList.toggle('cu-cerca', con.has(g.de.i));
    for(const l of rayas) l.classList.toggle('cu-cerca', !!a && l.une.includes(a));
  }
  function pon(){
    for(const l of rayas){
      const [a, b] = l.une;
      l.setAttribute('x1', (a.x*z + tx).toFixed(1)); l.setAttribute('y1', (a.y*z + ty).toFixed(1));
      l.setAttribute('x2', (b.x*z + tx).toFixed(1)); l.setAttribute('y2', (b.y*z + ty).toFixed(1));
    }
    for(const g of bolas){
      const x = g.de.x*z + tx;
      g.setAttribute('transform', 'translate(' + x.toFixed(1) + ' ' + (g.de.y*z + ty).toFixed(1) + ')');
      // Junto a un borde, el nombre va hacia dentro: si no, se corta.
      const medio = g.rotulo.textContent.length*3.4;
      g.rotulo.setAttribute('text-anchor', x < medio && x > 0 ? 'start' : x > W - medio && x < W ? 'end' : 'middle');
    }
  }
  svg.setAttribute('class', '');
  svg.replaceChildren(...rayas, ...bolas);
  pon();
  let desde = null;
  svg.onwheel = e => {
    e.preventDefault();
    const caja = svg.getBoundingClientRect(), x = e.clientX - caja.left, y = e.clientY - caja.top;
    const nuevo = Math.min(5, Math.max(.15, z*Math.exp(-e.deltaY*.0015)));
    tx = x - (x - tx)*nuevo/z; ty = y - (y - ty)*nuevo/z; z = nuevo;
    pon();
  };
  svg.onpointerdown = e => { desde = {x:e.clientX, y:e.clientY, tx, ty}; svg.arrastrado = false; };
  svg.onpointermove = e => {
    if(!desde) return;
    const dx = e.clientX - desde.x, dy = e.clientY - desde.y;
    if(!svg.arrastrado && Math.abs(dx) + Math.abs(dy) < 5) return;
    if(!svg.arrastrado && svg.setPointerCapture) svg.setPointerCapture(e.pointerId);
    svg.arrastrado = true;
    tx = desde.tx + dx; ty = desde.ty + dy;
    pon();
  };
  svg.onpointerup = svg.onpointercancel = () => { desde = null; };
}

/* ---------- la nota ---------- */
function enlaza(nombre, dicho){
  const id = la() && la().salen[llano(nombre)];
  if(!id) return null;
  const b = crea('button', 'cu-enlace', dicho);
  b.type = 'button';
  b.onclick = () => abre(id);
  return b;
}
function pinta_nota(){
  const f = la();
  $('cuNombre').textContent = f.nombre;
  $('cuDe').textContent = f.proyecto ? 'Proyecto · su ficha, lo pendiente y la bitácora se ponen al día solas' :
    {proyecto:'Proyecto', cliente:'Cliente', equipo:'Equipo', tema:'Tema'}[f.clase];
  $('cuLee').hidden = v.edita;
  $('cuEscribe').hidden = !v.edita;
  $('cuApunta').hidden = v.edita;
  $('cuApunte').placeholder = f.proyecto ? 'Apuntar en su bitácora…' : 'Apuntar algo…';
  if(!v.edita){
    const vacia = !f.texto.replace(/^#+ .*$/gm, '').trim();
    LivFormato.pinta($('cuLee'), vacia ? 'Todavía no hay nada apuntado.' : f.texto.replace(/^## Apuntes\s*$(?![\s\S]*\S)/m, ''), enlaza);
  }
  $('cuEdita').hidden = v.edita;
  $('cuAbre').hidden = v.edita;
  $('cuQuita').hidden = v.edita || !!f.proyecto;
  $('cuQuita').textContent = v.borra ? 'Pulsa otra vez para quitarla' : 'Quitar';
  $('cuQuita').classList.toggle('seguro', v.borra);
  $('cuEntranCaja').hidden = !f.cerca.length;
  $('cuEntran').replaceChildren(...f.cerca.map(n => {
    const li = crea('li', 'cu-nota'), b = crea('button', '');
    b.type = 'button';
    b.append(crea('span', 'cu-punto cu-' + n.clase), crea('span', 'que', n.nombre));
    b.onclick = () => abre(n.id);
    li.append(b);
    return li;
  }));
}

function pinta(){
  const d = v.vista, f = la();
  for(const id of ['cuDice', 'cuDiceNueva', 'cuDiceMapa']){
    const suyo = (id === 'cuDice' && f) || (id === 'cuDiceNueva' && !f && v.nueva) || (id === 'cuDiceMapa' && !f && !v.nueva);
    $(id).hidden = !suyo || !v.dice;
    $(id).textContent = suyo ? v.dice : '';
  }
  $('cuNota').hidden = !f;
  $('cuLado').hidden = !f;
  $('cuNueva').hidden = !!f || !v.nueva;
  $('cuMapaCaja').hidden = !!f || v.nueva;
  $('cuVerMapa').hidden = !f && !v.nueva;
  if(!d) return;
  if(d.mal && d.mal.length && !v.dice && !f && !v.nueva){
    $('cuDiceMapa').hidden = false;
    $('cuDiceMapa').textContent = 'No se ha podido escribir en ' + d.mal.map(n => '«' + n + '»').join(', ') + '. Si está abierta en otro programa, ciérrala.';
  }
  $('cuDonde').textContent = d.carpeta;
  $('cuDonde').title = d.carpeta;
  pinta_lista();
  const elige = $('cuProyecto'), puesto = elige.value;
  elige.replaceChildren(...['', ...d.proyectos].map(p => { const o = crea('option', '', p || 'Ninguno'); o.value = p; return o; }));
  elige.value = puesto;
  if(f){ pinta_nota(); mapa($('cuCerca'), f.id); }
  else if(!v.nueva){
    $('cuVacio').hidden = !!d.notas.length;
    $('cuMapa').hidden = !d.notas.length;
    if(d.notas.length) mapa($('cuMapa'), null);
    $('cuTope').hidden = d.notas.length <= EN_MAPA;
    $('cuTope').textContent = 'Se dibujan las ' + EN_MAPA + ' más enlazadas de ' + d.notas.length + '.';
  }
}

function arranca(m){
  manos = m;
  $('cuBusca').oninput = () => { v.busca = $('cuBusca').value; if(v.vista) pinta_lista(); };
  $('cuVerMapa').onclick = al_mapa;
  $('cuCarpeta').onclick = () => manda({que:'carpeta', id:v.elegida});
  $('cuOtra').onclick = () => {
    if(v.edita){ v.dice = 'Tienes esta nota a medio escribir: guárdala o cancela.'; pinta(); return; }
    al_mapa(); v.nueva = true; pinta(); $('cuNuevaNombre').focus();
  };
  $('cuNueva').onsubmit = async e => {
    e.preventDefault();
    if(await manda({que:'apunta', clase:$('cuClase').value, nombre:$('cuNuevaNombre').value, texto:$('cuNuevaTexto').value, proyecto:$('cuProyecto').value}))
      $('cuNuevaNombre').value = $('cuNuevaTexto').value = $('cuProyecto').value = '';
  };
  $('cuCancela').onclick = al_mapa;
  $('cuApunta').onsubmit = async e => {
    e.preventDefault();
    const texto = $('cuApunte').value.trim();
    if(texto && la() && await manda({que:'apunta', id:la().id, texto})) $('cuApunte').value = '';
  };
  $('cuEdita').onclick = () => { v.edita = true; v.borra = false; v.dice = ''; $('cuTexto').value = la().libre; pinta(); $('cuTexto').focus(); };
  $('cuDeja').onclick = () => { v.edita = false; v.dice = ''; trae(); };
  $('cuEscribe').onsubmit = e => { e.preventDefault(); return manda({que:'guarda', id:la().id, sello:la().sello, texto:$('cuTexto').value}); };
  $('cuAbre').onclick = () => manda({que:'abre', id:la().id});
  $('cuQuita').onclick = () => { if(!v.borra){ v.borra = true; pinta(); return; } return manda({que:'quita', id:la().id}); };
  if(typeof ResizeObserver === 'function'){
    const mide = new ResizeObserver(() => { if(manos.cual() === 'cuaderno' && v.vista) la() ? mapa($('cuCerca'), la().id) : v.nueva || !v.vista.notas.length || mapa($('cuMapa'), null); });
    mide.observe($('cuMapa')); mide.observe($('cuCerca'));
  }
}
return Object.freeze({arranca, trae});
})();
