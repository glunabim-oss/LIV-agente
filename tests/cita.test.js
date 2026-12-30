'use strict';
const test=require('node:test'), assert=require('node:assert/strict'), vm=require('node:vm'), fs=require('node:fs'), path=require('node:path');
const codigo=fs.readFileSync(path.join(__dirname,'..','ui','cita.js'),'utf8'), pagina=fs.readFileSync(path.join(__dirname,'..','ui','index.html'),'utf8');

class El{
  constructor(tag){this.tag=tag;this.children=[];this.style={};this.className='';this.attrs={};this.dataset={};this._t='';this.hidden=false;this.value='';this.disabled=false;this.open=false}
  set textContent(t){this._t=String(t);this.children=[]} get textContent(){return this._t+this.children.map(x=>typeof x==='string'?x:x.textContent).join('')}
  append(...h){for(const x of h){if(typeof x!=='string')x.parentNode=this;this.children.push(x)}}
  replaceChildren(...h){this.children=[];this._t='';this.append(...h)}
  remove(){this.parentNode.children=this.parentNode.children.filter(x=>x!==this)}
  setAttribute(k,v){this.attrs[k]=v} focus(){} showModal(){this.open=true} close(){this.open=false;if(this.onclose)this.onclose()}
  todos(){return [this,...this.children.flatMap(x=>typeof x==='string'?[]:x.todos())]}
  querySelectorAll(t){return this.todos().filter(x=>x!==this&&x.tag===t)}
  boton(t){return this.todos().find(x=>x.tag==='button'&&x.textContent.startsWith(t))}
  clase(c){return this.todos().filter(x=>x.className.split(' ').includes(c))}
}
const plano=x=>JSON.parse(JSON.stringify(x)), espera=()=>new Promise(r=>setTimeout(r,2));
const FICHA=(mas={})=>({clase:'cita',n:3,dia:'2026-12-30',hora:'16:00',titulo:'Entregar <b>planos</b>',notas:'',lugar:'',entrega:true,cuando:'miércoles 30 de diciembre (hoy), a las 16:00',dura:60,avisa:10,personal:false,
  repite:'',hecha:false,pasada:false,movida:0,pasos:[],proyecto:{nombre:'Torre Norte',n:2},trabajo:{id:'t_1',titulo:'Planos del nivel 2',avance:'Van listos.'},suena:'',calendario:true,...mas});
const X=(mas={})=>({clase:'tarea',n:7,de:'2026-12-30',dia:'2026-12-30',hora:'',titulo:'Mandar acta',proyecto:'',entrega:false,personal:false,movida:0,a:'',...mas});
const BAL=(mas={})=>({tramo:'dia',dia:'2026-12-30',desde:'2026-12-30',hasta:'2026-12-30',hoy:'2026-12-30',titulo:'Hoy, miércoles 30 de diciembre',cumplido:[],sin_hacer:[],sin_marcar:[],postergado:[],queda:[],atrasadas:0,dias:[],...mas});
function monta(contesta=()=>({ficha:FICHA(),dice:''})){
  const ids={}, hecho=[], pedidos=[];
  for(const id of ['citaHoja','citaDentro','citaAvisos','balHoja','balDentro','balTitulo','balDice','balCierra','balTramos','balAntes','balHoy','balDespues','agBalance']){assert.ok(pagina.includes('id="'+id+'"'),id);ids[id]=new El('div')}
  ids.citaAvisos.hidden=true;
  for(const t of ['dia','semana']){const b=new El('button');b.dataset.tramo=t;ids.balTramos.append(b)}
  const c=vm.createContext({document:{getElementById:id=>ids[id],createElement:t=>new El(t)}});
  vm.runInContext(codigo+'\nthis.L=LivCita',c);
  c.L.arranca({pide:async d=>{pedidos.push(plano(d));const r=await contesta(plano(d));if(r instanceof Error)throw r;return r},cambia:()=>hecho.push('cambia'),chat:id=>hecho.push(['chat',id]),obra:o=>hecho.push(['obra',o.n]),
    edita:t=>hecho.push(['edita',t.n]),calendario:n=>hecho.push(['calendario',n]),dice:(t,b)=>hecho.push(['dice',t,b])});
  return {L:c.L,ids,hecho,pedidos};
}

test('La ficha lleva al trabajo donde se pidió y a su proyecto, y lo que escriben otros sale como texto',async()=>{
  const v=monta();
  assert.equal(await v.L.abre({clase:'cita',n:3,dia:'2026-12-30'}),true);
  assert.deepEqual(v.pedidos,[{clase:'cita',n:3,dia:'2026-12-30',que:'ver'}]);
  const d=v.ids.citaDentro;
  assert.equal(v.ids.citaHoja.open,true);
  assert.match(d.textContent,/Entregar <b>planos<\/b>.*Planos del nivel 2.*Van listos/);
  d.clase('ct-trabajo')[0].onclick();
  assert.deepEqual([v.hecho,v.ids.citaHoja.open],[[['chat','t_1']],false]);
  await v.L.abre({clase:'cita',n:3});d.clase('ct-obra')[0].onclick();
  await v.L.abre({clase:'cita',n:3});d.boton('Pasarla a Outlook').onclick();
  assert.deepEqual(v.hecho.slice(1),[['obra',2],['calendario',3]]);
});
test('Se completa, se deshace y se posterga desde la ficha; si no se puede, lo dice ahí',async()=>{
  let sale=FICHA({hecha:true}), v=monta(d=>d.que==='ver'?{ficha:FICHA()}:sale instanceof Error?sale:{ficha:sale});
  await v.L.abre({clase:'cita',n:3});
  const d=v.ids.citaDentro;
  d.boton('Completada').onclick();await espera();
  assert.deepEqual([v.pedidos.at(-1).que,d.boton('Postergar'),!!d.boton('No estaba hecha')],['hecha',undefined,true]);
  assert.match(d.textContent,/✓ Completada/);
  await v.L.abre({clase:'cita',n:3});
  assert.equal(d.clase('ct-pospon')[0].hidden,true);d.boton('Postergar').onclick();assert.equal(d.clase('ct-pospon')[0].hidden,false);
  sale=new Error('Ese momento ya ha pasado. [AGENDA_POSTERGAR]');
  const otro=d.clase('ct-otro')[0];[otro.children[0].value,otro.children[1].value]=['2026-12-31','09:30'];
  otro.onsubmit({preventDefault(){}});await espera();
  assert.deepEqual(v.pedidos.at(-1),{clase:'cita',n:3,dia:'2026-12-30',que:'pospon',como:'otro',para:'2026-12-31',hora:'09:30'});
  assert.equal(d.clase('ct-dice')[0].textContent,'Ese momento ya ha pasado.');
});
test('Cambiarla es un formulario suyo; borrarla se puede deshacer, y una tarea se cambia en la suya',async()=>{
  const v=monta(d=>d.que==='quita'?{quitada:true}:{ficha:FICHA(d.clase==='tarea'?{clase:'tarea',n:7,tarea:{n:7}}:{})}), d=v.ids.citaDentro;
  await v.L.abre({clase:'cita',n:3});d.boton('Cambiar').onclick();
  const f=d.todos().find(x=>x.tag==='form'), texto=f.todos().find(x=>x.maxLength===200);
  texto.value='Entregar todo';await f.onsubmit({preventDefault(){}});
  assert.deepEqual(plano(v.pedidos.at(-1).lo),{titulo:'Entregar todo',dia:'2026-12-30',hora:'16:00',dura:'60',avisa:10,lugar:'',notas:'',entrega:true,personal:false});
  d.boton('Borrar').onclick();await espera();
  const [,dicho,botones]=v.hecho.at(-1);
  assert.deepEqual([v.pedidos.at(-1).que,v.pedidos.at(-1).solo,v.ids.citaHoja.open],['quita',false,false]);assert.match(dicho,/^Borrada: «Entregar/);
  await botones[0].hace();assert.equal(v.pedidos.at(-1).que,'devuelve');
  await v.L.abre({clase:'tarea',n:7});assert.equal(d.boton('Borrar'),undefined);
  d.boton('Cambiar').onclick();assert.deepEqual(v.hecho.at(-1),['edita',7]);
});
test('El aviso se queda hasta que se contesta: completada, o para más tarde',async()=>{
  const v=monta(()=>({ficha:null})), caja=v.ids.citaAvisos, cita={n:3,dia:'2026-12-30',hora:'16:00',titulo:'Entregar planos',entrega:true};
  assert.equal(v.L.avisa({texto:'x',cita:true}),false,'de una LIV anterior: se lee, sin tarjeta');
  assert.equal(v.L.avisa({texto:'En 10 minutos: Entregar planos.',cita}),true);
  assert.equal(v.L.avisa({texto:'Recordatorio.',tarea:7,cual:{dia:'',hora:'',titulo:'Mandar acta'}}),true);
  v.L.avisa({texto:'Ahora: Entregar planos.',cita});
  assert.deepEqual([caja.hidden,caja.children.length],[false,2],'la misma no sale dos veces');
  const [tarea,entrega]=caja.children;
  assert.match(entrega.textContent,/Entrega.*16:00.*Entregar planos.*Ahora/);
  assert.deepEqual(tarea.clase('ct-pospon')[0].querySelectorAll('button').slice(0,3).map(b=>b.textContent),['En 10 minutos','En 1 hora','Mañana']);
  entrega.boton('En 10 minutos').onclick();await espera();
  assert.deepEqual(v.pedidos.at(-1),{clase:'cita',n:3,dia:'2026-12-30',que:'pospon',como:'10'});
  tarea.boton('Completada').onclick();await espera();
  assert.deepEqual([v.pedidos.at(-1),caja.children.length,caja.hidden],[{clase:'tarea',n:7,dia:'',que:'hecha'},0,true]);
});
test('Lo que ya se contestó en otro aparato se quita solo, sin preguntar a cada latido; y un fallo deja la tarjeta',async()=>{
  let siguen=[true,false];
  const v=monta(d=>d.que==='siguen'?{siguen}:new Error('No llego a LIV.')), caja=v.ids.citaAvisos;
  for(const n of [1,2])v.L.avisa({texto:'x',cita:{n,dia:'2026-12-30',hora:'16:00',titulo:'Cita '+n}});
  await v.L.repasa(1e6);await v.L.repasa(1e6+5000);
  assert.deepEqual([v.pedidos.length,caja.children.length],[1,1]);
  caja.children[0].boton('Completada').onclick();await espera();
  assert.equal(caja.children.length,1);assert.match(caja.children[0].textContent,/No llego a LIV/);assert.equal(caja.children[0].boton('Completada').disabled,false);
});
test('La ficha abierta se pone al día si se contesta en otro aparato, y no tapa lo que se va a ver; lo que se escribe no se pierde',async()=>{
  let hecha=false,esta=true;
  const v=monta(d=>d.que==='siguen'?{siguen:d.son.map(()=>!hecha)}:esta?{ficha:FICHA({hecha})}:new Error('Esa cita ya no está.')), d=v.ids.citaDentro;
  await v.L.abre({clase:'cita',n:3});
  await v.L.repasa(1e6);assert.ok(d.boton('Completada'));
  hecha=true;await v.L.repasa(2e6);
  assert.match(d.textContent,/✓ Completada/);
  const van=v.pedidos.length;await v.L.repasa(3e6);assert.equal(v.pedidos.length,van,'cumplida, ya no se pregunta');
  v.L.aparta();assert.equal(v.ids.citaHoja.open,false);
  hecha=false;await v.L.abre({clase:'cita',n:3});d.boton('Cambiar').onclick();
  v.L.aparta();assert.equal(v.ids.citaHoja.open,true,'lo que está escribiendo sigue');
  await v.L.abre({clase:'cita',n:3});hecha=true;esta=false;await v.L.repasa(4e6);
  assert.equal(v.ids.citaHoja.open,false,'borrada en otro sitio');
});
test('El balance del día: cuántas, cuáles y qué hacer con las que faltan',async()=>{
  const b=BAL({cumplido:[X({n:1,titulo:'Llamar'})],postergado:[X({n:2,titulo:'Visita',a:'mañana a las 10:00',movida:1})],sin_hacer:[X()],atrasadas:2});
  const v=monta(()=>b), d=v.ids.balDentro;
  await v.L.balance('dia');
  assert.match(d.textContent,/^1cumplida de 3/);assert.match(d.textContent,/1 postergada1 sin hacer/);assert.match(d.textContent,/ahora, mañana a las 10:00/);assert.match(d.textContent,/2 tareas atrasadas/);
  const boton=d.boton('Para mañana');
  await boton.onclick({currentTarget:boton,target:boton});await espera();
  assert.ok(v.pedidos.some(p=>p.que==='pospon'&&p.como==='manana'&&p.n===7));
  assert.equal(v.pedidos.at(-1).que,'balance','se vuelve a contar');
});
test('El de la semana enseña sus siete días, y un clic en uno lo abre; atrás y adelante van de siete en siete',async()=>{
  const dias=['28','29','30','31'].map(n=>({dia:'2026-12-'+n,corto:'x',cumplido:n==='30'?2:0,sin_hacer:n==='29'?1:0,sin_marcar:0,postergado:0,queda:0}));
  const v=monta(p=>BAL({tramo:p.tramo,dias,cumplido:[X(),X()],sin_hacer:[X()]})), d=v.ids.balDentro;
  await v.L.balance('semana','2026-12-30');
  const cols=d.clase('ct-dias')[0].children;
  assert.deepEqual(cols.map(c=>c.children[1].textContent),['–','0/1','2/2','–']);
  assert.match(cols[2].title,/2 cumplidas/);
  await v.ids.balAntes.onclick();assert.deepEqual([v.pedidos.at(-1).tramo,v.pedidos.at(-1).dia],['semana','2026-12-23']);
  await cols[1].onclick();assert.deepEqual([v.pedidos.at(-1).tramo,v.pedidos.at(-1).dia],['dia','2026-12-29']);
});
test('En la agenda se distingue lo cumplido, lo postergado y lo que falta; de una reunión pasada no se afirma',()=>{
  const v=monta(), m=x=>v.L.marca({clase:'cita',pasada:false,hecha:false,movida:0,entrega:false,...x});
  assert.deepEqual([m({}),m({hecha:true,movida:1,pasada:true}),m({pasada:true}),m({pasada:true,entrega:true}),m({clase:'tarea',pasada:true})],['',' ct-hecha ct-movida','',' ct-tarde',' ct-tarde']);
  v.L.cifras({cumplido:3,postergado:0,sin_hacer:1,sin_marcar:2,queda:4});
  assert.equal(v.ids.agBalance.textContent,'Cómo va✓ 3! 1');assert.match(v.ids.agBalance.title,/3 cumplidas, 1 sin hacer/);
  assert.deepEqual(plano(v.L.menu({clase:'cita',n:3,hecha:false})).map(x=>x[0]),['Abrir','Completada','Dejarla para mañana']);
  assert.deepEqual(plano(v.L.menu({clase:'cita',n:3,hecha:true})).map(x=>x[0]),['Abrir','No estaba hecha']);
});
