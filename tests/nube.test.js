'use strict';
// node --test tests/nube.test.js
// «Nube y tablet» (ui/nube.js): enlazar el PC, quién puede entrar, y que lo que quita o manda algo pide dos clics.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const plano=x=>JSON.parse(JSON.stringify(x));
class El{
  constructor(tag){this.tag=tag;this.hijos=[];this._t='';this.className='';this.value='';this.disabled=false}
  append(...k){this.hijos.push(...k)}
  replaceChildren(...k){this.hijos=[...k]}
  get textContent(){return this._t+this.hijos.map(h=>h.textContent).join(' ')}
  set textContent(v){this._t=String(v)}
  todos(){return this.hijos.flatMap(h=>[h,...h.todos()])}
}
const ahora=()=>Date.now()/1000;
const APARATO=(mas={})=>({id:'a1',nombre:'Tablet',visto:ahora(),...mas});
const PC=(mas={})=>({servidor:false,enlace:null,dice:'',claves:['Claude','tu correo'],...mas});
const ENLACE=(mas={})=>({direccion:'https://liv.prueba.test',lista:true,bien:ahora(),mal:'',...mas});
async function abre(primero,contesta,mas={}){
  const pedido=[],fuera=[];let caja=null;
  const ctx={document:{createElement:t=>new El(t)},Date,Math,String,Object,Promise,RegExp,...mas};
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../ui/nube.js'),'utf8')+'\nthis.N=LivNube;',ctx);
  await ctx.N.ajustes({pon:c=>{caja=c},fuera:()=>fuera.push(1),pide:async d=>{pedido.push(plano(d));const r=Object.keys(d).length&&contesta?contesta(d):primero;if(r instanceof Error)throw r;return r}});
  return {N:ctx.N,caja,pedido,fuera,boton:t=>caja.todos().find(e=>e.tag==='button'&&e.textContent.includes(t))};
}

test('Sin enlazar pide la dirección y el código, y los manda tal cual',async()=>{
  const v=await abre(PC(),()=>PC({enlace:ENLACE(),aparatos:[]}));
  const [donde,codigo]=v.caja.todos().filter(e=>e.tag==='input');
  donde.value='https://liv.prueba.test';codigo.value='ABCDE-FGHJK';
  await v.caja.todos().find(e=>e.tag==='form').onsubmit({preventDefault(){}});
  assert.deepEqual(v.pedido.at(-1),{hace:'enlaza',direccion:'https://liv.prueba.test',codigo:'ABCDE-FGHJK'});
  assert.match(v.caja.textContent,/Enlazado con tu servidor/);
});
test('Si no se puede enlazar lo dice sin el código del fallo, y se puede repetir',async()=>{
  const v=await abre(PC(),()=>new Error('No llego al servidor. [SERVIDOR_NO]'));
  await v.caja.todos().find(e=>e.tag==='form').onsubmit({preventDefault(){}});
  assert.match(v.caja.textContent,/No llego al servidor\./);
  assert.doesNotMatch(v.caja.textContent,/SERVIDOR_NO/);
  assert.equal(v.boton('Enlazar LIV').disabled,false);
});
test('Mandar las claves, quitar un aparato y soltar LIV piden un segundo clic; el primero no manda nada',async()=>{
  const con=PC({enlace:ENLACE(),aparatos:[APARATO()]});
  for(const [cual,otra,sale] of [['Mandar mis claves','Pulsa otra vez para',{hace:'claves'}],['Quitar','deja de entrar',{hace:'quita',id:'a1'}],['Soltar LIV del servidor','Pulsa otra vez y dejo',{hace:'suelta'}]]){
    const v=await abre(con,()=>con);
    await v.boton(cual).onclick();
    assert.equal(v.pedido.length,1,cual);
    await v.boton(otra).onclick();
    assert.deepEqual(v.pedido.at(-1),sale);
  }
});
test('Dice qué claves viajan, con todas sus palabras',async()=>{
  for(const [son,dice] of [[['Claude'],/las claves de Claude\. /],[['Claude','tu correo'],/las claves de Claude y de tu correo\. /],[['Claude','Monday','tu correo'],/las claves de Claude, de Monday y de tu correo\. /]])
    assert.match((await abre(PC({enlace:ENLACE(),claves:son,aparatos:[]}))).caja.textContent,dice);
});
test('Con datos en los dos sitios no se mezcla nada sin preguntar',async()=>{
  const v=await abre(PC({enlace:ENLACE({lista:false}),aparatos:[]}),()=>PC({enlace:ENLACE(),aparatos:[]}));
  await v.boton('Usar los del servidor').onclick();
  assert.equal(v.pedido.length,1);
  await v.boton('Pulsa otra vez').onclick();
  assert.deepEqual(v.pedido.at(-1),{hace:'usa'});
});
test('El código para la tablet sale con la dirección; el aparato que mira no se quita a sí mismo, y su nombre va como texto',async()=>{
  const con=PC({direccion:'https://liv.prueba.test',enlace:ENLACE(),aparatos:[APARATO({nombre:'<b>Tablet</b>',este:true})]});
  const v=await abre(con,()=>({...con,nuevo:{codigo:'QWERT-YUPAS',minutos:10}}));
  assert.equal(v.boton('Quitar'),undefined);
  assert.match(v.caja.textContent,/<b>Tablet<\/b>/);
  await v.boton('Añadir una tablet').onclick();
  assert.match(v.caja.textContent,/https:\/\/liv\.prueba\.test .*QWERT-YUPAS/);
});
test('En la ventana del servidor se puede salir, y se vuelve a la entrada',async()=>{
  const v=await abre({servidor:true,direccion:'https://liv.prueba.test',aparatos:[APARATO({este:true})]},()=>({fuera:true}));
  await v.boton('Salir ahora').onclick();
  assert.deepEqual(v.pedido.at(-1),{sal:true});
  assert.equal(v.fuera.length,1);
});
test('Un corte de un momento no se avisa; uno largo, sí',async()=>{
  const {N}=await abre(PC());
  assert.equal(N.tropiezo({enlace:null}),'');
  assert.equal(N.tropiezo({enlace:ENLACE({mal:'No llego.',bien:ahora()-60})}),'');
  assert.match(N.tropiezo({enlace:ENLACE({mal:'No llego.',bien:ahora()-600})}),/no se están poniendo en común\. No llego\./);
  assert.match(N.tropiezo({enlace:ENLACE({lista:false})}),/ya tenía datos/);
});
test('En el navegador de una tablet se ofrece la app y se pasa el aparato con el código puesto; en la app, solo si hay otra más nueva',async()=>{
  const navigator={userAgent:'Mozilla/5.0 (Linux; Android 15; SM-X710) Chrome/140 Safari'}, location={};
  const con={servidor:true,app:2,aparatos:[APARATO({este:true})],dice:''};
  const v=await abre(con,()=>({...con,nuevo:{codigo:'ABCDE-FGHJK',minutos:10,pasa:true}}),{navigator,location});
  v.boton('1. Descargar la app').onclick();
  assert.equal(location.href,'/LIV.apk');
  await v.boton('2. Pasar este aparato').onclick();
  assert.deepEqual(v.pedido.at(-1),{nuevo:'ventana',pasa:true});
  const abrir=v.caja.todos().find(e=>e.tag==='a');
  assert.equal(abrir.href,'intent://alta#Intent;scheme=liv;package=lab.gela.liv;S.codigo=ABCDE-FGHJK;end');
  assert.equal(v.caja.todos().filter(e=>e.textContent==='ABCDE-FGHJK').length,1,'el código sale una vez');
  for(const [mas,sale] of [[{navigator,LivApp:{version:()=>2}},/^((?!app).)*$/s],[{navigator,LivApp:{version:()=>1}},/versión nueva de la app/],[{navigator:{userAgent:'Mozilla/5.0 (Windows NT 10.0) Chrome/140'}},/^((?!app).)*$/s]])
    assert.match((await abre(con,null,mas)).caja.textContent,sale);
  // En una pantalla grande Chrome dice que es un ordenador con Linux. Un PC con Linux, sin tocar la pantalla, no.
  const grande='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36';
  assert.match((await abre(con,null,{navigator:{userAgent:grande,maxTouchPoints:10}})).caja.textContent,/LIV para Android/);
  assert.doesNotMatch((await abre(con,null,{navigator:{userAgent:grande,maxTouchPoints:0}})).caja.textContent,/LIV para Android/);
});
