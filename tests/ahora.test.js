'use strict';
// node --test tests/ahora.test.js
// «Sesión actual»: que dice la verdad de lo que hace el chat abierto, que sus pasos llevan a su sitio, y que lo gastado
// es de ese chat y no del anterior.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const ui=n=>fs.readFileSync(path.join(__dirname,'../ui',n),'utf8');
class El{
  constructor(tag){this.tag=tag;this.children=[];this.hidden=false;this._t='';this.className='';this.clases=new Set();
    this.classList={add:c=>this.clases.add(c),remove:c=>this.clases.delete(c),toggle:(c,si)=>si?this.clases.add(c):this.clases.delete(c)}}
  append(...k){this.children.push(...k)} replaceChildren(...k){this._t='';this.children=k}
  get textContent(){return this._t+this.children.map(k=>k.textContent).join('')} set textContent(t){this._t=t;this.children=[]}
}
const paso=(ve,ok=true)=>({className:'hace',paso:{ve,ok},classList:{add(){},remove(){}},visto:0,scrollIntoView(){this.visto++}});
const pide=que=>({className:'permiso',querySelector:()=>({textContent:que}),classList:{add(){},remove(){}},scrollIntoView(){}});
function abre({chat='t_1',piezas=[],turno=null,como='',ultimo=null}={}){
  const ids=Object.fromEntries([...ui('index.html').matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El(id)]));
  ids.tPrograma.selectedOptions=[{textContent:'AutoCAD'}];
  const v={ids,chat,piezas,turno,como,ultimo,delante:0,relojes:0};
  const caja={document:{getElementById:i=>ids[i],createElement:t=>new El(t)},performance:{now:()=>75000},setTimeout(){},
    setInterval:()=>{v.relojes++;return 1},clearInterval:()=>{v.relojes--}};
  v.A=vm.runInNewContext(ui('ahora.js')+'\n;LivAhora',caja);
  v.A.arranca({chat:()=>v.chat,piezas:()=>v.piezas,turno:()=>v.turno,ultimo:()=>v.ultimo,como:()=>v.como,chatDelante:()=>v.delante++});
  v.lista=()=>ids.ahPasos.children.map(li=>li.textContent);
  v.datos=()=>ids.ahDatos.children.map(k=>k.textContent);
  return v;
}

test('dice lo que hace el chat: trabaja, espera tu clic, está en cola, se quedó a medias o nada',()=>{
  const v=abre({turno:{desde:0,paso:'AutoCAD · leer las capas',usd:0,parando:false}}), dice=()=>[v.ids.ahDice.textContent,v.ids.ahMas.textContent];
  assert.deepEqual(dice(),['Trabajando','Último paso: Leer las capas']);
  assert.deepEqual([v.ids.ahReloj.hidden,v.ids.ahReloj.textContent,v.relojes],[false,'1 min 15 s',1]);
  v.turno.parando=true;v.A.pinta();assert.equal(dice()[0],'Parando…');
  v.turno=null;v.piezas=[pide('¿Limpiar el plano?')];v.A.pinta();
  assert.deepEqual(dice(),['Espera tu clic','¿Limpiar el plano?']);
  assert.equal(v.ids.ahReloj.hidden,true);
  v.piezas=[];v.como='cola';v.A.pinta();assert.equal(dice()[0],'En cola');
  v.como='cortada';v.A.pinta();assert.equal(dice()[0],'Sin acabar');
  assert.match(dice()[1],/antes de repetirlo/);
  v.como='';v.A.pinta();assert.equal(dice()[0],'Sin nada en marcha');
});
test('la actividad: lo que espera delante, lo último primero, lo repetido junto y cada paso lleva a su sitio',()=>{
  const capas=paso('AutoCAD · leer las capas'), otra=paso('AutoCAD · leer las capas'), mal=paso('Word · escribir',false);
  const v=abre({piezas:[{className:'pides'},capas,otra,mal,pide('¿Seguir?')]});
  assert.deepEqual(v.lista(),['¿Seguir?tu clic','Word · escribirfalló','Leer las capas (2 veces)']);
  v.ids.ahPasos.children[2].children[0].onclick();
  assert.deepEqual([otra.visto,capas.visto,v.delante],[1,0,1]);
  assert.ok(v.ids.taller.clases.has('con-pasos'));
  v.piezas=Array.from({length:9},(_,i)=>paso('Paso '+i));v.A.pinta();
  assert.deepEqual([v.lista().length,v.lista()[0]],[5,'Paso 8']);
  v.piezas=[];v.A.pinta();
  assert.deepEqual([v.ids.ahActividad.hidden,v.ids.taller.clases.has('con-pasos')],[true,false]);
});
test('lo gastado es lo guardado más lo de ahora, y al cambiar de chat no se queda lo del anterior',()=>{
  const v=abre({ultimo:{usd:.061,con:'Opus'}});
  v.A.trae({abierto:'Planta 2.dwg',chat:{usd:.5,empezo:'22:10',veces:3}},'t_1');
  assert.equal(v.ids.ahGasto.textContent,'0,500 $');
  assert.deepEqual(v.datos(),['Claude en este chat','0,500 $','Lo último que pediste','0,061 $','Ha pensado','Opus','Me has pedido','3 cosas','Empezó','22:10']);
  assert.match(v.ids.ahArchivo.textContent,/Planta 2\.dwg/);
  v.turno={desde:0,paso:'',usd:.034};v.A.pinta();
  assert.equal(v.ids.ahGasto.textContent,'0,534 $');
  assert.equal(v.datos()[2],'De eso, lo que hace ahora');
  v.turno=null;v.chat='t_2';v.A.pinta();
  assert.deepEqual([v.ids.ahGasto.textContent,v.ids.ahArchivo.hidden,v.datos().length],['',true,0]);
  v.A.trae({abierto:'X.dwg',chat:{usd:9,empezo:'',veces:1}},'t_1');
  assert.equal(v.ids.ahGasto.textContent,'','lo de otro chat que llega tarde no se enseña');
  v.chat='';v.A.pinta();
  assert.deepEqual([v.ids.ahSesion.hidden,v.ids.ahTitulo.hidden],[true,true]);
});
test('en la página no hay dos piezas con el mismo nombre',()=>{
  const todos=[...ui('index.html').matchAll(/\bid="([^"]+)"/g)].map(([,id])=>id);
  assert.deepEqual(todos.filter((id,i)=>todos.indexOf(id)!==i),[]);
});
