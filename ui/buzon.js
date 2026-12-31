'use strict';
/* Las cuentas de correo, de que empresa es cada una y su firma, en Ajustes.
     LivBuzon.conecta(manos)   una vez, con lo que presta el puente
     LivBuzon.pide()           poner la primera, o lo que se puede cambiar si ya hay
     LivBuzon.pie(caja, cuenta)  ensenar ahi la firma con que sale un correo de esa cuenta */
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
const vistas=new Map();                 // por cuenta, la direccion (blob:) de la imagen de firma que se esta ensenando
function suelta(cual){if(vistas.has(cual)){try{URL.revokeObjectURL(vistas.get(cual))}catch(e){}vistas.delete(cual)}}
const cuentas=()=>{const c=m.estado().correo;return !c||!c.puesta?[]:c.cuentas||[c]};
const compartida=()=>{const e=m.estado();return !!(e.nube||e.enlace&&e.enlace.lista)};
// La firma con que saldra un correo, tal cual, donde se escribe o se aprueba. Si esa cuenta no tiene y otra si, se dice:
// es lo que se olvida. Se rehace solo si es otra.
let puestas=0;
function pie(caja,cuenta){
  const todas=cuentas(), c=todas.find(x=>x.direccion===cuenta)||(cuenta?null:todas[0]), f=c&&c.firma, clave=JSON.stringify([c&&c.direccion,f,puestas]);
  if(caja.puesta===clave)return caja;
  caja.puesta=clave;
  caja.classList.add('pie-firma');
  const dice=document.createElement('small');
  caja.hidden=!c||!f&&!todas.some(x=>x.firma);
  if(caja.hidden){caja.replaceChildren();return caja}
  if(!f){dice.textContent='Sin imagen de firma: '+c.direccion+' no tiene. Se pone en Ajustes, «Correo y firma».';caja.replaceChildren(dice);return caja}
  const img=document.createElement('img');
  dice.textContent='Al pie va tu firma';
  img.alt='Tu firma';img.style.maxWidth='min(100%, '+f.muestra+'px)';
  caja.replaceChildren(dice,img);
  m.pide('correo_firma_ve',todas.length>1?{cuenta:c.direccion}:{}).then(r=>r.blob()).then(b=>{
    const url=URL.createObjectURL(b);
    img.onload=()=>{try{URL.revokeObjectURL(url)}catch(e){}};
    img.src=url;
  }).catch(()=>{if(caja.puesta!==clave)return;caja.puesta='';img.remove();dice.textContent='Al pie va tu firma, pero ahora no la puedo enseñar.'});
  return caja;
}
function cajaFirma(cuenta){
  const de=cuentas().length>1?{cuenta}:{};
  const suya=()=>(cuentas().find(c=>c.direccion===cuenta)||{}).firma;
  const caja=document.createElement('div');
  caja.className='firma';
  const elige=document.createElement('input');
  elige.type='file';elige.accept='image/png,image/jpeg,image/gif,image/webp,image/bmp';elige.hidden=true;
  elige.setAttribute('aria-label','Imagen de firma');
  let vez=0;
  const pinta=async(dicho='')=>{
    const mio=++vez, f=suya();
    const dice=document.createElement('p'), pon=document.createElement('button');
    pon.type='button';pon.textContent=f?'cambiar la imagen':'poner imagen de firma';
    pon.onclick=()=>elige.click();
    if(!f){
      suelta(cuenta);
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
        try{m.cambia(await m.dame('correo_firma',{ancho:queda,...de}))}catch(err){m.fallo(err)}
        pinta();
      };
      tallas.append(b);
    }
    const quita=document.createElement('button');
    quita.type='button';quita.textContent='quitar la imagen';
    quita.onclick=async()=>{
      try{m.cambia(await m.dame('correo_firma',{quita:true,...de}))}catch(err){m.fallo(err)}
      pinta();
    };
    caja.replaceChildren(dice,img,tallas,pon,quita,elige);
    try{
      const blob=await(await m.pide('correo_firma_ve',de)).blob();
      if(mio!==vez)return;
      suelta(cuenta);
      vistas.set(cuenta,URL.createObjectURL(blob));
      img.src=vistas.get(cuenta);
    }catch(err){if(mio===vez)dice.textContent='La imagen de la firma no se puede leer: ponla otra vez.'}
  };
  elige.onchange=async()=>{
    const archivo=elige.files&&elige.files[0];
    elige.value='';
    if(!archivo)return;
    await pinta('Preparando la imagen…');
    let dicho='';
    puestas++;
    try{
      const lista=await paraFirma(archivo);
      m.cambia(await(await m.pide('correo_firma',lista,'application/octet-stream',de.cuenta?{'X-Cuenta':encodeURIComponent(cuenta)}:{})).json());
    }catch(err){dicho='No se ha puesto: '+m.sinCodigo(err)}
    pinta(dicho);
  };
  pinta();
  // Puede haber cambiado en otro aparato desde que se abrio esta ventana.
  if(compartida())m.dame('correo_firma',{}).then(e=>{const era=JSON.stringify(m.estado().correo);m.cambia(e);if(JSON.stringify(e.correo)!==era)pinta()}).catch(()=>{});
  return caja;
}

// Avisar cuando llega un correo. El PC y el servidor lo deciden cada uno por su lado.
function cajaAvisa(){
  const fila=document.createElement('label'), si=document.createElement('input'), nube=m.estado().nube;
  si.type='checkbox';si.checked=m.estado().correo.avisa!==false;
  si.onchange=async()=>{si.disabled=true;try{m.cambia(await m.dame('correo_avisa',{avisa:si.checked}))}catch(err){si.checked=!si.checked;m.fallo(err)}finally{si.disabled=false}};
  fila.className='bz-avisa';
  fila.append(si,nube?' Avisarme en la tablet y el celular cuando llegue un correo':' Avisarme en este PC cuando llegue un correo');
  return fila;
}

// Una cuenta puesta: cual es, de que empresa y su firma. Con varias, de la empresa sale desde cual se escribe.
function cajaCuenta(c,rehaz){
  const caja=document.createElement('div'), titulo=document.createElement('p'), fuerte=document.createElement('b');
  const correo=m.estado().correo, empresas=correo.empresas||[], quita=document.createElement('button');
  caja.className='bz-cuenta';
  if(c.empresa){const p=document.createElement('i');p.className='em-punto';p.setAttribute('data-color',String(c.empresa.color));titulo.append(p,' ')}
  fuerte.textContent=c.direccion;
  titulo.append(fuerte);
  caja.append(titulo);
  if(empresas.length){
    const fila=document.createElement('label'), sel=document.createElement('select'), dice=document.createElement('span');
    const una=(valor,texto)=>{const o=document.createElement('option');o.value=valor;o.textContent=texto;return o};
    dice.textContent='Es de';
    sel.append(una('','Sin decir'),...empresas.map(e=>una(e.id,e.nombre)));
    sel.value=c.empresa?c.empresa.id:'';
    sel.setAttribute('aria-label','De qué empresa es '+c.direccion);
    sel.onchange=async()=>{
      try{m.cambia(await m.dame('correo_empresa',{cuenta:c.direccion,empresa:sel.value}))}catch(err){m.fallo(err)}
      rehaz();
    };
    fila.className='bz-de';
    fila.append(dice,sel);
    caja.append(fila);
  }
  quita.type='button';quita.textContent='quitar esta cuenta';
  quita.onclick=async()=>{
    quita.disabled=true;
    try{m.cambia(await m.dame('correo_quita',{cuenta:c.direccion}));m.pintaEstado();LivAdjuntos.mira();LivAjustes.dice('He quitado '+c.direccion+' de LIV. En tu buzón no cambia nada.','hace')}
    catch(err){m.fallo(err)}
    finally{quita.disabled=false}
    rehaz();
  };
  caja.append(cajaFirma(c.direccion),quita);
  return caja;
}
function pideCorreo(otra){
  const vieja=$('buzon');
  if(vieja)vieja.remove();
  for(const cual of [...vistas.keys()])suelta(cual);
  const puesto=!otra&&m.estado().correo&&m.estado().correo.puesta;
  const caja=document.createElement('form');
  caja.className='llave';caja.id='buzon';
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  const cierra=()=>LivAjustes.quita(caja,!!otra);
  const deja=document.createElement('button');
  deja.type='button';deja.textContent='cerrar';deja.className='sobra';deja.onclick=cierra;
  if(puesto&&cuentas().length>1){
    const correo=m.estado().correo, sin=(correo.empresas||[]).length&&cuentas().some(c=>!c.empresa);
    fuerte.textContent='Tienes '+cuentas().length+' cuentas.';
    texto.append(fuerte,' Cada una tiene su bandeja y su firma. Una respuesta sale siempre desde la cuenta que recibió el correo; uno nuevo, desde la de la empresa del proyecto. '
      +'Si no está claro, LIV te lo pregunta, y la tarjeta te enseña desde cuál sale antes de tu clic.'
      +(!(correo.empresas||[]).length?' Para que sepa de qué empresa es cada una, pon tus empresas en «Proyectos», con «Separar por empresa».':sin?' Di de qué empresa es la que falta.':''));
    caja.append(texto,cajaAvisa(),...cuentas().map(c=>cajaCuenta(c,()=>LivAjustes.quita(caja,true))),...masCuentas(),deja);
    LivAjustes.pon(caja);
    return;
  }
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
    caja.append(texto,cajaAvisa(),cajaFirma(m.estado().correo.direccion),quita,...masCuentas(),deja);
    LivAjustes.pon(caja);
    return;
  }
  fuerte.textContent=otra?'Pon la otra cuenta.':'Pon tu correo.';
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
        imap:entra.hidden?'':entra.value,smtp:sale.hidden?'':sale.value,...(otra?{otra:true}:{})}));
      clave.value='';
      LivAjustes.quita(caja,true);m.aviso();m.pintaEstado();
      LivAjustes.dice(otra?'Ya tengo las dos: he entrado a leer y a enviar.'.replace('las dos',cuentas().length>2?'las '+cuentas().length:'las dos')
        +(m.estado().enlace&&m.estado().enlace.lista?' Para tenerla en la tablet y el celular, manda otra vez tus claves al servidor, en Ajustes, «Nube y tablet».':'')
        :'Correo puesto: he entrado a leer y a enviar. Ya puedes preguntarme qué correo tienes.','hace');
      LivAdjuntos.mira();
    }catch(err){m.fallo(err)}
    finally{boton.disabled=false;boton.textContent='entrar y guardar'}
  };
  LivAjustes.pon(caja);
  direccion.focus();
}

// Poner otra, si cabe.
function masCuentas(){
  if(cuentas().length>=(m.estado().correo.caben||1))return [];
  const mas=document.createElement('button');
  mas.type='button';mas.className='bz-mas';mas.textContent='añadir otra cuenta';
  mas.onclick=()=>pideCorreo(true);
  return [mas];
}

return { conecta, pide: () => pideCorreo(false), paraFirma, pie };
})();
