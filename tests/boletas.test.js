'use strict';
// node --test tests/boletas.test.js
// El panel de las boletas (ui/boletas.js) contra una página fingida. Lo que se vigila: que nada se emite sin ver antes la hoja entera,
// que un doble clic no manda dos, que lo de práctica va siempre rotulado, que lo que no se sabe no se da por hecho, y que lo escrito
// por otros entra como texto.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const ui=name=>fs.readFileSync(path.join(__dirname,'../ui',name),'utf8');
const html=ui('index.html');
const plano=x=>JSON.parse(JSON.stringify(x));

class El{
  constructor(tag='div'){
    this.tag=tag;this.children=[];this._texto='';this.hidden=false;this.className='';this.value='';this.disabled=false;
    const yo=this;
    this.classList={toggle(c,si){const van=new Set(yo.className.split(' ').filter(Boolean));si?van.add(c):van.delete(c);yo.className=[...van].join(' ')}};
  }
  append(...k){this.children.push(...k)}
  prepend(...k){this.children.unshift(...k)}
  replaceChildren(...k){this.children=[...k]}
  click(){this.pulsado=true}
  toggleAttribute(){}
  setAttribute(k,x){this[k]=x}
  get textContent(){return this._texto+this.children.map(k=>typeof k==='string'?k:k.textContent).join('')}
  set textContent(v){this._texto=String(v);this.children=[]}
  todos(){return this.children.flatMap(k=>typeof k==='string'?[]:[k,...k.todos()])}
  querySelectorAll(q){return this.todos().filter(k=>k.tag===q)}
}
const MES=(mas={})=>({mes:'2026-12',nombre:'diciembre de 2026',como:'Le faltan cosas',completo:false,faltan:['Falta el informe del SII de este mes.'],avisos:[],origen:'Provisional',nada:false,
  cifras:[['Bruto de tus boletas','$1.000.000','1 vigentes'],['Te retuvieron','$0','Lo entrega quien te paga'],['Cobrado','$0','Lo que has apuntado'],['Pagas tú en el F29','$152.500','Código 152']],
  ppm:152500,plazo:'20/01/2027',plazo_nota:'Por internet.',informes:[],presentaciones:[],pagos:[],debe:'',...mas});
const BOLETA=(mas={})=>({id:'b_1',folio:41,fecha:'05/12/2026',emitida:'05/12/2026',nombre:'Acme <img src=x>',rut:'11.111.111-1',glosa:'<b>Proyecto</b>',bruto:'$1.000.000',ret_receptor:'$0',ppm:'$152.500',liquido:'$1.000.000',tasa:'15,25 %',
  modalidad:'emisor',quien:'Lo pago yo',estado:'vigente',estado_dice:'Vigente',prueba:false,fuente:'Confirmada por el SII',oficial:true,proyecto:'',como:'sin',cobro:'Sin cobrar',ha:'$0',falta:'$1.000.000',ojo:[],cobros:[],posibles:[],docs:[],historia:[],anulable:false,...mas});
const PREP=(mas={})=>({id:'p_1',version:1,nombre:'Hidrotec',rut:'22.222.222-2',glosa:'Planos',bruto:'$500.000',fecha:'18/12/2026',iso:'2026-12-18',modalidad:'receptor',proyecto:'',renglones:[['Quien paga','Hidrotec'],['Bruto','$500.000']],ojo:[],
  en_curso:false,dicha:false,practicada:false,direccion:'',comuna:'',region:'',son:[],...mas});
const PANEL=(mas={})=>({rut:'12.345.678-5',practica:false,conector:{id:'sii',nombre:'El SII',real:true,emite:false,falta:['Que aceptes un proveedor.'],consultado:'',fallo:'',consumo:{},fallos:{},f29:false},dudas:[],mes:'2026-12',
  meses:[{mes:'2026-12',nombre:'diciembre de 2026',boletas:1,ppm:'$152.500',como:'Le faltan cosas',bien:false,presentada:false}],del_mes:MES(),boletas:[BOLETA()],preparadas:[PREP()],por_facturar:[],raros:0,proyectos:['Torre Norte'],
  causas:{1:'No se pagó',2:'No se hizo el trabajo',3:'Error al escribirla'},quien:{},tasa:'15,25 %',hoy:'2026-12-20',...mas});
const PRACTICA={id:'sii_prueba',nombre:'El SII de práctica',real:false,emite:true,falta:[],consultado:'',fallo:'',consumo:{usadas:2,quedan:28},fallos:{'':'Todo bien',clave:'Credencial revocada'},f29:false};
const HOJA={huella:'h1',que:'emitir',renglones:[['Quien paga','Hidrotec'],['Bruto','$500.000']],ojo:['Mira la fecha.'],cabeza:'PRÁCTICA: no es una boleta real y no llega al SII.',si:'Sí, practicar',real:false};

async function abre(panel=PANEL(),contesta){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()])),hecho=[],sube=[];
  const v={panel};
  const manos={escena:async d=>{hecho.push(plano({escena:d}));return v.panel},boletas:async d=>{hecho.push(plano(d));const r=contesta&&await contesta(d);if(r instanceof Error)throw r;return r||{panel:v.panel,dice:''}},
    subeBoleta:async(f,para,cual)=>{sube.push([f.name,para,cual]);return contesta({sube:para})}};
  const caja={document:{getElementById:id=>ids[id],createElement:t=>new El(t)},Object,String,Number,Array,Promise,Error};
  vm.createContext(caja);
  vm.runInContext(ui('boletas.js')+'\n;this.B=LivBoletas;',caja);
  caja.B.arranca(manos);
  await caja.B.trae();
  const en=(donde,texto)=>{const b=ids[donde].todos().filter(e=>e.tag==='button'&&e.textContent.startsWith(texto));assert.ok(b.length,'no está el botón «'+texto+'» en: '+ids[donde].textContent);return b[0]};
  return Object.assign(v,{ids,hecho,sube,B:caja.B,en,lista:()=>ids.boLista.textContent,lado:()=>ids.boLado.textContent,dice:()=>ids.boDice.textContent,
    pulsa:async(donde,texto)=>{await en(donde,texto).onclick();await new Promise(r=>setImmediate(r))}});
}

test('El mes se ve de una vez: qué hay, cuánto va al F29 y qué falta',async()=>{
  const v=await abre();
  assert.match(v.lista(),/Preparadas, sin emitir.*Hidrotec.*Boletas de diciembre de 2026.*n\.º 41/);
  assert.match(v.lado(),/F29 de diciembre de 2026.*Le faltan cosas.*\$152\.500.*20\/01\/2027.*Falta el informe/);
  assert.match(v.lado(),/Lo presentas y lo pagas tú en el SII/);
  assert.equal(v.ids.boLista.todos().some(e=>e.tag==='img'),false);
  assert.match(v.lista(),/Acme <img src=x>/,'el nombre entra como texto');
});

test('Con la conexión apagada no se ofrece emitir: se copia en el SII y se apunta el número',async()=>{
  const v=await abre();
  await v.pulsa('boLista','HidrotecPlanos');
  assert.doesNotMatch(v.lado(),/Revisar y emitir|Practicar la emisión/);
  await v.pulsa('boLado','Abrir el SII');
  assert.equal(v.hecho.at(-1).que,'sii');
  v.ids.boLado.todos().find(e=>e.tag==='input').value='77';
  await v.pulsa('boLado','Apuntar');
  assert.deepEqual(v.hecho.at(-1),{mes:'2026-12',que:'apunta',folio:'77',preparada:'p_1'});
});

test('Practicar: primero la hoja entera, un clic la gasta y el segundo no manda nada',async()=>{
  let suelta;
  const v=await abre(PANEL({practica:true,conector:PRACTICA}),d=>d.que==='revisa'?{hoja:HOJA}:d.que==='aprueba'?new Promise(r=>{suelta=()=>r({panel:PANEL({practica:true,conector:PRACTICA}),dice:'Emitida: es la n.º 900001 del SII de práctica. No es real.'})}):null);
  assert.match(v.lista(),/Estás practicando: nada de lo que emitas aquí llega al SII/);
  await v.pulsa('boLista','HidrotecPlanos');
  await v.pulsa('boLado','Practicar la emisión');
  assert.equal(v.hecho.some(d=>d.que==='aprueba'),false,'enseñarla no la manda');
  assert.match(v.lado(),/PRÁCTICA: no es una boleta real.*Hidrotec.*\$500\.000.*Mira la fecha/);
  const si=v.en('boLado','Sí, practicar');
  si.onclick();si.onclick();
  await new Promise(r=>setImmediate(r));
  assert.equal(si.disabled,true);
  suelta();await new Promise(r=>setTimeout(r,5));
  assert.deepEqual(v.hecho.filter(d=>d.que==='aprueba'),[{mes:'2026-12',que:'aprueba',huella:'h1'}]);
  assert.match(v.dice(),/900001 del SII de práctica/);
});

test('Decir que no deja todo como estaba',async()=>{
  const v=await abre(PANEL({practica:true,conector:PRACTICA}),d=>d.que==='revisa'?{hoja:HOJA}:null);
  await v.pulsa('boLista','HidrotecPlanos');await v.pulsa('boLado','Practicar la emisión');
  await v.pulsa('boLado','No, déjalo como está');
  assert.equal(v.hecho.at(-1).que,'revisa');
  assert.match(v.lado(),/Sin emitir/);
});

test('Si no se sabe si salió, se dice, y la persona reconoce cuál es',async()=>{
  const duda={id:'op1',que:'Emitir una boleta de práctica',titulo:'Hidrotec',puntos:['Bruto $500.000'],cuando:'hoy',anula:false,practica:true,parecidas:[{folio:900001,fecha:'2026-12-18',bruto:'$500.000'}]};
  const v=await abre(PANEL({practica:true,conector:PRACTICA}),d=>{if(d.que==='revisa')return {hoja:HOJA};if(d.que==='aprueba'){v.panel=PANEL({practica:true,conector:PRACTICA,dudas:[duda],preparadas:[PREP({en_curso:true})]});return new Error('NO SÉ si la boleta salió. [BOLETA_DUDA]')}return null});
  await v.pulsa('boLista','HidrotecPlanos');await v.pulsa('boLado','Practicar la emisión');await v.pulsa('boLado','Sí, practicar');
  await new Promise(r=>setTimeout(r,5));
  assert.equal(v.dice(),'NO SÉ si la boleta salió.');
  assert.match(v.lista(),/no sé si salió.*¿Es la tuya\? Yo no lo doy por hecho/);
  await v.pulsa('boLista','Sí, es la n.º 900001');
  assert.deepEqual(v.hecho.at(-1),{mes:'2026-12',que:'es_la',id:'op1',folio:900001});
});

test('Un informe se enseña antes de guardarlo, con lo que no entiende',async()=>{
  const informe={clave:'c1',nombre:'informe.xls',meses:['2026-12'],mes:'2026-12',filas:2,nuevas:[{folio:43,fecha:'2026-12-09',nombre:'Acme',bruto:'$10',estado:'Vigente',quien:''}],cambian:[{folio:41,que:['el estado: Vigente → Anulada']}],iguales:0,chocan:[],malas:['Fila 4: no conozco el estado «X».'],avisos:['Solo trae la fecha de emisión.']};
  const v=await abre(PANEL(),d=>d.sube?{informe}:{panel:PANEL(),dice:'Guardado: 1 nueva.'});
  v.ids.boImporta.onclick();
  assert.ok(v.ids.boArchivo.pulsado);
  v.ids.boArchivo.files=[{name:'informe.xls'}];await v.ids.boArchivo.onchange();
  assert.deepEqual(v.sube,[['informe.xls','informe','']]);
  assert.match(v.lado(),/Aún no he guardado nada.*n\.º 43 · 09\/12\/2026 · Acme · \$10.*n\.º 41: el estado: Vigente → Anulada.*no entran.*no conozco el estado/);
  assert.equal(v.hecho.some(d=>d.que==='importa'),false);
  await v.pulsa('boLado','Guardar lo que trae');
  assert.deepEqual(v.hecho.at(-1),{mes:'2026-12',que:'importa',clave:'c1'});
});

test('Preparar no supone quién paga el impuesto, y lo escrito no se pierde si algo falta',async()=>{
  const v=await abre(PANEL(),d=>d.que==='prepara'?new Error('Falta decir quién paga el impuesto. [BOLETA_QUIEN]'):null);
  v.ids.boNueva.onclick();
  const nombre=v.ids.boLado.todos().find(e=>e.tag==='input');nombre.value='Acme';
  await v.pulsa('boLado','Preparar');
  assert.equal(v.hecho.at(-1).modalidad,'');
  assert.equal(v.dice(),'Falta decir quién paga el impuesto.');
  assert.equal(v.ids.boLado.todos().find(e=>e.tag==='input'),nombre);
  assert.equal(nombre.value,'Acme');
});

test('Emitida no es cobrada: el cobro lo apunta la persona, y lo presentado y lo pagado van aparte',async()=>{
  const v=await abre(PANEL({del_mes:MES({presentaciones:[{id:'f1',folio:'123',fecha:'12/01/2027',ppm:'$152.500',total:'$200.000',estado:'presentada',dice:'Presentada',nota:''}],debe:'$200.000'})}));
  assert.match(v.lado(),/Presentada.*Folio.*123.*Falta por constar: \$200\.000/);
  await v.pulsa('boLado','El SII la aceptó');
  assert.deepEqual(v.hecho.at(-1),{mes:'2026-12',que:'contesta',id:'f1',estado:'aceptada'});
  await v.pulsa('boLista','Acme');
  assert.match(v.lado(),/Cobro: sin cobrar.*Mira siempre que esté en tu banco/);
  await v.pulsa('boLado','Apuntar el cobro');
  assert.deepEqual(v.hecho.at(-1),{mes:'2026-12',que:'cobro',id:'b_1',monto:'$1.000.000',fecha:'2026-12-20'});
});

test('La conexión dice por qué está apagada, y nunca se pide la clave',async()=>{
  const v=await abre();
  v.ids.boVeRut.onclick();
  assert.match(v.lado(),/Apagada: LIV no emite boletas reales.*Que aceptes un proveedor.*Tu clave del SII no se la des a LIV/);
  assert.equal(v.ids.boLado.todos().some(e=>e.type==='password'),false);
});
