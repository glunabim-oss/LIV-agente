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
test('El proyecto se propone, y solo viaja si la persona lo cambia',async()=>{
  const obras=[{n:1,nombre:'Nave Hidrotec'},{n:2,nombre:'Torre <Norte>'}];
  const {C,manos,visto}=monta(d=>LISTO({como:d.que==='hazlo'?'hecho':'listo',obras,obra:d.obra===undefined?1:d.obra}));
  const t=C.tarjeta(LISTO({obras,obra:1}),manos), cual=()=>t.querySelectorAll('select').find(s=>s.hijos.some(o=>o.textContent==='De ninguno'));
  assert.equal(cual().value,'1');
  assert.match(t.textContent,/Torre <Norte>/);
  cual().value='2';cual().onchange();
  assert.deepEqual(visto.pedido,[],'sin registrar, no se guarda nada aún');
  t.boton('Registrarlo').onclick();
  await pausa();
  assert.deepEqual(visto.pedido.at(-1),{que:'hazlo',id:'a1',valores:{canc:'1250000',est:'Pagado'},obra:2});
  cual().value='0';cual().onchange();
  await pausa();
  assert.deepEqual(visto.pedido.at(-1),{que:'obra',id:'a1',obra:0},'ya registrado, cambia al momento');
  assert.equal(C.tarjeta(LISTO({obras:[]}),manos).textContent.includes('De ninguno'),false);
});
test('A medias se vuelve a mirar, y luego se ofrece solo lo que falta',async()=>{
  const resto=LISTO({resto:true,subido:true,texto:'En Monday falta algo: «Estado Pago» pone «Pendiente».',cambios:[{id:'est',n:'Estado Pago',tipo:'status',antes:'Pendiente',valor:'Pagado',estados:['Pagado']}]});
  const {C,manos,visto}=monta(()=>resto);
  const t=C.tarjeta(LISTO({como:'medias',texto:'x'}),manos);
  t.boton('Volver a mirarlo').onclick();
  await pausa();
  assert.deepEqual(visto.pedido,[{que:'mira',id:'a1'}]);
  assert.match(t.textContent,/Este pago se empezó a registrar\. En Monday falta algo/);
  assert.doesNotMatch(t.textContent,/sube «comprobante/,'ya está subido');
  assert.equal(t.querySelectorAll('select').length,1,'la cuota ya no se elige');
  assert.ok(t.boton('Registrar lo que falta')&&t.boton('Dejarlo así')&&!t.boton('Descartar'));
});
test('Lo que LIV no sabe comparar lo cierra la persona, y solo entonces se le ofrece',async()=>{
  const {C,manos,visto}=monta(()=>LISTO({como:'hecho',texto:'Está en Monday.',a_mirar:[]}));
  const t=C.tarjeta(LISTO({como:'medias',texto:'No sé comparar «Medio»: míralo tú.',a_mirar:['Medio']}),manos);
  t.boton('Lo he mirado y está bien').onclick();
  await pausa();
  assert.deepEqual(visto.pedido,[{que:'visto',id:'a1'}]);
  assert.match(t.textContent,/Registrado en Monday/);
  assert.equal(C.tarjeta(LISTO({como:'medias',texto:'Falta algo'}),manos).boton('Lo he mirado y está bien'),undefined);
});
test('En la ficha del proyecto salen sus pagos, cómo están en Monday y los que no tienen proyecto',()=>{
  const uno=(mas={})=>({uid:'u1',importe:'1250000',moneda:'CLP',fecha:'23/12/2026',apuntado:'29/12/2026',quien:'Hidrotec <b>',cuota:{id:'30001',nombre:'Nave',senas:'N° Cuota: 1'},tablero:{id:'301',nombre:'Pagos clientes'},
    papel:'c.pdf',correo:null,como:'bien',dice:'Comprobado en Monday: está como se pidió.',visto:'29/12/2026 a las 16:40',cobro:'',...mas});
  const {C}=monta(), ido=[], manos={manda:c=>ido.push(plano(c)),monday:(t,f)=>ido.push([t,f]),abre:id=>ido.push(id)};
  const pinta=pagos=>{const e=new El('div');e.append(...C.registrados({n:7,pagos},manos));return e};
  const e=pinta({lista:[uno(),uno({uid:'u2',como:'falta',cobro:'c9',papel:'',dice:'En Monday falta algo.'})],mas:3,sueltos:[uno({uid:'u3'})]});
  assert.match(e.textContent,/1\.250\.000 CLP 23\/12\/2026 · Hidrotec <b> «Nave» · N° Cuota: 1, en Pagos clientes Comprobado en Monday: está como se pidió\. \(29\/12\/2026 a las 16:40\)/);
  assert.match(e.textContent,/y 3 más/);
  const [a,b]=e.todos().filter(x=>x.className==='rg-uno'), suelto=e.todos().filter(x=>x.className==='rg-uno')[2];
  assert.equal(a.boton('Registrar lo que falta'),undefined);
  assert.equal(b.boton('Comprobante'),undefined);
  for(const [x,t] of [[a,'Volver a mirarlo'],[a,'Comprobante'],[a,'En Monday'],[a,'No es de este'],[b,'Registrar lo que falta'],[suelto,'Es de este proyecto']])x.boton(t).onclick();
  assert.deepEqual(ido,[{n:7,pago:{mira:'u1'}},{n:7,pago:{papel:'u1'}},['301','30001'],{n:7,pago:{quita:'u1'}},'c9',{n:7,pago:{es:'u3'}}]);
  assert.equal(suelto.boton('Volver a mirarlo'),undefined);
  assert.equal(pinta({lista:[],mas:0,sueltos:[]}).textContent,'');
  assert.match(pinta({lista:[],mas:0,sueltos:[],danado:true}).textContent,/dañado/);
  assert.deepEqual(plano(C.registrados({n:0,solo_monday:true,pagos:{lista:[],sueltos:[uno()]}},manos)),[]);
});
