'use strict';
/* Las tarjetas de LIV, repartidas en los paneles de cada tema (la agenda, los archivos,
   tu PC), y la ficha de lo que ella esta haciendo. Tambien el reloj, el saludo, la onda de
   su voz y las frases a un clic. Que panel se ve lo decide escenas.js.

   No habla con el servidor: el puente le trae los datos y le presta las manos.
     LivTablero.arranca({abre, tecla, ventanas, di,
                           encargoPara, encargoVer, rutinaQuita, cita})                   una vez, al abrir
     LivTablero.pinta(datos)        lo que mide el servidor, cada dos segundos
     LivTablero.sentidos(filas)     con que piensa, oye y habla
     LivTablero.orden(texto), .paso(p), .fin(ev), .tiempos(partes)   la orden en curso, paso a paso
     LivTablero.mes({claude, voz})  el gasto del mes
     LivTablero.micro(0..1)         cuanto entra por el microfono
     LivTablero.visible()           si el panel de tu PC esta a la vista (si no, no se mide)

   Lo que no llega no se pinta: una fila sin dato se esconde. */
const LivTablero = (() => {
const $ = id => document.getElementById(id);
const NS = 'http://www.w3.org/2000/svg';
const DE_LA_SEMANA = ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb'];
const crea = (tag, clase, texto) => {
  const e = document.createElement(tag);
  if(clase) e.className = clase;
  if(texto !== undefined) e.textContent = texto;
  return e;
};
const boton = (clase, titulo) => { const b = crea('button', clase); b.type = 'button'; b.title = titulo; return b; };

/* ---------- como se dicen las cosas ---------- */
const dos = n => String(n).padStart(2, '0');
const coma = (n, d = 1) => Number(n).toFixed(d).replace('.', ',');
const gigas = n => n >= 100 ? String(Math.round(n)) : coma(n, 1).replace(/,0$/, '');
const miles = n => String(Math.round(n || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
function tasa(b){                       // bytes por segundo
  if(b >= 1048576) return coma(b/1048576) + ' MB/s';
  return Math.round(Math.max(0, b)/1024) + ' KB/s';
}
const dia = d => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const dias_entre = (a, b) => Math.round((dia(b) - dia(a))/86400000);
function cita(cuando, ahora){           // para cuando es un aviso
  const d = new Date(cuando*1000), dias = dias_entre(new Date(ahora*1000), d);
  const hora = dos(d.getHours()) + ':' + dos(d.getMinutes());
  if(cuando <= ahora) return 'ya';
  return (dias <= 0 ? 'hoy ' : dias === 1 ? 'mañana ' : dos(d.getDate()) + '/' + dos(d.getMonth() + 1) + ' ') + hora;
}
const inicial = (nombre, clase) => clase === 'carpeta' || clase === 'ruta' ? '▤' : clase === 'pagina' ? '◎'
  : (String(nombre).trim()[0] || '·').toUpperCase();
function parte(ve){                     // «abrir · Revit» -> lo que hace, y con que
  const i = String(ve).indexOf(' · ');
  return i < 0 ? [String(ve), ''] : [ve.slice(0, i), ve.slice(i + 3)];
}

let manos = null, datos = null;
const vacio = texto => crea('li', 'vacio', texto);

/* ---------- el equipo, en vivo ---------- */
const MUESTRAS = 40, ANCHO = 150, ALTO = 22;
const ROTULOS = {cpu:'Procesador', mem:'Memoria RAM', grafica:'Gráfica', disco:'Disco', red:'Red'};
const MODELO = {cpu:'pcCpu', grafica:'pcGrafica'};   // su nombre, que pone equipo.js
const FILAS = {};
function prepara_sistema(){
  for(const [clave, rotulo] of Object.entries(ROTULOS)){
    const f = crea('div', 'fila'), s = crea('span'), t = crea('b', '', rotulo), mas = crea('small'), barra = crea('i', 'pc-raya'), g = document.createElementNS(NS, 'svg'), e = crea('em');
    const area = document.createElementNS(NS, 'path'), linea = document.createElementNS(NS, 'path');
    g.setAttribute('viewBox', `0 0 ${ANCHO} ${ALTO}`); g.setAttribute('preserveAspectRatio', 'none');
    area.setAttribute('class', 'area'); linea.setAttribute('class', 'linea');
    if(MODELO[clave]) mas.id = MODELO[clave];
    s.append(t, mas); g.append(area, linea);
    f.append(s, clave === 'mem' || clave === 'disco' ? barra : g, e);
    f.hidden = true;
    $('sistema').append(f);
    FILAS[clave] = {f, t, mas, e, area, linea, barra, serie:[]};
  }
}
function traza(r, valor, tope = 1){     // un punto mas en la grafica de esa fila
  r.serie.push(Math.max(0, valor));
  if(r.serie.length > MUESTRAS) r.serie.shift();
  const techo = typeof tope === 'function' ? tope(r.serie) : tope, n = r.serie.length;
  let d = '', x0 = ANCHO;
  r.serie.forEach((v, i) => {
    const x = ANCHO - (n - 1 - i)*ANCHO/(MUESTRAS - 1), y = ALTO - 2 - Math.min(1, v/techo)*(ALTO - 5);
    if(!i) x0 = x;
    d += (i ? 'L' : 'M') + x.toFixed(1) + ' ' + y.toFixed(1);
  });
  r.linea.setAttribute('d', n > 1 ? d : '');
  r.area.setAttribute('d', n > 1 ? d + ` L${ANCHO} ${ALTO} L${x0.toFixed(1)} ${ALTO} Z` : '');
}
function sistema(s){
  const pon = (clave, hay, texto, titulo, valor, tope) => {
    const r = FILAS[clave];
    r.f.hidden = !hay;
    if(!hay) return;
    r.e.textContent = texto; r.f.title = titulo || '';
    r.barra.style.setProperty('--w', (100*Math.min(1, Math.max(0, valor || 0))).toFixed(1) + '%');
    traza(r, valor, tope);
  };
  const m = s.mem, g = s.grafica, d = s.disco, red = s.red;
  pon('cpu', typeof s.cpu === 'number', Math.round(s.cpu) + ' %', '', s.cpu/100);
  const llena = m && m.total ? m.usada/m.total : 0;
  pon('mem', !!m, Math.round(100*llena) + ' %', '', llena);
  if(m) FILAS.mem.mas.textContent = gigas(m.usada) + ' de ' + gigas(m.total) + ' GB';
  FILAS.mem.f.classList.toggle('pc-alta', llena >= LivEquipo.LLENA);
  LivEquipo.sistema(s);
  if(g){
    const memoria = gigas(g.usada) + ' de ' + gigas(g.total) + ' GB';
    const uso = typeof g.uso === 'number', grados = typeof g.grados === 'number' ? g.grados + ' °C' : '';
    pon('grafica', true, uso ? g.uso + ' %' + (grados ? ' · ' + grados : '') : memoria,
        'Memoria de la gráfica: ' + memoria, uso ? g.uso/100 : g.usada/g.total);
  } else pon('grafica', false);
  if(d){ FILAS.disco.t.textContent = 'Disco ' + d.letra; FILAS.disco.mas.textContent = 'de ' + gigas(d.total) + ' GB'; }
  pon('disco', !!d, d && gigas(d.libre) + ' GB libres', d ? 'De ' + gigas(d.total) + ' GB' : '', d && d.total ? 1 - d.libre/d.total : 0);
  pon('red', !!red, red && '↓ ' + tasa(red.baja), red ? 'Sube: ' + tasa(red.sube) : '', red ? red.baja : 0,
      serie => Math.max(102400, ...serie));
}

/* Una lista solo se vuelve a pintar si ha cambiado: asi no parpadea ni pierde el foco. */
const pintado = {};
function cambia(nombre, firma){
  const s = JSON.stringify(firma);
  if(pintado[nombre] === s) return false;
  pintado[nombre] = s;
  return true;
}

/* ---------- pendientes ---------- */
function pendientes(lista, ahora){
  if(!cambia('pendientes', [lista, Math.floor(ahora/30)])) return;
  $('nPendientes').textContent = lista.length ? String(lista.length) : '';
  $('pPendientes').hidden = !lista.length;          // sin avisos no ocupa sitio: la agenda dice como poner uno
  $('pendientes').replaceChildren(...(lista.length ? lista.map(a => {
    const li = crea('li'), pronto = a.cuando - ahora < 3600;
    li.title = a.dicho || '';
    li.append(crea('span', pronto ? 'ya' : 'p', pronto ? '●' : '○'), crea('span', 'que', a.texto), crea('em', '', cita(a.cuando, ahora)));
    return li;
  }) : [vacio('Nada pendiente. Dime «recuérdame…» y lo apunto aquí.')]));
}

/* ---------- agenda ---------- */
function cuando_cita(c, ahora){         // «hoy 10:00», «mañana 10:00», «jue 31 10:00», «14/01 10:00»
  const [a, m, d] = String(c.dia).split('-').map(Number);
  const dias = dias_entre(new Date(ahora*1000), new Date(a, m - 1, d));
  const dia_ = dias <= 0 ? 'hoy' : dias === 1 ? 'mañana' : dias < 7 ? DE_LA_SEMANA[new Date(a, m - 1, d).getDay()] + ' ' + d : dos(d) + '/' + dos(m);
  return c.hora ? dia_ + ' ' + c.hora : dia_;
}
function agenda(lista, ahora){
  if(!cambia('agenda', [lista, Math.floor(ahora/30)])) return;
  $('nAgenda').textContent = lista.length ? 'lo próximo' : '';
  $('agenda').replaceChildren(...(lista.length ? lista.map(c => {
    // Lo que ya ha empezado o empieza en menos de una hora va encendido.
    const li = crea('li'), ya = c.cuando <= ahora, cerca = ya || (c.hora && c.cuando - ahora < 3600);
    li.title = c.dicho + ' · clic: abrirla en tu programa de calendario';
    li.tabIndex = 0;
    li.append(crea('span', cerca ? 'ya' : 'p', cerca ? '●' : '○'), crea('span', 'que', c.titulo),
              crea('em', '', ya && c.hora ? 'ahora' : cuando_cita(c, ahora)));
    li.onclick = () => manos.cita(c.n);
    li.onkeydown = e => { if(e.key === 'Enter') li.onclick(); };
    return li;
  }) : [vacio('Nada apuntado. Dime «apúntame una reunión el jueves a las 10» o «recuérdame en 20 minutos…» y lo verás aquí.')]));
}

/* ---------- accesos rapidos ---------- */
function accesos(lista){
  if(!cambia('accesos', lista)) return;
  $('accesos').replaceChildren(...lista.map((a, n) => {
    const b = boton('tesela', 'Abrir ' + a.nombre);
    b.append(a.clase === 'programa' ? LivEquipo.logo(a.nombre) : crea('b', '', inicial(a.nombre, a.clase)), crea('span', '', a.nombre));
    b.onclick = () => manos.abre('acceso', n, a.nombre);
    return b;
  }));
}

/* ---------- las ventanas abiertas ---------- */
const UNAS = 4;                         // programas a la vista; los demas, con un clic
let desplegado = '', todasFuera = false;
function ventanas(v, otra){
  $('pVentanas').hidden = !v;
  if(!v || (!cambia('ventanas', v) && !otra)) return;
  const caja = $('ventanas'), cambio = $('verVentanas'), hay = v.programas || [], todas = $('todasVentanas');
  cambio.textContent = v.ver ? 'no mirarlas' : 'mostrarlas';
  cambio.onclick = () => manos.ventanas(!v.ver);
  todas.hidden = true;
  if(!v.ver){
    $('nVentanas').textContent = 'oculto';
    caja.replaceChildren(crea('li', 'vacio', 'No estoy mirando tus ventanas.'));
    return;
  }
  $('nVentanas').textContent = v.cuantas ? String(v.cuantas) : '';
  if(!hay.length){ caja.replaceChildren(vacio('No hay ninguna ventana abierta.')); return; }
  // Por programa. Con una sola ventana, el clic va a ella; con varias, las ensena para elegir.
  const filas = hay.map((p, n) => {
    const li = crea('li', 'pc-prog' + (n ? '' : ' pc-delante')), de = crea('div', 'de'), varias = p.ventanas.length > 1;
    li.tabIndex = 0;
    li.title = varias ? p.nombre : 'Traerla delante: ' + p.ventanas[0].titulo;
    de.append(crea('b', '', p.nombre), crea('span', 'que', varias ? p.ventanas.length + ' ventanas' : p.ventanas[0].titulo));
    li.append(LivEquipo.logo(p.nombre), de);
    if(varias) li.setAttribute('aria-expanded', String(desplegado === p.nombre));
    li.onclick = () => { if(!varias) return manos.ventana(p.ventanas[0].asa); desplegado = desplegado === p.nombre ? '' : p.nombre; ventanas(v, true); };
    li.onkeydown = e => { if(e.key === 'Enter') li.onclick(); };
    if(!varias || desplegado !== p.nombre) return [li];
    return [li, ...p.ventanas.map(x => { const s = crea('li', 'pc-suya'), b = boton('ca-liso', 'Traerla delante'); b.textContent = x.titulo; b.onclick = () => manos.ventana(x.asa); s.append(b); return s; })];
  });
  todas.hidden = hay.length <= UNAS;
  todas.textContent = todasFuera ? 'Ver menos' : 'Ver los ' + hay.length + ' programas';
  todas.onclick = () => { todasFuera = !todasFuera; ventanas(v, true); };
  caja.replaceChildren(...(todasFuera ? filas : filas.slice(0, UNAS)).flat());
}

function pinta(d){
  if(!d || !manos) return;
  datos = d;
  const ahora = Date.now()/1000;
  // Sin el panel de tu PC a la vista el servidor no lo mide: lo que hubiera se queda como estaba.
  if(!d.ligero){ sistema(d.sistema || {}); ventanas(d.ventanas || null); }
  agenda(d.agenda || [], ahora);
  pendientes(d.pendientes || [], ahora);
  accesos(d.accesos || []);
  LivCielo.pinta(d.tiempo || null);
  encargos(d.encargos || []);
  rutinas(d.rutinas || []);
  tareas(d.tareas || null);
}

/* ---------- las tareas ----------
   Lo que tiene por hacer. Cada una se marca hecha con un clic en su casilla (y se deshace
   con otro), se borra con su boton y, con un clic en lo que dice, se abre en la ficha de
   arriba (tareas.js) para cambiarla: nada de eso pasa por Claude. Se pinta como texto. */
function tarea(t){
  const vencida = !t.hecha && typeof t.dias === 'number' && t.dias < 0;
  const li = crea('li', 'tarea' + (t.hecha ? ' hecha' : '') + (vencida ? ' vencida' : ''));
  const marca = boton('marca', t.hecha ? 'Volver a dejarla pendiente' : 'Marcar como hecha');
  marca.setAttribute('aria-label', (t.hecha ? 'Volver a dejar pendiente «' : 'Marcar como hecha «') + t.texto + '»');
  marca.setAttribute('aria-pressed', String(!!t.hecha));
  marca.onclick = () => manos.tarea({n:t.n, hecha:!t.hecha});
  const quita = boton('quita', 'Borrar «' + t.texto + '»');
  quita.textContent = '×';
  quita.onclick = () => manos.tarea({n:t.n, quita:true});
  li.title = t.dicho || t.texto;
  const que = crea('span', 'que', t.texto);
  if(!t.hecha){
    que.tabIndex = 0;
    que.title = 'Clic: cambiarla';
    que.setAttribute('role', 'button');
    que.onclick = () => manos.editaTarea(t);
    que.onkeydown = e => { if(e.key === 'Enter') que.onclick(); };
  }
  li.append(marca, que, quita);
  li.opciones = () => [...(t.hecha ? [] : [['Cambiarla', que.onclick]]), [t.hecha ? 'Volver a dejarla pendiente' : 'Marcar como hecha', marca.onclick], ['Borrarla', quita.onclick]];
  if(t.nota && !t.hecha) li.append(crea('span', 'tarea-nota', t.nota));
  // Debajo, lo que hay que saber de ella: su prioridad, para cuando es (lo dice el servidor: «hoy 10:00»,
  // «mar 29»), cuando la recuerda LIV, cada cuanto se repite y de que proyecto es.
  const datos = crea('span', 'datos');
  if(t.prioridad && !t.hecha) datos.append(crea('b', 'nivel ' + (t.prioridad === 'alta' ? 'alta' : 'baja'), t.prioridad === 'alta' ? 'Alta' : 'Baja'));
  if(t.plazo && !t.hecha) datos.append(crea('em', '', t.plazo));
  if(t.salta) datos.append(crea('span', 'salta', 'aviso ' + t.salta));
  if(t.cada) datos.append(crea('span', 'salta', t.cada));
  if(t.personal) datos.append(crea('b', 'nivel suya', 'Personal'));
  if(t.proyecto && !t.titulo) datos.append(crea('i', 'proy', t.proyecto));
  if(datos.children.length) li.append(datos);
  return li;
}
let ver_tareas = '';                          // todas, las del trabajo o las suyas
const toca = t => !ver_tareas || (ver_tareas === 'personal') === !!t.personal;
function tareas(v){
  v = v || {pendientes:[], hechas:[], total:0, vencidas:0, hoy:0, hechas_hoy:0};
  LivTareas.obras(v.obras, v.titulos);
  if(!cambia('tareas', [v, ver_tareas])) return;
  $('nTareas').textContent = [v.total ? v.total + (v.total === 1 ? ' pendiente' : ' pendientes') : '',
                              v.vencidas ? v.vencidas + (v.vencidas === 1 ? ' vencida' : ' vencidas') : '',
                              !v.total && v.hechas_hoy ? 'todo hecho' : ''].filter(Boolean).join(' · ');
  // Caben las mas urgentes: el resto se le pregunta.
  const sobran = v.total - v.pendientes.length;
  // Con tareas de las dos clases se puede ver solo una.
  const todas = [...v.pendientes, ...v.hechas], mezcla = todas.some(t => t.personal) && todas.some(t => !t.personal);
  if(!mezcla) ver_tareas = '';
  $('tareaFiltro').hidden = !mezcla;
  for(const b of $('tareaFiltro').children) if(b.dataset && b.dataset.ver !== undefined){
    b.setAttribute('aria-pressed', String(b.dataset.ver === ver_tareas));
    b.onclick = () => { ver_tareas = b.dataset.ver; tareas(v); };
  }
  const filas = [...v.pendientes.filter(toca).map(tarea),
                 ...(sobran > 0 ? [vacio('y ' + sobran + ' más · pregúntame «¿qué tengo pendiente?»')] : []),
                 ...v.hechas.filter(toca).map(tarea)];
  $('tareas').replaceChildren(...(filas.length ? filas
    : [vacio('Nada pendiente. Escríbela arriba, o dime «apúntame llamar al proveedor para el viernes».')]));
}

/* ---------- lo que hace sola ----------
   Las rutinas (a una hora, los dias que toque) y las carpetas que vigila. El panel
   solo existe si hay alguna; cada una se quita con su boton. */
function rutinas(lista){
  $('pRutinas').hidden = !lista.length;
  if(!cambia('rutinas', lista)) return;
  const horas = lista.filter(r => r.tipo === 'hora').length, carpetas = lista.length - horas;
  $('nRutinas').textContent = [horas ? horas + (horas === 1 ? ' rutina' : ' rutinas') : '',
                               carpetas ? carpetas + (carpetas === 1 ? ' vigilancia' : ' vigilancias') : ''].filter(Boolean).join(' · ');
  // Caben cinco: el resto se le pregunta («¿qué rutinas tengo?»).
  const sobran = lista.length - 5;
  $('rutinas').replaceChildren(...lista.slice(0, 5).map(r => {
    const li = crea('li', 'rutina'), b = boton('quita', 'Quitar «' + r.titulo + '»');
    b.textContent = '×';
    b.onclick = () => manos.rutinaQuita(r.n);
    li.title = (r.tipo === 'hora' ? 'Rutina ' : 'Vigilancia ') + r.n + ' · solo con LIV abierta';
    li.append(crea('span', 'p', r.tipo === 'hora' ? '↻' : '◉'), crea('span', 'que', r.titulo), crea('em', '', r.cuando), b);
    return li;
  }), ...(sobran > 0 ? [vacio('y ' + sobran + ' más · pregúntame «¿qué rutinas tengo?»')] : []));
}

/* ---------- encargos aparte ----------
   Lo que LIV esta haciendo en segundo plano mientras se habla con ella. El panel
   solo existe si hay alguno: en marcha (con por donde va y un boton para pararlo)
   o terminado (con lo que saco, a un clic). */
const COMO = {marcha:'en marcha', hecho:'hecho', medias:'a medias', parado:'parado', tope:'tope de gasto', fallo:'falló', cortado:'se cortó'};
const rato = s => s < 90 ? Math.round(s) + ' s' : Math.round(s/60) + ' min';
function encargos(lista){
  // Los que están en marcha y los dos últimos terminados: el resto ya se dijo.
  lista = lista.filter(e => e.como === 'marcha').concat(lista.filter(e => e.como !== 'marcha').slice(0, 2));
  $('pEncargos').hidden = !lista.length;
  // El tiempo de uno en marcha se repinta cada diez segundos, no cada dos: el boton de parar no baila.
  if(!cambia('encargos', lista.map(e => [e.n, e.como, e.paso, e.pasos, e.como === 'marcha' ? Math.floor(e.segundos/10) : 0]))) return;
  const vivos = lista.filter(e => e.como === 'marcha').length;
  $('nEncargos').textContent = vivos ? vivos + ' en marcha' : 'terminados';
  $('encargos').replaceChildren(...lista.map(e => {
    const li = crea('li', 'encargo ' + e.como), va = crea('div', 'va'), b = boton('mas', '');
    const marca = e.como === 'marcha' ? ['ya', '●'] : e.como === 'hecho' ? ['ok', '✓'] : ['mal', '✕'];
    const cuenta = [COMO[e.como] || e.como, rato(e.segundos)];
    if(e.usd >= 0.005) cuenta.push(coma(e.usd, 2) + ' $');
    li.title = 'Encargo ' + e.n + ' · ' + e.pasos + (e.pasos === 1 ? ' paso' : ' pasos');
    li.append(crea('span', marca[0], marca[1]), crea('span', 'que', e.titulo), crea('em', '', cuenta.join(' · ')));
    if(e.como === 'marcha'){
      b.textContent = 'parar'; b.title = 'Parar este encargo';
      b.onclick = () => manos.encargoPara(e.n);
      va.append(crea('span', '', e.paso || 'empezando'), b);
    } else {
      b.textContent = 'ver'; b.title = 'Ver lo que sacó';
      b.onclick = () => manos.encargoVer({n:e.n, titulo:e.titulo, dice:e.dice});
      va.append(crea('span', '', e.dice), b);
    }
    li.append(va);
    return li;
  }));
}

/* ---------- con que piensa, oye y habla ---------- */
function sentidos(filas){
  const equipo = (filas || []).find(f => f.t === 'equipo');
  $('equipo').textContent = equipo ? equipo.v : '';
  $('pcDetalle').hidden = !equipo;
  LivEquipo.servicios(filas || []);
}

/* ---------- la orden en curso, paso a paso ---------- */
const PASOS = 7, RECOGE = 20000;       // la ficha se recoge sola un rato despues de acabar
let pedido = '', pasos = [], reloj_paso = 0, acabada = '', cuenta = '', recogida = false, reloj_ficha = 0;
function pinta_ahora(){
  const lista = $('ahora');
  // La ficha solo esta mientras hay pasos que ensenar: una charla sin herramientas no la saca.
  $('fichaAhora').hidden = !pasos.length || recogida;
  $('ahoraQue').textContent = !pedido && !pasos.length ? 'última orden'
    : pasos.some(p => p.como === 'espera') ? 'espera tu clic' : acabada || 'en marcha';
  if(!pedido && !pasos.length){ lista.replaceChildren(vacio('Aquí verás, paso a paso, lo que hago con cada orden.')); return; }
  const filas = [];
  if(pedido){ const li = crea('li', 'pide'); li.append(crea('span', 'que', '«' + pedido + '»')); filas.push(li); }
  for(const p of pasos.slice(-PASOS)){
    const li = crea('li', p.sale ? 'sale' : ''), [que, con] = parte(p.ve);
    li.title = p.ve + (p.dice ? ' · ' + p.dice : '');
    li.append(crea('span', p.como === 'ok' ? 'ok' : p.como === 'mal' ? 'mal' : 'ya', p.como === 'ok' ? '✓' : p.como === 'mal' ? '✕' : '◌'),
              crea('b', '', que), crea('span', 'que', con),
              crea('em', '', p.como === 'espera' ? 'espera tu clic' : p.como === 'mal' ? (p.dejado ? 'lo dejaste' : 'falló') : coma(p.tarda) + ' s'));
    filas.push(li);
  }
  if(cuenta) filas.push(crea('li', 'cuenta', cuenta));
  lista.replaceChildren(...filas);
}
function orden(texto){
  pedido = String(texto || '').replace(/\s+/g, ' ').trim().slice(0, 140);
  pasos = []; acabada = ''; cuenta = ''; reloj_paso = performance.now();
  recogida = false; clearTimeout(reloj_ficha);
  pinta_ahora();
}
function paso(p){
  const ahora = performance.now();
  if(!reloj_paso) reloj_paso = ahora;
  if(p.decide !== undefined){              // has pulsado «hazlo» o «déjalo» en lo que esperaba
    const espera = pasos.findLast(x => x.como === 'espera');
    if(espera) Object.assign(espera, {como:p.decide ? 'ok' : 'mal', dejado:!p.decide, decidido:true, tarda:(ahora - espera.desde)/1000});
  } else {
    // Lo que acabas de decidir vuelve a llegar como hecho (o como fallado): es el mismo paso, no otro.
    const previo = p.espera ? null : pasos.findLast(x => x.decidido && x.ve === p.ve);
    if(previo){
      previo.decidido = false;
      if(!previo.dejado) Object.assign(previo, {como:p.ok ? 'ok' : 'mal', dice:p.ok ? '' : p.dice});
    }
    else pasos.push({ve:String(p.ve || ''), como:p.espera ? 'espera' : p.ok ? 'ok' : 'mal', sale:!!p.sale,
                     dice:p.ok ? '' : p.dice, tarda:(ahora - reloj_paso)/1000, desde:ahora});
  }
  acabada = ''; reloj_paso = ahora;
  recogida = false; clearTimeout(reloj_ficha);
  pinta_ahora();
}
function fin(ev){
  if(!pedido && !pasos.length) return;
  acabada = ev && typeof ev.segundos === 'number' ? 'en ' + coma(ev.segundos) + ' s' : 'hecha';
  pinta_ahora();
  // Acabada la orden, la ficha se queda un rato y se recoge. Lo que espera tu clic, no.
  clearTimeout(reloj_ficha);
  reloj_ficha = setTimeout(() => {
    if(pasos.some(p => p.como === 'espera')) return;
    recogida = true; pinta_ahora();
  }, RECOGE);
}

// En que se fue el tiempo de la orden: escucharte, pensar, escribir, hablar.
function tiempos(partes){
  cuenta = (partes || []).join(' · ');
  pinta_ahora();
}

/* ---------- el gasto del mes ---------- */
function mes(c){
  $('mes').textContent = new Date().toLocaleDateString('es-ES', {month:'long'});
  if(typeof c.claude === 'number') $('mesClaude').textContent = coma(c.claude, 2) + ' $';
  if(c.voz === undefined) return;
  const v = c.voz, caja = $('mesVoz');
  caja.hidden = !v;
  if(!v) return;
  $('mesVozDice').textContent = miles(v.usados) + (v.tope ? ' de ' + miles(v.tope) : '') + ' créditos';
  $('mesVozBarra').style.setProperty('--w', (v.tope ? Math.min(100, 100*v.usados/v.tope) : 0).toFixed(1) + '%');
  caja.classList.toggle('cae', v.tope > 0 && v.usados >= v.tope*.9);
}

/* ---------- el microfono ---------- */
let micro_reloj = null;
function micro(nivel){                   // -1: se acaba de cerrar
  const v = Math.max(0, Math.min(1, +nivel || 0));
  $('micro').style.setProperty('--w', (v*100).toFixed(0) + '%');
  $('microDice').textContent = v > .06 ? 'te oigo' : 'abierto';
  clearTimeout(micro_reloj);
  micro_reloj = setTimeout(() => {       // si deja de llegar, es que se ha cerrado
    $('micro').style.setProperty('--w', '0%'); $('microDice').textContent = 'cerrado';
  }, nivel < 0 ? 0 : 900);
}

/* ---------- el reloj, el saludo y la onda ---------- */
function reloj(){
  const d = new Date();
  $('hora').textContent = dos(d.getHours()) + ':' + dos(d.getMinutes());
  $('fecha').textContent = d.toLocaleDateString('es-ES', {weekday:'long', day:'numeric', month:'long'});
  $('hola').textContent = saludo(d.getHours());
}
const saludo = hora => hora < 6 ? 'Buenas noches.' : hora < 13 ? 'Buenos días.' : hora < 21 ? 'Buenas tardes.' : 'Buenas noches.';
const BARRAS = 28;
let barras = [], plana = true, onda_antes = 0;
function onda(ahora){
  requestAnimationFrame(onda);
  if(ahora - onda_antes < 33 || document.hidden) return;
  onda_antes = ahora;
  const nivel = typeof LivCara === 'object' ? LivCara.nivel() : 0, t = ahora/1000;
  if(nivel < .012){
    if(!plana){ for(const b of barras) b.style.height = '3px'; plana = true; }
    return;
  }
  plana = false;
  barras.forEach((b, i) => {
    const x = (i - BARRAS/2)/(BARRAS/2), forma = Math.exp(-x*x*3.2)*Math.abs(Math.sin(i*1.9 + t*7) + .55*Math.sin(i*.7 + t*4));
    b.style.height = (3 + 26*Math.min(1, nivel*1.6)*forma).toFixed(0) + 'px';
  });
}

function arranca(m){
  if(manos) return;
  manos = m;
  prepara_sistema();
  LivTareas.arranca({apunta:m.apunta});
  for(let i = 0; i < BARRAS; i++){ const b = crea('i'); barras.push(b); $('onda').append(b); }
  for(const b of $('sonido').children) if(b.dataset && b.dataset.accion) b.onclick = () => manos.tecla(b.dataset.accion);
  reloj(); setInterval(reloj, 10000);
  pinta_ahora();
  mes({});
  requestAnimationFrame(onda);
}
const visible = () => !document.hidden && $('sistema').offsetParent !== null;

return Object.freeze({arranca, pinta, sentidos, orden, paso, fin, tiempos, mes, micro, visible,
                      _:{tasa, cita, inicial, parte, gigas, miles, saludo, tarea}});
})();
