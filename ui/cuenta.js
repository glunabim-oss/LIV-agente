'use strict';
/* La cuenta de un proyecto: cuanto son los honorarios, que se ha pedido cobrar y que queda. Las cifras llegan hechas de
   nucleo/cuenta_obra.py: aqui no se suma nada.
     LivCuenta.tarjeta(c, manos)   encima de un estado de pago recien hecho. manos = {quita()}
     LivCuenta.ficha(c, manos)     en las finanzas del proyecto. manos = {abre(id), quita(id)} */
const LivCuenta = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const boton = (texto, hace) => { const b = crea('button', 'mq-liso', texto); b.type = 'button'; b.onclick = hace; return b; };
// Lo de antes, lo de este y lo que queda, a su medida.
function barra(c){
  const b = crea('div', 'hn-barra'), [antes, este] = c.barra;
  for(const [clase, de] of [['hn-antes', antes], ['hn-este', este]]) if(de > 0){ const t = crea('span', clase); t.style.width = de + '%'; b.append(t); }
  b.setAttribute('role', 'img');
  b.ariaLabel = 'Pedido el ' + (c.lleva || '0 %') + ' del total';
  return b;
}
// Quitar uno de la cuenta pide dos clics: es dinero.
function dos(texto, seguro, hace){
  const b = boton(texto, () => {
    if(b.listo) return hace();
    b.listo = true; b.textContent = seguro;
    setTimeout(() => { b.listo = false; b.textContent = texto; }, 4000);
  });
  return b;
}
function tarjeta(c, manos){
  if(!c) return [];
  const cabeza = crea('p', 'hn-que'), pie = crea('p', 'callado', 'Pedido ' + c.acumulado + ' (' + c.lleva + ') de ' + c.total + ' · quedan ' + c.saldo), sale = [cabeza, barra(c), pie];
  cabeza.append(crea('b', '', 'N.º ' + c.n + ' · ' + c.este), crea('span', '', c.pct));
  if(c.mal.length){
    const u = crea('ul');
    u.append(...c.mal.map(x => crea('li', '', x)));
    sale.push(crea('p', 'vd-ojo', 'El documento no dice lo mismo que la cuenta:'), u);
  }
  pie.append(' ', dos('No lo cobro', '¿Quitarlo de la cuenta?', manos.quita));
  return sale;
}
function ficha(c, manos){
  if(!c) return [];
  const caja = crea('div', 'hn-caja'), cifras = crea('dl'), lista = crea('ul');
  for(const [que, cuanto] of [['Honorarios', c.total], ['Pedido', c.acumulado + ' · ' + c.lleva], ['Queda', c.saldo]]){ const d = crea('div'); d.append(crea('dt', '', que), crea('dd', '', cuanto)); cifras.append(d); }
  lista.append(...(c.pagos.length ? c.pagos.map((p, i) => {
    const li = crea('li', 'hn-uno'), que = crea('span', 'hn-que');
    que.append(crea('b', '', 'N.º ' + p.n + ' · ' + p.monto), crea('span', '', [p.pct, p.concepto, p.fecha].filter(Boolean).join(' · ')));
    li.append(que);
    if(p.archivo){ const b = boton('Abrir', () => manos.abre(p.id)); b.title = p.archivo; li.append(b); }
    if(!i) li.append(dos('Quitar', '¿Seguro?', () => manos.quita(p.id)));
    return li;
  }) : [crea('li', 'vacio', 'Ninguno todavía.')]));
  caja.append(cifras, barra(c), lista, crea('p', 'callado', 'Es lo que has pedido cobrar con LIV. Si ya entró, lo dice tu banco.'));
  return [crea('h5', '', 'Estados de pago'), caja];
}
return Object.freeze({tarjeta, ficha});
})();
