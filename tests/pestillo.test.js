'use strict';
// node --test tests/pestillo.test.js
// El PIN de la ventana (ui/pestillo.js): la pantalla que lo pide y su hoja en Ajustes.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const plano=x=>JSON.parse(JSON.stringify(x));
class El{
  constructor(tag){this.tag=tag;this.hijos=[];this._t='';this.className='';this.value='';this.disabled=false;this.hidden=false;this.open=false;this.oye={}}
  append(...k){this.hijos.push(...k)}
  replaceChildren(...k){this.hijos=[...k]}
  setAttribute(){}
  focus(){}
  addEventListener(cual,f){this.oye[cual]=f}
  showModal(){this.open=true}
  close(){this.open=false;if(this.oye.close)this.oye.close()}
  get textContent(){return this._t+this.hijos.map(h=>h.textContent).join(' ')}
  set textContent(v){this._t=String(v);this.hijos=[]}
  todos(){return this.hijos.flatMap(h=>[h,...h.todos()])}
}
function abre(contesta=()=>({})){
  const ids={},pedido=[],dicho=[],abierta=[];let callada=0,caja=null;
  const ctx={document:{createElement:t=>new El(t),getElementById:id=>ids[id]||(ids[id]=new El(id))},Number,Object,Promise,String};
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../ui/pestillo.js'),'utf8')+'\nthis.P=LivPestillo;',ctx);
  const pide=async d=>{pedido.push(plano(d));const r=contesta(d);if(r instanceof Error)throw r;return r};
  ctx.P.conecta({pide,calla:()=>{callada++},dice:t=>dicho.push(t),abierta:d=>abierta.push(plano(d))});
  return {P:ctx.P,ids,pedido,dicho,abierta,callada:()=>callada,
    entra:pin=>{ids.pestilloPin.value=pin;return ids.pestilloForma.onsubmit({preventDefault(){}})},
    ajustes:async(ocupada=false)=>{await ctx.P.ajustes({pide,pon:c=>{caja=c},ocupada:()=>ocupada});return caja},
    boton:t=>caja.todos().find(e=>e.tag==='button'&&e.textContent===t),forma:()=>caja.todos().filter(e=>e.tag==='form').at(-1),
    texto:()=>caja.textContent};
}

test('Bloqueada tapa la ventana, la calla, y no se quita con Esc',()=>{
  const v=abre();
  v.P.echa();v.P.echa();
  assert.equal(v.callada(),1);
  assert.equal(v.ids.pestillo.open,true);
  v.ids.pestillo.close();
  assert.equal(v.ids.pestillo.open,true,'Esc dos veces la cerraba');
  let parado=0;v.ids.pestillo.oye.cancel({preventDefault(){parado++}});
  assert.equal(parado,1);
});
test('Con el PIN bueno se abre, sigue quien esperaba y lo preguntado antes deja de valer',async()=>{
  const v=abre(()=>({puesto:true,echado:false}));
  v.P.echa();
  const vez=v.P.vez();let sigue=false;v.P.espera().then(()=>{sigue=true});
  await v.entra(' 48213 ');await null;
  assert.deepEqual(v.pedido,[{que:'entra',pin:'48213'}]);
  assert.equal(v.ids.pestillo.open,false);
  assert.ok(sigue&&v.P.vez()>vez&&!v.P.echado());
  assert.equal(v.ids.pestilloPin.value,'','el PIN se quedó escrito');
  assert.equal(v.abierta.length,1);
});
test('Con uno malo dice por qué, sin el código del fallo, borra lo escrito y sigue cerrada',async()=>{
  const v=abre(()=>Error('No es. Prueba otra vez. [PESTILLO_NO]'));
  v.P.echa();
  await v.entra('0000');
  assert.equal(v.ids.pestilloMal.textContent,'No es. Prueba otra vez.');
  assert.equal(v.ids.pestilloPin.value,'');
  assert.ok(v.P.echado()&&!v.ids.pestilloEntra.disabled);
  await v.entra('  ');
  assert.equal(v.pedido.length,1,'vacío no se manda');
});
test('Dice cuántos avisos esperan, y en voz alta solo que hay uno nuevo',()=>{
  const v=abre();
  v.P.echa(1);
  assert.equal(v.ids.pestilloHay.textContent,'Hay un aviso esperándote.');
  assert.deepEqual(v.dicho,[],'los que ya había no se anuncian');
  v.P.echa(1);v.P.echa(3);
  assert.equal(v.ids.pestilloHay.textContent,'Hay 3 avisos esperándote.');
  assert.deepEqual(v.dicho,['Tienes un aviso. Pon tu PIN para verlo.']);
  v.P.echa(0);
  assert.equal(v.ids.pestilloHay.hidden,true);
});
test('Quien no recuerda el PIN entra con su código, y la ventana sabe que ya no hay PIN',async()=>{
  const v=abre(()=>({puesto:false,echado:false,quitado:true}));
  v.P.echa();
  v.ids.pestilloOlvido.onclick();
  assert.equal(v.ids.pestilloRotulo.textContent,'Código de recuperación');
  await v.entra('ABCDE-FGHJK');
  assert.equal(v.abierta[0].quitado,true);
  v.P.echa();
  assert.deepEqual([v.ids.pestilloRotulo.textContent,v.ids.pestilloPin.type],['PIN','password'],'la próxima vez vuelve a pedir el PIN');
});
test('Ponerlo pide repetirlo, y enseña el código una sola vez',async()=>{
  const v=abre(d=>d.que==='pon'?{puesto:true,minutos:15,echado:false,codigo:'ABCDE-FGHJK'}:{puesto:false,minutos:15,echado:false});
  await v.ajustes();
  let [pin,otro]=v.forma().todos().filter(e=>e.tag==='input');
  pin.value='48213';otro.value='48214';
  v.forma().onsubmit({preventDefault(){}});
  assert.match(v.texto(),/no son iguales/);
  assert.equal(v.pedido.length,1);
  otro.value='48213';
  await v.forma().onsubmit({preventDefault(){}});
  assert.deepEqual(v.pedido.at(-1),{que:'pon',pin:'48213'});
  assert.match(v.texto(),/ABCDE-FGHJK/);
  v.boton('Ya lo he apuntado').onclick();
  assert.doesNotMatch(v.texto(),/ABCDE/);
  assert.match(v.texto(),/Bloquear ahora/);
});
test('Con PIN: el rato, bloquear ya, y cambiarlo o quitarlo con el de ahora',async()=>{
  const PUESTO={puesto:true,minutos:15,echado:false};
  const v=abre(d=>d.antes==='0000'?Error('Ese no es tu PIN de ahora. [PESTILLO_NO]'):PUESTO);
  const caja=await v.ajustes();
  const cual=caja.todos().find(e=>e.tag==='select');
  cual.value='30';await cual.onchange();
  assert.deepEqual(v.pedido.at(-1),{que:'minutos',minutos:30});
  v.boton('Quitarlo').onclick();
  v.forma().todos().find(e=>e.tag==='input').value='0000';
  await v.forma().onsubmit({preventDefault(){}});
  assert.deepEqual(v.pedido.at(-1),{que:'quita',antes:'0000'});
  assert.match(v.texto(),/Ese no es tu PIN de ahora\./);
  await v.boton('Bloquear ahora').onclick();
  assert.deepEqual(v.pedido.at(-1),{que:'echa'});
  assert.equal(v.P.echado(),true);
});
test('Grabando una reunión no se bloquea a mano: se cortaría',async()=>{
  const v=abre(()=>({puesto:true,minutos:15,echado:false}));
  await v.ajustes(true);
  await v.boton('Bloquear ahora').onclick();
  assert.equal(v.P.echado(),false);
  assert.match(v.texto(),/grabando la reunión/);
});
