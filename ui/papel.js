'use strict';
/* Un documento que LIV ha dejado en el chat, para verlo ahi mismo: sus paginas como salen en papel, y un clic para tenerlo en PDF,
   abrirlo en Word, ir a su carpeta o pedir un cambio.
     LivPapel.tarjeta(d, manos, ya)  d = {id, nombre, clase}. `ya`: se prepara la vista enseguida; si no, solo si ya estaba hecha
     LivPapel.mira()                 al volver a la ventana: si lo has cambiado en Word, la tarjeta se pone al dia
   manos = {pide(cuerpo), foto(id, pagina), cambia(texto), quita(), pintada()}. Lo que hay lo sabe el servidor (nucleo/papel.py). */
const LivPapel = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const boton = (clase, texto, hace) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = hace; return b; };
const llano = e => String((e && e.message) || 'No se ha podido hacer.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const cuantas = n => n === 1 ? '1 página' : n + ' páginas';
const suelta = url => { try{ URL.revokeObjectURL(url); }catch(e){} };
const vivas = new Set();

// En grande: todas las paginas seguidas, como en un lector. Cada una se trae cuando va a hacer falta.
function grande(d, foto, desde){
  const hoja = document.getElementById('vdHoja'), dentro = document.getElementById('vdDentro'), urls = [];
  document.getElementById('vdTitulo').textContent = d.nombre;
  document.getElementById('vdCuantas').textContent = cuantas(d.paginas);
  document.getElementById('vdCierra').onclick = () => hoja.close();
  hoja.onclose = () => { if(ojo) ojo.disconnect(); dentro.replaceChildren(); urls.forEach(suelta); };
  const trae = async caja => {
    if(caja.pedida) return;
    caja.pedida = true;
    try{
      const img = crea('img'); img.alt = 'Página ' + caja.n;
      img.src = await foto(caja.n); urls.push(img.src);
      caja.replaceChildren(img);
    }catch(e){ caja.pedida = false; caja.replaceChildren(crea('span', '', llano(e))); }
  };
  const ojo = typeof IntersectionObserver === 'function' ? new IntersectionObserver(ve => { for(const x of ve) if(x.isIntersecting) trae(x.target); }, {root:dentro, rootMargin:'600px'}) : null;
  dentro.replaceChildren(...Array.from({length:d.paginas}, (_, i) => { const c = crea('div', 'vd-hoja'); c.n = i + 1; c.append(crea('span', '', 'Página ' + (i + 1) + '…')); return c; }));
  hoja.showModal();
  for(const c of dentro.children){ if(ojo) ojo.observe(c); else trae(c); }
  const va = dentro.children[desde - 1];
  if(va && desde > 1 && va.scrollIntoView) va.scrollIntoView();
}

function tarjeta(d, manos, ya){
  const t = crea('section', 'pa pa-boceto vd'), dice = crea('p', 'callado'), sub = crea('p', 'callado'), caja = crea('div', 'vd-marco'), marco = boton('vd-ver', '', () => { if(d.paginas) grande(d, n => manos.foto(d.id, n), pagina); });
  const barra = crea('div', 'mq-barra'), donde = crea('span', 'vd-donde'), pie = crea('div', 'pa-abajo'), cabeza = crea('div', 'mq-cabeza');
  let pagina = 1, pedido = 0, puesta = '', sello = '', ocupado = false;
  t.ariaLabel = 'Documento ' + d.nombre;
  dice.setAttribute('role', 'status');
  cabeza.append(crea('h3', '', d.nombre), sub);
  const di = (texto, mal) => { dice.className = mal ? 'pr-mal' : 'callado'; dice.textContent = texto; };
  const pasa = de => { pagina = Math.min(d.paginas, Math.max(1, pagina + de)); return pinta(); };
  const antes = boton('mq-signo', '‹', () => pasa(-1)), otra = boton('mq-signo', '›', () => pasa(1));
  antes.ariaLabel = antes.title = 'Página anterior'; otra.ariaLabel = otra.title = 'Página siguiente';
  marco.title = 'Verlo en grande';
  const hoja = crea('div', 'mq-vistas vd-pasa'); hoja.append(antes, donde, otra);
  barra.append(hoja, boton('mq-liso', 'Ver grande', () => marco.onclick()));
  const fuera = () => { vivas.delete(t); if(puesta) suelta(puesta); puesta = ''; };
  const quita = () => { fuera(); manos.quita(); };

  function rotulo(){
    sub.textContent = [d.clase, d.paginas ? cuantas(d.paginas) : '', d.carpeta ? 'en «' + d.carpeta + '»' : ''].filter(Boolean).join(' · ');
    barra.hidden = !d.paginas;
    hoja.hidden = d.paginas < 2;
    donde.textContent = 'Página ' + pagina + ' de ' + (d.paginas || 1);
    antes.disabled = pagina <= 1; otra.disabled = pagina >= (d.paginas || 1);
  }
  async function pinta(){
    const mio = ++pedido;
    rotulo();
    let url;
    try{ url = await manos.foto(d.id, pagina); }
    catch(e){ if(mio === pedido) sin(llano(e)); return; }
    if(mio !== pedido){ suelta(url); return; }
    const img = crea('img'); img.alt = d.nombre + ', página ' + pagina; img.src = url;
    marco.replaceChildren(img); marco.disabled = false; caja.scrollTop = 0;
    if(puesta) suelta(puesta);
    puesta = url;
  }
  // Sin vista el documento esta igual: se dice, y sus botones siguen.
  function sin(porque){
    marco.disabled = true;
    marco.replaceChildren(crea('span', 'vd-sin', porque));
  }
  const pon = x => { d = {...d, ...x}; sello = d.sello || sello; };
  async function prepara(){
    const mio = ++pedido;
    sin('Preparando la vista…');
    let x;
    try{ x = await manos.pide({id:d.id, hace:'mira'}); }
    catch(e){
      if(mio !== pedido) return;
      sin('No he podido preparar la vista: ' + llano(e));
      barra.hidden = false; hoja.hidden = true; barra.replaceChildren(boton('', 'Probar otra vez', () => { barra.replaceChildren(hoja, ver); return prepara(); }));
      return;
    }
    if(mio !== pedido) return;
    if(x.cerrado) return quita();
    pon(x); pagina = Math.min(pagina, d.paginas || 1);
    di(d.abierto ? 'Lo tienes abierto: aquí se ve lo último que guardaste.' : '');
    await pinta();
  }
  const ver = barra.children[1];
  async function haz(cuerpo, mientras){
    if(ocupado) return;
    ocupado = true;
    for(const b of pie.children) b.disabled = true;
    di(mientras || '');
    try{ const x = await manos.pide({id:d.id, ...cuerpo}); di(x.dice || ''); }
    catch(e){ di(llano(e), true); }
    ocupado = false;
    for(const b of pie.children) b.disabled = false;
  }
  // Al volver a la ventana: si el documento ha cambiado, se hace la vista otra vez.
  t.mira = async () => {
    if(!sello || ocupado) return;
    let x;
    try{ x = await manos.pide({id:d.id, hace:'lee'}); }catch(e){ return; }
    if(x.cerrado) return quita();
    if(x.sello && x.sello !== sello) return prepara();
  };
  const es_pdf = d.clase === 'PDF';
  pie.append(...(es_pdf ? [] : [boton('lleno', 'Guardar en PDF', () => haz({hace:'pdf'}, 'Haciendo el PDF…'))]),
    boton(es_pdf ? 'lleno' : '', es_pdf ? 'Abrirlo' : 'Editar en ' + d.clase, () => haz({hace:'abre'}, es_pdf ? '' : 'Abriendo ' + d.clase + '…')),
    ...(es_pdf ? [] : [boton('', 'Pedir un cambio', () => manos.cambia('En «' + d.nombre + '», '))]),
    boton('', 'Carpeta', () => haz({hace:'carpeta'})),
    boton('', 'Cerrar', async () => { try{ await manos.pide({id:d.id, hace:'cierra'}); }catch(e){ di(llano(e), true); return; } quita(); }));
  caja.append(marco);
  t.append(cabeza, pie, dice, caja, barra);              // los botones, arriba: lo primero que se busca es sacarlo
  rotulo();
  vivas.add(t);
  // De un chat que se vuelve a abrir: lo que ya este hecho se ve; lo demas espera a que lo pidas, que cada vista arranca Word.
  const empieza = async () => {
    if(ya) return prepara();
    sin('');
    let x;
    try{ x = await manos.pide({id:d.id, hace:'lee'}); }catch(e){ return sin(llano(e)); }
    if(x.cerrado) return quita();
    pon(x); rotulo();
    if(x.lista) return prepara();
    marco.replaceChildren(crea('span', 'vd-sin', 'Pulsa para verlo aquí'));
    marco.disabled = false;
    const como = marco.onclick;
    marco.onclick = () => { marco.onclick = como; return prepara(); };
  };
  t.lista = empieza();
  return t;
}
function mira(){ return Promise.all([...vivas].map(t => t.isConnected === false ? null : t.mira())); }
return Object.freeze({tarjeta, mira});
})();
