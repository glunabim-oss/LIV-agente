'use strict';
/* Lo que LIV puede gastar: la hoja de Ajustes con los topes.
     LivGasto.ajustes(manos)        manos = {pide(datos), pon(caja)} */
const LivGasto = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto) e.textContent = texto; return e; };
const boton = (clase, texto, hace) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = hace; return b; };
const llano = e => String((e && e.message) || 'No se ha podido hacer.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const dolares = n => Number(n).toFixed(2).replace('.', ',') + ' $';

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
return {ajustes};
})();
