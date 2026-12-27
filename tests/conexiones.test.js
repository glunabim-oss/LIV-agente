'use strict';
// node --test tests/conexiones.test.js
// El panel de las conexiones de verdad (ui/conexiones.js) contra una página fingida. Lo que se vigila: que
// cada programa enseña los pasos de lo que le falta, que una llave escrita va a este PC y no se queda en la
// ventana, que lo que dice un programa entra como texto, y que desconectar pide dos clics.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const ui=name=>fs.readFileSync(path.join(__dirname,'../ui',name),'utf8');
const html=ui('index.html');
const plano=x=>JSON.parse(JSON.stringify(x));

class El{
  constructor(tag='div'){
    this.tag=tag;this.children=[];this._texto='';this.hidden=false;this.className='';this.title='';this.value='';this.checked=false;
    this.disabled=false;this.attrs={};this.dataset={};
  }
  append(...k){this.children.push(...k)}
  replaceChildren(...k){this.children=[...k]}
  setAttribute(k,v){this.attrs[k]=String(v)}
  get textContent(){return this._texto+this.children.map(k=>k.textContent).join('')}
  set textContent(v){this._texto=String(v);this.children=[]}
  get etiquetas(){return this.children.flatMap(k=>[k.tag,...k.etiquetas])}
}
const TIPO={monday:'Gestión',sii:'Gestión',revit:'Modelado',blender:'Modelado',dalux:'Obra',bimcollab:'Obra',openbim:'Obra',gela:'Cálculo',cype:'Cálculo',edificius:'Cálculo',
  gmail:'Correo',calendar:'Correo',word:'Documentos'};
const TIPOS=['Gestión','Modelado','Obra','Cálculo','Correo','Documentos'];
const P=(id,nombre,estado,mas={})=>({id,nombre,estado,n:1,bloque:'',para:'para '+nombre,clase:'remoto',dice:'',falta:'',pagina:'https://ejemplo.test/'+id,
  revisada:'servidor oficial',version:'',contesta:'',scripts:null,...mas});
const PANEL=(cambia={},mas={})=>({programas:[
  P('monday','Monday','falta',{falta:'token',dice:'Falta la llave de tu cuenta.'}),
  P('gmail','Gmail','falta',{falta:'cliente'}),
  P('calendar','Google Calendar y Meet','falta',{falta:'permiso'}),
  P('revit','Revit','falta',{falta:'conector',scripts:false}),
  P('blender','Blender','falta',{falta:'instalar',scripts:false}),
  P('gela','GELA','falta',{falta:'carpeta',carpeta:''}),
  P('dalux','Dalux','falta',{falta:'token'}),
  P('bimcollab','BIMcollab','falta',{falta:'cliente'}),
  P('openbim','OpenBIM','falta',{falta:'instalar',pagina:''}),
  {id:'word',n:11,nombre:'Word',bloque:'',para:'informes',clase:'liv',estado:'liv',dice:'Escribe .docx.'},
  P('cype','CYPE','falta',{falta:'instalar',carpeta:''}),
  P('edificius','Edificius','falta',{falta:'instalar'}),
  {id:'sii',n:12,nombre:'SII',bloque:'',para:'facturas',clase:'luego',estado:'luego',dice:'Sin conector.'},
].map(p=>({...p,tipo:TIPO[p.id],casa:'Casa de '+p.nombre,...(cambia[p.id]||{})})),tipos:TIPOS,sabe:{monday:{entera:true,lista:[
  {n:'get_board_info',d:'Un tablero',como:'lee'},{n:'create_item',d:'Crear una tarea',como:'cambia'},{n:'all_monday_api',d:'Órdenes libres',como:'nunca'}]}},puestas:0,se_conectan:10,otros:[],vista:null,actos:[],...mas});

async function abre(panel=PANEL(),{contesta,...otras}={}){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()]));
  for(const [,id] of html.matchAll(/<[^>]*\bid="([^"]+)"[^>]*\bhidden\b[^>]*>/g))ids[id].hidden=true;
  const mandado=[], pedido=[], relojes=[], sueltas=[];
  let ahora=panel;
  const manos={
    cual:()=>'conexiones',
    escena:async d=>{pedido.push(plano(d));if(ahora instanceof Error)throw ahora;return ahora},
    conexion:async d=>{mandado.push(plano(d));const r=contesta?await contesta(plano(d)):{nota:'',panel:ahora};if(r instanceof Error)throw r;return r},
    carpetas:async ruta=>({ruta:ruta||'/casa',migas:[{nombre:'Tu carpeta',ruta:'/casa'},...(ruta?[{nombre:'GELA',ruta}]:[])],atajos:[],
      carpetas:ruta?[]:[{nombre:'GELA',ruta:'/casa/GELA'}]}),
    programaImagen:async n=>'blob:'+n,suelta:u=>sueltas.push(u),...otras,
  };
  const taller=[];
  const caja={LivTaller:{frases:c=>c==='monday'?['¿Qué tengo pendiente?']:[],di:(c,f)=>taller.push([c,f])},
    document:{getElementById:id=>{assert.ok(ids[id],'falta '+id);return ids[id]},createElement:t=>new El(t)},
    setTimeout:(fn,ms)=>relojes.push({fn,ms}),clearTimeout:n=>{if(relojes[n-1])relojes[n-1].fn=null}};
  vm.createContext(caja);
  vm.runInContext(ui('conexiones.js')+'\n;this.C=LivConexiones;',caja);
  const C=caja.C, espera=()=>new Promise(r=>setImmediate(r));
  C.arranca(manos);
  await C.trae();
  const filas=()=>ids.xLista.children.filter(e=>e.tag==='ul').flatMap(ul=>ul.children);
  const elige=nombre=>filas().find(li=>li.attrs['aria-label'].startsWith(nombre+':')).onclick();
  const botones=()=>ids.xHacer.children.map(b=>b.textContent);
  const boton=t=>ids.xHacer.children.find(b=>b.textContent===t);
  const pasa=()=>{for(const r of relojes)if(r.fn){const f=r.fn;r.fn=null;f()}};
  return {C,ids,taller,mandado,pedido,relojes,sueltas,espera,filas,elige,botones,boton,pasa,pon:p=>{ahora=p}};
}
const envia=(v,forma)=>v.ids[forma].onsubmit({preventDefault(){}});

test('Los programas salen por tipo, cada uno con su logo o sus iniciales',async()=>{
  const v=await abre(PANEL({monday:{estado:'puesta',falta:''}}));
  assert.deepEqual(v.ids.xLista.children.filter(e=>e.tag==='h5').map(e=>e.textContent),TIPOS);
  const logo=n=>v.filas().find(li=>li.attrs['aria-label'].startsWith(n+':')).children[0];
  assert.equal(logo('Monday').children[0].src,'/logo-monday.png');
  assert.match(logo('Word').textContent,/^W/);
  assert.equal(v.ids.xCuenta.textContent,'1 de 10');
  assert.equal(v.ids.xNombre.textContent,'Gmail','se abre por el primero que queda por conectar');
  v.elige('SII');
  assert.equal(v.ids.xComo.textContent,'Sin conector.');
  assert.deepEqual(v.botones(),[],'de lo que no se puede conectar no se ofrece nada');
  assert.equal(v.ids.xPuede.hidden,true);
});

test('Cada uno enseña los pasos de lo que le falta, y solo los botones que sirven',async()=>{
  const v=await abre();
  const de={Monday:[/tu foto, arriba a la derecha/,['Abrir Monday']],
    Gmail:[/«Desktop app»/,['Abrir la consola de Google']],
    'Google Calendar y Meet':[/se abre Google en tu navegador/,['Conectar','Cambiar el cliente de Google']],
    Revit:[/RevitMCP-Setup/,['Descargar el conector','Ya lo he instalado']],
    Blender:[/MCP for Blender/,['Instalar conector']],
    GELA:[/gela-mc/,['Elegir carpeta…']],
    Dalux:[/identidad de API/,['Cómo se pide a Dalux']],
    'BIMcollab':[/http:\/\/localhost:5000\/Callback/,['Cómo se pide a BIMcollab']],
    OpenBIM:[/No hace falta cuenta/,['Instalar']]};
  for(const [nombre,[pasos,botones]] of Object.entries(de)){
    v.elige(nombre);
    assert.match(v.ids.xPasos.textContent,pasos,nombre);
    assert.deepEqual(v.botones(),botones,nombre);
  }
  const enlaces=['Monday','Revit'].map(n=>{v.elige(n);return v.ids.xHacer.children.find(b=>b.tag==='a')});
  for(const a of enlaces)assert.deepEqual([a.href.slice(0,8),a.target,a.rel],['https://','_blank','noopener noreferrer']);
});

test('La llave de Monday va a este PC, se borra de la ventana y una mala se queda para corregirla',async()=>{
  let falla=true;
  const v=await abre(PANEL(),{contesta:async()=>falla?Error('Eso no parece una llave de Monday. [PROGRAMA_LLAVE]'):{nota:'',panel:PANEL({monday:{estado:'yendo',falta:''}})}});
  assert.equal(v.ids.xToken.hidden,false);
  v.ids.xTokenQue.value=' corta ';
  await envia(v,'xToken');
  assert.deepEqual(v.mandado,[{programa:'monday',hace:'llave',token:'corta'}]);
  assert.equal(v.ids.xDice.textContent,'Eso no parece una llave de Monday.');
  assert.equal(v.ids.xTokenQue.value,' corta ');
  falla=false;
  v.ids.xTokenQue.value='buena';
  await envia(v,'xToken');
  assert.equal(v.ids.xTokenQue.value,'');
  assert.ok(!JSON.stringify(plano(v.C._.v)).includes('buena'),'la llave no se queda en la ventana');
  assert.equal(v.ids.xToken.hidden,true);
});

test('Una llave a medio escribir no pasa a otro programa, y sin escribir nada no se manda',async()=>{
  const v=await abre();
  await envia(v,'xToken');
  v.ids.xTokenQue.value='a medias';
  v.elige('Gmail');
  v.elige('Monday');
  assert.equal(v.ids.xTokenQue.value,'');
  v.elige('Gmail');
  v.ids.xClienteQue.value='solo uno';
  await envia(v,'xCliente');
  assert.deepEqual(v.mandado,[]);
  v.ids.xSecretoQue.value='secreto';
  await envia(v,'xCliente');
  assert.deepEqual(v.mandado,[{programa:'gmail',hace:'cliente',cliente:'solo uno',secreto:'secreto'}]);
  assert.equal(v.ids.xSecretoQue.value,'');
});

test('Dalux pide su dirección y su llave; BIMcollab, el espacio y su cliente; y ninguno pasa sin las dos cosas',async()=>{
  const v=await abre(PANEL(),{contesta:async()=>({nota:'',panel:PANEL({dalux:{estado:'yendo',falta:''},bimcollab:{falta:'permiso'}})})});
  v.elige('Monday');
  assert.deepEqual([v.ids.xToken.hidden,v.ids.xTokenDonde.hidden],[false,true],'Monday no tiene dirección');
  v.elige('Dalux');
  assert.deepEqual([v.ids.xToken.hidden,v.ids.xTokenDonde.hidden,v.ids.xCliente.hidden],[false,false,true]);
  v.ids.xTokenQue.value='llave';
  await envia(v,'xToken');
  assert.deepEqual(v.mandado,[],'sin la dirección no se manda');
  v.ids.xTokenDonde.value=' https://nodo7.dalux.com/service/api ';
  await envia(v,'xToken');
  assert.deepEqual(v.mandado.pop(),{programa:'dalux',hace:'llave',token:'llave',base:'https://nodo7.dalux.com/service/api'});
  assert.deepEqual([v.ids.xTokenQue.value,v.ids.xTokenDonde.value,v.ids.xToken.hidden],['','',true]);

  v.pon(PANEL());await v.C.trae();
  v.elige('Gmail');
  assert.deepEqual([v.ids.xCliente.hidden,v.ids.xClienteDonde.hidden],[false,true],'Gmail no tiene espacio');
  v.elige('BIMcollab');
  assert.deepEqual([v.ids.xCliente.hidden,v.ids.xClienteDonde.hidden,v.ids.xToken.hidden],[false,false,true]);
  v.ids.xClienteQue.value='liv';v.ids.xSecretoQue.value='secreto';
  await envia(v,'xCliente');
  assert.deepEqual(v.mandado,[],'sin el espacio no se manda');
  v.ids.xClienteDonde.value='estudio';
  await envia(v,'xCliente');
  assert.deepEqual(v.mandado.pop(),{programa:'bimcollab',hace:'cliente',cliente:'liv',secreto:'secreto',espacio:'estudio'});
  assert.deepEqual(['xClienteDonde','xClienteQue','xSecretoQue'].map(c=>v.ids[c].value),['','','']);
  assert.ok(!JSON.stringify(plano(v.C._.v)).includes('secreto'));
});

test('Con el cliente de BIMcollab puesto falta entrar, y los datos se pueden cambiar',async()=>{
  const v=await abre(PANEL({bimcollab:{falta:'permiso'}}));
  v.elige('BIMcollab');
  assert.match(v.ids.xPasos.textContent,/se abre BIMcollab en tu navegador/);
  assert.deepEqual(v.botones(),['Conectar','Cambiar los datos']);
  v.boton('Cambiar los datos').onclick();
  assert.deepEqual([v.ids.xCliente.hidden,v.ids.xClienteDonde.hidden,v.botones()],[false,false,['Dejarlo como estaba']]);
  v.elige('Gmail');v.elige('BIMcollab');
  assert.equal(v.ids.xCliente.hidden,true,'al volver está como estaba');
  v.boton('Conectar').onclick();
  assert.deepEqual(v.mandado,[{programa:'bimcollab',hace:'conecta'}]);
});

test('OpenBIM se instala con un botón, sin cuenta, y no ofrece ninguna web',async()=>{
  const v=await abre();
  v.elige('OpenBIM');
  assert.deepEqual([v.ids.xToken.hidden,v.ids.xCliente.hidden,v.ids.xScripts.hidden],[true,true,true]);
  v.boton('Instalar').onclick();
  assert.deepEqual(v.mandado,[{programa:'openbim',hace:'instala'}]);
});

test('Mientras se conecta se mira cómo va; al acabar se deja de mirar',async()=>{
  const v=await abre(PANEL({monday:{estado:'yendo',falta:'',dice:'Conectando…'}}));
  v.elige('Monday');
  assert.deepEqual([v.ids.xEstado.textContent,v.ids.xComo.textContent],['En ello…','Conectando…']);
  assert.deepEqual(v.botones(),[]);
  const antes=v.pedido.length;
  v.pon(PANEL({monday:{estado:'puesta',falta:'',version:'9.1',dice:'Conectado. Probado hoy a las 10:31.'}}));
  v.pasa();await v.espera();await v.espera();
  assert.equal(v.pedido.length,antes+1);
  assert.equal(v.ids.xEstado.textContent,'Conectado');
  assert.equal(v.ids.xPasos.hidden,true);
  v.pasa();await v.espera();
  assert.equal(v.pedido.length,antes+1);
});

test('Desconectar pide dos clics, y si se deja pasar el rato se olvida',async()=>{
  const v=await abre(PANEL({monday:{estado:'puesta',falta:''}}),{contesta:async()=>({nota:'He borrado la llave.',panel:PANEL()})});
  v.elige('Monday');
  v.boton('Desconectar').onclick();
  assert.deepEqual(v.mandado,[]);
  v.pasa();
  assert.ok(v.boton('Desconectar'));
  v.boton('Desconectar').onclick();
  v.boton('Pulsa otra vez').onclick();
  await v.espera();await v.espera();
  assert.deepEqual(v.mandado,[{programa:'monday',hace:'desconecta'}]);
  assert.equal(v.ids.xDice.textContent,'He borrado la llave.');
});

test('Los scripts están apagados y solo los enciende la persona, donde los hay',async()=>{
  const v=await abre();
  assert.equal(v.ids.xScripts.hidden,true,'en Monday no hay scripts');
  v.elige('Revit');
  assert.deepEqual([v.ids.xScripts.hidden,v.ids.xScriptsSi.checked],[false,false]);
  v.ids.xScriptsSi.checked=true;
  await v.ids.xScriptsSi.onchange();
  assert.deepEqual(v.mandado,[{programa:'revit',hace:'scripts',si:true}]);
  assert.equal(v.ids.xScriptsSi.checked,false,'manda lo que dice este PC, no la casilla');
});

test('Si parte de GELA está solo en la nube se dice, esté conectada o no',async()=>{
  const aviso='Parte de GELA está solo en la nube.';
  const v=await abre(PANEL({gela:{estado:'lista',falta:'',carpeta:'/casa/GELA',aviso}}));
  v.elige('GELA');
  assert.equal(v.ids.xContesta.textContent,aviso);
  assert.equal(v.ids.xContesta.hidden,false);
  v.elige('Monday');
  assert.equal(v.ids.xContesta.hidden,true);
});

test('La carpeta de GELA se elige andando por las tuyas',async()=>{
  const v=await abre();
  v.elige('GELA');
  v.boton('Elegir carpeta…').onclick();
  await v.espera();
  assert.equal(v.ids.xElige.hidden,false);
  v.ids.xCarpetas.children[0].onclick();
  await v.espera();
  assert.equal(v.ids.xMigas.textContent,'Tu carpeta›GELA');
  await v.ids.xUsa.onclick();
  assert.deepEqual(v.mandado,[{programa:'gela',hace:'carpeta',carpeta:'/casa/GELA'}]);
  assert.equal(v.ids.xElige.hidden,true);
});

test('Con el conector puesto y el programa cerrado se dice que lo abras, y si falta el complemento, cómo ponerlo',async()=>{
  const v=await abre(PANEL({blender:{estado:'puesta',falta:'',cerrado:true,complemento:false,dice:'El conector funciona, pero Blender no contesta.'}}));
  v.elige('Blender');
  assert.deepEqual([v.ids.xEstado.textContent,v.ids.xComo.textContent],['Ábrelo para usarlo','El conector funciona, pero Blender no contesta.']);
  assert.match(v.ids.xPasos.textContent,/Abre Blender una vez/);
  assert.deepEqual(v.botones(),['Poner el complemento','Comprobar','Desconectar']);
  v.boton('Poner el complemento').onclick();
  assert.deepEqual(v.mandado,[{programa:'blender',hace:'instala'}]);
});

test('Lo que dice un programa entra como texto, nunca como página',async()=>{
  const malo='<img src=x onerror=alert(1)>';
  const v=await abre(PANEL({blender:{estado:'puesta',falta:'',contesta:malo,dice:malo,version:malo}},
    {actos:[{cuando:'2026-12-26 10:31:00',programa:'Blender',accion:malo,como:'cambia',bien:false,proyecto:malo,dice:malo}]}));
  v.elige('Blender');
  for(const id of ['xComo','xContesta','xDatos','xActos']){
    assert.ok(v.ids[id].textContent.includes(malo),id);
    assert.ok(!v.ids[id].etiquetas.includes('img'),id);
  }
  assert.ok(!/innerHTML|insertAdjacentHTML|outerHTML/.test(ui('conexiones.js')));
});

test('Se ve lo que ha hecho: qué miró, qué cambió con tu permiso y qué falló',async()=>{
  const a=(accion,como,bien,mas={})=>({cuando:'2020-03-04 09:05:59',programa:'Monday',accion,como,bien,proyecto:'',dice:'',...mas});
  const v=await abre(PANEL({},{actos:[a('get_board_info','lee',true),a('create_item','cambia',true,{proyecto:'Hospital'}),a('update_items','cambia',false,{dice:'se cortó'})]}));
  v.elige('Monday');
  assert.deepEqual(v.ids.xActos.children.map(li=>li.textContent),
    ['Un tablerosolo miró4 mar, 09:05','Crear una tareacon tu permiso · Hospital4 mar, 09:05','update_itemsfalló: se cortó4 mar, 09:05']);
  v.elige('GELA');
  assert.match(v.ids.xActos.textContent,/^Todavía nada/,'cada ficha enseña lo suyo');
  v.ids.xActosTodos.onclick();
  assert.match(v.ids.xActos.textContent,/^Monday · Un tablero/);
  assert.match((await abre()).ids.xActos.textContent,/^Todavía nada/);
});

test('Al usar LIV un programa se enseña ese, con la última vista que haya devuelto',async()=>{
  const v=await abre(PANEL({revit:{estado:'puesta',falta:''}},{vista:{n:7,programa:'Revit',accion:'export_view_image'}}));
  assert.equal(v.ids.xVista.hidden,true,'la vista de Revit no sale en otro programa');
  v.C.mira('Revit · export_view_image');
  await v.espera();
  assert.equal(v.ids.xNombre.textContent,'Revit');
  assert.deepEqual([v.ids.xVista.hidden,v.ids.xVistaImg.src],[false,'blob:7']);
  v.pon(PANEL({revit:{estado:'puesta',falta:''}},{vista:{n:8,programa:'Revit',accion:'export_view_image'}}));
  await v.C.trae();await v.espera();
  assert.deepEqual([v.ids.xVistaImg.src,v.sueltas],['blob:8',['blob:7']]);
  v.C.mira('conexiones');
  assert.equal(v.ids.xNombre.textContent,'Revit','un nombre que no es de un programa no cambia nada');
});

test('Sin respuesta del PC se queda lo que había',async()=>{
  const v=await abre();
  v.pon(Error('sin red'));
  await v.C.trae();
  assert.equal(v.filas().length,13);
});

test('CYPE conectado deja elegir su carpeta de proyectos, y dice que no lanza sus cálculos',async()=>{
  const v=await abre(PANEL({cype:{estado:'puesta',falta:'',aviso:'Pon una carpeta dentro de Documentos.'}}));
  v.elige('CYPE');
  assert.match(v.ids.xPuede.textContent,/lanzar su cálculo/);
  v.boton('Elegir carpeta…').onclick();
  await v.espera();
  assert.equal(v.ids.xElige.hidden,false);
  assert.equal(v.boton('Elegir carpeta…'),undefined,'mientras se elige, no se ofrece otra vez');
});
test('Edificius dice que no crea ductos nativos',async()=>{
  const v=await abre();
  v.elige('Edificius');
  assert.match(v.ids.xPuede.textContent,/ni crear ductos nativos/);
  v.boton('Instalar').onclick();
  await v.espera();
  assert.deepEqual(v.mandado,[{programa:'edificius',hace:'instala'}]);
});

test('La ficha enseña todas las herramientas, separadas por lo que pasa al usarlas, y las frases se piden con un clic',async()=>{
  const v=await abre(PANEL({monday:{estado:'puesta',falta:''}}));
  v.elige('Monday');
  assert.deepEqual(v.ids.xSabeListas.children.map(d=>[d.dataset.clase,d.open]),[['lee',true],['cambia',true],['nunca',false]]);
  assert.match(v.ids.xSabeListas.textContent,/Crear una tarea.*create_item/);
  assert.equal(v.ids.xSabeNota.textContent,'3 herramientas');
  v.ids.xFrases.children[0].onclick();
  assert.deepEqual(v.taller,[['monday','¿Qué tengo pendiente?']]);
  v.elige('Revit');
  assert.equal(v.ids.xPide.hidden,true,'sin conectar no se ofrece pedirle nada');
});
