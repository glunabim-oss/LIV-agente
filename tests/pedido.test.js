'use strict';
// node --test tests/pedido.test.js
// La tarjeta de lo que piden por correo (ui/pedido.js): qué enseña en cada momento y que solo su botón apunta.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const plano=x=>JSON.parse(JSON.stringify(x)), pausa=(ms=5)=>new Promise(r=>setTimeout(r,ms));
class El{
  constructor(tag){this.tag=tag;this.hijos=[];this._t='';this.className='';this.value='';this.atributos={};this.isConnected=true}
  append(...k){for(const x of k){const e=typeof x==='string'?Object.assign(new El('#'),{_t:x}):x;e.padre=this;this.hijos.push(e)}}
  replaceChildren(...k){this.hijos=[];this.append(...k)}
  setAttribute(n,v){this.atributos[n]=v}
  get childElementCount(){return this.hijos.length}
  get textContent(){return this._t+this.hijos.map(h=>h.textContent).join(' ')}
  set textContent(v){this._t=String(v);this.hijos=[]}
  todos(){return this.hijos.flatMap(h=>[h,...h.todos()])}
  querySelectorAll(tag){return this.todos().filter(e=>e.tag===tag)}
  boton(t){return this.todos().find(e=>e.tag==='button'&&e.textContent.includes(t))}
}
function monta(contesta=()=>({})){
  const visto={ido:[],pedido:[],carta:[],quitada:0,caja:null};
  const ctx={document:{createElement:t=>new El(t)},window:{LIV_COBRO_CADA:2},setTimeout,Object,String,Promise};
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../ui/pedido.js'),'utf8')+'\nthis.P=LivPedido;',ctx);
  const manos={ve:d=>visto.ido.push(plano(d)),quita:()=>visto.quitada++,pon:c=>{visto.caja=c},haz:f=>visto.frase=f,responde:x=>visto.carta.push(plano(x)),papel:d=>visto.papel=plano(d),contesta:async id=>{visto.contesta=id},
    pide:async d=>{visto.pedido.push(plano(d));const r=contesta(d);if(r instanceof Error)throw r;return r}};
  return {P:ctx.P,manos,visto};
}
const OBS=(mas={})=>({id:'a1',clase:'observaciones',n:7,carpeta:'INBOX',quien:'Luis <b>',asunto:'Obs rev B',como:'listo',usd:.031,resumen:'Piden dos cambios.',proyecto:'Hospital de Talca',
  proyectos:['Hospital de Talca','Torre Norte'],plazo:'2027-01-08',puntos:[{texto:'Acotar el ducto',donde:'CL-03'},{texto:'Corregir el caudal',donde:''}],dudas:[],respuesta:'Recibido.',conocido:true,...mas});
const PPTO=(mas={})=>OBS({clase:'presupuesto',proyecto:'',plazo:'',puntos:[],cliente:'Hidrotec',contacto:'Luis Ortega',telefono:'',lugar:'Curicó',tamano:'300 m²',piden:['Proyecto de clima'],falta:['Los planos'],conocido:false,...mas});

test('Lo que asoma pregunta antes de leerlo, y al estar leído se repinta',async()=>{
  const {P,manos,visto}=monta(d=>d.que==='prepara'?OBS({como:'leyendo'}):OBS());
  const t=P.tarjeta(OBS({como:'asoma',usd:0}),manos);
  assert.match(t.textContent,/Observaciones Luis <b>/);
  assert.deepEqual(visto.pedido,[]);
  t.boton('Prepararlo').onclick();
  await pausa(40);
  assert.deepEqual(visto.pedido.map(x=>x.que).slice(0,2),['prepara','ver']);
  assert.ok(t.boton('Apuntar 2 tareas'));
  assert.match(t.textContent,/Claude 0,031 \$/);
});
test('Se apuntan solo las marcadas, con su proyecto y su día, y dos clics valen uno',async()=>{
  const {P,manos,visto}=monta(()=>OBS({como:'hecho',texto:'1 tarea apuntada.'}));
  const t=P.tarjeta(OBS(),manos), marcas=t.querySelectorAll('input').filter(i=>i.type==='checkbox');
  assert.equal(t.querySelectorAll('select')[0].value,'Hospital de Talca');
  marcas[1].checked=false;marcas[1].onchange();
  const b=t.boton('Apuntar 1 tarea');
  b.onclick();b.onclick();
  await pausa();
  assert.deepEqual(visto.pedido,[{que:'apunta',id:'a1',proyecto:'Hospital de Talca',para:'2027-01-08',cuales:[0]}]);
  assert.match(t.textContent,/1 tarea apuntada/);
  t.boton('Ver las tareas').onclick();
  assert.deepEqual(visto.ido,[{tema:'agenda'}]);
});
test('Sin ninguna marcada no se puede apuntar, y si falla no se pierde lo elegido',async()=>{
  const {P,manos}=monta(()=>Error('Hay 500 tareas. [TAREAS_LLENO]'));
  const t=P.tarjeta(OBS({proyecto:'Nave'}),manos), marcas=t.querySelectorAll('input').filter(i=>i.type==='checkbox');
  assert.match(t.textContent,/Nave \(no está en tus proyectos\)/);
  marcas[0].checked=false;marcas[0].onchange();
  t.boton('Apuntar 1 tarea').onclick();
  await pausa();
  assert.match(t.textContent,/Hay 500 tareas\.(?! \[)/);
  assert.equal(marcas[0].checked,false);
  marcas[1].checked=false;marcas[1].onchange();
  assert.equal(t.boton('Apuntar 0 tareas').disabled,true);
});
test('Un presupuesto enseña qué piden y qué falta; responder abre la carta escrita y no envía nada',async()=>{
  const {P,manos,visto}=monta(()=>PPTO({como:'hecho',texto:'Hecho.'}));
  const t=P.tarjeta(PPTO(),manos);
  for(const x of [/Piden presupuesto/,/Cliente Hidrotec/,/Tamaño 300 m²/,/Qué piden Proyecto de clima/,/Falta por saber Los planos/,/Para cuándo \(no lo dicen\)/])assert.match(t.textContent,x);
  assert.doesNotMatch(t.textContent,/Teléfono/);
  t.boton('Responder').onclick();
  assert.deepEqual(visto.carta,[{n:7,carpeta:'INBOX',texto:'Recibido.'}]);
  assert.deepEqual(visto.pedido,[]);
  t.querySelectorAll('input').find(i=>i.type==='checkbox').checked=true;
  t.boton('Apuntar la tarea').onclick();
  await pausa();
  assert.deepEqual(visto.pedido,[{que:'apunta',id:'a1',proyecto:'',para:'',titulo:'Preparar presupuesto: Hidrotec',contacto:true}]);
});
test('Hacer el presupuesto: se elige sobre cuál, se dice el precio si se quiere, y va a LIV en palabras',async()=>{
  const {P,manos,visto}=monta(d=>d.que==='bases'?{bases:[{clave:'f_1',nombre:'Tu formato «Cotización»',detalle:'Acme'},{clave:'a_2',nombre:'PPTO Torre.docx',detalle:''}]}:{frase:'Haz el presupuesto.'});
  const t=P.tarjeta(PPTO(),manos);
  t.boton('Hacer el presupuesto').onclick();await pausa();
  const s=t.querySelectorAll('select')[0], q=t.querySelectorAll('textarea')[0];
  assert.deepEqual([s.value,s.hijos.map(o=>o.textContent)],['f_1',['Tu formato «Cotización» · Acme','PPTO Torre.docx','Que elija LIV']]);
  assert.match(t.textContent,/El tuyo no se toca/);
  t.boton('Volver').onclick();assert.ok(t.boton('Apuntar la tarea'),'volver no pierde la tarjeta');
  t.boton('Hacer el presupuesto').onclick();await pausa();
  t.querySelectorAll('select')[0].value='a_2';t.querySelectorAll('textarea')[0].value=' 45 UF ';
  t.boton('Hacerlo').onclick();await pausa();
  assert.deepEqual(visto.pedido.at(-1),{que:'oferta',id:'a1',base:'a_2',dicho:'45 UF'});
  assert.equal(visto.frase,'Haz el presupuesto.');
  assert.ok(q);
});
test('Sin ninguno suyo lo dice; ya hecho, también; y desde la tablet se le pide al PC',async()=>{
  const {P,manos,visto}=monta(d=>d.que==='al_pc'?{dice:'Pedido a tu PC.'}:{bases:[]});
  const t=P.tarjeta(PPTO({documento:'Presupuesto Hidrotec.docx'}),manos);
  assert.match(t.textContent,/Ya hay uno hecho: «Presupuesto Hidrotec\.docx»/);
  t.boton('Hacer otro presupuesto').onclick();await pausa();
  assert.match(t.textContent,/No encuentro ningún presupuesto tuyo/);
  const u=P.tarjeta(PPTO({lejos:true}),manos);visto.pedido.length=0;
  u.boton('Hacer el presupuesto').onclick();
  u.boton('Pedírselo a mi PC').onclick();await pausa();
  assert.deepEqual(visto.pedido,[{que:'al_pc',id:'a1',dicho:''}]);
  assert.match(u.textContent,/Pedido a tu PC/);
});
const VAN=()=>({puntos:[{i:0,texto:'Acotar <b>',donde:'CL-03',tarea:true,hecho:'',lamina:'',estado:'resuelta'},{i:1,texto:'Corregir caudal',donde:'',tarea:null,hecho:'',lamina:'',estado:'en_curso'}],documento:'',lejos:false});
test('Responder las observaciones: cuenta qué se hizo, se guarda al escribir, y el documento sale en la conversación',async()=>{
  const {P,manos,visto}=monta(d=>d.que==='respuesta'?VAN():d.que==='respuesta_hace'?{...VAN(),documento:'Respuesta_Rev01.docx',faltan:1,papel:{id:'d_1'}}:{guardado:true});
  const t=P.tarjeta(OBS({como:'hecho',texto:'2 tareas apuntadas.',hechas:1,apuntadas:2}),manos);
  assert.match(t.textContent,/Hechas: 1 de 2/);
  t.boton('Preparar la respuesta').onclick();await pausa();
  assert.match(t.textContent,/Acotar <b>.*CL-03.*Tarea hecha/);
  assert.match(t.textContent,/Faltan 2 respuestas/);
  const [uno]=t.querySelectorAll('textarea'), [lamina]=t.querySelectorAll('input'), estados=t.querySelectorAll('select');
  assert.deepEqual(estados.map(s=>s.value),['resuelta','en_curso']);
  uno.value='Acotado';uno.oninput();uno.onchange();lamina.value='CL-03';lamina.oninput();estados[1].value='no_corresponde';estados[1].onchange();
  await pausa();
  const puntos={0:{hecho:'Acotado',lamina:'CL-03',estado:'resuelta'},1:{hecho:'',lamina:'',estado:'no_corresponde'}};
  assert.deepEqual(visto.pedido.at(-1),{que:'respuesta_guarda',id:'a1',puntos});
  assert.match(t.textContent,/Falta 1 respuesta/);
  t.boton('Hacer el documento').onclick();await pausa();
  assert.deepEqual([visto.pedido.at(-1),visto.papel],[{que:'respuesta_hace',id:'a1',puntos},{id:'d_1'}]);
  assert.match(t.textContent,/La respuesta está en «Respuesta_Rev01\.docx»/);
  t.boton('Contestar con el documento').onclick();await pausa();
  assert.equal(visto.contesta,'a1');
  assert.ok(t.boton('Cambiar la respuesta'));
});
test('La respuesta, con un formato suyo va a LIV; y desde la tablet, al PC',async()=>{
  const {P,manos,visto}=monta(d=>d.que==='respuesta'?VAN():d.que==='respuesta_bases'?{bases:[{clave:'a_1',nombre:'Respuesta Torre.docx',detalle:''}]}:d.que==='respuesta_al_pc'?{dice:'Pedido a tu PC.'}:{frase:'Haz el documento.'});
  const t=P.tarjeta(OBS({como:'hecho'}),manos);
  t.boton('Preparar la respuesta').onclick();await pausa();
  const uno=t.querySelectorAll('textarea')[0];uno.value='Acotado';uno.oninput();
  t.boton('Con un formato mío').onclick();await pausa();
  assert.equal(t.querySelectorAll('textarea')[0].value,'Acotado','lo escrito no se pierde');
  const s=t.querySelectorAll('select').at(-1);s.value='a_1';s.onchange();
  t.boton('Hacer el documento').onclick();await pausa();
  assert.deepEqual([visto.pedido.at(-1).que,visto.pedido.at(-1).base,visto.frase],['respuesta_sobre','a_1','Haz el documento.']);
  const u=P.tarjeta(OBS({como:'hecho',lejos:true,documento:'R.docx'}),manos);
  assert.equal(u.boton('Contestar con el documento'),undefined,'el documento está en el PC');
  u.boton('Cambiar la respuesta').onclick();await pausa();
  assert.equal(u.boton('Con un formato mío'),undefined);
  u.boton('Pedírselo a mi PC').onclick();await pausa();
  assert.equal(visto.pedido.at(-1).que,'respuesta_al_pc');
  assert.match(u.textContent,/Pedido a tu PC/);
});
test('Los ajustes dicen lo que gasta y guardan lo que se marca',async()=>{
  const d={avisa:true,sola:false,callados:['x@y.test'],correo:false}, {P,manos,visto}=monta(()=>d);
  await P.ajustes(manos);
  assert.match(visto.caja.textContent,/no gasta voz/);
  assert.match(visto.caja.textContent,/Falta poner tu correo/);
  const [,sola]=visto.caja.querySelectorAll('input');
  sola.checked=true;sola.onchange();
  visto.caja.boton('Volver a avisar').onclick();
  await pausa();
  assert.deepEqual(visto.pedido.slice(1),[{que:'cambia',sola:true},{que:'cambia',vuelve:'x@y.test'}]);
});
