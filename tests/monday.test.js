'use strict';
// node --test tests/monday.test.js
// El panel de Monday (ui/monday.js) contra una página fingida: que las cifras y los filtros dicen lo que hay, que lo
// escrito por otros entra como texto, que una nota a medio escribir no se pierde, y que ningún clic pide un cambio.
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const ui=n=>fs.readFileSync(path.join(__dirname,'../ui',n),'utf8'),html=ui('index.html'),plano=x=>JSON.parse(JSON.stringify(x));
class El{
  constructor(tag='div'){this.tag=tag;this.children=[];this._t='';this.hidden=false;this.className='';this.attrs={};this.dataset={};this.style={};this.value='';this.checked=false;this.scrollTop=0;this.title=''}
  append(...k){this.children.push(...k)}
  replaceChildren(...k){this.children=[...k]}
  setAttribute(k,v){this.attrs[k]=String(v)}
  removeAttribute(k){delete this.attrs[k]}
  focus(){this.foco=true}
  get firstChild(){return this.children[0]}
  get textContent(){return this._t+this.children.map(k=>k.textContent).join('')}
  set textContent(v){this._t=String(v);this.children=[]}
  todos(f){return this.children.flatMap(k=>[...(f(k)?[k]:[]),...k.todos(f)])}
}
const tarea=(id,nombre,o={})=>({id:String(id),nombre,url:'https://estudio.monday.com/x',tablero:'Obras',estado:'En curso',quien:'Ana Ruiz',dia:'',tarde:0,quieta:0,...o});
const VISTA=()=>({conectado:true,va:null,falla:null,rutinas:false,parada:14,dias:7,
  mapa:{hecho:1.7e9,general:'',sin_leer:2,mal:[],tableros:[
    {id:'1',nombre:'Obras',espacio:'Proyectos',url:'u',cuantas:5,dice:'',nota:'',sigue:true,columnas:['Estado'],automatismos:['Avisar'],papel:{estado:'e',fecha:'',persona:''},
      elegibles:[{id:'e',n:'Estado',tipo:'estado',estados:[{n:'En curso',hecho:false},{n:'Listo',hecho:true}]},{id:'f',n:'Entrega',tipo:'fecha',estados:[]}]},
    {id:'2',nombre:'<img src=x onerror=1>',espacio:'Proyectos',url:'u',cuantas:3,dice:'',nota:'De prueba',sigue:false,columnas:[],automatismos:null}],
    agentes:[{id:'90',nombre:'Agente de compras',nota:'',en:['Obras'],n:2,ultima:1.7e9,donde:['Obras']}]},
  estado:{visto:1.7e9,tableros:[{id:'1',nombre:'Obras',total:5,hechas:1,atrasadas:2,sin:1,paradas:1,mide:true,estados:[]}],hay:3,mal:[],
    atencion:[tarea(1,'Planos',{tarde:12}),tarea(2,'Memoria',{tarde:1}),tarea(3,'Visita',{quien:'',quieta:20})],
    carga:[{n:'Ana Ruiz',c:3,tarde:2},{n:'Luis Ortega',c:1,tarde:0}],fallan:{n:2,porque:[{d:'Falta la columna',c:2}]}}});
function abre(){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()])),hecho=[],relojes=[];
  for(const [,l] of html.matchAll(/data-lado="([^"]+)"/g)){const b=new El('button');b.dataset.lado=l;ids.mLados.append(b)}
  const c={d:VISTA(),falla:null};
  const doc={getElementById:id=>ids[id]||Object.values(ids).flatMap(e=>e.todos(k=>k.id===id))[0]||null,createElement:t=>new El(t)};
  const manos={cual:()=>'monday',di:f=>hecho.push(['di',f]),escribe:t=>hecho.push(['escribe',t]),conexion:q=>hecho.push(['conexion',q]),
    escena:async x=>{hecho.push(['escena',plano(x)]);return c.d},monday:async x=>{hecho.push(['monday',plano(x)]);if(c.falla)throw new Error(c.falla);return c.d}};
  const M=vm.runInNewContext(ui('monday.js')+'\n;LivMonday',{document:doc,console,setTimeout:(f,ms)=>relojes.push([f,ms]),clearTimeout(){}});
  M.arranca(manos);
  return {M,ids,hecho,relojes,c,boton:(d,t)=>ids[d].todos(k=>k.tag==='button'&&k.textContent===t)[0]};
}
test('Las cifras suman lo que hay, y al pulsar una se ven solo esas tareas',async()=>{
  const v=abre();await v.M.trae();
  assert.deepEqual(v.ids.mCifras.children.map(c=>c.firstChild.textContent),['4','2','1','1','2']);
  assert.equal(v.ids.mAtencion.children.length,3);
  v.ids.mCifras.children[1].onclick();
  assert.deepEqual(v.ids.mAtencion.children.map(l=>l.children[1].textContent),['12 días tarde','1 día tarde']);
  assert.equal(v.ids.mAtencionTitulo.textContent,'Atrasadas');
  v.ids.mTodas.onclick();
  assert.equal(v.ids.mAtencion.children.length,3);
});
test('Sin permiso para ver las automatizaciones no se dice que van bien',async()=>{
  const v=abre();v.c.d.estado.fallan=null;await v.M.trae();
  assert.equal(v.ids.mCifras.children.length,4);
});
test('Lo escrito por otros entra como texto',async()=>{
  const v=abre();await v.M.trae();
  assert.ok(v.ids.mLado.textContent.includes('<img src=x onerror=1>'));
  assert.equal(v.ids.mLado.todos(k=>k.tag==='img').length,0);
  assert.ok(!/innerHTML|insertAdjacent|outerHTML/.test(ui('monday.js')));
});
test('Pedir algo de una tarea deja la frase empezada: no cambia nada sola',async()=>{
  const v=abre();await v.M.trae();
  v.boton('mAtencion','Pedir a LIV').onclick();
  assert.deepEqual(v.hecho.at(-1),['escribe','En Monday, con la tarea «Planos» del tablero «Obras»: ']);
  v.boton('mAtencion','Abrir').onclick();
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'abre',tarea:'1'}]);
});
test('Una nota a medio escribir aguanta que llegue el estado, y si no se guarda no se pierde',async()=>{
  const v=abre();await v.M.trae();
  v.ids.mLados.children.find(b=>b.dataset.lado==='saber').onclick();
  v.boton('mLado','Para qué sirve: sin anotar').onclick();
  const t=v.ids.mLado.todos(k=>k.tag==='textarea')[0];
  t.value='Cada obra';
  await v.M.trae();
  assert.equal(v.ids.mLado.todos(k=>k.tag==='textarea')[0],t);
  v.c.falla='No se ha podido guardar. [MONDAY_NOTA]';
  await v.ids.mLado.todos(k=>k.tag==='form')[0].onsubmit({preventDefault(){}});
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'nota',de:'tablero',cual:'1',nota:'Cada obra'}]);
  assert.equal(v.ids.mLado.todos(k=>k.tag==='textarea')[0].value,'Cada obra');
  assert.equal(v.ids.mDice.textContent,'No se ha podido guardar.');
});
test('Se corrige qué columna es cuál y qué estados son «terminado»',async()=>{
  const v=abre();await v.M.trae();
  v.boton('mLado','Ajustar').onclick();
  const f=v.ids.mLado.todos(k=>k.tag==='form')[0],fecha=f.todos(k=>k.tag==='select')[1],marcas=f.todos(k=>k.tag==='input');
  assert.deepEqual(fecha.children.map(o=>o.textContent),['Ninguna columna','Entrega']);
  fecha.value='f';fecha.onchange();
  assert.deepEqual(marcas.map(i=>i.checked),[false,true]);
  marcas[0].checked=true;
  await f.onsubmit({preventDefault(){}});
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'lee',tablero:'1',papel:{estado:'e',fecha:'f',persona:''},hechos:['En curso','Listo']}]);
  assert.equal(v.ids.mLado.todos(k=>k.tag==='form').length,0);
});
test('Mientras aprende se ve por dónde va y se vuelve a preguntar; sin conectar, lleva a Conexiones',async()=>{
  const v=abre();
  v.c.d={...VISTA(),mapa:null,estado:null,va:{que:'aprender',paso:'Leyendo «Obras»',n:2,de:9}};
  await v.M.trae();
  assert.equal(v.ids.mVaDice.textContent,'Leyendo «Obras» · 2 de 9');
  assert.equal(v.relojes.length,1);
  assert.equal(v.ids.mTodo.hidden,true);
  v.c.d={conectado:false,va:null};await v.M.trae();
  v.ids.mEmpiezaVa.onclick();
  assert.deepEqual(v.hecho.at(-1),['conexion','monday']);
});
test('Personas y agentes: quién va cargado y qué han hecho ellos',async()=>{
  const v=abre();await v.M.trae();
  const ver=l=>v.ids.mLados.children.find(b=>b.dataset.lado===l).onclick();
  ver('personas');
  assert.ok(v.ids.mLado.textContent.includes('Ana Ruiz3 abiertas, 2 tarde'));
  ver('agentes');
  assert.ok(v.ids.mLado.textContent.includes('2 cambios en 7 días'));
  assert.ok(v.ids.mLado.textContent.includes('ni pararlos desde fuera'));
});
