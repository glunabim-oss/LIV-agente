'use strict';
/* El oido en directo de la conversacion fluida: manda el microfono a ElevenLabs (Scribe) y cuenta lo
   que se va entendiendo. Solo oye: quien piensa y quien hace es Claude, con el turno de siempre.

     LivEscucha.abre(pidePase, {parcial, dicho, nivel, cae}) -> {cierra(), segundos(), oido, caidas}
       pidePase()      -> {pase, donde, oidos}: un pase de un solo uso por conexion
       parcial(texto)  lo que va entendiendo de la frase que se esta diciendo
       dicho(texto)    la frase, ya cerrada
       nivel(0..1)     cuanto entra por el microfono
       duerme(si)      (si esta) se ha colgado con ElevenLabs porque nadie habla, o ha vuelto
     cae(error)      se ha perdido y no se ha podido recuperar
       antes()         (si esta) lo que se dijo antes de estar conectada, a trozos: va delante

   ElevenLabs cobra por el rato conectado. Si nadie habla, se cuelga con ellos y el microfono se sigue mirando
   aqui: en cuanto suena una voz se vuelve a conectar, y lo que se dijo mientras tanto va delante.

   Y las cuentas para interrumpirla: que es su propia voz de vuelta por los altavoces y que es la persona. */
const LivEscucha=(()=>{
  const RITMO=16000;
  const CONECTA=window.LIV_CONECTA||10000;      // lo que se espera a que conteste
  const ESPERAS=window.LIV_ESPERAS||[300,1500,4000];
  const DUERME=window.LIV_DUERME||12000;        // callados este rato, se deja de pagar
  const ANTES=12;                               // lo de justo antes de volver a hablar: el principio de la frase
  const GUARDA=50;                              // trozos que se guardan mientras se reconecta: cinco segundos
  const FIRMES={auth_error:'ElevenLabs no ha aceptado el pase para escucharte.',
    quota_exceeded:'Se han acabado los créditos de tu plan de ElevenLabs.',
    unaccepted_terms:'Tienes que aceptar las condiciones de Speech to Text en elevenlabs.io.'};
  const falla=(texto,codigo)=>Object.assign(Error(texto),{codigo});

  function base64(crudo){
    const b=new Uint8Array(crudo);
    let s='';
    for(let i=0;i<b.length;i+=4096)s+=String.fromCharCode.apply(null,b.subarray(i,i+4096));
    return btoa(s);
  }
  function conecta(dado,ajustes,manos){
    return new Promise((si,no)=>{
      let ws, lista=false, causa=null;
      try{ws=new WebSocket(dado.donde+'?'+new URLSearchParams({...ajustes,token:dado.pase}))}
      catch(e){no(falla('No se ha podido abrir el oído en directo.','ESCUCHA_CAE'));return}
      const reloj=setTimeout(()=>{causa=causa||falla('ElevenLabs no contesta.','ESCUCHA_CAE');try{ws.close()}catch(e){}no(causa)},CONECTA);
      ws.onmessage=m=>{
        let d;
        try{d=JSON.parse(m.data)}catch(e){return}
        const que=d.message_type;
        if(que==='session_started'){lista=true;clearTimeout(reloj);si(ws)}
        else if(que==='partial_transcript')manos.parcial(String(d.text||''));
        else if(que==='committed_transcript')manos.dicho(String(d.text||''));
        else if(FIRMES[que])causa=falla(FIRMES[que],'ESCUCHA_FIRME');
        else if(que==='invalid_request'&&!lista)causa=falla('ElevenLabs no admite este oído.','ESCUCHA_OTRO');
        if(causa&&!lista){clearTimeout(reloj);try{ws.close()}catch(e){}no(causa)}
      };
      ws.onclose=()=>{
        clearTimeout(reloj);
        if(lista)manos.cerro(causa);
        else no(causa||falla('No se ha podido conectar con el oído de ElevenLabs.','ESCUCHA_CAE'));
      };
      ws.onerror=()=>{};                         // siempre viene detras un cierre, que es quien lo cuenta
    });
  }
  async function abre(pidePase,manos){
    const flujo=await LivSonido.abre({echoCancellation:true});      // sin quitar el eco se oiria a si misma
    let contexto=null, ws=null, cerrada=false, cual=0, espera=[], entra=null;
    let suelo=.004, seguidos=0, ultima=performance.now(), dormida=false, desde=0, sumado=0;
    const conectada=()=>{desde=performance.now()}, suelta=()=>{if(desde)sumado+=performance.now()-desde;desde=0};
    const suya={oido:'',caidas:0,cierra,segundos:()=>(sumado+(desde?performance.now()-desde:0))/1000};
    function cierra(){
      if(cerrada)return;
      cerrada=true;espera=[];suelta();
      flujo.getTracks().forEach(t=>t.stop());
      if(contexto)contexto.close().catch(()=>{});
      if(ws){try{ws.close()}catch(e){}}
      ws=null;
    }
    function manda(pcm){
      if(ws&&ws.readyState===1)
        ws.send(JSON.stringify({message_type:'input_audio_chunk',audio_base_64:base64(pcm),commit:false,sample_rate:RITMO}));
      else{espera.push(pcm);while(espera.length>(dormida?ANTES:GUARDA))espera.shift()}
    }
    async function engancha(){
      for(;;){
        const dado=await pidePase();
        if(cerrada)return;
        const ajustes=dado.oidos[cual];
        try{
          const abierto=await conecta(dado,ajustes,{
            parcial:t=>{if(!cerrada)manos.parcial(t)},dicho:t=>{if(!cerrada)manos.dicho(t)},cerro:vuelve});
          if(cerrada){try{abierto.close()}catch(e){}return}
          ws=abierto;suya.oido=ajustes.model_id;conectada();ultima=performance.now();
          for(const pcm of espera.splice(0))manda(pcm);
          return;
        }catch(e){
          // Esa cuenta no tiene ese oido: el siguiente. Cada intento gasta su pase, por eso se pide otro.
          if(e.codigo==='ESCUCHA_OTRO'&&cual+1<dado.oidos.length){cual++;continue}
          throw e;
        }
      }
    }
    // Si lo que entra parece una voz: bastante por encima del ruido de fondo, y mas de un golpe suelto.
    function hayVoz(fuerza){
      suelo=fuerza<suelo?suelo*.8+fuerza*.2:Math.min(.05,suelo*1.01+.00002);
      seguidos=fuerza>Math.max(.0035,suelo*2.2)?seguidos+1:0;
      return seguidos>=2;
    }
    function descansa(voz){
      if(voz)ultima=performance.now();
      if(ws&&!dormida&&performance.now()-ultima>=DUERME){dormida=true;const suyo=ws;ws=null;suelta();try{suyo.close()}catch(e){}if(manos.duerme)manos.duerme(true)}
      else if(dormida&&voz){dormida=false;if(manos.duerme)manos.duerme(false);engancha().catch(vuelve)}
    }
    async function vuelve(causa){                // se corto a media conversacion: se vuelve a enganchar sola
      ws=null;suelta();
      if(cerrada||dormida)return;                 // colgo ella porque nadie hablaba
      suya.caidas++;
      let ultimo=causa;
      if(!(causa&&causa.codigo==='ESCUCHA_FIRME'))for(const ms of ESPERAS){
        await new Promise(r=>setTimeout(r,ms));
        if(cerrada)return;
        try{await engancha();return}
        catch(e){ultimo=e;if(/FIRME|CLAVE|SALDO|PLAN/.test(e.codigo||''))break}
      }
      if(cerrada)return;
      cierra();
      manos.cae(ultimo||falla('Se ha perdido la conexión con ElevenLabs.','ESCUCHA_CAE'));
    }
    // Otra app se ha quedado con el microfono (en un celular, una llamada), o se ha desenchufado.
    for(const t of flujo.getTracks())t.onended=()=>{if(!cerrada){cierra();manos.cae(falla('El micrófono ha dejado de llegar: puede que lo esté usando otra aplicación.','MICRO_FUERA'))}};
    try{
      contexto=new AudioContext({sampleRate:RITMO});
      contexto.onstatechange=()=>{if(!cerrada&&contexto.state!=='running'&&contexto.state!=='closed')contexto.resume().catch(()=>{})};
      await contexto.audioWorklet.addModule('/escucha-entra.js');
      await engancha();
      const nodo=new AudioWorkletNode(contexto,'liv-entra',{numberOfOutputs:0});
      let primera=true;
      nodo.port.onmessage=m=>{
        if(cerrada)return;
        if(primera){primera=false;for(const pcm of (manos.antes?manos.antes():[]))manda(pcm)}
        manos.nivel(Math.min(1,m.data.fuerza*7));
        descansa(hayVoz(m.data.fuerza));
        manda(m.data.pcm);
      };
      entra={nodo,de:contexto.createMediaStreamSource(flujo)};      // guardados: si no, el navegador puede dejar de atenderlos
      entra.de.connect(nodo);
    }catch(e){cierra();throw e}
    return suya;
  }

  /* ---------- es ella o eres tu ---------- */
  const plano=t=>String(t||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase()
    .replace(/[^a-z0-9]+/g,' ').trim();
  const dentro=(trozo,suyo)=>(' '+plano(suyo)+' ').includes(' '+trozo+' ');
  const PARA=/^(?:oye |ya |liv )*(?:calla|callate|silencio|para|para ya|basta|espera|un momento|stop|shh+|ya esta|deja de hablar|no hables(?: mas)?|no sigas hablando)(?: ya| liv| por favor)*$/;
  // Que deje lo que esta haciendo, no solo que se calle: «no, aborta. Hazme la otra», «para, eso no».
  // «Para mañana, apunta…» o «cancela la cita» no lo son: detras tiene que venir una pausa u otra de estas.
  const FRENA=(()=>{
    const verbo='(?:para|pare|paren|parate|aborta|aborte|aborten|abortar|cancela|cancelar|cancelalo|cancelen|detente|detener|detenlo|frena|stop|basta|olvidalo|dejalo|no sigas)';
    const cola='(?: ya| todo| eso| esto| lo anterior| lo que estas haciendo| la tarea| por favor| liv)*';
    return new RegExp('^(?:(?:no|oye|liv|ya|espera|a ver)[ ,.!¡]+)*'+verbo+cola+'(?= *(?:$|[,.;:!?]|y | '+verbo+'))');
  })();
  const conPausas=t=>String(t||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[¡¿"«»]/g,'').replace(/\s+/g,' ').trim();
  // Si solo dice que pare, o si detras viene algo que atender.
  const SOLO=/^(?:no|oye|liv|ya|espera|a ver|para|pare|paren|parate|aborta|aborte|aborten|abortar|cancela|cancelar|cancelalo|cancelen|detente|detener|detenlo|frena|stop|basta|olvidalo|dejalo|sigas|todo|eso|esto|lo|anterior|que|estas|haciendo|la|tarea|por|favor)$/;
  const CUELGA=/^(?:liv )?(?:cuelga|cierra el microfono|apaga el microfono|deja de escuchar(?:me)?)(?: liv| por favor)*$/;
  const ADIOS=/(?:^| )(?:adios|hasta luego|hasta manana|hasta pronto|nos vemos|eso es todo|eso era todo|nada mas(?: gracias)?|chao)(?: liv| gracias| por hoy| por ahora)*$/;
  const RESPUESTA=/^(?:si|no|vale|ok|dale|hazlo|dejalo|claro|listo|bueno|correcto|exacto)$/;
  // Lo que queda de una frase dicha mientras ella hablaba, sin lo que era su propia voz: '' si era todo suyo.
  function sinEco(texto,suyo){
    const p=plano(texto);
    if(!p)return '';
    if(RESPUESTA.test(p)||PARA.test(p))return texto;
    if(dentro(p,suyo))return '';
    const palabras=p.split(' ');
    if(palabras.length>=4){
      const suyas=new Set(plano(suyo).split(' '));
      if(palabras.filter(w=>suyas.has(w)).length/palabras.length>=.75)return '';
    }
    // Empieza con un trozo de lo que ella decia y sigue contigo: se quita ese principio.
    const crudas=String(texto).trim().split(/\s+/);
    if(crudas.length===palabras.length)for(let n=palabras.length-1;n>=3;n--)
      if(dentro(palabras.slice(0,n).join(' '),suyo))return crudas.slice(n).join(' ');
    return texto;
  }
  // Lo que se va oyendo encima de ella, ¿basta para cortarla? Dos palabras que no sean suyas, o un «calla».
  function corta(texto,suyo){
    const p=plano(texto);
    if(!p||dentro(p,suyo))return false;
    if(PARA.test(p))return true;
    const suyas=new Set(plano(suyo).split(' '));
    return p.split(' ').filter(w=>!suyas.has(w)).length>=2&&!!sinEco(texto,suyo);
  }
  return Object.freeze({abre,sinEco,corta,
    para:t=>PARA.test(plano(t)),frena:t=>FRENA.test(conPausas(t)),soloFrena:t=>FRENA.test(conPausas(t))&&plano(t).split(' ').every(w=>SOLO.test(w)),cuelga:t=>CUELGA.test(plano(t)),adios:t=>ADIOS.test(plano(t))});
})();
