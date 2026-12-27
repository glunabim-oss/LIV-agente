'use strict';
// node --test tests/sonido.test.js
// Con qué micrófono oye LIV y por dónde suena (ui/sonido.js). Lo que se vigila: que lo elegido se usa y se recuerda,
// que si se desenchufa LIV sigue oyendo por el de Windows y lo dice, y que «Restablecer» deja todo de fábrica.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const ui=n=>fs.readFileSync(path.join(__dirname,'../ui',n),'utf8');
const html=ui('index.html');
const plano=x=>JSON.parse(JSON.stringify(x));
class El{
  constructor(tag='div'){this.tag=tag;this.children=[];this.textContent='';this.value='';this.hidden=false;this.checked=false}
  append(...k){this.children.push(...k)}
  replaceChildren(...k){this.children=[...k]}
}
const APARATOS=()=>[
  {kind:'audioinput',deviceId:'default',label:'Predeterminado - Realtek'},{kind:'audioinput',deviceId:'m1',label:'Realtek'},
  {kind:'audioinput',deviceId:'m2',label:'Cascos USB'},{kind:'audiooutput',deviceId:'default',label:'Default - Altavoces'},
  {kind:'audiooutput',deviceId:'s1',label:'Altavoces'},{kind:'audiooutput',deviceId:'s2',label:'Cascos USB'}];
async function abre({guardado='',hay=APARATOS(),falla=()=>null}={}){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()]));
  const pedidos=[], disco={'liv-sonido':guardado}, oye={};
  const medios={lista:hay,enumerateDevices:async()=>medios.lista,addEventListener:(t,f)=>{oye[t]=f},
    getUserMedia:async p=>{pedidos.push(plano(p.audio));const e=falla(p);if(e)throw e;return {getTracks:()=>[]}}};
  const caja={document:{getElementById:id=>{assert.ok(ids[id],id);return ids[id]},createElement:t=>new El(t)},navigator:{mediaDevices:medios},
    localStorage:{getItem:k=>disco[k]||null,setItem:(k,v)=>{disco[k]=v}},setTimeout,clearTimeout,setInterval,clearInterval};
  const L=vm.runInNewContext(ui('sonido.js')+'\n;LivSonido',caja);
  await L.arranca({nivel(){},ocupado:()=>false});
  return {L,ids,pedidos,disco,medios,oye};
}
const audio=()=>({sinkId:'',volume:1,setSinkId(id){this.sinkId=id;return Promise.resolve()}});

test('Salen todos los aparatos por su nombre, y de fábrica el de Windows',async()=>{
  const v=await abre();
  assert.deepEqual(v.ids.sMic.children.map(o=>o.textContent),['El de Windows · Realtek','Realtek','Cascos USB']);
  assert.deepEqual(v.ids.sSalida.children.map(o=>o.textContent),['La de Windows · Altavoces','Altavoces','Cascos USB']);
  await v.L.abre();
  assert.ok(!('deviceId' in v.pedidos[0]));
});

test('El micrófono y la salida elegidos se usan, y se recuerdan al volver a abrir',async()=>{
  const v=await abre();
  v.ids.sMic.value='m2';v.ids.sMic.onchange();
  v.ids.sSalida.value='s2';v.ids.sSalida.onchange();
  v.ids.sVolumen.value='40';v.ids.sVolumen.oninput();
  await v.L.abre();
  assert.deepEqual(v.pedidos[0].deviceId,{exact:'m2'});
  const a=v.L.suena(audio());
  assert.deepEqual([a.sinkId,a.volume],['s2',.4]);
  const otra=await abre({guardado:v.disco['liv-sonido']});
  assert.deepEqual([otra.ids.sMic.value,otra.ids.sSalida.value,otra.ids.sVolumen.value],['m2','s2','40']);
});

test('Cambiar de salida mueve lo que ya está sonando',async()=>{
  const v=await abre(), a=v.L.suena(audio()), c=v.L.contexto({sinkId:'',setSinkId(id){this.sinkId=id;return Promise.resolve()}});
  v.ids.sSalida.value='s1';v.ids.sSalida.onchange();
  assert.deepEqual([a.sinkId,c.sinkId],['s1','s1']);
});

test('Si se desenchufa el elegido se usa el de Windows y se dice; al volver, vuelve solo aunque cambie de número',async()=>{
  const v=await abre();
  v.ids.sMic.value='m2';v.ids.sMic.onchange();
  v.medios.lista=APARATOS().filter(a=>a.label!=='Cascos USB');
  await v.oye.devicechange();
  assert.match(v.ids.sDice.textContent,/El micrófono que elegiste no está conectado/);
  assert.match(v.ids.sMic.children.at(-1).textContent,/Cascos USB · desconectado/);
  await v.L.abre();
  assert.ok(!('deviceId' in v.pedidos.at(-1)));
  v.medios.lista=APARATOS().map(a=>a.deviceId==='m2'?{...a,deviceId:'m9'}:a);
  await v.oye.devicechange();
  await v.L.abre();
  assert.deepEqual(v.pedidos.at(-1).deviceId,{exact:'m9'});
  assert.equal(v.ids.sDice.hidden,true);
});

test('Si se va justo al abrirlo, se abre el de Windows; sin permiso, el fallo se dice como es',async()=>{
  const v=await abre({guardado:JSON.stringify({mic:'m2'}),falla:p=>p.audio.deviceId?Object.assign(Error('x'),{name:'NotFoundError'}):null});
  await v.L.abre();
  assert.equal(v.pedidos.length,2);
  const w=await abre({falla:()=>Object.assign(Error('x'),{name:'NotAllowedError'})});
  await assert.rejects(w.L.abre(),{name:'NotAllowedError'});
  await w.ids.sMicPrueba.onclick();
  assert.match(w.ids.sDice.textContent,/Privacidad › Micrófono/);
});

test('«Restablecer» deja el sonido de fábrica, y lo guardado roto no impide abrir',async()=>{
  const v=await abre({guardado:JSON.stringify({mic:'m2',ruido:false,volumen:.2})});
  assert.equal(v.ids.sRuido.checked,false);
  await v.ids.sRestablece.onclick();
  assert.deepEqual([v.ids.sMic.value,v.ids.sRuido.checked,v.ids.sVolumen.value],['',true,'100']);
  await v.L.abre();
  assert.deepEqual(v.pedidos.at(-1),{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true});
  assert.equal((await abre({guardado:'{roto'})).ids.sMic.value,'');
});
