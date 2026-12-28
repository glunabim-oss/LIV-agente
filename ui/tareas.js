'use strict';
/* La ficha de una tarea: el dia, la hora, cuando recordarla, la prioridad, el proyecto, cada cuanto se
   repite y una nota. La misma sirve para apuntar una nueva y para cambiar una de la lista.

   No habla con el servidor: el puente le presta las manos.
     LivTareas.arranca({apunta})     una vez, al abrir. `apunta(cuerpo)` manda y, si falla, tira el motivo
     LivTareas.obras([nombres],{nombre:titulo})   los proyectos en marcha, para elegir, y el titulo de los que tienen ID
     LivTareas.edita(t)              abrir en la ficha una tarea de la lista
     LivTareas.dia(iso, clic)        el dia elegido en el calendario: es el de la tarea, sin volver a decirlo
     LivTareas.lleva()               el numero de la que se esta cambiando (0 si ninguna)

   Lo que dice una tarea entra siempre como texto. El recordatorio se manda ya como dia y hora exactos. */
const LivTareas = (() => {
const $ = id => document.getElementById(id);
const dos = n => String(n).padStart(2, '0');
const sello = d => d.getFullYear() + '-' + dos(d.getMonth() + 1) + '-' + dos(d.getDate()) + 'T' + dos(d.getHours()) + ':' + dos(d.getMinutes());
const en_llano = (e, si_no) => String((e && e.message) || si_no).replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const TEMPRANO = '09:00';
const ANTES = [['0', 'A su hora'], ['10', '10 minutos antes'], ['30', '30 minutos antes'], ['60', '1 hora antes'], ['1440', 'El día antes']];
const SEMANA = ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb'];
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
let manos = null, numero = 0, nivel = '', personal = false, tocado = false, conocidas = [], titulos = {}, obra = '', mandando = false;
let suyo = '', marcado = '';                     // el dia de la tarea, y el que esta elegido en el calendario

function antes(dia, hora, minutos){              // «2026-12-28», «10:00» y 30 son «2026-12-28T09:30»
  const [a, m, d] = dia.split('-').map(Number), [h, min] = hora.split(':').map(Number);
  return sello(new Date(a, m - 1, d, h, min - minutos));
}
const hoy_es = (mas = 0) => { const d = new Date(); d.setDate(d.getDate() + mas); return sello(d).slice(0, 10); };
function pinta_dia(){
  const [a, m, d] = suyo.split('-').map(Number), corto = suyo ? d + ' ' + MESES[m - 1] : '';
  $('tareaDia').textContent = !suyo ? 'sin día' : suyo === hoy_es() ? 'hoy, ' + corto : suyo === hoy_es(1) ? 'mañana, ' + corto
    : SEMANA[new Date(a, m - 1, d).getDay()] + ' ' + corto + (a === new Date().getFullYear() ? '' : ' ' + a);
  $('tareaSinDia').textContent = suyo ? 'quitar' : 'poner';
  $('tareaSinDia').setAttribute('aria-label', suyo ? 'Dejar la tarea sin día' : 'Ponerle el día elegido en el calendario');
}
/* El dia lo pone el calendario. A una tarea que se esta cambiando no se le mueve si no es con un clic. */
function dia(cual, clic){
  if(cual === marcado && !clic) return;          // el mes se repinta a menudo: solo cuenta si cambia
  marcado = cual || '';
  if(!manos || (numero && !clic)) return;
  suyo = marcado;
  pinta_dia(); pinta_avisos(); mira_hora();
}
/* Cuando se puede recordar, segun lo que ya se sabe de la tarea: [clave, rotulo, momento]. */
function momentos(){
  const dia = suyo, hora = $('tareaHora').value, ya = sello(new Date());
  const suyos = !dia ? []
    : hora ? ANTES.map(([k, que]) => [k, que, antes(dia, hora, Number(k))])
    : [['dia', 'Ese día a las 9:00', antes(dia, TEMPRANO, 0)], ['vispera', 'El día antes a las 9:00', antes(dia, TEMPRANO, 1440)]];
  return [['', 'Sin recordatorio', ''], ...suyos.filter(([, , cuando]) => cuando > ya), ['otro', 'Otro día u hora…', '']];
}
function opcion(valor, texto){
  const o = document.createElement('option');
  o.value = valor; o.textContent = texto;
  return o;
}
/* La lista de recordatorios cambia con el dia y la hora. Lo elegido se conserva si sigue valiendo; si no
   se ha tocado, una tarea con hora avisa a su hora. */
function pinta_avisos(quiere){
  const lista = momentos(), vale = k => lista.some(([clave]) => clave === k);
  let elegida = quiere !== undefined ? quiere : $('tareaAviso').value;
  if(quiere === undefined && !tocado) elegida = $('tareaHora').value && vale('0') ? '0' : '';
  $('tareaAviso').replaceChildren(...lista.map(([k, que]) => opcion(k, que)));
  $('tareaAviso').value = vale(elegida) ? elegida : '';
  $('tareaOtro').hidden = $('tareaAviso').value !== 'otro';
}
function cuando_avisa(){                         // el momento exacto, o nada
  const clave = $('tareaAviso').value;
  if(clave !== 'otro') return (momentos().find(([k]) => k === clave) || [])[2] || '';
  const dia = $('tareaAvisoDia').value;
  if(!dia) throw Error('Falta el día del recordatorio.');
  return dia + 'T' + ($('tareaAvisoHora').value || TEMPRANO);
}
function pon_nivel(cual){
  nivel = cual;
  for(const b of $('tareaNivel').children) if(b.dataset && b.dataset.nivel !== undefined) b.setAttribute('aria-pressed', String(b.dataset.nivel === cual));
}
/* De su vida o del trabajo. Lo personal no lleva proyecto. */
function pon_de(si){
  personal = !!si;
  for(const b of $('tareaDe').children) if(b.dataset && b.dataset.de !== undefined) b.setAttribute('aria-pressed', String((b.dataset.de === 'personal') === personal));
  $('tareaDeObra').hidden = personal;
  if(personal && $('tareaObra').value){ $('tareaObra').value = ''; pon_titulo(); }
}
function pinta_obras(elegida){
  const suya = elegida === undefined ? $('tareaObra').value : elegida;
  const todas = suya && !conocidas.includes(suya) ? [suya, ...conocidas] : conocidas;
  $('tareaObra').replaceChildren(opcion('', 'Sin proyecto'), ...todas.map(n => opcion(n, n)));
  $('tareaObra').value = obra = suya;
}
/* Con un proyecto que tiene ID, el titulo es su ID y su nombre, y lo que estaba escrito baja a la nota, que es el
   desglose. Se ve antes de guardar, y el titulo se puede cambiar despues a mano. */
const igual = (a, b) => a.trim().toLowerCase() === b.trim().toLowerCase();
function pon_titulo(){
  const era = titulos[obra] || '', es = titulos[$('tareaObra').value] || '', dicho = $('tareaTexto').value.trim(), nota = $('tareaNota').value.trim();
  obra = $('tareaObra').value;
  if(es){
    if(dicho && !igual(dicho, es) && !(era && igual(dicho, era))) $('tareaNota').value = nota ? dicho + '\n' + nota : dicho;
    $('tareaTexto').value = es;
    if(!$('tareaNota').value.trim()) $('tareaNota').focus();
  }else if(era && igual(dicho, era)){            // deja de ser de ese proyecto: vuelve a decir lo suyo
    const primera = nota.split('\n')[0];
    $('tareaTexto').value = primera.length <= 60 ? primera : primera.slice(0, 60).replace(/\s+\S*$/, '');
    if(primera === nota && primera.length <= 60) $('tareaNota').value = '';
  }
}
function abre_mas(si){
  $('tareaMas').hidden = !si;
  $('tareaVerMas').setAttribute('aria-expanded', String(!!si));
  $('tareaVerMas').textContent = si ? 'Sin repetir' : 'Repetirla';
}
function dice(que){ $('tareaDice').textContent = que || ''; $('tareaDice').hidden = !que; }

function llena(t){
  numero = t ? t.n : 0;
  tocado = !!t;
  $('tareaTexto').value = t ? t.texto : '';
  suyo = t ? t.para || '' : marcado;
  $('tareaHora').value = t ? t.hora || '' : '';
  $('tareaRepite').value = t ? t.repite || '' : '';
  $('tareaNota').value = t ? t.nota || '' : '';
  pon_nivel(t ? t.prioridad || '' : '');
  pinta_obras(t ? t.proyecto || '' : '');
  pon_de(t ? t.personal : false);
  pinta_dia();
  const aviso = t && t.aviso || '', cual = aviso && momentos().find(([, , cuando]) => cuando === aviso);
  $('tareaAvisoDia').value = aviso.slice(0, 10);
  $('tareaAvisoHora').value = aviso.slice(11);
  $('tareaMensaje').value = t ? t.mensaje || '' : '';
  pinta_avisos(cual ? cual[0] : aviso ? 'otro' : '');
  abre_mas(!!t && !!t.repite);
  $('tareaNueva').dataset.cambia = t ? 'si' : '';
  $('tareaPon').textContent = t ? 'Guardar' : 'Añadir tarea';
  $('tareaBorra').hidden = !t;
  dice('');
}
function despliega(si){ $('tareaNueva').dataset.abierta = si ? 'si' : ''; $('tareaCancela').hidden = !si; }
function edita(t){
  if(!t || t.hecha) return;
  llena(t);
  despliega(true);
  $('tareaTexto').focus();
}
function deja(){ llena(null); despliega(false); }

async function manda(e){
  e.preventDefault();
  const texto = $('tareaTexto').value.trim();
  if(!texto || mandando) return;
  let cuerpo;
  try{
    const hora = $('tareaHora').value, aviso = cuando_avisa(), mensaje = $('tareaMensaje').value.trim();
    if(mensaje && !aviso){
      $('tareaAviso').focus();
      throw Error('Elige en «Recordármela» cuándo te lo digo.');
    }
    if(numero) cuerpo = {n:numero, texto, para:suyo, hora, aviso, mensaje, prioridad:nivel, repite:$('tareaRepite').value,
                         proyecto:$('tareaObra').value, nota:$('tareaNota').value, personal};
    else{
      cuerpo = {pon:texto};
      if(suyo) cuerpo.para = suyo;
      if(hora) cuerpo.hora = hora;
      if(aviso) cuerpo.aviso = aviso; else if(hora) cuerpo.aviso = 'no';      // con hora avisaria sola: aqui se ha dicho que no
      if(mensaje) cuerpo.mensaje = mensaje;
      if(nivel) cuerpo.prioridad = nivel;
      if(personal) cuerpo.personal = true;
      if($('tareaRepite').value) cuerpo.repite = $('tareaRepite').value;
      if($('tareaObra').value) cuerpo.proyecto = $('tareaObra').value;
      if($('tareaNota').value.trim()) cuerpo.nota = $('tareaNota').value;
    }
  }catch(err){ dice(en_llano(err)); return; }
  mandando = true;
  $('tareaPon').disabled = true;
  try{ await manos.apunta(cuerpo); deja(); }
  catch(err){ dice(en_llano(err, 'No se ha podido guardar la tarea.')); }     // lo escrito se queda, para corregirlo
  finally{ mandando = false; $('tareaPon').disabled = false; }
}
/* Una hora, o repetirse, piden un dia: si se habia quitado, vuelve el del calendario. */
function pon_dia(){
  if(!suyo && ($('tareaHora').value || $('tareaRepite').value)) suyo = marcado || hoy_es();
  pinta_dia();
}
const PASADA = 'Esa hora ya pasó. Si es para otro día, púlsalo en el calendario.';
function mira_hora(){
  const hora = $('tareaHora').value;
  if(hora && suyo && !numero && suyo + 'T' + hora <= sello(new Date())) dice(PASADA);
  else if($('tareaDice').textContent === PASADA) dice('');
}

function arranca(m){
  if(manos) return;
  manos = m;
  $('tareaNueva').onsubmit = manda;
  // El texto del recordatorio crece al escribir, pero es una frase: Intro apunta la tarea, como en los demas campos.
  $('tareaMensaje').onkeydown = e => { if(e.key === 'Enter' && !e.isComposing){ e.preventDefault(); $('tareaPon').click(); } };
  $('tareaTexto').onfocus = () => despliega(true);
  $('tareaSinDia').onclick = () => {
    suyo = suyo ? '' : marcado || hoy_es();
    if(!suyo) $('tareaHora').value = $('tareaRepite').value = '';
    pinta_dia(); pinta_avisos(); mira_hora();
  };
  $('tareaHora').onchange = () => { pon_dia(); pinta_avisos(); mira_hora(); };
  $('tareaRepite').onchange = () => { pon_dia(); pinta_avisos(); };
  $('tareaAviso').onchange = () => {
    tocado = true;
    $('tareaOtro').hidden = $('tareaAviso').value !== 'otro';
    if($('tareaAviso').value === 'otro' && !$('tareaAvisoDia').value){
      $('tareaAvisoDia').value = suyo || hoy_es();
      $('tareaAvisoHora').value = $('tareaAvisoHora').value || TEMPRANO;
    }
  };
  for(const b of $('tareaNivel').children) if(b.dataset && b.dataset.nivel !== undefined) b.onclick = () => pon_nivel(b.dataset.nivel);
  for(const b of $('tareaDe').children) if(b.dataset && b.dataset.de !== undefined) b.onclick = () => pon_de(b.dataset.de === 'personal');
  $('tareaObra').onchange = pon_titulo;
  $('tareaVerMas').onclick = () => { const abre = $('tareaMas').hidden; if(!abre) $('tareaRepite').value = ''; abre_mas(abre); };
  $('tareaCancela').onclick = deja;
  $('tareaBorra').onclick = async () => {
    const n = numero;
    try{ await manos.apunta({n, quita:true}); deja(); }
    catch(err){ dice(en_llano(err, 'No se ha podido borrar.')); }
  };
  llena(null);
}
function obras(nombres, suyos){
  titulos = suyos && typeof suyos === 'object' ? suyos : {};
  const nuevas = Array.isArray(nombres) ? nombres.map(String) : [];
  if(JSON.stringify(nuevas) === JSON.stringify(conocidas)) return;
  conocidas = nuevas;
  if(manos) pinta_obras();
}
function nueva(o){
  if(numero) deja();
  despliega(true);
  if(o && o.texto){ $('tareaTexto').value = String(o.texto).slice(0, 200); if(o.proyecto){ pon_de(false); pinta_obras(o.proyecto); obra = ''; pon_titulo(); } }
  $('tareaTexto').focus();
}
return Object.freeze({arranca, nueva, obras, edita, dia, lleva:() => numero, _:{momentos, antes, llena}});
})();
