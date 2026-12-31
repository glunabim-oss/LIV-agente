'use strict';
// node --test tests/informe.test.js
// La hoja del informe y sus botones, contra una página fingida.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const ui=n=>fs.readFileSync(path.join(__dirname,'../ui',n),'utf8');
class El{
  constructor(tag){this.tag=tag;this.children=[];this.hidden=false;this._t='';this.className='';this.atributos={};this.dataset={}}
  append(...k){this.children.push(...k)} replaceChildren(...k){this.children=k} setAttribute(n,v){this.atributos[n]=v} focus(){this.enfocado=true}
  get textContent(){return this._t+this.children.map(k=>k.textContent).join('')} set textContent(t){this._t=t;this.children=[]}
}
const D=(mas={})=>({hay:true,version:1,titulo:'Informe',resumen:'Resumen',proyecto:'Torre Norte',rev:'R01',logo:true,membrete:{falta:false,id:'',nombre:'GELA',logo:'abc',casa:true,cabecera:'',pie:''},texto:'Con [[Ocupación]].',pendientes:['Ocupación','Modelo'],
  deshacer:false,antecedentes:[{n:0,nombre:'Planos.pdf'}],word:{como:'',al_dia:false},pdf:'',...mas});
function abre(responde=()=>D(),espera=()=>false){
  const ids=Object.fromEntries([...ui('index.html').matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El(id)])), pedidas=[], body={dataset:{}}, relojes=[];
  ids.inCual.children=['hoja','chat'].map(v=>{const b=new El('button');b.dataset.ve=v;return b});
  const busca=(e,id)=>{for(const k of e.children){if(k.id===id)return k;const r=busca(k,id);if(r)return r}};
  const document={body,getElementById:i=>ids[i]||busca(ids.inFaltan,i)||null,createElement:t=>new El(t)};
  const LivFormato={pinta(caja,crudo,marca,foto){caja._t=crudo;caja.children=[...crudo.matchAll(/\[\[([^\]]+)\]\]|!\[([^\]]*)\]\(fig:(\d+)\)/g)].map(m=>m[1]?marca(m[1],m[1]):foto(Number(m[3]),m[2]))}};
  const grandes=[], traidas=[], subidas=[], soltadas=[];
  const L=vm.runInNewContext(ui('informe.js')+'\n;LivInforme',{document,LivFormato,URL:{revokeObjectURL:u=>soltadas.push(u)},setTimeout:f=>(relojes.push(f),relojes.length),clearTimeout(){}});
  L.arranca({pide:async c=>{pedidas.push({...c});return responde(c)},fallo:e=>e.message,espera,
    foto:async(chat,n)=>{traidas.push(chat+':'+n);if(n===9)throw Error('no');return 'blob:'+chat+n},prepara:async a=>'lista '+a.name,
    sube:async(...a)=>{subidas.push(a);return responde({hace:'sube'})},grande:(...a)=>grandes.push(a),logo:async(e,s)=>'blob:logo'+e+s});
  return {grandes,traidas,subidas,soltadas,L,ids,pedidas,body,relojes};
}
const fin=()=>new Promise(r=>setImmediate(r));

test('un borrador nuevo se enseña, y volver al chat se respeta hasta que cambie',()=>{
  const v=abre();
  v.L.pinta('t_1',D());
  assert.deepEqual([v.body.dataset.informe,v.ids.inTitulo.textContent,v.ids.inDerecha.textContent,v.ids.inEstado.textContent],['hoja','Informe','Torre Norte / R01','Borrador']);
  assert.equal(v.ids.inTexto.children[0].textContent,'Ocupación','lo que falta es un botón dentro del texto');
  v.ids.inCual.children[1].onclick();
  v.L.pinta('t_1',D());
  assert.equal(v.body.dataset.informe,'chat');
  v.L.pinta('t_1',D({version:2}));
  assert.equal(v.body.dataset.informe,'hoja');
  v.L.fuera();
  assert.deepEqual([v.body.dataset.informe,v.ids.inLado.hidden,v.ids.inCual.hidden],[undefined,true,true]);
});
test('con una tarjeta por aprobar delante no se tapa el chat',()=>{
  const v=abre(undefined,()=>true);
  v.L.pinta('t_1',D());
  assert.equal(v.body.dataset.informe,'chat');
});
test('poner un dato manda la marca y lo escrito, y un repintado no borra lo que se está escribiendo',async()=>{
  const v=abre(()=>D({version:2,pendientes:['Modelo']}));
  v.L.pinta('t_1',D());
  v.ids.inFaltan.children[0].onclick();
  let f=v.ids.inFaltan.children[0];
  f.children[1].value='40 personas';
  v.L.pinta('t_1',D());
  f=v.ids.inFaltan.children[0];
  assert.equal(f.children[1].value,'40 personas');
  await f.onsubmit({preventDefault(){}});
  assert.deepEqual(v.pedidas,[{chat:'t_1',hace:'confirma',marca:'Ocupación',valor:'40 personas'}]);
  assert.deepEqual(v.ids.inFaltan.children.map(b=>b.textContent),['Modelo']);
});
test('el PDF con datos por confirmar pide otro clic, y solo ese lo saca igual',async()=>{
  const v=abre(c=>c.aunque?D({pdf:'I.pdf',dice:'El PDF está en Documentos.'}):D({faltan:['Ocupación','Modelo']}));
  v.L.pinta('t_1',D());
  v.ids.inPdf.onclick();await fin();
  assert.match(v.ids.inNota.textContent,/Faltan 2 datos/);
  assert.equal(v.ids.inPdf.textContent,'Exportar aunque falten 2');
  v.ids.inPdf.onclick();await fin();
  assert.deepEqual(v.pedidas.map(p=>p.aunque),[false,true]);
  assert.deepEqual([v.ids.inNota.textContent,v.ids.inPdf.textContent,v.ids.inEstado.textContent],['El PDF está en Documentos.','Exportar a PDF','En PDF']);
  v.ids.inPdf.onclick();await fin();
  v.relojes.at(-1)();
  assert.equal(v.ids.inPdf.textContent,'Exportar a PDF','si no se pulsa, se olvida');
});
test('lo que se corrige en Word se avisa, y un fallo se dice sin perder el informe',async()=>{
  const v=abre(()=>{throw Error('Word no contesta.')});
  v.L.pinta('t_1',D({word:{como:'tuyo',al_dia:true}}));
  assert.deepEqual([v.ids.inSuyo.hidden,v.ids.inFaltaWord.hidden],[false,true]);
  v.L.pinta('t_1',D({word:{como:'desconocido',al_dia:true}}));
  assert.deepEqual([v.ids.inSuyo.hidden,v.ids.inFaltaWord.hidden,v.ids.inNoSeWord.hidden],[true,true,false]);
  v.L.pinta('t_1',D({word:{como:'tuyo',al_dia:true}}));
  assert.equal(v.ids.inNoSeWord.hidden,true);
  v.ids.inTrae.onclick();await fin();
  assert.deepEqual([v.ids.inNota.textContent,v.ids.inNota.className,v.ids.inWord.disabled,v.body.dataset.informe],['Word no contesta.','in-nota mal',false,'hoja']);
});
test('lo que llega de otro chat no pisa el que se mira',async()=>{
  let suelta;const v=abre(()=>new Promise(r=>{suelta=r}));
  v.L.pinta('t_1',D());
  v.ids.inWord.onclick();
  v.L.fuera();v.L.pinta('t_2',D({titulo:'Otro'}));
  suelta(D({titulo:'El primero'}));await fin();
  assert.equal(v.ids.inTitulo.textContent,'Otro');
});
test('lo último que dijo LIV sale sobre la hoja, con el paso al chat',()=>{
  const v=abre();
  v.L.turno(true);assert.equal(v.ids.inDijo.textContent,'','sin informe no pinta nada');
  v.L.pinta('t_1',D());
  v.L.turno(true);assert.deepEqual([v.ids.inDice.hidden,v.ids.inVerChat.hidden],[false,true]);
  v.L.turno(false,'Hecho.');assert.deepEqual([v.ids.inDijo.textContent,v.ids.inVerChat.hidden],['Hecho.',false]);
  v.ids.inVerChat.onclick();assert.deepEqual([v.body.dataset.informe,v.ids.inDice.hidden],['chat',true]);
  v.L.turno(false,'');assert.equal(v.ids.inDice.hidden,true);
});
test('las figuras se numeran, se traen una vez, se ven en grande y se quitan',async()=>{
  const v=abre(()=>D({version:2})), con={texto:'![Fachada](fig:3) ![](fig:9)',figuras:{3:[800,600]}};
  v.L.pinta('t_1',D(con));await fin();
  const [una,rota]=v.ids.inTexto.children;
  assert.deepEqual([una.children[1].textContent,rota.children[1].textContent],['Figura 1. Fachada','Figura 2']);
  assert.deepEqual([una.children[0].children[0].src,una.children[0].children[0].width],['blob:t_13',800]);
  assert.match(rota.children[0].textContent,/ya no está/);
  una.children[0].onclick();
  assert.deepEqual(v.grandes,[['blob:t_13','Fachada']]);
  v.L.pinta('t_1',D(con));await fin();
  assert.equal(v.traidas.filter(t=>t==='t_1:3').length,1,'repintar no la vuelve a pedir');
  await una.children[2].onclick();
  assert.deepEqual(v.pedidas.at(-1),{chat:'t_1',hace:'quita',n:3,cual:1});
  v.L.fuera();await fin();
  assert.ok(v.soltadas.includes('blob:t_13'));
});
test('el hueco de una imagen se llena eligiéndola, o se quita',async()=>{
  const v=abre(()=>D({version:2,pendientes:[]}));
  v.L.pinta('t_1',D({pendientes:['Imagen: Sala']}));
  v.ids.inFaltan.children[0].onclick();
  const [,elige,,quita]=v.ids.inFaltan.children[0].children;
  assert.equal(elige.type,'file');
  elige.files=[{name:'sala.jpg'}];await elige.onchange();
  assert.deepEqual(v.subidas,[['t_1','Imagen: Sala','lista sala.jpg','sala.jpg']]);
  assert.equal(v.ids.inFaltan.children.length,0);
  await quita.onclick();
  assert.deepEqual(v.pedidas,[{chat:'t_1',hace:'quita',marca:'Imagen: Sala'}]);
});
test('un informe dañado se dice, y no se ofrece nada con él',()=>{
  const v=abre();
  v.L.pinta('t_1',{hay:false,mal:'El informe está dañado.'});
  assert.deepEqual([v.ids.inLado.hidden,v.ids.inTodo.hidden,v.ids.inNota.textContent,v.body.dataset.informe],[false,true,'El informe está dañado.',undefined]);
  v.L.pinta('t_1',{hay:false});
  assert.equal(v.ids.inLado.hidden,true);
});

const PLAN=(mas={})=>({proyectos:[{id:3,nombre:'Nave Hidrotec'},{id:7,nombre:'Torre Norte'}],word:true,abierto:false,proyecto:7,nombre:'Torre Norte',donde:'ID-014 Torre Norte › Entregables',
  rev:'R01',archivos:['Informe - R01.pdf','Informe - R01.docx'],sello:'abc',faltan:0,...mas});
const dentro=(e,id)=>{for(const k of e.children){if(k.id===id)return k;const r=dentro(k,id);if(r)return r}};
test('archivar enseña antes dónde y con qué nombre, y solo el segundo clic lo hace',async()=>{
  const v=abre(c=>c.sello?D({dice:'',archivado:{rev:'R01',nombre:'Torre Norte',donde:'ID-014 Torre Norte › Entregables',al_dia:true}}):D({dice:'',plan:PLAN({faltan:2,abierto:true})}));
  v.L.pinta('t_1',D());
  v.ids.inArchiva.onclick();await fin();
  assert.deepEqual(v.pedidas,[{chat:'t_1',hace:'archiva'}]);
  assert.deepEqual([v.ids.inPlan.hidden,v.ids.inArchiva.hidden,v.ids.inWord.hidden,v.ids.inPdf.hidden],[false,true,true,true]);
  assert.match(v.ids.inPlan.textContent,/Copio en ID-014 Torre Norte › Entregables:Informe - R01\.pdfInforme - R01\.docx/);
  assert.match(v.ids.inPlan.textContent,/Faltan 2 datos.*Word abierto.*no se pisa nada/);
  v.L.pinta('t_1',D());
  assert.equal(v.ids.inPlan.hidden,false,'repintar lo mismo no la quita');
  dentro(v.ids.inPlan,'inSiArchiva').onclick();await fin();
  assert.deepEqual(v.pedidas[1],{chat:'t_1',hace:'archiva',word:true,proyecto:7,sello:'abc'});
  assert.deepEqual([v.ids.inPlan.hidden,v.ids.inArchiva.hidden,v.ids.inEstado.textContent,v.ids.inDonde.textContent,v.ids.inNota.textContent],
    [true,true,'Archivado','R01 archivado en «Torre Norte», en ID-014 Torre Norte › Entregables.','']);
  v.L.pinta('t_1',D({version:2,archivado:{rev:'R01',nombre:'Torre Norte',al_dia:false}}));
  assert.equal(v.ids.inArchiva.hidden,false);
  assert.match(v.ids.inDonde.textContent,/seguido cambiándolo.*R01/);
});
test('sin saber el proyecto se elige, y sin decir cuál no hay botón de archivar',async()=>{
  const v=abre(c=>D({dice:'',plan:c.proyecto?PLAN({proyecto:c.proyecto,word:c.word}):{proyectos:PLAN().proyectos,word:true,abierto:false,proyecto:0,porque:'No sé de qué proyecto es este informe.'}}));
  v.L.pinta('t_1',D());
  v.ids.inArchiva.onclick();await fin();
  assert.equal(dentro(v.ids.inPlan,'inSiArchiva'),undefined);
  assert.match(v.ids.inPlan.textContent,/No sé de qué proyecto/);
  const elige=dentro(v.ids.inPlan,'inProyecto');
  elige.value='3';elige.onchange();await fin();
  assert.deepEqual(v.pedidas[1],{chat:'t_1',hace:'archiva',word:true,proyecto:3});
  const con=dentro(v.ids.inPlan,'inConWord');
  con.checked=false;con.onchange();await fin();
  assert.deepEqual(v.pedidas[2],{chat:'t_1',hace:'archiva',word:false,proyecto:3});
});
test('si algo ha cambiado entre medias, la tarjeta se quita y se dice por qué',async()=>{
  const v=abre(c=>{if(c.sello)throw Error('El informe o la carpeta han cambiado.');return D({dice:'',plan:PLAN()})});
  v.L.pinta('t_1',D());
  v.ids.inArchiva.onclick();await fin();
  dentro(v.ids.inPlan,'inSiArchiva').onclick();await fin();
  assert.deepEqual([v.ids.inPlan.hidden,v.ids.inArchiva.hidden,v.ids.inNota.textContent],[true,false,'El informe o la carpeta han cambiado.']);
});
test('la hoja lleva el membrete de su empresa, y si no se sabe de cuál es no lleva ninguno y lo dice',async()=>{
  const v=abre(), M=mas=>({falta:false,id:'a',nombre:'Hidrotec',logo:'123',casa:false,cabecera:'Hidrotec SpA',pie:'Calle 5',...mas});
  const ve=()=>[v.ids.inLogo.hidden,v.ids.inLogo.src,v.ids.inMembrete.hidden,v.ids.inPagina.hidden,v.ids.inDeQuien.textContent,v.ids.inConLogo.checked,v.ids.inConLogo.disabled];
  v.L.pinta('t_1',D());
  assert.deepEqual(ve(),[false,'/gela.svg',true,true,'Con el logo de GELA',true,false]);
  v.L.pinta('t_1',D({version:2,membrete:M()}));await fin();
  assert.deepEqual(ve(),[false,'blob:logoa123',false,false,'Con el membrete de Hidrotec',true,false]);
  assert.deepEqual([v.ids.inMembrete.textContent,v.ids.inPagina.textContent],['Hidrotec SpA','Calle 5']);
  v.L.pinta('t_1',D({version:3,membrete:M(),logo:false}));await fin();
  assert.deepEqual(ve().slice(0,4),[true,'blob:logoa123',true,true]);
  v.L.pinta('t_1',D({version:4,membrete:M({falta:true,id:'',nombre:'',logo:'',cabecera:'',pie:''})}));
  assert.deepEqual([v.ids.inLogo.hidden,v.ids.inDeQuien.textContent.slice(0,9),v.ids.inConLogo.disabled],[true,'Sin logo:',true]);
  v.L.pinta('t_1',D({version:5,membrete:M({logo:'',cabecera:'',pie:''})}));
  assert.match(v.ids.inDeQuien.textContent,/Hidrotec no tiene logo puesto/);
});
