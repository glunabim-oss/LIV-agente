'use strict';
/* Un pago que ha llegado por correo o en una captura: la tarjeta con lo leido y lo que cambiaria en Monday, y sus ajustes.
     LivCobro.tarjeta(c, manos)     desde que asoma hasta que queda registrado; se repinta sola
     LivCobro.registrados(f, manos) los de un proyecto, en su hoja «Finanzas». manos = {manda(cuerpo), monday(tablero, fila), abre(id)}
     LivCobro.ajustes(manos)        la caja de Ajustes
   manos = {pide(datos), ve(donde), quita(), pon(caja), ajusta()}. Nada cambia en Monday hasta «Registrarlo en Monday».
   Los nombres y los textos los han escrito otros: siempre como texto. */
const LivCobro = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto) e.textContent = texto; return e; };
const boton = (clase, texto, hace) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = hace; return b; };
const llano = e => String((e && e.message) || 'No se ha podido hacer.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const opcion = (valor, texto) => { const o = crea('option', '', texto); o.value = valor; return o; };
const nombre_de = e => e && typeof e === 'object' ? e.n : e;
const cifra = v => /^\d+(\.\d+)?$/.test(v || '') ? v.replace(/\B(?=(\d{3})+(?!\d))(?<!\.\d*)/g, '.').replace(/\.(\d{1,2})$/, ',$1') : v;
const fecha = v => /^\d{4}-\d\d-\d\d$/.test(v || '') ? v.split('-').reverse().join('/') : v;
const CADA = window.LIV_COBRO_CADA || 1500, BANCO = 'Antes de registrarlo, mira en tu banco que el dinero ha entrado: un comprobante se puede falsificar.';

function dato(titulo, valor){
  if(!valor) return null;
  const d = crea('div');
  d.append(crea('dt', '', titulo), crea('dd', '', valor));
  return d;
}
function campo(x){                                    // una columna de Monday: lo de antes y lo que quedaria, que se puede corregir
  const fila = crea('label', 'co-fila');
  let entra;
  if(x.estados && x.estados.length){
    entra = crea('select');
    const hay = x.estados.map(nombre_de);
    entra.append(opcion('', 'No cambiarla'), ...hay.map(n => opcion(n, n)));
    if(x.valor && !hay.includes(x.valor)) entra.append(opcion(x.valor, x.valor));
  }else{
    entra = crea('input');
    entra.type = x.tipo === 'date' ? 'date' : 'text';
    entra.maxLength = 200;
    entra.placeholder = 'No cambiarla';
  }
  entra.value = x.valor || '';
  fila.append(crea('span', 'co-que', x.n), crea('span', 'co-antes', x.antes || 'vacío'), entra);
  return {fila, id:x.id, entra};
}

function tarjeta(c, manos){
  const t = crea('section', 'pa co');
  t.ariaLabel = 'Un pago que ha llegado';
  t.cobro = c.id;
  let ocupado = false, dicho = '', campos = [];
  const dice = crea('p', 'callado');
  dice.setAttribute('role', 'status');
  const valores = () => Object.fromEntries(campos.map(x => [x.id, x.entra.value]));
  const pon = nuevo => { c = nuevo; dibuja(); };
  async function manda(datos, vuelve){
    if(ocupado) return;
    ocupado = true; dicho = ''; dice.textContent = 'Un momento…';
    for(const b of t.querySelectorAll('button')) b.disabled = true;
    try{
      const sale = await manos.pide(datos);
      ocupado = false;
      if(vuelve) vuelve(sale); else pon(sale);
    }catch(e){
      ocupado = false; dicho = llano(e);
      // Lo que se ha rechazado puede traer la fila al dia, o faltas de la guia: se ensena como esta ahora.
      try{ c = await manos.pide({que:'ver', id:c.id}); }catch(x){}
      dibuja();
    }
  }
  function mira(){                                    // mientras lo lee: el resultado, en cuanto este
    setTimeout(async () => {
      if(!t.isConnected || c.como !== 'leyendo') return;
      try{ const n = await manos.pide({que:'ver', id:c.id}); if(n.como !== 'leyendo'){ pon(n); return; } }catch(e){}
      mira();
    }, CADA);
  }
  const quita = calla => manda({que:'fuera', id:c.id, calla:!!calla}, manos.quita);
  const correo = () => !c.n ? null : boton('', 'Ver el correo', () => manos.ve({tema:'correo', correo:{abre:c.n, carpeta:c.carpeta}}));
  const monday = () => boton('', 'Verlo en Monday', () => manos.ve({tema:'monday', ...(c.tablero ? {tablero:c.tablero.id} : {})}));

  function leido(){                                   // lo que dice el comprobante
    const d = c.dice || {}, dl = crea('dl', 'co-leido');
    dl.append(...[dato('Importe', [cifra(d.importe), d.moneda].filter(Boolean).join(' ')), dato('Fecha', fecha(d.fecha)), dato('Paga', d.quien_paga), dato('Medio', d.medio),
      dato('Referencia', d.referencia), dato('Porcentaje', d.porcentaje && d.porcentaje.replace(/\s*%$/, '') + ' %'), dato('Comprobante', c.archivo && c.archivo.nombre + ' · ' + c.archivo.pesa)].filter(Boolean));
    return dl;
  }
  function cuota(){                                   // de cual es: la elegida, y las demas por si no es esa
    if(c.resto) return crea('p', '', 'En «' + c.tablero.nombre + '», «' + c.cuota.nombre + '».');
    const l = crea('label', 'co-cuota'), s = crea('select'), hay = c.cuota ? [c.cuota] : [], otras = (c.otras || []).filter(x => !c.cuota || x.id !== c.cuota.id);
    if(!c.cuota) s.append(opcion('', 'Elige de cuál es…'));
    s.append(...[...hay, ...otras].map(x => opcion(x.id, x.nombre + (x.senas ? ' · ' + x.senas : ''))));
    s.value = c.cuota ? c.cuota.id : '';
    s.onchange = () => s.value && manda({que:'elige', id:c.id, cuota:s.value, valores:valores(), ...suya()});
    l.append(crea('span', '', 'En «' + (c.tablero ? c.tablero.nombre : 'Monday') + '»'), s);
    return l;
  }
  // De que proyecto es, aqui en LIV: lo que se propone, y lo que diga la persona. Ya registrado, cambia al momento.
  let elegida;
  function obra(ya){
    if(!c.obras || !c.obras.length) return null;
    const l = crea('label', 'co-cuota'), s = crea('select');
    s.append(opcion('0', 'De ninguno'), ...c.obras.map(o => opcion(String(o.n), o.nombre)));
    s.value = String(elegida === undefined ? c.obra || 0 : elegida);
    s.onchange = () => { elegida = +s.value; if(ya) manda({que:'obra', id:c.id, obra:elegida}); };
    l.append(crea('span', '', 'Proyecto'), s);
    return l;
  }
  const suya = () => elegida === undefined ? {} : {obra:elegida};
  function lista(clase, titulo, textos){
    if(!textos || !textos.length) return null;
    const s = crea('div', clase), ul = crea('ul', 'pa-pegas');
    ul.append(...textos.map(x => crea('li', '', x)));
    s.append(crea('h4', '', titulo), ul);
    return s;
  }
  const PINTA = {
    asoma:() => [[crea('p', '', 'Parece un comprobante de pago. Si quieres, lo leo y te dejo preparado el cambio en Monday; no toco nada hasta que lo apruebes.')],
      [boton('lleno', 'Prepararlo', () => manda({que:'prepara', id:c.id})), correo(), boton('', 'Prepararlos siempre', () => manda({que:'prepara', id:c.id, siempre:true})),
        boton('', 'No es un pago', () => quita(false))]],
    leyendo:() => [[crea('p', 'co-leyendo', 'Leo el comprobante y busco la cuota en Monday…')], [correo(), boton('', 'Dejarlo', () => quita(false))]],
    falta:() => [[leido(), crea('p', '', 'No tengo claro de qué cuota es. Elígela y te enseño cómo quedaría.'), cuota(), obra(), lista('co-dudas', 'Ojo con', c.dudas)],
      [correo(), boton('', 'Descartar', () => quita(false))]],
    listo:() => {
      campos = (c.cambios || []).map(campo);
      const tabla = crea('div', 'co-tabla'), alto = crea('div', 'co-fila co-alto');
      alto.append(crea('span', 'co-que', 'Columna'), crea('span', 'co-antes', 'Ahora'), crea('span', '', 'Quedaría'));
      tabla.append(alto, ...campos.map(x => x.fila));
      return [[c.resto ? crea('p', 'co-mal', 'Este pago se empezó a registrar. ' + (c.texto || '')) : null, leido(), cuota(), obra(), campos.length ? tabla : null, c.archivo && !c.subido ? crea('p', 'callado', 'Además, sube «' + c.archivo.nombre + '» a esa fila.') : null,
        lista('co-faltas', 'Tu guía pide otra cosa', c.faltas), lista('co-dudas', 'Ojo con', c.dudas), crea('p', 'co-banco', BANCO)],
        [boton('lleno', c.resto ? 'Registrar lo que falta' : 'Registrarlo en Monday', () => manda({que:'hazlo', id:c.id, valores:valores(), ...suya()})), correo(), boton('', c.resto ? 'Dejarlo así' : 'Descartar', () => quita(false))]];
    },
    haciendo:() => [[crea('p', 'co-leyendo', 'Lo estoy registrando en Monday…')], []],
    hecho:() => [[crea('p', 'co-bien', 'Registrado en Monday.'), c.texto ? crea('p', 'callado', c.texto) : null, obra(true), c.despues ? crea('p', '', 'Después: ' + c.despues) : null],
      [boton('lleno', 'Listo', manos.quita), monday()]],
    medias:() => [[crea('p', 'co-mal', c.texto || 'Se ha quedado a medias. Míralo en Monday.')], [boton('lleno', 'Volver a mirarlo', () => manda({que:'mira', id:c.id})), (c.a_mirar || []).length ? boton('', 'Lo he mirado y está bien', () => manda({que:'visto', id:c.id})) : null, monday(), correo(), boton('', 'Dejarlo así', () => quita(false))]],
    no:() => [[crea('p', '', (c.n ? 'No es un pago recibido. ' : 'Ahí no veo un pago recibido. ') + (c.texto || ''))], [boton('lleno', 'Vale', () => quita(false)), correo(), c.n ? boton('', 'No avisar de este remitente', () => quita(true)) : null]],
    mal:() => [[crea('p', 'co-mal', c.texto || 'No he podido leerlo.')], [boton('lleno', 'Volver a probar', () => manda({que:'prepara', id:c.id})), correo(), boton('', 'Descartar', () => quita(false))]],
  };
  function dibuja(){
    if(elegida !== undefined && elegida === (c.obra || 0)) elegida = undefined;
    campos = [];
    const alto = crea('div', 'co-cabeza'), abajo = crea('div', 'pa-abajo');
    const [cuerpo, botones] = (PINTA[c.como] || PINTA.mal)();
    alto.append(crea('p', 'pa-dia', c.n ? 'Pago por correo' : 'Pago en una captura'), crea('h3', '', c.quien || 'Sin nombre'), crea('p', 'pa-dia', c.asunto || ''));
    abajo.append(...botones.filter(Boolean));
    if(c.usd > 0) abajo.append(crea('span', 'co-costo', 'Claude ' + c.usd.toFixed(3).replace('.', ',') + ' $'));
    dice.textContent = dicho;
    t.replaceChildren(alto, ...cuerpo.filter(Boolean), abajo, dice);
    if(c.como === 'leyendo') mira();
  }
  t.pon = pon;
  dibuja();
  return t;
}

/* ---------- los registrados de un proyecto ---------- */
const COMO = {bien:'rg-bien', falta:'rg-mal', nose:'rg-mal', parte:'rg-mal'};
function uno(r, n, manos){
  const li = crea('li', 'rg-uno'), cabeza = crea('p', 'rg-cuanto'), pie = crea('p', 'rg-pie');
  cabeza.append(crea('b', '', [cifra(r.importe), r.moneda].filter(Boolean).join(' ') || 'Sin importe'), crea('span', '', [r.fecha || 'registrado el ' + r.apuntado, r.quien].filter(Boolean).join(' · ')));
  li.append(cabeza, crea('p', 'rg-donde', '«' + r.cuota.nombre + '»' + (r.cuota.senas ? ' · ' + r.cuota.senas : '') + ', en ' + r.tablero.nombre), crea('p', COMO[r.como] || '', r.dice + (r.visto ? ' (' + r.visto + ')' : '')));
  if(n){                                              // de los que no se sabe de quien son: si es de este
    pie.append(boton('ca-liso', 'Es de este proyecto', () => manos.manda({n, pago:{es:r.uid}})));
  }else{
    pie.append(boton('ca-liso', 'Volver a mirarlo', () => manos.manda({n:manos.n, pago:{mira:r.uid}})));
    if(r.como === 'falta' && r.cobro) pie.append(boton('ca-liso', 'Registrar lo que falta', () => manos.abre(r.cobro)));
    if(r.papel) pie.append(boton('ca-liso', 'Comprobante', () => manos.manda({n:manos.n, pago:{papel:r.uid}})));
    pie.append(boton('ca-liso', 'En Monday', () => manos.monday(r.tablero.id, r.cuota.id)), boton('ca-liso', 'No es de este', () => manos.manda({n:manos.n, pago:{quita:r.uid}})));
  }
  li.append(pie);
  return li;
}
function registrados(f, manos){
  const d = f.pagos || {lista:[], mas:0, sueltos:[]}, ul = crea('ul'), otros = crea('ul'), m = {...manos, n:f.n};
  if(d.danado) return [crea('p', 'callado cae', 'El archivo con los pagos registrados está dañado. Mira Ajustes, «Versión y copia de seguridad».')];
  if(f.solo_monday || !d.lista.length && !d.sueltos.length) return [];
  ul.append(...(d.lista.length ? d.lista.map(r => uno(r, 0, m)) : [crea('li', 'vacio', 'Ninguno todavía.')]));
  if(d.mas) ul.append(crea('li', 'vacio', 'y ' + d.mas + ' más: pregúntale a LIV por fechas.'));
  otros.append(...d.sueltos.map(r => uno(r, f.n, m)));
  return [crea('h5', '', 'Pagos registrados desde LIV'), ul, ...(d.sueltos.length ? [crea('h5', '', 'Sin proyecto: ¿alguno es de este?'), otros] : [])];
}

/* ---------- los ajustes ---------- */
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
    s.append(crea('small', '', nota));
    l.append(i, s);
    return l;
  };
  function dibuja(){
    if(!d){ caja.replaceChildren(crea('p', 'callado', dice || 'Mirando…')); return; }
    const uno = crea('section'), dos = crea('section'), tres = crea('section'), pie = crea('p', 'pr-dice', dice);
    uno.append(crea('h3', '', 'Pagos'),
      crea('p', 'callado', 'Si te llegan por WhatsApp, pega la captura en LIV con Ctrl+V y pulsa «Registrar este pago».'),
      casilla('Avisarme cuando llegue uno por correo', d.avisa, v => cambia({avisa:v}), 'Lo reconozco por sus palabras, sin gastar en Claude.'),
      casilla('Leerlo y prepararlo sin preguntar', d.sola, v => cambia({sola:v}), 'Claude lee el correo y el comprobante: unos céntimos cada uno. En Monday no cambia nada hasta tu clic.'));
    if(!d.correo) uno.append(crea('p', 'pr-mal', 'Falta poner tu correo.'));
    if(!d.monday) uno.append(crea('p', 'pr-mal', 'Falta conectar Monday, en «Conexiones».'));
    dos.append(crea('h3', '', 'Dónde se registran'));
    if(d.tableros.length){
      const l = crea('label', 'pa-hora-de', 'Tablero de cobros '), s = crea('select');
      if(!d.tablero) s.append(opcion('', 'Elige uno…'));
      s.append(...d.tableros.map(x => opcion(x.id, x.nombre + (x.espacio ? ' · ' + x.espacio : ''))));
      s.value = d.tablero ? d.tablero.id : '';
      s.onchange = () => s.value && cambia({tablero:s.value});
      l.append(s);
      dos.append(l, crea('p', 'callado', d.guia ? 'Sigo las reglas de tu guía de Monday.' : 'Sin tu guía de Monday no sé qué columnas exiges: súbela en el panel de Monday.'));
    }else dos.append(crea('p', 'callado', 'No veo ningún tablero con un estado «Pagado». Actualiza el mapa en el panel de Monday.'));
    if(d.callados.length){
      tres.append(crea('h3', '', 'Remitentes de los que no aviso'));
      for(const x of d.callados){
        const p = crea('p', 'co-callado', x + ' ');
        p.append(boton('', 'Volver a avisar', () => cambia({vuelve:x})));
        tres.append(p);
      }
    }
    pie.setAttribute('role', 'status');
    caja.replaceChildren(uno, dos, ...(d.callados.length ? [tres] : []), pie);
  }
  dibuja();
  manos.pon(caja);
  try{ d = await manos.pide({}); }catch(e){ dice = llano(e); }
  dibuja();
}
return Object.freeze({tarjeta, registrados, ajustes});
})();
