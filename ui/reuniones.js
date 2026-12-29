'use strict';
/* El panel de las reuniones: grabar una (o traer su audio), la lista, y la ficha de la elegida con
   su acta, lo que se dijo y lo que se puede hacer con ella.

   No habla con el servidor: el puente le presta las manos. Escenas.js lo llama cuando toca.
     LivReuniones.arranca(manos)   una vez, al abrir
     LivReuniones.trae()           pedir la lista y la ficha
     LivReuniones.pinta(datos)     lo que trae el tablero: la cuenta de su pestana
     LivReuniones.graba(estado)    como va la grabacion (null, si no se graba)
     LivReuniones.dice(texto)      algo que decir junto a los botones de grabar

   Lo que se dijo en una reunion, y el acta que sale de ahi, son palabras de otra gente: entran
   siempre como texto (textContent), nunca como pagina. */
const LivReuniones = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => {
  const e = document.createElement(tag);
  if(clase) e.className = clase;
  if(texto !== undefined) e.textContent = texto;
  return e;
};
const boton = (clase, texto) => { const b = crea('button', clase, texto); b.type = 'button'; return b; };
const cuantas = (n, una, varias) => n + ' ' + (n === 1 ? una : varias);
const sin_tildes = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
const en_llano = (e, si_no) => String((e && e.message) || si_no).replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const reloj = s => {
  const h = Math.floor(s/3600), m = Math.floor(s/60)%60, dos = n => String(n).padStart(2, '0');
  return (h ? h + ':' + dos(m) : m) + ':' + dos(s%60);
};
const RONDA = 2500;                              // cada cuanto se mira como va lo que se esta trabajando
const TRABAJA = ['cola', 'transcribiendo', 'redactando', 'subiendo'];
const FRASES = 400;                              // frases de lo dicho que se pintan de una vez

const v = {vista:null, elegida:null, vez:null, busca:'', dice:'', forma:false, borra:'', reloj:0, pedido:0, pidiendo:0,
           ronda:0, modo:'acta', dicho:null, dicho_de:0, dicho_busca:'', dicho_pide:0, graba:null, sube:null, avisa:'',
           proyectos:'', mandando:false, llamada:false, guia:false, entera:false,
           arregla:'', suena:null, ritmo:1};
const RITMOS = [1, 1.25, 1.5, 2];
let manos = null;

/* ---------- pedir y mandar ---------- */
const la = () => (v.vista && v.vista.ficha) || null;
function toma(d){
  if(!d || !Array.isArray(d.reuniones)) return;
  const antes = la(), f = d.ficha || null;
  // Si LIV acaba de mirar o tocar una, se ensena esa entera.
  if(f && v.vez !== null && d.vez !== v.vez && !v.mandando) v.entera = true;
  v.vista = d;
  v.vez = d.vez;
  if(!f || !antes || antes.id !== f.id){         // otra reunion a la vista: lo que se hacia con la anterior se deja
    v.guia = false; v.arregla = '';
    calla();
    v.borra = ''; v.forma = false; v.modo = 'acta'; v.dicho = null; v.dicho_busca = '';
    $('jDichoBusca').value = '';
  }else if(antes.estado !== f.estado) v.dicho = null;
  v.elegida = f ? f.id : null;
  pinta_todo();
  // Mientras se trabaja en alguna, se mira como va; al acabar, se deja de mirar.
  clearTimeout(v.ronda);
  v.ronda = 0;
  if(d.reuniones.some(r => TRABAJA.includes(r.estado)) || (d.grabando && !v.graba)) v.ronda = setTimeout(() => {
    v.ronda = 0;
    if(manos.cual() === 'reuniones') trae();
  }, RONDA);
}
async function trae(){
  const pedido = ++v.pedido;
  let d;
  v.pidiendo++;
  try{ d = await manos.escena({cual:'reuniones', n:v.elegida || undefined, visto:v.vez === null ? undefined : v.vez}); }
  catch(e){ return; }                            // sin respuesta se queda lo que habia
  finally{ v.pidiendo--; }
  if(pedido === v.pedido) toma(d);
}
async function manda(cuerpo){
  const pedido = ++v.pedido;                     // lo pedido antes de este clic ya no vale
  v.dice = ''; v.borra = ''; v.mandando = true;
  try{
    const d = await manos.reunion(cuerpo);
    if(d && d.chocan) v.dice = 'Queda ' + (d.chocan === 1 ? 'un punto' : d.chocan + ' puntos') + ' por decidir: su tarea la cambiaste tú o ya la tenías. Di en cada uno qué vale.';
    if(pedido === v.pedido) toma(d); else trae();
    manos.refresca();
    return d;
  }catch(e){
    v.dice = en_llano(e, 'No se ha podido.');
    pinta_ficha();
    if(/\[ACUERDO_/.test(String(e && e.message))) trae();       // lo que se veia ya no es lo que hay
    return null;
  }finally{ v.mandando = false; }
}
function elige(n){
  const ya = la() && la().id === n;
  v.elegida = n; v.dice = ''; v.guia = false; v.entera = true; v.arregla = '';
  pinta_lista();
  if(ya) pinta_ficha(); else trae();
}
// Lo que no se puede deshacer pide dos clics seguidos.
function dos_clics(llave, hacer){
  clearTimeout(v.reloj);
  if(v.borra !== llave){
    v.borra = llave;
    v.reloj = setTimeout(() => { v.borra = ''; pinta_todo(); }, 4000);
    pinta_todo();
    return;
  }
  v.borra = '';
  hacer();
}

/* ---------- grabar, o traer un audio ---------- */
function dice(texto){ v.avisa = texto || ''; pinta_graba(); }
// En persona (el microfono) o una videollamada (tambien lo que suena en el PC). Lo que hay que hacer en cada
// una se explica al lado, paso a paso: el navegador pide elegir una pantalla para dejar oir a los demas, y sin
// saberlo parece que se graba la imagen.
const PASOS = {
  sala:[['Pulsa «Iniciar grabación»', 'Deja el PC cerca de quienes hablan. Mientras grabo no escucho órdenes ni hablo.'],
        ['Al acabar, pulsa «Terminar y levantar el acta»', 'La paso a texto y escribo el acta. Puedes seguir con otra cosa: te aviso.'],
        ['Lee el acta aquí', 'Y si tienes una grabación del móvil, con «Importar audio…» hago lo mismo.']],
  llamada:[['Entra en la llamada y pulsa «Iniciar grabación»', 'Sirve con Teams, Meet, Zoom o WhatsApp: grabo lo que suena en el PC.'],
           ['Edge te preguntará qué compartir', 'Elige «Pantalla completa», marca «Compartir también el audio del sistema» y acepta. Edge lo pide para dejarme oír a los demás; la imagen no la miro ni la guardo.'],
           ['Al acabar, pulsa «Terminar y levantar el acta»', 'La paso a texto y escribo el acta. Te aviso cuando esté.']]};
function pinta_guia(){
  const pasos = v.llamada ? PASOS.llamada : PASOS.sala;
  $('jSala').setAttribute('aria-checked', String(!v.llamada));
  $('jLlamada').setAttribute('aria-checked', String(!!v.llamada));
  $('jGuiaTitulo').textContent = v.llamada ? 'Cómo se graba una videollamada' : 'Cómo se graba una reunión en persona';
  $('jGuiaPasos').replaceChildren(...pasos.map(([que, como]) => {
    const li = crea('li', ''), datos = crea('div', '');
    datos.append(crea('b', '', que), crea('span', '', como));
    li.append(datos);
    return li;
  }));
}
function tipo(llamada){ v.llamada = llamada; pinta_guia(); }
// Los pasos, en el sitio del acta: se ven al elegir como es la reunion, y se van al abrir una.
function ensena(llamada){ v.guia = true; v.entera = false; tipo(llamada); pinta_ficha(); }
async function empieza(){
  dice('');
  const o = {titulo:String($('jTitulo').value || '').trim(), proyecto:Number($('jProyecto').value) || 0, pc:!!v.llamada};
  $('jEmpieza').disabled = true;
  try{
    const d = await manos.graba(o);
    $('jTitulo').value = ''; $('jProyecto').value = '0'; tipo(false);      // eran de esta, no de la siguiente
    if(d) toma(d);
  }catch(e){ dice(en_llano(e, 'No he podido empezar a grabar.')); }
  $('jEmpieza').disabled = false;
}
async function sube(archivo){
  if(!archivo || v.sube) return;
  v.sube = {nombre:archivo.name || 'audio', va:0};
  dice('');
  try{
    const d = await manos.traeAudio(archivo, Number($('jProyecto').value) || 0, va => { if(v.sube){ v.sube.va = va; pinta_graba(); } });
    v.sube = null;
    if(d) toma(d);
  }catch(e){ v.sube = null; dice(en_llano(e, 'No he podido traer ese audio.')); trae(); }
  pinta_graba();
}
function graba(estado){
  const habia = !!v.graba;
  v.graba = estado || null;
  pinta_graba();
  if(habia && !estado && manos && manos.cual() === 'reuniones') trae();
}
function pinta_graba(){
  const g = v.graba;
  $('jGraba').hidden = !!g;
  $('jViva').hidden = !g;
  $('jGrabaDice').textContent = v.avisa;
  $('jGrabaDice').hidden = !v.avisa;
  if(g){
    $('jReloj').textContent = reloj(g.segundos);
    $('jVivaTitulo').textContent = g.titulo;
    $('jNivel').style.setProperty('--w', Math.round(100*(g.nivel || 0)) + '%');
    // Unos trozos en espera son normales; muchos, que este PC no contesta. No se pierden.
    $('jVivaDice').textContent = g.cerrando ? 'Guardando lo último…'
      : g.espera > 3 ? 'LIV tarda en guardar; lo grabado espera aquí y se manda solo.'
      : (g.pc ? 'Grabo tu micrófono y lo que suena en el PC, sin imagen. No cierres el aviso de Edge de «compartiendo pantalla» hasta terminar. '
              : 'Grabo con el micrófono de este PC. ') + 'Mientras tanto no escucho órdenes ni hablo.';
    $('jTermina').disabled = $('jDescarta').disabled = !!g.cerrando;
    $('jDescarta').textContent = v.borra === 'graba' ? '¿Tirar lo grabado?' : 'Descartar';
    return;
  }
  const s = v.sube;
  $('jTrae').disabled = $('jEmpieza').disabled = !!s;
  $('jTrae').textContent = s ? 'Trayendo «' + s.nombre + '» · ' + Math.round(100*s.va) + ' %' : 'Importar audio…';
}
// Los proyectos para elegir, y con que se pasa a texto. Se vuelven a pintar solo si cambian: si no, se
// cerraria la lista que se esta mirando.
function pinta_elecciones(){
  const d = v.vista;
  if(!d) return;
  const firma = JSON.stringify([d.proyectos, d.motores, d.ficha && d.ficha.n_proyecto, d.ficha && d.ficha.proyecto]);
  if(firma === v.proyectos) return;
  v.proyectos = firma;
  const opcion = (valor, texto) => { const o = crea('option', '', texto); o.value = String(valor); return o; };
  const suyos = (d.proyectos || []).map(p => opcion(p.id, p.nombre));
  const antes = $('jProyecto').value;
  $('jProyecto').replaceChildren(opcion(0, 'Sin proyecto'), ...suyos);
  $('jProyecto').value = (d.proyectos || []).some(p => String(p.id) === antes) ? antes : '0';
  const f = d.ficha;
  // Uno cerrado no sale entre los que se ofrecen, pero si la reunion es de el, tiene que verse.
  const falta = f && f.n_proyecto && !(d.proyectos || []).some(p => p.id === f.n_proyecto) ? [opcion(f.n_proyecto, f.proyecto)] : [];
  $('jFProyecto').replaceChildren(opcion(0, 'Sin proyecto'), ...(d.proyectos || []).map(p => opcion(p.id, p.nombre)), ...falta);
  const m = d.motores, pc = opcion('pc', 'Este PC'), nube = opcion('elevenlabs', 'ElevenLabs');
  pc.disabled = !m.pc.listo; nube.disabled = !m.elevenlabs.listo;
  $('jMotor').replaceChildren(...(m.elegido ? [] : [opcion('', 'Elige con qué…')]), pc, nube);
  $('jMotor').value = m.elegido || '';
  $('jMotorFila').hidden = !m.pc.listo && !m.elevenlabs.listo;
  $('jMotorDice').textContent =
    m.elegido === 'pc' ? 'Gratis; el audio no sale del PC.' + (m.pc.donde === 'cpu' ? ' Sin gráfica, despacio.' : '')
    : m.elegido === 'elevenlabs' ? 'Distingue quién habla. El audio sale de tu PC y gasta de tus créditos de ElevenLabs.'
    : m.elevenlabs.listo ? 'El oído de este PC no está instalado (ACTIVAR_AUDIO.cmd). Con ElevenLabs el audio sale de tu PC y gasta créditos.'
    : 'Para pasarla a texto hace falta el oído de este PC: se instala con ACTIVAR_AUDIO.cmd. Grabar, puedes ya.';
}

/* ---------- oir la grabacion ---------- */
// Se trae al darle a oir, y no antes. Las que graba el navegador no dicen cuanto duran: lo dice la reunion.
const largo = () => { const s = v.suena, f = la(); return (s && isFinite(s.audio.duration) && s.audio.duration) || (f && f.segundos) || 0; };
function calla(){
  const s = v.suena;
  v.suena = null;
  if(s){ s.audio.pause(); manos.suelta(s.url); }
}
async function oye(desde){
  const f = la();
  if(!f || !f.audio.aqui) return;
  if(!v.suena || v.suena.n !== f.id){
    if(v.trae === f.id) return;
    v.trae = f.id;
    pinta_oye();
    let url;
    try{ url = await manos.oyeReunion(f.id); }
    catch(e){ v.dice = en_llano(e, 'No he podido traer el audio.'); pinta_ficha(); return; }
    finally{ v.trae = 0; }
    if(!la() || la().id !== f.id){ manos.suelta(url); return; }
    calla();
    const audio = new Audio(url);
    audio.ontimeupdate = audio.onpause = audio.onplay = audio.onended = pinta_oye;
    v.suena = {n:f.id, url, audio};
    audio.playbackRate = v.ritmo;
    if(desde) await new Promise(r => { audio.onloadedmetadata = r; audio.onerror = r; });
  }
  const a = v.suena.audio;
  if(typeof desde === 'number') a.currentTime = desde;
  else if(!a.paused){ a.pause(); return; }
  try{ await a.play(); }catch(e){ v.dice = 'Ese audio no se deja oír aquí. Con «Abrir el audio» suena en el programa de tu PC.'; pinta_ficha(); }
}
function pinta_oye(){
  const f = la(), s = v.suena && f && v.suena.n === f.id ? v.suena.audio : null, va = s ? s.currentTime : 0, total = Math.round(largo());
  $('jOye').hidden = !f || !f.audio.aqui || v.forma;
  $('jToca').className = s && !s.paused ? 'ju-para' : '';
  $('jToca').disabled = !!v.trae;
  $('jToca').title = v.trae ? 'Trayéndolo…' : s && !s.paused ? 'Parar' : 'Oír la grabación';
  $('jPunto').textContent = reloj(Math.floor(va));
  $('jTotal').textContent = total ? reloj(total) : '';
  $('jBarra').max = String(total || 1);
  $('jBarra').value = String(Math.floor(va));
  $('jRitmo').textContent = String(v.ritmo).replace('.', ',') + '×';
}
// El minuto en que se dijo algo: un clic, y se oye desde ahi.
function minuto(s){
  if(typeof s !== 'number' || s < 0) return null;
  const b = boton('ju-minuto', reloj(s)), f = la();
  b.disabled = !f.audio.aqui;
  b.title = b.disabled ? 'El audio ya no está' : 'Oírlo desde aquí';
  b.onclick = () => oye(s);
  return b;
}

/* ---------- las proximas, y la lista ---------- */
function pinta_proximas(){
  const hay = (v.vista && v.vista.proximas) || [];
  $('jProximas').replaceChildren(...(hay.length ? hay.map(c => {
    const li = crea('li', 'ju-cita'), datos = crea('div', 'de');
    li.tabIndex = 0;
    li.title = 'Prepararla para grabar';
    datos.append(crea('b', '', c.titulo), crea('span', 'que', [c.nombre, c.lugar || (c.llamada ? 'Videollamada' : ''), c.dura].filter(Boolean).join(' · ')));
    li.append(crea('em', '', c.cuando), crea('em', 'ju-hora', c.hora), datos);
    // Un clic la deja lista a la derecha: su titulo, su proyecto y como es. No empieza a grabar.
    li.onclick = () => { $('jTitulo').value = c.titulo; $('jProyecto').value = String(c.proyecto || 0); tipo(!!c.llamada); $('jEmpieza').focus(); };
    li.onkeydown = e => { if(e.key === 'Enter') li.onclick(); };
    return li;
  }) : [crea('li', 'vacio', 'No tienes ninguna en la agenda para estos días.')]));
}
const como_va = r => r.estado === 'transcribiendo' && r.avance && r.avance.parte !== null && r.avance.parte !== undefined
  ? r.dicho + ' · ' + Math.round(100*r.avance.parte) + ' %' : r.dicho;
function pinta_lista(){
  const d = v.vista, todas = (d && d.reuniones) || [], palabras = sin_tildes(v.busca).split(' ').filter(Boolean);
  const son = todas.filter(r => palabras.every(p => sin_tildes([r.titulo, r.proyecto, r.cuando].join(' ')).includes(p)));
  $('jCuenta').textContent = palabras.length ? son.length + ' de ' + todas.length : todas.length ? String(todas.length) : '';
  pinta_proximas();
  $('jBusca').hidden = todas.length < 6 && !palabras.length;
  $('jLista').replaceChildren(...(son.length ? son.map(r => {
    const li = crea('li', 'carta' + (r.id === v.elegida ? ' elegida' : '') + (r.fallo ? ' urge' : ''));
    const datos = crea('div', 'de');
    li.tabIndex = 0;
    li.title = [r.titulo, r.proyecto, r.cuando].filter(Boolean).join(' · ');
    datos.append(crea('b', '', r.titulo), crea('span', 'que', [r.cuando, r.dura, r.proyecto].filter(Boolean).join(' · ')));
    li.append(datos, crea('span', 'ju-como' + (r.estado !== 'lista' ? ' junta-va' : r.aprobada ? ' ju-si' : ''), r.estado !== 'lista' ? como_va(r) : r.aprobada ? 'Aprobada' : 'Revisar acta'));
    li.onclick = () => elige(r.id);
    li.onkeydown = e => { if(e.key === 'Enter') elige(r.id); };
    return li;
  }) : [crea('li', 'vacio', !d ? 'Mirando las reuniones…' : palabras.length ? 'Ninguna encaja con «' + v.busca.trim() + '».'
             : 'Aún no hay ninguna: graba la primera aquí al lado.')]));
}

/* ---------- la ficha ---------- */
const parte = (titulo, cuenta) => { const h = crea('h5', '', titulo + ' '); h.append(crea('i', '', cuenta || '')); return h; };
const lista_de = (cosas, clase) => { const ul = crea('ul', clase || ''); ul.append(...cosas); return ul; };
// Lo que ha escrito Claude se puede corregir: un clic lo abre para cambiarlo; Intro lo guarda y Esc lo deja.
function corregible(clase, texto, {campo:cual = 'texto', ...donde}, tag = 'span', falta = ''){
  const llave = donde.parte + (donde.i === undefined ? '' : donde.i) + (cual === 'texto' ? '' : cual);
  if(v.arregla !== llave){
    const e = crea(tag, clase + ' ju-arregla' + (texto ? '' : ' ju-falta'), texto || falta);
    e.tabIndex = 0;
    e.title = 'Clic: corregirlo';
    e.onclick = () => { v.arregla = llave; pinta_ficha(); };
    e.onkeydown = t => { if(t.key === 'Enter') e.onclick(); };
    return e;
  }
  const campo = crea('textarea', 'ju-campo');
  let hecho = false;
  const guarda = () => {
    if(hecho) return;
    hecho = true; v.arregla = '';
    const dicho = String(campo.value || '').trim();
    if(dicho === texto) pinta_ficha(); else manda({corrige:la().id, ...donde, [cual]:dicho});
  };
  campo.value = texto;
  campo.setAttribute('aria-label', falta || 'Corregir. Vacío, se quita del acta.');
  campo.onblur = guarda;
  campo.onkeydown = t => {
    if(t.key === 'Escape'){ t.stopPropagation(); hecho = true; v.arregla = ''; pinta_ficha(); }
    else if(t.key === 'Enter' && !t.shiftKey){ t.preventDefault(); guarda(); }
  };
  setTimeout(() => campo.focus(), 0);
  return campo;
}
// Un punto del acta: que dice, de quien y para cuando, y que ha decidido la persona sobre el. Se aprueba lo que se esta
// viendo: la marca de la version (`sena`) va con el clic, y si el punto ha cambiado, el PC no lo da por bueno.
function fila_punto(p, dicho, detalles, tarea){
  const li = crea('li', 'junta-pende' + (p.como === 'hecha' ? ' hecha' : '')), datos = crea('div', 'de'), debajo = crea('em', 'ju-debajo');
  const decide = (hace, texto, titulo, clase = 'mas') => {
    const b = boton(clase, texto);
    if(titulo) b.title = titulo;
    b.onclick = () => manda({punto:la().id, uid:p.uid, sena:p.sena, hace});
    return b;
  };
  const avisa = (clase, texto, ...botones) => { const e = crea('em', 'ju-aviso ' + clase, texto); e.append(...botones); datos.append(e); };
  debajo.append(...detalles.filter(Boolean));
  datos.append(dicho);
  if(debajo.children.length) datos.append(debajo);
  li.append(datos);
  if(!p.uid) return li;
  if(p.estado !== 'aprobado'){
    if(p.parece) avisa('', 'Aprobaste algo parecido: ' + (p.antes || 'lo mismo, dicho de otra manera') + '. ', decide('distinto', 'No es el mismo', 'Este es otro punto; el de antes queda aparte, para que decidas', 'ca-liso'));
    else if(p.antes) avisa('', 'Lo que aprobaste decía: ' + p.antes);
    for(const c of p.choca || []) avisa('ojo', c.que + (p.ajena ? ': la tarea que ya tenías dice «' : ': en tu tarea pusiste «') + c.tuya + '»; el acta dice «' + c.acta + '»');
    if((p.choca || []).length){
      avisa('ojo', '', decide('acta', 'Vale el acta', 'Aprobar, y poner en tu tarea lo que dice el acta', 'ca-liso'), decide('tarea', 'Vale mi tarea', 'Aprobar, y dejar tu tarea como la pusiste', 'ca-liso'));
      return li;
    }
    if(p.hara === 'cambia') avisa('', 'Al aprobarlo cambia también su tarea.');
    else if(p.como === 'hecha') avisa('', 'Su tarea ya está hecha: no se toca.');
    li.append(decide('aprueba', 'Aprobar', p.hara === 'nueva' ? 'Pasa a tus tareas' + (la().proyecto ? ', en ' + la().proyecto : '') : 'Lo das por bueno', 'mas ju-dale'));
    return li;
  }
  const como = {va:'En tus tareas', antes:'En tus tareas', hecha:'Tarea hecha'}[p.como];
  if(p.como === 'fuera') avisa('', 'Su tarea ya no está. ', decide('otra', 'Apuntarla otra vez', 'Vuelve a tus tareas', 'ca-liso'));
  li.append(decide('revisa', tarea && como || 'Aprobado', 'Aprobado. Un clic lo deja otra vez por revisar; su tarea no se toca', 'mas ju-vale'));
  return li;
}
// Algo aprobado que ya no esta en el acta. No se borra ni se deshace nada solo: se dice, y decide la persona.
function suelto(p){
  const li = crea('li', 'junta-pende ju-suelto'), datos = crea('div', 'de'), hace = crea('em', 'ju-debajo');
  const b = (que, texto, titulo) => { const x = boton('ca-liso', texto); x.title = titulo; x.onclick = () => manda({punto:la().id, uid:p.uid, hace:que}); hace.append(x); };
  datos.append(crea('span', '', p.que), crea('em', 'ju-aviso', (p.motivo === 'rehecha' ? 'Lo habías aprobado y el acta nueva no lo trae.' : 'Lo quitaste del acta.')
    + ({va:' Su tarea sigue en tu lista.', tuya:' Su tarea la cambiaste tú: se queda.', ajena:' Su tarea ya la tenías antes: se queda.', hecha:' Su tarea ya está hecha: se queda.'}[p.como] || '')));
  if(p.motivo === 'rehecha') b('vuelve', 'Volver a ponerlo', 'Vuelve al acta como lo aprobaste');
  if(p.como === 'va') b('quita_tarea', 'Quitar su tarea', 'Se borra de tus tareas');
  b('deja', p.como === 'va' ? 'Dejar la tarea' : p.como ? 'Entendido' : 'Dejarlo fuera', 'No cambia nada más');
  datos.append(hace);
  li.append(datos);
  return li;
}
function pinta_acta(a){
  if(v.arregla && $('jActaUno').children.length && v.arreglando === v.arregla) return;      // lo que se esta escribiendo no se pisa
  v.arreglando = v.arregla;
  const uno = [], otro = [], gente = la().gente || a.asistentes.map(nombre => ({nombre, n:0})), minutos = a.minutos || [];
  if(a.resumen) uno.push(parte('Resumen'), corregible('junta-resumen', a.resumen, {parte:'resumen'}, 'p'));
  if(a.asistentes.length){
    const p = crea('p', 'junta-resumen');
    gente.forEach((g, i) => {
      if(i) p.append(crea('span', '', ', '));
      if(!g.n){ p.append(crea('span', '', g.nombre)); return; }
      const b = boton('ca-liso', g.nombre);
      b.title = 'Ver su ficha';
      b.onclick = () => manos.persona(g.n);
      p.append(b);
    });
    uno.push(parte('Asistentes'), p);
  }
  if(a.temas.length) uno.push(parte('Temas', String(a.temas.length)), lista_de(a.temas.map(t => {
    const li = crea('li', 'junta-punto');
    li.append(crea('b', '', t.tema), crea('span', '', t.dicho));
    return li;
  })));
  const puntos = a.puntos || {}, cuenta = son => {
    const listos = son.filter(p => p.estado === 'aprobado').length;
    return son.length ? listos && listos < son.length ? listos + ' de ' + son.length + ' aprobados' : String(son.length) : '';
  };
  const suyos = (clase, n) => puntos[clase] || Array.from({length:n}, () => ({}));
  const acuerdos = suyos('acuerdos', a.acuerdos.length), pendientes = suyos('pendientes', a.pendientes.length);
  if((a.sueltos || []).length) otro.push(parte('Por decidir', String(a.sueltos.length)), lista_de(a.sueltos.map(suelto)));
  otro.push(parte('Acuerdos', cuenta(acuerdos)),
    lista_de(a.acuerdos.length ? a.acuerdos.map((x, i) => fila_punto(acuerdos[i], corregible('', x, {parte:'acuerdos', i, uid:acuerdos[i].uid}), [minuto(minutos[i])]))
      : [crea('li', 'vacio', 'No quedó nada acordado.')]));
  otro.push(parte('Pendientes', cuenta(pendientes)),
    lista_de(a.pendientes.length ? a.pendientes.map((p, i) => {
      const uid = pendientes[i].uid, cuando = crea('input', 'ju-cuando' + (p.cuando ? '' : ' ju-falta'));
      cuando.type = 'date'; cuando.value = p.cuando || '';
      cuando.setAttribute('aria-label', 'Para cuándo: ' + p.que);
      cuando.title = p.cuando ? 'Para cuándo' : 'Definir fecha';
      cuando.onchange = () => manda({corrige:la().id, parte:'pendientes', i, uid, cuando:cuando.value});
      const quien = corregible('ju-quien', p.quien, {parte:'pendientes', i, uid, campo:'quien'}, 'span', 'Quién lo hace');
      return fila_punto(pendientes[i], corregible('', p.que, {parte:'pendientes', i, uid}), [quien, cuando, minuto(p.minuto)], true);
    }) : [crea('li', 'vacio', 'Nadie quedó en hacer nada.')]));
  if(a.no_guarda) otro.push(crea('p', 'callado cae', a.no_guarda));
  if(a.dudas.length) otro.push(parte('Por confirmar'), lista_de(a.dudas.map(x => crea('li', 'junta-punto duda', x))));
  $('jActaUno').replaceChildren(...uno);
  $('jActaOtro').replaceChildren(...otro);
}
// Lo dicho, frase a frase con su minuto. Se pide solo al abrirlo.
async function pinta_dicho(f){
  if(v.dicho === null || v.dicho_de !== f.id){
    if(v.dicho_pide === f.id) return;
    v.dicho_pide = f.id;
    $('jDichoLineas').replaceChildren(crea('li', 'vacio', 'Trayendo lo que se dijo…'));
    try{ const d = await manos.reunion({texto:f.id}); v.dicho = String(d.texto || ''); v.dicho_de = f.id; }
    catch(e){ v.dicho = ''; v.dicho_de = f.id; }
    v.dicho_pide = 0;
    if(!la() || la().id !== f.id || v.modo !== 'dicho') return;
  }
  const palabras = sin_tildes(v.dicho_busca).split(' ').filter(Boolean);
  const lineas = v.dicho.split('\n').filter(Boolean), son = lineas.filter(l => palabras.every(p => sin_tildes(l).includes(p)));
  const filas = son.slice(0, FRASES).map(l => {
    const m = /^\[(\d\d):(\d\d):(\d\d)\]\s*(.*)$/.exec(l), li = crea('li', '');
    const suyo = m && minuto(+m[1]*3600 + +m[2]*60 + +m[3]);
    li.append(suyo || crea('em', '', ''), crea('span', '', m ? m[4] : l));
    return li;
  });
  if(son.length > FRASES) filas.push(crea('li', 'vacio', 'y ' + (son.length - FRASES) + ' frases más: busca unas palabras para encontrar las que quieras.'));
  $('jDichoCuenta').textContent = palabras.length ? son.length + ' de ' + lineas.length : cuantas(lineas.length, 'frase', 'frases');
  $('jDichoLineas').replaceChildren(...(filas.length ? filas : [crea('li', 'vacio', lineas.length ? 'No se dijo nada con eso.' : 'No hay nada escrito.')]));
}
function como_va_el_acta(a){
  const son = a && a.puntos ? [...a.puntos.acuerdos, ...a.puntos.pendientes] : [], listos = son.filter(p => p.estado === 'aprobado').length;
  return listos ? listos + ' de ' + son.length + ' aprobados' : 'Acta en revisión';
}
function pinta_ficha(){
  const f = la(), d = v.vista;
  $('jNada').hidden = !!f && !v.guia;
  $('jVista').hidden = !f || v.guia;
  $('juntas').hidden = v.entera && !!f;
  $('juntaEntera').hidden = !v.entera || !f;
  $('jListas').hidden = v.guia;
  $('jComo').textContent = v.guia ? 'Volver a tus reuniones' : 'Cómo funciona';
  $('jComo').hidden = v.entera && !!f;
  pinta_oye();
  if(!f || v.guia) return;
  const trabaja = TRABAJA.includes(f.estado), graba_ = f.estado === 'grabando';
  $('jForma').hidden = !v.forma;
  $('jCabeza').hidden = v.forma;
  $('jNombre').textContent = f.titulo;
  $('jDe').textContent = [f.largo, f.dura, f.proyecto].filter(Boolean).join(' · ');
  $('jEstado').textContent = f.estado !== 'lista' ? f.dicho.charAt(0).toUpperCase() + f.dicho.slice(1) : f.aprobada ? 'Acta aprobada' : como_va_el_acta(f.acta);
  $('jCarpeta').hidden = !f.carpeta;
  $('jEstado').dataset.estado = f.estado === 'lista' ? f.aprobada ? 'activo' : 'pausa' : f.fallo ? 'pausa' : 'cerrado';
  // Lo que ha pasado con ella, si algo no ha ido bien; y lo que acaba de fallar aqui.
  const mal = v.dice || f.aviso || (f.cortada && f.estado !== 'lista' ? 'La grabación se cortó antes de terminarla. Hasta ahí, está guardada.' : '');
  $('jDice').textContent = mal;
  $('jDice').hidden = !mal;
  $('jVa').hidden = !trabaja;
  if(trabaja){
    const a = f.avance, sabe = a && a.parte !== null && a.parte !== undefined;
    $('jVaDice').textContent = f.estado === 'transcribiendo'
        ? 'Pasándola a texto con ' + (d.motores.elegido === 'elevenlabs' ? 'ElevenLabs' : 'el oído de este PC')
          + (sabe ? ' · ' + reloj(a.va) + ' de ' + reloj(a.de) : '') + '. Puedes seguir con otra cosa: te aviso al acabar.'
      : f.estado === 'redactando' ? 'Escribiendo el acta. Te aviso en cuanto esté.'
      : f.estado === 'subiendo' ? 'Trayendo el audio…' : 'Esperando su turno.';
    $('jVaBarra').hidden = !sabe;
    $('jVaBarra').style.setProperty('--w', sabe ? (100*a.parte).toFixed(1) + '%' : '0%');
    $('jPara').hidden = f.estado !== 'transcribiendo' && f.estado !== 'cola';
  }
  const dicho = v.modo === 'dicho' && f.texto;
  $('jModos').hidden = !f.texto;
  $('jVerActa').setAttribute('aria-pressed', String(!dicho));
  $('jVerDicho').setAttribute('aria-pressed', String(!!dicho));
  $('jActa').hidden = dicho || !f.acta;
  $('jDicho').hidden = !dicho;
  if(f.acta) pinta_acta(f.acta);
  if(dicho) pinta_dicho(f);
  // Lo que falta para tener el acta, en grande si no la hay.
  const sin = !f.acta && !trabaja && !dicho;
  $('jSin').hidden = !sin;
  if(sin) $('jSin').textContent = graba_ ? 'Se está grabando. Al terminar la paso a texto, y aquí sale el acta.'
    : f.texto ? (d.claude ? 'Ya está pasada a texto. Falta el acta.' : 'Ya está pasada a texto. Para el acta hace falta la clave de Claude: Ajustes, «Clave de Claude».')
    : !f.audio.hay ? 'El audio de esta reunión ya no está.'
    : d.motores.elegido ? 'Aún no está pasada a texto.' : 'Está grabada. Cuando haya con qué pasarla a texto, te levanto el acta.';
  // Los botones: el que toca ahora, lleno.
  const nuevas = f.acta && f.acta.puntos ? f.acta.puntos.pendientes.filter(p => p.hara === 'nueva').length : 0;
  const b = [];
  const pon = (texto, hace, lleno, titulo) => { const x = boton(lleno ? 'lleno' : '', texto); x.onclick = hace; if(titulo) x.title = titulo; b.push(x); };
  if(!trabaja && !graba_){
    if(!f.texto && f.audio.hay && d.motores.elegido) pon('Pasar a texto y levantar el acta', () => manda({transcribe:f.id}), true);
    if(f.texto && !f.acta && d.claude) pon('Levantar el acta', () => manda({redacta:f.id}), true);
    if(f.acta){
      if(!f.aprobada && f.acta.puntos) pon('Aprobar acta' + (nuevas ? ' y apuntar ' + cuantas(nuevas, 'tarea', 'tareas') : ''), () => manda({aprueba:f.id, sena:f.acta.sena}), true,
                     'Aprueba de una vez todo lo que queda por revisar' + (nuevas ? '; los pendientes pasan a tus tareas' + (f.proyecto ? ', en ' + f.proyecto : '') : '') + '. Lo que luego corrijas vuelve a estar por revisar');
      pon('Guardar en Word', () => manda({word:f.id}), f.aprobada, f.aprobada ? 'En Documentos, LIV' : 'En Documentos, LIV. Pondrá que es un borrador, sin aprobar');
      if(d.correo) pon('Preparar correo', () => manos.actaCorreo(f.id, f.titulo).catch(e => { v.dice = en_llano(e, 'No se ha podido.'); pinta_ficha(); }), false, 'Deja el Word puesto para adjuntar; tú dices a quién');
      if(f.n_proyecto && f.por_anotar) pon('A la bitácora', () => manda({bitacora:f.id}), false, 'Los acuerdos aprobados, en la bitácora de ' + f.proyecto);
      pon('Que me lo cuente LIV', () => manos.di('¿Qué quedamos en la reunión n.º ' + f.id + '?'));
    }
  }
  $('jHacer').replaceChildren(...b);
  const m = [];
  const mas = (texto, hace) => { const x = boton('mas', texto); x.onclick = hace; m.push(x); };
  if(!graba_){
    mas('Cambiar título o proyecto', () => { v.forma = true; $('jFTitulo').value = f.titulo; $('jFProyecto').value = String(f.n_proyecto || 0); pinta_ficha(); $('jFTitulo').focus(); });
    if(f.audio.hay) mas('Abrir el audio', () => manda({oye:f.id}));
    if(!trabaja && f.acta && d.claude) mas(v.borra === 'acta' ? '¿Rehacer el acta? Lo aprobado se compara con la nueva' : 'Rehacer el acta', () => dos_clics('acta', () => manda({redacta:f.id})));
    if(!trabaja && f.texto && f.audio.hay && d.motores.elegido) mas(v.borra === 'texto' ? '¿Volver a pasarla a texto?' : 'Volver a pasar a texto', () => dos_clics('texto', () => manda({transcribe:f.id})));
    if(!trabaja && f.texto && f.audio.hay && !f.audio.fuera) mas(v.borra === 'audio' ? '¿Borrar el audio?' : 'Borrar el audio' + (f.audio.pesa ? ' · ' + f.audio.pesa : ''), () => dos_clics('audio', () => manda({quita_audio:f.id})));
    mas(v.borra === 'todo' ? '¿Borrar la reunión entera?' : 'Borrar la reunión', () => dos_clics('todo', () => manda({quita:f.id})));
  }
  $('jMas').replaceChildren(...m);
  $('jPie').textContent = $('jPie').title = [f.motor && f.texto ? 'Pasada a texto con ' + f.motor : '', f.word ? 'Word: ' + f.word : '', f.bitacora ? 'apuntada en la bitácora' : '',
    f.gasto.creditos ? cuantas(f.gasto.creditos, 'crédito', 'créditos') + ' de ElevenLabs' : '',
    f.gasto.usd ? 'el acta ha costado ' + (f.gasto.usd < .01 ? 'menos de 0,01' : f.gasto.usd.toFixed(2).replace('.', ',')) + ' $' : ''].filter(Boolean).join(' · ');
}
function pinta_todo(){ pinta_elecciones(); pinta_graba(); pinta_lista(); pinta_ficha(); }

/* ---------- lo que trae el tablero, y arrancar ---------- */
function pinta(d){
  const r = d && d.reuniones, c = $('cReuniones');
  const texto = !r ? '' : r.grabando ? '●' : r.en_ello ? '…' : '';
  c.textContent = texto;
  c.hidden = !texto;
}
function arranca(m){
  if(manos) return;
  manos = m;
  $('jEmpieza').onclick = empieza;
  $('jSala').onclick = () => ensena(false);
  $('jLlamada').onclick = () => ensena(true);
  $('jComo').onclick = () => { if(v.guia){ v.guia = false; pinta_ficha(); } else ensena(v.llamada); };
  $('jVuelve').onclick = () => { v.entera = false; v.forma = false; v.arregla = ''; if(v.suena) v.suena.audio.pause(); pinta_ficha(); };
  $('jCarpeta').onclick = () => { const f = la(); if(f) manos.proyectoAbre(f.n_proyecto).catch(e => { v.dice = en_llano(e, 'No he podido abrirla.'); pinta_ficha(); }); };
  $('jToca').onclick = () => oye();
  $('jBarra').oninput = () => oye(Number($('jBarra').value) || 0);
  $('jRitmo').onclick = () => { v.ritmo = RITMOS[(RITMOS.indexOf(v.ritmo) + 1) % RITMOS.length]; if(v.suena) v.suena.audio.playbackRate = v.ritmo; pinta_oye(); };
  pinta_guia();
  $('jTrae').onclick = () => $('jArchivo').click();
  $('jArchivo').onchange = () => { const a = ($('jArchivo').files || [])[0]; sube(a); $('jArchivo').value = ''; };
  $('jTermina').onclick = () => manos.grabaTermina();
  $('jDescarta').onclick = () => dos_clics('graba', async () => { try{ await manos.grabaDescarta(); }catch(e){ dice(en_llano(e, 'No se ha podido.')); } trae(); });
  $('jMotor').onchange = () => { if($('jMotor').value) manda({motor:$('jMotor').value, elige:v.elegida || undefined}); };
  $('jBuscaTexto').oninput = () => { v.busca = String($('jBuscaTexto').value || ''); pinta_lista(); };
  $('jDichoBusca').oninput = () => { v.dicho_busca = String($('jDichoBusca').value || ''); const f = la(); if(f) pinta_dicho(f); };
  $('jVerActa').onclick = () => { v.modo = 'acta'; pinta_ficha(); };
  $('jVerDicho').onclick = () => { v.modo = 'dicho'; pinta_ficha(); };
  $('jPara').onclick = () => { const f = la(); if(f) manda({para:f.id}); };
  $('jForma').onsubmit = async e => {
    e.preventDefault();
    const f = la();
    if(!f) return;
    const cuerpo = {cambia:f.id, titulo:$('jFTitulo').value}, p = Number($('jFProyecto').value) || 0;
    if(p !== (f.n_proyecto || 0)) cuerpo.proyecto = p;
    if(await manda(cuerpo)){ v.forma = false; pinta_ficha(); }
  };
  $('jFCancela').onclick = () => { v.forma = false; v.dice = ''; pinta_ficha(); };
  pinta_todo();
}

return Object.freeze({arranca, trae, elige, pinta, graba, dice, _:{v, reloj, toma}});
})();
