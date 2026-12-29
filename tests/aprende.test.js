'use strict';
// node --test tests/aprende.test.js
// La hoja de «Lo aprendido» (ui/aprende.js).
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const espera=(ms=5)=>new Promise(r=>setTimeout(r,ms));
function nodo(tag){
  const e={tag,className:'',hijos:[],attrs:{},_t:'',append(...x){e.hijos.push(...x)},replaceChildren(...x){e.hijos=[...x]},setAttribute(k,v){e.attrs[k]=v}};
  Object.defineProperty(e,'textContent',{get:()=>e._t+e.hijos.map(h=>h.textContent).join(' '),set:v=>{e._t=v}});
  Object.defineProperty(e,'children',{get:()=>e.hijos});
  return e;
}
const A=vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../ui/aprende.js'),'utf8')+'\n;LivAprende',{document:{createElement:nodo}});
const todos=(e,tag)=>[...(e.tag===tag?[e]:[]),...e.hijos.flatMap(h=>todos(h,tag))];
const UNA={n:4,habilidad:'plano-autocad',regla:'Los planos se escalan en metros.',cita:'siempre en metros',de:'correccion',cuando:'2026-12-29',antes:''};
test('Lo aprendido: se ve de dónde sale, se olvida, se recupera y se apaga',async()=>{
  let caja, d={encendido:true,caben:80,lecciones:[UNA,{...UNA,n:5,habilidad:'',regla:'Contesta en dos frases.',de:'trabajo',cita:'',antes:'Contesta en tres frases.'}],quitadas:[]};
  const pedido=[];
  await A.ajustes({pon:c=>{caja=c},pide:async x=>{pedido.push({...x});
    if(x.que==='quita')d={...d,lecciones:d.lecciones.filter(y=>y.n!==x.n),quitadas:[{n:x.n,regla:UNA.regla}]};
    if(x.que==='vuelve')d={...d,lecciones:[UNA],quitadas:[]};
    if(x.que==='cambia')throw Error('No se pudo guardar. [DISCO]');return d}});
  assert.match(caja.textContent,/Para todo/);
  assert.match(caja.textContent,/Plano autocad/);
  assert.match(caja.textContent,/Me dijiste: «siempre en metros» · 29\/12\/2026/);
  assert.match(caja.textContent,/De un tropiezo haciendo un trabajo/);
  assert.match(caja.textContent,/Antes: Contesta en tres frases\./);
  const pulsa=nombre=>todos(caja,'button').find(b=>b.ariaLabel===nombre).onclick();
  await pulsa('Olvidar: '+UNA.regla);await espera();
  assert.deepEqual(pedido.at(-1),{que:'quita',n:4});
  assert.match(caja.textContent,/Olvidado\./);
  await pulsa('Recuperar: '+UNA.regla);await espera();
  assert.deepEqual(pedido.at(-1),{que:'vuelve',n:4});
  const casilla=todos(caja,'input')[0];casilla.checked=false;await casilla.onchange();await espera();
  assert.deepEqual(pedido.at(-1),{que:'cambia',encendido:false});
  assert.match(caja.textContent,/No se pudo guardar\./);
  assert.doesNotMatch(caja.textContent,/\[DISCO\]/);
});
test('Sin nada aprendido, dice cómo se hace; y si no cabe más, también',async()=>{
  let caja;
  await A.ajustes({pon:c=>{caja=c},pide:async()=>({encendido:true,caben:80,lecciones:[],quitadas:[]})});
  assert.match(caja.textContent,/Corrígeme como a cualquiera/);
  await A.ajustes({pon:c=>{caja=c},pide:async()=>({encendido:true,caben:1,lecciones:[UNA],quitadas:[]})});
  assert.match(caja.textContent,/No me cabe más/);
});
