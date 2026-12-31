'use strict';
/* Lo que piden por correo: observaciones a un proyecto, un presupuesto, o cuando se entrega algo. La tarjeta y sus ajustes.
     LivPedido.tarjeta(p, manos)    desde que asoma hasta que queda apuntado; se repinta sola
     LivPedido.ajustes(manos)       la caja de Ajustes
   manos = {pide(datos), ve(donde), quita(), responde(carta), contesta(id), haz(frase), papel(documento), compara(dibujo), pon(caja)}. Las tareas se apuntan con su boton; la respuesta se
   abre en la hoja del correo y la envia la persona. Los textos los han escrito otros: siempre como texto. */
const LivPedido = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto) e.textContent = texto; return e; };
const boton = (clase, texto, hace) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = hace; return b; };
const llano = e => String((e && e.message) || 'No se ha podido hacer.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const opcion = (valor, texto) => { const o = crea('option', '', texto); o.value = valor; return o; };
const fecha = v => /^\d{4}-\d\d-\d\d$/.test(v || '') ? v.split('-').reverse().join('/') : v;
const CADA = window.LIV_COBRO_CADA || 1500;
const ROTULO = {observaciones:'Observaciones', presupuesto:'Piden presupuesto', entrega:'Preguntan por una entrega'};

function campo(titulo, entra){
  const l = crea('label', 'pe-campo');
  l.append(crea('span', '', titulo), entra);
  return l;
}
function lista(titulo, textos, clase){
  if(!textos || !textos.length) return null;
  const s = crea('div', clase || ''), ul = crea('ul', 'pa-pegas');
  ul.append(...textos.map(x => crea('li', '', x)));
  s.append(crea('h4', '', titulo), ul);
  return s;
}
function datos(pares){
  const dl = crea('dl', 'co-leido');
  dl.append(...pares.filter(([, v]) => v).map(([t, v]) => { const d = crea('div'); d.append(crea('dt', '', t), crea('dd', '', v)); return d; }));
  return dl.childElementCount === 0 ? null : dl;
}

function tarjeta(p, manos){
  const t = crea('section', 'pa co pe-carta');
  t.ariaLabel = 'Un correo que pide algo';
  t.pedido = p.id;
  let ocupado = false, dicho = '', manda_ = () => ({}), hoja = null, costo = null, contesto = '';
  const cuesta = () => 'Claude ' + p.usd.toFixed(3).replace('.', ',') + ' $';
  const dice = crea('p', 'callado');
  dice.setAttribute('role', 'status');
  const pon = nuevo => { p = nuevo; if(p.como !== 'listo' && p.como !== 'hecho') hoja = null; dibuja(); };
  async function manda(cuerpo, vuelve){
    if(ocupado) return;
    ocupado = true; dicho = ''; dice.textContent = 'Un momento…';
    for(const b of t.querySelectorAll('button')) b.disabled = true;
    try{
      const sale = await manos.pide(cuerpo);
      ocupado = false;
      if(vuelve) vuelve(sale); else pon(sale);
    }catch(e){                                        // lo elegido no se pierde: solo se dice que ha fallado
      ocupado = false; dice.textContent = llano(e);
      for(const b of t.querySelectorAll('button')) b.disabled = false;
    }
  }
  function mira(){
    setTimeout(async () => {
      if(!t.isConnected || p.como !== 'leyendo') return;
      try{ const n = await manos.pide({que:'ver', id:p.id}); if(n.como !== 'leyendo'){ pon(n); return; } }catch(e){}
      mira();
    }, CADA);
  }
  const quita = calla => manda({que:'fuera', id:p.id, calla:!!calla}, manos.quita);
  const correo = () => boton('', 'Ver el correo', () => manos.ve({tema:'correo', correo:{abre:p.n, carpeta:p.carpeta}}));
  const responde = () => {
    const b = boton('', 'Responder', () => manos.responde({n:p.n, carpeta:p.carpeta, texto:p.respuesta || ''}));
    b.title = 'Te abro la respuesta escrita: la cambias y la envías tú';
    return b;
  };
  function donde(){                                   // de que proyecto y para cuando: lo mismo en los dos
    const s = crea('select'), hay = p.proyectos || [], dia = crea('input'), fila = crea('div', 'pe-donde');
    s.append(opcion('', 'Sin proyecto'), ...hay.map(n => opcion(n, n)));
    if(p.proyecto && !hay.includes(p.proyecto)) s.append(opcion(p.proyecto, p.proyecto + ' (no está en tus proyectos)'));
    s.value = p.proyecto || '';
    dia.type = 'date'; dia.value = p.plazo || '';
    fila.append(campo('Proyecto', s), campo(p.plazo ? 'Para cuándo' : 'Para cuándo (no lo dicen)', dia));
    return {fila, s, dia, lee:() => ({proyecto:s.value, para:dia.value})};
  }
  // Contra la ronda anterior: que vuelve a salir, que da por bueno y que ya no menciona.
  const otraVez = nota => { const s = crea('small', 'pe-otra'); s.append(crea('b', '', 'Repetida'), ' ' + nota); return s; };
  function ronda(){
    const r = p.ronda;
    if(!r) return null;
    const caja = crea('div', 'pe-ronda'), n = Object.keys(r.repite).length, cuentas = crea('p', 'pe-cuentas');
    const pone = (cuantos, uno, varios, clase) => { if(cuantos) cuentas.append(crea('span', clase || '', cuantos + ' ' + (cuantos === 1 ? uno : varios))); };
    pone(n, 'vuelve a salir', 'vuelven a salir', 'pe-vuelve');
    pone(r.nuevas, 'nueva', 'nuevas');
    pone(r.cerradas.length, 'dada por buena', 'dadas por buenas', 'co-bien');
    pone(r.calla.length, 'que ya no menciona', 'que ya no menciona');
    const abre = (titulo, textos, pie) => {
      if(!textos.length) return null;
      const d = crea('details'), ul = crea('ul');
      ul.append(...textos.map(t_ => crea('li', '', t_)));
      d.append(crea('summary', '', titulo), ul);
      if(pie) d.append(crea('p', 'callado', pie));
      return d;
    };
    caja.append(...[crea('b', '', 'Ya te observaron este proyecto el ' + r.dia), cuentas, abre('Lo que da por bueno', r.cerradas),
      abre('Lo que ya no menciona', r.calla, 'Que no lo nombre no quiere decir que lo apruebe.')].filter(Boolean));
    return caja;
  }
  function observaciones(){
    const d = donde(), ul = crea('ul', 'pe-puntos'), hace = boton('lleno', '', () => manda({que:'apunta', id:p.id, ...manda_()}));
    const otra = (p.ronda && p.ronda.repite) || {};
    const marcas = p.puntos.map((x, k) => {
      const li = crea('li'), l = crea('label'), i = crea('input'), s = crea('span', '', x.texto);
      i.type = 'checkbox'; i.checked = true; i.onchange = cuenta;
      if(x.donde) s.append(crea('small', '', x.donde));
      if(otra[k]) s.append(otraVez(otra[k]));
      l.append(i, s); li.append(l); ul.append(li);
      return i;
    });
    function cuenta(){
      const n = marcas.filter(i => i.checked).length;
      hace.textContent = n === 1 ? 'Apuntar 1 tarea' : 'Apuntar ' + n + ' tareas';
      hace.disabled = !n;
    }
    manda_ = () => ({...d.lee(), cuales:marcas.map((i, k) => i.checked ? k : -1).filter(k => k >= 0)});
    cuenta();
    return [[p.resumen ? crea('p', '', p.resumen) : null, ronda(), d.fila, ul, lista('Ojo con', p.dudas, 'co-dudas')], [hace, responde(), correo(), boton('', 'Descartar', () => quita(false))]];
  }
  function presupuesto(){
    const d = donde(), titulo = crea('input'), partes = [];
    titulo.type = 'text'; titulo.maxLength = 200;
    titulo.value = 'Preparar presupuesto: ' + (p.proyecto || p.cliente || p.quien);
    let guarda = null;
    if(!p.conocido){
      const l = crea('label', 'pa-casilla'), s = crea('span', '', 'Guardar a ' + (p.contacto || p.quien) + ' en mis contactos');
      guarda = crea('input'); guarda.type = 'checkbox'; guarda.checked = false;
      l.append(guarda, s); partes.push(l);
    }
    manda_ = () => ({...d.lee(), titulo:titulo.value, contacto:!!(guarda && guarda.checked)});
    return [[p.resumen ? crea('p', '', p.resumen) : null, yaHay(),
      datos([['Cliente', p.cliente], ['Contacto', p.contacto], ['Teléfono', p.telefono], ['Lugar', p.lugar], ['Tamaño', p.tamano], ['Lo quieren', fecha(p.plazo)]]),
      lista('Qué piden', p.piden), lista('Falta por saber', p.falta), campo('Tarea', titulo), d.fila, ...partes, lista('Ojo con', p.dudas, 'co-dudas')],
      [oferta('lleno'), boton('', 'Apuntar la tarea', () => manda({que:'apunta', id:p.id, ...manda_()})), responde(), correo(), boton('', 'Descartar', () => quita(false))]];
  }
  // El documento: se elige sobre cual, y se le pide a LIV en un chat suyo. Nada de esto toca lo que hubiera.
  const oferta = clase => boton(clase, p.documento ? 'Hacer otro presupuesto' : 'Hacer el presupuesto', () => {
    if(p.lejos){ hoja = {bases:[]}; dibuja(); return; }
    manda({que:'bases', id:p.id}, d => { hoja = d; dibuja(); });
  });
  const yaHay = () => p.documento ? crea('p', 'co-bien', 'Ya hay uno hecho: «' + p.documento + '». Está en su chat de «Trabajar».') : null;
  function haciendo(){
    const s = crea('select'), que = crea('textarea'), hay = hoja.bases;
    s.append(...hay.map(b => opcion(b.clave, b.nombre + (b.detalle ? ' · ' + b.detalle : ''))), ...(hay.length ? [opcion('', 'Que elija LIV')] : []));
    s.value = hay.length ? hay[0].clave : '';
    que.rows = 3; que.maxLength = 1500; que.value = hoja.dicho || '';
    que.placeholder = 'Por ejemplo: son 45 UF, 20 días, 50 % al empezar';
    que.oninput = () => { hoja.dicho = que.value; };
    const sigue = p.lejos ? crea('p', 'callado', 'Lo hace tu PC, que es donde están tus presupuestos. Cuando esté encendido y con LIV abierta.')
      : hay.length ? campo('Sobre cuál lo hago', s) : crea('p', 'callado', 'No encuentro ningún presupuesto tuyo en Word o Excel. LIV te pedirá uno para seguirlo.');
    return [[crea('p', '', 'Copio el que elijas y le cambio los datos. El tuyo no se toca, y no se envía nada.'), sigue, campo('Precio, plazo o lo que deba saber', que),
      crea('p', 'callado', 'Si no pones el precio, lo dejo «[Precio por confirmar]» y te lo pregunto.')],
      [boton('lleno', p.lejos ? 'Pedírselo a mi PC' : 'Hacerlo', () => {
        const dice_ = que.value.trim();
        if(p.lejos) manda({que:'al_pc', id:p.id, dicho:dice_}, d => { hoja = null; dibuja(); dice.textContent = d.dice; });
        else manda({que:'oferta', id:p.id, base:s.value, dicho:dice_}, d => { hoja = null; dibuja(); manos.haz(d.frase); });
      }), boton('', 'Volver', () => { hoja = null; dibuja(); })]];
  }
  // La respuesta a unas observaciones: que se hizo en cada una. Lo escrito se guarda al salir de cada campo, para seguir otro dia.
  const ESTADOS = [['resuelta', 'Resuelta'], ['en_curso', 'En curso'], ['no_corresponde', 'No corresponde']];
  // Lo que propone LIV se ve en su campo, pero no es de la persona hasta que lo cambia o hace el documento con ello delante (`todo`).
  const escrito = todo => Object.fromEntries(hoja.puntos.map(x => [x.i, {hecho:x.mio && !todo ? '' : x.hecho, lamina:x.mia && !todo ? '' : x.lamina, estado:x.estado,
    ...(x.quita && x.quita.length ? {quita:x.quita} : {})}]));
  const enLista = v => v.length > 1 ? v.slice(0, -1).join(', ') + ' y ' + v[v.length - 1] : String(v[0]);
  const toma = (x, de) => {
    const v = de.propone || {};
    x.quita = x.quita || []; x.propone = v;
    if((!x.hecho || x.mio) && v.hecho && !x.quita.includes('hecho')){ x.hecho = v.hecho; x.mio = true; }
    if((!x.lamina || x.mia) && v.lamina && !x.quita.includes('lamina')){ x.lamina = v.lamina; x.mia = true; }
  };
  const abreRespuesta = () => manda({que:'respuesta', id:p.id}, d => {
    hoja = d; for(const x of d.puntos) toma(x, x);
    dibuja();
    if(d.mira) rellena(d);
  });
  // Mira los planos sin parar a la persona: lo que ya este escribiendo no se toca.
  async function rellena(suya, compara){
    dice.textContent = compara ? 'Comparo tus planos con AutoCAD… Puede tardar un minuto, y mientras AutoCAD no responde.' : 'Miro lo que cambié en tus planos…';
    let d;
    try{ d = await manos.pide({que:compara ? 'respuesta_compara' : 'respuesta_rellena', id:p.id}); }catch(e){ d = {puntos:[], dice:llano(e)}; }
    if(hoja === null || hoja.puntos !== suya.puntos) return;
    for(const n of d.puntos || []){ const x = hoja.puntos.find(y => y.i === n.i); if(x){ toma(x, n); if(x.pinta) x.pinta(); } }
    if(d.usd > 0){ p = {...p, usd:d.usd}; if(costo) costo.textContent = cuesta(); }
    if(d.planos){ hoja.planos = d.planos; hoja.sin_antes = d.sin_antes; }
    if(d.iguales) for(const x of hoja.puntos){ x.igual = d.iguales[x.i] || ''; if(x.notas) x.notas(); }
    if(hoja.pintaPlanos) hoja.pintaPlanos();
    if(hoja.cuenta) hoja.cuenta();
    dice.textContent = d.dice || '';
  }
  // Los planos con una revision nueva desde que llego el correo: lo que cambio en ellos, tambien lo hecho a mano.
  function planos(){
    const caja = crea('div', 'pe-planos');
    hoja.pintaPlanos = () => {
      const van = hoja.planos || [], faltan = van.filter(x => !x.cual).length, sin = hoja.sin_antes || [];
      caja.hidden = !van.length && !sin.length;
      const filas = van.map(x => {
        const li = crea('li', '', x.antes + ' → ' + x.ahora + ' ');
        if(x.cual && !x.zonas) li.append(crea('small', '', 'Sin cambios en el dibujo'));
        else if(x.cual){
          const b = boton('', 'Ver qué cambió', () => {
            if(b.suya){ b.suya.remove(); b.suya = null; b.textContent = 'Ver qué cambió'; }
            else{ b.suya = manos.compara(x.cual); li.append(b.suya); b.textContent = 'Cerrar'; }
          });
          li.append(b);
        }
        return li;
      });
      const ul = crea('ul'); ul.append(...filas);
      const hace = faltan ? boton('', faltan === 1 ? 'Comparar el plano' : 'Comparar los ' + faltan + ' planos', () => { hace.disabled = true; rellena(hoja, true); }) : null;
      caja.replaceChildren(...(van.length ? [crea('b', '', van.length === 1 ? 'Un plano ha cambiado desde el correo' : van.length + ' planos han cambiado desde el correo'), ul] : []),
        ...(hace ? [crea('p', 'callado', 'Miro qué cambió, también lo que hiciste tú a mano. Necesito AutoCAD abierto; no toco ningún plano.'), hace] : []),
        ...(sin.length ? [crea('p', 'callado', 'De ' + sin.map(n => '«' + n + '»').join(', ') + ' no encuentro cómo estaba antes: no puedo decir qué cambió.')] : []));
    };
    hoja.pintaPlanos();
    return caja;
  }
  function respondiendo(){
    const ol = crea('ol', 'pe-hechos'), cuantas = crea('p', 'callado'), ojo = crea('p', 'pe-igual');
    const nota = (caja, mio, texto, quita) => {
      caja.replaceChildren(...(texto ? [texto + ' '] : []), ...(mio ? [boton('', 'Quitar', quita)] : []));
      caja.hidden = !texto;
    };
    const guarda = () => { cuenta(); Promise.resolve(manos.pide({que:'respuesta_guarda', id:p.id, puntos:escrito()})).catch(e => { dice.textContent = llano(e); }); };
    // Va como resuelta, pero en su lamina no ha cambiado nada: se avisa, y no se impide.
    const sigue = x => x.estado === 'resuelta' && x.igual && !x.quita.includes('igual');
    const cuenta = () => { const n = hoja.puntos.filter(x => !x.hecho.trim()).length;
      const mias = hoja.puntos.filter(x => x.mio).length;
      cuantas.textContent = (mias ? (mias === 1 ? 'Una la propongo yo' : mias + ' las propongo yo') + ': revísa' + (mias === 1 ? 'la' : 'las') + ' antes. ' : '')
        + (n ? (n === 1 ? 'Falta 1 respuesta' : 'Faltan ' + n + ' respuestas') + ': en el documento saldrá' + (n === 1 ? '' : 'n') + ' «Por confirmar», en amarillo.' : 'Están todas respondidas.');
      const suyas = hoja.puntos.map((x, k) => sigue(x) ? k + 1 : 0).filter(Boolean), una = suyas.length === 1;
      ojo.hidden = !suyas.length;
      ojo.replaceChildren(...(suyas.length ? [(una ? 'Ojo: la observación ' + suyas[0] + ' va' : 'Ojo: las observaciones ' + enLista(suyas) + ' van') + ' como «Resuelta» y su lámina sigue igual. ',
        boton('', 'Volver a mirar', () => rellena(hoja))] : [])); };
    hoja.cuenta = cuenta;
    hoja.puntos.forEach((x, k) => {
      const li = crea('li'), que = crea('p', '', x.texto), hizo = crea('textarea'), en = crea('input'), como = crea('select'), fila = crea('div', 'pe-donde'), deHizo = crea('p', 'pe-mio'), deLamina = crea('p', 'pe-mio'), deIgual = crea('p', 'pe-igual');
      if(x.donde) que.append(' ', crea('small', '', x.donde));
      const otra = x.antes ? otraVez(x.antes) : null;
      if(x.tarea !== null) que.append(' ', crea('small', x.tarea ? 'co-bien' : '', x.tarea ? 'Tarea hecha' : 'Tarea pendiente'));
      hizo.rows = 2; hizo.maxLength = 600; hizo.value = x.hecho; hizo.placeholder = 'Qué se hizo'; hizo.ariaLabel = 'Qué se hizo en la observación ' + (k + 1);
      en.type = 'text'; en.maxLength = 80; en.value = x.lamina; en.placeholder = 'Lámina o documento'; en.ariaLabel = 'Lámina de la observación ' + (k + 1);
      como.append(...ESTADOS.map(([v, t_]) => opcion(v, t_))); como.value = x.estado; como.ariaLabel = 'Estado de la observación ' + (k + 1);
      // Vaciar lo que proponia LIV es decirle que no: no lo vuelve a poner.
      const suyo = (campo_, marca, v) => { x[campo_] = v; x[marca] = false;
        x.quita = x.quita.filter(c => c !== campo_).concat(!v.trim() && x.propone && x.propone[campo_] ? [campo_] : []); x.notas(); };
      x.notas = () => {
        nota(deHizo, x.mio, x.mio ? 'Lo propongo por ' + x.propone.porque + '. Revísalo.' : '', () => { suyo('hecho', 'mio', ''); hizo.value = ''; guarda(); });
        nota(deLamina, x.mia, x.mia ? 'La última que veo: ' + x.propone.lamina_de + '.' : x.lamina || sigue(x) ? '' : (x.propone && x.propone.nota) || '', () => { suyo('lamina', 'mia', ''); en.value = ''; guarda(); });
        deIgual.hidden = !sigue(x);
        deIgual.replaceChildren(...(sigue(x) ? [x.igual + ' Si ya lo corregiste, mira que el plano esté guardado. ', boton('', 'Está bien así', () => { x.quita = x.quita.concat('igual'); x.notas(); guarda(); })] : []));
      };
      x.pinta = () => { if(x.mio) hizo.value = x.hecho; if(x.mia) en.value = x.lamina; x.notas(); };
      x.notas();
      hizo.oninput = () => suyo('hecho', 'mio', hizo.value); en.oninput = () => suyo('lamina', 'mia', en.value);
      hizo.onchange = en.onchange = guarda; como.onchange = () => { x.estado = como.value; x.notas(); guarda(); };
      fila.append(en, como); li.append(...[que, otra, hizo, deHizo, fila, deLamina, deIgual].filter(Boolean)); ol.append(li);
    });
    cuenta();
    let sobre = null;
    if(hoja.bases){
      sobre = crea('select');
      sobre.append(opcion('', 'El de LIV, con el logo de tu empresa'), ...hoja.bases.map(b => opcion(b.clave, b.nombre + (b.detalle ? ' · ' + b.detalle : ''))));
      sobre.value = hoja.base || ''; sobre.onchange = () => { hoja.base = sobre.value; };
    }
    const haz = () => {
      if(p.lejos) manda({que:'respuesta_al_pc', id:p.id, puntos:escrito(true)}, d => { hoja = null; dibuja(); dice.textContent = d.dice; });
      else if(hoja.base) manda({que:'respuesta_sobre', id:p.id, base:hoja.base, puntos:escrito(true)}, d => { hoja = null; dibuja(); manos.haz(d.frase); });
      else manda({que:'respuesta_hace', id:p.id, puntos:escrito(true)}, d => { hoja = null; p = {...p, documento:d.documento}; dibuja();
        if(d.sin_cambio && d.sin_cambio.length) dice.textContent = 'Ojo: en el documento, ' + (d.sin_cambio.length === 1 ? 'la ' + d.sin_cambio[0] + ' va' : 'las ' + enLista(d.sin_cambio) + ' van') + ' como «Resuelta» y su lámina sigue igual.';
        if(d.papel) manos.papel(d.papel); });
    };
    return [[crea('p', '', 'Cuenta qué se hizo en cada una. Con eso te hago el documento, y no se envía nada.'), planos(), ol, cuantas, ojo,
      sobre ? campo('Con qué formato', sobre) : null, hoja.bases && !hoja.bases.length ? crea('p', 'callado', 'No encuentro ninguna respuesta a observaciones tuya, ni un formato con ese nombre.') : null],
      [boton('lleno', p.lejos ? 'Pedírselo a mi PC' : 'Hacer el documento', haz),
       ...(p.lejos || hoja.bases ? [] : [boton('', 'Con un formato mío', () => { const h = hoja; manda({que:'respuesta_bases', id:p.id}, d => { hoja = {...h, bases:d.bases}; dibuja(); }); })]),
       boton('', 'Volver', () => { hoja = null; dibuja(); })]];
  }
  const respuesta = clase => boton(clase, p.documento ? 'Cambiar la respuesta' : 'Preparar la respuesta', abreRespuesta);
  const contesta = () => boton('lleno', 'Contestar con el documento', () => Promise.resolve(manos.contesta(p.id)).catch(e => { dice.textContent = llano(e); }));
  const van = () => p.apuntadas ? crea('p', 'callado', p.hechas === p.apuntadas ? 'Ya están todas hechas.' : 'Hechas: ' + p.hechas + ' de ' + p.apuntadas + '.') : null;
  function copias(){                                     // los planos como estan hoy, para compararlos cuando se corrijan
    const c = p.copias || [];
    return c.length ? crea('p', 'callado', (c.length === 1 ? 'Guardé una copia de ' : 'Guardé copia de ') + (c.length > 4 ? c.slice(0, 3).join(', ') + ' y ' + (c.length - 3) + ' planos más'
      : enLista(c)) + ' tal como estaba' + (c.length > 1 ? 'n' : '') + ' al apuntarlas. Así podré decirte qué cambió, aunque guardes encima.') : null;
  }
  function hechoObserva(){
    const lista_ = p.documento ? crea('p', 'co-bien', 'La respuesta está en «' + p.documento + '».') : null;
    return [[crea('p', p.documento ? '' : 'co-bien', p.texto || 'Apuntado.'), ronda(), copias(), van(), lista_],
      [...(p.documento && !p.lejos ? [contesta(), respuesta('')] : [respuesta('lleno'), responde()]), boton('', 'Listo', manos.quita), boton('', 'Ver las tareas', () => manos.ve({tema:'agenda'}))]];
  }
  // Quien pregunta por una entrega: lo que consta aqui, el dia que pide y la respuesta. Mirarlo no gasta; escribirla, si.
  function entrega(){
    const d = donde(), dl = crea('dl', 'pe-consta'), dia = p.dia, caja = crea('div', 'pe-ronda'), di = crea('textarea'), pierde = !p.hay;
    d.s.onchange = () => manda({que:'consta', id:p.id, proyecto:d.s.value});
    if(dia){
      const q = crea('p', 'pe-cuentas');
      caja.append(crea('b', '', 'Lo piden para el ' + dia.larga));
      q.append(crea('span', dia.pasada || dia.habiles < 3 ? 'pe-vuelve' : '', dia.pasada ? 'Ese día ya pasó.' : (dia.habiles === 1 ? 'Queda 1 día hábil' : 'Quedan ' + dia.habiles + ' días hábiles') + ', contando ese y sin descontar feriados.'));
      caja.append(q, crea('p', '', dia.tiene.length ? 'Ese día ya tienes: ' + dia.tiene.join('; ') + (dia.mas ? ' y ' + dia.mas + ' más' : '') + '.' : 'Ese día no tienes nada en la agenda.'));
    }
    if(p.era) caja.append(crea('p', 'pe-vuelve', 'Dicen que la entrega era para el ' + p.era + '.'));
    for(const f of p.filas){ const x = crea('div', f.falta ? 'pe-falta' : ''); x.append(crea('dt', '', f.que), crea('dd', '', f.dice)); dl.append(x); }
    di.value = contesto; di.maxLength = 1200; di.oninput = () => { contesto = di.value; };
    di.placeholder = pierde ? 'Que no lo tenemos cotizado, pero podemos enviar la cotización hoy' : 'Que lo entregamos el jueves al final del día';
    const escribe = (clase, texto) => boton(clase, texto, () => manda({que:'consta_escribe', id:p.id, dicho:contesto}));
    const abre = boton('lleno', 'Abrir la respuesta', async () => {
      try{ await manos.pide({que:'consta_abierta', id:p.id}); }catch(e){}      // solo quita el aviso de la lista: la respuesta se abre igual
      manos.responde({n:p.n, carpeta:p.carpeta, texto:p.respuesta});
    });
    abre.title = 'Se abre en la hoja del correo: la cambias y la envías tú';
    const apunta = boton('', 'Apuntar la entrega', () => manda({que:'consta_apunta', id:p.id, para:d.dia.value}));
    apunta.title = 'Una tarea en tu agenda para ese día';
    return [[crea('p', 'pe-consta-si' + (pierde ? ' pe-no' : ''), pierde ? 'No me consta este proyecto' : p.proyecto), p.frase ? crea('p', 'pe-frase', '«' + p.frase + '»') : null, caja.childElementCount === 0 ? null : caja, d.fila, dl,
      pierde ? crea('p', 'pe-igual', 'Que no me conste no quiere decir que no exista: pudo acordarlo otra persona de tu equipo, por teléfono o por WhatsApp. Pregúntalo antes de responder.') : null,
      p.respuesta ? crea('div', 'pe-escrita', p.respuesta) : null, p.ojo ? crea('p', 'pe-igual', p.ojo) : null,
      campo(p.respuesta ? 'Si quieres otra, dime qué cambio' : 'Qué quieres contestar (si no me dices una fecha, la dejo por confirmar)', di),
      p.texto ? crea('p', 'co-mal', p.texto) : null, p.apuntada ? crea('p', 'co-bien', p.apuntada) : null],
      [...(p.respuesta ? [abre, escribe('', 'Escribirla otra vez')] : [escribe('lleno', 'Preparar la respuesta')]), ...(p.apuntada ? [] : [apunta]), ...(p.remira ? [boton('', 'Mirar en mis carpetas', () => manda({que:'consta', id:p.id}))] : []),
        correo(), p.como === 'hecho' ? boton('', 'Listo', manos.quita) : boton('', 'Quitar', () => quita(false))]];
  }
  const PINTA = {
    asoma:() => [[crea('p', '', p.clase === 'entrega' ? 'Miro qué tienes de ese proyecto y para cuándo lo piden. No gasta.' : p.clase === 'presupuesto' ? 'Si quieres, lo leo con sus adjuntos y te digo qué piden, para cuándo y qué falta por preguntar.'
      : 'Si quieres, lo leo con sus adjuntos y te saco las observaciones una por una, para apuntarlas como tareas.')],
      [boton('lleno', 'Prepararlo', () => manda({que:'prepara', id:p.id})), correo(), boton('', 'No es eso', () => quita(false))]],
    leyendo:() => [[crea('p', 'co-leyendo', p.clase !== 'entrega' ? 'Leo el correo y sus adjuntos…' : p.va === 'escribe' ? 'Escribo la respuesta…' : 'Miro qué tienes de ese proyecto…')], [correo(), boton('', 'Dejarlo', () => quita(false))]],
    listo:() => p.clase === 'entrega' ? entrega() : p.clase === 'presupuesto' ? presupuesto() : observaciones(),
    hecho:() => p.clase === 'entrega' ? entrega() : p.clase === 'observaciones' ? hechoObserva() : [[crea('p', 'co-bien', p.texto || 'Apuntado.'), yaHay()], [boton('lleno', 'Listo', manos.quita), ...(p.clase === 'presupuesto' ? [oferta('')] : []), responde(), boton('', 'Ver las tareas', () => manos.ve({tema:'agenda'}))]],
    no:() => [[crea('p', '', 'No veo que pidan nada de eso. ' + (p.texto || ''))], [boton('lleno', 'Vale', () => quita(false)), correo(), boton('', 'No avisar de este remitente', () => quita(true))]],
    mal:() => [[crea('p', 'co-mal', p.texto || 'No he podido leerlo.')], [boton('lleno', 'Volver a probar', () => manda({que:'prepara', id:p.id})), correo(), boton('', 'Descartar', () => quita(false))]],
  };
  function dibuja(){
    const alto = crea('div', 'co-cabeza'), abajo = crea('div', 'pa-abajo');
    const [cuerpo, botones] = hoja ? (p.clase === 'observaciones' ? respondiendo() : haciendo()) : (PINTA[p.como] || PINTA.mal)();
    alto.append(crea('p', 'pa-dia', ROTULO[p.clase] || 'Correo'), crea('h3', '', p.quien || 'Sin nombre'), crea('p', 'pa-dia', p.asunto || ''));
    abajo.append(...botones);
    costo = p.usd > 0 ? crea('span', 'co-costo', cuesta()) : null;
    if(costo) abajo.append(costo);
    dice.textContent = dicho;
    t.acabada = p.como === 'hecho';
    t.replaceChildren(alto, ...cuerpo.filter(Boolean), abajo, dice);
    if(p.como === 'leyendo') mira();
  }
  t.pon = pon;
  dibuja();
  return t;
}

/* ---------- los ajustes ---------- */
async function ajustes(manos){
  const caja = crea('div', 'pr-caja');
  let d = null, dice = '';
  async function cambia(cuerpo){
    try{ d = await manos.pide({que:'cambia', ...cuerpo}); dice = 'Guardado.'; }catch(e){ dice = llano(e); }
    dibuja();
  }
  const casilla = (texto, puesta, hace, nota) => {
    const l = crea('label', 'pa-casilla'), i = crea('input'), s = crea('span', '', texto);
    i.type = 'checkbox'; i.checked = puesta; i.onchange = () => hace(i.checked);
    s.append(crea('small', '', nota));
    l.append(i, s);
    return l;
  };
  function dibuja(){
    if(!d){ caja.replaceChildren(crea('p', 'callado', dice || 'Mirando…')); return; }
    const uno = crea('section'), dos = crea('section'), pie = crea('p', 'pr-dice', dice);
    uno.append(crea('h3', '', 'Observaciones, presupuestos y entregas por las que preguntan'),
      casilla('Avisarme cuando lleguen', d.avisa, v => cambia({avisa:v}), 'Los reconozco por sus palabras, sin gastar en Claude. El aviso es callado: no gasta voz.'),
      casilla('Leerlos y prepararlos sin preguntar', d.sola, v => cambia({sola:v}), 'Claude lee cada correo con sus adjuntos: unos céntimos cada uno, más si traen muchos planos. No se apunta ni se envía nada hasta tu clic. Los que preguntan por una entrega se miran siempre: eso no gasta.'));
    if(!d.correo) uno.append(crea('p', 'pr-mal', 'Falta poner tu correo.'));
    if(d.callados.length){
      dos.append(crea('h3', '', 'Remitentes de los que no aviso'));
      for(const x of d.callados){
        const linea = crea('p', 'co-callado', x + ' ');
        linea.append(boton('', 'Volver a avisar', () => cambia({vuelve:x})));
        dos.append(linea);
      }
    }
    pie.setAttribute('role', 'status');
    caja.replaceChildren(uno, ...(d.callados.length ? [dos] : []), pie);
  }
  dibuja();
  manos.pon(caja);
  try{ d = await manos.pide({}); }catch(e){ dice = llano(e); }
  dibuja();
}
// Lo que la persona contesto y nadie le ha respondido. manos = {pide(datos), correo(renglon), ve(renglon), ajusta(), quita()}
function espera(x, manos){
  const t = crea('section', 'pa hn-aviso'), renglones = crea('ul'), dice = crea('p', 'callado'), abajo = crea('div', 'pa-abajo');
  let quedan = x.sincontestar.length;
  const hace = (texto, que, clase) => boton('mq-liso' + (clase || ''), texto, async () => { dice.textContent = ''; try{ await que(); }catch(e){ dice.textContent = llano(e); } });
  const cierra = hace('Visto', manos.quita);
  t.ariaLabel = 'Respuestas tuyas sin contestar';
  dice.setAttribute('role', 'status');
  renglones.append(...x.sincontestar.map(r => {
    const li = crea('li'), que = crea('p', 'hn-que'), manda = crea('div', 'hn-hace'), dias = r.dias + (r.dias === 1 ? ' día' : ' días');
    que.append(crea('b', '', r.quien), crea('span', '', r.proyecto || r.asunto));
    const fin = hace('Ya no espero respuesta', async () => {
      fin.disabled = true;
      try{
        const d = await manos.pide({que:'espera_fin', id:r.k});
        manda.replaceChildren(crea('span', 'hn-ya', d.dice));
        if(!--quedan) abajo.replaceChildren(cierra);
      }catch(e){ fin.disabled = false; throw e; }
    });
    li.append(que, crea('p', 'callado', (r.clase === 'observaciones' ? 'Le contestaste sus observaciones' : 'Le contestaste por el presupuesto') + ' hace ' + dias + '.'));
    if(r.devuelto) li.append(crea('p', 'pr-mal', 'Te llegó un aviso de que ese correo no se pudo entregar. Revisa la dirección.'));
    if(r.luego_escribio) li.append(crea('p', 'callado', 'Después te escribió con otro asunto: «' + r.luego_escribio + '». Mira si te contesta ahí.'));
    manda.append(hace('Escribirle un recordatorio', () => manos.correo(r), ' hn-lleno'), fin, hace('Ver su correo', () => manos.ve(r)));
    li.append(manda);
    return li;
  }));
  t.append(crea('p', 'pa-dia', x.sincontestar.length === 1 ? 'No te han contestado' : 'No te han contestado a estos'), renglones);
  if(x.mas) t.append(crea('p', 'callado', 'y ' + x.mas + ' más: pregúntame «¿quién no me ha contestado?».'));
  abajo.append(cierra, crea('span', 'callado', 'Si sigue igual, te lo digo en una semana.'), hace('Cuándo te aviso', manos.ajusta));
  t.append(abajo, dice);
  return t;
}
return Object.freeze({tarjeta, espera, ajustes, ROTULO});
})();
