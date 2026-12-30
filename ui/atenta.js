'use strict';
/* Atenta a «Oye LIV». El microfono se queda abierto en este PC y cada vez que suena algo se le pregunta a
   nucleo/oye.py si era su nombre. En silencio no se manda nada, ni al propio LIV. Nada sale de aqui.
   En la app de Android lo reconoce ella, en el propio aparato (android/, Atenta), y solo con LIV delante.

     LivAtenta.arranca({pregunta(pcm,empieza), llama(), libre(), cambia(que)})
     LivAtenta.pon(si)      encenderla o apagarla
     LivAtenta.deApp        en la app: {estado(), pon(datos), pregunta(pcm,empieza)}. Fuera de ella, nada
     LivAtenta.oyo()        lo que se ha dicho DESPUES de su nombre, a trozos: «Oye LIV, abre la agenda» no se pierde */
const LivAtenta=(()=>{
  const ANTES=8, COLA=9, JUNTA=2, GUARDA=60, REINTENTA=window.LIV_REINTENTA||15000;   // trozos de 100 ms
  const deApp=typeof LivApp==='undefined'||!LivApp.oreja?null:{
    estado:()=>JSON.parse(LivApp.oreja()),
    pon:datos=>{LivApp.ponOreja(JSON.stringify(datos));return deApp.estado()},
    async pregunta(pcm,empieza){                      // de una en una: hasta que no contesta no se le pasa otro trozo
      const b=new Uint8Array(await pcm.arrayBuffer());let t='';
      for(let i=0;i<b.length;i+=8192)t+=String.fromCharCode(...b.subarray(i,i+8192));
      return new Promise((bien,mal)=>{
        const acaba=e=>{
          removeEventListener('liv-oreja',acaba);clearTimeout(tarda);
          if(e&&!e.detail.error)bien(e.detail);else mal(Object.assign(Error(e?e.detail.error:'La app no contesta.'),e?{codigo:'OYE_NO_VA'}:{}));
        };
        const tarda=setTimeout(acaba,15000);
        addEventListener('liv-oreja',acaba);LivApp.oye(btoa(t),empieza);
      });
    },
  };
  const fuera=()=>!!deApp&&document.visibilityState==='hidden';
  let manos=null, quiere=false, oido=null, abriendo=false, tarde=0, prueba=null;
  function cierra(){
    const o=oido;oido=null;
    if(!o)return;
    o.flujo.getTracks().forEach(t=>t.stop());
    o.contexto.close().catch(()=>{});
  }
  async function abre(){
    if(oido||abriendo||!quiere||fuera()||!manos.libre()||performance.now()<tarde)return;
    abriendo=true;
    let flujo=null, contexto=null;
    try{
      flujo=await LivSonido.abre({echoCancellation:true});     // sin quitar el eco se despertaria con su propia voz
      contexto=new AudioContext({sampleRate:16000});
      await contexto.audioWorklet.addModule('/escucha-entra.js');
      const o={flujo,contexto,previos:[],cola:[],suelo:.004,habla:0,empieza:true,ocupado:false,tras:null};
      const nodo=new AudioWorkletNode(contexto,'liv-entra',{numberOfOutputs:0});
      nodo.port.onmessage=m=>entra(o,m.data);
      // Se guardan los dos: a una entrada de sonido que nadie guarda, el navegador puede dejar de atenderla.
      Object.assign(o,{nodo,entrada:contexto.createMediaStreamSource(flujo)});
      o.entrada.connect(nodo);
      if(!quiere||fuera()||!manos.libre()){flujo.getTracks().forEach(t=>t.stop());contexto.close().catch(()=>{});return}
      flujo.getTracks().forEach(t=>{t.onended=()=>{if(oido===o){cierra();manos.cambia('')}}});    // se ha desenchufado
      oido=o;manos.cambia('atenta');
    }catch(e){
      if(flujo)flujo.getTracks().forEach(t=>t.stop());
      if(contexto)contexto.close().catch(()=>{});
      tarde=performance.now()+REINTENTA;
      manos.cambia(e.name==='NotAllowedError'?'sin permiso':'sin micrófono');
    }finally{abriendo=false}
  }
  function entra(o,{pcm,fuerza}){
    if(o!==oido)return;
    if(o.tras){o.tras.push(pcm);if(o.tras.length>GUARDA)o.tras.shift();return}     // ya la han llamado: se guarda lo que sigue
    // El ruido de fondo sube y baja solo; una voz lo pasa de largo.
    o.suelo=fuerza<o.suelo?o.suelo*.8+fuerza*.2:Math.min(.05,o.suelo*1.01+.00002);
    const suena=fuerza>Math.max(.0035,o.suelo*2.2);
    if(suena){
      if(o.habla<=0){o.cola.push(...o.previos.splice(0));o.empieza=true}
      o.habla=COLA;
    }
    if(o.habla>0){o.habla--;o.cola.push(pcm)}
    else{o.previos.push(pcm);if(o.previos.length>ANTES)o.previos.shift()}
    if(o.cola.length>GUARDA)o.cola.splice(0,o.cola.length-GUARDA);
    toca(o);
  }
  const toca=o=>{if(o===oido&&!o.tras&&!o.ocupado&&(o.cola.length>=JUNTA||(o.cola.length&&o.habla<=0)))manda(o)};
  async function manda(o){
    o.ocupado=true;
    const trozos=o.cola.splice(0), empieza=o.empieza;o.empieza=false;
    try{
      const d=await manos.pregunta(new Blob(trozos),empieza);
      if(o!==oido||!d.llama||!manos.libre())return;
      if(prueba){prueba();return}                   // se esta probando en Ajustes: se dice, y no se abre nada
      o.tras=o.cola.splice(0);
      manos.llama();
    }catch(e){
      if(o===oido&&/^OYE_/.test(e.codigo||'')){quiere=false;cierra();manos.cambia('no va',e)}
    }finally{o.ocupado=false;toca(o)}                // y lo que ha entrado mientras contestaba
  }
  // Dos notas suaves: la ha oido.
  function tono(){
    try{
      const c=LivSonido.contexto(new AudioContext()), v=c.createGain();
      v.gain.value=.07;v.connect(c.destination);
      [[587.33,0],[880,.09]].forEach(([hz,cuando])=>{
        const n=c.createOscillator(), g=c.createGain(), t=c.currentTime+.01+cuando;
        n.frequency.value=hz;n.connect(g);g.connect(v);
        g.gain.setValueAtTime(0,t);g.gain.linearRampToValueAtTime(1,t+.015);g.gain.exponentialRampToValueAtTime(.001,t+.22);
        n.start(t);n.stop(t+.25);
      });
      setTimeout(()=>c.close().catch(()=>{}),700);
    }catch(e){}
  }
  // Lo guardado desde que dijo su nombre. Quien lo pide se queda con el microfono: aqui se suelta.
  function oyo(){
    const tras=oido&&oido.tras||[];
    cierra();
    return tras;
  }
  function mira(){
    if(!manos)return;
    if(oido&&!oido.tras&&(!quiere||fuera()||!manos.libre()))cierra();
    else abre();
  }
  function pon(si){quiere=!!si;tarde=0;if(!quiere){cierra();manos.cambia('')}mira()}
  function arranca(m){manos=m;if(deApp)document.addEventListener('visibilitychange',mira);setInterval(mira,window.LIV_LATE_ATENTA||700)}
  /* ---------- la hoja de Ajustes ---------- */
  const crea=(tag,clase,texto)=>{const e=document.createElement(tag);if(clase)e.className=clase;if(texto)e.textContent=texto;return e};
  const NIVELES=[['prudente','Solo si lo digo claro','Casi nunca salta sola; de lejos puede no oírte.'],['normal','Normal','La que recomiendo.'],
    ['atenta','Muy atenta','Te oye de más lejos, pero puede saltar alguna vez sin que la llames.']];
  async function ajustes(m){                       // m = {pide(datos), pon(caja), estado}
    const caja=crea('div','pr-caja');
    let d=m.estado, dice='', espera='', veces=0;
    const boton=(texto,hace,lleno)=>{const b=crea('button',lleno?'lleno':'',texto);b.type='button';b.disabled=!!espera;b.onclick=hace;return b};
    async function haz(datos,texto){
      if(espera)return;
      espera=texto;dice='';dibuja();
      try{d=await m.pide(datos);pon(d.puesto)}
      catch(e){dice=String(e.message||'No se ha podido hacer.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/,'')}
      espera='';dibuja();
    }
    function dibuja(){
      const una=crea('section'), suyos=crea('div','pr-botones');
      una.append(crea('h3','','Llamarme con «Oye LIV»'),
        crea('p','callado','Dices «Oye LIV» y te escucho, sin tocar nada. Puedes seguir de corrido: «Oye LIV, abre la agenda».'),
        crea('p','callado',(deApp?'Se reconoce en este aparato, con LIV abierta en la pantalla.':'Se reconoce en este PC.')+' Hasta que oigo mi nombre, lo que entra por el micrófono no se guarda ni sale de aquí.'));
      if(deApp)una.append(crea('p','callado','Mientras esté enchufado, la pantalla no se apaga, para poder oírte. Con la batería se apaga como siempre, y entonces no te oigo.'));
      if(d.puesto)suyos.append(boton('Apagar',()=>haz({puesto:false},'Apagando…')));
      else suyos.append(boton('Encender',()=>haz({puesto:true},d.listo?'Encendiendo…':'Preparándolo: la primera vez bajo unos 40 MB…'),true));
      una.append(suyos);
      const piezas=[una];
      if(d.puesto){
        const dos=crea('section'), niveles=crea('div','pr-botones');
        for(const [cual,nombre,que] of NIVELES){const b=boton(nombre,()=>haz({sensible:cual},'Cambiando…'),cual===d.sensible);
          b.title=que;b.setAttribute('aria-pressed',String(cual===d.sensible));niveles.append(b)}
        dos.append(crea('h3','','Pruébalo ahora'),
          crea('p',veces?'pr-bien':'callado',veces?'Te he oído'+(veces>1?' '+veces+' veces.':'.'):'Con esta hoja abierta, di «Oye LIV» unas cuantas veces, como lo dirías normalmente.'),
          crea('h3','','Cómo de atenta'),niveles,crea('p','callado',(NIVELES.find(n=>n[0]===d.sensible)||NIVELES[1])[2]));
        piezas.push(dos);
      }
      const abajo=espera||dice;
      if(abajo)piezas.push(crea('p',dice?'pr-mal':'callado',abajo));
      caja.replaceChildren(...piezas);
    }
    prueba=()=>{
      if(!caja.isConnected){prueba=null;return}
      veces++;dibuja();
    };
    m.pon(caja);dibuja();
  }
  return {deApp,arranca,pon,oyo,ajustes,tono,finPrueba:()=>{prueba=null},suelta:cierra,despierta:()=>!!(oido&&!oido.tras)};
})();
