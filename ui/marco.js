'use strict';
/* El marco de los paneles: lo que es igual en todos.

     LivMarco.arranca(manos)    una vez, al abrir. manos = {busca(texto), pregunta(texto), elige(uno), haz(que, dato)}
     LivMarco.pinta(d)          lo ultimo del tablero: de ahi sale lo que se dice de cada modulo
     LivMarco.escena(nombre)    el panel que se ve
     LivMarco.foco()            llevar el cursor al buscador (Ctrl + K)

   El buscador mira solo en este PC y no gasta; preguntarselo a LIV es siempre su primera opcion. La frase de la
   columna sale de los datos que la ventana ya tiene: tampoco gasta. Los nombres los escriben otros: van como texto. */
const LivMarco = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const cuantas = (n, una, varias) => n + ' ' + (n === 1 ? una : varias);
const QUE = {proyecto:'Proyecto', contacto:'Contacto', tablero:'Monday', monday:'Tarea de Monday', tarea:'Tarea', cita:'Cita', reunion:'Reunión', archivo:'Archivo'};
const ESPERA = 160;
let manos = null, datos = {}, donde = 'ella', lista = [], cual = 0, reloj = 0, pedido = 0;

/* ---------- el buscador ---------- */
const dicho = () => String($('busca').value || '').trim();
function cierra(){
  clearTimeout(reloj); pedido++; lista = []; cual = 0;
  $('hallado').hidden = true;
  $('hallado').replaceChildren();
  $('busca').setAttribute('aria-expanded', 'false');
  $('busca').removeAttribute('aria-activedescendant');
}
function pinta_lista(){
  const filas = lista.map((x, i) => {
    const li = crea('li', i === cual ? 'elegido' : '');
    li.id = 'hallado' + i;
    li.setAttribute('role', 'option');
    li.setAttribute('aria-selected', String(i === cual));
    li.append(crea('i', '', x.que === 'liv' ? 'LIV' : QUE[x.que] || ''), crea('b', '', x.t), crea('span', '', x.d || ''));
    li.onmousedown = e => { if(e.preventDefault) e.preventDefault(); cual = i; elige(); };      // antes de que el campo pierda el cursor
    return li;
  });
  $('hallado').replaceChildren(...filas);
  $('hallado').hidden = !filas.length;
  $('busca').setAttribute('aria-expanded', String(!!filas.length));
  $('busca').setAttribute('aria-activedescendant', 'hallado' + cual);
}
async function mira(){
  const texto = dicho(), n = ++pedido;
  if(!texto){ cierra(); return; }
  const pregunta = {que:'liv', t:'Preguntar a LIV', d:'«' + texto + '»'};
  if(!lista.length || lista[0].que !== 'liv') lista = [pregunta]; else lista = [pregunta, ...lista.slice(1)];
  cual = Math.min(cual, lista.length - 1);
  pinta_lista();
  let hay = [];
  try{ hay = await manos.busca(texto); }catch(e){}
  if(n !== pedido) return;                       // mientras tanto se ha escrito otra cosa
  lista = [pregunta, ...(Array.isArray(hay) ? hay : [])];
  cual = 0;
  pinta_lista();
}
function elige(){
  const x = lista[cual], texto = dicho();
  if(!texto) return;
  $('busca').value = '';
  cierra();
  $('busca').blur();
  if(!x || x.que === 'liv') manos.pregunta(texto); else manos.elige(x);
}
function tecla(e){
  if(e.key === 'ArrowDown' || e.key === 'ArrowUp'){
    if(!lista.length) return;
    e.preventDefault();
    cual = (cual + (e.key === 'ArrowDown' ? 1 : -1) + lista.length) % lista.length;
    pinta_lista();
  }else if(e.key === 'Escape'){                  // Esc cierra el buscador, no el panel
    e.stopPropagation();
    $('busca').value = ''; cierra(); $('busca').blur();
  }
}
function foco(){ $('busca').focus(); $('busca').select(); }

/* ---------- lo que se dice de cada modulo, y su clic ---------- */
const DIAS = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado'];
const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
function el_dia(iso, hoy = new Date()){
  const [a, m, d] = String(iso).split('-').map(Number), f = new Date(a, m - 1, d);
  const n = Math.round((f - new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate()))/86400000);
  return n === 0 ? 'hoy' : n === 1 ? 'mañana' : n > 1 && n < 7 ? 'el ' + DIAS[f.getDay()] : 'el ' + d + ' de ' + MESES[m - 1];
}
const DICE = {
  agenda(d){
    const hoy = new Date(), clave = hoy.getFullYear() + '-' + String(hoy.getMonth() + 1).padStart(2, '0') + '-' + String(hoy.getDate()).padStart(2, '0');
    const citas = (Array.isArray(d.agenda) ? d.agenda : []).filter(c => c.dia === clave).length, t = d.tareas || {};
    if(t.vencidas) return ['Tienes ' + cuantas(t.vencidas, 'tarea vencida', 'tareas vencidas') + '.', 'Ver tareas', 'tareas'];
    if(citas || t.hoy) return ['Hoy tienes ' + [citas && cuantas(citas, 'cita', 'citas'), t.hoy && cuantas(t.hoy, 'tarea', 'tareas')].filter(Boolean).join(' y ') + '.', 'Nueva tarea', 'tarea'];
    return ['Hoy no tienes nada apuntado.', 'Nueva tarea', 'tarea'];
  },
  monday(d){
    return d.monday && d.monday.mias ? ['Llevas ' + cuantas(d.monday.mias, 'tarea abierta', 'tareas abiertas') + ' en Monday.', 'Buscar un proyecto', 'busca']
      : ['Consulta los tableros de cada área o busca un proyecto.', 'Buscar un proyecto', 'busca'];
  },
  proyectos(d){
    const p = (d.proyectos && d.proyectos.proxima) || null;
    if(p) return ['La próxima entrega es «' + p.nombre + '», ' + el_dia(p.dia) + '.', p.n ? 'Abrir proyecto' : 'Ver en Monday', p.n ? 'proyecto' : 'monday', p];
    return ['Ningún proyecto en marcha tiene fecha de entrega.', 'Nuevo proyecto', 'obra'];
  },
  boletas:() => ['Tus boletas de honorarios y lo que va a tu F29. No emito, no declaro ni pago nada por ti.', '', ''],
  cuaderno:() => ['Lo que sabemos de cada proyecto, en un sitio.', 'Volver a Proyectos', 'proyectos'],
  reuniones(d){
    const c = (Array.isArray(d.agenda) ? d.agenda : []).find(x => x.hora && x.dia);
    return c ? ['Tu próxima cita es ' + el_dia(c.dia) + ' a las ' + c.hora + ': «' + c.titulo + '».', 'Ver en Agenda', 'agenda']
      : ['Grabo el audio, lo transcribo y te preparo el acta para que la revises.', '', ''];
  },
  correo(d){
    const n = d.correo && d.correo.sin_leer;
    return n > 0 ? ['Tienes ' + cuantas(n, 'correo', 'correos') + ' sin leer.', 'Resumirlos', 'di', 'Resume mis correos sin leer: quién escribe, qué pide y para cuándo'] : ['No tienes correos sin leer.', 'Redactar', 'redactar'];
  },
  contactos:() => ['Busca a alguien por su nombre, su empresa o su correo.', 'Añadir contacto', 'contacto'],
  conexiones:() => ['Los programas que puedo usar por ti. Lo que cambie algo te lo enseño antes.', 'Volver a Tu PC', 'pc'],
  tiempo:d => [d.tiempo ? 'Lo pongo al día cada veinte minutos, sin gastar.' : 'Dime tu ciudad y lo verás por horas y para toda la semana.', '', ''],
  archivos(d){
    const van = (Array.isArray(d.encargos) ? d.encargos : []).filter(e => e.como === 'marcha').length;
    const f = d.fichero || {};
    if(f.nueva) return ['En la carpeta hay una revisión más nueva: «' + f.nueva.nombre + '».', 'Verla', 'archivo', f.nueva.id];
    if(f.rev) return ['El nombre indica la revisión ' + f.rev + '. Que sea la vigente no lo dice el nombre.', '', ''];
    if(van) return ['Estoy con ' + cuantas(van, 'encargo', 'encargos') + '.', '', ''];
    return f.ultimo ? ['Lo último es «' + f.ultimo.nombre + '», en ' + f.ultimo.donde + '.', 'Ver archivo', 'archivo', f.ultimo.id] : f.uno ? ['Ábrelo con su programa, o llévalo a un proyecto, a un correo o a Monday.', '', ''] : ['Busca por el nombre, la extensión o el proyecto.', 'Buscar un archivo', 'archivo'];
  },
  pc(d){
    const e = d.equipo || {};
    if(e.voz !== undefined) return e.voz ? ['Puedes probar mi voz sin tocar el volumen del PC.', 'Probar voz', 'equipo', 'voz'] : ['Elige con qué micrófono te oigo y por dónde sueno.', '', ''];
    if(e.mayor) return ['«' + e.mayor.nombre + '» es lo que más memoria usa ahora.', 'Ver su ventana', 'equipo', e.mayor.exe];
    if(e.mayor === null) return ['Aquí ves qué programa está gastando más.', '', ''];
    if(e.mem) return ['Estás usando el ' + e.mem + ' % de la memoria.', 'Revisar procesos', 'equipo', 'procesos'];
    return ['Así va tu PC ahora mismo.', 'Programas conectados', 'conexiones'];
  },
};
let visto = '';
function pinta_apunte(){
  const hace = DICE[donde], caja = $('apunte');
  if(!hace){ caja.hidden = true; visto = ''; return; }
  const [texto, boton, que, dato] = hace(datos), firma = JSON.stringify([donde, texto, boton, que, dato]);
  caja.hidden = false;
  if(firma === visto) return;                    // se repinta con cada pulso: solo si cambia
  visto = firma;
  $('apunteDice').textContent = texto;
  $('apunteHaz').hidden = !boton;
  $('apunteHaz').textContent = boton;
  $('apunteHaz').onclick = () => que === 'busca' ? foco() : manos.haz(que, dato);
}
function pinta(d){ if(d) datos = {...datos, ...d}; if(manos) pinta_apunte(); }
function escena(nombre){ donde = nombre; if(manos) pinta_apunte(); }

function arranca(m){
  if(manos) return;
  manos = m;
  $('busca').oninput = () => { clearTimeout(reloj); reloj = setTimeout(mira, dicho() ? ESPERA : 0); };
  $('busca').onkeydown = tecla;
  $('busca').onblur = cierra;
  $('buscador').onsubmit = e => { e.preventDefault(); elige(); };
  document.addEventListener('keydown', e => {
    if((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && String(e.key).toLowerCase() === 'k' && !document.querySelector('dialog[open]')){ e.preventDefault(); foco(); }
  });
  pinta_apunte();
}
return Object.freeze({arranca, pinta, escena, foco, _:{DICE, el_dia, mira}});
})();
