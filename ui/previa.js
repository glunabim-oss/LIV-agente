'use strict';
/* Como quedaria un documento antes de aprobar el cambio: la pagina que cambia, y a un clic, la de ahora.
     LivPrevia.pieza(id, {mira, imagen, suelta})     una pieza para la tarjeta de permiso
   Si no se puede preparar, lo dice y no estorba: los cambios siguen dichos en palabras. */
const LivPrevia = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto) e.textContent = texto; return e; };
function pieza(id, manos){
  const caja = crea('figure', 'pv'), dice = crea('figcaption', 'pv-dice', 'Preparando cómo quedaría…'), img = crea('img'), pie = crea('div', 'pv-pie');
  let que = null, va = 0, antes = false, pedido = 0;
  img.alt = ''; img.hidden = pie.hidden = true;
  const boton = (texto, hace) => { const b = crea('button', 'pv-boton', texto); b.type = 'button'; b.onclick = hace; return b; };
  async function pinta(){
    const mio = ++pedido, pagina = que.paginas[va], falta = antes && pagina > que.eran;
    dice.textContent = (antes ? 'Cómo está ahora' : que.iguales ? 'Así quedaría. En la página no se nota' : 'Así quedaría') + (que.de > 1 ? ' · página ' + pagina + ' de ' + que.de : '');
    pie.replaceChildren(boton(antes ? 'Ver cómo quedaría' : 'Ver cómo está ahora', () => { antes = !antes; pinta(); }),
      ...(que.paginas.length > 1 ? [boton('Otra página que cambia (' + (va + 1) + ' de ' + que.paginas.length + ')', () => { va = (va + 1) % que.paginas.length; pinta(); })] : []));
    pie.hidden = false;
    if(falta){ img.hidden = true; dice.textContent = 'Esa página ahora no existe: es nueva.'; return; }
    try{
      const url = await manos.imagen({id, pagina, antes});
      if(mio !== pedido){ manos.suelta(url); return; }
      img.onload = () => manos.suelta(url);
      img.alt = dice.textContent; img.src = url; img.hidden = false;
    }catch(e){ if(mio === pedido) no(e); }
  }
  const no = e => { img.hidden = pie.hidden = true; dice.textContent = 'No puedo enseñarte la página: ' + String((e && e.message) || e).replace(/^[A-Z][A-Z0-9_]+: /, ''); };
  caja.append(dice, pie, img);
  manos.mira({id}).then(d => { que = d; return pinta(); }).catch(no);
  return caja;
}
return Object.freeze({pieza});
})();
