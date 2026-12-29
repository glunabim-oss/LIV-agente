'use strict';
// node --test tests/reuniones.test.js
// El panel de las reuniones de verdad (ui/reuniones.js) contra una página fingida. Lo que se vigila: que
// lo dicho en una reunión entra como texto y nunca como página, que cada botón pide lo que dice y solo
// se ofrece cuando toca, que lo que no se puede deshacer pide dos clics, y que se ve cómo va cada una.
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
    this.disabled=false;this.attrs={};this.dataset={};this.vars={};this.enfocado=0;this.pulsado=0;
    this.style={setProperty:(k,v)=>{this.vars[k]=v}};
  }
  append(...k){this.children.push(...k)}
  replaceChildren(...k){this.children=[...k]}
  setAttribute(k,v){this.attrs[k]=String(v)}
  focus(){this.enfocado++}
  click(){this.pulsado++}
  get textContent(){return this._texto+this.children.map(k=>k.textContent).join('')}
  set textContent(v){this._texto=String(v);this.children=[]}
  get etiquetas(){return this.children.flatMap(k=>[k.tag,...k.etiquetas])}
}

const FILA=(id,mas={})=>({id,titulo:'Obra '+id,cuando:'ayer, 10:00',dura:'42 min',proyecto:'',estado:'lista',dicho:'con su acta',fallo:false,avance:null,...mas});
const PUNTO=(uid,mas={})=>({uid,sena:'s-'+uid,estado:'revisar',antes:'',parece:false,como:'',hara:'',choca:[],...mas});
const ACTA=(mas={})=>({resumen:'Se revisa la planta 2.',asistentes:['Ana Ruiz','Luis Ortega'],temas:[{tema:'UTA-01',dicho:'Pasa a la sala 2.03.'}],
  acuerdos:['Rehacer el trazado de la planta 2.'],dudas:['La fecha de la prueba.'],
  pendientes:[{que:'Mandar los planos',quien:'Ana Ruiz',cuando:'2026-12-30',dia:'el miércoles',tarea:false},{que:'Pedir oferta',quien:'',cuando:'',dia:'',tarea:false}],
  sena:'v1',sueltos:[],puntos:{acuerdos:[PUNTO('a')],pendientes:[PUNTO('b',{hara:'nueva'}),PUNTO('c',{hara:'nueva'})]},...mas});
const FICHA=(mas={})=>({...FILA(1),n_proyecto:0,origen:'grabada',largo:'viernes 25 de diciembre, 10:00',acta:ACTA(),texto:true,hablantes:2,a_medias:false,cortada:false,
  aviso:'',motor:'el oído de este PC',audio:{hay:true,pesa:'9,8 MB',fuera:false},gasto:{usd:0.031,creditos:0},bitacora:false,word:'',en_ello:false,...mas});
const MOTORES=(mas={})=>({pc:{listo:true,oido:'medium',donde:'cuda'},elevenlabs:{listo:false},elegido:'pc',...mas});
const PANEL=(mas={})=>({vez:3,reuniones:[FILA(1),FILA(2,{titulo:'Visita',proyecto:'Hospital de Talca'})],ficha:FICHA(),motores:MOTORES(),grabando:0,
  proyectos:[{id:4,nombre:'Hospital de Talca'},{id:5,nombre:'Nave Hidrotec'}],correo:true,claude:true,pesan:'20 MB',...mas});

async function abre(panel=PANEL(),{contesta,...otras}={}){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()]));
  for(const [,id] of html.matchAll(/<[^>]*\bid="([^"]+)"[^>]*\bhidden\b[^>]*>/g))ids[id].hidden=true;
  const hecho=[], pedido=[], relojes=[];
  let ahora=panel;
  const manos={
    cual:()=>'reuniones',refresca:()=>hecho.push(['refresca']),di:t=>hecho.push(['di',t]),
    escena:async d=>{pedido.push(plano(d));if(ahora instanceof Error)throw ahora;return ahora},
    reunion:async d=>{hecho.push(['reunion',plano(d)]);const r=contesta?await contesta(plano(d)):ahora;if(r instanceof Error)throw r;return r},
    graba:async o=>{hecho.push(['graba',plano(o)]);return ahora},
    grabaTermina:()=>hecho.push(['termina']),grabaDescarta:async()=>{hecho.push(['descarta'])},
    traeAudio:async(a,p,avance)=>{hecho.push(['trae',a.name,p]);avance(.5);hecho.push(['va',ids.jTrae.textContent]);return ahora},
    actaCorreo:async(n,t)=>{hecho.push(['correo',n,t])},persona:n=>hecho.push(['persona',n]),proyectoAbre:async n=>{hecho.push(['carpeta',n])},
    oyeReunion:async n=>{hecho.push(['trae',n]);return 'blob:'+n},suelta:u=>hecho.push(['suelta',u]),...otras,
  };
  const audios=[];
  class Audio{constructor(url){this.url=url;this.paused=true;this.currentTime=0;this.duration=Infinity;audios.push(this);setImmediate(()=>this.onloadedmetadata&&this.onloadedmetadata())}
    async play(){this.paused=false;this.onplay()} pause(){this.paused=true;if(this.onpause)this.onpause()}}
  const caja={Audio,document:{getElementById:id=>{assert.ok(ids[id],'falta '+id);return ids[id]},createElement:t=>new El(t)},
    setTimeout:(fn,ms)=>relojes.push({fn,ms}),clearTimeout:n=>{if(relojes[n-1])relojes[n-1].fn=null}};
  vm.createContext(caja);
  vm.runInContext(ui('reuniones.js')+'\n;this.R=LivReuniones;',caja);
  const R=caja.R;
  R.arranca(manos);
  await R.trae();
  const espera=()=>new Promise(r=>setImmediate(r));
  const boton=t=>[...ids.jHacer.children,...ids.jMas.children].find(b=>b.textContent.startsWith(t));
  const botones=()=>ids.jHacer.children.map(b=>b.textContent);
  const lista=()=>ids.jLista.children.map(li=>li.textContent);
  const pasa=()=>{for(const r of relojes)if(r.fn){const f=r.fn;r.fn=null;f()}};
  return {audios,R,ids,hecho,pedido,relojes,espera,boton,botones,lista,pasa,pon:p=>{ahora=p},mandado:()=>hecho.filter(h=>h[0]==='reunion').map(h=>h[1])};
}

test('Se ve la lista y, de la elegida, su acta: de qué se habló, qué se acordó y quién hace qué',async()=>{
  const v=await abre();
  assert.deepEqual(v.lista(),['Obra 1ayer, 10:00 · 42 minRevisar acta','Visitaayer, 10:00 · 42 min · Hospital de TalcaRevisar acta']);
  assert.equal(v.ids.jCuenta.textContent,'2');
  assert.equal(v.ids.jNombre.textContent,'Obra 1');
  assert.equal(v.ids.jDe.textContent,'viernes 25 de diciembre, 10:00 · 42 min');
  assert.match(v.ids.jActaUno.textContent,/Se revisa la planta 2\..*Ana Ruiz, Luis Ortega.*UTA-01Pasa a la sala 2\.03\./);
  assert.match(v.ids.jActaOtro.textContent,/Rehacer el trazado.*Mandar los planosAna Ruiz.*La fecha de la prueba/);
  assert.equal(v.ids.jPie.textContent,'Pasada a texto con el oído de este PC · el acta ha costado 0,03 $');
  assert.deepEqual(v.botones(),['Aprobar acta y apuntar 2 tareas','Guardar en Word','Preparar correo','Que me lo cuente LIV']);
});

test('Lo que se dijo en la reunión es de otra gente: entra como texto, nunca como página',async()=>{
  const malo='<img src=x onerror=alert(1)>';
  const v=await abre(PANEL({reuniones:[FILA(1,{titulo:malo})],ficha:FICHA({titulo:malo,acta:ACTA({resumen:malo,acuerdos:[malo],temas:[{tema:malo,dicho:malo}],
    pendientes:[{que:malo,quien:malo,cuando:'',dia:'',tarea:false}],dudas:[malo],puntos:{acuerdos:[PUNTO('a',{antes:malo})],pendientes:[PUNTO('b',{choca:[{que:'Qué hacer',tuya:malo,acta:malo}]})]},
    sueltos:[{uid:'d',clase:'acuerdo',que:malo,motivo:'rehecha',como:''}]})})}),
    {contesta:async()=>({id:1,texto:'[00:00:05] '+malo})});
  v.ids.jVerDicho.onclick();
  await v.espera();await v.espera();
  for(const id of ['jLista','jActaUno','jActaOtro','jDichoLineas','jNombre']){
    assert.ok(!v.ids[id].etiquetas.includes('img'),id);
    assert.ok(v.ids[id].textContent.includes(malo),id);
  }
});

test('Un clic en otra la pide por su número, y la elegida se marca',async()=>{
  const v=await abre();
  v.ids.jLista.children[1].onclick();
  assert.deepEqual(v.pedido.at(-1),{cual:'reuniones',n:2,visto:3});
  assert.match(v.ids.jLista.children[1].className,/elegida/);
  v.ids.jLista.children[0].onkeydown({key:'Enter'});
  assert.equal(v.R._.v.elegida,1);
});

const fila=(v,texto)=>v.ids.jActaOtro.children.filter(k=>k.tag==='ul').flatMap(k=>k.children).find(li=>li.textContent.includes(texto));
const botones_de=x=>x.children.flatMap(k=>k.tag==='button'?[k]:botones_de(k));
const dale=(v,texto,rotulo)=>botones_de(fila(v,texto)).find(b=>b.textContent===rotulo).onclick();

test('Cada punto se aprueba por separado, con la versión que se estaba viendo',async()=>{
  const v=await abre(PANEL({ficha:FICHA({proyecto:'Hospital de Talca',acta:ACTA({puntos:{acuerdos:[PUNTO('a')],pendientes:[PUNTO('b',{estado:'aprobado',como:'va'}),PUNTO('c',{hara:'nueva'})]}})})}));
  assert.equal(v.ids.jEstado.textContent,'1 de 3 aprobados');
  assert.equal(v.botones()[0],'Aprobar acta y apuntar 1 tarea');
  assert.deepEqual(['Rehacer','planos','oferta'].map(t=>botones_de(fila(v,t)).map(b=>b.textContent)),[['Aprobar'],['En tus tareas'],['Aprobar']]);
  assert.equal(botones_de(fila(v,'oferta'))[0].title,'Pasa a tus tareas, en Hospital de Talca');
  await dale(v,'oferta','Aprobar');
  await dale(v,'planos','En tus tareas');
  await v.boton('Aprobar acta').onclick();
  assert.deepEqual(v.mandado(),[{punto:1,uid:'c',sena:'s-c',hace:'aprueba'},{punto:1,uid:'b',sena:'s-b',hace:'revisa'},{aprueba:1,sena:'v1'}]);
});

test('Lo que cambió se dice, y si la tarea la cambió la persona decide ella qué vale',async()=>{
  const choca=[{que:'Para cuándo',tuya:'mié 20 ene',acta:'vie 8 ene'}];
  const v=await abre(PANEL({ficha:FICHA({acta:ACTA({puntos:{acuerdos:[PUNTO('a',{parece:true,antes:'«Rehacer la planta 2»'})],
    pendientes:[PUNTO('b',{hara:'choque',choca,antes:'mar 5 ene'}),PUNTO('c',{estado:'aprobado',como:'fuera'})]}})})}));
  assert.match(fila(v,'planos').textContent,/Lo que aprobaste decía: mar 5 ene.*en tu tarea pusiste «mié 20 ene»; el acta dice «vie 8 ene»/);
  assert.deepEqual(botones_de(fila(v,'planos')).map(b=>b.textContent),['Vale el acta','Vale mi tarea']);
  await dale(v,'planos','Vale mi tarea');
  await dale(v,'Rehacer','No es el mismo');
  await dale(v,'oferta','Apuntarla otra vez');
  assert.deepEqual(v.mandado().map(d=>[d.uid,d.hace]),[['b','tarea'],['a','distinto'],['c','otra']]);
});

test('Lo aprobado que ya no está en el acta no desaparece: se pregunta qué hacer',async()=>{
  const v=await abre(PANEL({ficha:FICHA({acta:ACTA({sueltos:[{uid:'d',clase:'pendiente',que:'Llamar a Hidrotec',motivo:'rehecha',como:'va'},{uid:'e',clase:'pendiente',que:'Medir la sala',motivo:'quitado',como:'tuya'}]})})}));
  assert.deepEqual(['Hidrotec','Medir'].map(t=>botones_de(fila(v,t)).map(b=>b.textContent)),[['Volver a ponerlo','Quitar su tarea','Dejar la tarea'],['Entendido']]);
  assert.match(fila(v,'Medir').textContent,/Lo quitaste del acta\. Su tarea la cambiaste tú: se queda\./);
  await dale(v,'Hidrotec','Quitar su tarea');
  assert.deepEqual(v.mandado(),[{punto:1,uid:'d',hace:'quita_tarea'}]);
});

test('Si el acta cambió mientras tanto se dice y se vuelve a traer; si algo queda por decidir, también',async()=>{
  let sale=Error('El acta ha cambiado desde que la estabas viendo. [ACUERDO_CAMBIADO]');
  const v=await abre(PANEL(),{contesta:async()=>sale});
  const antes=v.pedido.length;
  await v.boton('Aprobar acta').onclick();await v.espera();
  assert.equal(v.ids.jDice.textContent,'El acta ha cambiado desde que la estabas viendo.');
  assert.equal(v.pedido.length,antes+1);
  sale={...PANEL(),chocan:1};
  await v.boton('Aprobar acta').onclick();
  assert.match(v.ids.jDice.textContent,/^Queda un punto por decidir/);
  sale=PANEL({ficha:FICHA({acta:ACTA({puntos:null,no_guarda:'Está dañado.'})})});
  await v.boton('Guardar en Word').onclick();
  assert.deepEqual([v.boton('Aprobar'),botones_de(fila(v,'planos'))],[undefined,[]]);
  assert.match(v.ids.jActaOtro.textContent,/Está dañado\./);
});

test('Cada botón pide lo suyo, y el correo y LIV van por su camino',async()=>{
  const v=await abre(PANEL({ficha:FICHA({n_proyecto:4,proyecto:'Hospital de Talca',por_anotar:1})}));
  await v.boton('Guardar en Word').onclick();
  await v.boton('A la bitácora').onclick();
  await v.boton('Abrir el audio').onclick();
  v.boton('Preparar correo').onclick();
  v.boton('Que me lo cuente').onclick();
  assert.deepEqual(v.mandado(),[{word:1},{bitacora:1},{oye:1}]);
  assert.deepEqual(v.hecho.filter(h=>['correo','di'].includes(h[0])),[['correo',1,'Obra 1'],['di','¿Qué quedamos en la reunión n.º 1?']]);
});

test('Solo se ofrece lo que se puede: sin correo, sin proyecto, o ya apuntada',async()=>{
  const v=await abre(PANEL({correo:false}));
  assert.ok(!v.boton('Preparar correo')&&!v.boton('A la bitácora'));
  v.pon(PANEL({ficha:FICHA({n_proyecto:4,bitacora:true,aprobada:true,acta:ACTA({pendientes:[]}),audio:{hay:false,pesa:'',fuera:false}})}));
  await v.R.trae();
  assert.ok(!v.boton('A la bitácora')&&!v.boton('Abrir el audio')&&!v.boton('Borrar el audio')&&!v.boton('Volver a pasar'));
  assert.equal(v.ids.jHacer.children[0].className,'lleno','sin pendientes, lo primero es el Word');
  assert.match(v.ids.jActaOtro.textContent,/Nadie quedó en hacer nada/);
  // El audio que LIV no guarda (uno del PC del usuario) no se borra desde aquí.
  v.pon(PANEL({ficha:FICHA({audio:{hay:true,pesa:'3 MB',fuera:true}})}));
  await v.R.trae();
  assert.ok(v.boton('Abrir el audio')&&!v.boton('Borrar el audio'));
});

test('Lo que no se puede deshacer pide dos clics, y se olvida si no llega el segundo',async()=>{
  const v=await abre();
  v.boton('Borrar la reunión').onclick();
  assert.deepEqual(v.mandado(),[]);
  assert.ok(v.boton('¿Borrar la reunión entera?'));
  v.pasa();
  assert.ok(v.boton('Borrar la reunión'));
  v.boton('Borrar el audio').onclick();
  v.boton('Rehacer el acta').onclick();
  assert.deepEqual(v.mandado(),[],'el segundo clic tiene que ser en el mismo');
  v.boton('¿Rehacer el acta?').onclick();
  assert.deepEqual(v.mandado(),[{redacta:1}]);
});

test('Una recién grabada ofrece pasarla a texto; y si no hay con qué, lo dice',async()=>{
  const sin={acta:null,texto:false,estado:'grabada',dicho:'grabada, sin pasar a texto',motor:'',gasto:{usd:0,creditos:0}};
  const v=await abre(PANEL({ficha:FICHA(sin)}));
  assert.deepEqual(v.botones(),['Pasar a texto y levantar el acta']);
  assert.deepEqual([v.ids.jModos.hidden,v.ids.jActa.hidden,v.ids.jSin.textContent],[true,true,'Aún no está pasada a texto.']);
  await v.boton('Pasar a texto').onclick();
  assert.deepEqual(v.mandado(),[{transcribe:1}]);
  v.pon(PANEL({ficha:FICHA(sin),motores:MOTORES({pc:{listo:false,oido:'',donde:''},elegido:''})}));
  await v.R.trae();
  assert.deepEqual(v.botones(),[]);
  assert.match(v.ids.jSin.textContent,/Cuando haya con qué pasarla a texto/);
  assert.match(v.ids.jMotorDice.textContent,/ACTIVAR_AUDIO\.cmd/);
  assert.equal(v.ids.jMotorFila.hidden,true);
});

test('Con texto y sin acta se ofrece levantarla; sin clave de Claude, se dice dónde ponerla',async()=>{
  const v=await abre(PANEL({ficha:FICHA({acta:null,estado:'transcrita',dicho:'pasada a texto'})}));
  assert.deepEqual(v.botones(),['Levantar el acta']);
  v.pon(PANEL({ficha:FICHA({acta:null,estado:'transcrita',dicho:'pasada a texto'}),claude:false}));
  await v.R.trae();
  assert.deepEqual(v.botones(),[]);
  assert.match(v.ids.jSin.textContent,/clave de Claude/);
});

test('Mientras se pasa a texto se ve por dónde va, se puede parar, y se vuelve a mirar sola',async()=>{
  const va={estado:'transcribiendo',dicho:'pasándola a texto',avance:{va:754,de:2520,parte:.299}};
  const v=await abre(PANEL({reuniones:[FILA(1,va)],ficha:FICHA({...va,acta:null,texto:false})}));
  assert.match(v.lista()[0],/pasándola a texto · 30 %$/);
  assert.match(v.ids.jVaDice.textContent,/con el oído de este PC · 12:34 de 42:00/);
  assert.deepEqual([v.ids.jVa.hidden,v.ids.jVaBarra.vars['--w'],v.ids.jPara.hidden],[false,'29.9%',false]);
  assert.deepEqual(v.botones(),[]);
  v.ids.jPara.onclick();
  await v.espera();
  assert.deepEqual(v.mandado(),[{para:1}]);
  const antes=v.pedido.length;
  v.pasa();await v.espera();
  assert.equal(v.pedido.length,antes+1);
  v.pon(PANEL());
  v.pasa();await v.espera();
  const quieto=v.pedido.length;
  v.pasa();await v.espera();
  assert.equal(v.pedido.length,quieto,'acabada, se deja de preguntar');
});

test('Lo que falló se dice en la ficha y en la lista',async()=>{
  const v=await abre(PANEL({reuniones:[FILA(1,{estado:'grabada',dicho:'no se pudo pasar a texto',fallo:true})],
    ficha:FICHA({estado:'grabada',dicho:'no se pudo pasar a texto',fallo:true,acta:null,texto:false,aviso:'No hay memoria en la gráfica.'})}));
  assert.match(v.ids.jLista.children[0].className,/urge/);
  assert.deepEqual([v.ids.jDice.hidden,v.ids.jDice.textContent,v.ids.jEstado.dataset.estado],[false,'No hay memoria en la gráfica.','pausa']);
  const w=await abre(PANEL(),{contesta:async()=>Error('Cierra el Word y vuelve a probar. [ARCHIVO_ABIERTO]')});
  await w.boton('Guardar en Word').onclick();
  assert.equal(w.ids.jDice.textContent,'Cierra el Word y vuelve a probar.');
});

test('«Lo que se dijo» se pide solo al abrirlo, sale con su minuto y se busca sin tildes',async()=>{
  const texto='[00:00:05] Ana Ruiz: Buenos días.\n[00:12:34] Luis: La climatización de la planta 2.\n[01:02:03] Nos vemos.';
  const v=await abre(PANEL(),{contesta:async()=>({id:1,texto})});
  assert.deepEqual(v.mandado(),[]);
  v.ids.jVerDicho.onclick();
  await v.espera();await v.espera();
  assert.deepEqual(v.mandado(),[{texto:1}]);
  assert.deepEqual([v.ids.jActa.hidden,v.ids.jDicho.hidden,v.ids.jVerDicho.attrs['aria-pressed']],[true,false,'true']);
  assert.deepEqual(v.ids.jDichoLineas.children.map(li=>li.children.map(k=>k.textContent)),
    [['0:05','Ana Ruiz: Buenos días.'],['12:34','Luis: La climatización de la planta 2.'],['1:02:03','Nos vemos.']]);
  assert.equal(v.ids.jDichoCuenta.textContent,'3 frases');
  v.ids.jDichoBusca.value='climatizacion';v.ids.jDichoBusca.oninput();
  await v.espera();
  assert.deepEqual([v.ids.jDichoLineas.children.length,v.ids.jDichoCuenta.textContent],[1,'1 de 3']);
  assert.equal(v.mandado().length,1,'buscar no vuelve a pedirlo');
  v.ids.jVerActa.onclick();
  assert.equal(v.ids.jDicho.hidden,true);
});

test('Una reunión larga no pinta miles de frases: dice cuántas quedan',async()=>{
  const v=await abre(PANEL(),{contesta:async()=>({id:1,texto:Array.from({length:950},(_,i)=>'[00:00:01] frase '+i).join('\n')})});
  v.ids.jVerDicho.onclick();
  await v.espera();await v.espera();
  assert.equal(v.ids.jDichoLineas.children.length,401);
  assert.match(v.ids.jDichoLineas.children[400].textContent,/y 550 frases más/);
});

test('Título y proyecto se cambian en la ficha; el proyecto solo se manda si cambia',async()=>{
  const v=await abre();
  v.boton('Cambiar título').onclick();
  assert.deepEqual([v.ids.jForma.hidden,v.ids.jCabeza.hidden,v.ids.jFTitulo.value,v.ids.jFProyecto.value],[false,true,'Obra 1','0']);
  v.ids.jFTitulo.value='Reunión de obra';
  await v.ids.jForma.onsubmit({preventDefault(){}});
  assert.equal(v.ids.jForma.hidden,true);
  v.boton('Cambiar título').onclick();
  v.ids.jFProyecto.value='5';
  await v.ids.jForma.onsubmit({preventDefault(){}});
  assert.deepEqual(v.mandado(),[{cambia:1,titulo:'Reunión de obra'},{cambia:1,titulo:'Obra 1',proyecto:5}]);
  // El proyecto de esta reunión está cerrado: no se ofrece para otras, pero aquí se tiene que ver.
  v.pon(PANEL({ficha:FICHA({n_proyecto:9,proyecto:'Clínica Sur'})}));
  await v.R.trae();
  assert.deepEqual([v.ids.jFProyecto.children.length,v.ids.jProyecto.children.length],[4,3]);
});

// ───── Preparar, oír, corregir y aprobar ─────
const CON_AUDIO=(mas={})=>FICHA({audio:{hay:true,pesa:'9,8 MB',fuera:false,aqui:true},segundos:2520,aprobada:false,carpeta:true,n_proyecto:4,
  gente:[{nombre:'Ana Ruiz',n:0},{nombre:'Luis Ortega',n:2}],acta:{...ACTA(),minutos:[754]},...mas});

test('Se entra por la lista; una se abre entera con un clic, y «Reuniones» vuelve; la que LIV toca se abre sola',async()=>{
  const v=await abre(), ve=()=>[v.ids.juntas.hidden,v.ids.juntaEntera.hidden];
  assert.deepEqual(ve(),[false,true]);
  v.ids.jLista.children[0].onclick();
  assert.deepEqual(ve(),[true,false]);
  v.ids.jVuelve.onclick();
  assert.deepEqual(ve(),[false,true]);
  await v.R.trae();
  assert.deepEqual(ve(),[false,true],'refrescar no la abre');
  v.pon(PANEL({vez:4}));await v.R.trae();
  assert.deepEqual(ve(),[true,false]);
});

test('Una cita de la agenda se deja preparada con un clic: su título, su proyecto y cómo es, sin empezar a grabar',async()=>{
  const v=await abre(PANEL({proximas:[{n:9,titulo:'Llamada <b>obra</b>',cuando:'hoy',hora:'16:00',dura:'1 h',lugar:'',proyecto:5,nombre:'Nave Hidrotec',llamada:true}]}));
  assert.equal(v.ids.jProximas.children[0].textContent,'hoy16:00Llamada <b>obra</b>Nave Hidrotec · Videollamada · 1 h');
  v.ids.jProximas.children[0].onclick();
  assert.deepEqual([v.ids.jTitulo.value,v.ids.jProyecto.value,v.ids.jLlamada.attrs['aria-checked'],v.hecho],['Llamada <b>obra</b>','5','true',[]]);
});

test('La grabación se trae al darle a oír y no antes; el minuto de un acuerdo la lleva a su sitio',async()=>{
  const v=await abre(PANEL({ficha:CON_AUDIO()}));
  assert.deepEqual([v.ids.jOye.hidden,v.ids.jTotal.textContent,v.hecho],[false,'42:00',[]]);
  const m=v.ids.jActaOtro.children[1].children[0].children[0].children[1].children[0];
  assert.equal(m.textContent,'12:34');
  await m.onclick();
  assert.deepEqual([v.hecho,v.audios[0].currentTime,v.audios[0].paused,v.ids.jPunto.textContent],[[['trae',1]],754,false,'12:34']);
  v.ids.jRitmo.onclick();
  assert.deepEqual([v.audios[0].playbackRate,v.ids.jRitmo.textContent],[1.25,'1,25×']);
  await v.ids.jToca.onclick();
  assert.equal(v.audios[0].paused,true);
  await v.ids.jToca.onclick();
  assert.deepEqual([v.audios.length,v.audios[0].paused,v.audios[0].currentTime],[1,false,754],'sigue donde iba, sin traerla otra vez');
  // Al ver otra se calla y se suelta.
  v.pon(PANEL({ficha:FICHA({id:2})}));await v.R.trae();
  assert.deepEqual([v.audios[0].paused,v.hecho.at(-1),v.ids.jOye.hidden],[true,['suelta','blob:1'],true]);
});

test('El acta se corrige con un clic y se aprueba; Esc no guarda, y lo que se está escribiendo no se pisa',async()=>{
  const v=await abre(PANEL({ficha:CON_AUDIO()}));
  assert.equal(v.ids.jEstado.textContent,'Acta en revisión');
  const acuerdo=()=>v.ids.jActaOtro.children[1].children[0].children[0].children[0];
  acuerdo().onclick();
  let campo=acuerdo();
  assert.deepEqual([campo.tag,campo.value],['textarea','Rehacer el trazado de la planta 2.']);
  campo.value='A medias';
  await v.R.trae();
  assert.equal(acuerdo(),campo,'un refresco no lo cierra');
  campo.onkeydown({key:'Escape',stopPropagation(){}});
  assert.deepEqual([acuerdo().tag,v.mandado()],['span',[]]);
  acuerdo().onclick();campo=acuerdo();campo.value=' Rehacer el trazado entero. ';
  campo.onkeydown({key:'Enter',preventDefault(){}});campo.onblur();
  await v.espera();
  assert.deepEqual(v.mandado(),[{corrige:1,parte:'acuerdos',i:0,uid:'a',texto:'Rehacer el trazado entero.'}],'una vez, no dos');
  const pende=v.ids.jActaOtro.children.find(k=>k.tag==='ul'&&/oferta/.test(k.textContent)).children[1], [quien,fecha]=pende.children[0].children[1].children;
  assert.deepEqual([fecha.type,fecha.title,fecha.className],['date','Definir fecha','ju-cuando ju-falta']);
  assert.equal(quien.textContent,'Quién lo hace');
  fecha.value='2027-01-08';await fecha.onchange();
  assert.deepEqual(v.mandado().at(-1),{corrige:1,parte:'pendientes',i:1,uid:'c',cuando:'2027-01-08'});
  quien.onclick();
  const nombre=v.ids.jActaOtro.children.find(k=>k.tag==='ul'&&/planos/.test(k.textContent)).children[1].children[0].children[1].children[0];
  nombre.value='Marta Gil';nombre.onkeydown({key:'Enter',preventDefault(){}});
  await v.espera();
  assert.deepEqual(v.mandado().at(-1),{corrige:1,parte:'pendientes',i:1,uid:'c',quien:'Marta Gil'});
  await v.boton('Aprobar acta').onclick();
  assert.deepEqual(v.mandado().at(-1),{aprueba:1,sena:'v1'});
  v.pon(PANEL({reuniones:[FILA(1,{aprobada:true})],ficha:CON_AUDIO({aprobada:true})}));await v.R.trae();
  assert.deepEqual([v.ids.jEstado.textContent,v.boton('Aprobar'),v.lista()[0]],['Acta aprobada',undefined,'Obra 1ayer, 10:00 · 42 minAprobada']);
  // Quien está en los contactos lleva a su ficha; la carpeta es la del proyecto.
  v.ids.jActaUno.children[3].children.find(k=>k.tag==='button').onclick();
  v.ids.jCarpeta.onclick();
  assert.deepEqual(v.hecho.slice(-2),[['persona',2],['carpeta',4]]);
});

test('Un título que no vale deja la casilla abierta, con lo escrito y el porqué',async()=>{
  const v=await abre(PANEL(),{contesta:async()=>Error('Ponle un título. [REUNION_TITULO]')});
  v.boton('Cambiar título').onclick();
  v.ids.jFTitulo.value='   ';
  await v.ids.jForma.onsubmit({preventDefault(){}});
  assert.deepEqual([v.ids.jForma.hidden,v.ids.jFTitulo.value,v.ids.jDice.textContent],[false,'   ','Ponle un título.']);
});

// ───── Grabar ─────
test('«Grabar reunión» manda el título, el proyecto y si es una videollamada',async()=>{
  const v=await abre();
  v.ids.jTitulo.value=' Obra planta 2 ';v.ids.jProyecto.value='4';v.ids.jLlamada.onclick();
  await v.ids.jEmpieza.onclick();
  assert.deepEqual(v.hecho,[['graba',{titulo:'Obra planta 2',proyecto:4,pc:true}]]);
  assert.deepEqual([v.ids.jTitulo.value,v.ids.jProyecto.value,v.ids.jLlamada.attrs['aria-checked']],['','0','false'],'eran de esta, no de la siguiente');
});

test('Elegir cómo es la reunión enseña sus pasos, también con un acta a la vista; al elegir una, vuelve su acta',async()=>{
  const v=await abre();
  assert.deepEqual([v.ids.jNada.hidden,v.ids.jVista.hidden,v.ids.jComo.hidden],[true,false,false],'hay un acta: los pasos están a un clic');
  v.ids.jLlamada.onclick();
  assert.deepEqual([v.ids.jNada.hidden,v.ids.jVista.hidden,v.ids.jLlamada.attrs['aria-checked'],v.ids.jSala.attrs['aria-checked']],[false,true,'true','false']);
  // Lo que nadie adivina: por qué el navegador pregunta por la pantalla, qué hay que marcar, y que no se graba.
  assert.match(v.ids.jGuiaPasos.textContent,/Pantalla completa.*Compartir también el audio del sistema.*la imagen no la miro ni la guardo/);
  v.ids.jSala.onclick();
  assert.match(v.ids.jGuiaTitulo.textContent,/en persona/);
  assert.doesNotMatch(v.ids.jGuiaPasos.textContent,/Pantalla/);
  v.ids.jLista.children[0].onclick();
  assert.deepEqual([v.ids.jNada.hidden,v.ids.jVista.hidden],[true,false]);
  v.ids.jComo.onclick();
  assert.equal(v.ids.jNada.hidden,false);
});

test('Si no se puede grabar se dice ahí mismo, y se puede volver a probar',async()=>{
  const v=await abre(PANEL(),{graba:async()=>{throw Error('Permite el micrófono en Windows.')}});
  v.ids.jTitulo.value='Obra';
  await v.ids.jEmpieza.onclick();
  assert.deepEqual([v.ids.jGrabaDice.textContent,v.ids.jGrabaDice.hidden,v.ids.jEmpieza.disabled,v.ids.jTitulo.value],
                   ['Permite el micrófono en Windows.',false,false,'Obra']);
});

test('Mientras graba se ve el tiempo y el nivel; descartar pide dos clics',async()=>{
  const v=await abre();
  const va={id:1,titulo:'Obra',segundos:3725,nivel:.42,espera:0,pc:false,cerrando:false};
  v.R.graba(va);
  assert.deepEqual([v.ids.jGraba.hidden,v.ids.jViva.hidden,v.ids.jReloj.textContent,v.ids.jNivel.vars['--w'],v.ids.jVivaTitulo.textContent],[true,false,'1:02:05','42%','Obra']);
  assert.match(v.ids.jVivaDice.textContent,/no escucho órdenes ni hablo/);
  v.R.graba({...va,espera:9});
  assert.match(v.ids.jVivaDice.textContent,/lo grabado espera aquí/);
  v.ids.jDescarta.onclick();
  assert.equal(v.ids.jDescarta.textContent,'¿Tirar lo grabado?');
  assert.deepEqual(v.hecho,[]);
  v.ids.jDescarta.onclick();
  await v.espera();
  v.ids.jTermina.onclick();
  assert.deepEqual(v.hecho,[['descarta'],['termina']]);
  v.R.graba({...va,cerrando:true});
  assert.deepEqual([v.ids.jTermina.disabled,v.ids.jVivaDice.textContent],[true,'Guardando lo último…']);
  const antes=v.pedido.length;
  v.R.graba(null);
  await v.espera();
  assert.deepEqual([v.ids.jGraba.hidden,v.pedido.length],[false,antes+1],'al acabar, la lista se vuelve a mirar');
});

test('Traer un audio enseña por dónde va; si no vale, dice por qué',async()=>{
  const v=await abre();
  v.ids.jTrae.onclick();
  assert.equal(v.ids.jArchivo.pulsado,1);
  v.ids.jArchivo.files=[{name:'Obra.m4a',size:9}];v.ids.jProyecto.value='5';
  v.ids.jArchivo.onchange();
  await v.espera();
  assert.deepEqual(v.hecho,[['trae','Obra.m4a',5],['va','Trayendo «Obra.m4a» · 50 %']]);
  assert.deepEqual([v.ids.jTrae.textContent,v.ids.jTrae.disabled],['Importar audio…',false]);
  const w=await abre(PANEL(),{traeAudio:async()=>{throw Error('Ese archivo no es un audio. [REUNION_FORMATO]')}});
  w.ids.jArchivo.files=[{name:'x.zip',size:9}];
  w.ids.jArchivo.onchange();
  await w.espera();
  assert.equal(w.ids.jGrabaDice.textContent,'Ese archivo no es un audio.');
});

test('Con qué se pasa a texto lo elige la persona, sabiendo qué sale del PC y qué cuesta',async()=>{
  const v=await abre(PANEL({motores:MOTORES({elevenlabs:{listo:true}})}));
  assert.deepEqual(v.ids.jMotor.children.map(o=>[o.value,o.disabled]),[['pc',false],['elevenlabs',false]]);
  assert.match(v.ids.jMotorDice.textContent,/no sale del PC/);
  v.ids.jMotor.value='elevenlabs';
  v.ids.jMotor.onchange();
  await v.espera();
  assert.deepEqual(v.mandado(),[{motor:'elevenlabs',elige:1}]);
  v.pon(PANEL({motores:MOTORES({elevenlabs:{listo:true},elegido:'elevenlabs'})}));
  await v.R.trae();
  assert.match(v.ids.jMotorDice.textContent,/sale de tu PC y gasta de tus créditos/);
  // Sin oído en este PC no se pasa sola a ElevenLabs: se pregunta.
  v.pon(PANEL({motores:MOTORES({pc:{listo:false,oido:'',donde:''},elevenlabs:{listo:true},elegido:''})}));
  await v.R.trae();
  assert.deepEqual([v.ids.jMotor.value,v.ids.jMotor.children[0].textContent],['','Elige con qué…']);
  v.ids.jMotor.onchange();
  assert.equal(v.mandado().length,1,'«Elige…» no manda nada');
});

test('La pestaña dice si se graba o se trabaja en alguna, y nada si no pasa nada',async()=>{
  const v=await abre(), c=v.ids.cReuniones;
  v.R.pinta({reuniones:{grabando:1,en_ello:0,total:3}});
  assert.deepEqual([c.textContent,c.hidden],['●',false]);
  v.R.pinta({reuniones:{grabando:0,en_ello:1,total:3}});
  assert.deepEqual([c.textContent,c.hidden],['…',false]);
  v.R.pinta({reuniones:{grabando:0,en_ello:0,total:3}});
  assert.equal(c.hidden,true);
  v.R.pinta({});
  assert.equal(c.hidden,true);
});

test('Sin ninguna reunión se dice cómo empezar; sin respuesta se queda lo que había',async()=>{
  const v=await abre(PANEL({reuniones:[],ficha:null}));
  assert.match(v.lista()[0],/graba la primera/);
  assert.deepEqual([v.ids.jNada.hidden,v.ids.jVista.hidden],[false,true]);
  v.pon(Error('caído'));
  await v.R.trae();
  assert.match(v.lista()[0],/graba la primera/);
});

test('La lista se busca por título, proyecto o fecha, sin tildes',async()=>{
  const v=await abre(PANEL({reuniones:[...Array(6)].map((_,i)=>FILA(i+1,i===3?{titulo:'Climatización UCI'}:{}))}));
  assert.equal(v.ids.jBusca.hidden,false);
  v.ids.jBuscaTexto.value='climatizacion';v.ids.jBuscaTexto.oninput();
  assert.deepEqual([v.lista().length,v.ids.jCuenta.textContent],[1,'1 de 6']);
  v.ids.jBuscaTexto.value='zzz';v.ids.jBuscaTexto.oninput();
  assert.equal(v.lista()[0],'Ninguna encaja con «zzz».');
});
