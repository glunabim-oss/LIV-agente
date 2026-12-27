'use strict';
/* Con que microfono escucha LIV y por donde suena. Todo lo que abre el microfono o suena pasa por aqui:
   el oido, la conversacion fluida, las reuniones y su voz.

     LivSonido.abre(mas)        el microfono elegido, abierto. `mas`: lo que pida quien lo abre
     LivSonido.suena(audio)     prepara un <audio>: su salida y su volumen
     LivSonido.contexto(ctx)    lo mismo para un AudioContext por el que pasa su voz
     LivSonido.arranca(manos)   el panel, una vez

   Lo elegido se guarda en este PC, en la ventana. Si el aparato elegido no esta (se ha desenchufado), se usa
   el de Windows y se dice; cuando vuelve, vuelve solo. */
const LivSonido=(()=>{
  const GUARDA='liv-sonido', DE_FABRICA={mic:'',micDice:'',salida:'',salidaDice:'',ruido:true,eco:true,sube:true,volumen:1};
  const $=id=>document.getElementById(id);
  const crea=(tag,texto)=>{const e=document.createElement(tag);if(texto!==undefined)e.textContent=texto;return e};
  let puesto={...DE_FABRICA}, aparatos=[], contextos=new Set(), sonando=new Set(), manos=null, prueba=null;
  try{puesto={...DE_FABRICA,...JSON.parse(localStorage.getItem(GUARDA)||'{}')}}catch(e){}
  const guarda=()=>{try{localStorage.setItem(GUARDA,JSON.stringify(puesto))}catch(e){}};
  const de=clase=>aparatos.filter(a=>a.kind===clase&&a.deviceId&&a.deviceId!=='default'&&a.deviceId!=='communications');
  // El elegido, si esta. El numero de un aparato puede cambiar; su nombre, no.
  function vivo(clase,id,nombre){
    if(!id)return '';
    const hay=de(clase), es=hay.find(a=>a.deviceId===id)||hay.find(a=>nombre&&a.label===nombre);
    return es?es.deviceId:'';
  }
  async function mira(){
    if(!navigator.mediaDevices||!navigator.mediaDevices.enumerateDevices)return;
    try{aparatos=await navigator.mediaDevices.enumerateDevices()}catch(e){aparatos=[]}
  }
  async function abre(mas={}){
    if(puesto.mic&&!aparatos.length)await mira();
    const audio={channelCount:1,echoCancellation:puesto.eco,noiseSuppression:puesto.ruido,autoGainControl:puesto.sube,...mas};
    const id=vivo('audioinput',puesto.mic,puesto.micDice);
    if(!id)return navigator.mediaDevices.getUserMedia({audio});
    try{return await navigator.mediaDevices.getUserMedia({audio:{...audio,deviceId:{exact:id}}})}
    catch(e){
      // Justo se ha ido: mejor oir por el de Windows que no oir.
      if(e.name!=='OverconstrainedError'&&e.name!=='NotFoundError')throw e;
      return navigator.mediaDevices.getUserMedia({audio});
    }
  }
  const salida=()=>vivo('audiooutput',puesto.salida,puesto.salidaDice);
  // Mandar algo por la salida elegida; si no se puede, sale por la de Windows.
  function dirige(que){
    if(typeof que.setSinkId!=='function'||(que.sinkId||'')===salida())return;
    Promise.resolve(que.setSinkId(salida())).catch(()=>{});
  }
  function suena(audio){
    try{audio.volume=Math.max(0,Math.min(1,Number(puesto.volumen)))}catch(e){}
    dirige(audio);sonando.add(audio);
    audio.addEventListener&&audio.addEventListener('emptied',()=>sonando.delete(audio));
    if(sonando.size>12)sonando.delete(sonando.values().next().value);
    return audio;
  }
  function contexto(c){if(c){contextos.add(c);dirige(c)}return c}
  function reparte(){for(const q of [...contextos,...sonando]){if(q.volume!==undefined)q.volume=puesto.volumen;dirige(q)}}

  /* ---------- el panel ---------- */
  function llena(lista,clase,id,nombre){
    const hay=de(clase), ninguno=crea('option',clase==='audioinput'?'El de Windows':'La de Windows');
    const suyo=aparatos.find(a=>a.kind===clase&&a.deviceId==='default');
    if(suyo&&suyo.label)ninguno.textContent+=' · '+suyo.label.replace(/^(Default|Predeterminad[oa])\s*-\s*/i,'');
    ninguno.value='';
    lista.replaceChildren(ninguno,...hay.map((a,i)=>{
      const o=crea('option',a.label||(clase==='audioinput'?'Micrófono ':'Salida ')+(i+1));o.value=a.deviceId;return o}));
    const es=vivo(clase,id,nombre);
    if(id&&!es){const o=crea('option',(nombre||'El elegido')+' · desconectado');o.value=id;lista.append(o)}
    lista.value=es||id||'';
  }
  function pinta(){
    if(!$('sMic'))return;
    llena($('sMic'),'audioinput',puesto.mic,puesto.micDice);
    llena($('sSalida'),'audiooutput',puesto.salida,puesto.salidaDice);
    for(const [id,k] of [['sRuido','ruido'],['sEco','eco'],['sSube','sube']])$(id).checked=puesto[k];
    $('sVolumen').value=String(Math.round(puesto.volumen*100));
    $('sVolumenDice').textContent=Math.round(puesto.volumen*100)+' %';
    const falta=[puesto.mic&&!vivo('audioinput',puesto.mic,puesto.micDice)&&'El micrófono que elegiste no está conectado: uso el de Windows.',
      puesto.salida&&!salida()&&'La salida que elegiste no está conectada: sueno por la de Windows.'].filter(Boolean);
    const sin=!aparatos.some(a=>a.kind==='audioinput'&&a.label);
    dice(falta.join(' ')||(sin?'Pulsa «Probar» junto al micrófono y verás el nombre de cada aparato.':''));
    $('sMicPrueba').textContent=prueba?'Parar':'Probar';
  }
  function dice(t){$('sDice').textContent=t||'';$('sDice').hidden=!t}
  const nombre=lista=>{const o=[...lista.children].find(x=>x.value===lista.value);return o?o.textContent:''};
  function para(){
    if(!prueba)return;
    const p=prueba;prueba=null;
    clearInterval(p.late);clearTimeout(p.fin);
    p.flujo.getTracks().forEach(t=>t.stop());
    p.contexto.close().catch(()=>{});
    manos.nivel(-1);
    pinta();
    dice(p.oido?'Te he oído bien por ese micrófono.':'No he oído nada. Habla más cerca, mira que no esté silenciado o elige otro.');
  }
  async function pruebaMic(){
    if(prueba){para();return}
    if(manos.ocupado()){dice('Ahora lo estoy usando para escucharte. Pruébalo cuando termine.');return}
    let flujo;
    try{flujo=await abre()}
    catch(e){dice(e.name==='NotAllowedError'?'Windows no me deja usar el micrófono: actívalo en Configuración › Privacidad › Micrófono.':'No he podido abrir ese micrófono. Puede que lo esté usando otro programa.');return}
    await mira();
    const c=new AudioContext(), oye=c.createAnalyser(), datos=new Float32Array(1024);
    oye.fftSize=1024;c.createMediaStreamSource(flujo).connect(oye);
    const esta={flujo,contexto:c,oido:false};
    prueba=esta;
    esta.late=setInterval(()=>{
      oye.getFloatTimeDomainData(datos);
      let s=0;for(const x of datos)s+=x*x;
      const v=Math.min(1,Math.sqrt(s/datos.length)*7);
      if(v>.12)esta.oido=true;
      manos.nivel(v);
    },60);
    esta.fin=setTimeout(para,8000);
    pinta();dice('Habla: la barra se mueve con tu voz.');
  }
  // Dos notas, por la salida elegida.
  async function pruebaSalida(){
    const c=new AudioContext();
    if(typeof c.setSinkId==='function')try{await c.setSinkId(salida())}catch(e){dice('Por esa salida no puedo sonar. Elige otra.');c.close().catch(()=>{});return}
    const v=c.createGain();
    v.gain.value=.18*puesto.volumen;v.connect(c.destination);
    [[523.25,0],[783.99,.22]].forEach(([hz,cuando])=>{
      const o=c.createOscillator(), g=c.createGain(), t=c.currentTime+.05+cuando;
      o.frequency.value=hz;o.connect(g);g.connect(v);
      g.gain.setValueAtTime(0,t);g.gain.linearRampToValueAtTime(1,t+.02);g.gain.exponentialRampToValueAtTime(.001,t+.5);
      o.start(t);o.stop(t+.55);
    });
    setTimeout(()=>c.close().catch(()=>{}),1200);
    dice('Acabo de sonar por ahí. Si no lo has oído, elige otra salida o sube el volumen.');
  }
  function cambia(mas){puesto={...puesto,...mas};guarda();reparte();pinta()}
  async function arranca(m){
    manos=m;
    $('sMic').onchange=()=>{cambia({mic:$('sMic').value,micDice:$('sMic').value?nombre($('sMic')):''});
      if(manos.ocupado())dice('Lo uso en cuanto vuelvas a pulsar el micrófono.')};
    $('sSalida').onchange=()=>cambia({salida:$('sSalida').value,salidaDice:$('sSalida').value?nombre($('sSalida')):''});
    for(const [id,k] of [['sRuido','ruido'],['sEco','eco'],['sSube','sube']])$(id).onchange=()=>cambia({[k]:$(id).checked});
    $('sVolumen').oninput=()=>cambia({volumen:Number($('sVolumen').value)/100});
    $('sMicPrueba').onclick=pruebaMic;
    $('sSalidaPrueba').onclick=pruebaSalida;
    // Restablecer: como de fabrica, soltando lo que este abierto y mirando otra vez que hay enchufado.
    $('sRestablece').onclick=async()=>{
      if(prueba)para();
      puesto={...DE_FABRICA};guarda();reparte();
      await mira();pinta();dice('Restablecido: uso el micrófono y la salida que tenga puestos Windows.');
    };
    if(navigator.mediaDevices&&navigator.mediaDevices.addEventListener)
      navigator.mediaDevices.addEventListener('devicechange',async()=>{await mira();reparte();pinta()});
    await mira();reparte();pinta();
  }
  return Object.freeze({abre,suena,contexto,arranca,puesto:()=>({...puesto})});
})();
