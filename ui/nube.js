'use strict';
/* «Nube», en Ajustes: enlazar este PC con la LIV del servidor, y que aparatos pueden entrar. En la ventana del servidor, lo segundo.
     LivNube.ajustes({pide, pon, fuera})     la caja, ya puesta. `fuera`: la persona ha salido de esta sesion
     LivNube.tropiezo(estado)                lo que hay que decir del enlace en la ventana, o nada
   Lo que quita o manda algo pide dos clics. */
const LivNube = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto) e.textContent = texto; return e; };
/* En una pantalla grande Chrome se presenta como un ordenador con Linux: lo delata que se toca con el dedo. */
const deAndroid = () => /Android/.test(navigator.userAgent) || /X11; Linux/.test(navigator.userAgent) && navigator.maxTouchPoints > 0;
const llano = e => String((e && e.message) || 'No se ha podido hacer.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
function hace(s){
  const d = Math.max(0, Date.now()/1000 - s);
  return d < 90 ? 'hace un momento' : d < 5400 ? 'hace ' + Math.round(d/60) + ' minutos' : d < 129600 ? 'hace ' + Math.round(d/3600) + ' horas' : 'hace ' + Math.round(d/86400) + ' días';
}
const CALLA = 180;                     // segundos sin ponerse de acuerdo para decirlo: un corte de un momento no se cuenta
function tropiezo(estado){
  const e = estado && estado.enlace;
  if(!e) return '';
  if(!e.lista) return 'Tu servidor ya tenía datos. Elige en Ajustes, «Nube», con cuáles sigues.';
  return e.mal && (!e.bien || Date.now()/1000 - e.bien > CALLA) ? 'Los datos de este PC y los del servidor no se están poniendo en común. ' + e.mal : '';
}

async function ajustes(manos){
  const caja = crea('div', 'pr-caja nu-caja');
  let d = null, dice = '', mal = false, espera = '', seguro = '', nuevo = null;
  const uno = (texto, que, lleno) => { const b = crea('button', lleno ? 'lleno' : '', texto); b.type = 'button'; b.disabled = !!espera; b.onclick = que; return b; };
  const dos = (cual, texto, pregunta, que) => {
    const b = uno(seguro === cual ? pregunta : texto, () => { if(seguro !== cual){ seguro = cual; dibuja(); return; } seguro = ''; return que(); });
    if(seguro === cual) b.className = 'seguro';
    return b;
  };
  async function haz(dato, texto){
    if(espera) return false;
    espera = texto; dice = ''; mal = false; dibuja();
    let bien = true;
    try{
      d = {...d, ...await (typeof dato === 'function' ? dato(manos.pide) : manos.pide(dato))};
      if(d.fuera){ manos.fuera(); return true; }
      dice = d.dice || ''; nuevo = d.nuevo || null;
    }catch(e){ dice = llano(e); mal = true; bien = false; }
    espera = ''; dibuja();
    return bien;
  }
  const botones = (...son) => { const c = crea('div', 'pr-botones'); c.append(...son); return c; };

  function losAparatos(){
    const s = crea('section'), lista = crea('ul', 'nu-aparatos');
    s.append(crea('h3', '', 'Quién puede entrar'));
    for(const a of d.aparatos || []){
      const li = crea('li'), quien = crea('div');
      quien.append(crea('b', '', a.nombre), crea('span', '', a.parado ? 'Ya no puede entrar: falló el PIN cinco veces' : (a.este ? 'Es este' : 'Entró ' + hace(a.visto)) + (a.avisa ? ' · recibe avisos' : '')));
      li.append(quien);
      if(!a.este) li.append(dos('q' + a.id, 'Quitar', 'Pulsa otra vez y deja de entrar', () => haz(d.servidor ? {quita:a.id} : {hace:'quita', id:a.id}, 'Quitándolo…')));
      lista.append(li);
    }
    s.append(lista, botones(uno('Añadir una tablet o un teléfono', () => haz(d.servidor ? {nuevo:'ventana'} : {hace:'nuevo'}, 'Pidiendo un código…'), true),
      ...(d.servidor ? [uno('Añadir un PC', () => haz({nuevo:'pc'}, 'Pidiendo un código…'))] : [])));
    if(nuevo && !nuevo.pasa){
      const c = crea('div', 'pr-nueva nu-codigo');
      c.append(crea('p', '', 'En el otro aparato abre'), crea('b', '', d.direccion || ''), crea('p', '', 'y pon este código:'), crea('strong', '', nuevo.codigo),
        crea('p', 'callado', 'Vale una sola vez y durante ' + nuevo.minutos + ' minutos.'));
      s.append(c);
    }
    return s;
  }
  /* Pasar esta tablet del navegador a la app. El codigo va puesto, y al usarlo este navegador deja de estar dado de alta: asi no avisan los dos. */
  function laApp(){
    const s = crea('section'), van = botones(uno('1. Descargar la app', () => { location.href = '/LIV.apk'; }, true), uno('2. Pasar este aparato a la app', () => haz({nuevo:'ventana', pasa:true}, 'Preparándolo…'), true));
    s.append(crea('h3', '', 'LIV para Android'), crea('p', 'callado', 'Es un programa, no el navegador: a pantalla completa siempre, y te dice los recordatorios en voz alta aunque esté cerrada. Descárgala, abre el archivo y pulsa «Instalar»; la primera vez Android te pide permiso para instalar desde el navegador. Cuando esté puesta, vuelve aquí y pasa este aparato.'), van);
    if(nuevo && nuevo.pasa){
      const c = crea('div', 'pr-nueva nu-codigo'), a = crea('a', 'boton', 'Abrir LIV y elegir el PIN');
      a.href = 'intent://alta#Intent;scheme=liv;package=lab.gela.liv;S.codigo=' + nuevo.codigo + ';end';
      c.append(crea('p', '', 'La app se abre con el código puesto. Si no, escríbelo tú:'), crea('strong', '', nuevo.codigo), a, crea('p', 'callado', 'Vale una sola vez y durante ' + nuevo.minutos + ' minutos. Después quita la LIV de antes de la pantalla de inicio.'));
      s.append(c);
    }
    return s;
  }
  function sinEnlace(){
    const s = crea('section'), f = crea('form', 'nu-forma'), donde = crea('input'), codigo = crea('input');
    s.append(crea('h3', '', 'LIV en tu servidor'), crea('p', 'callado', 'Con LIV también en un servidor la usas desde la tablet aunque este PC esté apagado. Los dos comparten agenda, tareas, contactos, proyectos y actas. Se enlaza el programa, no tu PC: '
      + 'tus planos, modelos y carpetas no salen de aquí, y nadie puede entrar en él desde fuera.'));
    donde.placeholder = 'https://…'; donde.autocomplete = 'off'; donde.spellcheck = false; codigo.placeholder = 'ABCDE-FGHJK'; codigo.autocomplete = 'off'; codigo.maxLength = 20;
    for(const [que, campo] of [['Dirección', donde], ['Código', codigo]]){ const l = crea('label', '', que); l.append(campo); f.append(l); }
    const b = uno('Enlazar LIV', null, true); b.type = 'submit';
    f.append(b);
    f.onsubmit = e => { e.preventDefault(); return haz({hace:'enlaza', direccion:donde.value, codigo:codigo.value}, 'Enlazando…'); };
    s.append(f, crea('p', 'callado', 'La dirección y el código te los da el instalador del servidor, al terminar.'));
    return s;
  }
  function dibuja(){
    const van = [];
    if(!d){ caja.replaceChildren(crea('p', 'callado', dice || 'Mirando…')); return; }
    const e = d.enlace;
    if(d.servidor){
      if(d.avisos) van.push(LivAvisa.seccion({estado:d.avisos, crea, uno, haz:(que, texto) => haz(que, texto)}));
      const app = typeof LivApp === 'undefined' ? null : LivApp;
      if(d.app && !app && deAndroid()) van.push(laApp());
      if(d.app && app && app.version() < d.app){
        const s = crea('section');
        s.append(crea('h3', '', 'Hay una versión nueva de la app'), crea('p', 'callado', 'Se instala encima de la que tienes. No pierdes nada ni hay que poner otro código.'), botones(uno('Descargarla', () => { location.href = '/LIV.apk'; }, true)));
        van.push(s);
      }
      van.push(losAparatos());
      const s = crea('section');
      s.append(crea('h3', '', 'Esta sesión'), crea('p', 'callado', 'Si no tocas nada en dos horas, vuelvo a pedirte el PIN.'), botones(uno('Salir ahora', () => haz({sal:true}, 'Saliendo…'))));
      van.push(s);
    }else if(!e) van.push(sinEnlace());
    else if(!e.lista){
      const s = crea('section');
      s.append(crea('h3', '', 'Tu servidor ya tiene datos'), crea('p', '', 'Este PC tiene los suyos y no vienen de ahí, así que no los mezclo. Si sigues, este PC pasa a usar los del servidor, y lo que tiene ahora queda en una copia de seguridad.'),
        botones(dos('usa', 'Usar los del servidor', 'Pulsa otra vez: cambio los de este PC por los del servidor', () => haz({hace:'usa'}, 'Guardando una copia y trayendo los del servidor…')), uno('Dejarlo como está', () => haz({hace:'suelta'}, 'Soltando…'))));
      van.push(s);
    }else{
      const s = crea('section'), cual = crea('p', 'callado', e.direccion);
      s.append(crea('h3', '', 'Enlazado con tu servidor'), cual, crea('p', e.mal ? 'pr-mal' : '', e.mal || (e.bien ? 'Al día, ' + hace(e.bien) + '.' : 'Poniendo los datos en común por primera vez…')));
      s.append(botones(uno('Poner al día ahora', () => haz({hace:'ya'}, 'Poniendo al día…'))));
      if(e.grandes) s.append(crea('p', 'callado', (e.grandes === 1 ? 'Hay un comprobante que pesa' : 'Hay ' + e.grandes + ' comprobantes que pesan') + ' más de 11 MB: se queda' + (e.grandes === 1 ? '' : 'n') + ' en este PC y no se ve' + (e.grandes === 1 ? '' : 'n') + ' desde la tablet.'));
      const claves = d.claves || [], c = crea('section');
      c.append(crea('h3', '', 'Tus claves'), crea('p', 'callado', claves.length ? 'Para trabajar sin este PC, el servidor necesita las claves de ' + claves.join(', de ').replace(/, de (?!.*, de )/, ' y de ') + '. Van por la conexión cifrada y allí se guardan cerradas. Con ellas, quien controle ese servidor podría usar esas cuentas.'
        : 'En este PC no hay ninguna clave puesta que mandar.'));
      if(claves.length) c.append(botones(dos('claves', 'Mandar mis claves al servidor', 'Pulsa otra vez para mandarlas', () => haz({hace:'claves'}, 'Mandándolas…'))));
      const p = crea('section');
      p.append(crea('h3', '', 'Lo que pides desde la tablet'), crea('p', 'callado', d.recoge ? 'Lo que necesita AutoCAD, SketchUp, Revit u Office lo empieza este PC mientras esté encendido con LIV abierta. Cada cosa tiene su chat en «Trabajar», y lo que cambie un plano o un modelo espera tu clic aquí.'
        : 'Este PC no lo recoge: espera a otro que tengas enlazado.'), botones(uno(d.recoge ? 'Que no lo haga este PC' : 'Que lo haga este PC', () => haz({hace:'recoge', si:!d.recoge}, 'Guardándolo…'))));
      const f = crea('section');
      f.append(crea('h3', '', 'Dejar de compartir'), crea('p', 'callado', 'Los datos se quedan como están en los dos sitios, y cada uno sigue por su cuenta.'), botones(dos('suelta', 'Soltar LIV del servidor', 'Pulsa otra vez y dejo de compartir', () => haz({hace:'suelta'}, 'Soltando…'))));
      van.push(s, losAparatos(), p, c, f);
    }
    if(espera || dice) van.unshift(crea('p', 'nu-dice' + (mal && !espera ? ' pr-mal' : ''), espera || dice));
    caja.replaceChildren(...van);
  }
  dibuja();
  manos.pon(caja);
  await haz({}, 'Mirando…');
  return caja;
}
return Object.freeze({ajustes, tropiezo});
})();
