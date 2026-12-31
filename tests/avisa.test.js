'use strict';
// node --test tests/avisa.test.js
// Los avisos con LIV cerrada: lo que hace el navegador al recibir uno, y como se ponen y se quitan desde la ventana.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'), path=require('node:path'), vm=require('node:vm');
const ui=n=>fs.readFileSync(path.join(__dirname,'../ui',n),'utf8');

function obrero({ventanas=[],agente='Mozilla/5.0 (Linux; Android 16) AppleWebKit/537.36 Chrome/140.0 Mobile Safari/537.36'}={}){
  const oye={}, hizo=[];
  const self={navigator:{userAgent:agente},addEventListener:(q,f)=>{oye[q]=f},skipWaiting(){},registration:{showNotification:async(t,o)=>{hizo.push([t,o.body,o.tag])}},
    clients:{claim(){},matchAll:async()=>ventanas,openWindow:async u=>{hizo.push(['abre',u])}}};
  vm.runInNewContext(ui('avisos-sw.js'),{self,URL});
  const llega=async d=>{let p;oye.push({data:d===undefined?null:{json:()=>typeof d==='string'?JSON.parse(d):d},waitUntil:x=>{p=x}});await p};
  const toca=async(tag='')=>{let p;oye.notificationclick({notification:{tag,close(){hizo.push(['cierra'])}},waitUntil:x=>{p=x}});await p};
  return {llega,toca,hizo,oye};
}
test('Con LIV cerrada lo enseña, y al tocarlo la abre',async()=>{
  const o=obrero();
  await o.llega({id:'n_1',titulo:'Recordatorio',texto:'Llamar a Marta'});
  await o.toca('n_1');
  assert.deepEqual(o.hizo,[['Recordatorio','Llamar a Marta','n_1'],['cierra'],['abre','/?aviso=n_1']]);
  await o.toca('prueba_1');
  assert.deepEqual(o.hizo.at(-1),['abre','/'],'el de prueba no lleva a ningún sitio');
  assert.equal(o.oye.fetch,undefined,'no se mete en lo que pide la página');
});
test('Con LIV delante no lo repite; detrás, o en la página del PIN, sí. Y tocarlo vuelve a la que hay',async()=>{
  const v=(estado,ruta)=>({visibilityState:estado,url:'https://liv.test'+ruta,postMessage:m=>{v.dicho=[ruta,m.aviso]},focus:async()=>{v.enfoca=(v.enfoca||0)+1}});
  for(const [ventanas,sale] of [[[v('visible','/liv')],0],[[v('hidden','/liv')],1],[[v('visible','/')],1]]){
    const o=obrero({ventanas});
    await o.llega({id:'n_1',titulo:'A',texto:'b'});
    assert.equal(o.hizo.length,sale);
    await o.toca('n_1');
    assert.equal(o.hizo.some(h=>h[0]==='abre'),false);
    assert.deepEqual(v.dicho,[new URL(ventanas[0].url).pathname,'n_1'],'se le dice cuál, también a la del PIN');
  }
  const o=obrero({ventanas:[v('visible','/liv')]});
  await o.llega({id:'prueba_1',titulo:'LIV',texto:'x'});
  assert.equal(o.hizo.length,1,'el de prueba se ve siempre');
  const apple=obrero({ventanas:[v('visible','/liv')],agente:'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1'});
  await apple.llega({id:'n_1',titulo:'A',texto:'b'});
  assert.equal(apple.hizo.length,1,'Safari quita el permiso a quien recibe uno y no lo enseña');
});
test('Uno vacío o roto se enseña igual, sin caerse',async()=>{
  const o=obrero();
  await o.llega();await o.llega('{');
  assert.equal(o.hizo.length,2);
  assert.match(o.hizo[0][1],/Abre LIV/);
});

const LLAVE='AAECAwQF';
function ventana({permiso='default',da='granted',tactil=true,guardado=null,suya=null,con=true}={}){
  const pedidos=[], avisos=[], caja0={v:guardado};let actual=suya, cerradas=0;
  const nueva=()=>({endpoint:'https://fcm.googleapis.com/x',options:{applicationServerKey:Uint8Array.from([0,1,2,3,4,5]).buffer},toJSON:()=>({endpoint:'https://fcm.googleapis.com/x'}),unsubscribe:async()=>{actual=null;cerradas++}});
  const casa={pushManager:{getSubscription:async()=>actual,subscribe:async()=>(actual=nueva())},getNotifications:async()=>[]};
  const N={permission:permiso,requestPermission:async()=>(N.permission=da)};
  const win=con?{PushManager:1,Notification:N}:{};
  const caja={window:win,Notification:N,navigator:{userAgent:'Chrome',maxTouchPoints:5,...(con?{serviceWorker:{register:async()=>{},ready:Promise.resolve(casa),getRegistration:async()=>casa}}:{})},
    matchMedia:()=>({matches:tactil}),document:{visibilityState:'visible',addEventListener(){}},localStorage:{getItem:()=>caja0.v,setItem:(k,v)=>{caja0.v=v}},atob,crypto:globalThis.crypto,TextEncoder,Uint8Array};
  const L=vm.runInNewContext(ui('avisa.js')+'\n;LivAvisa',caja);
  let estado={puesto:false,texto:false,noche:true,llave:LLAVE,a:''};
  const pide=async c=>{pedidos.push(JSON.parse(JSON.stringify(c)));if(c.avisos&&c.avisos.pon)estado={...estado,puesto:true,texto:c.avisos.texto};if(c.avisos&&c.avisos.quita)estado={...estado,puesto:false};return {avisos:estado}};
  return {L,pide,pedidos,avisos,guardado:()=>caja0.v,cerradas:()=>cerradas,pon:e=>{estado={...estado,...e}},conecta:()=>L.conecta({pide,aviso:(t,b=[])=>avisos.push([t,b])})};
}
test('En la tablet se ofrece una sola vez, y ponerlos manda lo que da el navegador',async()=>{
  const v=ventana();
  await v.conecta();
  assert.match(v.avisos[0][0],/aunque LIV esté cerrada/);
  await v.avisos[0][1][0].hace();
  assert.deepEqual(v.pedidos.at(-1),{avisos:{pon:{endpoint:'https://fcm.googleapis.com/x'},texto:true}});
  assert.match(v.avisos.at(-1)[0],/Puesto/);
  const no=ventana();
  await no.conecta();no.avisos[0][1][1].hace();
  const n=no.avisos.length;
  await no.conecta();
  assert.equal(no.avisos.length,n,'dijo que ahora no');
  for(const x of [{tactil:false},{permiso:'denied'},{con:false}]){const o=ventana(x);await o.conecta();assert.equal(o.avisos.length,0)}
});
test('Si el navegador los tiene bloqueados se explica, y no se guarda nada',async()=>{
  const v=ventana({da:'denied'});
  await v.conecta();
  await v.avisos[0][1][0].hace();
  assert.match(v.avisos.at(-1)[0],/bloqueados/);
  assert.equal(v.pedidos.some(p=>p.avisos),false);
});
test('Al abrir se ponen al día si el navegador cambió de dirección o el servidor de llave, y si no, no se manda nada',async()=>{
  const v=ventana({permiso:'granted',guardado:'1'});
  v.pon({puesto:true,texto:false,a:'otra'});
  await v.conecta();
  assert.deepEqual(v.pedidos.at(-1).avisos.texto,false,'respeta lo que eligió');
  const sena=[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode('https://fcm.googleapis.com/x')))].slice(0,8).map(x=>x.toString(16).padStart(2,'0')).join('');
  v.pon({a:sena});
  const n=v.pedidos.length;
  await v.conecta();
  assert.equal(v.pedidos.length,n+1,'solo mira');
  v.pon({llave:'BQQDAgEA'});
  await v.conecta();
  assert.equal(v.cerradas(),1);
});
test('El aviso por el que se entra se abre una vez, y si pide el PIN se queda para después',async()=>{
  const guarda={'liv-abre':'n_1'}, oye={}, vistos=[];let vale=false;
  const caja={window:{},navigator:{serviceWorker:{addEventListener:(q,f)=>{oye[q]=f}}},sessionStorage:{getItem:k=>guarda[k]||null,setItem:(k,v)=>{guarda[k]=v},removeItem:k=>{delete guarda[k]}},document:{addEventListener(){}},localStorage:{getItem:()=>null}};
  const L=vm.runInNewContext(ui('avisa.js')+'\n;LivAvisa',caja), abre=async id=>{vistos.push(id);return vale};
  assert.equal(L.tocados(abre),true);
  await new Promise(r=>setTimeout(r));
  assert.equal(guarda['liv-abre'],'n_1','no se ha podido: se conserva');
  vale=true;
  oye.message({data:{aviso:'n_2'}});oye.message({data:null});
  await new Promise(r=>setTimeout(r));
  assert.deepEqual([vistos,guarda],[['n_1','n_2'],{}]);
  assert.equal(L.tocados(abre),false);
});
test('Sin red al tocar un aviso se prueba otra vez hasta que se abre; si se toca otro, vale el último',async()=>{
  const guarda={'liv-abre':'n_1'}, oye={}, vistos=[], relojes=[];let como=null;
  const caja={window:{},setTimeout:(f,ms)=>relojes.push([f,ms]),navigator:{serviceWorker:{addEventListener:(q,f)=>{oye[q]=f}}},sessionStorage:{getItem:k=>guarda[k]||null,setItem:(k,v)=>{guarda[k]=v},removeItem:k=>{delete guarda[k]}},document:{addEventListener(){}},localStorage:{getItem:()=>null}};
  const L=vm.runInNewContext(ui('avisa.js')+'\n;LivAvisa',caja), un=()=>new Promise(r=>setTimeout(r));
  L.tocados(async(id,basta)=>{vistos.push(id+(basta?'!':''));return basta?true:como});await un();
  assert.deepEqual([vistos,guarda['liv-abre'],relojes.map(r=>r[1])],[['n_1'],'n_1',[2000]]);
  relojes.shift()[0]();await un();
  assert.deepEqual([vistos.length,relojes[0][1]],[2,4000]);
  oye.message({data:{aviso:'n_2'}});await un();
  relojes.shift()[0]();await un();
  assert.deepEqual(vistos,['n_1','n_1','n_2'],'el de antes ya no se abre');
  como=true;relojes.shift()[0]();await un();
  assert.deepEqual([vistos.at(-1),guarda,relojes],['n_2',{},[]]);
  como=null;oye.message({data:{aviso:'n_3'}});await un();
  while(relojes.length){relojes.shift()[0]();await un()}
  assert.deepEqual([vistos.at(-1),guarda],['n_3!',{}],'no se insiste para siempre');
});
test('Los botones de un recordatorio se contestan sin abrir LIV; si no llega se vuelve a probar, y si no puede ser se dice',async()=>{
  const con=async(respuestas,action='hecha')=>{
    const oye={}, hizo=[], pide=[];let abre=0;
    const self={navigator:{userAgent:'Chrome'},addEventListener:(q,f)=>{oye[q]=f},skipWaiting(){},registration:{showNotification:async(t,o)=>{hizo.push([t,o.body,(o.actions||[]).map(a=>a.title)])}},
      clients:{claim(){},matchAll:async()=>[],openWindow:async()=>{abre++}}};
    vm.runInNewContext(ui('avisos-sw.js'),{self,URL,setTimeout:f=>f(),fetch:async(r,q)=>{pide.push([r,JSON.parse(q.body)]);const x=respuestas.shift();if(!x)throw Error('sin red');return {ok:x[0]===200,status:x[0],json:async()=>x[1]}}});
    let p;oye.notificationclick({action,notification:{tag:'tarea_1',close(){}},waitUntil:x=>{p=x}});await p;
    return {hizo,pide,abre,oye};
  };
  const bien=await con([[200,{}]]);
  assert.deepEqual([bien.pide,bien.hizo,bien.abre],[[['/entra/aviso',{id:'tarea_1',hace:'hecha'}]],[],0]);
  assert.equal((await con([null,[503,{}],[200,{}]],'luego')).hizo.length,0,'a la tercera');
  const no=await con([[404,{error:'Esa tarea ya no está.'}]]);
  assert.deepEqual([no.pide.length,no.hizo],[1,[['No lo he podido apuntar','Esa tarea ya no está.',[]]]]);
  assert.match((await con([null,null,null])).hizo[0][1],/Tócalo/);
  let p;bien.oye.push({data:{json:()=>({id:'t',titulo:'a',texto:'b',botones:['hecha','luego','otra']})},waitUntil:x=>{p=x}});await p;
  assert.deepEqual(bien.hizo.at(-1),['a','b',['Hecha','En 10 minutos']]);
});
/* En la app de Android los recibe ella: la ventana se lo pide por «LivApp», y contesta con el suceso «liv-app». */
function enLaApp({contesta={endpoint:'https://fcm.googleapis.com/fcm/send/f1',keys:{p256dh:'p',auth:'a'}},guardado=null,version=1,ultima=1,callado=false,puede=true,mudo}={}){
  const pedidos=[], avisos=[], hecho=[], oye={}, caja0={'liv-avisos':guardado}, ido=[];let habla=true;
  const caja={navigator:{userAgent:'Mozilla/5.0 (Linux; Android 15) Chrome/140',maxTouchPoints:5},document:{visibilityState:'visible',addEventListener(){}},atob,crypto,TextEncoder,setTimeout,clearTimeout,location:{set href(x){ido.push(x)}},
    localStorage:{getItem:k=>caja0[k]??null,setItem:(k,v)=>{caja0[k]=v}},sessionStorage:{getItem:()=>null,setItem(){},removeItem(){}},matchMedia:()=>({matches:false}),
    addEventListener:(q,f)=>{oye[q]=f},removeEventListener:q=>{delete oye[q]},
    LivApp:{puede:()=>puede,version:()=>version,callado:()=>callado,...(mudo===undefined?{}:{mudo:()=>mudo,suena:q=>{hecho.push(['suena',q]);mudo=''}}),habla:()=>habla,ponHabla:x=>{habla=x},olvida:()=>hecho.push('olvida'),barre:()=>hecho.push('barre'),
      suscribe:(llave,pregunta)=>{hecho.push(['suscribe',llave,pregunta]);setTimeout(()=>oye['liv-app']({detail:contesta}))}}};
  caja.window=caja;
  const L=vm.runInNewContext(ui('avisa.js')+'\n;LivAvisa',caja);
  let estado={puesto:false,texto:false,noche:true,llave:LLAVE,a:''};
  const pide=async c=>{pedidos.push(JSON.parse(JSON.stringify(c)));if(c.avisos&&c.avisos.pon)estado={...estado,puesto:true,texto:c.avisos.texto};if(c.avisos&&c.avisos.quita)estado={...estado,puesto:false};return {avisos:estado,app:ultima}};
  const seccion=()=>{const e=()=>{const x={hijos:[],textContent:'',append(...h){x.hijos.push(...h)}};return x};const b={};
    const s=L.seccion({estado,crea:(t,c,x)=>{const r=e();r.textContent=x||'';return r},uno:(t,f)=>{b[t]=f;return e()},haz:q=>q(pide)});return {b,dice:s.hijos.map(h=>h.textContent).join(' ')}};
  return {L,pide,pedidos,avisos,hecho,oye,ido,seccion,guardado:()=>caja0['liv-avisos'],pon:x=>{estado={...estado,...x}},conecta:()=>L.conecta({pide,aviso:(t,b=[])=>avisos.push([t,b])})};
}
test('En la app se ponen sin navegador, y se le dice al servidor que es ella',async()=>{
  const v=enLaApp();
  await v.conecta();
  await v.avisos[0][1][0].hace();
  assert.deepEqual(v.hecho,['barre',['suscribe',LLAVE,true]]);
  assert.deepEqual(v.pedidos.at(-1),{avisos:{pon:{endpoint:'https://fcm.googleapis.com/fcm/send/f1',keys:{p256dh:'p',auth:'a'}},texto:true,app:true}});
  assert.equal(v.guardado(),'1');
  const no=enLaApp({contesta:{error:'Google no contesta en este aparato.'}});
  await no.conecta();await no.avisos[0][1][0].hace();
  assert.match(no.avisos.at(-1)[0],/Google no contesta/);
  assert.equal(no.pedidos.some(p=>p.avisos),false);
  const sin=enLaApp({puede:false});
  await sin.conecta();
  assert.equal(sin.avisos.length,0);
  assert.match(sin.seccion().dice,/servicios de Google/);
});
test('Si el servidor perdió la ficha, la app pide otra sin preguntar; si la persona los quitó, no',async()=>{
  const v=enLaApp({guardado:'1'});
  await v.conecta();
  assert.deepEqual(v.hecho.slice(1),['olvida',['suscribe',LLAVE,false]]);
  assert.equal(v.pedidos.at(-1).avisos.app,true);
  assert.equal(v.avisos.length,0);
  await v.seccion().b.Quitarlos();
  assert.equal(v.guardado(),'0');
  const n=v.hecho.length;
  await v.conecta();
  assert.deepEqual(v.hecho.slice(n),['barre']);
});
test('En la app se elige si los dice en voz alta, y se avisa si el aparato está en silencio',async()=>{
  const v=enLaApp({callado:true});v.pon({puesto:true,texto:true});
  assert.match(v.seccion().dice,/en voz alta aunque LIV esté cerrada.*Ahora mismo está así/);
  await v.seccion().b['No decirlos en voz alta']();
  assert.match(v.seccion().dice,/no te los digo/);
  assert.ok(v.seccion().b['Decirlos en voz alta']);
});
test('Una app más nueva se ofrece una vez, y la baja el navegador',async()=>{
  const v=enLaApp({ultima:2});
  await v.conecta();
  assert.match(v.avisos[0][0],/versión nueva de la app/);
  v.avisos[0][1][0].hace();
  assert.deepEqual(v.ido,['/LIV.apk']);
  await v.conecta();
  assert.equal(v.avisos.filter(a=>/versión nueva/.test(a[0])).length,1);
});
test('Tocar un aviso con la app ya abierta abre lo suyo',async()=>{
  const v=enLaApp(), vistos=[];
  v.L.tocados(async id=>{vistos.push(id);return true});
  v.oye['liv-aviso']({detail:'n_9'});
  await new Promise(r=>setTimeout(r));
  assert.deepEqual(vistos,['n_9']);
});
test('Si algo que nadie puso a proposito deja mudos los avisos, se dice una vez y se arregla con un toque',async()=>{
  const v=enLaApp({mudo:'volumen',guardado:'1'});v.pon({puesto:true});
  await v.conecta();
  assert.match(v.avisos[0][0],/volumen de las notificaciones está a cero/);
  v.avisos[0][1][0].hace();
  assert.deepEqual(v.hecho.filter(Array.isArray).at(-1),['suena','volumen']);
  const no=enLaApp({mudo:'canal',guardado:'1'});no.pon({puesto:true});
  await no.conecta();no.avisos[0][1][1].hace();
  const n=no.avisos.length;await no.conecta();
  assert.equal(no.avisos.length,n,'dicho que ahora no, no insiste');
});
test('En vibrar no insiste, y en Ajustes dice por qué no suena',async()=>{
  const v=enLaApp({mudo:'vibrar',callado:true,guardado:'1'});v.pon({puesto:true,texto:true});
  await v.conecta();
  assert.equal(v.avisos.length,0);
  assert.match(v.seccion().dice,/está en vibrar: vibran, pero ni suenan/);
  v.seccion().b['Abrir el sonido']();
  assert.deepEqual(v.hecho.filter(Array.isArray).at(-1),['suena','vibrar']);
});
