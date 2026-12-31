'use strict';
/* Lo que espera un clic de la persona: las tarjetas de permiso, y los cambios en un plano que quedaron sin aclarar.
   La ventana ensena y manda el clic; el estado de cada cosa lo sabe el servidor.
     LivPermisos.conecta(manos)     una vez, con lo que presta el puente
     LivPermisos.pon(ev, alDecidir) la tarjeta de un permiso. Si ya esta puesta, no se repite
     LivPermisos.pon(ev, null, vieja) la misma, corregida: ocupa el sitio de `vieja`
     LivPermisos.ensena(ev)         otra vez a la vista, porque la persona ha pedido verla
     LivPermisos.quita(n)           ya no vale; devuelve si estaba
     LivPermisos.vista(n)           si ya se ha ensenado alguna vez, aunque ya se haya contestado
     LivPermisos.aclara(o)          un cambio que LIV no sabe como quedo, o que no llego a salir */
const LivPermisos = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto) e.textContent = texto; return e; };
const boton = (texto, hace) => { const b = crea('button', '', texto); b.type = 'button'; b.onclick = hace; return b; };
const vistas = new Set();
const cajas = new Map(), dudas = new Map();       // las que estan a la vista: por su numero, y por el cambio
let manos = null;
function conecta(m){ manos = m; }

// Lo que se aprueba, en palabras: que hace, donde, a que afecta y si tiene vuelta atras. La orden exacta va
// entera en los detalles; si es una orden de Windows, ya abiertos. De un codigo, lo que dice quien lo ha escrito y, aparte,
// lo que LIV ha leido en el: son dos cosas distintas y se ven distintas.
function enClaro(c, detalle){
  const todo = crea('div', c.codigo ? 'pm-todo de-codigo' : 'pm-todo');
  const pon_ = (clase, texto, tag = 'p') => { if(texto) todo.append(crea(tag, clase, texto)); };
  pon_('pm-que', '¿' + c.que[0].toUpperCase() + c.que.slice(1) + '?', 'h4');
  pon_('pm-donde', c.donde);
  if(c.para) pon_('pm-para', 'Para qué: ' + c.para);
  if(c.codigo) pon_('pm-rotulo', 'Qué va a cambiar', 'h5');
  if(c.puntos) todo.append(puntos(c.puntos));
  if(c.dibujo) todo.append(LivCompara.pieza(c.dibujo));
  if(c.previa) todo.append(manos.previa(c.previa));                // un documento: la pagina, como quedaria
  if(c.maqueta) todo.append(manos.maqueta(c.maqueta));             // un modelo: se gira aqui mismo
  if(c.no_toca){ pon_('pm-rotulo', 'Qué se queda igual', 'h5'); todo.append(puntos(c.no_toca)); }
  if(c.leido) pon_('pm-leido', 'He mirado el código: ' + c.leido.map(x => x[0].toLowerCase() + x.slice(1).replace(/\.$/, '')).join('; ') + '. Lo busco por nombres conocidos: es una pista, no una garantía.');
  if(!c.codigo) for(const x of c.ojo || []) pon_('pm-ojo', x);
  pon_('pm-vuelta', c.vuelta);
  if(detalle && c.abre) todo.append(laOrden(detalle, true));
  return todo;
}
function puntos(cuales){
  const lista = crea('ul', 'pm-puntos');
  for(const x of cuales){
    const li = crea('li');
    // Un color dicho en cifras se ensena: una muestra en su sitio, y las cifras al pasar por encima.
    for(const t of String(x).split(/(#[0-9A-F]{6})\b/)){
      if(!/^#[0-9A-F]{6}$/.test(t)){ if(t) li.append(t); continue; }
      const m = crea('span', 'pm-color');
      m.style.background = t; m.title = t;
      li.append(m);
    }
    lista.append(li);
  }
  return lista;
}
function laOrden(detalle, abierta, codigo){
  const mas = crea('details', 'pm-mas');
  mas.open = abierta;
  mas.append(crea('summary', '', codigo ? 'Ver el código' : 'Ver la orden exacta'), crea('pre', '', detalle));
  return mas;
}
// Un correo, para leerlo como un correo. Si lleva imagenes dentro, cada una en su sitio, como la vera quien lo reciba.
function conFotos(detalle, fotos){
  const todo = crea('pre', 'pm-correo');
  let resto = detalle;
  for(const f of fotos){
    const i = resto.indexOf(f.marca);
    if(i < 0) continue;
    const caja = crea('span', 'pm-foto'), img = crea('img'), dice = crea('small', '', f.pie || 'Imagen');
    img.alt = f.pie || 'Imagen';
    todo.append(resto.slice(0, i), caja);
    caja.append(img, dice);
    manos.metida(f.k).then(url => { img.onload = () => manos.suelta(url); img.src = url; }, () => { img.remove(); dice.textContent = 'No puedo enseñarte esta imagen: ' + (f.pie || 'sin pie'); });
    resto = resto.slice(i + f.marca.length).replace(/^\n/, '');
  }
  todo.append(resto);
  return todo;
}
function pon(ev, alDecidir, vieja){
  if(!alDecidir && !vieja && cajas.has(ev.n)) return;
  if(!alDecidir) vistas.add(ev.n);
  const caja = crea('div', 'permiso'), claro = ev.claro;
  const partes = [claro ? enClaro(claro, ev.detalle) : crea('p', '', 'LIV pide permiso · ' + ev.ve)];
  const si = boton(claro && claro.si || (ev.carta ? 'enviarlo' : 'hazlo'), () => decide(true)), no = boton(claro ? 'No, déjalo como está' : ev.carta ? 'no enviarlo' : 'déjalo', () => decide(false));
  // Los avisos con que empieza un correo por aprobar van pegados a los botones: arriba se los lleva el texto al recorrerlo.
  const avisos = ev.bandeja && !claro ? (/^(?:OJO: [^\n]*\n+)+/.exec(ev.detalle || '') || [''])[0] : '';
  const detalle = (ev.detalle || '').slice(avisos.length);
  // La orden exacta, entera: lo que apruebas es lo que se ejecuta.
  if(detalle && !claro) partes.push(ev.fotos || ev.carta ? conFotos(detalle, ev.fotos || []) : crea('pre', '', detalle));
  if(ev.carta) partes.push(manos.firma(crea('div'), ev.carta.cuenta || ''));       // siempre a la vista, fuera del texto que se recorre
  let sueltaTira = () => {};
  if(ev.bandeja){
    // Un correo: lo que tu adjuntas se ve aqui, vivo, y sale con el. Mientras sube un archivo no se puede aprobar.
    const tira = crea('div', 'lleva');
    partes.push(tira);
    sueltaTira = manos.tira(tira, {en:'permiso', alPintar:() => { si.disabled = manos.subiendo() > 0; }});
  }
  async function decide(quiere){
    if(!alDecidir && manos.ocupada(caja.hilo)){
      // Aun esta acabando su frase: el clic no se pierde, se cumple en cuanto termine.
      si.disabled = no.disabled = true;
      (quiere ? si : no).textContent = 'voy…';
      while(manos.ocupada(caja.hilo) && !manos.cerrada()) await new Promise(r => setTimeout(r, 120));
      if(manos.cerrada()) return;
    }
    if(quiere && ev.bandeja && manos.subiendo()){ manos.aviso('Espera a que termine de subir lo que adjuntas.'); return; }
    si.disabled = no.disabled = true;
    const lleva = ev.bandeja && manos.sello ? manos.sello() : '';       // los adjuntos que tenia delante: si ya son otros, no sale
    sueltaTira();
    caja.remove(); cajas.delete(ev.n);
    LivTablero.paso({decide:quiere});
    // Con el clic va la huella de lo que se tenia delante: si no es lo que hay, LIV no lo hace.
    if(alDecidir) await alDecidir(quiere); else await manos.decide({n:ev.n, si:quiere, ...(ev.huella ? {huella:ev.huella} : {}),
      ...(quiere && lleva ? {lleva} : {})}, caja.hilo);
  }
  // Un correo se puede cambiar aqui mismo. Lo cambiado vuelve como tarjeta nueva, y es esa la que se aprueba.
  const cambia = ev.carta && !alDecidir ? boton('corregir', edita) : null;
  if(cambia) cambia.title = 'Cambiar el texto, a quién va o las imágenes, sin pedírselo a LIV';
  // O dejarlo escrito sin enviarlo. Primero se guarda, y solo entonces se cierra la tarjeta: si no se pudo, sigue aqui.
  const aparta = cambia && manos.borrador ? boton('a borradores', async () => {
    const todos = [si, no, cambia, aparta];
    for(const b of todos) b.disabled = true;
    malo.hidden = true;
    try{ await manos.borrador({n:ev.n, huella:ev.huella}); }
    catch(e){ for(const b of todos) b.disabled = false; malo.hidden = false; malo.textContent = manos.sinCodigo(e); return; }
    await decide(false);
  }) : null;
  if(aparta) aparta.title = 'Guardarlo en los borradores de tu correo, sin enviarlo';
  const malo = crea('p', 'pm-ojo');
  malo.hidden = true;
  let marco = null;
  function edita(){
    if(marco){ marco.showModal(); return; }                  // la cerro sin decidir: sigue como la dejo
    const hoja = LivCorrige.hoja(ev, manos), dice = crea('p', 'pm-ojo'), pie = crea('div', 'pm-acaba');
    const cierra = () => { marco.close(); marco.remove(); marco = null; };
    const guarda = boton('Guardar cambios', async () => {
      guarda.disabled = deja.disabled = true; dice.hidden = true;
      try{
        while(manos.ocupada(caja.hilo) && !manos.cerrada()) await new Promise(r => setTimeout(r, 120));
        const nueva = await manos.corrige({n:ev.n, huella:ev.huella, ...hoja.dato()});
        if(cajas.get(ev.n) !== caja) return;                 // mientras tanto se ha contestado o ya no vale
        sueltaTira(); cierra();
        pon({...nueva, hilo:ev.hilo}, null, caja);
      }catch(e){ dice.hidden = false; dice.textContent = manos.sinCodigo(e); guarda.disabled = deja.disabled = false; }
    }), deja = boton('Cancelar', cierra);
    // Una imagen nueva: elegida, pegada o arrastrada a la hoja. Cae detras del renglon donde estaba el cursor.
    const elige = crea('input'), nota = crea('span', 'pm-nota'), LUEGO = 'Aún no se envía: después lo apruebas.';
    async function mete(archivos){
      dice.hidden = true; guarda.disabled = true; nota.textContent = 'Subiendo…';
      try{ if(!await hoja.recibe(archivos)) throw Error('Eso no es una imagen.'); }
      catch(e){ dice.hidden = false; dice.textContent = manos.sinCodigo(e); }
      if(!hoja.subiendo()){ guarda.disabled = false; nota.textContent = LUEGO; }
    }
    const mas = boton('Añadir imagen', () => elige.click());
    mas.title = 'Donde esté el cursor. También puedes pegarla con Ctrl+V o arrastrarla aquí';
    elige.type = 'file'; elige.accept = 'image/*'; elige.multiple = true; elige.hidden = true;
    elige.onchange = () => { const van = [...(elige.files || [])]; elige.value = ''; if(van.length) mete(van); };
    nota.textContent = LUEGO; dice.hidden = true;
    pie.append(guarda, deja, mas, elige, nota);
    marco = crea('dialog', 'pm-edita');
    marco.setAttribute('aria-label', 'Corregir el correo');
    // Lo que se suelta o se pega aqui es para este correo, y no para la conversacion ni para la bandeja de adjuntar.
    marco.onpaste = e => { e.stopPropagation(); const van = [...((e.clipboardData && e.clipboardData.files) || [])]; if(van.length){ e.preventDefault(); mete(van); } };
    marco.ondragover = e => { e.preventDefault(); e.stopPropagation(); };
    marco.ondrop = e => { e.preventDefault(); e.stopPropagation(); const van = [...((e.dataTransfer && e.dataTransfer.files) || [])]; if(van.length) mete(van); };
    marco.append(crea('h3', '', 'Corregir el correo'), hoja.caja, dice, pie);
    caja.append(marco);
    marco.showModal();
  }
  // Un codigo se explica largo y hay que recorrerlo: lo que hay que mirar bien va pegado a los botones, siempre a la vista.
  if(claro && claro.codigo && claro.ojo) partes.push(crea('p', 'pm-ojo', claro.ojo.join(' ')));
  if(avisos) partes.push(crea('p', 'pm-ojo', avisos.trim().replace(/\n+/g, '\n')));
  caja.append(...partes, ...(aparta ? [malo] : []), si, no, ...(cambia ? [cambia] : []), ...(aparta ? [aparta] : []));
  if(claro && ev.detalle && !claro.abre) caja.append(laOrden(ev.detalle, false, claro.codigo));      // debajo de los botones: abrirla no los esconde
  if(!alDecidir) cajas.set(ev.n, caja);
  if(vieja) manos.releva(vieja, caja, ev.hilo); else manos.cuelga(caja, ev.hilo);
}
// Pedir verla: si ya esta puesta, baja al final de la conversacion, que es lo que se tiene delante; si no, se pone.
function ensena(ev){
  const c = cajas.get(ev.n);
  if(c) manos.cuelga(c, ev.hilo); else pon(ev);
}
function quita(n){
  const c = cajas.get(n);
  if(c){ c.remove(); cajas.delete(n); }
  return !!c;
}

function aclara(o){
  if(dudas.has(o.id)) return;
  const caja = crea('div', 'permiso aclara'), todo = crea('div', 'pm-todo'), dice = crea('p', 'pm-ojo'), dudosa = o.estado === 'incierta';
  const falta = o.estado === 'revisar', ciega = falta || o.estado === 'ilegible';     // no consta que se hizo: solo puede mirarlo la persona
  const suyo = o.programa || 'AutoCAD', lugar = o.lugar || 'plano', el = o.el || 'el ' + lugar, ese = o.ese || 'ese ' + lugar, este = o.este || 'este ' + lugar;
  dice.hidden = true;
  const boleta = lugar === 'boleta', quien = suyo.replace(/^El /, 'el ');
  const carta = !!o.correo && !ciega;         // un correo: no se «hace», sale
  if(falta) todo.append(crea('h4', 'pm-que', 'Mira tus planos, tus modelos y tu Monday antes de que siga'), crea('p', 'pm-donde', 'AutoCAD, Revit, Monday y el correo · ' + o.cuando),
    crea('p', 'pm-para', o.porque === 'recuperado' ? 'Al recuperar una copia de seguridad se ha perdido parte de mi historial de cambios.'
      : 'El archivo donde apunto lo que cambio en tus planos y en Monday, y los correos que envío, se ha dañado. Lo he guardado aparte.'),
    ...(o.puntos.length ? [crea('p', 'pm-vuelta', 'Esto estaba a medias o sin aclarar:'), puntos(o.puntos)] : []),
    crea('p', 'pm-vuelta', (o.puntos.length ? 'Puede faltar alguno más. ' : 'Puede haber un cambio a medias que ya no recuerdo. ')
      + 'Mientras no los mires puedo leerlos, pero no cambio nada en ninguno ni envío correos.'));
  else if(carta) todo.append(crea('h4', 'pm-que', dudosa ? '¿Salió este correo?' : 'Este correo no llegó a salir'),
    crea('p', 'pm-donde', 'Correo · ' + o.cuando), crea('p', 'pm-para', '«' + o.dibujo + '»'), puntos([o.que, ...o.puntos]),
    crea('p', 'pm-vuelta', dudosa ? 'Se cortó la conexión mientras lo enviaba y no sé si salió. No lo repito. A esas personas y con ese asunto no envío otro hasta saberlo; los demás correos siguen igual.'
      : 'Lo aprobaste, pero LIV se cerró antes de enviarlo. Si aún hace falta, pídemelo otra vez.'),
    ...(dudosa ? [crea('p', 'pm-vuelta', 'Lo más seguro es preguntarle a quien lo recibe. Si te contesta, lo veré yo sola en tu bandeja.')] : []));
  else todo.append(crea('h4', 'pm-que', dudosa ? '¿Cómo quedó este cambio?' : ciega ? 'Mira ' + este + ' antes de que siga' : 'Esto no llegó a hacerse'),
    crea('p', 'pm-donde', suyo + ' · ' + o.dibujo + ' · ' + o.cuando), crea('p', 'pm-para', o.que), ...(o.puntos.length ? [puntos(o.puntos)] : []),
    crea('p', 'pm-vuelta', dudosa ? (o.error ? suyo + ' dio un error, pero ' + (suyo === 'AutoCAD' ? 'el dibujo ha cambiado: no sé si por esto.' : 'no sé si llegó a hacer algo.')
        : o.dijo_si ? suyo + ' dijo que estaba hecho, pero al leer ' + el + ' no lo veo así.' : 'Se cortó mientras lo hacía y no sé si ' + quien + ' lo terminó.') + ' No lo repito ni toco ' + ese + ' hasta aclararlo.' + (boleta ? ' En «SII» te enseño las que se parecen y dices cuál es.' : '') + (o.riesgo ? ' ' + o.riesgo : '')
      : ciega ? 'Este cambio está dañado en mi historial: no sé si se hizo. No toco ' + ese + ' hasta que lo mires.'
      : 'Lo aprobaste, pero LIV se cerró antes de mandárselo a ' + quien + ': no se ha tocado nada en ' + el + '.' + (o.suelta ? ' Si aún hace falta, pídemelo otra vez.' : '')));
  if(o.copia) todo.append(crea('p', 'pm-vuelta', 'El plano de antes está en ' + o.donde + ': «' + o.copia + '».'));
  todo.append(dice);
  const cierra = () => { caja.remove(); dudas.delete(o.id); manos.miraHilos(); };
  const di = async como => {
    for(const b of botones) b.disabled = true;
    try{ const r = await manos.aclara({id:o.id, como}); cierra(); manos.dice(r.dice); }
    catch(e){
      if(e.codigo === 'PLANO_NADA_QUE_ACLARAR'){ cierra(); return; }
      dice.hidden = false; dice.textContent = manos.sinCodigo(e);
      todo.scrollTop = todo.scrollHeight;      // lo que contesta va al final: que no quede fuera
    }
    for(const b of botones) b.disabled = false;
  };
  const botones = ciega ? [boton(falta ? 'Ya los he mirado' : 'Ya lo he mirado', () => di('revisado'))] : dudosa
    ? [boton('Que lo mire LIV', () => di('mira')), boton(carta ? 'Sí salió' : 'Sí se hizo', () => di('se_hizo')), boton(carta ? 'No salió' : 'No se hizo', () => di('no_se_hizo')),
      ...(carta || boleta ? [] : [boton('Ya lo he arreglado', () => di('arreglado'))])]
    : o.suelta ? [boton('Entendido', () => di('cancela'))]
    : [boton('Enséñamelo otra vez', async () => { cierra(); await manos.otraVez({id:o.id}); }), boton('Ya no hace falta', () => di('cancela'))];
  caja.append(todo, ...botones);
  if(dudosa){                                  // puede tardar en saberse: que no tape el panel mientras tanto
    const luego = boton('Luego', () => { caja.luego = true; escena(''); manos.miraHilos(); manos.dice('Te espera en «Trabajar». ' + (carta ? 'Hasta aclararlo no lo repito.' : 'Hasta aclararlo no toco ' + ese + '.')); });
    luego.className = 'pm-luego';
    luego.title = 'Quitarla de aquí y verla en «Trabajar»';
    caja.append(luego);
  }
  dudas.set(o.id, caja);
  manos.cuelga(caja);
}
// Las que se han dejado para luego solo se ven en «Trabajar».
function escena(cual){
  for(const c of dudas.values()) if(c.luego) c.className = cual === 'charla' ? 'permiso aclara' : 'permiso-luego';
}
return Object.freeze({conecta, pon, ensena, quita, aclara, escena, vista:n => vistas.has(n)});
})();
