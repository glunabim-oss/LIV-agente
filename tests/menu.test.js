'use strict';
const test=require('node:test'), assert=require('node:assert/strict'), vm=require('node:vm'), fs=require('node:fs'), path=require('node:path');
const ui=n=>fs.readFileSync(path.join(__dirname,'..','ui',n),'utf8');

class El{
  constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.style={};this.className='';this.attrs={};this.dataset={};this.parentElement=null;
    this.classList={contains:c=>this.className.split(' ').includes(c)}}
  append(...h){for(const x of h){x.parentElement=this;this.children.push(x)}}
  setAttribute(k,v){this.attrs[k]=v}
  remove(){this.parentElement.children=this.parentElement.children.filter(x=>x!==this)}
  contains(x){for(;x;x=x.parentElement)if(x===this)return true;return false}
  getBoundingClientRect(){return {left:0,bottom:20,width:220,height:200}}
  querySelectorAll(t){return this.children.filter(x=>x.tagName===t.toUpperCase())}
  focus(){El.foco=this}
  click(){this.onclick&&this.onclick()}
  dispatchEvent(e){this.recibe=e;return !this.sequeda}
}
function abre({nube,lleva={}}={}){
  const oye={}, hecho=[], body=new El('body');let elegido='';
  if(nube)body.dataset.nube='';
  const portapapeles={writeText:async t=>{hecho.push(['copia',t])},read:async()=>{if(lleva.no)throw Error('no');return [{types:Object.keys(lleva),getType:async t=>new Blob([lleva[t]],{type:t})}]}};
  const caja={navigator:{clipboard:portapapeles},innerWidth:1000,innerHeight:700,Blob,File,Math,String,
    DataTransfer:class{constructor(){this.d={};this.files=[];this.items={add:f=>this.files.push(f)}}setData(t,x){this.d[t]=x}getData(t){return this.d[t]||''}get types(){return [...Object.keys(this.d),...(this.files.length?['Files']:[])]}},
    ClipboardEvent:class{constructor(t,x){Object.assign(this,x,{type:t})}},
    addEventListener:(q,f)=>{(oye[q]=oye[q]||[]).push(f)},
    document:{body,get activeElement(){return El.foco||body},createElement:t=>new El(t),querySelectorAll:()=>[],execCommand:(q,_,x)=>hecho.push([q,x]),
      getSelection:()=>({isCollapsed:!elegido,toString:()=>elegido}),addEventListener:(q,f)=>{(oye[q]=oye[q]||[]).push(f)}}};
  const L=vm.runInNewContext(ui('menu.js')+'\n;LivMenu',caja);
  L.arranca({escribe:t=>hecho.push(['escribe',t]),pregunta:()=>hecho.push(['pregunta']),ajustes:()=>hecho.push(['ajustes']),dice:t=>hecho.push(['dice',t])});
  const menu=()=>body.children.find(x=>x.className==='oc-menu');
  const da=(q,e)=>{let parado=false;const ev={preventDefault(){parado=true},stopPropagation(){},...e};for(const f of oye[q]||[])f(ev);return parado};
  return {L,body,hecho,menu,da,elige:t=>{elegido=t},derecho:(en,mas)=>da('contextmenu',{target:en,clientX:950,clientY:650,pointerType:'mouse',...mas}),
    dice:()=>menu()?menu().children.map(b=>b.tagName==='HR'?'—':b.children[0].textContent):null,
    pulsa:t=>menu().children.find(b=>b.children[0]&&b.children[0].textContent===t).onclick(),espera:()=>new Promise(r=>setTimeout(r,5))};
}
test('El botón derecho enseña lo que se puede hacer con esa pieza, y no el menú del navegador',()=>{
  const v=abre(), li=new El('li'), dentro=new El('b');li.append(dentro);v.body.append(li);
  li.opciones=()=>[['Abrir',()=>v.hecho.push(['abre'])],['Responder',()=>{}]];
  assert.equal(v.derecho(dentro),true,'el del navegador no sale');
  assert.deepEqual(v.dice(),['Abrir','Responder']);
  assert.deepEqual([v.menu().style.left,v.menu().style.top],['772px','450px'],'cabe en la ventana aunque se pulse en la esquina');
  v.pulsa('Abrir');
  assert.deepEqual(v.hecho,[['abre']]);assert.equal(v.menu(),undefined);
});
test('Con texto elegido se copia o se le pregunta a LIV; donde no hay nada, lo de siempre',async()=>{
  const v=abre(), p=new El('p');v.body.append(p);
  v.derecho(p);assert.deepEqual(v.dice(),['Preguntar a LIV','Ajustes']);
  v.elige('caudal de 1.200 m³/h');
  v.derecho(p);assert.deepEqual(v.dice(),['Copiar','Preguntar a LIV por esto']);
  v.pulsa('Copiar');v.derecho(p);v.pulsa('Preguntar a LIV por esto');
  assert.deepEqual(v.hecho,[['copia','caudal de 1.200 m³/h'],['escribe','Sobre «caudal de 1.200 m³/h»: ']]);
});
test('Donde se escribe: cortar, copiar y pegar; una clave no se copia, y con Mayúsculas sale el corrector',()=>{
  const v=abre(), c=new El('input');Object.assign(c,{type:'text',selectionStart:0,selectionEnd:0});v.body.append(c);
  v.derecho(c);assert.deepEqual(v.dice(),['Deshacer','—','Pegar','Seleccionar todo']);
  c.selectionEnd=4;v.derecho(c);assert.deepEqual(v.dice(),['Deshacer','—','Cortar','Copiar','Pegar','Seleccionar todo']);
  c.type='password';v.derecho(c);assert.deepEqual(v.dice(),['Deshacer','—','Pegar','Seleccionar todo']);
  assert.equal(v.derecho(c,{shiftKey:true}),false);
});
test('Pegar avisa a quien escucha y, si nadie se lo queda, escribe; una captura llega como archivo',async()=>{
  let v=abre({lleva:{'text/plain':'hola'}}), c=new El('textarea');v.body.append(c);
  v.derecho(c);v.pulsa('Pegar');await v.espera();
  assert.equal(c.recibe.clipboardData.getData('text/plain'),'hola');assert.deepEqual(v.hecho,[['insertText','hola']]);
  v=abre({lleva:{'image/png':'x'}});c=new El('textarea');c.sequeda=true;v.body.append(c);
  v.derecho(c);v.pulsa('Pegar');await v.espera();
  assert.equal(c.recibe.clipboardData.files[0].name,'captura.png');assert.deepEqual(v.hecho,[]);
  v=abre({lleva:{no:1}});c=new El('textarea');v.body.append(c);
  v.derecho(c);v.pulsa('Pegar');await v.espera();
  assert.match(v.hecho[0][1],/Ctrl \+ V/);
});
test('Se cierra con Esc, con un clic fuera o al desplazar; y con el dedo no sale',()=>{
  const v=abre(), p=new El('p');v.body.append(p);
  for(const cierra of [()=>v.da('keydown',{key:'Escape'}),()=>v.da('pointerdown',{target:p}),()=>v.da('scroll',{target:p}),()=>v.da('blur',{})]){v.derecho(p);assert.ok(v.menu());cierra();assert.equal(v.menu(),undefined)}
  assert.equal(v.derecho(p,{pointerType:'touch'}),false);assert.equal(v.menu(),undefined);
});
test('Guardar la página, imprimirla o ver su código no hace nada en la ventana de LIV; en un navegador sí',()=>{
  const v=abre(), p=new El('p'), hoja=new El('div');hoja.isContentEditable=true;
  for(const key of ['s','p','u'])assert.equal(v.da('keydown',{key,ctrlKey:true,target:p}),true,key);
  assert.equal(v.da('keydown',{key:'u',ctrlKey:true,target:hoja}),false,'ahí subraya');
  assert.equal(v.da('keydown',{key:'c',ctrlKey:true,target:p}),false);
  assert.equal(abre({nube:true}).da('keydown',{key:'p',ctrlKey:true,target:p}),false);
});
