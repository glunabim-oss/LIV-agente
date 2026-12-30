'use strict';
/* La columna «Antes de enviar» de la hoja del correo: de que proyecto es, los avisos, los archivos de su carpeta
   para adjuntarlos y, si se contesta, lo que pedian.

     LivAntes.arranca(manos)   una vez. manos = {antes(cuerpo), puesto(), quita(nombre), escrito(), desde(cuenta)}
     LivAntes.abre(original)   con la hoja recien abierta. original = {asunto, de, texto} del correo al que se contesta, o nada
     LivAntes.mira(ya)         algo ha cambiado en la hoja o en los adjuntos: se vuelve a mirar, sin prisa
     LivAntes.elegido()        {proyecto} si la persona lo ha elegido aqui; si no, nada: lo que se dedujo no es lo que dijo ella
     LivAntes.cierra()

   Mira solo en este PC y no gasta. Un aviso no impide enviar. Los nombres los escriben otros: van como texto. */
const LivAntes = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const boton = (clase, texto) => { const b = crea('button', clase, texto); b.type = 'button'; return b; };
const en_llano = (e, si_no) => String((e && e.message) || si_no).replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const ESPERA = 700;
let manos = null, abierta = false, elegido = null, datos = null, reloj = 0, pedido = 0, busca = 0;

async function pide(){
  if(!abierta) return;
  const este = ++pedido;
  let d;
  try{ d = await manos.antes({...manos.escrito(), ...(elegido === null ? {} : {proyecto:elegido})}); }
  catch(e){ return; }                            // sin respuesta se queda lo que habia: enviar no depende de esto
  if(este !== pedido || !abierta || !d) return;
  const otro = !datos || datos.proyecto !== d.proyecto;
  datos = d;
  pinta();
  if(otro) halla();
}
function mira(ya){
  clearTimeout(reloj);
  if(!abierta) return;
  if(ya) return pide();
  reloj = setTimeout(pide, ESPERA);
}
function pinta(){
  const d = datos;
  $('aProyecto').replaceChildren(...[{id:0, nombre:'Sin proyecto'}, ...d.proyectos].map(p => { const o = crea('option', '', p.nombre); o.value = String(p.id); return o; }));
  $('aProyecto').value = String(d.proyecto);
  $('aFila').hidden = !d.proyectos.length;
  $('aCarpeta').textContent = d.carpeta ? 'Carpeta: ' + d.carpeta : '';
  $('aCarpeta').hidden = !d.carpeta;
  const filas = d.avisos.map(a => {
    const caja = crea('div', 'an-aviso');
    caja.append(crea('b', '', a.que), crea('p', '', a.dice));
    if(a.rel){
      const cambia = boton('ca-liso', 'Adjuntar esa en su lugar');
      cambia.onclick = () => pon(a.rel, a.en_vez_de);
      caja.append(cambia);
    }
    return caja;
  });
  // La cuenta desde la que sale no es la de la empresa del proyecto: lo primero que hay que ver.
  if(d.desde){
    const caja = crea('div', 'an-aviso');
    caja.append(crea('b', '', 'Mira desde qué cuenta sale'), crea('p', '', d.desde.dice));
    if(d.desde.cuenta){ const cambia = boton('ca-liso', 'Enviar desde ' + d.desde.cuenta); cambia.onclick = () => manos.desde(d.desde.cuenta); caja.append(cambia); }
    filas.unshift(caja);
  }
  // Lo que ya tiene esa gente de lo que va: no es un error, es para saberlo.
  for(const t of d.tienen || []){ const p = crea('p', 'an-sabe'); p.append(crea('b', '', t.que + '. '), t.dice); filas.push(p); }
  if(!filas.length && d.adjuntos) filas.push(crea('p', d.con_revision ? 'an-bien' : 'callado', d.con_revision ? 'Las revisiones de los adjuntos cuadran, según sus nombres.' : 'Los adjuntos no dicen su revisión en el nombre.'));
  $('aAvisos').replaceChildren(...filas);
  $('aArchivos').hidden = !d.carpeta;
}
async function halla(){
  if(!datos || !datos.carpeta) return;
  const este = ++busca;
  let d;
  try{ d = await manos.antes({proyecto:datos.proyecto, halla:String($('aBusca').value || '')}); }
  catch(e){ if(este === busca) $('aHallados').replaceChildren(crea('li', 'vacio', en_llano(e, 'No he podido mirar la carpeta.'))); return; }
  if(este !== busca || !d) return;
  $('aHallados').replaceChildren(...(d.archivos.length ? d.archivos.map(a => {
    const li = crea('li', 'an-archivo'), que = crea('div', 'de'), va = boton('ca-liso', 'Adjuntar');
    que.append(crea('b', '', a.nombre), crea('span', 'que', [a.donde, a.fecha, a.peso].filter(Boolean).join(' · ')));
    li.title = a.rel;
    va.onclick = () => pon(a.rel);
    li.append(que, va);
    return li;
  }) : [crea('li', 'vacio', 'Nada con ese nombre en la carpeta.')]));
}
async function pon(rel, en_vez_de){
  try{
    await manos.antes({proyecto:datos.proyecto, pon:rel});
    if(en_vez_de) await manos.quita(en_vez_de);
    $('aDice').hidden = true;
    await manos.puesto();
  }catch(e){ $('aDice').textContent = en_llano(e, 'No he podido adjuntarlo.'); $('aDice').hidden = false; }
  mira(true);
}
function abre(original){
  abierta = true; elegido = null; datos = null;
  $('antes').hidden = false;
  $('aDice').hidden = true;
  $('aBusca').value = '';
  $('aAvisos').replaceChildren();
  $('aFila').hidden = $('aCarpeta').hidden = $('aArchivos').hidden = true;
  $('aOriginal').hidden = !original;
  $('aOriginalDe').textContent = original ? original.de : '';
  $('aOriginalTexto').textContent = original ? String(original.texto || '').slice(0, 1500) : '';
  pide();
}
function cierra(){ abierta = false; clearTimeout(reloj); pedido++; $('antes').hidden = true; }
function arranca(m){
  manos = m;
  $('aProyecto').onchange = () => { elegido = Number($('aProyecto').value) || 0; mira(true); };
  let espera = 0;
  $('aBusca').oninput = () => { clearTimeout(espera); espera = setTimeout(halla, 250); };
}
return Object.freeze({arranca, abre, mira, cierra, elegido:() => elegido === null ? {} : {proyecto:elegido}});
})();
