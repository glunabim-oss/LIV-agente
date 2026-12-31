'use strict';
/* El sitio de trabajo (la pestana «Trabajar»): con que programa se esta, lo ultimo que se ve de el, lo que
   LIV ha hecho ahi, y las imagenes que se le mandan. Las imagenes valen en cualquier pestana: se pegan, se
   arrastran o se eligen, se ven encima de la barra de escribir y van con lo siguiente que se diga.

     LivTaller.arranca(manos)   una vez
     LivTaller.trae()           volver a pedir como esta
     LivTaller.recibe(archivos) imagenes para LIV; devuelve cuantas ha cogido
     LivTaller.listas()         cuando han terminado de subir
     LivTaller.van()            las que salen con este mensaje, para ensenarlas en el; dejan de estar puestas
     LivTaller.puestas()        cuantas hay puestas o subiendo */
const LivTaller=(()=>{
const $=id=>document.getElementById(id);
const crea=(tag,clase,texto)=>{const e=document.createElement(tag);if(clase)e.className=clase;if(texto!==undefined)e.textContent=texto;return e};
const LADO=2000, PESA=3*1024*1024, VALEN=['image/png','image/jpeg','image/webp','image/gif'];
// Por donde empezar en cada uno: lo que LIV puede hacer ahi de verdad.
const FRASES={
  revit:['¿Qué vista tengo abierta?','¿Qué tengo seleccionado?','Lista los ductos de esta vista con sus medidas'],
  autocad:['¿Qué capas tiene este dibujo?','¿Qué bloques hay y cuántos de cada uno?'],
  sketchup:['Enséñame el modelo','¿Qué medidas tiene lo que he seleccionado?'],
  blender:['Enséñame cómo va la escena','¿Qué objetos hay?'],
  openbim:['Busca los choques entre los ductos y la estructura','¿Qué ha cambiado entre las dos últimas entregas?'],
  cype:['Contrasta los ductos de este IFC con GELA','¿Qué cargas trae cada recinto?'],
  edificius:['Mira si la red de este IFC está entera'],
  gela:['¿Qué proyectos tengo en GELA?','Calcula este tramo de ducto'],
  monday:['¿Qué tengo pendiente en Monday?'],
  dalux:['¿Qué incidencias hay abiertas en la obra?'],
  bimcollab:['¿Qué incidencias tengo asignadas?'],
};
const ESPERA=window.LIV_ESPERA||1500;
const COMO={mira:'miró',cambia:'cambió',script:'script'};
let manos=null, vista=null, pedido=0, foto={n:0,url:''};
const puestas=[];                                  // {n,nombre,url}, en el orden en que se pusieron
const idas=new Map();                              // las que ya salieron, por si el turno falla y vuelven
let suben=[], turno=Promise.resolve(), subiendo=0, cobra=false;              // cobra: hay un tablero de Monday donde registrar pagos

/* ---------- las imagenes ---------- */
const deFoto=a=>/^image\//.test((a&&a.type)||'')&&!/svg/.test(a.type);
// Un Word, un Excel, un PDF: se guarda en este PC y LIV lo abre si hace falta. Una carpeta soltada llega sin tipo ni extension.
const dePapel=a=>!deFoto(a)&&/\.[a-z0-9]{2,5}$/i.test((a&&a.name)||'')&&!!(manos.papeles&&manos.papeles());
// Mas pequena si hace falta: lo que Claude mira no gana con mas de 2000 puntos, y tarda y cuesta mas.
async function prepara(archivo){
  if(VALEN.includes(archivo.type)&&archivo.type==='image/gif')return archivo;
  let dibujo;
  try{dibujo=await createImageBitmap(archivo)}
  catch(e){throw Error('No he podido abrir «'+(archivo.name||'la imagen')+'».')}
  const k=Math.min(1,LADO/Math.max(dibujo.width,dibujo.height));
  if(k===1&&archivo.size<=PESA&&VALEN.includes(archivo.type)){dibujo.close();return archivo}
  const lienzo=document.createElement('canvas');
  lienzo.width=Math.max(1,Math.round(dibujo.width*k));lienzo.height=Math.max(1,Math.round(dibujo.height*k));
  const pincel=lienzo.getContext('2d');
  pincel.fillStyle='#fff';pincel.fillRect(0,0,lienzo.width,lienzo.height);
  pincel.drawImage(dibujo,0,0,lienzo.width,lienzo.height);
  dibujo.close();
  // Un plano o una captura, en PNG, que no emborrona las lineas; si asi pesa demasiado, en JPG.
  const saca=(tipo,calidad)=>new Promise(r=>lienzo.toBlob(r,tipo,calidad));
  let sale=await saca('image/png');
  if(!sale||sale.size>PESA)sale=await saca('image/jpeg',.9);
  if(!sale)throw Error('No he podido preparar la imagen.');
  return sale;
}
function recibe(archivos){
  const van=[...(archivos||[])].filter(a=>deFoto(a)||dePapel(a));
  for(const a of van){
    if(!deFoto(a)){
      subiendo++;
      const antes=turno;
      const sube=(async()=>{
        await antes;
        try{puestas.push({n:(await manos.subePapel(a)).n,nombre:a.name,papel:true})}
        catch(e){manos.fallo(e)}
        finally{subiendo--;pintaPuestas()}
      })();
      suben.push(sube);turno=sube;
      sube.then(()=>{suben=suben.filter(x=>x!==sube)});
      continue;
    }
    subiendo++;
    // Se preparan a la vez, pero suben de una en una: asi quedan en el orden en que se pusieron, y «la primera» es la primera.
    const hecha=prepara(a), antes=turno;
    hecha.catch(()=>{});
    const sube=(async()=>{
      await antes;
      try{
        const lista=await hecha, nombre=a.name&&!/^image\.png$/i.test(a.name)?a.name:'captura '+(idas.size+puestas.length+1);
        const r=await manos.sube(lista,nombre);
        cobra=!!r.cobra;
        puestas.push({n:r.n,nombre,url:URL.createObjectURL(lista)});
      }catch(e){manos.fallo(e)}
      finally{subiendo--;pintaPuestas()}
    })();
    suben.push(sube);turno=sube;
    sube.then(()=>{suben=suben.filter(x=>x!==sube)});
  }
  if(van.length)pintaPuestas();
  return van.length;
}
const listas=()=>Promise.all(suben);
function pintaPuestas(){
  const caja=$('imagenes');
  caja.hidden=!puestas.length&&!subiendo;
  caja.replaceChildren(...puestas.map(f=>{
    const una=crea('span','una'), img=crea('img'), fuera=crea('button',undefined,'×');
    if(f.papel){una.className='una papel';una.title=f.nombre}
    else{img.src=f.url;img.alt=f.nombre}
    fuera.type='button';fuera.title='Quitar «'+f.nombre+'»';
    fuera.setAttribute('aria-label',fuera.title);
    fuera.onclick=async()=>{
      const i=puestas.indexOf(f);
      if(i>=0)puestas.splice(i,1);
      pintaPuestas();
      try{await(f.papel?manos.quitaPapel(f.n):manos.quita(f.n))}catch(e){manos.fallo(e)}
      if(f.url)URL.revokeObjectURL(f.url);
    };
    una.append(f.papel?crea('span','',f.nombre):img,fuera);
    return una;
  }));
  if(subiendo)caja.append(crea('span','sube','subiendo…'));
  // El comprobante que llega por WhatsApp: de la captura a su tarjeta, sin tener que explicarlo.
  else if(cobra&&puestas.some(f=>!f.papel)){
    const b=crea('button','co-pego','Registrar este pago');
    b.type='button';b.title='Leo la captura y te preparo el cambio en Monday. No cambia nada hasta que lo apruebes';
    b.onclick=async()=>{b.disabled=true;try{await manos.paga();van()}catch(e){b.disabled=false;manos.fallo(e)}};
    caja.append(b);
  }
}
function van(){
  const salen=puestas.splice(0);
  for(const f of salen)if(!f.papel)idas.set(f.n,f);
  if(salen.length)pintaPuestas();
  return salen;
}

/* ---------- el programa ---------- */
async function trae(cuerpo={}){
  const este=++pedido, suyo=manos.chat?manos.chat():'';
  let d;
  try{d=await manos.pide(cuerpo)}catch(e){if(cuerpo.programa!==undefined)manos.fallo(e);return}
  if(este!==pedido||!d||!d.programas)return;
  vista=d;
  // Un turno que fallo devuelve sus imagenes: siguen puestas.
  for(const {n} of d.imagenes||[])if(idas.has(n)&&!puestas.some(f=>f.n===n)){puestas.push(idas.get(n));idas.delete(n)}
  pintaPuestas();
  pinta();
  if(manos.planos)manos.planos(d.planos);
  if(manos.ahora)manos.ahora(d,suyo);
  if(manos.informe)manos.informe(d.informe,suyo);
}
function pinta(){
  const lista=$('tPrograma'), p=vista.programas.find(x=>x.id===vista.elegido);
  const grupo=(rotulo,filas)=>{
    if(!filas.length)return null;
    const g=crea('optgroup');g.label=rotulo;
    for(const f of filas){const o=crea('option',undefined,f.nombre);o.value=f.id;g.append(o)}
    return g;
  };
  const ninguno=crea('option',undefined,'Ninguno en concreto');ninguno.value='';
  lista.replaceChildren(...[ninguno,grupo('Conectados',vista.programas.filter(x=>x.estado==='puesta')),
    grupo('Sin conectar',vista.programas.filter(x=>x.estado!=='puesta'))].filter(Boolean));
  lista.value=vista.elegido||'';
  const lista_ya=p&&p.estado==='puesta'&&!p.cerrado;
  $('tEstado').className='como'+(lista_ya?' bien':p?' falta':'');
  $('tEstado').textContent=!p?'Elige uno y no tendrás que decirme en cuál en cada orden.'
    :lista_ya?'Conectado. Lo que cambie en '+p.nombre+' te lo enseño antes, y espera tu clic.'
    :p.estado==='puesta'?p.dice:p.estado==='yendo'?'Conectando con '+p.nombre+'…'
    :otra_no(p)?p.dice:p.nombre+' aún no está conectado a LIV.';
  // Conectado una vez, pero ahora no contesta: se vuelve a probar aqui mismo, sin ir a Conexiones.
  const otra=!!p&&(p.estado==='puesta'&&!!p.cerrado||p.estado==='yendo'&&vuelve);
  $('tConecta').hidden=!p||p.estado==='puesta'&&!p.cerrado;
  $('tConecta').disabled=!!p&&p.estado==='yendo'&&vuelve;
  if(p)$('tConecta').textContent=otra?(p.estado==='yendo'?'Conectando…':'Reconectar'):'Conectar '+p.nombre;
  $('tFrases').replaceChildren(...(p&&p.estado==='puesta'?FRASES[p.id]||[]:[]).map(f=>{
    const b=crea('button',undefined,f);b.type='button';b.onclick=()=>manos.di(f);return b}));
  $('tMira').hidden=!(p&&p.id==='sketchup'&&p.estado==='puesta');
  pintaVista();
  $('tHecho').hidden=!!vista.chat||!(vista.actos||[]).length;       // en un chat, sus pasos van en «Actividad»
  $('tActos').replaceChildren(...(vista.actos||[]).map(a=>{
    const li=crea('li',a.bien?'':'mal');
    li.append(crea('span','que',a.accion.replace(/_/g,' ')),crea('em',undefined,(a.bien?COMO[a.como]||'':'falló')+' · '+a.cuando));
    return li;
  }));
}
async function pintaVista(){
  const w=vista.vista;
  $('tVista').hidden=!w;
  if(w)$('tVistaDe').textContent=deQue(w);
  if(!w||foto.n===w.n)return;
  foto.n=w.n;
  let url;
  try{url=await manos.foto(w.n)}catch(e){$('tVista').hidden=true;foto.n=0;return}
  if(foto.n!==w.n){URL.revokeObjectURL(url);return}
  if(foto.url)URL.revokeObjectURL(foto.url);
  foto.url=url;
  $('tFoto').src=$('tFotoGrande').src=url;$('tFoto').alt='Lo último que ha enseñado '+w.programa;
}
// De que es la imagen: el boceto mientras lo hace, o el modelo de verdad y a que hora.
function deQue(w){
  if(w.programa!=='SketchUp')return 'Lo que se ve';
  return w.accion==='boceto'?'El boceto, como va quedando':'Tu SketchUp, a las '+new Date(w.n).toLocaleTimeString('es',{hour:'2-digit',minute:'2-digit'});
}
let mirando=false;
async function mira(callada){
  if(mirando)return;
  mirando=true;$('tMira').disabled=true;$('tMira').textContent='Mirando…';
  try{await manos.mira();await trae()}
  catch(e){if(!callada)manos.fallo(e)}
  finally{mirando=false;$('tMira').disabled=false;$('tMira').textContent='Ver mi SketchUp ahora'}
}
// Volver a probar un programa que no contestaba. Se mira cada poco hasta que diga si si o si no.
let vuelve=false;
const otra_no=p=>p.estado==='fallo';                    // lo ha intentado y no: se dice por qué
async function reconecta(cual){
  if(vuelve)return;
  vuelve=true;$('tConecta').disabled=true;$('tConecta').textContent='Conectando…';
  try{
    await manos.reconecta(cual);
    for(let n=0;n<40;n++){
      await trae();
      const p=vista&&vista.programas.find(x=>x.id===cual);
      if(!p||p.estado!=='yendo'||vista.elegido!==cual)break;
      await new Promise(r=>setTimeout(r,ESPERA));
    }
  }catch(e){manos.fallo(e)}
  finally{vuelve=false;if(vista)pinta()}
}
function arranca(m){
  manos=m;
  $('tPrograma').onchange=()=>trae({programa:$('tPrograma').value});
  $('tAmplia').onclick=()=>grande($('tFoto').src,'Lo que ha enseñado el programa');
  $('tEncoge').onclick=()=>$('tGrande').close();
  $('tMira').onclick=()=>mira();
  $('tConecta').onclick=()=>{
    const p=vista&&vista.programas.find(x=>x.id===vista.elegido);
    if(!p)return;
    if(p.estado==='puesta')reconecta(p.id);else manos.conecta(p.id);
  };
  $('ponImagen').onclick=()=>$('eligeImagen').click();
  $('eligeImagen').onchange=()=>{const f=[...($('eligeImagen').files||[])];$('eligeImagen').value='';
    if(f.length&&!recibe(f))manos.fallo(Error(manos.papeles&&manos.papeles()?'Ese archivo no sé recibirlo.':'Aquí solo recibo imágenes. Los documentos, en la LIV de tu PC.'))};
  document.addEventListener('paste',e=>{
    // En un formulario, pegar es cosa del formulario; en la barra o en cualquier otro sitio, la imagen es para LIV.
    const en=e.target&&e.target.tagName;
    if(((en==='INPUT'||en==='TEXTAREA')&&e.target.id!=='dicho')||(e.target&&e.target.isContentEditable))return;
    const f=[...((e.clipboardData&&e.clipboardData.files)||[])];
    if(f.some(a=>deFoto(a)||dePapel(a))){e.preventDefault();recibe(f);manos.barra()}
  });
}
// Una imagen a todo lo que da la ventana.
function grande(url,dice){$('tFotoGrande').src=url;$('tFotoGrande').alt=dice;$('tGrande').showModal()}
// Desde la ficha de un programa: se le pide ahi mismo, con ese programa elegido y la conversacion delante.
async function di(cual,frase){await trae({programa:cual});manos.abre();manos.di(frase)}
return Object.freeze({arranca,trae,mira,di,prepara,grande,frases:cual=>FRASES[cual]||[],recibe,listas,van,puestas:()=>puestas.length+subiendo,papeles:()=>puestas.some(f=>f.papel)});
})();
