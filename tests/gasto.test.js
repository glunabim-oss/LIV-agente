'use strict';
// node --test tests/gasto.test.js
// Los topes de gasto (ui/gasto.js).
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const espera=(ms=5)=>new Promise(r=>setTimeout(r,ms));
function nodo(tag){
  const e={tag,className:'',hijos:[],attrs:{},_t:'',append(...x){e.hijos.push(...x)},replaceChildren(...x){e.hijos=[...x]},setAttribute(k,v){e.attrs[k]=v},remove(){e.fuera=true}};
  Object.defineProperty(e,'textContent',{get:()=>e._t+e.hijos.map(h=>h.textContent).join(' '),set:v=>{e._t=v}});
  return e;
}
const G=vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../ui/gasto.js'),'utf8')+'\n;LivGasto',{document:{createElement:nodo}});
const todos=(e,tag)=>[...(e.tag===tag?[e]:[]),...e.hijos.flatMap(h=>todos(h,tag))];
test('Los topes: se ven, se cambian, se quitan, y un número raro se dice',async()=>{
  let caja, d={mes:null,modelo:3,encargo:1,gastado:4.2};
  const pedido=[];
  await G.ajustes({pon:c=>{caja=c},pide:async x=>{pedido.push({...x});if(x.tope_mes==='mucho')throw Error('Pon una cantidad en dólares. [TOPE_RARO]');
    if('tope_mes' in x)d={...d,mes:x.tope_mes?Number(x.tope_mes):null};return d}});
  const casilla=()=>todos(caja,'input')[0];
  assert.match(caja.textContent,/4,20 \$/);
  assert.equal(todos(caja,'meter').length,0,'sin tope no hay barra');
  casilla().value='50';await casilla().onchange();await espera();
  assert.deepEqual(pedido.at(-1),{tope_mes:'50'});
  assert.match(caja.textContent,/4,20 \$ de 50,00 \$/);
  assert.equal(todos(caja,'meter')[0].value,4.2);
  casilla().value='mucho';await casilla().onchange();await espera();
  assert.match(caja.textContent,/Pon una cantidad en dólares\./);
  casilla().value='';await casilla().onchange();await espera();
  assert.equal(todos(caja,'meter').length,0);
});
