'use strict';
/* La cuenta de correo y la imagen de la firma, en Ajustes.
     LivBuzon.conecta(manos)   una vez, con lo que presta el puente
     LivBuzon.pide()           ponerla, o lo que se puede cambiar si ya esta puesta */
const LivBuzon = (() => {
const $ = id => document.getElementById(id);
let m = null;
function conecta(manos){ m = manos; }

// ───── El correo ───────────────────────────────────────────────────
// La cuenta se pone aqui, nunca hablando: la contrasena no pasa por Claude ni por
// el microfono. Va de esta ventana a LIV, que entra de verdad antes de guardarla.
const CORREOS_SABIDOS=/@(gmail\.com|googlemail\.com|yahoo\.[a-z.]+|ymail\.com|rocketmail\.com|icloud\.com|me\.com|mac\.com)$/i;
// ───── La imagen de la firma ──────────────────────────────────────────
// Se rehace aqui antes de guardarla: mas pequena (viaja en cada correo) y sin los datos que una foto lleva
// escondidos (donde y con que se hizo). Un GIF pequeno pasa tal cual, por si se mueve.
const FIRMA_PESO=1024*1024, FIRMA_ANCHO=1600, FIRMA_TALLAS=[['pequeña',240],['mediana',400],['grande',640],['muy grande',800]];
async function paraFirma(archivo){
  if(archivo.type==='image/gif'&&archivo.size<=FIRMA_PESO)return archivo;
  let dibujo;
  try{dibujo=await createImageBitmap(archivo)}
  catch(e){throw Error('Eso no es una imagen que pueda usar de firma. Vale un PNG o un JPG.')}
  const pinta=(lienzo,tipo,calidad)=>new Promise(listo=>lienzo.toBlob(listo,tipo,calidad));
  let escala=Math.min(1,FIRMA_ANCHO/dibujo.width);
  for(let vuelta=0;vuelta<6;vuelta++,escala*=.75){
    const lienzo=document.createElement('canvas');
    lienzo.width=Math.max(1,Math.round(dibujo.width*escala));
    lienzo.height=Math.max(1,Math.round(dibujo.height*escala));
    const pincel=lienzo.getContext('2d');
    pincel.drawImage(dibujo,0,0,lienzo.width,lienzo.height);
    // ¿Tiene partes transparentes? Entonces PNG; si no, lo que menos pese entre PNG y JPG.
    const puntos=pincel.getImageData(0,0,lienzo.width,lienzo.height).data;
    let hueca=false;
    for(let i=3;i<puntos.length;i+=4)if(puntos[i]<250){hueca=true;break}
    const png=await pinta(lienzo,'image/png');
    let mejor=png;
    if(!hueca){
      const jpg=await pinta(lienzo,'image/jpeg',.9);
      if(jpg&&(!png||jpg.size<png.size))mejor=jpg;
    }
    if(mejor&&mejor.size<=FIRMA_PESO)return mejor;
  }
  throw Error('No he podido dejar esa imagen en menos de 1 MB. Prueba con una más pequeña.');
}
let firmaVista='';                     // la direccion (blob:) de la imagen de firma que se esta ensenando
function sueltaFirmaVista(){if(firmaVista){try{URL.revokeObjectURL(firmaVista)}catch(e){}firmaVista=''}}
const compartida=()=>{const e=m.estado();return !!(e.nube||e.enlace&&e.enlace.lista)};
function cajaFirma(){
  const caja=document.createElement('div');
  caja.className='firma';
  const elige=document.createElement('input');
  elige.type='file';elige.accept='image/png,image/jpeg,image/gif,image/webp,image/bmp';elige.hidden=true;
  elige.setAttribute('aria-label','Imagen de firma');
  let vez=0;
  const pinta=async(dicho='')=>{
    const mio=++vez, f=m.estado().correo&&m.estado().correo.firma;
    const dice=document.createElement('p'), pon=document.createElement('button');
    pon.type='button';pon.textContent=f?'cambiar la imagen':'poner imagen de firma';
    pon.onclick=()=>elige.click();
    if(!f){
      sueltaFirmaVista();
      dice.textContent=dicho||'Firma: sin imagen. Puedes poner una —tu logo, tu firma escaneada— y la pondré al pie de cada correo que envíe por ti.';
      caja.replaceChildren(dice,pon,elige);
      return;
    }
    dice.textContent=dicho||'Firma: esta imagen va al pie de cada correo que envío por ti, a '+f.muestra+' píxeles de ancho ('+f.peso+'). '+(compartida()?'Es la misma en tu PC, la tablet y el celular.':'Se guarda en LIV.')
      +(!dicho&&f.muestra>f.ancho?' La imagen mide '+f.ancho+': a este tamaño puede verse borrosa. Si la tienes más grande, cámbiala.':'');
    const img=document.createElement('img');
    img.alt='Tu imagen de firma';img.width=f.muestra;
    const tallas=document.createElement('div');
    tallas.className='anchos';
    // Solo las tallas que la imagen da de si: se estira como mucho al doble.
    for(const [nombre,ancho] of FIRMA_TALLAS.filter(([,ancho],i)=>ancho<=f.ancho*2||i===0)){
      const b=document.createElement('button'), queda=Math.min(ancho,f.ancho*2);
      b.type='button';b.textContent=nombre;b.title=queda+' píxeles de ancho';
      if(f.muestra===queda)b.className='anchoactivo';
      b.onclick=async()=>{
        try{m.cambia(await m.dame('correo_firma',{ancho:queda}))}catch(err){m.fallo(err)}
        pinta();
      };
      tallas.append(b);
    }
    const quita=document.createElement('button');
    quita.type='button';quita.textContent='quitar la imagen';
    quita.onclick=async()=>{
      try{m.cambia(await m.dame('correo_firma',{quita:true}))}catch(err){m.fallo(err)}
      pinta();
    };
    caja.replaceChildren(dice,img,tallas,pon,quita,elige);
    try{
      const blob=await(await m.pide('correo_firma_ve',{})).blob();
      if(mio!==vez)return;
      sueltaFirmaVista();
      firmaVista=URL.createObjectURL(blob);
      img.src=firmaVista;
    }catch(err){if(mio===vez)dice.textContent='La imagen de la firma no se puede leer: ponla otra vez.'}
  };
  elige.onchange=async()=>{
    const archivo=elige.files&&elige.files[0];
    elige.value='';
    if(!archivo)return;
    await pinta('Preparando la imagen…');
    let dicho='';
    try{
      const lista=await paraFirma(archivo);
      m.cambia(await(await m.pide('correo_firma',lista,'application/octet-stream')).json());
    }catch(err){dicho='No se ha puesto: '+m.sinCodigo(err)}
    pinta(dicho);
  };
  pinta();
  // Puede haber cambiado en otro aparato desde que se abrio esta ventana.
  if(compartida())m.dame('correo_firma',{}).then(e=>{const era=JSON.stringify(m.estado().correo);m.cambia(e);if(JSON.stringify(e.correo)!==era)pinta()}).catch(()=>{});
  return caja;
}

function pideCorreo(){
  const vieja=$('buzon');
  if(vieja)vieja.remove();
  sueltaFirmaVista();
  const puesto=m.estado().correo&&m.estado().correo.puesta;
  const caja=document.createElement('form');
  caja.className='llave';caja.id='buzon';
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  const cierra=()=>LivAjustes.quita(caja);
  const deja=document.createElement('button');
  deja.type='button';deja.textContent='cerrar';deja.className='sobra';deja.onclick=cierra;
  if(puesto){
    fuerte.textContent='Correo puesto: '+m.estado().correo.direccion+'.';
    texto.append(fuerte,' LIV puede mirarlo, leerlo y prepararte respuestas. Enviar un correo espera siempre tu clic, '
      +'con el correo entero en la pantalla. Leer un correo es mandárselo a Claude.');
    const quita=document.createElement('button');
    quita.type='button';quita.textContent='quitar la cuenta';
    quita.onclick=async()=>{
      quita.disabled=true;
      try{m.cambia(await m.dame('correo_quita'));LivAjustes.quita(caja,true);m.pintaEstado();LivAdjuntos.mira();LivAjustes.dice('Cuenta de correo quitada de este PC.','hace')}
      catch(err){m.fallo(err)}
      finally{quita.disabled=false}
    };
    caja.append(texto,cajaFirma(),quita,deja);
    LivAjustes.pon(caja);
    return;
  }
  fuerte.textContent='Pon tu correo.';
  texto.append(fuerte,' LIV lo leerá y te preparará respuestas; ningún correo sale sin tu clic. Da igual con qué '
    +'programa lo leas (Outlook, el móvil, la web): LIV habla con el servidor de tu correo. Con un correo de tu '
    +'dominio o de tu empresa (Hostinger y parecidos) vale la contraseña de ese buzón. Con Gmail, Yahoo e iCloud no vale '
    +'la de siempre: hace falta una «contraseña de aplicación» (en Gmail, myaccount.google.com/apppasswords, con la '
    +'verificación en dos pasos activada). Se guarda cifrada y solo viaja a tu servidor de correo. '
    +'Las cuentas @outlook y @hotmail todavía no.');
  const campo=(tipo,pista,nombre)=>{
    const c=document.createElement('input');
    c.type=tipo;c.placeholder=pista;c.autocomplete='off';c.spellcheck=false;c.setAttribute('aria-label',nombre);
    return c;
  };
  const direccion=campo('email','tu dirección de correo','Dirección de correo');
  const clave=campo('password','contraseña del correo, o la de aplicación','Contraseña del correo');
  const nombre=campo('text','tu nombre, para firmar','Tu nombre');
  const entra=campo('text','servidor de entrada (IMAP), p. ej. imap.tuempresa.com','Servidor de entrada');
  const sale=campo('text','servidor de salida (SMTP), p. ej. smtp.tuempresa.com','Servidor de salida');
  // Los dos servidores solo hacen falta si el correo no es de los que LIV ya conoce. Quien tiene su
  // dominio en Hostinger no tiene por que saberse los nombres: un boton los pone.
  const hostinger=document.createElement('button');
  hostinger.type='button';hostinger.textContent='mi correo es de Hostinger';
  hostinger.onclick=()=>{entra.value='imap.hostinger.com';sale.value='smtp.hostinger.com';clave.focus()};
  const servidores=()=>{
    const propio=direccion.value.includes('@')&&!CORREOS_SABIDOS.test(direccion.value.trim());
    entra.hidden=sale.hidden=hostinger.hidden=!propio;
  };
  direccion.oninput=servidores;servidores();
  const boton=document.createElement('button');
  boton.type='submit';boton.textContent='entrar y guardar';
  caja.append(texto,direccion,clave,nombre,hostinger,entra,sale,boton,deja);
  caja.onsubmit=async e=>{
    e.preventDefault();
    boton.disabled=true;boton.textContent='entrando…';
    try{
      // LIV entra a leer y a enviar antes de guardar. Si no entra, el motivo sale aqui y no se guarda nada.
      m.cambia(await m.dame('correo_pon',{direccion:direccion.value,clave:clave.value,nombre:nombre.value,
        imap:entra.hidden?'':entra.value,smtp:sale.hidden?'':sale.value}));
      clave.value='';
      LivAjustes.quita(caja,true);m.aviso();m.pintaEstado();
      LivAjustes.dice('Correo puesto: he entrado a leer y a enviar. Ya puedes preguntarme qué correo tienes.','hace');
      LivAdjuntos.mira();
    }catch(err){m.fallo(err)}
    finally{boton.disabled=false;boton.textContent='entrar y guardar'}
  };
  LivAjustes.pon(caja);
  direccion.focus();
}

return { conecta, pide: pideCorreo };
})();
