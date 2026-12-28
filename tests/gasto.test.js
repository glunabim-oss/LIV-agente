'use strict';
// node --test tests/gasto.test.js
// El modelo hecho aparte y los topes (ui/gasto.js): qué enseñan, y que nada se pone sin el clic.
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
const boton=(e,t)=>todos(e,'button').find(b=>b.textContent===t);
const BIEN={n:3,titulo:'Caldera',usd:1.234,boceto:{boceto:'b12',nombre:'Caldera mural',medidas:'450 × 345 × 763',revisado:true,vale:true,pegas:[]}};
const manos=(mas={})=>{const m={hecho:[],foto:async n=>'blob:'+n,pon:async n=>m.hecho.push(['pon',n]),quita:()=>m.hecho.push(['quita']),cambia:t=>m.hecho.push(['cambia',t]),...mas};return m};

test('Un modelo revisado: el dibujo, sus medidas, lo que costó y el botón de ponerlo',async()=>{
  const m=manos(), t=G.dibujo(BIEN,m);
  await espera();
  assert.equal(todos(t,'img')[0].src,'blob:3');
  assert.match(t.textContent,/Claude: 1,23 \$/);
  assert.match(t.textContent,/450 × 345 × 763 mm/);
  assert.match(t.textContent,/Revisado: se parece/);
  assert.deepEqual(m.hecho,[],'nada se pone sin pulsar');
  await boton(t,'Ponerlo en SketchUp').onclick();
  assert.deepEqual(m.hecho,[['pon',3]]);
  assert.match(t.textContent,/Puesto en tu modelo/);
  const n=G.dibujo(BIEN,manos({pon:async()=>({puesto:'Caldera mural',modelo:'Caldera mural',nuevo:true})}));
  await boton(n,'Ponerlo en SketchUp').onclick();
  assert.match(n.textContent,/modelo nuevo, «Caldera mural».*Ctrl\+S/);
  assert.doesNotMatch(n.textContent,/no ha cerrado/);
  const f=G.dibujo(BIEN,manos({pon:async()=>({modelo:'Sala',abiertas:'chapa de fondo'})}));
  await boton(f,'Ponerlo en SketchUp').onclick();
  assert.match(f.textContent,/Puesto en «Sala».*Está entero.*no ha cerrado como sólido: chapa de fondo\./,'una pieza no tira el modelo');
  assert.equal(boton(t,'Ponerlo en SketchUp'),undefined,'dos clics lo pondrían dos veces');
});
test('Si no se puede poner se dice por qué, y se puede volver a probar',async()=>{
  const t=G.dibujo(BIEN,manos({pon:async()=>{throw Error('Abre un modelo en SketchUp. [PROGRAMA_CERRADO]')}}));
  await boton(t,'Ponerlo en SketchUp').onclick();
  assert.equal(todos(t,'p').at(-1).textContent,'Abre un modelo en SketchUp.','sin el código');
  assert.equal(boton(t,'Ponerlo en SketchUp').disabled,false);
});
test('Con pegas o sin revisar no se dice que está bien',()=>{
  const pegas=G.dibujo({...BIEN,boceto:{...BIEN.boceto,vale:false,pegas:['El frontal es plano','<b>Falta</b> el mando']}},manos());
  assert.match(pegas.textContent,/aún le ve pegas/);
  assert.deepEqual(todos(pegas,'li').map(l=>l.textContent),['El frontal es plano','<b>Falta</b> el mando']);
  const sin=G.dibujo({...BIEN,boceto:{...BIEN.boceto,vale:false,revisado:false}},manos());
  assert.match(sin.textContent,/Sin revisar/);
  assert.doesNotMatch(sin.textContent,/se parece a las fotos/);
});
test('Cambiarle algo deja la frase empezada con el número del boceto',()=>{
  const m=manos();
  boton(G.dibujo(BIEN,m),'Cambiarle algo').onclick();
  assert.match(m.hecho[0][1],/boceto b12\) cámbiale $/);
});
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
