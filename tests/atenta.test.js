'use strict';
// node --test tests/atenta.test.js
// Atenta a «Oye LIV» (ui/atenta.js): cuándo pregunta, qué pasa cuando es su nombre, y que suelta el micrófono.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const guion=n=>fs.readFileSync(path.join(__dirname,'../ui',n),'utf8');
const espera=(ms=10)=>new Promise(r=>setTimeout(r,ms));

function nodo(tag){
  const e={tag,className:'',hijos:[],attrs:{},isConnected:true,append(...x){e.hijos.push(...x)},replaceChildren(...x){e.hijos=[...x]},setAttribute(k,v){e.attrs[k]=v},_t:''};
  Object.defineProperty(e,'textContent',{get:()=>e._t+e.hijos.map(h=>h.textContent).join(' '),set:v=>{e._t=v}});
  return e;
}
const todos=(e,tag)=>[...(e.tag===tag?[e]:[]),...e.hijos.flatMap(h=>todos(h,tag))];

async function monta({contesta=()=>({llama:false}),libre=true,abre,reloj=performance,app}={}){
  const m={pedido:[],llamadas:0,cambios:[],pistas:0,abiertos:0,nodo:null,libre};
  const caja={console,setTimeout,clearTimeout,clearInterval,setInterval:(...a)=>setInterval(...a).unref(),performance:reloj,navigator:{},LIV_LATE_ATENTA:5,LIV_REINTENTA:20,
    document:{createElement:nodo,visibilityState:'visible',addEventListener:(q,f)=>{m.alVer=f}},...app,
    Blob:class{constructor(t){this.trozos=t}},
    LivSonido:{contexto:c=>c,abre:abre||(async mas=>{m.pide=mas;m.abiertos++;const p={stop(){m.pistas++}};m.pista=p;return {getTracks:()=>[p]}})},
    AudioContext:class{constructor(){this.audioWorklet={addModule:async()=>{}}} createMediaStreamSource(){return {connect(){}}} close(){return Promise.resolve()}},
    AudioWorkletNode:class{constructor(){this.port={};m.nodo=this}}};
  caja.window=caja;
  const A=vm.runInNewContext(guion('atenta.js')+'\n;LivAtenta',caja);
  m.A=A;m.caja=caja;
  let n=0;
  m.oye=(fuerza,veces=1)=>{for(let i=0;i<veces;i++)m.nodo.port.onmessage({data:{pcm:++n,fuerza}})};
  A.arranca({libre:()=>m.libre,llama:()=>{m.llamadas++},cambia:(q,e)=>m.cambios.push(e?q+' · '+e.message:q),
    pregunta:async(b,empieza)=>{m.pedido.push({trozos:b.trozos,empieza});return contesta(m.pedido.length,b)}});
  m.fin=()=>{A.pon(false);m.libre=false};
  return m;
}

test('Apagada no abre el micrófono; encendida lo abre quitando el eco, y lo dice',async()=>{
  const m=await monta();
  await espera(20);
  assert.equal(m.abiertos,0);
  m.A.pon(true);await espera();
  assert.equal(m.abiertos,1);
  assert.equal(m.pide.echoCancellation,true,'se despertaría con su propia voz');
  assert.equal(m.cambios.at(-1),'atenta');
  assert.equal(m.A.despierta(),true);
  m.fin();
  assert.equal(m.pistas,1,'apagada, el micrófono sigue abierto');
});
test('En silencio no pregunta nada; al oír una voz manda también lo de justo antes',async()=>{
  const m=await monta();
  m.A.pon(true);await espera();
  m.oye(.001,30);await espera();
  assert.equal(m.pedido.length,0,'manda el silencio');
  m.oye(.08,3);await espera();
  assert.equal(m.pedido[0].empieza,true);
  const van=m.pedido.flatMap(p=>p.trozos);
  assert.deepEqual([...van].slice(0,9),[23,24,25,26,27,28,29,30,31],'se come el principio de la palabra');
  m.oye(.001,40);await espera();
  const antes=m.pedido.length;
  m.oye(.001,20);await espera();
  assert.equal(m.pedido.length,antes,'sigue preguntando en silencio');
  m.oye(.08,2);await espera();
  assert.equal(m.pedido.at(-1).empieza,true,'lo de antes del silencio ya no cuenta');
  m.fin();
});
test('Cuando es su nombre llama una vez, y lo que sigue no se pierde',async()=>{
  const m=await monta({contesta:n=>({llama:n===2})});
  m.A.pon(true);await espera();
  m.oye(.08,2);await espera();m.oye(.08,2);await espera();
  assert.equal(m.llamadas,1);
  m.libre=false;                                     // la conversación se está abriendo
  m.oye(.08,3);await espera(20);
  assert.equal(m.pedido.length,2,'sigue preguntando después de que la llamen');
  assert.deepEqual([...m.A.oyo()],[5,6,7],'se pierde «abre la agenda»');
  assert.equal(m.pistas,1,'el micrófono pasa a la conversación');
  assert.deepEqual([...m.A.oyo()],[]);
  m.libre=true;await espera(20);
  assert.equal(m.abiertos,2,'al colgar vuelve a estar atenta');
  m.fin();
});
test('Con la conversación abierta o grabando una reunión, suelta el micrófono',async()=>{
  const m=await monta();
  m.A.pon(true);await espera();
  m.libre=false;await espera(20);
  assert.deepEqual([m.pistas,m.A.despierta()],[1,false]);
  m.fin();
});
test('Sin permiso o sin micrófono lo dice y vuelve a probar más tarde, sin insistir',async()=>{
  // El reloj lo mueve la prueba: en un PC cargado, unos milisegundos de espera pueden ser muchos más.
  let veces=0, ahora=1000;
  const m=await monta({reloj:{now:()=>ahora},abre:async()=>{veces++;throw Object.assign(Error('x'),{name:'NotAllowedError'})}});
  m.A.pon(true);await espera(40);
  assert.equal(veces,1);
  assert.equal(m.cambios.at(-1),'sin permiso');
  ahora+=19;await espera(40);
  assert.equal(veces,1,'insiste antes de tiempo');
  ahora+=1;
  for(let i=0;i<200&&veces<2;i++)await espera();
  await espera(40);
  assert.equal(veces,2,'una vez por cada espera');
  m.fin();
});
test('Si LIV no contesta sigue atenta; si lo que falta es suyo, se apaga y lo cuenta',async()=>{
  const m=await monta({contesta:n=>{throw Object.assign(Error(n===1?'sin red':'Falta lo que reconoce «Oye LIV».'),{codigo:n===1?'':'OYE_FALTA'})}});
  m.A.pon(true);await espera();
  m.oye(.08,2);await espera();
  assert.equal(m.A.despierta(),true);
  m.oye(.08,2);await espera();
  assert.equal(m.A.despierta(),false);
  assert.match(m.cambios.at(-1),/Falta lo que reconoce/);
  m.fin();
});
test('La hoja: se enciende, se prueba sin que se abra nada, y se elige cómo de atenta',async()=>{
  const m=await monta({contesta:()=>({llama:true})}), pedido=[];
  let caja=null;
  await m.A.ajustes({estado:{puesto:false,listo:false,hay:true,sensible:'normal'},pon:c=>{caja=c},
    pide:async d=>{pedido.push(d);return {puesto:d.puesto!==false,listo:true,hay:true,sensible:d.sensible||'normal'}}});
  const boton=t=>todos(caja,'button').find(b=>b.textContent===t);
  assert.match(caja.textContent,/no se guarda ni sale de aquí/);
  assert.equal(boton('Normal'),undefined);
  await boton('Encender').onclick();await espera();
  assert.deepEqual({...pedido[0]},{puesto:true});
  assert.equal(m.A.despierta(),true);
  m.oye(.08,2);await espera();
  assert.match(caja.textContent,/Te he oído\./);
  assert.equal(m.llamadas,0,'probando ha abierto la conversación');
  await boton('Muy atenta').onclick();
  assert.deepEqual({...pedido[1]},{sensible:'atenta'});
  assert.equal(boton('Muy atenta').attrs['aria-pressed'],'true');
  m.A.finPrueba();
  m.oye(.08,2);await espera();
  assert.equal(m.llamadas,1);
  m.fin();
});

/* La app de Android: contesta con el suceso «liv-oreja», como la de verdad. */
function deAndroid(contesta){
  const oye={},pedido=[];let puesta={hay:true,listo:true,puesto:false,sensible:'normal'};
  return {pedido,cosas:{btoa,addEventListener:(q,f)=>{oye[q]=f},removeEventListener:q=>{delete oye[q]},
    LivApp:{oreja:()=>JSON.stringify(puesta),ponOreja:d=>{puesta={...puesta,...JSON.parse(d)}},
      oye:(trozo,empieza)=>{pedido.push([Buffer.from(trozo,'base64').length,empieza]);setTimeout(()=>oye['liv-oreja']({detail:contesta(pedido.length)}))}}}};
}
test('En la app lo reconoce ella: se le pasa el sonido entero, y su ajuste se queda en ese aparato',async()=>{
  const a=deAndroid(n=>({llama:n===2})), m=await monta({app:a.cosas});
  assert.equal(m.A.deApp.estado().puesto,false,'viene apagada');
  assert.equal(m.A.deApp.pon({puesto:true}).puesto,true);
  assert.equal(m.A.deApp.pon({sensible:'atenta'}).sensible,'atenta');
  const son={arrayBuffer:async()=>new Uint8Array(20000).fill(200).buffer};
  assert.equal((await m.A.deApp.pregunta(son,true)).llama,false);
  assert.equal((await m.A.deApp.pregunta(son,false)).llama,true);
  assert.deepEqual(a.pedido,[[20000,true],[20000,false]]);
  const b=await monta({app:deAndroid(()=>({error:'No arranca en este aparato.'})).cosas});
  await assert.rejects(b.A.deApp.pregunta(son,true),e=>e.codigo==='OYE_NO_VA'&&/No arranca/.test(e.message));
  assert.equal((await monta()).A.deApp,null,'fuera de la app, nada');
  m.fin();b.fin();
});
test('En la app suelta el micrófono en cuanto LIV deja de verse, y lo abre al volver',async()=>{
  const m=await monta({app:deAndroid(()=>({llama:false})).cosas});
  m.A.pon(true);await espera(25);
  assert.equal(m.abiertos,1);
  m.caja.document.visibilityState='hidden';m.alVer();
  assert.equal(m.pistas,1);
  await espera(25);
  assert.equal(m.abiertos,1,'escondida no lo vuelve a abrir');
  m.caja.document.visibilityState='visible';m.alVer();await espera(25);
  assert.equal(m.abiertos,2);
  let caja;
  await m.A.ajustes({pide:async()=>({}),pon:c=>{caja=c},estado:m.A.deApp.estado()});
  assert.match(caja.textContent,/en este aparato, con LIV abierta en la pantalla/);
  assert.match(caja.textContent,/enchufado, la pantalla no se apaga/);
  m.fin();
});
