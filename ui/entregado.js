'use strict';
/* Lo entregado de un proyecto, en su hoja «Archivos»: que documento, a quien, cuando y por donde; y quien se ha
   quedado con una revision que ya no es la ultima.

     LivEntregado.arranca(manos)    una vez. manos = {manda(cuerpo), halla(n, texto), escribe(correo, proyecto, rel), gente()}
     LivEntregado.pinta(ficha)      con cada ficha que llega

   Los nombres de los archivos y de la gente los escriben otros: van como texto. */
const LivEntregado = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const boton = (clase, texto, hace) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = hace; return b; };
const COLOR = {vieja:'eg-atras', cambiada:'eg-atras', sustituida:'eg-pasada'};
let manos = null, n = 0, seguro = '', reloj = 0, pedido = 0;

function documento(d, asunto){
  const p = crea('p', 'eg-doc ' + (COLOR[d.marca] || ''));
  p.append(crea('b', '', d.nombre));
  if(d.dice) p.append(crea('span', '', d.dice));
  if(d.manda){
    const b = boton('ca-liso', 'Escribir el correo con la nueva', () => manos.escribe({para:d.manda.para, asunto:asunto || ''}, n, d.manda.rel));
    b.title = 'Abre un correo con «' + d.manda.nombre + '» adjunto. Lo envías tú.';
    p.append(b);
  }
  return p;
}
// Quitar una que se apunto a mano pide dos clics seguidos.
function quita(e){
  const b = boton('ca-liso', seguro === e.uid ? '¿Quitarla?' : 'Quitar', () => {
    clearTimeout(reloj);
    if(seguro === e.uid){ seguro = ''; manos.manda({n, entrega:{quita:e.uid}}); return; }
    seguro = e.uid;
    b.textContent = '¿Quitarla?';
    reloj = setTimeout(() => { seguro = ''; b.textContent = 'Quitar'; }, 4000);
  });
  return b;
}
function entrega(e){
  const li = crea('li', 'eg-una'), cabeza = crea('p', 'eg-quien');
  cabeza.append(crea('b', '', e.quien), crea('span', '', e.dia + ', ' + e.como + (e.mano ? ' (lo dijiste tú)' : '')));
  cabeza.title = e.todos + (e.asunto ? '\n' + e.asunto : '');
  li.append(cabeza, ...e.docs.map(d => documento(d, e.asunto)));
  if(e.duda) li.append(crea('p', 'eg-doc eg-atras', 'No se sabe si este correo salió: tienes su tarjeta en «Trabajar».'));
  if(e.ojo) li.append(crea('p', 'eg-doc eg-atras', e.ojo));
  if(e.mano) li.append(quita(e));
  return li;
}
function abre(si){
  $('entregaForma').hidden = !si;
  $('entregaNueva').hidden = si;
  if(!si) return;
  for(const id of ['egDoc', 'egQuien', 'egDia']) $(id).value = '';
  $('egMismo').checked = false;
  $('egDia').max = hoy();
  $('egDia').value = hoy();
  $('egGente').replaceChildren(...manos.gente().map(nombre => { const o = crea('option'); o.value = nombre; return o; }));
  sugiere();
  $('egDoc').focus();
}
const hoy = () => { const d = new Date(); return new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); };
// Los archivos de su carpeta que encajan con lo escrito. Se puede poner otro nombre: queda sin comprobar.
async function sugiere(){
  const este = ++pedido;
  let hay = [];
  try{ hay = (await manos.halla(n, String($('egDoc').value || ''))).archivos; }
  catch(e){}                                     // sin carpeta puesta no hay nada que sugerir: se escribe el nombre
  if(este !== pedido) return;
  $('egDocs').replaceChildren(...hay.map(a => { const o = crea('option', '', a.donde); o.value = a.rel; return o; }));
}
function pinta(f){
  const d = f.entregado || {lista:[], mas:0, atras:0};
  if(n !== f.n){ n = f.n; seguro = ''; abre(false); }
  $('caEntregadoCuenta').textContent = d.atras ? (d.atras === 1 ? 'una por poner al día' : d.atras + ' por poner al día') : '';
  const filas = d.lista.map(entrega);
  if(d.mas) filas.push(crea('li', 'vacio', 'y ' + d.mas + ' más: pregúntale a LIV por una persona o un documento.'));
  if(!filas.length) filas.push(crea('li', 'vacio', d.danado ? 'El archivo con lo entregado está dañado. Mira Ajustes, «Versión y copia de seguridad».'
    : f.solo_monday ? 'Tráelo a LIV para llevar lo que entregas.' : 'Nada todavía. Lo que envíes por correo desde LIV se apunta solo; lo que entregues por otro lado, apúntalo aquí.'));
  $('caEntregado').replaceChildren(...filas);
  $('entregaPie').hidden = !!f.solo_monday;
}
function arranca(m){
  manos = m;
  $('entregaNueva').onclick = () => abre(true);
  $('entregaCancela').onclick = () => abre(false);
  let espera = 0;
  $('egDoc').oninput = () => { clearTimeout(espera); espera = setTimeout(sugiere, 250); };
  $('entregaForma').onsubmit = async e => {
    e.preventDefault();
    const va = await manos.manda({n, entrega:{documento:$('egDoc').value, quien:$('egQuien').value, como:$('egComo').value, dia:$('egDia').value, mismo:!!$('egMismo').checked}});
    if(va) abre(false);
  };
}
return Object.freeze({arranca, pinta});
})();
