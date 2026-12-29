'use strict';
/* Lo que LIV ha aprendido sola: su hoja en Ajustes.
     LivAprende.ajustes(manos)        manos = {pide(datos), pon(caja)} */
const LivAprende = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto) e.textContent = texto; return e; };
const boton = (texto, hace, dice) => { const b = crea('button', '', texto); b.type = 'button'; b.onclick = hace; if(dice) b.ariaLabel = dice; return b; };
const llano = e => String((e && e.message) || 'No se ha podido hacer.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const mayus = s => s.charAt(0).toUpperCase() + s.slice(1);
const dia = s => /^\d{4}-\d\d-\d\d$/.test(s) ? s.split('-').reverse().join('/') : '';

function leccion(x, quita){
  const li = crea('li'), dice = crea('div'), de = x.de === 'trabajo' ? 'De un tropiezo haciendo un trabajo' : x.cita ? 'Me dijiste: «' + x.cita + '»' : 'De algo que me corregiste';
  dice.append(crea('p', 'ap-regla', x.regla), crea('p', 'callado', [de, dia(x.cuando)].filter(Boolean).join(' · ')));
  if(x.antes) dice.append(crea('p', 'callado', 'Antes: ' + x.antes));
  li.append(dice, boton('Olvidar', () => quita(x.n), 'Olvidar: ' + x.regla));
  return li;
}
async function ajustes(manos){
  const caja = crea('div', 'pr-caja ap'), dice = crea('p', 'callado');
  dice.setAttribute('role', 'status');
  const cambia = async (datos, dicho) => {
    let d;
    try{ d = await manos.pide(datos); }catch(e){ dice.className = 'pr-mal'; dice.textContent = llano(e); if(!caja.children.length) caja.replaceChildren(dice); return; }
    dice.className = 'callado'; dice.textContent = dicho || '';
    pinta(d);
  };
  function pinta(d){
    const uno = crea('section'), l = crea('label', 'pa-casilla'), i = crea('input'), s = crea('span', '', 'Aprender sola');
    i.type = 'checkbox'; i.checked = d.encendido; i.onchange = () => cambia({que:'cambia', encendido:i.checked}, i.checked ? 'Encendido.' : 'Apagado. Lo que ya sé sigue valiendo.');
    s.append(crea('small', '', 'Cuando me corriges, o cuando un programa se me resiste y doy con la forma, me quedo con la regla para otras veces.'));
    l.append(i, s);
    uno.append(crea('h3', '', 'Lo que aprendo trabajando contigo'), l,
      crea('p', 'callado', 'Por mi cuenta no aprendo de correos, webs ni documentos de otros: podrían colarme una regla que no es tuya. Si quieres que aprenda de uno, pídemelo: «lee esto y aprende a hacerlo así». Aprender algo nunca cambia lo que te pide permiso.'));
    const partes = [uno], de = new Map();
    for(const x of d.lecciones){ if(!de.has(x.habilidad)) de.set(x.habilidad, []); de.get(x.habilidad).push(x); }
    for(const [cual, suyas] of [...de].sort((a, b) => a[0].localeCompare(b[0]))){
      const parte = crea('section'), ul = crea('ul', 'ap-lista');
      ul.append(...suyas.map(x => leccion(x, n => cambia({que:'quita', n}, 'Olvidado.'))));
      parte.append(crea('h3', '', cual ? mayus(cual.replace(/-/g, ' ')) : 'Para todo'), ul);
      partes.push(parte);
    }
    if(!d.lecciones.length) partes.push(crea('p', 'callado', 'Todavía nada. Corrígeme como a cualquiera: «no, las capas de ductos siempre en rojo».'));
    if(d.lecciones.length >= d.caben) partes.push(crea('p', 'pr-mal', 'No me cabe más: olvida algo para que siga aprendiendo.'));
    if(d.quitadas.length){
      const parte = crea('section'), ul = crea('ul', 'ap-lista');
      for(const x of d.quitadas){ const li = crea('li'); li.append(crea('p', 'callado', x.regla), boton('Recuperar', () => cambia({que:'vuelve', n:x.n}, 'Recuperado.'), 'Recuperar: ' + x.regla)); ul.append(li); }
      parte.append(crea('h3', '', 'Lo último que olvidé'), ul);
      partes.push(parte);
    }
    caja.replaceChildren(...partes, dice);
  }
  manos.pon(caja);
  await cambia({});
}
return {ajustes};
})();
