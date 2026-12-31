'use strict';
/* La cuenta de un proyecto: cuanto son los honorarios, que se ha pedido cobrar y que queda. Las cifras llegan hechas de
   nucleo/cuenta_obra.py: aqui no se suma nada.
     LivCuenta.tarjeta(c, manos)   encima de un estado de pago recien hecho. manos = {quita()}
     LivCuenta.ficha(c, manos)     en las finanzas del proyecto. manos = {abre(id), quita(id), pagado(id), falta(id), recuerda(id)}
     LivCuenta.aviso(x, manos)     los que siguen sin pagarse. manos = {pide(datos), correo(k), ve(renglon), ajusta(), quita()} */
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
  for(const [que, cuanto] of [['Honorarios', c.total], ['Pedido', c.acumulado + ' · ' + c.lleva], ...(c.pagado ? [['Pagado', c.pagado]] : []), ['Queda por pedir', c.saldo]]){ const d = crea('div'); d.append(crea('dt', '', que), crea('dd', '', cuanto)); cifras.append(d); }
  lista.append(...(c.pagos.length ? c.pagos.map((p, i) => {
    const li = crea('li', 'hn-uno'), que = crea('span', 'hn-que');
    que.append(crea('b', '', 'N.º ' + p.n + ' · ' + p.monto), crea('span', '', [p.pct, p.concepto, p.fecha].filter(Boolean).join(' · ')));
    if(p.pagado) que.append(crea('span', 'hn-ya', p.pagado));
    else if(p.avisa) que.append(crea('span', 'hn-falta', 'No me consta pagado' + (p.hace > 1 ? ', y van ' + p.hace + ' días' : '')));
    li.append(que);
    if(!p.pagado) li.append(boton('Ya me lo pagaron', () => manos.pagado(p.id)));
    else if(p.mio) li.append(boton('Todavía no', () => manos.falta(p.id)));
    if(!p.pagado && p.avisa) li.append(boton('Recordárselo', () => manos.recuerda(p.id)));
    if(p.archivo){ const b = boton('Abrir', () => manos.abre(p.id)); b.title = p.archivo; li.append(b); }
    if(!i) li.append(dos('Quitar', '¿Seguro?', () => manos.quita(p.id)));
    return li;
  }) : [crea('li', 'vacio', 'Ninguno todavía.')]));
  caja.append(cifras, barra(c), lista, crea('p', 'callado', 'Es lo que has pedido cobrar con LIV. Que el dinero entró, lo dice tu banco.'));
  return [crea('h5', '', 'Estados de pago'), caja];
}
function aviso(x, manos){
  const t = crea('section', 'pa hn-aviso'), lista = crea('ul'), dice = crea('p', 'callado'), abajo = crea('div', 'pa-abajo');
  let quedan = x.porcobrar.length;
  t.ariaLabel = 'Estados de pago sin pagar';
  dice.setAttribute('role', 'status');
  const llano = e => String((e && e.message) || e).replace(/^[A-Z][A-Z0-9_]+: /, '');
  lista.append(...x.porcobrar.map(r => {
    const li = crea('li'), que = crea('p', 'hn-que'), hace = crea('div', 'hn-hace'), dias = r.dias + (r.dias === 1 ? ' día' : ' días');
    que.append(crea('b', '', r.cuanto), crea('span', '', r.proyecto));
    const pagado = boton('Ya me lo pagaron', async () => {
      pagado.disabled = true;
      try{
        const d = await manos.pide({hace:'pagado', k:r.k});
        hace.replaceChildren(crea('span', 'hn-ya', d.dice));
        if(!--quedan) abajo.replaceChildren(cierra);
      }catch(e){ dice.textContent = llano(e); pagado.disabled = false; }
    });
    const correo = boton('Escribirle un recordatorio', async () => { try{ await manos.correo(r.k); }catch(e){ dice.textContent = llano(e); } });
    correo.className = 'mq-liso hn-lleno';
    hace.append(correo, pagado, boton('Ver documento', async () => { try{ await manos.pide({hace:'abre', k:r.k}); }catch(e){ dice.textContent = llano(e); } }), boton('Ver proyecto', () => manos.ve(r)));
    li.append(que, crea('p', 'callado', ['N.º ' + r.n, r.concepto, r.mandado ? 'se lo mandaste a ' + r.a + ' hace ' + dias : 'lo hiciste hace ' + dias].filter(Boolean).join(' · ')));
    if(r.monday) li.append(crea('p', 'callado', r.monday));
    li.append(hace);
    return li;
  }));
  t.append(crea('p', 'pa-dia', x.porcobrar.length === 1 ? 'Sigue sin constar pagado' : 'Siguen sin constar pagados'), lista);
  if(x.mas) t.append(crea('p', 'callado', 'y ' + x.mas + ' más: pregúntame «¿quién me debe?».'));
  const cierra = boton('Visto', manos.quita);
  abajo.append(cierra, crea('span', 'callado', 'Si sigue igual, te lo digo en una semana.'), boton('Cuándo te aviso', manos.ajusta));
  t.append(abajo, dice);
  return t;
}
return Object.freeze({tarjeta, ficha, aviso});
})();
