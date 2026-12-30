'use strict';
// node --test tests/entrada.test.js
// La entrada del servidor (ui/entrada.js): dar de alta con el código, y entrar después con el PIN.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const calma=()=>new Promise(r=>setTimeout(r,5));
async function abre(contesta,{hash='',search='',app=false,nuestra=false,agente='Mozilla/5.0 (Linux; Android 15; SM-X710) Chrome/140 Safari'}={}){
  const ids={},pedido=[],guarda={},ido=[],queda={},oyeSw={};
  const $=id=>ids[id]||(ids[id]={value:'',textContent:'',hidden:false,disabled:false,focus(){}});
  const ctx={document:{getElementById:$},navigator:{userAgent:agente,maxTouchPoints:5},location:{hash,search,replace:a=>ido.push(a)},history:{replaceState:()=>{ctx.location.hash=''}},
    sessionStorage:{setItem:(k,v)=>{guarda[k]=v}},localStorage:{setItem:(k,v)=>{queda[k]=v}},URLSearchParams,Intl,Error,JSON,String,decodeURIComponent,
    fetch:async(ruta,que)=>{pedido.push([ruta,JSON.parse(que.body)]);const r=contesta(ruta,JSON.parse(que.body));if(r instanceof Error)throw r;return {ok:!r.error,json:async()=>r}}};
  const oyen={};
  Object.assign(ctx,{matchMedia:()=>({matches:app}),addEventListener:(q,f)=>{oyen[q]=f}});
  ctx.navigator.serviceWorker={addEventListener:(q,f)=>{oyeSw[q]=f}};
  if(nuestra) ctx.LivApp={version:()=>1};
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../ui/entrada.js'),'utf8'),ctx);
  await calma();
  return {$,queda,oyeSw,oyen,pedido,guarda,ido,manda:async()=>{await ids.hoja.onsubmit({preventDefault(){}});await calma()}};
}

test('Un aparato nuevo pone código y PIN, y la clave de la sesión no va en la dirección',async()=>{
  const v=await abre(r=>r.endsWith('estado')?{}:{clave:'c-de-esta-vez'});
  assert.equal(v.$('cajaCodigo').hidden,false);
  assert.equal(v.$('nombre').value,'Tablet');
  v.$('codigo').value='ABCDE-FGHJK';v.$('pin').value=v.$('otro').value='482915';
  await v.manda();
  assert.equal(v.pedido.at(-1)[0],'/entra/alta');
  assert.equal(v.pedido.at(-1)[1].codigo,'ABCDE-FGHJK');
  assert.deepEqual(v.guarda,{'liv-llave':'c-de-esta-vez'});
  assert.deepEqual(v.ido,['/liv']);
  assert.deepEqual(v.queda,{'liv-version':''},'recién dado de alta: no se ha actualizado de nada');
});
test('Tocar un aviso pasa por el PIN sin perderlo',async()=>{
  const v=await abre(r=>r.endsWith('estado')?{aparato:'Tablet'}:{clave:'c'},{search:'?aviso=fin_tu_1'});
  assert.equal(v.guarda['liv-abre'],'fin_tu_1');
  v.oyeSw.message({data:{aviso:'n_2'}});
  v.$('pin').value='482915';await v.manda();
  assert.deepEqual([v.guarda['liv-abre'],v.ido,v.queda],['n_2',['/liv'],{}]);
});
test('Dos PIN distintos no salen de aquí',async()=>{
  const v=await abre(()=>({}));
  v.$('pin').value='482915';v.$('otro').value='482916';
  await v.manda();
  assert.equal(v.pedido.length,1);
  assert.match(v.$('mal').textContent,/no son iguales/);
});
test('El aparato ya dado de alta solo pide su PIN; si falla se borra y se dice',async()=>{
  const v=await abre(r=>r.endsWith('estado')?{aparato:'Tablet'}:{error:'Ese PIN no es. Quedan 4.',codigo:'PIN_NO'});
  assert.equal(v.$('cajaCodigo').hidden,true);
  v.$('pin').value='000000';
  await v.manda();
  assert.equal(v.pedido.at(-1)[0],'/entra/pin');
  assert.equal(v.$('pin').value,'');
  assert.equal(v.$('mal').textContent,'Ese PIN no es. Quedan 4.');
  assert.deepEqual(v.ido,[]);
});
test('Si lo han quitado, vuelve a pedir el código',async()=>{
  const v=await abre(r=>r.endsWith('estado')?{aparato:'Tablet'}:{error:'Este aparato ya no puede entrar.',codigo:'APARATO_NO'});
  v.$('pin').value='482915';
  await v.manda();
  assert.equal(v.$('cajaCodigo').hidden,false);
});
test('Con la sesión abierta entra sin preguntar; sin internet, lo dice',async()=>{
  assert.deepEqual((await abre(()=>({aparato:'Tablet',clave:'c'}))).ido,['/liv']);
  assert.match((await abre(()=>new Error('x'))).$('espera').textContent,/No llego al servidor/);
});

const IPAD='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15';
test('En la tablet y en el celular ofrece instalarse; en un iPad avisa de hacerlo antes del código',async()=>{
  const v=await abre(()=>({}));
  assert.equal(v.$('app').hidden,false);
  assert.match(v.$('comoApp').textContent,/menú del navegador/);
  assert.match((await abre(()=>({}),{agente:IPAD})).$('comoApp').textContent,/antes de poner el código/);
  const dentro=await abre(()=>({}),{app:true});
  assert.equal(dentro.$('comoApp').textContent,'','dentro de la app ya no lo ofrece');
});
test('Una tablet que se presenta como un ordenador también se llama Tablet y se le explica',async()=>{
  const v=await abre(()=>({}),{agente:'Mozilla/5.0 (X11; Linux x86_64) Chrome/140.0.0.0 Safari/537.36'});
  assert.equal(v.$('nombre').value,'Tablet');
  assert.equal(v.$('app').hidden,false);
});
test('Si el navegador deja, se instala con un botón',async()=>{
  const v=await abre(()=>({}));
  let pide=0;
  v.oyen.beforeinstallprompt({preventDefault(){},prompt:async()=>{pide++},userChoice:Promise.resolve({outcome:'dismissed'})});
  assert.equal(v.$('instala').hidden,false);
  await v.$('instala').onclick();
  assert.equal(pide,1);
  assert.equal(v.$('instala').hidden,true);
  assert.match(v.$('comoApp').textContent,/menú del navegador/,'si dice que no, queda dicho cómo');
  await v.$('instala').onclick();
  assert.equal(pide,1,'esa invitación vale una vez');
});
test('En Android ofrece la app de este servidor en vez de la del navegador; dentro de ella, en un iPhone o en el PC, no',async()=>{
  const con=r=>r.endsWith('estado')?{app:1}:{};
  const v=await abre(con);
  assert.equal(v.$('tituloApp').textContent,'LIV para Android');
  assert.deepEqual([v.$('app').hidden,v.$('bajaApp').hidden,v.$('instala').hidden],[false,false,true]);
  assert.match(v.$('comoApp').textContent,/pon ahí el código/);
  v.oyen.beforeinstallprompt({preventDefault(){}});
  assert.equal(v.$('instala').hidden,true,'una sola manera');
  assert.match((await abre(r=>r.endsWith('estado')?{app:1,aparato:'Tablet'}:{})).$('comoApp').textContent,/desde ahí se pasa este aparato/);
  for(const x of [{nuestra:true},{agente:'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0) Mobile Safari'},{agente:'Mozilla/5.0 (Windows NT 10.0) Chrome/140'}]){
    assert.equal((await abre(con,x)).$('tituloApp').textContent,'',JSON.stringify(x));
  }
  // En una tablet grande Chrome dice que es un ordenador con Linux.
  assert.equal((await abre(con,{agente:'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36'})).$('tituloApp').textContent,'LIV para Android');
  const d=await abre(r=>r.endsWith('estado')?{aparato:'Tablet',app:1}:{clave:'c'},{nuestra:true});
  d.oyen['liv-aviso']({detail:'n_3'});
  assert.equal(d.guarda['liv-abre'],'n_3','tocar un aviso con la app abierta en el PIN');
});
