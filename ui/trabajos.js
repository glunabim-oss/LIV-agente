'use strict';
/* Las carpetas y los chats de «Trabajar»: la lista bajo LIV, la cabecera del que esta abierto y la pagina de empezar.
   Lo hablado en cada uno lo pinta el puente, que es quien tiene la conversacion.
     LivTrabajos.arranca(manos)  una vez
     LivTrabajos.trae()          volver a pedir la lista
     LivTrabajos.abre(cual)      un chat por su id, «otras» (lo pedido desde otras pestanas) o «» (empezar uno)
     LivTrabajos.nace(chat)      ha empezado uno: queda abierto
     LivTrabajos.deProyecto(de)  empezar uno en la carpeta de un proyecto, que se hace si no estaba
     LivTrabajos.abierto()       cual se tiene delante
     LivTrabajos.carpeta()       donde ira el proximo
     LivTrabajos.titulo(cual)    como se llama
     LivTrabajos.como(cual)      en que esta: marcha, espera, cola, parada, cortada, sinclic, singuardar, nocabe o nada
     LivTrabajos.empieza(cual)   lo que quedo sin empezar al cerrarse LIV: un chat, o todos sin decir cual
     LivTrabajos.sale(cual)      se le ha escrito a uno que esperaba en la cola: empieza con eso. Dice si esperaba
     LivTrabajos.otras(hay)      si hay algo pedido desde otras pestanas que ver */
const LivTrabajos=(()=>{
const $=id=>document.getElementById(id);
const crea=(tag,clase,texto)=>{const e=document.createElement(tag);if(clase)e.className=clase;if(texto!==undefined)e.textContent=texto;return e};
const boton=(clase,texto,hace,que)=>{const b=crea('button',clase,texto);b.type='button';b.onclick=hace;if(que){b.title=que;b.setAttribute('aria-label',que)}return b};
const COMO={marcha:'trabajando…',espera:'espera tu clic',cola:'en cola',parada:'sin empezar',cortada:'sin acabar',sinclic:'esperaba tu clic',singuardar:'sin guardar',nocabe:'sin guardar: no empieza'};
let manos=null, d={carpetas:[],chats:[],proyectos:[]}, abierto='', carpeta='', pedido=0, lista=0, hayOtras=false;
let edita='', borra='', reloj=null, visto='';                 // la carpeta que se esta cambiando, y lo que se borra con otro clic
const plegadas=new Set((()=>{try{return JSON.parse(localStorage.getItem('liv-plegadas')||'[]')}catch(e){return []}})());

const suyo=id=>d.chats.find(c=>c.id===id);
const deCarpeta=id=>d.carpetas.find(c=>c.id===id);
const titulo=id=>id==='otras'?'Desde otras pestañas':(suyo(id)||{}).titulo||'';

async function trae(){
  const este=++lista;
  let x;
  try{x=await manos.dame('trabajos',{})}catch(e){return}
  if(este===lista)recibe(x);
}
function recibe(x){
  if(!x||!x.chats)return;
  d=x;
  if(carpeta&&!deCarpeta(carpeta))carpeta='';
  pinta();
  if(manos.alDia)manos.alDia();
}
async function manda(cuerpo){
  lista++;                                         // lo que se este pidiendo ya es viejo
  try{const x=await manos.dame('trabajo',cuerpo);recibe(x);return x}
  catch(e){manos.fallo(e);trae();return null}
}
function dosClics(llave,hace){
  clearTimeout(reloj);
  if(borra===llave){borra='';hace();return}
  borra=llave;pinta();
  reloj=setTimeout(()=>{borra='';pinta()},4000);
}

/* ---------- abrir ---------- */
async function abre(cual,todo=false){
  const este=++pedido;
  let x;
  if(cual&&cual!=='otras'&&!manos.viva(cual)){
    try{x=await manos.dame('trabajo_abre',todo?{id:cual,todo:true}:{id:cual})}
    catch(e){manos.fallo(e);trae();return false}
    if(este!==pedido)return false;
  }
  abierto=cual;borra='';
  if(cual){carpeta='';$('trLista').classList.remove('a-la-vista')}
  manos.cambia(cual,x);
  pinta();
  manos.taller();
  return true;
}
function nuevo(donde=''){
  abre('');carpeta=donde;pinta();
  manos.escribe('');
}
async function deProyecto(de){
  const x=await manda({hace:'a_proyecto',proyecto:de});
  if(x)nuevo(x.carpeta);
  return !!x;
}
function nace(chat){
  pedido++;lista++;
  abierto=chat.id;carpeta='';
  d={...d,chats:[chat,...d.chats.filter(c=>c.id!==chat.id)]};
  pinta();
}

/* ---------- lo que quedo sin empezar ---------- */
async function empieza(cual=''){
  const era=abierto, esperaba=['parada','cortada','sinclic','nocabe'].includes((suyo(abierto)||{}).como);
  if(!await manda({hace:'empieza',id:cual}))return false;
  await manos.empiezan();
  if(esperaba&&era===abierto)abre(abierto);      // decía que no había empezado
  return true;
}
function sale(cual){
  const c=suyo(cual);
  if(!c||!['cola','parada','cortada','sinclic','nocabe'].includes(c.como))return false;
  c.como='marcha';pinta();
  return true;
}
function pon_quedan(quedan){
  const caja=crea('div','tr-quedan'), uno=quedan.length===1;
  caja.append(crea('p','',uno?'Al cerrar LIV quedó un trabajo sin empezar.':'Al cerrar LIV quedaron '+quedan.length+' trabajos sin empezar.'),
    boton('tr-si',uno?'Empezarlo':'Empezarlos',e=>{if(e&&e.currentTarget)e.currentTarget.disabled=true;empieza()}));
  return caja;
}

/* ---------- la lista ---------- */
function fila(c){
  const b=boton('tr-chat'+(c.como?' '+c.como:''),undefined,()=>abre(c.id));
  b.title=c.titulo;
  if(c.id===abierto)b.setAttribute('aria-current','true');
  b.append(crea('b','',c.titulo),crea('small','',c.como?COMO[c.como]:[c.tablet?'desde la tablet':'',c.programa,c.cuando].filter(Boolean).join(' · ')));
  return b;
}
function pon_carpeta(c,chats){
  const caja=crea('details','tr-carpeta'), cabeza=crea('summary');
  const sueltos=!c.id;
  caja.open=!plegadas.has(c.id)||chats.some(x=>x.id===abierto);
  caja.ontoggle=()=>{
    if(caja.open)plegadas.delete(c.id);else plegadas.add(c.id);
    try{localStorage.setItem('liv-plegadas',JSON.stringify([...plegadas]))}catch(e){}
  };
  cabeza.append(crea('span','tr-nombre'+(c.proyecto?' tr-proyecto':''),c.nombre));
  cabeza.title=c.proyecto?c.nombre+' · carpeta de un proyecto tuyo':c.nombre;
  if(!sueltos){
    const en=(hace)=>e=>{if(e&&e.preventDefault)e.preventDefault();hace()};
    cabeza.append(boton('tr-mini tr-lapiz','',en(()=>{edita=edita===c.id?'':c.id;borra='';pinta();foco('trNombre')}),'Cambiar o quitar la carpeta «'+c.nombre+'»'),
      boton('tr-mini tr-mas','',en(()=>nuevo(c.id)),'Nuevo chat en «'+c.nombre+'»'));
  }
  caja.append(cabeza);
  if(!sueltos&&edita===c.id)caja.append(forma(c.nombre,'Guardar',async nombre=>{if(await manda({hace:'carpeta_nombre',id:c.id,nombre})){edita='';pinta()}},
    boton('tr-liso'+(borra===c.id?' tr-seguro':''),borra===c.id?(chats.length?'¿Seguro? Los chats se quedan':'¿Seguro?'):'Quitar',
      ()=>dosClics(c.id,async()=>{edita='';await manda({hace:'carpeta_borra',id:c.id})}))));
  caja.append(...chats.map(fila));
  if(!chats.length)caja.append(crea('p','tr-nada','Sin chats todavía'));
  return caja;
}
function forma(valor,texto,guarda,...mas){
  const f=crea('form','tr-forma'), campo=crea('input'), si=crea('button','tr-si',texto);
  campo.id='trNombre';campo.value=valor;campo.maxLength=60;campo.placeholder='Nombre o proyecto';campo.autocomplete='off';
  campo.setAttribute('list','trProyectos');campo.setAttribute('aria-label','Nombre de la carpeta');
  si.type='submit';
  f.onsubmit=async e=>{e.preventDefault();si.disabled=true;await guarda(campo.value);si.disabled=false};
  f.onkeydown=e=>{if(e.key==='Escape'){e.stopPropagation();edita='';borra='';pinta()}};
  const pie=crea('div','tr-pie');
  pie.append(si,...mas,boton('tr-liso','Cancelar',()=>{edita='';borra='';pinta()}));
  f.append(campo,pie);
  return f;
}
const foco=id=>{const e=$(id);if(e&&e.focus){e.focus();if(e.select)e.select()}};
function pinta_lista(){
  const partes=[];
  if(edita==='nueva')partes.push(forma('','Crear',async nombre=>{
    const x=await manda({hace:'carpeta',nombre});
    if(x){edita='';plegadas.delete(x.carpeta);nuevo(x.carpeta)}
  }));
  if(d.danado)partes.push(crea('p','tr-nada','La lista de tus chats está dañada en el disco. Elige cómo seguir en Ajustes, «Versión y copia de seguridad».'));
  const quedan=d.chats.filter(c=>c.como==='parada');
  if(quedan.length)partes.push(pon_quedan(quedan));
  for(const c of d.carpetas)partes.push(pon_carpeta(c,d.chats.filter(x=>x.carpeta===c.id)));
  const sueltos=d.chats.filter(x=>!x.carpeta);
  if(sueltos.length)partes.push(d.carpetas.length?pon_carpeta({id:'',nombre:'Sin carpeta'},sueltos):grupo(sueltos));
  if(!d.chats.length&&!d.carpetas.length&&!d.danado&&edita!=='nueva')partes.push(crea('p','tr-nada','Cada trabajo tendrá aquí su chat. Crea carpetas para ordenarlos por proyecto.'));
  if(d.para_pc){
    const b=boton('tr-chat tr-otras',undefined,()=>nuevo(),'Lo que le has dejado pedido a tu PC');
    b.append(crea('b','','Para tu PC'),crea('small','',LivParaPc.resumen(d.para_pc)||'nada pendiente'));
    partes.unshift(b);
  }
  if(hayOtras){
    const b=boton('tr-chat tr-otras',undefined,()=>abre('otras'),'Lo que has pedido desde Agenda, Correo, Monday…');
    if(abierto==='otras')b.setAttribute('aria-current','true');
    b.append(crea('b','','Desde otras pestañas'));
    partes.push(b);
  }
  $('trTodo').replaceChildren(...partes);
  // El abierto, siempre a la vista, aunque la lista sea larga.
  if(abierto!==visto){visto=abierto;const el=$('trTodo').querySelector&&$('trTodo').querySelector('[aria-current]');if(el)el.scrollIntoView({block:'nearest'})}
  $('trProyectos').replaceChildren(...(d.proyectos||[]).map(p=>{const o=crea('option');o.value=p;return o}));
}
function grupo(chats){const g=crea('div','tr-grupo');g.append(...chats.map(fila));return g}

/* ---------- la cabecera del chat abierto, y la pagina de empezar ---------- */
let nombra=false;
function pinta_cabeza(){
  const c=suyo(abierto), en=c&&deCarpeta(c.carpeta);
  if(!c)nombra=false;
  $('trTitulo').textContent=abierto?titulo(abierto):'Trabajar';
  $('trTitulo').hidden=nombra;
  $('trPonNombre').hidden=!nombra;
  $('trAcciones').hidden=!c||nombra;
  $('trVuelve').hidden=!abierto;
  const como=c&&c.como, OTRA={parada:'Empezar',nocabe:'Empezar',cortada:'Volver a hacerlo',sinclic:'Volver a prepararlo'};
  $('trEmpieza').hidden=!OTRA[como]||nombra;
  $('trEmpieza').textContent=OTRA[como]||'Empezar';
  $('trAcabado').hidden=!['cortada','sinclic'].includes(como)||nombra;
  $('trAcabado').textContent=como==='sinclic'?'Ya no hace falta':'Darlo por acabado';
  $('trAcabado').title=como==='sinclic'?'No se hizo, y ya no lo quieres':'Ya he mirado cómo quedó y no hace falta repetirlo';
  if(!c)return;
  const lugar=$('trMueve'), op=(v,t)=>{const o=crea('option','',t);o.value=v;return o};
  lugar.replaceChildren(op('','Sin carpeta'),...d.carpetas.map(x=>op(x.id,x.nombre)));
  // Un proyecto que aun no tiene carpeta: al elegirlo se hace, con su ID, y el chat queda en ella.
  if((d.obras||[]).length){const g=crea('optgroup');g.label='Proyectos sin carpeta';g.append(...d.obras.map(o=>op('de:'+o.de,o.nombre)));lugar.append(g)}
  lugar.value=en?en.id:'';
  $('trBorra').textContent=borra===c.id?'¿Borrarlo del todo?':'Borrar';
  $('trBorra').classList.toggle('tr-seguro',borra===c.id);
}
function pinta_inicio(){
  const en=deCarpeta(carpeta);
  $('trDonde').textContent=en?'El chat quedará en la carpeta «'+en.nombre+'».':'Escríbelo o dilo: empieza un chat nuevo, solo para ese trabajo.';
  const ultimos=(en?d.chats.filter(c=>c.carpeta===en.id):d.chats).slice(0,4);
  LivParaPc.pinta($('trParaPc'),d.para_pc,manda);
  $('trSigue').hidden=!ultimos.length;
  $('trUltimos').replaceChildren(...ultimos.map(c=>{
    const b=fila(c), suya=deCarpeta(c.carpeta);
    b.className='tr-tarjeta'+(c.como?' '+c.como:'');
    if(suya)b.append(crea('i','',suya.nombre));
    return b;
  }));
}
function pinta(){
  if(!manos)return;
  pinta_lista();pinta_cabeza();pinta_inicio();
  if(document.body.dataset)document.body.dataset.trabajo=abierto==='otras'?'otras':abierto?'chat':'';
}

function arranca(m){
  manos=m;
  $('trNuevo').onclick=()=>nuevo();
  $('trVuelve').onclick=()=>nuevo();
  $('trCarpeta').onclick=()=>{edita=edita==='nueva'?'':'nueva';pinta();foco('trNombre')};
  $('trMueve').onchange=()=>{const v=$('trMueve').value;manda(v.startsWith('de:')?{hace:'a_proyecto',id:abierto,proyecto:v.slice(3)}:{hace:'mueve',id:abierto,carpeta:v})};
  $('trRenombra').onclick=()=>{nombra=true;$('trNuevoNombre').value=titulo(abierto);pinta();foco('trNuevoNombre')};
  $('trPonNombre').onsubmit=async e=>{
    e.preventDefault();
    const nombre=$('trNuevoNombre').value.trim();
    if(nombre&&nombre!==titulo(abierto)&&!await manda({hace:'titulo',id:abierto,titulo:nombre}))return;
    nombra=false;pinta();
  };
  $('trPonNombre').onkeydown=e=>{if(e.key==='Escape'){e.stopPropagation();nombra=false;pinta()}};
  $('trEmpieza').onclick=async()=>{$('trEmpieza').disabled=true;await empieza(abierto);$('trEmpieza').disabled=false};
  $('trAcabado').onclick=()=>manda({hace:'acabado',id:abierto});
  $('trBorra').onclick=()=>dosClics(abierto,async()=>{const era=abierto;if(await manda({hace:'borra',id:era}))abre('')});
  $('trVer').onclick=()=>{$('trLista').classList.toggle('a-la-vista')};
  for(const b of $('trAtajos').children)b.onclick=()=>{
    if(b.dataset.programa!==undefined)manos.programa(b.dataset.programa);
    manos.escribe(b.dataset.frase||'');
  };
  pinta();
  return trae();
}
return Object.freeze({arranca,trae,abre,nace,nuevo,deProyecto,titulo,empieza,sale,como:cual=>(suyo(cual)||{}).como||'',marchan:()=>d.chats.filter(c=>c.como==='marcha').map(c=>c.id),abierto:()=>abierto,carpeta:()=>carpeta,
  otras(hay){if(hay===hayOtras)return;hayOtras=hay;if(!hay&&abierto==='otras')abierto='';pinta()}});
})();
