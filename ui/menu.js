'use strict';
/* El menu del boton derecho, con lo que LIV puede hacer ahi y no lo que ofrece el navegador.

     LivMenu.arranca({escribe, pregunta, ajustes, dice})     una vez, al abrir
     LivMenu.copia(texto)                                    dejarlo listo para pegar

   Cada pieza de la ventana dice lo suyo con una funcion en su propio elemento: `li.opciones = () => [['Abrir', hace], ...]`. A eso
   se le suma lo de siempre: copiar lo elegido, un enlace, una imagen, y cortar, copiar y pegar donde se escribe. Solo con raton: en una
   tablet, dejar el dedo es como se elige texto. Con Mayusculas, donde se escribe, sale el del navegador: es el del corrector. */
const LivMenu = (() => {
const ESCRIBE = ['text', 'search', 'email', 'tel', 'url', 'number', 'password', ''];
let manos = null, caja = null, antes = null;

const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const sube = (de, vale) => { for(let e = de; e; e = e.parentElement) if(vale(e)) return e; return null; };
const campo = e => sube(e, x => x.isContentEditable || x.tagName === 'TEXTAREA' || x.tagName === 'INPUT' && ESCRIBE.includes(x.type || ''));
async function copia(texto){
  try{ await navigator.clipboard.writeText(texto); }
  catch(e){ manos.dice('No he podido copiarlo. Elígelo y pulsa Ctrl + C.'); }
}
async function copia_imagen(img){
  try{
    const lienzo = crea('canvas');
    lienzo.width = img.naturalWidth; lienzo.height = img.naturalHeight;
    lienzo.getContext('2d').drawImage(img, 0, 0);
    const foto = await new Promise(r => lienzo.toBlob(r, 'image/png'));
    await navigator.clipboard.write([new ClipboardItem({'image/png':foto})]);
  }catch(e){ manos.dice('No he podido copiar esa imagen.'); }
}
// Pegar es lo mismo que con Ctrl + V: se avisa a quien escucha (que adjunta una captura, o quita el formato) y, si nadie se lo queda, se escribe.
async function pega(donde){
  try{
    const lleva = new DataTransfer();
    for(const cosa of await navigator.clipboard.read()){
      for(const tipo of cosa.types){
        if(tipo === 'text/plain') lleva.setData(tipo, await (await cosa.getType(tipo)).text());
        else if(tipo === 'image/png') lleva.items.add(new File([await cosa.getType(tipo)], 'captura.png', {type:tipo}));
      }
    }
    if(!lleva.types.length) return;
    donde.focus();
    const texto = lleva.getData('text/plain');
    if(donde.dispatchEvent(new ClipboardEvent('paste', {clipboardData:lleva, bubbles:true, cancelable:true})) && texto) document.execCommand('insertText', false, texto);
  }catch(e){ manos.dice('El navegador no me deja leer lo copiado. Pulsa Ctrl + V.'); }
}
function de_escribir(e){
  const largo = e.isContentEditable ? !document.getSelection().isCollapsed : e.selectionStart !== e.selectionEnd, manda = que => () => { e.focus(); document.execCommand(que); };
  const oculta = e.type === 'password', fijo = e.readOnly || e.disabled;
  return [...(fijo ? [] : [['Deshacer', manda('undo'), 'Ctrl + Z'], null]),
    ...(largo && !oculta ? [...(fijo ? [] : [['Cortar', manda('cut'), 'Ctrl + X']]), ['Copiar', manda('copy'), 'Ctrl + C']] : []),
    ...(fijo ? [] : [['Pegar', () => pega(e), 'Ctrl + V']]), ['Seleccionar todo', manda('selectAll'), 'Ctrl + A']];
}
/* Lo que se ofrece ahi: grupos separados por una raya. */
function que_hay(en){
  const escribe = campo(en);
  if(escribe) return de_escribir(escribe);
  const suyo = sube(en, x => typeof x.opciones === 'function'), elegido = String(document.getSelection() || '').trim();
  const enlace = sube(en, x => x.tagName === 'A' && x.href), frase = sube(en, x => x.classList && (x.classList.contains('dice') || x.classList.contains('pides')) && sube(x, y => y.id === 'hablado'));
  const grupos = [
    elegido ? [['Copiar', () => copia(elegido), 'Ctrl + C'], ['Preguntar a LIV por esto', () => manos.escribe('Sobre «' + elegido.slice(0, 600) + '»: ')]] : [],
    enlace ? [['Abrir el enlace', () => enlace.click()], ['Copiar la dirección', () => copia(enlace.href)]] : [],
    en.tagName === 'IMG' && String(en.src).startsWith('blob:') && en.naturalWidth ? [['Copiar la imagen', () => copia_imagen(en)]] : [],
    suyo ? suyo.opciones() : [],
    frase && !elegido ? [['Copiar el mensaje', () => copia(frase.innerText)]] : [],
  ].filter(g => g.length);
  if(!grupos.length) grupos.push([['Preguntar a LIV', manos.pregunta, 'Ctrl + K'], ['Ajustes', manos.ajustes]]);
  return grupos.flatMap((g, i) => i ? [null, ...g] : g);
}
function quita(){
  if(!caja) return;
  const era = caja; caja = null;
  era.remove();
  if(antes && antes.focus) antes.focus({preventScroll:true});
  antes = null;
}
function pon(hay, x, y){
  quita();
  antes = document.activeElement;
  caja = crea('div', 'oc-menu');
  caja.setAttribute('role', 'menu');
  caja.setAttribute('popover', 'manual');
  caja.append(...hay.map(o => {
    if(!o) return crea('hr');
    const b = crea('button'); b.type = 'button';
    b.setAttribute('role', 'menuitem');
    b.append(crea('span', '', o[0]));
    if(o[2]) b.append(crea('em', '', o[2]));
    b.onmousedown = e => e.preventDefault();      // lo elegido sigue elegido
    b.onclick = e => { if(e) e.stopPropagation(); quita(); o[1](); };      // y lo que abra no se cierra con este mismo clic
    return b;
  }));
  const hojas = document.querySelectorAll('dialog[open]');       // con una hoja abierta, lo de fuera no se puede pulsar
  (hojas[hojas.length - 1] || document.body).append(caja);
  if(caja.showPopover) caja.showPopover();
  const r = caja.getBoundingClientRect();
  caja.style.left = Math.max(8, Math.min(x, innerWidth - r.width - 8)) + 'px';
  caja.style.top = Math.max(8, y + r.height + 8 > innerHeight ? y - r.height : y) + 'px';
}
function tecla(e){
  if(!caja) return;
  const son = [...caja.querySelectorAll('button')], va = son.indexOf(document.activeElement);
  if(e.key === 'Escape' || e.key === 'Tab') quita();
  else if(e.key === 'ArrowDown') son[(va + 1) % son.length].focus();
  else if(e.key === 'ArrowUp') son[(va < 1 ? son.length : va) - 1].focus();
  else if(e.key === 'Enter' && va >= 0) son[va].click();
  else return;
  e.preventDefault(); e.stopPropagation();
}
/* Guardar la pagina, imprimirla o ver su codigo es cosa de un navegador; en la ventana de LIV no hacen nada. Ctrl + U subraya donde se escribe con formato. */
function del_navegador(e){
  if(document.body.dataset.nube !== undefined || !(e.ctrlKey || e.metaKey) || e.altKey) return;
  const cual = String(e.key).toLowerCase();
  if(cual === 's' || cual === 'p' || cual === 'j' || cual === 'u' && !(e.target && e.target.isContentEditable)) e.preventDefault();
}
function arranca(m){
  if(manos) return;
  manos = m;
  document.addEventListener('contextmenu', e => {
    if(e.pointerType && e.pointerType !== 'mouse' || e.shiftKey && campo(e.target)) return;
    e.preventDefault();
    const r = e.target.getBoundingClientRect(), raton = e.clientX || e.clientY;
    pon(que_hay(e.target), raton ? e.clientX : r.left + 12, raton ? e.clientY : r.bottom);
  });
  document.addEventListener('pointerdown', e => { if(caja && !caja.contains(e.target)) quita(); }, true);
  document.addEventListener('scroll', e => { if(caja && !caja.contains(e.target)) quita(); }, true);
  document.addEventListener('keydown', tecla, true);
  document.addEventListener('keydown', del_navegador);
  addEventListener('blur', quita);
  addEventListener('resize', quita);
}
return Object.freeze({arranca, copia});
})();
