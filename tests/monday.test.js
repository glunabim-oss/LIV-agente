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
  contains(x){return x===this||this.todos(k=>k===x).length>0}
  get firstChild(){return this.children[0]}
  get textContent(){return this._t+this.children.map(k=>k.textContent).join('')}
  set textContent(v){this._t=String(v);this.children=[]}
  todos(f){return this.children.flatMap(k=>[...(f(k)?[k]:[]),...k.todos(f)])}
}
const tarea=(id,nombre,o={})=>({id:String(id),nombre,url:'https://estudio.monday.com/x',tablero:'Obras',estado:'En curso',quien:'Ana Ruiz',t:'1',dia:'',tarde:0,quieta:0,pronto:false,sin:false,...o});
const LIV=()=>({dentro:false,huerfana:false,va:'',dice:'',usuario:'',tableros:[],cada:10,visto:0,falla:'',encargos:[],remoto:{si:false,falla:'',cada:3,hilos:[]}});
const VISTA=()=>({conectado:true,agentes:{va:false,falla:'',dentro:null,falla_dentro:'',liv:LIV(),lista:[{id:'500',usuario:'90',estado:'ACTIVE',nombre:'Agente de compras',papel:'Comprador',corriendo:false,dice:'Cotiza'}]},va:null,falla:null,rutinas:false,parada:14,dias:7,
  dentro:null,mapa:{gente:[{id:'11',nombre:'Ana Ruiz',agente:false},{id:'12',nombre:'Luis Ortega',agente:false},{id:'90',nombre:'Agente de compras',agente:true}],hecho:1.7e9,general:'',sin_leer:2,mal:[],tableros:[
    {id:'1',nombre:'Obras',espacio:'Proyectos',url:'u',cuantas:5,dice:'',nota:'',sigue:true,columnas:['Estado'],automatismos:['Avisar'],papel:{estado:'e',fecha:'',persona:'p'},
      elegibles:[{id:'e',n:'Estado',tipo:'estado',estados:[{n:'En curso',hecho:false},{n:'Listo',hecho:true}]},{id:'f',n:'Entrega',tipo:'fecha',dia:true,estados:[]}]},
    {id:'2',nombre:'<img src=x onerror=1>',espacio:'Proyectos',url:'u',cuantas:3,dice:'',nota:'De prueba',sigue:false,columnas:[],automatismos:null}],
    agentes:[{id:'90',nombre:'Agente de compras',nota:'',en:['Obras'],n:2,ultima:1.7e9,donde:['Obras']}]},
  estado:{visto:1.7e9,tableros:[{id:'1',nombre:'Obras',total:5,hechas:1,atrasadas:2,sin:1,paradas:1,mide:true,estados:[]}],hay:3,mal:[],
    atencion:[tarea(1,'Planos',{tarde:12}),tarea(2,'Memoria',{tarde:1}),tarea(3,'Visita',{quien:'',sin:true,quieta:20})],
    carga:[{n:'Ana Ruiz',c:3,tarde:2},{n:'Luis Ortega',c:1,tarde:0}],fallan:{n:2,porque:[{d:'Falta la columna',c:2}]}}});
function abre(vista='resumen'){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()])),hecho=[],relojes=[];
  for(const [,l] of html.matchAll(/data-lado="([^"]+)"/g)){const b=new El('button');b.dataset.lado=l;ids.mLados.append(b)}
  for(const l of ['areas','resumen','tablero','sistema','cambios']){const b=new El('button');b.dataset.vista=l;ids.mVistas.append(b)}
  const c={d:VISTA(),falla:null};
  const oye={},doc={body:new El('body'),addEventListener:(q,f)=>{oye[q]=f},createElementNS:(ns,t)=>new El(t),getElementById:id=>ids[id]||Object.values(ids).flatMap(e=>e.todos(k=>k.id===id))[0]||null,createElement:t=>new El(t)};
  const manos={cual:()=>'monday',di:f=>hecho.push(['di',f]),agenda:()=>hecho.push(['agenda']),escribe:t=>hecho.push(['escribe',t]),conexion:q=>hecho.push(['conexion',q]),
    escena:async x=>{hecho.push(['escena',plano(x)]);return c.d},monday:async x=>{hecho.push(['monday',plano(x)]);if(c.falla)throw new Error(c.falla);return c.d},
    tabla:async x=>{hecho.push(['tabla',plano(x)]);if(c.falla)throw new Error(c.falla);return x.ficha||'escribe' in x?c.ficha:x.tarea?{fila:c.fila}:x.sigue?c.mas:c.tabla},archivo:async(x,a)=>{hecho.push(['archivo',plano(x),a.name]);return {fila:c.fila}}};
  const [M,T]=vm.runInNewContext(ui('elige.js')+'\n'+ui('tablon.js')+'\n'+ui('sistema.js')+'\n'+ui('cambios.js')+'\n'+ui('monday.js')+'\n;[LivMonday,LivTablon._]',{document:doc,console,setTimeout:(f,ms)=>relojes.push([f,ms]),clearTimeout(){},window:{addEventListener(){},screen:{availWidth:2000,availHeight:1000,availLeft:0,availTop:0},open:(...x)=>hecho.push(['abre',...x])}});
  M.arranca(manos);
  M._.v.vista=vista;
  return {body:doc.body,doc,oye,M,T,ids,hecho,relojes,c,manos,boton:(d,t)=>ids[d].todos(k=>k.tag==='button'&&k.textContent===t)[0]};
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
const TABLA=()=>({id:'1',nombre:'Obras',url:'https://estudio.monday.com/boards/1',sigue:'',busca:'',de_mas:0,
  columnas:[{id:'pago',n:'Pago',tipo:'status',estados:['Pendiente','Pagado']},{id:'dia',n:'Entrega',tipo:'date'},{id:'comp',n:'Comprobantes',tipo:'file'},{id:'rel',n:'Cliente',tipo:'board_relation'}],
  grupos:[{id:'g1',n:'Este mes',color:'#579bfc'},{id:'g2',n:'Próximos',color:''}],
  filas:[{id:'71',nombre:'Hospital <b>',url:'https://estudio.monday.com/boards/1/pulses/71',grupo:'g1',celdas:{pago:{t:'Pendiente',color:'#fdab3d'},dia:{t:'2027-01-15'},comp:{t:'',archivos:['a.pdf']},rel:{t:'Salud Sur'}}},
         {id:'72',nombre:'Nave',url:'javascript:alert(1)',grupo:'g1',celdas:{pago:{t:'Pagado',color:'#00c875'}}}]});
const opciones=c=>c.todos(k=>/\bmt-opcion\b/.test(k.className));
const quieto=()=>new Promise(r=>setImmediate(r));
async function enTablero(cambia){
  const v=abre();v.c.tabla=TABLA();if(cambia)cambia(v);await v.M.trae();
  v.boton('mLado','Obras').onclick();await quieto();
  v.b=t=>v.ids.mtTabla.todos(k=>k.tag==='button'&&k.textContent===t);
  return v;
}
test('Un tablero se ve entero, con sus grupos y sus colores, y lo de otros es solo texto',async()=>{
  const v=await enTablero();
  assert.deepEqual(v.hecho.at(-1),['tabla',{tablero:'1',busca:''}]);
  assert.deepEqual([v.ids.mTodo.hidden,v.ids.mEntero.hidden],[true,false]);
  assert.deepEqual(v.ids.mtTabla.todos(k=>k.tag==='tbody').map(t=>t.children[0].textContent),['▾ Este mes2','▾ Próximos0']);
  assert.equal(v.b('Pendiente')[0].style.backgroundColor,'#fdab3d');
  assert.equal(v.b('15/01/2027').length,1);
  assert.ok(v.ids.mtTabla.textContent.includes('Hospital <b>'));
  v.T.v.d.columnas.push({id:'m',n:'Monto',tipo:'numbers'});for(const [i,t] of ['-4500000.5','UF 12'].entries())v.T.v.d.filas[i].celdas.m={t};v.T.pinta();
  assert.deepEqual([v.b('-4.500.000,5').length,v.b('UF 12').length],[1,1]);
  assert.equal(v.b('Salud Sur').length,0,'una relación no se cambia desde aquí');
  assert.ok(!/innerHTML|insertAdjacent|outerHTML/.test(ui('tablon.js')));
  v.b('▾ Este mes')[0].onclick();
  assert.ok(!v.ids.mtTabla.textContent.includes('Nave'));
  v.ids.mVistas.children[1].onclick();
  assert.deepEqual([v.ids.mTodo.hidden,v.ids.mEntero.hidden],[false,true]);
});
test('Pulsar un estado lo cambia en Monday, y se pinta como queda allí',async()=>{
  const v=await enTablero(v=>{v.c.fila={...TABLA().filas[0],celdas:{pago:{t:'Pagado',color:'#00c875'}}}});
  v.b('Pendiente')[0].onclick();
  assert.deepEqual(opciones(v.ids.mtTabla).map(o=>o.textContent),['Pendiente✓','Pagado']);
  opciones(v.ids.mtTabla)[1].onclick();await quieto();
  assert.deepEqual(v.hecho.at(-1),['tabla',{tablero:'1',tarea:'71',nombre:'Hospital <b>',columna:'pago',valor:'Pagado'}]);
  assert.equal(v.b('Pagado').length,2);
  assert.equal(opciones(v.ids.mtTabla).length,0,'elegido, se cierra');
});
test('En la lista cada estado lleva su color aunque nadie lo tenga puesto, y solo uno va señalado',async()=>{
  const v=await enTablero(v=>{Object.assign(v.c.tabla.columnas[0],{estados:['Pre-Cierre','Pendiente','Pagado'],tonos:{'Pre-Cierre':'#ffcb00',Pagado:'#00c875'}})});
  v.b('Pendiente')[0].onclick();
  const o=opciones(v.ids.mtTabla),lista=v.ids.mtTabla.todos(k=>k.className==='mt-menu')[0];
  assert.deepEqual(o.map(x=>x.style.backgroundColor),['#ffcb00','#fdab3d','#00c875']);
  assert.deepEqual(o.map(x=>x.attrs['aria-selected']),['false','true','false']);
  v.relojes.length=0;
  o[2].onpointerenter();assert.ok(o[2].foco,'pasar el ratón la señala');
  const tecla=k=>{const e={key:k,preventDefault(){},stopPropagation(){}};lista.onkeydown(e)};
  v.doc.activeElement=o[2];o[0].foco=false;tecla('ArrowDown');assert.ok(o[0].foco,'y las flechas dan la vuelta');
  v.doc.activeElement=o[0];o[1].foco=o[2].foco=false;tecla('p');assert.ok(o[1].foco,'una letra lleva a la siguiente que empieza así');
  const antes=v.hecho.length;tecla('Escape');
  assert.deepEqual([opciones(v.ids.mtTabla).length,v.hecho.length],[0,antes],'salir no cambia nada');
});
test('Pulsar la que ya está, o fuera de la lista, la cierra sin tocar Monday',async()=>{
  const v=await enTablero(),antes=v.hecho.length;
  v.b('Pendiente')[0].onclick();opciones(v.ids.mtTabla)[0].onclick();await quieto();
  assert.equal(opciones(v.ids.mtTabla).length,0);
  v.b('Pendiente')[0].onclick();v.relojes.length=0;
  v.oye.click({target:opciones(v.ids.mtTabla)[1]});assert.equal(v.relojes.length,0,'dentro no cuenta');
  v.oye.click({target:v.ids.mtBusca});v.relojes[0][0]();
  assert.deepEqual([opciones(v.ids.mtTabla).length,v.hecho.length],[0,antes]);
  v.b('Pendiente')[0].onclick();v.relojes.length=0;
  v.oye.click({target:v.ids.mtTabla});v.b('Pagado').at(-1).onclick();v.relojes[0][0]();
  assert.equal(opciones(v.ids.mtTabla).length,2,'si se ha pulsado otra celda, queda abierta la suya');
});
test('Una persona se elige igual, y la que hay sale marcada',async()=>{
  const v=await enTablero(v=>{v.c.tabla.columnas.push({id:'q',n:'Responsable',tipo:'people'});v.c.tabla.filas[0].celdas.q={t:'Luis Ortega'};v.c.fila=TABLA().filas[0]});
  v.b('Luis Ortega')[0].onclick();
  assert.deepEqual(opciones(v.ids.mtTabla).map(o=>o.textContent),['Ana Ruiz','Luis Ortega✓','Agente de compras (agente)']);
  opciones(v.ids.mtTabla)[0].onclick();await quieto();
  assert.equal(v.hecho.at(-1)[1].valor,'11');
});
test('Si Monday no quiere, se dice y la celda sigue como estaba',async()=>{
  const v=await enTablero();
  v.b('Pendiente')[0].onclick();v.c.falla='No se puede. [MONDAY_API]';
  opciones(v.ids.mtTabla)[1].onclick();await quieto();
  assert.equal(v.ids.mtDice.textContent,'No se puede.');
  assert.equal(v.b('Pendiente').length,1);
});
test('Subir un archivo a su celda, traer más tareas y abrir Monday al lado',async()=>{
  const v=await enTablero(v=>{v.c.tabla.sigue='c1';v.c.mas={filas:[{id:'73',nombre:'Torre',url:'',grupo:'g2',celdas:{}}],sigue:''};v.c.fila=TABLA().filas[0]});
  const e=v.ids.mtTabla.todos(k=>k.tag==='input'&&k.type==='file')[0];
  e.files=[{name:'pago.png'}];e.onchange();await quieto();
  assert.deepEqual(v.hecho.at(-1),['archivo',{tablero:'1',tarea:'71',columna:'comp'},'pago.png']);
  v.b('Traer más tareas')[0].onclick();await quieto();
  assert.ok(v.ids.mtTabla.textContent.includes('Torre'));
  assert.equal(v.b('Traer más tareas').length,0);
  v.ids.mtFuera.onclick();
  assert.deepEqual(v.hecho.at(-1).slice(0,2),['abre','https://estudio.monday.com/boards/1']);
  assert.match(v.hecho.at(-1)[3],/noopener.*left=800/);
  // La de una tarea se abre desde su ficha, y solo si es de Monday.
  for(const [url,sale] of [['https://estudio.monday.com/boards/1/pulses/71',true],['javascript:alert(1)',false]]){
    v.c.ficha={fila:{...TABLA().filas[0],url},subtareas:[],escrito:[]};v.b('Hospital <b>')[0].onclick();await quieto();
    const antes=v.hecho.length;v.ids.mtFicha.todos(k=>k.tag==='button'&&k.textContent==='Abrir en Monday')[0].onclick();
    assert.equal(v.hecho.length>antes,sale,url);
  }
});
const FICHA=()=>({fila:TABLA().filas[0],subtareas:[{nombre:'Planta <i>',url:'',estado:{t:'Listo',color:'#00c875'},quien:'Luis Ortega',dia:'2027-01-10'}],
  escrito:[{quien:'Luis Ortega',cuando:'2026-12-27T10:00:00Z',dice:'<img src=x> Revisado',archivos:['plano.pdf'],respuestas:[{quien:'',cuando:'x',dice:'Gracias',archivos:[],respuestas:[]}]}]});
test('Pulsar una tarea la abre entera al lado: sus celdas se cambian, y lo de otros es solo texto',async()=>{
  const v=await enTablero(v=>{v.c.ficha=FICHA();v.c.fila={...TABLA().filas[0],celdas:{pago:{t:'Pagado',color:'#00c875'}}}}),f=v.ids.mtFicha;
  assert.equal(f.hidden,true);
  v.b('Hospital <b>')[0].onclick();
  assert.equal(f.hidden,false,'se abre ya, antes de que llegue');
  await quieto();
  assert.deepEqual(v.hecho.at(-1),['tabla',{tablero:'1',ficha:'71'}]);
  for(const t of ['Este mes','Planta <i>','Luis Ortega · 10/01/2027','<img src=x> Revisado','plano.pdf','Gracias','Alguien'])assert.ok(f.textContent.includes(t),t);
  const b=t=>f.todos(k=>k.tag==='button'&&k.textContent===t)[0];
  b('Pendiente').onclick();
  assert.deepEqual([f,v.ids.mtTabla].map(c=>opciones(c).length>0?1:0),[1,0],'se edita donde se ha pulsado, no en los dos sitios');
  opciones(f)[1].onclick();await quieto();
  assert.deepEqual(v.hecho.at(-1),['tabla',{tablero:'1',tarea:'71',nombre:'Hospital <b>',columna:'pago',valor:'Pagado'}]);
  assert.ok(b('Pagado'));assert.equal(v.b('Pagado').length,2,'y en el tablero también');
  b('×').onclick();
  assert.deepEqual([f.hidden,f.children.length],[true,0]);
});
test('Escribir una actualización: solo al publicar, y si falla no se pierde lo escrito',async()=>{
  const v=await enTablero(v=>{v.c.ficha=FICHA()}),f=v.ids.mtFicha;
  v.M.mira('1','71',true);await quieto();
  const campo=()=>f.todos(k=>k.tag==='textarea')[0],forma=()=>f.todos(k=>k.tag==='form')[0],antes=v.hecho.length;
  await forma().onsubmit({preventDefault(){}});
  assert.equal(v.hecho.length,antes,'vacía no sale');
  campo().value='Enviado al cliente';campo().oninput();v.T.pinta();
  assert.equal(campo().value,'Enviado al cliente','repintar no se lo lleva');
  v.c.falla='No hay internet. [MONDAY_RED]';
  await forma().onsubmit({preventDefault(){}});
  assert.equal(campo().value,'Enviado al cliente');assert.ok(f.textContent.includes('No hay internet.'));
  v.c.falla=null;await forma().onsubmit({preventDefault(){}});
  assert.deepEqual(v.hecho.at(-1),['tabla',{tablero:'1',tarea:'71',nombre:'Hospital <b>',escribe:'Enviado al cliente'}]);
  assert.equal(campo().value,'');
});
test('Lo que LIV acaba de cambiar se vuelve a pedir y se señala',async()=>{
  const v=abre();v.c.tabla=TABLA();await v.M.trae();
  v.M.mira('1','72');await quieto();
  assert.deepEqual(v.hecho.at(-1),['tabla',{tablero:'1',busca:''}]);
  assert.ok(v.ids.mtTabla.todos(k=>k.className==='mt-esta')[0].textContent.includes('Nave'));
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
  const casillas=v.ids.mLado.todos(k=>k.tag==='input').slice(1);      // la primera es la de atenderme desde Monday
  assert.deepEqual(casillas.map(c=>c.checked),[true,false]);
  casillas[1].checked=true;await casillas[1].onchange();
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'liv_tablero',tablero:'2',si:true}]);
  v.boton('mLado','Quitar a LIV de Monday').onclick();
  assert.equal(v.hecho.at(-1)[1].hace,'liv_tablero','quitarla pregunta antes');
});
test('Atenderla desde Monday viene apagado, se enciende con un clic y enseña cómo va cada cosa',async()=>{
  const v=abre(),l={...LIV(),dentro:true,usuario:'77',tableros:[{id:'1',lee:false}]};
  v.c.d.agentes.liv=l;await v.M.trae();lado(v,'liv');
  const i=v.ids.mLado.todos(k=>k.tag==='input')[0];
  assert.equal(i.checked,false);
  i.checked=true;await i.onchange();
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'liv_remoto',si:true}]);
  v.c.d={...v.c.d,agentes:{...v.c.d.agentes,liv:{...l,remoto:{si:true,falla:'',cada:3,hilos:[
    {padre:'9',estado:'espera',nombre:'<b>Hospital</b>',donde:'Obras',dicho:'Voy a dejarlo así:',toca:1.7e9},{padre:'8',estado:'hecho',nombre:'Nave',donde:'Obras',dicho:'Hecho:',toca:1.7e9}]}}}};
  await v.M.trae();
  assert.ok(v.ids.mLado.textContent.includes('<b>Hospital</b>')&&v.ids.mLado.textContent.includes('espera tu «hazlo» en Monday'));
  const dejar=v.ids.mLado.todos(k=>k.tag==='button'&&k.textContent==='Dejarlo');
  assert.equal(dejar.length,1,'lo hecho ya no se deja');
  dejar[0].onclick();
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'liv_remoto_deja',padre:'9'}]);
});

// Un tablero de `n` columnas de texto con algo escrito, más las que se digan.
const ancho=(cols,filas=[{nombre:'Hospital de Talca',celdas:{}}])=>(px,todas)=>{const v=abre();return plano(v.T.reparte(cols,filas,px,todas))};
const suma=r=>r.px.reduce((a,b)=>a+b,0);
test('Las columnas llenan justo el ancho que hay, sin tener que moverse de lado',()=>{
  const r=ancho([{id:'e',n:'Estado',tipo:'status'},{id:'m',n:'Monto',tipo:'numbers'},{id:'f',n:'Entrega',tipo:'date'}]);
  for(const px of [520,700,1303,1771]){const x=r(px);assert.equal(suma(x),px);assert.equal(x.faltan,0)}
});
test('Si no caben se guardan primero las vacías y luego las que menos dicen, y se pueden pedir todas',()=>{
  const cols=[...Array(12)].map((_,i)=>({id:'t'+i,n:'Texto'+i,tipo:'text'})).concat({id:'e',n:'Estado',tipo:'status'},{id:'p',n:'Pago',tipo:'status'});
  const r=ancho(cols,[{nombre:'Torre',celdas:{t3:{t:'algo'},e:{t:'En curso'}}}]), x=r(560), que=x.columnas.map(c=>c.id);
  assert.ok(que.includes('t3')&&que.includes('e'),que.join());
  assert.equal(x.faltan,cols.length-que.length);assert.equal(suma(x),560);
  const t=r(560,true);assert.equal(t.columnas.length,14);assert.ok(suma(t)>560);assert.equal(t.cabe,false);
});
test('Un importe nunca se parte: su columna mide lo que mide él',()=>{
  const cols=[...Array(8)].map((_,i)=>({id:'m'+i,n:'Monto',tipo:'numbers'}));
  const r=ancho(cols,[{nombre:'Torre',celdas:Object.fromEntries(cols.map(c=>[c.id,{t:'112500000'}]))}])(700);
  assert.ok(r.px.slice(1).every(n=>n>=11*7.4+14-1),r.px.join());
});
test('El botón dice cuántas columnas faltan y las enseña',async()=>{
  const v=await enTablero(v=>{v.ids.mtTabla.clientWidth=420});
  const b=v.ids.mtColumnas, cabezas=()=>v.ids.mtTabla.todos(k=>k.tag==='thead')[0].children[0].children.length, antes=cabezas();
  assert.equal(b.hidden,false);assert.match(b.textContent,/^Ver .* más$/);
  b.onclick();assert.ok(cabezas()>antes);assert.equal(b.textContent,'Ajustar a la pantalla');
  b.onclick();assert.equal(cabezas(),antes);
});

test('Tu guía se da en «Lo que sé», y ahí se compara, se cambia o se quita',async()=>{
  const v=abre(), saber=()=>v.ids.mLados.children.find(b=>b.dataset.lado==='saber').onclick();
  v.manos.guia=async a=>{v.hecho.push(['guia',a.name]);v.c.d={...v.c.d,guia:{nombre:'<b>guía</b>.pdf',puesta:1.7e9,partes:17}};return v.c.d};
  await v.M.trae();saber();
  assert.ok(v.boton('mLado','Darle mi guía'));assert.equal(v.boton('mLado','Quitarla'),undefined);
  const e=v.ids.mLado.todos(k=>k.tag==='input'&&k.type==='file')[0];
  e.files=[{name:'guía.pdf'}];e.onchange();await quieto();
  assert.deepEqual(v.hecho.at(-1),['guia','guía.pdf']);
  assert.ok(v.ids.mLado.textContent.includes('«<b>guía</b>.pdf», 17 apartados'));
  v.boton('mLado','Compararla con mis tableros').onclick();assert.equal(v.hecho.at(-1)[0],'di');
  v.boton('mLado','Quitarla').onclick();await quieto();assert.equal(v.hecho.at(-1)[1].hace,'guia_fuera');
});

/* ---------- el diagnostico ---------- */
const SISTEMA=()=>({hecho:1.8e9,guia:'g.md',sin_ver:0,cosas:[{n:'mal',donde:'Clientes',d:'No está la columna «Email».'},{n:'ojo',donde:'Ventas',d:'De 2 en «Ganado», 1 no aparece en «Cobros».',q:['<img src=x>']}],
  apartados:[{t:'Clientes',area:'Comercial',es:'',tableros:['1'],efectos:[]},{t:'Ventas',area:'Comercial',es:'',tableros:['2'],efectos:[{t:'Con «Ganado», crea lo suyo en «Cobros»',v:'1 de 2 están',bien:false}]},
    {t:'Cobros',area:'Finanzas',es:'',tableros:[],efectos:[]},{t:'Panel',area:'',es:'panel',tableros:[],efectos:[]}],
  tableros:[{id:'1',n:'CLIENTES',filas:3,autos:[],da:[],recibe:[{id:'2',n:'Ventas',por:'Cliente'}],espejos:[],formulas:[],sub:[],cuentas:null},
    {id:'2',n:'Ventas',filas:9,autos:null,da:[{n:'Cliente',a:[{id:'1',n:'CLIENTES'}]}],recibe:[],espejos:[{n:'Email',de:[{id:'1',n:'CLIENTES',c:['Correo']}]}],formulas:[{n:'Total',dice:'«Neto» * 1.19'}],sub:[],cuentas:{codigos:9,codigos_varias:0}},
    {id:'3',n:'Suelto',filas:1,autos:[],da:[],recibe:[],espejos:[],formulas:[],sub:[],cuentas:null}]});
const pausa=()=>new Promise(r=>setImmediate(r));
async function diagnostico(hecho=true){
  const v=abre(),de=v.manos.monday;
  v.manos.monday=async x=>x.hace==='sistema'?(v.hecho.push(['monday',plano(x)]),hecho?SISTEMA():{hecho:0}):x.hace==='informe'?{ruta:'C:\\Descargas\\d.md'}:de(x);
  v.c.d.sistema=hecho?{hecho:1.8e9,mal:1,ojo:1}:null;
  await v.M.trae();
  v.ids.mVistas.children.find(b=>b.dataset.vista==='sistema').onclick();
  await pausa();
  return v;
}
test('El diagnóstico: sin hacer, explica qué es; y hacerlo es un clic',async()=>{
  const v=await diagnostico(false);
  assert.equal(v.ids.mSistema.hidden,false);
  assert.equal(v.ids.diEmpieza.hidden,false);assert.equal(v.ids.diHecho.hidden,true);
  await v.ids.diVa.onclick();
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'diagnosticar'}]);
});
test('El diagnóstico: las áreas, lo que no cuadra y a quién toca cada tablero',async()=>{
  const v=await diagnostico();
  assert.deepEqual(v.ids.diCifras.children.map(c=>c.firstChild.textContent),['2 de 3','1','1','0 de 1']);
  assert.deepEqual(v.ids.diMapa.children.map(g=>g.firstChild.textContent),['Comercial','Finanzas','Tu guía no habla de ellos']);
  assert.equal(v.ids.diLado.todos(k=>k.tag==='li').length,2);
  assert.equal(v.ids.diLado.todos(k=>k.tag==='img').length,0,'los nombres entran como texto');
  const p=n=>v.ids.diMapa.todos(k=>k.tag==='button'&&k.firstChild.textContent===n)[0];
  assert.match(p('Cobros').textContent,/no lo encuentro/);
  p('Ventas').onclick();
  assert.equal(v.ids.diTitulo.textContent,'Ventas');
  for(const t of ['por la columna «Cliente»','CLIENTES: Correo','«Neto» * 1.19','1 de 2 están','Monday no deja verlas','cada uno con una sola fila'])assert.ok(v.ids.diLado.textContent.includes(t),t);
  assert.match(p('Clientes').className,/di-unido/);
  assert.doesNotMatch(p('Suelto').className,/di-unido/);
  v.ids.diTodo.onclick();
  assert.equal(v.ids.diTitulo.textContent,'Lo que no cuadra');
});
test('El diagnóstico no se vuelve a pedir con cada estado, y el resultado se guarda',async()=>{
  const v=await diagnostico(),veces=()=>v.hecho.filter(h=>h[1]&&h[1].hace==='sistema').length;
  await v.M.trae();await v.M.trae();
  assert.equal(veces(),1);
  v.c.d.sistema={hecho:1.9e9,mal:0,ojo:0};await v.M.trae();await pausa();
  assert.equal(veces(),2);
  await v.ids.diGuarda.onclick();
  assert.equal(v.ids.diDice.textContent,'Guardado en C:\\Descargas\\d.md');
});

// ───── Por áreas ─────
const fila=(id,n,o={})=>({n,es:'',tableros:[{id,n,cuantas:4,tarde:0,...o}]});
const AREAS=()=>({espacio:'Empresa',areas:[
  {n:'Comercial',filas:[fila('1','Cartera'),{n:'Panel comercial',es:'panel',tableros:[]}]},
  {n:'Operaciones',filas:[{n:'En desarrollo',es:'carpeta',tableros:[{id:'5',n:'Torre Norte',cuantas:3,tarde:2},{id:'6',n:'<b>Nave</b>',cuantas:1,tarde:0}]}]}],
  mio:{yo:'Ana Ruiz',total:1,tareas:[{id:'71',t:'5',nombre:'Memoria',tablero:'Torre Norte',estado:'',dia:'2026-01-02',tarde:4}]}});
test('Por áreas: cada tablero en la suya, y un clic lo abre sin gastar',async()=>{
  const v=abre('areas');v.c.d.areas=AREAS();await v.M.trae();
  assert.equal(v.ids.mAreas.hidden,false);
  assert.deepEqual(v.ids.arLista.todos(k=>k.tag==='h3').map(s=>s.textContent),['Comercial','Operaciones']);
  const boton=t=>v.ids.arLista.todos(k=>k.className.startsWith('ar-fila')&&k.firstChild.textContent===t)[0];
  assert.equal(boton('Torre Norte'),undefined,'una carpeta empieza cerrada');
  assert.match(boton('En desarrollo').textContent,/2 atrasadas/);
  boton('En desarrollo').onclick();
  assert.ok(boton('<b>Nave</b>'),'su nombre, como texto');
  boton('Panel comercial').onclick();await 0;
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'abre_monday'}]);
  boton('Torre Norte').onclick();
  assert.equal(v.M._.v.vista,'tablero');
  assert.equal(v.hecho.filter(h=>h[0]==='di').length,0);
});
test('De un tablero se vuelve a donde se estaba: a Áreas, y al tablero anterior',async()=>{
  const v=abre('areas'),b=v.ids.mtAtras;v.c.d.areas=AREAS();v.c.tabla=TABLA();await v.M.trae();
  const boton=t=>v.ids.arLista.todos(k=>k.className.startsWith('ar-fila')&&k.firstChild.textContent===t)[0];
  v.ids.arLista.scrollTop=120;
  boton('Cartera').onclick();await quieto();
  assert.deepEqual([b.hidden,b.textContent],[false,'Volver a Áreas']);
  v.ids.mtElige.onclick();v.ids.mtLista.todos(k=>k.className==='el-uno'&&k.textContent.startsWith('<img'))[0].onclick();await quieto();
  assert.equal(v.ids.mtTableros.hidden,true,'al elegir se cierra');
  assert.equal(b.textContent,'Volver a «Obras»');
  v.M.mira('2','8');await quieto();
  assert.equal(b.textContent,'Volver a «Obras»','señalar otra tarea del mismo no es ir a otro sitio');
  b.onclick();await quieto();
  assert.deepEqual([v.T.v.id,b.textContent],['1','Volver a Áreas']);
  v.ids.arLista.scrollTop=0;b.onclick();
  assert.deepEqual([v.M._.v.vista,v.ids.arLista.scrollTop,v.M._.v.viene.length],['areas',120,0]);
  v.ids.mVistas.children[2].onclick();assert.equal(b.textContent,'Volver a Áreas');
  v.ids.mVistas.children[1].onclick();assert.equal(b.hidden,true,'cambiar de pestaña empieza de nuevo');
});
test('Buscar entre las áreas abre las carpetas y mira también lo que llevas',async()=>{
  const v=abre('areas');v.c.d.areas=AREAS();await v.M.trae();
  v.ids.arBusca.value='TORRE';v.ids.arBusca.oninput();
  assert.deepEqual(v.ids.arLista.todos(k=>k.tag==='button').map(b=>b.firstChild.textContent),['En desarrollo','Torre Norte']);
  assert.match(v.ids.arMio.textContent,/Memoria.*4 días tarde/);
  v.ids.arBusca.value='zzz';v.ids.arBusca.oninput();
  assert.match(v.ids.arLista.textContent,/Ningún tablero/);
});
test('Los tableros piden todo el ancho; las áreas llevan la columna de LIV',async()=>{
  const v=abre('areas'), body=()=>v.body.dataset.ancho;v.c.d.areas=AREAS();await v.M.trae();
  assert.equal(body(),undefined);
  v.ids.mVistas.children[1].onclick();assert.equal(body(),'si');
  v.ids.mVistas.children[0].onclick();assert.equal(body(),undefined);
});

// ───── Elegir tablero, y cuáles se ven ─────
const VARIOS=()=>[
  {id:'1',nombre:'2. Leads',area:'Comercial',de:'',cuantas:5,sigue:true,oculto:false,papel:{},elegibles:[],columnas:[]},
  {id:'2',nombre:'1. Cartera',area:'Comercial',de:'',cuantas:0,sigue:false,oculto:false,papel:{},elegibles:[],columnas:[]},
  {id:'3',nombre:'W1. De leads a CRM',area:'Comercial',de:'',cuantas:0,sigue:false,oculto:true,papel:{},elegibles:[],columnas:[]},
  {id:'4',nombre:'Torre Norte',area:'Operaciones',de:'En desarrollo',cuantas:3,sigue:false,oculto:false,papel:{},elegibles:[],columnas:[]},
  {id:'5',nombre:'Suelto',area:'Otros tableros',de:'',cuantas:0,sigue:false,oculto:false,papel:{},elegibles:[],columnas:[]}];
test('Elegir tablero: por áreas y en su orden, sin los ocultos, y el buscador deja los que tocan',async()=>{
  const v=abre('tablero');v.c.d.mapa.tableros=VARIOS();v.c.tabla=TABLA();await v.M.trae();await quieto();
  const filas=()=>v.ids.mtLista.todos(k=>k.className==='el-uno').map(k=>k.children.find(x=>x.tag==='b').textContent);
  v.ids.mtElige.onclick();
  assert.equal(v.ids.mtTableros.hidden,false);
  assert.deepEqual(v.ids.mtLista.todos(k=>k.tag==='h4').map(k=>k.textContent),['Comercial','Operaciones','Otros tableros']);
  assert.deepEqual(filas(),['1. Cartera','2. Leads','Torre Norte','Suelto']);
  assert.match(v.ids.mtListaPie.textContent,/Hay 1 oculto/);
  v.ids.mtListaBusca.value='desarrollo';v.ids.mtListaBusca.oninput();
  assert.deepEqual(filas(),['Torre Norte'],'también por su carpeta');
  v.ids.mtElige.onclick();assert.equal(v.ids.mtTableros.hidden,true,'el mismo botón la cierra');
});
test('Ocultar un tablero: se elige en una lista con todos, y si falla la casilla vuelve a como estaba',async()=>{
  const v=abre('tablero');v.c.d.mapa.tableros=VARIOS();v.c.tabla=TABLA();await v.M.trae();await quieto();
  v.ids.mtElige.onclick();
  v.ids.mtListaPie.todos(k=>k.textContent==='Elegir cuáles se ven')[0].onclick();
  const casilla=n=>v.ids.mtLista.todos(k=>k.className==='el-uno'&&k.textContent===n)[0].children[0];
  assert.deepEqual([casilla('W1. De leads a CRM').checked,casilla('Suelto').checked],[false,true]);
  let c=casilla('Suelto');c.checked=false;await c.onchange();
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'oculta',tablero:'5',si:true}]);
  c=casilla('2. Leads');c.checked=false;v.c.falla='No llego. [MONDAY_RED]';await c.onchange();
  assert.equal(c.checked,true);
  assert.match(v.ids.mtListaPie.textContent,/^No llego\./);
});
test('En Áreas se dice cuántos hay ocultos y se puede elegir ahí mismo',async()=>{
  const v=abre('areas');v.c.d.areas={...AREAS(),ocultos:2};v.c.d.mapa.tableros=VARIOS();await v.M.trae();
  const pie=v.ids.arLista.children.at(-1);
  assert.match(pie.textContent,/Hay 2 tableros ocultos\. Elegir cuáles se ven/);
  pie.children[0].onclick();
  assert.equal(v.ids.mtListaTitulo.textContent,'Qué tableros se ven');
});
const CAMBIOS=(o={})=>({cambios:[{id:'a',que:'Cambiar una tarea',tarea:'<img src=x>',tablero:'Obras',cuando:'hoy',puntos:['Pago: Facturado → Pagado'],dice:'Hecho y comprobado.',color:'bien',mano:false},
  {id:'b',que:'Escribir un comentario',tarea:'Planos',tablero:'Obras',cuando:'hoy',puntos:[],dice:'No sé cómo quedó.',color:'ojo',mano:true}],ensayo:{va:'',cuando:0,pasos:[],falla:'',url:'',nombre:'LIV · Prueba',...o}});
const enCambios=async(d,mas={})=>{
  const v=abre();await v.M.trae();
  v.c.d=d;v.ids.mVistas.children.find(b=>b.dataset.vista==='cambios').onclick();
  await new Promise(r=>setImmediate(r));
  return v;
};
test('En «Cambios» se ve qué cambió LIV, dónde y cómo quedó, y lo de otros entra como texto',async()=>{
  const v=await enCambios(CAMBIOS());
  assert.deepEqual([v.ids.mCambios.hidden,v.ids.mTodo.hidden],[false,true]);
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'cambios'}]);
  const [uno,dos]=v.ids.cbLista.children;
  assert.match(uno.textContent,/^<img src=x>Hecho y comprobado\.Cambiar una tarea · Pago: Facturado → PagadoObras · hoy · lo aprobaste tú$/);
  assert.equal(uno.todos(k=>k.tag==='img').length,0);
  assert.match(dos.textContent,/No sé cómo quedó.*lo hiciste tú/);
  assert.ok(!v.hecho.some(h=>h[1]&&h[1].hace==='ensaya'),'abrir la pestaña no lanza el ensayo');
});
test('El ensayo solo empieza con el clic, enseña por dónde va y qué ha fallado',async()=>{
  const v=await enCambios(CAMBIOS());
  assert.equal(v.ids.cbGuarda.hidden,true);
  v.c.d=CAMBIOS({va:'Subir un archivo',pasos:[{id:'crea',que:'Crear una tarea',bien:true,dice:'Creada.'}]});
  v.ids.cbVa.onclick();await new Promise(r=>setImmediate(r));
  assert.deepEqual(v.hecho.at(-1),['monday',{hace:'ensaya'}]);
  assert.deepEqual([v.ids.cbVa.disabled,v.ids.cbComo.textContent],[true,'Probando: Subir un archivo…']);
  v.c.d=CAMBIOS({pasos:[{id:'crea',que:'Crear una tarea',bien:true,dice:'Creada.'},{id:'sube',que:'Subir un archivo',bien:false,dice:'No está.'}]});
  await v.relojes.at(-1)[0]();await new Promise(r=>setImmediate(r));
  assert.match(v.ids.cbComo.textContent,/^1 de 2 bien\. Guarda el resultado/);
  assert.match(v.ids.cbPasos.children[1].textContent,/Subir un archivoFallaNo está\./);
  assert.deepEqual([v.ids.cbGuarda.hidden,v.ids.cbVa.textContent],[false,'Repetir el ensayo']);
});
test('Si una celda no queda como se pidió, el tablero lo dice',async()=>{
  const v=abre('tablero');v.c.tabla=TABLA();await v.M.trae();
  await new Promise(r=>setImmediate(r));
  assert.match(ui('tablon.js'),/v\.dice = \(d && d\.ojo\) \|\| ''/);
});
