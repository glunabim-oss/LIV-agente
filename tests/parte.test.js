'use strict';
// node --test tests/parte.test.js
// El resumen del día, los avisos y sus ajustes (ui/parte.js): qué enseñan, adónde llevan y cómo se callan.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const plano=x=>JSON.parse(JSON.stringify(x));
class El{
  constructor(tag){this.tag=tag;this.hijos=[];this._t='';this.className='';this.value='';this.atributos={}}
  append(...k){for(const x of k){const e=typeof x==='string'?Object.assign(new El('#'),{_t:x}):x;e.padre=this;this.hijos.push(e)}}
  prepend(...k){for(const x of k)x.padre=this;this.hijos.unshift(...k)}
  replaceChildren(...k){this.hijos=[];this.append(...k)}
  remove(){this.padre.hijos=this.padre.hijos.filter(h=>h!==this)}
  setAttribute(n,v){this.atributos[n]=v}
  get textContent(){return this._t+this.hijos.map(h=>h.textContent).join(' ')}
  set textContent(v){this._t=String(v);this.hijos=[]}
  todos(){return this.hijos.flatMap(h=>[h,...h.todos()])}
  boton(t){return this.todos().find(e=>e.tag==='button'&&e.textContent.includes(t))}
}
function monta({permiso='granted',delante=true,contesta=()=>({})}={}){
  const visto={ido:[],pedido:[],quitada:0,ajustes:0,notas:[],caja:null,ensenado:[]};
  class Notification{constructor(t,o){visto.notas.push(o.body);visto.nota=Object.assign(this,{t,tag:o.tag})}close(){}static permission=permiso;static async requestPermission(){visto.pidioPermiso=true}}
  const ctx={document:{createElement:t=>new El(t),hidden:!delante,hasFocus:()=>delante},window:{focus(){}},Notification,String,Number,Math,Set,Object,Promise};
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../ui/parte.js'),'utf8')+'\nthis.P=LivParte;',ctx);
  const manos={ve:d=>visto.ido.push(plano(d)),quita:()=>visto.quitada++,ajusta:()=>visto.ajustes++,pon:c=>{visto.caja=c},ensena:d=>visto.ensenado.push(d),
    pide:async d=>{visto.pedido.push(plano(d));const r=contesta(d);if(r instanceof Error)throw r;return r}};
  return {P:ctx.P,manos,visto};
}
const R=(mas={})=>({dia:'lunes 28 de diciembre',hola:'Buenos días',tiempo:'14° a 27°, despejado',hoy:[{hora:'10:00',texto:'llamada <b>',clase:'cita',va:{tema:'agenda',dia:'2026-12-28'}}],hoy_mas:0,
  ojo:[{texto:'«Nave» se entrega mañana',tipo:'entrega',va:{tema:'proyectos',proyecto_n:2}}],ojo_mas:2,cifras:[{n:4,t:'atrasadas en Monday',cambia:3,va:{tema:'monday'}}],primero:'',...mas});
const X=(mas={})=>({asuntos:[{clave:'a',tipo:'monday_sin',texto:'«T1» vence hoy y no la lleva nadie',va:{tema:'monday',tablero:'7'}}],mas:0,texto:'x',...mas});

test('El resumen enseña el día, y cada renglón lleva a su sitio',()=>{
  const {P,manos,visto}=monta();
  const t=P.resumen(R(),manos);
  assert.match(t.textContent,/Buenos días Lunes 28 de diciembre · 14° a 27°, despejado Visto Hoy 10:00 Llamada <b> Ojo con «Nave» se entrega mañana y 2 más/);
  assert.match(t.textContent,/4 atrasadas en Monday 3 más en 7 días/);
  t.boton('Nave').onclick();t.boton('atrasadas').onclick();t.boton('Qué te cuento').onclick();t.boton('Visto').onclick();
  assert.deepEqual(visto.ido,[{tema:'proyectos',proyecto_n:2},{tema:'monday'}]);
  assert.deepEqual([visto.ajustes,visto.quitada],[1,1]);
});
test('Un día sin citas lo dice',()=>{
  const {P,manos}=monta();
  assert.match(P.resumen(R({hoy:[],cifras:[]}),manos).textContent,/Hoy no tienes citas ni tareas con fecha/);
});
test('Un aviso se puede dejar para mañana, o callar los de esa clase',async()=>{
  const {P,manos,visto}=monta();
  await P.ojo(X(),manos).boton('mañana').onclick();
  assert.deepEqual(visto.pedido,[{que:'luego',claves:['a']}]);
  assert.equal(visto.quitada,1);
  const t=P.ojo(X(),manos);
  await t.boton('No avisar de esto').onclick();
  assert.deepEqual(visto.pedido.at(-1),{que:'cambia',calla:'monday_sin'});
  assert.match(t.textContent,/Se vuelve a encender en Ajustes/);
});
test('Con cosas de varias clases no ofrece callar una a ciegas; y si falla, lo dice y sigue ahí',async()=>{
  const {P,manos,visto}=monta({contesta:()=>new Error('No se puede. [X_Y]')});
  const dos=X({mas:4});dos.asuntos.push({...dos.asuntos[0],clave:'b',tipo:'entrega'});
  const t=P.ojo(dos,manos);
  assert.equal(t.boton('No avisar de esto'),undefined);
  assert.match(t.textContent,/y 4 más/);
  await t.boton('mañana').onclick();
  assert.match(t.textContent,/No se puede\.$/);
  assert.equal(visto.quitada,0);
});
test('La notificación de Windows, solo con permiso y si LIV no está delante',async()=>{
  assert.equal(monta().P.fuera('hola'),false);
  assert.equal(monta({permiso:'default',delante:false}).P.fuera('hola'),false);
  const m=monta({delante:false});
  assert.equal(m.P.fuera('hola'),true);
  assert.deepEqual(m.visto.notas,['hola']);
  const p=monta({permiso:'default'}),t=p.P.resumen(R(),p.manos);
  await t.boton('aunque no te tenga delante').onclick();
  assert.ok(p.visto.pidioPermiso);
  assert.equal(t.boton('aunque no te tenga delante'),undefined);
  assert.equal(p.P.resumen(R(),monta({permiso:'denied'}).manos)===undefined,false);
});
test('Los ajustes cambian una cosa cada vez, y dicen si algo no vale',async()=>{
  const D={resumen:true,avisos:true,hora:'08:00',hasta:'19:00',cierre:true,cierre_hora:'18:30',dias:[0,1,2,3,4],tope:3,callados:['monday'],pausa:'2027-01-04',rutina:true,tipos:[{t:'tarea',n:'Tareas tuyas'},{t:'monday',n:'Tareas de Monday'}]};
  const {P,manos,visto}=monta({contesta:d=>d.hora?new Error('No entiendo esa hora. [H_I]'):d.que==='ver'?{ver:R()}:D});
  await P.ajustes(manos);
  const caja=visto.caja,casillas=()=>caja.todos().filter(e=>e.type==='checkbox');
  assert.deepEqual(casillas().map(c=>c.checked),[true,true,true,true,false]);
  assert.match(caja.textContent,/Ya tienes una rutina/);
  assert.match(caja.textContent,/En pausa hasta el 4\/1\/2027/);
  const de=async hace=>{hace();await new Promise(r=>setImmediate(r));return visto.pedido.at(-1)};
  assert.deepEqual(await de(()=>{const c=casillas()[0];c.checked=false;c.onchange()}),{que:'cambia',resumen:false});
  assert.deepEqual(await de(()=>{const c=casillas()[2];c.checked=false;c.onchange()}),{que:'cambia',cierre:false});
  assert.deepEqual(await de(()=>{const c=casillas()[4];c.checked=true;c.onchange()}),{que:'cambia',vuelve:'monday'});
  assert.deepEqual(await de(()=>caja.todos().find(e=>e.ariaLabel==='sábado').onclick()),{que:'cambia',dias:[0,1,2,3,4,5]});
  assert.deepEqual(await de(()=>caja.boton('Volver a avisarme').onclick()),{que:'cambia',pausa:''});
  await de(()=>{const h=caja.todos().find(e=>e.type==='time');h.value='07:00';h.onchange()});
  assert.match(caja.textContent,/No entiendo esa hora\.$/);
  await caja.boton('Ver el resumen').onclick();
  assert.equal(visto.ensenado.length,1);
});
test('Una notificación puede llevar su título y abrir lo suyo al pulsarla, y no reemplaza a las demás',()=>{
  const {P,visto}=monta({delante:false});let abre=0;
  assert.equal(P.fuera('Marta: Nave',{titulo:'Correo para Acme',tag:'liv-correo',abre:()=>abre++}),true);
  assert.deepEqual([visto.nota.t,visto.nota.tag],['Correo para Acme','liv-correo']);
  visto.nota.onclick();assert.equal(abre,1);
  P.fuera('Recordatorio');assert.deepEqual([visto.nota.t,visto.nota.tag],['LIV','liv']);visto.nota.onclick();
  assert.equal(abre,1);
});
