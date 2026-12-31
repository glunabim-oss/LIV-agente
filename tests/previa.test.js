'use strict';
// node --test tests/previa.test.js
// Cómo quedaría un documento, dentro de la tarjeta que espera el clic (ui/previa.js).
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
function nodo(tag){
  const e={tag,className:'',hijos:[],textContent:'',append(...x){e.hijos.push(...x)},replaceChildren(...x){e.hijos=[...x]}};
  return e;
}
const P=vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../ui/previa.js'),'utf8')+'\n;LivPrevia',{document:{createElement:nodo}});
const un=()=>new Promise(r=>setTimeout(r,5));
async function monta(d,imagen){
  const pedidas=[], sueltas=[];
  const c=P.pieza('v_1',{mira:async()=>{if(d instanceof Error)throw d;return d},imagen:async x=>{pedidas.push([x.pagina,x.antes]);return imagen?imagen(x):'blob:'+x.pagina+x.antes},suelta:u=>sueltas.push(u)});
  await un();
  const [dice,pie,img]=c.hijos;
  return {c,dice,img,pie,pedidas,sueltas,boton:t=>pie.hijos.find(b=>b.textContent.startsWith(t))};
}
test('Sale la página que cambia; con un clic, la de ahora, y con otro, la siguiente que cambia',async()=>{
  const v=await monta({paginas:[2,3],de:4,eran:4});
  assert.deepEqual([v.dice.textContent,v.img.src,v.img.hidden],['Así quedaría · página 2 de 4','blob:2false',false]);
  v.boton('Ver cómo está ahora').onclick();await un();
  assert.deepEqual([v.dice.textContent,v.img.src],['Cómo está ahora · página 2 de 4','blob:2true']);
  v.boton('Otra página que cambia (1 de 2)').onclick();await un();
  assert.equal(v.dice.textContent,'Cómo está ahora · página 3 de 4');
  v.boton('Ver cómo quedaría').onclick();await un();
  v.img.onload();
  assert.deepEqual([v.img.src,v.sueltas],['blob:3false',['blob:3false']]);
});
test('Con una sola página no ofrece otra; si es nueva o no se nota, lo dice',async()=>{
  const v=await monta({paginas:[1],de:1,eran:1,iguales:true});
  assert.deepEqual([v.dice.textContent,v.pie.hijos.length],['Así quedaría. En la página no se nota',1]);
  const w=await monta({paginas:[3],de:3,eran:2});
  w.boton('Ver cómo está ahora').onclick();await un();
  assert.deepEqual([w.img.hidden,w.dice.textContent,w.pedidas.length],[true,'Esa página ahora no existe: es nueva.',1]);
});
test('Si no se puede preparar, lo dice sin código y no estorba',async()=>{
  const v=await monta(Error('PDF_SIN_WORD: Word no contesta.'));
  assert.deepEqual([v.dice.textContent,v.img.hidden,v.pie.hidden],['No puedo enseñarte la página: Word no contesta.',true,true]);
  const w=await monta({paginas:[1],de:1,eran:1},()=>{throw Error('Se cortó.')});
  assert.match(w.dice.textContent,/Se cortó/);
});
