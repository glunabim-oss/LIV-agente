'use strict';
/* La version de LIV y su copia de seguridad, en Ajustes. No habla con el servidor: el puente le presta las manos.
     LivPrograma.pinta(manos)   la caja, ya puesta; manos = {pide(datos), pon(caja), reinicia(texto)}
   Lo que cambia los datos de la persona (recuperar una copia, volver atras) pide dos clics. */
const LivPrograma = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto) e.textContent = texto; return e; };
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
function cuando(s){
  const d = new Date(s*1000), hoy = new Date(), hora = d.getHours() + ':' + String(d.getMinutes()).padStart(2, '0');
  const dias = Math.round((new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate()))/86400000);
  return (dias === 0 ? 'hoy' : dias === 1 ? 'ayer' : 'el ' + d.getDate() + ' ' + MESES[d.getMonth()]) + ' a las ' + hora;
}
const llano = e => String((e && e.message) || 'No se ha podido hacer.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');

// Lo que hay que saber de lo que se rehace solo.
const VUELVE = {CORREO:'Pon otra vez tu cuenta en «Correo».', CONEXIONES:'Conecta otra vez tus programas en «Conexiones».', BIMCOLLAB:'Conéctalo otra vez en «Conexiones».',
  AJUSTES:'Tus ajustes han vuelto a los de fábrica, también el tope de gasto: repásalos.', GASTO:'Lo gastado este mes vuelve a contar desde cero, también para el tope.'};

async function pinta(manos){
  const caja = crea('div', 'pr-caja');
  let ronda = 0, d = null, dice = '', espera = '', seguro = '', acepta = false;      // acepta: volver aunque quede algo sin aclarar
  const dos = (cual, texto, pregunta, hace) => {        // un boton que se pulsa dos veces
    const b = crea('button', seguro === cual ? 'seguro' : '', seguro === cual ? pregunta : texto);
    b.type = 'button';
    b.onclick = () => { if(seguro !== cual){ seguro = cual; dibuja(); return; } seguro = ''; return hace(); };
    return b;
  };
  const uno = (texto, hace, lleno) => { const b = crea('button', lleno ? 'lleno' : '', texto); b.type = 'button'; b.disabled = !!espera; b.onclick = hace; return b; };
  async function haz(que, texto, mas){
    if(espera) return;
    espera = texto; dice = ''; dibuja();
    try{
      d = await manos.pide({que, ...mas});
      espera = '';
      if(d.reinicia){ manos.reinicia(); return; }
      dice = {copia:'Copia guardada.', dano_copia:'Recuperado.', dano_cero:mas && 'Hecho. El original se queda guardado.'}[que] || '';
    }catch(e){ espera = ''; dice = llano(e); acepta = que === 'vuelve' && e.codigo === 'ACTUALIZA_SIN_ACLARAR'; }
    dibuja();
  }
  function dibuja(){
    if(!d){ caja.replaceChildren(crea('p', 'callado', dice || 'Mirando…')); return; }
    const p = d.programa, c = d.copia, version = crea('section'), copia = crea('section');
    version.append(crea('h3', '', 'LIV ' + p.version + (p.beta ? ' beta' : '')));
    if(p.nueva){
      const nueva = crea('div', 'pr-nueva');
      nueva.append(crea('b', '', 'Hay una versión nueva: ' + p.nueva.version), crea('p', '', p.nueva.titulo),
        crea('p', 'callado', (p.solo ? 'El servidor la pone y vuelve solo en uno o dos minutos. Después te pide el PIN.' : 'Se cierra, se cambia y se vuelve a abrir sola: uno o dos minutos.') + ' Tus datos no se tocan, y si no arranca vuelve a esta.'),
        p.espera ? crea('p', '', 'Ya está preparada. ' + ((p.por || []).length ? 'Me reinicio en cuanto acabe: ' + p.por.join('; ') + '.' : 'Me reinicio enseguida.')) : uno('Instalar y reiniciar', () => haz('instala', 'Bajando y revisando la versión nueva…'), true));
      version.append(nueva);
    }else version.append(crea('p', 'callado', p.mal ? p.mal : p.solo ? (p.mirado ? 'Tienes la última. Lo he mirado ' + cuando(p.mirado) + '. ' : '') + 'Si sale otra, aquí aparece «Actualizar». Si nadie usa LIV, el servidor la pone solo.' : !p.se_puede ? 'Esta LIV no se abrió con su icono ni con INICIAR_LIV.cmd: no puede actualizarse sola.'
      : p.mal || (p.mirado ? 'Tienes la última. Lo he mirado ' + cuando(p.mirado) + '.' : 'Todavía no he mirado si hay otra.')));
    const suyos = crea('div', 'pr-botones');
    if(p.se_puede || p.solo) suyos.append(uno('Mirar ahora', () => haz('mira', 'Mirando si hay una versión nueva…')));
    if(p.anterior && !p.solo) suyos.append(dos('vuelve', 'Volver a la ' + p.anterior, 'Pulsa otra vez: vuelvo a la ' + p.anterior + ' y me reinicio', () => haz('vuelve', 'Volviendo a la anterior…')));
    version.append(suyos);

    copia.append(crea('h3', '', 'Copia de seguridad'),
      crea('p', c.mal ? 'pr-mal' : '', c.mal || (c.ultima ? 'La última, ' + cuando(c.ultima) + '. Hago una cada día.' : 'Todavía no hay ninguna. Hago una cada día.')),
      crea('p', 'callado', c.en_nube ? 'Se guarda en tu OneDrive: si falla este disco, sigue ahí.'
        : 'Se guarda en este mismo disco. Para que te sirva si se estropea, copia esa carpeta a otro sitio de vez en cuando.'),
      crea('p', 'callado', 'Lleva tu agenda, tareas, contactos, proyectos, actas, lo hablado y los ajustes. No lleva tus claves ni el audio de las reuniones.'));
    const sus = crea('div', 'pr-botones');
    sus.append(uno('Copiar ahora', () => haz('copia', 'Guardando la copia…')), ...(p.solo ? [] : [uno('Abrir la carpeta', () => haz('carpeta', 'Abriendo…'))]));
    copia.append(sus);
    if(c.copias.length && !p.solo){
      const fila = crea('div', 'pr-recupera'), lista = crea('select');
      lista.ariaLabel = 'Qué copia recuperar';
      for(const x of c.copias){ const o = crea('option', '', x.nombre.replace(/\.zip$/, '').replace(/^LIV /, '') + ' · ' + cuando(x.cuando)); o.value = x.nombre; lista.append(o); }
      if(elegida && c.copias.some(x => x.nombre === elegida)) lista.value = elegida;
      lista.onchange = () => { elegida = lista.value; seguro = ''; dibuja(); };
      elegida = lista.value || c.copias[0].nombre;
      fila.append(lista, dos('recupera', 'Recuperar esta', 'Pulsa otra vez: cambio lo de ahora por esa copia', () => haz('recupera', 'Preparando la copia…', {nombre:elegida})));
      copia.append(fila);
    }
    const fallos = crea('section'), a = d.averias || {};
    if(a.cuantas){
      const van = crea('div', 'pr-botones');
      van.append(uno('Abrir el informe', () => haz('averias', 'Preparando el informe…')));
      fallos.append(crea('h3', '', 'Averías'), crea('p', '', (a.cuantas === 1 ? 'Hay una apuntada, del ' : 'Hay ' + a.cuantas + ' apuntadas. La última, del ') + a.ultima.slice(8, 10) + '/' + a.ultima.slice(5, 7) + ' a las ' + a.ultima.slice(11, 16) + '.'),
        crea('p', 'callado', 'Son fallos de LIV, no tuyos. El informe dice por dónde iba el programa, para poder arreglarlo. No lleva tus claves ni lo que hablas, y no se manda a nadie: lo mandas tú si quieres.'), van);
    }
    const rotos = crea('section');
    if((c.danados || []).length){
      rotos.append(crea('h3', '', 'Datos dañados'));
      for(const r of c.danados){
        const uno_ = crea('div', 'pr-dano'), hace = crea('div', 'pr-botones');
        uno_.append(crea('b', '', 'El archivo con ' + r.que + ' está dañado'), crea('p', 'callado', r.espera
          ? 'No escribo en él hasta que elijas. El original está guardado.' : 'Lo he apartado y sigo sin él. ' + (VUELVE[r.nombre] || 'Se vuelve a llenar solo.')));
        // Lo que estaba a medias no se recupera de una copia: seria hacer otra vez algo de otro dia. Se mira, y se sigue.
        if(r.medias) uno_.append(crea('p', 'callado', r.medias.length ? 'Estaba haciendo esto y puede haber quedado a medias. Míralo y, si falta algo, vuelve a pedírmelo:'
          : 'Ya no se lee qué era. Mira la última reunión o el último proyecto que cambiaste, y sus tareas.'), ...r.medias.map(x => crea('p', '', x)),
          crea('p', 'callado', 'Hasta entonces puedo leer tus reuniones y proyectos, pero no cambiarlos.'));
        if(r.copia) hace.append(dos('r' + r.nombre, 'Recuperar la copia de ' + cuando(r.copia).replace(/^el /, ''), 'Pulsa otra vez: lo que cambiaste después no estará',
          () => haz('dano_copia', 'Recuperando…', {nombre:r.nombre})));
        else if(r.espera && !r.medias) uno_.append(crea('p', 'callado', 'No tengo ninguna copia buena de esto.'));
        hace.append(r.medias ? dos('c' + r.nombre, 'Ya lo he mirado', 'Pulsa otra vez: sigo, y el original se queda guardado', () => haz('dano_cero', 'Siguiendo…', {nombre:r.nombre})) : r.espera ? dos('c' + r.nombre, 'Empezar de cero', 'Pulsa otra vez: empiezo vacío y el original se queda guardado', () => haz('dano_cero', 'Empezando de cero…', {nombre:r.nombre}))
          : uno('Seguir así', () => haz('dano_cero', '', {nombre:r.nombre})));
        uno_.append(hace); rotos.append(uno_);
      }
      const abre = crea('div', 'pr-botones'); abre.append(uno('Abrir la carpeta de los originales', () => haz('dano_carpeta', 'Abriendo…'))); rotos.append(abre);
    }
    const abajo = crea('p', 'pr-dice', espera || dice);
    abajo.setAttribute('role', 'status');
    if(acepta) abajo.append(uno('Volver igualmente', () => { acepta = false; return haz('vuelve', 'Volviendo a la anterior…', {acepta:true}); }));
    caja.replaceChildren(...((c.danados || []).length ? [rotos] : []), version, copia, ...(a.cuantas ? [fallos] : []), abajo);
    // Mientras espera se vuelve a preguntar, para que lo que dice que falta sea lo de ahora.
    clearTimeout(ronda);
    if(p.espera) ronda = setTimeout(async () => {
      if(!caja.isConnected) return;
      if(!espera && !seguro) try{ d = await manos.pide({}); }catch(e){}      // si no contesta, es que ya se reinicia
      dibuja();
    }, 5000);
  }
  let elegida = '';
  dibuja();
  manos.pon(caja);
  try{ d = await manos.pide({}); }catch(e){ dice = llano(e); }
  dibuja();
}
return Object.freeze({pinta});
})();
