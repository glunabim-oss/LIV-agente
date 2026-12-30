'use strict';
/* Como oye y como habla LIV, en Ajustes: el modo, el ritmo, y que voz (la del navegador, la del PC o la de ElevenLabs).
   Aqui se elige; hablar es cosa del puente, que presta con que probarlas.
     LivVoces.conecta(manos)   una vez
     LivVoces.pide()           el formulario
     LivVoces.prueba(voz)      una frase corta con una voz de ElevenLabs */
const LivVoces = (() => {
const $ = id => document.getElementById(id);
let m = null;
function conecta(manos){ m = manos; }

// ───── Como oye y habla: en linea o en este PC ─────────────────────
// Se pregunta la primera vez, y el boton «voz» deja cambiarlo. No se elige por
// la persona: en linea su voz pasa por un servicio de fuera, y eso lo decide ella.
function pideModo(){
  const vieja=$('modos');
  if(vieja)vieja.remove();
  const caja=document.createElement('div');
  caja.className='llave';caja.id='modos';
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  fuerte.textContent='¿Cómo quieres que te escuche y te hable?';
  texto.append(fuerte,' «En línea» usa la voz y el reconocimiento del navegador: no instala nada, no carga el PC '
    +'y responde al momento; lo que dices pasa por el servicio de voz del navegador ('+(m.estado().nube?'el de Google, en Chrome':'el de Microsoft, en Edge')+'). '
    +(m.estado().nube?'':'«En este PC» no saca tu voz de la máquina, pero instala de 1 a 9 GB y usa el procesador o la gráfica: va más lenta y pesada.')
    // La primera pregunta va sola, con lo que es gratis. Lo de pago se ofrece despues, con el boton «voz».
    +(m.estado().modo?' «Fluida» es una conversación de verdad: puedes interrumpirla hablando. Piensa y trabaja Claude, como siempre; ElevenLabs, con tu clave, '
      +'pone el oído (unos 0,22 $ por hora de micrófono abierto) y la voz. Lo que dices pasa por sus servidores.':''));
  caja.append(texto);
  for(const [modo,nombre] of [['linea','rápida · en línea'],...(m.estado().nube?[]:[['local','privada · en este PC']]),
      ...(m.estado().modo?[['fluida','fluida · se puede interrumpir']]:[])]){
    const b=document.createElement('button');
    b.type='button';b.textContent=nombre+(m.estado().modo===modo?' ✓':'');
    b.onclick=async()=>{
      if(m.ocupada()||m.viva()||m.abriendo()){m.aviso('Espera a que termine lo que estoy haciendo.');return}
      try{m.cambia(await m.dame('modo',{modo}))}catch(e){m.fallo(e);return}
      LivAjustes.quita(caja,true);
      m.otroOido();m.olvidaAviso();
      m.aviso();
      m.pintaEstado();
      if(modo==='fluida'){
        if(m.estado().fluida.clave)LivAjustes.dice('Conversación fluida. Pulsa el micrófono y háblame; puedes interrumpirme cuando quieras.','hace');
        else pideModo();                       // falta la clave de ElevenLabs: se pide aqui mismo
        return;
      }
      LivAjustes.dice(modo==='linea'?'Te escucho y te hablo en línea. Ya puedes hablarme.'
        :'Te escucho y te hablo con este PC.'+(m.estado().oido.listo?' Ya puedes hablarme.':''),'hace');
      // En este PC los motores se cargan ahora: se dice mientras dura. En linea no hay nada que cargar.
      if(modo==='local'){if(m.instalando())m.sigueInstalacion();else m.esperaVoz()}
    };
    caja.append(b);
  }
  // La voz profesional se ofrece una vez elegido el modo: la primera pregunta, sola.
  if(m.esFluida()){
    // En este modo el oido y la voz son los de ElevenLabs: solo cuentan el ritmo y la clave.
    vozRitmo(caja);
    vozPro(caja);
  }
  if(m.estado().modo&&!m.esFluida()){
    vozRitmo(caja);
    vozGratis(caja);
    vozMia(caja);
    vozPro(caja);
  }
  if(m.estado().modo){
    const cierra=document.createElement('button');
    cierra.type='button';cierra.textContent='cerrar';cierra.className='sobra';
    cierra.onclick=()=>LivAjustes.quita(caja);
    caja.append(cierra);
  }
  LivAjustes.pon(caja);
}
// A que ritmo hablo. Vale para cualquier voz: la del navegador, la del PC o la profesional.
const comoSuena=v=>'×'+Number(v).toFixed(2).replace('.',',')
  +(v<.95?' · pausada':v<1.08?' · la voz tal cual':v<1.25?' · de conversación':v<1.45?' · rápida':' · muy rápida');
function vozRitmo(caja){
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  fuerte.textContent='Ritmo al hablar.';
  const cuanto=document.createElement('span');
  cuanto.textContent=comoSuena(m.velocidad());
  texto.append(fuerte,' Mueve la barra a la derecha para que hable más deprisa. Vale para cualquier voz. Ahora: ',cuanto);
  const barra=document.createElement('input');
  barra.type='range';barra.min='0.8';barra.max='1.6';barra.step='0.05';barra.value=String(m.velocidad());
  barra.oninput=()=>{cuanto.textContent=comoSuena(barra.value)};
  barra.onchange=async()=>{
    try{m.cambia(await m.dame('velocidad',{valor:Number(barra.value)}))}catch(e){m.fallo(e)}
    barra.value=String(m.velocidad());
    cuanto.textContent=comoSuena(m.velocidad());
  };
  const oye=document.createElement('button');
  oye.type='button';oye.textContent='oír a este ritmo';
  oye.onclick=async()=>{
    if(m.ocupada()||m.viva()){m.aviso('Espera a que termine lo que estoy haciendo.');return}
    oye.disabled=true;
    m.hablaOtraVez();
    try{await m.diEnAlto('Así hablo a este ritmo. Si quieres que vaya más deprisa, mueve la barra.')}
    finally{oye.disabled=false;if(!m.viva()&&!m.ocupada())m.pon('reposo')}
  };
  caja.append(texto,barra,oye);
}
// La voz del navegador: gratis. Edge trae voces naturales en linea; aqui se
// elige cual y se oye antes. Lo elegido se guarda en este PC.
const MUESTRA='Hola. Así sueno con esta voz. ¿Te gusta?';
function vozGratis(caja){
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  fuerte.textContent='Voz del navegador (gratis).';
  const hay=m.vocesEnEspanol(), naturales=hay.filter(v=>/natural/i.test(v.name)).length;
  if(!hay.length){
    texto.append(fuerte,' Este navegador no tiene ninguna voz en español.'+(m.estado().nube?'':' Las naturales gratis vienen con Microsoft Edge.'));
    caja.append(texto);
    return;
  }
  texto.append(fuerte,naturales
    ?' Edge trae '+(naturales===1?'una voz natural':naturales+' voces naturales')+' en español: en línea, gratis y sin límite. Elige la que más te guste y pulsa «oír».'
    :m.estado().nube?' La que trae este aparato, gratis. Suena más a máquina que la de ElevenLabs.'
    :' Aquí solo está la voz de Windows, la que suena a robot. Las naturales gratis vienen con Microsoft Edge: si LIV se abre con Edge y no salen, comprueba que hay internet.');
  const lista=document.createElement('select');
  for(const v of hay){
    const o=document.createElement('option');
    o.value=v.name;o.textContent=m.etiqueta(v);
    lista.append(o);
  }
  lista.value=(m.mejorVoz()||hay[0]).name;
  lista.onchange=async()=>{
    try{m.cambia(await m.dame('voz_navegador',{nombre:lista.value}));m.lecturas()}
    catch(e){m.fallo(e)}
  };
  const oye=document.createElement('button');
  oye.type='button';oye.textContent='oír';
  oye.onclick=async()=>{
    if(m.ocupada()||m.viva()){m.aviso('Espera a que termine lo que estoy haciendo.');return}
    const voz=m.vocesWin().find(v=>v.name===lista.value);
    if(!voz)return;
    oye.disabled=true;
    m.hablaOtraVez();
    const sono=await m.suenaCon(voz,MUESTRA);
    oye.disabled=false;
    if(!m.viva()&&!m.ocupada())m.pon('reposo');
    if(!sono)m.aviso('Esa voz no ha sonado en este '+(m.estado().nube?'aparato':'PC')+'. Si es de las naturales, necesita internet. Prueba otra.',true);
  };
  caja.append(texto,lista,oye);
}
// La voz de LIV, generada en este PC: gratis y con caracter, pero pide una
// grafica. Escuchando en linea se puede usar igual: asi la grafica solo carga
// con la voz, y el oido no compite con ella.
function vozMia(caja){
  if(m.estado().modo!=='linea')return;                 // «en este PC» ya habla con ella
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  fuerte.textContent='Mi voz, generada en este PC (gratis).';
  const plan=(m.estado().equipo||{}).plan||{};
  const b=document.createElement('button');
  b.type='button';
  const cambia=async usar=>{
    if(m.ocupada()||m.viva()){m.aviso('Espera a que termine lo que estoy haciendo.');return false}
    b.disabled=true;
    try{m.cambia(await m.dame('voz_pc',{usar}));m.olvidaAviso();m.aviso();m.pintaEstado();return true}
    catch(e){m.fallo(e);return false}
    finally{b.disabled=false}
  };
  if(m.estado().voz.instalada){
    texto.append(fuerte,' La voz con carácter que elegiste para mí. Se genera en la gráfica de este PC: no cuesta nada y lo que digo no sale de aquí. '
      +'A ti te sigo escuchando en línea, así que la gráfica solo carga con la voz. Va más lenta que la del navegador: cuánto, lo dice la línea de tiempos tras cada respuesta.');
    b.textContent=m.estado().voz_pc?'dejar de usar mi voz del PC ✓':'usar mi voz del PC';
    b.onclick=async()=>{
      const usar=!m.estado().voz_pc;
      if(!await cambia(usar))return;
      pideModo();
      if(usar){LivAjustes.dice('Voy a hablar con mi voz de este PC. Mientras carga, sigo con la del navegador.','hace');m.esperaVoz()}
      else LivAjustes.dice('Vuelvo a hablar con la voz del navegador.','hace');
    };
  }else if(plan.voz_natural){
    texto.append(fuerte,' Una voz con carácter, generada en la gráfica de este PC: no cuesta nada y lo que digo no sale de aquí. '
      +'Hay que instalarla: son unos 9 GB y tarda un buen rato.');
    b.textContent='instalar mi voz del PC';
    b.onclick=async()=>{
      if(!await cambia(true))return;
      LivAjustes.quita(caja,true);
      m.ponVoz();
    };
  }else{
    texto.append(fuerte,' Una voz con carácter, generada en la gráfica. Este PC no puede con ella'
      +(plan.porque?': '+plan.porque:'')+'. Pide una tarjeta NVIDIA con 8 GB o más.');
    caja.append(texto);
    return;
  }
  caja.append(texto,b);
}
// La voz profesional: de pago y opcional. Sin clave, donde pegarla; con clave,
// que voz, oirla y quitarla. La clave no vuelve del servidor ni se queda escrita.
let vocesPro=null;
// Una frase corta con una voz de ElevenLabs, para oirla antes de elegirla o para comprobar por donde suena.
async function pruebaVoz(voz){
  if(m.ocupada()||m.viva()){m.aviso('Espera a que termine lo que estoy haciendo.');return}
  try{
    m.despierta();
    const audio=await (await m.pide('voz_prueba',{voz})).blob();
    m.hablaOtraVez();
    await m.suena(audio);
  }catch(e){m.fallo(e)}
  finally{if(!m.viva()&&!m.ocupada())m.pon('reposo')}
}
function vozPro(caja){
  const pro=m.estado().voz_pro||{};
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  fuerte.textContent='Voz profesional (de pago, opcional).';
  texto.append(fuerte,' Una voz de estudio de ElevenLabs, en lugar de la del navegador o la del PC. Lo que yo digo viaja a ElevenLabs; lo que dices tú, no. '
    +'Cuesta unos 4 céntimos de dólar por cada mil letras, y tiene un plan gratis para probarla. La clave se crea en elevenlabs.io → Developers → API Keys.');
  caja.append(texto);
  if(!pro.clave){
    const campo=document.createElement('input');
    campo.type='password';campo.placeholder='clave de ElevenLabs';campo.autocomplete='off';campo.spellcheck=false;
    const pone=document.createElement('button');
    pone.type='button';pone.textContent='poner voz profesional';
    pone.onclick=async()=>{
      if(!campo.value.trim())return;
      pone.disabled=true;
      try{
        // El servidor pide las voces con esa clave: si no vale, no se guarda y se dice aqui.
        const r=await m.dame('voz_clave',{clave:campo.value});
        campo.value='';
        m.cambia(r);vocesPro=r.voces||null;m.olvidaAviso();
        m.aviso();m.pintaEstado();
        pideModo();
        LivAjustes.dice('Voz profesional puesta: '+m.estado().voz_pro.nombre+'. Pulsa «probar» para oírla, o elige otra.','hace');
      }catch(e){m.fallo(e)}
      finally{pone.disabled=false}
    };
    caja.append(campo,pone);
    return;
  }
  const lista=document.createElement('select');
  let puesta=pro.voz;                        // la que esta en uso: a ella se vuelve si elegir otra falla
  const llena=voces=>{
    lista.replaceChildren();
    for(const v of voces){
      const o=document.createElement('option');
      o.value=v.id;o.textContent=v.nombre+(v.detalle?' — '+v.detalle:'');
      lista.append(o);
    }
    lista.value=puesta;
  };
  if(vocesPro)llena(vocesPro);
  else{
    llena([{id:pro.voz,nombre:pro.nombre||'…',detalle:''}]);
    m.dame('voz_voces').then(r=>{vocesPro=r.voces;llena(vocesPro)}).catch(m.fallo);
  }
  lista.onchange=async()=>{
    try{m.cambia(await m.dame('voz_elige',{voz:lista.value}));puesta=lista.value;m.olvidaAviso();m.aviso();m.pintaEstado()}
    catch(e){m.fallo(e);lista.value=puesta}
  };
  const prueba=document.createElement('button');
  prueba.type='button';prueba.textContent='probar';
  prueba.onclick=async()=>{prueba.disabled=true;await pruebaVoz(lista.value);prueba.disabled=false};
  // Como habla: natural (como una persona), tal cual, tranquila o suave. Se oye al momento con «probar».
  const tonos=document.createElement('div');
  tonos.className='tonos';
  tonos.setAttribute('role','group');tonos.setAttribute('aria-label','Cómo habla');
  const calma=document.createElement('p');
  calma.className='tononota';
  const botonesTono=[];
  const pintaTono=()=>{
    const p=m.estado().voz_pro||{};
    const elegido=typeof p.tono==='string'?p.tono:'natural';     // sin elegir nada, habla natural
    for(const [valor,b] of botonesTono){
      const puesto=valor===elegido;
      b.className=puesto?'tonoactivo':'';
      b.setAttribute('aria-pressed',String(puesto));
    }
    const deprisa=m.velocidad()>1;
    calma.textContent=!elegido?''
      :p.tono_fuera?'ElevenLabs no ha admitido ese ajuste: de momento habla tal cual.'
      :elegido==='natural'
        ?(p.indica===false?'El modelo de voz de tu cuenta no interpreta las dudas ni las risas: habla relajada, sin ellas. ':'')
          +(deprisa?'Para que suene como una persona, pon el ritmo en 1.':'')
        :(p.indica===false?'El modelo de voz de tu cuenta no entiende la indicación de calma: solo la sujeto y le quito las exclamaciones. ':'')
          +(deprisa?'Para que suene calmada, baja también el ritmo a 1 o menos.':'');
    calma.hidden=!calma.textContent;
  };
  for(const [valor,dicho,como] of [['natural','natural','Como una persona: duda un instante, hace pausas y se ríe bajito'],
      ['','tal cual','La voz sin ninguna indicación'],['tranquila','tranquila','Más sujeta y sin exclamaciones'],
      ['suave','suave','En voz baja']]){
    const b=document.createElement('button');
    b.type='button';b.textContent=dicho;b.title=como;
    b.onclick=async()=>{
      try{m.cambia(await m.dame('voz_tono',{tono:valor}));m.olvidaAviso();m.aviso();m.pintaEstado()}
      catch(e){m.fallo(e)}
      pintaTono();
    };
    botonesTono.push([valor,b]);
    tonos.append(b);
  }
  pintaTono();
  // Una voz recien disenada o anadida en ElevenLabs: se vuelve a pedir la lista sin cerrar LIV.
  const nuevas=document.createElement('button');
  nuevas.type='button';nuevas.textContent='buscar voces nuevas';
  nuevas.onclick=async()=>{
    nuevas.disabled=true;
    try{vocesPro=(await m.dame('voz_voces')).voces;llena(vocesPro)}
    catch(e){m.fallo(e)}
    finally{nuevas.disabled=false}
  };
  const quita=document.createElement('button');
  quita.type='button';quita.textContent='quitar voz profesional';
  quita.onclick=async()=>{
    try{m.cambia(await m.dame('voz_quita'));vocesPro=null;m.olvidaAviso();m.aviso();m.pintaEstado();pideModo()}
    catch(e){m.fallo(e)}
  };
  const cuenta=document.createElement('p');
  cuenta.className='consumo';
  cuenta.textContent='Mirando lo que llevas gastado…';
  m.consumoVoz().then(c=>{
    cuenta.textContent=c?'Llevas gastados '+m.consumoDicho(c)+'.':'No puedo ver lo que llevas gastado: '+m.consumoFallo();
  });
  // La voz de LIV: si esta cuenta no ha podido usarla, o si gasta mas creditos de lo normal.
  const casa=pro.casa||{};
  const notaCasa=document.createElement('p');
  notaCasa.className='casanota';
  notaCasa.textContent=casa.fuera
    ?'La voz de LIV ('+casa.nombre+') no se ha podido usar con tu cuenta de ElevenLabs y hablo con '+pro.nombre
      +'. Motivo: '+casa.fuera+' Si la eliges en la lista, la vuelvo a probar.'
    :casa.puesta&&casa.recargo>1
      ?'Esta voz gasta '+String(casa.recargo).replace('.',',')+' veces los créditos normales: es un recargo que le pone su dueña en ElevenLabs.'
      :'';
  notaCasa.hidden=!notaCasa.textContent;
  caja.append(lista,notaCasa,tonos,calma,prueba,nuevas,quita,cuenta);
}

return { conecta, pide: pideModo, prueba: pruebaVoz };
})();
