'use strict';
/* El informe de un chat de «Trabajar»: el borrador en el centro, como saldra en Word, y a la derecha sus botones, los
   antecedentes y lo que falta por confirmar. Lo que hay lo sabe el servidor; aqui se pinta y se mandan los clics.
     LivInforme.arranca({pide,sube,foto,prepara,grande,fallo,espera})  una vez. `pide` manda un boton y `sube` una imagen;
                                 `foto` trae la direccion de una figura; `espera` dice si en el chat hay una tarjeta por aprobar
                                 `logo` trae la direccion del de una empresa
     LivInforme.pinta(chat,d)    el informe de ese chat, o que no hay
     LivInforme.fuera()          se va a otro chat: lo de este ya no vale
     LivInforme.ve('chat'|'hoja') que se tiene delante
     LivInforme.turno(si,dijo)   LIV se pone a trabajar en este chat, o ha acabado diciendo eso */
const LivInforme=(()=>{
const $=id=>document.getElementById(id);
const crea=(tag,clase,texto)=>{const e=document.createElement(tag);if(clase)e.className=clase;if(texto!==undefined)e.textContent=texto;return e};
const boton=(clase,texto,hace)=>{const b=crea('button',clase,texto);b.type='button';b.onclick=hace;return b};
let manos=null, chat='', d=null, vista='chat', abierta='', seguro=false, ocupado=false, reloj=null, plan=null;
const DE_IMAGEN='Imagen: ';
const fotos=new Map();                             // las figuras ya traidas de este chat: numero -> direccion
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
  const mismo=chat===suyo;
  if(!mismo)suelta();
  chat=suyo;d=nuevo;seguro=false;
  if(abierta&&!d.pendientes.includes(abierta))abierta='';
  $('inLado').hidden=$('inTodo').hidden=false;
  // La tarjeta de archivar sigue si solo se ha repintado; con otra cosa hecha o el informe cambiado, ya no vale.
  plan=nuevo.plan||('dice' in nuevo||cambio||!mismo?null:plan);
  if(cambio)dice('');
  hoja();lado();
  // Un borrador nuevo se ensena; con una tarjeta por aprobar delante, manda la tarjeta.
  ve(manos.espera()?'chat':cambio?'hoja':antes.vista);
}
function suelta(){for(const f of fotos.values())f.then(u=>URL.revokeObjectURL(u),()=>{});fotos.clear()}
function fuera(){suelta();chat='';d=null;plan=null;abierta='';$('inLado').hidden=true;$('inDice').hidden=true;ve('chat')}

/* ---------- la hoja ---------- */
function marca(nombre){
  const b=boton('in-falta',nombre,()=>{abre(nombre)});
  b.title='Falta este dato. Pulsa para ponerlo';
  return b;
}
let van=0;                                         // las figuras se numeran segun salen
function figura(n,pie){
  const caja=crea('figure','in-figura'), mide=(d.figuras||{})[n], k=++van, este=chat;
  const img=crea('img'), abre=boton('in-ver','',()=>{if(img.src)manos.grande(img.src,pie)});
  img.alt=pie;abre.title='Verla en grande';
  if(mide){img.width=mide[0];img.height=mide[1]}
  if(!fotos.has(n))fotos.set(n,manos.foto(este,n));
  fotos.get(n).then(u=>{img.src=u},()=>{fotos.delete(n);abre.replaceChildren(crea('span','in-sin','Esta imagen ya no está en el PC. Pídele a LIV que la vuelva a poner.'))});
  abre.append(img);
  const quita=boton('in-quita','Quitar',()=>haz({hace:'quita',n,cual:k}));
  quita.title='Quitar esta imagen del informe';
  const dice=crea('figcaption','','Figura '+k+(pie?'. '+pie:''));
  caja.append(abre,dice,quita);
  return caja;
}
// El membrete de la empresa del proyecto, como saldra en Word. Sin empresas puestas, el logo de GELA.
function cabeza(){
  const m=d.membrete, va=d.logo, img=$('inLogo'), de=chat;
  $('inCabeza').className='in-cabeza'+(m.id?' in-suya':'');
  img.hidden=!va||!m.logo;
  img.alt='Logo de '+m.nombre;
  if(m.casa)img.src='/gela.svg';
  else if(m.logo)manos.logo(m.id,m.logo).then(u=>{if(chat===de&&d&&d.membrete.logo===m.logo)img.src=u},()=>{img.hidden=true});
  for(const [id,texto] of [['inMembrete',m.cabecera],['inPagina',m.pie]]){$(id).textContent=texto;$(id).hidden=!va||!texto}
}
function hoja(){
  van=0;
  cabeza();
  $('inDerecha').textContent=[d.proyecto,d.rev].filter(Boolean).join(' / ');
  $('inTitulo').textContent=d.titulo;
  LivFormato.pinta($('inResumen'),d.resumen,marca);
  $('inResumen').hidden=!d.resumen;
  LivFormato.pinta($('inTexto'),d.texto,marca,figura);
}

/* ---------- el lado ---------- */
function lado(){
  const faltan=d.pendientes.length, w=d.word;
  const a=d.archivado||{};
  $('inEstado').textContent=a.al_dia?'Archivado':d.pdf?'En PDF':faltan?'Borrador':'Listo para exportar';
  $('inEstado').className='in-chip'+(a.al_dia||d.pdf||!faltan?' bien':'');
  $('inArchiva').hidden=!!plan||!!a.al_dia;
  $('inArchiva').disabled=ocupado;
  $('inArchivado').hidden=!a.rev||!!plan;
  $('inDonde').textContent=a.rev?(a.al_dia||w.como==='desconocido'?a.rev+' archivado en «'+a.nombre+'», en '+a.donde+'.':'Has seguido cambiándolo. El último archivado es el '+a.rev+', en «'+a.nombre+'».'):'';
  // Mientras se decide, lo demas no estorba: la tarjeta entera tiene que caber a la vista.
  $('inWord').hidden=$('inPdf').hidden=!!plan;
  $('inPlan').hidden=!plan;
  $('inPlan').replaceChildren(...(plan?archivo():[]));
  $('inPdf').textContent=seguro?'Exportar aunque falten '+faltan:'Exportar a PDF';
  $('inWord').disabled=$('inPdf').disabled=ocupado;
  $('inSuyo').hidden=w.como!=='tuyo';
  const falta=w.como==='falta';
  $('inFaltaWord').hidden=!falta;
  $('inNoSeWord').hidden=w.como!=='desconocido';
  $('inAntes').hidden=!d.antecedentes.length;
  $('inArchivos').replaceChildren(...d.antecedentes.map(a=>{const b=boton('',a.nombre,()=>haz({hace:'abre',n:a.n}));b.title='Abrir «'+a.nombre+'»';return b}));
  $('inPorConfirmar').hidden=!faltan;
  $('inFaltan').replaceChildren(...d.pendientes.map(p=>p===abierta?forma(p):marca(p)));
  $('inDeshaz').hidden=!d.deshacer;
  const m=d.membrete, nada=!m.logo&&!m.cabecera&&!m.pie;
  $('inConLogo').checked=d.logo&&!nada;
  $('inConLogo').disabled=nada;
  $('inDeQuien').textContent=m.falta?'Sin logo: di de qué empresa es el proyecto, en «Proyectos»':nada?m.nombre+' no tiene logo puesto: ponlo en «Proyectos», «Empresas…»':m.id?'Con el membrete de '+m.nombre:'Con el logo de GELA';
}
// A donde iria y con que nombre. Nada se copia hasta el segundo clic, y es lo que se ve aqui.
function archivo(){
  const p=plan, otra=mas=>haz({hace:'archiva',word:p.word,...(p.proyecto?{proyecto:p.proyecto}:{}),...mas}), sale=[];
  const elige=crea('select'), de=crea('label','','Proyecto');
  const opcion=(texto,v)=>{const o=crea('option','',texto);o.value=v;return o};
  if(!p.proyectos.some(x=>x.id===p.proyecto))elige.append(opcion('Elige el proyecto',''));
  for(const x of p.proyectos)elige.append(opcion(x.nombre,String(x.id)));
  elige.value=p.proyectos.some(x=>x.id===p.proyecto)?String(p.proyecto):'';
  elige.id='inProyecto';elige.disabled=ocupado;
  elige.onchange=()=>{if(elige.value)otra({proyecto:Number(elige.value)})};
  de.append(elige);
  if(p.proyectos.length)sale.push(de);else sale.push(crea('p','in-calla','Ningún proyecto tiene su carpeta puesta. Se pone en la pestaña Proyectos.'));
  if(p.sello){
    const lista=crea('ul'), con=crea('label','in-con'), si_word=crea('input');
    sale.push(crea('p','','Copio en '+p.donde+':'));
    lista.append(...p.archivos.map(x=>crea('li','',x)));
    si_word.type='checkbox';si_word.id='inConWord';si_word.checked=p.word;si_word.disabled=ocupado;
    si_word.onchange=()=>otra({word:si_word.checked});
    con.append(si_word,crea('span','','También el Word'));
    sale.push(lista,con);
    if(p.faltan)sale.push(crea('p','in-ojo',p.faltan>1?'Faltan '+p.faltan+' datos por confirmar. Saldrían en amarillo.':'Falta un dato por confirmar. Saldría en amarillo.'));
    if(p.abierto)sale.push(crea('p','in-ojo','Tienes el Word abierto. Guárdalo antes: lo que no esté guardado no sale.'));
    sale.push(crea('p','in-calla','Es una copia: no se pisa nada. Si esa carpeta está compartida en OneDrive, quien tenga acceso lo verá.'));
  }else if(p.porque&&p.proyectos.length)sale.push(crea('p',p.proyecto?'in-ojo':'in-calla',p.porque));
  if(p.sello){
    const si=boton('tr-si',ocupado?'Archivando…':'Archivar '+p.rev,()=>otra({sello:p.sello}));
    si.id='inSiArchiva';si.disabled=ocupado;sale.push(si);
  }
  const no=boton('tr-liso','Cancelar',()=>{plan=null;dice('');lado()});
  no.disabled=ocupado;sale.push(no);
  return sale;
}
// El hueco de una imagen: se elige aqui, o se quita. No pasa por Claude.
function hueco(nombre){
  const f=crea('div','in-forma'), elige=crea('input');
  elige.type='file';elige.accept='image/*';elige.hidden=true;
  const dice_si='Elegir imagen', si=boton('tr-si',dice_si,()=>elige.click());
  elige.onchange=async()=>{
    const a=elige.files&&elige.files[0];
    if(!a)return;
    si.disabled=true;si.textContent='Poniéndola…';
    await haz({hace:'imagen',marca:nombre},async()=>manos.sube(chat,nombre,await manos.prepara(a),a.name||''));
    si.disabled=false;si.textContent=dice_si;
  };
  f.append(crea('b','',nombre),elige,si,boton('tr-liso','Quitarla',()=>haz({hace:'quita',marca:nombre})),boton('tr-liso','Cancelar',()=>{abierta='';lado()}));
  return f;
}
function forma(nombre){
  if(nombre.startsWith(DE_IMAGEN))return hueco(nombre);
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

async function haz(cuerpo,otra){
  if(ocupado)return;
  const este=chat;
  ocupado=true;dice(cuerpo.hace==='pdf'||cuerpo.sello?'Haciendo el PDF con Word…':cuerpo.hace==='word'?'Abriendo Word…':'');lado();
  let x=null;
  try{x=otra?await otra():await manos.pide({chat:este,...cuerpo})}catch(e){if(este===chat){dice(manos.fallo(e),true);if(cuerpo.sello)plan=null}}
  ocupado=false;
  if(este!==chat||!d)return;
  if(!x){lado();return}
  if(cuerpo.marca===abierta)abierta='';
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
  $('inArchiva').onclick=()=>haz({hace:'archiva'});
  $('inCarpeta').onclick=()=>haz({hace:'abre_archivado'});
  $('inTrae').onclick=()=>haz({hace:'trae'});
  $('inDeshaz').onclick=()=>haz({hace:'deshaz'});
  $('inConLogo').onchange=()=>haz({hace:'logo',pon:$('inConLogo').checked});
  $('inVerChat').onclick=()=>{$('inDice').hidden=true;ve('chat')};
}
return Object.freeze({arranca,pinta,fuera,ve,turno});
})();
