'use strict';
// node --test tests/cuaderno.test.js
// El panel del cuaderno (ui/cuaderno.js) contra una página fingida. Lo que se vigila: que lo escrito en una nota
// entra como texto, que un enlace lleva a su nota, que lo que se está escribiendo no se pierde, que quitar pide
// dos clics, y que el mapa enseña todas las notas y siempre igual.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const ui=name=>fs.readFileSync(path.join(__dirname,'../ui',name),'utf8');
const html=ui('index.html');
const plano=x=>JSON.parse(JSON.stringify(x));

class El{
  constructor(tag='div'){
    this.tag=tag;this.children=[];this._texto='';this.hidden=false;this.className='';this.title='';this.value='';this.attrs={};this.enfocado=0;
    const yo=this;
    this.classList={toggle(c,si){const van=new Set(yo.className.split(' ').filter(Boolean));si?van.add(c):van.delete(c);yo.className=[...van].join(' ')},
      contains:c=>yo.className.split(' ').includes(c)};
  }
  append(...k){this.children.push(...k)}
  replaceChildren(...k){this.children=[...k]}
  setAttribute(k,v){this.attrs[k]=String(v);if(k==='class')this.className=String(v)}
  focus(){this.enfocado++}
  getBoundingClientRect(){return {left:0,top:0}}
  get textContent(){return this._texto+this.children.map(k=>typeof k==='string'?k:k.textContent).join('')}
  set textContent(v){this._texto=String(v);this.children=[]}
  todos(){return this.children.flatMap(k=>typeof k==='string'?[]:[k,...k.todos()])}
}
const NOTAS=[['Proyectos/Hospital de Talca.md','Hospital de Talca','proyecto'],['Clientes/Salud Sur.md','Salud Sur','cliente'],
  ['Equipos/Daikin FXFQ50.md','Daikin FXFQ50','equipo'],['Temas/Ruido.md','Ruido','tema']].map(([id,nombre,clase])=>({id,nombre,clase,cuando:1}));
const FICHA=(mas={})=>({id:NOTAS[2].id,nombre:'Daikin FXFQ50',clase:'equipo',texto:'## Apuntes\n\n- 27/12/2026 · [[Hospital de Talca|el hospital]] · Por <b>ruido</b>, ver [[Otra]]',
  libre:'## Apuntes\n\n- uno',sello:'s1',proyecto:0,salen:{'hospital de talca':NOTAS[0].id},cerca:[NOTAS[0]],...mas});
const PANEL=(mas={})=>({notas:NOTAS,enlaces:[[0,1],[0,2]],ficha:null,vez:1,carpeta:'C:\\LIV\\Cuaderno',mal:[],proyectos:['Hospital de Talca'],...mas});

async function abre(panel=PANEL(),contesta){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()]));
  const pedido=[], hecho=[];
  let ahora=panel;
  const manos={cual:()=>'cuaderno',escena:async d=>{pedido.push(plano(d));if(ahora instanceof Error)throw ahora;return typeof ahora==='function'?ahora(d):ahora},
    cuaderno:async d=>{hecho.push(plano(d));const r=contesta?contesta(d):ahora;if(r instanceof Error)throw r;return r}};
  const caja={document:{getElementById:id=>ids[id],createElement:t=>new El(t),createElementNS:(_,t)=>new El(t)},Math,JSON,Object,String,Number,Array,Map,Set};
  vm.createContext(caja);
  vm.runInContext(ui('formato.js')+'\n'+ui('cuaderno.js')+'\n;this.C=LivCuaderno;',caja);
  caja.C.arranca(manos);
  await caja.C.trae();
  return {ids,pedido,hecho,C:caja.C,pon:p=>{ahora=p},bolas:id=>ids[id].children.filter(k=>k.tag==='g'),
    fila:n=>ids.cuLista.todos().filter(k=>k.tag==='button').find(b=>b.textContent===n),envia:id=>ids[id].onsubmit({preventDefault(){}})};
}

test('La lista va por clases, se busca sin tildes, y el mapa enseña todas las notas y sus enlaces',async()=>{
  const v=await abre();
  assert.deepEqual(v.ids.cuLista.children.map(k=>k.textContent),['Proyectos','Hospital de Talca','Clientes','Salud Sur','Equipos','Daikin FXFQ50','Temas','Ruido']);
  assert.equal(v.bolas('cuMapa').length,4);
  assert.equal(v.ids.cuMapa.children.filter(k=>k.tag==='line').length,2);
  assert.equal(v.ids.cuNota.hidden,true);
  v.ids.cuBusca.value='HOSPÍTAL';v.ids.cuBusca.oninput();
  assert.deepEqual(v.ids.cuLista.children.map(k=>k.textContent),['Proyectos','Hospital de Talca']);
});

test('El mapa sale igual cada vez, dentro de su sitio y sin dos notas encima',async()=>{
  const sitios=async()=>(await abre()).bolas('cuMapa').map(g=>g.attrs.transform);
  const a=await sitios();
  assert.deepEqual(a,await sitios());
  const puntos=a.map(t=>t.match(/-?[\d.]+/g).map(Number));
  for(const [x,y] of puntos)assert.ok(x>0&&x<800&&y>0&&y<500,a.join(' '));
  puntos.forEach((p,i)=>puntos.slice(i+1).forEach(q=>assert.ok(Math.hypot(p[0]-q[0],p[1]-q[1])>40,a.join(' '))));
});

test('Con muchas notas se dibujan las más enlazadas y se dice',async()=>{
  const notas=Array.from({length:260},(_,i)=>({id:'t/'+i,nombre:'N'+i,clase:'tema',cuando:1}));
  const v=await abre(PANEL({notas,enlaces:[[258,259]]}));
  assert.equal(v.bolas('cuMapa').length,220);
  assert.ok(v.bolas('cuMapa').some(g=>g.textContent.includes('N259')));
  assert.equal(v.ids.cuTope.hidden,false);
  assert.match(v.ids.cuTope.textContent,/220.*260/);
});

test('Una nota se lee como texto, y sus enlaces llevan a la otra nota',async()=>{
  const v=await abre(d=>PANEL({ficha:d.n===NOTAS[2].id?FICHA():d.n?FICHA({id:d.n,nombre:'Hospital de Talca',proyecto:1}):null}));
  await v.fila('Daikin FXFQ50').onclick();
  const lee=v.ids.cuLee;
  assert.match(lee.textContent,/el hospital · Por <b>ruido<\/b>, ver Otra/);
  assert.ok(!lee.todos().some(k=>k.tag==='b'));
  const enlaces=lee.todos().filter(k=>k.className==='cu-enlace');
  assert.deepEqual(enlaces.map(e=>e.textContent),['el hospital'],'lo que no tiene nota no se pulsa');
  assert.equal(v.ids.cuQuita.hidden,false);
  await enlaces[0].onclick();
  assert.equal(v.pedido.at(-1).n,NOTAS[0].id);
  assert.equal(v.ids.cuNombre.textContent,'Hospital de Talca');
  assert.equal(v.ids.cuQuita.hidden,true,'la de un proyecto se va con su proyecto');
});

test('Un clic en el mapa abre la nota; arrastrarlo, no',async()=>{
  const v=await abre();
  const mapa=v.ids.cuMapa, antes=v.pedido.length;
  mapa.onpointerdown({clientX:0,clientY:0});mapa.onpointermove({clientX:40,clientY:0,pointerId:1});mapa.onpointerup({});
  v.bolas('cuMapa')[1].onclick();
  assert.equal(v.pedido.length,antes);
  mapa.onpointerdown({clientX:0,clientY:0});mapa.onpointerup({});
  v.bolas('cuMapa')[1].onclick();
  assert.equal(v.pedido.at(-1).n,NOTAS[1].id);
});

test('Lo que se está escribiendo no lo pisa lo que llegue, ni se pierde al pulsar otra nota',async()=>{
  const v=await abre(PANEL({ficha:FICHA()}),()=>PANEL({ficha:FICHA({libre:'nuevo',sello:'s2'})}));
  v.ids.cuEdita.onclick();
  assert.equal(v.ids.cuTexto.value,'## Apuntes\n\n- uno');
  v.ids.cuTexto.value='a medias';
  v.pon(PANEL({ficha:FICHA({sello:'s9'})}));
  await v.C.trae();
  assert.equal(v.ids.cuEscribe.hidden,false);
  assert.equal(v.ids.cuTexto.value,'a medias');
  const antes=v.pedido.length;
  v.fila('Salud Sur').onclick();
  assert.equal(v.pedido.length,antes);
  assert.match(v.ids.cuDice.textContent,/a medio escribir/);
  await v.envia('cuEscribe');
  assert.deepEqual(v.hecho.at(-1),{que:'guarda',id:NOTAS[2].id,sello:'s1',texto:'a medias'},'con el sello de lo que se leyó: si cambió, el servidor lo dice');
  assert.equal(v.ids.cuEscribe.hidden,true);
});

test('Si no se puede guardar, se dice y lo escrito sigue ahí',async()=>{
  const v=await abre(PANEL({ficha:FICHA()}),()=>new Error('Esta nota ha cambiado. [CUADERNO_CAMBIO]'));
  v.ids.cuEdita.onclick();v.ids.cuTexto.value='lo mío';
  await v.envia('cuEscribe');
  assert.equal(v.ids.cuDice.hidden,false);
  assert.equal(v.ids.cuDice.textContent,'Esta nota ha cambiado.');
  assert.equal(v.ids.cuTexto.value,'lo mío');
  assert.equal(v.ids.cuEscribe.hidden,false);
});

test('Apuntar en la nota abierta, y quitarla con dos clics',async()=>{
  const v=await abre(PANEL({ficha:FICHA()}));
  v.ids.cuApunte.value='  ';await v.envia('cuApunta');
  assert.equal(v.hecho.length,0);
  v.ids.cuApunte.value='Vibra';await v.envia('cuApunta');
  assert.deepEqual(v.hecho.at(-1),{que:'apunta',id:NOTAS[2].id,texto:'Vibra'});
  assert.equal(v.ids.cuApunte.value,'');
  v.ids.cuQuita.onclick();
  assert.equal(v.hecho.length,1);
  await v.ids.cuQuita.onclick();
  assert.deepEqual(v.hecho.at(-1),{que:'quita',id:NOTAS[2].id});
});

test('Una nota nueva dice de qué es, su nombre, qué apuntar y el proyecto',async()=>{
  const v=await abre(PANEL(),()=>PANEL({ficha:FICHA()}));
  v.ids.cuOtra.onclick();
  assert.equal(v.ids.cuNueva.hidden,false);
  assert.equal(v.ids.cuMapaCaja.hidden,true);
  assert.deepEqual(v.ids.cuProyecto.children.map(o=>o.value),['','Hospital de Talca']);
  Object.assign(v.ids.cuClase,{value:'tema'});v.ids.cuNuevaNombre.value='Ruido';v.ids.cuNuevaTexto.value='35 dBA';v.ids.cuProyecto.value='Hospital de Talca';
  await v.envia('cuNueva');
  assert.deepEqual(v.hecho.at(-1),{que:'apunta',clase:'tema',nombre:'Ruido',texto:'35 dBA',proyecto:'Hospital de Talca'});
  assert.equal(v.ids.cuNueva.hidden,true);
  assert.equal(v.ids.cuNota.hidden,false);
});

test('Sin notas lo explica, y si algo no se pudo escribir lo dice',async()=>{
  const v=await abre(PANEL({notas:[],enlaces:[]}));
  assert.equal(v.ids.cuVacio.hidden,false);
  assert.equal(v.ids.cuMapa.hidden,true);
  v.pon(PANEL({mal:['Salud Sur']}));await v.C.trae();
  assert.match(v.ids.cuDiceMapa.textContent,/«Salud Sur»/);
  v.pon(new Error('No llego. [RED]'));await v.C.trae();
  assert.equal(v.ids.cuDiceMapa.textContent,'No llego.');
});
