'use strict';
// node --test tests/cuaderno.test.js
// El panel del cuaderno (ui/cuaderno.js) contra una página fingida. Lo que se vigila: que cada proyecto sale con su
// cliente y sus equipos y dice cómo va, que lo escrito en una nota entra como texto, que un enlace lleva a su nota,
// que lo que se está escribiendo no se pierde, y que quitar pide dos clics.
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
    this.tag=tag;this.children=[];this._texto='';this.hidden=false;this.className='';this.title='';this.value='';this.attrs={};this.style={};this.y=0;this.x=0;
    const yo=this;
    this.classList={toggle(c,si){const van=new Set(yo.className.split(' ').filter(Boolean));si?van.add(c):van.delete(c);yo.className=[...van].join(' ')},
      contains:c=>yo.className.split(' ').includes(c)};
  }
  append(...k){this.children.push(...k)}
  replaceChildren(...k){this.children=[...k]}
  setAttribute(k,v){this.attrs[k]=String(v);if(k==='class')this.className=String(v)}
  focus(){}
  getBoundingClientRect(){return {left:this.x,right:this.x+100,top:this.y,width:100,height:50}}
  get textContent(){return this._texto+this.children.map(k=>typeof k==='string'?k:k.textContent).join('')}
  set textContent(v){this._texto=String(v);this.children=[]}
  todos(){return this.children.flatMap(k=>typeof k==='string'?[]:[k,...k.todos()])}
  con(clase){return this.todos().filter(k=>k.className.split(' ').includes(clase))}
}
const [TALCA,NAVE,VIEJA,SALUD,HIDRO,DAIKIN,RUIDO]=['P/Talca','P/Nave','P/Vieja','C/Salud','C/Hidrotec','E/Daikin','T/Ruido'];
const NOTAS=[[TALCA,'Hospital de Talca','proyecto'],[NAVE,'Nave Hidrotec','proyecto'],[VIEJA,'Clínica Sur','proyecto'],[SALUD,'Salud Sur','cliente'],[HIDRO,'Hidrotec','cliente'],
  [DAIKIN,'Daikin FXFQ50','equipo'],[RUIDO,'Ruido','tema']].map(([id,nombre,clase])=>({id,nombre,clase}));
const OBRA=(id,nombre,cliente,con,mas={})=>({id,nombre,cliente,con,tono:'marcha',estado:'en marcha',hechas:0,total:0,dia:'',tarde:0,...mas});
const OBRAS=[OBRA(TALCA,'Hospital de Talca',SALUD,[DAIKIN,RUIDO],{hechas:1,total:4,dia:'2020-01-05',tarde:2}),OBRA(NAVE,'Nave Hidrotec',HIDRO,[DAIKIN]),OBRA(VIEJA,'Clínica Sur',SALUD,[],{tono:'cerrado',estado:'cerrado'})];
const VISTA=(mas={})=>({apuntes:[{dia:'2026-12-27',texto:'[[Hospital de Talca|el hospital]] · Por <b>ruido</b>, ver [[Otra]]'}],resto:'',obras:[TALCA,NAVE],gente:[],...mas});
const FICHA=(mas={})=>({id:DAIKIN,nombre:'Daikin FXFQ50',clase:'equipo',texto:'x',libre:'## Apuntes\n\n- uno',sello:'s1',proyecto:0,salen:{'hospital de talca':TALCA},vista:VISTA(),...mas});
const PANEL=(mas={})=>({notas:NOTAS,obras:OBRAS,ficha:null,vez:1,carpeta:'C:\\LIV\\Cuaderno',mal:[],proyectos:['Hospital de Talca'],monday:null,...mas});

async function abre(panel=PANEL(),contesta){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()]));
  const pedido=[], hecho=[], relojes=[];
  let ahora=panel;
  const manos={cual:()=>'cuaderno',escena:async d=>{pedido.push(plano(d));if(ahora instanceof Error)throw ahora;return typeof ahora==='function'?ahora(d):ahora},
    cuaderno:async d=>{hecho.push(plano(d));const r=contesta?contesta(d):ahora;if(r instanceof Error)throw r;return r}};
  const caja={document:{getElementById:id=>ids[id],createElement:t=>new El(t),createElementNS:(_,t)=>new El(t)},Math,JSON,Object,String,Number,Array,Map,Set,Date,parseFloat,
    getComputedStyle:()=>({position:'absolute'}),setTimeout:fn=>relojes.push(fn),clearTimeout(){}};
  vm.createContext(caja);
  vm.runInContext(ui('formato.js')+'\n'+ui('cuaderno.js')+'\n;this.C=LivCuaderno;',caja);
  caja.C.arranca(manos);
  await caja.C.trae();
  const tarjeta=n=>[...ids.cuGrupos.todos(),...ids.cuCosas.todos(),...ids.cuFicha.todos()].find(e=>e.tag==='button'&&e.title===n);
  return {ids,pedido,hecho,relojes,tarjeta,C:caja.C,pon:p=>{ahora=p},obras:()=>ids.cuGrupos.con('cu-obra').map(e=>e.title),cosas:()=>ids.cuCosas.con('cu-cosa').map(e=>e.title),
    envia:id=>ids[id].onsubmit({preventDefault(){}})};
}

test('Cada cliente con sus proyectos, y los equipos que llevan, unidos con hilos',async()=>{
  const v=await abre();
  assert.deepEqual(v.ids.cuGrupos.children.map(g=>[g.con('cu-cliente')[0].title,...g.con('cu-obra').map(o=>o.title)]),[['Salud Sur','Hospital de Talca'],['Hidrotec','Nave Hidrotec']]);
  assert.deepEqual(v.cosas(),['Daikin FXFQ50','Ruido']);
  assert.equal(v.ids.cuHilos.children.length,5,'dos de cliente y tres de equipo');
  assert.equal(v.ids.cuVacio.hidden,true);
  assert.match(v.tarjeta('Daikin FXFQ50').textContent,/En 2 proyectos/);
});

test('La tarjeta de un proyecto dice cómo va: estado, entrega, atrasadas y cuánto lleva',async()=>{
  const v=await abre(), t=v.tarjeta('Hospital de Talca');
  assert.match(t.textContent,/En marcha/);
  assert.match(t.textContent,/Entrega 5 ene 2020/);
  assert.match(t.textContent,/2 atrasadas/);
  assert.match(t.textContent,/25%/);
  assert.equal(v.tarjeta('Nave Hidrotec').con('cu-aro').length,0,'sin tareas no se mide nada');
});

test('Los cerrados salen con «Todos», y buscar mira nombres, clientes y equipos',async()=>{
  const v=await abre();
  assert.equal(v.ids.cuFiltro.hidden,false);
  v.ids.cuTodos.onclick();
  assert.ok(v.obras().includes('Clínica Sur'));
  v.ids.cuMarcha.onclick();
  assert.ok(!v.obras().includes('Clínica Sur'));
  const busca=t=>{v.ids.cuBusca.value=t;v.ids.cuBusca.oninput();return v.obras()};
  assert.deepEqual(busca('CLINICA'),['Clínica Sur'],'buscando salen también los cerrados');
  assert.deepEqual(busca('hidrotec'),['Nave Hidrotec']);
  assert.deepEqual(busca('daikin'),['Hospital de Talca','Nave Hidrotec']);
  assert.deepEqual(busca('zzz'),[]);
  assert.match(v.ids.cuVacio.textContent,/Nada/);
});

test('Al señalar una tarjeta se enciende su hilo entero',async()=>{
  const v=await abre();
  const cerca=()=>[...v.ids.cuGrupos.todos(),...v.ids.cuCosas.todos()].filter(e=>e.classList.contains('cu-cerca')).map(e=>e.title).sort();
  v.tarjeta('Hospital de Talca').onpointerenter();
  assert.deepEqual(cerca(),['Daikin FXFQ50','Hospital de Talca','Ruido','Salud Sur']);
  v.tarjeta('Daikin FXFQ50').onpointerenter();
  assert.deepEqual(cerca(),['Daikin FXFQ50','Hidrotec','Hospital de Talca','Nave Hidrotec','Salud Sur']);
  v.tarjeta('Daikin FXFQ50').onpointerleave();
  assert.deepEqual(cerca(),[]);
});

test('Una nota se lee como texto, y sus enlaces y tarjetas llevan a la otra',async()=>{
  const v=await abre(d=>PANEL({ficha:d.n===DAIKIN?FICHA():d.n?FICHA({id:d.n,nombre:'Hospital de Talca',clase:'proyecto',proyecto:1}):null}));
  await v.tarjeta('Daikin FXFQ50').onclick();
  const f=v.ids.cuFicha;
  assert.equal(v.ids.cuTodo.hidden,true);
  assert.match(f.textContent,/el hospital · Por <b>ruido<\/b>, ver Otra/);
  const enlaces=f.con('cu-enlace');
  assert.deepEqual(enlaces.map(e=>e.textContent),['el hospital'],'lo que no tiene nota no se pulsa');
  assert.match(f.textContent,/Dónde se ha usado/);
  assert.equal(v.ids.cuQuita.hidden,false);
  await enlaces[0].onclick();
  assert.equal(v.pedido.at(-1).n,TALCA);
  assert.equal(v.ids.cuQuita.hidden,true,'la de un proyecto se va con su proyecto');
  v.ids.cuAtras.onclick();
  assert.equal(v.ids.cuTodo.hidden,false);
});

test('La ficha de un proyecto: cuánto lleva, lo que falta, lo que ha pasado, qué lleva y quién',async()=>{
  const v=await abre(PANEL({ficha:FICHA({id:TALCA,nombre:'Hospital de Talca',clase:'proyecto',proyecto:1,vista:VISTA({codigo:'ID-7',que:'Quirófanos',apuntes:[],obras:[],
    faltan:[{que:'Pedir la ficha',dia:'2020-01-01',alta:true,mas:'En curso · Ana Ruiz'}],pasado:[{dia:'2026-12-20',texto:'Aprobado <i>todo</i>',junta:false},{dia:'2026-12-01',texto:'Arranque',junta:true}],
    con:[{id:DAIKIN,porque:'Por ruido'}],gente:[{nombre:'Ana Ruiz',es:'jefa de obra'}],datos:[['Fase','Diseño']]})})}));
  const t=v.ids.cuFicha.textContent;
  for(const dice of ['Salud Sur','ID-7','Quirófanos','1 de 4','Pedir la ficha','Era el 1 ene 2020','Urgente','Aprobado <i>todo</i>','reunión','Por ruido','AR','jefa de obra','Diseño'])assert.ok(t.includes(dice),dice+' · '+t);
});

test('Lo que se está escribiendo no lo pisa lo que llegue, ni se pierde al volver',async()=>{
  const v=await abre(PANEL({ficha:FICHA()}),()=>PANEL({ficha:FICHA({libre:'nuevo',sello:'s2'})}));
  v.ids.cuEdita.onclick();
  assert.equal(v.ids.cuTexto.value,'## Apuntes\n\n- uno');
  v.ids.cuTexto.value='a medias';
  v.pon(PANEL({ficha:FICHA({sello:'s9'})}));
  await v.C.trae();
  assert.equal(v.ids.cuEscribe.hidden,false);
  assert.equal(v.ids.cuTexto.value,'a medias');
  v.ids.cuAtras.onclick();
  assert.equal(v.ids.cuNota.hidden,false);
  assert.match(v.ids.cuDice.textContent,/a medio escribir/);
  await v.envia('cuEscribe');
  assert.deepEqual(v.hecho.at(-1),{que:'guarda',id:DAIKIN,sello:'s1',texto:'a medias'},'con el sello de lo que se leyó: si cambió, el servidor lo dice');
  assert.equal(v.ids.cuEscribe.hidden,true);
});

test('Si no se puede guardar, se dice y lo escrito sigue ahí',async()=>{
  const v=await abre(PANEL({ficha:FICHA()}),()=>new Error('Esta nota ha cambiado. [CUADERNO_CAMBIO]'));
  v.ids.cuEdita.onclick();v.ids.cuTexto.value='lo mío';
  await v.envia('cuEscribe');
  assert.equal(v.ids.cuDice.textContent,'Esta nota ha cambiado.');
  assert.equal(v.ids.cuTexto.value,'lo mío');
  assert.equal(v.ids.cuEscribe.hidden,false);
});

test('Apuntar en la nota abierta, y quitarla con dos clics',async()=>{
  const v=await abre(PANEL({ficha:FICHA()}));
  v.ids.cuApunte.value='  ';await v.envia('cuApunta');
  assert.equal(v.hecho.length,0);
  v.ids.cuApunte.value='Vibra';await v.envia('cuApunta');
  assert.deepEqual(v.hecho.at(-1),{que:'apunta',id:DAIKIN,texto:'Vibra'});
  assert.equal(v.ids.cuApunte.value,'');
  v.ids.cuQuita.onclick();
  assert.equal(v.hecho.length,1);
  await v.ids.cuQuita.onclick();
  assert.deepEqual(v.hecho.at(-1),{que:'quita',id:DAIKIN});
});

test('Una nota nueva dice de qué es, su nombre, qué apuntar y el proyecto',async()=>{
  const v=await abre(PANEL(),()=>PANEL({ficha:FICHA()}));
  v.ids.cuOtra.onclick();
  assert.equal(v.ids.cuNueva.hidden,false);
  assert.equal(v.ids.cuTodo.hidden,true);
  assert.deepEqual(v.ids.cuProyecto.children.map(o=>o.value),['','Hospital de Talca']);
  v.ids.cuClase.value='tema';v.ids.cuNuevaNombre.value='Ruido';v.ids.cuNuevaTexto.value='35 dBA';v.ids.cuProyecto.value='Hospital de Talca';
  await v.envia('cuNueva');
  assert.deepEqual(v.hecho.at(-1),{que:'apunta',clase:'tema',nombre:'Ruido',texto:'35 dBA',proyecto:'Hospital de Talca'});
  assert.equal(v.ids.cuNueva.hidden,true);
  assert.equal(v.ids.cuNota.hidden,false);
});

test('Sin proyectos explica cómo empezar, y si algo no se pudo escribir lo dice',async()=>{
  const v=await abre(PANEL({notas:[],obras:[]}));
  assert.match(v.ids.cuVacio.textContent,/Aquí saldrá/);
  v.pon(PANEL({mal:['Salud Sur']}));await v.C.trae();
  assert.match(v.ids.cuDice.textContent,/«Salud Sur»/);
  v.pon(new Error('No llego. [RED]'));await v.C.trae();
  assert.equal(v.ids.cuDice.textContent,'No llego.');
});

const MON=(mas={})=>({tablero:{id:'201',nombre:'Master Proyectos'},no:false,cuantos:3,va:false,visto:Date.now()/1000-600,mal:'',sugerido:'201',
  tableros:[{id:'201',nombre:'Master Proyectos',espacio:'Operaciones'},{id:'202',nombre:'CRM',espacio:'Comercial'}],...mas});
test('Dice de qué tablero de Monday salen, y deja actualizar, cambiar o no traerlos',async()=>{
  const v=await abre(PANEL({monday:MON()}));
  assert.equal(v.ids.cuMondayDice.textContent,'3 proyectos de Monday, de «Master Proyectos», hace 10 min.');
  assert.equal(v.ids.cuMondayElige.hidden,true);
  await v.ids.cuMondayTrae.onclick();
  assert.equal(v.hecho.at(-1).que,'monday_trae');
  v.ids.cuMondayCambia.onclick();
  assert.equal(v.ids.cuMondayElige.hidden,false);
  assert.deepEqual(v.ids.cuMondayCual.children.map(o=>o.value),['201','202','']);
  v.ids.cuMondayCual.value='';
  await v.envia('cuMondayElige');
  assert.equal(v.hecho.at(-1).que,'monday');
  assert.equal(v.hecho.at(-1).tablero,'');
  assert.equal(v.ids.cuMondayElige.hidden,true);
});

test('Si no está claro qué tablero es, lo pregunta con el más probable puesto; mientras llegan, lo mira solo',async()=>{
  const v=await abre(PANEL({monday:MON({tablero:null,visto:0,cuantos:0})}));
  assert.equal(v.ids.cuMondayElige.hidden,false);
  assert.equal(v.ids.cuMondayCual.value,'201');
  assert.equal(v.ids.cuMondayDeja.hidden,true);
  v.pon(PANEL({monday:MON({va:true})}));await v.C.trae();
  assert.match(v.ids.cuMondayDice.textContent,/^Trayendo/);
  assert.equal(v.relojes.length,1);
  const antes=v.pedido.length;v.relojes[0]();
  assert.equal(v.pedido.length,antes+1);
});

test('Sin Monday no sale nada; sin recorrerlo, dice qué hacer; y su nota se abre allí y no se quita aquí',async()=>{
  const v=await abre();
  assert.equal(v.ids.cuMonday.hidden,true);
  v.pon(PANEL({monday:{sin_mapa:true}}));await v.C.trae();
  assert.match(v.ids.cuMondayDice.textContent,/pestaña «Monday»/);
  assert.equal(v.ids.cuMondayHace.hidden,true);
  v.pon(PANEL({monday:MON({mal:'No llego.'}),ficha:FICHA({monday:true,web:true})}));await v.C.trae();
  assert.match(v.ids.cuMondayDice.textContent,/No llego/);
  assert.equal(v.ids.cuQuita.hidden,true);
  await v.ids.cuWeb.onclick();
  assert.deepEqual(v.hecho.at(-1),{que:'monday_abre',id:DAIKIN});
});
