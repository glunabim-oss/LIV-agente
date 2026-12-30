'use strict';
// node --test tests/programa.test.js
// La versión y la copia de seguridad (ui/programa.js): qué ofrece según haya, y que lo que cambia los datos pide dos clics.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const plano=x=>JSON.parse(JSON.stringify(x));
class El{
  constructor(tag){this.tag=tag;this.hijos=[];this._t='';this.className='';this.value='';this.disabled=false}
  append(...k){this.hijos.push(...k);if(this.tag==='select'&&!this.value)this.value=k[0].value}
  replaceChildren(...k){this.hijos=[...k]}
  setAttribute(){}
  get textContent(){return this._t+this.hijos.map(h=>h.textContent).join(' ')}
  set textContent(v){this._t=String(v)}
  todos(){return this.hijos.flatMap(h=>[h,...h.todos()])}
}
const PROG=(mas={})=>({version:'0.46.0',se_puede:true,nueva:null,mirado:Date.now()/1000-60,va:'',mal:'',anterior:'',...mas});
const COP=(mas={})=>({carpeta:'C:\\\\Copias',en_nube:true,mal:'',ultima:Date.now()/1000,copias:[{nombre:'LIV PC 2026-12-27.zip',cuando:Date.now()/1000},{nombre:'LIV PC 2026-12-26.zip',cuando:Date.now()/1000-86400}],...mas});
async function abre(programa,copia,contesta){
  const pedido=[], reinicios=[];let caja=null;
  const relojes=[];const ctx={document:{createElement:t=>new El(t)},setTimeout:f=>relojes.push(f),clearTimeout(){},Date,Math,String,Object,Promise};
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../ui/programa.js'),'utf8')+'\nthis.P=LivPrograma;',ctx);
  await ctx.P.pinta({pon:c=>{caja=c},reinicia:()=>reinicios.push(1),pide:async d=>{pedido.push(plano(d));const r=contesta&&d.que?contesta(d):null;if(r instanceof Error)throw r;return r||{programa,copia,reinicia:false}}});
  const boton=t=>caja.todos().find(e=>e.tag==='button'&&e.textContent.includes(t));
  return {caja,pedido,reinicios,boton,relojes};
}

test('Al día: lo dice, y deja mirar otra vez',async()=>{
  const v=await abre(PROG(),COP());
  assert.match(v.caja.textContent,/Tienes la última\. Lo he mirado hoy/);
  assert.equal(v.boton('Instalar'),undefined);
  await v.boton('Mirar ahora').onclick();
  assert.deepEqual(v.pedido.at(-1),{que:'mira'});
});
test('Con una versión nueva dice cuál es y qué trae, y un clic la instala y reinicia',async()=>{
  const v=await abre(PROG({nueva:{version:'0.47.0',titulo:'Avisos <b>'}}),COP(),d=>({programa:PROG(),copia:COP(),reinicia:d.que==='instala'}));
  assert.match(v.caja.textContent,/0\.47\.0 Avisos <b>/);
  await v.boton('Instalar y reiniciar').onclick();
  assert.deepEqual(v.pedido.at(-1),{que:'instala'});
  assert.equal(v.reinicios.length,1);
});
test('Si falla, lo dice sin el código y se puede repetir',async()=>{
  const v=await abre(PROG({nueva:{version:'0.47.0',titulo:'x'}}),COP(),()=>new Error('Tengo un encargo en marcha. [OCUPADA]'));
  await v.boton('Instalar').onclick();
  assert.match(v.caja.textContent,/Tengo un encargo en marcha\.$/);
  assert.equal(v.boton('Instalar').disabled,false);
  assert.equal(v.reinicios.length,0);
});
test('Las averías solo salen si las hay, y su informe se abre con un clic',async()=>{
  const sin=await abre(PROG(),COP());
  assert.doesNotMatch(sin.caja.textContent,/Averías/);
  const con={programa:PROG(),copia:COP(),averias:{cuantas:2,ultima:'2026-12-28 21:07:33'}};
  const v=await abre(PROG(),COP(),d=>con);
  await v.boton('Mirar ahora').onclick();
  assert.match(v.caja.textContent,/Hay 2 apuntadas\. La última, del 28\/12 a las 21:07\./);
  await v.boton('Abrir el informe').onclick();
  assert.deepEqual(v.pedido.at(-1),{que:'averias'});
});
test('Volver atrás y recuperar una copia piden dos clics',async()=>{
  const v=await abre(PROG({anterior:'0.45.0'}),COP(),()=>({programa:PROG(),copia:COP(),reinicia:true}));
  v.boton('Volver a la 0.45.0').onclick();
  assert.equal(v.pedido.length,1);
  const lista=v.caja.todos().find(e=>e.tag==='select');
  lista.value='LIV PC 2026-12-26.zip';lista.onchange();
  assert.ok(v.boton('Volver a la 0.45.0'),'al hacer otra cosa, el primer clic se olvida');
  v.boton('Recuperar esta').onclick();
  assert.equal(v.pedido.length,1);
  await v.boton('Pulsa otra vez: cambio').onclick();
  assert.deepEqual(v.pedido.at(-1),{que:'recupera',nombre:'LIV PC 2026-12-26.zip'});
  assert.equal(v.reinicios.length,1);
});
test('Dice la verdad de dónde está la copia y de lo que no se ha podido',async()=>{
  assert.match((await abre(PROG(),COP())).caja.textContent,/OneDrive: si falla este disco, sigue ahí/);
  const v=await abre(PROG({se_puede:false}),COP({en_nube:false,mal:'No he podido guardar la copia.',copias:[]}));
  assert.match(v.caja.textContent,/en este mismo disco/);
  assert.match(v.caja.textContent,/No he podido guardar la copia/);
  assert.match(v.caja.textContent,/no puede actualizarse sola/);
  assert.equal(v.boton('Mirar ahora'),undefined);
  assert.equal(v.boton('Recuperar'),undefined);
});

const ROTO=(mas={})=>({nombre:'TAREAS',que:'tus tareas',espera:true,aparte:'tareas 2026-12-28 070000.json',cuando:Date.now()/1000,copia:Date.now()/1000-86400,...mas});
test('Un archivo dañado: dice cuál, de cuándo es la copia, y los dos caminos piden dos clics',async()=>{
  const v=await abre(PROG(),COP({danados:[ROTO()]}),()=>({programa:PROG(),copia:COP({danados:[]}),reinicia:false}));
  assert.match(v.caja.textContent,/El archivo con tus tareas está dañado/);
  assert.match(v.caja.textContent,/No escribo en él hasta que elijas/);
  v.boton('Empezar de cero').onclick();
  assert.equal(v.pedido.length,1,'un clic no borra nada');
  v.boton('Recuperar la copia de ayer a las').onclick();
  assert.ok(v.boton('Empezar de cero'),'el primer clic del otro se olvida');
  await v.boton('Pulsa otra vez: lo que cambiaste').onclick();
  assert.deepEqual(v.pedido.at(-1),{que:'dano_copia',nombre:'TAREAS'});
  assert.match(v.caja.textContent,/Recuperado\./);
  assert.doesNotMatch(v.caja.textContent,/Datos dañados/);
  assert.equal(v.reinicios.length,0,'no hace falta reiniciar');
});
test('Sin copia buena no la ofrece, y lo que se rehace solo dice qué hay que volver a poner',async()=>{
  const v=await abre(PROG(),COP({danados:[ROTO({copia:0}),ROTO({nombre:'CORREO',que:'tu cuenta de correo',espera:false,copia:0})]}));
  assert.equal(v.boton('Recuperar la copia de'),undefined);
  assert.match(v.caja.textContent,/No tengo ninguna copia buena de esto/);
  assert.match(v.caja.textContent,/Lo he apartado y sigo sin él\. Pon otra vez tu cuenta/);
  await v.boton('Seguir así').onclick();
  assert.deepEqual(v.pedido.at(-1),{que:'dano_cero',nombre:'CORREO'});
  await v.boton('Abrir la carpeta de los originales').onclick();
  assert.deepEqual(v.pedido.at(-1),{que:'dano_carpeta'});
});
test('Lo que quedó a medias no se recupera de una copia: se dice qué era, se mira y se sigue',async()=>{
  const v=await abre(PROG(),COP({danados:[ROTO({nombre:'POR_ACABAR',que:'lo que se quedó a medias de guardar',copia:0,medias:['La reunión «Obra <1>»: pasarla a otro proyecto, con sus tareas.']})]}));
  assert.match(v.caja.textContent,/puede haber quedado a medias.*La reunión «Obra <1>»: pasarla a otro proyecto/);
  assert.match(v.caja.textContent,/puedo leer tus reuniones y proyectos, pero no cambiarlos/);
  assert.equal(v.boton('Recuperar la copia de'),undefined);
  assert.equal(v.boton('Empezar de cero'),undefined);
  v.boton('Ya lo he mirado').onclick();
  await v.boton('Pulsa otra vez: sigo').onclick();
  assert.deepEqual(v.pedido.at(-1),{que:'dano_cero',nombre:'POR_ACABAR'});
  const w=await abre(PROG(),COP({danados:[ROTO({nombre:'POR_ACABAR',que:'x',copia:0,medias:[]})]}));
  assert.match(w.caja.textContent,/Ya no se lee qué era/);
});

test('En el servidor también se mira y se pone la nueva, sin ofrecer lo que allí no se puede',async()=>{
  const v=await abre(PROG({solo:true,se_puede:false,anterior:'1.5.0',nueva:{version:'1.5.2',titulo:'x'}}),COP(),d=>({programa:PROG(),copia:COP(),reinicia:d.que==='instala'}));
  assert.match(v.caja.textContent,/Después te pide el PIN/);
  assert.ok(v.boton('Mirar ahora'));assert.equal(v.boton('Volver a la'),undefined);
  await v.boton('Instalar y reiniciar').onclick();
  assert.deepEqual([v.pedido.at(-1),v.reinicios.length],[{que:'instala'},1]);
});

test('Pedida con un trabajo en marcha, dice que espera y no ofrece pedirla otra vez',async()=>{
  const nueva={version:'1.5.3',titulo:'x'};
  const v=await abre(PROG({nueva}),COP(),()=>({programa:PROG({nueva,espera:true,por:['un pago <b>, desde hace 12 min','lo que me has pedido']}),copia:COP(),reinicia:false}));
  assert.equal(v.relojes.length,0);
  await v.boton('Instalar y reiniciar').onclick();
  assert.match(v.caja.textContent,/Me reinicio en cuanto acabe: un pago <b>, desde hace 12 min; lo que me has pedido\./);
  assert.deepEqual([v.boton('Instalar y reiniciar'),v.reinicios.length],[undefined,0]);
  const van=v.pedido.length;
  await v.relojes.at(-1)();
  assert.equal(v.pedido.length,van,'con Ajustes cerrado ya no pregunta');
  v.caja.isConnected=true;
  await v.relojes.at(-1)();
  assert.deepEqual(v.pedido.slice(van),[{}],'a la vista, lo mira otra vez');
});
