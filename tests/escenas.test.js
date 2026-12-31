'use strict';
// node --test tests/escenas.test.js
// Las escenas de verdad (ui/escenas.js) contra una página fingida. Lo que se vigila:
// que la ventana cambia al panel del tema en el que LIV trabaja y solo a ese, que el
// calendario pinta el mes que es con sus citas, que el correo de otra gente entra como
// texto y nunca como página, que un contacto no se guarda ni se borra sin querer, y que
// un clic pide lo que dice y no otra cosa.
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
    this.tag=tag;this.children=[];this._texto='';this.hidden=false;this.className='';this.title='';
    this.attrs={};this.dataset={};this.tabIndex=-1;this.value='';this.type='';this.open=false;this.enfocado=0;
    this.oye={};
    const clases=new Set();
    this.classList={toggle:(c,si)=>{si?clases.add(c):clases.delete(c)},add:c=>clases.add(c),contains:c=>clases.has(c)};
    this.style={setProperty(){}};this.parentNode={hidden:false};
  }
  append(...k){this.children.push(...k.map(x=>typeof x==='string'?Object.assign(new El('#text'),{_texto:x}):x))}
  replaceChildren(...k){this.children=[...k]}
  setAttribute(k,v){this.attrs[k]=String(v)}
  removeAttribute(k){delete this.attrs[k]}
  blur(){this.fuera=true}
  select(){}
  showModal(){this.open=true}
  close(){this.open=false}
  scrollIntoView(){this.visto=true}
  addEventListener(que,fn){(this.oye[que]=this.oye[que]||[]).push(fn)}
  querySelectorAll(){return this.botones||[]}
  contains(otro){return otro===this||(this.botones||[]).includes(otro)}
  focus(){this.enfocado++}
  get textContent(){return this._texto+this.children.map(k=>k.textContent).join('')}
  get innerText(){return this.textContent}
  get innerHTML(){return this.html||''}
  set textContent(v){this._texto=String(v);this.children=[]}
  // Todas las etiquetas que hay dentro: para comprobar que un correo no ha creado ninguna de más.
  get etiquetas(){return this.children.flatMap(k=>[k.tag,...k.etiquetas])}
}

// `contesta` hace de servidor: recibe lo pedido a /api/escena y devuelve lo que la prueba quiera.
// `guarda` hace lo mismo con /api/contacto. Los relojes no corren solos: los mueve `pasaTiempo`.
// `piezas` hace de lo demás del correo: {imagen, adjunto, carpeta}, cada una lo que devuelve (o un Error);
// y de los proyectos: {proyecto, carpetas, abre}.
function abre(contesta=()=>null,guarda=()=>null,piezas={}){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()]));
  for(const [,id] of html.matchAll(/<[^>]*\bid="([^"]+)"[^>]*\bhidden\b[^>]*>/g))ids[id].hidden=true;
  for(const [,f] of html.matchAll(/data-filtro="([^"]*)"/g)){const b=new El('button');b.dataset.filtro=f;ids.correoFiltros.append(b)}
  for(const [,sitio] of html.matchAll(/data-sitio="([^"]+)"/g)){const b=new El('button');b.dataset.sitio=sitio;ids.correoSitios.append(b)}
  for(const x of ['desarrollo','congelado','terminado']){const b=new El('button');b.dataset.donde=x;b.append(new El('i'));ids.caDonde.append(b)}
  for(const x of ['resumen','procesos','voz']){const b=new El('button');b.dataset.ver=x;ids.pcVer.append(b)}
  for(const x of ['cpu','mem','gpu']){const b=new El('button');b.dataset.orden=x;ids.pcOrden.append(b)}
  for(const x of ['recientes','proyecto','favoritos']){const b=new El('button');b.dataset.ver=x;ids.fiVer.append(b)}
  for(const x of ['resumen','chats','tareas','archivos','reuniones','finanzas','actividad']){const b=new El('button');b.dataset.hoja=x;ids.caHojas.append(b)}
  for(const x of ['personas','empresas','sugeridos']){const b=new El('button');b.dataset.ver=x;ids.geVer.append(b)}
  for(const x of ['resumen','proyectos','correos','reuniones','notas']){const b=new El('button');b.dataset.hoja=x;ids.geHojas.append(b)}
  for(const x of ['semana','mes']){const b=new El('button');b.dataset.vista=x;ids.agendaVistas.append(b)}
  // Los botones que la página trae escritos: los que cambian de escena y las frases a un clic.
  const temas=html.slice(html.indexOf('id="temas"')), enTemas=[], deEscena=[], deFrase=[];
  for(const [etiqueta,nombre] of html.matchAll(/<button[^>]*\bdata-escena="([^"]+)"[^>]*>/g)){
    const b=new El('button');b.dataset.escena=nombre;deEscena.push(b);
    if(temas.includes(etiqueta))enTemas.push(b);
  }
  for(const [,frase] of html.matchAll(/<button[^>]*\bdata-di="([^"]+)"[^>]*>/g)){const b=new El('button');b.dataset.di=frase;deFrase.push(b)}
  ids.ajustes.botones=['nueva','clave','correo','voz','salir'].map(id=>ids[id]);
  const hecho=[], antes=[], pedido=[], body=new El('body'), oye={}, relojes=[];
  const manos={
    repasaCorreo:async()=>({}),
    escena:async dato=>{if(dato.de_antemano){antes.push(dato.de_antemano);return {}}pedido.push(plano(dato));const r=await contesta(plano(dato));if(r instanceof Error)throw r;return r},
    di:f=>hecho.push(['di',f]),escribe:t=>hecho.push(['escribe',t]),calla:()=>hecho.push(['calla']),
    cita:n=>hecho.push(['cita',n]),ponCorreo:()=>hecho.push(['ponCorreo']),firma:(caja,cuenta)=>{caja.firma=cuenta},refresca:()=>hecho.push(['refresca']),
    tarea:d=>hecho.push(['tarea',plano(d)]),
    contacto:async dato=>{hecho.push(['contacto',plano(dato)]);const r=await guarda(plano(dato));if(r instanceof Error)throw r;return r},
    // Una imagen del correo llega como una dirección de la propia ventana (blob:), nunca de fuera.
    imagen:async dato=>{hecho.push(['imagen',plano(dato)]);const r=piezas.imagen?await piezas.imagen(plano(dato)):'blob:foto-'+dato.k;if(r instanceof Error)throw r;return r},
    suelta:url=>hecho.push(['suelta',url]),
    remota:async dato=>{hecho.push(['remota',plano(dato)]);const r=piezas.remota?await piezas.remota(plano(dato)):'blob:web-'+dato.k;if(r instanceof Error)throw r;return r},
    enlace:async dato=>{hecho.push(['enlace',plano(dato)]);const r=piezas.enlace?await piezas.enlace(plano(dato)):{abierto:'x'};if(r instanceof Error)throw r;return r},
    envia:async dato=>{hecho.push(['envia',plano(dato)]);const r=piezas.envia?await piezas.envia(plano(dato)):{dice:'Enviado a luis@acme.test.'};if(r instanceof Error)throw r;return r},
    antes:async dato=>{hecho.push(['antes',plano(dato)]);const r=piezas.antes?await piezas.antes(plano(dato)):null;if(r instanceof Error)throw r;return r},
    adjuntosDe:async(n,c)=>{hecho.push(['adjuntosDe',n,c]);return piezas.fuera?{fuera:piezas.fuera}:{fuera:[]}},
    quitaAdjunto:async n=>{hecho.push(['quitaAdjunto',n])},lleva:async()=>{hecho.push(['lleva'])},
    editaTarea:t=>hecho.push(['edita',t.n]),veTarea:t=>hecho.push(['ve-tarea',t.n]),nuevaTarea:o=>hecho.push(o?['nueva',plano(o)]:['nueva']),abre:(...x)=>hecho.push(['abre',...x]),
    adjunto:async dato=>{
      hecho.push(['adjunto',plano(dato)]);
      const r=piezas.adjunto?await piezas.adjunto(plano(dato)):{nombre:'planos.pdf',ruta:DONDE+'\\planos.pdf',carpeta:DONDE,peso:'1,2 MB',estaba:false,abierto:!!dato.abre};
      if(r instanceof Error)throw r;return r},
    carpeta:async()=>{hecho.push(['carpeta']);const r=piezas.carpeta?await piezas.carpeta():{carpeta:DONDE};if(r instanceof Error)throw r;return r},
    archivos:async cuerpo=>{hecho.push(['archivos',plano(cuerpo)]);const r=piezas.archivos?await piezas.archivos(plano(cuerpo)):null;if(r instanceof Error)throw r;return r||ESTANTE()},
    vistaArchivo:async(id,pagina)=>{hecho.push(['vista',id,pagina]);const r=piezas.vista?await piezas.vista(id,pagina):{url:'blob:1',paginas:1};if(r instanceof Error)throw r;return r},
    miraAdjuntos(){hecho.push(['mira-adjuntos'])},
    procesos:async cuerpo=>{hecho.push(['procesos',plano(cuerpo)]);const r=piezas.procesos?await piezas.procesos(plano(cuerpo)):null;if(r instanceof Error)throw r;return r||PROCESOS()},
    hayVoz:()=>!!piezas.hayVoz,pruebaVoz:()=>hecho.push(['prueba-voz']),ajuste:c=>hecho.push(['ajuste',c]),
    // Los proyectos: lo que el panel guarda con un clic, las carpetas que enseña para elegir y lo que abre.
    proyecto:async dato=>{hecho.push(['proyecto',plano(dato)]);const r=piezas.proyecto?await piezas.proyecto(plano(dato)):null;if(r instanceof Error)throw r;return r},
    carpetas:async ruta=>{hecho.push(['carpetas',ruta]);const r=piezas.carpetas?await piezas.carpetas(ruta):null;if(r instanceof Error)throw r;return r},
    proyectoAbre:async(n,rel)=>{hecho.push(rel===undefined?['abre',n]:['abre',n,rel]);const r=piezas.abre?await piezas.abre(n,rel):{dice:'Abierto.'};if(r instanceof Error)throw r;return r}};
  const caja={LivTaller:{trae(){},frases:()=>[],di(){}},setInterval:()=>0,window:{addEventListener(){}},URL:{revokeObjectURL:u=>hecho.push(['suelta',u])},
    document:{getElementById:id=>ids[id],createElement:tag=>new El(tag),createElementNS:(_,tag)=>new El(tag),createTextNode:t=>Object.assign(new El('#text'),{_texto:t}),body,
      // Como en la página de verdad, <body> también lleva data-escena: solo los botones cambian de escena.
      querySelectorAll:que=>que==='#temas [data-escena]'?enTemas:que==='button[data-escena]'?deEscena:que==='[data-escena]'?[body,...deEscena]
                            :que==='[data-di]'?deFrase:[],
      addEventListener:(que,fn)=>{(oye[que]=oye[que]||[]).push(fn)}},
    localStorage:{getItem:()=>piezas.agenda||'mes',setItem:(k,x)=>hecho.push(['recuerda',x])},Date,Math,JSON,Object,String,Number,Array,Promise,
    setTimeout:(fn,ms)=>relojes.push({fn,ms}),clearTimeout:n=>{if(relojes[n-1])relojes[n-1].fn=null},
  };
  vm.createContext(caja);
  vm.runInContext('var innerWidth=1400,innerHeight=800,history={pushState(){}},addEventListener=()=>{},matchMedia=()=>({matches:'+!!piezas.celular+'});'+ui('celular.js')+'\n'+ui('menu.js')+'\n'+ui('cita.js')+'\n'+ui('entregado.js')+ui('cobro.js')+ui('empresas.js')+ui('cuenta.js')+ui('cartera.js')+'\n'+ui('gente.js')+ui('antes.js')+ui('equipo.js')+ui('archivos.js')+'\n'+ui('reuniones.js')+'\n'+ui('cuaderno.js')+'\n'+ui('boletas.js')+'\n'+ui('conexiones.js')+'\n'+ui('elige.js')+ui('tablon.js')+'\n'+ui('sistema.js')+'\n'+ui('cambios.js')+'\n'+ui('monday.js')+'\n'+ui('carta.js')+'\n'+ui('semana.js')+'\n'+ui('marco.js')+'\n'+ui('escenas.js')+'\nthis.E=LivEscenas;this.R=LivReuniones;',caja);
  vm.runInContext('this.LivEquipo=LivEquipo;this.LivEmpresas=LivEmpresas',caja);
  const E=caja.E;
  E.arranca(manos);
  const espera=()=>new Promise(r=>setImmediate(r));
  const pestana=nombre=>enTemas.find(b=>b.dataset.escena===nombre);
  const tecla=(key,en)=>{for(const fn of oye.keydown||[])fn({key,target:{tagName:en||'BODY'}})};
  const clic=en=>{for(const fn of oye.click||[])fn({target:en})};
  const pasaTiempo=()=>{for(const r of relojes.splice(0))if(r.fn)r.fn()};
  return {manos,caja,antes,E,ids,hecho,pedido,body,espera,pestana,deEscena,deFrase,tecla,clic,relojes,pasaTiempo};
}
const DONDE='C:\\Users\\ana\\Documents\\LIV\\Adjuntos';
const dos=n=>String(n).padStart(2,'0');
const iso=d=>d.getFullYear()+'-'+dos(d.getMonth()+1)+'-'+dos(d.getDate());
const HOY=new Date();
const MES=(dias={})=>({mes:{mes:HOY.getFullYear()+'-'+dos(HOY.getMonth()+1),hoy:iso(HOY),dias}});
const CITA=(n,titulo,hora='',mas={})=>({n,titulo,hora,fin:'',lugar:'',repite:false,...mas});

// ───── Cambiar de escena ─────
test('Al abrir se ve a ella sola, y un paso con tema enseña el panel de ese tema',()=>{
  const v=abre();
  assert.equal(v.E.cual(),'ella');
  v.E.paso({tema:'agenda',ve:'agenda · hoy'});
  assert.equal(v.E.cual(),'agenda');
  assert.equal(v.body.dataset.escena,'agenda');
  assert.equal(v.pestana('agenda').attrs['aria-pressed'],'true');
  v.E.paso({tema:'pc',ve:'abrir · excel'});
  assert.equal(v.E.cual(),'pc');
});

test('En «Trabajar» la ventana no se va sola a otro panel; si se pide verlo, sí',()=>{
  const v=abre();v.E.pon('charla');
  for(const tema of ['archivos','agenda','correo','proyectos','contactos','reuniones','monday','conexiones','pc','cuaderno']){
    v.E.paso({tema,ok:true,ve:'algo · de '+tema});assert.equal(v.E.cual(),'charla',tema);
  }
  v.E.paso({tema:'archivos',ok:true,pedido:true,ve:'mostrar archivos'});assert.equal(v.E.cual(),'archivos');
  v.E.paso({tema:'agenda',ok:true,ve:'agenda · hoy'});assert.equal(v.E.cual(),'agenda','fuera de Trabajar sigue enseñando lo que mira');
});
test('Al ponerse a trabajar en un programa se va a «Trabajar», y no a la lista de conexiones',()=>{
  const v=abre();
  v.E.paso({tema:'conexiones',trabaja:true,ok:true,ve:'SketchUp · mirar el modelo'});
  assert.equal(v.E.cual(),'charla');
  v.E.pon('ella');
  v.E.paso({trabaja:true,ok:true,ve:'modelar aparte · Caldera'});
  assert.equal(v.E.cual(),'charla','también cuando lo hace aparte');
});

test('Un paso sin tema, o con uno que no es un panel, deja la ventana como está',()=>{
  const v=abre();
  v.E.pon('correo');
  for(const ev of [{ve:'recordar · un dato'},{tema:''},{tema:'charla'},{tema:'ella'},{tema:'otro'},null,undefined]){
    v.E.paso(ev);
    assert.equal(v.E.cual(),'correo',JSON.stringify(ev));
  }
  assert.equal(v.E.pon('inventada'),false);
  assert.equal(v.E.cual(),'correo');
});

test('Volver con ella dice si había de dónde volver',()=>{
  const v=abre();
  assert.equal(v.E.vuelve(),false);
  v.E.pon('archivos');
  assert.equal(v.E.vuelve(),true);
  assert.equal(v.E.cual(),'ella');
});

test('Las pestañas y los botones «volver» cambian de escena, y las frases de un panel se dicen',()=>{
  const v=abre();
  assert.deepEqual([...new Set(v.deEscena.map(b=>b.dataset.escena))].sort(),['agenda','archivos','boletas','charla','conexiones','contactos','correo','cuaderno','ella','monday','pc','proyectos','reuniones']);
  v.pestana('pc').onclick();
  assert.equal(v.E.cual(),'pc');
  assert.deepEqual(v.hecho.at(-1),['refresca'],'al abrir tu PC se piden sus medidas ya, sin esperar a la ronda');
  v.deEscena.find(b=>b.dataset.escena==='ella').onclick();
  assert.equal(v.E.cual(),'ella');
  assert.ok(v.deFrase.length>=2);
  v.deFrase[0].onclick();
  assert.deepEqual(v.hecho.at(-1),['di',v.deFrase[0].dataset.di]);
});

test('Un clic en cualquier parte de la ventana no vuelve a pedir el panel que ya se ve',async()=>{
  // <body data-escena> dice qué escena se ve; si además cambiara de escena con un clic, cada clic en un panel
  // (que sube hasta <body>) lo volvería a pedir entero, y esa respuesta pisaría lo que se acaba de guardar.
  assert.match(html,/<body data-escena="ella">/);
  const v=abre(d=>d.cual==='contactos'?{contactos:[],total:0,sugeridos:[],ultimo:null}:MES());
  assert.equal(v.body.onclick,undefined);
  assert.ok(v.deEscena.every(b=>typeof b.onclick==='function'));
  for(const cual of ['agenda','correo','contactos']){
    v.pestana(cual).onclick();await v.espera();
    const pedidas=v.pedido.length, hechas=v.hecho.length;
    v.clic(v.ids.calendario);await v.espera();
    assert.deepEqual([v.pedido.length,v.hecho.length],[pedidas,hechas],cual);
  }
});

// ───── La agenda ─────
test('La agenda pide el mes de hoy y pinta sus semanas enteras, de lunes a domingo',async()=>{
  const v=abre(()=>MES());
  v.E.pon('agenda');await v.espera();
  assert.deepEqual(v.pedido,[{cual:'agenda',anio:HOY.getFullYear(),mes:HOY.getMonth()+1}]);
  const dias=v.ids.calendario.children;
  assert.equal(dias.length%7,0);
  assert.equal(v.ids.calendario.dataset.semanas,String(dias.length/7));
  const delMes=dias.filter(d=>!d.className.includes('fuera'));
  assert.equal(delMes.length,new Date(HOY.getFullYear(),HOY.getMonth()+1,0).getDate());
  assert.equal(delMes[0].children[0].textContent,'1');
  const primero=new Date(HOY.getFullYear(),HOY.getMonth(),1);
  assert.equal(dias.indexOf(delMes[0]),(primero.getDay()+6)%7,'el día 1 cae en su día de la semana');
  const hoy=dias.filter(d=>d.className.includes('es-hoy'));
  assert.equal(hoy.length,1);
  assert.equal(hoy[0].children[0].textContent,String(HOY.getDate()));
  assert.ok(hoy[0].className.includes('elegido'),'y hoy sale elegido');
  assert.ok(v.ids.diaNombre.textContent.startsWith('Hoy · '));
});

test('Cada día enseña sus citas: hasta tres, y si hay más, dos y cuántas quedan',async()=>{
  const hoy=iso(HOY);
  const otro=iso(new Date(HOY.getFullYear(),HOY.getMonth(),HOY.getDate()===10?11:10));
  const v=abre(()=>MES({[hoy]:[CITA(1,'Llamada','09:00',{fin:'09:30',lugar:'Sala 2'}),CITA(2,'Entrega')],
                         [otro]:[1,2,3,4,5].map(n=>CITA(10+n,'Cita '+n,'1'+n+':00'))}));
  v.E.pon('agenda');await v.espera();
  const casilla=dia=>v.ids.calendario.children.find(d=>!d.className.includes('fuera')&&d.children[0].textContent===String(Number(dia.slice(8))));
  assert.deepEqual(casilla(hoy).children.slice(1).map(k=>[k.tag,k.className,k.textContent]),
                   [['span','c','09:00 Llamada'],['span','c todo','Entrega']]);
  assert.deepEqual(casilla(otro).children.slice(1).map(k=>k.textContent),['11:00 Cita 1','12:00 Cita 2','+3']);
  // Al lado, el día elegido con todo: la hora con su fin, el sitio, y un clic la abre en el calendario del PC.
  assert.equal(v.ids.diaCuenta.textContent,'2 citas');
  assert.deepEqual(v.ids.delDia.children.map(k=>k.textContent),['09:00–09:30Llamada · Sala 2','todo el díaEntrega']);
  v.ids.delDia.children[1].onclick();
  assert.deepEqual(v.hecho.at(-1),['cita',2]);
  // Otro día: un clic en su casilla lo elige.
  casilla(otro).onclick();
  assert.equal(v.ids.diaCuenta.textContent,'5 citas');
  assert.equal(v.ids.delDia.children.length,5);
  assert.ok(casilla(otro).className.includes('elegido'));
  assert.ok(!casilla(hoy).className.includes('elegido'));
});

test('Sin citas el día lo dice; y mientras llega la agenda, que la está mirando',async()=>{
  let suelta;
  const v=abre(()=>new Promise(r=>{suelta=()=>r(MES())}));
  v.E.pon('agenda');
  assert.deepEqual(v.ids.delDia.children.map(k=>k.textContent),['Mirando la agenda…']);
  await v.espera();suelta();await v.espera();
  assert.match(v.ids.delDia.children[0].textContent,/^Nada apuntado este día/);
});

test('Pasar de mes pide ese mes, y una respuesta que llega tarde no pisa la del mes que se ve',async()=>{
  const sueltas=[];
  const v=abre(dato=>new Promise(r=>sueltas.push(()=>r({mes:{mes:dato.anio+'-'+dos(dato.mes),hoy:iso(HOY),dias:{}}}))));
  v.E.pon('agenda');
  v.ids.mesDespues.onclick();
  const sig=new Date(HOY.getFullYear(),HOY.getMonth()+1,1);
  assert.deepEqual(v.pedido.at(-1),{cual:'agenda',anio:sig.getFullYear(),mes:sig.getMonth()+1});
  assert.equal(v.ids.calendario.children.filter(d=>!d.className.includes('fuera')).length,
               new Date(sig.getFullYear(),sig.getMonth()+1,0).getDate(),'el mes nuevo se pinta ya, antes de saber sus citas');
  sueltas[1]();await v.espera();
  sueltas[0]();await v.espera();                    // la del mes anterior llega después: no cuenta
  assert.equal(v.E._.mes.datos.mes,sig.getFullYear()+'-'+dos(sig.getMonth()+1));
  v.ids.mesAntes.onclick();v.ids.mesAntes.onclick();
  const ant=new Date(HOY.getFullYear(),HOY.getMonth()-1,1);
  assert.deepEqual(v.pedido.at(-1),{cual:'agenda',anio:ant.getFullYear(),mes:ant.getMonth()+1});
  v.ids.mesHoy.onclick();
  assert.deepEqual(v.pedido.at(-1),{cual:'agenda',anio:HOY.getFullYear(),mes:HOY.getMonth()+1});
});

test('Si LIV toca la agenda con su panel ya a la vista, el mes se vuelve a pedir: acaba de cambiar',async()=>{
  const v=abre(()=>MES());
  v.E.pon('agenda');await v.espera();
  v.E.paso({tema:'agenda',ve:'apuntar cita · Visita'});await v.espera();
  assert.equal(v.pedido.length,2);
  assert.equal(v.E.cual(),'agenda');
});

test('Lo que LIV apunta en otro mes lleva el calendario a su día, esté el panel abierto o no',async()=>{
  const cita={'2027-01-04':[{n:1,titulo:'Llegada del mueble',hora:'09:00',fin:'20:00',lugar:'',repite:false}]};
  const v=abre(p=>({mes:{mes:p.anio+'-'+String(p.mes).padStart(2,'0'),hoy:'2026-12-27',dias:p.mes===1&&p.anio===2027?cita:{}},tareas:{}}));
  v.E.paso({tema:'agenda',ok:true,ve:'apuntar cita',dia:'2027-01-04'});await v.espera();
  assert.equal(v.E.cual(),'agenda');
  assert.deepEqual(v.pedido.at(-1),{cual:'agenda',anio:2027,mes:1});
  assert.match(v.ids.diaNombre.textContent,/4 de enero/);
  assert.match(v.ids.delDia.textContent,/Llegada del mueble/);
  v.E.paso({tema:'agenda',ok:true,ve:'mostrar',dia:'2027-02-10'});await v.espera();
  assert.match(v.ids.diaNombre.textContent,/10 de febrero/);
  v.E.paso({tema:'agenda',ok:true,ve:'agenda',dia:'<b>'});await v.espera();
  assert.match(v.ids.diaNombre.textContent,/10 de febrero/,'lo que no es un día no mueve nada');
});
test('«Vuelve al principio» y «la conversación entera» también se pueden pedir',()=>{
  const v=abre();
  v.E.paso({tema:'charla',ok:true,ve:'mostrar charla'});assert.equal(v.E.cual(),'charla');
  v.E.paso({tema:'ella',ok:true,ve:'mostrar ella'});assert.equal(v.E.cual(),'ella');
});
test('Al enseñar un correo se pide ese, y una sola vez',async()=>{
  const v=abre(()=>null);
  v.E.paso({tema:'correo',ok:true,ve:'mostrar correo · 12',correo:{abre:12,carpeta:''}});await v.espera();
  assert.equal(v.E.cual(),'correo');
  assert.deepEqual(v.pedido,[{cual:'correo',abre:12,carpeta:'',ya:true}]);
});

// ───── El correo ─────
const CORREO=(n,quien,asunto,mas={})=>({n,quien,direccion:'x@prueba.test',asunto,cuando:'hoy 10:00',momento:0,leido:true,adjuntos:0,...mas});
const LISTA=(correos,mas={})=>({carpeta:'Bandeja de entrada',total:correos.length,sin_leer:correos.filter(c=>!c.leido).length,
                               busca:false,suyos:false,entrada:true,correos,cuando:0,...mas});
const CUENTA={puesta:true,direccion:'ana@prueba.test'};
const ABIERTO=(mas={})=>({n:2,carpeta:'Bandeja de entrada',de:'Juan Pérez <juan@acme.test>',para:'Ana Ruiz <ana@prueba.test>',
                          fecha:'jueves 24 de diciembre, 10:00',asunto:'Reunión de obra',texto:'Hola Ana:\n\n¿El jueves a las 10?',
                          cortado:false,invitacion:null,adjuntos:[],...mas});

test('El correo pide el buzón y pinta la bandeja: quién, asunto y cuándo, y lo no leído marcado',async()=>{
  const v=abre(()=>({cuenta:CUENTA,lista:LISTA([CORREO(2,'Juan Pérez','Reunión de obra',{leido:false}),
                                               CORREO(1,'María López','Presupuesto',{adjuntos:1})]),abierto:null}));
  v.E.pon('correo');
  assert.equal(v.ids.correoDice.textContent,'Mirando el buzón…');
  await v.espera();
  assert.deepEqual(v.pedido,[{cual:'correo'}]);
  assert.equal(v.ids.correoDe.textContent,'ana@prueba.test');
  assert.equal(v.ids.correoCuenta.textContent,'1 sin leer · 2 correos');
  assert.equal(v.ids.correoDice.hidden,true);
  assert.equal(v.ids.correoPon.hidden,true);
  const [juan,maria]=v.ids.correos.children;
  assert.equal(juan.className,'carta nueva');
  assert.equal(maria.className,'carta');
  assert.deepEqual(juan.children.map(k=>k.textContent),['JP','Juan PérezReunión de obra','hoy 10:00']);
  assert.equal(maria.children[1].textContent,'María LópezPresupuesto · con adjuntos');
  assert.match(v.ids.abierto.textContent,/Elige un correo de la lista/);
});

test('Un clic en un correo lo pide por su número y su carpeta, y se lee ahí con sus botones',async()=>{
  const lista=LISTA([CORREO(2,'Juan Pérez','Reunión de obra',{leido:false})]);
  const v=abre(d=>({cuenta:CUENTA,lista,abierto:d.abre?ABIERTO({adjuntos:[{i:1,nombre:'planos.pdf',peso:'1,2 MB',guarda:true}]}):null}));
  v.E.pon('correo');await v.espera();
  v.ids.correos.children[0].onclick();
  // El clic se nota al momento, con lo que ya dice la lista.
  assert.equal(v.ids.abierto.textContent,'Reunión de obraDe Juan PérezAbriendo el correo…');
  assert.equal(v.ids.correos.children[0].className,'carta nueva elegida');
  assert.equal(v.ids.correoDice.hidden,true,'la lista no se mueve');
  await v.espera();
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',abre:2,carpeta:'Bandeja de entrada',ya:true});
  assert.equal(v.ids.correos.children[0].className,'carta nueva elegida');
  const [sobre,adjuntos,guardado,texto,hacer]=v.ids.abierto.children;
  assert.match(sobre.textContent,/^Reunión de obraDe Juan Pérez <juan@acme\.test>Para Ana Ruiz/);
  // El adjunto, con su nombre, su peso y sus dos botones: guardarlo y abrirlo son un clic, no una frase.
  assert.deepEqual(adjuntos.children.map(a=>a.children.map(k=>[k.tag,k.textContent])),
    [[['span','planos.pdf'],['em','1,2 MB'],['button','Abrir'],['button','Guardar']]]);
  assert.equal(guardado.className,'guardado');
  assert.equal(guardado.hidden,true,'aún no se ha guardado nada');
  assert.equal(texto.textContent,'Hola Ana:\n\n¿El jueves a las 10?');
  assert.deepEqual(hacer.children.map(b=>b.textContent),['Responder','Responder con LIV','Reenviar','Crear tarea','Léemelo','Resúmelo','Borrar']);
  hacer.children[4].onclick();
  assert.deepEqual(v.hecho.at(-1),['di','Léeme el correo n.º 2 de «Bandeja de entrada»']);
  hacer.children[5].onclick();
  assert.deepEqual(v.hecho.at(-1),['di','Resúmeme el correo n.º 2 de «Bandeja de entrada»']);
  // Pedírselo a LIV no manda nada: deja la frase empezada para que digas qué contestar.
  hacer.children[1].onclick();
  assert.deepEqual(v.hecho.at(-1),['escribe','Responde al correo n.º 2 de «Bandeja de entrada» diciendo que ']);
});

// ───── Los adjuntos y las imágenes de un correo ─────
const FOTOS=[{k:0,nombre:'image001.png',ancho:800,alto:600,peso:'12 KB',adjunto:0},
             {k:1,nombre:'fachada norte.jpg',ancho:1600,alto:1200,peso:'3 KB',adjunto:1},
             {k:2,nombre:'detalle.jpg',ancho:0,alto:0,peso:'5 KB',adjunto:2}];
const ADJUNTOS=[{i:1,nombre:'fachada norte.jpg',peso:'3 KB',guarda:true},{i:2,nombre:'detalle.jpg',peso:'5 KB',guarda:true},
                {i:3,nombre:'plano.pdf',peso:'1 KB',guarda:true},{i:4,nombre:'visor.exe',peso:'1 KB',guarda:false}];
// Un buzón de dos correos: el n.º 2 trae imágenes y adjuntos; el n.º 1, nada. Lo abierto sigue abierto al refrescar.
function conFotos(piezas={},mas={}){
  let abierto=null;
  const v=abre(d=>{
    if(d.abre)abierto=d.abre===2?ABIERTO({imagenes:FOTOS,mas_imagenes:0,adjuntos:ADJUNTOS,...mas}):ABIERTO({n:1,asunto:'Otro',imagenes:[],adjuntos:[]});
    return {cuenta:CUENTA,lista:LISTA([CORREO(2,'Juan Pérez','Fotos de la obra'),CORREO(1,'María López','Otro')]),abierto};
  },()=>null,piezas);
  const abreEl=async i=>{v.ids.correos.children[i].onclick();await v.espera();await v.espera()};
  const parte=clase=>v.ids.abierto.children.find(k=>k.className.split(' ')[0]===clase);
  return {v,abreEl,parte,imagenes:()=>v.hecho.filter(h=>h[0]==='imagen').map(h=>h[1].k)};
}

test('Las imágenes de un correo se ven en su tira: se piden al PC de una en una y solo una vez',async()=>{
  const {v,abreEl,parte,imagenes}=conFotos();
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  assert.deepEqual(v.ids.abierto.children.map(k=>k.className),['sobre','adjuntos','fotos','guardado','carta-texto','hacer']);
  const tira=parte('fotos');
  assert.deepEqual(tira.children.map(b=>[b.tag,b.className,b.children[0].tag,b.children[0].alt,b.children[0].src]),
    [['button','foto','img','image001.png','blob:foto-0'],['button','foto','img','fachada norte.jpg','blob:foto-1'],
     ['button','foto','img','detalle.jpg','blob:foto-2']]);
  assert.equal(tira.children[0].title,'image001.png · 12 KB · 800 × 600. Clic: verla grande.');
  assert.equal(tira.children[2].title,'detalle.jpg · 5 KB. Clic: verla grande.','sin medidas no se inventan');
  assert.deepEqual(plano(v.hecho.filter(h=>h[0]==='imagen')[0]),['imagen',{n:2,carpeta:'Bandeja de entrada',k:0}]);
  assert.deepEqual(imagenes(),[0,1,2]);
  // Volver a pintar el mismo correo (un «Actualizar», un paso de LIV) no las pide otra vez.
  v.ids.correoRefresca.onclick();await v.espera();await v.espera();
  v.E.paso({tema:'correo'});await v.espera();await v.espera();
  assert.deepEqual(imagenes(),[0,1,2]);
  assert.deepEqual(parte('fotos').children.map(b=>b.children[0].src),['blob:foto-0','blob:foto-1','blob:foto-2']);
  assert.equal(v.hecho.filter(h=>h[0]==='suelta').length,0);
});

test('Al abrir otro correo, las imágenes del anterior se sueltan; una que llega tarde no se pinta',async()=>{
  let suelta=null;
  const {v,abreEl,parte,imagenes}=conFotos({imagen:d=>d.k===1?new Promise(r=>{suelta=()=>r('blob:tarde')}):'blob:foto-'+d.k});
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  assert.deepEqual(imagenes(),[0,1],'la tercera espera a que llegue la segunda');
  const vieja=parte('fotos').children[1].children[0];
  await abreEl(1);
  assert.deepEqual(v.hecho.filter(h=>h[0]==='suelta').map(h=>h[1]),['blob:foto-0']);
  assert.equal(parte('fotos'),undefined,'el otro correo no trae imágenes');
  suelta();await v.espera();await v.espera();
  assert.equal(vieja.src,undefined,'se pintó en un correo que ya no se ve');
  assert.deepEqual(v.hecho.filter(h=>h[0]==='suelta').map(h=>h[1]),['blob:foto-0','blob:tarde']);
  assert.deepEqual(imagenes(),[0,1],'y lo que quedaba por pedir de aquel correo no se pide');
});

test('Un clic en una imagen la enseña grande; las flechas pasan a la de al lado y Esc la cierra sin salir del correo',async()=>{
  const {v,abreEl,parte}=conFotos();
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  assert.equal(v.ids.visor.hidden,true);
  parte('fotos').children[1].onclick();
  assert.equal(v.ids.visor.hidden,false);
  assert.equal(v.ids.visorNombre.textContent,'fachada norte.jpg · 2 de 3');
  assert.deepEqual([v.ids.visorFoto.src,v.ids.visorFoto.alt,v.ids.visorFoto.hidden],['blob:foto-1','fachada norte.jpg',false]);
  v.tecla('ArrowRight');
  assert.equal(v.ids.visorNombre.textContent,'detalle.jpg · 3 de 3');
  v.tecla('ArrowRight');
  assert.equal(v.ids.visorNombre.textContent,'image001.png · 1 de 3','da la vuelta');
  v.ids.visorAntes.onclick();
  assert.equal(v.ids.visorFoto.src,'blob:foto-2');
  // Volver (Esc) cierra la imagen y dice que había de dónde volver; el correo sigue a la vista.
  assert.equal(v.E.vuelve(),true);
  assert.deepEqual([v.ids.visor.hidden,v.E.cual()],[true,'correo']);
  assert.equal(v.E.vuelve(),true);
  assert.equal(v.E.cual(),'ella');
  // Con una sola imagen no hay flechas; y cambiar de panel con una abierta la cierra.
  v.E.pon('correo');await v.espera();
  parte('fotos').children[0].onclick();
  v.ids.visor.onclick({target:v.ids.visorNombre});
  assert.equal(v.ids.visor.hidden,false,'un clic en la barra no la cierra');
  v.ids.visor.onclick({target:v.ids.visor});
  assert.equal(v.ids.visor.hidden,true,'tocar fuera de la imagen sí');
  parte('fotos').children[0].onclick();
  v.E.pon('agenda');
  assert.equal(v.ids.visor.hidden,true);
});

test('Desde la imagen grande se guarda o se abre en el PC, y dice dónde ha quedado',async()=>{
  const {v,abreEl,parte}=conFotos({adjunto:d=>({nombre:'image001.png',ruta:DONDE+'\\image001.png',carpeta:DONDE,peso:'12 KB',estaba:false,abierto:!!d.abre})});
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  parte('fotos').children[0].onclick();
  v.ids.visorGuarda.onclick();
  assert.equal(v.ids.visorDice.textContent,'Guardando «image001.png»…');
  await v.espera();
  assert.deepEqual(plano(v.hecho.at(-1)),['adjunto',{n:2,carpeta:'Bandeja de entrada',foto:0}]);
  assert.equal(v.ids.visorDice.textContent,'Guardado: «image001.png», en '+DONDE+'.');
  v.ids.visorAbre.onclick();await v.espera();
  assert.deepEqual(plano(v.hecho.at(-1)),['adjunto',{n:2,carpeta:'Bandeja de entrada',foto:0,abre:true}]);
  assert.equal(v.ids.visorDice.textContent,'Abierto: «image001.png», en '+DONDE+'.');
  // Lo mismo queda dicho en el correo, para cuando se cierre la imagen.
  assert.match(parte('guardado').textContent,/^Abierto: «image001\.png»/);
});

test('Una imagen que no se deja pintar lo dice, y las demás se ven',async()=>{
  const {v,abreEl,parte}=conFotos({imagen:d=>d.k===1?Object.assign(new Error('Esa imagen no está. [IMAGEN_NADA]'),{codigo:'IMAGEN_NADA'}):'blob:foto-'+d.k});
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  const [una,rota,otra]=parte('fotos').children;
  assert.deepEqual([una.children[0].src,rota.children[0].src,otra.children[0].src],['blob:foto-0',undefined,'blob:foto-2']);
  assert.equal(rota.classList.contains('rota'),true);
  assert.equal(rota.title,'Esta imagen no se puede mostrar.');
  rota.onclick();
  assert.deepEqual([v.ids.visor.hidden,v.ids.visorFoto.hidden,v.ids.visor.classList.contains('rota')],[false,true,true]);
  v.tecla('ArrowRight');
  assert.deepEqual([v.ids.visorFoto.hidden,v.ids.visor.classList.contains('rota'),v.ids.visorFoto.src],[false,false,'blob:foto-2']);
  // Y si lo que llega no es una imagen de verdad, el navegador lo dice y se marca igual.
  una.children[0].onerror();
  assert.equal(una.classList.contains('rota'),true);
});

test('Un adjunto se guarda o se abre con un clic, y se dice dónde queda; la carpeta se abre con otro',async()=>{
  const {v,abreEl,parte}=conFotos({adjunto:d=>({nombre:'plano.pdf',ruta:DONDE+'\\plano.pdf',carpeta:DONDE,peso:'1 KB',estaba:d.adjunto===3&&!d.abre,abierto:!!d.abre})});
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  const fila=parte('adjuntos');
  assert.deepEqual(fila.children.map(a=>a.tag==='button'?a.textContent:a.children.map(k=>k.textContent).join('|')),
    ['fachada norte.jpg|3 KB|Abrir|Guardar','detalle.jpg|5 KB|Abrir|Guardar','plano.pdf|1 KB|Abrir|Guardar',
     'visor.exe|1 KB|no se abre desde aquí','Guardar todos']);
  // Lo que puede ejecutar cosas no lleva botones, y dice por qué.
  assert.match(fila.children[3].children[2].title,/pueden ejecutar cosas/);
  const [,,abrir,guardar]=fila.children[2].children;
  guardar.onclick();
  assert.equal(parte('guardado').textContent,'Guardando «plano.pdf»…');
  await v.espera();
  assert.deepEqual(plano(v.hecho.at(-1)),['adjunto',{n:2,carpeta:'Bandeja de entrada',adjunto:3}]);
  assert.deepEqual([parte('guardado').hidden,parte('guardado').children[0].textContent],[false,'Ya estaba guardado: «plano.pdf», en '+DONDE+'.']);
  abrir.onclick();await v.espera();
  assert.deepEqual(plano(v.hecho.at(-1)),['adjunto',{n:2,carpeta:'Bandeja de entrada',adjunto:3,abre:true}]);
  assert.equal(parte('guardado').children[0].textContent,'Abierto: «plano.pdf», en '+DONDE+'.');
  const carpeta=parte('guardado').children[1];
  assert.deepEqual([carpeta.tag,carpeta.textContent,carpeta.title],['button','Abrir carpeta',DONDE]);
  await carpeta.onclick();
  assert.deepEqual(v.hecho.at(-1),['carpeta']);
  // No se ha pintado el correo otra vez para decirlo: las imágenes siguen siendo las mismas piezas.
  assert.equal(v.hecho.filter(h=>h[0]==='imagen').length,3);
  // «Guardar todos» pide cada uno de los que se pueden guardar, y ninguno de los que no.
  fila.children[4].onclick();await v.espera();await v.espera();
  assert.deepEqual(v.hecho.filter(h=>h[0]==='adjunto').slice(-3).map(h=>h[1].adjunto),[1,2,3]);
  assert.equal(parte('guardado').children[0].textContent,'Guardados 3 archivos en '+DONDE+'.');
});

test('Si guardar o abrir falla se dice en llano, y lo dicho no se queda para el siguiente correo',async()=>{
  const {v,abreEl,parte}=conFotos({adjunto:()=>Object.assign(new Error('Eso solo funciona en Windows. [SOLO_WINDOWS]'),{codigo:'SOLO_WINDOWS'}),
                                    carpeta:()=>new Error('No encuentro la carpeta. [NO_ESTA]')},{imagenes:[]});
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  parte('adjuntos').children[0].children[2].onclick();await v.espera();
  assert.equal(parte('guardado').textContent,'Eso solo funciona en Windows.');
  assert.equal(parte('guardado').classList.contains('cae'),true);
  parte('adjuntos').children.at(-1).onclick();await v.espera();await v.espera();
  assert.equal(parte('guardado').textContent,'No he podido con: fachada norte.jpg, detalle.jpg, plano.pdf.');
  await abreEl(1);
  assert.equal(parte('guardado'),undefined,'un correo sin adjuntos ni imágenes no tiene dónde decirlo');
  await abreEl(0);
  assert.equal(parte('guardado').hidden,true);
});

test('Los nombres de las imágenes y los adjuntos entran como texto, y la ventana no crea más que sus piezas',async()=>{
  const MALO='<img src=x onerror="alert(1)"><script>alert(2)</script>';
  const {v,abreEl,parte}=conFotos({},{imagenes:[{k:0,nombre:MALO,ancho:10,alto:10,peso:'1 KB',adjunto:1}],mas_imagenes:4,
                                       adjuntos:[{i:1,nombre:MALO,peso:'1 KB',guarda:true},{i:2,nombre:MALO,peso:'1 KB',guarda:false}]});
  v.E.pon('correo');await v.espera();
  await abreEl(0);
  assert.deepEqual([...new Set(v.ids.abierto.etiquetas)].sort(),['#text','b','button','div','em','h4','img','p','span']);
  const imagen=parte('fotos').children[0].children[0];
  assert.deepEqual([imagen.alt,imagen.src,imagen.children.length],[MALO,'blob:foto-0',0]);
  assert.equal(parte('fotos').children[1].textContent,'y 4 más, entre los adjuntos');
  assert.equal(parte('adjuntos').children[0].children[0].textContent,MALO);
  parte('fotos').children[0].onclick();
  assert.equal(v.ids.visorNombre.textContent,MALO,'una sola imagen: sin «1 de 1»');
  assert.equal(v.ids.visorAntes.hidden&&v.ids.visorDespues.hidden,true);
  // La dirección de una imagen la pone la ventana: del correo no sale ninguna.
  const puestas=[...ui('escenas.js').matchAll(/\.src\s*=(?!=)\s*([^;]+);/g)].map(m=>m[1]);
  assert.deepEqual([...new Set(puestas)].sort(),['fotos.urls[k]','url']);
});

test('Lo que trae un correo entra como texto: ni su asunto ni su cuerpo crean nada en la página',async()=>{
  const MALO='<img src=x onerror="alert(1)"><script>alert(2)</script>';
  const v=abre(d=>({cuenta:CUENTA,lista:LISTA([CORREO(2,MALO,MALO)]),abierto:d.abre?ABIERTO({asunto:MALO,de:MALO,para:MALO,texto:MALO,
                    adjuntos:[{nombre:MALO,peso:'1 KB'}]}):null}));
  v.E.pon('correo');await v.espera();
  v.ids.correos.children[0].onclick();await v.espera();
  const etiquetas=[...v.ids.correos.etiquetas,...v.ids.abierto.etiquetas];
  assert.deepEqual([...new Set(etiquetas)].sort(),['#text','b','button','div','em','h4','li','p','span'],'solo las piezas de la ventana');
  assert.equal(v.ids.abierto.children[3].textContent,MALO,'el cuerpo, tal cual, como texto');
  assert.ok(v.ids.correos.children[0].textContent.includes(MALO));
  assert.doesNotMatch(ui('escenas.js'),/innerHTML|outerHTML|insertAdjacentHTML|document\.write/);
});

test('Sin cuenta puesta el panel lo dice y ofrece ponerla',async()=>{
  const v=abre(()=>({cuenta:{puesta:false},lista:null,abierto:null}));
  v.E.pon('correo');await v.espera();
  assert.match(v.ids.correoDice.textContent,/^Aún no has puesto tu correo/);
  assert.equal(v.ids.correoPon.hidden,false);
  assert.equal(v.ids.correoRefresca.hidden,true);
  v.ids.correoPon.onclick();
  assert.deepEqual(v.hecho.at(-1),['ponCorreo']);
});

test('Si el buzón no contesta se dice por qué, y «Actualizar» lo vuelve a pedir',async()=>{
  let falla=true;
  const v=abre(()=>falla?Object.assign(new Error('El servidor de correo no contesta.'),{codigo:'CORREO_RED'})
                        :{cuenta:CUENTA,lista:LISTA([]),abierto:null});
  v.E.pon('correo');await v.espera();
  assert.equal(v.ids.correoDice.textContent,'El servidor de correo no contesta.');
  assert.equal(v.ids.correoDice.classList.contains('cae'),true);
  falla=false;
  v.ids.correoRefresca.onclick();await v.espera();
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',refresca:true,sitio:'entrada'});
  assert.equal(v.ids.correoDice.textContent,'No hay correos en esta carpeta.');
  assert.equal(v.ids.correoDice.classList.contains('cae'),false);
});

// ───── Lo que trae el tablero: las cuentas de las pestañas ─────
const AHORA=()=>Math.floor(Date.now()/1000);
test('La pestaña de la agenda cuenta las citas de hoy; las de otros días, no',()=>{
  const v=abre();
  const manana=iso(new Date(Date.now()+86400000)), lejos=iso(new Date(Date.now()+9*86400000));
  v.E.pinta({agenda:[]});
  assert.equal(v.ids.cAgenda.hidden,true);
  v.E.pinta({agenda:[{n:1,titulo:'Llamada',dia:iso(HOY),hora:'23:59',cuando:AHORA()+1200,lugar:'Sala 2'},
                     {n:2,titulo:'Entrega',dia:manana,hora:'',cuando:AHORA()+90000},
                     {n:3,titulo:'Curso',dia:lejos,hora:'09:00',cuando:AHORA()+800000}]});
  assert.equal(v.ids.cAgenda.textContent,'1','en la pestaña, las de hoy');
  assert.equal(v.ids.cAgenda.hidden,false);
  v.E.pinta({agenda:[{n:3,titulo:'Curso',dia:lejos,hora:'09:00',cuando:AHORA()+800000}]});
  assert.equal(v.ids.cAgenda.hidden,true);
});

test('La pestaña del correo cuenta los que hay sin leer; sin haber mirado el buzón no cuenta nada',()=>{
  const v=abre();
  v.E.pinta({correo:{puesta:true,sin_leer:null,ultimo:null}});          // aún no se ha mirado el buzón
  assert.equal(v.ids.cCorreo.hidden,true);
  v.E.pinta({correo:{puesta:true,sin_leer:2,ultimo:{n:5,quien:'Luis Ortega',asunto:'Mediciones de la planta 2',cuando:'hoy 09:10'}}});
  assert.equal(v.ids.cCorreo.textContent,'2');
  assert.equal(v.ids.cCorreo.hidden,false);
  v.E.pinta({correo:{puesta:true,sin_leer:0,ultimo:null}});
  assert.equal(v.ids.cCorreo.hidden,true);
  assert.deepEqual(v.hecho,[],'contar no pide nada a nadie');
});

test('La pestaña de archivos cuenta los encargos en marcha',()=>{
  const v=abre();
  v.E.pinta({encargos:[{n:1,como:'marcha'},{n:2,como:'hecho'},{n:3,como:'marcha'}]});
  assert.equal(v.ids.cArchivos.textContent,'2');
  v.E.pinta({encargos:[{n:2,como:'hecho'}]});
  assert.equal(v.ids.cArchivos.hidden,true);
  v.E.pinta(null);                                          // sin datos no rompe
});

test('En la lista, cuándo llegó un correo se dice corto: la hora si es de hoy, «ayer», o el día',()=>{
  const {llego}=abre().E._;
  const a=(dias,h=9,m=5)=>{const d=new Date();return new Date(d.getFullYear(),d.getMonth(),d.getDate()-dias,h,m).getTime()/1000};
  assert.equal(llego({momento:a(0),cuando:'x'}),'09:05');
  assert.equal(llego({momento:a(1,23,59),cuando:'x'}),'ayer');
  const antes=new Date(a(3)*1000), MESES=['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'];
  assert.equal(llego({momento:a(3),cuando:'x'}),antes.getDate()+' '+MESES[antes.getMonth()]+(antes.getFullYear()===new Date().getFullYear()?'':' '+antes.getFullYear()));
  assert.equal(llego({momento:new Date(2019,4,7,10).getTime()/1000,cuando:'x'}),'7 may 2019');
  // Sin fecha que entender, lo que dijo el servidor.
  assert.equal(llego({momento:null,cuando:'mar 07/05 10:00'}),'mar 07/05 10:00');
  assert.equal(llego({}),'');
});

test('Las siglas de quien escribe salen de su nombre, sea como sea',()=>{
  const {siglas}=abre().E._;
  assert.deepEqual(['Juan Pérez','maría','Colegio de Ingenieros','','  ','"Ana" <a@b.test>','Ñu Álvarez'].map(siglas),
                   ['JP','M','CI','·','·','AT','ÑÁ']);
});

// ───── Escribir y los ajustes ─────
test('«Escribir» abre y cierra la barra, y ponerse a teclear la abre sola',()=>{
  const v=abre();
  assert.equal(v.body.dataset.escribe,undefined);
  v.ids.escribir.onclick();
  assert.equal(v.body.dataset.escribe,'si');
  assert.equal(v.ids.escribir.attrs['aria-expanded'],'true');
  assert.equal(v.ids.dicho.enfocado,1);
  v.ids.escribir.onclick();
  assert.equal(v.body.dataset.escribe,undefined);
  assert.equal(v.ids.escribir.attrs['aria-expanded'],'false');
  // Una letra, fuera de cualquier campo: se abre. Una tecla que no escribe, o dentro de un campo: no.
  for(const [tecla,en] of [['Escape'],[' '],['Enter'],['a','INPUT'],['b','SELECT']]){v.tecla(tecla,en);assert.equal(v.body.dataset.escribe,undefined,tecla)}
  v.tecla('h');
  assert.equal(v.body.dataset.escribe,'si');
});

test('en la conversación entera la barra está siempre: «Escribir» solo lleva el cursor a ella, y se abre por lo último dicho',()=>{
  const v=abre();
  Object.assign(v.ids.hablado,{scrollTop:0,scrollHeight:900});
  v.E.pon('charla');
  assert.equal(v.ids.hablado.scrollTop,900);
  v.ids.escribir.onclick();v.ids.escribir.onclick();
  assert.equal(v.body.dataset.escribe,undefined);
  assert.equal(v.ids.dicho.enfocado,2);
  // Junto a un panel también está siempre; con un tablero a todo lo ancho espera detrás de «Escribir», para no taparlo.
  v.E.pon('agenda');
  v.ids.escribir.onclick();
  assert.equal(v.body.dataset.escribe,undefined);
  assert.equal(v.ids.dicho.enfocado,3);
  v.E.pon('monday');v.body.dataset.ancho='si';
  v.ids.escribir.onclick();
  assert.equal(v.body.dataset.escribe,'si');
});

test('«Callar» la calla, y los ajustes se cierran al elegir uno o al tocar fuera',()=>{
  const v=abre();
  v.ids.callar.onclick();
  assert.deepEqual(v.hecho.at(-1),['calla']);
  v.ids.ajustes.open=true;
  v.clic(v.ids.clave);                                      // dentro del menú: sigue abierto hasta que el botón lo cierra
  assert.equal(v.ids.ajustes.open,true);
  for(const fn of v.ids.clave.oye.click)fn();
  assert.equal(v.ids.ajustes.open,false);
  v.ids.ajustes.open=true;
  v.clic(v.ids.hablado);
  assert.equal(v.ids.ajustes.open,false);
});

// ───── Las tareas ─────
const TAREA=(n,texto,mas={})=>({n,texto,para:'',dias:null,plazo:'',proyecto:'',hecha:false,dicho:'n.º '+n+': '+texto,...mas});
const TAREAS=(pendientes,mas={})=>({pendientes,hechas:[],total:pendientes.length,vencidas:pendientes.filter(t=>t.dias!==null&&t.dias<0).length,
                                    hoy:pendientes.filter(t=>t.dias===0).length,hechas_hoy:0,...mas});
const casillaDe=(v,dia)=>v.ids.calendario.children.find(d=>!d.className.includes('fuera')&&d.children[0].textContent===String(Number(dia.slice(8))));
const CLIC={stopPropagation(){}};

test('El calendario enseña, tras las citas de cada día, las tareas que vencen en él',async()=>{
  const hoy=iso(HOY);
  const v=abre(()=>({...MES({[hoy]:[CITA(1,'Llamada','09:00')]}),
                     tareas:{[hoy]:[TAREA(4,'Revisar mediciones',{para:hoy,dias:0,plazo:'hoy'}),TAREA(5,'Pedir presupuesto',{para:hoy,dias:0,plazo:'hoy'}),
                                    TAREA(6,'Llamar a Luis',{para:hoy,dias:0,plazo:'hoy'})]}}));
  v.E.pon('agenda');await v.espera();
  // Caben tres cosas: con cuatro, dos y cuántas quedan. Las citas, primero.
  assert.deepEqual(casillaDe(v,hoy).children.slice(1).map(k=>[k.tag,k.className,k.textContent]),
                   [['span','c','09:00 Llamada'],['span','c vence','Revisar mediciones'],['em','','+2']]);
  assert.ok(casillaDe(v,hoy).title.endsWith(' · 1 cita · 3 tareas'),casillaDe(v,hoy).title);
  // Al lado, el día elegido: sus citas y, debajo, sus tareas con su casilla.
  assert.equal(v.ids.diaCuenta.textContent,'1 cita · 3 tareas');
  const filas=v.ids.delDia.children;
  assert.deepEqual(filas.map(k=>k.className),['','tarea','tarea','tarea']);
  assert.deepEqual(filas[1].children.map(k=>[k.tag,k.className,k.textContent]),[['button','marca',''],['span','que','Revisar mediciones']]);
  filas[1].children[0].onclick(CLIC);
  assert.deepEqual(v.hecho.at(-1),['tarea',{n:4,hecha:true}]);
});

test('Un día con tareas y sin citas no está vacío; y un mes sin tareas se pinta igual que antes',async()=>{
  const hoy=iso(HOY);
  const v=abre(()=>({...MES(),tareas:{[hoy]:[TAREA(4,'Revisar mediciones',{para:hoy,dias:0})]}}));
  v.E.pon('agenda');await v.espera();
  assert.equal(v.ids.diaCuenta.textContent,'1 tarea');
  assert.deepEqual(v.ids.delDia.children.map(k=>k.className),['tarea']);
  // Un servidor que no manda tareas (o manda otra cosa) no rompe el calendario.
  for(const raro of [undefined,null,'x',[]]){
    const w=abre(()=>({...MES({[hoy]:[CITA(1,'Llamada','09:00')]}),tareas:raro}));
    w.E.pon('agenda');await w.espera();
    assert.deepEqual(casillaDe(w,hoy).children.slice(1).map(k=>k.textContent),['09:00 Llamada']);
    assert.equal(w.ids.diaCuenta.textContent,'1 cita');
  }
});

test('La pestaña de la agenda cuenta también lo que vence hoy y lo ya vencido',()=>{
  const v=abre();
  const cita=(n,mas={})=>({n,titulo:'Cita '+n,dia:iso(HOY),hora:'23:59',cuando:AHORA()+1200,lugar:'',...mas});
  const tres=[TAREA(3,'Mandar el acta',{para:'2026-01-01',dias:-3,plazo:'hace 3 días'}),TAREA(4,'Revisar',{para:iso(HOY),dias:0,plazo:'hoy'}),
              TAREA(5,'Sin fecha')];
  v.E.pinta({agenda:[cita(1)],tareas:TAREAS(tres)});
  assert.equal(v.ids.cAgenda.textContent,'3','la pestaña cuenta lo de hoy: la cita, lo vencido y lo que vence');
  // Lo que no tiene fecha no es de hoy: no cuenta.
  v.E.pinta({agenda:[],tareas:TAREAS([TAREA(5,'Sin fecha'),TAREA(6,'Otra')])});
  assert.equal(v.ids.cAgenda.hidden,true);
  // Y un servidor antiguo, sin tareas, no la rompe.
  v.E.pinta({agenda:[cita(1)]});
  assert.equal(v.ids.cAgenda.textContent,'1');
});

test('Si las tareas cambian con la agenda a la vista, el calendario se vuelve a pedir; si no cambian, no',async()=>{
  const v=abre(()=>MES());
  v.E.pinta({agenda:[],tareas:TAREAS([TAREA(1,'Una')])});       // lo primero que se sabe no pide nada
  v.E.pon('agenda');await v.espera();
  assert.equal(v.pedido.length,1);
  v.E.pinta({agenda:[],tareas:TAREAS([TAREA(1,'Una')])});await v.espera();
  assert.equal(v.pedido.length,1,'iguales: no se pide');
  v.E.pinta({agenda:[],tareas:TAREAS([TAREA(1,'Una'),TAREA(2,'Dos')])});await v.espera();
  assert.equal(v.pedido.length,2,'una nueva: el mes se vuelve a pedir');
  v.E.pon('ella');
  v.E.pinta({agenda:[],tareas:TAREAS([])});await v.espera();
  assert.equal(v.pedido.length,2,'fuera de la agenda no hace falta');
});

test('Al abrir la agenda, y cuando LIV la toca, se pide también lo que traen los paneles',async()=>{
  const v=abre(()=>MES());
  v.E.pon('agenda');await v.espera();
  assert.deepEqual(v.hecho,[['refresca']]);
  v.E.pon('agenda');await v.espera();                           // ya estaba a la vista
  assert.deepEqual(v.hecho,[['refresca']]);
  v.E.paso({tema:'agenda',ve:'apuntar tarea · Llamar a Luis'});await v.espera();
  assert.deepEqual(v.hecho,[['refresca'],['refresca']],'la tarea recién apuntada se ve al momento, no a los veinte segundos');
});

// ───── Los contactos ─────
const PERSONA=(n,nombre,mas={})=>({n,nombre,correo:'',empresa:'',telefono:'',nota:'',...mas});
const LUIS=PERSONA(2,'Luis Ortega',{correo:'luis@hidrotec.test',empresa:'Hidrotec',telefono:'600 111 222',nota:'instalador de la nave'});
const ANA=PERSONA(1,'Ana Ruiz',{telefono:'91 555 00 11'});
const ANGEL=PERSONA(3,'Ángel Díaz',{correo:'angel@estudio.test',empresa:'Estudio Díaz'});
const GENTE=(contactos=[ANA,ANGEL,LUIS],mas={})=>({contactos,total:contactos.length,sugeridos:[],ultimo:null,...mas});
const ficha=v=>Object.fromEntries(['pNombre','pCorreo','pTelefono','pEmpresa','pNota'].map(id=>[id,v.ids[id].value]));
const enviar=v=>v.ids.persona.onsubmit({preventDefault(){}});

test('El panel de contactos pide la lista al abrirse y la pinta por orden, con el primero en su ficha',async()=>{
  const v=abre(()=>GENTE());
  assert.match(v.ids.gente.textContent,/Mirando los contactos/);
  v.pestana('contactos').onclick();await v.espera();
  assert.equal(v.E.cual(),'contactos');
  assert.deepEqual(v.pedido,[{cual:'contactos'}]);
  assert.deepEqual(v.hecho,[],'no hace falta nada más: ni el tablero ni Claude');
  assert.equal(v.ids.genteCuenta.textContent,'3');
  const [ana,angel,luis]=v.ids.gente.children;
  assert.deepEqual([ana.className,angel.className,luis.className],['carta elegida','carta','carta']);
  assert.deepEqual(ana.children.map(k=>k.textContent),['AR','Ana Ruiz91 555 00 11']);
  assert.equal(angel.children[1].textContent,'Ángel DíazEstudio Díaz · angel@estudio.test');
  assert.equal(luis.children[1].textContent,'Luis OrtegaHidrotec · luis@hidrotec.test');
  // La ficha, con lo que se sabe de Ana: sin correo no hay a quién escribir.
  assert.deepEqual(ficha(v),{pNombre:'Ana Ruiz',pCorreo:'',pTelefono:'91 555 00 11',pEmpresa:'',pNota:''});
  assert.deepEqual([v.ids.personaSigla.textContent,v.ids.personaNombre.textContent,v.ids.personaGuarda.textContent],['AR','Ana Ruiz','Guardar']);
  assert.equal(v.ids.personaSuyos.hidden,true,'sin correos suyos a la vista, el hueco no se enseña');
  assert.deepEqual([v.ids.personaEscribe.hidden,v.ids.personaCorreos.hidden,v.ids.personaCita.hidden,v.ids.personaBorra.hidden],[true,true,false,false]);
  assert.equal(v.ids.personaDice.hidden,true);
  assert.match(v.ids.sugeridos.textContent,/saldrá aquí/);
});

test('Sin nadie apuntado el panel lo dice y la ficha está en blanco para el primero',async()=>{
  const v=abre(()=>GENTE([]));
  v.E.pon('contactos');await v.espera();
  assert.match(v.ids.gente.textContent,/Aún no hay nadie/);
  assert.equal(v.ids.genteCuenta.textContent,'');
  assert.deepEqual([v.ids.personaNombre.textContent,v.ids.personaSigla.textContent,v.ids.personaGuarda.textContent],['Nueva persona','+','Añadir']);
  assert.deepEqual([v.ids.personaEscribe.hidden,v.ids.personaCorreos.hidden,v.ids.personaCita.hidden,v.ids.personaBorra.hidden],[true,true,true,true]);
  assert.deepEqual(ficha(v),{pNombre:'',pCorreo:'',pTelefono:'',pEmpresa:'',pNota:''});
});

test('Buscar filtra lo que ya está en la ventana: sin tildes, por cualquier dato y sin pedir nada',async()=>{
  const v=abre(()=>GENTE());
  v.E.pon('contactos');await v.espera();
  const busca=texto=>{v.ids.genteBusca.value=texto;v.ids.genteBusca.oninput();return v.ids.gente.children.map(li=>li.children[1]?li.children[1].children[0].textContent:li.textContent)};
  assert.deepEqual(busca('hidro'),['Luis Ortega']);
  assert.equal(v.ids.genteCuenta.textContent,'1 de 3');
  assert.deepEqual(busca('ANGEL  estudio'),['Ángel Díaz']);
  assert.deepEqual(busca('555'),['Ana Ruiz']);
  assert.deepEqual(busca('instalador'),['Luis Ortega']);
  assert.deepEqual(busca('pepe'),['Nadie encaja con «pepe».']);
  assert.equal(v.ids.genteCuenta.textContent,'0 de 3');
  assert.equal(busca('').length,3);
  assert.equal(v.pedido.length,1);
  assert.equal(v.ids.pNombre.value,'Ana Ruiz','buscar no cambia a quién enseña la ficha');
});

test('Elegir a alguien llena su ficha, y lo que estás escribiendo no se pisa al refrescar',async()=>{
  const v=abre(()=>GENTE());
  v.E.pon('contactos');await v.espera();
  v.ids.gente.children[2].onclick();
  assert.equal(v.ids.gente.children[2].className,'carta elegida');
  assert.deepEqual(ficha(v),{pNombre:'Luis Ortega',pCorreo:'luis@hidrotec.test',pTelefono:'600 111 222',pEmpresa:'Hidrotec',pNota:'instalador de la nave'});
  assert.equal(v.ids.personaDe.textContent,'Hidrotec · instalador de la nave');
  assert.deepEqual([v.ids.personaEscribe.hidden,v.ids.personaCorreos.hidden],[false,false]);
  v.ids.pTelefono.value='600 999 999';                          // a medio escribir...
  v.E.paso({tema:'contactos',ve:'contactos'});await v.espera();  // ...y LIV mira los contactos
  assert.equal(v.pedido.length,2);
  assert.equal(v.ids.pTelefono.value,'600 999 999');
  v.ids.gente.children[0].onkeydown({key:'Enter'});              // con el teclado tambien se elige
  assert.equal(v.ids.pTelefono.value,'91 555 00 11');
});

test('Guardar manda lo que hay en la ficha, y lo que no vale se dice en ella',async()=>{
  let falla=null;
  const v=abre(()=>GENTE(),d=>falla||GENTE([{...ANA,...d.cambia},ANGEL,LUIS],{ultimo:1}));
  v.E.pon('contactos');await v.espera();
  v.ids.pCorreo.value='  ana@ruiz.test ';v.ids.pNota.value='la arquitecta';
  enviar(v);await v.espera();
  assert.deepEqual(v.hecho,[['contacto',{n:1,cambia:{nombre:'Ana Ruiz',correo:'ana@ruiz.test',telefono:'91 555 00 11',empresa:'',nota:'la arquitecta'}}]]);
  assert.equal(v.ids.gente.children[0].children[1].textContent,'Ana Ruizana@ruiz.test');
  assert.equal(v.ids.pCorreo.value,'ana@ruiz.test','la ficha queda con lo guardado, ya limpio');
  assert.equal(v.ids.personaEscribe.hidden,false);
  assert.equal(v.ids.personaDice.hidden,true);
  // El servidor dice que no: se ve junto a la ficha, y lo escrito sigue ahí para corregirlo.
  falla=new Error('«ana@» no es una dirección de correo. [CONTACTO_CORREO]');   // el puente le cuelga el código
  v.ids.pCorreo.value='ana@';
  enviar(v);await v.espera();
  assert.deepEqual([v.ids.personaDice.textContent,v.ids.personaDice.hidden],['«ana@» no es una dirección de correo.',false]);
  assert.equal(v.ids.pCorreo.value,'ana@');
  // Sin nombre no se pide nada.
  v.ids.pNombre.value='   ';
  enviar(v);await v.espera();
  assert.equal(v.hecho.length,2);
  assert.equal(v.ids.personaDice.textContent,'Hace falta su nombre.');
  assert.equal(v.ids.pNombre.enfocado,1);
});

test('«Nueva» deja la ficha en blanco, y al añadir a alguien queda elegido',async()=>{
  const MARTA=PERSONA(4,'Marta Gil',{correo:'marta@estudio.test'});
  const v=abre(()=>GENTE(),()=>GENTE([ANA,ANGEL,LUIS,MARTA],{ultimo:4}));
  v.E.pon('contactos');await v.espera();
  v.ids.personaNueva.onclick();
  assert.deepEqual(ficha(v),{pNombre:'',pCorreo:'',pTelefono:'',pEmpresa:'',pNota:''});
  assert.deepEqual([v.ids.personaNombre.textContent,v.ids.personaGuarda.textContent,v.ids.personaBorra.hidden],['Nueva persona','Añadir',true]);
  assert.equal(v.ids.pNombre.enfocado,1);
  assert.ok(v.ids.gente.children.every(li=>li.className==='carta'),'nadie elegido en la lista');
  // Un refresco no saca la ficha en blanco de donde está.
  v.E.paso({tema:'contactos'});await v.espera();
  assert.equal(v.ids.personaNombre.textContent,'Nueva persona');
  v.ids.pNombre.value='Marta Gil';v.ids.pCorreo.value='marta@estudio.test';
  enviar(v);await v.espera();
  assert.deepEqual(v.hecho.at(-1),['contacto',{pon:{nombre:'Marta Gil',correo:'marta@estudio.test',telefono:'',empresa:'',nota:''}}]);
  assert.equal(v.ids.gente.children[3].className,'carta elegida');
  assert.deepEqual([v.ids.personaNombre.textContent,v.ids.personaGuarda.textContent],['Marta Gil','Guardar']);
});

test('Borrar pide dos clics seguidos, y el primero se olvida solo',async()=>{
  const v=abre(()=>GENTE(),()=>GENTE([ANA,ANGEL]));
  v.E.pon('contactos');await v.espera();
  v.ids.personaBorra.onclick();
  assert.equal(v.ids.personaBorra.textContent,'¿Seguro? Pulsa otra vez');
  assert.deepEqual(v.hecho,[]);
  assert.equal(v.relojes.at(-1).ms,4000);
  v.pasaTiempo();
  assert.equal(v.ids.personaBorra.textContent,'Borrar','pasado el rato, vuelve a pedir los dos');
  v.ids.personaBorra.onclick();
  v.ids.gente.children[2].onclick();                             // ...y si eliges a otra persona, tampoco vale
  v.ids.personaBorra.onclick();
  assert.deepEqual(v.hecho,[]);
  v.ids.personaBorra.onclick();await v.espera();
  assert.deepEqual(v.hecho,[['contacto',{n:2,quita:true}]]);
  assert.deepEqual(v.ids.gente.children.map(li=>li.children[1].children[0].textContent),['Ana Ruiz','Ángel Díaz']);
  assert.equal(v.ids.personaNombre.textContent,'Ana Ruiz','borrado el elegido, la ficha pasa al primero');
});

test('Los botones de la ficha dicen la frase o la dejan empezada, con el nombre de esa persona',async()=>{
  const v=abre(()=>GENTE());
  v.E.pon('contactos');await v.espera();
  v.ids.gente.children[2].onclick();
  v.ids.personaCorreos.onclick();
  assert.deepEqual(v.hecho.at(-1),['di','Enséñame los últimos correos de Luis Ortega']);
  v.ids.personaCita.onclick();
  assert.deepEqual(v.hecho.at(-1),['escribe','Apunta una reunión con Luis Ortega el ']);
  assert.ok(v.hecho.every(([,frase])=>!frase.includes('@')),'la dirección no hace falta decirla: la pone LIV en este PC');
  // Escribirle abre la hoja del correo con su dirección puesta: no pasa por Claude.
  v.ids.personaEscribe.onclick();
  assert.deepEqual([v.E.cual(),v.ids.rPara.value,v.hecho.filter(h=>h[0]!=='antes').length],['correo','luis@hidrotec.test',2]);
});

const LLENO=(p,mas={})=>({...p,favorito:false,proyectos:[],citas:[],reuniones:[],quedo:[],apuntes:[],correos:[],...mas});
test('La ficha entera de una persona junta lo suyo por hojas; el segundo clic la abre, y «Contactos» vuelve a la lista',async()=>{
  const luis=LLENO(LUIS,{proyectos:[{n:4,nombre:'Nave <b>Hidrotec</b>',codigo:'P-1',estado:'en marcha',suyo:true},{n:5,nombre:'Torre',codigo:'',estado:'cerrado',suyo:false}],
    citas:[{n:9,titulo:'Llamada',cuando:'mañana',hora:'10:00'}],reuniones:[{id:3,titulo:'Obra',cuando:'20 dic',proyecto:'',dicho:'con acta',momento:50}],
    quedo:[{que:'Mandar las fichas',plazo:'mar 30',en:'Obra',reunion:3}],apuntes:[{k:2,texto:'Llamarle por la tarde',cuando:'hoy 09:00',momento:90}]});
  const v=abre(()=>GENTE([LLENO(ANA),luis])), hoja=x=>v.ids.geHojas.children.find(b=>b.dataset.hoja===x).onclick();
  v.E.pon('contactos');await v.espera();
  v.ids.gente.children[1].onclick();
  assert.deepEqual([v.ids.persona.hidden,v.ids.personaVista.hidden,v.ids.geHojas.hidden,v.ids.directorio.dataset.entera],[true,false,true,undefined]);
  assert.match(v.ids.geCorto.textContent,/luis@hidrotec\.test.*600 111 222.*Nave <b>Hidrotec<\/b>.*es de su empresa.*Llamada/);
  assert.ok(!v.ids.geCorto.etiquetas.includes('script'));
  v.ids.gente.children[1].onclick();
  assert.deepEqual([v.ids.directorio.dataset.entera,v.ids.geHojas.hidden,v.ids.geResumen.hidden,v.ids.geNotasHoja.hidden],['si',false,false,true]);
  assert.deepEqual(v.ids.geActividad.children.map(li=>li.textContent),['Llamarle por la tardeNota tuya · hoy 09:00','ObraReunión · 20 dic'],'lo más nuevo arriba');
  assert.match(v.ids.geDatos.textContent,/Próximo compromisoLlamadamañana · 10:00Mandar las fichaspara el mar 30 · lo dice el acta de «Obra»/);
  hoja('notas');
  assert.deepEqual([v.ids.geResumen.hidden,v.ids.geNotasHoja.hidden],[true,false]);
  assert.equal(v.pedido.length,1,'nada de esto pide nada');
  v.ids.personaVuelve.onclick();
  assert.equal(v.ids.directorio.dataset.entera,undefined);
  v.ids.geObras.children[0].children[0].onclick();await v.espera();
  assert.deepEqual([v.E.cual(),plano(v.pedido.at(-1))],['proyectos',{cual:'proyectos',n:4,visto:'clic'}]);
});

test('Favoritos arriba, una nota que falla no se pierde, y las empresas llevan a su gente',async()=>{
  let responde=GENTE([LLENO(ANA),LLENO(ANGEL),LLENO(LUIS,{favorito:true})]);
  const mandado=[],v=abre(()=>GENTE([LLENO(ANA),LLENO(ANGEL),LLENO(LUIS)]),c=>{mandado.push(plano(c));return responde});
  const nombres=()=>v.ids.gente.children.map(li=>li.children[1].children[0].textContent);
  v.E.pon('contactos');await v.espera();
  v.ids.gente.children[2].onclick();v.ids.geEstrella.onclick();await v.espera();
  assert.deepEqual([mandado,nombres()],[[{n:2,favorito:true}],['Luis Ortega','Ana Ruiz','Ángel Díaz']]);
  responde=new Error('La nota es muy larga. [CONTACTO_NOTA]');
  v.ids.geNotaTexto.value=' Algo ';
  await v.ids.geNotaNueva.onsubmit(sinMas);
  assert.deepEqual([mandado.at(-1),v.ids.geNotaTexto.value,v.ids.geDice.textContent],[{n:2,anota:'Algo'},' Algo ','La nota es muy larga.']);
  v.ids.geVer.children[1].onclick();
  assert.deepEqual([v.ids.gente.hidden,v.ids.empresas.children.map(li=>li.children[1].textContent)],[true,['Estudio Díaz1 persona','Hidrotec1 persona']]);
  v.ids.empresas.children[1].onclick();
  assert.deepEqual([v.ids.gente.hidden,v.ids.genteBusca.value,nombres()],[false,'Hidrotec',['Luis Ortega']]);
});

test('En el correo de unas observaciones ya apuntadas está el botón de preparar su respuesta; en un presupuesto hecho, no',async()=>{
  for(const [clase,como,esta] of [['observaciones','hecho',true],['observaciones','listo',false],['presupuesto','hecho',false]]){
    const v=abre(d=>({cuenta:CUENTA,lista:LISTA([CORREO(2,'Luis','Obs')]),abierto:d.abre?ABIERTO():null,pedido:d.abre?{id:'p1',clase,como}:null}));
    v.manos.pide=d=>v.hecho.push(['pide',plano(d)]);
    v.E.paso({pedido:true,tema:'correo',correo:{abre:2}});await v.espera();
    const hacer=v.ids.abierto.children.find(k=>k.className==='hacer');
    const b=hacer.children.find(x=>x.textContent==='Preparar la respuesta');
    assert.equal(!!b,esta,clase+' '+como);
    if(b){b.onclick();assert.deepEqual(v.hecho.at(-1),['pide',{que:'ver',id:'p1'}])}
  }
});
test('La ficha enseña lo último que te ha escrito esa persona, y un clic lo abre en el panel del correo',async()=>{
  const MALO='<img src=x onerror="alert(1)">';
  const suyos=[{n:7,carpeta:'Bandeja de entrada',asunto:'Mediciones de la planta 2',cuando:'hoy 10:00',momento:0,leido:false},
               {n:3,carpeta:'Bandeja de entrada',asunto:MALO,cuando:'ayer',momento:0,leido:true}];
  const v=abre(d=>d.cual==='contactos'?GENTE([ANA,{...LUIS,correos:suyos}]):({cuenta:CUENTA,lista:LISTA([CORREO(7,'Luis Ortega','Mediciones de la planta 2')]),
                                                                            abierto:d.abre?ABIERTO({n:7}):null}));
  v.E.pon('contactos');await v.espera();
  assert.equal(v.ids.personaSuyos.hidden,true);
  v.ids.gente.children[1].onclick();
  assert.equal(v.ids.personaSuyos.hidden,false);
  const [nuevo,viejo]=v.ids.personaUltimos.children;
  assert.deepEqual([nuevo.className,nuevo.children.map(k=>k.textContent)],['nueva',['Mediciones de la planta 2','sin leer · hoy 10:00']]);
  assert.deepEqual([viejo.className,viejo.children.map(k=>k.textContent)],['',[MALO,'ayer']]);
  assert.deepEqual([...new Set(v.ids.personaUltimos.etiquetas)].sort(),['b','em','li'],'el asunto entra como texto');
  // Escribir en la ficha y que lleguen correos nuevos no pisa lo escrito: la ficha se rellena solo si cambian sus datos.
  v.ids.pNota.value='a medias';
  v.E.paso({tema:'contactos'});await v.espera();
  assert.equal(v.ids.pNota.value,'a medias');
  nuevo.onclick();await v.espera();
  assert.equal(v.E.cual(),'correo');
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',abre:7,carpeta:'Bandeja de entrada',ya:true},'se abre ese correo, no solo el buzón');
  assert.match(v.ids.abierto.textContent,/Reunión de obra/);
});

test('Quien te ha escrito se propone con su dirección a la vista y se guarda con un clic; su nombre entra como texto',async()=>{
  const MALO='<img src=x onerror="alert(1)">';
  const propone=[{nombre:'Marta Gil',correo:'marta@estudio.test'},{nombre:MALO,correo:'malo@malo.test'}];
  const v=abre(()=>GENTE([ANA],{sugeridos:propone}),()=>GENTE([ANA,PERSONA(4,'Marta Gil',{correo:'marta@estudio.test'})],{sugeridos:propone.slice(1),ultimo:4}));
  v.E.pon('contactos');await v.espera();
  const [marta,malo]=v.ids.sugeridos.children;
  assert.equal(marta.className,'carta propuesta');
  assert.deepEqual(marta.children.map(k=>k.textContent),['MG','Marta Gilmarta@estudio.test','Añadir']);
  assert.match(marta.children[2].title,/Marta Gil \(marta@estudio\.test\)/);
  assert.ok(malo.textContent.includes(MALO));
  assert.deepEqual([...new Set(v.ids.sugeridos.etiquetas)].sort(),['b','button','div','li','span'],'solo las piezas de la ventana');
  marta.children[2].onclick();await v.espera();
  assert.deepEqual(v.hecho,[['contacto',{pon:{nombre:'Marta Gil',correo:'marta@estudio.test'}}]]);
  assert.equal(v.ids.sugeridos.children.length,1);
  assert.equal(v.ids.personaNombre.textContent,'Marta Gil','recién guardada, su ficha queda abierta para completarla');
});

test('Un paso de LIV con los contactos abre su panel, y enseña elegido al que acaba de mirar',async()=>{
  let ultimo=2;
  const v=abre(()=>GENTE(undefined,{ultimo}));
  v.E.paso({tema:'contactos',ve:'contactos · Luis'});await v.espera();
  assert.equal(v.E.cual(),'contactos');
  assert.equal(v.ids.personaNombre.textContent,'Luis Ortega');
  // Si luego eliges tú a otra persona, un refresco con el mismo «último» no te la quita.
  v.ids.gente.children[0].onclick();
  v.E.paso({tema:'contactos',ve:'contactos'});await v.espera();
  assert.equal(v.ids.personaNombre.textContent,'Ana Ruiz');
  ultimo=3;
  v.E.paso({tema:'contactos',ve:'apuntar contacto · Ángel Díaz'});await v.espera();
  assert.equal(v.ids.personaNombre.textContent,'Ángel Díaz');
  assert.equal(v.pedido.length,3);
});

test('Una lista de contactos que no llega, o que llega rara, deja el panel como estaba',async()=>{
  let dice=GENTE();
  const v=abre(()=>dice);
  v.E.pon('contactos');await v.espera();
  for(const raro of [new Error('sin servidor'),null,{contactos:'muchos'},{}]){
    dice=raro;
    v.E.paso({tema:'contactos'});await v.espera();
    assert.equal(v.ids.gente.children.length,3);
    assert.equal(v.ids.personaNombre.textContent,'Ana Ruiz');
  }
});

// ───── Conversaciones, por responder, reenviar y «Antes de enviar» ─────
const HILO=(n,quien,mas={})=>CORREO(n,quien,'Planos <b>',{momento:1000*n,id:'i'+n,a:'',hilo:'h1',espera:true,contestado:false,...mas});
const ENTRA=(correos,mas={})=>LISTA(correos,{sitio:'entrada',...mas});
const LLANA=/<b>/;

test('Una conversación es una sola fila, con cuántos son y quiénes; sus mensajes se abren desde el correo',async()=>{
  const v=abre(d=>({cuenta:CUENTA,lista:ENTRA([HILO(5,'Luis Ortega',{leido:false}),HILO(4,'María López'),CORREO(3,'Otro','Suelto'),HILO(2,'Luis Ortega')]),
                    abierto:d.abre?ABIERTO({n:5,asunto:'Planos <b>'}):null}));
  v.E.pon('correo');await v.espera();
  assert.deepEqual(v.ids.correos.children.map(l=>l.children[1].children[0].textContent),['Luis Ortega, María López · 3','Otro']);
  v.ids.correos.children[0].onclick();await v.espera();
  assert.equal(v.pedido.at(-1).abre,5,'se abre el último');
  const caja=()=>v.ids.abierto.children.find(k=>k.className==='co-hilo');
  assert.equal(caja().textContent,'Ver los otros 2 mensajes de la conversación');
  caja().children[0].onclick();
  assert.deepEqual(caja().children.slice(1).map(b=>b.children[0].textContent),['María López','Luis Ortega']);
  caja().children[2].onclick();await v.espera();
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',abre:2,carpeta:'Bandeja de entrada',ya:true});
  assert.ok(!v.ids.correos.etiquetas.includes('b ')&&LLANA.test(v.ids.correos.textContent));
});

test('«Por responder» quita lo ya contestado, lo diga su marca o tus enviados; «Sin leer», lo leído',async()=>{
  const enviados=LISTA([CORREO(9,'Luis','Re: Uno',{a:'i1',hilo:'z',momento:99})],{sitio:'enviados',suyos:true,carpeta:'Enviados'});
  const correos=[HILO(1,'Uno',{hilo:'a'}),HILO(2,'Dos',{hilo:'b',contestado:true}),HILO(3,'Tres',{hilo:'c',leido:false}),HILO(4,'Cuatro',{hilo:'d',espera:false})];
  const v=abre(d=>({cuenta:CUENTA,lista:d.sitio==='enviados'?enviados:ENTRA(correos),abierto:null}));
  v.E.pon('correo');await v.espera();
  const quienes=()=>v.ids.correos.children.map(l=>(l.children[1]||l).children[0]?.textContent||l.textContent), pon=i=>v.ids.correoFiltros.children[i].onclick();
  pon(2);assert.deepEqual(quienes(),['Uno','Tres']);
  v.ids.correoSitios.children[1].onclick();await v.espera();
  assert.equal(v.ids.correoFiltros.hidden,true,'en Enviados no hay nada que filtrar');
  v.ids.correoSitios.children[0].onclick();await v.espera();
  assert.deepEqual(quienes(),['Tres'],'a Uno se le contestó');
  pon(1);assert.deepEqual(quienes(),['Tres']);
  pon(0);assert.equal(quienes().length,4);
});

test('Reenviar abre la hoja con el correo debajo y sus adjuntos puestos; descartarlo los quita',async()=>{
  const v=abre(()=>({cuenta:CUENTA,lista:ENTRA([CORREO(2,'Juan','Re: Obra')]),abierto:ABIERTO({asunto:'Re: Obra',adjuntos:[{i:1,nombre:'p.pdf',peso:'1 MB',guarda:true}]})}),
               undefined,{fuera:['x.exe']});
  v.E.pon('correo');await v.espera();
  const da=t=>v.ids.abierto.children.at(-1).children.find(b=>b.textContent===t).onclick();
  await da('Reenviar');
  assert.deepEqual([v.ids.rTitulo.textContent,v.ids.rAsunto.value,v.ids.antes.hidden,v.ids.correoCuerpo.dataset.hoja],['Reenviar','Fwd: Obra',false,'si']);
  assert.match(v.ids.rDice.textContent,/Sin adjuntar: x\.exe/);
  v.ids.rPara.value='maria@acme.test';
  await v.ids.redacta.onsubmit({preventDefault(){}});
  const van=v.hecho.find(h=>h[0]==='envia')[1];
  assert.deepEqual([van.reenvia,van.carpeta,van.asunto,'responde_a' in van],[2,'Bandeja de entrada','Fwd: Obra',false]);
  assert.equal(v.ids.antes.hidden,true);
  await da('Reenviar');
  v.ids.rDescarta.onclick();v.ids.rDescarta.onclick();await v.espera();
  assert.deepEqual(v.hecho.filter(h=>h[0]==='quitaAdjunto'),[['quitaAdjunto','p.pdf']]);
});

test('Del correo a la tarea, ya escrita, y al proyecto, con sus adjuntos',async()=>{
  const v=abre(()=>({cuenta:CUENTA,lista:ENTRA([CORREO(2,'Juan Pérez','Re: Obra')]),proyecto:{id:7,nombre:'Nave Hidrotec',carpeta:true},proyectos:[{id:7,nombre:'Nave Hidrotec'}],
                    abierto:ABIERTO({asunto:'Re: RE: Obra',adjuntos:[{i:1,nombre:'p.pdf',peso:'1 MB',guarda:true},{i:2,nombre:'q.exe',peso:'1 MB',guarda:false}]})}));
  v.E.pon('correo');await v.espera();
  v.ids.abierto.children.at(-1).children.find(b=>b.textContent==='Crear tarea').onclick();
  assert.deepEqual(v.hecho.at(-1),['nueva',{texto:'Obra (Juan Pérez)',proyecto:'Nave Hidrotec'}]);
  await v.ids.abierto.children.find(k=>k.className==='adjuntos').children.find(b=>b.textContent==='Guardar en «Nave Hidrotec»').onclick();
  assert.deepEqual(v.hecho.filter(h=>h[0]==='adjunto'),[['adjunto',{n:2,carpeta:'Bandeja de entrada',adjunto:1,proyecto:7}]],'el que puede ejecutar cosas, no');
});

test('«Antes de enviar» avisa y cambia un archivo por su revisión nueva; los nombres entran como texto',async()=>{
  const malo='<img src=x>';
  let puesto=false;
  const v=abre(()=>({cuenta:CUENTA,lista:ENTRA([]),abierto:null}),undefined,{antes:d=>{
    if(d.pon){puesto=true;return {}}
    if(d.halla!==undefined)return {archivos:[{nombre:malo,donde:'Planos',rel:'Planos/a',fecha:'01/12/2026',peso:'1 KB'}],mas:0};
    return {proyecto:3,carpeta:'Hospital',proyectos:[{id:3,nombre:malo}],adjuntos:1,con_revision:1,
            avisos:puesto?[]:[{que:'Hay una más nueva',dice:malo,rel:'Planos/C_R03.pdf',nombre:'C_R03.pdf',en_vez_de:'C_R02.pdf'}]}}});
  v.E.pon('correo');await v.espera();
  v.ids.correoEscribe.onclick();await v.espera();await v.espera();await v.espera();
  assert.ok(!v.ids.aAvisos.etiquetas.includes('img')&&!v.ids.aHallados.etiquetas.includes('img')&&v.ids.aHallados.textContent.includes(malo));
  await v.ids.aAvisos.children[0].children[2].onclick();await v.espera();await v.espera();
  assert.deepEqual(v.hecho.filter(h=>['quitaAdjunto','lleva'].includes(h[0])||h[1]?.pon),[['antes',{proyecto:3,pon:'Planos/C_R03.pdf'}],['quitaAdjunto','C_R02.pdf'],['lleva']]);
  assert.match(v.ids.aAvisos.textContent,/cuadran/);
});

test('En el correo abierto, a quien escribe se le guarda con un clic; y si ya es un contacto, se va a su ficha',async()=>{
  let remitente={nombre:'Juan Pérez',correo:'juan@acme.test',n:null};
  const JUAN=PERSONA(5,'Juan Pérez',{correo:'juan@acme.test'});
  const v=abre(d=>d.cual==='contactos'?GENTE([ANA,JUAN,LUIS]):({cuenta:CUENTA,lista:LISTA([CORREO(2,'Juan Pérez','Reunión de obra')]),abierto:ABIERTO(),remitente}),
               ()=>{remitente={...remitente,n:5};return GENTE([ANA,JUAN,LUIS],{ultimo:5})});
  v.E.pon('correo');await v.espera();
  let hacer=v.ids.abierto.children.at(-1);
  assert.deepEqual(hacer.children.map(b=>b.textContent),['Responder','Responder con LIV','Reenviar','Crear tarea','Léemelo','Resúmelo','Borrar','Guardar contacto']);
  assert.equal(hacer.children[7].title,'Guardar a Juan Pérez (juan@acme.test) en tus contactos');
  hacer.children[7].onclick();await v.espera();await v.espera();
  assert.deepEqual(v.hecho,[['contacto',{pon:{nombre:'Juan Pérez',correo:'juan@acme.test'}}]]);
  assert.deepEqual(v.pedido.at(-1),{cual:'correo'},'el buzón se vuelve a pintar: ya es un contacto');
  hacer=v.ids.abierto.children.at(-1);
  assert.deepEqual(hacer.children.map(b=>b.textContent),['Responder','Responder con LIV','Reenviar','Crear tarea','Léemelo','Resúmelo','Borrar','Ver su ficha']);
  hacer.children[7].onclick();await v.espera();
  assert.equal(v.E.cual(),'contactos');
  assert.equal(v.ids.personaNombre.textContent,'Juan Pérez');
});

test('Si guardar a quien escribe falla, se dice en el panel del correo',async()=>{
  const v=abre(()=>({cuenta:CUENTA,lista:LISTA([CORREO(2,'Juan Pérez','Reunión de obra')]),abierto:ABIERTO(),
                     remitente:{nombre:'Juan Pérez',correo:'juan@acme.test',n:null}}),()=>new Error('Ya hay un contacto que se llama así. [CONTACTO_YA]'));
  v.E.pon('correo');await v.espera();
  v.ids.abierto.children.at(-1).children.find(b=>b.textContent==='Guardar contacto').onclick();await v.espera();
  assert.deepEqual([v.ids.correoDice.textContent,v.ids.correoDice.hidden],['Ya hay un contacto que se llama así.',false]);
});


test('Una lista de contactos pedida antes de guardar no pisa lo guardado, llegue cuando llegue',async()=>{
  // La lista se pide; antes de que conteste, se guarda a alguien. La lista vieja llega después: no cuenta.
  const sueltas=[];
  const JUAN=PERSONA(5,'Juan Pérez',{correo:'juan@acme.test'});
  let primera=true;
  const v=abre(()=>{if(primera){primera=false;return GENTE([ANA,LUIS])}return new Promise(r=>sueltas.push(r))},
               ()=>GENTE([ANA,JUAN,LUIS],{ultimo:5}));
  v.E.pon('contactos');await v.espera();
  v.E.paso({tema:'contactos'});                                  // se pide otra vez, y tarda
  v.ids.personaNueva.onclick();
  v.ids.pNombre.value='Juan Pérez';v.ids.pCorreo.value='juan@acme.test';
  enviar(v);await v.espera();
  assert.equal(v.ids.personaNombre.textContent,'Juan Pérez');
  sueltas.shift()(GENTE([ANA,LUIS]));await v.espera();           // la respuesta vieja, por fin
  assert.equal(v.ids.gente.children.length,3,'Juan sigue en la lista');
  assert.equal(v.ids.personaNombre.textContent,'Juan Pérez');
  // Y al revés: si la lista se pide con un guardado a medias, al acabar se vuelve a pedir como ha quedado todo.
  const guardados=[];
  const w=abre(()=>GENTE([ANA,JUAN,LUIS]),()=>new Promise(r=>guardados.push(r)));
  w.E.pon('contactos');await w.espera();
  w.ids.pNota.value='la arquitecta';
  enviar(w);await w.espera();
  w.E.paso({tema:'contactos'});await w.espera();
  assert.equal(w.pedido.length,2);
  guardados.shift()(GENTE([ANA,LUIS]));await w.espera();await w.espera();
  assert.equal(w.pedido.length,3,'se cruzaron: se pide otra vez, ya con todo hecho');
});

// ───── Los proyectos ─────
// Cada obra con lo suyo. Lo que se vigila: que un clic diga su proyecto por número y no pase por
// Claude, que lo escrito no se pise ni se pierda, que borrar pida dos clics, que lo que escribió
// otro (una nota, el nombre de una carpeta) entre como texto, y que la ventana enseñe el que LIV toca.
const FILA=(n,nombre,mas={})=>({n,nombre,codigo:'',cliente:'',nota:'',estado:'activo',estado_dice:'en marcha',entrega:'',dias:null,plazo:'',
                                pendientes:0,vencidas:0,atencion:false,donde:'desarrollo',fase:'',avance:null,ciudad:'',responsable:'',...mas});
const HOSPITAL=FILA(1,'Hospital de Talca',{codigo:'P-2026-014',cliente:'Constructora Andes',nota:'Climatización de quirófanos',
                                           entrega:'2027-03-15',dias:81,plazo:'15 mar 2027',pendientes:2,vencidas:1,atencion:true});
const NAVE=FILA(2,'Nave Hidrotec',{cliente:'Hidrotec',entrega:'2026-12-29',dias:5,plazo:'mar 29',atencion:true});
const VIEJO=FILA(3,'Clínica Sur',{estado:'cerrado',estado_dice:'cerrado',donde:'terminado',entrega:'2026-06-01',dias:-206,plazo:'1 jun'});
const TORRE=FILA(4,'Torre Norte');
const FICHA=(fila,mas={})=>({...fila,entrega_larga:fila.entrega?'lunes 15 de marzo de 2027':'',tareas:[],hechas:[],citas:[],gente:[],bitacora:[],notas:0,
                             carpeta:'',carpeta_vale:false,carpeta_dice:'',archivos:[],archivos_todos:true,...mas});
const AGENDA_P=[{n:1,nombre:'Ana Ruiz',empresa:''},{n:2,nombre:'Luis Ortega',empresa:'Hidrotec'}];
const OBRAS=(proyectos=[NAVE,HOSPITAL],ficha=FICHA(HOSPITAL),mas={})=>({proyectos,total:proyectos.length,vez:0,ficha,contactos:AGENDA_P,...mas});
const TAREA_P=(n,texto,mas={})=>({n,texto,para:'',dias:null,plazo:'',proyecto:'Hospital de Talca',hecha:false,dicho:'n.º '+n+': '+texto,...mas});
const LUIS_P={n:2,nombre:'Luis Ortega',empresa:'Hidrotec',nota:'instalador',correo:'luis@hidrotec.test',telefono:'600 111 222'};
const OBRA='C:\\Users\\ana\\Documents\\Obras\\Hospital';
const forma=v=>Object.fromEntries(['oNombre','oCliente','oCodigo','oEntrega','oEstado','oNota'].map(id=>[id,v.ids[id].value]));
const guardar=v=>v.ids.obraForma.onsubmit({preventDefault(){}});
const sinMas={preventDefault(){},stopPropagation(){}};
const filas=lista=>lista.children.map(li=>li.children.map(k=>k.textContent));
// De cada proyecto de la lista: [su nombre y los renglones de debajo], la fase, el avance y para cuándo es.
const listaObras=v=>v.ids.obras.children.map(li=>[li.children[0].children.map(k=>k.textContent),...li.children.slice(1).map(k=>k.textContent)]);
const hojas=v=>Object.fromEntries(['caResumen','caTareas','caArchivos','caReuniones','caFinanzas','caActividad'].map(id=>[id,!v.ids[id].hidden]));

const DOC=(nombre,marca='',dice='',manda=null)=>({nombre,marca,dice,manda});
const ENTREGA=(uid,docs,mas={})=>({uid,dia:'hoy',quien:'Luis Ortega',todos:'Luis Ortega',como:'por correo',asunto:'Planos',mano:false,duda:false,docs,...mas});
const conEntregas=(lista,mas={})=>FICHA(HOSPITAL,{carpeta:OBRA,carpeta_vale:true,entregado:{lista,mas:0,atras:lista.length,danado:false,...mas}});
const entregas=async(lista,mas)=>{const v=abre(p=>p.cual==='proyectos'?OBRAS([HOSPITAL],conEntregas(lista,mas)):null);v.E.pon('proyectos');await v.espera();return v};
const enUna=li=>{const hay=[];const mira=e=>{for(const k of e.children||[]){hay.push(k);mira(k)}};mira(li);return hay};

test('La hoja Archivos dice a quién se entregó cada documento y quién se ha quedado atrás, siempre como texto',async()=>{
  const v=await entregas([ENTREGA('a',[DOC('C-101_R02.pdf','vieja','En su carpeta ya está la revisión 3.',{rel:'Planos/C-101_R03.pdf',nombre:'C-101_R03.pdf',para:'luis@hidrotec.test'})]),
    ENTREGA('b',[DOC('<b>raro</b>.pdf')],{mano:true,como:'por WhatsApp',dia:'ayer'}),ENTREGA('c',[DOC('Memoria.pdf')],{duda:true})],{atras:1,mas:4});
  const [a,b,c,mas]=v.ids.caEntregado.children;
  assert.equal(v.ids.caEntregadoCuenta.textContent,'una por poner al día');
  assert.match(a.textContent,/Luis Ortega.*hoy, por correo.*C-101_R02\.pdf.*revisión 3.*Escribir el correo con la nueva/);
  assert.match(b.textContent,/ayer, por WhatsApp \(lo dijiste tú\).*<b>raro<\/b>\.pdf.*Quitar/);
  assert.match(c.textContent,/No se sabe si este correo salió/);
  assert.doesNotMatch(a.textContent+c.textContent,/Quitar/,'lo que salió por correo no se quita');
  assert.match(mas.textContent,/y 4 más/);
});

test('Quitar una entrega apuntada a mano pide dos clics',async()=>{
  const v=await entregas([ENTREGA('b',[DOC('x.pdf')],{mano:true})]);
  const quita=enUna(v.ids.caEntregado.children[0]).find(k=>k.textContent==='Quitar');
  quita.onclick();
  assert.equal(quita.textContent,'¿Quitarla?');
  assert.deepEqual(v.hecho.filter(h=>h[0]==='proyecto'),[]);
  quita.onclick();await v.espera();
  assert.deepEqual(v.hecho.filter(h=>h[0]==='proyecto').map(h=>h[1]),[{n:HOSPITAL.n,entrega:{quita:'b'}}]);
});

test('A quien no le llegó una entrega se dice en ella',async()=>{
  const una={uid:'a',dia:'hoy',quien:'Luis',todos:'Luis',como:'por correo',asunto:'x',mano:false,duda:false,docs:[]};
  const v=await entregas([{...una,ojo:'No le llegó a <b>ana</b>@x.test: el servidor no admitió su dirección.'},una]);
  assert.deepEqual(v.ids.caEntregado.children.map(li=>/No le llegó a <b>ana/.test(li.textContent)),[true,false]);
});
test('Una entrega hecha por otro lado se apunta desde la ficha, y al cambiar de proyecto el formulario se cierra',async()=>{
  const v=await entregas([]);
  assert.match(v.ids.caEntregado.textContent,/se apunta solo/);
  v.ids.entregaNueva.onclick();
  assert.deepEqual([v.ids.entregaForma.hidden,v.ids.egGente.children.length>0,v.ids.egDia.value.length],[false,true,10]);
  Object.assign(v.ids.egDoc,{value:'Planos/C-101_R02.pdf'});v.ids.egQuien.value='Luis Ortega';v.ids.egComo.value='whatsapp';v.ids.egDia.value='2026-12-28';
  await v.ids.entregaForma.onsubmit({preventDefault(){}});
  assert.deepEqual(v.hecho.filter(h=>h[0]==='proyecto').map(h=>h[1]),[{n:HOSPITAL.n,entrega:{documento:'Planos/C-101_R02.pdf',quien:'Luis Ortega',como:'whatsapp',dia:'2026-12-28',mismo:false}}]);
  assert.equal(v.ids.entregaForma.hidden,true);
  v.ids.entregaNueva.onclick();
  v.ids.egDoc.value='x';v.ids.egMismo.checked=true;
  await v.ids.entregaForma.onsubmit({preventDefault(){}});
  assert.equal(v.hecho.filter(h=>h[0]==='proyecto').at(-1)[1].entrega.mismo,true);
  v.ids.entregaNueva.onclick();
  assert.equal(v.ids.egMismo.checked,false,'cada vez se vuelve a decir');
});

test('El panel de proyectos pide la lista al abrirse y la pinta con lo que le falta a cada uno y la ficha del elegido',async()=>{
  const ficha=FICHA(HOSPITAL,{
    tareas:[TAREA_P(7,'Pedir presupuesto de la enfriadora',{para:'2026-12-20',dias:-4,plazo:'hace 4 días'}),TAREA_P(8,'Revisar mediciones',{para:'2026-12-29',dias:5,plazo:'mar 29'})],
    hechas:[TAREA_P(5,'Visitar la obra',{hecha:true})],
    bitacora:[{k:2,cuando:'hoy 09:05',texto:'Visita hecha.'},{k:1,cuando:'21 dic',texto:'El cliente aprobó el cambio.'}],notas:2,
    citas:[{n:3,titulo:'Reunión de obra',dia:'2026-12-28',hora:'10:00',lugar:'Sala 2',cuando:'lun 28',dicho:'n.º 3: lunes 28 de diciembre, de 10:00 a 11:00'}],
    gente:[LUIS_P]});
  const v=abre(()=>OBRAS([NAVE,HOSPITAL],ficha));
  assert.match(v.ids.obras.textContent,/Mirando los proyectos/);
  v.pestana('proyectos').onclick();await v.espera();
  assert.equal(v.E.cual(),'proyectos');
  assert.deepEqual(v.pedido,[{cual:'proyectos'}]);
  assert.deepEqual(v.hecho,[],'no hace falta nada más: ni el tablero ni Claude');
  // La lista: el que pide atención lleva su marca; el elegido es el de la ficha que llegó.
  assert.deepEqual(v.ids.caDonde.children.map(b=>[b.textContent,b.attrs['aria-pressed']]),[['2','true'],['','false'],['','false']]);
  assert.deepEqual(v.ids.obras.children.map(li=>li.className),['ca-fila urge','ca-fila elegida urge']);
  assert.deepEqual(listaObras(v),[[['Nave Hidrotec','Hidrotec'],'','','mar 29'],
                                  [['Hospital de Talca','P-2026-014 · Constructora Andes','2 pendientes · 1 vencida'],'','','15 mar 2027']]);
  // Al lado, el elegido en corto; su ficha entera se abre aparte.
  assert.deepEqual([v.ids.cartera.hidden,v.ids.obraEntera.hidden,v.ids.caPrevia.hidden],[false,true,false]);
  assert.match(v.ids.caPrevia.textContent,/Hospital de Talca.*lunes 15 de marzo de 2027 · en 81 días.*Pendiente · 2.*Pedir presupuesto/s);
  v.ids.obras.children[1].onclick();
  assert.deepEqual([v.ids.cartera.hidden,v.ids.obraEntera.hidden,v.pedido.length],[true,false,1],'el segundo clic abre su ficha, sin pedir nada');
  assert.deepEqual(Object.entries(hojas(v)).filter(x=>x[1]).map(x=>x[0]),['caResumen']);
  // La ficha, a la vista; el formulario, guardado.
  assert.deepEqual([v.ids.obraVista.hidden,v.ids.obraForma.hidden],[false,true]);
  assert.deepEqual([v.ids.obraNombre.textContent,v.ids.obraDe.textContent,v.ids.obraQue.textContent,v.ids.obraQue.hidden],
                   ['Hospital de Talca','Constructora Andes · P-2026-014','Climatización de quirófanos',false]);
  assert.deepEqual([v.ids.obraEstado.textContent,v.ids.obraEstado.dataset.estado],['En marcha','activo']);
  assert.equal(v.ids.obraEntrega.textContent,'Entrega el lunes 15 de marzo de 2027 · en 81 días');
  assert.equal(v.ids.obraDice.hidden,true);
  // Lo pendiente, lo vencido primero y dicho; debajo, tachado, lo hecho.
  assert.equal(v.ids.obraTareasCuenta.textContent,'2 · 1 vencida');
  assert.deepEqual(v.ids.obraTareas.children.map(li=>li.className),['tarea vencida','tarea','tarea hecha']);
  assert.deepEqual(filas(v.ids.obraTareas),[['','Pedir presupuesto de la enfriadora','×','vencida hace 4 días'],
                                            ['','Revisar mediciones','×','mar 29'],['','Visitar la obra','×']]);
  // La bitácora, lo último arriba.
  assert.equal(v.ids.obraNotasCuenta.textContent,'2');
  assert.deepEqual(v.ids.obraNotas.children.map(li=>li.className),['apunte','apunte']);
  assert.deepEqual(filas(v.ids.obraNotas),[['hoy 09:05','Visita hecha.','×'],['21 dic','El cliente aprobó el cambio.','×']]);
  // Al lado: sus citas, su gente (y a quién se puede añadir) y su carpeta.
  assert.deepEqual([v.ids.obraCitasCuenta.textContent,filas(v.ids.obraCitas)],['1',[['lun 28 · 10:00','Reunión de obra · Sala 2']]]);
  assert.deepEqual([v.ids.obraGenteCuenta.textContent,filas(v.ids.obraGente)],['1',[['LO','Luis OrtegaHidrotec · instalador','×']]]);
  assert.deepEqual(v.ids.obraGenteMas.children.map(o=>[o.value,o.textContent]),[['','Añadir a alguien de tus contactos…'],['1','Ana Ruiz']]);
  assert.deepEqual([v.ids.obraGenteMas.hidden,v.ids.obraGenteMas.disabled],[false,false]);
  assert.match(v.ids.obraCarpetaDice.textContent,/Sin carpeta todavía/);
  assert.deepEqual([v.ids.obraCarpetaElige.textContent,v.ids.obraCarpetaAbre.hidden,v.ids.obraCarpetaQuita.hidden,v.ids.obraArchivos.hidden,v.ids.obraElige.hidden],
                   ['Elegir carpeta',true,true,true,true]);
});

// ───── Varias empresas ─────
const EMP=[{id:'a',nombre:'Hidrotec',color:1},{id:'b',nombre:'<b>Acme</b>',color:2}];
const conEmpresas=(ficha,mas)=>({...OBRAS([{...NAVE,empresa:'b'},{...HOSPITAL,empresa:''}],ficha),empresas:EMP,empresa_monday:'',con_monday:true,...mas});
test('Con varias empresas, los proyectos van separados por la suya, y el que no la tiene se la pone con un clic',async()=>{
  const v=abre(()=>conEmpresas(FICHA(HOSPITAL,{empresa:'',empresa_como:''})));
  v.pestana('proyectos').onclick();await v.espera();
  assert.deepEqual(v.ids.caEmpresas.children.map(b=>b.textContent),['Todas2','Hidrotec0','<b>Acme</b>1','Sin empresa1','Empresas…']);
  assert.deepEqual(v.ids.obras.children.map(li=>li.className.split(' ')[0]),['em-grupo','ca-fila','em-grupo','ca-fila']);
  assert.deepEqual([v.ids.obras.children[0].textContent,v.ids.obras.children[2].textContent],['<b>Acme</b>1','Sin empresa: di de cuál es1']);
  assert.ok(!v.ids.obras.etiquetas.includes('script')&&v.ids.obras.children[0].children.length===3,'el nombre va como texto');
  let quieto=0;
  v.ids.obras.children[3].children.at(-1).children[0].onclick({stopPropagation(){quieto++}});await v.espera();
  assert.equal(quieto,1,'no abre además el proyecto');
  assert.deepEqual(v.hecho.filter(h=>h[0]==='proyecto').at(-1)[1],{empresa:'a',de:HOSPITAL.n,n:HOSPITAL.n});
  // Solo una; y buscando sigue valiendo.
  v.ids.caEmpresas.children[2].onclick();
  assert.deepEqual(v.ids.obras.children.filter(li=>/ca-fila/.test(li.className)).length,1);
  assert.equal(v.ids.caEmpresas.children[2].attrs['aria-pressed'],'true');
  v.ids.obrasBusca.value='hospital';v.ids.obrasBusca.oninput();
  assert.match(v.ids.obras.textContent,/Ninguno encaja/);
  v.ids.obrasBusca.value='';v.ids.obrasBusca.oninput();
  v.ids.caEmpresas.children[1].onclick();
  assert.equal(v.ids.obras.textContent,'Ninguno en esta lista.');
  // Uno nuevo nace en la que se está mirando.
  v.ids.obraNueva.onclick();
  assert.deepEqual([v.ids.oEmpresaFila.hidden,v.ids.oEmpresa.value,v.ids.oEmpresa.children.map(o=>o.value)],[false,'a',['','a','b']]);
});
test('La empresa que se sabe por otra cosa se dice por qué, y editar el proyecto no la convierte en algo dicho',async()=>{
  const v=abre(()=>conEmpresas(FICHA(HOSPITAL,{empresa:'b',suya:'b',empresa_como:'Por la carpeta en la que está.'})));
  v.pestana('proyectos').onclick();await v.espera();
  assert.match(v.ids.caPrevia.textContent,/Empresa.*Por la carpeta en la que está\./s);
  v.ids.obras.children[3].onclick();
  assert.match(v.ids.obraDe.textContent,/^<b>Acme<\/b> · /);
  v.ids.obraEdita.onclick();
  assert.equal(v.ids.oEmpresa.value,'b');
  v.ids.obraForma.onsubmit({preventDefault(){}});await v.espera();
  assert.equal('empresa' in v.hecho.filter(h=>h[0]==='proyecto').at(-1)[1].cambia,false);
});
test('Un formato no es una empresa más: el proyecto va con la principal, y se dice con qué logo sale',async()=>{
  const con=[...EMP,{id:'c',nombre:'Estudio Ruiz',color:3,de:'a'}];
  const v=abre(()=>conEmpresas(FICHA(HOSPITAL,{empresa:'a',suya:'c',empresa_como:'Lo dijiste tú.'}),{empresas:con,proyectos:[{...NAVE,empresa:'',suya:''},{...HOSPITAL,empresa:'a',suya:'c'}]}));
  v.pestana('proyectos').onclick();await v.espera();
  assert.deepEqual(v.ids.caEmpresas.children.map(b=>b.textContent),['Todas2','Hidrotec1','<b>Acme</b>0','Sin empresa1','Empresas…']);
  assert.match(v.ids.obras.children[1].textContent,/formato Estudio Ruiz/);
  assert.deepEqual(v.ids.obras.children[3].children.at(-1).children.map(b=>b.textContent),['Hidrotec','<b>Acme</b>','Estudio Ruizformato']);
  v.ids.obras.children[1].onclick();
  assert.match(v.ids.obraDe.textContent,/^Hidrotec · formato Estudio Ruiz · /);
  v.ids.obraEdita.onclick();
  assert.deepEqual([v.ids.oEmpresa.value,v.ids.oEmpresa.children.map(o=>o.textContent)],['c',['Sin empresa','Hidrotec','Hidrotec · formato Estudio Ruiz','<b>Acme</b>']]);
  v.ids.obraCancela.onclick();v.ids.obraVuelve.onclick();
  v.ids.caEmpresas.children.at(-1).onclick();
  const hoja=v.body.children.find(k=>k.className==='pm-edita em-hoja'),es=hoja.lista.children[1].children[2];
  assert.deepEqual(es.children.map(o=>o.textContent),['Principal','Formato de Hidrotec']);
  es.value='a';await es.onchange();
  assert.deepEqual(v.hecho.filter(h=>h[0]==='proyecto').at(-1)[1].empresas,{formato:'b',de:'a'});
});
test('Las empresas se ponen de una vez, separadas por comas, y quitar una pide dos clics',async()=>{
  const v=abre(()=>({...OBRAS([HOSPITAL],FICHA(HOSPITAL,{})),empresas:[]}));
  v.pestana('proyectos').onclick();await v.espera();
  assert.deepEqual(v.ids.caEmpresas.children.map(b=>b.textContent),['Separar por empresa']);
  assert.equal(v.ids.oEmpresaFila.hidden,true);
  v.ids.caEmpresas.children[0].onclick();
  const hoja=v.body.children.find(k=>k.className==='pm-edita em-hoja'),nueva=hoja.children.find(k=>k.tag==='form');
  nueva.children[0].value=' Hidrotec, Acme ,, ';
  await nueva.onsubmit({preventDefault(){}});
  assert.deepEqual(v.hecho.filter(h=>h[0]==='proyecto').at(-1)[1].empresas,{pon:['Hidrotec','Acme']});
  const w=abre(()=>conEmpresas(FICHA(HOSPITAL,{})));
  w.pestana('proyectos').onclick();await w.espera();
  w.ids.caEmpresas.children.at(-1).onclick();
  const otra=w.body.children.find(k=>k.className==='pm-edita em-hoja'),quita=()=>otra.lista.children[0].children[4];
  const antes=w.hecho.filter(h=>h[0]==='proyecto').length;
  quita().onclick();
  assert.deepEqual([quita().textContent,w.hecho.filter(h=>h[0]==='proyecto').length],['¿Quitarla?',antes]);
  quita().onclick();await w.espera();
  assert.deepEqual(w.hecho.filter(h=>h[0]==='proyecto').at(-1)[1].empresas,{quita:'a'});
});

test('El logo, los textos y los formatos de una empresa se ponen en su hoja, y lo escrito a medias no se pierde',async()=>{
  const v=abre(()=>{const d=conEmpresas(FICHA(HOSPITAL,{}));d.con_formatos=true;d.formatos=[{id:'f_1',nombre:'Estado de pago',empresa:d.empresas[0].id,es:'Word'},{id:'f_2',nombre:'De otra',empresa:'z',es:'Excel'}];
    d.empresas[0].membrete={logo:'abc',propio:true,cabecera:'Uno',pie:'',guia:''};return d});
  const pedidas=[];
  Object.assign(v.manos,{membrete:async c=>{pedidas.push(['textos',{...c}]);if(c.pie==='mal')throw Error('Demasiado largo.');return {membretes:{}}},ponLogo:async(e,a)=>{pedidas.push(['logo',e,a.name]);return {membretes:{[e]:{logo:'def',propio:true,cabecera:'Uno',pie:'',guia:''}}}},
    logo:async(e,s)=>'blob:'+s,formato:async c=>{pedidas.push(['formato',{...c}]);return {formatos:[]}},ponFormato:async()=>({formatos:[]})});
  v.pestana('proyectos').onclick();await v.espera();
  v.ids.caEmpresas.children.at(-1).onclick();
  const hoja=v.body.children.find(k=>k.className==='pm-edita em-hoja'), li=()=>hoja.lista.children[0];
  assert.equal(li().children.length,5,'cerrado, no ocupa');
  li().children[3].onclick();await v.espera();
  const caja=()=>li().children[5], [lado,textos]=caja().children;
  assert.deepEqual([lado.children[0].children[0].src,lado.children[1].textContent,lado.children[2].hidden],['blob:abc','Cambiar logo',false]);
  const campos=textos.children.slice(0,3).map(l=>l.children[1]), pie=textos.children[3], modelos=textos.children[4];
  assert.deepEqual([campos.map(c=>c.value),pie.children[0].disabled],[['Uno','',''],true]);
  campos[2].value='Boleta de honorarios, sin IVA';campos[2].oninput();
  assert.equal(pie.children[0].disabled,false);
  // Con algo a medio escribir, que el panel se refresque no lo borra.
  v.E.pon('agenda');v.E.pon('proyectos');await v.espera();
  assert.equal(campos[2].value,'Boleta de honorarios, sin IVA');
  // Cambiar el logo tampoco.
  lado.children[3].files=[{name:'l.png'}];lado.children[3].onchange();await v.espera();await v.espera();
  assert.deepEqual([lado.children[0].children[0].src,campos[2].value],['blob:def','Boleta de honorarios, sin IVA']);
  campos[1].value='mal';campos[1].oninput();pie.children[0].onclick();await v.espera();
  assert.equal(pie.children[0].disabled,false,'no se ha guardado: se puede volver a intentar');
  assert.match(pie.children[1].textContent,/Demasiado largo/);
  campos[1].value='';pie.children[0].onclick();await v.espera();
  assert.deepEqual(pedidas.at(-1)[1],{empresa:pedidas[0][1],cabecera:'Uno',pie:'',guia:'Boleta de honorarios, sin IVA'});
  assert.deepEqual([modelos.hidden,modelos.children[2].children.map(l=>l.children[0].textContent)],[false,['Estado de pago']],'solo los suyos');
  modelos.children[2].children[0].children[3].onclick();await v.espera();
  assert.deepEqual([pedidas.at(-1),modelos.children[2].children.length],[['formato',{quita:'f_1'}],0]);
});

test('Sin ningún proyecto el panel lo dice, y la ficha es el formulario en blanco para apuntar el primero',async()=>{
  const v=abre(()=>OBRAS([],null));
  v.E.pon('proyectos');await v.espera();
  assert.match(v.ids.obras.textContent,/Aún no hay ninguno/);
  assert.equal(v.ids.obraEntera.hidden,false);
  assert.deepEqual([v.ids.obraVista.hidden,v.ids.obraForma.hidden],[true,false]);
  assert.deepEqual([v.ids.obraFormaTitulo.textContent,v.ids.obraGuarda.textContent],['Proyecto nuevo','Apuntar']);
  assert.deepEqual([v.ids.obraCancela.hidden,v.ids.obraBorra.hidden,v.ids.oEstadoFila.hidden],[true,true,true],'no hay a dónde volver ni qué borrar');
  assert.deepEqual(forma(v),{oNombre:'',oCliente:'',oCodigo:'',oEntrega:'',oEstado:'activo',oNota:''});
  // Lo de al lado espera a que haya proyecto.
  assert.match(v.ids.obraCitas.textContent,/saldrán aquí/);
  assert.match(v.ids.obraGente.textContent,/saldrá aquí/);
  assert.match(v.ids.obraCarpetaDice.textContent,/Cuando lo apuntes/);
  assert.deepEqual([v.ids.obraGenteMas.hidden,v.ids.obraCarpetaHacer.hidden],[true,true]);
});

test('«Nuevo» deja el formulario en blanco; al apuntarlo queda elegido, y lo que no vale se dice junto a lo escrito',async()=>{
  let falla=null;
  const v=abre(()=>OBRAS(),()=>null,{proyecto:()=>falla||OBRAS([NAVE,HOSPITAL,TORRE],FICHA(TORRE,{cliente:'Inmobiliaria Sur'}),{vez:1})});
  v.E.pon('proyectos');await v.espera();
  v.ids.obraNueva.onclick();
  assert.deepEqual([v.ids.obraVista.hidden,v.ids.obraForma.hidden,v.ids.obraFormaTitulo.textContent],[true,false,'Proyecto nuevo']);
  assert.deepEqual(forma(v),{oNombre:'',oCliente:'',oCodigo:'',oEntrega:'',oEstado:'activo',oNota:''});
  assert.equal(v.ids.oNombre.enfocado,1);
  assert.equal(v.ids.obraCancela.hidden,false,'hay a dónde volver');
  assert.ok(v.ids.obras.children.every(li=>!li.className.includes('elegida')),'ninguno elegido en la lista');
  assert.match(v.ids.obraCarpetaDice.textContent,/Cuando lo apuntes/);
  // Sin nombre no se pide nada.
  guardar(v);await v.espera();
  assert.deepEqual(v.hecho,[]);
  assert.deepEqual([v.ids.obraFormaDice.textContent,v.ids.obraFormaDice.hidden],['Hace falta el nombre del proyecto.',false]);
  assert.equal(v.ids.oNombre.enfocado,2);
  // El servidor dice que no: se ve en el formulario, y lo escrito sigue ahí para corregirlo.
  falla=new Error('Ya hay un proyecto con ese nombre: n.º 1: Hospital de Talca. [PROYECTO_YA]');
  v.ids.oNombre.value='  Hospital de Talca ';v.ids.oCliente.value='Inmobiliaria Sur';v.ids.oEntrega.value='2027-02-01';
  guardar(v);await v.espera();
  assert.deepEqual(v.hecho,[['proyecto',{pon:{nombre:'Hospital de Talca',cliente:'Inmobiliaria Sur',codigo:'',entrega:'2027-02-01',nota:''}}]]);
  assert.equal(v.ids.obraFormaDice.textContent,'Ya hay un proyecto con ese nombre: n.º 1: Hospital de Talca.');
  assert.deepEqual([v.ids.obraForma.hidden,v.ids.oCliente.value],[false,'Inmobiliaria Sur']);
  // Corregido, se apunta: sale en la lista, elegido, con su ficha; y se avisa al tablero.
  falla=null;
  v.ids.oNombre.value='Torre Norte';
  guardar(v);await v.espera();
  assert.deepEqual(v.hecho.slice(1),[['proyecto',{pon:{nombre:'Torre Norte',cliente:'Inmobiliaria Sur',codigo:'',entrega:'2027-02-01',nota:''}}],['refresca']]);
  assert.deepEqual([v.ids.obraVista.hidden,v.ids.obraForma.hidden,v.ids.obraNombre.textContent,v.ids.obraDe.textContent],
                   [false,true,'Torre Norte','Inmobiliaria Sur']);
  assert.equal(v.ids.obras.children[2].className,'ca-fila elegida');
  assert.deepEqual(listaObras(v)[2],[['Torre Norte'],'','','']);
  // «Cancelar» vuelve a la ficha sin pedir nada.
  v.ids.obraNueva.onclick();v.ids.oNombre.value='A medias';
  v.ids.obraCancela.onclick();
  assert.deepEqual([v.ids.obraVista.hidden,v.ids.obraNombre.textContent],[false,'Torre Norte']);
  v.ids.obraNueva.onclick();
  assert.equal(v.ids.oNombre.value,'','al volver a pulsar «Nuevo», en blanco otra vez');
});

test('«Editar» rellena el formulario con lo que hay y guarda ese proyecto; un refresco no pisa lo que escribes',async()=>{
  const v=abre(()=>OBRAS(),()=>null,{proyecto:d=>OBRAS([NAVE,{...HOSPITAL,...d.cambia}],FICHA({...HOSPITAL,...d.cambia,estado_dice:'en pausa'}))});
  v.E.pon('proyectos');await v.espera();
  v.ids.obraEdita.onclick();
  assert.deepEqual([v.ids.obraVista.hidden,v.ids.obraForma.hidden,v.ids.obraFormaTitulo.textContent,v.ids.obraGuarda.textContent],
                   [true,false,'Editar «Hospital de Talca»','Guardar']);
  assert.deepEqual(forma(v),{oNombre:'Hospital de Talca',oCliente:'Constructora Andes',oCodigo:'P-2026-014',oEntrega:'2027-03-15',oEstado:'activo',
                             oNota:'Climatización de quirófanos'});
  assert.deepEqual([v.ids.obraBorra.hidden,v.ids.obraCancela.hidden,v.ids.oEstadoFila.hidden],[false,false,false]);
  assert.equal(v.ids.oNombre.enfocado,1);
  v.ids.oCliente.value='Andes SpA';v.ids.oEstado.value='pausa';v.ids.oEntrega.value='';
  // Mientras, LIV apunta una tarea en la agenda: la ficha se vuelve a pedir, y lo escrito sigue ahí.
  v.E.paso({tema:'agenda',tarea:true});await v.espera();
  assert.equal(v.pedido.length,2);
  assert.deepEqual([v.ids.obraForma.hidden,v.ids.oCliente.value,v.ids.oEstado.value],[false,'Andes SpA','pausa']);
  guardar(v);await v.espera();
  assert.deepEqual(v.hecho,[['proyecto',{n:1,cambia:{nombre:'Hospital de Talca',cliente:'Andes SpA',codigo:'P-2026-014',entrega:'',estado:'pausa',
                                                 nota:'Climatización de quirófanos'}}],['refresca']]);
  assert.deepEqual([v.ids.obraVista.hidden,v.ids.obraDe.textContent,v.ids.obraEstado.textContent,v.ids.obraEstado.dataset.estado,v.ids.obraEntrega.textContent],
                   [false,'Andes SpA · P-2026-014','En pausa','pausa','Sin fecha de entrega.']);
  // Al volver a editar, el formulario trae lo guardado, no lo de antes.
  v.ids.obraEdita.onclick();
  assert.equal(v.ids.oCliente.value,'Andes SpA');
  v.ids.oCliente.value='otra cosa';
  v.ids.obraCancela.onclick();v.ids.obraEdita.onclick();
  assert.equal(v.ids.oCliente.value,'Andes SpA','lo que se dejó a medias no vuelve');
});

test('Borrar un proyecto pide dos clics seguidos, y el primero se olvida solo',async()=>{
  const v=abre(()=>OBRAS(),()=>null,{proyecto:()=>OBRAS([NAVE],FICHA(NAVE))});
  v.E.pon('proyectos');await v.espera();
  v.ids.obraEdita.onclick();
  v.ids.obraBorra.onclick();
  assert.equal(v.ids.obraBorra.textContent,'¿Seguro? Pulsa otra vez');
  assert.deepEqual(v.hecho,[]);
  assert.equal(v.relojes.at(-1).ms,4000);
  v.pasaTiempo();
  assert.equal(v.ids.obraBorra.textContent,'Borrar','pasado el rato, vuelve a pedir los dos');
  v.ids.obraBorra.onclick();
  v.ids.obraCancela.onclick();v.ids.obraEdita.onclick();           // ...y si se sale del formulario, tampoco vale
  assert.equal(v.ids.obraBorra.textContent,'Borrar');
  v.ids.obraBorra.onclick();
  assert.deepEqual(v.hecho,[]);
  v.ids.obraBorra.onclick();await v.espera();
  assert.deepEqual(v.hecho,[['proyecto',{n:1,quita:true}],['refresca']]);
  assert.deepEqual([v.ids.obras.children.length,v.ids.obraVista.hidden,v.ids.obraNombre.textContent],[1,false,'Nave Hidrotec']);
});

test('Una tarea o una nota añadida en la ficha dice su proyecto por número; si falla, lo escrito se queda',async()=>{
  let falla=null;
  const v=abre(()=>OBRAS(),()=>null,{proyecto:d=>falla||OBRAS([NAVE,HOSPITAL],FICHA(HOSPITAL,d.tarea?{tareas:[TAREA_P(9,d.tarea)]}:{bitacora:[{k:1,cuando:'hoy 18:00',texto:d.nota}],notas:1}))});
  v.E.pon('proyectos');await v.espera();
  const anade=id=>v.ids[id].onsubmit(sinMas);
  v.ids.obraTareaTexto.value='   ';
  await anade('obraTareaNueva');
  assert.deepEqual(v.hecho,[],'sin nada escrito no se pide nada');
  v.ids.obraTareaTexto.value='  Revisar mediciones ';
  await anade('obraTareaNueva');
  assert.deepEqual(v.hecho,[['proyecto',{n:1,tarea:'Revisar mediciones'}],['refresca']]);
  assert.equal(v.ids.obraTareaTexto.value,'','apuntada, la casilla queda libre');
  assert.deepEqual(filas(v.ids.obraTareas),[['','Revisar mediciones','×']]);
  v.ids.obraNotaTexto.value='El cliente aprobó el cambio de enfriadora.';
  await anade('obraNotaNueva');
  assert.deepEqual(v.hecho.at(-2),['proyecto',{n:1,nota:'El cliente aprobó el cambio de enfriadora.'}]);
  assert.equal(v.ids.obraNotaTexto.value,'');
  assert.deepEqual(filas(v.ids.obraNotas),[['hoy 18:00','El cliente aprobó el cambio de enfriadora.','×']]);
  // Si el servidor dice que no, se ve en la ficha y lo escrito sigue ahí.
  falla=new Error('La lista de tareas está llena. [TAREAS_LLENO]');
  v.ids.obraTareaTexto.value='Otra más';
  await anade('obraTareaNueva');
  assert.deepEqual([v.ids.obraDice.textContent,v.ids.obraDice.hidden,v.ids.obraTareaTexto.value],['La lista de tareas está llena.',false,'Otra más']);
  falla=null;
  await anade('obraTareaNueva');
  assert.equal(v.ids.obraDice.hidden,true,'al salir bien, el aviso se va');
});

test('Marcar o borrar una tarea del proyecto va por la mano de las tareas, y al cambiar las tareas la ficha se vuelve a pedir',async()=>{
  const v=abre(()=>OBRAS([NAVE,HOSPITAL],FICHA(HOSPITAL,{tareas:[TAREA_P(7,'Pedir presupuesto')],hechas:[TAREA_P(5,'Visitar la obra',{hecha:true})]})));
  v.E.pon('proyectos');await v.espera();
  const [pendiente,hecha]=v.ids.obraTareas.children;
  pendiente.children[0].onclick(sinMas);
  hecha.children[0].onclick(sinMas);
  pendiente.children[2].onclick(sinMas);
  assert.deepEqual(v.hecho,[['tarea',{n:7,hecha:true}],['tarea',{n:5,hecha:false}],['tarea',{n:7,quita:true}]]);
  assert.equal(pendiente.children[2].attrs['aria-label'],'Borrar «Pedir presupuesto»');
  // Lo que trae el tablero: la primera vez solo se apunta; si luego las tareas cambian, la ficha se pide otra vez.
  v.E.pinta({tareas:{pendientes:[{n:7}],total:1}});await v.espera();
  assert.equal(v.pedido.length,1);
  v.E.pinta({tareas:{pendientes:[{n:7}],total:1}});await v.espera();
  assert.equal(v.pedido.length,1,'sin cambios no se pide nada');
  v.E.pinta({tareas:{pendientes:[],total:0}});await v.espera();
  assert.deepEqual(v.pedido.at(-1),{cual:'proyectos',n:1,visto:0});
  assert.equal(v.pedido.length,2);
});

test('Una nota de la bitácora se quita con dos clics, y lo que dice entra como texto',async()=>{
  const raro='<img src=x onerror=alert(1)>Aprobado</b>';
  const con=FICHA(HOSPITAL,{bitacora:[{k:4,cuando:'ayer',texto:raro},{k:3,cuando:'21 dic',texto:'Arranca la obra.'}],notas:90});
  const v=abre(()=>OBRAS([HOSPITAL],con),()=>null,{proyecto:()=>OBRAS([HOSPITAL],FICHA(HOSPITAL,{bitacora:[{k:3,cuando:'21 dic',texto:'Arranca la obra.'}],notas:1}))});
  v.E.pon('proyectos');await v.espera();
  const nota=()=>v.ids.obraNotas.children[0];
  assert.equal(nota().children[1].textContent,raro);
  assert.deepEqual(v.ids.obraNotas.etiquetas.filter(t=>!['li','em','span','button'].includes(t)),[],'ninguna etiqueta que no pusiera la ventana');
  assert.match(v.ids.obraNotas.children.at(-1).textContent,/y 88 más antiguas/);
  nota().children[2].onclick();
  assert.deepEqual([nota().children[2].textContent,nota().children[2].className],['¿quitar?','quita seguro']);
  assert.equal(v.ids.obraNotas.children[1].children[2].textContent,'×','solo esa pide confirmación');
  assert.deepEqual(v.hecho,[]);
  v.pasaTiempo();
  assert.equal(nota().children[2].textContent,'×','pasado el rato, vuelve a pedir los dos');
  nota().children[2].onclick();
  v.ids.obraNotas.children[1].children[2].onclick();              // un clic en otra no borra ninguna
  assert.deepEqual(v.hecho,[]);
  v.ids.obraNotas.children[1].children[2].onclick();await v.espera();
  assert.deepEqual(v.hecho,[['proyecto',{n:1,nota_quita:3}],['refresca']]);
});

test('Elegir otro proyecto pide su ficha; y el que LIV toca se enseña aunque hubiera otro elegido',async()=>{
  let toca=null;
  const v=abre(d=>d.cual!=='proyectos'?null:toca?OBRAS([NAVE,HOSPITAL],FICHA(toca),{vez:5})
                 :OBRAS([NAVE,HOSPITAL],FICHA(d.n===2?NAVE:HOSPITAL)));
  v.E.pon('proyectos');await v.espera();
  v.ids.obras.children[0].onclick();
  assert.deepEqual(v.ids.obras.children.map(li=>li.className),['ca-fila elegida urge','ca-fila urge'],'se marca ya, antes de que llegue su ficha');
  await v.espera();
  assert.deepEqual(v.pedido.at(-1),{cual:'proyectos',n:2,visto:0});
  assert.deepEqual([v.ids.obraNombre.textContent,v.ids.obraDe.textContent],['Nave Hidrotec','Hidrotec']);
  v.ids.obras.children[0].onclick();await v.espera();
  assert.equal(v.pedido.length,2,'el que ya se ve no se vuelve a pedir');
  // Desde otra escena, LIV mira el hospital: se abre el panel y llega esa ficha, no la que estaba elegida.
  v.E.pon('ella');
  toca=HOSPITAL;
  v.E.paso({tema:'proyectos',ve:'proyectos · hospital'});await v.espera();
  assert.equal(v.E.cual(),'proyectos');
  assert.deepEqual(v.pedido.at(-1),{cual:'proyectos',n:2,visto:0},'la ventana dice hasta dónde sabía');
  assert.equal(v.ids.obraNombre.textContent,'Hospital de Talca');
  assert.equal(v.ids.obras.children[1].className,'ca-fila elegida urge');
  assert.equal(v.ids.obraEntera.hidden,false,'el que LIV toca se enseña entero');
  // Y a partir de ahí, lo que pide ya cuenta con ello.
  v.E.paso({tema:'proyectos'});await v.espera();
  assert.deepEqual(v.pedido.at(-1),{cual:'proyectos',n:1,visto:5});
  // Si se estaba con el formulario abierto y LIV toca un proyecto, se enseña el proyecto.
  v.ids.obraNueva.onclick();
  assert.equal(v.ids.obraForma.hidden,false);
  v.E.paso({tema:'proyectos'});await v.espera();
  assert.deepEqual([v.ids.obraForma.hidden,v.ids.obraVista.hidden],[true,false]);
});

test('Una tarea de LIV mientras se mira un proyecto no saca la ventana de su ficha; desde otra escena, sí va a la agenda',async()=>{
  const v=abre(d=>d.cual==='proyectos'?OBRAS():MES());
  v.E.pon('proyectos');await v.espera();
  v.E.paso({tema:'agenda',tarea:true,ve:'apuntar tarea · Medir'});await v.espera();
  assert.equal(v.E.cual(),'proyectos');
  assert.deepEqual(v.pedido.map(p=>p.cual),['proyectos','proyectos'],'la ficha se vuelve a pedir: lleva la tarea nueva');
  v.E.paso({tema:'agenda',ve:'agenda · hoy'});await v.espera();
  assert.equal(v.E.cual(),'agenda','una cita sí cambia de panel');
  v.E.pon('ella');
  v.E.paso({tema:'agenda',tarea:true});
  assert.equal(v.E.cual(),'agenda');
});

test('La gente del proyecto se añade desde tus contactos y se quita con su aspa; la lista de añadir no se rehace sin motivo',async()=>{
  const ANA_P={n:1,nombre:'Ana Ruiz',empresa:'',nota:'',correo:'',telefono:''};
  let suya=[LUIS_P];
  const v=abre(()=>OBRAS([HOSPITAL],FICHA(HOSPITAL,{gente:suya})),()=>null,
               {proyecto:d=>{suya=d.gente_pon?[ANA_P,LUIS_P]:suya.filter(c=>c.n!==d.gente_quita);return OBRAS([HOSPITAL],FICHA(HOSPITAL,{gente:suya}))}});
  v.E.pon('proyectos');await v.espera();
  const lista=v.ids.obraGenteMas, opciones=lista.children;
  // Un refresco que no cambia nada no rehace la lista: no se te cierra mientras la tienes desplegada.
  v.E.paso({tema:'proyectos'});await v.espera();
  assert.equal(lista.children,opciones);
  lista.onchange();
  assert.deepEqual(v.hecho,[],'sin elegir a nadie no se pide nada');
  lista.value='1';lista.onchange();await v.espera();
  assert.deepEqual(v.hecho,[['proyecto',{n:1,gente_pon:1}],['refresca']]);
  assert.equal(lista.value,'');
  assert.deepEqual(filas(v.ids.obraGente).map(f=>f[1]),['Ana Ruizsin más datos','Luis OrtegaHidrotec · instalador']);
  assert.deepEqual([lista.children.map(o=>o.textContent),lista.disabled],[['Ya está toda tu gente'],true]);
  // El aspa lo saca del proyecto (no de tus contactos), y no abre su ficha.
  const luis=v.ids.obraGente.children[1];
  assert.match(luis.children[2].title,/Sigue en tus contactos/);
  luis.children[2].onclick(sinMas);await v.espera();
  assert.deepEqual(v.hecho.slice(-2),[['proyecto',{n:1,gente_quita:2}],['refresca']]);
  assert.equal(v.E.cual(),'proyectos');
  assert.deepEqual(filas(v.ids.obraGente).map(f=>f[1]),['Ana Ruizsin más datos']);
  assert.deepEqual(lista.children.map(o=>[o.value,o.textContent]),[['','Añadir a alguien de tus contactos…'],['2','Luis Ortega · Hidrotec']]);
  // Sin nadie en tus contactos, se dice, y no hay a quién añadir.
  const w=abre(()=>OBRAS([HOSPITAL],FICHA(HOSPITAL),{contactos:[]}));
  w.E.pon('proyectos');await w.espera();
  assert.deepEqual([w.ids.obraGenteMas.children.map(o=>o.textContent),w.ids.obraGenteMas.disabled],[['Aún no hay nadie en tus contactos'],true]);
  assert.equal(w.ids.obraGente.textContent,'Nadie todavía. Se añade desde tus contactos, y aún no hay ninguno apuntado.');
  // Con gente en tus contactos, el ejemplo se dice con alguien que sí está: la frase sirve tal cual.
  const x=abre(()=>OBRAS([HOSPITAL],FICHA(HOSPITAL)));
  x.E.pon('proyectos');await x.espera();
  assert.equal(x.ids.obraGente.textContent,'Nadie todavía. Añade aquí abajo a quien trabaja en él, o dímelo: «pon a Ana Ruiz en Hospital de Talca».');
});

test('Un clic en alguien del proyecto abre sus datos en Contactos, aunque LIV hubiera mirado antes a otra persona',async()=>{
  const v=abre(d=>d.cual==='contactos'?GENTE([ANA,ANGEL,LUIS],{ultimo:3}):OBRAS([HOSPITAL],FICHA(HOSPITAL,{gente:[LUIS_P]})));
  v.E.pon('proyectos');await v.espera();
  v.ids.obraGente.children[0].onclick();await v.espera();
  assert.equal(v.E.cual(),'contactos');
  assert.equal(v.ids.personaNombre.textContent,'Luis Ortega','manda el clic, no el último que miró LIV');
  assert.equal(v.ids.gente.children[2].className,'carta elegida');
  // La próxima vez sin clic, vuelve a mandar lo que LIV toque.
  v.E.pon('ella');v.E.pon('contactos');await v.espera();
  assert.equal(v.ids.personaNombre.textContent,'Luis Ortega','sin novedad, se queda donde estaba');
});

test('La carpeta del proyecto enseña lo último tocado en ella; un clic lo abre en este PC, y si no puede lo dice al lado',async()=>{
  const ahora=Date.now()/1000;
  const con=FICHA(HOSPITAL,{carpeta:OBRA,carpeta_vale:true,archivos:[
    {nombre:'h-cl-02.dwg',donde:'Planos\\Rev B',rel:'Planos/Rev B/h-cl-02.dwg',cuando:ahora,kb:840,fecha:'24/12/2026'},
    {nombre:'Memoria.docx',donde:'',rel:'Memoria.docx',cuando:ahora-86400*400,kb:52,fecha:'20/11/2025'}],archivos_todos:false});
  let falla=null;
  const v=abre(()=>OBRAS([HOSPITAL],con),()=>null,{abre:()=>falla||{dice:'Abierto.'},proyecto:()=>OBRAS([HOSPITAL],FICHA(HOSPITAL))});
  v.E.pon('proyectos');await v.espera();
  assert.deepEqual([v.ids.obraCarpetaDonde.textContent,v.ids.obraCarpetaDonde.title],['Hospital',OBRA]);
  assert.deepEqual([v.ids.obraCarpetaDice.hidden,v.ids.obraArchivos.hidden,v.ids.obraCarpetaAbre.hidden,v.ids.obraCarpetaQuita.hidden,v.ids.obraCarpetaElige.textContent],
                   [true,false,false,false,'Cambiar']);
  const [plano_,memoria,aviso]=v.ids.obraArchivos.children;
  assert.deepEqual([plano_.className,plano_.children[0].textContent,memoria.children[0].textContent],
                   ['carta','h-cl-02.dwgPlanos\\Rev B','Memoria.docxen la carpeta del proyecto']);
  assert.match(plano_.children[1].textContent,/^\d\d:\d\d$/,'lo de hoy, con su hora');
  assert.match(memoria.children[1].textContent,/ \d{4}$/,'lo de otro año, con su año');
  assert.match(plano_.title,/840 KB · 24\/12\/2026/);
  assert.match(aviso.textContent,/carpeta grande/);
  plano_.onclick();await v.espera();
  v.ids.obraCarpetaAbre.onclick();await v.espera();
  assert.deepEqual(v.hecho,[['abre',1,'Planos/Rev B/h-cl-02.dwg'],['abre',1]]);
  assert.equal(v.ids.obraCarpetaDice.hidden,true);
  // No se deja abrir (un programa, o ya no está): se dice junto a la carpeta, sin el código.
  falla=new Error('Desde aquí no se lanzan programas. [PROYECTO_PROGRAMA]');
  memoria.onclick();await v.espera();
  assert.deepEqual([v.ids.obraCarpetaDice.textContent,v.ids.obraCarpetaDice.hidden,v.ids.obraCarpetaDice.classList.contains('cae')],
                   ['Desde aquí no se lanzan programas.',false,true]);
  falla=null;
  memoria.onclick();await v.espera();
  assert.equal(v.ids.obraCarpetaDice.hidden,true,'al abrirse otro, el aviso se va');
  // «Quitar» deja al proyecto sin carpeta. No borra nada: solo deja de mirarla.
  v.ids.obraCarpetaQuita.onclick();await v.espera();
  assert.deepEqual(v.hecho.slice(-2),[['proyecto',{n:1,carpeta:''}],['refresca']]);
  assert.match(v.ids.obraCarpetaDice.textContent,/Sin carpeta todavía/);
  assert.equal(v.ids.obraCarpetaDice.classList.contains('cae'),false);
});

test('Una carpeta que ya no vale se dice, con lo que se puede hacer; y una vacía, también',async()=>{
  const rota=FICHA(HOSPITAL,{carpeta:OBRA,carpeta_vale:false,carpeta_dice:'Esa carpeta ya no está donde estaba.',archivos:[]});
  const v=abre(()=>OBRAS([HOSPITAL],rota));
  v.E.pon('proyectos');await v.espera();
  assert.deepEqual([v.ids.obraCarpetaDice.textContent,v.ids.obraCarpetaDice.classList.contains('cae')],['Esa carpeta ya no está donde estaba.',true]);
  assert.deepEqual([v.ids.obraArchivos.hidden,v.ids.obraCarpetaAbre.hidden,v.ids.obraCarpetaElige.textContent,v.ids.obraCarpetaQuita.hidden],[true,true,'Cambiar',false]);
  const w=abre(()=>OBRAS([HOSPITAL],FICHA(HOSPITAL,{carpeta:OBRA,carpeta_vale:true})));
  w.E.pon('proyectos');await w.espera();
  assert.deepEqual([w.ids.obraArchivos.hidden,w.ids.obraArchivos.textContent],[false,'La carpeta está vacía.']);
});

test('Elegir carpeta: se anda por las tuyas, y «usar» guarda la que se ve',async()=>{
  const CASA='C:\\Users\\ana', DOCS=CASA+'\\Documents';
  const sitios={
    '':{ruta:CASA,nombre:'Tu carpeta',migas:[{nombre:'Tu carpeta',ruta:CASA}],sube:'',carpetas:[{nombre:'Documents',ruta:DOCS},{nombre:'<b>rara</b>',ruta:CASA+'\\rara'}],mas:0,
        atajos:[{nombre:'Documentos',ruta:DOCS}]},
    [DOCS]:{ruta:DOCS,nombre:'Documents',migas:[{nombre:'Tu carpeta',ruta:CASA},{nombre:'Documents',ruta:DOCS}],sube:CASA,carpetas:[],mas:4,atajos:[{nombre:'Documentos',ruta:DOCS}]}};
  sitios[CASA]=sitios[''];
  const v=abre(()=>OBRAS([HOSPITAL],FICHA(HOSPITAL)),()=>null,
               {carpetas:ruta=>sitios[ruta]||new Error('Solo miro dentro de tu carpeta de usuario. [RUTA_FUERA]'),
                proyecto:d=>OBRAS([HOSPITAL],FICHA(HOSPITAL,{carpeta:d.carpeta,carpeta_vale:true}))});
  v.E.pon('proyectos');await v.espera();
  v.ids.obraCarpetaElige.onclick();
  assert.deepEqual([v.ids.obraElige.hidden,v.ids.obraCarpetaHacer.hidden,v.ids.obraMigas.textContent],[false,true,'Mirando tus carpetas…']);
  await v.espera();
  assert.deepEqual(v.hecho,[['carpetas','']],'sin carpeta puesta, se empieza por la tuya');
  assert.deepEqual(v.ids.obraMigas.children.map(k=>[k.tag,k.textContent,!!k.disabled]),[['button','Tu carpeta',true]]);
  assert.deepEqual(v.ids.obraAtajos.children.map(b=>[b.textContent,b.title]),[['Documentos',DOCS]]);
  assert.deepEqual(v.ids.obraCarpetas.children.map(li=>[li.className,li.textContent]),[['carpeta','Documents'],['carpeta','<b>rara</b>']]);
  assert.deepEqual(v.ids.obraCarpetas.etiquetas.filter(t=>!['li','span'].includes(t)),[],'el nombre de una carpeta entra como texto');
  assert.deepEqual([v.ids.obraEligeUsa.disabled,v.ids.obraEligeUsa.textContent],[true,'Usar esta carpeta'],'tu carpeta entera no es la de un proyecto');
  v.ids.obraEligeUsa.onclick();await v.espera();
  assert.equal(v.hecho.length,1);
  // Se entra en una: ahora sí se puede usar, y las migas llevan de vuelta.
  v.ids.obraCarpetas.children[0].onclick();await v.espera();
  assert.deepEqual(v.hecho.at(-1),['carpetas',DOCS]);
  assert.deepEqual(v.ids.obraMigas.children.map(k=>[k.tag,k.textContent,!!k.disabled]),[['button','Tu carpeta',false],['span','›',false],['button','Documents',true]]);
  assert.match(v.ids.obraCarpetas.textContent,/No tiene más carpetas dentro.*y 4 más/);
  assert.deepEqual([v.ids.obraEligeUsa.disabled,v.ids.obraEligeUsa.textContent],[false,'Usar «Documents»']);
  // Las migas llevan de vuelta, y un atajo, directo a su carpeta.
  v.ids.obraMigas.children[0].onclick();await v.espera();
  assert.deepEqual([v.hecho.at(-1),v.ids.obraEligeUsa.disabled],[['carpetas',CASA],true]);
  v.ids.obraAtajos.children[0].onclick();await v.espera();
  assert.deepEqual([v.hecho.at(-1),v.ids.obraEligeUsa.textContent],[['carpetas',DOCS],'Usar «Documents»']);
  v.ids.obraEligeUsa.onclick();await v.espera();
  assert.deepEqual(v.hecho.slice(-2),[['proyecto',{n:1,carpeta:DOCS}],['refresca']]);
  assert.deepEqual([v.ids.obraElige.hidden,v.ids.obraCarpetaHacer.hidden,v.ids.obraCarpetaDonde.textContent,v.ids.obraCarpetaElige.textContent],
                   [true,false,'Documents','Cambiar']);
});

test('Al elegir carpeta, lo que no se deja mirar se dice; «cancelar» cierra sin pedir, y una carpeta perdida empieza por la tuya',async()=>{
  const CASA='C:\\Users\\ana';
  const raiz={ruta:CASA,nombre:'Tu carpeta',migas:[{nombre:'Tu carpeta',ruta:CASA}],sube:'',carpetas:[{nombre:'AppData',ruta:CASA+'\\AppData'}],mas:0,atajos:[]};
  const v=abre(()=>OBRAS([HOSPITAL],FICHA(HOSPITAL,{carpeta:OBRA,carpeta_vale:true})),()=>null,
               {carpetas:ruta=>ruta===''?raiz:new Error(ruta===OBRA?'Esa carpeta ya no está. [PROYECTO_CARPETA]':'Ahí no miro: es donde viven tus claves. [RUTA_VETADA]')});
  v.E.pon('proyectos');await v.espera();
  v.ids.obraCarpetaElige.onclick();await v.espera();await v.espera();
  assert.deepEqual(v.hecho,[['carpetas',OBRA],['carpetas','']],'se empieza por la que tiene; si ya no se puede mirar, por la tuya');
  assert.equal(v.ids.obraMigas.textContent,'Tu carpeta');
  assert.equal(v.ids.obraArchivos.hidden,true,'mientras se elige, la lista de archivos deja su sitio');
  v.ids.obraCarpetas.children[0].onclick();await v.espera();
  assert.deepEqual([v.ids.obraCarpetaDice.textContent,v.ids.obraCarpetaDice.classList.contains('cae')],['Ahí no miro: es donde viven tus claves.',true]);
  assert.equal(v.ids.obraMigas.textContent,'Tu carpeta','se sigue donde se estaba');
  v.ids.obraEligeCierra.onclick();
  assert.deepEqual([v.ids.obraElige.hidden,v.ids.obraArchivos.hidden,v.ids.obraCarpetaDice.hidden],[true,false,true]);
  assert.equal(v.hecho.length,3,'cancelar no guarda nada');
  // Volver a la lista también cierra lo que se estaba eligiendo.
  v.ids.obraCarpetaElige.onclick();await v.espera();await v.espera();
  v.ids.obraVuelve.onclick();
  assert.equal(v.ids.obraElige.hidden,true);
});

test('Cada lista enseña los suyos; buscar mira en las tres sin pedir nada, y el cliente elegido vale siempre',async()=>{
  const PARADO=FILA(5,'Oficinas Sur',{donde:'congelado',cliente:'Hidrotec',estado:'pausa'});
  const v=abre(()=>OBRAS([NAVE,HOSPITAL,PARADO,VIEJO])), nombres=()=>listaObras(v).map(f=>f[0][0]), [marcha,parados,terminados]=v.ids.caDonde.children;
  v.E.pon('proyectos');await v.espera();
  assert.deepEqual([nombres(),v.ids.caDonde.children.map(b=>b.textContent)],[['Nave Hidrotec','Hospital de Talca'],['2','1','1']]);
  parados.onclick();assert.deepEqual(nombres(),['Oficinas Sur']);
  terminados.onclick();assert.deepEqual(nombres(),['Clínica Sur']);
  // Por nombre, cliente, código, ciudad o quien lo lleva; sin tildes.
  v.ids.obrasBusca.value='  TALCA ';v.ids.obrasBusca.oninput();
  assert.deepEqual([nombres(),v.ids.caDonde.children.map(b=>b.attrs['aria-pressed'])],[['Hospital de Talca'],['false','false','false']]);
  v.ids.obrasBusca.value='p-2026';v.ids.obrasBusca.oninput();
  assert.equal(nombres().length,1);
  v.ids.obrasBusca.value='aeropuerto';v.ids.obrasBusca.oninput();
  assert.deepEqual([v.ids.obras.textContent,v.ids.caTitulos.hidden],['Ninguno encaja con «aeropuerto».',true]);
  marcha.onclick();
  assert.deepEqual([v.ids.obrasBusca.value,nombres().length],['',2],'elegir una lista deja de buscar');
  assert.deepEqual(v.ids.caCliente.children.map(o=>o.textContent),['Todos los clientes','Constructora Andes','Hidrotec']);
  v.ids.caCliente.value='Hidrotec';v.ids.caCliente.onchange();
  assert.deepEqual(nombres(),['Nave Hidrotec']);
  terminados.onclick();
  assert.equal(v.ids.obras.textContent,'Ninguno de Hidrotec en esta lista.');
  assert.deepEqual([v.pedido.length,v.hecho],[1,[]],'nada de esto pide nada');
});

// ───── Lo que viene de Monday ─────
const ALLI={id:'1',tablero:'201',en:'Master Proyectos',estado:'En curso',grupo:'En desarrollo',datos:[['Fase','Cálculo']],suyo:'203',suyo_nombre:'Suyo',mide:true,total:9,hechas:5,actual:'Cálculo',
  etapas:[{n:'Análisis',hechas:4,total:4},{n:'Cálculo',hechas:1,total:3},{n:'Entrega',hechas:0,total:2}],
  tareas:[{id:'61',nombre:'<b>Cargas</b>',estado:'En curso',quien:'Ana Ruiz',dia:'2027-01-20',plazo:'20 ene 2027',tarde:false}]};
const DE_MONDAY=FILA('m1','Torre Sur',{fase:'Cálculo',avance:{pct:56,de:'5 de 9 tareas terminadas'},ciudad:'Talca'});
const FICHA_M=FICHA(DE_MONDAY,{alli:ALLI,solo_monday:true,entrega_alli:'',reuniones:[]});

test('La ficha dice cuál es en Monday y por qué, y un clic lo confirma o lo niega',async()=>{
  const suya={...ALLI},base={como:'nombre',dice:'Se llaman igual, pero no lo has confirmado.',m:'1',nombre:'Torre Sur',perdido:'',pueden:[]};
  let e=base;
  const fila=FILA(7,'Torre Sur'),v=abre(()=>OBRAS([fila],FICHA(fila,{alli:e.m?suya:null,enlace:e})),()=>null,{proyecto:c=>{
    e=c.enlaza?{...base,como:'confirmado',dice:'Lo confirmaste tú.'}:{como:'',dice:'',m:'',nombre:'',perdido:'',pueden:[{id:'1',nombre:'<i>Torre</i>',codigo:'P-1'},{id:'2',nombre:'Nave',codigo:''}]};
    return OBRAS([fila],FICHA(fila,{alli:e.m?suya:null,enlace:e}))}});
  v.E.pon('proyectos');await v.espera();
  const caja=()=>v.ids.caAvance.children.find(k=>String(k.className).startsWith('ca-enlace')),hacer=()=>caja().children[1].children;
  assert.equal(caja().className,'ca-enlace ca-duda');
  assert.deepEqual([caja().children[0].textContent,...hacer().map(b=>b.textContent)],['Se llaman igual, pero no lo has confirmado.','Sí, es este','No es este']);
  await hacer()[0].onclick();await v.espera();
  assert.deepEqual(v.hecho.filter(h=>h[0]==='proyecto').at(-1),['proyecto',{n:7,enlaza:'1'}]);
  assert.deepEqual([caja().className,...hacer().map(b=>b.textContent)],['ca-enlace','No es este']);
  await hacer()[0].onclick();await v.espera();
  assert.deepEqual(v.hecho.filter(h=>h[0]==='proyecto').at(-1),['proyecto',{n:7,suelta:true}]);
  const [cual,pon]=hacer();
  assert.deepEqual(cual.children.map(o=>o.textContent),['Elegir en Monday…','P-1 · <i>Torre</i>','Nave']);
  assert.equal(pon.disabled,true);
  cual.value='2';cual.onchange();assert.equal(pon.disabled,false);
  await pon.onclick();await v.espera();
  assert.deepEqual(v.hecho.filter(h=>h[0]==='proyecto').at(-1),['proyecto',{n:7,enlaza:'2'}]);
});

test('En «Actividad» salen sus correos y lo que LIV ha cambiado, como texto',async()=>{
  const fila=FILA(7,'Torre Sur'),v=abre(d=>d.cual==='proyectos'?OBRAS([fila],FICHA(fila,{correos:[{n:4,carpeta:'INBOX',asunto:'<b>Dudas</b>',quien:'Luis Ortega',cuando:'ayer'}],
    cambios:[{id:'x',donde:'Planta.dwg',que:'Centrar el plano',cuando:'Hoy, 10:00',dice:'Hecho y comprobado.',color:'bien'}]})):null);
  v.E.pon('proyectos');await v.espera();
  assert.equal(v.ids.caCorreos.children[0].textContent,'<b>Dudas</b>Luis Ortega · ayer');
  assert.deepEqual([v.ids.caCambios.children[0].className,v.ids.caCambios.children[0].textContent],['ca-cambio bien','Centrar el planoPlanta.dwg · Hoy, 10:00Hecho y comprobado.']);
  v.ids.caCorreos.children[0].children[0].onclick();await v.espera();
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',abre:4,carpeta:'INBOX',ya:true});
});

test('Uno que solo está en Monday se ve con su avance, sus etapas y sus tareas, y se trae con un clic',async()=>{
  const v=abre(()=>OBRAS([DE_MONDAY],FICHA_M,{origen:'Master Proyectos'}),()=>null,{proyecto:()=>OBRAS([{...DE_MONDAY,n:7}],{...FICHA_M,n:7,solo_monday:false},{vez:1})});
  v.E.pon('proyectos');await v.espera();
  assert.deepEqual(listaObras(v),[[['Torre Sur','Talca'],'Cálculo','56 %','']]);
  assert.equal(v.ids.caOrigen.textContent,'De LIV y de Monday · Master Proyectos');
  assert.match(v.ids.caPrevia.textContent,/Pendiente · 4<b>Cargas<\/b>En curso · Ana Ruiz/);
  assert.ok(!v.ids.caPrevia.etiquetas.includes('script'));
  v.ids.obras.children[0].onclick();
  const etapas=v.ids.caAvance.children.find(k=>k.className==='ca-etapas');
  assert.deepEqual(etapas.children.map(li=>[li.className,li.textContent]),[['ca-hecha','Análisis4 tareas'],['ca-esta','Cálculo1 de 3'],['','Entrega0 de 2']]);
  // Aquí no está apuntado: no se le ponen tareas, notas ni carpeta hasta traerlo.
  for(const id of ['obraTareaNueva','obraNotaNueva','obraEdita','obraGenteMas','obraCarpetaHacer'])assert.equal(v.ids[id].hidden,true,id);
  assert.equal(v.ids.caTrae.hidden,false);
  assert.match(v.ids.caAlli.textContent,/Cargas.*y 3 más en su tablero/);
  await v.ids.caTraelo.onclick();await v.espera();
  assert.deepEqual(plano(v.hecho)[0],['proyecto',{trae:'m1'}]);
  assert.deepEqual([v.ids.caTrae.hidden,v.ids.obraTareaNueva.hidden,v.ids.obraEdita.hidden],[true,false,false]);
});

test('En la ficha de un proyecto sale lo acordado y aprobado en sus reuniones, y un clic abre su acta',async()=>{
  const malo='<img src=x>', acordado=[{que:'Mandar planos',quien:'Luis Ortega',dia:'vie 8 ene',clase:'pendiente',como:'va',tarde:true,reunion:3,en:'Obra',del:'mar 22 dic'},
    {que:malo,quien:'',dia:'',clase:'acuerdo',como:'',tarde:false,reunion:3,en:'Obra',del:'mar 22 dic'}];
  let trae=acordado;
  const v=abre(()=>OBRAS([HOSPITAL],FICHA(HOSPITAL,{acordado:trae})));
  v.E.pon('proyectos');await v.espera();
  assert.deepEqual(v.ids.caAcordado.children.map(li=>li.textContent),['Mandar planosLuis Ortega · vie 8 ene · vencidaObra · mar 22 dic',malo+'Obra · mar 22 dic']);
  assert.deepEqual([v.ids.caAcordadoCuenta.textContent,v.ids.caAcordado.children[0].children[0].children[1].className],['2','tarde']);
  v.ids.caAcordado.children[0].children[0].onclick();await v.espera();
  assert.equal(v.E.cual(),'reuniones');
  trae=[];v.E.pon('proyectos');await v.espera();
  assert.match(v.ids.caAcordado.textContent,/^Nada todavía/);
});

test('Las finanzas se piden al abrir su hoja y no antes, se dicen tal como vienen, y no se quedan las de otro',async()=>{
  const F={falta:'',sin_nada:[],mal:['Caja'],buscado:['P-1'],tableros:[{id:'9',n:'Pagos',filas:[{id:'71',nombre:'Anticipo',estados:[{n:'Estado',t:'Pagado',color:'#00c875'}],cifras:[['Monto Bruto','5355000'],['Nota','12,5 %']]}]}]};
  let mal=null;
  const v=abre(d=>d.finanzas?mal||F:OBRAS([DE_MONDAY,NAVE],d.n===2?FICHA(NAVE):FICHA_M)), abreHoja=x=>v.ids.caHojas.children.find(b=>b.dataset.hoja===x).onclick();
  v.E.pon('proyectos');await v.espera();
  v.ids.obras.children[0].onclick();
  assert.equal(v.pedido.length,1);
  abreHoja('finanzas');
  assert.match(v.ids.caDinero.textContent,/Mirando sus renglones/);
  await v.espera();
  assert.deepEqual(v.pedido.at(-1),{cual:'proyectos',finanzas:'m1'});
  assert.match(v.ids.caDinero.textContent,/PagosAnticipoPagadoMonto Bruto5\.355\.000Nota12,5 %No he podido mirar: Caja\./);
  abreHoja('resumen');abreHoja('finanzas');
  assert.equal(v.pedido.length,2,'ya mirado, no se vuelve a pedir');
  v.ids.obraVuelve.onclick();
  v.ids.obras.children[1].onclick();await v.espera();
  assert.deepEqual([v.ids.caDinero.children.length,hojas(v).caResumen,v.ids.caHojas.children.find(b=>b.dataset.hoja==='finanzas').hidden],[0,true,true],'uno que no está en Monday no tiene esa hoja');
  mal=new Error('Monday no contesta. [MONDAY_RED]');
  v.ids.obras.children[0].onclick();await v.espera();
  v.ids.obras.children[0].onclick();abreHoja('finanzas');await v.espera();
  assert.equal(v.ids.caDinero.textContent,'PagosAnticipoPagadoMonto Bruto5.355.000Nota12,5 %No he podido mirar: Caja.Tal como está en Monday ahora. Yo no sumo ni calculo nada aquí.Volver a mirar');
  v.ids.caDinero.children.at(-1).onclick();await v.espera();
  assert.equal(v.ids.caDinero.textContent,'Monday no contesta.');
});


test('La entrega se dice entera: cuánto falta, si ya pasó, y sin alarma en lo que no está en marcha',async()=>{
  const casos=[
    [{dias:81},'Entrega el lunes 15 de marzo de 2027 · en 81 días',false,false],
    [{dias:5},'Entrega el lunes 15 de marzo de 2027 · en 5 días',false,true],
    [{dias:1},'Entrega el lunes 15 de marzo de 2027 · mañana',false,true],
    [{dias:0},'Entrega el lunes 15 de marzo de 2027 · hoy',false,true],
    [{dias:-1},'La entrega era el lunes 15 de marzo de 2027 · ayer',true,false],
    [{dias:-9},'La entrega era el lunes 15 de marzo de 2027 · hace 9 días',true,false],
    [{dias:-9,estado:'pausa',estado_dice:'en pausa'},'La entrega era el lunes 15 de marzo de 2027 · hace 9 días',false,false],
    [{dias:-9,estado:'cerrado',estado_dice:'cerrado'},'Se entregaba el lunes 15 de marzo de 2027.',false,false],
    [{entrega:'',dias:null},'Sin fecha de entrega.',false,false]];
  for(const [mas,dice,tarde,pronto] of casos){
    const v=abre(()=>OBRAS([HOSPITAL],FICHA({...HOSPITAL,...mas})));
    v.E.pon('proyectos');await v.espera();
    const e=v.ids.obraEntrega;
    assert.deepEqual([e.textContent,e.classList.contains('tarde'),e.classList.contains('pronto')],[dice,tarde,pronto],JSON.stringify(mas));
  }
  // En la lista, el plazo de uno en marcha que ya pasó va marcado.
  const v=abre(()=>OBRAS([{...NAVE,dias:-2,plazo:'hace 2 días'},{...HOSPITAL,dias:-2,estado:'pausa',estado_dice:'en pausa'}]));
  v.E.pon('proyectos');await v.espera();
  assert.deepEqual(v.ids.obras.children.map(li=>li.children[3].className),['ca-entrega tarde','ca-entrega']);
  // Sin código ni cliente apuntado, no hace falta el renglón de en medio.
  const w=abre(()=>OBRAS([{...HOSPITAL,cliente:'',codigo:'',vencidas:0}]));
  w.E.pon('proyectos');await w.espera();
  assert.deepEqual(listaObras(w),[[['Hospital de Talca','2 pendientes'],'','','15 mar 2027']]);
});

test('Los botones de la ficha dicen la frase o la dejan empezada con el nombre del proyecto, y una cita abre su ficha',async()=>{
  const v=abre(()=>OBRAS([HOSPITAL],FICHA(HOSPITAL,{citas:[{n:3,titulo:'Reunión de obra',dia:'2026-12-28',hora:'',lugar:'',cuando:'lun 28',dicho:''}]})));
  v.E.pon('proyectos');await v.espera();
  v.ids.obraCuenta.onclick();v.ids.obraCorreos.onclick();v.ids.obraCita.onclick();
  v.ids.obraCitas.children[0].onclick();
  v.ids.obraCitas.children[0].onkeydown({key:'Enter'});
  v.ids.obraCitas.children[0].onkeydown({key:'a'});
  assert.deepEqual(v.hecho,[['di','¿Cómo va el proyecto «Hospital de Talca»?'],['di','Busca en mi correo lo último sobre «Hospital de Talca»'],
                            ['escribe','Apunta una reunión de Hospital de Talca el '],['cita',3],['cita',3]]);
  assert.deepEqual(filas(v.ids.obraCitas),[['lun 28','Reunión de obra']]);
  assert.match(v.ids.obraCitas.children[0].title,/clic: abrirla$/);
});

test('La pestaña de proyectos cuenta los que piden que se les mire',()=>{
  const v=abre();
  assert.equal(v.ids.cProyectos.hidden,true);
  v.E.pinta({proyectos:{activos:3,atencion:2}});
  assert.deepEqual([v.ids.cProyectos.textContent,v.ids.cProyectos.hidden],['2',false]);
  v.E.pinta({proyectos:{activos:3,atencion:0}});
  assert.deepEqual([v.ids.cProyectos.textContent,v.ids.cProyectos.hidden],['',true]);
  v.E.pinta({});
  assert.equal(v.ids.cProyectos.hidden,true);
});

test('Una lista de proyectos que no llega, o que llega rara, deja el panel como estaba; y una vieja no pisa lo guardado',async()=>{
  let que=OBRAS();
  const v=abre(()=>que);
  v.E.pon('proyectos');await v.espera();
  for(const rara of [new Error('sin red'),null,{},{proyectos:'no'}]){
    que=rara;
    v.E.paso({tema:'proyectos'});await v.espera();
    assert.deepEqual([v.ids.obras.children.length,v.ids.obraNombre.textContent],[2,'Hospital de Talca'],String(rara));
  }
  // La lista se pide; antes de que conteste, se apunta una nota. La respuesta vieja llega después: no cuenta.
  const sueltas=[];
  let primera=true;
  const con=FICHA(HOSPITAL,{bitacora:[{k:1,cuando:'hoy 18:00',texto:'Nueva.'}],notas:1});
  const w=abre(()=>{if(primera){primera=false;return OBRAS()}return new Promise(r=>sueltas.push(r))},()=>null,{proyecto:()=>OBRAS([NAVE,HOSPITAL],con)});
  w.E.pon('proyectos');await w.espera();
  w.E.paso({tema:'proyectos'});                                   // se pide otra vez, y tarda
  w.ids.obraNotaTexto.value='Nueva.';
  await w.ids.obraNotaNueva.onsubmit(sinMas);
  assert.equal(w.ids.obraNotas.children.length,1);
  sueltas.shift()(OBRAS());await w.espera();                       // la respuesta vieja, por fin
  assert.equal(w.ids.obraNotas.children[0].children[1].textContent,'Nueva.','la nota sigue en la ficha');
  // Y al revés: si la lista se pide con un guardado a medias, al acabar se vuelve a pedir como ha quedado todo.
  const guardados=[];
  const x=abre(()=>OBRAS(),()=>null,{proyecto:()=>new Promise(r=>guardados.push(r))});
  x.E.pon('proyectos');await x.espera();
  x.ids.obraNotaTexto.value='A medias.';
  x.ids.obraNotaNueva.onsubmit(sinMas);await x.espera();
  x.E.paso({tema:'proyectos'});await x.espera();
  assert.equal(x.pedido.length,2);
  guardados.shift()(OBRAS([NAVE,HOSPITAL],con));await x.espera();await x.espera();
  assert.equal(x.pedido.length,3,'se cruzaron: se pide otra vez, ya con todo hecho');
});

// ───── Las carpetas, y escribir un correo ─────
const PLANOS={n:2,de:'Luis Ortega <luis@acme.test>',responde:{a:'Luis Ortega <luis@acme.test>',todos:'marta@andes.test',asunto:'Re: Planos'}};
test('Recibidos, Enviados y Borradores se eligen con un clic, y la que se ve queda marcada',async()=>{
  const v=abre(d=>({cuenta:CUENTA,abierto:null,lista:d.sitio==='enviados'
    ?LISTA([CORREO(5,'Luis Ortega','Presupuesto')],{carpeta:'Enviados',sitio:'enviados',suyos:true,entrada:false}):LISTA([CORREO(2,'Juan Pérez','Hola')],{sitio:'entrada'})}));
  v.E.pon('correo');await v.espera();
  const [recibidos,enviados]=v.ids.correoSitios.children;
  assert.deepEqual([v.ids.correoSitios.hidden,v.ids.correoEscribe.hidden,recibidos.attrs['aria-pressed']],[false,false,'true']);
  enviados.onclick();await v.espera();
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',sitio:'enviados'});
  assert.deepEqual([recibidos.attrs['aria-pressed'],enviados.attrs['aria-pressed'],v.ids.correoCarpeta.textContent],['false','true','Enviados']);
  assert.match(v.ids.correos.textContent,/Para Luis OrtegaPresupuesto/,'en lo enviado importa a quién fue');
  v.ids.correoRefresca.onclick();
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',refresca:true,sitio:'enviados'},'actualizar no saca de la carpeta');
});

test('Si hay más correos se piden de veinticinco en veinticinco; en una búsqueda, no',async()=>{
  let busca=false;
  const v=abre(()=>({cuenta:CUENTA,abierto:null,lista:LISTA([CORREO(2,'Juan','Hola'),CORREO(1,'Ana','Adiós')],{sitio:'entrada',hay_mas:true,busca})}));
  v.E.pon('correo');await v.espera();
  const fila=v.ids.correos.children.at(-1);
  assert.equal(fila.textContent,'Ver más correos');
  fila.children[0].onclick();
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',sitio:'entrada',cuantos:27});
  busca=true;v.ids.correoRefresca.onclick();await v.espera();
  assert.equal(v.ids.correos.children.length,2);
});

test('Contestar desde una tarjeta pone el texto y dice qué se ha adjuntado',async()=>{
  const v=abre(d=>({cuenta:CUENTA,lista:LISTA([CORREO(2,'Luis Ortega','Planos')],{sitio:'entrada'}),abierto:d.abre?ABIERTO(PLANOS):null}));
  assert.equal(await v.E.responde({n:2,carpeta:'Bandeja de entrada',texto:'Hola Luis:',dice:'También adjunté «CL-03_RevC.pdf».'}),true);
  assert.deepEqual([v.ids.rPara.value,v.ids.rTexto.textContent,v.ids.rDice.textContent,v.ids.rDice.hidden],['Luis Ortega <luis@acme.test>','Hola Luis:','También adjunté «CL-03_RevC.pdf».',false]);
});
test('Responder abre la hoja con a quién y el asunto puestos; al enviar se dice y no pasa por LIV',async()=>{
  const v=abre(d=>({cuenta:CUENTA,lista:LISTA([CORREO(2,'Luis Ortega','Planos')],{sitio:'entrada'}),abierto:d.abre?ABIERTO(PLANOS):null}));
  v.E.pon('correo');await v.espera();
  v.ids.correos.children[0].onclick();await v.espera();
  const boton=t=>v.ids.abierto.children.at(-1).children.find(b=>b.textContent===t);
  boton('Responder a todos').onclick();
  assert.deepEqual([v.ids.redacta.hidden,v.ids.abierto.hidden,v.ids.rTitulo.textContent],[false,true,'Responder']);
  assert.deepEqual([v.ids.rPara.value,v.ids.rCc.value,v.ids.rAsunto.value],['Luis Ortega <luis@acme.test>','marta@andes.test','Re: Planos']);
  v.ids.rTexto.textContent='Recibido.';
  v.ids.redacta.onsubmit({preventDefault(){}});await v.espera();await v.espera();
  const {envio}=v.hecho.at(-1)[1];
  assert.ok(envio,'cada envío lleva su marca');
  assert.deepEqual(v.hecho.at(-1),['envia',{envio,para:'Luis Ortega <luis@acme.test>',cc:'marta@andes.test',asunto:'Re: Planos',texto:'Recibido.',
    responde_a:2,carpeta:'Bandeja de entrada',cita:true}]);
  assert.deepEqual([v.ids.redacta.hidden,v.ids.abierto.hidden],[true,false]);
  assert.match(v.ids.abierto.children[0].textContent,/^Enviado a luis@acme\.test/);
  assert.ok(!v.hecho.some(h=>h[0]==='di'||h[0]==='escribe'));
});

test('Lo que se está escribiendo no se pierde al mirar otro correo, ni lo pisa empezar otro',async()=>{
  const v=abre(d=>({cuenta:CUENTA,lista:LISTA([CORREO(2,'Luis Ortega','Planos')],{sitio:'entrada'}),abierto:d.abre?ABIERTO(PLANOS):null}));
  v.E.pon('correo');await v.espera();
  v.ids.correoEscribe.onclick();
  v.ids.rPara.value='ana@acme.test';v.ids.rTexto.textContent='A medias';
  v.ids.correos.children[0].onclick();await v.espera();
  assert.deepEqual([v.ids.redacta.hidden,v.ids.correoEscribe.textContent],[true,'Seguir escribiendo']);
  v.ids.abierto.children.at(-1).children[0].onclick();                 // «Responder», con otro a medias
  assert.deepEqual([v.ids.redacta.hidden,v.ids.rTexto.textContent,v.ids.rPara.value],[false,'A medias','ana@acme.test']);
  assert.match(v.ids.rDice.textContent,/a medias/);
});

test('Un correo con formato se pinta con sus piezas; las imágenes de internet esperan a que se pidan',async()=>{
  const rico=[['p',['Hola ',['b',['Ana']]]],['img',[],{k:0,dice:''}],['img',[],{r:0,dice:'Campaña'}],['a',['pincha'],{k:0,va:'https://acme.test/x'}]];
  const v=abre(d=>({cuenta:CUENTA,lista:LISTA([CORREO(2,'Luis','Planos')],{sitio:'entrada'}),
    abierto:d.abre?ABIERTO({...PLANOS,rico,remotas:1,adjuntos:[],imagenes:[{k:0,nombre:'logo.png',ancho:200,alto:80,peso:'2 KB',adjunto:0,dentro:true}]}):null}));
  v.E.pon('correo');await v.espera();
  v.ids.correos.children[0].onclick();for(let i=0;i<4;i++)await v.espera();
  const parte=c=>v.ids.abierto.children.find(k=>k.className.split(' ')[0]===c);
  assert.equal(parte('fotos'),undefined,'la que va en el texto no se repite arriba');
  const [p,logo,campana,enlace]=parte('mensaje').children;
  assert.deepEqual([p.textContent,p.children[1].tag,logo.src,campana.src],['Hola Ana','b','blob:foto-0',undefined]);
  assert.ok(!v.hecho.some(h=>h[0]==='remota'),'pedirla avisa a quien lo mandó');
  enlace.onclick();
  assert.deepEqual(v.hecho.at(-1),['enlace',{n:2,carpeta:'Bandeja de entrada',k:0}]);
  assert.equal(enlace.attrs.href,undefined);
  parte('remotas').children[1].onclick();for(let i=0;i<4;i++)await v.espera();
  assert.deepEqual(v.hecho.filter(h=>h[0]==='remota'),[['remota',{n:2,carpeta:'Bandeja de entrada',k:0}]]);
  assert.deepEqual([parte('remotas'),parte('mensaje').children[2].src],[undefined,'blob:web-0']);
  parte('mas').onclick();
  assert.deepEqual([parte('mensaje'),parte('carta-texto').textContent],[undefined,'Hola Ana:\n\n¿El jueves a las 10?']);
});

test('Un borrador se sigue escribiendo en la hoja, y se avisa de que el de antes sigue ahí',async()=>{
  const v=abre(d=>({cuenta:CUENTA,lista:LISTA([CORREO(4,'Marta','Visita')],{carpeta:'Borradores',sitio:'borradores',suyos:true}),
    abierto:d.abre?ABIERTO({n:4,carpeta:'Borradores',asunto:'Visita',texto:'El jueves',responde:{a:'marta@andes.test',todos:'',asunto:'Re: Visita'},adjuntos:[]}):null}));
  v.E.pon('correo');await v.espera();
  v.ids.correos.children[0].onclick();await v.espera();
  v.ids.abierto.children.at(-1).children[0].onclick();
  assert.deepEqual([v.ids.rPara.value,v.ids.rAsunto.value,v.ids.rTexto.textContent,v.ids.rTitulo.textContent],['marta@andes.test','Visita','El jueves','Correo nuevo']);
  assert.match(v.ids.rDice.textContent,/sigue en tu carpeta de Borradores/);
});
""
test('La primera vez trae las otras carpetas por detrás, y al volver a una ya vista sale al momento',async()=>{
  let suelta=null;
  const v=abre(d=>{
    const r={cuenta:CUENTA,abierto:null,lista:d.sitio==='enviados'?LISTA([CORREO(5,'Luis Ortega','Presupuesto')],{sitio:'enviados',titulo:'Enviados',entrada:false})
      :LISTA([CORREO(2,'Juan Pérez','Hola')],{sitio:'entrada',titulo:'Recibidos'})};
    return suelta===null?r:new Promise(ok=>{suelta=()=>ok(r)})});
  v.E.pon('correo');await v.espera();await v.espera();
  assert.deepEqual(v.antes,['enviados','borradores']);
  const [recibidos,enviados]=v.ids.correoSitios.children;
  enviados.onclick();await v.espera();
  suelta=()=>{};
  recibidos.onclick();                                         // el servidor aún no ha contestado
  assert.equal(recibidos.attrs['aria-pressed'],'true');
  assert.match(v.ids.correos.textContent,/Juan Pérez/);
  suelta();
});

// ───── El marco: el buscador, la frase de su columna y la agenda por horas ─────
const escribe=async(v,texto)=>{v.ids.busca.value=texto;v.ids.busca.oninput();v.pasaTiempo();await v.espera();await v.espera()};
const teclea=(v,key)=>v.ids.busca.onkeydown({key,preventDefault(){},stopPropagation(){}});
test('El buscador mira en este PC: preguntar a LIV va primero, y con las flechas se elige lo encontrado',async()=>{
  const v=abre(d=>d.cual==='busca'?{hay:[{que:'proyecto',n:3,t:'Torre Norte',d:'P-012'},{que:'tarea',n:9,t:'Medir <b>tiro</b>',d:''}]}:null);
  await escribe(v,'tor');
  assert.deepEqual(v.pedido.at(-1),{cual:'busca',texto:'tor'});
  assert.deepEqual(v.ids.hallado.children.map(l=>l.children[1].textContent),['Preguntar a LIV','Torre Norte','Medir <b>tiro</b>']);
  assert.ok(!v.ids.hallado.etiquetas.slice(0).includes('#html'));
  teclea(v,'ArrowDown');
  v.ids.buscador.onsubmit({preventDefault(){}});
  assert.equal(v.E.cual(),'proyectos');
  assert.equal(v.ids.busca.value,'');
  assert.equal(v.ids.hallado.hidden,true);
  assert.equal(v.hecho.filter(h=>h[0]==='di').length,0,'abrir algo no gasta');
});
test('Intro sin elegir nada se lo pregunta a LIV, y Esc cierra el buscador sin salir del panel',async()=>{
  const v=abre(()=>({hay:[]}));
  v.E.pon('contactos');
  await escribe(v,'cómo va la nave');
  teclea(v,'Escape');
  assert.equal(v.ids.busca.value,'');
  assert.equal(v.E.cual(),'contactos');
  await escribe(v,'cómo va la nave');
  v.ids.buscador.onsubmit({preventDefault(){}});
  assert.deepEqual(v.hecho.filter(h=>h[0]==='di'),[['di','cómo va la nave']]);
});
test('Una búsqueda que llega tarde no pisa la de ahora',async()=>{
  const sueltas=[], v=abre(d=>d.cual==='busca'?new Promise(r=>sueltas.push([d.texto,r])):null);
  await escribe(v,'to');await escribe(v,'torre');
  sueltas[1][1]({hay:[{que:'tablero',n:'7',t:'La de ahora',d:''}]});await v.espera();await v.espera();
  sueltas[0][1]({hay:[{que:'tablero',n:'8',t:'La vieja',d:''}]});await v.espera();await v.espera();
  assert.deepEqual(v.ids.hallado.children.map(l=>l.children[1].textContent),['Preguntar a LIV','La de ahora']);
});
test('La frase de su columna sale de lo que ya se sabe, y su clic no pasa por LIV',()=>{
  const v=abre();
  v.E.pon('agenda');
  v.E.pinta({agenda:[],tareas:{pendientes:[],total:2,vencidas:2,hoy:0},proyectos:{activos:2,atencion:0,proxima:{dia:'2099-03-05',nombre:'Nave Hidrotec',n:4,monday:'',tablero:''}}});
  assert.equal(v.ids.apunteDice.textContent,'Tienes 2 tareas vencidas.');
  v.E.pon('proyectos');
  assert.match(v.ids.apunteDice.textContent,/«Nave Hidrotec», el 5 de marzo/);
  v.ids.apunteHaz.onclick();
  assert.equal(v.hecho.filter(h=>h[0]==='di').length,0);
  v.E.pon('ella');
  assert.equal(v.ids.apunte.hidden,true);
});
test('Lo que no tiene pestaña marca la del sitio donde vive',()=>{
  const v=abre();
  v.E.pon('cuaderno');assert.equal(v.pestana('proyectos').attrs['aria-pressed'],'true');
  v.E.pon('conexiones');assert.equal(v.pestana('pc').attrs['aria-pressed'],'true');
  assert.equal(v.pestana('proyectos').attrs['aria-pressed'],'false');
});
const SEMANA=()=>({lunes:'2026-12-28',hoy:'2026-12-28',dias:{'2026-12-28':[CITA(1,'Coordinación','10:00',{fin:'11:30'}),CITA(2,'Llamada','11:00',{fin:'12:00'}),CITA(3,'<i>Feria</i>')],
  '2026-12-29':[],'2026-12-30':[],'2026-12-31':[],'2027-01-01':[],'2027-01-02':[],'2027-01-03':[]},
  tareas:{'2026-12-29':[{n:8,texto:'Medir',hora:'07:30',prioridad:'alta'}]},entregas:[{dia:'2026-12-30',nombre:'Torre Norte',n:4,monday:'',tablero:''}],mio:null});
const dentro=(e,clase)=>e.children.flatMap(k=>[...(String(k.className).split(' ').includes(clase)?[k]:[]),...dentro(k,clase)]);
test('La agenda por semanas pone cada cosa en su día y a su hora, y lo que se pisa, al lado',async()=>{
  const v=abre(d=>d.cual==='semana'?SEMANA():MES(),undefined,{agenda:'semana'});
  v.E.pon('agenda');await v.espera();await v.espera();
  const r=v.ids.semanaRejilla;
  assert.equal(dentro(r,'sem-dia').length,5,'el fin de semana, solo si tiene algo');
  const citas=dentro(r,'cita').filter(b=>b.style.width);
  assert.deepEqual(citas.map(b=>[b.style.left,b.style.width]),[['0%','50%'],['50%','50%']]);
  assert.equal(citas[0].style.top,3/11*100+'%','de 7 a 18: las 10 son la cuarta hora');
  assert.equal(r.etiquetas.includes('i')&&!dentro(r,'sem-ahora').length,false,'lo que dice una cita no crea nada');
  dentro(r,'hacer-ya')[0].onclick();assert.deepEqual(v.hecho.at(-1),['ve-tarea',8]);
  dentro(r,'entrega')[0].onclick();assert.equal(v.E.cual(),'proyectos');
  assert.equal(v.ids.mesNombre.textContent,'28 dic – 1 ene 2027');
});
test('De semana a mes se cambia con un clic y se recuerda',async()=>{
  const v=abre(d=>d.cual==='semana'?SEMANA():MES(),undefined,{agenda:'semana'});
  v.E.pon('agenda');await v.espera();
  assert.equal(v.ids.calendario.hidden,true);
  v.ids.agendaVistas.children[1].onclick();
  assert.equal(v.ids.calendario.hidden,false);
  assert.equal(v.ids.semanaRejilla.hidden,true);
  assert.deepEqual(v.hecho.filter(h=>h[0]==='recuerda'),[['recuerda','mes']]);
});

// ───── Los archivos ─────
const ARCHIVO=(id,nombre,mas={})=>({id,nombre,donde:'Descargas',cuando:Date.now()/1000-60,proyecto:0,favorito:false,...mas});
function ESTANTE(mas={}){return {archivos:[ARCHIVO('a1','Despiece.png'),ARCHIVO('a2','CL-03_Rev01.pdf',{donde:'Hospital de Talca / Planos',proyecto:1,favorito:true})],mas:0,completo:true,
  proyectos:[{n:1,nombre:'Hospital de Talca',carpeta:'P-010 Hospital',hay:1}],sin_carpeta:[{n:2,nombre:'Nave Hidrotec'}],carpetas:[{que:'descargas',nombre:'Descargas'}],favoritos:1,monday:true,...mas}}
const DETALLE=(mas={})=>({id:'a1',nombre:'Despiece.png',donde:'Descargas',fecha:'27/12/2026 22:27',peso:'1,2 MB',revision:'',otras:[],nueva:null,proyecto:null,abre:true,favorito:false,vista:'foto',texto:'',porque:'',...mas});
const todoTexto=e=>e.textContent;
const botones=e=>[...(e.tag==='button'?[e]:[]),...e.children.flatMap(botones)];
const elBoton=(e,t)=>botones(e).find(b=>b.textContent===t);

const conArchivos=({escena,...piezas})=>abre(escena||(()=>null),()=>null,piezas);

test('El panel de archivos enseña lo último, filtra y no pide dos veces por letra',async()=>{
  const v=abre();
  v.E.pon('archivos');await v.espera();await v.espera();
  assert.deepEqual(v.ids.archivos.children.map(li=>[li.children[0].textContent,li.children[1].children[0].textContent,li.children[1].children[1].textContent]),
    [['PNG','Despiece.png','Descargas'],['PDF','CL-03_Rev01.pdf','Hospital de Talca / Planos']]);
  assert.equal(v.ids.fiFondo.hidden,true);
  const antes=v.hecho.filter(h=>h[0]==='archivos').length;
  for(const t of ['c','cl','cl-']){v.ids.fiBusca.value=t;v.ids.fiBusca.oninput()}
  assert.equal(v.hecho.filter(h=>h[0]==='archivos').length,antes,'se espera a que dejes de escribir');
  v.pasaTiempo();await v.espera();await v.espera();
  assert.deepEqual(v.hecho.filter(h=>h[0]==='archivos').slice(antes).map(h=>h[1].busca),['cl-']);
  assert.equal(v.ids.fiFondo.hidden,false,'y se puede buscar más a fondo');
  v.ids.fiFondo.onclick();await v.espera();
  assert.equal(v.hecho.filter(h=>h[0]==='archivos').at(-1)[1].fondo,true);
  v.ids.fiVer.children[1].onclick();await v.espera();await v.espera();
  assert.equal(v.ids.fiProyecto.hidden,false);
});

test('Un clic abre el archivo por dentro con su vista previa, sus páginas y su tamaño; los nombres entran como texto',async()=>{
  const malo='<img src=x onerror=alert(1)>.pdf';
  const v=conArchivos({archivos:d=>d.hace==='ficha'?DETALLE({id:d.id,nombre:malo}):null,vista:(id,n)=>({url:'blob:'+n,paginas:3})});
  v.E.pon('archivos');await v.espera();await v.espera();
  v.ids.archivos.children[0].onclick();
  for(let i=0;i<4;i++)await v.espera();
  assert.deepEqual([v.ids.fiLista.hidden,v.ids.fiUno.hidden,v.ids.fiNombre.textContent],[true,false,malo]);
  assert.deepEqual([v.ids.fiFoto.hidden,v.ids.fiFoto.src,v.ids.fiHoja.textContent,v.ids.fiAtras.disabled],[false,'blob:1','1 de 3',true]);
  v.ids.fiAlante.onclick();await v.espera();await v.espera();
  assert.deepEqual([v.ids.fiFoto.src,v.ids.fiHoja.textContent],['blob:2','2 de 3']);
  v.ids.fiMas.onclick();
  assert.deepEqual([v.ids.fiZoom.textContent,v.ids.fiFoto.style.width],['150 %','150%']);
  v.ids.fiVuelve.onclick();
  assert.equal(v.ids.fiLista.hidden,false);
});

test('Si no hay vista previa se dice por qué, y el archivo se puede abrir igual',async()=>{
  const v=conArchivos({archivos:d=>d.hace==='ficha'?DETALLE():d.hace==='abre'?{dice:'Abierto Despiece.png.'}:null,vista:()=>Error('Windows no tiene vista previa de este archivo. [VISTA_NADA]')});
  v.E.pon('archivos');await v.espera();await v.espera();
  v.ids.archivos.children[0].onclick();
  for(let i=0;i<4;i++)await v.espera();
  assert.deepEqual([v.ids.fiFoto.hidden,v.ids.fiNada.textContent,v.ids.fiAbre.hidden],[true,'Windows no tiene vista previa de este archivo.',false]);
  v.ids.fiAbre.onclick();await v.espera();await v.espera();
  assert.match(todoTexto(v.ids.fiDetalle),/Abierto Despiece\.png/);
});

test('La revisión sale del nombre: avisa de la más nueva, y un clic va a ella',async()=>{
  const v=conArchivos({archivos:d=>d.hace!=='ficha'?null:d.id==='a3'?DETALLE({id:'a3',nombre:'CL-03_Rev02.pdf',revision:'2'})
    :DETALLE({id:'a2',nombre:'CL-03_Rev01.pdf',revision:'1',nueva:{id:'a3',nombre:'CL-03_Rev02.pdf'},otras:[{id:'a3',nombre:'CL-03_Rev02.pdf',donde:'Planos',rev:'2'}],proyecto:{n:1,nombre:'Hospital de Talca'}})});
  v.E.pon('archivos');await v.espera();await v.espera();
  v.ids.archivos.children[1].onclick();
  for(let i=0;i<4;i++)await v.espera();
  assert.match(todoTexto(v.ids.fiDetalle),/Revisión en el nombre1Hay una más nuevaOtras revisionesCL-03_Rev02\.pdf/);
  elBoton(v.ids.fiDetalle,'CL-03_Rev02.pdf').onclick();
  for(let i=0;i<4;i++)await v.espera();
  assert.equal(v.ids.fiNombre.textContent,'CL-03_Rev02.pdf');
  assert.match(todoTexto(v.ids.fiDetalle),/Vigencia sin confirmar/);
});

test('Subir a Monday enseña antes el plan, y no sube hasta el segundo clic',async()=>{
  const v=conArchivos({archivos:d=>d.hace==='ficha'?DETALLE():d.hace==='monday'?(d.hazlo?{dice:'Subido.'}:{plan:'Tablero: «Torre Norte»'}):null,
    escena:d=>d.cual==='busca'?{hay:[{que:'monday',n:'71',tablero:'1',t:'Memoria de cálculo',d:'Torre Norte'}]}:null});
  v.E.pon('archivos');await v.espera();await v.espera();
  v.ids.archivos.children[0].onclick();
  for(let i=0;i<4;i++)await v.espera();
  elBoton(v.ids.fiDetalle,'Subir a una tarea de Monday').onclick();
  const busca=e=>e.tag==='input'?e:e.children.map(busca).find(Boolean), campo=busca(v.ids.fiDetalle);
  campo.value='memoria';campo.oninput();v.pasaTiempo();
  for(let i=0;i<4;i++)await v.espera();
  botones(v.ids.fiDetalle).find(b=>/Memoria de cálculo/.test(b.textContent)).onclick();
  for(let i=0;i<4;i++)await v.espera();
  assert.match(todoTexto(v.ids.fiDetalle),/Tablero: «Torre Norte»/);
  const monday=()=>v.hecho.filter(h=>h[0]==='archivos'&&h[1].hace==='monday').map(h=>h[1]);
  assert.deepEqual(monday(),[{id:'a1',hace:'monday',tablero:'1',tarea:'71'}]);
  elBoton(v.ids.fiDetalle,'Subirlo').onclick();
  for(let i=0;i<4;i++)await v.espera();
  assert.equal(monday()[1].hazlo,true);
  assert.match(todoTexto(v.ids.fiDetalle),/Subido\./);
});

test('Elegir un proyecto antes de abrir su pestaña manda sobre el último que tocó LIV',async()=>{
  const v=abre(()=>null,()=>null,{});
  v.E.pon('archivos');await v.espera();await v.espera();
  v.ids.fiVincula.onclick();
  assert.equal(v.ids.fiSinCaja.hidden,false);
  botones(v.ids.fiSin)[0].onclick();await v.espera();
  assert.deepEqual(v.pedido.filter(p=>p.cual==='proyectos').at(-1),{cual:'proyectos',n:2,visto:'clic'});
});

// ───── Tu PC ─────
const PROC=(exe,nombre,mem,mas={})=>({exe,nombre,cuantos:1,cpu:2,mem,gpu:0,ventanas:[],...mas});
function PROCESOS(mas={}){return {apps:[PROC('revit.exe','Autodesk Revit',5300,{ventanas:[{asa:'11',titulo:'Hospital.rvt - Revit'}],archivo:{id:'a9',nombre:'Hospital.rvt',donde:'Hospital'},gpu:3}),
  PROC('opera.exe','Opera',2150,{cuantos:9,cpu:7,ventanas:[{asa:'21',titulo:'Correo'},{asa:'22',titulo:'Planos'}]})],
  fondo:[PROC('msmpeng.exe','Antivirus de Windows',290)],mas:4,ver:true,con_gpu:true,midiendo:false,...mas}}
const filasDe=e=>e.children.map(li=>[li.children[0].children[0].textContent,li.children[1].textContent,li.children[2].textContent,li.children[4].textContent]);

test('Tu PC tiene tres vistas, y LIV dice en su columna lo que conviene de cada una',async()=>{
  const v=conArchivos({hayVoz:true});
  v.E.pon('pc');
  v.caja.LivEquipo.sistema({mem:{usada:13.4,total:15.6}});
  assert.equal(v.ids.tPc.dataset.ver,'resumen');
  assert.deepEqual([v.ids.apunteDice.textContent,v.ids.apunteHaz.textContent],['Estás usando el 86 % de la memoria.','Revisar procesos']);
  v.ids.apunteHaz.onclick();
  for(let i=0;i<4;i++)await v.espera();
  assert.equal(v.ids.tPc.dataset.ver,'procesos');
  assert.deepEqual([v.ids.apunteDice.textContent,v.ids.apunteHaz.textContent],['«Autodesk Revit» es lo que más memoria usa ahora.','Ver su ventana']);
  v.ids.apunteHaz.onclick();
  for(let i=0;i<4;i++)await v.espera();
  assert.deepEqual(v.hecho.filter(h=>h[0]==='procesos').at(-1),['procesos',{ve:'11'}]);
  v.ids.pcVer.children[2].onclick();
  assert.equal(v.ids.apunteHaz.textContent,'Probar voz');
  v.ids.apunteHaz.onclick();
  assert.deepEqual(v.hecho.at(-1),['prueba-voz']);
});

test('Los procesos: ordenados, con su uso, y al lado el elegido con sus ventanas y su archivo; no se cierra nada',async()=>{
  const v=conArchivos({});
  v.E.pon('pc');v.ids.pcVer.children[1].onclick();
  for(let i=0;i<4;i++)await v.espera();
  assert.deepEqual(filasDe(v.ids.pcApps),[['Autodesk Revit','2 %','5,2 GB','3 %'],['Opera','7 %','2,1 GB','0 %']]);
  assert.equal(v.ids.pcFondo.hidden,true);
  assert.equal(v.ids.pcFondoAbre.textContent,'Ver los procesos en segundo plano (5)');
  v.ids.pcOrden.children[0].onclick();
  assert.deepEqual(filasDe(v.ids.pcApps).map(f=>f[0]),['Opera','Autodesk Revit']);
  const uno=v.ids.pcUno;
  assert.match(todoTexto(uno),/Autodesk Revit.*En ejecución.*Hospital\.rvt - Revit.*Uso de memoria5,2 GB/);
  assert.deepEqual(botones(uno).map(b=>b.textContent),['Hospital.rvt - Revit','Ir a la ventana','Ver su archivo'],'ningún botón cierra programas');
  elBoton(uno,'Ver su archivo').onclick();
  assert.equal(v.E.cual(),'archivos');
  v.E.pon('pc');
  v.ids.pcBusca.value='opér';v.ids.pcBusca.oninput();
  assert.deepEqual(filasDe(v.ids.pcApps).map(f=>f[0]),['Opera']);
});

test('Sin permiso para mirar las ventanas salen todos juntos y se dice; sin datos de la gráfica, no se inventan',async()=>{
  const v=conArchivos({procesos:()=>PROCESOS({apps:[],fondo:[PROC('revit.exe','Autodesk Revit',5300,{gpu:null})],ver:false,con_gpu:false,mas:0})});
  v.E.pon('pc');v.ids.pcVer.children[1].onclick();
  for(let i=0;i<4;i++)await v.espera();
  assert.deepEqual([v.ids.pcFondo.hidden,filasDe(v.ids.pcFondo)],[false,[['Autodesk Revit','2 %','5,2 GB','']]]);
  assert.match(v.ids.pcDice.textContent,/No miro tus ventanas/);
  assert.equal(v.ids.pcLista.dataset.gpu,'no');
});

test('Los servicios dicen con qué funciona, y un clic lleva a su ajuste',()=>{
  const v=conArchivos({hayVoz:true});
  v.caja.LivEquipo.servicios([{t:'cerebro',v:'Auto'},{t:'oído',v:'ElevenLabs'},{t:'voz',v:'Kate · ElevenLabs'},{t:'internet',v:'sí'},{t:'equipo',v:'Intel · RTX',cpu:'Intel Core i5',grafica:'RTX 3060'}]);
  assert.deepEqual(v.ids.sentidos.children.map(li=>li.children.map(x=>x.textContent)),[['Asistente','Claude · Auto'],['Reconocimiento de voz','ElevenLabs'],['Internet','Conectado']]);
  assert.deepEqual([v.ids.pcVoz.textContent,v.ids.pcEscucha.hidden],['Kate · ElevenLabs',false]);
  v.ids.sentidos.children[0].onclick();v.ids.pcGasto.onclick();v.ids.pcCambiaVoz.onclick();
  assert.deepEqual(v.hecho,[['ajuste','clave'],['ajuste','gasto'],['ajuste','voz']]);
});

// ───── En un teléfono ─────
test('En un teléfono, tocar un correo lo abre en el sitio de la lista; cambiar de carpeta la devuelve',async()=>{
  const lista={sitio:'entrada',carpeta:'INBOX',correos:[{n:3,de:'Luis Ortega',asunto:'Dudas',momento:0,cuando:'ayer',nuevo:true}],total:1,sin_leer:1};
  const v=abre(p=>p.cual==='correo'?{cuenta:{puesta:true,direccion:'ana@prueba.test'},lista,abierto:null}:null,undefined,{celular:true});
  assert.equal(v.body.dataset.celular,'si');
  v.E.pon('correo');await v.espera();
  assert.equal(v.body.dataset.ficha,undefined);
  v.ids.correos.children[0].onclick();
  assert.equal(v.body.dataset.ficha,'correo');
  v.ids.correoSitios.children[1].onclick();
  assert.equal(v.body.dataset.ficha,undefined);
});

test('El botón derecho sobre un correo de la lista: lo abre y pulsa lo suyo',async()=>{
  const lista={sitio:'entrada',carpeta:'INBOX',correos:[{n:3,quien:'Luis Ortega',asunto:'Dudas',leido:true}],total:1,sin_leer:0}, cuenta={puesta:true,direccion:'ana@prueba.test'};
  const v=abre(p=>p.cual!=='correo'?null:p.abre?{cuenta,lista,abierto:{n:3,carpeta:'INBOX',de:'Luis Ortega',asunto:'Dudas',fecha:'ayer',texto:'Hola',contesta:{a:'luis@prueba.test',asunto:'RE: Dudas'}}}:{cuenta,lista,abierto:null});
  v.E.pon('correo');await v.espera();
  const son=v.ids.correos.children[0].opciones();
  assert.deepEqual(plano(son.map(o=>o&&o[0])),['Abrir','Responder','Reenviar','Crear tarea','Resumir con LIV',null,'Borrar']);
});

test('Borrar un correo: se va de la lista con un clic, y «Deshacer» lo devuelve',async()=>{
  const cuenta={puesta:true,direccion:'ana@prueba.test'}, uno={n:3,quien:'Luis Ortega',asunto:'Dudas',leido:true,id:'a',hilo:'a'}, dos={n:4,quien:'Luis Ortega',asunto:'Re: Dudas',leido:true,id:'b',a:'a',hilo:'a'};
  let hay=[dos,uno], falla=false;const pedidos=[], avisos=[];
  const v=abre(p=>p.cual==='correo'?{cuenta,lista:{sitio:'entrada',carpeta:'Bandeja de entrada',correos:hay,total:hay.length,sin_leer:0},abierto:null}:null);
  v.manos.borraCorreo=async p=>{pedidos.push(plano(p));if(falla)throw Object.assign(Error('El servidor de correo no ha aceptado eso.'),{codigo:'CORREO_FALLO'});
    if(p.vuelve){hay=[dos,uno];return {hechos:2,vuelve:null}}hay=[];return {hechos:2,vuelve:{n:[8,9],carpeta:''}}};
  v.manos.avisa=(t,b)=>avisos.push([t,b||[]]);
  v.E.pon('correo');await v.espera();
  const li=()=>v.ids.correos.children[0], borra=li().opciones().at(-1);
  assert.equal(borra[0],'Borrar la conversación (2)');
  await borra[1]();
  assert.deepEqual(pedidos,[{n:[4,3],carpeta:'Bandeja de entrada'}]);assert.equal(avisos[0][0],'2 correos están en la Papelera.');
  await avisos[0][1][0].hace();
  assert.deepEqual(pedidos[1],{n:[8,9],carpeta:'',vuelve:true});assert.match(avisos[1][0],/otra vez en su sitio/);
  assert.equal(li().opciones().at(-1)[0],'Borrar la conversación (2)','ha vuelto a la lista');
  falla=true;await li().opciones().at(-1)[1]();
  assert.match(avisos[2][0],/no ha aceptado/);assert.equal(li().opciones().at(-1)[0],'Borrar la conversación (2)','sin poder, sigue ahí');
});

test('La ficha de un proyecto enseña lo trabajado: sus chats y sus archivos, y las reuniones con su día entre las notas',async()=>{
  const raro='<img src=x onerror=alert(1)>', fue=[];
  const f=FICHA(HOSPITAL,{notas:2,
    bitacora:[{k:0,reunion:3,titulo:raro,t:2,cuando:'ayer',texto:'Se revisó la enfriadora.'},{k:1,t:1,cuando:'21 dic',texto:'Arranca la obra.'}],
    trabajado:{de:'1',total:1,chats:[{id:'t_1',titulo:raro,programa:'AutoCAD',cuando:'10:20',avance:'Hecho: 12 bloques.'}],archivos:[{nombre:'caudales.xlsx',hecho:false,chat:'t_1',en:'Caudales'}]}});
  const v=abre(()=>OBRAS([HOSPITAL],f));
  v.manos.chat=id=>fue.push(id);v.manos.chatNuevo=de=>fue.push('nuevo '+de);
  v.E.pon('proyectos');await v.espera();
  assert.deepEqual([v.ids.caChatsCuenta.textContent,v.ids.caLoUltimo.children.length],['1',1]);
  assert.match(v.ids.caChatsLista.textContent,/Hecho: 12 bloques/);
  assert.match(v.ids.caChatsArchivos.textContent,/caudales\.xlsx.*leído en «Caudales»/);
  const notas=v.ids.obraNotas.children;
  assert.match(notas[0].textContent,/ayer.*Reunión: <img.*enfriadora/);
  assert.ok(!notas[0].children.some(k=>k.className.includes('quita')),'una reunión no se quita desde aquí');
  assert.match(v.ids.caUltima.textContent,/Reunión: /);
  for(const id of ['obraNotas','caChatsLista','caLoUltimo'])assert.ok(!v.ids[id].etiquetas.includes('img'),'lo escrito por otros entra como texto');
});

// ───── Varias cuentas de correo ─────
const A='ana@acme.test', H='ana@hidrotec.test';
const DOS={puesta:true,direccion:A,varias:true,cuentas:[{direccion:A,empresa:{id:'e1',nombre:'Acme',color:1},sin_leer:1},{direccion:H,empresa:{id:'e2',nombre:'Hidrotec',color:2},sin_leer:3}]};
const buzonDe=d=>{
  const cuenta=d.cuenta||(String(d.carpeta||'').startsWith(H)?H:A), sitio=d.sitio||'entrada', titulo={entrada:'Bandeja de entrada',enviados:'Enviados'}[sitio];
  const lista=LISTA([{...CORREO(1,cuenta===A?'Luis':'Marta','De '+cuenta),carpeta:cuenta+': '+titulo}],{carpeta:cuenta+': '+titulo,titulo,cuenta,sitio});
  return {cuenta:DOS,lista,...(d.abre?{abierto:ABIERTO({n:1,carpeta:cuenta+': '+titulo,cuenta,asunto:'De '+cuenta,responde:{a:'x@obra.test',asunto:'Re: De '+cuenta}})}:{})};
};
test('Con dos cuentas hay una pestaña por cada una, y las carpetas son siempre de la que se mira',async()=>{
  const v=abre(buzonDe);
  v.E.pon('correo');await v.espera();
  const pestanas=()=>v.ids.correoCuentas.children.map(b=>[b.textContent,b.attrs['aria-pressed']]);
  assert.equal(v.ids.correoCuentas.hidden,false);
  assert.deepEqual(pestanas(),[['Acme'+A+'1','true'],['Hidrotec'+H+'3','false']]);
  await v.ids.correoCuentas.children[1].onclick();
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',sitio:'entrada',cuenta:H});
  assert.deepEqual(pestanas().map(p=>p[1]),['false','true']);
  assert.match(v.ids.correos.textContent,/De ana@hidrotec\.test/);
  v.ids.correoSitios.children[1].onclick();await v.espera();
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',sitio:'enviados',cuenta:H},'Enviados, de esa misma');
  assert.equal(v.ids.correoDe.textContent,H);
});
test('Al cambiar de cuenta no se ve ni un momento lo de la otra en su sitio',async()=>{
  let suelta;
  const v=abre(d=>d.cuenta===H?new Promise(r=>{suelta=()=>r(buzonDe(d))}):buzonDe(d));
  v.E.pon('correo');await v.espera();
  const va=v.ids.correoCuentas.children[1].onclick();await v.espera();
  assert.doesNotMatch(v.ids.correos.textContent,/acme/,'mientras llega la suya, vacía');
  suelta();await va;
  assert.match(v.ids.correos.textContent,/hidrotec/);
  await v.ids.correoCuentas.children[0].onclick();
  assert.match(v.ids.correos.textContent,/acme/);
});
test('Responder abre la hoja desde la cuenta que recibió ese correo',async()=>{
  const v=abre(buzonDe);
  v.E.pon('correo');await v.espera();
  await v.ids.correoCuentas.children[1].onclick();
  v.ids.correos.children[0].onclick();await v.espera();
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',abre:1,carpeta:H+': Bandeja de entrada',ya:true});
  const busca=(e,t)=>e.tag==='button'&&e.textContent===t?e:e.children.map(k=>busca(k,t)).find(Boolean);
  busca(v.ids.abierto,'Responder').onclick();
  assert.deepEqual([v.ids.rDesdeFila.hidden,v.ids.rDesde.value,v.ids.rDesde.disabled],[false,H,true]);
});
test('Con una sola cuenta no hay pestañas',async()=>{
  const v=abre(()=>({cuenta:{...CUENTA,cuentas:[{direccion:'ana@prueba.test',empresa:null}]},lista:LISTA([CORREO(1,'Luis','Hola')])}));
  v.E.pon('correo');await v.espera();
  assert.equal(v.ids.correoCuentas.hidden,true);
});
test('Redactar sale desde la pestaña que se mira, aunque su buzón aún no haya contestado',async()=>{
  let suelta;
  const v=abre(d=>d.cuenta===H?new Promise(r=>{suelta=()=>r(buzonDe(d))}):buzonDe(d));
  v.E.pon('correo');await v.espera();
  const va=v.ids.correoCuentas.children[1].onclick();await v.espera();
  v.ids.correoEscribe.onclick();
  assert.equal(v.ids.rDesde.value,H,'mientras llega');
  suelta();await va;
  assert.equal(v.ids.rDesde.value,H,'y al llegar');
  v.ids.rCierra.onclick();
  await v.ids.correoCuentas.children[0].onclick();
  v.ids.correoEscribe.onclick();
  assert.equal(v.ids.rDesde.value,A,'y al volver a la otra');
});
test('Cuando llega un correo la bandeja que se mira se pone al día sin cerrar el que se lee',async()=>{
  let nueva=null;
  const v=abre(buzonDe),b=v.E._.buzon;
  v.manos.repasaCorreo=async()=>({lista:nueva});
  v.E.pon('correo');await v.espera();
  const suya=b.vista.lista,abierto=ABIERTO({n:1,carpeta:suya.carpeta,cuenta:suya.cuenta,asunto:'Hola'});
  b.vista={...b.vista,abierto};
  nueva={...suya,total:99};
  await v.E.llega_correo();
  assert.deepEqual([b.vista.lista.total,b.vista.abierto],[99,abierto]);
  b.vista={...b.vista,lista:{...b.vista.lista,busca:'planos'}};nueva={...suya,total:100};
  await v.E.llega_correo();
  assert.equal(b.vista.lista.total,99,'una búsqueda no se quita');
  assert.equal(Object.keys(b.listas).some(k=>k.endsWith('|entrada')),false,'al volver a la bandeja se pide otra vez');
});
test('La carpeta que se mira se pone al día sola: al entrar en Correo y cada minuto, aunque no salte ningún aviso',async()=>{
  const pide=[];let nueva=null;
  const v=abre(buzonDe),b=v.E._.buzon;
  const trae=[];
  v.manos.repasaCorreo=async d=>{if(d.adelanta){trae.push(plano(d));return {}}pide.push(plano(d));return {lista:nueva}};
  v.E.pon('correo');await v.espera();
  assert.deepEqual(trae,[{adelanta:plano(b.vista.lista.correos.map(c=>c.n)),carpeta:b.vista.lista.carpeta}],'los de la lista, para que al pulsarlos ya estén');
  assert.deepEqual(pide,[{sitio:'entrada',cuantos:25,cuenta:A}],'al entrar, por detrás de lo que ya había');
  v.E.pinta({});await v.espera();
  assert.equal(pide.length,1,'antes del minuto no');
  const vista=b.vista;nueva={...b.vista.lista,cuando:5};b.repasado=0;
  v.E.pinta({});await v.espera();
  assert.equal(pide.length,2);assert.equal(b.vista,vista,'si no ha cambiado nada, no se repinta');
  nueva={...b.vista.lista,sin_leer:0,total:7};b.repasado=0;v.E.pinta({});await v.espera();
  assert.equal(b.vista.lista.total,7,'leído en Outlook, también se ve');
  v.manos.repasaCorreo=async()=>{throw Error('sin red')};b.repasado=0;v.E.pinta({});await v.espera();
  assert.equal(b.vista.lista.total,7);assert.equal(b.repasando,false);
  v.E.pon('agenda');b.repasado=0;v.manos.repasaCorreo=async()=>{pide.push('no')};v.E.pinta({});await v.espera();
  assert.equal(pide.includes('no'),false,'en otro panel no se pide');
});
test('El código de un proyecto no se repite si su nombre ya lo lleva',()=>{
  const v=abre();
  const c=(nombre,codigo)=>v.caja.LivEmpresas.codigo({nombre,codigo});
  assert.deepEqual([c('ID-0201 EDIFICIO LOS AROMOS','ID-0201'),c('Torre Norte','P-014'),c('Torre Norte',''),c('ID-02010 TORRE','ID-0201')],['','P-014','','ID-0201']);
});

test('De un correo grande se lee primero el texto; sus adjuntos llegan después, y si se abrió otro no lo pisan',async()=>{
  const lista=LISTA([CORREO(2,'Juan Pérez','Planos'),CORREO(3,'María López','Otro')]),llegan=[];
  const entero=ABIERTO({adjuntos:[{i:1,nombre:'planos.pdf',peso:'8 MB',guarda:true}]});
  const v=abre(d=>d.resto?new Promise(si=>llegan.push(si)):({cuenta:CUENTA,lista,abierto:d.abre===3?ABIERTO({n:3,asunto:'Otro'}):d.abre?ABIERTO({a_medias:true}):null}));
  const di=t=>v.ids.abierto.textContent.includes(t),b=t=>v.ids.abierto.children.at(-1).children.find(x=>x.textContent===t);
  v.E.pon('correo');await v.espera();
  v.ids.correos.children[0].onclick();await v.espera();
  assert.deepEqual(v.pedido.at(-1),{cual:'correo',abre:2,carpeta:'Bandeja de entrada',resto:true});
  assert.ok(di('Hola Ana:')&&di('Trayendo sus adjuntos'));
  assert.equal(b('Reenviar').disabled,true,'sin sus adjuntos no se reenvía');
  llegan.shift()({abierto:entero});await v.espera();
  assert.ok(di('planos.pdf')&&!di('Trayendo'));assert.ok(!b('Reenviar').disabled);
  v.ids.correos.children[0].onclick();await v.espera();
  v.ids.correos.children[1].onclick();await v.espera();
  llegan.shift()({abierto:entero});await v.espera();
  assert.ok(di('Otro')&&!di('planos.pdf'));
});

test('Un correo que pregunta por una entrega lleva su botón, también cuando ya se contestó',async()=>{
  for(const [como,id] of [['parece',''],['listo','e1'],['hecho','e1']]){
    const v=abre(d=>({cuenta:CUENTA,lista:LISTA([CORREO(2,'Luis','Mirador')]),abierto:d.abre?ABIERTO():null,pedido:d.abre?{clase:'entrega',como,...(id?{id}:{})}:null}));
    v.manos.pide=d=>v.hecho.push(['pide',plano(d)]);
    v.E.paso({pedido:true,tema:'correo',correo:{abre:2}});await v.espera();
    v.ids.abierto.children.find(k=>k.className==='hacer').children.find(x=>x.textContent==='Ver qué me consta').onclick();
    assert.deepEqual(v.hecho.at(-1),['pide',id?{que:'ver',id}:{que:'prepara',n:2,carpeta:'Bandeja de entrada',clase:'entrega'}]);
  }
});
