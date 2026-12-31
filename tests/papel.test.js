'use strict';
// node --test tests/papel.test.js
// Un documento en el chat (ui/papel.js): se ven sus páginas, y el PDF, Word y la carpeta son un clic.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const espera=(ms=5)=>new Promise(r=>setTimeout(r,ms));
function nodo(tag){
  const e={tag,className:'',hijos:[],_t:'',isConnected:true,append(...x){e.hijos.push(...x)},replaceChildren(...x){e._t='';e.hijos=[...x]},setAttribute(){},
    scrollIntoView(){e.visto=true},showModal(){e.abierto=true},close(){e.abierto=false;if(e.onclose)e.onclose()}};
  Object.defineProperty(e,'textContent',{get:()=>e._t+e.hijos.map(h=>h.textContent).join(' '),set:v=>{e._t=v;e.hijos=[]}});
  Object.defineProperty(e,'children',{get:()=>e.hijos});
  return e;
}
const ids={},soltadas=[];
const P=vm.runInNewContext(['cuenta.js','papel.js'].map(n=>fs.readFileSync(path.join(__dirname,'../ui/'+n),'utf8')).join('\n')+'\n;LivPapel',
  {document:{createElement:nodo,getElementById:id=>ids[id]||(ids[id]=nodo('div'))},URL:{revokeObjectURL:u=>soltadas.push(u)},setTimeout});
const todos=(e,tag)=>[...(e.tag===tag?[e]:[]),...e.hijos.flatMap(h=>todos(h,tag))];
const boton=(e,t)=>todos(e,'button').find(b=>b.textContent===t);
const marco=t=>todos(t,'button').find(b=>b.className==='vd-ver');
const D={id:'d_1',nombre:'Oferta.docx',clase:'Word'}, HAY={...D,carpeta:'LIV',sello:'a',lista:true,abierto:false,paginas:3};
function manos(contesta={}){
  const m={pedido:[],fotos:[],hecho:[],pide:async c=>{m.pedido.push(c.hace);const x=contesta[c.hace];if(x instanceof Error)throw x;return typeof x==='function'?x():x||(c.hace==='mira'?HAY:c.hace==='lee'?HAY:{dice:''})},
    foto:async(id,n)=>{m.fotos.push(n);return 'blob:'+n},cambia:t=>m.hecho.push(['cambia',t]),quita:()=>m.hecho.push(['quita'])};
  return m;
}

test('Un documento recién hecho se ve en su chat, y se pasa de página',async()=>{
  const m=manos(), t=P.tarjeta(D,m,true);
  assert.match(t.textContent,/Preparando la vista/);
  await t.lista;
  assert.match(t.textContent,/Oferta\.docx.*Word · 3 páginas · en «LIV».*Página 1 de 3/s);
  assert.equal(todos(t,'img')[0].src,'blob:1');
  await boton(t,'›').onclick();
  assert.deepEqual([m.fotos,todos(t,'img')[0].src],[[1,2],'blob:2']);
  assert.ok(soltadas.includes('blob:1'));
  await boton(t,'›').onclick();assert.equal(boton(t,'›').disabled,true);
});
test('A PDF con un clic, y a Word con otro; si falla se dice y se puede repetir',async()=>{
  const m=manos({pdf:{dice:'Guardado como «Oferta.pdf», en la misma carpeta. Te lo abro.'}}), t=P.tarjeta(D,m,true);
  await t.lista;
  await boton(t,'Guardar en PDF').onclick();
  assert.match(t.textContent,/Guardado como «Oferta\.pdf»/);
  await boton(t,'Editar en Word').onclick();await boton(t,'Carpeta').onclick();
  assert.deepEqual(m.pedido,['mira','pdf','abre','carpeta']);
  boton(t,'Pedir un cambio').onclick();
  assert.deepEqual(m.hecho,[['cambia','En «Oferta.docx», ']]);
  const mal=P.tarjeta(D,manos({pdf:Error('No está Word. [PDF_CON_QUE]')}),true);await mal.lista;
  await boton(mal,'Guardar en PDF').onclick();
  assert.match(mal.textContent,/No está Word\.(?! \[)/);
  assert.equal(boton(mal,'Guardar en PDF').disabled,false);
});
test('Sin vista el documento sigue teniendo sus botones, y se puede volver a probar',async()=>{
  let mal=true;
  const m=manos({mira:()=>{if(mal)throw Error('Word no ha contestado.');return HAY}}), t=P.tarjeta(D,m,true);
  await t.lista;
  assert.match(t.textContent,/No he podido preparar la vista: Word no ha contestado/);
  assert.ok(boton(t,'Editar en Word'));
  mal=false;await boton(t,'Probar otra vez').onclick();
  assert.equal(todos(t,'img').length,1);assert.equal(boton(t,'Probar otra vez'),undefined);assert.ok(boton(t,'›'));
});
test('Al volver de Word con el documento cambiado, la vista se hace otra vez; si sigue igual, no',async()=>{
  let sello='a';
  const m=manos({lee:()=>({...HAY,sello}),mira:()=>({...HAY,sello})}), t=P.tarjeta(D,m,true);
  await t.lista;await P.mira();
  assert.deepEqual(m.pedido,['mira','lee']);
  sello='b';await P.mira();
  assert.deepEqual(m.pedido,['mira','lee','lee','mira']);
  t.isConnected=false;await P.mira();assert.equal(m.pedido.length,4);
});
test('Al reabrir un chat lo que ya estaba hecho se ve, y lo demás espera a que lo pidas; lo cerrado se va',async()=>{
  const m=manos({lee:{...HAY,lista:false,paginas:0}}), t=P.tarjeta(D,m);
  await t.lista;
  assert.match(t.textContent,/Pulsa para verlo aquí/);assert.deepEqual(m.pedido,['lee']);
  await marco(t).onclick();
  assert.deepEqual([m.pedido,todos(t,'img').length],[['lee','mira'],1]);
  const listo=manos(), u=P.tarjeta(D,listo);await u.lista;assert.deepEqual(listo.pedido,['lee','mira']);
  const fuera=manos({lee:{id:'d_1',cerrado:true}});await P.tarjeta(D,fuera).lista;assert.deepEqual(fuera.hecho,[['quita']]);
  const falta=P.tarjeta(D,manos({lee:Error('«Oferta.docx» ya no está donde estaba. [PAPEL_NADA]')}));await falta.lista;
  assert.match(falta.textContent,/ya no está donde estaba\.(?! \[)/);
});
test('En grande van todas las páginas seguidas, desde la que se mira, y al cerrar se sueltan',async()=>{
  const m=manos(), t=P.tarjeta(D,m,true);
  await t.lista;await boton(t,'›').onclick();
  boton(t,'Ver grande').onclick();await espera();
  assert.deepEqual([ids.vdHoja.abierto,ids.vdTitulo.textContent,ids.vdCuantas.textContent,todos(ids.vdDentro,'img').length],[true,'Oferta.docx','3 páginas',3]);
  assert.equal(ids.vdDentro.children[1].visto,true);
  ids.vdCierra.onclick();
  assert.deepEqual([ids.vdHoja.abierto,ids.vdDentro.children.length],[false,0]);
});
test('Un PDF se abre, y no se ofrece pasarlo a PDF; cerrar quita solo la tarjeta',async()=>{
  const m=manos({mira:{...HAY,nombre:'Plano.pdf',clase:'PDF',paginas:1}}), t=P.tarjeta({id:'d_2',nombre:'Plano.pdf',clase:'PDF'},m,true);
  await t.lista;
  assert.deepEqual([boton(t,'Guardar en PDF'),boton(t,'Editar en Word')],[undefined,undefined]);
  assert.ok(boton(t,'Abrirlo'));
  await boton(t,'Cerrar').onclick();
  assert.deepEqual([m.pedido.at(-1),m.hecho],['cierra',[['quita']]]);
});
test('Lo que sigue como en el documento del que salió se marca, se cambia con un clic o se da por bueno',async()=>{
  const dato=(id,dice,alto,donde='')=>({id,dice,alto,donde});
  let hay=[dato('a','Obra: Torre Norte',true),dato('b','$4.350.000',false),dato('c','Planos: 3.150.000',false,'tabla 1, fila 3')];
  const C=mas=>({...HAY,coteja:{con:'Estado de pago',sin_tocar:false,mas:0,faltan:0,fijo:true,datos:hay,...mas}});
  const dichos=[], m=manos({mira:()=>C()}), pide=m.pide;
  m.pide=c=>{if(c.hace!=='bien')return pide(c);dichos.push([c.dato,c.siempre]);hay=hay.filter(x=>x.id!==c.dato);return Promise.resolve(C())};
  const t=P.tarjeta(D,m,true);await t.lista;
  assert.match(t.textContent,/Revisa 3 datos que siguen como en «Estado de pago»\..*Obra: Torre Norte.*Y 2 más/s);
  boton(t,'Cambiarlo').onclick();
  assert.deepEqual(m.hecho,[['cambia','En «Oferta.docx», cambia «Obra: Torre Norte» por ']]);
  await boton(t,'Siempre va así').onclick();
  assert.doesNotMatch(t.textContent,/Torre Norte/);assert.match(t.textContent,/Revisa 2 datos/);
  await boton(t,'Está bien').onclick();
  assert.match(t.textContent,/Revisa 1 dato que sigue/);
  await boton(t,'Está bien').onclick();
  assert.deepEqual(dichos,[['a',true],['b',false],['c',false]]);
  assert.match(t.textContent,/Comparado con «Estado de pago»: no veo ningún dato del anterior/);
  assert.equal(todos(t,'img').length,1,'la hoja no se vuelve a pedir');
});
test('Recién salido del formato, o sin formato: se dice, o no se dice nada; sin vista se marca igual',async()=>{
  const con=async c=>{const t=P.tarjeta(D,manos({mira:{...HAY,coteja:c}}),true);await t.lista;return t.textContent};
  const base={con:'EP',sin_tocar:false,mas:0,faltan:0,fijo:false,datos:[]};
  assert.match(await con({...base,sin_tocar:true}),/Todavía es igual que «EP»/);
  assert.match(await con({...base,faltan:2}),/Quedan 2 datos «Por confirmar»/);
  assert.doesNotMatch(await con(null),/Comparado|Revisa|igual que/);
  const uno={...base,datos:[{id:'a',dice:'Obra: X',alto:true,donde:''}]};
  assert.doesNotMatch(await con(uno),/Siempre va así/,'no salió de un formato guardado');
  const mal=P.tarjeta(D,manos({mira:Error('No está Word.'),lee:{...HAY,coteja:uno}}),true);
  await mal.lista;await espera();
  assert.match(mal.textContent,/No he podido preparar la vista.*|Revisa 1 dato/s);assert.match(mal.textContent,/Revisa 1 dato/);
});
