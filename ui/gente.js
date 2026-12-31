'use strict';
/* Los contactos: la lista, la persona elegida y su ficha entera, por hojas.

     LivGente.arranca(manos)    una vez. manos = {elige(n), empresa(nombre), manda(cuerpo), obra(n), cita(n), reunion(id), correo(m)}
     LivGente.lista(v, o, son)  las personas (`son`, las que encajan con lo buscado) y las empresas
     LivGente.persona(c, o)     la elegida; `o.entera`, con todas sus hojas

   Los nombres, los asuntos y las notas los escriben otros: van solo como texto. */
const LivGente = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const boton = (clase, texto, al) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = al; return b; };
const cuantas = (n, una, varias) => n + ' ' + (n === 1 ? una : varias);
const vacio = texto => crea('li', 'vacio', texto);
const HOJAS = {resumen:'geResumen', proyectos:'geProyectos', correos:'geCorreos', reuniones:'geReuniones', notas:'geNotasHoja'};
let manos = null;

function lista(v, o, son, siglas){
  const todos = (v && v.contactos) || [], buscando = !!o.busca.trim(), ver = buscando ? 'personas' : o.ver;
  for(const b of $('geVer').children) b.setAttribute('aria-pressed', String(b.dataset.ver === ver));
  const propone = (v && v.sugeridos) || [];
  $('geCuantos').textContent = propone.length ? String(propone.length) : '';
  $('gente').hidden = ver !== 'personas';
  $('empresas').hidden = ver !== 'empresas';
  $('sugeridos').hidden = ver !== 'sugeridos';
  const de = new Map();
  for(const c of todos) if(c.empresa) de.set(c.empresa, [...(de.get(c.empresa) || []), c]);
  $('empresas').replaceChildren(...(de.size ? [...de].sort((a, b) => a[0].localeCompare(b[0], 'es')).map(([nombre, suyos]) => {
    const li = crea('li', 'carta'), datos = crea('div', 'de'), obras = new Set(suyos.flatMap(c => (c.proyectos || []).map(p => p.n)));
    datos.append(crea('b', '', nombre), crea('span', 'que', [cuantas(suyos.length, 'persona', 'personas'), obras.size && cuantas(obras.size, 'proyecto', 'proyectos')].filter(Boolean).join(' · ')));
    li.append(crea('span', 'sigla', siglas(nombre)), datos);
    li.tabIndex = 0;
    li.title = 'Ver a su gente';
    li.onclick = () => manos.empresa(nombre);
    li.onkeydown = e => { if(e.key === 'Enter') li.onclick(); };
    return li;
  }) : [vacio('Pon la empresa en la ficha de cada persona y saldrán aquí juntas.')]));
}

/* ---------- renglones que se abren ---------- */
function renglon(titulo, debajo, al, tarde){
  const li = crea('li', 'ca-alli'), b = boton('', undefined, al || null);
  b.append(crea('b', '', titulo));
  if(debajo) b.append(crea('span', tarde ? 'tarde' : '', debajo));
  b.disabled = !al;
  li.append(b);
  return li;
}
const de_obra = p => renglon(p.nombre, [LivEmpresas.codigo(p), p.estado, p.suyo ? '' : 'es de su empresa'].filter(Boolean).join(' · '), () => manos.obra(p.n));
const de_cita = c => renglon(c.titulo, c.cuando + (c.hora ? ' · ' + c.hora : ''), () => manos.cita(c.n, c.dia));
const de_reunion = r => renglon(r.titulo, [r.cuando, r.proyecto, r.dicho].filter(Boolean).join(' · '), () => manos.reunion(r.id));
const quedo = q => renglon(q.que, [q.plazo ? 'para el ' + q.plazo : 'sin fecha', 'lo dice el acta de «' + q.en + '»' + (q.revisar ? ', por revisar' : '')].join(' · '), () => manos.reunion(q.reunion));
const junta = (ul, filas, nada) => ul.replaceChildren(...(filas.length ? filas : [vacio(nada)]));
const dato = (nombre, ...que) => [crea('h5', '', nombre), ...que];
const una_lista = filas => { const ul = crea('ul'); ul.append(...filas); return ul; };

// Lo ultimo con esa persona, de cualquier sitio, lo mas nuevo arriba.
function actividad(c, llego){
  return [...(c.correos || []).map(m => [m.momento || 0, () => renglon(m.asunto || '(sin asunto)', 'Correo suyo · ' + llego(m), () => manos.correo(m))]),
          ...(c.reuniones || []).map(r => [r.momento || 0, () => renglon(r.titulo, 'Reunión · ' + r.cuando, () => manos.reunion(r.id))]),
          ...(c.apuntes || []).map(a => [a.momento || 0, () => renglon(a.texto, 'Nota tuya · ' + a.cuando)])]
    .sort((a, b) => b[0] - a[0]).map(x => x[1]());
}
function persona(c, o, siglas, llego){
  $('personaVista').hidden = !c || o.forma;
  if(!c) return;
  const estrella = $('geEstrella');
  $('geSigla').textContent = siglas(c.nombre);
  $('geNombre').textContent = c.nombre;
  $('geDe').textContent = [c.nota, c.empresa].filter(Boolean).join(' · ') || 'Sin más datos todavía.';
  estrella.setAttribute('aria-pressed', String(!!c.favorito));
  estrella.title = c.favorito ? 'Quitar de favoritos' : 'Poner arriba, en favoritos';
  $('personaVuelve').hidden = $('geHojas').hidden = !o.entera;
  $('personaCita').hidden = false;
  $('personaEscribe').hidden = $('personaCorreos').hidden = !c.correo;
  const obras = c.proyectos || [], ultimo = (c.correos || [])[0], proximo = (c.citas || [])[0], debe = (c.quedo || [])[0];
  const señas = [];
  if(c.correo) señas.push(...dato('Correo', crea('p', '', c.correo)));
  if(c.telefono) señas.push(...dato('Teléfono', crea('p', '', c.telefono)));
  // En corto, al lado de la lista: lo justo para saber quien es y lo ultimo.
  $('geCorto').hidden = !!o.entera;
  $('geCorto').replaceChildren(...señas,
    ...(obras.length ? dato(obras.length > 1 ? 'Proyectos' : 'Proyecto', una_lista(obras.slice(0, 3).map(de_obra))) : []),
    ...(proximo ? dato('Próxima cita', una_lista([de_cita(proximo)])) : []),
    ...(ultimo ? dato('Último correo suyo', una_lista([renglon(ultimo.asunto || '(sin asunto)', llego(ultimo), () => manos.correo(ultimo))])) : []),
    boton('ca-liso', 'Ver ficha completa', () => manos.elige(c.n)));
  for(const b of $('geHojas').children) b.setAttribute('aria-pressed', String(b.dataset.hoja === o.hoja));
  for(const [n, id] of Object.entries(HOJAS)) $(id).hidden = !o.entera || n !== o.hoja;
  if(!o.entera) return;
  junta($('geActividad'), actividad(c, llego).slice(0, 8), 'Aquí saldrán sus correos, las reuniones en que esté y lo que apuntes.');
  $('geDatos').replaceChildren(...señas, ...dato('Próximo compromiso', una_lista(proximo || debe ? [proximo && de_cita(proximo), debe && quedo(debe)].filter(Boolean) : [vacio('Ninguno a la vista.')])),
    ...(obras.length ? dato(obras.length > 1 ? 'Proyectos' : 'Proyecto', una_lista(obras.slice(0, 3).map(de_obra))) : []));
  junta($('geObras'), obras.map(de_obra), 'En ninguno. Se le añade desde la ficha del proyecto, en «Gente».');
  junta($('geCitas'), (c.citas || []).map(de_cita), 'Ninguna cita próxima dice su nombre completo.');
  junta($('geReunidas'), (c.reuniones || []).map(de_reunion), 'Ninguna acta dice que estuviera.');
  junta($('geQuedo'), (c.quedo || []).map(quedo), 'Nada que conste en un acta.');
  junta($('geNotas'), (c.apuntes || []).map(a => {
    const li = crea('li', 'apunte'), quita = boton('quita', '×', () => manos.manda({n:c.n, nota_quita:a.k}));
    quita.title = 'Quitar esta nota';
    quita.setAttribute('aria-label', 'Quitar la nota de ' + a.cuando);
    li.append(crea('em', '', a.cuando), crea('span', 'que', a.texto), quita);
    return li;
  }), 'Lo que quieras recordar de ' + c.nombre + ', con su fecha.');
}
function arranca(m){ manos = m; }
return Object.freeze({arranca, lista, persona});
})();
