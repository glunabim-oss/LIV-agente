'use strict';
// node --test tests/planos.test.js
// La lista de cambios por plano, contra una página fingida.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const ui=n=>fs.readFileSync(path.join(__dirname,'../ui',n),'utf8');
class El{
  constructor(tag){this.tag=tag;this.children=[];this.hidden=false;this._t='';this.className='';this.open=false;this.atributos={}}
  append(...k){this.children.push(...k)} replaceChildren(...k){this.children=k}
  setAttribute(n,v){this.atributos[n]=v} showModal(){this.open=true} close(){this.open=false}
  get textContent(){return this._t+this.children.map(k=>k.textContent).join('')} set textContent(t){this._t=t;this.children=[]}
}
const C=(id,mas={})=>({id,que:'Limpiar el plano',cuando:'Hoy, 18:20',puntos:['Borra 3 objetos'],dice:'Hecho y comprobado.',color:'bien',copia:'si',misma:false,sin_carpeta:false,...mas});
const P=(clave,nombre,cambios,mas={})=>({clave,nombre,carpeta:'C:\\\\Obras',obra:'ID-014 Torre Norte',hechos:cambios.length,duda:false,ultimo:'Hoy, 18:20',cambios,...mas});
function abre(responde){
  const ids=Object.fromEntries([...ui('index.html').matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El(id)])), pedidas=[];
  const L=vm.runInNewContext(ui('planos.js')+'\n;LivPlanos',{document:{getElementById:i=>ids[i],createElement:t=>new El(t)}});
  L.arranca({pide:async c=>{pedidas.push({...c});return responde(c)},fallo:e=>e.message});
  return {L,ids,pedidas};
}
const busca=(e,f,out=[])=>{for(const k of e.children){if(f(k))out.push(k);busca(k,f,out)}return out};
const lista=planos=>c=>c.abre?{dice:'Abierta. Es de solo lectura.'}:c.carpeta?{dice:'Abierta la carpeta.'}:{planos,guarda:10};

test('al lado salen los últimos planos, y sin ninguno no sale nada',()=>{
  const v=abre(lista([]));
  v.L.pinta({filas:[],total:0});
  assert.equal(v.ids.plLado.hidden,true);
  v.L.pinta({filas:[P('a','Planta.dwg',[C('1')]),P('b','Corte.dwg',[C('2')],{duda:true})],total:7});
  assert.equal(v.ids.plLado.hidden,false);
  assert.deepEqual(v.ids.plFilas.children.map(b=>b.textContent),['Planta.dwgID-014 Torre Norte1 cambio · Hoy, 18:20','Corte.dwgID-014 Torre NorteHay que mirarlo · Hoy, 18:20']);
  assert.deepEqual([v.ids.plTodos.textContent,v.ids.plTodos.className],['Planos cambiados: 7','tr-liso']);
  v.L.pinta(undefined);
  assert.equal(v.ids.plLado.hidden,true);
});
test('al pulsar un plano se abre la hoja en ese, con sus cambios, y se pasa a otro',async()=>{
  const v=abre(lista([P('a','Planta.dwg',[C('1')]),P('b','Corte.dwg',[C('2'),C('3',{que:'Centrar',puntos:[]})])]));
  await v.L.abre('b');
  assert.deepEqual([v.ids.plHoja.open,v.ids.plNombre.textContent,v.ids.plCambios.children.length],[true,'Corte.dwg',2]);
  assert.deepEqual(v.ids.plPlanos.children.map(b=>b.atributos['aria-pressed']),['false','true']);
  v.ids.plPlanos.children[0].onclick();
  assert.deepEqual([v.ids.plNombre.textContent,v.ids.plCambios.children.length],['Planta.dwg',1]);
  assert.match(v.ids.plPie.textContent,/10 últimas/);
});
test('cada copia se abre por el número de su cambio, y se dice lo que contesta',async()=>{
  const v=abre(lista([P('a','Planta.dwg',[C('1',{misma:true}),C('2',{copia:'ya_no'}),C('3',{copia:'',sin_carpeta:true})])]));
  await v.L.abre('a');
  const botones=busca(v.ids.plCambios,e=>e.tag==='button');
  assert.equal(botones.length,1,'solo la que sigue ahí');
  const texto=v.ids.plCambios.textContent;
  for(const t of [/misma copia/,/ya no está/,/no su carpeta/])assert.match(texto,t);
  await botones[0].onclick();
  assert.deepEqual(v.pedidas.at(-1),{abre:'1'});
  assert.deepEqual([v.ids.plDice.textContent,botones[0].disabled],['Abierta. Es de solo lectura.',false]);
});
test('si algo falla se dice en la propia hoja',async()=>{
  const v=abre(()=>{throw Error('No puedo abrir el historial.')});
  await v.L.abre();
  assert.deepEqual([v.ids.plDice.textContent,v.ids.plDice.className],['No puedo abrir el historial.','pl-dice mal']);
  assert.equal(v.ids.plHoja.open,true);
});
