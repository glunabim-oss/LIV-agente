'use strict';
/* Lo que LIV ha cambiado en Monday, con como quedo cada cosa, y el ensayo en su tablero de prueba.
   Los nombres los escriben otras personas: entran siempre como texto. */
const LivCambios = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const en_llano = e => String((e && e.message) || 'No se ha podido.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const RONDA = 1200;
const v = {d:null, dice:'', mal:false, pide:0, ronda:0};
let manos = null;

function cambio(c){
  const li = crea('li', 'cb-cambio cb-' + (c.color || 'nada')), donde = [c.tablero, c.cuando, c.mano ? 'lo hiciste tú' : 'lo aprobaste tú'].filter(Boolean).join(' · ');
  li.append(crea('b', '', c.tarea || 'Monday'), crea('i', '', c.dice), crea('span', 'cb-que', [c.que, ...c.puntos].join(' · ')), crea('span', 'cb-donde', donde));
  return li;
}
function paso(p){
  const li = crea('li', 'cb-paso ' + (p.bien ? 'cb-bien' : 'cb-mal'));
  li.append(crea('b', '', p.que), crea('i', '', p.bien ? 'Bien' : 'Falla'), crea('span', 'cb-que', p.dice));
  return li;
}
function pinta(){
  $('cbDice').textContent = v.dice;
  $('cbDice').className = v.mal ? 'callado cae' : 'callado';
  $('cbDice').hidden = !v.dice;
  const d = v.d;
  if(!d) return;
  const e = d.ensayo, bien = e.pasos.filter(p => p.bien).length;
  $('cbLista').replaceChildren(...(d.cambios.length ? d.cambios.map(cambio) : [crea('li', 'vacio', 'Todavía no he cambiado nada en tu Monday.')]));
  $('cbPasos').replaceChildren(...e.pasos.map(paso));
  $('cbComo').textContent = e.va ? 'Probando: ' + e.va + '…' : e.falla ? e.falla
    : e.pasos.length ? bien + ' de ' + e.pasos.length + ' bien.' + (bien < e.pasos.length ? ' Guarda el resultado y mándamelo.' : ' El tablero «' + e.nombre + '» se queda en tu Monday: puedes borrarlo allí.') : '';
  $('cbComo').hidden = !$('cbComo').textContent;
  $('cbVa').disabled = !!e.va;
  $('cbVa').textContent = e.va ? 'Probando…' : e.pasos.length || e.falla ? 'Repetir el ensayo' : 'Hacer el ensayo';
  $('cbGuarda').hidden = !!e.va || !(e.pasos.length || e.falla);
}
async function trae(hace = 'cambios'){
  const n = ++v.pide;
  clearTimeout(v.ronda);
  try{
    const d = await manos.monday({hace});
    if(n !== v.pide) return;
    v.d = d;
    if(d.ensayo.va) v.ronda = setTimeout(() => { if(manos.cual() === 'monday' && !$('mCambios').hidden) trae(); }, RONDA);
  }catch(e){ if(n === v.pide){ v.dice = en_llano(e); v.mal = true; } }
  pinta();
}
function arranca(m){
  manos = m;
  $('cbVa').onclick = () => { v.dice = ''; trae('ensaya'); };
  $('cbGuarda').onclick = async () => {
    try{ v.dice = 'Guardado en ' + (await manos.monday({hace:'ensayo_informe'})).ruta; v.mal = false; }catch(e){ v.dice = en_llano(e); v.mal = true; }
    pinta();
  };
}
return Object.freeze({arranca, trae, _:{v, pinta}});
})();
