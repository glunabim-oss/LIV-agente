'use strict';
/* Lo que LIV hace aparte y lo que puede gastar:
     LivGasto.dibujo(e, manos)      la tarjeta de un modelado que ha acabado: el dibujo, lo que dice quien lo reviso y ponerlo en SketchUp
     LivGasto.ajustes(manos)        la hoja de Ajustes con los topes
   manos = {foto(n), pon(n), quita(), cambia(texto)} y {pide(datos), pon(caja)}. Lo escrito por otros, siempre como texto. */
const LivGasto = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto) e.textContent = texto; return e; };
const boton = (clase, texto, hace) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = hace; return b; };
const llano = e => String((e && e.message) || 'No se ha podido hacer.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const dolares = n => Number(n).toFixed(2).replace('.', ',') + ' $';

function dibujo(e, manos){
  const b = e.boceto, t = crea('section', 'pa pa-boceto'), foto = crea('img'), dice = crea('p', 'callado');
  t.ariaLabel = 'Un modelo listo para ver';
  dice.setAttribute('role', 'status');
  foto.alt = 'Dibujo de ' + b.nombre;
  manos.foto(e.n).then(u => { foto.src = u; }, () => { foto.remove(); });
  t.append(crea('p', 'pa-dia', 'Modelado aparte' + (e.usd >= .005 ? ' · Claude: ' + dolares(e.usd) : '')), crea('h3', '', b.nombre), crea('p', 'callado', b.medidas.replace(/\./g, ',') + ' mm (ancho, fondo y alto)'), foto);
  const como = crea('p', b.vale ? 'pr-bien' : 'pr-mal', b.vale ? 'Revisado: se parece a las fotos y las medidas cuadran.'
    : !b.revisado ? 'Sin revisar: compáralo tú con las fotos antes de ponerlo.' : 'Quien lo revisa aún le ve pegas:');
  t.append(como);
  if(b.revisado && !b.vale){ const ul = crea('ul', 'pa-pegas'); ul.append(...b.pegas.map(x => crea('li', '', x))); t.append(ul); }
  const pie = crea('div', 'pa-abajo'), pone = boton('lleno', b.sustituye ? 'Cambiarlo en SketchUp' : 'Ponerlo en SketchUp', async () => {
    pone.disabled = true; dice.className = 'callado'; dice.textContent = 'Poniéndolo… Si SketchUp está cerrado, lo abro yo: puede tardar un minuto.';
    let d;
    try{ d = await manos.pon(e.n) || {}; }catch(x){ pone.disabled = false; dice.className = 'pr-mal'; dice.textContent = llano(x); return; }
    dice.textContent = d.nuevo ? 'Puesto en un modelo nuevo, «' + d.modelo + '», que tienes abierto en SketchUp. Guárdalo con Ctrl+S.'
      : 'Puesto en ' + (d.modelo ? '«' + d.modelo + '»' : 'tu modelo') + '. Con Ctrl+Z, en SketchUp, se deshace.';
    if(d.abiertas)dice.textContent += ' Está entero, pero SketchUp no ha cerrado como sólido: ' + d.abiertas + '. Se ve bien; solo no sirve para medir su volumen.';
    pie.replaceChildren(boton('', 'Cerrar', manos.quita));
  });
  pie.append(pone, boton('', 'Cambiarle algo', () => manos.cambia('Al modelo de «' + b.nombre + '» (boceto ' + b.boceto + ') cámbiale ')), boton('', 'Cerrar', manos.quita));
  t.append(dice, pie);
  return t;
}

async function ajustes(manos){
  const caja = crea('div', 'pr-caja'), dice = crea('p', 'callado');
  dice.setAttribute('role', 'status');
  const cambia = async (datos, dicho) => {
    let d;
    try{ d = await manos.pide(datos); }catch(e){ dice.className = 'pr-mal'; dice.textContent = llano(e); return; }
    dice.className = 'callado'; dice.textContent = dicho || '';
    pinta(d);
  };
  const casilla = (texto, clave, valor, nota) => {
    const l = crea('label', 'pa-hora-de', texto), i = crea('input');
    i.type = 'text'; i.inputMode = 'decimal'; i.size = 7; i.autocomplete = 'off';
    i.value = valor == null ? '' : String(valor).replace('.', ','); i.placeholder = 'sin tope';
    i.onchange = () => cambia({[clave]:i.value.trim()}, 'Guardado.');
    l.append(i, crea('span', '', '$'));
    return [l, crea('p', 'callado', nota)];
  };
  function pinta(d){
    const mes = crea('section'), otros = crea('section');
    mes.append(crea('h3', '', 'Este mes, en Claude'), crea('p', '', d.mes ? dolares(d.gastado) + ' de ' + dolares(d.mes) : dolares(d.gastado)));
    if(d.mes){
      const m = crea('meter', 'pa-medidor'); m.min = 0; m.max = d.mes; m.value = Math.min(d.gastado, d.mes); m.high = d.mes*.8; m.optimum = 0;
      m.ariaLabel = 'Gastado este mes';
      mes.append(m);
    }
    mes.append(...casilla('Como mucho, al mes', 'tope_mes', d.mes, 'Te aviso al llegar al 80 %. Con el tope alcanzado dejo de usar Claude hasta que lo subas o empiece otro mes. Vacío, sin tope.'));
    otros.append(crea('h3', '', 'En cada trabajo que hago aparte'),
      ...casilla('Modelar un equipo', 'tope_modelo', d.modelo, 'Entre quien lo dibuja y quien lo revisa. Si se acaba antes, te enseño lo que haya.'),
      ...casilla('Otros encargos', 'tope_encargo', d.encargo, 'Investigar algo, resumir archivos, redactar un documento.'));
    caja.replaceChildren(mes, otros, dice);
  }
  manos.pon(caja);
  await cambia({});
}
return {dibujo, ajustes};
})();
