'use strict';
/* El correo con su formato, y la hoja para escribir uno.

   Lo que manda otra persona llega ya deshecho en trozos de clases conocidas (nucleo/formato.py), y
   aqui se pinta cada uno con su pieza: el texto, siempre como texto. Lo que no se conoce, no se pinta.

     LivCarta.pinta(trozos, {foto, remota, enlace, escribe})   el correo, en piezas de la ventana
     LivCarta.arranca({envia, pon, cierra})                    una vez, al abrir
     LivCarta.abre({para, cc, asunto, texto, responde_a, carpeta, dice})   abre la hoja
     LivCarta.gente(lista)                                     los contactos que se ofrecen
     LivCarta.abierta()  LivCarta.a_medias()                   si se esta escribiendo, y si hay algo escrito */
const LivCarta = (() => {
  const $ = id => document.getElementById(id);
  const crea = (tag, clase, texto) => {
    const n = document.createElement(tag);
    if(clase) n.className = clase;
    if(texto !== undefined) n.textContent = texto;
    return n;
  };
  const PIEZAS = {p:'p', div:'div', b:'b', i:'i', u:'u', s:'s', ul:'ul', ol:'ol', li:'li', table:'table', tr:'tr', td:'td',
                  cita:'blockquote', pre:'pre', h:'h5', hr:'hr', br:'br', span:'span', a:'a'};
  const hasta = (n, tope) => Math.max(0, Math.min(tope, Math.round(Number(n) || 0)));

  /* ---------- pintar un correo ---------- */
  function imagen(dato, manos){
    const img = crea('img');
    img.alt = String(dato.dice || '');
    img.draggable = false;
    if(dato.w) img.width = hasta(dato.w, 2000);
    if(dato.h && dato.w) img.height = hasta(dato.h, 4000);
    if(dato.r !== undefined){ manos.remota(img, dato.r); return img; }
    manos.foto(img, dato.k);
    return img;
  }
  function pieza(trozo, manos){
    if(typeof trozo === 'string') return document.createTextNode(trozo);
    if(!Array.isArray(trozo)) return null;
    const clase = trozo[0], dato = trozo[2] || {};
    if(clase === 'img') return imagen(dato, manos);
    if(!Object.prototype.hasOwnProperty.call(PIEZAS, clase)) return null;
    const n = crea(PIEZAS[clase]);
    if(/^#[0-9a-f]{6}$/.test(dato.color || '')) n.style.color = dato.color;
    for(const [clave, clase_] of [['negra', 'm-negra'], ['cursiva', 'm-cursiva'], ['centro', 'm-centro'], ['raya', 'm-raya']])
      if(dato[clave]) n.classList.add(clase_);
    if(dato.talla === 'chica' || dato.talla === 'grande') n.classList.add('m-' + dato.talla);
    if(clase === 'td'){
      if(dato.ancho) n.colSpan = hasta(dato.ancho, 50);
      if(dato.alto) n.rowSpan = hasta(dato.alto, 50);
    }
    if(clase === 'a'){
      // Un enlace no lleva direccion en la pagina: el clic se lo pide a LIV por su numero.
      const abre = dato.correo ? () => manos.escribe(dato.correo) : () => manos.enlace(dato.k);
      n.tabIndex = 0;
      n.setAttribute('role', 'link');
      n.title = dato.correo ? 'Escribir a ' + dato.correo : 'Abrir en el navegador: ' + String(dato.va || '').slice(0, 300);
      n.onclick = abre;
      n.onkeydown = e => { if(e.key === 'Enter') abre(); };
    }
    for(const t of trozo[1] || []){ const hijo = pieza(t, manos); if(hijo) n.append(hijo); }
    if(clase === 'a' && dato.ojo) n.append(crea('em', 'm-ojo', ' (lleva a ' + dato.ojo + ')'));
    return n;
  }
  function pinta(trozos, manos){
    const caja = crea('div', 'mensaje');
    for(const t of trozos || []){ const n = pieza(t, manos); if(n) caja.append(n); }
    return caja;
  }

  /* ---------- escribir uno ---------- */
  let manos = null, hilo = null, contactos = [], va = false;
  const campo = id => String($(id).value || '');
  const a_medias = () => ['rPara', 'rCc', 'rAsunto', 'rTexto'].some(id => campo(id).trim()) && !!campo('rTexto').trim();
  const abierta = () => !$('redacta').hidden;
  const sin_tildes = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  function dice(texto, cae){
    $('rDice').textContent = texto || '';
    $('rDice').hidden = !texto;
    $('rDice').classList.toggle('cae', !!cae);
  }
  function ocupa(si){
    va = si;
    for(const id of ['rEnvia', 'rBorrador', 'rDescarta']) $(id).disabled = si;
  }
  function vacia(){
    for(const id of ['rPara', 'rCc', 'rAsunto', 'rTexto']) $(id).value = '';
    hilo = null;
    $('rCc').parentNode.hidden = true;
    $('rVerCc').hidden = false;
    seguro(false);
    ofrece();
  }
  let reloj = 0, pregunta = false;
  function seguro(si){
    clearTimeout(reloj);
    pregunta = si;
    $('rDescarta').textContent = si ? '¿Tirar lo escrito?' : 'Descartar';
    if(si) reloj = setTimeout(() => seguro(false), 4000);
  }
  function abre(o = {}){
    if(va) return;
    // Hay uno a medias: no se pisa por empezar otro.
    if(a_medias() && Object.keys(o).length){
      $('redacta').hidden = false;
      manos.pon();
      dice('Tienes este correo a medias. Envíalo, guárdalo o descártalo antes de empezar otro.', true);
      return;
    }
    if(Object.keys(o).length || !a_medias()){
      vacia();
      $('rPara').value = o.para || '';
      $('rCc').value = o.cc || '';
      $('rAsunto').value = o.asunto || '';
      $('rTexto').value = o.texto || '';
      hilo = o.responde_a ? {responde_a:o.responde_a, carpeta:o.carpeta || ''} : null;
      if(o.cc) ver_cc();
      dice(o.dice || '');
    }
    $('rTitulo').textContent = hilo ? 'Responder' : 'Correo nuevo';
    $('rCitaFila').hidden = !hilo;
    $('rCita').checked = true;
    $('redacta').hidden = false;
    manos.pon();
    (campo('rPara') ? $('rTexto') : $('rPara')).focus();
  }
  function ver_cc(){ $('rCc').parentNode.hidden = false; $('rVerCc').hidden = true; }
  function cierra(){ $('redacta').hidden = true; manos.cierra(); }

  // Al escribir a quien va, los contactos que encajan con lo ultimo escrito. Un clic pone su direccion.
  let cual = 'rPara';
  function ofrece(){
    const partes = campo(cual).split(/[,;]/), ultimo = sin_tildes(partes[partes.length - 1]).trim();
    const son = ultimo.length < 2 || ultimo.includes('<') ? [] : contactos.filter(c =>
      sin_tildes(c.nombre).split(/\s+/).some(p => p.startsWith(ultimo)) || sin_tildes(c.nombre).startsWith(ultimo)
      || sin_tildes(c.correo).startsWith(ultimo)).slice(0, 5);
    $('rGente').replaceChildren(...son.map(c => {
      const b = crea('button', '', '');
      b.type = 'button';
      b.append(crea('b', '', c.nombre), crea('span', '', c.correo));
      b.onclick = () => {
        const antes = campo(cual).split(/([,;])/);
        antes[antes.length - 1] = (antes.length > 1 ? ' ' : '') + c.nombre.replace(/[",;<>]/g, ' ') + ' <' + c.correo + '>, ';
        $(cual).value = antes.join('');
        ofrece();
        $(cual).focus();
      };
      return b;
    }));
    $('rGente').hidden = !son.length;
  }

  async function manda(borrador){
    if(va) return;
    dice(borrador ? 'Guardando el borrador…' : 'Enviando…');
    ocupa(true);
    const dato = {para:campo('rPara').replace(/[,;\s]+$/, ''), cc:campo('rCc').replace(/[,;\s]+$/, ''), asunto:campo('rAsunto'),
                  texto:campo('rTexto'), ...(borrador ? {borrador:true} : {}), ...(hilo ? {...hilo, cita:!!$('rCita').checked} : {})};
    let hecho;
    try{ hecho = await manos.envia(dato); }
    catch(e){ ocupa(false); dice(String((e && e.message) || 'No ha salido.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, ''), true); return; }
    ocupa(false);
    vacia();
    dice('');
    $('redacta').hidden = true;
    manos.hecho(hecho.dice, borrador);
  }

  function arranca(m){
    manos = m;
    $('redacta').onsubmit = e => { e.preventDefault(); return manda(false); };
    $('rBorrador').onclick = () => manda(true);
    $('rVerCc').onclick = () => { ver_cc(); $('rCc').focus(); };
    $('rCierra').onclick = cierra;
    $('rDescarta').onclick = () => {
      if(a_medias() && !pregunta){ seguro(true); return; }
      vacia(); dice(''); cierra();
    };
    for(const id of ['rPara', 'rCc']){
      $(id).onfocus = () => { cual = id; ofrece(); };
      $(id).oninput = () => { cual = id; ofrece(); };
    }
    for(const id of ['rAsunto', 'rTexto']) $(id).onfocus = () => { $('rGente').hidden = true; };
  }
  return {pinta, arranca, abre, abierta, a_medias, cierra, gente:lista => { contactos = Array.isArray(lista) ? lista : []; }};
})();
