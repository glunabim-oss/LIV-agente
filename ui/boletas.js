'use strict';
/* La pestana «SII»: la contabilidad de las boletas de honorarios y cada mes del F29.
     LivBoletas.arranca(manos)    una vez, al abrir
     LivBoletas.trae(mes)         pedir el mes que se mira; sin el, el de ahora mismo en pantalla
   Cinco vistas: el resumen del año con lo que toca, el mes y su F29, el libro, lo que falta por cobrar y los clientes.
   manos = {escena(datos), boletas(cuerpo), subeBoleta(archivo, para, cual), cual()}.

   A la izquierda, la vista. A la derecha, una hoja cada vez: lo que toca, el F29, una boleta,
   la que se escribe, la que se aprueba o el informe que se acaba de leer. Las cuentas vienen hechas del PC: aqui no se calcula nada.
   Lo que es de practica va siempre rotulado. Nombres y conceptos son de otros: entran como texto. */
const LivBoletas = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, ...dentro) => { const e = document.createElement(tag); if(clase) e.className = clase; e.append(...dentro.filter(d => d !== null && d !== undefined && d !== '')); return e; };
const boton = (clase, texto, hace) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = hace; return b; };
const llano = e => String((e && e.message) || 'No se ha podido hacer.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const cuantas = (n, una, varias) => n + ' ' + (n === 1 ? una : varias);
const v = {panel:null, vista:'resumen', mes:'', anio:0, filtro:{}, lado:{que:'mes'}, dice:'', mal:false, hecho:false, va:false, pedido:0};
const pide = () => ({mes:v.mes, anio:v.anio || null, filtro:v.filtro});
let manos = null;

/* ---------- pedir y hacer ---------- */
async function trae(mes){
  const n = ++v.pedido;
  if(mes !== undefined && mes !== v.mes){ v.mes = mes; v.lado = {que:'mes'}; }
  try{ const p = await manos.escena({cual:'boletas', ...pide()}); if(n !== v.pedido) return; v.panel = p; }
  catch(e){ if(n !== v.pedido) return; v.dice = llano(e); v.mal = true; }
  pinta();
}
// Ir a una vista, y si hace falta a otro mes o a una boleta suya. El filtro del libro es de un año: al cambiarlo se quita.
function ve(d){
  if(d.vista) v.vista = d.vista;
  if(d.anio && d.anio !== v.anio){ v.anio = d.anio; v.filtro = {}; }
  if(d.filtro) v.filtro = d.filtro;
  if(d.mes) v.mes = d.mes;
  v.lado = d.lado || {que:'mes'}; v.dice = ''; v.hecho = false;
  const l = $('boLista'); if(l.scrollTo && d.vista) l.scrollTo(0, 0);
  return trae();
}
function di(texto, mal){ v.dice = texto || ''; v.mal = !!mal; const p = $('boDice'); p.textContent = v.dice; p.hidden = !v.dice; p.classList.toggle('mal', v.mal);
  if(v.hecho && !v.mal && v.dice) p.append(' ', boton('ca-liso', 'Abrirlo', () => haz({que:'abre_hecho'}))); }
async function haz(cuerpo, luego){               // un boton cada vez: mientras contesta no se pulsa otro
  if(v.va) return null;
  v.va = true; v.hecho = false; apaga(true); di('Un momento…');
  try{
    const sale = await manos.boletas({...pide(), ...cuerpo});
    v.va = false;
    if(sale.panel){ v.panel = sale.panel; v.mes = sale.panel.mes; v.pedido++; }
    v.dice = sale.dice || ''; v.mal = false; v.hecho = !!sale.hecho;
    if(luego) luego(sale);
    pinta();
    return sale;
  }catch(e){
    v.va = false; apaga(false); di(llano(e), true);
    // Una emision que falla deja su rastro en el panel: se vuelve a leer, sin perder lo que dijo.
    if(cuerpo.que === 'aprueba'){ v.lado = {que:'mes'}; const dicho = v.dice; await trae(); di(dicho, true); }
    return null;
  }
}
const apaga = si => { for(const c of [$('boLista'), $('boLado')]) for(const b of c.querySelectorAll('button')) b.disabled = si; };
const mira = lado => { v.lado = lado; v.hecho = false; di(''); pinta(); const l = $('boLado'); if(l.scrollTo) l.scrollTo(0, 0); if(l.scrollIntoView && lado.que !== 'mes') l.scrollIntoView({block:'nearest'}); };
function elige_archivo(para, cual, acepta, luego){
  const f = $('boArchivo');
  f.accept = acepta; f.value = '';
  f.onchange = async () => {
    if(!f.files || !f.files[0] || v.va) return;
    v.va = true; apaga(true); di('Leyendo el archivo…');
    try{ const sale = await manos.subeBoleta(f.files[0], para, cual); v.va = false; di(''); luego(sale); }
    catch(e){ v.va = false; apaga(false); di(llano(e), true); }
  };
  f.click();
}
const importa = () => elige_archivo('informe', '', '.xls,.xlsx,.csv,.txt,.htm,.html', s => mira({que:'informe', informe:s.informe}));

/* ---------- piezas ---------- */
const campo = (titulo, entra, nota) => crea('label', 'pe-campo', crea('span', '', titulo), entra, nota ? crea('small', '', nota) : null);
function entra(tipo, valor, mas){ const e = crea('input'); e.type = tipo; e.value = valor || ''; Object.assign(e, mas || {}); return e; }
function opciones(pares, valor){ const s = crea('select'); for(const [k, t] of pares){ const o = crea('option', '', t); o.value = k; s.append(o); } s.value = valor || ''; return s; }
const pares = (lista, clase) => crea('dl', 'bo-datos' + (clase ? ' ' + clase : ''), ...lista.filter(([, t]) => t).map(([k, t]) => crea('div', '', crea('dt', '', k), crea('dd', '', t))));
const ojos = lista => lista && lista.length ? crea('ul', 'bo-ojos', ...lista.map(t => crea('li', '', t))) : null;
const chapa = (texto, clase) => crea('b', 'bo-chapa' + (clase ? ' ' + clase : ''), texto);
const cierra = () => boton('ca-liso', v.vista === 'mes' ? 'Volver al mes' : 'Cerrar', () => mira({que:'mes'}));
const titulo = (texto, nota) => [crea('h3', '', texto), nota ? crea('p', 'callado', nota) : null];

/* ---------- tablas: las cifras a la derecha, y el total abajo ---------- */
// cols: [titulo, clase, celda(fila)]. Con `abre`, la fila entera se pulsa, y su primera celda es un boton para el teclado.
function tabla(nombre, cols, filas, mas){
  const {abre, total, clase, hoy} = mas || {};
  const t = crea('table', 'bo-tabla'); t.ariaLabel = nombre;
  t.append(crea('thead', '', crea('tr', '', ...cols.map(([x, c]) => { const h = crea('th', c, x); h.scope = 'col'; return h; }))));
  t.append(crea('tbody', '', ...filas.map(f => {
    const r = crea('tr', [abre ? 'pulsa' : '', clase ? clase(f) : '', hoy && hoy(f) ? 'elegida' : ''].filter(Boolean).join(' '));
    cols.forEach(([, c, da], n) => { const x = da(f); r.append(crea('td', c, n === 0 && abre ? boton('bo-ir', x, null) : x)); });
    if(abre) r.onclick = () => v.va ? null : abre(f);
    return r;
  })));
  if(total) t.append(crea('tfoot', '', crea('tr', '', ...total.map((x, n) => crea('td', cols[n][1], x)))));
  return crea('div', 'bo-rueda', t);
}
const elige_anio = p => { const s = opciones(p.libro.anios.map(a => [String(a), 'Año ' + a]), String(p.libro.anio)); s.ariaLabel = 'Qué año'; s.onchange = () => ve({anio:Number(s.value)}); return s; };
const a_excel = p => boton('', 'Pasar a Excel', () => haz({que:'excel', anio:p.libro.anio}));
const cifras = lista => crea('div', 'bo-cifras', ...lista.map(([t, n, nota]) => crea('div', '', crea('span', '', t), crea('strong', '', n), crea('small', '', nota))));
const nada = () => crea('p', 'callado', 'Aún no hay boletas de este año. Descarga el «Informe mensual de boletas emitidas» en el SII y tráelo con «Importar informe».');
const COBRO = {cobrada:'bien', en_parte:'ojo', de_mas:'ojo'};
const plata = (t, k, mas) => [t, 'n' + (mas ? ' ' + mas : ''), x => x[k]];
const CIFRAS = [plata('Bruto', 'bruto'), plata('Retenido', 'retenido', 'imp'), plata('Cód. 152', 'ppm', 'imp'), plata('Líquido', 'liquido', 'seg'), plata('Cobrado', 'cobrado', 'seg'), plata('Por cobrar', 'saldo')];
const sumas = s => [s.bruto, s.retenido, s.ppm, s.liquido, s.cobrado, s.saldo];
const de_quien = x => crea('span', 'bo-quien', crea('b', '', x.nombre), crea('span', '', x.rut));

function el_resumen(p){
  const l = p.libro;
  return [crea('div', 'bo-mes', elige_anio(p), a_excel(p)), cifras(l.cifras),
    l.sin_quien ? crea('p', 'bo-aviso mal', 'En ' + cuantas(l.sin_quien, 'boleta', 'boletas') + ' no consta quién paga el impuesto: lo retenido y el código 152 pueden cambiar.') : null,
    crea('h4', '', 'Mes a mes'),
    tabla('El año mes a mes', [['Mes', '', m => m.nombre], ['Boletas', 'n', m => m.vacio ? '–' : String(m.boletas)], ...CIFRAS.map(([t, c, da]) => [t, c, m => m.vacio ? '–' : da(m)]), ['F29', '', m => m.f29 ? chapa(m.f29, m.tono) : '']], l.meses,
      {abre:m => ve({vista:'mes', mes:m.mes}), clase:m => m.futuro || m.vacio ? 'vacia' : '', total:['Total', String(l.suma.boletas), ...sumas(l.suma), '']}),
    crea('p', 'callado', 'Cada boleta cuenta en el mes de su fecha. Pulsa un mes para ver sus boletas y su F29.')];
}
function el_libro(p){
  const l = p.libro, f = l.filtro, con = (k, nombre, todos, lista) => { const s = opciones([['', todos], ...lista], f[k]); s.ariaLabel = nombre; s.onchange = () => ve({filtro:{...f, [k]:s.value}}); return s; };
  const s = [crea('div', 'bo-mes', elige_anio(p), con('mes', 'Mes', 'Todos los meses', l.elige.meses), con('quien', 'Cliente', 'Todos los clientes', l.elige.quienes), con('como', 'Cobro', 'Cobradas y sin cobrar', l.elige.como), a_excel(p))];
  if(!l.filas.length) return [...s, f.mes || f.quien || f.como ? crea('p', 'callado', 'Ninguna boleta cumple eso.') : nada()];
  s.push(tabla('Libro de honorarios', [['N.º', 'n', b => String(b.folio)], ['Fecha', '', b => b.fecha], ['Cliente', 'ancha', de_quien], ['Trabajo', 'ancha seg', b => crea('span', 'bo-quien', crea('span', 'dos', b.glosa), crea('span', '', b.proyecto))], ...CIFRAS, ['Cobro', '', b => chapa(b.dice, COBRO[b.como] || 'gris')]], l.filas,
    {abre:abre_boleta, clase:b => b.vale ? '' : 'nula', hoy:b => v.lado.id === b.id, total:['', 'Total', cuantas(l.total.boletas, 'boleta', 'boletas') + (l.total.anuladas ? ', ' + cuantas(l.total.anuladas, 'anulada', 'anuladas') : ''), '', ...sumas(l.total), '']}));
  if(l.de_mas) s.push(crea('p', 'callado', 'Te han pagado ' + l.total.de_mas + ' de más. No se resta de lo que falta por cobrar.'));
  return s;
}
function por_cobrar(p){
  const c = p.libro.cobrar;
  if(!c.boletas) return [crea('p', 'bo-bien', 'No consta nada por cobrar.')];
  const s = [cifras([['Por cobrar', c.total, cuantas(c.boletas, 'boleta', 'boletas') + ', de cualquier año'], ...c.tramos.map(([t, n]) => [t, n, 'desde la fecha de la boleta'])])];
  for(const x of c.clientes) s.push(crea('h4', 'bo-debe', crea('span', '', x.nombre), crea('strong', '', x.total)),
    tabla('Lo que falta de ' + x.nombre, [['N.º', 'n', b => String(b.folio)], ['Fecha', '', b => b.fecha], ['Trabajo', 'ancha', b => b.glosa], plata('Líquido', 'liquido', 'seg'), plata('Cobrado', 'cobrado', 'seg'), plata('Falta', 'saldo'), ['Días', 'n', b => crea('b', b.tramo ? 'bo-tarde' : '', String(b.dias))]], x.boletas, {abre:abre_boleta, hoy:b => v.lado.id === b.id}));
  s.push(crea('p', 'callado', 'Es lo que no tiene cobro apuntado aquí. Antes de reclamar, mira tu banco; si ya te pagaron, abre la boleta y apúntalo.'));
  return s;
}
function los_clientes(p){
  const l = p.libro, s = [crea('div', 'bo-mes', elige_anio(p), a_excel(p))];
  if(!l.clientes.length) return [...s, nada()];
  return [...s, tabla('Clientes del año', [['Cliente', 'ancha', c => c.nombre], ['RUT', '', c => c.rut], ['Boletas', 'n', c => String(c.boletas)], ...CIFRAS], l.clientes,
    {abre:c => ve({vista:'libro', filtro:{quien:c.quien}}), total:['Total', '', String(l.suma.boletas), ...sumas(l.suma)]}),
    crea('p', 'callado', '«Retenido» es lo que debería decir el certificado de honorarios que te entregue cada uno: compáralos antes de tu Renta. Pulsa un cliente para ver sus boletas.')];
}
const abre_boleta = b => ve({mes:b.mes, lado:{que:'boleta', id:b.id}});
function lo_que_toca(p){                              // a la derecha del resumen
  const l = p.libro.toca, s = titulo('Qué toca', l.length ? 'Lo que tiene plazo o hay que mirar, primero.' : '');
  if(!l.length) return [...s, p.libro.anios.length > 1 || p.libro.suma.boletas ? crea('p', 'bo-bien', 'Nada pendiente que me conste.') : nada()];
  return [...s, crea('ul', 'bo-toca', ...l.map(x => { const b = boton('bo-abre' + (x.ojo ? ' ojo' : ''), '', () => ve(x.va)); b.append(...[crea('b', '', x.que), x.cuando ? crea('em', '', 'Plazo: ' + x.cuando) : null, x.nota ? crea('span', '', x.nota) : null].filter(Boolean)); return crea('li', '', b); })),
    crea('p', 'callado', 'Los plazos son los del SII para presentar por internet. Si caen en feriado, confírmalos allí.')];
}

/* ---------- a la izquierda: el mes ---------- */
function duda(d){
  const c = crea('section', 'bo-duda');
  c.append(crea('h4', '', d.practica ? 'Práctica: no sé si salió' : 'No sé si esta boleta salió'), crea('p', '', [d.titulo, ...d.puntos, d.cuando].filter(Boolean).join(' · ')));
  if(d.parecidas.length) c.append(crea('p', '', 'En el listado hay ' + (d.parecidas.length === 1 ? 'una nueva igual.' : 'varias nuevas iguales.') + ' ¿Es la tuya? Yo no lo doy por hecho.'));
  const b = crea('div', 'bo-botones');
  for(const p of d.parecidas) b.append(boton('', 'Sí, es la n.º ' + p.folio, () => haz({que:'es_la', id:d.id, folio:p.folio})));
  b.append(boton('', 'Volver a mirar', () => haz({que:'mira', id:d.id})), boton('ca-liso', d.anula ? 'No se anuló' : 'He mirado en el SII y no salió', () => haz({que:'no_salio', id:d.id})));
  c.append(b, crea('p', 'callado', 'Mientras no se aclare, no mando ninguna otra.'));
  return c;
}
function preparada(b){
  const f = crea('li', 'bo-fila bo-prep' + (v.lado.id === b.id ? ' elegida' : ''));
  const abre = boton('bo-abre', '', () => mira({que:'preparada', id:b.id}));
  abre.append(crea('span', 'bo-quien', crea('b', '', b.nombre), crea('span', '', b.glosa)), crea('em', '', b.fecha), crea('strong', '', b.bruto), crea('span', 'bo-como', chapa(b.en_curso ? 'Sin aclarar' : b.dicha ? 'Falta su número' : 'Sin emitir', b.en_curso ? 'mal' : 'gris')));
  f.append(abre);
  return f;
}
function fila(b){
  const f = crea('li', 'bo-fila' + (v.lado.id === b.id ? ' elegida' : '') + (b.estado === 'anulada' ? ' nula' : ''));
  const abre = boton('bo-abre', '', () => mira({que:'boleta', id:b.id}));
  const como = b.estado !== 'vigente' ? chapa(b.estado_dice, b.estado === 'anulada' ? 'gris' : 'ojo') : chapa(b.cobro, COBRO[b.como] || 'gris');
  abre.append(crea('span', 'bo-quien', crea('b', '', b.nombre), crea('span', '', ['n.º ' + b.folio, b.modalidad === 'receptor' ? 'te retienen' : b.modalidad === 'emisor' ? 'pagas tú' : 'no consta quién paga', b.proyecto].filter(Boolean).join(' · '))),
    crea('em', '', b.fecha), crea('strong', '', b.bruto), crea('span', 'bo-como', b.prueba ? chapa('Práctica', 'prueba') : null, como, b.ojo.length ? chapa('OJO', 'ojo') : null));
  f.append(abre);
  return f;
}
function siempre(p){                                 // lo que se ve en todas las vistas: no puede quedar escondido en una
  const sale = [];
  if(p.practica) sale.push(crea('p', 'bo-aviso', chapa('Práctica', 'prueba'), ' Estás practicando: nada de lo que emitas aquí llega al SII ni entra en las cuentas.'));
  if(p.raros) sale.push(crea('p', 'bo-aviso mal', 'Hay ' + cuantas(p.raros, 'boleta guardada que no entiendo', 'boletas guardadas que no entiendo') + '. No la' + (p.raros === 1 ? '' : 's') + ' cuento ni la' + (p.raros === 1 ? '' : 's') + ' borro.'));
  return [...sale, ...p.dudas.map(duda)];
}
function el_mes(p){
  const m = p.del_mes, sale = [];
  const elige = opciones(p.meses.map(x => [x.mes, x.nombre.charAt(0).toUpperCase() + x.nombre.slice(1) + ' · ' + x.como]), p.mes);
  if(!p.meses.some(x => x.mes === p.mes)){ const o = crea('option', '', m.nombre); o.value = p.mes; elige.prepend(o); elige.value = p.mes; }
  elige.ariaLabel = 'Qué mes'; elige.onchange = () => ve({mes:elige.value});
  sale.push(crea('div', 'bo-mes', elige));
  sale.push(cifras(m.cifras));
  if(p.preparadas.length) sale.push(crea('h4', '', 'Preparadas, sin emitir'), crea('ul', 'bo-lista', ...p.preparadas.map(preparada)));
  if(p.por_facturar.length){
    sale.push(crea('h4', '', 'Estados de pago sin boleta'), crea('ul', 'bo-lista', ...p.por_facturar.map(x => {
      const f = crea('li', 'bo-fila bo-suelta');
      f.append(crea('span', 'bo-quien', crea('b', '', x.proyecto), crea('span', '', ['n.º ' + x.n, x.concepto, x.fecha].filter(Boolean).join(' · '))), crea('strong', '', x.monto),
        boton('ca-liso', 'Preparar boleta', async () => { const s = await haz({que:'de_pago', cuenta:x.cuenta, id:x.id}); if(s) mira({que:'forma', datos:s.datos}); }));
      return f;
    })));
  }
  sale.push(crea('h4', '', 'Boletas de ' + m.nombre));
  if(p.boletas.length) sale.push(crea('ul', 'bo-lista', ...p.boletas.map(fila)));
  else sale.push(crea('p', 'callado', 'No tengo ninguna de este mes. Descarga el «Informe mensual de boletas emitidas» en el SII y suéltalo aquí con «Importar informe».'));
  sale.push(crea('p', 'callado', 'Datos del mes: ' + m.origen.charAt(0).toLowerCase() + m.origen.slice(1) + '.' + (m.informes.length ? ' Último informe: ' + m.informes[m.informes.length - 1].cuando + '.' : '')));
  return sale;
}

/* ---------- a la derecha: una hoja cada vez ---------- */
function del_mes(p){
  const m = p.del_mes, s = [...titulo('F29 de ' + m.nombre, m.como)];
  s.push(pares([['En el código 152', m.cifras[3][1]], ['Plazo por internet', m.plazo]], 'grande'), crea('p', 'callado', m.plazo_nota));
  if(m.faltan.length) s.push(crea('h5', '', 'Qué falta'), crea('ul', 'bo-puntos', ...m.faltan.map(t => crea('li', '', t))));
  else s.push(crea('p', 'bo-bien', 'De tus boletas no falta nada.'));
  if(m.avisos.length) s.push(crea('h5', '', 'Para mirar'), ojos(m.avisos));
  s.push(crea('p', 'callado', 'Solo son tus boletas de honorarios. Si tienes IVA u otros impuestos, no están aquí.'));
  s.push(crea('div', 'bo-botones', boton('fuerte', 'Hacer el expediente', () => haz({que:'expediente', mes:p.mes})), boton('', 'Apuntar que lo presenté', () => mira({que:'presenta'})), boton('', 'Apuntar el pago', () => mira({que:'paga'}))));
  if(m.presentaciones.length){
    s.push(crea('h5', '', 'Presentaciones'));
    for(const x of m.presentaciones){
      const c = crea('div', 'bo-caja', crea('b', '', x.dice), pares([['Folio', x.folio], ['Fecha', x.fecha], ['Código 152', x.ppm], ['Total del formulario', x.total], ['Nota', x.nota]]));
      if(x.estado === 'presentada') c.append(crea('div', 'bo-botones', boton('ca-liso', 'El SII la aceptó', () => haz({que:'contesta', mes:p.mes, id:x.id, estado:'aceptada'})), boton('ca-liso', 'Tiene observaciones', () => haz({que:'contesta', mes:p.mes, id:x.id, estado:'observada'}))));
      s.push(c);
    }
  }
  if(m.pagos.length || m.debe){
    s.push(crea('h5', '', 'Pagos'));
    for(const x of m.pagos) s.push(crea('div', 'bo-pago', crea('span', '', x.fecha), crea('strong', '', x.monto), x.doc ? boton('ca-liso', 'Ver comprobante', () => haz({que:'abre', archivo:x.doc})) : crea('span', 'callado', 'sin comprobante'), boton('ca-liso', 'Quitar', () => haz({que:'quita_pago', mes:p.mes, id:x.id}))));
    if(m.debe) s.push(crea('p', 'callado', 'Falta por constar: ' + m.debe + '.'));
  }
  s.push(crea('p', 'callado', 'Lo presentas y lo pagas tú en el SII. LIV no puede hacerlo, y lo que apuntes aquí es lo que tú dices.'));
  return s;
}
function forma(p){                                    // preparar una nueva o corregir la que hay
  const d = v.lado.datos || {}, id = v.lado.id || '';
  const f = {nombre:entra('text', d.nombre, {maxLength:120}), rut:entra('text', d.rut, {maxLength:14, placeholder:'12.345.678-5'}), glosa:crea('textarea'), bruto:entra('text', d.bruto, {inputMode:'numeric', placeholder:'1.000.000'}),
    modalidad:opciones([['', 'Elige…'], ['receptor', 'Me lo retiene quien paga'], ['emisor', 'Lo pago yo en el F29']], d.modalidad), fecha:entra('date', d.iso || p.hoy), proyecto:opciones([['', 'Sin proyecto'], ...p.proyectos.map(n => [n, n])], d.proyecto),
    direccion:entra('text', d.direccion, {maxLength:120}), comuna:entra('text', d.comuna, {maxLength:60})};
  f.glosa.value = d.glosa || ''; f.glosa.maxLength = 250;
  const manda = () => haz({que:'prepara', id, ...Object.fromEntries(Object.entries(f).map(([k, e]) => [k, e.value])), ...(d.pago ? {pago:d.pago} : {})}, s => { v.lado = {que:'preparada', id:s.preparada}; });
  return [...titulo(id ? 'Corregir la boleta' : 'Preparar una boleta', 'Aquí no se emite nada: primero la ves entera.'), campo('Quién te paga', f.nombre), campo('Su RUT', f.rut), campo('Qué trabajo', f.glosa), campo('Bruto, en pesos', f.bruto),
    campo('El impuesto', f.modalidad, (d.pago && d.modalidad ? 'Puse lo de su última boleta: compruébalo. ' : '') + (p.tasa ? 'Este año es el ' + p.tasa + ' del bruto. Las cuentas las hago yo.' : '')), campo('Fecha de la boleta', f.fecha, 'De ella salen la tasa y el mes del F29.'), campo('Proyecto', f.proyecto),
    crea('details', 'bo-mas', crea('summary', '', 'Su dirección (no hace falta)'), campo('Dirección', f.direccion), campo('Comuna', f.comuna)),
    crea('div', 'bo-botones', boton('fuerte', id ? 'Guardar los cambios' : 'Preparar', manda), id ? boton('', 'Dejarla como estaba', () => mira({que:'preparada', id})) : cierra())];
}
function la_preparada(p){
  const b = p.preparadas.find(x => x.id === v.lado.id);
  if(!b){ v.lado = {que:'mes'}; return del_mes(p); }
  const s = [...titulo(b.nombre, b.en_curso ? 'Se mandó y no sé si salió. Se aclara a la izquierda.' : 'Sin emitir'), pares(b.renglones), b.proyecto ? pares([['Proyecto', b.proyecto]]) : null, ojos(b.ojo)];
  for(const x of b.son) s.push(crea('div', 'bo-caja', crea('p', '', 'En el informe del SII hay una igual: la n.º ' + x.folio + ', del ' + x.fecha + '. ¿Es esta?'), boton('', 'Sí, es la n.º ' + x.folio, () => haz({que:'es_esta', id:b.id, boleta:x.id}, () => { v.lado = {que:'boleta', id:x.id}; }))));
  if(b.en_curso) return [...s, cierra()];
  if(!b.dicha){
    const c = p.conector, folio = entra('text', '', {inputMode:'numeric', maxLength:12, placeholder:'n.º'});
    s.push(crea('h5', '', 'Emitirla'));
    if(c.emite) s.push(crea('div', 'bo-botones', boton(c.real ? 'fuerte' : '', c.real ? 'Revisar y emitir' : 'Practicar la emisión', () => revisa('emitir', b.id)), c.real ? null : crea('span', 'callado', 'No llega al SII.')));
    if(!c.real || !c.emite) s.push(crea('ol', 'bo-pasos', crea('li', '', 'Abre el SII, entra con tu clave y copia estos datos. ', boton('ca-liso', 'Abrir el SII', () => haz({que:'sii'}))),
      crea('li', '', 'Cuando salga, apunta su número: ', crea('span', 'bo-folio', folio, boton('', 'Apuntar', () => haz({que:'apunta', folio:folio.value, preparada:b.id}, () => { v.lado = {que:'mes'}; }))))));
  }
  return [...s, crea('div', 'bo-botones', b.dicha ? null : boton('', 'Corregir', () => mira({que:'forma', id:b.id, datos:b})), b.dicha ? null : boton('ca-liso', 'Descartarla', () => haz({que:'descarta', id:b.id}, () => { v.lado = {que:'mes'}; })), cierra())];
}
async function revisa(accion, boleta, causa){ const s = await haz({que:'revisa', accion, boleta, causa}); if(s) mira({que:'hoja', hoja:s.hoja, vuelve:v.lado}); }
function la_hoja(){                                   // lo que se aprueba: entero, y con lo que pasa si se pulsa
  const x = v.lado.hoja, vuelve = v.lado.vuelve;
  return [crea('h3', '', x.que === 'anular' ? 'Anular una boleta' : 'Emitir una boleta'), crea('p', 'bo-aviso' + (x.real ? ' mal' : ''), x.cabeza), pares(x.renglones), ojos(x.ojo),
    crea('div', 'bo-botones', boton('fuerte', x.si, () => haz({que:'aprueba', huella:x.huella}, () => { v.lado = {que:'mes'}; })), boton('', 'No, déjalo como está', () => mira(vuelve)))];
}
function la_boleta(p){
  const b = p.boletas.find(x => x.id === v.lado.id);
  if(!b){ v.lado = {que:'mes'}; return del_mes(p); }
  const s = [crea('h3', '', 'N.º ' + b.folio + ' · ' + b.nombre), crea('p', 'bo-chapas', b.prueba ? chapa('Práctica, no es real', 'prueba') : null, chapa(b.estado_dice, b.estado === 'vigente' ? 'bien' : 'ojo'), chapa(b.fuente, b.oficial && !b.prueba ? 'bien' : 'gris'))];
  s.push(pares([['Fecha', b.fecha], ['Emitida el', b.emitida !== b.fecha ? b.emitida : ''], ['RUT', b.rut], ['Trabajo', b.glosa], ['Bruto', b.bruto], ['Te retienen', b.modalidad === 'emisor' ? '' : b.ret_receptor], ['Pagas tú en el F29', b.modalidad === 'receptor' ? '' : b.ppm], ['Te tienen que pagar', b.liquido]]), ojos(b.ojo));
  if(!b.modalidad) s.push(crea('div', 'bo-botones', boton('', 'Me retuvieron', () => haz({que:'quien', id:b.id, modalidad:'receptor'})), boton('', 'Lo pago yo', () => haz({que:'quien', id:b.id, modalidad:'emisor'}))));
  const obra = opciones([['', 'Sin proyecto'], ...p.proyectos.map(n => [n, n])], b.proyecto);
  obra.onchange = () => haz({que:'proyecto', id:b.id, proyecto:obra.value});
  s.push(campo('Proyecto', obra), crea('h5', '', 'Cobro: ' + b.cobro.toLowerCase()));
  for(const c of b.cobros) s.push(crea('div', 'bo-pago', crea('span', '', c.fecha), crea('strong', '', c.monto), crea('span', 'callado', c.de), boton('ca-liso', 'Quitar', () => haz({que:'quita_cobro', id:b.id, cobro:c.id}))));
  if(b.estado !== 'anulada' && b.falta){
    for(const x of b.posibles) s.push(crea('div', 'bo-pago', crea('span', '', x.fecha), crea('span', '', x.dice), crea('span', 'callado', x.porque), boton('ca-liso', 'Es este', () => haz({que:'cobro', id:b.id, ref:x.ref}))));
    const cuanto = entra('text', b.falta, {inputMode:'numeric'}), dia = entra('date', p.hoy, {max:p.hoy});
    s.push(crea('div', 'bo-cobro', campo('Me han pagado', cuanto), campo('El día', dia), boton('', 'Apuntar el cobro', () => haz({que:'cobro', id:b.id, monto:cuanto.value, fecha:dia.value}))), crea('p', 'callado', 'Mira siempre que esté en tu banco.'));
  }
  s.push(crea('h5', '', 'Original'));
  for(const d of b.docs) s.push(boton('ca-liso bo-doc', d.nombre, () => haz({que:'abre', archivo:d.archivo})));
  s.push(boton('ca-liso', b.docs.length ? 'Añadir otro' : 'Guardar aquí el PDF', () => elige_archivo('boleta', b.id, '.pdf,.png,.jpg,.jpeg', () => trae())));
  s.push(crea('details', 'bo-mas', crea('summary', '', 'Qué ha pasado con ella'), crea('ul', 'bo-puntos', ...b.historia.map(h => crea('li', '', h.cuando + ' · ' + h.que)))));
  if(b.anulable){
    const causa = opciones([['', 'Por qué…'], ...Object.entries(p.causas)], '');
    s.push(crea('div', 'bo-botones', causa, boton('', b.prueba ? 'Practicar la anulación' : 'Revisar y anular', () => revisa('anular', b.id, Number(causa.value) || null))));
  }
  return [...s, cierra()];
}
function el_informe(p){
  const i = v.lado.informe, s = [...titulo('Lo que trae el informe', 'Aún no he guardado nada.')], tope = 30;
  s.push(pares([['Archivo', i.nombre], ['Meses', i.meses.join(', ')], ['Boletas', String(i.filas)], ['Nuevas', String(i.nuevas.length)], ['Cambian', String(i.cambian.length)], ['Ya estaban igual', String(i.iguales)]]), ojos([...i.avisos, ...i.chocan]));
  if(i.nuevas.length) s.push(crea('h5', '', 'Nuevas'), crea('ul', 'bo-puntos', ...i.nuevas.slice(0, tope).map(x => crea('li', '', ['n.º ' + x.folio, x.fecha.split('-').reverse().join('/'), x.nombre, x.bruto, x.estado].join(' · ')))), i.nuevas.length > tope ? crea('p', 'callado', 'Y ' + (i.nuevas.length - tope) + ' más.') : null);
  if(i.cambian.length) s.push(crea('h5', '', 'Cambian'), crea('ul', 'bo-puntos', ...i.cambian.slice(0, tope).map(x => crea('li', '', 'n.º ' + x.folio + ': ' + x.que.join('; ')))));
  if(i.malas.length) s.push(crea('h5', '', 'No las entiendo, y no entran'), crea('ul', 'bo-puntos', ...i.malas.slice(0, tope).map(x => crea('li', '', x))));
  const mes = entra('month', i.mes || p.mes);
  if(!i.filas) s.push(campo('¿De qué mes es?', mes, 'El informe no trae ninguna boleta.'));
  if(i.mes || !i.filas) s.push(crea('p', 'callado', 'Lo apunto como descargado hoy. Si lo bajaste otro día, descárgalo otra vez: puede faltar alguna.'));
  else s.push(crea('p', 'callado', 'Trae varios meses: guardo las boletas, pero para dar un mes por completo hace falta su informe mensual.'));
  return [...s, crea('div', 'bo-botones', boton('fuerte', i.filas ? 'Guardar lo que trae' : 'Guardar: ese mes no emití', () => haz({que:'importa', clave:i.clave, mes:i.filas ? i.mes : mes.value}, () => { v.lado = {que:'mes'}; })), cierra())];
}
function pega(){
  const t = crea('textarea', 'bo-pega');
  t.placeholder = 'Copia la tabla entera en la página del SII, con sus títulos, y pégala aquí.';
  return [...titulo('Pegar la tabla del SII'), campo('La tabla', t), crea('div', 'bo-botones', boton('fuerte', 'Leerla', async () => { const s = await haz({que:'pega', texto:t.value}); if(s) mira({que:'informe', informe:s.informe}); }), cierra())];
}
function presenta(p){
  const f = {folio:entra('text', '', {inputMode:'numeric', maxLength:20}), fecha:entra('date', p.hoy, {max:p.hoy}), ppm:entra('text', p.del_mes.cifras[3][1], {inputMode:'numeric'}), total:entra('text', '', {inputMode:'numeric', placeholder:'El de abajo del formulario'})};
  return [...titulo('Apuntar que presentaste el F29', 'De ' + p.del_mes.nombre + '. LIV no lo presenta ni lo comprueba: guarda lo que tú dices.'), campo('Folio que te dio el SII', f.folio), campo('Qué día', f.fecha), campo('Lo que pusiste en el código 152', f.ppm), campo('Total a pagar del formulario', f.total),
    crea('div', 'bo-botones', boton('fuerte', 'Apuntarlo', () => haz({que:'presenta', mes:p.mes, ...Object.fromEntries(Object.entries(f).map(([k, e]) => [k, e.value]))}, () => { v.lado = {que:'mes'}; })), cierra())];
}
function paga(p){
  const monto = entra('text', v.lado.monto || p.del_mes.debe || p.del_mes.cifras[3][1], {inputMode:'numeric'}), dia = entra('date', v.lado.fecha || p.hoy, {max:p.hoy}), doc = v.lado.doc;
  return [...titulo('Apuntar el pago del F29', 'De ' + p.del_mes.nombre + '. LIV no mueve dinero.'), campo('Cuánto pagaste', monto), campo('Qué día', dia),
    doc ? crea('p', 'bo-bien', 'Comprobante: ' + doc.nombre) : boton('ca-liso', 'Añadir el comprobante', () => elige_archivo('comprobante', '', '.pdf,.png,.jpg,.jpeg', s => mira({que:'paga', doc:s.doc, monto:monto.value, fecha:dia.value}))),
    crea('div', 'bo-botones', boton('fuerte', 'Apuntarlo', () => haz({que:'paga', mes:p.mes, monto:monto.value, fecha:dia.value, doc:doc || null}, () => { v.lado = {que:'mes'}; })), cierra())];
}
function los_ajustes(p){
  const c = p.conector, rut = entra('text', p.rut, {maxLength:14, placeholder:'12.345.678-5', disabled:!!p.rut}), s = [...titulo('Tu RUT y conexión')];
  s.push(campo('Tu RUT', rut, p.rut ? 'Sirve para no mezclar un informe que no sea tuyo.' : 'Se queda en este PC. Si importas un informe, lo leo de ahí.'));
  if(!p.rut) s.push(boton('', 'Guardar', () => haz({que:'rut', rut:rut.value})));
  const si = crea('input'); si.type = 'checkbox'; si.checked = p.practica; si.onchange = () => haz({que:'practica', si:si.checked});
  s.push(crea('h5', '', 'Practicar'), crea('label', 'bo-si', si, crea('span', '', 'Practicar con un SII inventado')), crea('p', 'callado', 'Sirve para ver cómo sería emitir y anular desde LIV. No sale nada a internet.'));
  if(p.practica){
    const falla = opciones(Object.entries(c.fallos), '');
    falla.onchange = () => haz({que:'falla', como:falla.value});
    s.push(campo('La próxima vez', falla, 'Para ver qué hace LIV cuando algo se tuerce.'));
  }
  s.push(crea('h5', '', 'Conexión con el SII'), c.real ? crea('p', '', 'Apagada: LIV no emite boletas reales. Falta:') : crea('p', '', 'Ahora mismo, el de práctica.'));
  if(c.falta.length) s.push(crea('ul', 'bo-puntos', ...c.falta.map(t => crea('li', '', t))));
  s.push(pares([['Última consulta que fue bien', c.consultado], ['Último fallo', c.fallo], ...Object.entries(c.consumo).map(([k, t]) => ['Consultas ' + (k === 'usadas' ? 'hechas' : k === 'quedan' ? 'que quedan' : k), String(t)])]));
  s.push(crea('p', 'callado', 'Tu clave del SII no se la des a LIV, ni aquí ni hablando.'));
  return [...s, cierra()];
}
const VISTAS = {resumen:el_resumen, mes:el_mes, libro:el_libro, cobrar:por_cobrar, clientes:los_clientes};
const BOTON = {resumen:'boVeResumen', mes:'boVeMes', libro:'boVeLibro', cobrar:'boVeCobrar', clientes:'boVeClientes'};
const HOJAS = {mes:p => v.vista === 'resumen' ? lo_que_toca(p) : del_mes(p), forma, preparada:la_preparada, hoja:la_hoja, boleta:la_boleta, informe:el_informe, pega, presenta, paga, ajustes:los_ajustes};
function pinta(){
  di(v.dice, v.mal);
  if(!v.panel) return;
  v.mes = v.panel.mes; v.anio = v.panel.libro.anio; v.filtro = v.panel.libro.filtro;
  $('boLado').toggleAttribute('data-hoja', v.lado.que !== 'mes');      // en una columna, la hoja abierta va delante
  $('boLado').replaceChildren(...HOJAS[v.lado.que](v.panel).filter(Boolean));
  for(const [k, id] of Object.entries(BOTON)) $(id).setAttribute('aria-pressed', String(k === v.vista));
  const ancho = v.lado.que === 'mes' && !['resumen', 'mes'].includes(v.vista);      // el libro, a lo ancho: al lado solo se abre lo que se pulsa
  $('boLado').hidden = ancho; $('boCuerpo').toggleAttribute('data-ancho', ancho); $('boCuerpo').setAttribute('data-vista', v.vista);
  $('boLista').replaceChildren(...siempre(v.panel), ...VISTAS[v.vista](v.panel).filter(Boolean));      // despues de la hoja, que puede haberse cerrado sola
}

function arranca(m){
  manos = m;
  $('boNueva').onclick = () => { if(v.panel) mira({que:'forma'}); };
  for(const [k, id] of Object.entries(BOTON)) $(id).onclick = () => v.panel ? ve({vista:k}) : null;
  $('boVeRut').onclick = () => { if(v.panel) mira({que:'ajustes'}); };
  $('boImporta').onclick = importa;
  $('boPega').onclick = () => { if(v.panel) mira({que:'pega'}); };
}
return Object.freeze({arranca, trae});
})();
