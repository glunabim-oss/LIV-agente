'use strict';
// node --test tests/compara.test.js
// El antes y el después de un plano: que lo que aún no se ha hecho no se enseña como hecho, y que los números son los del plano.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
class El{
  constructor(tag){this.tag=tag;this.children=[];this._t='';this.className='';this.atributos={};this.classList={add(){},remove(){}}}
  append(...k){this.children.push(...k)} replaceChildren(...k){this._t='';this.children=k}
  setAttribute(c,v){this.atributos[c]=v} showModal(){this.abierta=true} close(){this.abierta=false}
  get textContent(){return this._t+this.children.map(k=>k.textContent).join('')} set textContent(t){this._t=t;this.children=[]}
}
const D=(mas={})=>({v:1,titulo:'Planta.dwg',que:'Limpiar el plano',hoja:[100,50],avisos:[],mide_despues:'10 × 5',despues:null,
  antes:{grupos:{queda:{lineas:[[0,0,10,0]]},borra:{lineas:[[5,5,9,9]]}},cuenta:{queda:3960,borra:1},mide:'10 × 5',avisos:['Aviso de antes.']},...mas});
const HECHO=D({mide_despues:'100 × 50',despues:{grupos:{queda:{lineas:[[0,0,10,0]]},mal:{lineas:[[5,5,9,9]]}},cuenta:{queda:3959,mal:1},mide:'99 × 50',avisos:['Falta un objeto.']}});
async function abre(d){
  const ids={cvHoja:new El('dialog'),cvDentro:new El('div'),cvTitulo:new El('h2'),cvCierra:new El('button')};
  const L=vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../ui/compara.js'),'utf8')+'\n;LivCompara',{document:{getElementById:i=>ids[i],createElement:t=>new El(t)}});
  L.arranca({pide:async()=>{if(d instanceof Error)throw d;return d}});
  const caja=L.pieza('pv_1');await new Promise(r=>setTimeout(r,2));
  const [antes,despues]=caja.children[0].children?.[0]?.children||[];
  return {L,ids,caja,antes,despues,pie:()=>caja.children[2].textContent};
}
test('antes de aprobar se ve lo que se borra, y el otro lado se llama «Previsto»',async()=>{
  const v=await abre(D());
  assert.deepEqual([v.antes.textContent,v.despues.textContent],['Antes','Previsto']);
  assert.equal(v.antes.atributos['aria-pressed'],'true');
  assert.equal(v.pie(),'1 se borra3 960 se quedan');
  v.despues.onclick();
  assert.equal(v.pie(),'3 960 se quedan');
  assert.match(v.caja.textContent,/Mide 10 × 5, y no cambia/);
  assert.match(v.caja.textContent,/Es lo previsto: todavía no se ha hecho/);
  assert.doesNotMatch(v.caja.textContent,/ahora mide|Después/);
});
test('hecho, se abre en lo que ha quedado de verdad, con lo que no cuadra delante',async()=>{
  const v=await abre(HECHO);
  assert.equal(v.despues.textContent,'Después');
  assert.equal(v.despues.atributos['aria-pressed'],'true');
  assert.equal(v.pie(),'1 no cuadra3 959 siguen');
  assert.match(v.caja.textContent,/Medía 10 × 5 y ahora mide 99 × 50\. Lo previsto era 100 × 50/);
  assert.match(v.caja.textContent,/Leído del plano después del cambio\.Falta un objeto/);
  assert.doesNotMatch(v.caja.textContent,/Aviso de antes/,'cada lado, sus avisos');
  v.caja.children[0].children[1].onclick();
  assert.deepEqual([v.ids.cvHoja.abierta,v.ids.cvTitulo.textContent],[true,'Limpiar el plano · Planta.dwg']);
});
test('si ya no está guardado, se dice',async()=>{
  const v=await abre(Error('Este dibujo ya no está guardado: conservo los últimos.'));
  assert.match(v.caja.textContent,/ya no está guardado/);
});
test('sin haber vuelto a leer el plano no hay «Después»: se dice, y lo que se ve es lo previsto',async()=>{
  const v=await abre(D({sin_lectura:true,mide_despues:'100 × 50'}));
  assert.equal(v.despues.textContent,'Previsto');
  assert.equal(v.despues.atributos['aria-pressed'],'true');
  assert.match(v.caja.textContent,/Sin lectura posterior: no he podido volver a leer el plano/);
  assert.match(v.caja.textContent,/Medía 10 × 5\. Previsto: 100 × 50/);
  assert.doesNotMatch(v.caja.textContent,/ahora mide/);
});
