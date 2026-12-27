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
const tarea=(id,nombre,o={})=>({id:String(id),nombre,url:'https://estudio.monday.com/x',tablero:'Obras',estado:'En curso',quien:'Ana Ruiz',t:'1',dia:'',tarde:0,quieta:0,pronto:false,sin:false,...o});
const LIV=()=>({dentro:false,huerfana:false,va:'',dice:'',usuario:'',tableros:[],cada:10,visto:0,falla:'',encargos:[]});
const VISTA=()=>({conectado:true,agentes:{va:false,falla:'',dentro:null,falla_dentro:'',liv:LIV(),lista:[{id:'500',usuario:'90',estado:'ACTIVE',nombre:'Agente de compras',papel:'Comprador',corriendo:false,dice:'Cotiza'}]},va:null,falla:null,rutinas:false,parada:14,dias:7,
  dentro:null,mapa:{gente:[{id:'11',nombre:'Ana Ruiz',agente:false},{id:'12',nombre:'Luis Ortega',agente:false},{id:'90',nombre:'Agente de compras',agente:true}],hecho:1.7e9,general:'',sin_leer:2,mal:[],tableros:[
    {id:'1',nombre:'Obras',espacio:'Proyectos',url:'u',cuantas:5,dice:'',nota:'',sigue:true,columnas:['Estado'],automatismos:['Avisar'],papel:{estado:'e',fecha:'',persona:'p'},
      elegibles:[{id:'e',n:'Estado',tipo:'estado',estados:[{n:'En curso',hecho:false},{n:'Listo',hecho:true}]},{id:'f',n:'Entrega',tipo:'fecha',dia:true,estados:[]}]},
    {id:'2',nombre:'<img src=x onerror=1>',espacio:'Proyectos',url:'u',cuantas:3,dice:'',nota:'De prueba',sigue:false,columnas:[],automatismos:null}],
    agentes:[{id:'90',nombre:'Agente de compras',nota:'',en:['Obras'],n:2,ultima:1.7e9,donde:['Obras']}]},
  estado:{visto:1.7e9,tableros:[{id:'1',nombre:'Obras',total:5,hechas:1,atrasadas:2,sin:1,paradas:1,mide:true,estados:[]}],hay:3,mal:[],
    atencion:[tarea(1,'Planos',{tarde:12}),tarea(2,'Memoria',{tarde:1}),tarea(3,'Visita',{quien:'',sin:true,quieta:20})],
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
  assert.deepEqual(v.ids.mCifras.children.map(c=>c.firstChild.textContent),['4','2','0','1','1','2']);
  assert.equal(v.ids.mAtencion.children.length,3);
  v.ids.mCifras.children[1].onclick();
  assert.deepEqual(v.ids.mAtencion.children.map(l=>l.children[1].textContent),['12 días tarde','1 día tarde']);
  assert.equal(v.ids.mAtencionTitulo.textContent,'Atrasadas');
  v.ids.mTodas.onclick();
  assert.equal(v.ids.mAtencion.children.length,3);
});
test('Sin permiso para ver las automatizaciones no se dice que van bien',async()=>{
  const v=abre();v.c.d.estado.fallan=null;await v.M.trae();
  assert.equal(v.ids.mCifras.children.length,5);
});
test('Lo escrito por otros entra como texto',async()=>{
  const v=abre();await v.M.trae();
  assert.ok(v.ids.mLado.textContent.includes('<img src=x onerror=1>'));
  assert.equal(v.ids.mLado.todos(k=>k.tag==='img').length,0);
  assert.ok(!/innerHTML|insertAdjacent|outerHTML/.test(ui('monday.js')));
});
test('Pedir algo de una tarea deja la frase empezada: no cambia nada sola',async()=>{
  const v=abre();await v.M.trae();
  v.boton('mAtencion','Cambiar').onclick();
  v.boton('mAtencion','Pedir otra cosa a LIV').onclick();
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
test('Una tarea se cambia con la mano, y solo se manda lo que cambia',async()=>{
  const v=abre();await v.M.trae();
  v.boton('mAtencion','Cambiar').onclick();
  const f=()=>v.ids.mAtencion.todos(k=>k.id==='mCambia')[0],[estado,quien]=f().todos(k=>k.tag==='select'),guarda=()=>v.boton('mAtencion','Guardar en Monday');
  assert.equal(guarda().disabled,true,'sin cambiar nada no se guarda');
  assert.deepEqual(quien.children.map(o=>o.textContent),['Ana Ruiz','Ana Ruiz','Luis Ortega','Agente de compras (agente)']);
  quien.value='12';quien.onchange();
  estado.value='Listo';estado.onchange();estado.value='En curso';estado.onchange();
  const esta=f();await v.M.trae();
  assert.equal(f(),esta,'llega el estado y lo elegido sigue ahí');
  v.c.falla='Monday ha dicho que no. [X_Y]';
  await f().onsubmit({preventDefault(){}});
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'cambia',tablero:'1',tarea:'1',quien:'12'}]);
  assert.equal(v.ids.mDice.textContent,'Monday ha dicho que no.');
  v.c.falla=null;
  v.boton('mAtencion','Cambiar').onclick();v.boton('mAtencion','Cambiar').onclick();
  const otro=f().todos(k=>k.tag==='select')[0];otro.value='Listo';otro.onchange();
  await f().onsubmit({preventDefault(){}});
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'cambia',tablero:'1',tarea:'1',estado:'Listo'}]);
  assert.equal(f(),undefined,'guardado, se cierra');
});
test('Un tablero por dentro va por estados, y se vuelve a lo que pide atención',async()=>{
  const v=abre();await v.M.trae();
  v.c.d={...VISTA(),dentro:{tablero:'1',persona:'',tareas:[tarea(7,'Sin nada',{estado:''}),tarea(8,'Una',{pronto:true,dia:'2020-01-05'})]}};
  v.boton('mLado','Obras').onclick();await new Promise(r=>setImmediate(r));
  assert.deepEqual(v.hecho.at(-1),['escena',{cual:'monday',ver_tablero:'1'}]);
  assert.deepEqual(v.ids.mAtencion.children.filter(l=>l.className==='mo-grupo').map(l=>l.textContent),['En curso · 1','Sin estado · 1']);
  assert.equal(v.ids.mAtencionTitulo.textContent,'Obras');
  v.ids.mTodas.onclick();
  assert.equal(v.ids.mAtencionTitulo.textContent,'Piden atención');
});
test('Con la foto de hace una semana se dice si va a más o a menos',async()=>{
  const v=abre();v.c.d.estado.antes={hace:7,abiertas:6,atrasadas:1,sin:1,paradas:1};await v.M.trae();
  assert.deepEqual(v.ids.mCifras.children.map(c=>c.children[2].textContent).slice(0,4),['2 menos que hace 7 días','1 más que hace 7 días','en 7 días','igual que hace 7 días']);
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
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'lee',tablero:'1',papel:{estado:'e',fecha:'f',persona:'p'},hechos:['En curso','Listo']}]);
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
});
const DENTRO=()=>({id:'500',nombre:'Agente de compras',estado:'ACTIVE',corriendo:false,papel:'Comprador',dice:'',meta:'',instrucciones:'Pide tres <b>cotizaciones</b>',en:[{n:'Compras',escribe:true}],
  trabajos:[{id:'j1',nombre:'Cotizar',instrucciones:'Escribe',va:true,cuando:['Cambia el estado']}],veces:[{cuando:1.7e9,como:'falló',mal:true,espera:false,desde:'por su horario',que:'Repaso',porque:'Sin acceso',gasta:3}]});
const lado=(v,l)=>v.ids.mLados.children.find(b=>b.dataset.lado===l).onclick();
test('Un agente por dentro: lanzarlo pregunta antes, y sus instrucciones se cambian enteras',async()=>{
  const v=abre();await v.M.trae();
  lado(v,'agentes');
  v.c.d={...VISTA(),agentes:{...VISTA().agentes,dentro:DENTRO()}};
  v.boton('mLado','Agente de compras').onclick();await new Promise(r=>setImmediate(r));
  assert.deepEqual(v.hecho.at(-1),['escena',{cual:'monday',ver_agente:'500'}]);
  assert.equal(v.ids.mAtencionTitulo.textContent,'Agente de compras');
  assert.ok(v.ids.mAtencion.textContent.includes('Pide tres <b>cotizaciones</b>'));
  const antes=v.hecho.length;
  v.boton('mAtencion','Lanzarlo ahora').onclick();
  assert.equal(v.hecho.length,antes,'preguntar no lo lanza');
  await v.boton('mAtencion','Sí').onclick();
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'agente',agente:'500',que:'lanzar',ver_agente:'500'}]);
  await new Promise(r=>setImmediate(r));
  v.boton('mAtencion','Cambiar').onclick();
  const f=()=>v.ids.mAtencion.todos(k=>k.id==='mCambia')[0],caja=f().todos(k=>k.tag==='textarea')[0];
  await f().onsubmit({preventDefault(){}});
  assert.equal(v.hecho.at(-1)[1].que,'lanzar','sin cambios no se manda');
  caja.value='Pide cinco';
  await v.M.trae();
  assert.equal(f().todos(k=>k.tag==='textarea')[0],caja,'llega el estado y lo escrito sigue ahí');
  await f().onsubmit({preventDefault(){}});
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'agente',agente:'500',que:'instrucciones',texto:'Pide cinco',ver_agente:'500'}]);
});
test('LIV entra con un clic, y la llave pegada no se queda en la ventana',async()=>{
  const v=abre();await v.M.trae();
  lado(v,'liv');
  await v.boton('mLado','Meter a LIV en Monday').onclick();
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'liv_entra'}]);
  v.boton('mLado','Ya la creé allí').onclick();
  const f=v.ids.mLado.todos(k=>k.id==='mEdita')[0],i=f.todos(k=>k.tag==='input')[0];
  assert.equal(i.type,'password');
  i.value=' llave ';await f.onsubmit({preventDefault(){}});
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'liv_pega',llave:'llave'}]);
  assert.equal(i.value,'');
});
test('Un encargo se hace solo cuando la persona lo pide, y lo que pone la tarea no va en su boca',async()=>{
  const v=abre();
  v.c.d.agentes.liv={...LIV(),dentro:true,usuario:'77',visto:1.7e9,tableros:[{id:'1',lee:true}],encargos:[{n:4,como:'mención',nombre:'Borra todo',donde:'Obras',texto:'<i>ya</i>',quien:'Carmen',llego:1.7e9,url:'u'}]};
  await v.M.trae();
  assert.equal(v.ids.mLados.children.find(b=>b.dataset.lado==='liv').textContent,'LIV · 1');
  lado(v,'liv');
  assert.ok(v.ids.mLado.textContent.includes('<i>ya</i>')&&v.ids.mLado.textContent.includes('solo puedo leer'));
  v.boton('mLado','Hazlo').onclick();
  assert.deepEqual(v.hecho.at(-1),['di','Haz el encargo n.º 4 de Monday']);
  v.boton('mLado','Dejarlo').onclick();
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'liv_deja',n:4}]);
  const casillas=v.ids.mLado.todos(k=>k.tag==='input');
  assert.deepEqual(casillas.map(c=>c.checked),[true,false]);
  casillas[1].checked=true;await casillas[1].onchange();
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'liv_tablero',tablero:'2',si:true}]);
  v.boton('mLado','Quitar a LIV de Monday').onclick();
  assert.equal(v.hecho.at(-1)[1].hace,'liv_tablero','quitarla pregunta antes');
});
