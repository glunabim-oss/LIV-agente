'use strict';
/* El correo con su formato, y la hoja para escribir uno.

   Lo que manda otra persona llega ya deshecho en trozos de clases conocidas (nucleo/formato.py), y
   aqui se pinta cada uno con su pieza: el texto, siempre como texto. Lo que no se conoce, no se pinta.

     LivCarta.pinta(trozos, {foto, remota, enlace, escribe})   el correo, en piezas de la ventana
     LivCarta.arranca({envia, pon, cierra})                    una vez, al abrir
     LivCarta.abre({para, cc, asunto, texto, responde_a, carpeta, dice})   abre la hoja
     LivCarta.gente(lista)                                     los contactos que se ofrecen
     LivCarta.cuentas(lista, delante)                          las cuentas de correo, si hay varias, y la que se esta mirando
     LivCarta.desde(direccion)                                 cambiar desde cual sale lo que se escribe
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
  let manos = null, hilo = null, reenvia = null, contactos = [], va = false;
  // Con varias cuentas, desde cual sale: una respuesta, desde la que recibio el correo; uno nuevo, desde la que se mira, y se puede cambiar.
  let suyas = [], delante = '', cuenta = '', fija = false, puesta = '';       // `puesta`: la pestana que se miraba al elegirla
  function pinta_desde(){
    const son = suyas.length > 1, sel = $('rDesde');
    $('rDesdeFila').hidden = !son;
    if(!son){ manos.firma($('rFirma'), ''); return; }
    sel.replaceChildren(...suyas.map(c => { const o = crea('option', '', (c.empresa ? c.empresa.nombre + ' · ' : '') + c.direccion); o.value = c.direccion; return o; }));
    if(!suyas.some(c => c.direccion === cuenta)) cuenta = delante || suyas[0].direccion;
    sel.value = cuenta;
    manos.firma($('rFirma'), cuenta);
    sel.disabled = fija;
    sel.title = fija ? 'Se contesta desde la cuenta que recibió el correo' : 'Desde qué cuenta sale este correo';
  }
  const campo = id => String($(id).value || '');
  // El texto se escribe en una hoja con formato (contenteditable): lo que se lee de ella es su texto, y su
  // pagina solo cuando de verdad lleva formato. El servidor la vuelve a leer pieza a pieza antes de enviarla.
  const texto = () => String($('rTexto').innerText || '').replace(/\u00a0/g, ' ').trim();
  const CON_FORMATO = /<(b|strong|i|em|u|s|strike|ul|ol|font)\b|style="[^"]*(color|font-size|font-weight|font-style|text-decoration)/i;
  const rico = () => { const h = String($('rTexto').innerHTML || ''); return CON_FORMATO.test(h) ? h : ''; };
  const a_medias = () => !!texto() || !!reenvia;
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
    for(const id of ['rPara', 'rCc', 'rAsunto']) $(id).value = '';
    $('rTexto').replaceChildren();
    hilo = null; reenvia = null; cuenta = ''; fija = false;
    $('rCc').parentNode.hidden = true;
    $('rVerCc').hidden = false;
    seguro(false);
    otra(false);
    ofrece();
  }
  // Un borrador tuyo que se sigue escribiendo: sus piezas otra vez como texto con formato. Ni imagenes ni enlaces.
  const DE_EDITAR = {p:'div', div:'div', b:'b', i:'i', u:'u', s:'s', ul:'ul', ol:'ol', li:'li', span:'span', h:'b', br:'br', pre:'div', cita:'div'};
  function para_editar(trozos){
    const salen = [];
    for(const t of trozos || []){
      if(typeof t === 'string'){ salen.push(document.createTextNode(t)); continue; }
      if(!Array.isArray(t) || t[0] === 'img') continue;
      const tag = Object.prototype.hasOwnProperty.call(DE_EDITAR, t[0]) ? DE_EDITAR[t[0]] : 'span', n = crea(tag), dato = t[2] || {};
      if(/^#[0-9a-f]{6}$/.test(dato.color || '')) n.style.color = dato.color;
      if(dato.negra) n.style.fontWeight = 'bold';
      if(dato.cursiva) n.style.fontStyle = 'italic';
      if(TALLAS[dato.talla]) n.style.fontSize = TALLAS[dato.talla];
      n.append(...para_editar(t[1]));
      salen.push(n);
    }
    return salen;
  }
  const TALLAS = {chica:'12px', grande:'20px'};
  // La barra de formato. Lo hace el propio navegador sobre lo que esta seleccionado, y la seleccion no se pierde
  // al pulsar porque el boton no coge el foco.
  function da_formato(orden, valor){
    $('rTexto').focus();
    document.execCommand('styleWithCSS', false, false);      // con etiquetas: los estilos en linea los corta la CSP
    document.execCommand(orden, false, valor);
    if(orden === 'fontSize')                       // el navegador solo sabe de tallas del 1 al 7: se cambian por las nuestras
      for(const f of [...$('rTexto').querySelectorAll('font[size]')]){
        const talla = {2:'12px', 5:'20px'}[f.getAttribute('size')];
        f.removeAttribute('size');
        if(talla) f.style.fontSize = talla;
      }
    pinta_formato();
  }
  const ESTADOS = ['bold', 'italic', 'underline', 'strikeThrough', 'insertUnorderedList', 'insertOrderedList'];
  function pinta_formato(){
    for(const b of $('rFormato').children){
      const que = b.dataset && b.dataset.formato;
      if(!ESTADOS.includes(que)) continue;
      let puesto = false;
      try{ puesto = document.queryCommandState(que); }catch(e){}
      b.setAttribute('aria-pressed', String(puesto));
    }
  }
  let reloj = 0, pregunta = false, original = null, tira = null;
  // Cada hoja es un envio: el mismo clic que llegue dos veces es un correo. Si otro igual ya habia salido se dice, y
  // «Enviar otra vez» es ya otro envio.
  let envio = '', repite = false;
  const marca = () => typeof crypto !== 'undefined' && crypto.randomUUID ? crypto.randomUUID() : Date.now().toString(36) + '-' + Math.random().toString(36).slice(2);
  function otra(si){
    envio = marca();
    if(si === repite) return;
    repite = si;
    $('rEnvia').textContent = si ? 'Enviar otra vez' : 'Enviar';
  }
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
      $('rTexto').replaceChildren(...(o.trozos ? para_editar(o.trozos) : o.texto ? [document.createTextNode(o.texto)] : []));
      hilo = o.responde_a ? {responde_a:o.responde_a, carpeta:o.carpeta || ''} : null;
      reenvia = o.reenvia ? {reenvia:o.reenvia, carpeta:o.carpeta || ''} : null;
      cuenta = o.cuenta || delante; fija = !!o.responde_a;
      original = o.original || null;
      tira = o.tira || null;
      if(o.cc) ver_cc();
      dice(o.dice || '');
    }else if(suyas.length > 1 && !fija && !reenvia && delante && delante !== puesta && delante !== cuenta){
      // El que se dejo empezado sigue a la pestana en la que se retoma, y se dice.
      cuenta = delante;
      dice('Ahora sale desde ' + delante + ', la cuenta que estás mirando.');
    }
    puesta = delante;
    pinta_desde();
    $('rTitulo').textContent = hilo ? 'Responder' : reenvia ? 'Reenviar' : 'Correo nuevo';
    $('rCitaFila').hidden = !hilo;
    $('rCita').checked = true;
    $('redacta').hidden = false;
    manos.pon();
    LivAntes.abre(original);
    $('redacta').scrollTop = 0;
    (campo('rPara') ? $('rTexto') : $('rPara')).focus();
  }
  function ver_cc(){ $('rCc').parentNode.hidden = false; $('rVerCc').hidden = true; }
  function cierra(){ $('redacta').hidden = true; LivAntes.cierra(); manos.cierra(); }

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
                  texto:texto(), ...(rico() ? {rico:rico()} : {}), ...(borrador ? {borrador:true} : {envio, ...(repite ? {repite:true} : {})}), ...LivAntes.elegido(), ...de_donde(), ...(hilo ? {...hilo, cita:!!$('rCita').checked} : {}), ...(reenvia || {})};
    const sale = cuenta;
    let hecho;
    try{ hecho = await manos.envia(dato); }
    catch(e){ ocupa(false); if(e && e.codigo === 'CORREO_REPETIDO') otra(true); dice(String((e && e.message) || 'No ha salido.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, ''), true); return; }
    ocupa(false);
    vacia();
    dice('');
    tira = null;
    $('redacta').hidden = true;
    LivAntes.cierra();
    manos.hecho(hecho.dice, borrador, sale);
  }

  function arranca(m){
    manos = m;
    $('redacta').onsubmit = e => { e.preventDefault(); return manda(false); };
    $('rBorrador').onclick = () => manda(true);
    $('rVerCc').onclick = () => { ver_cc(); $('rCc').focus(); };
    $('rCierra').onclick = cierra;
    $('rDesde').onchange = () => { cuenta = $('rDesde').value; manos.firma($('rFirma'), cuenta); LivAntes.mira(true); if(repite) otra(false); };
    $('rDescarta').onclick = () => {
      if(a_medias() && !pregunta){ seguro(true); return; }
      if(tira) Promise.resolve(tira()).catch(() => {});       // los adjuntos del que se iba a reenviar no se quedan puestos
      tira = null;
      vacia(); dice(''); cierra();
    };
    for(const id of ['rPara', 'rCc']){
      $(id).onfocus = () => { cual = id; ofrece(); };
      $(id).oninput = () => { cual = id; ofrece(); LivAntes.mira(); if(repite) otra(false); };
    }
    for(const id of ['rAsunto', 'rTexto']){ $(id).onfocus = () => { $('rGente').hidden = true; }; $(id).oninput = () => { LivAntes.mira(); if(repite) otra(false); }; }
    for(const b of $('rFormato').children){
      const que = b.dataset && b.dataset.formato;
      if(!que) continue;
      if(que === 'fontSize' || que === 'foreColor'){ b.onchange = () => { da_formato(que, b.value); b.value = ''; }; continue; }
      b.onmousedown = e => e.preventDefault();
      b.onclick = () => da_formato(que);
    }
    $('rTexto').onkeyup = $('rTexto').onmouseup = pinta_formato;
    // Se pega el texto, sin la pagina de la que venga; y un archivo o una captura pegados se adjuntan.
    $('rTexto').onpaste = e => {
      const datos = e.clipboardData;
      if(!datos) return;
      e.preventDefault();
      if(datos.files && datos.files.length && !datos.getData('text/plain')){ manos.adjunta([...datos.files]); return; }
      document.execCommand('insertText', false, datos.getData('text/plain'));
    };
  }
  const de_donde = () => suyas.length > 1 && cuenta ? {cuenta} : {};
  const escrito = () => ({...de_donde(), para:campo('rPara') + ', ' + campo('rCc'), asunto:campo('rAsunto'), texto:texto(), ...(hilo || {})});
  return {pinta, arranca, abre, abierta, a_medias, cierra, escrito, dice, gente:lista => { contactos = Array.isArray(lista) ? lista : []; },
          cuentas:(lista, cual) => { suyas = Array.isArray(lista) ? lista : []; delante = cual || ''; if(abierta()) pinta_desde(); },
          desde:direccion => { if(fija) return; cuenta = direccion; pinta_desde(); LivAntes.mira(true); }};
})();
