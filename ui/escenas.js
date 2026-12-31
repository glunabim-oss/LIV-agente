'use strict';
/* Las escenas de la ventana. En reposo, solo ella y su voz. Cuando LIV trabaja en
   algo (o tocas una pestana), la ventana cambia al panel de ese tema: la agenda con su
   calendario, tus proyectos, tus reuniones, el correo, los contactos, los archivos, tu PC, o la
   conversacion entera. El de las reuniones se pinta en reuniones.js, y el de los programas
   conectados, en conexiones.js.

   No habla con el servidor: el puente le presta las manos.
     LivEscenas.arranca({escena, di, escribe, calla, cita, ponCorreo, refresca, tarea, contacto, cobro,
                         imagen, suelta, adjunto, carpeta,
                         proyecto, carpetas, proyectoAbre})   una vez, al abrir
     LivEscenas.pon(nombre)     cambiar de escena: ella, monday, agenda, proyectos, cuaderno, boletas, reuniones, correo, contactos, conexiones, archivos, pc, tiempo, charla
     LivEscenas.paso(ev)        un paso de LIV: si tiene tema, se ensena su panel
     LivEscenas.pinta(datos)    lo que trae el tablero: la ficha de tu dia y las cuentas de las pestanas
     LivEscenas.vuelve()        volver con ella; dice si habia de donde volver
     LivEscenas.cual()          la escena que se ve

   Lo que pinta del correo lo ha escrito otra gente: entra siempre como texto
   (textContent), nunca como pagina. Igual el nombre de quien te escribe, al proponerlo
   como contacto. De sus imagenes solo se pintan las que vienen dentro del propio correo
   (ninguna se va a buscar a internet), y un adjunto solo se guarda o se abre con un clic. */
const LivEscenas = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => {
  const e = document.createElement(tag);
  if(clase) e.className = clase;
  if(texto !== undefined) e.textContent = texto;
  return e;
};
const boton = (clase, texto) => { const b = crea('button', clase, texto); b.type = 'button'; return b; };
const vacio = texto => crea('li', 'vacio', texto);
const dos = n => String(n).padStart(2, '0');
const iso = d => d.getFullYear() + '-' + dos(d.getMonth() + 1) + '-' + dos(d.getDate());
const de_iso = texto => { const [a, m, d] = String(texto).split('-').map(Number); return new Date(a, m - 1, d); };
const mayuscula = t => t.charAt(0).toUpperCase() + t.slice(1);

const ESCENAS = ['ella', 'monday', 'agenda', 'proyectos', 'cuaderno', 'boletas', 'reuniones', 'correo', 'contactos', 'conexiones', 'archivos', 'pc', 'tiempo', 'charla'];
const TEMAS = ['monday', 'agenda', 'proyectos', 'cuaderno', 'boletas', 'reuniones', 'correo', 'contactos', 'conexiones', 'archivos', 'pc', 'tiempo'];      // los que LIV puede abrir sola
const MODULO = {cuaderno:'proyectos', conexiones:'pc'};      // los que no tienen pestana: en cual estan
let manos = null, escena = 'ella', previa = 'ella';      // `previa`: de donde se vino, para que el tiempo se cierre con el mismo clic

/* ---------- cambiar de escena ---------- */
function pon(nombre, callada){                   // `callada`: el correo se va a pedir aparte, con lo que hay que abrir
  if(!ESCENAS.includes(nombre)) return false;
  const cambia = nombre !== escena;
  if(cambia){ cierra_visor(); LivCita.aparta(); previa = escena; }
  escena = nombre;
  document.body.dataset.escena = nombre;
  if(nombre !== 'monday') delete document.body.dataset.ancho;      // el ancho entero es solo de los tableros
  for(const b of document.querySelectorAll('#temas [data-escena]')){
    const esta = b.dataset.escena === (MODULO[nombre] || nombre);
    b.setAttribute('aria-pressed', String(esta));
    if(esta && cambia && b.scrollIntoView) b.scrollIntoView({block:'nearest', inline:'center'});      // en un celular la barra no cabe entera
  }
  LivMarco.escena(nombre);
  if(!manos) return true;
  if(cambia && manos.llega) manos.llega(nombre);
  if(nombre === 'agenda'){ trae_mes(); if(cambia) manos.refresca(); }
  else if(nombre === 'correo'){ if(!callada && (cambia || !buzon.vista)) trae_correo({}); }
  else if(nombre === 'contactos'){ if(cambia || (!gente.vista && !gente.pidiendo)) trae_contactos(); }
  else if(nombre === 'proyectos'){ if(cambia || (!obras.vista && !obras.pidiendo)) trae_proyectos(); }
  else if(nombre === 'cuaderno'){ if(cambia) LivCuaderno.trae(); }
  else if(nombre === 'boletas'){ if(cambia) LivBoletas.trae(); }
  else if(nombre === 'reuniones'){ if(cambia) LivReuniones.trae(); }
  else if(nombre === 'conexiones'){ if(cambia) LivConexiones.trae(); }
  else if(nombre === 'monday'){ if(cambia) LivMonday.trae(); }
  else if(nombre === 'archivos'){ if(cambia){ LivArchivos.trae(); manos.refresca(); } }
  else if(nombre === 'pc'){ if(cambia) LivEquipo.entra(); }
  else if(nombre === 'tiempo'){ LivCielo.entra(); if(cambia) manos.refresca(); }
  // La conversacion se abre por lo ultimo que se dijo.
  else if(nombre === 'charla'){ if(cambia){ $('hablado').scrollTop = $('hablado').scrollHeight; manos.refresca(); LivTaller.trae(); } }
  else if(cambia && nombre !== 'ella') manos.refresca();
  return true;
}
// Con una imagen abierta en grande, volver es cerrarla.
const vuelve = () => cierra_visor() || (escena !== 'ella' && pon('ella'));
const cual = () => escena;
const alterna = nombre => pon(escena === nombre ? previa : nombre);      // el mismo clic lo abre y lo cierra

// Un paso de LIV. Si es de un tema con panel, se ensena, y se vuelve a pedir lo que ese
// panel pinta: acaba de cambiar (una cita nueva, un correo abierto).
function paso(ev){
  const tema = ev && ev.tema;
  // Una tarea apuntada o marcada mientras se mira un proyecto es de la agenda, pero lo que cambia
  // es la ficha que se ve: la ventana se queda en ella.
  if(ev && ev.tarea && escena === 'proyectos'){ trae_proyectos(); return; }
  // Apuntar en el cuaderno no abre su panel; si es el que se mira, se ve lo apuntado.
  if(ev && ev.ok && !tema && escena === 'cuaderno'){ LivCuaderno.trae(); return; }
  if(ev && ev.ok && (tema === 'ella' || tema === 'charla')){
    const estaba = escena;
    pon(tema);                                   // «vuelve al principio», «vamos a trabajar en Revit»
    if(tema === 'charla' && estaba === 'charla') LivTaller.trae();
    return;
  }
  // Se ha puesto a trabajar en un programa o a modelar: se ve en «Trabajar», y no en la lista de conexiones.
  if(ev && ev.trabaja){ if(manos && manos.esTrabajo) manos.esTrabajo(); if(escena !== 'charla') pon('charla'); LivTaller.trae(); return; }
  if(!TEMAS.includes(tema)) return;
  // En «Trabajar» se queda: mire un archivo, la agenda o un programa, lo que hace se lee ahi mismo. Solo se va a otro
  // panel si la persona pide verlo.
  if(escena === 'charla' && !ev.pedido){ LivTaller.trae(); return; }
  if(tema === 'agenda') al_dia(ev.dia);          // el calendario, en el dia de lo que se acaba de tocar
  const del_correo = tema === 'correo' && ev.correo && typeof ev.correo === 'object' ? ev.correo : null;
  // Si LIV toca un proyecto, se ensena ese: lo que se estuviera escribiendo en el formulario se deja.
  if(tema === 'proyectos'){ obras.nueva = false; obras.forma = false; if(ev.proyecto_n){ obras.elegido = ev.proyecto_n; obras.entera = true; if(ev.hoja) obras.hoja = ev.hoja; } }
  if(tema === 'conexiones') LivConexiones.mira(ev.programa || ev.ve);          // y de los programas, el que acaba de usar
  if(tema === 'monday' && ev.tablero) LivMonday.mira(ev.tablero, ev.tarea_de_monday);   // el tablero que acaba de tocar, y la tarea
  if(del_correo){ if(tema !== escena) pon(tema, true); trae_correo(del_correo); }
  else if(tema !== escena) pon(tema);
  else if(tema === 'agenda'){ trae_mes(); manos.refresca(); }
  else if(tema === 'proyectos') trae_proyectos();
  else if(tema === 'cuaderno') LivCuaderno.trae();
  else if(tema === 'boletas') LivBoletas.trae();
  else if(tema === 'reuniones') LivReuniones.trae();
  else if(tema === 'conexiones') LivConexiones.trae();
  else if(tema === 'monday') LivMonday.trae();
  else if(tema === 'correo') trae_correo({});
  else if(tema === 'contactos') trae_contactos();
  else if(manos) manos.refresca();
}

/* ---------- la agenda: el mes ---------- */
const mes = {anio:0, mes:0, datos:null, tareas:{}, elegido:'', pedido:0};
const MAS = 3;                                   // citas y tareas que caben en la casilla de un dia
function este_mes(){ const hoy = new Date(); mes.anio = hoy.getFullYear(); mes.mes = hoy.getMonth() + 1; mes.elegido = iso(hoy); }
function al_dia(dia){
  if(!/^\d{4}-\d\d-\d\d$/.test(dia || '')) return;
  const d = de_iso(dia);
  if(d.getFullYear() !== mes.anio || d.getMonth() + 1 !== mes.mes){ mes.datos = null; mes.tareas = {}; }
  mes.anio = d.getFullYear(); mes.mes = d.getMonth() + 1; mes.elegido = dia;
}
/* La agenda se ve por semanas, con sus horas, o por meses. Se queda como se dejo. */
const POR = 'liv-agenda';
let por = '';
function por_semana(){
  if(!por){ try{ por = localStorage.getItem(POR) || 'semana'; }catch(e){ por = 'semana'; } }
  return por !== 'mes';
}
function vista_agenda(cual){
  por = cual;
  try{ localStorage.setItem(POR, cual); }catch(e){}
  if(cual === 'mes' && LivSemana.dia()) al_dia(LivSemana.dia());
  trae_mes();
}
function pinta_vista(){
  const s = por_semana();
  for(const b of $('agendaVistas').children) b.setAttribute('aria-pressed', String((b.dataset.vista === 'semana') === s));
  $('semanaRejilla').hidden = $('semanaClave').hidden = !s;
  $('calendario').hidden = $('mesSemana').hidden = s;
}
async function trae_mes(){
  if(!mes.anio) este_mes();
  pinta_vista();
  if(por_semana()) LivSemana.trae(mes.elegido);
  const pedido = ++mes.pedido;
  pinta_mes();
  let visto;
  try{ visto = await manos.escena({cual:'agenda', anio:mes.anio, mes:mes.mes}); }
  catch(e){ return; }                            // sin respuesta se queda lo que habia
  if(pedido !== mes.pedido || !visto || !visto.mes) return;
  mes.datos = visto.mes;
  LivCita.cifras(visto.balance);
  mes.tareas = visto.tareas && typeof visto.tareas === 'object' ? visto.tareas : {};
  pinta_mes();
}
function mueve(cuanto){
  if(!cuanto){ este_mes(); }
  else{
    const d = new Date(mes.anio, mes.mes - 1 + cuanto, 1);
    mes.anio = d.getFullYear(); mes.mes = d.getMonth() + 1;
    // Al cambiar de mes se elige su dia 1, salvo que sea el mes de hoy.
    const hoy = new Date();
    mes.elegido = hoy.getFullYear() === mes.anio && hoy.getMonth() + 1 === mes.mes ? iso(hoy) : iso(d);
  }
  mes.datos = null;
  mes.tareas = {};
  trae_mes();
}
const del_dia = dia => (mes.datos && mes.datos.mes === mes.anio + '-' + dos(mes.mes) && mes.datos.dias[dia]) || [];
// Las tareas que vencen un dia: van con sus citas, en el calendario y en la lista del dia.
const vencen = dia => (mes.datos && mes.datos.mes === mes.anio + '-' + dos(mes.mes) && mes.tareas[dia]) || [];
const cuantas = (n, una, varias) => n + ' ' + (n === 1 ? una : varias);
function fila_tarea(t, en_su_obra){             // en la ficha de su proyecto, repetir el proyecto no dice nada
  const li = crea('li', 'tarea' + (t.hecha ? ' hecha' : '') + (!t.hecha && typeof t.dias === 'number' && t.dias < 0 ? ' vencida' : ''));
  const marca = boton('marca');
  marca.title = t.hecha ? 'Volver a dejarla pendiente' : 'Marcar como hecha';
  marca.setAttribute('aria-label', (t.hecha ? 'Volver a dejar pendiente «' : 'Marcar como hecha «') + t.texto + '»');
  marca.setAttribute('aria-pressed', String(!!t.hecha));
  marca.onclick = e => { e.stopPropagation(); manos.tarea({n:t.n, hecha:!t.hecha}); };
  li.title = t.dicho || t.texto;
  const que = crea('span', 'que', en_su_obra && t.que || t.texto);
  if(!t.hecha && manos && manos.editaTarea){
    que.tabIndex = 0;
    que.setAttribute('role', 'button');
    que.title = 'Clic: cambiarla';
    que.onclick = e => { e.stopPropagation(); manos.editaTarea(t); };
    que.onkeydown = e => { if(e.key === 'Enter') que.onclick(e); };
  }
  li.append(marca, que);
  if(t.nota && !t.hecha && !(en_su_obra && t.titulo)) li.append(crea('span', 'tarea-nota', t.nota));
  li.opciones = () => [...(que.onclick ? [['Cambiar la tarea', () => manos.editaTarea(t)], ['Postergarla…', () => manos.veTarea(t)]] : []), [marca.title, () => manos.tarea({n:t.n, hecha:!t.hecha})]];
  return li;
}
function fila_del_dia(t){                        // en la lista de un dia: a que hora y si corre prisa
  const li = fila_tarea(t), datos = crea('span', 'datos');
  if(t.prioridad === 'alta') datos.append(crea('b', 'nivel alta', 'Alta'));
  if(t.personal) datos.append(crea('b', 'nivel suya', 'Personal'));
  if(t.hora) datos.append(crea('em', '', t.hora));
  if(t.salta) datos.append(crea('span', 'salta', 'aviso ' + t.salta));
  if(datos.children.length) li.append(datos);
  return li;
}
function pinta_mes(){
  const primero = new Date(mes.anio, mes.mes - 1, 1), hoy = iso(new Date());
  if(!por_semana()) $('mesNombre').textContent = mayuscula(primero.toLocaleDateString('es-ES', {month:'long', year:'numeric'}));
  const hueco = (primero.getDay() + 6) % 7;      // la semana empieza en lunes
  const dias = new Date(mes.anio, mes.mes, 0).getDate(), casillas = Math.ceil((hueco + dias)/7)*7;
  const todas = [];
  for(let i = 0; i < casillas; i++){
    const d = new Date(mes.anio, mes.mes - 1, 1 - hueco + i), dia = iso(d), fuera = d.getMonth() + 1 !== mes.mes;
    const citas = fuera ? [] : del_dia(dia), tareas = fuera ? [] : vencen(dia);
    const b = boton('dia' + (fuera ? ' fuera' : '') + (dia === hoy ? ' es-hoy' : '') + (dia === mes.elegido ? ' elegido' : '')
                    + (d.getDay() === 0 || d.getDay() === 6 ? ' finde' : ''));
    b.title = mayuscula(d.toLocaleDateString('es-ES', {weekday:'long', day:'numeric', month:'long'}))
      + (citas.length ? ' · ' + cuantas(citas.length, 'cita', 'citas') : '')
      + (tareas.length ? ' · ' + cuantas(tareas.length, 'tarea', 'tareas') : '');
    b.append(crea('b', '', String(d.getDate())));
    // Primero las citas y luego lo que vence ese dia; si no cabe todo, se dice cuanto falta.
    const todo = [...citas.map(c => crea('span', 'c' + (c.hora ? '' : ' todo') + (c.personal ? ' suya' : c.entrega ? ' ct-ent' : '') + LivCita.marca({...c, clase:'cita'}), (c.hora ? c.hora + ' ' : '') + c.titulo)),
                  ...tareas.map(t => crea('span', 'c vence' + (t.prioridad === 'alta' ? ' alta' : '') + (t.personal ? ' suya' : ''), (t.hora ? t.hora + ' ' : '') + t.texto))];
    b.append(...todo.slice(0, todo.length > MAS ? MAS - 1 : MAS));
    if(todo.length > MAS) b.append(crea('em', '', '+' + (todo.length - MAS + 1)));      // junto al numero del dia
    b.onclick = () => {
      mes.elegido = dia;
      if(fuera) mueve(d < primero ? -1 : 1), mes.elegido = dia, pinta_mes();
      else pinta_mes();
      if(manos && manos.diaElegido) manos.diaElegido(dia, true);
    };
    b.opciones = () => [['Nueva tarea este día', () => { b.onclick(); manos.nuevaTarea(); }], ['Ver el día', b.onclick]];
    todas.push(b);
  }
  $('calendario').replaceChildren(...todas);
  $('calendario').dataset.semanas = String(casillas/7);
  pinta_dia();
}
function pinta_dia(){
  if(manos && manos.diaElegido) manos.diaElegido(mes.elegido, false);      // el dia de la tarea que se apunte
  const d = de_iso(mes.elegido), citas = del_dia(mes.elegido), tareas = vencen(mes.elegido), hoy = iso(new Date());
  const largo = d.toLocaleDateString('es-ES', {weekday:'long', day:'numeric', month:'long'});
  // Hoy se dice corto («Hoy · viernes, 25»): al lado tiene que caber cuantas citas y tareas tiene.
  $('diaNombre').textContent = mes.elegido === hoy
    ? 'Hoy · ' + d.toLocaleDateString('es-ES', {weekday:'long', day:'numeric'}) : mayuscula(largo);
  $('diaCuenta').textContent = [citas.length ? cuantas(citas.length, 'cita', 'citas') : '',
                                tareas.length ? cuantas(tareas.length, 'tarea', 'tareas') : ''].filter(Boolean).join(' · ');
  $('delDia').replaceChildren(...(citas.length || tareas.length ? [...citas.map(c => {
    const li = crea('li', LivCita.marca({...c, clase:'cita'}).trim());
    li.tabIndex = 0;
    li.title = 'Clic: abrirla';
    li.append(crea('em', '', c.hora ? c.hora + (c.fin ? '–' + c.fin : '') : 'todo el día'),
              crea('span', 'que', c.titulo + (c.lugar ? ' · ' + c.lugar : '') + (c.repite ? ' · se repite' : '')));
    li.onclick = () => manos.cita(c.n, c.dia);
    li.onkeydown = e => { if(e.key === 'Enter') li.onclick(); };
    li.opciones = () => LivCita.menu({...c, clase:'cita'});
    return li;
  }), ...tareas.map(fila_del_dia)] : [vacio(mes.datos ? 'Nada apuntado este día. Dime «apúntame una reunión el jueves a las 10» y aparecerá aquí.'
                        : 'Mirando la agenda…')]));
}

/* ---------- el correo ---------- */
// `listas` guarda la ultima lista de cada carpeta: al cambiar de una a otra se ve al momento, y se pone al dia por detras.
// Con varias cuentas, las de cada una van por separado: nunca se ensena una en el sitio de la otra.
const la_cuenta = () => (buzon.vista && buzon.vista.lista && buzon.vista.lista.cuenta) || '';
const clave_de = (sitio, cuenta) => (cuenta === undefined ? la_cuenta() : cuenta || '') + '|' + sitio;
const guardada = (sitio, cuenta) => buzon.listas[clave_de(sitio, cuenta)];
const buzon = {vista:null, listas:{}, quiere:'', dice:'', cae:false, pedido:0, guardado:null, aviso:null, sale:'', llano:false, filtro:'', hilo:'', repasado:0, repasando:false, abriendo:null, resto:'', adelantados:new Set()};
const REPASA = 55000;                            // la carpeta que se mira se pone al dia sola, cada minuto
// Las imagenes del correo que se ve: la direccion (blob:) de cada una, y las que no se dejan pintar.
const fotos = {llave:'', urls:{}, rotas:{}, cola:Promise.resolve(), colas:[]};
const visor = {i:-1};                             // cual se ve grande; -1, ninguna
const siglas = nombre => {
  const partes = String(nombre || '').replace(/[^\p{L}\p{N} ]/gu, ' ').trim().split(/\s+/).filter(Boolean);
  return ((partes[0] || '·')[0] + (partes.length > 1 ? partes[partes.length - 1][0] : '')).toUpperCase();
};
// Cuando llego un correo, dicho corto para la lista: la hora si es de hoy, «ayer», o el dia.
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
function llego(c){
  if(!c.momento) return c.cuando || '';
  const d = new Date(c.momento*1000), hoy = new Date();
  const dias = Math.round((new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate()))/86400000);
  if(dias <= 0) return dos(d.getHours()) + ':' + dos(d.getMinutes());
  if(dias === 1) return 'ayer';
  return d.getDate() + ' ' + MESES[d.getMonth()] + (d.getFullYear() === hoy.getFullYear() ? '' : ' ' + d.getFullYear());
}
// Los correos de una lista, juntados por conversacion; en cada una, el ultimo primero.
function en_hilos(correos){
  const por = new Map();
  for(const c of correos){
    const llave = c.hilo || 'n' + c.n;
    if(por.has(llave)) por.get(llave).push(c); else por.set(llave, [c]);
  }
  return [...por.values()];
}
// Si un correo espera respuesta: lo dice el servidor (de persona, a su nombre, reciente) y no consta que se contestara,
// ni en su marca ni entre los enviados.
function por_responder(c){
  if(!c || !c.espera || c.contestado) return false;
  const enviados = (guardada('enviados') || {correos:[]}).correos;
  return !enviados.some(e => (e.a && e.a === c.id) || (c.hilo && e.hilo === c.hilo && e.momento > c.momento));
}
// Lo demas de la conversacion de un correo, recibido o enviado, lo ultimo primero.
function su_hilo(abierto){
  const todos = ['entrada', 'enviados'].flatMap(s => { const l = guardada(s, abierto.cuenta); return l ? l.correos.map(c => ({...c, carpeta:l.carpeta, suyo:l.suyos})) : []; });
  const este = todos.find(c => c.n === abierto.n && c.carpeta === abierto.carpeta);
  if(!este || !este.hilo) return {este, otros:[]};
  return {este, otros:todos.filter(c => c.hilo === este.hilo && c !== este).sort((a, b) => (b.momento || 0) - (a.momento || 0))};
}
// De que proyecto es el correo abierto, y como se sabe. Si no es ese, se elige: vale para toda la conversacion.
function su_proyecto(v, abierto){
  const p = crea('p', 'quien co-de'), suyo = v.proyecto, cual = crea('select');
  p.append(crea('b', '', 'Proyecto '));
  if(suyo){
    const va = boton('ca-liso', suyo.nombre);
    va.title = 'Ver el proyecto';
    va.onclick = () => abre_entrega({n:suyo.id});
    p.append(va);
    if(suyo.dice) p.append(crea('span', 'callado', suyo.dice));
  }
  if(!(v.obras || []).length) return p;
  const uno = (valor, texto) => { const o = crea('option', '', texto); o.value = valor; return o; };
  cual.setAttribute('aria-label', 'De qué proyecto es esta conversación');
  cual.append(uno('', suyo ? 'Cambiar…' : 'Elegir…'), ...(suyo ? [uno('0', 'De ninguno')] : []), ...v.obras.filter(o => !suyo || o.id !== suyo.id).map(o => uno(String(o.id), o.nombre)));
  cual.value = '';
  cual.onchange = async () => {
    if(!cual.value) return;
    try{
      const d = await manos.proyecto({correo:abierto.n, carpeta:abierto.carpeta, n:Number(cual.value)});
      if(buzon.vista && buzon.vista.abierto && buzon.vista.abierto.n === abierto.n) buzon.vista = {...buzon.vista, proyecto:d.proyecto};
      buzon.dice = ''; buzon.cae = false;
    }catch(e){ buzon.dice = en_llano(e, 'No he podido guardarlo.'); buzon.cae = true; }
    pinta_correo();
  };
  p.append(cual);
  return p;
}
// Lo que se pide de un correo de la lista sin abrirlo antes: se abre, y se pulsa su boton.
const sus_botones = () => [...$('abierto').querySelectorAll('.hacer button')].filter(b => !b.hidden && !b.disabled);
async function abre_y(li, c, cual_){
  await trae_correo({abre:c.n, carpeta:c.carpeta || buzon.vista.lista.carpeta, entero:true});      // con sus adjuntos: puede ser para reenviarlo
  const abierto = buzon.vista && buzon.vista.abierto, b = abierto && abierto.n === c.n && sus_botones().find(x => x.textContent === cual_);
  if(b) b.click();
}
// A la Papelera con un clic, y de vuelta con «Deshacer». La fila se va al momento; si no ha podido ser, vuelve.
async function borra_correos(numeros, carpeta){
  const v = buzon.vista, sitio = la_carpeta(), cuenta = la_cuenta(), quita = c => !numeros.includes(c.n);
  const refresca = () => trae_correo({refresca:true, sitio, ...(cuenta ? {cuenta} : {})});
  buzon.sale = '';
  if(v && v.abierto && v.abierto.carpeta === carpeta && numeros.includes(v.abierto.n)){ v.abierto = null; v.remitente = null; LivCelular.ficha(''); }
  if(v && v.lista && v.lista.carpeta === carpeta) v.lista.correos = v.lista.correos.filter(quita);
  pinta_correo();
  let r;
  try{ r = await manos.borraCorreo({n:numeros, carpeta}); }
  catch(e){ manos.avisa(en_llano(e, 'No he podido borrarlo.')); buzon.listas = {}; return refresca(); }
  buzon.listas = {};
  const vuelve = r.vuelve;
  manos.avisa(r.hechos === 1 ? 'El correo está en la Papelera.' : r.hechos + ' correos están en la Papelera.', vuelve ? [{texto:'Deshacer', hace:async () => {
    try{ await manos.borraCorreo({...vuelve, vuelve:true}); manos.avisa(r.hechos === 1 ? 'El correo está otra vez en su sitio.' : 'Los correos están otra vez en su sitio.', []); }
    catch(e){ manos.avisa(en_llano(e, 'No he podido devolverlo. Sigue en la Papelera de tu correo.')); }
    buzon.listas = {};
    return refresca();
  }}] : []);
  if(!(v && v.lista && v.lista.busca)) return refresca();
}
async function trae_correo(pide){
  const pedido = ++buzon.pedido;
  if(pide.sitio && !pide.cuenta && la_cuenta()) pide = {...pide, cuenta:la_cuenta()};
  if(pide.abre !== undefined) LivCelular.ficha('correo'); else if(pide.sitio) LivCelular.ficha('');
  buzon.quiere = pide.sitio || '';
  const {entero, ...va} = pide, abre = pide.abre !== undefined;
  if(abre && !entero) va.ya = true;                // de uno grande, el texto enseguida; sus adjuntos llegan detras
  buzon.abriendo = null; buzon.resto = '';
  if(pide.sitio && buzon.vista && !pide.cuantos && !pide.refresca){
    const ya = guardada(pide.sitio, pide.cuenta);
    buzon.vista = {...buzon.vista, abierto:null, remitente:null,
                   lista:ya || {sitio:pide.sitio, cuenta:pide.cuenta || '', correos:[], total:null, sin_leer:0, carpeta:'', titulo:'', vacia:true}};
    buzon.dice = ya ? '' : 'Trayendo los correos…'; buzon.cae = false;
    pinta_correo();
  }
  if(abre && buzon.vista){
    // El clic se nota al momento: quien es y de que va ya se saben por la lista.
    buzon.abriendo = {n:pide.abre, carpeta:pide.carpeta || ''};
    buzon.vista = {...buzon.vista, abierto:null, remitente:null};
    buzon.dice = ''; buzon.cae = false;
    if(LivCarta.abierta()) LivCarta.cierra();      // lo escrito se queda en su hoja
    pinta_correo();
  }else if(!buzon.vista || pide.refresca || abre){ buzon.dice = abre ? 'Abriendo el correo…' : 'Mirando el buzón…'; buzon.cae = false; pinta_correo(); }
  let visto;
  try{ visto = await manos.escena({cual:'correo', ...va}); }
  catch(e){
    if(pedido !== buzon.pedido) return;
    buzon.abriendo = null;
    buzon.dice = (e && e.message) || 'No he podido mirar el correo.'; buzon.cae = true;
    LivCelular.ficha('');                         // lo que ha pasado se dice en la lista
    pinta_correo();
    return;
  }
  if(pedido !== buzon.pedido || !visto) return;
  buzon.vista = visto; buzon.dice = ''; buzon.cae = false; buzon.quiere = ''; buzon.abriendo = null;
  if(visto.lista && visto.lista.sitio && !visto.lista.busca) buzon.listas[clave_de(visto.lista.sitio, visto.lista.cuenta)] = visto.lista;
  if(!(visto.cuenta && visto.cuenta.puesta)) buzon.listas = {};
  LivCarta.gente(visto.gente);
  const suyas = (visto.cuenta && visto.cuenta.cuentas) || [];
  if(visto.lista && visto.lista.sitio === 'entrada' && !visto.lista.busca && typeof visto.lista.sin_leer === 'number')
    LivMarco.pinta({correo:{sin_leer:suyas.length > 1 ? suyas.reduce((n, c) => n + (c.sin_leer || 0), 0) : visto.lista.sin_leer}});
  if(abre && LivCarta.abierta()) LivCarta.cierra();
  pinta_correo();
  if(abre){
    a_la_vista($('abierto'));
    if(visto.abierto && visto.abierto.a_medias) trae_resto(visto.abierto, pedido);
  }else{
    de_antemano(visto);
    if(!pide.sitio && !pide.refresca) repasa_correo().then(adelanta);      // al entrar se ve lo ultimo que habia: lo nuevo llega en un momento
    else{ buzon.repasado = Date.now(); adelanta(); }
  }
}
// Los adjuntos y las imagenes de un correo grande, con su texto ya a la vista. Si mientras se ha abierto otro, no se toca nada.
async function trae_resto(a, pedido){
  const sigue = () => pedido === buzon.pedido && buzon.vista && buzon.vista.abierto === a;
  let d;
  try{ d = await manos.escena({cual:'correo', abre:a.n, carpeta:a.carpeta, resto:true}); }
  catch(e){ if(sigue()){ buzon.resto = 'No he podido traer sus adjuntos.'; pinta_correo(); } return; }
  if(!sigue() || !d || !d.abierto) return;
  buzon.vista = {...buzon.vista, abierto:d.abierto, pago:d.pago, pedido:d.pedido};
  const hoja = $('abierto'), alto = hoja.scrollTop, media = hoja.scrollHeight;
  pinta_correo();
  if(alto) hoja.scrollTop = alto + hoja.scrollHeight - media;      // lo que llega va encima: que no se mueva lo que se estaba leyendo
}
// Los correos de la lista, traidos por detras antes de pulsarlos. Cada uno se pide una vez.
async function adelanta(){
  const l = buzon.vista && buzon.vista.lista;
  if(!l || l.vacia || !l.correos) return;
  const de = n => l.carpeta + '|' + n, faltan = l.correos.map(c => c.n).filter(n => !buzon.adelantados.has(de(n))).slice(0, 40);
  if(!faltan.length) return;
  faltan.forEach(n => buzon.adelantados.add(de(n)));
  try{ await manos.repasaCorreo({adelanta:faltan, carpeta:l.carpeta}); }
  catch(e){ faltan.forEach(n => buzon.adelantados.delete(de(n))); }      // sin red: al pulsarlo se trae
}
// Acaba de llegar un correo: las bandejas guardadas ya no valen. La que se mira se pone al dia por detras, sin cerrar el correo que se
// este leyendo; con una busqueda se espera a que se vuelva a ella.
async function llega_correo(){
  for(const k of Object.keys(buzon.listas)) if(k.endsWith('|entrada')) delete buzon.listas[k];
  if(la_carpeta() === 'entrada') return repasa_correo();
}
// La carpeta que se esta mirando, otra vez y por detras: lo que ha llegado, y lo que se ha leido o borrado en Outlook. Solo se
// repinta si algo ha cambiado, y con tantos correos como hubiera a la vista.
async function repasa_correo(){
  const mira = () => { const l = buzon.vista && buzon.vista.lista; return escena === 'correo' && l && l.sitio && !l.busca && !l.vacia && !buzon.quiere ? l : null; };
  const l = mira(), pedido = buzon.pedido;
  if(!l || buzon.repasando) return;
  const cuenta = la_cuenta(), igual = x => JSON.stringify({...x, cuando:0, hay_mas:0});
  buzon.repasando = true; buzon.repasado = Date.now();
  let d;
  try{ d = await manos.repasaCorreo({sitio:l.sitio, cuantos:Math.max(l.correos.length, 25), ...(cuenta ? {cuenta} : {})}); }
  catch(e){ return; }                            // sin red: se queda como estaba, y se mira al minuto siguiente
  finally{ buzon.repasando = false; }
  if(!d || !d.lista || mira() !== l || pedido !== buzon.pedido) return;
  buzon.listas[clave_de(l.sitio, cuenta)] = d.lista;
  if(igual(d.lista) === igual(l)) return;
  buzon.vista = {...buzon.vista, lista:d.lista};
  pinta_correo();
  adelanta();
}
// Las carpetas que aun no se han visto, por detras y de una en una: cuando se pulsen, ya estaran.
async function de_antemano(visto){
  if(buzon.trayendo || !(visto.cuenta && visto.cuenta.puesta)) return;
  buzon.trayendo = true;
  const cuenta = (visto.lista && visto.lista.cuenta) || '';
  for(const sitio of ['entrada', 'enviados', 'borradores']){
    if(guardada(sitio, cuenta)) continue;
    try{
      const d = await manos.escena({cual:'correo', de_antemano:sitio, ...(cuenta ? {cuenta} : {})});
      if(d && d.de_antemano && !guardada(sitio, cuenta)) buzon.listas[clave_de(sitio, cuenta)] = d.de_antemano;
    }catch(e){ break; }                           // sin esa carpeta o sin red: se vera al pulsarla
  }
  buzon.trayendo = false;
  if(la_cuenta() !== cuenta) return de_antemano(buzon.vista);            // mientras, se ha pasado a otra cuenta
}
// En una ventana estrecha los paneles van uno debajo de otro: lo que se acaba de abrir quedaria fuera de la vista.
function a_la_vista(hoja){
  const caja = hoja.parentElement;
  if(!caja || !(caja.scrollHeight > caja.clientHeight + 1)) return;
  caja.scrollTop += hoja.getBoundingClientRect().top - caja.getBoundingClientRect().top;
}
// La carpeta que se ve, para pedirla otra vez.
const la_carpeta = () => { const l = buzon.vista && buzon.vista.lista; return l ? l.sitio || l.carpeta : 'entrada'; };
// Una pestana por cuenta, con el color de su empresa. Lo que se ve debajo es siempre de una sola.
function pinta_cuentas(son){
  $('correoCuentas').hidden = son.length < 2;
  $('correoCuentas').replaceChildren(...(son.length < 2 ? [] : son.map(c => {
    const b = boton('', undefined), p = crea('i', 'em-punto');
    if(c.empresa) p.dataset.color = String(c.empresa.color);
    b.append(p, crea('b', '', c.empresa ? c.empresa.nombre : c.direccion), ...(c.empresa ? [crea('span', '', c.direccion)] : []), ...(c.sin_leer ? [crea('em', '', String(c.sin_leer))] : []));
    b.title = c.direccion + (c.sin_leer ? ' · ' + c.sin_leer + ' sin leer' : '') + (c.empresa ? '' : ' · Di de qué empresa es en «Cuenta y firma»');
    b.setAttribute('aria-pressed', String(c.direccion === la_cuenta()));
    b.onclick = () => { buzon.sale = ''; if(LivCarta.abierta()) LivCarta.cierra(); return trae_correo({sitio:'entrada', cuenta:c.direccion}); };
    return b;
  })));
}
function pinta_correo(){
  const v = buzon.vista, cuenta = v && v.cuenta, lista = v && v.lista, abierto = v && v.abierto;
  const escribe = v && v.remitente;               // quien escribe el correo abierto, y si ya es un contacto
  const sin_cuenta = !!cuenta && !cuenta.puesta;
  // Otro correo a la vista, o ninguno: lo que se pinto del anterior se suelta.
  const llave = abierto ? abierto.n + '|' + abierto.carpeta : '';
  if(llave !== fotos.llave){ suelta_fotos(); fotos.llave = llave; buzon.guardado = null; cierra_visor(); }
  $('correoDe').textContent = cuenta && cuenta.puesta ? la_cuenta() || cuenta.direccion : '';
  pinta_cuentas((cuenta && cuenta.cuentas) || []);
  if(cuenta) LivCarta.cuentas(cuenta.cuentas || [], la_cuenta());      // la hoja de escribir sale desde la pestana que se ve, haya contestado ya su buzon o no
  $('correoPon').hidden = !sin_cuenta;
  $('correoRefresca').hidden = sin_cuenta;
  $('correoAjustes').hidden = !cuenta || sin_cuenta;
  $('correoEscribe').hidden = $('correoSitios').hidden = !cuenta || sin_cuenta;
  $('correoEscribe').textContent = !LivCarta.abierta() && LivCarta.a_medias() ? 'Seguir escribiendo' : 'Redactar';
  $('correoCuerpo').dataset.hoja = LivCarta.abierta() ? 'si' : '';
  for(const b of $('correoSitios').children) b.setAttribute('aria-pressed', String(!!lista && !lista.busca && lista.sitio === b.dataset.sitio));
  // Con la hoja de escribir abierta, lo que adjuntas se ve en ella.
  $('correoLleva').classList.toggle('en-hoja', LivCarta.abierta());
  const dice = buzon.dice || (sin_cuenta ? 'Aún no has puesto tu correo. Con él leo tu bandeja, te la resumo y te preparo las respuestas; nada sale sin tu clic.'
    : lista && !lista.vacia && !lista.correos.length ? (lista.busca ? 'Ningún correo cumple lo que se buscaba.' : 'No hay correos en esta carpeta.') : '');
  $('correoDice').textContent = dice;
  $('correoDice').hidden = !dice;
  $('correoDice').classList.toggle('cae', buzon.cae);
  $('correoCarpeta').textContent = lista ? (lista.busca ? 'Búsqueda en ' : '') + (lista.titulo || lista.carpeta) : 'Recibidos';
  $('correoCuenta').textContent = lista && !lista.vacia ? (lista.sin_leer ? lista.sin_leer + ' sin leer · ' : '') + lista.total + (lista.total === 1 ? ' correo' : ' correos') : '';
  const pagos = (v && v.pagos) || [];
  $('correoPagos').hidden = !pagos.length;
  $('correoPagos').replaceChildren(...pagos.slice(0, 4).map(c => {
    const b = boton('', '');
    b.append(crea('b', '', c.quien), crea('span', '', c.como === 'leyendo' ? 'leyendo el pago…' : c.como === 'listo' ? 'pago listo para registrar' : c.como === 'medias' ? 'pago a medias' : 'parece un pago'));
    b.onclick = () => manos.cobro({que:'ver', id:c.id});
    return b;
  }));
  const piden = (v && v.pedidos) || [];
  $('correoPiden').hidden = !piden.length;
  $('correoPiden').replaceChildren(...piden.slice(0, 5).map(p => {
    const b = boton('', '');
    b.append(crea('b', '', p.quien), crea('span', '', p.como === 'leyendo' ? 'leyéndolo…' : LivPedido.ROTULO[p.clase] + (p.como === 'listo' ? ' · listo' : '')));
    b.title = p.asunto;
    b.onclick = () => manos.pide({que:'ver', id:p.id});
    return b;
  }), ...(piden.length > 5 ? [crea('p', 'callado', 'y ' + (piden.length - 5) + ' más')] : []));
  const entrada = !!lista && lista.sitio === 'entrada' && !lista.busca;
  $('correoFiltros').hidden = !entrada;
  for(const b of $('correoFiltros').children) b.setAttribute('aria-pressed', String(b.dataset.filtro === buzon.filtro));
  // Una conversacion es una sola fila: la del ultimo que ha llegado, con cuantos son y quien mas escribe.
  const hilos = en_hilos((lista && lista.correos) || []).filter(h => !entrada || !buzon.filtro
    || (buzon.filtro === 'nuevos' ? h.some(c => !c.leido) : por_responder(h[0])));
  $('correos').replaceChildren(...hilos.map(h => {
    const c = h[0], nuevo = h.some(x => !x.leido);
    const cual_se_ve = abierto || buzon.abriendo, elegida = cual_se_ve && cual_se_ve.carpeta === lista.carpeta && h.some(x => x.n === cual_se_ve.n);
    const li = crea('li', 'carta' + (nuevo ? ' nueva' : '') + (elegida ? ' elegida' : '')), datos = crea('div', 'de');
    const otros = [...new Set(h.map(x => x.quien))].filter(q => q !== c.quien);
    li.tabIndex = 0;
    li.title = 'Clic: leerlo aquí. No se marca como leído.';
    datos.append(crea('b', '', (lista.suyos ? 'Para ' : '') + c.quien + (otros.length ? ', ' + otros.slice(0, 2).join(', ') : '') + (h.length > 1 ? ' · ' + h.length : '')),
                 crea('span', 'que', c.asunto + (h.some(x => x.adjuntos) ? ' · con adjuntos' : '')));
    const cuando = crea('em', '', llego(c));
    cuando.title = c.cuando || '';
    li.append(crea('span', 'sigla', siglas(c.quien)), datos, cuando);
    li.onclick = () => trae_correo({abre:c.n, carpeta:lista.carpeta});
    const borra = lista.sitio === 'papelera' ? null : () => borra_correos(h.map(x => x.n), lista.carpeta);
    li.onkeydown = e => { if(e.key === 'Enter') li.onclick(); else if(e.key === 'Delete' && borra) borra(); };
    li.opciones = () => [['Abrir', li.onclick], ...(lista.sitio === 'borradores' ? [['Seguir escribiéndolo', 'Seguir escribiéndolo']]
      : [['Responder', 'Responder'], ['Reenviar', 'Reenviar'], ['Crear tarea', 'Crear tarea'], ['Resumir con LIV', 'Resúmelo']]).map(([dice, cual_]) => [dice, () => abre_y(li, c, cual_)]),
      ...(borra ? [null, [h.length > 1 ? 'Borrar la conversación (' + h.length + ')' : 'Borrar', borra, 'Supr']] : [])];
    return li;
  }));
  if(entrada && buzon.filtro && !hilos.length && lista.correos.length)
    $('correos').append(vacio(buzon.filtro === 'nuevos' ? 'No te queda ninguno sin leer.' : 'No veo ninguno por responder entre los ' + lista.correos.length + ' últimos.'));
  if(lista && lista.hay_mas && !lista.busca){
    const fila = crea('li', 'vacio'), mas = boton('mas', 'Ver más correos');
    mas.onclick = () => trae_correo({sitio:la_carpeta(), cuantos:lista.correos.length + 25});
    fila.append(mas);
    $('correos').append(fila);
  }
  const hoja = $('abierto');
  hoja.hidden = LivCarta.abierta();
  const sale = buzon.sale ? crea('p', 'callado salio', buzon.sale) : null;     // lo que se acaba de enviar
  if(!abierto && buzon.abriendo){
    const c = ((lista && lista.correos) || []).find(x => x.n === buzon.abriendo.n && lista.carpeta === buzon.abriendo.carpeta);
    const sobre = crea('div', 'sobre'), quien = crea('p', 'quien');
    if(c){
      quien.append(crea('b', '', lista.suyos ? 'Para ' : 'De '), c.quien);
      sobre.append(crea('h4', '', c.asunto), quien);
    }
    hoja.replaceChildren(sobre, crea('p', 'callado co-llega', 'Abriendo el correo…'));
    return;
  }
  if(!abierto){
    hoja.replaceChildren(...(sale ? [sale] : []), crea('p', 'callado', sin_cuenta ? 'Cuando pongas tu correo, aquí leerás cada mensaje.'
      : 'Elige un correo de la lista para leerlo aquí. Para escribir uno, pulsa «Redactar» o pídemelo: «escríbele a Luis que…».'));
    return;
  }
  const cabeza = crea('div', 'sobre'), quien = crea('p', 'quien'), hacer = crea('div', 'hacer');
  quien.append(crea('b', '', 'De '), abierto.de);
  const {este, otros} = su_hilo(abierto), titulo = crea('h4', '', abierto.asunto);
  if(por_responder(este)) titulo.append(crea('span', 'co-pide', 'Por responder'));
  cabeza.append(titulo, quien);
  if(abierto.para){ const para = crea('p', 'quien'); para.append(crea('b', '', 'Para '), abierto.para); cabeza.append(para); }
  cabeza.append(crea('p', 'quien', mayuscula(abierto.fecha) + ' · n.º ' + abierto.n + ' de «' + abierto.carpeta + '»'));
  if(v.proyecto || (v.obras || []).length) cabeza.append(su_proyecto(v, abierto));
  const partes = sale ? [sale, cabeza] : [cabeza];
  if(otros.length){
    // El resto de la conversacion, plegado: cada uno se abre con un clic.
    const caja = crea('div', 'co-hilo'), ve = boton('ca-liso', (buzon.hilo === llave ? 'Ocultar ' : 'Ver ') + (otros.length === 1 ? 'el otro mensaje' : 'los otros ' + otros.length + ' mensajes') + ' de la conversación');
    ve.setAttribute('aria-expanded', String(buzon.hilo === llave));
    ve.onclick = () => { buzon.hilo = buzon.hilo === llave ? '' : llave; pinta_correo(); };
    caja.append(ve);
    if(buzon.hilo === llave) caja.append(...otros.slice(0, 20).map(c => {
      const b = boton('co-mensaje', '');
      b.append(crea('b', '', c.suyo ? 'Tú, a ' + c.quien : c.quien), crea('span', '', c.asunto), crea('em', '', llego(c)));
      b.onclick = () => trae_correo({abre:c.n, carpeta:c.carpeta});
      return b;
    }));
    partes.push(caja);
  }
  if(abierto.a_medias) partes.push(crea('p', 'callado' + (buzon.resto ? '' : ' co-llega'), buzon.resto || 'Trayendo sus adjuntos e imágenes…'));
  // Con su formato, si lo trae: las imagenes que van dentro se ven en su sitio y no se repiten arriba.
  const rico = !buzon.llano && abierto.rico ? abierto.rico : null;
  const todas = abierto.imagenes || [], imagenes = rico ? todas.filter(f => !f.dentro) : todas;
  const adjuntos = (abierto.adjuntos || []).filter(a => !(rico && todas.some(f => f.adjunto === a.i && f.dentro)));
  if(adjuntos.length){
    // Cada adjunto, con sus dos botones. Lo que puede ejecutar cosas (o viene vacio) no los lleva.
    const fila = crea('div', 'adjuntos');
    for(const a of adjuntos){
      const uno = crea('div', 'adjunto');
      uno.title = a.nombre + ' · ' + a.peso;
      uno.append(crea('span', 'que', a.nombre), crea('em', '', a.peso));
      if(a.guarda){
        const abre = boton('', 'Abrir'), guarda = boton('', 'Guardar');
        abre.title = 'Guardarlo en Documentos\\LIV\\Adjuntos y abrirlo con el programa de tu PC';
        guarda.title = 'Guardarlo en Documentos\\LIV\\Adjuntos';
        abre.onclick = () => toma_pieza({adjunto:a.i, abre:true}, a.nombre);
        guarda.onclick = () => toma_pieza({adjunto:a.i}, a.nombre);
        uno.append(abre, guarda);
      }else{
        const no = crea('span', 'no', 'no se abre desde aquí');
        no.title = 'LIV no guarda ni abre este archivo: viene vacío o es de los que pueden ejecutar cosas. Si te fías de quien lo manda, bájalo con tu programa de correo.';
        uno.append(no);
      }
      fila.append(uno);
    }
    if(adjuntos.filter(a => a.guarda).length > 1){
      const todos = boton('', 'Guardar todos');
      todos.title = 'Guardar todos los adjuntos en Documentos\\LIV\\Adjuntos';
      todos.onclick = () => guarda_todos();
      fila.append(todos);
    }
    // A la carpeta del proyecto: el suyo, con un clic; si no se sabe cual es, se elige.
    const obras_con = v.proyectos || [], suya = v.proyecto && v.proyecto.carpeta ? v.proyecto : null;
    if(adjuntos.some(a => a.guarda) && suya){
      const va = boton('', 'Guardar en «' + suya.nombre + '»');
      va.title = 'En su carpeta, dentro de «Recibidos por correo»';
      va.onclick = () => guarda_todos(suya.id);
      fila.append(va);
    }else if(adjuntos.some(a => a.guarda) && obras_con.length){
      const cual_ = crea('select', 'co-obra');
      cual_.setAttribute('aria-label', 'Guardar los adjuntos en la carpeta de un proyecto');
      cual_.append(...[{id:0, nombre:'Guardar en un proyecto…'}, ...obras_con].map(p => { const o = crea('option', '', p.nombre); o.value = String(p.id); return o; }));
      cual_.onchange = () => { const n = Number(cual_.value); if(n) guarda_todos(n); };
      fila.append(cual_);
    }
    partes.push(fila);
  }
  if(imagenes.length){
    // Las imagenes que el correo trae dentro (pegadas en el texto o adjuntas). Ninguna se pide a internet.
    const tira = crea('div', 'fotos');
    tira.setAttribute('aria-label', 'Imágenes del correo');
    imagenes.forEach(f => {
      const i = todas.indexOf(f);
      const marco = boton('foto', ''), img = crea('img');
      marco.title = f.nombre + ' · ' + f.peso + (f.ancho ? ' · ' + f.ancho + ' × ' + f.alto : '') + '. Clic: verla grande.';
      img.alt = f.nombre;
      img.draggable = false;
      marco.append(img);
      marco.onclick = () => abre_visor(i);
      tira.append(marco);
      pon_foto(img, marco, abierto, f.k);
    });
    if(abierto.mas_imagenes) tira.append(crea('span', 'no', 'y ' + abierto.mas_imagenes + ' más, entre los adjuntos'));
    partes.push(tira);
  }
  if(adjuntos.length || todas.length){
    // Donde queda lo que se guarda: se dice aqui, sin volver a pintar el correo.
    buzon.aviso = crea('div', 'guardado');
    pinta_guardado();
    partes.push(buzon.aviso);
  }else buzon.aviso = null;
  if(rico && abierto.remotas && fotos.pide !== llave){
    // Las que estan en internet no se piden solas: pedirlas le dice al remitente que lo has abierto.
    const aviso = crea('div', 'remotas'), ver = boton('', 'Ver imágenes');
    ver.onclick = () => { fotos.pide = llave; pinta_correo(); };
    aviso.append(crea('span', '', (abierto.remotas === 1 ? 'Falta una imagen que está en internet.' : 'Faltan ' + abierto.remotas + ' imágenes que están en internet.')
      + ' Al verlas, quien lo manda puede saber que lo has abierto.'), ver);
    partes.push(aviso);
  }
  // El correo: con su formato, o tal cual, como texto. Nada de lo que traiga se ejecuta.
  if(rico) partes.push(LivCarta.pinta(rico, {
    foto:(img, k) => {
      if(abierto.a_medias){ img.classList.add('m-espera'); return; }
      const i = todas.findIndex(f => f.k === k);
      if(i >= 0){ img.classList.add('m-grande-si'); img.title = 'Clic: verla grande'; img.onclick = () => abre_visor(i); }
      pon_foto(img, img, abierto, k);
    },
    remota:(img, k) => {
      if(fotos.pide === llave) pon_foto(img, img, abierto, 'r' + k);
      else img.classList.add('m-espera');
    },
    enlace:async k => {
      try{ await manos.enlace({n:abierto.n, carpeta:abierto.carpeta, k}); }
      catch(e){ di_guardado(en_llano(e, 'No he podido abrir ese enlace.'), true); }
    },
    escribe:para => escribe_correo({para}),
  }));
  else partes.push(crea('p', 'carta-texto', abierto.texto || '(el correo no trae texto)'));
  if(rico ? abierto.rico_cortado : abierto.cortado) partes.push(crea('p', 'callado', 'El correo es más largo: aquí está el principio.'));
  if(abierto.rico){
    const como = boton('mas forma-de', rico ? 'Ver solo el texto' : 'Ver con su formato');
    como.onclick = () => { buzon.llano = !buzon.llano; pinta_correo(); };
    partes.push(como);
  }
  const contesta = abierto.responde || {}, borrador = !!lista && lista.sitio === 'borradores' && lista.carpeta === abierto.carpeta;
  if(v.pago && !['hecho', 'medias', 'fuera'].includes(v.pago.como)){
    // Un comprobante: se prepara aparte y se ve en su tarjeta, junto a ella.
    const pago = boton('', v.pago.como === 'parece' || v.pago.como === 'asoma' ? 'Registrar este pago' : 'Ver el pago');
    pago.title = 'Leo el comprobante y te preparo el cambio en Monday. No cambia nada hasta que lo apruebes';
    pago.onclick = () => manos.cobro(v.pago.id && v.pago.como !== 'asoma' ? {que:'ver', id:v.pago.id} : {que:'prepara', n:abierto.n, carpeta:abierto.carpeta});
    hacer.append(pago);
  }
  if(v.pedido && v.pedido.clase === 'entrega'){
    const mira_ = boton('', 'Ver qué me consta');
    mira_.title = 'Qué tienes de ese proyecto y para cuándo lo piden. No gasta';
    mira_.onclick = () => manos.pide(v.pedido.id ? {que:'ver', id:v.pedido.id} : {que:'prepara', n:abierto.n, carpeta:abierto.carpeta, clase:'entrega'});
    hacer.append(mira_);
  }else if(v.pedido && v.pedido.como !== 'hecho'){
    // Observaciones o alguien que pide precio: se saca aparte, con sus adjuntos, y se ve en su tarjeta.
    const pide = boton('', v.pedido.clase === 'presupuesto' ? 'Atender el presupuesto' : 'Sacar las observaciones');
    pide.title = 'Leo el correo con sus adjuntos y te preparo las tareas. No se apunta nada hasta tu clic';
    pide.onclick = () => manos.pide(v.pedido.id && v.pedido.como !== 'asoma' ? {que:'ver', id:v.pedido.id} : {que:'prepara', n:abierto.n, carpeta:abierto.carpeta, clase:v.pedido.clase});
    hacer.append(pide);
  }else if(v.pedido && v.pedido.clase === 'observaciones'){
    const pide = boton('', 'Preparar la respuesta');
    pide.title = 'Un documento con cada observación: qué se hizo, en qué lámina y cómo queda';
    pide.onclick = () => manos.pide({que:'ver', id:v.pedido.id});
    hacer.append(pide);
  }
  const extra = [], lee = boton('mas', 'Léemelo'), responde = boton('lleno', borrador ? 'Seguir escribiéndolo' : 'Responder'), resume = boton('mas', 'Resúmelo');
  const cual_es = 'el correo n.º ' + abierto.n + ' de «' + abierto.carpeta + '»';
  lee.onclick = () => manos.di('Léeme ' + cual_es);
  resume.onclick = () => manos.di('Resúmeme ' + cual_es);
  responde.onclick = () => escribe_correo(borrador
    ? {para:contesta.a || '', cc:contesta.todos || '', asunto:abierto.asunto, texto:abierto.texto, cuenta:abierto.cuenta, ...(abierto.rico ? {trozos:abierto.rico} : {}),
       dice:'El borrador de antes sigue en tu carpeta de Borradores.' + (adjuntos.length ? ' Sus adjuntos hay que volver a ponerlos.' : '')}
    : {para:contesta.a || '', asunto:contesta.asunto || '', responde_a:abierto.n, carpeta:abierto.carpeta, cuenta:abierto.cuenta, original:{de:abierto.de, texto:abierto.texto}});
  if(borrador && abierto.a_medias) responde.disabled = true;
  hacer.append(responde);
  if(!borrador){
    if(contesta.todos){
      const todos = boton('mas', 'Responder a todos');
      todos.title = 'Con copia a ' + contesta.todos;
      todos.onclick = () => escribe_correo({para:contesta.a || '', cc:contesta.todos, asunto:contesta.asunto || '', responde_a:abierto.n, carpeta:abierto.carpeta, cuenta:abierto.cuenta, original:{de:abierto.de, texto:abierto.texto}});
      extra.push(todos);
    }
    const dicta = boton('', 'Responder con LIV');
    dicta.title = 'Dile qué contestar: te lo enseña antes de enviarlo';
    dicta.onclick = () => manos.escribe('Responde al ' + cual_es.slice(3) + ' diciendo que ');
    const reenvia = boton('', 'Reenviar'), tarea = boton('', 'Crear tarea');
    reenvia.title = 'El correo entero, con sus adjuntos, a otra persona';
    reenvia.onclick = () => reenvia_correo(abierto);
    if(abierto.a_medias){ reenvia.disabled = true; reenvia.title = 'En cuanto lleguen sus adjuntos'; }
    tarea.title = 'Se abre en tu agenda ya escrita, para ponerle el día';
    tarea.onclick = () => manos.nuevaTarea({texto:sin_re(abierto.asunto) + ' (' + (este ? este.quien : escribe ? escribe.nombre : abierto.de) + ')', proyecto:v.proyecto ? v.proyecto.nombre : ''});
    hacer.append(dicta, reenvia, tarea);
  }
  const borra = boton('mas', 'Borrar');
  borra.title = 'Va a la Papelera de tu buzón. Se puede deshacer.';
  borra.onclick = () => borra_correos([abierto.n], abierto.carpeta);
  hacer.append(...extra, lee, resume, borra);
  if(escribe && escribe.n){
    // Ya es un contacto: a su ficha.
    const ficha = boton('mas', 'Ver su ficha');
    ficha.title = escribe.nombre + ' está en tus contactos';
    ficha.onclick = () => { gente.elegido = escribe.n; pon('contactos'); };
    hacer.append(ficha);
  }else if(escribe){
    // No lo es: se guarda con un clic. El nombre lo puso quien escribe; se ve con su direccion antes de pulsar.
    const guarda = boton('mas', 'Guardar contacto');
    guarda.title = 'Guardar a ' + escribe.nombre + ' (' + escribe.correo + ') en tus contactos';
    guarda.onclick = async () => {
      try{ toma_contactos(await manos.contacto({pon:{nombre:escribe.nombre, correo:escribe.correo}})); trae_correo({}); }
      catch(e){ buzon.dice = en_llano(e, 'No he podido guardarlo.'); buzon.cae = true; pinta_correo(); }
    };
    hacer.append(guarda);
  }
  partes.push(hacer);
  hoja.replaceChildren(...partes);
}

// La hoja para escribir un correo, en el sitio del que se lee.
function escribe_correo(o){ buzon.sale = ''; LivCarta.abre(o); }
const sin_re = t => String(t || '').replace(/^\s*((re|rv|fw|fwd)\s*:\s*)+/i, '');
async function reenvia_correo(a){
  if(LivCarta.a_medias()){ escribe_correo({reenvia:a.n}); return; }        // hay uno a medias: la hoja lo dice
  escribe_correo({asunto:'Fwd: ' + sin_re(a.asunto), reenvia:a.n, carpeta:a.carpeta, cuenta:a.cuenta, dice:'Debajo de lo que escribas va el correo entero.',
    tira:async () => { for(const x of a.adjuntos || []) await manos.quitaAdjunto(x.nombre); }});
  if(!(a.adjuntos || []).length) return;
  try{
    const r = await manos.adjuntosDe(a.n, a.carpeta);
    if(r && r.fuera && r.fuera.length) LivCarta.dice('Debajo va el correo entero. Sin adjuntar: ' + r.fuera.join(', ') + '.', true);
  }catch(e){ LivCarta.dice(en_llano(e, 'No he podido poner sus adjuntos.'), true); }
}
// Contestar a un correo desde fuera de su panel (una tarjeta), con el texto ya escrito.
async function responde(x){
  pon('correo');
  await trae_correo({abre:x.n, carpeta:x.carpeta});
  const suyo = buzon.vista && buzon.vista.abierto;
  if(!suyo || suyo.n !== x.n){ return false; }
  const c = suyo.responde || {};
  escribe_correo({para:c.a || '', asunto:c.asunto || '', texto:x.texto || '', responde_a:x.n, carpeta:suyo.carpeta || x.carpeta, cuenta:suyo.cuenta, dice:x.dice || ''});
  return true;
}
function carta_enviada(texto, borrador, desde){
  const sitio = borrador ? 'borradores' : 'enviados', suya = desde || la_cuenta();
  buzon.sale = texto;
  // Si se esta viendo la carpeta donde ha quedado, que salga ya en la lista.
  if(la_carpeta() === sitio && la_cuenta() === suya) return trae_correo({sitio:la_carpeta()});
  // Y si no, la copia de esa carpeta ya es vieja: con la nueva, el que se acaba de contestar deja de estar «por responder».
  delete buzon.listas[clave_de(sitio, suya)];
  pinta_correo();
  if(buzon.vista) return de_antemano(buzon.vista).then(() => { if(cual() === 'correo') pinta_correo(); });
}

// Lo que se ha guardado o abierto, y donde. Se escribe en su sitio sin repintar el correo entero.
function pinta_guardado(){
  const en = buzon.aviso, g = buzon.guardado;
  if(!en) return;
  en.hidden = !g;
  en.classList.toggle('cae', !!(g && g.cae));
  if(!g){ en.replaceChildren(); return; }
  const partes = [crea('span', '', g.texto)];
  if(g.carpeta){
    const abre = boton('', 'Abrir carpeta');
    abre.title = g.carpeta;
    abre.onclick = async () => {
      try{ await (g.proyecto ? manos.proyectoAbre(g.proyecto, 'Recibidos por correo') : manos.carpeta()); }
      catch(e){ di_guardado(en_llano(e, 'No he podido abrir la carpeta.'), true); }
    };
    partes.push(abre);
  }
  en.replaceChildren(...partes);
}
function di_guardado(texto, cae, carpeta, proyecto){
  buzon.guardado = {texto, cae:!!cae, carpeta:carpeta || '', proyecto:proyecto || 0};
  pinta_guardado();
  if(visor.i >= 0) pinta_visor();
}
// Un clic en «Abrir» o en «Guardar»: el archivo va a Documentos\LIV\Adjuntos y, si se pide, se abre.
async function toma_pieza(pide, nombre){
  const abierto = buzon.vista && buzon.vista.abierto, llave = fotos.llave;
  if(!abierto) return;
  di_guardado((pide.abre ? 'Abriendo «' : 'Guardando «') + nombre + '»…');
  let hecho;
  try{ hecho = await manos.adjunto({n:abierto.n, carpeta:abierto.carpeta, ...pide}); }
  catch(e){ if(fotos.llave === llave) di_guardado(en_llano(e, 'No he podido guardarlo.'), true); return; }
  if(fotos.llave !== llave || !hecho) return;
  di_guardado((hecho.abierto ? 'Abierto' : hecho.estaba ? 'Ya estaba guardado' : 'Guardado') + ': «' + hecho.nombre + '», en ' + hecho.carpeta + '.',
              false, hecho.carpeta);
}
async function guarda_todos(proyecto){
  const abierto = buzon.vista && buzon.vista.abierto, llave = fotos.llave;
  if(!abierto) return;
  const los = (abierto.adjuntos || []).filter(a => a.guarda), mal = [];
  let bien = 0, donde = '';
  di_guardado('Guardando ' + los.length + ' archivos…');
  for(const a of los){
    try{ const hecho = await manos.adjunto({n:abierto.n, carpeta:abierto.carpeta, adjunto:a.i, ...(proyecto ? {proyecto} : {})}); bien++; donde = hecho.carpeta; }
    catch(e){ mal.push(a.nombre); }
    if(fotos.llave !== llave) return;
  }
  di_guardado((bien ? (bien === 1 ? 'Guardado 1 archivo' : 'Guardados ' + bien + ' archivos') + ' en ' + donde + '.' : '')
              + (mal.length ? (bien ? ' ' : '') + 'No he podido con: ' + mal.join(', ') + '.' : ''), !bien, donde, proyecto);
}

// Las imagenes. Se piden de una en una y se guardan mientras se vea ese correo; al cambiar, se sueltan.
function suelta_fotos(){
  for(const k of Object.keys(fotos.urls)) manos.suelta(fotos.urls[k]);
  fotos.urls = {}; fotos.rotas = {}; fotos.pide = '';
}
function pon_foto(img, marco, cual, k){
  const llave = fotos.llave;
  const rota = () => {
    fotos.rotas[k] = true;
    marco.classList.toggle('rota', true);
    marco.title = 'Esta imagen no se puede mostrar.' + (marco.alt ? ' ' + marco.alt : '');
    if(visor.i >= 0) pinta_visor();
  };
  img.onerror = rota;
  if(fotos.rotas[k]){ rota(); return; }
  if(fotos.urls[k]){ img.src = fotos.urls[k]; return; }
  // Las de internet van en tres filas: una que tarda no para a las demas.
  const suelta = typeof k === 'string', fila = suelta ? Number(k.slice(1)) % 3 : -1;
  const espera = suelta ? fotos.colas[fila] || Promise.resolve() : fotos.cola;
  const vuelta = espera.then(async () => {
    if(fotos.llave !== llave) return;                    // ya se ve otro correo
    if(!fotos.urls[k] && !fotos.rotas[k]){
      let url;
      try{ url = suelta ? await manos.remota({n:cual.n, carpeta:cual.carpeta, k:Number(k.slice(1))}) : await manos.imagen({n:cual.n, carpeta:cual.carpeta, k}); }
      catch(e){ if(fotos.llave === llave) rota(); return; }
      if(fotos.llave !== llave){ manos.suelta(url); return; }
      fotos.urls[k] = url;
    }
    if(fotos.rotas[k]){ rota(); return; }
    img.src = fotos.urls[k];
    if(visor.i >= 0) pinta_visor();
  });
  if(suelta) fotos.colas[fila] = vuelta; else fotos.cola = vuelta;
}
// La imagen en grande, encima de todo. Las flechas pasan a la de al lado.
const las_fotos = () => (buzon.vista && buzon.vista.abierto && buzon.vista.abierto.imagenes) || [];
function abre_visor(i){
  const lista = las_fotos();
  if(!lista.length) return;
  visor.i = ((i % lista.length) + lista.length) % lista.length;
  if(buzon.guardado && !buzon.guardado.cae){ buzon.guardado = null; pinta_guardado(); }
  pinta_visor();
}
function pinta_visor(){
  const lista = las_fotos(), f = lista[visor.i], caja = $('visor'), img = $('visorFoto');
  if(!f){ cierra_visor(); return; }
  caja.hidden = false;
  $('visorNombre').textContent = f.nombre + (lista.length > 1 ? ' · ' + (visor.i + 1) + ' de ' + lista.length : '');
  $('visorAntes').hidden = $('visorDespues').hidden = lista.length < 2;
  const url = fotos.urls[f.k], rota = !!fotos.rotas[f.k];
  caja.classList.toggle('rota', rota);
  img.hidden = rota || !url;
  img.alt = f.nombre;
  if(url && !rota && img.src !== url) img.src = url;
  $('visorDice').textContent = (buzon.guardado && buzon.guardado.texto) || (rota ? '' : url ? '' : 'Cargando la imagen…');
}
function cierra_visor(){
  const estaba = visor.i >= 0;
  visor.i = -1;
  $('visor').hidden = true;
  return estaba;
}
function del_visor(pide){
  const f = las_fotos()[visor.i];
  if(f) toma_pieza({foto:f.k, ...pide}, f.nombre);
}

/* ---------- los contactos ---------- */
// La gente con la que trabajas. La lista entera llega de este PC; buscar, elegir, guardar y borrar
// se hace aqui y no pasa por Claude. `elegido` es el n.o del contacto que ensena la ficha, o 0
// si la ficha esta en blanco para apuntar a alguien nuevo.
const gente = {vista:null, elegido:null, busca:'', dice:'', pintado:'', ultimo:null, borra:0, reloj:0, pedido:0, pidiendo:0, fija:0,
               ver:'personas', entera:false, forma:false, antes:0, hoja:'resumen'};
const CAMPOS = [['pNombre', 'nombre'], ['pCorreo', 'correo'], ['pTelefono', 'telefono'], ['pEmpresa', 'empresa'], ['pNota', 'nota']];
const sin_tildes = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
// Lo que no vale se dice junto al dato, en llano: sin el codigo que el puente le cuelga al final.
const en_llano = (e, si_no) => String((e && e.message) || si_no).replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const el_elegido = () => (gente.vista && gente.elegido && gente.vista.contactos.find(c => c.n === gente.elegido)) || null;
function toma_contactos(visto){
  if(!visto || !Array.isArray(visto.contactos)) return;
  gente.vista = visto;
  // Al que LIV acaba de mirar o de apuntar se le ensena elegido. Si se viene de un clic en una
  // persona (en la ficha de un proyecto), manda ese clic.
  if(gente.fija){ gente.elegido = gente.fija; gente.fija = 0; gente.forma = false; gente.ver = 'personas'; }
  else if(visto.ultimo && visto.ultimo !== gente.ultimo){ gente.elegido = visto.ultimo; gente.forma = false; gente.ver = 'personas'; }
  gente.ultimo = visto.ultimo || null;
  // Si el elegido ya no esta (se borro), el primero. La ficha en blanco (0) se respeta mientras haya alguien.
  if(!(gente.elegido === 0 && visto.contactos.length) && !visto.contactos.some(c => c.n === gente.elegido))
    gente.elegido = visto.contactos.length ? visto.contactos[0].n : 0;
  pinta_contactos();
}
async function trae_contactos(){
  const pedido = ++gente.pedido;
  let visto;
  gente.pidiendo++;
  try{ visto = await manos.escena({cual:'contactos'}); }
  catch(e){ return; }                            // sin respuesta se queda lo que habia
  finally{ gente.pidiendo--; }
  if(pedido === gente.pedido) toma_contactos(visto);
}
// Un clic que cambia los contactos. Lo que no vale (una direccion mal escrita, un nombre repetido) se dice en la ficha.
async function manda_contacto(cuerpo){
  // Lo que se pidio antes de este clic ya no vale: llegaria contando como estaban las cosas antes de guardar.
  const pedido = ++gente.pedido;
  gente.dice = '';
  try{
    const visto = await manos.contacto(cuerpo);
    gente.forma = false;
    gente.pintado = '';                          // la ficha se vuelve a llenar con lo guardado, ya limpio
    if(pedido === gente.pedido) toma_contactos(visto);
    else trae_contactos();                       // otra peticion se cruzo por medio: se pide como ha quedado todo
    return true;
  }catch(e){
    gente.dice = en_llano(e, 'No he podido guardarlo.');
    pinta_persona();
    return false;
  }
}
function elige(n){
  // El segundo clic sobre la que ya se ve abre su ficha entera.
  if(n && (n === gente.elegido && !gente.forma || LivCelular.si())){ gente.entera = true; if(n !== gente.elegido) gente.hoja = 'resumen'; }
  else{ gente.entera = false; gente.hoja = 'resumen'; }
  if(!n) gente.antes = gente.elegido;                // «Cancelar» vuelve a quien se estaba viendo
  gente.forma = !n; gente.elegido = n; gente.dice = ''; gente.borra = 0;
  pinta_contactos();
}
function pinta_contactos(){
  const v = gente.vista, todos = (v && v.contactos) || [];
  const palabras = sin_tildes(gente.busca).split(' ').filter(Boolean);
  const son = !palabras.length ? [...todos] : todos.filter(c => {
    const texto = sin_tildes([c.nombre, c.empresa, c.correo, c.telefono, c.nota, ...(c.proyectos || []).flatMap(p => [p.nombre, p.codigo])].join(' '));
    return palabras.every(p => texto.includes(p));
  });
  son.sort((a, b) => !!b.favorito - !!a.favorito);              // arriba los favoritos; lo demas, como venia
  $('genteCuenta').textContent = palabras.length ? son.length + ' de ' + todos.length : todos.length ? String(todos.length) : '';
  $('gente').replaceChildren(...(son.length ? son.map(c => {
    const li = crea('li', 'carta' + (c.n === gente.elegido ? ' elegida' : '')), datos = crea('div', 'de');
    li.tabIndex = 0;
    datos.append(crea('b', '', c.nombre), crea('span', 'que', [c.empresa, c.correo || c.telefono].filter(Boolean).join(' · ') || 'sin correo'));
    li.append(crea('span', 'sigla', siglas(c.nombre)), datos);
    if(c.favorito){ const e = crea('i', 'ge-fija', '★'); e.title = 'Favorito'; li.append(e); }
    li.onclick = () => elige(c.n);
    li.onkeydown = e => { if(e.key === 'Enter') elige(c.n); };
    li.opciones = () => [['Ver su ficha', li.onclick], ...(c.correo ? [['Escribirle un correo', () => { pon('correo'); escribe_correo({para:c.correo}); }], ['Copiar su correo', () => LivMenu.copia(c.correo)]] : []),
      ...(c.telefono ? [['Copiar su teléfono', () => LivMenu.copia(c.telefono)]] : [])];
    return li;
  }) : [vacio(!v ? 'Mirando los contactos…' : todos.length ? 'Nadie encaja con «' + gente.busca.trim() + '».'
                : 'Aún no hay nadie. Añádelo aquí al lado, o dímelo: «apunta a Luis Ortega, de Hidrotec».')]));
  // Quien te ha escrito y aun no esta. El nombre lo puso quien escribe: va como texto, con su direccion a la vista.
  const propone = (v && Array.isArray(v.sugeridos) && v.sugeridos) || [];
  $('sugeridos').replaceChildren(...(propone.length ? propone.map(s => {
    const li = crea('li', 'carta propuesta'), datos = crea('div', 'de'), guarda = boton('pon', 'Añadir');
    datos.append(crea('b', '', s.nombre), crea('span', 'que', s.correo));
    guarda.title = 'Guardar a ' + s.nombre + ' (' + s.correo + ') en tus contactos';
    guarda.onclick = () => manda_contacto({pon:{nombre:s.nombre, correo:s.correo}});
    li.title = s.nombre + ' · ' + s.correo;
    li.append(crea('span', 'sigla', siglas(s.nombre)), datos, guarda);
    return li;
  }) : [vacio('Quien te escriba y no esté en tus contactos saldrá aquí, para guardarlo con un clic.')]));
  pinta_persona();
}
function pinta_persona(){
  const c = el_elegido(), nueva = !c && (gente.elegido === 0 && !!gente.vista);
  LivGente.lista(gente.vista, gente, null, siglas);
  LivGente.persona(c, gente, siglas, llego);
  $('persona').hidden = !nueva && !(c && gente.forma);
  if(gente.entera && c && !gente.forma) $('directorio').dataset.entera = 'si'; else delete $('directorio').dataset.entera;
  $('personaCancela').hidden = !(gente.vista && gente.vista.contactos.length);
  const firma = c ? JSON.stringify([c.n].concat(CAMPOS.map(([, campo]) => c[campo]))) : 'nueva';
  // Lo que estas escribiendo no se pisa: la ficha solo se rellena al cambiar de persona o al guardar.
  if(firma !== gente.pintado){
    gente.pintado = firma;
    for(const [id, campo] of CAMPOS) $(id).value = c ? c[campo] || '' : '';
  }
  $('personaSigla').textContent = c ? siglas(c.nombre) : '+';
  $('personaNombre').textContent = c ? c.nombre : 'Nueva persona';
  $('personaDe').textContent = c ? [c.empresa, c.nota].filter(Boolean).join(' · ') || c.correo || c.telefono || 'Sin más datos todavía.'
    : 'Su nombre basta; con el correo, podré escribirle cuando me digas «mándale esto a…».';
  $('personaGuarda').textContent = c ? 'Guardar' : 'Añadir';
  // Lo ultimo que te ha escrito, de lo que ya se ha visto en el correo: un clic lo abre en su panel.
  // El asunto lo puso quien escribe: entra como texto.
  const suyos = (c && Array.isArray(c.correos) && c.correos) || [];
  $('personaSuyos').hidden = !suyos.length;
  $('personaUltimos').replaceChildren(...suyos.map(m => {
    const li = crea('li', m.leido ? '' : 'nueva');
    const abre = () => { pon('correo'); trae_correo({abre:m.n, carpeta:m.carpeta}); };
    li.tabIndex = 0;
    li.title = 'Abrir este correo';
    li.append(crea('b', '', m.asunto || '(sin asunto)'), crea('em', '', (m.leido ? '' : 'sin leer · ') + llego(m)));
    li.onclick = abre;
    li.onkeydown = e => { if(e.key === 'Enter') abre(); };
    return li;
  }));
  if(!c) $('personaEscribe').hidden = $('personaCorreos').hidden = $('personaCita').hidden = true;
  $('personaBorra').hidden = !c;
  $('personaBorra').textContent = c && gente.borra === c.n ? '¿Seguro? Pulsa otra vez' : 'Borrar';
  for(const id of ['personaDice', 'geDice']){ $(id).textContent = gente.dice; $(id).hidden = !gente.dice; }
}
function guarda_persona(e){
  e.preventDefault();
  const c = el_elegido(), campos = {};
  for(const [id, campo] of CAMPOS) campos[campo] = String($(id).value || '').trim();
  if(!campos.nombre){ gente.dice = 'Hace falta su nombre.'; pinta_persona(); $('pNombre').focus(); return; }
  manda_contacto(c ? {n:c.n, cambia:campos} : {pon:campos});
}
// Borrar pide dos clics seguidos: un contacto no se pierde por un dedo que se va.
function borra_persona(){
  const c = el_elegido();
  if(!c) return;
  clearTimeout(gente.reloj);
  if(gente.borra !== c.n){
    gente.borra = c.n;
    gente.reloj = setTimeout(() => { gente.borra = 0; pinta_persona(); }, 4000);
    pinta_persona();
    return;
  }
  gente.borra = 0;
  manda_contacto({n:c.n, quita:true});
}

/* ---------- los proyectos ---------- */
// Cada obra o encargo con lo suyo: lo pendiente, su bitacora, las citas que lo nombran, su gente y su
// carpeta. La lista y la ficha llegan de este PC; lo que se hace aqui con un clic se guarda en el y
// no pasa por Claude. La ficha que se ve es la que mando el servidor, y cada clic dice su proyecto
// por su numero. `nueva` es el formulario en blanco; `forma`, el formulario a la vista.
const obras = {vista:null, elegido:null, vez:null, busca:'', dice:'', forma:false, nueva:false, pintado:'',
               borra:'', reloj:0, pedido:0, pidiendo:0, eligiendo:false, carpetas:null, carpetasDice:'', carpetasPedido:0,
               gentePintada:'', entera:false, hoja:'resumen', donde:'desarrollo', empresa:'', cliente:'', clientes:'', dinero:null};
const O_CAMPOS = [['oNombre', 'nombre'], ['oCliente', 'cliente'], ['oCodigo', 'codigo'], ['oEntrega', 'entrega'],
                  ['oEstado', 'estado'], ['oNota', 'nota'], ['oEmpresa', 'empresa']];
// Sin ningun proyecto apuntado, o al pulsar «Nuevo», la ficha es el formulario en blanco.
const en_blanco = () => obras.nueva || !(obras.vista && obras.vista.ficha);
const la_obra = () => en_blanco() ? null : obras.vista.ficha;
const falta = dias => dias === 0 ? 'hoy' : dias === 1 ? 'mañana' : dias === -1 ? 'ayer'
  : dias > 0 ? 'en ' + dias + ' días' : 'hace ' + (-dias) + ' días';
function toma_proyectos(visto){
  if(!visto || !Array.isArray(visto.proyectos)) return;
  const antes = obras.vista && obras.vista.ficha, f = visto.ficha || null;
  // Si LIV acaba de tocar uno, se ensena ese entero, no la lista.
  if(f && obras.vez !== null && visto.vez !== obras.vez && !f.solo_monday) obras.entera = true;
  obras.vista = visto;
  obras.vez = visto.vez;
  // Otro proyecto a la vista: lo que se hacia con el anterior (editarlo, elegirle carpeta) se deja.
  if(!f || !antes || antes.n !== f.n){
    obras.borra = '';
    cierra_carpetas();
    if(!obras.nueva) obras.forma = false;
    if(f && f.donde) obras.donde = f.donde;
    if(f && obras.hoja === 'finanzas') obras.hoja = 'resumen';
  }
  obras.elegido = f ? f.n : 0;
  pinta_proyectos();
}
async function trae_proyectos(){
  const pedido = ++obras.pedido;
  let visto;
  obras.pidiendo++;
  // `visto` es la ultima vez que la ventana supo que proyecto habia tocado LIV: si ha tocado otro, llega ese.
  try{ visto = await manos.escena({cual:'proyectos', n:obras.elegido || undefined, visto:obras.vez !== null ? obras.vez : obras.elegido ? 'clic' : undefined}); }
  catch(e){ return; }                            // sin respuesta se queda lo que habia
  finally{ obras.pidiendo--; }
  if(pedido === obras.pedido) toma_proyectos(visto);
}
// Un clic que cambia un proyecto. Lo que no vale (un nombre repetido, una carpeta que no sirve) se dice
// en la ficha. Con `cierra`, al guardarse se vuelve del formulario a la ficha.
async function manda_proyecto(cuerpo, cierra){
  // Lo que se pidio antes de este clic ya no vale: llegaria contando como estaban las cosas antes de guardar.
  const pedido = ++obras.pedido;
  obras.dice = '';
  try{
    const visto = await manos.proyecto(cuerpo);
    obras.carpetasDice = '';
    if(cierra){ obras.nueva = false; obras.forma = false; obras.pintado = ''; }
    if(pedido === obras.pedido) toma_proyectos(visto);
    else trae_proyectos();                       // otra peticion se cruzo por medio: se pide como ha quedado todo
    manos.refresca();                            // la cuenta de la pestana y la tarjeta de tareas, al dia
    return true;
  }catch(e){
    obras.dice = en_llano(e, 'No he podido guardarlo.');
    pinta_obra();
    return false;
  }
}
function elige_obra(n){
  const ya = !obras.nueva && obras.vista && obras.vista.ficha && obras.vista.ficha.n === n;
  obras.nueva = false; obras.forma = false; obras.dice = ''; obras.borra = '';
  cierra_carpetas();
  obras.elegido = n;
  if(LivCelular.si()) obras.entera = true;       // en un telefono no hay sitio al lado: se abre
  if(!ya) obras.hoja = 'resumen';
  pinta_proyectos();                             // el elegido se marca ya; su ficha llega enseguida
  if(!ya) trae_proyectos();
}
// Lo que no se puede deshacer pide dos clics seguidos: no se pierde por un dedo que se va.
function dos_clics(llave, hacer){
  clearTimeout(obras.reloj);
  if(obras.borra !== llave){
    obras.borra = llave;
    obras.reloj = setTimeout(() => { obras.borra = ''; pinta_obra(); }, 4000);
    pinta_obra();
    return;
  }
  obras.borra = '';
  hacer();
}
function pinta_proyectos(){
  const v = obras.vista, entera = obras.entera || obras.nueva || obras.forma || !!(v && !v.proyectos.length);
  $('cartera').hidden = entera;
  $('obraEntera').hidden = !entera;
  $('obraNueva').hidden = entera;
  LivCartera.lista(v, {...obras, elegido:obras.nueva ? 0 : obras.elegido});
  LivCartera.previa(obras.vista && obras.vista.ficha && obras.vista.ficha.n === obras.elegido ? obras.vista.ficha : null, obras);
  pinta_obra();
}
function entra_obra(){ obras.entera = true; obras.carpetasDice = ''; pinta_proyectos(); }
function hoja_obra(cual){
  obras.hoja = cual;
  const f = la_obra();
  if(cual === 'finanzas' && f && (!obras.dinero || obras.dinero.n !== f.n)) trae_dinero(f.n);
  pinta_obra();
}
// Las finanzas se piden a Monday al abrir su hoja, y no antes.
async function trae_dinero(n){
  const m = obras.dinero = {n, d:null, mal:''};
  pinta_obra();
  try{ m.d = await manos.escena({cual:'proyectos', finanzas:n}); }
  catch(e){ m.mal = en_llano(e, 'No he podido mirarlo en Monday.'); }
  if(obras.dinero === m) pinta_obra();
}
function pinta_obra(){
  const f = la_obra(), forma = obras.forma || !f;
  $('obraVista').hidden = forma;
  $('obraForma').hidden = !forma;
  if(forma) pinta_forma(f);
  else{ pinta_ficha(f); LivCartera.ficha(f, obras); }
  pinta_lado(f);
}
// Una tarea del proyecto: su casilla, lo que dice, el boton de borrarla y, debajo, para cuando es.
function fila_obra(t){
  const li = fila_tarea(t, true), quita = boton('quita', '×');
  quita.title = 'Borrar esta tarea';
  quita.setAttribute('aria-label', 'Borrar «' + t.texto + '»');
  quita.onclick = e => { e.stopPropagation(); manos.tarea({n:t.n, quita:true}); };
  li.append(quita);
  const datos = crea('span', 'datos');
  if(t.prioridad === 'alta' && !t.hecha) datos.append(crea('b', 'nivel alta', 'Alta'));
  if(t.plazo && !t.hecha){
    datos.append(crea('em', '', typeof t.dias === 'number' && t.dias < -1 ? 'vencida ' + t.plazo : t.plazo));
  }
  if(t.salta) datos.append(crea('span', 'salta', 'aviso ' + t.salta));
  if(datos.children.length) li.append(datos);
  return li;
}
function pinta_ficha(f){
  const dias = typeof f.dias === 'number' ? f.dias : null, vivo = f.estado === 'activo';
  $('obraNombre').textContent = f.nombre;
  $('obraDe').textContent = [LivEmpresas.nombre(f), LivEmpresas.logo(f) && 'formato ' + LivEmpresas.logo(f), f.cliente, LivEmpresas.codigo(f)].filter(Boolean).join(' · ') || 'Sin cliente apuntado.';
  $('obraQue').textContent = f.nota || '';
  $('obraQue').hidden = !f.nota;
  $('obraEstado').textContent = mayuscula(f.estado_dice || '');
  $('obraEstado').dataset.estado = f.estado;
  const entrega = $('obraEntrega');
  entrega.textContent = !f.entrega ? 'Sin fecha de entrega.'
    : f.estado === 'cerrado' ? 'Se entregaba el ' + f.entrega_larga + '.'
    : dias !== null && dias < 0 ? 'La entrega era el ' + f.entrega_larga + ' · ' + falta(dias)
    : 'Entrega el ' + f.entrega_larga + (dias === null ? '' : ' · ' + falta(dias));
  entrega.classList.toggle('tarde', vivo && dias !== null && dias < 0);
  entrega.classList.toggle('pronto', vivo && dias !== null && dias >= 0 && dias <= 7);
  $('obraDice').textContent = obras.dice;
  $('obraDice').hidden = !obras.dice;
  // Lo pendiente, lo mas urgente primero; debajo, tachado, lo ultimo que se hizo.
  const pendientes = f.tareas || [], hechas = f.hechas || [];
  $('obraTareasCuenta').textContent = [pendientes.length ? String(pendientes.length) : '',
                                       f.vencidas ? cuantas(f.vencidas, 'vencida', 'vencidas') : ''].filter(Boolean).join(' · ');
  $('obraTareas').replaceChildren(...(pendientes.length || hechas.length ? [...pendientes, ...hechas].map(fila_obra)
    : [vacio('Nada pendiente. Añádelo arriba, o dímelo: «apunta en ' + f.nombre + ' que hay que pedir el presupuesto».')]));
  // La bitacora, lo ultimo arriba. Lo que dice una nota entra como texto.
  const notas = f.bitacora || [];
  $('obraNotasCuenta').textContent = f.notas ? String(f.notas) : '';
  const filas = notas.map(a => {
    if(a.reunion) return una_reunion(a);
    const llave = 'nota' + a.k, seguro = obras.borra === llave;
    const li = crea('li', 'apunte'), quita = boton('quita' + (seguro ? ' seguro' : ''), seguro ? '¿quitar?' : '×');
    quita.title = 'Quitar esta nota de la bitácora';
    quita.setAttribute('aria-label', 'Quitar la nota de ' + a.cuando);
    quita.onclick = () => dos_clics(llave, () => manda_proyecto({n:f.n, nota_quita:a.k}));
    li.append(crea('em', '', a.cuando), crea('span', 'que', a.texto), quita);
    return li;
  });
  if(f.notas > notas.length) filas.push(vacio('y ' + (f.notas - notas.length) + ' más antiguas, guardadas'));
  $('obraNotas').replaceChildren(...(filas.length ? filas
    : [vacio('Lo que pasa y lo que se decide, con su fecha. Escríbelo arriba, o dímelo: «apunta en la bitácora de ' + f.nombre + ' que el cliente aprobó el cambio».')]));
}
// Una reunion grabada, entre las notas y con su dia: al pulsarla se abre su acta.
function una_reunion(a){
  const li = crea('li', 'apunte de-reunion'), b = boton('', undefined);
  b.append(crea('b', '', 'Reunión: ' + a.titulo), crea('span', '', a.texto));
  b.title = 'Abrir su acta';
  b.onclick = () => { pon('reuniones'); LivReuniones.elige(a.reunion); };
  li.append(crea('em', '', a.cuando), b);
  return li;
}
function pinta_forma(f){
  const firma = f ? JSON.stringify([f.n, f.suya].concat(O_CAMPOS.map(([, campo]) => f[campo]))) : 'nueva';
  // Lo que estas escribiendo no se pisa: el formulario solo se rellena al abrirlo o si el proyecto cambia.
  if(firma !== obras.pintado){
    obras.pintado = firma;
    LivEmpresas.elige($('oEmpresa'), '');
    for(const [id, campo] of O_CAMPOS) $(id).value = f ? f[campo === 'empresa' ? 'suya' : campo] || '' : campo === 'estado' ? 'activo' : campo === 'empresa' && obras.empresa !== LivEmpresas.SIN ? obras.empresa : '';
  }
  $('obraFormaTitulo').textContent = f ? 'Editar «' + f.nombre + '»' : 'Proyecto nuevo';
  $('oEmpresaFila').hidden = !LivEmpresas.hay();
  $('oEstadoFila').hidden = !f;                  // uno nuevo nace en marcha
  $('obraGuarda').textContent = f ? 'Guardar' : 'Apuntar';
  $('obraCancela').hidden = !(obras.vista && obras.vista.ficha);      // sin ninguno apuntado no hay a donde volver
  $('obraBorra').hidden = !f;
  $('obraBorra').textContent = f && obras.borra === 'obra' ? '¿Seguro? Pulsa otra vez' : 'Borrar';
  $('obraFormaDice').textContent = obras.dice;
  $('obraFormaDice').hidden = !obras.dice;
}
function guarda_obra(e){
  e.preventDefault();
  const f = la_obra(), campos = {};
  for(const [id, campo] of O_CAMPOS) campos[campo] = String($(id).value || '').trim();
  if(!campos.nombre){ obras.dice = 'Hace falta el nombre del proyecto.'; pinta_obra(); $('oNombre').focus(); return; }
  if(campos.empresa === ((f && f.suya) || '')) delete campos.empresa;        // lo que ya se sabía no pasa a ser algo dicho
  if(f) manda_proyecto({n:f.n, cambia:campos}, true);
  else{ delete campos.estado; manda_proyecto({pon:campos}, true); }
}
// Anadir una tarea o una nota desde su casilla. Si falla, lo escrito se queda para corregirlo.
async function anade_obra(e, id, que){
  e.preventDefault();
  const f = la_obra(), campo = $(id), texto = String(campo.value || '').trim();
  if(!f || !texto) return;
  if(await manda_proyecto({n:f.n, [que]:texto}) && String(campo.value || '').trim() === texto) campo.value = '';
}
function pinta_lado(f){
  const v = obras.vista;
  // Las citas que lo nombran. Un clic abre su ficha, como en la agenda.
  const citas = (f && f.citas) || [];
  $('obraCitasCuenta').textContent = citas.length ? String(citas.length) : '';
  $('obraCitas').replaceChildren(...(citas.length ? citas.map(c => {
    const li = crea('li');
    li.tabIndex = 0;
    li.title = (c.dicho || c.titulo) + ' · clic: abrirla';
    li.append(crea('em', '', c.cuando + (c.hora ? ' · ' + c.hora : '')), crea('span', 'que', c.titulo + (c.lugar ? ' · ' + c.lugar : '')));
    li.onclick = () => manos.cita(c.n, c.dia);
    li.onkeydown = e => { if(e.key === 'Enter') li.onclick(); };
    return li;
  }) : [vacio(f ? 'Ninguna cita próxima lo nombra. Si su título dice el proyecto, sale aquí: «apunta una reunión de ' + f.nombre + ' el jueves a las 10».'
                : 'Las citas que nombren el proyecto saldrán aquí.')]));
  // Su gente: contactos tuyos. Un clic lleva a su ficha; el aspa lo saca del proyecto, no de tus contactos.
  const suya = (f && f.gente) || [], todos = (v && Array.isArray(v.contactos) && v.contactos) || [];
  const dentro = suya.map(c => c.n), libres = todos.filter(c => !dentro.includes(c.n));
  $('obraGenteCuenta').textContent = suya.length ? String(suya.length) : '';
  $('obraGente').replaceChildren(...(suya.length ? suya.map(c => {
    const li = crea('li', 'carta'), datos = crea('div', 'de'), quita = boton('quita', '×');
    const ve = () => { gente.fija = c.n; elige(c.n); pon('contactos'); };
    li.tabIndex = 0;
    li.title = 'Ver a ' + c.nombre + ' en tus contactos';
    datos.append(crea('b', '', c.nombre), crea('span', 'que', [c.empresa, c.nota].filter(Boolean).join(' · ') || c.correo || c.telefono || 'sin más datos'));
    quita.title = 'Quitar a ' + c.nombre + ' de este proyecto. Sigue en tus contactos.';
    quita.setAttribute('aria-label', 'Quitar a ' + c.nombre + ' de este proyecto');
    quita.onclick = e => { e.stopPropagation(); manda_proyecto({n:f.n, gente_quita:c.n}); };
    li.append(crea('span', 'sigla', siglas(c.nombre)), datos, quita);
    li.onclick = ve;
    li.onkeydown = e => { if(e.key === 'Enter' && e.target === li) ve(); };
    return li;
  }) : [vacio(!f ? 'Quien trabaje en el proyecto saldrá aquí.'
              // El ejemplo se dice con alguien que si esta en tus contactos: asi la frase sirve tal cual.
              : libres.length ? 'Nadie todavía. Añade aquí abajo a quien trabaja en él, o dímelo: «pon a ' + libres[0].nombre + ' en ' + f.nombre + '».'
              : 'Nadie todavía. Se añade desde tus contactos, y aún no hay ninguno apuntado.')]));
  const mas = $('obraGenteMas');
  const firma = JSON.stringify([f ? f.n : 0, todos.length, libres.map(c => [c.n, c.nombre, c.empresa])]);
  mas.hidden = !f || !!f.solo_monday;
  mas.disabled = !libres.length;
  // La lista solo se rehace si ha cambiado: no se cierra mientras la tienes desplegada.
  if(firma !== obras.gentePintada){
    obras.gentePintada = firma;
    const primera = crea('option', '', !todos.length ? 'Aún no hay nadie en tus contactos'
      : libres.length ? 'Añadir a alguien de tus contactos…' : 'Ya está toda tu gente');
    primera.value = '';
    mas.replaceChildren(primera, ...libres.map(c => {
      const o = crea('option', '', c.nombre + (c.empresa ? ' · ' + c.empresa : ''));
      o.value = String(c.n);
      return o;
    }));
    mas.value = '';
  }
  // Su carpeta: lo ultimo que se ha tocado en ella. Un clic abre el archivo con el programa de este PC.
  const vale = !!(f && f.carpeta && f.carpeta_vale), eligiendo = obras.eligiendo && !!f;
  $('obraCarpetaDonde').textContent = f && f.carpeta ? String(f.carpeta).split(/[\\/]/).filter(Boolean).pop() || f.carpeta : '';
  $('obraCarpetaDonde').title = (f && f.carpeta) || '';
  const cae = !!obras.carpetasDice || !!(f && f.carpeta && !f.carpeta_vale && !eligiendo);
  const aviso = obras.carpetasDice || (!f ? 'Cuando lo apuntes, podrás darle su carpeta.'
    : eligiendo ? ''
    : f.solo_monday ? 'Tráelo a LIV para darle su carpeta.'
    : !f.carpeta ? 'Sin carpeta todavía. Dale la suya y aquí verás lo último que se ha tocado en ella.'
    : !f.carpeta_vale ? f.carpeta_dice || 'Esa carpeta ya no está donde estaba.' : '');
  $('obraCarpetaDice').textContent = aviso;
  $('obraCarpetaDice').hidden = !aviso;
  $('obraCarpetaDice').classList.toggle('cae', cae);
  const archivos = (vale && f.archivos) || [];
  const filas = archivos.map(a => {
    const li = crea('li', 'carta'), datos = crea('div', 'de'), cuando = crea('em', '', llego({momento:a.cuando}));
    const abre = () => abre_obra(a.rel);
    li.tabIndex = 0;
    li.title = a.rel + ' · ' + a.kb + ' KB · ' + a.fecha + ' · clic: abrirlo';
    datos.append(crea('b', '', a.nombre), crea('span', 'que', a.donde || 'en la carpeta del proyecto'));
    cuando.title = a.fecha;
    li.append(datos, cuando);
    li.onclick = abre;
    li.onkeydown = e => { if(e.key === 'Enter') abre(); };
    return li;
  });
  if(vale && !archivos.length) filas.push(vacio('La carpeta está vacía.'));
  if(vale && archivos.length && f.archivos_todos === false) filas.push(vacio('Es una carpeta grande: puede haber otros más recientes que no he llegado a mirar.'));
  $('obraArchivos').replaceChildren(...filas);
  $('obraArchivos').hidden = eligiendo || !vale;
  $('obraCarpetaHacer').hidden = eligiendo || !f || !!f.solo_monday;
  $('obraCarpetaAbre').hidden = !vale;
  $('obraCarpetaElige').textContent = f && f.carpeta ? 'Cambiar' : 'Elegir carpeta';
  $('obraCarpetaQuita').hidden = !(f && f.carpeta);
  $('obraElige').hidden = !eligiendo;
  if(eligiendo) pinta_carpetas();
}
// Elegir la carpeta de un proyecto: se anda por las de tu carpeta de usuario. Lo que se ve lo manda
// este PC, que no deja salir de ella ni entrar donde viven las claves.
function pinta_carpetas(){
  const c = obras.carpetas;
  $('obraMigas').replaceChildren(...(c ? c.migas.flatMap((m, i) => {
    const b = boton('miga', m.nombre);
    b.disabled = i === c.migas.length - 1;       // donde ya se esta
    b.onclick = () => mira_carpetas(m.ruta);
    return i ? [crea('span', '', '›'), b] : [b];
  }) : [crea('span', '', obras.carpetasDice ? '' : 'Mirando tus carpetas…')]));
  $('obraAtajos').replaceChildren(...((c && c.atajos) || []).map(a => {
    const b = boton('atajo', a.nombre);
    b.title = a.ruta;
    b.onclick = () => mira_carpetas(a.ruta);
    return b;
  }));
  const hijas = (c && c.carpetas) || [];
  const filas = hijas.map(h => {
    const li = crea('li', 'carpeta');
    li.tabIndex = 0;
    li.title = 'Entrar en ' + h.nombre;
    li.append(crea('span', 'que', h.nombre));
    li.onclick = () => mira_carpetas(h.ruta);
    li.onkeydown = e => { if(e.key === 'Enter') mira_carpetas(h.ruta); };
    return li;
  });
  if(c && !hijas.length) filas.push(vacio('No tiene más carpetas dentro.'));
  if(c && c.mas) filas.push(vacio('y ' + c.mas + ' más, que no caben aquí'));
  $('obraCarpetas').replaceChildren(...filas);
  // Tu carpeta de usuario entera no es la de un proyecto: hay que entrar en alguna.
  $('obraEligeUsa').disabled = !c || !c.sube;
  $('obraEligeUsa').textContent = c && c.sube ? 'Usar «' + c.nombre + '»' : 'Usar esta carpeta';
}
async function mira_carpetas(ruta){
  const pedido = ++obras.carpetasPedido;
  let visto;
  try{ visto = await manos.carpetas(ruta || ''); }
  catch(e){
    if(pedido !== obras.carpetasPedido) return;
    // Si la carpeta que tenia ya no se puede mirar, se empieza por la tuya.
    if(ruta && !obras.carpetas){ mira_carpetas(''); return; }
    obras.carpetasDice = en_llano(e, 'No he podido mirar esa carpeta.');
    pinta_lado(la_obra());
    return;
  }
  if(pedido !== obras.carpetasPedido || !visto || !Array.isArray(visto.carpetas)) return;
  obras.carpetas = visto;
  obras.carpetasDice = '';
  pinta_lado(la_obra());
}
function abre_carpetas(){
  const f = la_obra();
  if(!f) return;
  obras.eligiendo = true; obras.carpetas = null; obras.carpetasDice = '';
  pinta_lado(f);
  // Se empieza donde esta la carpeta de ahora; si no tiene, o ya no vale, en tu carpeta de usuario.
  mira_carpetas(f.carpeta && f.carpeta_vale ? f.carpeta : '');
}
function cierra_carpetas(){
  obras.eligiendo = false; obras.carpetas = null; obras.carpetasDice = '';
  obras.carpetasPedido++;                        // lo que estuviera de camino ya no se pinta
}
// Abrir la carpeta del proyecto (sin `rel`) o uno de sus archivos. Lo hace este PC; si no puede, se dice al lado.
async function abre_obra(rel){
  const f = la_obra();
  if(!f) return;
  try{ await manos.proyectoAbre(f.n, rel); obras.carpetasDice = ''; }
  catch(e){ obras.carpetasDice = en_llano(e, 'No he podido abrirlo.'); }
  pinta_lado(la_obra());
}

/* ---------- lo que trae el tablero: las cuentas de las pestanas ---------- */
function cuenta(id, n){
  $(id).textContent = n ? String(n) : '';
  $(id).hidden = !n;
}
let tareas_vistas = '';                         // lo ultimo que se supo de las tareas, para notar un cambio
let lo_visto = null;
function pinta(d){
  if(!d) return;
  const ahora = Date.now()/1000, hoy = iso(new Date());
  const citas = Array.isArray(d.agenda) ? d.agenda : [];
  const t = d.tareas && Array.isArray(d.tareas.pendientes) ? d.tareas : {pendientes:[], total:0, vencidas:0, hoy:0};
  // Si las tareas han cambiado (un clic en su tarjeta, o LIV apunto una), el calendario se vuelve a pedir.
  lo_visto = {tareas:t};
  LivMarco.pinta(d);
  const firma = JSON.stringify(d.tareas || null);
  if(firma !== tareas_vistas){
    const primera = !tareas_vistas;
    tareas_vistas = firma;
    if(!primera && manos){
      if(escena === 'agenda') trae_mes();
      else if(escena === 'proyectos') trae_proyectos();      // la ficha lleva las tareas del proyecto
    }
  }
  // La pestana cuenta lo de hoy: sus citas y lo que vence (o ya vencio).
  cuenta('cAgenda', citas.filter(c => c.dia === hoy || c.cuando <= ahora).length + (t.vencidas || 0) + (t.hoy || 0));
  cuenta('cCorreo', d.correo && d.correo.sin_leer > 0 ? d.correo.sin_leer : 0);
  // La de proyectos, los que piden que se les mire: algo vencido, o la entrega encima.
  cuenta('cProyectos', d.proyectos && d.proyectos.atencion > 0 ? d.proyectos.atencion : 0);
  if(escena === 'correo' && Date.now() - buzon.repasado > REPASA) repasa_correo();
  LivReuniones.pinta(d);
  cuenta('cArchivos', (Array.isArray(d.encargos) ? d.encargos : []).filter(e => e.como === 'marcha').length);
}

/* ---------- escribir, callar y los ajustes ---------- */
function escribir(abre){
  // Junto a un panel la barra esta siempre: «Escribir» solo lleva el cursor a ella.
  if(escena !== 'ella' && !document.body.dataset.ancho && abre !== false){ $('dicho').focus(); return; }
  const abierta = abre === undefined ? document.body.dataset.escribe !== 'si' : !!abre;
  if(abierta) document.body.dataset.escribe = 'si'; else delete document.body.dataset.escribe;
  $('escribir').setAttribute('aria-expanded', String(abierta));
  if(abierta) $('dicho').focus();
}
const ESCRIBE_EN = ['INPUT', 'TEXTAREA', 'SELECT'];
function tecla(e){
  // Con una imagen en grande, las flechas pasan a la de al lado.
  if(visor.i >= 0 && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')){ abre_visor(visor.i + (e.key === 'ArrowLeft' ? -1 : 1)); return; }
  // Ponerse a escribir abre la barra: no hace falta buscar el boton.
  const en = e.target && e.target.tagName;
  if(e.key && e.key.length === 1 && e.key !== ' ' && !e.ctrlKey && !e.metaKey && !e.altKey && !ESCRIBE_EN.includes(en)
     && !(e.target && e.target.isContentEditable) && !$('ajuste').open && !$('tGrande').open) escribir(true);
}

/* ---------- lo que abre el buscador, y el clic de la frase de su columna ---------- */
function abre_entrega(e){
  if(e.n){ obras.nueva = false; obras.forma = false; obras.elegido = e.n; obras.entera = true; pon('proyectos'); if(obras.vista) trae_proyectos(); }
  else if(e.tablero){ pon('monday'); LivMonday.mira(e.tablero, e.monday); }
}
function abre_hallado(x){
  if(x.que === 'proyecto') abre_entrega({n:x.n});
  else if(x.que === 'contacto'){ pon('contactos'); elige(x.n); }
  else if(x.que === 'tablero'){ pon('monday'); LivMonday.mira(x.n); }
  else if(x.que === 'monday'){ pon('monday'); LivMonday.mira(x.tablero, x.n, true); }
  else if(x.que === 'tarea'){ const t = lo_visto && (lo_visto.tareas.pendientes || []).find(t => t.n === x.n); if(t) manos.editaTarea(t); else pon('agenda'); }
  else if(x.que === 'cita'){ al_dia(x.dia); if(escena === 'agenda') trae_mes(); else pon('agenda'); }
  else if(x.que === 'reunion'){ pon('reuniones'); LivReuniones.elige(x.n); }
  else if(x.que === 'archivo'){ pon('archivos'); LivArchivos.mira(x.n); }
}
// Ir a la ficha de un proyecto con su carpeta a elegir.
async function vincula_obra(n){
  Object.assign(obras, {nueva:false, forma:false, elegido:n, entera:true, hoja:'archivos'});
  pon('proyectos');
  await trae_proyectos();
  obras.hoja = 'archivos';
  if(la_obra() && la_obra().n === n) abre_carpetas();
}
function haz_apunte(que, dato){
  if(que === 'di') manos.di(dato);
  else if(que === 'tarea') manos.nuevaTarea();
  else if(que === 'tareas') $('tareas').scrollIntoView({block:'nearest', behavior:'smooth'});
  else if(que === 'proyecto' || que === 'monday') abre_entrega(dato);
  else if(que === 'obra') $('obraNueva').onclick();
  else if(que === 'redactar') $('correoEscribe').onclick();
  else if(que === 'contacto') $('personaNueva').onclick();
  else if(que === 'equipo') LivEquipo.haz(dato);
  else if(que === 'archivo'){ if(dato) LivArchivos.mira(dato); else $('fiBusca').focus(); }
  else pon(que);
}

function arranca(m){
  if(manos) return;
  manos = m;
  // Solo los botones: <body> tambien lleva data-escena (dice cual se ve), y con el a cuestas cada clic en
  // cualquier parte de la ventana volvia a pedir el panel que ya estaba a la vista.
  for(const b of document.querySelectorAll('button[data-escena]')) b.onclick = () => pon(b.dataset.escena);
  for(const b of document.querySelectorAll('[data-di]')) b.onclick = () => manos.di(b.dataset.di);
  $('mesAntes').onclick = () => por_semana() ? LivSemana.mueve(-1) : mueve(-1);
  $('mesDespues').onclick = () => por_semana() ? LivSemana.mueve(1) : mueve(1);
  $('mesHoy').onclick = () => por_semana() ? LivSemana.mueve(0) : mueve(0);
  for(const b of $('agendaVistas').children) b.onclick = () => vista_agenda(b.dataset.vista);
  $('tareaAbre').onclick = () => manos.nuevaTarea();
  LivSemana.arranca({escena:manos.escena, cita:manos.cita, tarea:t => manos.veTarea(t), obra:abre_entrega, mia:a => { pon('monday'); LivMonday.mira(a.t, a.id, true); },
    elige:dia => { const otro = dia.slice(0, 7) !== mes.anio + '-' + dos(mes.mes); al_dia(dia); if(otro) trae_mes(); else pinta_mes(); if(manos.diaElegido) manos.diaElegido(dia, true); }});
  LivCelular.arranca({vuelve, escena:cual});
  LivMenu.arranca({escribe:manos.escribe, pregunta:LivMarco.foco, ajustes:() => { $('ajustes').open = true; }, dice:manos.avisa});
  $('abierto').opciones = () => sus_botones().map(b => [b.textContent, () => b.click()]);
  LivMarco.arranca({busca:async texto => (await manos.escena({cual:'busca', texto})).hay, pregunta:manos.di, elige:abre_hallado, haz:haz_apunte});
  LivEquipo.arranca({pide:cuerpo => manos.procesos(cuerpo), resumen:manos.refresca, pantalla:() => manos.di('Mira mi pantalla'), archivo:id => { pon('archivos'); LivArchivos.mira(id); },
    escucha:manos.pruebaVoz, hayVoz:manos.hayVoz, ajuste:manos.ajuste, apunte:d => LivMarco.pinta({equipo:d})});
  LivArchivos.arranca({pide:cuerpo => manos.archivos(cuerpo), vista:manos.vistaArchivo, obra:n => abre_entrega({n}), vincula:vincula_obra, apunte:d => LivMarco.pinta({fichero:d}),
    correo:() => { manos.miraAdjuntos(); pon('correo'); if(!LivCarta.abierta()) escribe_correo(); },
    tareas:async texto => (await manos.escena({cual:'busca', texto, solo:'monday'})).hay});
  $('correoRefresca').onclick = () => { buzon.sale = ''; trae_correo({refresca:true, sitio:la_carpeta()}); };
  $('correoEscribe').onclick = () => { if(!LivCarta.abierta()) escribe_correo(); };
  for(const b of $('correoSitios').children)
    b.onclick = () => { buzon.sale = ''; if(LivCarta.abierta()) LivCarta.cierra(); trae_correo({sitio:b.dataset.sitio}); };
  for(const b of $('correoFiltros').children) b.onclick = () => { buzon.filtro = b.dataset.filtro; pinta_correo(); };
  LivAntes.arranca({antes:cuerpo => manos.antes(cuerpo), puesto:() => manos.lleva(), quita:nombre => manos.quitaAdjunto(nombre), escrito:() => LivCarta.escrito(), desde:cuenta => LivCarta.desde(cuenta)});
  LivCarta.arranca({envia:cuerpo => manos.envia(cuerpo), firma:(caja, cuenta) => manos.firma(caja, cuenta), pon:() => { if(cual() !== 'correo') pon('correo'); else pinta_correo(); },
                    cierra:pinta_correo, hecho:carta_enviada, adjunta:archivos => manos.adjunta(archivos)});
  $('correoPon').onclick = $('correoAjustes').onclick = () => manos.ponCorreo();
  $('visorCierra').onclick = cierra_visor;
  $('visorAntes').onclick = () => abre_visor(visor.i - 1);
  $('visorDespues').onclick = () => abre_visor(visor.i + 1);
  $('visorGuarda').onclick = () => del_visor({});
  $('visorAbre').onclick = () => del_visor({abre:true});
  $('visor').onclick = e => { if(e.target === $('visor') || e.target === $('visorLienzo')) cierra_visor(); };
  $('visorFoto').onerror = () => { const f = las_fotos()[visor.i]; if(f){ fotos.rotas[f.k] = true; pinta_visor(); } };
  $('genteBusca').oninput = () => { gente.busca = String($('genteBusca').value || ''); pinta_contactos(); };
  $('personaNueva').onclick = () => { elige(0); $('pNombre').focus(); };
  $('persona').onsubmit = guarda_persona;
  $('personaBorra').onclick = borra_persona;
  $('personaEscribe').onclick = () => { const c = el_elegido(); if(c && c.correo){ pon('correo'); escribe_correo({para:c.correo}); } };
  $('personaEdita').onclick = () => { if(!el_elegido()) return; gente.forma = true; gente.pintado = ''; gente.dice = ''; pinta_contactos(); $('pNombre').focus(); };
  $('personaCancela').onclick = () => { gente.forma = false; gente.pintado = ''; gente.dice = ''; if(!gente.elegido) gente.elegido = gente.antes || gente.vista.contactos[0].n; pinta_contactos(); };
  $('personaVuelve').onclick = () => { gente.entera = false; pinta_contactos(); };
  $('geEstrella').onclick = () => { const c = el_elegido(); if(c) manda_contacto({n:c.n, favorito:!c.favorito}); };
  for(const b of $('geVer').children) b.onclick = () => { gente.ver = b.dataset.ver; gente.busca = ''; $('genteBusca').value = ''; pinta_contactos(); };
  for(const b of $('geHojas').children) b.onclick = () => { gente.hoja = b.dataset.hoja; pinta_contactos(); };
  $('geNotaNueva').onsubmit = async e => {
    e.preventDefault();
    const c = el_elegido(), texto = String($('geNotaTexto').value || '').trim();
    if(c && texto && await manda_contacto({n:c.n, anota:texto})) $('geNotaTexto').value = '';
  };
  LivGente.arranca({elige, manda:manda_contacto, obra:n => abre_entrega({n}), cita:(n, dia) => manos.cita(n, dia), reunion:id => { pon('reuniones'); LivReuniones.elige(id); },
    correo:m => { pon('correo'); trae_correo({abre:m.n, carpeta:m.carpeta}); },
    empresa:nombre => { gente.busca = nombre; $('genteBusca').value = nombre; pinta_contactos(); }});
  $('personaCorreos').onclick = () => { const c = el_elegido(); if(c) manos.di('Enséñame los últimos correos de ' + c.nombre); };
  $('personaCita').onclick = () => { const c = el_elegido(); if(c) manos.escribe('Apunta una reunión con ' + c.nombre + ' el '); };
  $('obrasBusca').oninput = () => { obras.busca = String($('obrasBusca').value || ''); pinta_proyectos(); };
  $('obraNueva').onclick = () => {
    obras.nueva = true; obras.forma = true; obras.pintado = ''; obras.dice = ''; obras.borra = '';
    cierra_carpetas();
    pinta_proyectos();
    $('oNombre').focus();
  };
  for(const b of $('caDonde').children) b.onclick = () => { obras.donde = b.dataset.donde; obras.busca = ''; $('obrasBusca').value = ''; pinta_proyectos(); };
  $('caCliente').onchange = () => { obras.cliente = $('caCliente').value; obras.clientes = ''; pinta_proyectos(); };
  for(const b of $('caHojas').children) b.onclick = () => hoja_obra(b.dataset.hoja);
  $('obraVuelve').onclick = () => { obras.entera = false; obras.dice = ''; cierra_carpetas(); pinta_proyectos(); };
  $('obraAbre').onclick = async () => { await abre_obra(); if(obras.carpetasDice) hoja_obra('archivos'); };
  $('caTraelo').onclick = () => { const f = la_obra(); if(f && f.solo_monday) manda_proyecto({trae:f.n}); };
  LivEmpresas.arranca({manda:c => manda_proyecto({...c, n:obras.elegido}), filtra:id => { obras.empresa = id; pinta_proyectos(); }, dice:() => obras.dice,
    membrete:c => manos.membrete(c), ponLogo:(id, a) => manos.ponLogo(id, a), logo:(id, sello) => manos.logo(id, sello),
    formato:c => manos.formato(c), ponFormato:(id, a) => manos.ponFormato(id, a), llano:e => en_llano(e, 'No se ha podido guardar.')});
  LivCartera.arranca({manda:manda_proyecto, recuerda:async k => { try{ await manos.recuerda(k); }catch(e){ obras.dice = en_llano(e, 'No he podido preparar el recordatorio.'); pinta_obra(); } }, chat:manos.chat, chatNuevo:manos.chatNuevo, correo:m => { pon('correo'); trae_correo({abre:m.n, carpeta:m.carpeta}); }, elige:elige_obra, entra:entra_obra, abre:async () => { await abre_obra(); pinta_proyectos(); }, dinero:trae_dinero, tarea:t => fila_obra(t),
    pago:id => manos.cobro({que:'mira', id}), monday:(tablero, tarea) => { pon('monday'); LivMonday.mira(tablero, tarea, true); }, reunion:id => { pon('reuniones'); LivReuniones.elige(id); }});
  LivEntregado.arranca({manda:manda_proyecto, halla:(n, halla) => manos.antes({proyecto:n, halla}), gente:() => ((obras.vista && obras.vista.contactos) || []).map(c => c.nombre),
    // El correo con la revision nueva: se abre escrito a medias, con el archivo puesto. Lo envia la persona.
    escribe:async (o, n, rel) => {
      if(!LivCarta.a_medias()){
        try{ await manos.antes({proyecto:n, pon:rel}); await manos.lleva(); }
        catch(e){ obras.dice = en_llano(e, 'No he podido adjuntarlo.'); pinta_obra(); return; }
      }
      pon('correo');
      escribe_correo(o);
    }});
  $('obraForma').onsubmit = guarda_obra;
  $('obraCancela').onclick = () => { if(obras.nueva) obras.entera = false; obras.nueva = false; obras.forma = false; obras.dice = ''; obras.borra = ''; pinta_proyectos(); };
  $('obraBorra').onclick = () => { const f = la_obra(); if(f) dos_clics('obra', () => manda_proyecto({n:f.n, quita:true}, true)); };
  $('obraEdita').onclick = () => {
    if(!la_obra()) return;
    obras.forma = true; obras.pintado = ''; obras.dice = ''; obras.borra = '';
    pinta_obra();
    $('oNombre').focus();
  };
  $('obraCuenta').onclick = () => { const f = la_obra(); if(f) manos.di('¿Cómo va el proyecto «' + f.nombre + '»?'); };
  $('obraCorreos').onclick = () => { const f = la_obra(); if(f) manos.di('Busca en mi correo lo último sobre «' + f.nombre + '»'); };
  $('obraCita').onclick = () => { const f = la_obra(); if(f) manos.escribe('Apunta una reunión de ' + f.nombre + ' el '); };
  $('obraTareaNueva').onsubmit = e => anade_obra(e, 'obraTareaTexto', 'tarea');
  $('obraNotaNueva').onsubmit = e => anade_obra(e, 'obraNotaTexto', 'nota');
  $('obraGenteMas').onchange = () => {
    const f = la_obra(), n = Number($('obraGenteMas').value);
    $('obraGenteMas').value = '';
    if(f && n) manda_proyecto({n:f.n, gente_pon:n});
  };
  $('obraCarpetaAbre').onclick = () => abre_obra();
  $('obraCarpetaElige').onclick = abre_carpetas;
  $('obraCarpetaQuita').onclick = () => { const f = la_obra(); if(f) manda_proyecto({n:f.n, carpeta:''}); };
  $('obraEligeUsa').onclick = () => {
    const f = la_obra(), c = obras.carpetas;
    if(!f || !c || !c.sube) return;
    cierra_carpetas();
    manda_proyecto({n:f.n, carpeta:c.ruta});
  };
  $('obraEligeCierra').onclick = () => { cierra_carpetas(); pinta_lado(la_obra()); };
  $('escribir').onclick = () => escribir();
  $('callar').onclick = () => manos.calla();
  // Los ajustes se cierran al elegir uno, y al tocar fuera.
  const ajustes = $('ajustes');
  for(const b of ajustes.querySelectorAll('button')) b.addEventListener('click', () => { ajustes.open = false; });
  document.addEventListener('click', e => { if(ajustes.open && !ajustes.contains(e.target)) ajustes.open = false; });
  document.addEventListener('keydown', tecla);
  LivReuniones.arranca({...m, cual, persona:n => { gente.fija = n; pon('contactos'); }});
  LivCuaderno.arranca({...m, cual});
  LivBoletas.arranca(m);
  LivConexiones.arranca({...m, cual});
  LivMonday.arranca({...m, cual, conexion:que => { LivConexiones.mira(que); pon('conexiones'); }});
  este_mes();
  pinta_mes();
  pinta_correo();
  pinta_contactos();
  pinta_proyectos();
}

const refresca_agenda = () => { if(escena === 'agenda') trae_mes(); else if(escena === 'proyectos') trae_proyectos(); };
// Un correo nuevo, escrito a medias por LIV: se abre en su hoja, y lo revisa y lo envia la persona.
function escribe(o){ pon('correo'); escribe_correo(o); }
return Object.freeze({llega_correo, escribe, alterna, arranca, pon, abre_entrega, refresca_agenda, paso, pinta, vuelve, cual, escribir, responde,
                      _:{siglas, llego, mes, buzon, fila_tarea, gente, fotos, visor, obras}});
})();
