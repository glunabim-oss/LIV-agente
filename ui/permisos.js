'use strict';
/* Lo que espera un clic de la persona: las tarjetas de permiso, y los cambios en un plano que quedaron sin aclarar.
   La ventana ensena y manda el clic; el estado de cada cosa lo sabe el servidor.
     LivPermisos.conecta(manos)     una vez, con lo que presta el puente
     LivPermisos.pon(ev, alDecidir) la tarjeta de un permiso. Si ya esta puesta, no se repite
     LivPermisos.quita(n)           ya no vale; devuelve si estaba
     LivPermisos.aclara(o)          un cambio que LIV no sabe como quedo, o que no llego a salir */
const LivPermisos = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto) e.textContent = texto; return e; };
const boton = (texto, hace) => { const b = crea('button', '', texto); b.type = 'button'; b.onclick = hace; return b; };
const cajas = new Map(), dudas = new Map();       // las que estan a la vista: por su numero, y por el cambio
let manos = null;
function conecta(m){ manos = m; }

// Lo que se aprueba, en palabras: que hace, donde, a que afecta y si tiene vuelta atras. La orden exacta va
// entera en los detalles; si es codigo libre, ya abiertos.
function enClaro(c, detalle){
  const todo = crea('div', 'pm-todo');
  const pon_ = (clase, texto, tag = 'p') => { if(texto) todo.append(crea(tag, clase, texto)); };
  pon_('pm-que', '¿' + c.que[0].toUpperCase() + c.que.slice(1) + '?', 'h4');
  pon_('pm-donde', c.donde);
  if(c.para) pon_('pm-para', 'Para qué: ' + c.para);
  if(c.puntos) todo.append(puntos(c.puntos));
  for(const x of c.ojo || []) pon_('pm-ojo', x);
  pon_('pm-vuelta', c.vuelta);
  if(detalle && c.abre) todo.append(laOrden(detalle, true));
  return todo;
}
function puntos(cuales){
  const lista = crea('ul', 'pm-puntos');
  for(const x of cuales) lista.append(crea('li', '', x));
  return lista;
}
function laOrden(detalle, abierta){
  const mas = crea('details', 'pm-mas');
  mas.open = abierta;
  mas.append(crea('summary', '', 'Ver la orden exacta'), crea('pre', '', detalle));
  return mas;
}
function pon(ev, alDecidir){
  if(!alDecidir && cajas.has(ev.n)) return;
  const caja = crea('div', 'permiso'), claro = ev.claro;
  const partes = [claro ? enClaro(claro, ev.detalle) : crea('p', '', 'LIV pide permiso · ' + ev.ve)];
  const si = boton(claro && claro.si || 'hazlo', () => decide(true)), no = boton(claro ? 'No, déjalo como está' : 'déjalo', () => decide(false));
  // La orden exacta, entera: lo que apruebas es lo que se ejecuta.
  if(ev.detalle && !claro) partes.push(crea('pre', '', ev.detalle));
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
    sueltaTira();
    caja.remove(); cajas.delete(ev.n);
    LivTablero.paso({decide:quiere});
    // Con el clic va la huella de lo que se tenia delante: si no es lo que hay, LIV no lo hace.
    if(alDecidir) await alDecidir(quiere); else await manos.decide({n:ev.n, si:quiere, ...(ev.huella ? {huella:ev.huella} : {})}, caja.hilo);
  }
  caja.append(...partes, si, no);
  if(claro && ev.detalle && !claro.abre) caja.append(laOrden(ev.detalle, false));      // debajo de los botones: abrirla no los esconde
  if(!alDecidir) cajas.set(ev.n, caja);
  manos.cuelga(caja, ev.hilo);
}
function quita(n){
  const c = cajas.get(n);
  if(c){ c.remove(); cajas.delete(n); }
  return !!c;
}

function aclara(o){
  if(dudas.has(o.id)) return;
  const caja = crea('div', 'permiso aclara'), todo = crea('div', 'pm-todo'), dice = crea('p', 'pm-ojo'), dudosa = o.estado === 'incierta';
  dice.hidden = true;
  todo.append(crea('h4', 'pm-que', dudosa ? '¿Cómo quedó este cambio?' : 'Esto no llegó a hacerse'),
    crea('p', 'pm-donde', 'AutoCAD · ' + o.dibujo + ' · ' + o.cuando), crea('p', 'pm-para', o.que), puntos(o.puntos),
    crea('p', 'pm-vuelta', dudosa ? 'Se cortó mientras lo hacía y no sé si AutoCAD lo terminó. No lo repito ni toco ese plano hasta aclararlo.'
      : 'Lo aprobaste, pero LIV se cerró antes de mandárselo a AutoCAD. El plano no se ha tocado.'));
  if(o.copia) todo.append(crea('p', 'pm-vuelta', 'El plano de antes está en ' + o.donde + ': «' + o.copia + '».'));
  todo.append(dice);
  const cierra = () => { caja.remove(); dudas.delete(o.id); manos.miraHilos(); };
  const di = async como => {
    for(const b of botones) b.disabled = true;
    try{ const r = await manos.aclara({id:o.id, como}); cierra(); manos.dice(r.dice); }
    catch(e){
      if(e.codigo === 'PLANO_NADA_QUE_ACLARAR'){ cierra(); return; }
      dice.hidden = false; dice.textContent = manos.sinCodigo(e);
    }
    for(const b of botones) b.disabled = false;
  };
  const botones = dudosa
    ? [boton('Que lo mire LIV', () => di('mira')), boton('Sí se hizo', () => di('se_hizo')), boton('No se hizo', () => di('no_se_hizo')), boton('Ya lo he arreglado', () => di('arreglado'))]
    : [boton('Enséñamelo otra vez', async () => { cierra(); await manos.otraVez({id:o.id}); }), boton('Ya no hace falta', () => di('cancela'))];
  caja.append(todo, ...botones);
  dudas.set(o.id, caja);
  manos.cuelga(caja);
}
return Object.freeze({conecta, pon, quita, aclara});
})();
