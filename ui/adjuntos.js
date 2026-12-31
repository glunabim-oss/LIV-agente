'use strict';
/* Lo que la persona adjunta al proximo correo: elegido con el boton o soltado en la ventana.
     LivAdjuntos.conecta(manos)   una vez, con lo que presta el puente
     LivAdjuntos.mira()           que hay puesto, preguntandoselo al servidor
     LivAdjuntos.pon(archivos), quita(n), puestos(), subiendo()
     LivAdjuntos.tira(caja, como) lo pinta ahi y lo mantiene al dia; devuelve como dejar de hacerlo
     LivAdjuntos.sobre(e), suelta(e)   arrastrar archivos por la ventana, y soltarlos */
const LivAdjuntos = (() => {
const $ = id => document.getElementById(id);
let m = null;
function conecta(manos){ m = manos; }

// ───── Lo que adjuntas al proximo correo ──────────────────────────────
// Los archivos los pones tu, aqui: con el boton o soltandolos en el panel de correo. Van en el proximo correo
// que apruebes (o que LIV deje en borradores) y solo en ese. El modelo sabe como se llaman; no los abre ni los pone.
let lleva={archivos:[],pesan:'',caben:'',sello:'',nota:''}, subiendo=0;
const tirasVivas=new Set();            // cada sitio donde se ven: el panel de correo y la caja de permiso de un correo
const pesoDe=n=>n>=1048576?(n/1048576).toFixed(1).replace('.',',')+' MB':Math.max(1,Math.round(n/1024))+' KB';
function pintaLleva(){for(const pinta of [...tirasVivas])pinta()}
async function miraLleva(){
  try{lleva=await m.dame('correo_bandeja',{})}catch(e){}
  pintaLleva();
}
async function adjunta(lista){
  const archivos=[...(lista||[])];
  if(!archivos.length)return;
  if(!m.hayCorreo()){m.aviso('Para adjuntar archivos, pon antes tu correo: botón «correo».');return}
  const mal=[];
  subiendo+=archivos.length;pintaLleva();
  for(const a of archivos){
    const nombre=a.name||'adjunto';
    try{
      // Lo que no cabe se dice sin mandarlo: un archivo enorme tardaria en subir para nada.
      if(lleva.tope&&a.size>lleva.tope-(lleva.usado||0))throw Error('«'+nombre+'» pesa '+pesoDe(a.size)+', y por correo caben '+lleva.caben+' entre todos los adjuntos.');
      lleva=await(await m.pide('correo_bandeja',a,'application/octet-stream',{'X-Nombre':encodeURIComponent(nombre)})).json();
    }catch(e){mal.push(m.sinCodigo(e))}
    subiendo--;pintaLleva();
  }
  if(mal.length)m.aviso('No se ha adjuntado: '+mal.join(' '),true);
}
async function quitaLleva(n){
  try{lleva=await m.dame('correo_bandeja',n===undefined?{todos:true}:{quita:n})}catch(e){m.fallo(e);return}
  pintaLleva();
}
// Una tira con lo que hay puesto, que se pinta sola cada vez que cambia. Devuelve como dejar de pintarla.
// `en`: el panel de correo, la hoja donde se escribe uno, o la caja que pide permiso.
function tiraLleva(caja,{en='panel',alPintar=()=>{}}={}){
  const elige=document.createElement('input');
  elige.type='file';elige.multiple=true;elige.hidden=true;
  elige.setAttribute('aria-label','Archivos para adjuntar');
  elige.onchange=()=>{const elegidos=[...(elige.files||[])];elige.value='';adjunta(elegidos)};
  let vista=false;
  const pinta=()=>{
    // Una caja que ya no esta en la ventana (se decidio, o se borro la conversacion) deja de pintarse.
    if(caja.isConnected)vista=true;
    else if(vista&&caja.isConnected===false){tirasVivas.delete(pinta);return}
    const hay=lleva.archivos.length, panel=en==='panel';
    // En la lista de correos solo sale si ya hay algo puesto: lo que has soltado ahi para que LIV lo mande.
    if(panel)caja.hidden=!m.hayCorreo()||!(hay||subiendo);
    const partes=[];
    if(hay||en==='caja'){
      const rotulo=document.createElement('b');
      rotulo.textContent=panel?'Para el próximo correo':'Tus adjuntos';
      partes.push(rotulo);
    }
    for(const a of lleva.archivos){
      const uno=document.createElement('span'), nombre=document.createElement('span'), fuera=document.createElement('button');
      uno.className='lleva-uno';
      uno.title=a.nombre+' · '+a.peso;
      nombre.textContent=a.nombre+' · '+a.peso;
      fuera.type='button';fuera.textContent='✕';fuera.title='No adjuntar «'+a.nombre+'»';
      fuera.setAttribute('aria-label','No adjuntar '+a.nombre);
      fuera.onclick=()=>quitaLleva(a.n);
      uno.append(nombre,fuera);
      partes.push(uno);
    }
    if(subiendo){
      const sube=document.createElement('span');
      sube.className='lleva-sube';sube.textContent=subiendo===1?'subiendo un archivo…':'subiendo '+subiendo+' archivos…';
      partes.push(sube);
    }
    const pon=document.createElement('button');
    pon.type='button';pon.className='lleva-pon';pon.textContent=hay?'Añadir otro':'Adjuntar archivos';
    pon.title='Elegir archivos de tu PC para adjuntar. También puedes soltarlos aquí.';
    pon.onclick=()=>elige.click();
    partes.push(pon);
    if(panel&&hay>1){
      const todos=document.createElement('button');
      todos.type='button';todos.className='lleva-pon';todos.textContent='Quitar todos';
      todos.onclick=()=>quitaLleva();
      partes.push(todos);
    }
    const nota=document.createElement('span');
    nota.className='lleva-nota';
    nota.textContent=panel
      ?(hay?(hay===1?'1 archivo':hay+' archivos')+' · '+lleva.pesan+' de '+lleva.caben+'. Dime a quién se lo mando: irán en ese correo.'
           :'')
      :hay?'Salen con este correo.':en==='hoja'?'O suéltalos aquí.':'Tú no has añadido ninguno. Puedes hacerlo antes de aprobar.';
    partes.push(nota,elige);
    caja.replaceChildren(...partes);
    alPintar();
  };
  tirasVivas.add(pinta);
  pinta();
  return ()=>{tirasVivas.delete(pinta)};
}
// Soltar archivos en la ventana: en el panel de correo, o con un correo esperando tu clic, se adjuntan. En cualquier
// otro sitio no hacen nada; sin esto el navegador abriria el archivo y LIV desapareceria de su ventana.
const traeArchivos=e=>!!(e.dataTransfer&&[...(e.dataTransfer.types||[])].includes('Files'));
// ¿Hay un correo esperando tu clic? Su caja de permiso lleva la tira de adjuntos.
const esperaUnCorreo=()=>[...$('hablado').children].some(c=>c.className==='permiso'&&[...c.children].some(k=>k.className==='lleva'));
const aceptaSueltos=()=>m.hayCorreo()&&(LivEscenas.cual()==='correo'||esperaUnCorreo());
function sobreLaVentana(e){
  if(!traeArchivos(e))return;
  e.preventDefault();
  // En el correo, lo que sueltas se adjunta; en cualquier otro sitio, una imagen es para que LIV la vea.
  e.dataTransfer.dropEffect='copy';
  document.body.classList.toggle('soltar',aceptaSueltos());
}
function sueltaEnLaVentana(e){
  if(!traeArchivos(e))return;
  e.preventDefault();
  document.body.classList.remove('soltar');
  if(!aceptaSueltos()){
    if(LivEscenas.cual()==='correo'&&!m.hayCorreo()){m.aviso('Para adjuntar archivos, pon antes tu correo: botón «correo».');return}
    if(LivTaller.recibe([...(e.dataTransfer.files||[])])){LivEscenas.escribir(true);return}
    m.aviso((m.estado()||{}).nube?'Aquí puedes soltar imágenes, para que las mire. Los documentos, en la LIV de tu PC.'
      :'Aquí puedes soltar imágenes y documentos, no carpetas.'+(m.hayCorreo()?' Para adjuntar un archivo a un correo, suéltalo en el panel de Correo.':''));
    return;
  }
  const archivos=[];
  let carpetas=0;
  const cosas=[...(e.dataTransfer.items||[])];
  for(const cosa of cosas){
    if(cosa.kind!=='file')continue;
    const entrada=cosa.webkitGetAsEntry?cosa.webkitGetAsEntry():null;
    if(entrada&&entrada.isDirectory){carpetas++;continue}
    const a=cosa.getAsFile();
    if(a)archivos.push(a);
  }
  if(!cosas.length)archivos.push(...(e.dataTransfer.files||[]));
  if(carpetas)m.aviso('Una carpeta no se puede adjuntar: comprímela en un ZIP y suelta el ZIP.',true);
  adjunta(archivos);
}

return { conecta, mira: miraLleva, pon: adjunta, quita: quitaLleva, puestos: () => lleva, subiendo: () => subiendo, sello: () => lleva.sello || '', tira: tiraLleva, sobre: sobreLaVentana, suelta: sueltaEnLaVentana };
})();
