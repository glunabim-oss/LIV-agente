'use strict';
const test=require('node:test'), assert=require('node:assert/strict'), vm=require('node:vm'), fs=require('node:fs'), path=require('node:path');
const ui=n=>fs.readFileSync(path.join(__dirname,'..','ui',n),'utf8');

/* La ventana de un telefono: con `alto` cambia lo que deja el teclado, y `toca` enfoca algo. */
function abre({cabe=true,app=true}={}){
  const oye={}, en={}, ids={}, pulsados=[], pasos=[], historia=[];
  const uno=(id,mas={})=>ids[id]=Object.assign({id,hidden:true,offsetParent:null,dataset:{},className:'',click(){pulsados.push(id)},setAttribute(){}},mas);
  for(const id of ['ajustes','temasMas','correoVuelve','tareaCancela','rCierra'])uno(id);
  const hojas=[], vuelven=[];
  const caja={screen:{width:393,height:868},innerWidth:393,innerHeight:868,visualViewport:{height:868,scale:1,addEventListener(q,f){oye.vista=f}},Event:class{constructor(t){this.type=t}},
    matchMedia:q=>({matches:q.includes('pointer')?true:cabe,addEventListener:(_,f)=>{oye.cabe=f}}),setTimeout:(f,ms)=>{if(ms<500)f();else oye.luego=f},clearTimeout(){},
    addEventListener:(q,f)=>{oye[q]=f},history:{pushState:()=>historia.push(1)},
    document:{body:{dataset:en},activeElement:null,getElementById:id=>ids[id],addEventListener:(q,f)=>{oye['d-'+q]=f},querySelectorAll:q=>q==='dialog[open]'?hojas:vuelven}};
  if(app)caja.LivApp={};
  const L=vm.runInNewContext(ui('celular.js')+'\n;LivCelular',caja);
  let escena='agenda';
  L.arranca({vuelve:()=>{pasos.push('ella');escena='ella'},escena:()=>escena});
  return {L,en,ids,hojas,vuelven,pulsados,pasos,historia,oye,
    alto:n=>{caja.visualViewport.height=n;oye.vista()},pantalla:(width,height)=>{caja.screen={width,height}},calla:(ancho,alto)=>{caja.innerWidth=ancho;caja.visualViewport.height=alto},toca:e=>{caja.document.activeElement=e;oye['d-focusin']()},ve:id=>Object.assign(ids[id],{hidden:false,offsetParent:{}})};
}
const CAMPO={tagName:'INPUT',type:'text',id:'tareaTexto',scrollIntoView(){CAMPO.visto=true}};

test('Con el teclado puesto se dice donde se escribe, y al quitarlo se olvida',()=>{
  const v=abre();
  assert.equal(v.L.si(),true);
  v.toca(CAMPO);
  assert.equal(v.en.teclado,undefined,'enfocar sin teclado (uno de verdad conectado) no quita nada');
  v.alto(500);
  assert.equal(v.en.teclado,'si');
  assert.ok(CAMPO.visto,'lo que se escribe queda a la vista');
  v.toca({...CAMPO,id:'busca'});
  assert.equal(v.en.teclado,'busca','en el buscador, la cabecera no se quita');
  v.alto(868);
  assert.equal(v.en.teclado,undefined);
  v.toca({tagName:'INPUT',type:'checkbox'});v.alto(500);
  assert.equal(v.en.teclado,undefined,'una casilla no saca el teclado');
});
test('El teclado se nota aunque la anchura baile un punto, aunque el aviso llegue tarde, y al girar',()=>{
  const v=abre();
  v.toca(CAMPO);
  v.calla(392,500);v.oye.vista();
  assert.equal(v.en.teclado,'si','un punto menos de ancho no es girar el telefono');
  v.alto(868);assert.equal(v.en.teclado,undefined);
  v.calla(393,500);                                    // nadie avisa
  assert.equal(v.en.teclado,undefined);
  v.oye.luego();assert.equal(v.en.teclado,'si','mientras se escribe se vuelve a mirar');
  v.calla(393,868);v.oye.luego();assert.equal(v.en.teclado,undefined);
  v.calla(868,393);v.oye.vista();assert.equal(v.en.teclado,undefined,'girado no es tener el teclado');
  v.alto(190);assert.equal(v.en.teclado,'si');
  v.calla(393,500);v.oye.vista();assert.equal(v.en.teclado,'si','de vuelta de pie con el teclado puesto: ya se sabia cuanto media');
});
test('Si las medidas cambian a la vez que sale el teclado, se sabe por la pantalla',()=>{
  const v=abre();
  v.toca(CAMPO);
  v.pantalla(540,1170);v.calla(540,1100);v.oye.vista();
  assert.equal(v.en.teclado,undefined,'solo con las barras del navegador no hay teclado');
  v.pantalla(460,1000);v.calla(460,620);v.oye.vista();
  assert.equal(v.en.teclado,'si');
  v.alto(1000);assert.equal(v.en.teclado,undefined);
});
test('En una pantalla grande no cambia nada',()=>{
  const v=abre({cabe:false});
  assert.equal(v.L.si(),false);
  v.toca(CAMPO);v.alto(400);
  assert.deepEqual(v.en,{});
});
test('Atras deshace lo ultimo que se abrio, de una en una, y al final deja salir',()=>{
  const v=abre();
  const hoja={className:'ajuste',open:true,dispatchEvent:()=>true,close(){this.open=false;v.hojas.pop()}};
  v.hojas.push(hoja);v.ids.ajustes.open=false;
  v.ids.temasMas.onclick();
  v.ve('tareaCancela');
  assert.equal(v.L.atras(),true);assert.equal(hoja.open,false);
  assert.equal(v.L.atras(),true);assert.equal(v.en.mas,undefined);
  assert.equal(v.L.atras(),true);assert.deepEqual(v.pulsados,['tareaCancela']);
  v.ids.tareaCancela.hidden=true;
  v.vuelven.push({hidden:false,offsetParent:{},click(){v.pulsados.push('atras');v.vuelven.pop()}});
  assert.equal(v.L.atras(),true);assert.equal(v.pulsados.at(-1),'atras');
  assert.equal(v.L.atras(),true);assert.deepEqual(v.pasos,['ella']);
  assert.equal(v.L.atras(),false,'ya no queda nada: Android la deja detras');
});
test('Atras no quita la hoja del PIN',()=>{
  const v=abre();
  v.hojas.push({className:'pestillo',open:true,close(){assert.fail('sin PIN no se entra')}});
  assert.equal(v.L.atras(),false);
});
test('Un correo abierto ocupa el sitio de la lista, y su boton la devuelve',()=>{
  const v=abre();
  v.L.ficha('correo');assert.equal(v.en.ficha,'correo');
  v.ids.correoVuelve.onclick();assert.equal(v.en.ficha,undefined);
});
test('En el navegador, el gesto de volver tiene siempre un paso que dar',()=>{
  const v=abre({app:false});
  assert.equal(v.historia.length,1);
  v.oye.popstate();
  assert.deepEqual(v.pasos,['ella']);assert.equal(v.historia.length,2);
  v.oye.popstate();
  assert.equal(v.historia.length,2,'desde su pantalla, sale');
});
