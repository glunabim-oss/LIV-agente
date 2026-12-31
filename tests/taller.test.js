'use strict';
// node --test tests/taller.test.js
// El sitio de trabajo contra una página fingida: que las imágenes suben, se ven, se quitan y salen con el
// mensaje; que si el turno falla vuelven; y que el programa elegido dice la verdad de cómo está.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const ui=n=>fs.readFileSync(path.join(__dirname,'../ui',n),'utf8');
const espera=(ms=5)=>new Promise(r=>setTimeout(r,ms));
class El{
  constructor(tag){this.tag=tag;this.children=[];this.hidden=false;this._t='';this.className='';this.clics=0}
  append(...k){this.children.push(...k)} replaceChildren(...k){this.children=k}
  setAttribute(){} click(){this.clics++}
  get textContent(){return this._t+this.children.map(k=>k.textContent).join('')} set textContent(t){this._t=t;this.children=[]}
}
const P=(id,nombre,mas={})=>({id,nombre,estado:'puesta',dice:'',...mas});
const PANEL=(mas={})=>({programas:[P('revit','Revit'),P('autocad','AutoCAD',{estado:'falta'}),P('blender','Blender',{cerrado:true,dice:'Abre Blender para usarlo.'})],
  elegido:'',imagenes:[],vista:null,actos:[],...mas});
function abre(panel=PANEL(),{medida=[800,600],sube,papeles=false}={}){
  const ids=Object.fromEntries([...ui('index.html').matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El(id)])), oye={}, hecho=[];
  let n=0;
  const caja={console,URL:{createObjectURL:b=>'blob:'+(b.name||'hecha'),revokeObjectURL:u=>hecho.push(['suelta',u])},
    document:{getElementById:i=>ids[i],addEventListener:(q,f)=>{oye[q]=f},createElement:t=>{const e=new El(t);
      if(t==='canvas'){e.getContext=()=>({fillRect(){},drawImage:(d,x,y,w,h)=>hecho.push(['dibuja',w,h])});e.toBlob=(r,tipo)=>r({type:tipo,size:10,name:'rehecha'})}
      return e}},
    LIV_ESPERA:1,createImageBitmap:async a=>{if(a.rota)throw Error('x');return {width:medida[0],height:medida[1],close(){}}}};
  caja.window=caja;caja.setTimeout=setTimeout;
  const T=vm.runInNewContext(ui('taller.js')+'\n;LivTaller',caja);
  T.arranca({pide:async c=>{hecho.push(['pide',{...c}]);if(c.programa!==undefined)panel.elegido=c.programa;return panel},
    sube:sube||(async(f,nombre)=>{hecho.push(['sube',nombre,f.type]);return {n:++n}}),quita:async k=>hecho.push(['quita',k]),
    papeles:()=>papeles,subePapel:async a=>{hecho.push(['papel',a.name]);if(a.malo)throw Error('no vale');return {n:++n}},quitaPapel:async k=>hecho.push(['quitaPapel',k]),
    foto:async k=>'blob:vista'+k,di:t=>hecho.push(['di',t]),fallo:e=>hecho.push(['fallo',e.message]),barra:()=>hecho.push(['barra']),conecta:c=>hecho.push(['conecta',c]),
    ahora:(d,suyo)=>hecho.push(['ahora',suyo]),reconecta:async c=>{hecho.push(['reconecta',c]);panel.reconecta&&panel.reconecta()}});
  return {T,ids,oye,hecho,panel,de:q=>hecho.filter(h=>h[0]===q)};
}
const foto=(name='plano.png',mas={})=>({name,type:'image/png',size:2000,...mas});

test('pegar una captura la sube, la enseña encima de la barra y abre la barra',async()=>{
  const v=abre();
  let parado=0;
  const pega=(tag,id)=>v.oye.paste({target:{tagName:tag,id},clipboardData:{files:[foto('image.png')]},preventDefault(){parado++}});
  pega('INPUT','oNombre');
  assert.equal(parado,0,'en un formulario, pegar es cosa del formulario');
  pega('TEXTAREA','dicho');
  assert.deepEqual([parado,v.T.puestas(),v.ids.imagenes.hidden],[1,1,false]);
  await v.T.listas();await espera();
  assert.deepEqual(v.de('sube'),[['sube','captura 1','image/png']]);
  assert.equal(v.ids.imagenes.children.length,1);
  assert.equal(v.de('barra').length,1);
});
test('salen con el mensaje y dejan de estar puestas; si el turno falla, vuelven',async()=>{
  const v=abre();
  assert.equal(v.T.recibe([foto('a.png'),{name:'x.pdf',type:'application/pdf'},{name:'y.svg',type:'image/svg+xml'}]),1,'solo imágenes');
  await v.T.listas();await espera();
  assert.deepEqual([...v.T.van()].map(f=>f.nombre),['a.png']);
  assert.deepEqual([v.T.puestas(),v.ids.imagenes.hidden],[0,true]);
  await v.T.trae();
  assert.equal(v.T.puestas(),0);
  v.panel.imagenes=[{n:1,nombre:'a.png'}];
  await v.T.trae();
  assert.equal(v.T.puestas(),1);
  v.ids.imagenes.children[0].children[1].onclick();
  await espera();
  assert.deepEqual([v.T.puestas(),v.de('quita')],[0,[['quita',1]]]);
});
test('varias pegadas a la vez quedan en su orden y con su número, aunque una tarde más o falle',async()=>{
  const suben=[],v=abre(undefined,{sube:async(f,nombre)=>{suben.push(nombre);await new Promise(r=>setTimeout(r,f.size));if(f.size===4)throw Error('se cortó');return {n:suben.length}}});
  v.T.recibe([foto('image.png',{size:30}),foto('image.png',{size:4}),foto('image.png',{size:1})]);
  await v.T.listas();await espera();
  assert.deepEqual(suben,['captura 1','captura 2','captura 2'],'la que falla deja su número libre');
  assert.deepEqual([...v.T.van()].map(f=>[f.n,f.nombre]),[[1,'captura 1'],[3,'captura 2']]);
});
test('una imagen enorme se reduce, y la que no se abre o no sube se dice',async()=>{
  let v=abre(PANEL(),{medida:[6000,3000]});
  v.T.recibe([foto()]);await v.T.listas();
  assert.deepEqual(v.de('dibuja'),[['dibuja',2000,1000]]);
  v.T.recibe([foto('rota.png',{rota:true})]);await v.T.listas();
  assert.match(v.de('fallo')[0][1],/No he podido abrir «rota\.png»/);
  v=abre(PANEL(),{sube:async()=>{throw Error('Caben 6 imágenes de una vez.')}});
  v.T.recibe([foto()]);await v.T.listas();await espera();
  assert.deepEqual([v.T.puestas(),v.de('fallo')[0][1]],[0,'Caben 6 imágenes de una vez.']);
});
test('el programa elegido dice cómo está, y solo sugiere lo que se puede pedir ya',async()=>{
  const v=abre();
  await v.T.trae();
  assert.deepEqual(v.ids.tPrograma.children.map(g=>g.label||g.textContent),['Ninguno en concreto','Conectados','Sin conectar']);
  const elige=async id=>{v.ids.tPrograma.value=id;v.ids.tPrograma.onchange();await espera()};
  await elige('revit');
  assert.match(v.ids.tEstado.textContent,/^Conectado\. Lo que cambie en Revit te lo enseño antes/);
  assert.equal(v.ids.tConecta.hidden,true);
  v.ids.tFrases.children[0].onclick();
  assert.deepEqual(v.de('di'),[['di','¿Qué vista tengo abierta?']]);
  await elige('blender');
  assert.equal(v.ids.tEstado.textContent,'Abre Blender para usarlo.');
  await elige('autocad');
  assert.match(v.ids.tEstado.textContent,/aún no está conectado/);
  assert.equal(v.ids.tFrases.children.length,0);
  v.ids.tConecta.onclick();
  assert.deepEqual(v.de('conecta'),[['conecta','autocad']]);
});
test('se ve lo último que ha enseñado el programa y lo que LIV ha hecho en él',async()=>{
  const v=abre(PANEL({elegido:'revit',vista:{n:7,programa:'Revit',accion:'get_view_image'},
    actos:[{cuando:'10:02',accion:'move_element',como:'cambia',bien:true},{cuando:'10:01',accion:'x',como:'mira',bien:false}]}));
  await v.T.trae();await espera();
  assert.deepEqual([v.ids.tVista.hidden,v.ids.tFoto.src,v.ids.tFotoGrande.src],[false,'blob:vista7','blob:vista7']);
  let abierta=0;v.ids.tGrande.showModal=()=>{abierta++};v.ids.tGrande.close=()=>{abierta--};
  v.ids.tAmplia.onclick();assert.equal(abierta,1,'un clic la agranda');v.ids.tEncoge.onclick();assert.equal(abierta,0);
  assert.deepEqual(v.ids.tActos.children.map(li=>li.children.map(c=>c.textContent)),[['move element','cambió · 10:02'],['x','falló · 10:01']]);
});

test('un programa que no contesta se vuelve a probar aquí mismo, y el que nunca se conectó va a Conexiones',async()=>{
  const v=abre(PANEL({elegido:'blender'})), b=v.panel.programas[2];
  let miradas=0;
  v.panel.reconecta=()=>{b.estado='yendo';Object.defineProperty(b,'estado',{configurable:true,get:()=>++miradas>6?'puesta':'yendo'});b.cerrado=false};
  await v.T.trae();
  assert.deepEqual([v.ids.tConecta.hidden,v.ids.tConecta.textContent],[false,'Reconectar']);
  v.ids.tConecta.onclick();await espera(80);
  assert.deepEqual([v.de('reconecta'),v.de('conecta')],[[['reconecta','blender']],[]]);
  assert.equal(v.ids.tConecta.hidden,true,'ya contesta: sobra el botón');
  v.panel.elegido='autocad';await v.T.trae();
  assert.equal(v.ids.tConecta.textContent,'Conectar AutoCAD');
  v.ids.tConecta.onclick();
  assert.deepEqual(v.de('conecta'),[['conecta','autocad']]);
  assert.ok(v.de('ahora').length>1);
});

test('en el PC también se mandan documentos: se ven por su nombre, se quitan y salen con el mensaje; en la tablet, solo imágenes',async()=>{
  const word={name:'Estado de pago.docx',type:''}, v=abre(PANEL(),{papeles:true});
  assert.equal(v.T.recibe([word,foto('a.png'),{name:'carpeta',type:''}]),2,'una carpeta no');
  await v.T.listas();await espera();
  assert.deepEqual([v.de('papel'),v.T.puestas(),v.T.papeles()],[[['papel','Estado de pago.docx']],2,true]);
  assert.equal(v.ids.imagenes.children[0].className,'una papel');
  assert.equal(v.ids.imagenes.children[0].children[0].textContent,'Estado de pago.docx');
  v.T.recibe([{name:'b.exe',type:'',malo:true}]);await v.T.listas();await espera();
  assert.deepEqual([v.de('fallo'),v.T.puestas()],[[['fallo','no vale']],2]);
  v.ids.imagenes.children[0].children[1].onclick();await espera();
  assert.deepEqual([v.de('quitaPapel'),v.T.puestas(),v.T.papeles()],[[['quitaPapel',1]],1,false]);
  v.T.recibe([word]);await v.T.listas();await espera();
  assert.deepEqual([...v.T.van()].map(f=>f.nombre),['a.png','Estado de pago.docx']);
  assert.equal(abre().T.recibe([word]),0);
});
