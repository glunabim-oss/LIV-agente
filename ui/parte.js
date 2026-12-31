'use strict';
/* Lo que LIV cuenta sin que le pregunten: la tarjeta del resumen del dia, la de un aviso, y sus ajustes.
     LivParte.resumen(r, manos)     la tarjeta del dia
     LivParte.ojo(x, manos)         un aviso: hasta tres cosas, cada una con su sitio
     LivParte.ajustes(manos)        la caja de Ajustes
     LivParte.fuera(texto, mas)     una notificacion de Windows, si LIV no esta delante y la persona no la ha bloqueado.
                                    `mas`: {titulo, tag, abre()}, lo que se hace al pulsarla
   manos = {ve(donde), quita(), pide(datos), pon(caja), ajusta()}. Los nombres los pueden haber escrito otros: siempre como texto. */
const LivParte = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto) e.textContent = texto; return e; };
const boton = (clase, texto, hace) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = hace; return b; };
const llano = e => String((e && e.message) || 'No se ha podido hacer.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const mayus = s => s.charAt(0).toUpperCase() + s.slice(1);

/* ---------- la notificacion de Windows ---------- */
const permiso = () => typeof Notification === 'undefined' ? 'denied' : Notification.permission;
function fuera(texto, mas = {}){
  if(permiso() !== 'granted' || (!document.hidden && document.hasFocus())) return false;
  try{
    const n = new Notification(mas.titulo || 'LIV', {body:texto.slice(0, 220), tag:mas.tag || 'liv', silent:false});
    n.onclick = () => { window.focus(); n.close(); if(mas.abre) mas.abre(); };
    return true;
  }catch(e){ return false; }
}
function ofrece(){                                    // solo mientras no haya contestado
  if(permiso() !== 'default') return null;
  const b = boton('', 'Avisarme aunque no te tenga delante', async () => { try{ await Notification.requestPermission(); }catch(e){} b.remove(); });
  b.title = 'Windows enseña una notificación cuando LIV está detrás de otra ventana';
  return b;
}

/* ---------- las tarjetas ---------- */
function renglon(x, manos){
  const li = crea('li', x.clase === 'cita' ? 'pa-cita' : ''), b = boton('', '', () => manos.ve(x.va));
  if(x.hora !== undefined) b.append(crea('span', 'pa-hora', x.hora || (x.clase === 'tarea' ? 'tarea' : 'todo el día')));
  b.append(crea('span', '', mayus(x.texto)));
  li.append(b);
  return li;
}
function columna(titulo, filas, mas, manos, clase){
  const s = crea('section', clase), ul = crea('ul');
  ul.append(...filas.map(x => renglon(x, manos)));
  s.append(crea('h4', '', titulo), ul);
  if(mas) s.append(crea('p', 'callado', 'y ' + mas + ' más'));
  return s;
}
function resumen(r, manos){
  const t = crea('section', 'pa');
  t.ariaLabel = 'Tu resumen de hoy';
  const alto = crea('div', 'pa-alto');
  alto.append(crea('h3', '', r.hola), crea('p', 'pa-dia', mayus(r.dia) + (r.tiempo ? ' · ' + r.tiempo : '')), boton('lleno', 'Visto', manos.quita));
  t.append(alto);
  const dos = crea('div', 'pa-dos');
  if(r.hoy.length) dos.append(columna('Hoy', r.hoy, r.hoy_mas, manos, 'pa-hoy'));
  if(r.ojo.length) dos.append(columna('Ojo con', r.ojo, r.ojo_mas, manos, 'pa-ojo'));
  if(!r.hoy.length) dos.prepend(crea('p', 'pa-libre', 'Hoy no tienes citas ni tareas con fecha.'));
  t.append(dos);
  if(r.cifras.length){
    const c = crea('div', 'pa-cifras');
    for(const x of r.cifras){
      const b = boton('', '', () => manos.ve(x.va));
      b.append(crea('b', '', String(x.n)), crea('span', '', x.t));
      if(x.cambia) b.append(crea('i', x.cambia > 0 ? 'pa-peor' : 'pa-mejor', Math.abs(x.cambia) + (x.cambia > 0 ? ' más' : ' menos') + ' en 7 días'));
      c.append(b);
    }
    t.append(c);
  }
  const abajo = crea('div', 'pa-abajo'), avisa = ofrece();
  abajo.append(boton('', 'Qué te cuento y cuándo', manos.ajusta));
  if(avisa) abajo.append(avisa);
  t.append(abajo);
  return t;
}
function ojo(x, manos){
  const t = crea('section', 'pa pa-uno'), ul = crea('ul'), dice = crea('p', 'callado'), tipos = [...new Set(x.asuntos.map(a => a.tipo))];
  t.ariaLabel = 'Un aviso de LIV';
  dice.setAttribute('role', 'status');
  ul.append(...x.asuntos.map(a => renglon(a, manos)));
  t.append(crea('p', 'pa-dia', 'Por si no lo has visto'), ul);
  if(x.mas) t.append(crea('p', 'callado', 'y ' + x.mas + ' más'));
  const manda = async (datos, dicho) => {
    try{ await manos.pide(datos); }catch(e){ dice.textContent = llano(e); return; }
    if(!dicho){ manos.quita(); return; }
    abajo.replaceChildren(boton('lleno', 'Visto', manos.quita));
    dice.textContent = dicho;
  };
  const abajo = crea('div', 'pa-abajo'), avisa = ofrece();
  abajo.append(boton('lleno', 'Visto', manos.quita), boton('', 'Recuérdamelo mañana', () => manda({que:'luego', claves:x.asuntos.map(a => a.clave)})));
  // Con cosas de clases distintas no se sabe cual sobra: eso se elige en Ajustes.
  if(tipos.length === 1) abajo.append(boton('', 'No avisar de esto', () => manda({que:'cambia', calla:tipos[0]}, 'Hecho. Se vuelve a encender en Ajustes, «Resumen y avisos».')));
  else abajo.append(boton('', 'Ajustarlo', manos.ajusta));
  if(avisa) abajo.append(avisa);
  t.append(abajo, dice);
  return t;
}

/* ---------- los ajustes ---------- */
const DIAS = ['L', 'M', 'X', 'J', 'V', 'S', 'D'], NOMBRES = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo'];
async function ajustes(manos){
  const caja = crea('div', 'pr-caja');
  let d = null, dice = '';
  async function cambia(datos){
    try{ d = await manos.pide({que:'cambia', ...datos}); dice = 'Guardado.'; }catch(e){ dice = llano(e); }
    dibuja();
  }
  const casilla = (texto, puesta, hace, nota) => {
    const l = crea('label', 'pa-casilla'), i = crea('input'), s = crea('span', '', texto);
    i.type = 'checkbox'; i.checked = puesta; i.onchange = () => hace(i.checked);
    if(nota) s.append(crea('small', '', nota));
    l.append(i, s);
    return l;
  };
  const hora = (texto, cual) => {
    const l = crea('label', 'pa-hora-de', texto + ' '), i = crea('input');
    i.type = 'time'; i.value = d[cual]; i.onchange = () => i.value && cambia({[cual]:i.value});
    l.append(i);
    return l;
  };
  function dibuja(){
    if(!d){ caja.replaceChildren(crea('p', 'callado', dice || 'Mirando…')); return; }
    const uno = crea('section'), dos = crea('section'), tres = crea('section');
    uno.append(crea('h3', '', 'Lo que te cuento sin que preguntes'),
      casilla('Un resumen al empezar el día', d.resumen, v => cambia({resumen:v}), 'Tus citas, lo que vence, tus proyectos y cómo va Monday. Una vez al día, al abrirme.'),
      casilla('Avisos de lo importante', d.avisos, v => cambia({avisos:v}), 'Solo lo nuevo y lo que urge. Cada cosa, una vez.'),
      casilla('Cómo ha ido, al acabar el día', d.cierre, v => cambia({cierre:v}), 'Lo que cumpliste, lo que postergaste y lo que quedó sin hacer. El último de tus días, el de la semana entera.'),
      crea('p', 'callado', 'No gasta crédito de Claude: las cuentas las hago yo. En mitad de una cita o de una grabación, espero.'));
    if(d.rutina) uno.append(crea('p', 'pr-mal', 'Ya tienes una rutina que te da el parte por la mañana, así que mi resumen no sale. Quítala si prefieres este.'));
    const horas = crea('div', 'pr-botones'), dias = crea('div', 'pa-dias');
    horas.append(hora('Desde las', 'hora'), hora('Hasta las', 'hasta'), ...(d.cierre ? [hora('Cómo ha ido, a las', 'cierre_hora')] : []));
    DIAS.forEach((n, i) => {
      const b = boton('', n, () => cambia({dias:d.dias.includes(i) ? d.dias.filter(x => x !== i) : [...d.dias, i].sort()}));
      b.ariaLabel = NOMBRES[i]; b.setAttribute('aria-pressed', String(d.dias.includes(i)));
      dias.append(b);
    });
    const tope = crea('label', 'pa-hora-de', 'Avisos al día, como mucho '), cuantos = crea('select');
    for(const n of [1, 2, 3, 5, 8]){ const o = crea('option', '', String(n)); o.value = String(n); cuantos.append(o); }
    cuantos.value = String([1, 2, 3, 5, 8].find(n => n >= d.tope) || 8);
    cuantos.onchange = () => cambia({tope:Number(cuantos.value)});
    tope.append(cuantos);
    const plazo = (texto, cual, tipo, dias) => {
      if(!d[cual] || d.callados.includes(tipo)) return [];
      const l = crea('label', 'pa-hora-de', texto), cuanto = crea('select');
      for(const n of [...new Set([...dias, d[cual]])].sort((a, b) => a - b)){ const o = crea('option', '', n + ' días'); o.value = String(n); cuanto.append(o); }
      cuanto.value = String(d[cual]);
      cuanto.onchange = () => cambia({[cual]:Number(cuanto.value)});
      l.append(cuanto);
      return [l];
    };
    dos.append(crea('h3', '', 'Cuándo'), horas, dias, tope, ...plazo('Un estado de pago sin pagar, a los ', 'cobro_dias', 'cobro', [7, 15, 30, 45, 60]),
      ...plazo('Una respuesta tuya sin contestar, a los ', 'espera_dias', 'espera', [3, 5, 7, 10, 15]));
    if(d.pausa){
      const [a, m, dia] = d.pausa.split('-');
      dos.append(crea('p', '', 'En pausa hasta el ' + Number(dia) + '/' + Number(m) + '/' + a + '.'), boton('', 'Volver a avisarme ya', () => cambia({pausa:''})));
    }
    tres.append(crea('h3', '', 'De qué'), ...d.tipos.map(t => casilla(t.n, !d.callados.includes(t.t), v => cambia({[v ? 'vuelve' : 'calla']:t.t}))));
    const abajo = crea('div', 'pr-botones'), avisa = ofrece(), pie = crea('p', 'pr-dice', dice);
    abajo.append(boton('', 'Ver el resumen de hoy', async () => { try{ manos.ensena(await manos.pide({que:'ver'})); }catch(e){ dice = llano(e); dibuja(); } }));
    if(avisa) abajo.append(avisa);
    pie.setAttribute('role', 'status');
    caja.replaceChildren(uno, dos, tres, abajo, pie);
  }
  dibuja();
  manos.pon(caja);
  try{ d = await manos.pide({}); }catch(e){ dice = llano(e); }
  dibuja();
}
return Object.freeze({resumen, ojo, ajustes, fuera});
})();
