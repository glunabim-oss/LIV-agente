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
const MIA=()=>{const d=VAN();d.puntos[0].propone={hecho:'Se movió <i>',porque:'mi cambio en «CL-03_RevC.dwg», 30/12, 10:20',lamina:'CL-03 rev C',lamina_de:'«CL-03_RevC.dwg», del 30/12/2026',nota:''};
  d.puntos[1].propone={nota:'En la carpeta del proyecto no veo CL-05 más nueva que el correo.'};return {...d,usd:.05}};
const notas=t=>t.todos().filter(e=>e.className==='pe-mio'&&!e.hidden).map(e=>e.textContent.trim());
test('Lo que propone LIV sale en su campo, dice de dónde, y no es de la persona hasta que hace el documento',async()=>{
  const {P,manos,visto}=monta(d=>d.que==='respuesta'?{...VAN(),mira:true}:d.que==='respuesta_rellena'?MIA():d.que==='respuesta_hace'?{...VAN(),documento:'R.docx'}:{guardado:true});
  const t=P.tarjeta(OBS({como:'hecho'}),manos);
  t.boton('Preparar la respuesta').onclick();await pausa(15);
  assert.deepEqual(visto.pedido.map(d=>d.que),['respuesta','respuesta_rellena']);
  const [uno,dos]=t.querySelectorAll('textarea'),[lamina]=t.querySelectorAll('input');
  assert.deepEqual([uno.value,lamina.value,dos.value],['Se movió <i>','CL-03 rev C','']);
  assert.deepEqual(notas(t),['Lo propongo por mi cambio en «CL-03_RevC.dwg», 30/12, 10:20. Revísalo.  Quitar','La última que veo: «CL-03_RevC.dwg», del 30/12/2026.  Quitar','En la carpeta del proyecto no veo CL-05 más nueva que el correo.']);
  assert.match(t.textContent,/Claude 0,050 \$/);
  assert.match(t.textContent,/Una la propongo yo: revísala antes\. Falta 1 respuesta/);
  dos.value='Corregido';dos.oninput();dos.onchange();await pausa();
  assert.deepEqual(visto.pedido.at(-1).puntos,{0:{hecho:'',lamina:'',estado:'resuelta'},1:{hecho:'Corregido',lamina:'',estado:'en_curso'}},'guardar otra no da por buena la propuesta');
  t.boton('Hacer el documento').onclick();await pausa();
  assert.deepEqual(visto.pedido.at(-1).puntos[0],{hecho:'Se movió <i>',lamina:'CL-03 rev C',estado:'resuelta'});
});
test('Quitar una propuesta se recuerda, cambiarla la hace suya, y lo que se está escribiendo no se pisa',async()=>{
  let suelta;
  const {P,manos,visto}=monta(d=>d.que==='respuesta'?{...VAN(),mira:true}:d.que==='respuesta_rellena'?new Promise(r=>{suelta=()=>r(MIA())}):{guardado:true});
  const t=P.tarjeta(OBS({como:'hecho'}),manos);
  t.boton('Preparar la respuesta').onclick();await pausa(10);
  assert.match(t.textContent,/Miro lo que cambié en tus planos…/);
  const [uno]=t.querySelectorAll('textarea'),[lamina]=t.querySelectorAll('input');
  uno.value='Lo mío';uno.oninput();
  suelta();await pausa(10);
  assert.deepEqual([uno.value,lamina.value],['Lo mío','CL-03 rev C']);
  t.boton('Quitar').onclick();await pausa();
  assert.equal(lamina.value,'');
  assert.deepEqual(visto.pedido.at(-1).puntos[0],{hecho:'Lo mío',lamina:'',estado:'resuelta',quita:['lamina']});
  lamina.value='CL-04';lamina.oninput();lamina.onchange();await pausa();
  assert.deepEqual(visto.pedido.at(-1).puntos[0],{hecho:'Lo mío',lamina:'CL-04',estado:'resuelta'});
});
test('Si mirar los planos falla, se dice y la hoja sigue; y si ya se ha salido de ella, no pasa nada',async()=>{
  const {P,manos}=monta(d=>d.que==='respuesta'?{...VAN(),mira:true}:d.que==='respuesta_rellena'?Error('Sin conexión. [RED_CAIDA]'):{});
  const t=P.tarjeta(OBS({como:'hecho'}),manos);
  t.boton('Preparar la respuesta').onclick();await pausa(10);
  assert.match(t.textContent,/Sin conexión\.(?! \[)/);
  assert.ok(t.boton('Hacer el documento'));
  t.boton('Volver').onclick();t.boton('Preparar la respuesta').onclick();
  await pausa(0);
  if(t.boton('Volver'))t.boton('Volver').onclick();
  await pausa(10);
  assert.ok(t.boton('Preparar la respuesta')||t.boton('Hacer el documento'));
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
test('Con una revisión nueva, compara los planos cuando se lo piden y enseña qué cambió',async()=>{
  const plano_=(cual,zonas)=>({antes:'CL-03_RevB',ahora:'CL-03_RevC',cual,zonas});
  const {P,manos,visto}=monta(d=>d.que==='respuesta'?{...VAN(),mira:true}:d.que==='respuesta_rellena'?{puntos:VAN().puntos,planos:[plano_('',0)],sin_antes:['CL-08.dwg']}
    :d.que==='respuesta_compara'?{puntos:[{...VAN().puntos[0],propone:{hecho:'Se corrigió.',porque:'lo que cambió de «CL-03_RevB» a «CL-03_RevC», zona 2'}}],planos:[plano_('pv_1',2)],sin_antes:[]}:{});
  manos.compara=cual=>{const e=new El('div');e.textContent='DIBUJO '+cual;return e};
  const t=P.tarjeta(OBS({como:'hecho'}),manos);
  t.boton('Preparar la respuesta').onclick();await pausa(10);
  assert.match(t.textContent,/Un plano ha cambiado desde el correo CL-03_RevB → CL-03_RevC/);
  assert.match(t.textContent,/De «CL-08\.dwg» no encuentro cómo estaba antes/);
  assert.ok(!visto.pedido.some(x=>x.que==='respuesta_compara'),'no usa AutoCAD sin que se lo pidan');
  t.boton('Comparar el plano').onclick();
  assert.match(t.textContent,/Comparo tus planos con AutoCAD/);
  await pausa(10);
  assert.match(t.textContent,/Lo propongo por lo que cambió de «CL-03_RevB» a «CL-03_RevC», zona 2\. Revísalo/);
  assert.equal(t.boton('Comparar el plano'),undefined);
  t.boton('Ver qué cambió').onclick();
  assert.match(t.textContent,/DIBUJO pv_1/);
  assert.ok(t.boton('Cerrar'));
});
test('Avisa de lo que va como resuelto con la lámina igual, y no lo impide',async()=>{
  let iguales={0:'No veo <b> más nueva.',1:'«CL-05.dwg» es el mismo archivo que observaron.'};
  const {P,manos,visto}=monta(d=>d.que==='respuesta'?{...VAN(),mira:true}:d.que==='respuesta_rellena'?{puntos:VAN().puntos,iguales}:d.que==='respuesta_hace'?{...VAN(),documento:'R.docx',sin_cambio:[1,2]}:{guardado:true});
  const t=P.tarjeta(OBS({como:'hecho'}),manos), ojos=()=>t.todos().filter(e=>e.className==='pe-igual'&&!e.hidden).map(e=>e.textContent.trim());
  t.boton('Preparar la respuesta').onclick();
  await pausa(15);
  assert.deepEqual(ojos().map(x=>x.slice(0,46)),['No veo <b> más nueva. Si ya lo corregiste, mir','Ojo: la observación 1 va como «Resuelta» y su '],'la que está en curso no cuenta');
  const [,dos]=t.querySelectorAll('select');dos.value='resuelta';dos.onchange();
  assert.match(ojos().at(-1),/las observaciones 1 y 2 van como «Resuelta»/);
  t.boton('Está bien así').onclick();await pausa();
  assert.deepEqual(visto.pedido.at(-1).puntos[0].quita,['igual']);
  assert.match(ojos().at(-1),/la observación 2 va/);
  iguales={};t.boton('Volver a mirar').onclick();await pausa(15);
  assert.deepEqual(ojos(),[],'ya se guardó el plano');
  t.boton('Hacer el documento').onclick();await pausa();
  assert.match(t.textContent,/Ojo: en el documento, las 1 y 2 van como «Resuelta» y su lámina sigue igual/);
});
test('Al apuntarlas, dice de qué planos ha guardado copia',()=>{
  const {P,manos}=monta(()=>({})), con=c=>P.tarjeta(OBS({como:'hecho',copias:c}),manos).textContent;
  assert.match(con(['CL-03']),/Guardé una copia de CL-03 tal como estaba al apuntarlas\. Así podré decirte qué cambió, aunque guardes encima/);
  assert.match(con(['CL-03','CL-05']),/Guardé copia de CL-03 y CL-05 tal como estaban al apuntarlas/);
  assert.match(con(['A','B','C','D','E']),/Guardé copia de A, B, C y 2 planos más tal como estaban al apuntarlas/);
  assert.doesNotMatch(con([])+con(undefined),/Guardé/);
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

test('Lo que nadie ha contestado: a quién, cuántos días y qué se puede hacer; lo de fuera, siempre como texto',async()=>{
  const {P,manos,visto}=monta(d=>d.que==='espera_fin'?{dice:'De este no te aviso más.'}:{}), hechas=[];
  Object.assign(manos,{correo:async r=>{hechas.push('correo '+r.k);if(r.k==='b')throw new Error('No contesta.')},ajusta:()=>hechas.push('ajusta')});
  const x={mas:2,sincontestar:[{k:'a',clase:'observaciones',quien:'Luis <b>',proyecto:'ID-0204 TALCA',asunto:'Obs',dias:10,n:7,carpeta:'INBOX',devuelto:false,luego_escribio:'<img src=x>'},
    {k:'b',clase:'presupuesto',quien:'Ana',proyecto:'',asunto:'Cotización',dias:1,n:8,carpeta:'INBOX',devuelto:true,luego_escribio:''}]};
  const t=P.espera(x,manos), [uno,dos]=t.querySelectorAll('li'), da=async b=>{b.onclick();await pausa()};
  assert.match(uno.textContent,/Luis <b> ID-0204 TALCA Le contestaste sus observaciones hace 10 días\. Después te escribió con otro asunto: «<img src=x>»/);
  assert.match(dos.textContent,/Ana Cotización Le contestaste por el presupuesto hace 1 día\. Te llegó un aviso de que ese correo no se pudo entregar/);
  assert.equal(t.querySelectorAll('img').length+t.querySelectorAll('b').length,2,'solo los nombres, en negrita');
  assert.match(t.textContent,/y 2 más: pregúntame/);
  await da(uno.boton('recordatorio'));await da(dos.boton('recordatorio'));
  assert.deepEqual(hechas,['correo a','correo b']);
  assert.match(t.textContent,/No contesta\./);
  await da(uno.boton('Ver su correo'));
  assert.equal(visto.ido[0].n,7);
  await da(uno.boton('Ya no espero'));
  assert.deepEqual(visto.pedido,[{que:'espera_fin',id:'a'}]);
  assert.match(uno.textContent,/De este no te aviso más/);
  assert.ok(t.boton('Cuándo te aviso'),'queda otro');
  await da(dos.boton('Ya no espero'));
  assert.equal(t.boton('Cuándo te aviso'),undefined,'ya no queda ninguno: solo «Visto»');
  await da(t.boton('Visto'));
  assert.equal(visto.quitada,1);
});

test('Otra ronda: cuántas vuelven a salir, cuáles son nuevas y cuáles ya no menciona; cada repetida lleva qué se contestó',async()=>{
  const ronda={dia:'12/12/2026',repite:{1:'Ya la observó el 12/12/2026. Pusiste «Resuelta»: <b>x</b>.'},nuevas:1,cerradas:[],calla:['CL-05: Indicar la pendiente']};
  const {P,manos}=monta();
  const t=P.tarjeta(OBS({ronda}),manos), caja=t.todos().find(e=>e.className==='pe-ronda'), [uno,dos]=t.todos().find(e=>e.className==='pe-puntos').querySelectorAll('li');
  assert.match(caja.textContent,/Ya te observaron este proyecto el 12\/12\/2026 1 vuelve a salir 1 nueva 1 que ya no menciona Lo que ya no menciona CL-05: Indicar la pendiente Que no lo nombre no quiere decir que lo apruebe/);
  assert.doesNotMatch(caja.textContent,/por buen/);
  assert.doesNotMatch(uno.textContent,/Repetida/);
  assert.match(dos.textContent,/Repetida  Ya la observó el 12\/12\/2026\. Pusiste «Resuelta»: <b>x<\/b>/);
  assert.equal(P.tarjeta(OBS(),manos).todos().some(e=>e.className==='pe-ronda'),false,'la primera ronda no dice nada');
});

test('Al preparar la respuesta, la repetida recuerda qué se contestó la otra vez',async()=>{
  const x=(i,antes)=>({i,texto:'Punto '+i,donde:'',antes,tarea:true,hecho:'',lamina:'',estado:'resuelta',quita:[],propone:{}});
  const {P,manos}=monta(d=>d.que==='respuesta'?{puntos:[x(0,''),x(1,'Ya la observó el 12/12/2026. No la apuntaste.')],planos:[],sin_antes:[],documento:'',lejos:false,usd:0,mira:false}:{});
  const t=P.tarjeta(OBS({como:'hecho',texto:'2 tareas apuntadas.',documento:'',hechas:2,apuntadas:2,lejos:false}),manos);
  t.boton('Preparar la respuesta').onclick();await pausa();
  const [uno,dos]=t.todos().find(e=>e.className==='pe-hechos').querySelectorAll('li');
  assert.doesNotMatch(uno.textContent,/Repetida/);
  assert.match(dos.textContent,/Repetida  Ya la observó el 12\/12\/2026\. No la apuntaste\./);
});

const ENT = mas => ({id:'e1',clase:'entrega',n:5,carpeta:'INBOX',quien:'Luis Ortega',direccion:'luis@x.test',asunto:'Mirador',cuando:'lun 28/12/2026 10:00',como:'listo',texto:'',frase:'¿Cuándo <b>llega</b>?',era:'',apuntada:'',va:'',
  ojo:'',plazo:'2027-01-05',proyecto:'',proyectos:['Torre Norte'],hay:false,remira:false,respuesta:'',filas:[{que:'Proyecto',dice:'No me consta en tus proyectos.',falta:true}],
  dia:{larga:'martes 5 de enero de 2027',habiles:3,pasada:false,tiene:['10:00 Visita'],mas:0},...mas});

test('Preguntan por una entrega: lo que consta, los días que quedan y el aviso de que otro pudo acordarlo',async()=>{
  const {P,manos}=monta(), t=P.tarjeta(ENT({era:'lunes 21 de diciembre de 2026'}),manos), dice=t.textContent;
  for(const x of [/Preguntan por una entrega/,/No me consta este proyecto «/,/«¿Cuándo <b>llega<\/b>\?»/,/Lo piden para el martes 5 de enero de 2027/,/Quedan 3 días hábiles, contando ese y sin descontar feriados\./,/Ese día ya tienes: 10:00 Visita\./,
    /Dicen que la entrega era para el lunes 21 de diciembre/,/No me consta en tus proyectos/,/pudo acordarlo otra persona/]) assert.match(dice,x);
  assert.equal(t.boton('Mirar en mis carpetas'),undefined);
  const s=P.tarjeta(ENT({dia:null,hay:true,proyecto:'Torre Norte',remira:true}),manos);
  assert.doesNotMatch(s.textContent,/pudo acordarlo|Lo piden para/);
  assert.ok(s.boton('Mirar en mis carpetas'));
});

test('La respuesta a quien pregunta: se pide con lo que dice la persona, se ve entera y se abre en el correo sin enviarse',async()=>{
  const {P,manos,visto}=monta(d=>d.que==='consta_escribe'?ENT({va:'escrita',respuesta:'Estimado Luis:\n\nVa el [Fecha por confirmar].',ojo:'Falta poner la fecha: la dejé marcada.',usd:.012}):ENT({como:'hecho'}));
  const t=P.tarjeta(ENT(),manos), di=t.querySelectorAll('textarea')[0];
  di.value='que va el jueves';di.oninput();
  t.boton('Preparar la respuesta').onclick();await pausa();
  assert.deepEqual(plano(visto.pedido.at(-1)),{que:'consta_escribe',id:'e1',dicho:'que va el jueves'});
  assert.match(t.textContent,/Va el \[Fecha por confirmar\]/);assert.match(t.textContent,/Falta poner la fecha/);
  assert.equal(t.querySelectorAll('textarea')[0].value,'que va el jueves','lo dicho no se pierde');
  t.boton('Abrir la respuesta').onclick();await pausa();
  assert.equal(visto.pedido.at(-1).que,'consta_abierta');
  assert.deepEqual(visto.carta.at(-1),{n:5,carpeta:'INBOX',texto:'Estimado Luis:\n\nVa el [Fecha por confirmar].'});
});

test('Elegir otro proyecto vuelve a mirar, y apuntar la entrega lleva su día',async()=>{
  const {P,manos,visto}=monta(()=>ENT({apuntada:'Tarea apuntada.'})), t=P.tarjeta(ENT(),manos), s=t.querySelectorAll('select')[0];
  t.boton('Apuntar la entrega').onclick();await pausa();
  assert.deepEqual(plano(visto.pedido.at(-1)),{que:'consta_apunta',id:'e1',para:'2027-01-05'});
  assert.equal(t.boton('Apuntar la entrega'),undefined);
  const s2=t.querySelectorAll('select')[0];s2.value='Torre Norte';s2.onchange();await pausa();
  assert.deepEqual(plano(visto.pedido.at(-1)),{que:'consta',id:'e1',proyecto:'Torre Norte'});
  assert.ok(s);
});
