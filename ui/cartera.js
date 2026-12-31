'use strict';
/* La cartera de proyectos: la lista, la vista previa del elegido y lo que su ficha trae de Monday.

     LivCartera.arranca(manos)   una vez. manos = {elige(n), entra(), monday(tablero, tarea), reunion(id), dinero(n),
                                 abre(), trae(n), tarea(t) -> una fila con su casilla}
     LivCartera.lista(v, o)      la tabla: `v`, lo que mando el servidor; `o`, lo elegido, lo buscado y en que lista
     LivCartera.previa(f, o)     al lado, el elegido
     LivCartera.ficha(f, o)      las hojas de la ficha que no pinta escenas.js

     manos.manda(cuerpo) guarda un clic del proyecto; manos.correo(m) abre un correo; manos.pago(id), la
     tarjeta de un pago al que le falta algo.

   No decide nada: lo que no se sabe de un proyecto (su fase, su avance) se deja vacio. Los nombres los escriben otros:
   van solo como texto. */
const LivCartera = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const boton = (clase, texto, al) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = al; return b; };
const cuantas = (n, una, varias) => n + ' ' + (n === 1 ? una : varias);
const llano = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const LISTAS = ['desarrollo', 'congelado', 'terminado'];
let manos = null;

function barra(a){                               // el avance: la cifra y su barra
  const caja = crea('span', 'ca-avance'), hilo = crea('i'), lleva = crea('i');
  hilo.append(lleva);
  lleva.style.width = a.pct + '%';
  caja.append(crea('em', '', a.pct + ' %'), hilo);
  caja.title = a.de;
  return caja;
}
function fila(p, elegido){
  const li = crea('li', 'ca-fila' + (p.n === elegido ? ' elegida' : '') + (p.atencion ? ' urge' : '')), quien = crea('div', 'ca-quien');
  const logo = LivEmpresas.logo(p), debajo = [LivEmpresas.codigo(p), p.ciudad || p.cliente, logo && 'formato ' + logo].filter(Boolean).join(' · ');
  quien.append(crea('b', '', p.nombre));
  if(debajo) quien.append(crea('span', '', debajo));
  if(p.pendientes){
    const pende = crea('span', 'ca-pende', cuantas(p.pendientes, 'pendiente', 'pendientes'));
    if(p.vencidas) pende.append(' · ', crea('b', '', cuantas(p.vencidas, 'vencida', 'vencidas')));
    quien.append(pende);
  }
  const tarde = p.estado === 'activo' && typeof p.dias === 'number' && p.dias < 0;
  li.append(quien, crea('span', 'ca-fase', p.fase || ''), p.avance ? barra(p.avance) : crea('span', 'ca-avance'), crea('em', 'ca-entrega' + (tarde ? ' tarde' : ''), p.plazo || ''));
  li.tabIndex = 0;
  li.setAttribute('aria-current', String(p.n === elegido));
  li.title = [p.nombre, LivEmpresas.codigo(p), p.cliente, p.responsable].filter(Boolean).join(' · ');
  // El primer clic lo ensena al lado; sobre el que ya esta elegido, abre su ficha.
  li.onclick = () => p.n === elegido ? manos.entra() : manos.elige(p.n);
  li.onkeydown = e => { if(e.key === 'Enter') li.onclick(); };
  li.opciones = () => [['Abrir su ficha', () => { if(p.n !== elegido) manos.elige(p.n); manos.entra(); }], ['Copiar el nombre', () => LivMenu.copia(p.nombre)]];
  return li;
}
function lista(v, o){
  const todos = (v && v.proyectos) || [], palabras = llano(o.busca).split(' ').filter(Boolean);
  for(const b of $('caDonde').children){
    const n = todos.filter(p => p.donde === b.dataset.donde).length, i = b.children[0];
    b.setAttribute('aria-pressed', String(!palabras.length && b.dataset.donde === o.donde));
    if(i) i.textContent = n ? String(n) : '';
  }
  LivEmpresas.barra(v, o);
  // Buscando se mira en las tres listas; el cliente y la empresa elegidos valen siempre.
  const son = todos.filter(p => (palabras.length ? palabras.every(x => llano([p.nombre, p.cliente, p.codigo, p.nota, p.ciudad, p.responsable].join(' ')).includes(x)) : p.donde === o.donde)
                                && (!o.cliente || p.cliente === o.cliente) && LivEmpresas.vale(p, o));
  const ul = $('obras'), clientes = [...new Set(todos.map(p => p.cliente).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'es')), firma = JSON.stringify([clientes, o.cliente]);
  $('caTitulos').hidden = !son.length;
  ul.replaceChildren(...(son.length ? LivEmpresas.grupos(v, son, p => fila(p, o.elegido)) : [crea('li', 'vacio', !v ? 'Mirando los proyectos…'
    : palabras.length ? 'Ninguno encaja con «' + o.busca.trim() + '».'
    : !todos.length ? 'Aún no hay ninguno. Pulsa «Nuevo proyecto», o dímelo: «apunta el proyecto Hospital de Talca, de Constructora Andes».'
    : o.cliente ? 'Ninguno de ' + o.cliente + ' en esta lista.'
    : o.empresa ? 'Ninguno en esta lista.'
    : o.donde === 'desarrollo' ? 'Ninguno en desarrollo.' : o.donde === 'congelado' ? 'Ninguno congelado.' : 'Ninguno terminado.')]));
  if(firma !== o.clientes){                      // sin rehacerla mientras se tiene desplegada
    o.clientes = firma;
    const uno = (valor, texto) => { const e = crea('option', '', texto); e.value = valor; e.selected = valor === o.cliente; return e; };
    $('caCliente').replaceChildren(uno('', 'Todos los clientes'), ...clientes.map(c => uno(c, c)));
    $('caCliente').value = o.cliente;
  }
  $('caCliente').hidden = clientes.length < 2;
  $('caOrigen').textContent = v && v.origen ? 'De LIV y de Monday · ' + v.origen : v && todos.length ? 'De LIV' + (v.con_monday ? '. En «Cuaderno» eliges qué tablero de Monday los junta.' : '.') : '';
}

/* ---------- el elegido, al lado ---------- */
// Lo pendiente, primero lo de este PC (con su casilla) y luego lo de Monday (que lleva alli).
function pendientes(f, cuantos){
  const suyas = (f.tareas || []).slice(0, cuantos).map(manos.tarea);
  const alli = ((f.alli && f.alli.tareas) || []).slice(0, Math.max(0, cuantos - suyas.length)).map(t => de_monday(t, f.alli.suyo));
  return [...suyas, ...alli];
}
function de_monday(t, tablero){
  const li = crea('li', 'ca-alli'), b = boton('', undefined, () => manos.monday(tablero, t.id));
  b.append(crea('b', '', t.nombre), crea('span', t.tarde ? 'tarde' : '', [t.estado, t.quien, t.plazo].filter(Boolean).join(' · ')));
  b.disabled = !(tablero && t.id);
  b.title = b.disabled ? '' : 'Abrirla en su tablero de Monday';
  li.append(b);
  return li;
}
const falta = d => d === 0 ? 'hoy' : d === 1 ? 'mañana' : d === -1 ? 'ayer' : d > 0 ? 'en ' + d + ' días' : 'hace ' + (-d) + ' días';
function previa(f, o){
  const caja = $('caPrevia');
  caja.hidden = !f;
  if(!f) return caja.replaceChildren();
  const quedan = (f.tareas || []).length + (f.alli ? Math.max(0, f.alli.total - f.alli.hechas) : 0), van = pendientes(f, 4), ul = crea('ul');
  const partes = [crea('h4', '', f.nombre), crea('p', 'callado', [f.cliente, LivEmpresas.codigo(f), f.ciudad].filter(Boolean).join(' · ') || 'Sin cliente apuntado')];
  const dato = (n, ...que) => partes.push(crea('h5', '', n), ...que);
  const suya = LivEmpresas.cual(f);
  if(suya.length) dato('Empresa', ...suya);
  dato('Próxima entrega', crea('p', f.estado === 'activo' && typeof f.dias === 'number' && f.dias < 0 ? 'tarde' : '', f.entrega ? f.entrega_larga + (typeof f.dias === 'number' ? ' · ' + falta(f.dias) : '') : 'Sin fecha'));
  if(f.fase || f.avance) dato('Cómo va', ...[f.fase && crea('p', '', f.fase), f.avance && barra(f.avance)].filter(Boolean));
  if(f.responsable) dato('Lo lleva', crea('p', '', f.responsable));
  ul.append(...(van.length ? van : [crea('li', 'vacio', 'Nada pendiente.')]));
  dato('Pendiente' + (quedan ? ' · ' + quedan : ''), ul);
  const pie = crea('div', 'ca-pie');
  if(f.carpeta && f.carpeta_vale) pie.append(boton('ca-liso', 'Abrir su carpeta', () => manos.abre()));
  pie.append(boton('ca-lleno', 'Ver proyecto', () => manos.entra()));
  if(o.carpetasDice) pie.append(crea('p', 'callado cae', o.carpetasDice));
  caja.replaceChildren(...partes, pie);
}

/* ---------- su ficha: lo que viene de Monday ---------- */
// Cual es en Monday y por que se sabe. Lo que solo se parece se dice, y lo confirma o lo niega la persona.
function enlace(f){
  const e = f.enlace;
  if(!e) return [];
  const caja = crea('div', 'ca-enlace' + (e.como === 'nombre' || e.perdido ? ' ca-duda' : '')), hacer = crea('div', 'ca-si');
  const no = boton('ca-liso', 'No es este', () => manos.manda({n:f.n, suelta:true}));
  if(e.m){
    caja.append(crea('p', '', (e.nombre !== f.nombre ? 'Allí se llama «' + e.nombre + '». ' : '') + e.dice));
    if(e.como === 'nombre') hacer.append(boton('ca-liso', 'Sí, es este', () => manos.manda({n:f.n, enlaza:e.m})));
    hacer.append(no);
    caja.append(hacer);
    return [caja];
  }
  if(e.perdido){
    no.textContent = 'Olvidarlo';
    caja.append(crea('p', '', 'El que confirmaste, «' + e.perdido + '», ya no está en el tablero que junta tus proyectos.'));
    hacer.append(no);
  } else caja.append(crea('p', '', 'No sé cuál es en Monday. Si está allí, elígelo.'));
  if(e.pueden.length){
    const cual = crea('select'), pon = boton('ca-liso', 'Es este', () => { if(cual.value) manos.manda({n:f.n, enlaza:cual.value}); });
    cual.setAttribute('aria-label', 'Cuál es este proyecto en Monday');
    cual.append(...[{id:'', nombre:'Elegir en Monday…', codigo:''}, ...e.pueden].map(m => { const o = crea('option', '', [m.codigo, m.nombre].filter(Boolean).join(' · ')); o.value = m.id; return o; }));
    cual.value = '';
    pon.disabled = true;
    cual.onchange = () => { pon.disabled = !cual.value; };
    hacer.append(cual, pon);
  }
  caja.append(hacer);
  return [caja];
}
function resumen(f){
  const caja = [], a = f.alli, suya = LivEmpresas.cual(f);
  if(suya.length) caja.push(crea('h5', '', 'Empresa'), ...suya);
  if(f.avance){
    const arriba = crea('div', 'ca-lleva');
    arriba.append(crea('h5', '', 'Avance del proyecto'), crea('b', '', f.avance.pct + ' %'));
    const b = barra(f.avance); b.className += ' ca-larga';
    caja.push(arriba, b, crea('p', 'callado', f.avance.de));
  }
  if(a && a.etapas.length){
    const ol = crea('ol', 'ca-etapas');
    let actual = false;
    ol.append(...a.etapas.map(e => {
      const hecha = e.hechas >= e.total, esta = !hecha && !actual, li = crea('li', hecha ? 'ca-hecha' : esta ? 'ca-esta' : '');
      if(esta) actual = true;
      li.append(crea('b', '', e.n), crea('span', '', hecha ? cuantas(e.total, 'tarea', 'tareas') : e.hechas + ' de ' + e.total));
      if(esta) li.setAttribute('aria-current', 'step');
      return li;
    }));
    caja.push(crea('h5', '', 'Etapas'), ol);
  }
  if(a){
    const dl = crea('dl', 'ca-datos');
    for(const [n, d] of [['Estado', a.estado], ...a.datos]) if(d) dl.append(crea('dt', '', n), crea('dd', '', d));
    const arriba = crea('div', 'ca-lleva');
    arriba.append(crea('h5', '', 'En Monday'));
    if(a.tablero) arriba.append(boton('ca-liso', 'Abrir su renglón', () => manos.monday(a.tablero, a.id)));
    caja.push(arriba, ...enlace(f), dl);
  } else if(f.enlace) caja.push(crea('h5', '', 'En Monday'), ...enlace(f));
  if(caja.length === (suya.length ? 3 : 0)) caja.push(crea('p', 'callado', 'De este proyecto sé lo que se apunta en LIV. Si está en Monday con el mismo código o el mismo nombre, aquí salen su avance y sus etapas.'));
  $('caAvance').replaceChildren(...caja);
  const van = pendientes(f, 5), nota = (f.bitacora || [])[0];
  $('caPendientes').replaceChildren(...(van.length ? van : [crea('li', 'vacio', 'Nada pendiente.')]));
  $('caUltima').textContent = nota ? nota.cuando + ' · ' + (nota.reunion ? 'Reunión: ' + nota.titulo + '. ' : '') + nota.texto : 'Nada apuntado todavía.';
}
function en_monday(f){
  const a = f.alli, hay = (a && a.tareas) || [], quedan = a ? a.total - a.hechas : 0;
  $('caAlliParte').hidden = !a;
  if(!a) return;
  $('caAlliCuenta').textContent = a.total ? (a.mide ? a.hechas + ' de ' + a.total + ' terminadas' : cuantas(a.total, 'tarea', 'tareas')) : '';
  const filas = hay.map(t => de_monday(t, a.suyo));
  if(hay.length && a.mide && quedan > hay.length) filas.push(crea('li', 'vacio', 'y ' + (quedan - hay.length) + ' más en su tablero'));
  $('caAlli').replaceChildren(...(filas.length ? filas : [crea('li', 'vacio', a.total ? 'Todo terminado.' : 'No encuentro un tablero suyo en Monday que lleve su código o su nombre.')]));
}
// Lo que se acordo en sus reuniones y la persona ha aprobado: de quien es, para cuando y como va. Un clic abre su acta.
function acordado(f){
  const hay = f.acordado || [], COMO = {va:'en tus tareas', antes:'en tus tareas', hecha:'hecha'};
  $('caAcordadoCuenta').textContent = hay.length ? String(hay.length) : '';
  $('caAcordado').replaceChildren(...(hay.length ? hay.map(x => {
    const li = crea('li', 'ca-alli'), b = boton('', undefined, () => manos.reunion(x.reunion));
    b.title = 'Abrir el acta de «' + x.en + '»';
    b.append(crea('b', '', x.que));
    const quien = [x.quien, x.dia, x.tarde ? 'vencida' : COMO[x.como]].filter(Boolean).join(' · ');
    if(quien) b.append(crea('span', x.tarde ? 'tarde' : '', quien));
    b.append(crea('span', '', x.en + ' · ' + x.del));
    li.append(b);
    return li;
  }) : [crea('li', 'vacio', 'Nada todavía. Aquí sale lo que apruebas en el acta de cada reunión.')]));
}
function reunidas(f){
  const hay = f.reuniones || [];
  $('caReunidas').replaceChildren(...(hay.length ? hay.map(r => {
    const li = crea('li', 'ca-alli'), b = boton('', undefined, () => manos.reunion(r.id));
    b.append(crea('b', '', r.titulo), crea('span', '', [r.cuando, r.dura, r.dicho].filter(Boolean).join(' · ')));
    li.append(b);
    return li;
  }) : [crea('li', 'vacio', 'Ninguna grabada. Al grabar una, elige este proyecto y saldrá aquí.')]));
}
// Lo hecho en «Trabajar»: sus chats, y los archivos que salieron en ellos. Un clic abre el chat.
function un_chat(c, texto, debajo){
  const li = crea('li', 'ca-alli'), b = boton('', undefined, () => manos.chat(c));
  b.append(crea('b', '', texto), crea('span', '', debajo));
  b.title = 'Abrir el chat';
  li.append(b);
  return li;
}
function trabajado(f){
  const t = f.trabajado || {chats:[], archivos:[], total:0}, de = c => {
    const li = un_chat(c.id, c.titulo, [c.programa, c.cuando].filter(Boolean).join(' · '));
    if(c.avance) li.children[0].append(crea('span', 'ca-avance', c.avance));
    return li;
  };
  $('caChatsCuenta').textContent = t.total ? String(t.total) : '';
  $('caChatsLista').replaceChildren(...(t.chats.length ? t.chats.map(de) : [crea('li', 'vacio', 'Ninguno todavía. Empieza uno aquí, o en un chat dile a LIV «este chat es de este proyecto».')]));
  $('caChatsArchivos').replaceChildren(...(t.archivos.length ? t.archivos.map(a => un_chat(a.chat, a.nombre, (a.hecho ? 'hecho en ' : 'leído en ') + '«' + a.en + '»'))
    : [crea('li', 'vacio', 'Aquí salen los archivos que LIV lee o hace en esos chats.')]));
  $('caLoUltimo').replaceChildren(...(t.chats.length ? t.chats.slice(0, 3).map(de) : [crea('li', 'vacio', 'Nada todavía.')]));
  $('caChatNuevo').onclick = () => manos.chatNuevo(t.de);
}
function actividad(f){
  const correos = f.correos || [], cambios = f.cambios || [];
  $('caCorreos').replaceChildren(...(correos.length ? correos.map(m => {
    const li = crea('li', 'ca-alli'), b = boton('', undefined, () => manos.correo(m));
    b.append(crea('b', '', m.asunto), crea('span', '', [m.quien, m.cuando].filter(Boolean).join(' · ')));
    li.append(b);
    return li;
  }) : [crea('li', 'vacio', f.solo_monday ? 'Tráelo a LIV para juntarle sus correos.' : 'Ninguno a la vista. Salen los últimos que lo nombran y los que digas tú: abre uno y elige su proyecto.')]));
  $('caCambios').replaceChildren(...(cambios.length ? cambios.map(c => {
    const li = crea('li', 'ca-cambio ' + c.color);
    li.append(crea('b', '', c.que), crea('span', '', [c.donde, c.cuando].filter(Boolean).join(' · ')), crea('span', 'ca-quedo', c.dice));
    return li;
  }) : [crea('li', 'vacio', 'Nada todavía en los planos de su carpeta, en sus tareas de Monday ni en correos enviados desde aquí.')]));
}
// 4500000 se lee 4.500.000. Lo que no es un numero pelado se deja como viene.
const con_puntos = t => /^-?\d+(\.\d+)?$/.test(t) ? t.replace('.', ',').replace(/\d+/, n => n.replace(/\B(?=(\d{3})+$)/g, '.')) : t;
function dinero(f, o){
  const m = o.dinero, caja = $('caDinero');
  if(!m || m.n !== f.n) return caja.replaceChildren();
  if(m.mal || !m.d) return caja.replaceChildren(crea('p', 'callado' + (m.mal ? ' cae' : ''), m.mal || 'Mirando sus renglones en Monday…'));
  const d = m.d, partes = [];
  if(d.falta) partes.push(crea('p', 'callado', d.falta));
  for(const t of d.tableros){
    const ul = crea('ul');
    ul.append(...t.filas.map(x => {
      const li = crea('li', 'ca-pago'), b = boton('', undefined, () => manos.monday(t.id, x.id)), dl = crea('dl');
      b.append(crea('b', '', x.nombre), ...x.estados.map(e => { const s = crea('span', 'ca-estado', e.t); s.title = e.n; if(e.color) s.style.backgroundColor = e.color; return s; }));
      b.title = 'Abrirlo en «' + t.n + '»';
      for(const [n, c] of x.cifras) dl.append(crea('dt', '', n), crea('dd', '', con_puntos(c)));
      li.append(b, dl);
      return li;
    }));
    partes.push(crea('h5', '', t.n), ul);
  }
  if(!d.falta && !d.tableros.length) partes.push(crea('p', 'callado', d.buscado.length ? 'En tus tableros de Finanzas no hay ningún renglón que se llame ' + d.buscado.map(b => '«' + b + '»').join(' o ') + '.' : 'Para buscarlo hace falta su código o un nombre más largo.'));
  if((d.mal || []).length) partes.push(crea('p', 'callado cae', 'No he podido mirar: ' + d.mal.join(', ') + '.'));
  if(!d.falta) partes.push(crea('p', 'callado', 'Tal como está en Monday ahora. Yo no sumo ni calculo nada aquí.'), boton('ca-liso', 'Volver a mirar', () => manos.dinero(f.n)));
  caja.replaceChildren(...partes);
}
const HOJAS = {resumen:'caResumen', chats:'caChats', tareas:'caTareas', archivos:'caArchivos', reuniones:'caReuniones', finanzas:'caFinanzas', actividad:'caActividad'};
function ficha(f, o){
  for(const b of $('caHojas').children){
    b.setAttribute('aria-pressed', String(b.dataset.hoja === o.hoja));
    if(b.dataset.hoja === 'finanzas') b.hidden = !(f.alli || f.cuenta || f.pagos && (f.pagos.lista.length || f.pagos.sueltos.length));
  }
  for(const [n, id] of Object.entries(HOJAS)) $(id).hidden = n !== o.hoja;
  $('caTrae').hidden = !f.solo_monday;
  // Lo que se apunta en este PC, solo si el proyecto esta en el.
  for(const id of ['obraTareaNueva', 'obraNotaNueva', 'obraEdita', 'obraGenteMas']) $(id).hidden = !!f.solo_monday;
  $('obraAbre').hidden = !(f.carpeta && f.carpeta_vale);
  $('caOtra').textContent = f.entrega_alli ? 'En Monday pone otra fecha: ' + f.entrega_alli + '.' : '';
  $('caOtra').hidden = !f.entrega_alli;
  resumen(f); en_monday(f); acordado(f); reunidas(f); trabajado(f); actividad(f); dinero(f, o); LivEntregado.pinta(f);
  $('caCuenta').replaceChildren(...LivCuenta.ficha(f.cuenta, {abre:id => manos.manda({n:f.n, cuenta:{abre:id}}), quita:id => manos.manda({n:f.n, cuenta:{quita:id}}),
    pagado:id => manos.manda({n:f.n, cuenta:{pagado:id}}), falta:id => manos.manda({n:f.n, cuenta:{falta:id}}), recuerda:id => manos.recuerda(f.cuenta.clave + ':' + id)}));
  $('caPagos').replaceChildren(...LivCobro.registrados(f, {manda:manos.manda, monday:manos.monday, abre:manos.pago}));
}
function arranca(m){ manos = m; }
return Object.freeze({arranca, lista, previa, ficha, LISTAS, _:{con_puntos}});
})();
