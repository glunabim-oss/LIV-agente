'use strict';
/* El informe de un chat de «Trabajar»: el borrador en el centro, como saldra en Word, y a la derecha sus botones, los
   antecedentes y lo que falta por confirmar. Lo que hay lo sabe el servidor; aqui se pinta y se mandan los clics.
     LivInforme.arranca({pide,fallo,espera})  una vez. `pide` manda un boton; `espera` dice si en el chat hay una tarjeta por aprobar
     LivInforme.pinta(chat,d)    el informe de ese chat, o que no hay
     LivInforme.fuera()          se va a otro chat: lo de este ya no vale
     LivInforme.ve('chat'|'hoja') que se tiene delante
     LivInforme.turno(si,dijo)   LIV se pone a trabajar en este chat, o ha acabado diciendo eso */
const LivInforme=(()=>{
const $=id=>document.getElementById(id);
const crea=(tag,clase,texto)=>{const e=document.createElement(tag);if(clase)e.className=clase;if(texto!==undefined)e.textContent=texto;return e};
const boton=(clase,texto,hace)=>{const b=crea('button',clase,texto);b.type='button';b.onclick=hace;return b};
let manos=null, chat='', d=null, vista='chat', abierta='', seguro=false, ocupado=false, reloj=null;
const vistas=new Map();                            // de cada chat: que version se vio y con que vista se dejo

function ve(cual){
  vista=cual;
  if(chat)vistas.set(chat,{version:d&&d.version,vista});
  const hay=!!(d&&d.hay);
  if(hay)document.body.dataset.informe=vista;else delete document.body.dataset.informe;
  $('inCual').hidden=!hay;
  for(const b of $('inCual').children)b.setAttribute('aria-pressed',String(b.dataset.ve===vista));
}
function pinta(suyo,nuevo){
  if(!nuevo||!nuevo.hay){
    const mal=nuevo&&nuevo.mal;
    chat=suyo||'';d=null;$('inLado').hidden=!mal;$('inTodo').hidden=!!mal;dice(mal||'',true);ve('chat');return;
  }
  const antes=vistas.get(suyo), cambio=!antes||antes.version!==nuevo.version;
  chat=suyo;d=nuevo;seguro=false;
  if(abierta&&!d.pendientes.includes(abierta))abierta='';
  $('inLado').hidden=$('inTodo').hidden=false;
  if(cambio)dice('');
  hoja();lado();
  // Un borrador nuevo se ensena; con una tarjeta por aprobar delante, manda la tarjeta.
  ve(manos.espera()?'chat':cambio?'hoja':antes.vista);
}
function fuera(){chat='';d=null;abierta='';$('inLado').hidden=true;$('inDice').hidden=true;ve('chat')}

/* ---------- la hoja ---------- */
function marca(nombre){
  const b=boton('in-falta',nombre,()=>{abre(nombre)});
  b.title='Falta este dato. Pulsa para ponerlo';
  return b;
}
function hoja(){
  $('inLogo').hidden=!d.logo;
  $('inDerecha').textContent=[d.proyecto,d.rev].filter(Boolean).join(' / ');
  $('inTitulo').textContent=d.titulo;
  LivFormato.pinta($('inResumen'),d.resumen,marca);
  $('inResumen').hidden=!d.resumen;
  LivFormato.pinta($('inTexto'),d.texto,marca);
}

/* ---------- el lado ---------- */
function lado(){
  const faltan=d.pendientes.length, w=d.word;
  $('inEstado').textContent=d.pdf?'En PDF':faltan?'Borrador':'Listo para exportar';
  $('inEstado').className='in-chip'+(d.pdf||!faltan?' bien':'');
  $('inPdf').textContent=seguro?'Exportar aunque falten '+faltan:'Exportar a PDF';
  $('inWord').disabled=$('inPdf').disabled=ocupado;
  $('inSuyo').hidden=w.como!=='tuyo';
  const falta=w.como==='falta';
  $('inFaltaWord').hidden=!falta;
  $('inAntes').hidden=!d.antecedentes.length;
  $('inArchivos').replaceChildren(...d.antecedentes.map(a=>{const b=boton('',a.nombre,()=>haz({hace:'abre',n:a.n}));b.title='Abrir «'+a.nombre+'»';return b}));
  $('inPorConfirmar').hidden=!faltan;
  $('inFaltan').replaceChildren(...d.pendientes.map(p=>p===abierta?forma(p):marca(p)));
  $('inDeshaz').hidden=!d.deshacer;
  $('inConLogo').checked=d.logo;
}
function forma(nombre){
  const antes=$('inValor'), puesto=antes&&antes.para===nombre?antes.value:'', dentro=!!antes&&document.activeElement===antes;   // si se repinta mientras se escribe
  const f=crea('form','in-forma'), campo=crea('input'), si=crea('button','tr-si','Poner');
  campo.id='inValor';campo.para=nombre;campo.value=puesto;campo.maxLength=300;campo.autocomplete='off';campo.placeholder='Escribe el dato';campo.setAttribute('aria-label',nombre);
  si.type='submit';
  f.onsubmit=async e=>{e.preventDefault();if(!campo.value.trim())return;si.disabled=true;await haz({hace:'confirma',marca:nombre,valor:campo.value});si.disabled=false};
  f.onkeydown=e=>{if(e.key==='Escape'){e.stopPropagation();abierta='';lado()}};
  if(dentro)setTimeout(()=>campo.focus(),0);
  f.append(crea('b','',nombre),campo,si,boton('tr-liso','Cancelar',()=>{abierta='';lado()}));
  return f;
}
function abre(nombre){abierta=nombre;lado();const c=$('inValor');if(c&&c.focus)c.focus()}
function dice(texto,mal){$('inNota').textContent=texto;$('inNota').className='in-nota'+(mal?' mal':'')}

async function haz(cuerpo){
  if(ocupado)return;
  const este=chat;
  ocupado=true;dice(cuerpo.hace==='pdf'?'Haciendo el PDF con Word…':cuerpo.hace==='word'?'Abriendo Word…':'');lado();
  let x=null;
  try{x=await manos.pide({chat:este,...cuerpo})}catch(e){if(este===chat)dice(manos.fallo(e),true)}
  ocupado=false;
  if(este!==chat||!d)return;
  if(!x){lado();return}
  if(cuerpo.hace==='confirma')abierta='';
  const era=vista;
  pinta(este,x);
  ve(era);
  if(x.faltan){
    // Otro clic, y sale con lo que falta en amarillo.
    seguro=true;clearTimeout(reloj);reloj=setTimeout(()=>{seguro=false;if(d)lado()},8000);
    dice(x.faltan.length>1?'Faltan '+x.faltan.length+' datos por confirmar. Saldrían marcados en amarillo.':'Falta un dato por confirmar. Saldría marcado en amarillo.');
    lado();
  }else dice(x.dice||'');
}

/* ---------- mientras LIV trabaja ---------- */
function turno(si,dijo){
  if(!d)return;
  $('inDice').hidden=!si&&!dijo;
  $('inDijo').textContent=si?'LIV está con ello…':dijo||'';
  $('inVerChat').hidden=si;
}
function arranca(m){
  manos=m;
  for(const b of $('inCual').children)b.onclick=()=>ve(b.dataset.ve);
  $('inWord').onclick=()=>haz({hace:'word'});
  $('inPdf').onclick=()=>haz({hace:'pdf',aunque:seguro});
  $('inTrae').onclick=()=>haz({hace:'trae'});
  $('inDeshaz').onclick=()=>haz({hace:'deshaz'});
  $('inConLogo').onchange=()=>haz({hace:'logo',pon:$('inConLogo').checked});
  $('inVerChat').onclick=()=>{$('inDice').hidden=true;ve('chat')};
}
return Object.freeze({arranca,pinta,fuera,ve,turno});
})();
