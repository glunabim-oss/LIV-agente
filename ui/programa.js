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

async function pinta(manos){
  const caja = crea('div', 'pr-caja');
  let d = null, dice = '', espera = '', seguro = '';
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
      if(que === 'copia') dice = 'Copia guardada.';
    }catch(e){ espera = ''; dice = llano(e); }
    dibuja();
  }
  function dibuja(){
    if(!d){ caja.replaceChildren(crea('p', 'callado', dice || 'Mirando…')); return; }
    const p = d.programa, c = d.copia, version = crea('section'), copia = crea('section');
    version.append(crea('h3', '', 'LIV ' + p.version));
    if(p.nueva){
      const nueva = crea('div', 'pr-nueva');
      nueva.append(crea('b', '', 'Hay una versión nueva: ' + p.nueva.version), crea('p', '', p.nueva.titulo),
        crea('p', 'callado', 'Se cierra, se cambia y se vuelve a abrir sola: uno o dos minutos. Tus datos no se tocan, y si no arranca vuelve a esta.'),
        uno('Instalar y reiniciar', () => haz('instala', 'Bajando y revisando la versión nueva…'), true));
      version.append(nueva);
    }else version.append(crea('p', 'callado', !p.se_puede ? 'Esta LIV no se abrió con INICIAR_LIV.cmd: no puede actualizarse sola.'
      : p.mal || (p.mirado ? 'Tienes la última. Lo he mirado ' + cuando(p.mirado) + '.' : 'Todavía no he mirado si hay otra.')));
    const suyos = crea('div', 'pr-botones');
    if(p.se_puede) suyos.append(uno('Mirar ahora', () => haz('mira', 'Mirando si hay una versión nueva…')));
    if(p.anterior) suyos.append(dos('vuelve', 'Volver a la ' + p.anterior, 'Pulsa otra vez: vuelvo a la ' + p.anterior + ' y me reinicio', () => haz('vuelve', 'Volviendo a la anterior…')));
    version.append(suyos);

    copia.append(crea('h3', '', 'Copia de seguridad'),
      crea('p', c.mal ? 'pr-mal' : '', c.mal || (c.ultima ? 'La última, ' + cuando(c.ultima) + '. Hago una cada día.' : 'Todavía no hay ninguna. Hago una cada día.')),
      crea('p', 'callado', c.en_nube ? 'Se guarda en tu OneDrive: si falla este disco, sigue ahí.'
        : 'Se guarda en este mismo disco. Para que te sirva si se estropea, copia esa carpeta a otro sitio de vez en cuando.'),
      crea('p', 'callado', 'Lleva tu agenda, tareas, contactos, proyectos, actas, lo hablado y los ajustes. No lleva tus claves ni el audio de las reuniones.'));
    const sus = crea('div', 'pr-botones');
    sus.append(uno('Copiar ahora', () => haz('copia', 'Guardando la copia…')), uno('Abrir la carpeta', () => haz('carpeta', 'Abriendo…')));
    copia.append(sus);
    if(c.copias.length){
      const fila = crea('div', 'pr-recupera'), lista = crea('select');
      lista.ariaLabel = 'Qué copia recuperar';
      for(const x of c.copias){ const o = crea('option', '', x.nombre.replace(/\.zip$/, '').replace(/^LIV /, '') + ' · ' + cuando(x.cuando)); o.value = x.nombre; lista.append(o); }
      if(elegida && c.copias.some(x => x.nombre === elegida)) lista.value = elegida;
      lista.onchange = () => { elegida = lista.value; seguro = ''; dibuja(); };
      elegida = lista.value || c.copias[0].nombre;
      fila.append(lista, dos('recupera', 'Recuperar esta', 'Pulsa otra vez: cambio lo de ahora por esa copia', () => haz('recupera', 'Preparando la copia…', {nombre:elegida})));
      copia.append(fila);
    }
    const abajo = crea('p', 'pr-dice', espera || dice);
    abajo.setAttribute('role', 'status');
    caja.replaceChildren(version, copia, abajo);
  }
  let elegida = '';
  dibuja();
  manos.pon(caja);
  try{ d = await manos.pide({}); }catch(e){ dice = llano(e); }
  dibuja();
}
return Object.freeze({pinta});
})();
