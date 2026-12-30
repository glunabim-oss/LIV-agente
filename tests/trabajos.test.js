'use strict';
// node --test tests/trabajos.test.js
// Las carpetas y los chats de «Trabajar»: la lista (contra una página fingida) y lo que pasa al cambiar de uno a otro
// con la ventana entera de `puente.test.js` por debajo no hace falta: aquí se mira qué se pide y qué se enseña.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const ui=n=>fs.readFileSync(path.join(__dirname,'../ui',n),'utf8');
const espera=(ms=5)=>new Promise(r=>setTimeout(r,ms));
class El{
  constructor(tag){this.tag=tag;this.children=[];this.hidden=false;this._t='';this.className='';this.dataset={};this.atributos={};this.value='';
    const n=new Set();this.classList={add:x=>n.add(x),remove:x=>n.delete(x),contains:x=>n.has(x),toggle:(x,si)=>{(si===undefined?!n.has(x):si)?n.add(x):n.delete(x)}}}
  append(...k){this.children.push(...k)} replaceChildren(...k){this.children=k}
  setAttribute(a,v){this.atributos[a]=v}
  get textContent(){return this._t+this.children.map(k=>k.textContent).join('')} set textContent(t){this._t=t;this.children=[]}
}
const A='t_aaaaaaaaaaaa', B='t_bbbbbbbbbbbb', C1='c_111111111111';
const chat=(id,titulo,carpeta='',como='')=>({id,titulo,carpeta,programa:'AutoCAD',cuando:'10:20',usd:0,como});
const PANEL=()=>({carpetas:[{id:C1,nombre:'Torre Norte',proyecto:true}],chats:[chat(A,'Limpia el plano',C1),chat(B,'Modela la caldera','','espera')],proyectos:['Hospital de Talca'],danado:false});
async function abre(d=PANEL(),{dame,viva=()=>false}={}){
  const ids=Object.fromEntries([...ui('index.html').matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El(id)])), pedidos=[], hecho=[], relojes=[];
  const frases=[['autocad','Limpia el plano: '],['','Redacta ']];
  ids.trAtajos.children=frases.map(([p,f])=>{const b=new El('button');b.dataset={programa:p,frase:f};return b});
  const busca=(en,id)=>{for(const k of en.children){if(k.id===id)return k;const x=busca(k,id);if(x)return x}return null};
  const guarda={}, body=new El('body');
  const caja={console,localStorage:{getItem:k=>guarda[k]||null,setItem:(k,v)=>{guarda[k]=v}},setTimeout:f=>{relojes.push(f);return relojes.length},clearTimeout(){},
    document:{getElementById:i=>ids[i]||busca(ids.trTodo,i),createElement:t=>new El(t),body}};
  const T=vm.runInNewContext(ui('para_pc.js')+'\n'+ui('trabajos.js')+'\n;LivTrabajos',caja);
  await T.arranca({dame:async(ruta,c)=>{pedidos.push([ruta,JSON.parse(JSON.stringify(c))]);if(dame){const x=await dame(ruta,c,d);if(x!==undefined)return x}
      return ruta==='trabajo_abre'?{id:c.id,antes:0,turnos:[],dibujos:[]}:{...d,id:c.id}},
    fallo:e=>hecho.push(['fallo',e.message]),cambia:(id,x)=>hecho.push(['cambia',id,!!x]),viva,taller:()=>hecho.push(['taller']),empiezan:async()=>hecho.push(['empiezan']),
    programa:p=>hecho.push(['programa',p]),escribe:f=>hecho.push(['escribe',f])});
  const todos=(en=ids.trTodo)=>en.children.flatMap(k=>[k,...todos(k)]);
  return {T,ids,pedidos,hecho,relojes,guarda,body,todos,fila:t=>todos().find(k=>/^tr-chat/.test(k.className)&&k.textContent.includes(t)),
    boton:t=>todos().find(k=>k.tag==='button'&&(k.title===t||k.textContent===t)),de:q=>hecho.filter(h=>h[0]===q)};
}

test('Cada chat sale en su carpeta, los sueltos aparte, y se ve cuál espera un clic',async()=>{
  const v=await abre();
  const [torre,sin]=v.ids.trTodo.children;
  assert.deepEqual([torre.children[0].children[0].textContent,sin.children[0].children[0].textContent],['Torre Norte','Sin carpeta']);
  assert.match(torre.textContent,/Limpia el plano.*AutoCAD · 10:20/);
  assert.match(sin.textContent,/Modela la caldera.*espera tu clic/);
  assert.equal(v.body.dataset.trabajo,'','se empieza en la página de empezar');
  assert.equal(v.ids.trUltimos.children.length,2);
});

test('Abrir un chat pide lo suyo, lo marca y pone su nombre y su carpeta en la cabecera',async()=>{
  const v=await abre();
  await v.fila('Limpia el plano').onclick();
  assert.deepEqual(v.pedidos.at(-1),['trabajo_abre',{id:A}]);
  assert.deepEqual([v.T.abierto(),v.de('cambia').at(-1),v.de('taller').length],[A,['cambia',A,true],1]);
  assert.equal(v.fila('Limpia el plano').atributos['aria-current'],'true');
  assert.deepEqual([v.ids.trTitulo.textContent,v.ids.trMueve.value,v.ids.trAcciones.hidden,v.body.dataset.trabajo],['Limpia el plano',C1,false,'chat']);
});

test('El que está trabajando se abre sin volver a pedirlo: lo suyo ya está en la ventana',async()=>{
  const v=await abre(PANEL(),{viva:id=>id===A});
  await v.T.abre(A);
  assert.deepEqual([v.pedidos.filter(p=>p[0]==='trabajo_abre').length,v.de('cambia').at(-1)],[0,['cambia',A,false]]);
});

test('Si se pulsan dos seguidos, queda abierto el último aunque el primero conteste después',async()=>{
  let suelta;
  const v=await abre(PANEL(),{dame:(ruta,c)=>ruta==='trabajo_abre'&&c.id===A?new Promise(r=>{suelta=()=>r({id:A,antes:0,turnos:[]})}):undefined});
  const primero=v.T.abre(A);await v.T.abre(B);suelta();await primero;
  assert.deepEqual([v.T.abierto(),v.de('cambia').map(c=>c[1])],[B,[B]]);
});

test('El «+» de una carpeta empieza un chat en ella: se dice dónde irá, y se olvida al abrir otro',async()=>{
  const v=await abre();
  v.boton('Nuevo chat en «Torre Norte»').onclick({preventDefault(){}});await espera();
  assert.deepEqual([v.T.abierto(),v.T.carpeta(),v.de('escribe').length],['',C1,1]);
  assert.match(v.ids.trDonde.textContent,/en la carpeta «Torre Norte»/);
  assert.equal(v.ids.trUltimos.children.length,1,'para continuar, los de esa carpeta');
  await v.T.abre(B);assert.equal(v.T.carpeta(),'');
});

test('Una carpeta nueva se crea con su nombre y queda lista para el primer chat',async()=>{
  const v=await abre(PANEL(),{dame:(ruta,c,d)=>{if(ruta==='trabajo'&&c.hace==='carpeta'){d.carpetas.push({id:'c_2',nombre:c.nombre,proyecto:false});return {...d,carpeta:'c_2'}}}});
  v.ids.trCarpeta.onclick();
  const forma=v.ids.trTodo.children[0];
  assert.equal(forma.tag,'form');
  forma.children[0].value='Hospital de Talca';
  await forma.onsubmit({preventDefault(){}});
  assert.deepEqual(v.pedidos.at(-1),['trabajo',{hace:'carpeta',nombre:'Hospital de Talca'}]);
  assert.equal(v.T.carpeta(),'c_2');
  assert.ok(!v.ids.trTodo.children.some(k=>k.tag==='form'));
  assert.deepEqual(v.ids.trProyectos.children.map(o=>o.value),['Hospital de Talca'],'se ofrecen sus proyectos');
});

test('Si no se puede crear, el formulario se queda con lo escrito',async()=>{
  const v=await abre(PANEL(),{dame:(ruta,c)=>{if(ruta==='trabajo')throw Error('Ya tienes una carpeta «Torre Norte».')}});
  v.ids.trCarpeta.onclick();
  await v.ids.trTodo.children[0].onsubmit({preventDefault(){}});
  assert.deepEqual([v.de('fallo')[0][1],v.ids.trTodo.children[0].tag],['Ya tienes una carpeta «Torre Norte».','form']);
});

test('Borrar un chat pide dos clics; pasado un rato, el primero no cuenta',async()=>{
  const v=await abre();
  await v.T.abre(A);
  v.ids.trBorra.onclick();
  assert.equal(v.ids.trBorra.textContent,'¿Borrarlo del todo?');
  v.relojes.at(-1)();
  assert.equal(v.ids.trBorra.textContent,'Borrar');
  v.ids.trBorra.onclick();v.ids.trBorra.onclick();await espera();
  assert.deepEqual(v.pedidos.filter(p=>p[0]==='trabajo'),[['trabajo',{hace:'borra',id:A}]]);
  assert.equal(v.T.abierto(),'');
});

test('Quitar una carpeta avisa de que sus chats se quedan',async()=>{
  const v=await abre();
  v.boton('Cambiar o quitar la carpeta «Torre Norte»').onclick({preventDefault(){}});
  v.boton('Quitar').onclick();
  v.boton('¿Seguro? Los chats se quedan').onclick();await espera();
  assert.deepEqual(v.pedidos.at(-1),['trabajo',{hace:'carpeta_borra',id:C1}]);
});

test('Cambiar el nombre y mover de carpeta, desde la cabecera',async()=>{
  const v=await abre();
  await v.T.abre(B);
  v.ids.trRenombra.onclick();
  assert.deepEqual([v.ids.trPonNombre.hidden,v.ids.trNuevoNombre.value],[false,'Modela la caldera']);
  v.ids.trNuevoNombre.value=' Caldera mural ';await v.ids.trPonNombre.onsubmit({preventDefault(){}});
  v.ids.trMueve.value=C1;await v.ids.trMueve.onchange();
  assert.deepEqual(v.pedidos.slice(-2),[['trabajo',{hace:'titulo',id:B,titulo:'Caldera mural'}],['trabajo',{hace:'mueve',id:B,carpeta:C1}]]);
  assert.equal(v.ids.trPonNombre.hidden,true);
});

test('Un chat que nace queda abierto y el primero; lo de otras pestañas sale solo si lo hay',async()=>{
  const v=await abre();
  v.T.nace(chat('t_cccccccccccc','Escala el plano','','marcha'));
  assert.deepEqual([v.T.abierto(),v.ids.trTitulo.textContent],['t_cccccccccccc','Escala el plano']);
  assert.match(v.fila('Escala el plano').textContent,/trabajando…/);
  assert.equal(v.fila('Desde otras pestañas'),undefined);
  v.T.otras(true);await v.fila('Desde otras pestañas').onclick();
  assert.deepEqual([v.T.abierto(),v.ids.trTitulo.textContent,v.ids.trAcciones.hidden,v.body.dataset.trabajo],['otras','Desde otras pestañas',true,'otras']);
  v.T.otras(false);assert.equal(v.T.abierto(),'');
});

test('Un atajo deja la frase empezada en la barra, con su programa; no manda nada',async()=>{
  const v=await abre();
  v.ids.trAtajos.children[0].onclick();
  assert.deepEqual([v.de('programa').at(-1),v.de('escribe').at(-1)],[['programa','autocad'],['escribe','Limpia el plano: ']]);
});

test('Una carpeta plegada sigue plegada al volver a pintar',async()=>{
  const v=await abre();
  const caja=v.ids.trTodo.children[0];caja.open=false;caja.ontoggle();
  await v.T.trae();
  assert.deepEqual([v.ids.trTodo.children[0].open,JSON.parse(v.guarda['liv-plegadas'])],[false,[C1]]);
});

// ───── Lo que quedo sin empezar al cerrarse LIV ─────
const QUEDAN=()=>({...PANEL(),chats:[chat(A,'Limpia el plano',C1,'parada'),chat(B,'Modela la caldera','','parada')]});
test('Lo que quedó sin empezar se dice arriba de la lista, y con un clic empiezan todos',async()=>{
  const v=await abre(QUEDAN(),{dame:(ruta,c,d)=>{if(ruta==='trabajo')for(const x of d.chats)x.como='marcha'}});
  assert.match(v.ids.trTodo.children[0].textContent,/quedaron 2 trabajos sin empezar/);
  assert.match(v.fila('Limpia el plano').textContent,/sin empezar/);
  v.boton('Empezarlos').onclick();await espera();
  assert.deepEqual([v.pedidos.at(-1),v.de('empiezan').length],[['trabajo',{hace:'empieza',id:''}],1]);
  assert.equal(v.boton('Empezarlos'),undefined);
});
test('Uno solo se empieza desde su chat, y el botón no sale en los demás',async()=>{
  const v=await abre({...PANEL(),chats:[chat(A,'Limpia el plano',C1,'parada'),chat(B,'Modela la caldera')]},
    {dame:(ruta,c,d)=>{if(ruta==='trabajo')d.chats[0].como='cola'}});
  await v.T.abre(B);assert.equal(v.ids.trEmpieza.hidden,true);
  await v.T.abre(A);assert.equal(v.ids.trEmpieza.hidden,false);
  await v.ids.trEmpieza.onclick();
  assert.deepEqual(v.pedidos.slice(-2),[['trabajo',{hace:'empieza',id:A}],['trabajo_abre',{id:A}]],'si se queda en la cola, su chat lo dice');
  assert.equal(v.ids.trEmpieza.hidden,true);
});
test('Si ya no se puede empezar, se dice y el botón vuelve a servir',async()=>{
  const v=await abre(QUEDAN(),{dame:ruta=>{if(ruta==='trabajo')throw Error('Ese trabajo ya no está esperando.')}});
  await v.T.abre(A);await v.ids.trEmpieza.onclick();
  assert.deepEqual([v.de('fallo').at(-1)[1],v.ids.trEmpieza.disabled,v.de('empiezan').length],['Ese trabajo ya no está esperando.',false,0]);
});
test('Al escribirle a uno que esperaba, deja de esperar; a otro cualquiera no le pasa nada',async()=>{
  const v=await abre({...PANEL(),chats:[chat(A,'Limpia el plano',C1,'parada'),chat(B,'Modela la caldera')]});
  assert.deepEqual([v.T.sale(B),v.T.sale(A),v.T.sale(A)],[false,true,false]);
  assert.match(v.fila('Limpia el plano').textContent,/trabajando/);
});
test('Uno que no acabó no entra en «Empezarlos»: se vuelve a hacer desde su chat, o se da por acabado',async()=>{
  const v=await abre({...PANEL(),chats:[chat(A,'Limpia el plano',C1,'cortada'),chat(B,'Modela la caldera')]},
    {dame:(ruta,c,d)=>{if(ruta==='trabajo')d.chats[0].como=c.hace==='acabado'?'':'marcha'}});
  assert.equal(v.boton('Empezarlo'),undefined);
  assert.match(v.fila('Limpia el plano').textContent,/sin acabar/);
  await v.T.abre(A);
  assert.deepEqual([v.ids.trEmpieza.textContent,v.ids.trEmpieza.hidden,v.ids.trAcabado.hidden],['Volver a hacerlo',false,false]);
  await v.ids.trAcabado.onclick();
  assert.deepEqual([v.pedidos.at(-1),v.ids.trEmpieza.hidden,v.ids.trAcabado.hidden],[['trabajo',{hace:'acabado',id:A}],true,true]);
});

test('Uno que no se pudo guardar lo dice, no entra en «Empezarlos», y se empieza desde su chat',async()=>{
  const v=await abre({...PANEL(),chats:[chat(A,'Limpia el plano',C1,'nocabe'),chat(B,'Modela la caldera')]},
    {dame:(ruta,c,d)=>{if(ruta==='trabajo')d.chats[0].como='marcha'}});
  assert.match(v.fila('Limpia el plano').textContent,/sin guardar: no empieza/);
  assert.equal(v.boton('Empezarlo'),undefined);
  await v.T.abre(A);
  assert.deepEqual([v.ids.trEmpieza.textContent,v.ids.trEmpieza.hidden,v.ids.trAcabado.hidden],['Empezar',false,true]);
  await v.ids.trEmpieza.onclick();
  assert.deepEqual([v.pedidos.find(p=>p[0]==='trabajo'),v.ids.trEmpieza.hidden],[['trabajo',{hace:'empieza',id:A}],true]);
});

test('Lo que esperaba tu clic al cerrar LIV se prepara otra vez desde su chat, o ya no hace falta',async()=>{
  const v=await abre({...PANEL(),chats:[chat(A,'Limpia el plano',C1,'sinclic'),chat(B,'Modela la caldera')]},
    {dame:(ruta,c,d)=>{if(ruta==='trabajo')d.chats[0].como=c.hace==='acabado'?'':'marcha'}});
  assert.match(v.fila('Limpia el plano').textContent,/esperaba tu clic/);
  assert.equal(v.boton('Empezarlo'),undefined,'no es uno sin empezar');
  await v.T.abre(A);
  assert.deepEqual([v.ids.trEmpieza.textContent,v.ids.trEmpieza.hidden,v.ids.trAcabado.textContent,v.ids.trAcabado.hidden],['Volver a prepararlo',false,'Ya no hace falta',false]);
  await v.ids.trEmpieza.onclick();
  assert.deepEqual(v.pedidos.find(x=>x[0]==='trabajo'),['trabajo',{hace:'empieza',id:A}]);
});

test('Uno que acabó y el disco no deja guardar lo dice, y no ofrece repetirlo ni darlo por acabado',async()=>{
  const v=await abre({...PANEL(),chats:[chat(A,'Limpia el plano',C1,'singuardar')]});
  assert.match(v.fila('Limpia el plano').textContent,/sin guardar/);
  await v.T.abre(A);
  assert.deepEqual([v.ids.trEmpieza.hidden,v.ids.trAcabado.hidden],[true,true]);
});

const PEDIDO=(id,titulo,como,mas={})=>({id,titulo,que:titulo,como,ve:'Espera a que enciendas tu PC y abras LIV',programa:'AutoCAD',dice:'',fotos:0,acabado:false,quita:true,...mas});
const enCaja=(v,en=v.ids.trParaPc)=>en.children.flatMap(k=>[k,...enCaja(v,k)]);
test('En el PC no hay nada de «Para tu PC»; en el servidor se pide, se ve y se quita con dos clics',async()=>{
  assert.equal((await abre()).ids.trParaPc.hidden,true);
  const uno=PEDIDO('p_111111111111','Escala la planta 2','espera');
  const v=await abre({...PANEL(),para_pc:{encendido:false,pedidos:[uno]}},{dame:(ruta,c,d)=>c.hace==='quita_pc'?{...d,para_pc:{encendido:false,pedidos:[]}}:undefined});
  assert.equal(v.ids.trParaPc.hidden,false);
  assert.match(v.ids.trParaPc.textContent,/apagado o sin LIV abierta.*Escala la planta 2.*Espera a que enciendas/s);
  assert.match(v.ids.trTodo.children[0].textContent,/Para tu PC.*Espera a que/);
  const que=enCaja(v).find(k=>k.id==='ppQue'), forma=enCaja(v).find(k=>k.tag==='form');
  await forma.onsubmit({preventDefault(){}});
  assert.equal(v.pedidos.filter(p=>p[0]==='trabajo').length,0,'vacío no se manda');
  que.value='Limpia el plano';
  await v.T.trae();
  assert.equal(enCaja(v).find(k=>k.id==='ppQue').value,'Limpia el plano','una noticia no borra lo que se escribe');
  await forma.onsubmit({preventDefault(){}});
  assert.deepEqual(v.pedidos.filter(p=>p[0]==='trabajo').at(-1)[1],{hace:'pide_pc',que:'Limpia el plano',programa:''});
  assert.equal(que.value,'');
  const quitar=()=>enCaja(v).find(k=>k.tag==='button'&&/Quitar|Seguro/.test(k.textContent));
  quitar().onclick();
  assert.equal(quitar().textContent,'¿Seguro?');
  await quitar().onclick();
  assert.deepEqual(v.pedidos.at(-1)[1],{hace:'quita_pc',id:uno.id});
  assert.doesNotMatch(v.ids.trParaPc.textContent,/Escala la planta 2/);
});

test('Si no se pudo pedir, lo escrito se queda; y lo que ya hace el PC no se quita desde aquí',async()=>{
  const v=await abre({...PANEL(),para_pc:{encendido:true,pedidos:[PEDIDO('p_1','Modela','marcha',{quita:false}),PEDIDO('p_2','Informe','clic'),PEDIDO('p_3','Ayer','hecho',{acabado:true,dice:'Hecho: <b>3</b> capas'})]}},
    {dame:(ruta,c)=>{if(c.hace==='pide_pc')throw new Error('sin red')}});
  const que=enCaja(v).find(k=>k.id==='ppQue');que.value='Algo';
  await enCaja(v).find(k=>k.tag==='form').onsubmit({preventDefault(){}});
  assert.equal(que.value,'Algo');
  assert.equal(enCaja(v).filter(k=>k.tag==='button'&&k.textContent==='Quitar').length,2);
  assert.match(v.ids.trTodo.children[0].textContent,/uno te necesita en el PC/);
  assert.match(v.ids.trParaPc.textContent,/<b>3<\/b> capas/,'lo que contestó, como texto');
});

test('Un chat se pone en un proyecto que aún no tiene carpeta, y desde el proyecto se empieza uno',async()=>{
  const v=await abre({...PANEL(),obras:[{de:'m9',nombre:'ID-031 Clínica Sur'}]},{dame:(ruta,c,d)=>c.hace==='a_proyecto'?{...d,id:c.id||'',carpeta:C1}:undefined});
  await v.T.abre(B);
  const g=v.ids.trMueve.children.at(-1);
  assert.deepEqual([g.label,g.children.map(o=>[o.value,o.textContent])],['Proyectos sin carpeta',[['de:m9','ID-031 Clínica Sur']]]);
  v.ids.trMueve.value='de:m9';await v.ids.trMueve.onchange();
  assert.deepEqual(v.pedidos.at(-1),['trabajo',{hace:'a_proyecto',id:B,proyecto:'m9'}]);
  assert.equal(await v.T.deProyecto('m9'),true);
  assert.deepEqual([v.pedidos.at(-1)[1],v.T.abierto(),v.T.carpeta()],[{hace:'a_proyecto',proyecto:'m9'},'',C1]);
});
