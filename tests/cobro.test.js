'use strict';
// node --test tests/cobro.test.js
// La tarjeta de un pago por correo (ui/cobro.js): qué enseña en cada momento y que solo su botón registra.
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
  get textContent(){return this._t+this.hijos.map(h=>h.textContent).join(' ')}
  set textContent(v){this._t=String(v);this.hijos=[]}
  todos(){return this.hijos.flatMap(h=>[h,...h.todos()])}
  querySelectorAll(tag){return this.todos().filter(e=>e.tag===tag)}
  boton(t){return this.todos().find(e=>e.tag==='button'&&e.textContent.includes(t))}
}
function monta(contesta=()=>({})){
  const visto={ido:[],pedido:[],quitada:0,caja:null};
  const ctx={document:{createElement:t=>new El(t)},window:{LIV_COBRO_CADA:2},setTimeout,Object,String,Promise};
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../ui/cobro.js'),'utf8')+'\nthis.C=LivCobro;',ctx);
  const manos={ve:d=>visto.ido.push(plano(d)),quita:()=>visto.quitada++,pon:c=>{visto.caja=c},
    pide:async d=>{visto.pedido.push(plano(d));const r=contesta(d);if(r instanceof Error)throw r;return r}};
  return {C:ctx.C,manos,visto};
}
const LISTO=(mas={})=>({id:'a1',n:7,carpeta:'INBOX',quien:'Luis <b>',asunto:'Pago nave',como:'listo',usd:.0213,dice:{importe:'1250000',moneda:'CLP',fecha:'2026-12-23',quien_paga:'Hidrotec'},
  tablero:{id:'301',nombre:'Pagos clientes'},cuota:{id:'30001',nombre:'Nave Hidrotec',senas:'N° Cuota: 1'},otras:[{id:'30001',nombre:'Nave Hidrotec',senas:'x'},{id:'30002',nombre:'Nave Hidrotec',senas:'N° Cuota: 2'}],
  cambios:[{id:'canc',n:'Monto Cancelado',tipo:'numbers',antes:'',valor:'1250000'},{id:'est',n:'Estado Pago',tipo:'status',antes:'Pendiente',valor:'Pagado',estados:[{n:'Pendiente'},{n:'Pagado',hecho:true}]}],
  faltas:[],dudas:['Quien manda el correo no está en tus contactos.'],archivo:{nombre:'comprobante.pdf',tipo:'application/pdf',pesa:'12 KB'},...mas});

test('Lo que asoma pregunta antes de leerlo, y se puede callar',async()=>{
  const {C,manos,visto}=monta(d=>d.que==='prepara'?LISTO({como:'leyendo'}):d.que==='ver'?LISTO():{});
  const t=C.tarjeta(LISTO({como:'asoma',usd:0}),manos);
  assert.match(t.textContent,/Luis <b>/);
  assert.match(t.textContent,/no toco nada hasta que lo apruebes/);
  assert.deepEqual(visto.pedido,[]);
  t.boton('Ver el correo').onclick();
  assert.deepEqual(visto.ido,[{tema:'correo',correo:{abre:7,carpeta:'INBOX'}}]);
  t.boton('Prepararlo').onclick();
  await pausa(40);
  assert.deepEqual(visto.pedido.map(x=>x.que).slice(0,2),['prepara','ver']);
  assert.ok(t.boton('Registrarlo en Monday'),'cuando está leído se repinta sola');
  const otra=C.tarjeta(LISTO({como:'no',texto:'Es una factura por pagar.'}),manos);
  otra.boton('No avisar de este remitente').onclick();
  await pausa();
  assert.deepEqual(visto.pedido.at(-1),{que:'fuera',id:'a1',calla:true});
  assert.equal(visto.quitada,1);
});
test('De una captura no se ofrece un correo que no hay, y se ve el porcentaje del que hablan',()=>{
  const {C,manos}=monta(), captura={n:0,carpeta:'',quien:'Hidrotec',asunto:'La captura que me has mandado'};
  const t=C.tarjeta(LISTO({...captura,dice:{importe:'500000',porcentaje:'40 %'}}),manos);
  assert.match(t.textContent,/Pago en una captura/);
  assert.match(t.textContent,/Porcentaje 40 %/);
  assert.equal(t.boton('Ver el correo'),undefined);
  const no=C.tarjeta(LISTO({...captura,como:'no',texto:'Es un saludo.'}),manos);
  assert.match(no.textContent,/Ahí no veo un pago recibido/);
  assert.equal(no.boton('No avisar'),undefined);
});
test('Lo listo enseña lo de antes y lo que quedaría, recuerda el banco, y registra lo corregido',async()=>{
  const {C,manos,visto}=monta(()=>LISTO({como:'hecho',texto:'Hecho en Monday.',despues:'el reparto.'}));
  const t=C.tarjeta(LISTO({faltas:['Falta Documento']}),manos);
  for(const x of [/Importe 1\.250\.000 CLP Fecha 23\/12\/2026/,/Monto Cancelado vacío/,/Estado Pago Pendiente/,/sube «comprobante\.pdf»/,/Falta Documento/,/mira en tu banco/,/Claude 0,021 \$/])assert.match(t.textContent,x);
  t.querySelectorAll('input')[0].value='600000';
  t.boton('Registrarlo').onclick();t.boton('Registrarlo').onclick();
  await pausa();
  assert.deepEqual(visto.pedido,[{que:'hazlo',id:'a1',valores:{canc:'600000',est:'Pagado'}}],'dos clics, una vez');
  assert.match(t.textContent,/Registrado en Monday\. Hecho en Monday\. Después: el reparto\./);
  t.boton('Verlo en Monday').onclick();
  assert.deepEqual(visto.ido,[{tema:'monday',tablero:'301'}]);
});
test('Si Monday ha cambiado, se dice y se enseña al día sin registrar nada',async()=>{
  const {C,manos}=monta(d=>d.que==='hazlo'?Error('Esa fila ha cambiado. [COBRO_CAMBIO]'):LISTO({cambios:[{id:'est',n:'Estado Pago',tipo:'status',antes:'Solicitado',valor:'Pagado',estados:['Pagado']}]}));
  const t=C.tarjeta(LISTO(),manos);
  t.boton('Registrarlo').onclick();
  await pausa();
  assert.match(t.textContent,/Estado Pago Solicitado/);
  assert.match(t.textContent,/Esa fila ha cambiado\.$/);
  assert.ok(t.boton('Registrarlo'));
});
test('Sin saber de qué cuota es, se elige y conserva lo corregido',async()=>{
  const {C,manos,visto}=monta(()=>LISTO());
  const t=C.tarjeta(LISTO({como:'falta',cuota:null}),manos), s=t.querySelectorAll('select')[0];
  assert.equal(t.boton('Registrarlo'),undefined);
  s.value='30002';s.onchange();
  await pausa();
  assert.deepEqual(visto.pedido,[{que:'elige',id:'a1',cuota:'30002',valores:{}}]);
  assert.ok(t.boton('Registrarlo'));
});
test('A medias no se ofrece repetirlo',()=>{
  const {C,manos}=monta();
  const t=C.tarjeta(LISTO({como:'medias',texto:'Lo que faltaba no se ha hecho.'}),manos);
  assert.equal(t.boton('Registrarlo'),undefined);
  assert.match(t.textContent,/Lo que faltaba no se ha hecho/);
});
test('Los ajustes dicen lo que gasta y dónde se registra',async()=>{
  const D={avisa:true,sola:false,callados:['a@b.test'],tablero:null,tableros:[{id:'301',nombre:'Pagos clientes',espacio:'GELA'}],monday:true,correo:true,guia:false,pendientes:[]};
  const {C,manos,visto}=monta(()=>D);
  await C.ajustes(manos);
  const c=visto.caja, [avisa,sola]=c.querySelectorAll('input'), s=c.querySelectorAll('select')[0];
  assert.deepEqual([avisa.checked,sola.checked],[true,false]);
  assert.match(c.textContent,/sin gastar en Claude/);
  sola.checked=true;sola.onchange();await pausa();
  s.value='301';s.onchange();await pausa();
  c.boton('Volver a avisar').onclick();await pausa();
  assert.deepEqual(visto.pedido.slice(1),[{que:'cambia',sola:true},{que:'cambia',tablero:'301'},{que:'cambia',vuelve:'a@b.test'}]);
});
