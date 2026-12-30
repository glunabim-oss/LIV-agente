'use strict';
// node --test tests/escucha.test.js
// El oído en directo, contra un ElevenLabs fingido: qué se le manda, qué se hace cuando rechaza o se
// corta, y las cuentas que dicen si lo que se oye es la persona o la propia voz de LIV.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const guion=n=>fs.readFileSync(path.join(__dirname,'../ui',n),'utf8');
const espera=(ms=10)=>new Promise(r=>setTimeout(r,ms));

const OIDOS=[{model_id:'uno',audio_format:'pcm_16000'},{model_id:'dos',audio_format:'pcm_16000'}];
function monta(responde){
  const m={sockets:[],pases:0,visto:[],pistas:0,cerrados:0,nodo:null,modulos:[]};
  class WS{
    constructor(url){this.url=new URL(url);this.readyState=0;this.mandado=[];m.sockets.push(this);
      setTimeout(()=>responde(this,m.sockets.length),1)}
    llega(d){this.onmessage({data:JSON.stringify(d)})}
    empieza(){this.readyState=1;this.llega({message_type:'session_started'})}
    send(t){this.mandado.push(JSON.parse(t))}
    close(){if(this.readyState===3)return;this.readyState=3;setTimeout(()=>this.onclose&&this.onclose({}),0)}
  }
  const caja={console,performance:{now:()=>m.reloj?m.reloj():performance.now()},setTimeout,clearTimeout,URLSearchParams,WebSocket:WS,btoa,LIV_ESPERAS:[1,1],LIV_CONECTA:60,
    navigator:{mediaDevices:{getUserMedia:async o=>{m.pide=o;return {getTracks:()=>[m.pista||{stop(){m.pistas++}}]}}}},
    AudioContext:class{constructor(o){m.ritmo=o.sampleRate;this.audioWorklet={addModule:async u=>{m.modulos.push(u)}}}
      createMediaStreamSource(){return {connect(){}}} close(){m.cerrados++;return Promise.resolve()}},
    AudioWorkletNode:class{constructor(){this.port={};m.nodo=this}}};
  caja.window=caja;
  const L=vm.runInNewContext(guion('sonido.js')+'\n'+guion('escucha.js')+'\n;LivEscucha',caja);
  m.abre=antes=>L.abre(async()=>{m.pases++;return {pase:'pase'+m.pases,donde:'wss://api.elevenlabs.io/x',oidos:OIDOS}},
    {parcial:t=>m.visto.push(['parcial',t]),dicho:t=>m.visto.push(['dicho',t]),nivel:n=>m.visto.push(['nivel',n]),cae:e=>m.visto.push(['cae',e.message]),antes});
  m.habla=(...n)=>m.nodo.port.onmessage({data:{pcm:Int16Array.from(n).buffer,fuerza:.1}});
  return m;
}
const L=vm.runInNewContext(guion('sonido.js')+'\n'+guion('escucha.js')+'\n;LivEscucha',{window:{}});

test('manda el micrófono en trozos y cuenta lo que se va entendiendo',async()=>{
  const m=monta(ws=>ws.empieza());
  const o=await m.abre(), ws=m.sockets[0];
  assert.equal(m.pide.audio.echoCancellation,true,'sin esto se oiría a sí misma');
  assert.equal(m.ritmo,16000);
  assert.deepEqual(m.modulos,['/escucha-entra.js']);
  assert.equal(ws.url.searchParams.get('token'),'pase1');
  assert.equal(ws.url.searchParams.get('model_id'),'uno');
  m.habla(1,-2);
  const {audio_base_64,...resto}=ws.mandado[0];
  assert.deepEqual(resto,{message_type:'input_audio_chunk',commit:false,sample_rate:16000});
  assert.deepEqual([...Buffer.from(audio_base_64,'base64')],[1,0,254,255]);
  ws.llega({message_type:'partial_transcript',text:'abre',turn_probability:.1});
  ws.llega({message_type:'committed_transcript',text:'Abre la agenda.'});
  assert.deepEqual(m.visto.filter(x=>x[0]!=='nivel'),[['parcial','abre'],['dicho','Abre la agenda.']]);
  o.cierra();o.cierra();
  await espera();
  assert.deepEqual([m.pistas,m.cerrados,ws.readyState,m.sockets.length],[1,1,3,1],'colgar suelta el micrófono y no reconecta');
});

test('si la cuenta no tiene el primer oído, usa el segundo con otro pase',async()=>{
  const m=monta((ws,n)=>n===1?ws.llega({message_type:'invalid_request',error:'x'}):ws.empieza());
  const o=await m.abre();
  assert.deepEqual([m.pases,o.oido,m.sockets[1].url.searchParams.get('token')],[2,'dos','pase2']);
});

test('sin créditos, o sin contestar, no se abre y suelta el micrófono',async()=>{
  let m=monta(ws=>ws.llega({message_type:'quota_exceeded'}));
  await assert.rejects(m.abre(),/créditos/);
  assert.equal(m.pistas,1);
  m=monta(()=>{});
  await assert.rejects(m.abre(),/no contesta/);
  assert.equal(m.pistas,1);
});

test('si se corta a media conversación vuelve sola, y lo dicho mientras tanto no se pierde',async()=>{
  const m=monta(ws=>ws.empieza());
  const o=await m.abre();
  m.sockets[0].close();
  await espera(1);
  m.habla(7);
  await espera(30);
  assert.equal(m.sockets.length,2);
  assert.equal(m.sockets[1].mandado.length,1);
  assert.equal(o.caidas,1);
  assert.ok(!m.visto.some(x=>x[0]==='cae'));
});

test('si no hay manera de volver, o se acaban los créditos, lo dice una vez y suelta el micrófono',async()=>{
  let m=monta((ws,n)=>n===1?ws.empieza():ws.close());
  await m.abre();
  m.sockets[0].close();
  for(let i=0;i<300&&!m.pistas;i++)await espera(10);          // lo que tarde: un equipo cargado va más lento
  await espera(30);                                          // y después ya no insiste
  assert.deepEqual([m.sockets.length,m.pistas],[3,1]);
  assert.equal(m.visto.filter(x=>x[0]==='cae').length,1);
  m=monta(ws=>ws.empieza());
  await m.abre();
  m.sockets[0].llega({message_type:'quota_exceeded'});
  m.sockets[0].close();
  await espera(30);
  assert.equal(m.sockets.length,1,'sin créditos no insiste');
  assert.match(m.visto.at(-1)[1],/créditos/);
});

test('lo que es su propia voz de vuelta no cuenta, y lo tuyo sí',()=>{
  const suyo='Mañana tienes la llamada con Hidrotec a las diez y no hay nada más por la tarde.';
  assert.equal(L.sinEco('La llamada con Hidrotec, a las diez',suyo),'');
  assert.equal(L.sinEco('la llamada con hidro tec a las 10 y no hay nada mas',suyo),'');
  assert.equal(L.sinEco('no',suyo),'no','una respuesta corta es una respuesta');
  assert.equal(L.sinEco('la llamada con Hidrotec cámbiala al jueves próximo',suyo),'cámbiala al jueves próximo');
  assert.equal(L.sinEco('mejor el jueves',suyo),'mejor el jueves');
  assert.equal(L.corta('la llamada',suyo),false);
  assert.equal(L.corta('oye',suyo),false,'una palabra suelta puede ser un ruido');
  assert.equal(L.corta('mejor el jueves',suyo),true);
  assert.equal(L.corta('cállate',suyo),true);
  assert.equal(L.corta('',suyo),false);
});

test('parar es parar lo que hace: con una pausa detrás u otra palabra igual, no dentro de una orden',()=>{
  for(const si of ['para','No, para.','aborta','Aborten, aborten.','cancélalo','detente, por favor','basta ya','olvídalo','no sigas','Liv, para eso'])
    assert.ok(L.frena(si)&&L.soloFrena(si),si);
  for(const mas of ['No, aborten, aborten, aborten. Modelame una caldera Baxi Duotec, una de 24 GAC.','para, eso no. Hazme la otra','olvídalo y abre el correo'])
    assert.ok(L.frena(mas)&&!L.soloFrena(mas),mas);
  for(const no of ['para mañana, apunta la visita','cancela la cita del lunes','déjalo como está','para la visita de obra','para el lunes','calla','cállate','no para de llover'])
    assert.ok(!L.frena(no),no);
});

test('callar, colgar y despedirse solo si es eso lo que se dice',()=>{
  for(const si of ['Calla.','cállate por favor','Liv, para','espera','ya, basta','shhh'])assert.ok(L.para(si),si);
  for(const no of ['para mañana','espera a Luis','calla el teléfono','para la visita de obra'])assert.ok(!L.para(no),no);
  assert.ok(L.cuelga('cierra el micrófono')&&!L.cuelga('cuelga el cuadro en la agenda'));
  for(const si of ['eso es todo, gracias','vale, hasta luego','nada más'])assert.ok(L.adios(si),si);
  for(const no of ['nada más llegar me avisas','no hay nada más que añadir a la lista'])assert.ok(!L.adios(no),no);
});

test('lo que se dijo detrás de «Oye LIV», antes de estar conectada, va delante',async()=>{
  const m=monta(ws=>ws.empieza());
  let veces=0;
  await m.abre(()=>{veces++;return [Int16Array.from([7]).buffer,Int16Array.from([8]).buffer]});
  m.habla(9);m.habla(10);
  const dichos=m.sockets[0].mandado.map(x=>Buffer.from(x.audio_base_64,'base64').readInt16LE(0));
  assert.deepEqual(dichos,[7,8,9,10]);
  assert.equal(veces,1);
});

test('si nadie habla se desconecta de ElevenLabs, y vuelve sola con el principio de la frase',async()=>{
  const m=monta(ws=>ws.empieza());
  let ahora=1000;m.reloj=()=>ahora;
  const o=await m.abre(), trozo=(n,fuerza)=>m.nodo.port.onmessage({data:{pcm:Int16Array.from([n]).buffer,fuerza}});
  for(let i=0;i<30;i++){ahora+=100;trozo(i,.001)}
  assert.equal(m.sockets[0].readyState,1,'tres segundos callado no es irse');
  for(let i=0;i<100;i++){ahora+=100;trozo(i,.001)}
  await espera();
  assert.deepEqual([m.sockets[0].readyState,m.sockets.length,o.caidas],[3,1,0],'colgar por silencio no es una caída');
  const pagado=o.segundos();
  assert.ok(pagado>=12&&pagado<12.5,String(pagado));
  for(let i=0;i<600;i++){ahora+=100;trozo(i,.001)}
  trozo(7,.2);                                             // un golpe suelto no es una voz
  ahora+=100;trozo(7,.001);
  await espera();
  assert.deepEqual([m.sockets.length,o.segundos()],[1,pagado],'un minuto más en silencio no se paga');
  for(let i=0;i<3;i++){ahora+=100;trozo(100+i,.2)}
  await espera(30);
  assert.equal(m.sockets.length,2,'con la voz vuelve');
  const dicho=m.sockets[1].mandado.map(x=>Buffer.from(x.audio_base_64,'base64').readInt16LE(0));
  assert.deepEqual(dicho.slice(-3),[100,101,102],'sin perder el principio de la frase');
  assert.ok(dicho.length<=15,'ni mandar el silencio de antes');
  o.cierra();
});

test('si otra app se queda con el micrófono, cuelga y lo dice en vez de seguir como si oyera',async()=>{
  const m=monta(ws=>ws.empieza()), pista={stop(){m.pistas++}};
  m.pista=pista;
  await m.abre();
  assert.equal(typeof pista.onended,'function');
  pista.onended();
  await espera();
  assert.deepEqual(m.visto,[['cae','El micrófono ha dejado de llegar: puede que lo esté usando otra aplicación.']]);
  assert.deepEqual([m.pistas,m.cerrados,m.sockets.length],[1,1,1],'ni se queda abierto ni reconecta');
  pista.onended();
  assert.equal(m.visto.length,1);
});
