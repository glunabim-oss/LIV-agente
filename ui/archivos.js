'use strict';
/* El panel de archivos: lo ultimo de tus carpetas y de las de tus proyectos, y cada archivo por dentro.

     LivArchivos.arranca(manos)   una vez. manos = {pide(cuerpo), vista(id, pagina), obra(n), vincula(n), correo(), tareas(texto), apunte(dato)}
     LivArchivos.trae()           al abrir la pestana
     LivArchivos.mira(id)         ensenar uno por dentro (lo que se elige en el buscador)

   Todo se mira en este PC y no gasta. Un archivo se dice por la clave que ha dado el PC, nunca por su ruta. Los nombres
   y lo que ponen dentro los han escrito otros: entran siempre como texto. */
const LivArchivos = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const boton = (clase, texto, al) => { const b = crea('button', clase, texto); b.type = 'button'; if(al) b.onclick = al; return b; };
const en_llano = (e, si) => String((e && e.message) || si).replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const dos = n => String(n).padStart(2, '0');
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const ZOOM = [50, 75, 100, 150, 200, 300], ESPERA = 220;
const v = {ver:'recientes', clase:'', busca:'', proyecto:'', fondo:false, d:null, dice:'', pedido:0, reloj:0,
           f:null, entero:false, fdice:'', fpedido:0, url:'', foto:'', pagina:1, paginas:1, zoom:100, lleva:'', hallo:null, plan:null, va:false};
let manos = null;

/* ---------- como se dicen ---------- */
function clase_de(nombre){                      // el rotulo de su tipo, y su color
  const m = /\.([a-z0-9]{1,8})$/i.exec(String(nombre)), x = m ? m[1].toLowerCase() : '';
  const color = x === 'pdf' ? 'fi-pdf' : /^(xls|xlsx|xlsm|xlsb|csv|ods)$/.test(x) ? 'fi-xls' : 'fi-otro';
  return [x ? x.replace(/^(doc|xls|ppt)[xmb]$/, '$1').slice(0, 4).toUpperCase() : '···', color];
}
function cuando(s, hoy = new Date()){
  const d = new Date(s*1000);
  if(d.toDateString() === hoy.toDateString()) return dos(d.getHours()) + ':' + dos(d.getMinutes());
  return d.getDate() + ' ' + MESES[d.getMonth()] + (d.getFullYear() === hoy.getFullYear() ? '' : ' ' + d.getFullYear());
}

/* ---------- la lista ---------- */
function apunta(){
  const f = v.entero && v.f, a = v.d && v.d.archivos[0];
  manos.apunte(f ? {uno:f.nombre, rev:f.revision, nueva:f.nueva} : v.ver === 'recientes' && !v.busca && !v.clase && a ? {ultimo:{id:a.id, nombre:a.nombre, donde:a.donde}} : {});
}
async function trae(mas = {}){
  const pedido = ++v.pedido;
  if(!v.d) pinta();
  let d;
  try{ d = await manos.pide({ver:v.ver, clase:v.clase, busca:v.busca, proyecto:v.proyecto, fondo:v.fondo, ...mas}); }
  catch(e){ if(pedido === v.pedido){ v.dice = en_llano(e, 'No he podido mirar tus carpetas.'); pinta(); } return; }
  if(pedido !== v.pedido) return;                // mientras tanto se ha pedido otra cosa
  v.d = d; v.dice = '';
  pinta();
}
function fila(a){
  const li = crea('li', 'fi-fila'), de = crea('div', 'de'), [t, color] = clase_de(a.nombre);
  li.tabIndex = 0;
  li.title = a.nombre + ' · ' + a.donde;
  de.append(crea('b', '', a.nombre), crea('span', 'que', a.donde));
  li.append(crea('span', 'fi-tipo ' + color, t), de, ...(a.favorito ? [crea('span', 'fi-si', '★')] : []), crea('em', '', cuando(a.cuando)));
  li.onclick = () => mira(a.id);
  li.onkeydown = e => { if(e.key === 'Enter') mira(a.id); };
  li.opciones = () => [['Abrir', async () => { await mira(a.id); if(v.f && v.f.id === a.id && v.f.abre) $('fiAbre').onclick(); }],
    ['Ver aquí', li.onclick], ['Abrir su carpeta', () => carpeta({id:a.id})], ['Copiar el nombre', () => LivMenu.copia(a.nombre)]];
  return li;
}
function pinta_lista(){
  const d = v.d;
  for(const b of $('fiVer').children) b.setAttribute('aria-pressed', String(b.dataset.ver === v.ver));
  $('fiProyecto').hidden = v.ver !== 'proyecto';
  if(!d){ $('archivos').replaceChildren(crea('li', 'vacio', v.dice || 'Mirando tus carpetas…')); $('fiDice').hidden = $('fiFondo').hidden = true; return; }
  const p = $('fiProyecto'), firma = d.proyectos.map(x => x.n).join();
  if(p.dataset.firma !== firma){
    p.dataset.firma = firma;
    const todos = crea('option', '', 'Todos los proyectos');
    todos.value = '';
    p.replaceChildren(todos, ...d.proyectos.map(x => { const o = crea('option', '', x.nombre); o.value = String(x.n); return o; }));
  }
  p.value = String(v.proyecto);
  const nada = v.busca ? 'Nada con «' + v.busca + '»' + (v.fondo ? ' en tu carpeta de usuario.' : ' entre lo último de tus carpetas.')
    : v.ver === 'favoritos' ? 'Aún no tienes favoritos. Abre un archivo y pulsa su estrella.'
    : v.ver === 'proyecto' && !d.proyectos.length ? 'Ningún proyecto tiene carpeta puesta. Pulsa «Vincular carpeta».' : 'No hay archivos de ese tipo.';
  $('archivos').replaceChildren(...(d.archivos.length ? d.archivos.map(fila) : [crea('li', 'vacio', nada)]));
  const notas = [d.mas ? 'Hay ' + d.mas + ' más: busca por el nombre para verlos.' : '', !d.completo && v.ver !== 'favoritos' ? 'Tienes carpetas muy grandes: puede faltar alguno.' : '', v.dice].filter(Boolean);
  $('fiDice').textContent = notas.join(' ');
  $('fiDice').hidden = !notas.length;
  $('fiFondo').hidden = !v.busca || v.fondo || v.ver === 'favoritos';
}
function pinta_lado(){
  const d = v.d || {carpetas:[], proyectos:[], sin_carpeta:[]};
  const va = (texto, pie, al) => { const li = crea('li', 'fi-va'), b = boton('', undefined, al); b.append(crea('b', '', texto)); if(pie) b.append(crea('span', '', pie)); li.append(b); return li; };
  $('fiCarpetas').replaceChildren(...d.carpetas.map(c => va(c.nombre, '', () => carpeta({carpeta:c.que}))));
  $('fiObras').replaceChildren(...(d.proyectos.length ? d.proyectos.map(p => va(p.nombre, p.carpeta, () => { Object.assign(v, {ver:'proyecto', proyecto:String(p.n), busca:'', fondo:false}); $('fiBusca').value = ''; pinta(); trae(); }))
    : [crea('li', 'vacio', 'Ninguna todavía.')]));
  $('fiSin').replaceChildren(...(v.vincula ? (d.sin_carpeta.length ? d.sin_carpeta.map(p => va(p.nombre, 'elegir su carpeta', () => { v.vincula = false; manos.vincula(p.n); }))
    : [crea('li', 'vacio', d.proyectos.length ? 'Todos tus proyectos tienen ya su carpeta. Se cambia en la ficha de cada uno.' : 'Primero apunta un proyecto en «Proyectos».')]) : []));
  $('fiSinCaja').hidden = !v.vincula;
}
async function carpeta(que){
  v.dice = v.fdice = '';
  try{ await manos.pide({hace:'carpeta', ...que}); }
  catch(e){ v.dice = v.fdice = en_llano(e, 'No he podido abrirla.'); }
  pinta();
}

/* ---------- uno por dentro ---------- */
function suelta(){ if(v.url) URL.revokeObjectURL(v.url); v.url = ''; v.foto = ''; }
async function mira(id){
  const pedido = ++v.fpedido;
  Object.assign(v, {fdice:'', lleva:'', hallo:null, plan:null, va:false});
  let f;
  try{ f = await manos.pide({hace:'ficha', id}); }
  catch(e){ if(pedido === v.fpedido){ v.dice = v.fdice = en_llano(e, 'No he podido mirarlo.'); if(v.d && !v.entero) trae(); else pinta(); } return; }
  if(pedido !== v.fpedido) return;
  suelta();
  Object.assign(v, {f, entero:true, pagina:1, paginas:1, zoom:100});
  pinta();
  if(f.vista === 'foto') trae_vista(1);
}
async function trae_vista(pagina){
  const f = v.f, pedido = v.fpedido;
  v.foto = 'va'; v.pagina = pagina;
  pinta_vista();
  try{
    const r = await manos.vista(f.id, pagina);
    if(v.f !== f || pedido !== v.fpedido || v.pagina !== pagina){ URL.revokeObjectURL(r.url); return; }
    suelta();
    Object.assign(v, {url:r.url, foto:'hay', paginas:r.paginas});
  }catch(e){
    if(v.f !== f || pedido !== v.fpedido) return;
    suelta();
    v.foto = en_llano(e, 'No hay vista previa.');
  }
  pinta_vista();
}
function pinta_vista(){
  const f = v.f, hay = v.foto === 'hay', texto = f.vista === 'texto';
  $('fiFoto').hidden = !hay;
  if(hay && $('fiFoto').src !== v.url) $('fiFoto').src = v.url;
  $('fiFoto').alt = 'Vista previa de ' + f.nombre;
  $('fiFoto').style.width = v.zoom + '%';
  $('fiLetras').hidden = !texto;
  $('fiLetras').textContent = texto ? f.texto : '';
  $('fiNada').hidden = hay || texto;
  $('fiNada').textContent = v.foto === 'va' ? 'Preparando la vista previa…' : f.porque || v.foto || 'No hay vista previa.';
  $('fiPie').hidden = !hay;
  $('fiZoom').textContent = v.zoom + ' %';
  $('fiMenos').disabled = v.zoom === ZOOM[0];
  $('fiMas').disabled = v.zoom === ZOOM[ZOOM.length - 1];
  $('fiHojas').hidden = v.paginas < 2;
  $('fiHoja').textContent = v.pagina + ' de ' + v.paginas;
  $('fiAtras').disabled = v.pagina <= 1;
  $('fiAlante').disabled = v.pagina >= v.paginas;
}
const dato = (rotulo, ...que) => { const c = crea('div', 'fi-dato'); c.append(crea('h5', '', rotulo), ...que); return c; };
async function haz(cuerpo, si){
  v.fdice = ''; v.va = true; pinta_detalle();
  let r = null;
  try{ r = await manos.pide({id:v.f.id, ...cuerpo}); }
  catch(e){ v.fdice = en_llano(e, 'No he podido hacerlo.'); }
  v.va = false;
  if(r) si(r);
  pinta_detalle();
}
function de_proyecto(){
  const f = v.f, d = v.d || {proyectos:[]};
  if(f.proyecto) return dato('Proyecto', boton('ca-liso', f.proyecto.nombre, () => manos.obra(f.proyecto.n)));
  if(!d.proyectos.length) return dato('Proyecto', crea('p', 'callado', 'No está en la carpeta de ningún proyecto.'));
  const elige = crea('select'), nadie = crea('option', '', 'Copiar a la carpeta de…'), sale = crea('div', 'fi-elige');
  nadie.value = '';
  elige.setAttribute('aria-label', 'Copiar a la carpeta de un proyecto');
  elige.append(nadie, ...d.proyectos.map(p => { const o = crea('option', '', p.nombre); o.value = String(p.n); return o; }));
  const va = boton('', 'Copiar', () => { if(elige.value) haz({hace:'copia', proyecto:elige.value}, r => { v.fdice = r.dice; trae(); }); });
  va.disabled = v.va;
  sale.append(elige, va);
  return dato('Proyecto', sale);
}
function a_monday(){                            // buscar la tarea, ver que se va a subir y donde, y subirlo
  const caja = crea('div', 'fi-monday');
  if(v.plan){
    const no = boton('', 'Dejarlo', () => { v.plan = null; pinta_detalle(); }), si = boton('lleno', v.va ? 'Subiendo…' : 'Subirlo', () => haz({hace:'monday', ...v.plan.a, hazlo:true}, r => { v.fdice = r.dice; v.lleva = ''; v.plan = null; }));
    const hacer = crea('div', 'fi-elige');
    si.disabled = no.disabled = v.va;
    hacer.append(si, no);
    caja.append(crea('p', 'fi-plan', v.plan.dice), hacer);
    return caja;
  }
  const campo = crea('input'), lista = crea('ul');
  campo.type = 'search'; campo.maxLength = 80; campo.placeholder = '¿En qué tarea? Escribe su nombre'; campo.value = v.dicho || ''; campo.autocomplete = 'off';
  campo.setAttribute('aria-label', 'Buscar la tarea de Monday');
  const llena = () => lista.replaceChildren(...(v.hallo || []).map(t => {
    const li = crea('li', 'fi-va'), b = boton('', undefined, () => { const a = {tablero:t.tablero, tarea:t.n}; haz({hace:'monday', ...a}, r => { v.plan = {a, dice:r.plan}; }); });
    b.disabled = v.va;
    b.append(crea('b', '', t.t), crea('span', '', t.d));
    li.append(b);
    return li;
  }), ...(v.hallo && !v.hallo.length ? [crea('li', 'vacio', 'No encuentro ninguna. Si es nueva, actualiza el panel de Monday.')] : []));
  campo.oninput = () => {
    v.dicho = campo.value;
    clearTimeout(v.reloj);
    v.reloj = setTimeout(async () => {
      const texto = v.dicho.trim();
      const hay = texto.length > 1 ? await manos.tareas(texto).catch(() => []) : null;
      if(texto !== v.dicho.trim()) return;
      v.hallo = hay; llena();
    }, ESPERA);
  };
  llena();
  caja.append(campo, lista);
  return caja;
}
function pinta_detalle(){
  const f = v.f, partes = [crea('h4', 'ju-titulo', 'Detalles')];
  partes.push(dato('Ubicación', boton('ca-liso', f.donde, () => carpeta({id:f.id}))), dato('Modificado', crea('p', '', f.fecha + ' · ' + f.peso)));
  if(f.revision){
    partes.push(dato('Revisión en el nombre', crea('p', '', f.revision), crea('span', 'fi-ojo', f.nueva ? 'Hay una más nueva' : 'Vigencia sin confirmar')));
    if(f.otras.length) partes.push(dato('Otras revisiones', ...f.otras.map(o => { const b = boton('ca-liso', o.nombre, () => mira(o.id)); b.title = o.donde; return b; })));
  }
  partes.push(de_proyecto());
  if(f.abre){
    const hacer = crea('div', 'fi-hacer');
    hacer.append(boton('', 'Adjuntar a un correo', () => haz({hace:'correo'}, () => manos.correo())));
    if(v.d && v.d.monday){
      const b = boton('', 'Subir a una tarea de Monday', () => { v.lleva = v.lleva ? '' : 'monday'; v.plan = null; v.hallo = null; v.dicho = ''; pinta_detalle(); });
      b.setAttribute('aria-expanded', String(!!v.lleva));
      hacer.append(b);
    }
    partes.push(hacer);
    if(v.lleva) partes.push(a_monday());
  }
  if(v.fdice) partes.push(crea('p', 'fi-dice', v.fdice));
  $('fiDetalle').replaceChildren(...partes);
}
function pinta_uno(){
  const f = v.f;
  $('fiNombre').textContent = f.nombre;
  $('fiAbre').hidden = !f.abre;
  $('fiEstrella').setAttribute('aria-pressed', String(f.favorito));
  $('fiEstrella').title = f.favorito ? 'Quitar de favoritos' : 'Poner en favoritos';
  pinta_vista(); pinta_detalle();
}

/* ---------- todo ---------- */
function pinta(){
  const dentro = v.entero && !!v.f;
  $('fiLista').hidden = dentro;
  $('fiUno').hidden = !dentro;
  $('fiVincula').hidden = $('fiVer').hidden = dentro;
  if(dentro) pinta_uno(); else{ pinta_lista(); pinta_lado(); }
  apunta();
}
function vuelve(){ v.entero = false; v.fpedido++; suelta(); $('fiFoto').src = ''; pinta(); trae(); }
function zoom(d){ v.zoom = ZOOM[Math.max(0, Math.min(ZOOM.length - 1, ZOOM.indexOf(v.zoom) + d))]; pinta_vista(); }

function arranca(m){
  if(manos) return;
  manos = m;
  for(const b of $('fiVer').children) b.onclick = () => { v.ver = b.dataset.ver; v.fondo = false; pinta(); trae(); };
  $('fiBusca').oninput = () => { v.busca = String($('fiBusca').value || '').trim(); v.fondo = false; clearTimeout(v.reloj); v.reloj = setTimeout(trae, ESPERA); };
  $('fiClase').onchange = () => { v.clase = $('fiClase').value; trae(); };
  $('fiProyecto').onchange = () => { v.proyecto = $('fiProyecto').value; trae(); };
  $('fiFondo').onclick = () => { v.fondo = true; v.dice = 'Buscando en toda tu carpeta de usuario…'; pinta(); trae(); };
  $('fiRefresca').onclick = () => trae({refresca:true});
  $('fiVincula').onclick = () => { v.vincula = !v.vincula; pinta(); };
  $('fiVuelve').onclick = vuelve;
  $('fiAbre').onclick = () => haz({hace:'abre'}, r => { v.fdice = r.dice; });
  $('fiEstrella').onclick = () => haz({hace:'estrella', si:!v.f.favorito}, f => { v.f = {...v.f, favorito:f.favorito}; $('fiEstrella').setAttribute('aria-pressed', String(f.favorito)); });
  $('fiMenos').onclick = () => zoom(-1);
  $('fiMas').onclick = () => zoom(1);
  $('fiAtras').onclick = () => trae_vista(v.pagina - 1);
  $('fiAlante').onclick = () => trae_vista(v.pagina + 1);
}
return Object.freeze({arranca, trae:() => v.entero ? undefined : trae(), mira, _:{v, clase_de, cuando, pinta}});
})();
