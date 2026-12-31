'use strict';
/* Un correo por aprobar, para cambiarlo en su propia tarjeta sin pedirselo a LIV: a quien va, el asunto, el texto, el sitio de cada
   imagen y lo que lleva adjunto. Aqui no se envia ni se decide nada.
     LivCorrige.hoja(ev, manos)  {caja, dato}: lo que se ensena, y lo cambiado tal como se lo dice al servidor. Las imagenes van
                                 por su numero y los adjuntos por su sitio: nunca por una ruta
     hoja.recibe(archivos)       imagenes nuevas, donde estaba el cursor. Mientras suben, hoja.subiendo() */
const LivCorrige = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto) e.textContent = texto; return e; };
const boton = (texto, dice, hace) => { const b = crea('button', '', texto); b.type = 'button'; b.title = dice; b.setAttribute('aria-label', dice); b.onclick = hace; return b; };
const junta = (a, medio, b) => a && b ? a + medio + b : a || b;

// Las partes van siempre asi: texto, imagen, texto, imagen, texto. Un paso es un renglon: la imagen cambia de sitio con el.
function sube(partes, i){
  const m = /^([^]*?)(\n*)([^\n]+)$/.exec(partes[i - 1].trimEnd());
  if(m){ partes[i - 1] = m[1]; partes[i + 1] = junta(m[3], m[2].length > 1 ? '\n\n' : '\n', partes[i + 1].trimStart()); return i; }
  if(i < 2) return i;
  [partes[i - 2], partes[i]] = [partes[i], partes[i - 2]];
  return i - 2;
}
function baja(partes, i){
  const m = /^([^\n]+)(\n*)([^]*)$/.exec(partes[i + 1].trimStart());
  if(m){ partes[i + 1] = m[3]; partes[i - 1] = junta(partes[i - 1].trimEnd(), m[2].length > 1 ? '\n\n' : '\n', m[1]); return i; }
  if(i + 2 >= partes.length) return i;
  [partes[i + 2], partes[i]] = [partes[i], partes[i + 2]];
  return i + 2;
}
// Una imagen nueva detras del renglon donde esta el cursor (`en`); con -1, delante de todo ese texto.
function pon(partes, i, en, nueva){
  const t = partes[i], fin = en < 0 ? 0 : t.indexOf('\n', en) < 0 ? t.length : t.indexOf('\n', en);
  partes.splice(i, 1, t.slice(0, fin).trimEnd(), nueva, t.slice(fin).trimStart());
  return i + 2;
}
const deFoto = a => /^image\//.test((a && a.type) || '') && !/svg/.test(a.type);
const quita = (partes, i) => partes.splice(i - 1, 3, junta(partes[i - 1].trimEnd(), '\n\n', partes[i + 1].trimStart()));

function hoja(ev, manos){
  const c = ev.carta, caja = crea('div', 'pm-campos'), cuerpo = crea('div', 'pm-partes'), lleva = crea('div', 'pm-lleva'), campos = {};
  const partes = [''], vistas = new Map();
  for(const t of c.trozos){
    if(typeof t === 'string') partes[partes.length - 1] = junta(partes[partes.length - 1], '\n\n', t);
    else partes.push({foto:t, pie:ev.fotos[t - 1].pie}, '');
  }
  for(const [cual, dice] of [['para', 'Para'], ['cc', 'Con copia'], ['asunto', 'Asunto']]){
    const fila = crea('label', 'pm-campo'), x = campos[cual] = crea('input');
    x.type = 'text'; x.value = c[cual]; x.autocomplete = 'off'; x.spellcheck = cual === 'asunto';
    fila.append(crea('span', '', dice), x);
    caja.append(fila);
  }
  // Con varias cuentas se puede cambiar desde cual sale. Una respuesta no: sale desde la que recibio el correo.
  if((c.cuentas || []).length > 1){
    const fila = crea('label', 'pm-campo'), x = campos.cuenta = crea('select');
    x.append(...c.cuentas.map(d => { const o = crea('option', '', d); o.value = d; return o; }));
    x.value = c.cuenta;
    fila.append(crea('span', '', 'Desde'), x);
    caja.prepend(fila);
  }
  // La imagen se pide una vez, y se queda aunque cambie de sitio.
  const dibujo = n => {
    if(!vistas.has(n)){
      const img = crea('img');
      img.alt = '';
      vistas.set(n, img);
      manos.metida(ev.fotos[n - 1].k).then(url => { img.onload = () => manos.suelta(url); img.src = url; }, () => { img.hidden = true; });
    }
    return vistas.get(n);
  };
  let cursor = null;                                   // el ultimo texto donde se ha escrito
  function pinta(sigue){
    cursor = null;
    cuerpo.replaceChildren(...partes.map((p, i) => {
      if(typeof p === 'string'){
        const t = crea('textarea', 'pm-texto');
        t.value = p; t.setAttribute('aria-label', 'Texto del correo'); t.spellcheck = true;
        const ajusta = () => { t.rows = Math.max(1, t.value.split('\n').reduce((n, l) => n + 1 + Math.floor(l.length / 90), 0)); };
        t.oninput = () => { partes[i] = t.value; ajusta(); };
        t.onfocus = () => { cursor = {i, t}; };
        ajusta();
        return t;
      }
      const fila = crea('div', 'pm-fila'), pie = crea('input'), manda = crea('div', 'pm-manda');
      pie.type = 'text'; pie.value = p.pie; pie.placeholder = 'Pie de la imagen'; pie.setAttribute('aria-label', 'Pie de la imagen'); pie.maxLength = 200;
      pie.oninput = () => { p.pie = pie.value; };
      const mueve = hace => () => { hace(partes, i); pinta(p); };
      const arriba = boton('Subir', 'Subir la imagen un renglón', mueve(sube)), abajo = boton('Bajar', 'Bajar la imagen un renglón', mueve(baja));
      arriba.disabled = i < 2 && !partes[i - 1].trim();
      abajo.disabled = i + 2 >= partes.length && !partes[i + 1].trim();
      manda.append(arriba, abajo, boton('Quitar', 'Quitar la imagen del correo', () => { quita(partes, i); pinta(); }));
      fila.append(p.img || dibujo(p.foto), pie, manda);
      if(sigue === p) queda = fila;
      return fila;
    }));
    if(queda && queda.scrollIntoView) queda.scrollIntoView({block:'nearest'});
    queda = null;
  }
  let queda = null;
  const adjuntos = c.adjuntos.map((nombre, i) => ({nombre, i}));
  function pintaLleva(){
    lleva.hidden = !adjuntos.length;
    lleva.replaceChildren(...adjuntos.map(a => {
      const una = crea('span', 'lleva-uno');
      una.append(crea('span', '', a.nombre), boton('×', 'Quitar «' + a.nombre + '»', () => { adjuntos.splice(adjuntos.indexOf(a), 1); pintaLleva(); }));
      return una;
    }));
  }
  let suben = 0;
  async function recibe(archivos){
    const van = [...(archivos || [])].filter(deFoto);
    let i = cursor ? cursor.i : partes.length - 1, en = !cursor ? Infinity : cursor.t ? cursor.t.selectionEnd : -1, mal = null;
    suben += van.length;
    for(const a of van){                                 // de una en una: quedan en el orden en que se han puesto
      try{
        const r = await manos.nueva(a), img = crea('img'), p = {nueva:r.k, pie:'', img};
        img.alt = ''; img.onload = () => manos.suelta(r.url); img.src = r.url;
        i = pon(partes, Math.min(i, partes.length - 1), en, p); en = -1;
        pinta(p);
        cursor = {i};                                    // la siguiente, detras de esta
      }catch(e){ mal = e; }
      finally{ suben--; }
    }
    if(mal) throw mal;
    return van.length;
  }
  pinta(); pintaLleva();
  // La firma no se corrige aqui, pero se ve: es la de la cuenta desde la que sale.
  const firma = crea('div'), laFirma = () => manos.firma(firma, campos.cuenta ? campos.cuenta.value : c.cuenta || '');
  if(campos.cuenta) campos.cuenta.onchange = laFirma;
  laFirma();
  caja.append(cuerpo, firma, lleva);
  return {caja, recibe, subiendo:() => suben > 0, dato:() => ({para:campos.para.value, cc:campos.cc.value, asunto:campos.asunto.value, ...(campos.cuenta ? {cuenta:campos.cuenta.value} : {}),
    trozos:partes.map(p => typeof p === 'string' ? p : p.nueva ? {nueva:p.nueva, pie:p.pie} : {foto:p.foto, pie:p.pie}), adjuntos:adjuntos.map(a => a.i)})};
}
return Object.freeze({hoja, sube, baja, quita, pon});
})();
