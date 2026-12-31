'use strict';
// node --test tests/carta.test.js
// El correo con su formato y la hoja para escribir uno (ui/carta.js). Lo que se vigila: que de un correo ajeno solo
// se pintan las piezas conocidas, que nada lleva direcciones ni órdenes de fuera, y que lo escrito no se pierde.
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
    this.tag=tag;this.children=[];this._texto='';this.hidden=false;this.className='';this.attrs={};this.value='';this.style={};this.parentNode={hidden:false};
    const clases=this.clases=new Set();
    this.classList={add:c=>clases.add(c),toggle:(c,si)=>{si?clases.add(c):clases.delete(c)}};
  }
  append(...k){this.children.push(...k)}
  replaceChildren(...k){this._texto='';this.children=[...k]}
  setAttribute(k,v){this.attrs[k]=String(v)}
  focus(){this.foco=true}
  get textContent(){return this._texto+this.children.map(k=>k.textContent).join('')}
  get innerText(){return this.textContent}
  get innerHTML(){return this.html||''}
  set textContent(v){this._texto=String(v);this.children=[]}
}
function abre(envia=async()=>({dice:'Enviado.'})){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()])), hecho=[];
  ids.redacta.hidden=ids.rDice.hidden=ids.rGente.hidden=true;
  const caja={document:{getElementById:id=>ids[id],createElement:t=>new El(t),createTextNode:t=>Object.assign(new El('#text'),{_texto:t})},
              setTimeout:()=>1,clearTimeout(){},Object,String,Number,Array,Math};
  vm.createContext(caja);
  caja.LivAntes={abre:o=>hecho.push(['antes',o?plano(o):null]),mira(){},cierra(){},elegido:()=>caja.elige||{}};
  vm.runInContext(ui('carta.js')+'\nthis.C=LivCarta;',caja);
  caja.C.arranca({firma:(donde,cuenta)=>{hecho.push(['firma',cuenta])},envia:async d=>{hecho.push(['envia',plano(d)]);return envia(d)},pon:()=>hecho.push(['pon']),cierra:()=>hecho.push(['cierra']),hecho:(t,b)=>hecho.push(['hecho',t,!!b])});
  return {C:caja.C,caja,ids,hecho,manda:()=>ids.redacta.onsubmit({preventDefault(){}})};
}

test('Solo se pintan las piezas conocidas, y lo que no lo es se salta sin romper el resto',()=>{
  const {C}=abre(), pedido=[];
  const caja=C.pinta(['Hola ',['script',['alert(1)']],['constructor',['x']],['b',['Ana']],null,7,['span',['rojo'],{color:'#c00000',talla:'chica'}],
    ['span',['malo'],{color:'red;background:url(x)',talla:'enorme'}],['td',['x'],{ancho:9999}],['<img src=x>']],{foto(){},remota(){},enlace:k=>pedido.push(k),escribe:p=>pedido.push(p)});
  assert.deepEqual(caja.children.map(k=>k.tag),['#text','b','span','span','td']);
  assert.equal(caja.children[2].style.color,'#c00000');
  assert.ok(caja.children[2].clases.has('m-chica'));
  assert.deepEqual([caja.children[3].style.color,caja.children[3].clases.size],[undefined,0]);
  assert.equal(caja.children[4].colSpan,50);
});

test('Un enlace no lleva dirección en la página: el clic pide el suyo por su número, y dice adónde va si engaña',()=>{
  const {C}=abre(), pedido=[];
  const caja=C.pinta([['a',['www.banco.test'],{k:3,va:'https://malo.test/x',ojo:'malo.test'}],['a',['Luis'],{correo:'luis@acme.test'}]],
    {foto(){},remota(){},enlace:k=>pedido.push(['va',k]),escribe:p=>pedido.push(['escribe',p])});
  const [malo,luis]=caja.children;
  assert.equal(malo.textContent,'www.banco.test (lleva a malo.test)');
  assert.deepEqual([malo.attrs.href,malo.href,malo.title],[undefined,undefined,'Abrir en el navegador: https://malo.test/x']);
  malo.onclick();luis.onkeydown({key:'Enter'});
  assert.deepEqual(pedido,[['va',3],['escribe','luis@acme.test']]);
});

test('Al escribir a quien va se ofrecen los contactos que encajan, y un clic pone su dirección',()=>{
  const {C,ids}=abre();
  C.gente([{nombre:'Ángel Díaz',correo:'angel@andes.test'},{nombre:'Ana Ruiz, SpA',correo:'ana@acme.test'}]);
  C.abre();
  ids.rPara.value='luis@acme.test, ang';ids.rPara.oninput();
  assert.deepEqual([ids.rGente.hidden,ids.rGente.children.map(b=>b.textContent)],[false,['Ángel Díazangel@andes.test']]);
  ids.rGente.children[0].onclick();
  assert.equal(ids.rPara.value,'luis@acme.test, Ángel Díaz <angel@andes.test>, ');
  assert.equal(ids.rGente.hidden,true);
  ids.rPara.value='an';ids.rPara.oninput();
  ids.rGente.children.at(-1).onclick();
  assert.equal(ids.rPara.value.split(',').length,2,'la coma de un nombre no parte la dirección');
});

test('Si no sale, se dice y lo escrito sigue ahí; al salir, la hoja queda en blanco',async()=>{
  let falla=true;
  const {C,ids,hecho,manda}=abre(async()=>{if(falla)throw Error('Falta el asunto del correo. [CORREO_ASUNTO]');return {dice:'Enviado a luis@acme.test.'}});
  C.abre();ids.rPara.value='luis@acme.test, ';ids.rTexto.textContent='Hola';
  await manda();
  assert.deepEqual([ids.rDice.textContent,ids.rTexto.textContent,ids.rEnvia.disabled,ids.redacta.hidden],['Falta el asunto del correo.','Hola',false,false]);
  falla=false;ids.rAsunto.value='Rejillas';
  await manda();
  const {envio,...dato}=hecho.at(-2)[1];
  assert.deepEqual(dato,{para:'luis@acme.test',cc:'',asunto:'Rejillas',texto:'Hola'},'sin la coma del final');
  assert.equal(envio,hecho.at(-3)?.[1]?.envio??envio,'sigue siendo el mismo envío: el primero no salió');
  assert.deepEqual(hecho.at(-1),['hecho','Enviado a luis@acme.test.',false]);
  assert.deepEqual([ids.redacta.hidden,ids.rTexto.textContent,C.a_medias()],[true,'',false]);
});

test('Dos clics en «Enviar» no mandan dos correos',async()=>{
  let suelta;
  const {C,ids,hecho,manda}=abre(()=>new Promise(r=>{suelta=()=>r({dice:'Enviado.'})}));
  C.abre();ids.rPara.value='a@b.test';ids.rTexto.textContent='x';
  const uno=manda(), otro=manda();
  assert.equal(ids.rEnvia.disabled,true);
  suelta();await uno;await otro;
  assert.equal(hecho.filter(h=>h[0]==='envia').length,1);
});

test('Un correo igual a otro que ya salió se avisa, y repetirlo es otro clic y otro envío',async()=>{
  let falla=true;
  const {C,ids,hecho,manda}=abre(async()=>{if(falla)throw Object.assign(Error('Este mismo correo ya lo enviaste. Si lo quieres mandar otra vez, pulsa «Enviar otra vez».'),{codigo:'CORREO_REPETIDO'});return {dice:'Enviado.'}});
  const mandado=()=>hecho.filter(h=>h[0]==='envia').map(h=>h[1]);
  C.abre();ids.rPara.value='a@b.test';ids.rTexto.textContent='Hola';
  await manda();
  assert.match(ids.rDice.textContent,/ya lo enviaste/);
  assert.equal(ids.rEnvia.textContent,'Enviar otra vez');
  // Si cambia lo que dice, ya no es repetir aquel.
  ids.rTexto.oninput();
  assert.equal(ids.rEnvia.textContent,'Enviar');
  await manda();
  falla=false;
  await manda();
  const [uno,dos,tres]=mandado();
  assert.deepEqual([uno.repite,dos.repite,tres.repite],[undefined,undefined,true]);
  assert.equal(new Set([uno.envio,dos.envio,tres.envio]).size,3,'cada autorización es la suya');
  C.abre();
  assert.equal(ids.rEnvia.textContent,'Enviar','la hoja nueva empieza de cero');
});

test('El proyecto que se elige al lado va con el correo; el que LIV supone, no',async()=>{
  const {C,ids,hecho,manda,caja}=abre(async()=>({dice:'Enviado.'}));
  for(const elige of [{},{proyecto:4}]){
    caja.elige=elige;
    C.abre();ids.rPara.value='a@b.test';ids.rTexto.textContent='x';
    await manda();
  }
  assert.deepEqual(hecho.filter(h=>h[0]==='envia').map(h=>h[1].proyecto),[undefined,4]);
});

test('Descartar algo escrito pide dos clics; el borrador se guarda como borrador',async()=>{
  const {C,ids,hecho}=abre();
  C.abre();ids.rTexto.textContent='Hola';
  ids.rDescarta.onclick();
  assert.deepEqual([ids.redacta.hidden,ids.rDescarta.textContent],[false,'¿Tirar lo escrito?']);
  ids.rDescarta.onclick();
  assert.deepEqual([ids.redacta.hidden,ids.rTexto.textContent],[true,'']);
  C.abre();ids.rPara.value='a@b.test';ids.rTexto.textContent='x';
  await ids.rBorrador.onclick();
  assert.equal(hecho.find(h=>h[0]==='envia')[1].borrador,true);
});

test('Solo viaja la página cuando hay formato; sin él, el texto a secas',async()=>{
  const {ids,C,hecho,manda}=abre();
  C.abre();ids.rPara.value='a@b.test';ids.rAsunto.value='x';ids.rTexto.textContent='Hola';ids.rTexto.html='<div>Hola</div>';
  await manda();
  assert.ok(!('rico' in hecho.find(h=>h[0]==='envia')[1]));
  C.abre();ids.rPara.value='a@b.test';ids.rTexto.textContent='Hola';ids.rTexto.html='<b>Hola</b>';
  await manda();
  assert.equal(hecho.filter(h=>h[0]==='envia').at(-1)[1].rico,'<b>Hola</b>');
});

test('Un borrador con formato vuelve a la hoja con él, sin imágenes ni direcciones',()=>{
  const {ids,C}=abre();
  C.abre({texto:'Hola rojo',trozos:['Hola ',['b',['Ana']],['img',[],{n:1}],['a',['web'],{va:'https://x.test'}],['span',['rojo'],{color:'#c01c28',talla:'grande'}]]});
  assert.deepEqual(ids.rTexto.children.map(k=>k.tag),['#text','b','span','span']);
  assert.deepEqual([ids.rTexto.children[3].style.color,ids.rTexto.children[3].style.fontSize],['#c01c28','20px']);
  assert.equal(ids.rTexto.children[2].href,undefined);
});

// ───── Con varias cuentas ─────
const SUYAS=[{direccion:'ana@acme.test',empresa:{id:'e1',nombre:'Acme',color:1}},{direccion:'ana@hidrotec.test',empresa:null}];
test('Con una sola cuenta no se pregunta desde cuál, ni se manda',async()=>{
  const {C,ids,hecho,manda}=abre();
  C.cuentas([SUYAS[0]],'');
  C.abre({para:'luis@acme.test',texto:'Van.'});
  assert.equal(ids.rDesdeFila.hidden,true);
  await manda();
  assert.equal('cuenta' in hecho.find(h=>h[0]==='envia')[1],false);
});
test('Uno nuevo sale desde la cuenta que se mira, se puede cambiar, y mirar otra después no lo cambia',async()=>{
  const {C,ids,hecho,manda}=abre();
  C.cuentas(SUYAS,'ana@hidrotec.test');
  C.abre({para:'luis@acme.test',texto:'Van.'});
  assert.deepEqual([ids.rDesdeFila.hidden,ids.rDesde.disabled,ids.rDesde.value],[false,false,'ana@hidrotec.test']);
  assert.deepEqual(ids.rDesde.children.map(o=>[o.value,o.textContent]),[['ana@acme.test','Acme · ana@acme.test'],['ana@hidrotec.test','ana@hidrotec.test']]);
  assert.equal(C.escrito().cuenta,'ana@hidrotec.test','«Antes de enviar» mira esa');
  C.desde('ana@acme.test');
  assert.equal(ids.rDesde.value,'ana@acme.test');
  C.cuentas(SUYAS,'ana@hidrotec.test');
  assert.equal(ids.rDesde.value,'ana@acme.test');
  await manda();
  assert.equal(hecho.find(h=>h[0]==='envia')[1].cuenta,'ana@acme.test');
});
test('Una respuesta sale desde la que recibió el correo, y no se puede cambiar',async()=>{
  const {C,ids,hecho,manda}=abre();
  C.cuentas(SUYAS,'ana@acme.test');
  C.abre({para:'luis@acme.test',texto:'Recibido.',responde_a:1,carpeta:'ana@hidrotec.test: Bandeja de entrada',cuenta:'ana@hidrotec.test'});
  assert.deepEqual([ids.rDesde.disabled,ids.rDesde.value],[true,'ana@hidrotec.test']);
  C.desde('ana@acme.test');
  await manda();
  const {cuenta,responde_a,carpeta}=hecho.find(h=>h[0]==='envia')[1];
  assert.deepEqual([cuenta,responde_a,carpeta],['ana@hidrotec.test',1,'ana@hidrotec.test: Bandeja de entrada']);
});
test('Uno a medias sigue a la pestaña en la que se retoma, y lo dice; una respuesta o un reenvío no cambian nunca',async()=>{
  const {C,ids}=abre(), [A,H]=['ana@acme.test','ana@hidrotec.test'];
  const retoma=(o,elige)=>{ids.redacta.hidden=true;C.cuentas(SUYAS,A);C.abre({texto:'Van.',...o});if(elige)C.desde(elige);C.cierra();C.abre();const igual=ids.rDesde.value;C.cierra();C.cuentas(SUYAS,H);C.abre();return [igual,ids.rDesde.value,ids.rTexto.textContent]};
  assert.deepEqual(retoma({}),[A,H,'Van.']);
  assert.match(ids.rDice.textContent,/Ahora sale desde ana@hidrotec\.test/);
  C.cierra();C.cuentas(SUYAS,A);C.abre();
  assert.equal(ids.rDesde.value,A,'y de vuelta');
  for(const o of [{responde_a:1,carpeta:A+': x',cuenta:A},{reenvia:1,carpeta:A+': x',cuenta:A}]){
    const w=abre();w.C.cuentas(SUYAS,A);w.C.abre({texto:'Van.',...o});w.C.cierra();w.C.cuentas(SUYAS,H);w.C.abre();
    assert.equal(w.ids.rDesde.value,A);
  }
  const x=abre();x.C.cuentas(SUYAS,A);x.C.abre({texto:'Van.'});x.C.desde(H);x.C.cierra();x.C.abre();
  assert.equal(x.ids.rDesde.value,H,'lo elegido a mano se queda si no se ha cambiado de pestaña');
});
