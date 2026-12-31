'use strict';
// node --test tests/puente.test.js
// La ventana entera contra un servidor fingido. Lo que se vigila: que lo que
// pasa en un turno se ve, que un fallo se dice y no deja a LIV «pensando»
// para siempre, que lo que no se deshace espera un clic con la orden a la
// vista, que callarla no cuelga el turno, y que muda no se queda nunca.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const ui=name=>fs.readFileSync(path.join(__dirname,'../ui',name),'utf8');
const html=ui('index.html');

class El{
  constructor(tag='div'){
    this.tag=tag;this.children=[];this._texto='';this.value='';this.hidden=false;
    this.disabled=false;this.className='';this.parent=null;this.scrollTop=0;this.scrollHeight=0;
    this.medidas={};this.style={setProperty:(cual,valor)=>{this.medidas[cual]=valor}};
    const names=new Set();
    this.nombres=names;
    this.classList={
      add:n=>names.add(n),remove:n=>names.delete(n),contains:n=>names.has(n),
      toggle:(n,on)=>{(on===undefined?!names.has(n):on)?names.add(n):names.delete(n)}};
  }
  get textContent(){return this._texto+this.children.map(k=>typeof k==='string'?k:k.textContent).join('')}
  set textContent(v){this._texto=String(v);this.children=[]}
  prepend(...kids){for(const k of kids)k.parent=this;this.children.unshift(...kids)}
  append(...kids){for(const k of kids){if(typeof k!=='string'){const de=k.parent&&k.parent.children,i=de?de.indexOf(k):-1;if(i>=0)de.splice(i,1);k.parent=this}this.children.push(k)}}      // como el de verdad: lo que ya estaba en un sitio, se mueve
  remove(){if(this.parent)this.parent.children=this.parent.children.filter(k=>k!==this)}
  replaceChildren(...kids){this._texto='';this.children=[];this.append(...kids)}
  showModal(){this.open=true}
  close(){this.open=false}
  replaceWith(otro){const en=this.parent;en.children[en.children.indexOf(this)]=otro;otro.parent=en}
  setAttribute(){}
  focus(){}
  click(){this.clics=(this.clics||0)+1}
  get childElementCount(){return this.children.length}
  get firstElementChild(){return this.children[0]}
}

const CONSUMO={usados:17231,tope:100000,vuelve:1798761600,plan:'creator',de_mas:0,moneda:'usd'};
const ESTADO={clave:true,paquete:true,modo:'local',modelo:'claude-opus-5-6',esfuerzo:'low',internet:true,ocupada:false,
  modelos:[{id:'claude-opus-5-6',nombre:'Opus'},{id:'claude-sonnet-5-6',nombre:'Sonnet'}],
  gasto:{usd:1.5,mes:'2026-12'},tecla:{puesta:true,dicha:'Ctrl + Alt + Espacio',porque:''},
  voz:{instalada:true,viva:true,donde:'cuda',porque:''},oido:{listo:true,porque:'',cual:'medium',donde:'cuda'},
  equipo:{texto:'Intel Core i5-12400F · 6 núcleos · 24 GB · NVIDIA GeForce RTX 3060 (12 GB)',falta:[],
    plan:{oido:'medium',donde:'cuda',voz_natural:true,frase:'oído mediano y voz natural, los dos en la gráfica',porque:''}}};
const SIN_TARJETA={texto:'Intel Core i3-10100 · 4 núcleos · 8 GB · Intel UHD Graphics 630',falta:[],
  plan:{oido:'small',donde:'cpu',voz_natural:false,frase:'oído pequeño con el procesador y la voz de Windows',porque:'no tiene tarjeta NVIDIA'}};

// Un cuerpo que se lee a trozos, como el de verdad: aquí, partido a mitad de línea.
function flujo(eventos){
  const todo=Buffer.from(eventos.map(e=>JSON.stringify(e)+'\n').join(''),'utf8');
  const corte=Math.max(1,Math.floor(todo.length/2)-3);
  const trozos=[todo.subarray(0,corte),todo.subarray(corte)];
  return {getReader:()=>({read:async()=>trozos.length?{done:false,value:new Uint8Array(trozos.shift())}:{done:true}})};
}

// rutas: {ruta: cuerpo => objeto | lista de eventos | Blob | Error}
async function abre(rutas={},{llave='#llave',estado={},prepara=()=>{}}={}){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()]));
  // Lo que la página trae oculto, oculto; y lo que el guion crea con id, encontrable.
  for(const [,id] of html.matchAll(/<[^>]*\bid="([^"]+)"[^>]*\bhidden\b[^>]*>/g))ids[id].hidden=true;
  const busca=(en,id)=>{for(const k of en.children){if(typeof k==='string')continue;if(k.id===id)return k;const d=busca(k,id);if(d)return d}return null};
  const llamadas=[], cara=[], relojes=[], dichoSistema=[], teclas=[], tablero=[], escenas=[], acompanado=[], cabeceras=[], pedidas=[], reuniones=[];
  let manos=null;
  // La hoja de ajustes es un <dialog>.
  Object.assign(ids.ajuste,{open:false,dataset:{},showModal(){this.open=true},close(){this.open=false;if(this.onclose)this.onclose()}});
  const taller=[], areas=[];
  const todas={estado:()=>({...ESTADO,...estado}),pulso:()=>({llamada:false,avisos:[]}),calla:()=>({}),
    voz_consumo:()=>CONSUMO,fluida_apunta:()=>({apuntado:true}),tablero:()=>PANELES,
    trabajos:()=>({carpetas:[],chats:[],proyectos:[]}),correo_bandeja:()=>LLEVA(),sesion:()=>({v:1,turno:null,permisos:[],abiertas:[]}),...rutas};
  const caja={
    document:{getElementById:id=>ids[id]||busca(ids.hablado,id),createElement:tag=>new El(tag),body:new El('body'),
      addEventListener:(tipo,fn)=>{teclas.push([tipo,fn])},querySelectorAll:q=>q==='textarea'?areas:[]},
    queueMicrotask,
    LivSonido:{arranca:async()=>{},suena:a=>a,contexto:c=>c,abre:async()=>({getTracks:()=>[]})},
    location:{hash:llave},sessionStorage:{getItem:()=>'',setItem(){}},history:{replaceState(){}},
    navigator:{},performance,console,Blob,TextDecoder,window:{},
    URL:{createObjectURL:()=>'blob:x',revokeObjectURL(){}},
    setTimeout,clearTimeout,
    setInterval:(fn,ms)=>{relojes.push([fn,ms]);return relojes.length},clearInterval(){},
    // La cara, fingida. Lo que LIV va diciendo se apunta aparte (`acompanado`): es para su figura de cuerpo entero.
    LivCara:{estado:f=>cara.push(['estado',f]),voz:v=>cara.push(['voz',v]),lecturas:f=>cara.push(['lecturas',f]),
             dice:t=>acompanado.push(t)},
    // Los paneles, fingidos: se apunta todo lo que el puente les manda, y se guardan las manos que les presta.
    LivTablero:new Proxy({},{get:(_,cual)=>cual==='visible'?()=>caja.panelesVistos!==false
      :cual==='arranca'?m=>{manos=m}:(...datos)=>{tablero.push([cual,...datos])}}),
    // Las escenas, fingidas igual: qué panel se pide enseñar y con qué. `caja.escena` dice cuál se está viendo.
    LivEscenas:new Proxy({},{get:(_,cual)=>cual==='cual'?()=>caja.escena||'ella'
      :cual==='vuelve'?()=>{escenas.push(['vuelve']);const habia=(caja.escena||'ella')!=='ella';caja.escena='ella';return habia}
      :cual==='pon'?n=>{escenas.push(['pon',n]);caja.escena=n;return true}:(...datos)=>{escenas.push([cual,...datos])}}),
    // La grabación, fingida: `caja.graba` dice si se está grabando; `caja.grabacion` guarda lo que el puente le presta.
    LivGraba:{conecta:m=>{caja.grabacion=m},activa:()=>!!caja.graba,estado:()=>caja.graba||null,
      empieza:async o=>{pedidas.push(['empieza',JSON.parse(JSON.stringify(o))]);if(caja.sinMicro)throw Error('Permite el micrófono.');
        caja.graba={id:1,titulo:o.titulo||'Reunión',segundos:0};caja.grabacion.cambia(caja.graba);return {id:1}},
      termina:async p=>{pedidas.push(['termina',p]);caja.graba=null;caja.grabacion.cambia(null);caja.grabacion.fin({id:1,guardada:true,porque:'',faltan:0})},
      descarta:async()=>{pedidas.push(['descarta'])},trae:async(a,p)=>{pedidas.push(['trae',a.name,p])}},
    // El PIN, fingido: `caja.pin` guarda lo que el puente le presta. `echa` y `suelta` hacen lo de verdad con el estado.
    LivPestillo:(()=>{let si=false,n=0,van=[];return {conecta:m=>{caja.pin=m},echado:()=>si,vez:()=>n,
      echa:c=>{if(!si){si=true;caja.pin.calla()}if(typeof c==='number')(caja.avisan=caja.avisan||[]).push(c)},
      suelta:d=>{if(!si)return;si=false;n++;const v=van;van=[];v.forEach(f=>f());caja.pin.abierta(d||{})},
      espera:()=>si?new Promise(r=>van.push(r)):Promise.resolve()}})(),
    LivAntes:{arranca(){},abre(){},mira(){},cierra(){},elegido:()=>({})},
    LivCielo:{arranca:m=>{caja.cielo=m}},
    LivParte:{fuera:t=>{(caja.enWindows=caja.enWindows||[]).push(t)}},
    // La agenda viva, fingida: `caja.citas` es lo que se le pide; una tarjeta sale si se sabe de qué cita o tarea es.
    LivCita:new Proxy({},{get:(_,cual)=>cual==='arranca'?m=>{caja.agendaViva=m}:cual==='repasa'?()=>{}
      :(...datos)=>{(caja.citas=caja.citas||[]).push([cual,...JSON.parse(JSON.stringify(datos))]);return cual!=='avisa'||!!(datos[0].cual||datos[0].cita&&datos[0].cita.titulo)}}),
    LivReuniones:new Proxy({},{get:(_,cual)=>(...datos)=>{reuniones.push([cual,...datos])}}),
    // El sitio de trabajo, fingido: `caja.fotos` son las imágenes puestas para mandarle.
    LivPapel:{mira(){},tarjeta:(d,m,ya)=>{const e=new El('section');e.textContent=d.nombre;(caja.papeles=caja.papeles||[]).push([d,m,ya]);return e}},
    LivInforme:{arranca(){},pinta(...a){(caja.informes=caja.informes||[]).push(a)},fuera(){},ve(){},turno(){}},
    LivPlanos:{arranca:m=>{caja.planos=m},pinta(){}},
    LivCompara:{arranca:m=>{caja.compara=m},pieza:cual=>{(caja.planosVistos=caja.planosVistos||[]).push(cual);const e=new El('div');e.className='cv';return e}},
    LivAhora:{arranca:m=>{caja.ahora=m},trae(){},pinta(){caja.repintes=(caja.repintes||0)+1}},
    LivTaller:{arranca(){},prepara:async a=>a,trae:()=>taller.push('trae'),listas:async()=>{taller.push('listas')},papeles:()=>false,puestas:()=>(caja.fotos||[]).length,
      van:()=>{const van=caja.fotos||[];caja.fotos=[];return van},recibe:a=>{const van=a.filter(x=>/^image/.test(x.type));taller.push(['recibe',van.length]);return van.length}},
    LivOido:{abre:async()=>{},suelta(){},escucha:async()=>null,dicta:async()=>'',suelta_dictado(){},dictable:false},
    speechSynthesis:{getVoices:()=>[{lang:'es-ES'}],cancel(){},
      speak:u=>{dichoSistema.push(u.text);setTimeout(()=>u.onend(),1)}},
    SpeechSynthesisUtterance:class{constructor(t){this.text=t}},
    fetch:async(url,opciones)=>{
      const ruta=url.replace('/api/','');
      assert.equal(opciones.headers['X-Liv'],llave.slice(1),'sin la llave de la ventana');
      const cuerpo=typeof opciones.body==='string'?JSON.parse(opciones.body):opciones.body;
      llamadas.push([ruta,cuerpo]);
      cabeceras.push([ruta,{...opciones.headers}]);
      assert.ok(ruta in todas,'la ventana llamó a '+ruta+', que esta prueba no esperaba');
      let sale;
      try{sale=await todas[ruta](cuerpo)}
      catch(e){return {ok:false,json:async()=>({error:e.message,codigo:e.codigo||''})}}
      if(sale instanceof Blob)return {ok:true,blob:async()=>sale};
      if(Array.isArray(sale))return {ok:true,body:flujo(sale)};
      return {ok:true,json:async()=>sale};
    },
  };
  caja.Audio=class{
    constructor(){caja.sonidos=(caja.sonidos||[]);caja.sonidos.push(this)}
    play(){caja.elQueSuena=this;if(caja.autoFin)setTimeout(()=>this.onended(),2);return Promise.resolve()}
    pause(){if(this.onpause)this.onpause()}
  };
  caja.autoFin=true;
  caja.globalThis=caja;caja.window=caja;               // como en un navegador
  prepara(caja);
  vm.createContext(caja);
  vm.runInContext(ui('formato.js')+'\n'+(caja.LivEscucha?'':ui('escucha.js')+'\n')+ui('vela.js')+'\n'+(caja.LivAtenta?'':ui('atenta.js')+'\n')+ui('red.js')+'\n'+ui('sesion.js')+'\n'+ui('corrige.js')+'\n'+ui('permisos.js')+'\n'+ui('ajustes.js')+'\n'+ui('buzon.js')+'\n'+ui('adjuntos.js')+'\n'+ui('voces.js')+'\n'+ui('para_pc.js')+'\n'+ui('trabajos.js')+'\n'+ui('puente.js')+'\n;globalThis.__=({ver:()=>({etapa,ocupada:ocupada(),viva,cerrada})})',caja);
  await new Promise(r=>setTimeout(r,20));
  const lineas=()=>ids.hablado.children.map(k=>[[k.className,...k.nombres].join(' ').trim(),k.textContent]);
  const escribe=async t=>{ids.dicho.value=t;await ids.barra.onsubmit({preventDefault(){}})};
  const tecla=key=>{for(const [tipo,fn] of teclas)if(tipo==='keydown')fn({key})};
  // Lo que se suelta sobre la ventana, y lo demás que la página oye en el documento.
  const pasa=(tipo,ev)=>{for(const [t,fn] of teclas)if(t===tipo)fn(ev)};
  return {areas,taller,ids,llamadas,cara,relojes,lineas,escribe,caja,dichoSistema,tecla,tablero,escenas,acompanado,manos:()=>manos,cabeceras,pasa,pedidas,reuniones,
          escena:cual=>escenas.filter(c=>c[0]===cual).map(c=>c[1]===undefined?undefined:JSON.parse(JSON.stringify(c[1]))),
          // Lo que el puente manda a un panel. Pasado por JSON: nace en otro mundo (el de la VM) y no se compararia bien.
          panel:cual=>tablero.filter(c=>c[0]===cual).map(c=>c[1]===undefined?undefined:JSON.parse(JSON.stringify(c[1]))),
          ver:()=>({...caja.__.ver()}),llamo:r=>llamadas.filter(c=>c[0]===r)};
}
const wav=()=>new Blob(['RIFF'],{type:'audio/wav'});
// Lo que hay puesto para adjuntar, como lo cuenta el servidor.
const LLEVA=(archivos=[],mas={})=>({archivos,pesan:archivos.length?'3 KB':'',caben:'20,0 MB',usado:archivos.length*1500,tope:20*1024*1024,cuantos:10,
  sello:'s'+archivos.length,nota:archivos.length?'[La persona ha puesto en la ventana archivos para adjuntar al próximo correo: '+archivos.map(a=>a.nombre).join(', ')+'.]':'',...mas});
const PANELES={sistema:{cpu:23},pendientes:[],accesos:[{nombre:'Descargas',clase:'carpeta'}],ventanas:null,archivos:[],encargos:[],rutinas:[]};
const FIN={t:'fin',usd:0.01,mes:1.51,segundos:1.2};

test('Al abrir enseña el modelo, el gasto y la tecla, y no pide la clave si ya está',async()=>{
  const v=await abre();
  assert.equal(v.ids.modelo.value,'claude-opus-5-6');
  assert.equal(v.ids.modelo.children.length,2);
  assert.equal(v.ids.gasto.textContent,'1,50');
  assert.equal(v.ids.estado.textContent,'LIV · Disponible');
  assert.equal(v.ids.atajoVoz.textContent,'Ctrl + Alt + Espacio');
  assert.equal(v.ids.aviso.hidden,true);
  assert.equal(v.ids.hablado.children.length,0);
});

test('Sin clave pide pegarla, la manda una vez y no la deja escrita',async()=>{
  let guardada='';
  const v=await abre({clave:c=>{guardada=c.clave;return {...ESTADO,clave:true}}},{estado:{clave:false}});
  const caja=v.ids.hablado.children[0];
  assert.equal(caja.className,'llave');
  const campo=caja.children.find(k=>k.tag==='input');
  campo.value='sk-ant-una-clave';
  await caja.onsubmit({preventDefault(){}});
  assert.equal(guardada,'sk-ant-una-clave');
  assert.equal(campo.value,'','la clave se quedó escrita en la pantalla');
  assert.ok(!v.ids.hablado.children.includes(caja),'la caja de la clave sigue ahí');
});

test('El botón «clave» deja cambiarla aunque ya haya una, y se puede cancelar',async()=>{
  let guardada='';
  const v=await abre({clave:c=>{guardada=c.clave;return {...ESTADO,clave_comprobada:true}}});
  assert.equal(v.ids.hablado.children.length,0,'con clave puesta no la pide sola');
  v.ids.clave.onclick();
  let caja=v.ids.ajusteCuerpo.children[0];
  assert.equal(caja.className,'llave');
  assert.match(caja.textContent,/Cambiar la clave de Claude\./);
  const botones=()=>caja.children.filter(k=>k.tag==='button').map(b=>b.textContent);
  assert.deepEqual(botones(),['guardar','cancelar']);
  caja.children.find(k=>k.textContent==='cancelar').onclick();
  assert.equal(v.ids.ajusteCuerpo.children.length,0,'cancelar no quita la caja');
  assert.equal(v.llamo('clave').length,0);
  v.ids.clave.onclick();
  caja=v.ids.ajusteCuerpo.children[0];
  caja.children.find(k=>k.tag==='input').value='sk-ant-la-nueva';
  await caja.onsubmit({preventDefault(){}});
  assert.equal(guardada,'sk-ant-la-nueva');
  assert.equal(v.ids.ajusteDice.textContent,'Clave guardada: Claude la acepta. Ya puedes hablarme.');
  assert.equal(v.lineas().length,0,'se dice en la hoja, no en la conversación');
});

test('Una clave mal copiada no se da por guardada: dice que Claude no la acepta y deja pegar otra',async()=>{
  const mal=Object.assign(Error('Claude no acepta esa clave. Copiala entera desde platform.claude.com (API keys) y pegala otra vez.'),{codigo:'CLAVE_MALA'});
  let veces=0;
  const v=await abre({clave:()=>{if(!veces++)throw mal;return {...ESTADO,clave_comprobada:true}}},{estado:{clave:false}});
  const caja=v.ids.hablado.children[0];
  const campo=caja.children.find(k=>k.tag==='input');
  campo.value='sk-ant-mal';
  await caja.onsubmit({preventDefault(){}});
  assert.match(v.ids.aviso.textContent,/Claude no acepta esa clave.*\[CLAVE_MALA\]/);
  assert.ok(v.ids.hablado.children.includes(caja),'la caja desapareció y no se puede pegar otra');
  assert.ok(!v.lineas().some(l=>/Clave guardada/.test(l[1])),'dijo «guardada» a una clave rechazada');
  campo.value='sk-ant-bien';
  await caja.onsubmit({preventDefault(){}});
  assert.ok(!v.ids.hablado.children.includes(caja));
});

test('Si Claude rechaza la clave guardada al hablarle, pide otra ahí mismo',async()=>{
  const v=await abre({turno:()=>[{t:'fallo',d:'La clave de Claude no vale. Pega otra en la pantalla de LIV.',codigo:'CLAVE_MALA'},FIN]});
  await v.escribe('hola');
  const caja=v.ids.hablado.children.find(k=>k.className==='llave');
  assert.ok(caja,'no hay dónde pegar otra clave');
  assert.match(caja.textContent,/Claude no acepta la clave guardada\./);
});

test('Sin conexión guarda la clave pero dice que no la ha podido comprobar',async()=>{
  const v=await abre({clave:()=>({...ESTADO,clave_comprobada:false})},{estado:{clave:false}});
  const caja=v.ids.hablado.children[0];
  caja.children.find(k=>k.tag==='input').value='sk-ant-x';
  await caja.onsubmit({preventDefault(){}});
  assert.match(v.lineas().at(-1)[1],/no he podido comprobarla/);
});

test('Una clave que el servidor rechaza se dice y la caja sigue',async()=>{
  const mal=Object.assign(Error('Eso no parece una clave de Claude.'),{codigo:'CLAVE_RARA'});
  const v=await abre({clave:()=>{throw mal}},{estado:{clave:false}});
  const caja=v.ids.hablado.children[0];
  await caja.onsubmit({preventDefault(){}});
  assert.equal(v.ids.aviso.textContent,'Eso no parece una clave de Claude. [CLAVE_RARA]');
  assert.ok(v.ids.hablado.children.includes(caja));
});

test('Un turno escrito: se ve lo pedido, lo hecho y lo dicho, y suena cada frase en orden',async()=>{
  const pedidas=[];
  const v=await abre({
    turno:()=>[{t:'accion',ve:'recordar · Se llama Alberto.',ok:true,sale:false},
               {t:'texto',d:'Encantada, '},{t:'texto',d:'Alberto.'},{t:'voz',n:1},
               {t:'texto',d:' Dime.'},{t:'voz',n:2},FIN],
    voz:c=>{pedidas.push(c.n);return wav()}});
  await v.escribe('me llamo Alberto');
  assert.deepEqual(v.llamo('turno')[0][1],{texto:'me llamo Alberto'});
  assert.deepEqual(v.lineas(),[['pides','me llamo Alberto'],['hace','recordar · Se llama Alberto.'],
                               ['dice','Encantada, Alberto. Dime.']]);
  assert.deepEqual(pedidas,[1,2]);
  assert.equal(v.caja.sonidos.length,2);
  assert.equal(v.ids.gasto.textContent,'1,51');
  assert.deepEqual(v.ver(),{etapa:'reposo',ocupada:false,viva:false,cerrada:false});
  assert.equal(v.ids.dicho.value,'');
});

test('Lo que LIV va diciendo se le cuenta a la cara según llega, y solo lo que dice ella',async()=>{
  const turno=()=>[{t:'accion',ve:'recordar · Se llama Alberto.',ok:true,sale:false},
                   {t:'texto',d:'Encantada, '},{t:'texto',d:'Alberto.'},{t:'voz',n:1},{t:'texto',d:' Dime.'},{t:'voz',n:2},FIN];
  const v=await abre({turno,voz:()=>wav()});
  await v.escribe('me llamo Alberto');
  // Cada párrafo empieza de cero y crece: quien lo acompañe con un gesto sabe así que es la misma frase.
  assert.deepEqual(v.acompanado,['','Encantada, ','Encantada, Alberto.','Encantada, Alberto. Dime.']);
  assert.ok(!v.acompanado.includes('me llamo Alberto'),'lo que pides tú no es cosa suya');
  // Una cara que no sepa de esto (la de antes) no estorba: el turno sale igual.
  const w=await abre({turno,voz:()=>wav()},{prepara:c=>{delete c.LivCara.dice}});
  await w.escribe('me llamo Alberto');
  assert.deepEqual(w.lineas().at(-1),['dice','Encantada, Alberto. Dime.']);
  assert.deepEqual(w.ver(),{etapa:'reposo',ocupada:false,viva:false,cerrada:false});
});

test('Lo que LIV va diciendo se le cuenta a la cara recortado: con el principio basta',async()=>{
  const largo='Hola. '+'Esto es muy largo. '.repeat(40);
  const v=await abre({turno:()=>[{t:'texto',d:largo},FIN]});
  await v.escribe('cuéntame');
  assert.equal(v.acompanado.at(-1),largo.slice(0,120));
});

// Su figura, fingida: apunta en orden lo que se le pide que haga y lo que va diciendo. `puede`, lo que contesta.
const conFigura=(v,puede=()=>true)=>{
  const pedido=[];
  Object.assign(v.caja.LivCara,{gesto:n=>{pedido.push('gesto '+n);return puede('gesto',n)},
    encuadre:n=>{pedido.push('encuadre '+n);return puede('encuadre',n)&&n},
    color:n=>{pedido.push('color '+n);return puede('color',n)&&n},
    dice:t=>{if(t)pedido.push('dice '+t)}});
  return pedido;
};
const MUEVE={t:'accion',ve:'moverse · de cuerpo entero, dar una vuelta',ok:true,sale:false,gesto:'gira',encuadre:'entero'};

test('Lo que le pides a su cuerpo se lo hace su figura: primero cuánto se ve, luego el gesto, y después lo que dice',async()=>{
  const v=await abre({turno:()=>[MUEVE,{t:'sigue'},{t:'texto',d:'Hola.'},FIN]});
  const pedido=conFigura(v);
  await v.escribe('enséñame el traje');
  assert.deepEqual(pedido,['encuadre entero','gesto gira','dice Hola.']);
  // El paso queda escrito como los demás, y en la ficha de lo que hace.
  assert.deepEqual(v.lineas(),[['pides','enséñame el traje'],['hace',MUEVE.ve],['dice','Hola.']]);
  assert.equal(v.panel('paso')[0].ok,true);
  assert.deepEqual(v.ver(),{etapa:'reposo',ocupada:false,viva:false,cerrada:false});
});

test('Solo se le pide a su figura lo que viene dicho, y nada de un paso que ha fallado o que no es suyo',async()=>{
  const v=await abre({turno:()=>[{...MUEVE,encuadre:undefined,gesto:'saluda'},{...MUEVE,gesto:undefined,encuadre:'rostro'},{...MUEVE,gesto:undefined,encuadre:undefined,color:'azul'},
    {...MUEVE,ok:false,dice:'Ese movimiento no lo sé hacer.'},{t:'accion',ve:'abrir · Revit',ok:true,sale:false},FIN]});
  const pedido=conFigura(v);
  await v.escribe('salúdame de cerca');
  assert.deepEqual(pedido,['gesto saluda','encuadre rostro','color azul']);
  assert.deepEqual(v.lineas()[4],['hace falla',MUEVE.ve+' · Ese movimiento no lo sé hacer.']);
});

test('Si su figura no está, lo que le pides no se da por hecho: se lee que el retrato no lo hace',async()=>{
  // Con el retrato puesto dice que no; y una cara de antes, que no sabe de esto, tampoco estorba.
  for(const pon of [v=>conFigura(v,()=>false),()=>[]]){
    const v=await abre({turno:()=>[MUEVE,{...MUEVE,ve:'moverse · saludar',gesto:'saluda',encuadre:undefined},{t:'texto',d:'Hola.'},FIN]});
    pon(v);
    v.caja.escena='agenda';
    await v.escribe('date la vuelta');
    assert.deepEqual(v.lineas().slice(1,3).map(([c,t])=>[c,/ · ahora mismo solo se ve mi retrato/.test(t)]),[['hace falla',true],['hace falla',true]]);
    assert.deepEqual(v.panel('paso').map(p=>p.ok),[false,false]);
    assert.deepEqual(v.escena('pon'),[],'cerró el panel para nada');
    assert.equal(v.ver().ocupada,false);
  }
});

test('Un gesto junto a un panel no lo cierra; verla de medio cuerpo o entera, sí: a su lado solo cabe el rostro',async()=>{
  const con=async paso=>{
    const v=await abre({turno:()=>[{...MUEVE,gesto:undefined,encuadre:undefined,...paso},FIN]});
    conFigura(v);
    v.caja.escena='agenda';
    await v.escribe('muévete');
    return v.escena('pon');
  };
  assert.deepEqual(await con({gesto:'saluda'}),[]);
  assert.deepEqual(await con({encuadre:'rostro'}),[]);
  assert.deepEqual(await con({encuadre:'entero'}),['ella']);
  assert.deepEqual(await con({encuadre:'medio',gesto:'saluda'}),['ella']);
});

test('Si su figura está y no lo hace, se dice por qué: sin efectos de animación, o porque aún está con lo de antes',async()=>{
  for(const [calma,motivo] of [[true,/con los efectos de animación de Windows quitados, eso no lo hago$/],[false,/aún estoy con lo que me has pedido antes$/]]){
    const v=await abre({turno:()=>[{...MUEVE,encuadre:undefined},FIN]});
    conFigura(v,()=>false);
    v.caja.document.body.dataset={encuadre:'rostro'};
    v.caja.matchMedia=()=>({matches:calma});
    await v.escribe('date la vuelta');
    assert.match(v.lineas()[1][1],motivo);
    assert.equal(v.lineas()[1][0],'hace falla');
  }
});

test('En una ventana donde solo cabe su rostro no se dice que se la ve entera',async()=>{
  const v=await abre({turno:()=>[MUEVE,{...MUEVE,encuadre:'rostro'},FIN]});
  conFigura(v);
  v.caja.document.querySelector=q=>q==='.lente'?{}:null;
  v.caja.getComputedStyle=()=>({getPropertyValue:()=>'rostro'});
  await v.escribe('ponte de cuerpo entero');
  assert.match(v.lineas()[1][1],/ventana tan pequeña solo se me ve el rostro/);
  assert.equal(v.lineas()[2][0],'hace');
});

test('Lo que diga la hoja de estilos manda: si no cabe, ni gesto ni encuadre se quedan apuntados; y si cabe, no se dice que no',async()=>{
  const con=async(toma,paso,{escena='ella',cabe=()=>true,puede=null,vista}={})=>{
    const v=await abre({turno:()=>[{...MUEVE,...paso},FIN]}), pedido=conFigura(v);
    v.caja.LivCara.cabe=n=>{pedido.push('cabe '+n);return cabe(n)};
    if(puede)v.caja.LivCara.puede=puede;
    v.caja.document.body.dataset={encuadre:'medio',vista};
    v.caja.document.querySelector=q=>q==='.lente'?{}:null;
    v.caja.getComputedStyle=()=>({getPropertyValue:n=>n==='--toma'?' '+toma:''});
    v.caja.escena=escena;
    await v.escribe('muévete');
    return {pedido:pedido.filter(x=>!x.startsWith('dice')),linea:v.lineas()[1],escena:v.escena('pon')};
  };
  let r=await con('entero');
  assert.deepEqual(r.pedido,['encuadre entero','gesto gira']);
  assert.equal(r.linea[0],'hace','cabe, y se dijo que no');
  r=await con('rostro');
  assert.deepEqual(r.pedido,['encuadre entero','encuadre medio'],'vuelve a lo que tenía, y no hace el gesto donde no se ve');
  assert.match(r.linea[1],/ventana tan pequeña/);
  r=await con('rostro',{},{vista:'varia'});assert.equal(r.pedido.at(-1),'encuadre varia','si iba cambiando, sigue cambiando');
  r=await con('rostro',{encuadre:'varia',gesto:undefined},{escena:'agenda'});assert.deepEqual([r.linea[0],r.escena],['hace',[]]);
  // Un gesto suelto, junto a un panel donde se la ve tan chica que no se vería: vuelve con ella. Y si ya está con ella, se dice.
  const chica=()=>false, solo={encuadre:undefined,gesto:'saluda'};
  r=await con('rostro',solo,{escena:'agenda',cabe:chica});
  assert.deepEqual(r.escena,['ella']);
  assert.ok(r.pedido.includes('gesto saluda')&&r.linea[0]==='hace');
  r=await con('rostro',solo,{cabe:chica});
  assert.deepEqual([r.linea[0],r.escena,r.pedido.includes('gesto saluda')],['hace falla',[],false]);
  r=await con('rostro',solo,{escena:'agenda'});
  assert.deepEqual([r.linea[0],r.escena],['hace',[]],'se ve: el panel se queda');
  // Y si se sabe que no lo va a hacer (sin efectos de animación, o con la cola llena), el panel que se está mirando no se quita para decir que no.
  r=await con('rostro',solo,{escena:'agenda',cabe:chica,puede:()=>false});
  assert.deepEqual([r.linea[0],r.escena,r.pedido.includes('gesto saluda')],['hace falla',[],false]);
  r=await con('rostro',solo,{escena:'agenda',cabe:chica,puede:()=>true});
  assert.deepEqual([r.linea[0],r.escena],['hace',['ella']]);
});

test('Una acción que falla se ve como fallo, con su motivo',async()=>{
  const v=await abre({turno:()=>[{t:'accion',ve:'abrir · revit',ok:false,dice:'No encuentro eso.',sale:false},FIN]});
  await v.escribe('abre revit');
  assert.deepEqual(v.lineas()[1],['hace falla','abrir · revit · No encuentro eso.']);
});

test('Usando el PC hay un solo renglón, que va diciendo por dónde va; la tarea siguiente empieza otro',async()=>{
  const v=await abre({turno:()=>[{t:'mano',paso:1,d:'mira la pantalla'},{t:'mano',paso:2,d:'clic'},{t:'accion',ve:'usar tu PC · rellenar la ficha',ok:true},
    {t:'mano',paso:1,d:'escribe'},FIN]});
  await v.escribe('rellena la ficha');
  assert.deepEqual(v.lineas().slice(1,4).map(l=>l[1]),['En tu PC · paso 2 · clic','usar tu PC · rellenar la ficha','En tu PC · paso 1 · escribe']);
});

test('Lo que sale del PC queda marcado',async()=>{
  const v=await abre({turno:()=>[{t:'accion',ve:'mirar la pantalla',ok:true,sale:true},FIN]});
  await v.escribe('qué ves');
  assert.deepEqual(v.lineas()[1],['hace sale','mirar la pantalla']);
});

test('El texto de después de una acción va en párrafo aparte',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Voy.'},{t:'sigue'},
    {t:'accion',ve:'abrir · excel',ok:true,sale:false},{t:'texto',d:'Hecho.'},FIN]});
  await v.escribe('abre excel');
  assert.deepEqual(v.lineas().map(l=>l[1]),['abre excel','Voy.','abrir · excel','Hecho.']);
});

test('Un fallo del servidor se dice con su código y LIV no se queda pensando',async()=>{
  const v=await abre({turno:()=>[{t:'fallo',d:'La clave de Claude no vale.',codigo:'CLAVE_MALA'},FIN]});
  await v.escribe('hola');
  assert.equal(v.ids.aviso.textContent,'La clave de Claude no vale. [CLAVE_MALA]');
  assert.equal(v.ids.aviso.hidden,false);
  assert.equal(v.ver().etapa,'reposo');
  assert.equal(v.ver().ocupada,false);
});

test('Si el servidor no contesta, se dice cómo volver a abrirlo',async()=>{
  const v=await abre();
  v.caja.fetch=async()=>{throw TypeError('Failed to fetch')};
  await v.escribe('hola');
  assert.match(v.ids.aviso.textContent,/INICIAR_LIV\.cmd/);
  assert.equal(v.ver().ocupada,false);
});

test('Lo que no se deshace enseña la orden entera y espera el clic',async()=>{
  const decididos=[];
  const v=await abre({
    turno:()=>[{t:'permiso',n:7,ve:'cerrar Chrome',detalle:'Stop-Process -Name chrome -Force'},
               {t:'texto',d:'Apruébalo en la pantalla.'},FIN],
    permiso:c=>{decididos.push(c);return [{t:'accion',ve:'cerrar Chrome',ok:true},FIN]}});
  await v.escribe('cierra chrome');
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso');
  assert.ok(caja,'no hay caja de permiso');
  assert.equal(caja.children.find(k=>k.tag==='pre').textContent,'Stop-Process -Name chrome -Force');
  assert.deepEqual(decididos,[],'se decidió sin que nadie pulsara');
  const [si,no]=caja.children.filter(k=>k.tag==='button');
  assert.deepEqual([si.textContent,no.textContent],['hazlo','déjalo']);
  await si.onclick();
  assert.deepEqual(decididos,[{n:7,si:true}]);
  assert.ok(!v.ids.hablado.children.includes(caja),'la caja sigue ahí: se podría pulsar dos veces');
  assert.deepEqual(v.lineas().at(-1),['hace','cerrar Chrome']);
});

test('Un correo por aprobar enseña cada imagen en su sitio, y si una no llega lo dice',async()=>{
  const piden=[],marca=['[Imagen 1: Baño]','[Imagen 2]'];
  const v=await abre({
    turno:()=>[{t:'permiso',n:7,ve:'enviar correo · Luis',detalle:'Para: Luis\n\n1. Ducto.\n'+marca[0]+'\n2. Rejilla.\n'+marca[1]+'\nAna',
      fotos:[{k:'k1',marca:marca[0],pie:'Baño'},{k:'k2',marca:marca[1],pie:''}]},FIN],
    correo_metida:c=>{piden.push(c.k);if(c.k==='k2')throw Object.assign(new Error('ya no'),{codigo:'IMAGEN_NADA'});return wav()}});
  await v.escribe('mándaselo');
  for(let i=0;i<20;i++)await new Promise(r=>setImmediate(r));
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso'),texto=caja.children.find(k=>k.tag==='pre');
  assert.equal(texto.className,'pm-correo');
  assert.deepEqual(piden,['k1','k2']);
  const [antes,una,medio,otra,fin]=texto.children;
  assert.deepEqual([antes,medio,fin].map(x=>typeof x==='string'?x:x.textContent),['Para: Luis\n\n1. Ducto.\n','2. Rejilla.\n','Ana']);
  assert.deepEqual([una.children[0].src,una.children[1].textContent],['blob:x','Baño']);
  assert.match(otra.children.at(-1).textContent,/No puedo enseñarte esta imagen/);
});

test('Un correo se corrige en su tarjeta: lo cambiado va al servidor y se aprueba la nueva',async()=>{
  const piden=[],decididos=[];let falla=true;
  const CARTA={para:'luis@prueba.test',cc:'',asunto:'Cambios',adjuntos:['plano.pdf','otro.pdf'],trozos:['Hola:\n\n1. Ducto.',1,'2. Rejilla.',2,'Ana']};
  const EV={t:'permiso',n:7,huella:'h1',ve:'enviar correo · Luis',detalle:'Asunto: Cambios\n\n[Imagen 1: Baño]\n[Imagen 2]',fotos:[{k:'k1',marca:'[Imagen 1: Baño]',pie:'Baño'},{k:'k2',marca:'[Imagen 2]',pie:''}],carta:CARTA};
  const v=await abre({turno:()=>[EV,FIN],correo_metida:()=>wav(),permiso:c=>{decididos.push(c);return [FIN]},
    permiso_corrige:c=>{piden.push(c);if(falla){falla=false;throw Object.assign(new Error('Falta a quién va el correo.'),{codigo:'CORREO_DIRECCION'})}
      return {...EV,huella:'h2',detalle:'Asunto: Otro',fotos:undefined,carta:{...CARTA,asunto:'Otro',trozos:['Hola'],adjuntos:[]}}}});
  await v.escribe('mándaselo');
  const cajas=()=>v.ids.hablado.children.filter(k=>k.className==='permiso'),bot=(en,t)=>en.children.find(k=>k.tag==='button'&&k.textContent===t);
  const [caja]=cajas();
  bot(caja,'corregir').onclick();
  const marco=caja.children.at(-1),[,campos,dice,pie]=marco.children;
  assert.deepEqual([marco.tag,marco.open],['dialog',true]);
  const [,,asunto,cuerpo,,lleva]=campos.children;
  asunto.children[1].value='Otro';
  const clase=c=>cuerpo.children.filter(k=>k.className===c);
  clase('pm-fila')[1].children[2].children[0].onclick();          // subir la 2: pasa por encima de «2. Rejilla.»
  clase('pm-fila')[0].children[2].children[2].onclick();          // quitar la 1
  lleva.children[0].children[1].onclick();
  await bot(pie,'Guardar cambios').onclick();
  assert.equal(dice.textContent,'Falta a quién va el correo.');
  marco.close();bot(caja,'corregir').onclick();
  assert.deepEqual([caja.children.at(-1)===marco,marco.open],[true,true],'cerrada sin querer, no se pierde lo escrito');
  assert.deepEqual([cajas()[0]===caja,decididos],[true,[]]);
  await bot(pie,'Guardar cambios').onclick();
  const {trozos,...lo}=piden[1];
  assert.deepEqual(lo,{n:7,huella:'h1',para:'luis@prueba.test',cc:'',asunto:'Otro',adjuntos:[1]});
  assert.deepEqual(trozos,['Hola:\n\n1. Ducto.',{foto:2,pie:''},'2. Rejilla.\nAna']);
  assert.equal(cajas().length,1);
  assert.notEqual(cajas()[0],caja);
  await bot(cajas()[0],'enviarlo').onclick();
  assert.deepEqual(decididos,[{n:7,si:true,huella:'h2'}]);
});

test('Un correo por aprobar se puede dejar en borradores: se guarda antes de cerrar la tarjeta, y si no se pudo sigue ahí',async()=>{
  const orden=[];let falla=true;
  const EV={t:'permiso',n:7,huella:'h1',ve:'enviar correo · Luis',detalle:'Asunto: Cambios\n\nHola',carta:{para:'l@prueba.test',cc:'',asunto:'Cambios',adjuntos:[],trozos:['Hola']}};
  const v=await abre({turno:()=>[EV,FIN],permiso:c=>{orden.push(['permiso',c]);return [FIN]},
    permiso_borrador:c=>{orden.push(['borrador',c]);if(falla){falla=false;throw Object.assign(new Error('Tu correo no contesta.'),{codigo:'CORREO_CORTADO'})}return {dice:'Guardado.'}}});
  await v.escribe('prepárame un correo para Luis');
  const cajas=()=>v.ids.hablado.children.filter(k=>k.className==='permiso'),bot=t=>cajas()[0].children.find(k=>k.tag==='button'&&k.textContent===t);
  assert.deepEqual(cajas()[0].children.filter(k=>k.tag==='button').map(k=>k.textContent),['enviarlo','no enviarlo','corregir','a borradores']);
  await bot('a borradores').onclick();
  assert.equal(cajas().length,1);
  assert.ok(cajas()[0].children.some(k=>!k.hidden&&/no contesta/.test(k.textContent)));
  assert.equal(bot('enviarlo').disabled,false);
  await bot('a borradores').onclick();
  assert.equal(cajas().length,0);
  assert.deepEqual(orden,[['borrador',{n:7,huella:'h1'}],['borrador',{n:7,huella:'h1'}],['permiso',{n:7,si:false,huella:'h1'}]]);
});

test('«Muéstramelo» trae la tarjeta que espera a la conversación y no cambia de panel',async()=>{
  const EV={t:'permiso',n:7,huella:'h1',ve:'enviar correo · Luis',detalle:'Asunto: Cambios\n\nHola',tema:'correo',carta:{para:'l@prueba.test',cc:'',asunto:'Cambios',adjuntos:[],trozos:['Hola']}};
  const v=await abre({turno:()=>[{t:'ensena',tarjeta:EV},{t:'accion',ve:'mostrar el correo',ok:true},FIN]},{estado:CON_CORREO});
  await v.escribe('muéstramelo');
  const cajas=()=>v.ids.hablado.children.filter(k=>k.className==='permiso');
  assert.equal(cajas().length,1,'si no estaba puesta, se pone');
  const [suya]=cajas();
  await v.escribe('muéstramelo otra vez');
  assert.deepEqual([cajas().length,cajas()[0]===suya],[1,true],'y si ya estaba, no sale dos veces');
  const hijos=v.ids.hablado.children,mia=hijos.findIndex(k=>k===suya);
  assert.ok(hijos.slice(0,mia).some(k=>/muéstramelo otra vez/.test(k.textContent)),'baja al final, detrás de lo que acaba de pedir');
  assert.equal(v.doc?.body?.dataset?.escena==='correo',false);
});

test('Al corregir un correo se le añade una imagen: elegida o pegada, donde está el cursor, y si no se puede se dice',async()=>{
  const piden=[];let mala=false;
  const EV={t:'permiso',n:7,huella:'h1',ve:'enviar correo · Luis',detalle:'Asunto: Cambios\n\nHola',carta:{para:'l@prueba.test',cc:'',asunto:'Cambios',adjuntos:[],trozos:['Uno.\nDos.']}};
  const v=await abre({turno:()=>[EV,FIN],permiso_imagen:()=>{if(mala)throw Object.assign(new Error('Eso no es una imagen.'),{codigo:'IMAGEN_TIPO'});return {k:'n'+(piden.push(1)),nombre:'x'}},
    permiso_corrige:c=>{piden.push(c);return {...EV,huella:'h2'}}});
  await v.escribe('mándaselo');
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso'),bot=(en,t)=>en.children.find(k=>k.tag==='button'&&k.textContent===t);
  bot(caja,'corregir').onclick();
  const marco=caja.children.at(-1),[,campos,dice,pie]=marco.children,cuerpo=campos.children[3],elige=pie.children.find(k=>k.type==='file');
  const foto={name:'viga.png',type:'image/png',size:10},corta={n:0,preventDefault(){this.n++},stopPropagation(){this.n++}};
  const espera=async()=>{for(let i=0;i<30;i++)await new Promise(r=>setImmediate(r))};
  cuerpo.children[0].selectionEnd=2;cuerpo.children[0].onfocus();
  elige.files=[foto];elige.onchange();
  assert.equal(bot(pie,'Guardar cambios').disabled,true,'mientras sube no se guarda');
  await espera();
  assert.equal(bot(pie,'Guardar cambios').disabled,false);
  marco.onpaste(Object.assign(corta,{clipboardData:{files:[foto]}}));await espera();
  assert.equal(corta.n,2,'lo pegado aquí no va también a la conversación');
  mala=true;marco.ondrop(Object.assign(corta,{dataTransfer:{files:[foto]}}));await espera();
  assert.match(dice.textContent,/no es una imagen/);
  await bot(pie,'Guardar cambios').onclick();
  assert.deepEqual(JSON.parse(JSON.stringify(piden.at(-1).trozos)),['Uno.',{nueva:'n1',pie:''},'',{nueva:'n2',pie:''},'Dos.']);
});

test('Un «hazlo» pulsado antes de que acabe su frase no se pierde: se cumple al terminar',async()=>{
  const decididos=[];
  let caja;
  const v=await abre({turno:()=>[{t:'permiso',n:4,ve:'subir',detalle:'x'},{t:'voz',n:1},FIN],voz:()=>wav(),permiso:c=>{decididos.push(c);return [FIN]}});
  v.caja.autoFin=false;                       // sigue hablando
  const turno=v.escribe('súbelo');
  for(let i=0;i<200&&!(caja&&v.caja.elQueSuena);i++){await new Promise(r=>setImmediate(r));caja=v.ids.hablado.children.find(k=>k.className==='permiso')}
  assert.equal(v.ver().ocupada,true);
  const si=caja.children.filter(k=>k.tag==='button')[0], clic=si.onclick();
  assert.equal(si.disabled,true);
  assert.deepEqual(decididos,[]);
  v.caja.autoFin=true;v.caja.elQueSuena.onended();
  await turno;await clic;
  assert.deepEqual(decididos,[{n:4,si:true}]);
});

test('«Déjalo» manda que no',async()=>{
  const decididos=[];
  const v=await abre({turno:()=>[{t:'permiso',n:3,ve:'borrar',detalle:'del x'},FIN],
                      permiso:c=>{decididos.push(c);return [FIN]}});
  await v.escribe('borra eso');
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso');
  await caja.children.filter(k=>k.tag==='button')[1].onclick();
  assert.deepEqual(decididos,[{n:3,si:false}]);
});

test('Callarla mientras habla no cuelga el turno',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Una frase muy larga.'},{t:'voz',n:1},{t:'voz',n:2},FIN],
                      voz:()=>wav()});
  v.caja.autoFin=false;                       // el audio no acaba solo
  const turno=v.escribe('cuéntame');
  await new Promise(r=>setTimeout(r,30));
  assert.equal(v.ver().etapa,'respondiendo');
  assert.equal(v.ids.estado.textContent,'respondiendo · Esc la calla');
  v.ids.nucleo.onclick();                     // tocar la cara
  await Promise.race([turno,new Promise((_,no)=>setTimeout(()=>no(Error('el turno se quedó colgado')),500))]);
  assert.equal(v.llamo('calla').length,1);
  assert.equal(v.caja.sonidos.length,1,'siguió con la frase siguiente después de callarla');
  assert.equal(v.ver().etapa,'reposo');
});

test('Esc la calla igual que tocar la cara; y si no está hablando, no hace nada',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Una frase muy larga.'},{t:'voz',n:1},FIN],voz:()=>wav()});
  v.tecla('Escape');
  assert.equal(v.llamo('calla').length,0,'en reposo no hay nada que callar');
  v.caja.autoFin=false;
  const turno=v.escribe('cuéntame');
  await new Promise(r=>setTimeout(r,30));
  v.tecla('Enter');
  assert.equal(v.llamo('calla').length,0,'solo Esc');
  v.tecla('Escape');
  await Promise.race([turno,new Promise((_,no)=>setTimeout(()=>no(Error('el turno se quedó colgado')),500))]);
  assert.equal(v.llamo('calla').length,1);
  assert.equal(v.ver().etapa,'reposo');
});

test('Ninguna función de la ventana está declarada dos veces: la segunda taparía a la primera sin avisar',()=>{
  for(const guion of ['puente.js','ajustes.js','buzon.js','adjuntos.js','voces.js']){
    const veces={};
    for(const [,nombre] of ui(guion).matchAll(/^(?:async )?function (\w+)\(/gm))veces[nombre]=(veces[nombre]||0)+1;
    assert.deepEqual(Object.entries(veces).filter(([,n])=>n>1),[],guion);
  }
});

test('Los ajustes piden al puente solo lo que el puente presta, y no lo nombran por su cuenta',()=>{
  const puente=ui('puente.js'), presta=puente.slice(puente.indexOf('const presta='),puente.indexOf('LivPermisos.conecta('));
  for(const guion of ['ajustes.js','buzon.js','adjuntos.js','voces.js']){
    const suyo=ui(guion);
    for(const [,que] of suyo.matchAll(/\bm\.(\w+)/g))assert.match(presta,new RegExp('\\b'+que+'\\b'),guion+' pide «'+que+'», que nadie le presta');
    assert.doesNotMatch(suyo,/(^|[^.\w'])estado\b(?!\()/m,guion+' guarda o mira el estado por su cuenta');
  }
});

test('Sin voz natural dice cada frase con la voz de Windows según llega: muda nunca',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Son las cinco. '},{t:'muda',d:'Son las cinco.'},
                                 {t:'texto',d:'¿Algo más?'},{t:'muda',d:'¿Algo más?'},FIN]});
  await v.escribe('qué hora es');
  assert.deepEqual(v.dichoSistema,['Son las cinco.','¿Algo más?']);
  assert.equal(v.llamo('voz').length,0);
});

test('Si la voz natural falla a mitad, la de Windows dice solo lo que faltaba',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Primera frase. Segunda frase.'},{t:'voz',n:1},
                                 {t:'muda',d:'Segunda frase.'},FIN],voz:()=>wav()});
  await v.escribe('cuéntame');
  assert.equal(v.caja.sonidos.length,1);
  assert.deepEqual(v.dichoSistema,['Segunda frase.'],'repitió en otra voz lo que ya había sonado');
});

test('Escribirle mientras trabaja le llega sin esperar a que acabe',async()=>{
  let suelta;
  const v=await abre({mientras:()=>({cogida:true}),turno:()=>new Promise(r=>{suelta=()=>r([FIN])})});
  const primero=v.escribe('uno');
  await new Promise(r=>setTimeout(r,5));
  await v.escribe('dos');
  assert.equal(v.llamo('turno').length,1);
  assert.deepEqual(v.llamo('mientras').map(c=>c[1].texto),['dos']);
  assert.equal(v.ids.dicho.value,'');
  suelta();await primero;await espera();
  assert.equal(v.llamo('turno').length,1,'lo que ya ha oído no se repite');
});

test('«Aborten. Hazme otra cosa»: para lo que hace, retira su permiso y se pone con lo nuevo',async()=>{
  const fin=[];
  const v=await abre({para:()=>({parada:true}),turno:()=>new Promise(r=>fin.push(r))});
  assert.equal(v.ids.parar.hidden,true);
  const primero=v.escribe('modela una válvula');
  await espera();
  assert.equal(v.ids.parar.hidden,false);
  await v.escribe('No, aborten, aborten. Modélame una caldera.');
  assert.equal(v.llamo('para').length,1);
  fin[0]([{t:'permiso',n:4,que:'boceto',detalle:'x',riesgo:''},{t:'parado',quita:[4]},FIN]);
  await primero;await espera();
  assert.deepEqual(v.lineas().filter(([c])=>/permiso/.test(c)),[],'quedó una tarjeta que ya no vale');
  assert.ok(v.lineas().some(([,t])=>t==='he parado'));
  assert.deepEqual(v.llamo('turno').map(c=>c[1].texto),['modela una válvula','No, aborten, aborten. Modélame una caldera.']);
  fin[1]([FIN]);await espera();
  assert.equal(v.ids.parar.hidden,true);
});

test('El botón «Parar» la para, y lo que dijo cuando ya acababa se atiende después',async()=>{
  const fin=[];
  const v=await abre({para:()=>({parada:true}),mientras:()=>({cogida:true}),turno:()=>new Promise(r=>fin.push(r))});
  v.escribe('uno');await espera();
  v.ids.parar.onclick();
  assert.equal(v.llamo('para').length,1);
  assert.equal(v.ids.parar.disabled,true,'una vez basta');
  fin[0]([{t:'sin_oir',d:['y el correo']},FIN]);
  await espera(40);
  assert.deepEqual(v.llamo('turno').map(c=>c[1].texto),['uno','y el correo']);
  fin[1]([FIN]);await espera();
});

test('Lo que termina sola se lee; un recordatorio suena igual aunque solo hable si le consultas',async()=>{
  const dichos=[];
  const v=await abre({di:c=>{dichos.push(c.texto);return wav()},pulso:()=>({llamada:false,avisos:[{texto:'Llamar a Ana.',tarea:1}],
    encargos:[{n:1,titulo:'Resumir',como:'hecho',dice:'El resumen está listo.'}]})},{estado:{cuando_habla:'consulta'}});
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await espera(40);
  assert.deepEqual(dichos,['Llamar a Ana.']);
  assert.ok(v.lineas().some(([,t])=>/El resumen está listo/.test(t)));
});

test('La ventana cuenta con el pulso qué permiso de micrófono ve, y si cambia, el nuevo',async()=>{
  const permiso={state:'granted'};
  const v=await abre({},{prepara:c=>{c.navigator.permissions={query:async q=>{assert.equal(q.name,'microphone');return permiso}}}});
  const [late]=v.relojes.find(([,ms])=>ms===1500);
  await late();
  assert.deepEqual(v.llamo('pulso').map(c=>c[1]),[{mic:'granted'}]);
  permiso.state='denied';
  permiso.onchange();                                    // la persona lo bloquea en el candado
  await late();
  assert.deepEqual(v.llamo('pulso').map(c=>c[1]).at(-1),{mic:'denied'});
});

test('Datos dañados: avisa una vez, y el botón se queda hasta que se resuelve',async()=>{
  let hay=[];const v=await abre({pulso:()=>({llamada:false,avisos:[],danados:hay})}), [late]=v.relojes.find(([,ms])=>ms===1500);
  await late();
  assert.equal(v.ids.hayDanado.hidden,true);
  hay=['tus tareas'];await late();
  assert.equal(v.ids.hayDanado.hidden,false);
  assert.match(v.ids.aviso.textContent,/algo dañado: tus tareas\. El original está guardado/);
  hay=[];await late();
  assert.equal(v.ids.hayDanado.hidden,true);
  assert.equal(v.ids.aviso.hidden,true,'resuelto, el aviso sobra');
});
test('Un navegador que no cuenta sus permisos no rompe el pulso',async()=>{
  const v=await abre();
  const [late]=v.relojes.find(([,ms])=>ms===1500);
  await late();
  assert.deepEqual(v.llamo('pulso').map(c=>c[1]),[{}]);
  const rara=await abre({},{prepara:c=>{c.navigator.permissions={query:()=>{throw Error('no')}}}});
  await rara.relojes.find(([,ms])=>ms===1500)[0]();
  assert.deepEqual(rara.llamo('pulso').map(c=>c[1]),[{}]);
});

test('Un aviso que salta se ve y se dice en voz alta',async()=>{
  const dichos=[];
  const v=await abre({pulso:()=>({llamada:false,avisos:[{texto:'Llamar a Hidrotec',tarde:''}]}),
                      di:c=>{dichos.push(c.texto);return wav()}});
  const [late,cada]=v.relojes.find(([,ms])=>ms===1500);
  assert.equal(cada,1500);
  await late();
  await new Promise(r=>setTimeout(r,20));
  assert.deepEqual(v.lineas(),[['hace','aviso'],['dice','Llamar a Hidrotec']]);
  assert.deepEqual(dichos,['Aviso. Llamar a Hidrotec']);
});

test('Una cita que está al caer se dice y saca su tarjeta para contestarla, sin meterse en la conversación',async()=>{
  const dichos=[],cita={n:3,dia:'2026-12-30',hora:'16:00',titulo:'Reunión de obra',entrega:false};
  const v=await abre({pulso:()=>({llamada:false,avisos:[{texto:'En 10 minutos: Reunión de obra, en Sala 2.',tarde:'',cita}]}),
                      di:c=>{dichos.push(c.texto);return wav()}});
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,20));
  assert.deepEqual(v.lineas(),[]);assert.deepEqual(v.caja.enWindows,['En 10 minutos: Reunión de obra, en Sala 2.']);
  assert.deepEqual(v.caja.citas.at(-1),['avisa',{texto:'En 10 minutos: Reunión de obra, en Sala 2.',tarde:'',cita}]);
  assert.deepEqual(dichos,['En 10 minutos: Reunión de obra, en Sala 2.']);
});

test('Un clic en una cita abre su ficha aquí; pasarla al calendario del PC es otro botón, y si no puede lo dice',async()=>{
  const pedidos=[];
  const v=await abre({agenda_abre:c=>{pedidos.push(c);if(c.n===9)throw Object.assign(new Error('No hay ninguna cita con el número 9.'),{codigo:'AGENDA_NADA'});
                                      return {dice:'Abierta.'}}});
  await v.manos().cita(3,'2026-12-30');v.manos().veTarea({n:5,para:'2026-12-31'});
  assert.deepEqual(v.caja.citas,[['abre',{clase:'cita',n:3,dia:'2026-12-30'}],['abre',{clase:'tarea',n:5,dia:'2026-12-31'}]]);
  assert.deepEqual(pedidos,[]);
  await v.caja.agendaViva.calendario(3);
  assert.deepEqual(pedidos,[{n:3}]);
  await v.caja.agendaViva.calendario(9);
  assert.match(v.ids.aviso.textContent,/No hay ninguna cita con el número 9/);
});

test('El balance del día llega solo: se lee, y «Ver» lo abre',async()=>{
  const v=await abre({pulso:()=>({llamada:false,avisos:[],novedades:[{id:'n_1',clase:'balance',titulo:'cómo ha ido',texto:'Hoy: 2 cosas cumplidas.',balance:{tramo:'semana'}}]}),oido:()=>({}),di:()=>wav()});
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  assert.deepEqual(v.lineas(),[['hace','tu agenda'],['dice','Hoy: 2 cosas cumplidas.']]);
  assert.match(v.ids.aviso.textContent,/balance de tu semana/);
  v.ids.aviso.children.filter(x=>x.onclick)[0].onclick();
  assert.deepEqual(v.caja.citas.at(-1),['balance','semana']);
});

test('El panel dice desde cuándo recuerda lo hablado, y nada si aún no hay diario',async()=>{
  const fila=v=>(v.panel('sentidos').at(-1).find(f=>f.t==='recuerda')||{}).v;
  assert.equal(fila(await abre()),undefined);
  assert.equal(fila(await abre({},{estado:{diario:{turnos:0,desde:''}}})),undefined);
  assert.equal(fila(await abre({},{estado:{diario:{turnos:212,desde:'3 de diciembre'}}})),'lo hablado desde el 3 de diciembre');
});

test('En «Auto» el panel dice con qué dos modelos piensa',async()=>{
  const MODELOS=[{id:'auto',nombre:'Auto'},...ESTADO.modelos];
  const v=await abre({modelo:c=>({...ESTADO,modelos:MODELOS,modelo:c.modelo,cerebros:{charla:'Haiku',fondo:'Opus'}})},
                     {estado:{modelos:MODELOS,cerebros:{charla:'Opus',fondo:'Opus'}}});
  assert.equal(v.ids.modelo.children.length,3);
  assert.equal(v.ids.modelo.children[0].textContent,'Auto');
  const cerebro=()=>v.panel('sentidos').at(-1).find(f=>f.t==='cerebro').v;
  assert.equal(cerebro(),'Opus');
  v.ids.modelo.value='auto';
  await v.ids.modelo.onchange();
  assert.deepEqual(v.llamo('modelo').at(-1)[1],{modelo:'auto'});
  assert.equal(cerebro(),'Auto · Haiku y Opus');
});

test('Un encargo que acaba se ve y se dice en voz alta, y si falló lo dice',async()=>{
  const dichos=[];
  const acabados=[{n:1,titulo:'Resumir informes',como:'hecho',dice:'El resumen está en Documentos, LIV.'},
                  {n:2,titulo:'Buscar normativa',como:'fallo',dice:'No hay conexión con Claude.'}];
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:acabados.splice(0)}),
                      di:c=>{dichos.push(c.texto);return wav()}});
  const pintadas=v.llamo('tablero').length;
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,30));
  assert.deepEqual(v.lineas(),[['hace','encargo · Resumir informes'],['dice','El resumen está en Documentos, LIV.'],
                               ['hace','encargo · Buscar normativa · falló'],['dice','No hay conexión con Claude.']]);
  assert.deepEqual(dichos,['El resumen está en Documentos, LIV.',
                           'No he podido con «Buscar normativa». No hay conexión con Claude.']);
  assert.ok(v.llamo('tablero').length>pintadas,'el panel de encargos se refresca al momento');
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,10));
  assert.equal(dichos.length,2,'no lo repite');
});

test('Un encargo se confirma al enseñarlo; si vuelve a llegar, se confirma otra vez y no se repite',async()=>{
  const dichos=[], uno={id:'e_1',n:1,titulo:'Resumir',como:'hecho',dice:'Resumen hecho.'};
  let falla=true;
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:[uno]}),oido:()=>{if(falla)throw new Error('se cortó');return {vale:true}},di:c=>{dichos.push(c.texto);return wav()}});
  const late=v.relojes.find(([,ms])=>ms===1500)[0];
  await late();await espera(20);
  falla=false;
  await late();await espera(20);
  assert.deepEqual(v.llamo('oido').map(c=>c[1]),[{ids:['e_1']},{ids:['e_1']}]);
  assert.deepEqual([dichos,v.lineas().length],[['Resumen hecho.'],2]);
});
test('Lo que un encargo pudo dejar a medias se ve siempre, y no alarga lo que se oye',async()=>{
  const dichos=[], ojo='Intentó «escribir a.docx» y dio error: puede haber quedado algo a medias.';
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:[{id:'e_2',n:1,titulo:'Resumir',como:'fallo',corto:'No hay conexión.',dice:'No hay conexión. '+ojo,ojo}]}),di:c=>{dichos.push(c.texto);return wav()}});
  await v.relojes.find(([,ms])=>ms===1500)[0]();await espera(20);
  assert.deepEqual(v.lineas().map(([,t])=>t),['encargo · Resumir · falló','No hay conexión.',ojo]);
  assert.deepEqual(dichos,['No he podido con «Resumir». No hay conexión.']);
});
test('Los avisos y lo que LIV ha visto sola se confirman igual: juntos, y sin repetirse si vuelven',async()=>{
  const dichos=[], d={llamada:false,avisos:[{id:'aviso_1',texto:'Llamar a Hidrotec',tarde:''},{id:'cita_1',texto:'No llegué a avisarte. Tenías hoy a las 10:00: Reunión.',tarde:'',cita:true}],
    novedades:[{id:'n_1',clase:'vigila',titulo:'Descargas',texto:'Ha llegado oferta.pdf.'}],encargos:[{id:'e_1',n:1,titulo:'Resumir',como:'hecho',dice:'Resumen hecho.'}]};
  const v=await abre({pulso:()=>d,oido:()=>({vale:true}),di:c=>{dichos.push(c.texto);return wav()}}), late=v.relojes.find(([,ms])=>ms===1500)[0];
  await late();await espera(30);
  const lineas=v.lineas().length;
  await late();await espera(30);
  assert.deepEqual(v.llamo('oido').map(c=>c[1].ids),[['aviso_1','cita_1','n_1','e_1'],['aviso_1','cita_1','n_1','e_1']]);
  assert.deepEqual([v.lineas().length,dichos.length],[lineas,4]);
});
test('En el servidor, lo que hace el PC se cuenta sin gastar voz, y la lista se vuelve a pedir cuando cambia',async()=>{
  const dichos=[];let sello='a', van=[{id:'pp_1',clase:'pc',titulo:'tu PC',texto:'«Limpia el plano»: terminado. Quedan 14 capas.',corto:'«Limpia el plano»: terminado.'}];
  const v=await abre({pulso:()=>({llamada:false,para_pc:sello,avisos:[],encargos:[],novedades:van.splice(0)}),oido:()=>({vale:true}),di:c=>{dichos.push(c.texto);return wav()}}), late=v.relojes.find(([,ms])=>ms===1500)[0];
  const n=()=>v.llamo('trabajos').length, antes=n();
  await late();await espera(30);
  assert.equal(n(),antes,'la primera vez no hay nada nuevo');
  assert.match(v.ids.aviso.textContent,/terminado/);
  assert.match(v.lineas().map(l=>l[1]).join(' '),/Quedan 14 capas/);
  assert.deepEqual(dichos,[]);
  sello='b';await late();await late();await espera(30);
  assert.equal(n(),antes+1);
});
test('Uno que no se puede pintar se lee igual, se confirma y no tapa a los demás',async()=>{
  const v=await abre({pulso:()=>({llamada:false,novedades:[{id:'n_1',clase:'cobro',titulo:'pago',texto:'Ha llegado un pago.',cobro:{}}],avisos:[{id:'aviso_1',texto:'Llamar',tarde:''}]}),oido:()=>({vale:true}),di:()=>wav()},
    {prepara:c=>{c.LivCobro={tarjeta(){throw new Error('rota')}}}});
  await v.relojes.find(([,ms])=>ms===1500)[0]();await espera(20);
  assert.deepEqual(v.llamo('oido').map(c=>c[1].ids),[['aviso_1','n_1']]);
  assert.match(v.ids.aviso.textContent,/«pago»: Ha llegado un pago\./);
});
test('Sin nada que contar no se confirma nada',async()=>{
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:[]})});
  await v.relojes.find(([,ms])=>ms===1500)[0]();await espera(10);
  assert.equal(v.llamo('oido').length,0);
});

test('De un encargo se dice y se escribe solo lo corto; lo demás se lee en Archivos',async()=>{
  const dichos=[], acabados=[{n:1,titulo:'Carpetas',como:'fallo',corto:'No tengo con qué crear proyectos.',
                              dice:'No tengo con qué crear proyectos. He encontrado ID-0131, ID-0142 e ID-0159, y la lista salió cortada.'}];
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:acabados.splice(0)}),di:c=>{dichos.push(c.texto);return wav()}});
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,30));
  assert.deepEqual(dichos,['No he podido con «Carpetas». No tengo con qué crear proyectos.']);
  assert.deepEqual(v.lineas(),[['hace','encargo · Carpetas · falló'],['dice','No tengo con qué crear proyectos.'],['hace','el detalle está en «Archivos»']]);
});

test('Un archivo que llega a una carpeta vigilada se ve y se dice en voz alta',async()=>{
  const dichos=[];
  const llega=[{clase:'vigila',titulo:'Descargas',texto:'Ha llegado un archivo a Descargas: oferta.pdf.'},
               {clase:'rutina',titulo:'Parte',texto:'Hoy no hago más rutinas: han llegado al tope de 2.00 dólares del día.'}];
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:[],novedades:llega.splice(0)}),
                      di:c=>{dichos.push(c.texto);return wav()}});
  const pintadas=v.llamo('tablero').length;
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,30));
  assert.deepEqual(v.lineas(),[['hace','vigilancia · Descargas'],['dice','Ha llegado un archivo a Descargas: oferta.pdf.'],
                               ['hace','rutina · Parte'],['dice','Hoy no hago más rutinas: han llegado al tope de 2.00 dólares del día.']]);
  assert.deepEqual(dichos,['Ha llegado un archivo a Descargas: oferta.pdf.',
                           'Hoy no hago más rutinas: han llegado al tope de 2.00 dólares del día.']);
  assert.ok(v.llamo('tablero').length>pintadas);
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,10));
  assert.equal(dichos.length,2,'no lo repite');
});

test('Un pago que llega por correo sale en su tarjeta, y al avanzar es la misma puesta al día',async()=>{
  const visto=[], cobro={id:'a1',n:7,carpeta:'INBOX',como:'asoma',quien:'Luis'};
  const llega=[[{clase:'cobro',texto:'Parece un pago de Luis.',cobro}],[{clase:'cobro',texto:'El pago está listo.',cobro:{...cobro,como:'listo'}}]];
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:[],novedades:llega.shift()||[]}),di:()=>wav()},{prepara:c=>{
    c.LivParte={fuera(){}};
    c.LivCobro={tarjeta(x){const e=c.document.createElement('section');e.cobro=x.id;e.pon=n=>visto.push(['pon',n.como]);visto.push(['nueva',x.como]);return e}}}});
  const late=v.relojes.find(([,ms])=>ms===1500)[0];
  await late();await late();
  assert.deepEqual(visto,[['nueva','asoma'],['pon','listo']]);
});

test('Lo que sigue sin pagarse sale en su tarjeta sin gastar voz, y el recordatorio se abre a medias en el correo, sin pisar otro',async()=>{
  const dichos=[], abiertas=[], hechas=[], x={clase:'porcobrar',texto:'El estado de pago n.º 2 no me consta pagado.',porcobrar:[{k:'1:a'}],mas:0};
  const llega=[[x],[x]];
  let medias=false, manos;
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:[],novedades:llega.shift()||[]}),di:c=>{dichos.push(c.texto);return wav()},porcobrar:d=>({de:d.hace+' '+d.k})},{prepara:c=>{
    c.LivParte={fuera(){}};
    c.LivCarta={a_medias:()=>medias};
    const antes=c.LivEscenas;c.LivEscenas=new Proxy({},{get:(_,k)=>k==='escribe'?o=>abiertas.push(o):antes[k]});
    c.LivCuenta={aviso(y,m){const e=c.document.createElement('section');e.className='hn-aviso';hechas.push(y.porcobrar.length);manos=m;return e}}}});
  const late=v.relojes.find(([,ms])=>ms===1500)[0];
  await late();
  assert.deepEqual([hechas.length,dichos.length],[1,0]);
  await manos.correo('1:a');
  assert.equal(abiertas[0].de,'correo 1:a');
  medias=true;await manos.correo('1:a');
  assert.equal(abiertas[1].de,undefined,'con uno a medias no se prepara otro: la hoja lo dice');
  assert.equal(v.llamo('porcobrar').length,1);
  await late();
  assert.equal(hechas.length,2);
});

test('Lo que nadie ha contestado sale en su tarjeta sin gastar voz, y el recordatorio contesta en aquella conversación, sin pisar otro correo',async()=>{
  const dichos=[], abiertas=[], hechas=[], x={clase:'sincontestar',texto:'Hace 10 días que le contestaste.',sincontestar:[{k:'a',n:7,carpeta:'INBOX'}],mas:0};
  const llega=[[x],[x]];
  let medias=false, esta=true, manos;
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:[],novedades:llega.shift()||[]}),di:c=>{dichos.push(c.texto);return wav()},pedidos:d=>({n:7,para:'luis@x.test',texto:d.que+' '+d.id,dice:''})},{prepara:c=>{
    c.LivParte={fuera(){}};
    c.LivCarta={a_medias:()=>medias};
    const antes=c.LivEscenas;c.LivEscenas=new Proxy({},{get:(_,k)=>k==='escribe'?o=>abiertas.push(['nuevo',o]):k==='responde'?async o=>{abiertas.push(['responde',o]);return esta}:antes[k]});
    c.LivPedido={espera(y,m){const e=c.document.createElement('section');hechas.push(y.sincontestar.length);manos=m;return e}}}});
  const late=v.relojes.find(([,ms])=>ms===1500)[0];
  await late();
  assert.deepEqual([hechas.length,dichos.length],[1,0]);
  await manos.correo({k:'a'});
  assert.deepEqual(abiertas.map(([q,o])=>q+' '+o.texto),['responde espera_correo a']);
  esta=false;await manos.correo({k:'a'});
  assert.match(abiertas[2][1].dice,/sale como uno nuevo/);
  medias=true;await manos.correo({k:'a'});
  assert.equal(abiertas[3][1].texto,undefined,'con uno a medias no se prepara otro: la hoja lo dice');
  assert.equal(v.llamo('pedidos').length,2);
  await late();
  assert.equal(hechas.length,2);
});

test('Lo que piden por correo se avisa callado, sin gastar voz; la tarjeta sale al pulsar Ver, y las acabadas se quitan',async()=>{
  const dichos=[], hechas=[], p={id:'b1',clase:'observaciones',n:7,carpeta:'INBOX',como:'asoma',quien:'Luis'};
  const llega=[[{clase:'pedido',texto:'Luis manda observaciones.',pedido:p}],[{clase:'pedido',texto:'Ana pide un presupuesto.',pedido:{...p,id:'b2'}}]];
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:[],novedades:llega.shift()||[]}),di:c=>{dichos.push(c.texto);return wav()}},{prepara:c=>{
    c.LivParte={fuera(){}};
    c.LivPedido={tarjeta(x){const e=c.document.createElement('section');e.pedido=x.id;e.acabada=true;hechas.push(x.id);return e}}}});
  const late=v.relojes.find(([,ms])=>ms===1500)[0];
  await late();
  assert.match(v.ids.aviso.textContent,/Luis manda observaciones/);
  assert.deepEqual([hechas.length,dichos.length],[0,0]);
  const ver=()=>[...v.ids.aviso.children].find(b=>b.textContent==='Ver').onclick();
  ver();
  assert.deepEqual(hechas,['b1']);
  await late();ver();
  assert.deepEqual([...v.ids.hablado.children].map(e=>e.pedido).filter(Boolean),['b2']);
  assert.deepEqual(dichos,[]);
});

test('La primera tarjeta que llega de otra pestaña se ve: su sitio no se cierra por estar aún vacío',async()=>{
  const p={id:'b1',clase:'presupuesto',n:7,carpeta:'INBOX',como:'asoma',quien:'Luis'}, llega=[[{clase:'pedido',texto:'Luis pide un presupuesto.',pedido:p}]];
  const e=enEscena(), v=e.v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:[],novedades:llega.shift()||[]})},{prepara:c=>{e.pon(c);c.LivParte={fuera(){}};
    c.LivPedido={tarjeta(x){const t=c.document.createElement('section');t.pedido=x.id;return t}}}});
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  [...v.ids.aviso.children].find(b=>b.textContent==='Ver').onclick();
  for(let i=0;i<10;i++)await new Promise(r=>setImmediate(r));
  assert.equal(vm.runInContext('LivTrabajos.abierto()',v.caja),'otras');
  assert.equal(v.ids.hablado.children.at(-1).pedido,'b1');
});

test('Algo aprendido se dice sin voz, y se deshace ahí mismo',async()=>{
  const dichos=[], pedido=[], llega=[[{clase:'aprende',titulo:'lo aprendido',texto:'He aprendido: Los planos van en metros.',leccion:3}]];
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:[],novedades:llega.shift()||[]}),aprende:c=>{pedido.push(c);return{encendido:true,caben:80,lecciones:[],quitadas:[]}},di:c=>{dichos.push(c.texto);return wav()}});
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  assert.match(v.ids.aviso.textContent,/He aprendido: Los planos van en metros\./);
  const botones=[...v.ids.aviso.children].filter(b=>b.onclick);
  assert.deepEqual(botones.map(b=>b.textContent),['Vale','Deshacer','Ver']);
  await botones[1].onclick();
  assert.deepEqual([pedido.at(-1).que,pedido.at(-1).n],['quita',3]);
  assert.match(v.ids.aviso.textContent,/Olvidado/);
  assert.deepEqual(dichos,[]);
});

test('Una rutina que salta dice lo que tenía que decir, sin anunciarse; si falla, lo dice',async()=>{
  const dichos=[];
  const acaban=[{n:4,titulo:'Parte de la mañana',como:'hecho',dice:'Hoy hay 8 grados y tienes un aviso a las 12.',origen:'rutina'},
                {n:5,titulo:'Resumen de prensa',como:'fallo',dice:'No hay conexión con Claude.',origen:'rutina'}];
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:acaban.splice(0),novedades:[]}),
                      di:c=>{dichos.push(c.texto);return wav()}});
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,30));
  assert.deepEqual(v.lineas(),[['hace','rutina · Parte de la mañana'],['dice','Hoy hay 8 grados y tienes un aviso a las 12.'],
                               ['hace','rutina · Resumen de prensa · falló'],['dice','No hay conexión con Claude.']]);
  assert.deepEqual(dichos,['Hoy hay 8 grados y tienes un aviso a las 12.',
                           'No he podido terminar la rutina Resumen de prensa. No hay conexión con Claude.']);
});

test('Desde el panel se quita una rutina',async()=>{
  const pedidos=[];
  const v=await abre({rutina_quita:c=>{pedidos.push(c);if(c.n===9)throw Object.assign(new Error('No hay ninguna rutina ni vigilancia con ese número.'),{codigo:'RUTINA_NADA'});
                                       return {...PANELES,rutinas:[]}}});
  await v.manos().rutinaQuita(1);
  assert.deepEqual(pedidos,[{n:1}]);
  assert.deepEqual(v.panel('pinta').at(-1).rutinas,[]);
  await v.manos().rutinaQuita(9);
  assert.match(v.ids.aviso.textContent,/No hay ninguna rutina/);
});

test('Desde la tarjeta se añade, se marca y se borra una tarea, y se enteran los paneles y la ficha de tu día',async()=>{
  const pedidos=[];
  const queda={pendientes:[],hechas:[],total:0,vencidas:0,hoy:0,hechas_hoy:1};
  const v=await abre({tarea:c=>{pedidos.push(c);if(c.n===9)throw Object.assign(new Error('No hay ninguna tarea con el número 9.'),{codigo:'TAREA_NADA'});
                                return {...PANELES,ligero:true,tareas:queda}}});
  await v.manos().tarea({n:1,hecha:true});
  await v.manos().tarea({pon:'Llamar al proveedor'});
  await v.manos().tarea({n:1,quita:true});
  assert.deepEqual(pedidos,[{n:1,hecha:true},{pon:'Llamar al proveedor'},{n:1,quita:true}]);
  assert.deepEqual(v.panel('pinta').at(-1).tareas,queda);
  assert.deepEqual(v.escena('pinta').at(-1).tareas,queda);
  await v.manos().tarea({n:9,hecha:true});
  assert.match(v.ids.aviso.textContent,/No hay ninguna tarea/);
});

test('La mano de los contactos llama a su ruta y devuelve lo que diga: el panel, o el fallo para decirlo en la ficha',async()=>{
  const pedidos=[];
  const queda={contactos:[{n:1,nombre:'Luis Ortega',correo:'luis@hidrotec.test',empresa:'',telefono:'',nota:''}],total:1,sugeridos:[],ultimo:1};
  const v=await abre({contacto:c=>{pedidos.push(c);if(c.pon&&c.pon.correo==='no es')throw Object.assign(new Error('«no es» no es una dirección de correo.'),{codigo:'CONTACTO_CORREO'});
                                   return queda}});
  assert.deepEqual(await v.manos().contacto({pon:{nombre:'Luis Ortega',correo:'luis@hidrotec.test'}}),queda);
  await assert.rejects(v.manos().contacto({pon:{nombre:'Ana',correo:'no es'}}),/no es una dirección de correo/);
  assert.deepEqual(pedidos,[{pon:{nombre:'Luis Ortega',correo:'luis@hidrotec.test'}},{pon:{nombre:'Ana',correo:'no es'}}]);
  // No va al aviso general: quien lo pide (la ficha del contacto) lo dice junto al dato que no vale.
  assert.doesNotMatch(v.ids.aviso.textContent||'',/dirección de correo/);
});

test('Las manos de los proyectos llaman a sus rutas: guardar devuelve el panel o el fallo, y lo que se abre queda dicho',async()=>{
  const pedidos=[];
  const queda={proyectos:[],total:0,vez:1,ficha:null,contactos:[]};
  const v=await abre({proyecto:c=>{pedidos.push(['proyecto',c]);if(c.pon&&!c.pon.nombre)throw Object.assign(new Error('Hace falta el nombre del proyecto.'),{codigo:'PROYECTO_VACIO'});
                                   return queda},
                      proyecto_carpetas:c=>{pedidos.push(['carpetas',c]);return {ruta:'C:\\Users\\ana',carpetas:[]}},
                      proyecto_abre:c=>{pedidos.push(['abre',c]);if(c.n===9)throw Object.assign(new Error('Ese proyecto ya no está.'),{codigo:'PROYECTO_NADA'});
                                        return {dice:c.rel?'Abierto Memoria.docx.':'Abierta la carpeta de «Hospital de Talca».'}}});
  assert.deepEqual(await v.manos().proyecto({pon:{nombre:'Hospital de Talca'}}),queda);
  await assert.rejects(v.manos().proyecto({pon:{nombre:''}}),/Hace falta el nombre/);
  assert.deepEqual(JSON.parse(JSON.stringify(await v.manos().carpetas('C:\\Users\\ana'))),{ruta:'C:\\Users\\ana',carpetas:[]});
  await v.manos().carpetas('');
  await v.manos().proyectoAbre(1,'Memoria.docx');
  assert.deepEqual(v.lineas().at(-1),['hace','proyecto · Abierto Memoria.docx.']);
  await v.manos().proyectoAbre(1);
  assert.deepEqual(v.lineas().at(-1),['hace','proyecto · Abierta la carpeta de «Hospital de Talca».']);
  const antes=v.lineas().length;
  await assert.rejects(v.manos().proyectoAbre(9),/ya no está/);
  assert.equal(v.lineas().length,antes,'lo que no se abre no se da por abierto');
  assert.deepEqual(pedidos,[['proyecto',{pon:{nombre:'Hospital de Talca'}}],['proyecto',{pon:{nombre:''}}],['carpetas',{ruta:'C:\\Users\\ana'}],['carpetas',{ruta:''}],
                            ['abre',{n:1,rel:'Memoria.docx'}],['abre',{n:1}],['abre',{n:9}]]);
  // No van al aviso general: el panel lo dice junto a lo que no vale.
  assert.doesNotMatch(v.ids.aviso.textContent||'',/nombre del proyecto|ya no está/);
});

test('Desde el panel se para un encargo en marcha y se lee lo que sacó uno terminado',async()=>{
  const pedidos=[];
  const v=await abre({encargo_para:c=>{pedidos.push(c);if(c.n===9)throw Object.assign(new Error('No hay ningún encargo con ese número.'),{codigo:'ENCARGO_NADA'});
                                       return {...PANELES,encargos:[{n:1,titulo:'Resumir',como:'parado',paso:'',pasos:2,usd:0.01,segundos:40,dice:'Lo has parado.'}]}}});
  await v.manos().encargoPara(1);
  assert.deepEqual(pedidos,[{n:1}]);
  assert.equal(v.panel('pinta').at(-1).encargos[0].como,'parado');
  v.manos().encargoVer({n:1,titulo:'Resumir informes',dice:'El resumen está en Documentos, LIV.'});
  assert.deepEqual(v.lineas().slice(-2),[['hace','encargo · Resumir informes'],['dice','El resumen está en Documentos, LIV.']]);
  await v.manos().encargoPara(9);
  assert.match(v.ids.aviso.textContent,/No hay ningún encargo/);
});

test('Un aviso sin voz natural, o con la voz rota, se dice con la de Windows',async()=>{
  const sin=await abre({pulso:()=>({llamada:false,avisos:[{texto:'Sacar la pizza',tarde:''}]})},
                       {estado:{voz:{instalada:false,viva:false,donde:'',porque:''}}});
  await sin.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,20));
  assert.deepEqual(sin.dichoSistema,['Aviso. Sacar la pizza']);
  assert.equal(sin.llamo('di').length,0,'pidió una voz que sabe que no hay');

  const rota=await abre({pulso:()=>({llamada:false,avisos:[{texto:'Sacar la pizza',tarde:''}]}),
                         di:()=>{throw Error('La voz no ha arrancado.')}});
  await rota.relojes.find(([,ms])=>ms===1500)[0]();
  // En Windows los relojes van de 16 en 16 ms: se espera a que pase, y si no pasa en 2 s es que se ha quedado colgada.
  for(let i=0;i<200&&!(rota.dichoSistema.length&&rota.ver().etapa==='reposo');i++)await new Promise(r=>setTimeout(r,10));
  assert.deepEqual(rota.dichoSistema,['Aviso. Sacar la pizza']);
  assert.equal(rota.ver().etapa,'reposo');
});

test('La tecla de llamada abre la conversación',async()=>{
  let abierto=0;
  const v=await abre({pulso:()=>({llamada:true,avisos:[]})});
  v.caja.LivOido.abre=async()=>{abierto++};
  v.caja.LivOido.escucha=()=>new Promise(()=>{});       // se queda escuchando
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await new Promise(r=>setTimeout(r,10));
  assert.equal(abierto,1);
  assert.equal(v.ver().viva,true);
  assert.equal(v.ids.estado.textContent,'escuchando');
});

test('Si el micrófono no abre, dice por qué y no se queda escuchando',async()=>{
  const v=await abre();
  v.caja.LivOido.abre=async()=>{throw Error('No encuentro ningún micrófono conectado.')};
  await v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,5));
  assert.equal(v.ids.aviso.textContent,'No encuentro ningún micrófono conectado.');
  assert.equal(v.ver().viva,false);
});

test('Lo que oye se manda como audio y lo entendido se enseña',async()=>{
  const clip=new Blob(['RIFFvoz'],{type:'audio/wav'});
  let veces=0;
  const v=await abre({turno:c=>{assert.ok(c instanceof Blob);
    return [{t:'oido',d:'¿Qué hora es?'},{t:'texto',d:'Las cinco.'},FIN]}});
  v.caja.LivOido.escucha=async()=>{veces++;if(veces===1)return clip;return new Promise(()=>{})};
  v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,40));
  assert.deepEqual(v.lineas(),[['pides','¿Qué hora es?'],['dice','Las cinco.']]);
  assert.equal(veces,2,'no volvió a escuchar después de contestar');
});

test('Cerrar lo pide al servidor y deja la pantalla diciéndolo',async()=>{
  const v=await abre({salir:()=>({})});
  await v.ids.salir.onclick();
  assert.equal(v.llamo('salir').length,1);
  assert.match(v.lineas().at(-1)[1],/se ha cerrado/);
  assert.equal(v.ids.estado.textContent,'cerrada');
  await v.escribe('hola');
  assert.equal(v.llamo('turno').length,0);
});

test('Cada turno enseña cuánto tardó cada parte',async()=>{
  const v=await abre({turno:()=>[{t:'oido',d:'hola',s:0.8},{t:'texto',d:'Hola.'},
    {t:'fin',usd:0.012,mes:1.6,segundos:5,tiempos:{audio:3.5,oido:0.8,piensa:2.1,escribe:1.2,voz:3,muda:false,total:6.4}}]});
  v.caja.LivOido.escucha=(()=>{let n=0;return async()=>n++?new Promise(()=>{}):new Blob(['x'])})();
  v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,40));
  assert.deepEqual(v.lineas().at(-1),['hace tiempos','te escuché 3,5 s · entenderte 0,8 s · pensar 2,1 s · escribir 1,2 s · voz 3,0 s · total 6,4 s · Claude 0,012 $']);
});

test('Debajo de la respuesta salen las letras que ha cobrado ElevenLabs, y solo si las ha habido',async()=>{
  let letras=38;
  const v=await abre({turno:()=>[{t:'texto',d:'Hecho.'},{t:'fin',usd:0,mes:1.5,segundos:2,tiempos:{voz:1,letras,total:2}}]});
  await v.escribe('crea la caldera');
  assert.match(v.lineas().at(-1)[1],/voz 1,0 s · total .* · ElevenLabs 0,002 \$ \(38 letras\)$/);
  letras=0;
  await v.escribe('otra');
  assert.doesNotMatch(v.lineas().at(-1)[1],/letras/);
});

test('Debajo de cada respuesta, lo que ha gastado Claude en esa tarea; tras un permiso, también la suma',async()=>{
  const con=(usd,tarea)=>[{t:'fin',usd,tarea,mes:4.2,con:'Opus',tokens:12400,segundos:1,tiempos:{total:2,piensa:1.5}}];
  const salen=[con(.031,.031),con(.02,.051)];
  const v=await abre({turno:()=>salen.shift()});
  await v.escribe('modela la caldera');
  assert.match(v.lineas().at(-1)[1],/total 2,0 s · Claude Opus 0,031 \$ \(12\.400 tokens\)$/);
  await v.escribe('sigue');
  assert.match(v.lineas().at(-1)[1],/Claude Opus 0,020 \$ \(12\.400 tokens\) · Claude en la tarea entera 0,051 \$$/);
});

test('Cuánto habla al trabajar se elige en Ajustes, y si no se guarda vuelve a lo que había',async()=>{
  let mal=false;
  const v=await abre({voz_trabajo:c=>{if(mal)throw new Error('no');return {...ESTADO,cuando_habla:c.cuando}}});
  assert.equal(v.ids.vozTrabajo.value,'consulta');
  v.ids.vozTrabajo.value='callada';
  await v.ids.vozTrabajo.onchange();
  assert.deepEqual(v.llamo('voz_trabajo').at(-1)[1],{cuando:'callada'});
  assert.equal(v.ids.vozTrabajo.value,'callada');
  mal=true;v.ids.vozTrabajo.value='breve';
  await v.ids.vozTrabajo.onchange();
  assert.equal(v.ids.vozTrabajo.value,'callada');
});

test('Un turno escrito no inventa un tiempo de oído',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Hola.'},
    {t:'fin',usd:0,mes:1.5,segundos:2,tiempos:{oido:0,piensa:1.5,voz:null,total:2}}]});
  await v.escribe('hola');
  assert.deepEqual(v.lineas().at(-1),['hace tiempos','pensar 1,5 s · total 2,0 s']);
});

test('Enseña con qué oído y dónde corre cada cosa, y avisa si algo la hace lenta',async()=>{
  const lenta={...ESTADO,voz:{instalada:true,viva:true,donde:'cpu',porque:''}};
  let veces=0;
  const v=await abre({estado:()=>veces++?lenta:ESTADO,turno:()=>[FIN]});
  const filas=v.cara.filter(c=>c[0]==='lecturas').at(-1)[1];
  assert.deepEqual([...filas].map(f=>f.t+': '+f.v),
    ['cerebro: Opus','oído: mediano · gráfica','voz: natural · gráfica','internet: sí',
     'equipo: Intel Core i5-12400F · 6 núcleos · 24 GB · NVIDIA GeForce RTX 3060 (12 GB)']);
  assert.equal(v.ids.aviso.hidden,true);
  await v.escribe('hola');
  await new Promise(r=>setTimeout(r,10));
  assert.match(v.ids.aviso.textContent,/voz natural está funcionando con el procesador/);
  assert.match(v.ids.aviso.textContent,/ACTIVAR_VOZ_NATURAL\.cmd/);
});

test('Si el PC puede con más de lo instalado, dice qué falta y con qué archivo se pone',async()=>{
  // Una tarjeta de 12 GB con solo el oído pequeño y sin la voz natural.
  const corta={...ESTADO,oido:{listo:true,porque:'',cual:'small',donde:'cuda'},voz:{instalada:false,viva:false,donde:'',porque:''},
    equipo:{...ESTADO.equipo,falta:['el oído mediano','la voz natural']}};
  const v=await abre({estado:()=>corta,turno:()=>[FIN]});       // al abrir, sin esperar a que le hables
  await new Promise(r=>setTimeout(r,10));
  assert.match(v.ids.aviso.textContent,/Este PC puede con más: oído mediano y voz natural/);
  assert.match(v.ids.aviso.textContent,/Falta instalar el oído mediano y la voz natural\. Cierra LIV y ejecuta PREPARAR_VOZ\.cmd/);
});

test('En un PC nuevo enseña que está instalando el oído, por dónde va, y avisa al acabar',async()=>{
  const sin={...ESTADO,oido:{listo:false,porque:'',cual:'',donde:''},voz:{instalada:false,viva:false,donde:'',porque:''},
    equipo:{...SIN_TARJETA,falta:['el oído']}};
  const pasos=[
    {...sin,instalando:{activa:true,que:'el oído',linea:'Collecting faster-whisper==1.2.1',minutos:0.1,error:'',acabo:''}},
    {...sin,instalando:{activa:true,que:'el oído',linea:'bajando el modelo',minutos:2.2,error:'',acabo:''}},
    {...sin,oido:{listo:true,porque:'',cual:'small',donde:'cpu'},equipo:SIN_TARJETA,
      instalando:{activa:false,que:'el oído',linea:'',minutos:0,error:'',acabo:'el oído'}}];
  const vistos=[];
  const v=await abre({estado:()=>pasos.length>1?pasos.shift():pasos[0]});
  // No manda a abrir ningún archivo: lo está haciendo ella.
  assert.match(v.ids.aviso.textContent,/Estoy instalando el oído para este PC.*no hay que hacer nada.*Collecting faster-whisper/);
  assert.doesNotMatch(v.ids.aviso.textContent,/PREPARAR_VOZ/);
  for(let n=0;n<60&&v.ids.aviso.hidden===false;n++){vistos.push(v.ids.aviso.textContent);await new Promise(r=>setTimeout(r,100))}
  assert.ok(vistos.some(t=>/van 2 min · bajando el modelo/.test(t)),vistos.join('|'));
  assert.equal(v.ids.aviso.hidden,true);
  assert.deepEqual(v.lineas().at(-1),['hace','He instalado el oído. Ya puedes hablarme.']);
});

test('Si la instalación falla dice por qué y cómo reintentarla',async()=>{
  const rota={...ESTADO,oido:{listo:false,porque:'',cual:'',donde:''},equipo:{...SIN_TARJETA,falta:['el oído']},
    instalando:{activa:false,que:'el oído',linea:'',minutos:0,acabo:'',
      error:'No se ha podido instalar el oído: Could not find a version that satisfies faster-whisper'}};
  const v=await abre({estado:()=>rota});
  assert.match(v.ids.aviso.textContent,/No se ha podido instalar el oído: Could not find.*cierra LIV y vuelve a abrirla/);
});

test('La voz natural se ofrece con un botón, y un clic la instala',async()=>{
  const capaz={...ESTADO,voz:{instalada:false,viva:false,donde:'',porque:''},equipo:{...ESTADO.equipo,falta:['la voz natural']}};
  let pedido=null;
  const v=await abre({estado:()=>capaz,
    instala:c=>{pedido=c;return {...capaz,instalando:{activa:false,que:'',linea:'',minutos:0,error:'',acabo:''}}}});
  await new Promise(r=>setTimeout(r,10));
  assert.match(v.ids.aviso.textContent,/puede con la voz natural.*9 GB/);
  const botones=v.ids.aviso.children.filter(k=>typeof k!=='string');
  assert.deepEqual(botones.map(b=>b.textContent),['instalarla','ahora no']);
  assert.equal(v.llamo('instala').length,0,'la bajó sin preguntar');
  await botones[0].onclick();
  assert.deepEqual(pedido,{voz:true});
});

test('«Ahora no» quita la oferta de la voz natural',async()=>{
  const capaz={...ESTADO,voz:{instalada:false,viva:false,donde:'',porque:''},equipo:{...ESTADO.equipo,falta:['la voz natural']}};
  const v=await abre({estado:()=>capaz});
  await new Promise(r=>setTimeout(r,10));
  v.ids.aviso.children.filter(k=>typeof k!=='string')[1].onclick();
  assert.equal(v.ids.aviso.hidden,true);
  assert.equal(v.llamo('instala').length,0);
});

test('En un PC sin tarjeta NVIDIA, ir con el procesador no es un aviso',async()=>{
  const modesto={...ESTADO,oido:{listo:true,porque:'',cual:'small',donde:'cpu'},voz:{instalada:false,viva:false,donde:'',porque:''},
    equipo:SIN_TARJETA};
  const v=await abre({estado:()=>modesto,turno:()=>[FIN]});
  await v.escribe('hola');
  await new Promise(r=>setTimeout(r,10));
  assert.equal(v.ids.aviso.hidden,true,v.ids.aviso.textContent);
  const filas=JSON.stringify(v.cara.filter(c=>c[0]==='lecturas').at(-1)[1]);
  assert.match(filas,/"equipo","v":"Intel Core i3-10100 · 4 núcleos · 8 GB · Intel UHD Graphics 630"/);
});

test('Con tarjeta NVIDIA y el oído en el procesador, lo dice',async()=>{
  const lento={...ESTADO,oido:{listo:true,porque:'',cual:'medium',donde:'cpu'}};
  const v=await abre({estado:()=>lento,turno:()=>[FIN]});
  await new Promise(r=>setTimeout(r,10));
  assert.match(v.ids.aviso.textContent,/El oído no está usando la gráfica de este PC/);
});

test('Sin el oído instalado manda a un solo archivo, que reconoce el PC',async()=>{
  const muda={...ESTADO,oido:{listo:false,porque:'',cual:'',donde:''},equipo:{...SIN_TARJETA,falta:['el oído']}};
  const v=await abre({estado:()=>muda});
  assert.match(v.ids.aviso.textContent,/falta instalar el oído.*PREPARAR_VOZ\.cmd/);
});

test('Las voces de Windows llegan tarde: las espera en vez de quedarse callada',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Hola, Alberto.'},{t:'muda',d:'Hola, Alberto.'},FIN]});
  // Como en Edge: la primera vez la lista viene vacía, y llega después.
  let lista=[];
  v.caja.speechSynthesis.getVoices=()=>lista;
  vm.runInContext('vocesWin=[]',v.caja);
  setTimeout(()=>{lista=[{lang:'es-ES'}]},250);
  await v.escribe('hola');
  assert.deepEqual(v.dichoSistema,['Hola, Alberto.']);
});

test('Sin voz en español usa la que haya, y sin ninguna lo dice',async()=>{
  const otra=await abre({turno:()=>[{t:'muda',d:'Hola.'},FIN]});
  otra.caja.speechSynthesis.getVoices=()=>[{lang:'en-US'}];
  vm.runInContext('vocesWin=[]',otra.caja);
  await otra.escribe('hola');
  assert.deepEqual(otra.dichoSistema,['Hola.']);

  const ninguna=await abre({turno:()=>[{t:'muda',d:'Hola.'},FIN]});
  ninguna.caja.speechSynthesis.getVoices=()=>[];
  vm.runInContext('vocesWin=[]',ninguna.caja);
  await ninguna.escribe('hola');
  assert.deepEqual(ninguna.dichoSistema,[]);
  assert.match(ninguna.ids.aviso.textContent,/no tiene ninguna voz instalada/);
  assert.equal(ninguna.ver().etapa,'reposo','se quedó colgada esperando una voz');
});

test('Si la voz natural falla, dice el motivo con sus palabras',async()=>{
  const rota={...ESTADO,voz:{instalada:true,viva:true,donde:'cuda',porque:'Esa frase no ha salido (RuntimeError: CUDA out of memory).'}};
  let veces=0;
  const v=await abre({estado:()=>veces++?rota:ESTADO,
    turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},
               {t:'fin',usd:0,mes:1.5,segundos:1,tiempos:{audio:null,oido:0,piensa:0.6,escribe:0.4,voz:0.1,muda:true,total:1.1}}]});
  await v.escribe('hola');
  await new Promise(r=>setTimeout(r,10));
  assert.match(v.ids.aviso.textContent,/voz natural ha fallado.*CUDA out of memory/);
  // Y si vuelve a fallar, vuelve a decirlo: no vale con haberlo dicho una vez.
  await v.escribe('otra vez');
  await new Promise(r=>setTimeout(r,10));
  assert.match(v.ids.aviso.textContent,/voz natural ha fallado.*CUDA out of memory/);
  assert.deepEqual(v.lineas().at(-1),['hace tiempos','pensar 0,6 s · escribir 0,4 s · voz natural: falló · total 1,1 s']);
});

test('Mientras la voz carga al abrir lo dice, y lo quita cuando está lista',async()=>{
  const cargando={...ESTADO,voz:{instalada:true,viva:false,donde:'',porque:''}};
  let veces=0;
  const v=await abre({estado:()=>veces++<1?cargando:ESTADO});
  assert.match(v.ids.aviso.textContent,/Cargando la voz y el oído/);
  await vm.runInContext('esperaVoz(5,20)',v.caja);
  assert.equal(v.ids.aviso.hidden,true,'el aviso de carga se quedó puesto');
});

test('Un conector que no arranca se dice, con su motivo, y el resto se cuenta',async()=>{
  const con={...ESTADO,habilidades:['buenos-dias','crear-habilidad'],conectores:[
    {nombre:'archivos',estado:'listo',herramientas:14,porque:''},
    {nombre:'correo',estado:'fallo',herramientas:0,porque:'MCPError: Connection closed'}]};
  const v=await abre({estado:()=>con});
  await new Promise(r=>setTimeout(r,10));
  assert.match(v.ids.aviso.textContent,/conector «correo» no ha arrancado \(MCPError: Connection closed\)/);
  const leido=JSON.stringify(v.cara.filter(c=>c[0]==='lecturas').at(-1)[1]);
  assert.match(leido,/"conectores","v":"1 de 2 · 14 herramientas"/);
  assert.match(leido,/"habilidades","v":"2"/);
});

test('Sin la llave de la ventana no llama a nada y dice cómo abrirla',async()=>{
  const v=await abre({},{llave:''});
  assert.equal(v.llamadas.length,0);
  assert.match(v.ids.aviso.textContent,/INICIAR_LIV\.cmd/);
});

// ───── En línea o en este PC ─────────────────────
const LINEA={modo:'linea',voz:{instalada:false,viva:false,donde:'',porque:''},oido:{listo:false,porque:'',cual:'',donde:''}};
const dictable=dicta=>caja=>{Object.assign(caja.LivOido,{dictable:true,dicta})};

test('La primera vez pregunta cómo oír y hablar, y lo elegido se guarda',async()=>{
  const pedidos=[];
  const v=await abre({modo:c=>{pedidos.push(c.modo);return {...ESTADO,...LINEA}}},{estado:{modo:''}});
  const caja=v.ids.hablado.children[0];
  assert.match(caja.textContent,/¿Cómo quieres que te escuche y te hable\?/);
  // Dice lo que cuesta cada una: en línea la voz sale del PC; en el PC pesa.
  assert.match(caja.textContent,/pasa por el servicio de voz del navegador/);
  assert.match(caja.textContent,/instala de 1 a 9 GB/);
  const botones=caja.children.filter(k=>k.tag==='button');
  assert.deepEqual(botones.map(b=>b.textContent),['rápida · en línea','privada · en este PC']);
  await botones[0].onclick();
  assert.deepEqual(pedidos,['linea']);
  assert.ok(!v.ids.hablado.children.includes(caja));
  assert.match(v.lineas().at(-1)[1],/en línea\. Ya puedes hablarme/);
});

test('Sin haber elegido, el micrófono pregunta en vez de escuchar',async()=>{
  let abierto=0;
  const v=await abre({},{estado:{modo:''},prepara:c=>{c.LivOido.abre=async()=>{abierto++}}});
  v.ids.hablado.replaceChildren();
  v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,10));
  assert.equal(abierto,0);
  assert.equal(v.ids.hablado.children[0].id,'modos');
});

test('El botón «voz» deja cambiar de modo, y marca el que está puesto',async()=>{
  const v=await abre({modo:()=>({...ESTADO,...LINEA})});
  v.ids.voz.onclick();
  const botones=v.ids.ajusteCuerpo.children[0].children.filter(k=>k.tag==='button');
  assert.deepEqual(botones.slice(0,2).map(b=>b.textContent),['rápida · en línea','privada · en este PC ✓']);
  assert.equal(botones.at(-1).textContent,'cerrar');
  botones.at(-1).onclick();
  assert.equal(v.ids.ajusteCuerpo.children.length,0,'«cerrar» no quita la caja');
});

test('En línea lo que dices llega ya en texto: no se manda audio ni se usa el oído del PC',async()=>{
  let veces=0, micro=0;
  const v=await abre({turno:c=>{assert.deepEqual(c,{texto:'¿Qué hora es?'});return [{t:'texto',d:'Las cinco.'},{t:'muda',d:'Las cinco.'},FIN]}},
    {estado:LINEA,prepara:c=>{
      c.LivOido.abre=async()=>{micro++};
      dictable(async(sigue,nivel,medias)=>{veces++;if(veces===1){medias('¿Qué hora');return '¿Qué hora es?'}return new Promise(()=>{})})(c);
    }});
  v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,60));
  assert.equal(micro,0,'abrió el micrófono para el oído del PC');
  assert.deepEqual(v.lineas().slice(0,2),[['pides','¿Qué hora es?'],['dice','Las cinco.']]);
  assert.deepEqual(v.dichoSistema,['Las cinco.']);
  assert.ok(!v.lineas().some(l=>/voz natural: falló/.test(l[1])),'llamó fallo a hablar en línea');
  assert.equal(veces,2,'no volvió a escuchar después de contestar');
  assert.equal(v.ids.aviso.hidden,true);
});

test('En línea no avisa de que falta instalar nada',async()=>{
  const v=await abre({},{estado:{...LINEA,equipo:{...SIN_TARJETA,falta:['el oído']}},prepara:dictable(async()=>'')});
  assert.equal(v.ids.aviso.hidden,true);
  assert.equal(v.ids.hablado.children.length,0);
  assert.match(v.ids.pie.textContent,/servicio de voz del navegador/);
  const filas=v.cara.filter(c=>c[0]==='lecturas').at(-1)[1];
  assert.equal(filas.filter(f=>f.t==='oído'||f.t==='voz').map(f=>f.v).join(' | '),'en línea | en línea');
});

test('Si el servicio en línea no responde y este PC tiene oído, sigue con él y lo dice',async()=>{
  let locales=0;
  const mal=Object.assign(Error('El reconocimiento de voz en línea no responde: no hay conexión con el servicio.'),{codigo:'DICTADO'});
  const v=await abre({},{estado:{modo:'linea'},prepara:c=>{
    dictable(async()=>{throw mal})(c);
    c.LivOido.escucha=()=>{locales++;return new Promise(()=>{})};
  }});
  v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,40));
  assert.equal(locales,1,'no pasó al oído de este PC');
  assert.match(v.ids.aviso.textContent,/no responde.*Te escucho con el oído de este PC/);
  assert.equal(v.ver().viva,true);
});

test('Si el servicio en línea no responde y no hay oído en el PC, lo dice y no se queda escuchando',async()=>{
  const mal=Object.assign(Error('Este navegador no deja usar su reconocimiento de voz.'),{codigo:'DICTADO'});
  const v=await abre({},{estado:LINEA,prepara:dictable(async()=>{throw mal})});
  v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,40));
  assert.match(v.ids.aviso.textContent,/no deja usar.*escribirme.*«voz»/);
  assert.deepEqual(v.ver(),{etapa:'reposo',ocupada:false,viva:false,cerrada:false});
});

test('En línea no dice que está cargando nada, aunque este PC tenga la voz natural instalada',async()=>{
  // Lo que salía: «Cargando la voz y el oído en la gráfica…», recién elegido «en línea».
  const parada={instalada:true,viva:false,donde:'',porque:''};
  const v=await abre({modo:()=>({...ESTADO,modo:'linea',voz:parada})},
    {estado:{modo:'',voz:parada},prepara:dictable(async()=>'')});
  assert.equal(v.ids.aviso.hidden,true,'sin haber elegido ya decía que cargaba: '+v.ids.aviso.textContent);
  await v.ids.hablado.children[0].children.find(k=>k.textContent==='rápida · en línea').onclick();
  await new Promise(r=>setTimeout(r,20));
  assert.equal(v.ids.aviso.hidden,true,'en línea dice: '+v.ids.aviso.textContent);
  assert.equal(v.llamo('estado').length,1,'se quedó preguntando si la voz había cargado');
});

test('Al elegir «en este PC» sí dice que está cargando, y lo quita cuando acaba',async()=>{
  const parada={instalada:true,viva:false,donde:'',porque:''};
  let veces=0;
  const v=await abre({modo:()=>({...ESTADO,voz:parada}),estado:()=>veces++<1?{...ESTADO,modo:'',voz:parada}:ESTADO},
    {prepara:c=>{const real=c.setTimeout;c.setTimeout=(f,ms)=>real(f,Math.min(ms,5))}});
  await v.ids.hablado.children[0].children.find(k=>k.textContent==='privada · en este PC').onclick();
  assert.match(v.ids.aviso.textContent,/Cargando la voz y el oído/);
  await new Promise(r=>setTimeout(r,60));
  assert.equal(v.ids.aviso.hidden,true,'el aviso de carga se quedó puesto');
});

test('En línea sin reconocimiento de voz en la ventana, lo dice al abrir',async()=>{
  const v=await abre({},{estado:LINEA});
  assert.match(v.ids.aviso.textContent,/no trae reconocimiento de voz en línea/);
  v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,10));
  assert.equal(v.ver().viva,false);
});

const VOCES=[
  {name:'Microsoft Helena - Spanish (Spain)',lang:'es-ES',localService:true},
  {name:'Microsoft David - English (United States)',lang:'en-US',localService:true},
  {name:'Microsoft Alvaro Online (Natural) - Spanish (Spain)',lang:'es-ES',localService:false},
  {name:'Microsoft Dalia Online (Natural) - Spanish (Mexico)',lang:'es-MX',localService:false}];
const conVoces=(usadas,habla)=>c=>{
  c.speechSynthesis={getVoices:()=>VOCES,cancel(){},resume(){},speak:u=>{usadas.push(u.voice.name);habla(u)}};
};

test('Habla con la voz natural en línea del navegador antes que con la robótica de Windows',async()=>{
  const usadas=[];
  const v=await abre({turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},FIN]},
    {estado:LINEA,prepara:conVoces(usadas,u=>setTimeout(()=>{u.onstart();u.onend()},1))});
  await v.escribe('hola');
  assert.deepEqual(usadas,['Microsoft Dalia Online (Natural) - Spanish (Mexico)']);
});

test('Junto a la cara pone con qué voz habla: cuál, en qué idioma y de qué clase',async()=>{
  const fila=v=>v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v;
  const natural=await abre({},{estado:LINEA,prepara:c=>{conVoces([],()=>{})(c);dictable(async()=>'')(c)}});
  assert.equal(fila(natural),'Dalia (Natural) · es-MX · natural, en línea');
  // Un PC sin las naturales: se ve que es la de Windows, la que suena a robot.
  const robot=await abre({},{estado:LINEA,prepara:c=>{
    dictable(async()=>'')(c);
    c.speechSynthesis={getVoices:()=>VOCES.slice(0,2),cancel(){},speak(){}};
  }});
  assert.equal(fila(robot),'Helena · es-ES · de Windows');
});

test('Si las voces llegan después de abrir, la fila se pone al día',async()=>{
  let hay=[];
  const v=await abre({},{estado:LINEA,prepara:c=>{
    dictable(async()=>'')(c);
    c.speechSynthesis={getVoices:()=>hay,cancel(){},speak(){}};
  }});
  const fila=()=>v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v;
  assert.equal(fila(),'en línea');
  hay=VOCES;
  v.caja.speechSynthesis.onvoiceschanged();
  assert.equal(fila(),'Dalia (Natural) · es-MX · natural, en línea');
});

test('Una voz que no arranca no cuelga el turno: se aparta y habla la siguiente',async()=>{
  const usadas=[];
  const v=await abre({turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},FIN]},
    {estado:LINEA,prepara:c=>{
      c.LIV_ARRANCA=30;
      // Las «Online» no suenan (sin conexión con su servicio): nunca dan señal.
      conVoces(usadas,u=>{if(!/Online/.test(u.voice.name))setTimeout(()=>{u.onstart();u.onend()},1)})(c);
    }});
  const empieza=Date.now();
  await v.escribe('hola');
  assert.deepEqual(usadas,['Microsoft Dalia Online (Natural) - Spanish (Mexico)',
    'Microsoft Alvaro Online (Natural) - Spanish (Spain)','Microsoft Helena - Spanish (Spain)']);
  assert.ok(Date.now()-empieza<1500,'esperó demasiado a una voz que no arranca');
  assert.deepEqual(v.ver(),{etapa:'reposo',ocupada:false,viva:false,cerrada:false});
  // Y la siguiente frase ya no vuelve a probar las que no suenan.
  usadas.length=0;
  await v.escribe('otra');
  assert.deepEqual(usadas,['Microsoft Helena - Spanish (Spain)']);
});

// ───── La voz profesional (ElevenLabs) ─────────────────────
const SIN_PRO={clave:false,activa:false,voz:'',nombre:'',modelo:'',porque:''};
const CON_PRO={clave:true,activa:true,voz:'v-valeria',nombre:'Valeria',modelo:'eleven_v4_turbo',porque:''};
const VOCES_PRO=[{id:'v-valeria',nombre:'Valeria',detalle:'mujer · en español'},{id:'v-mateo',nombre:'Mateo',detalle:'hombre · en español'}];
const dentro=(caja,tag)=>caja.children.filter(k=>k.tag===tag);
const boton=(caja,texto)=>caja.children.find(k=>k.tag==='button'&&k.textContent===texto);
// Los campos de clave: en la caja hay además la barra del ritmo, que también es un «input».
const claves=caja=>dentro(caja,'input').filter(k=>k.type==='password');

test('La primera pregunta va sola: la voz profesional se ofrece después, con el botón «voz»',async()=>{
  const v=await abre({},{estado:{modo:'',voz_pro:SIN_PRO}});
  const primera=v.ids.hablado.children[0];
  assert.doesNotMatch(primera.textContent,/ElevenLabs/);
  assert.equal(claves(primera).length,0);
});

test('Sin clave de voz profesional explica qué es, qué cuesta y qué sale del PC, y deja pegarla',async()=>{
  let llegada='';
  const v=await abre({voz_clave:c=>{llegada=c.clave;return {...ESTADO,voz_pro:CON_PRO,voces:VOCES_PRO}}},{estado:{voz_pro:SIN_PRO}});
  v.ids.voz.onclick();
  let caja=v.ids.ajusteCuerpo.children[0];
  assert.match(caja.textContent,/Voz profesional \(de pago, opcional\)/);
  assert.match(caja.textContent,/Lo que yo digo viaja a ElevenLabs; lo que dices tú, no/);
  assert.match(caja.textContent,/4 céntimos de dólar por cada mil letras/);
  const campo=claves(caja)[0];
  assert.equal(campo.type,'password');
  await boton(caja,'poner voz profesional').onclick();
  assert.equal(v.llamo('voz_clave').length,0,'mandó una clave vacía');
  campo.value='sk_la_clave_de_eleven_0123456789';
  await boton(caja,'poner voz profesional').onclick();
  assert.equal(llegada,'sk_la_clave_de_eleven_0123456789');
  assert.equal(campo.value,'','la clave se quedó escrita en la pantalla');
  // La caja se vuelve a pintar, ya con las voces: sin volver a pedirlas.
  caja=v.ids.ajusteCuerpo.children.find(k=>k.id==='modos');
  assert.equal(claves(caja).length,0);
  const lista=dentro(caja,'select').at(-1);
  assert.equal(lista.children.map(o=>o.textContent).join(' | '),'Valeria — mujer · en español | Mateo — hombre · en español');
  assert.equal(lista.value,'v-valeria');
  assert.equal(v.llamo('voz_voces').length,0);
  assert.match(v.ids.ajusteDice.textContent,/Voz profesional puesta: Valeria/);
  assert.ok(!JSON.stringify(v.lineas()).includes('sk_la_clave'),'la clave salió en la conversación');
  // Y se ve fuera de la caja: junto a la cara y en el pie.
  assert.equal(v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v,'Valeria · ElevenLabs');
  assert.match(v.ids.pie.textContent,/lo que digo pasa por ElevenLabs/);
});

test('Una clave de voz que el servicio rechaza se dice y deja pegar otra',async()=>{
  const mal=Object.assign(Error('ElevenLabs no acepta esa clave.'),{codigo:'CLAVE_VOZ_MALA'});
  const v=await abre({voz_clave:()=>{throw mal}},{estado:{voz_pro:SIN_PRO}});
  v.ids.voz.onclick();
  const caja=v.ids.ajusteCuerpo.children[0];
  claves(caja)[0].value='sk_mala_mala_mala_mala_mala';
  await boton(caja,'poner voz profesional').onclick();
  assert.match(v.ids.aviso.textContent,/ElevenLabs no acepta esa clave.*\[CLAVE_VOZ_MALA\]/);
  assert.ok(v.ids.ajusteCuerpo.children.includes(caja));
  assert.equal(boton(caja,'poner voz profesional').disabled,false);
});

test('Una voz recién diseñada en ElevenLabs aparece sin cerrar LIV: se vuelve a pedir la lista',async()=>{
  const SUYA={id:'v-suya',nombre:'Liv',detalle:'diseñada por ti · mujer'};
  let hay=VOCES_PRO;
  const v=await abre({voz_voces:()=>({voces:hay})},{estado:{voz_pro:CON_PRO}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  const caja=v.ids.ajusteCuerpo.children[0], lista=dentro(caja,'select').at(-1);
  assert.equal(lista.children.length,VOCES_PRO.length);
  hay=[SUYA,...VOCES_PRO];                               // la diseña en la web de ElevenLabs
  await boton(caja,'buscar voces nuevas').onclick();
  assert.equal(v.llamo('voz_voces').length,2);
  assert.equal(lista.children[0].textContent,'Liv — diseñada por ti · mujer');
  assert.equal(lista.value,'v-valeria','buscar voces no cambia la que está puesta');
  assert.equal(boton(caja,'buscar voces nuevas').disabled,false);
});

test('Cómo habla la voz profesional: natural, tal cual, tranquila o suave, y se ve cuál está puesta',async()=>{
  const pedidos=[];
  const con=tono=>({...CON_PRO,tono,indica:true,tono_fuera:''});
  const v=await abre({
    voz_voces:()=>({voces:VOCES_PRO}),
    voz_tono:c=>{pedidos.push(c.tono);return {...ESTADO,voz_pro:con(c.tono)}},
  },{estado:{voz_pro:con(''),velocidad:1.15}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  const caja=v.ids.ajusteCuerpo.children[0];
  const grupo=caja.children.find(k=>k.className==='tonos'), nota=caja.children[caja.children.indexOf(grupo)+1];
  assert.deepEqual(grupo.children.map(b=>b.textContent),['natural','tal cual','tranquila','suave']);
  assert.match(boton(grupo,'natural').title,/Como una persona/);
  assert.deepEqual(grupo.children.map(b=>b.className),['','tonoactivo','','']);
  assert.equal(nota.hidden,true,'tal cual no hay nada que avisar');
  await boton(grupo,'tranquila').onclick();
  assert.deepEqual(pedidos,['tranquila']);
  assert.deepEqual(grupo.children.map(b=>b.className),['','','tonoactivo','']);
  // Con el ritmo algo deprisa no suena calmada: hay que bajarlo, y lo dice.
  assert.equal(nota.hidden,false);
  assert.match(nota.textContent,/baja también el ritmo a 1 o menos/);
  await boton(grupo,'suave').onclick();
  await boton(grupo,'natural').onclick();
  assert.deepEqual(grupo.children.map(b=>b.className),['tonoactivo','','','']);
  assert.match(nota.textContent,/^Para que suene como una persona, pon el ritmo en 1\.$/);
  await boton(grupo,'tal cual').onclick();
  assert.deepEqual(pedidos,['tranquila','suave','natural','']);
  assert.deepEqual(grupo.children.map(b=>b.className),['','tonoactivo','','']);
  assert.equal(nota.hidden,true);
});

test('Sin haber elegido cómo habla, está puesto «natural»; a su ritmo no hay nada que avisar',async()=>{
  const v=await abre({voz_voces:()=>({voces:VOCES_PRO})},{estado:{voz_pro:{...CON_PRO},velocidad:1}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  const caja=v.ids.ajusteCuerpo.children[0];
  const grupo=caja.children.find(k=>k.className==='tonos'), nota=caja.children[caja.children.indexOf(grupo)+1];
  assert.deepEqual(grupo.children.map(b=>b.className),['tonoactivo','','','']);
  assert.equal(nota.hidden,true);
});

test('Con «natural» y una voz que no interpreta las indicaciones, se dice lo que se pierde',async()=>{
  const dado={...CON_PRO,tono:'natural',indica:false,tono_fuera:''};
  const v=await abre({voz_voces:()=>({voces:VOCES_PRO})},{estado:{voz_pro:dado,velocidad:1}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  const caja=v.ids.ajusteCuerpo.children[0];
  const nota=caja.children[caja.children.indexOf(caja.children.find(k=>k.className==='tonos'))+1];
  assert.match(nota.textContent,/no interpreta las dudas ni las risas/);
  assert.doesNotMatch(nota.textContent,/ritmo/);
});

test('El tono de la voz dice cuándo no llega entero: el modelo no lo entiende o ElevenLabs lo rechaza',async()=>{
  let dado={...CON_PRO,tono:'tranquila',indica:false,tono_fuera:''};
  const v=await abre({voz_voces:()=>({voces:VOCES_PRO}),voz_tono:()=>({...ESTADO,voz_pro:dado})},{estado:{voz_pro:dado}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  const caja=v.ids.ajusteCuerpo.children[0];
  const grupo=caja.children.find(k=>k.className==='tonos'), nota=caja.children[caja.children.indexOf(grupo)+1];
  assert.match(nota.textContent,/no entiende la indicación de calma/);
  dado={...dado,indica:true,tono_fuera:'ElevenLabs ha rechazado la peticion (422).'};
  await boton(grupo,'tranquila').onclick();
  assert.match(nota.textContent,/no ha admitido ese ajuste/);
});

test('Si cambiar el tono falla, se dice y la marca no se mueve',async()=>{
  const mal=Object.assign(new Error('No conozco ese tono de voz.'),{codigo:'VOZ_TONO'});
  const v=await abre({voz_voces:()=>({voces:VOCES_PRO}),voz_tono:()=>{throw mal}},
    {estado:{voz_pro:{...CON_PRO,tono:'',indica:true,tono_fuera:''}}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  const grupo=v.ids.ajusteCuerpo.children[0].children.find(k=>k.className==='tonos');
  await boton(grupo,'suave').onclick();
  assert.deepEqual(grupo.children.map(b=>b.className),['','tonoactivo','','']);
  assert.match(v.ids.aviso.textContent,/No conozco ese tono/);
});

test('Con la voz puesta: se elige otra, se prueba y se quita',async()=>{
  const elegidas=[], probadas=[];
  const v=await abre({
    voz_voces:()=>({voces:VOCES_PRO}),
    voz_elige:c=>{elegidas.push(c.voz);return {...ESTADO,voz_pro:{...CON_PRO,voz:c.voz,nombre:'Mateo'}}},
    voz_prueba:c=>{probadas.push(c.voz);return new Blob(['ID3'],{type:'audio/mpeg'})},
    voz_quita:()=>({...ESTADO,voz_pro:SIN_PRO}),
  },{estado:{voz_pro:CON_PRO}});
  assert.equal(v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v,'Valeria · ElevenLabs');
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));                 // las voces se piden al abrir la caja
  let caja=v.ids.ajusteCuerpo.children[0];
  const lista=dentro(caja,'select').at(-1);
  assert.equal(lista.children.length,2);
  lista.value='v-mateo';
  await lista.onchange();
  assert.deepEqual(elegidas,['v-mateo']);
  assert.equal(v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v,'Mateo · ElevenLabs');
  await boton(caja,'probar').onclick();
  assert.deepEqual(probadas,['v-mateo']);
  assert.equal(v.caja.sonidos.length,1,'la muestra no sonó');
  assert.equal(v.ver().etapa,'reposo');
  await boton(caja,'quitar voz profesional').onclick();
  caja=v.ids.ajusteCuerpo.children.find(k=>k.id==='modos');
  assert.equal(dentro(caja,'select').length,1,'tras quitarla sigue la lista de voces profesionales');
  assert.equal(claves(caja).length,1,'tras quitarla no deja poner otra');
  assert.doesNotMatch(v.ids.pie.textContent,/ElevenLabs/);
});

test('Si la voz elegida no se puede cambiar, lo dice y deja la que estaba',async()=>{
  const mal=Object.assign(Error('Tu plan de ElevenLabs no permite esto.'),{codigo:'VOZ_PLAN'});
  const v=await abre({voz_voces:()=>({voces:VOCES_PRO}),voz_elige:()=>{throw mal}},{estado:{voz_pro:CON_PRO}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  const lista=dentro(v.ids.ajusteCuerpo.children[0],'select').at(-1);
  lista.value='v-mateo';
  await lista.onchange();
  assert.equal(lista.value,'v-valeria');
  assert.match(v.ids.aviso.textContent,/no permite esto/);
});

test('Con voz profesional cada frase suena con su audio, también en línea',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Son las cinco.'},{t:'voz',n:1},FIN],voz:()=>new Blob(['ID3'],{type:'audio/mpeg'})},
    {estado:{...LINEA,voz_pro:CON_PRO},prepara:dictable(async()=>'')});
  await v.escribe('qué hora es');
  assert.equal(v.caja.sonidos.length,1);
  assert.deepEqual(v.dichoSistema,[],'habló también con la voz del navegador');
});

test('Si la voz profesional falla lo dice con el motivo, una vez, y habla la otra',async()=>{
  const rota={...CON_PRO,porque:'Se han acabado los caracteres de tu plan de ElevenLabs. You have 0 credits remaining.'};
  const fin={...FIN,tiempos:{piensa:0.5,escribe:0.2,muda:true,total:0.9}};
  // Al abrir iba bien; falla al decir la primera frase, y el estado de después lo cuenta.
  let veces=0;
  const v=await abre({turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},fin],
    estado:()=>({...ESTADO,...LINEA,voz_pro:veces++<1?CON_PRO:rota})},{prepara:dictable(async()=>'')});
  assert.equal(v.ids.aviso.hidden,true);
  await v.escribe('hola');
  await new Promise(r=>setTimeout(r,10));
  assert.deepEqual(v.dichoSistema,['Hola.']);
  assert.match(v.ids.aviso.textContent,/La voz profesional ha fallado.*0 credits remaining/);
  assert.match(v.lineas().at(-1)[1],/voz profesional: falló/);
  v.ids.aviso.hidden=true;v.ids.aviso.textContent='';
  await v.escribe('otra');
  await new Promise(r=>setTimeout(r,10));
  assert.equal(v.ids.aviso.hidden,true,'repitió el mismo aviso en cada turno');
});

// ───── La voz gratis del navegador, a elegir ─────────────────────
const conLista=(usadas,voces=VOCES)=>c=>{
  c.speechSynthesis={getVoices:()=>voces,cancel(){},resume(){},
    speak:u=>{usadas.push([u.voice.name,u.text]);setTimeout(()=>{u.onstart();u.onend()},1)}};
};

test('El botón «voz» enseña las voces gratis del navegador, deja oírlas y guarda la elegida',async()=>{
  const usadas=[], guardadas=[];
  const v=await abre({voz_navegador:c=>{guardadas.push(c.nombre);return {...ESTADO,...LINEA,voz_navegador:c.nombre}},
                      turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},FIN]},
    {estado:LINEA,prepara:c=>{conLista(usadas)(c);dictable(async()=>'')(c)}});
  v.ids.voz.onclick();
  const caja=v.ids.ajusteCuerpo.children[0];
  assert.match(caja.textContent,/Voz del navegador \(gratis\)\. Edge trae 2 voces naturales en español: en línea, gratis y sin límite/);
  const lista=dentro(caja,'select')[0];
  // Solo las que hablan español, y las naturales primero.
  assert.equal(lista.children.map(o=>o.textContent).join(' | '),
    'Dalia (Natural) · es-MX · natural, en línea | Alvaro (Natural) · es-ES · natural, en línea | Helena · es-ES · de Windows');
  assert.equal(lista.value,'Microsoft Dalia Online (Natural) - Spanish (Mexico)');
  lista.value='Microsoft Alvaro Online (Natural) - Spanish (Spain)';
  await boton(caja,'oír').onclick();
  assert.equal(usadas.length,1);
  assert.equal(usadas[0][0],'Microsoft Alvaro Online (Natural) - Spanish (Spain)');
  assert.match(usadas[0][1],/Así sueno con esta voz/);
  assert.equal(v.ver().etapa,'reposo');
  assert.equal(guardadas.length,0,'oírla no es elegirla');
  await lista.onchange();
  assert.equal(guardadas.join(),'Microsoft Alvaro Online (Natural) - Spanish (Spain)');
  assert.equal(v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v,'Alvaro (Natural) · es-ES · natural, en línea');
  // Y desde ahí habla con ella.
  boton(caja,'cerrar').onclick();
  usadas.length=0;
  await v.escribe('hola');
  assert.equal(usadas.map(u=>u[0]).join(),'Microsoft Alvaro Online (Natural) - Spanish (Spain)');
});

test('La voz elegida se recuerda al abrir; si este PC no la tiene, habla la que mejor encaja',async()=>{
  const fila=v=>v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v;
  const suya=await abre({},{estado:{...LINEA,voz_navegador:'Microsoft Helena - Spanish (Spain)'},prepara:c=>{conLista([])(c);dictable(async()=>'')(c)}});
  assert.equal(fila(suya),'Helena · es-ES · de Windows');
  const otra=await abre({},{estado:{...LINEA,voz_navegador:'Microsoft Catalina Online (Natural) - Spanish (Chile)'},prepara:c=>{conLista([])(c);dictable(async()=>'')(c)}});
  assert.equal(fila(otra),'Dalia (Natural) · es-MX · natural, en línea');
});

test('Sin voces naturales en el navegador lo dice, y dónde están las gratis',async()=>{
  const v=await abre({},{estado:LINEA,prepara:c=>{conLista([],VOCES.slice(0,2))(c);dictable(async()=>'')(c)}});
  v.ids.voz.onclick();
  const caja=v.ids.ajusteCuerpo.children[0];
  assert.match(caja.textContent,/solo está la voz de Windows, la que suena a robot\. Las naturales gratis vienen con Microsoft Edge/);
  assert.equal(dentro(caja,'select')[0].children.length,1);
});

test('Una voz que no suena al oírla se dice, sin dejar la pantalla colgada',async()=>{
  const v=await abre({},{estado:LINEA,prepara:c=>{
    c.LIV_ARRANCA=20;dictable(async()=>'')(c);
    c.speechSynthesis={getVoices:()=>VOCES,cancel(){},resume(){},speak(){}};      // nunca da señal
  }});
  v.ids.voz.onclick();
  const caja=v.ids.ajusteCuerpo.children[0];
  await boton(caja,'oír').onclick();
  assert.match(v.ids.aviso.textContent,/Esa voz no ha sonado en este PC/);
  assert.equal(boton(caja,'oír').disabled,false);
  assert.equal(v.ver().etapa,'reposo');
});

test('Si el navegador rechaza la voz al ir a hablar, se dice en vez de quedarse colgada',async()=>{
  const v=await abre({},{estado:LINEA,prepara:c=>{
    dictable(async()=>'')(c);
    c.speechSynthesis={getVoices:()=>VOCES,cancel(){},resume(){},speak(){throw new TypeError('no es una voz')}};
  }});
  v.ids.voz.onclick();
  const caja=v.ids.ajusteCuerpo.children[0];
  await boton(caja,'oír').onclick();
  assert.match(v.ids.aviso.textContent,/Esa voz no ha sonado en este PC/);
  assert.equal(boton(caja,'oír').disabled,false,'el botón se quedó apagado');
});

// ───── Mi voz de este PC, escuchando en línea ─────────────────────
const PLAN_SI={plan:{voz_natural:true,donde:'cuda',frase:'',porque:'la NVIDIA GeForce RTX 3060 tiene 12 GB'},falta:[],texto:'RTX 3060'};
const PLAN_NO={plan:{voz_natural:false,donde:'cpu',frase:'',porque:'no tiene tarjeta NVIDIA'},falta:[],texto:'sin tarjeta'};
const VOZ_NO={instalada:false,viva:false,donde:'',porque:''};
const VOZ_VIVA={instalada:true,viva:true,donde:'cuda',porque:''};
const VOZ_CARGA={instalada:true,viva:false,donde:'',porque:''};
const filaVoz=v=>v.cara.filter(c=>c[0]==='lecturas').at(-1)[1].find(f=>f.t==='voz').v;
const seccionMia=caja=>caja.children.find(k=>k.tag==='p'&&/Mi voz, generada en este PC/.test(k.textContent));

test('En línea, la voz de este PC se ofrece si está instalada, y se pone con un botón',async()=>{
  const pedidos=[];
  let puesta=false;
  const estadoDe=()=>({...ESTADO,...LINEA,equipo:PLAN_SI,voz:VOZ_VIVA,voz_pc:puesta});
  const v=await abre({estado:estadoDe,voz_pc:c=>{pedidos.push(c.usar);puesta=c.usar;return estadoDe()}},
    {prepara:c=>{conLista([])(c);dictable(async()=>'')(c)}});
  assert.equal(filaVoz(v),'Dalia (Natural) · es-MX · natural, en línea');
  v.ids.voz.onclick();
  let caja=v.ids.ajusteCuerpo.children[0];
  assert.match(seccionMia(caja).textContent,/La voz con carácter que elegiste.*no cuesta nada y lo que digo no sale de aquí.*te sigo escuchando en línea/);
  await boton(caja,'usar mi voz del PC').onclick();
  assert.deepEqual(pedidos,[true]);
  assert.equal(filaVoz(v),'natural, la mía · gráfica');
  assert.match(v.ids.pie.textContent,/tu voz pasa por el servicio de voz del navegador · lo que digo se genera en este PC/);
  assert.match(v.ids.ajusteDice.textContent,/Voy a hablar con mi voz de este PC/);
  // La caja se repinta con el botón de quitarla.
  caja=v.ids.ajusteCuerpo.children.find(k=>k.id==='modos');
  await boton(caja,'dejar de usar mi voz del PC ✓').onclick();
  assert.deepEqual(pedidos,[true,false]);
  assert.equal(filaVoz(v),'Dalia (Natural) · es-MX · natural, en línea');
  assert.doesNotMatch(v.ids.pie.textContent,/se genera en este PC/);
});

test('Con mi voz del PC puesta, cada frase suena con su audio y no con la del navegador',async()=>{
  const usadas=[];
  const v=await abre({turno:()=>[{t:'texto',d:'Son las cinco.'},{t:'voz',n:1},FIN],voz:()=>new Blob(['RIFF'],{type:'audio/wav'})},
    {estado:{...LINEA,equipo:PLAN_SI,voz:VOZ_VIVA,voz_pc:true},prepara:c=>{conLista(usadas)(c);dictable(async()=>'')(c)}});
  await v.escribe('qué hora es');
  assert.equal(v.caja.sonidos.length,1);
  assert.deepEqual(usadas,[]);
});

test('Mientras mi voz del PC carga lo dice, habla la del navegador, y no lo llama fallo',async()=>{
  const usadas=[];
  const fin={...FIN,tiempos:{piensa:0.5,escribe:0.2,muda:true,total:0.9}};
  const cargando={...ESTADO,...LINEA,equipo:PLAN_SI,voz:VOZ_CARGA,voz_pc:true};
  let lista=false;
  const v=await abre({estado:()=>lista?{...cargando,voz:VOZ_VIVA}:cargando,turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},fin]},
    {prepara:c=>{conLista(usadas)(c);dictable(async()=>'')(c)}});
  assert.equal(v.ids.aviso.textContent,'Cargando mi voz en la gráfica… Mientras tanto hablo con la del navegador.');
  assert.equal(filaVoz(v),'natural, la mía · cargando');
  await v.escribe('hola');
  await new Promise(r=>setTimeout(r,10));
  assert.equal(usadas.map(u=>u[1]).join(),'Hola.');
  assert.match(v.lineas().at(-1)[1],/mi voz del PC: aún cargando/);
  assert.doesNotMatch(v.lineas().at(-1)[1],/falló/);
  // Cuando acaba de cargar, el aviso se quita y la fila lo dice.
  lista=true;
  await vm.runInContext('esperaVoz(5,20)',v.caja);
  assert.equal(v.ids.aviso.hidden,true);
  assert.equal(filaVoz(v),'natural, la mía · gráfica');
});

test('Tras un rato callada mi voz descansa: se dice, y no se anuncia como si cargara',async()=>{
  const reposo={...VOZ_CARGA,reposo:true};
  const v=await abre({},{estado:{...LINEA,equipo:PLAN_SI,voz:reposo,voz_pc:true},prepara:c=>{conLista([])(c);dictable(async()=>'')(c)}});
  assert.equal(filaVoz(v),'natural, la mía · en reposo');
  assert.equal(v.ids.aviso.hidden,true,'anunció una carga que no hay');
});

test('Si mi voz del PC falla, se dice con su motivo y habla la del navegador',async()=>{
  const rota={...VOZ_CARGA,porque:'La grafica solo tiene 812 MB libres de 8192 y la voz necesita unos 3700.'};
  const fin={...FIN,tiempos:{piensa:0.5,escribe:0.2,muda:true,total:0.9}};
  const usadas=[];
  const v=await abre({turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},fin]},
    {estado:{...LINEA,equipo:PLAN_SI,voz:rota,voz_pc:true},prepara:c=>{conLista(usadas)(c);dictable(async()=>'')(c)}});
  assert.match(v.ids.aviso.textContent,/Mi voz de este PC ha fallado y he hablado con la del navegador\. Motivo: La grafica solo tiene 812 MB libres/);
  assert.equal(filaVoz(v),'Dalia (Natural) · es-MX · natural, en línea');
  await v.escribe('hola');
  await new Promise(r=>setTimeout(r,10));
  assert.equal(usadas.length,1);
  assert.match(v.lineas().at(-1)[1],/voz natural: falló/);
});

test('Una gráfica casi llena con mi voz dentro se avisa, con los números',async()=>{
  const justa={...VOZ_VIVA,justa:true,sitio:[120,8192]};
  const v=await abre({},{estado:{...LINEA,equipo:PLAN_SI,voz:justa,voz_pc:true},prepara:c=>{conLista([])(c);dictable(async()=>'')(c)}});
  assert.match(v.ids.aviso.textContent,/La gráfica se ha quedado casi llena con mi voz cargada \(120 MB libres de 8192\): irá a tirones/);
});

test('Sin instalar, mi voz del PC se ofrece con su tamaño, y el botón la pide y la instala',async()=>{
  const pedidos=[], instaladas=[];
  const base={...ESTADO,...LINEA,equipo:PLAN_SI,voz:VOZ_NO,voz_pc:false};
  const v=await abre({estado:()=>base,voz_pc:c=>{pedidos.push(c.usar);return {...base,voz_pc:true}},
    instala:c=>{instaladas.push(c.voz);return {...base,voz_pc:true}}},
    {prepara:c=>{conLista([])(c);dictable(async()=>'')(c)}});
  v.ids.voz.onclick();
  const caja=v.ids.ajusteCuerpo.children[0];
  assert.match(seccionMia(caja).textContent,/Hay que instalarla: son unos 9 GB/);
  await boton(caja,'instalar mi voz del PC').onclick();
  await new Promise(r=>setTimeout(r,10));
  assert.deepEqual(pedidos,[true]);
  assert.deepEqual(instaladas,[true]);
  assert.ok(!v.ids.ajusteCuerpo.children.includes(caja),'la caja se quedó tapando la instalación');
});

test('En un PC que no puede con mi voz se dice por qué, sin botón que no va a funcionar',async()=>{
  const v=await abre({},{estado:{...LINEA,equipo:PLAN_NO,voz:VOZ_NO,voz_pc:false},prepara:c=>{conLista([])(c);dictable(async()=>'')(c)}});
  v.ids.voz.onclick();
  const caja=v.ids.ajusteCuerpo.children[0];
  assert.match(seccionMia(caja).textContent,/Este PC no puede con ella: no tiene tarjeta NVIDIA\. Pide una tarjeta NVIDIA con 8 GB o más/);
  assert.equal(boton(caja,'usar mi voz del PC'),undefined);
  assert.equal(boton(caja,'instalar mi voz del PC'),undefined);
});

test('En el modo «en este PC» no se ofrece aparte: ya habla con ella',async()=>{
  const v=await abre({},{estado:{equipo:PLAN_SI,voz:VOZ_VIVA}});
  v.ids.voz.onclick();
  assert.equal(seccionMia(v.ids.ajusteCuerpo.children[0]),undefined);
});

// ───── El ritmo al hablar ─────────────────────
// Las voces sintéticas, tal cual salen, hablan despacio: suena a lectura, no a conversación.
const conRitmo=dichas=>c=>{
  c.speechSynthesis={getVoices:()=>VOCES,cancel(){},resume(){},
    speak:u=>{dichas.push([u.text,u.rate]);setTimeout(()=>{u.onstart();u.onend()},1)}};
};
const barraDe=caja=>caja.children.find(k=>k.tag==='input'&&k.type==='range');
const seccionRitmo=caja=>caja.children.find(k=>k.tag==='p'&&/Ritmo al hablar/.test(k.textContent));

test('La voz del navegador habla de partida algo más deprisa que tal cual, y al ritmo guardado si lo hay',async()=>{
  const dichas=[];
  const turno=()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},FIN];
  const v=await abre({turno},{estado:LINEA,prepara:c=>{conRitmo(dichas)(c);dictable(async()=>'')(c)}});
  await v.escribe('hola');
  assert.deepEqual(dichas,[['Hola.',1.15]]);
  const dichas2=[];
  const w=await abre({turno},{estado:{...LINEA,velocidad:1.4},prepara:c=>{conRitmo(dichas2)(c);dictable(async()=>'')(c)}});
  await w.escribe('hola');
  assert.deepEqual(dichas2,[['Hola.',1.4]]);
});

test('La voz del navegador dice «Liv»: en mayúsculas lo deletrearía o lo leería como el número romano',async()=>{
  const dichas=[];
  const turno=()=>[{t:'texto',d:'Soy LIV, a tu lado.'},{t:'muda',d:'Soy LIV, a tu lado.'},FIN];
  const v=await abre({turno},{estado:LINEA,prepara:c=>{conRitmo(dichas)(c);dictable(async()=>'')(c)}});
  await v.escribe('quién eres');
  assert.deepEqual(dichas.map(d=>d[0]),['Soy Liv, a tu lado.']);
});

test('El audio de la voz del PC y de la profesional suena al mismo ritmo, sin subir el tono',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Son las cinco.'},{t:'voz',n:1},FIN],voz:()=>new Blob(['ID3'],{type:'audio/mpeg'})},
    {estado:{...LINEA,voz_pro:CON_PRO,velocidad:1.3},prepara:dictable(async()=>'')});
  await v.escribe('qué hora es');
  const sonido=v.caja.sonidos[0];
  assert.equal(sonido.playbackRate,1.3);
  assert.equal(sonido.defaultPlaybackRate,1.3,'el navegador vuelve al ritmo por defecto al cargar el audio');
  assert.equal(sonido.preservesPitch,true);
});

test('Un ritmo guardado que no tiene sentido no rompe la voz: se usa el de partida',async()=>{
  const dichas=[];
  const v=await abre({turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},FIN]},
    {estado:{...LINEA,velocidad:'mucho'},prepara:c=>{conRitmo(dichas)(c);dictable(async()=>'')(c)}});
  await v.escribe('hola');
  assert.deepEqual(dichas,[['Hola.',1.15]]);
});

test('El botón «voz» deja regular el ritmo con una barra, lo guarda y se nota en la frase siguiente',async()=>{
  const dichas=[], pedidas=[];
  let puesta=1.15;
  const estadoDe=()=>({...ESTADO,...LINEA,velocidad:puesta});
  const v=await abre({estado:estadoDe,velocidad:c=>{pedidas.push(c.valor);puesta=c.valor;return estadoDe()},
      turno:()=>[{t:'texto',d:'Hola.'},{t:'muda',d:'Hola.'},FIN]},
    {prepara:c=>{conRitmo(dichas)(c);dictable(async()=>'')(c)}});
  v.ids.voz.onclick();
  const caja=v.ids.ajusteCuerpo.children[0];
  assert.match(seccionRitmo(caja).textContent,/Ritmo al hablar\. Mueve la barra a la derecha para que hable más deprisa\. Vale para cualquier voz\. Ahora: ×1,15 · de conversación/);
  const barra=barraDe(caja);
  assert.deepEqual([barra.min,barra.max,barra.step,barra.value],['0.8','1.6','0.05','1.15']);
  // Mientras se mueve dice cuánto, sin guardar todavía.
  barra.value='1.35';
  barra.oninput();
  assert.match(seccionRitmo(caja).textContent,/Ahora: ×1,35 · rápida/);
  assert.deepEqual(pedidas,[]);
  await barra.onchange();
  assert.deepEqual(pedidas,[1.35]);
  boton(caja,'cerrar').onclick();
  await v.escribe('hola');
  assert.deepEqual(dichas,[['Hola.',1.35]]);
});

test('«Oír a este ritmo» dice una muestra con la voz puesta, a ese ritmo',async()=>{
  const dichas=[];
  const v=await abre({},{estado:{...LINEA,velocidad:1.25},prepara:c=>{conRitmo(dichas)(c);dictable(async()=>'')(c)}});
  v.ids.voz.onclick();
  const caja=v.ids.ajusteCuerpo.children[0];
  await boton(caja,'oír a este ritmo').onclick();
  assert.equal(dichas.length,1);
  assert.match(dichas[0][0],/Así hablo a este ritmo/);
  assert.equal(dichas[0][1],1.25);
  assert.equal(boton(caja,'oír a este ritmo').disabled,false);
  assert.equal(v.ver().etapa,'reposo');
  // Con la voz profesional, la muestra la dice ella.
  const pedidos=[];
  const w=await abre({di:c=>{pedidos.push(c.texto);return new Blob(['ID3'],{type:'audio/mpeg'})}},
    {estado:{...LINEA,voz_pro:CON_PRO,velocidad:1.25},prepara:c=>{conRitmo(dichas)(c);dictable(async()=>'')(c)}});
  w.ids.voz.onclick();
  await boton(w.ids.ajusteCuerpo.children[0],'oír a este ritmo').onclick();
  assert.equal(pedidos.length,1);
  assert.equal(w.caja.sonidos.length,1);
  assert.equal(w.caja.sonidos[0].playbackRate,1.25);
  assert.equal(dichas.length,1,'habló también la del navegador');
});

test('Si el ritmo no se puede guardar, se dice y la barra vuelve a donde estaba',async()=>{
  const mal=Object.assign(Error('Esa velocidad no es un número.'),{codigo:'VELOCIDAD_RARA'});
  const v=await abre({velocidad:()=>{throw mal}},{estado:{...LINEA,velocidad:1.15},prepara:c=>{conRitmo([])(c);dictable(async()=>'')(c)}});
  v.ids.voz.onclick();
  const caja=v.ids.ajusteCuerpo.children[0];
  const barra=barraDe(caja);
  barra.value='1.5';
  await barra.onchange();
  assert.equal(barra.value,'1.15');
  assert.match(v.ids.aviso.textContent,/no es un número/);
  assert.match(seccionRitmo(caja).textContent,/×1,15/);
});

test('Una imagen puesta sale con lo que dices, se ve en tu mensaje, y sola vale como «mira esto»',async()=>{
  const v=await abre({turno:[{t:'texto',d:'Un ducto.'},FIN]&&(()=>[{t:'texto',d:'Un ducto.'},FIN])});
  v.caja.fotos=[{n:1,nombre:'corte.png',url:'blob:1'}];
  await v.escribe('¿qué es esto?');
  const mio=v.ids.hablado.children[0];
  assert.equal(mio.className,'pides');
  assert.deepEqual(mio.children[0].children.map(i=>[i.src,i.alt]),[['blob:1','corte.png']]);
  assert.deepEqual(v.taller,['listas','trae'],'espera a que suba, y al acabar mira si han vuelto');
  v.caja.fotos=[{n:2,nombre:'b.png',url:'blob:2'}];
  await v.escribe('');
  assert.equal(v.llamo('turno')[1][1].texto,'Mira esto.');
});
test('Lo que escribe con formato sale con su estructura, y lo corto tal cual',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Son dos:\n- **uno**\n'},{t:'texto',d:'- dos'},FIN]});
  await v.escribe('dime');
  const suyo=v.ids.hablado.children[1];
  assert.deepEqual(suyo.children.map(k=>k.tag),['p','ul']);
  assert.deepEqual(suyo.children[1].children.map(k=>k.textContent),['uno','dos']);
  assert.deepEqual(v.lineas()[1][0],'dice leida');
});
test('Soltar una imagen fuera del correo es mandársela a LIV; otra cosa se explica',async()=>{
  const v=await abre();
  const suelta=files=>v.pasa('drop',{dataTransfer:{types:['Files'],files,items:[]},preventDefault(){}});
  suelta([{name:'a.png',type:'image/png'}]);
  assert.deepEqual(v.taller,[['recibe',1]]);
  assert.deepEqual(v.escena('escribir'),[true]);
  suelta([{name:'a.dwg',type:''}]);
  assert.match(v.ids.aviso.textContent,/soltar imágenes y documentos, no carpetas/);
});

// ───── La conversación fluida: ElevenLabs oye y habla, Claude piensa y hace ─────────────────────
// El oído en directo, de mentira: guarda con qué se abrió y deja a la prueba decir frases. Las cuentas
// de qué es eco y qué eres tú son las de verdad.
const ESCUCHA=vm.runInNewContext(ui('escucha.js')+'\n;LivEscucha',{window:{}});
const FLUIDA={modo:'fluida',fluida:{clave:true},
  voz_pro:{clave:true,activa:true,voz:'v1',nombre:'Valeria',modelo:'eleven_v4_turbo',porque:''}};
const PASE={pase:'pase-de-un-uso',donde:'wss://api.elevenlabs.io/x',oidos:[{model_id:'scribe_v3_live'}]};
function oido(falla=null){
  const a={manos:null,cerrada:0,abiertas:0,oido:'scribe_v3_live',caidas:0,cierra(){a.cerrada++}};
  a.lib={...ESCUCHA,abre:async(pase,manos)=>{
    a.abiertas++;
    if(falla)throw typeof falla==='function'?falla():falla;
    a.dado=await pase();a.manos=manos;
    return a;
  }};
  a.dice=t=>{a.manos.parcial(t);a.manos.dicho(t)};
  return a;
}
// Lo que contesta Claude a cada turno, por orden.
const CLAUDE=(...respuestas)=>{let n=0;return ()=>[{t:'texto',d:respuestas[Math.min(n,respuestas.length-1)]},{t:'voz',n:++n},FIN]};
const fluida=async(rutas={},a=oido(),estado={},prepara=()=>{})=>{
  const v=await abre({fluida_pase:()=>PASE,voz:wav,turno:CLAUDE('Hecho.'),...rutas},
    {estado:{...FLUIDA,...estado},prepara:c=>{c.LivEscucha=a.lib;prepara(c)}});
  return {v,a};
};
const charlando=async(...x)=>{const r=await fluida(...x);r.v.ids.mic.onclick();await espera();return r};
const espera=(ms=15)=>new Promise(r=>setTimeout(r,ms));

test('Fluida: lo que dices va a Claude por el turno de siempre; no hay otro que piense',async()=>{
  const {v,a}=await charlando();
  assert.deepEqual({...v.ver()},{etapa:'escuchando',ocupada:false,viva:true,cerrada:false});
  assert.equal(a.dado.pase,'pase-de-un-uso');
  a.dice('apunta llamar a Hidrotec');
  await espera(40);
  assert.deepEqual(v.llamo('turno').map(c=>({...c[1]})),[{texto:'apunta llamar a Hidrotec'}]);
  assert.deepEqual(v.lineas(),[['pides','apunta llamar a Hidrotec'],['dice','Hecho.']]);
  assert.equal(v.llamo('voz').length,1,'la voz es la de cada frase de Claude');
  assert.deepEqual({...v.ver()},{etapa:'escuchando',ocupada:false,viva:true,cerrada:false},'y sigue escuchando');
  assert.deepEqual(v.llamadas.map(c=>c[0]).filter(r=>/^fluida/.test(r)),['fluida_pase']);
});

test('Fluida: hablarle encima la calla, y lo que estaba haciendo lo termina; después atiende lo nuevo',async()=>{
  const turnos=[];
  const {v,a}=await charlando({turno:async c=>{turnos.push(c.texto);
    if(turnos.length===1){return [{t:'texto',d:'Voy a repasar las citas de la semana entera.'},{t:'voz',n:1},{t:'accion',ve:'agenda',ok:true},{t:'voz',n:2},FIN]}
    return [{t:'texto',d:'Vale.'},{t:'voz',n:3},FIN]}},oido(),{},c=>{c.autoFin=false});
  a.dice('repasa la semana');
  await espera(30);
  assert.equal(v.ver().etapa,'respondiendo');
  a.manos.parcial('no');
  assert.equal(v.llamo('calla').length,0,'una palabra suelta no basta');
  a.manos.parcial('no espera mejor mañana');
  assert.equal(v.llamo('calla').length,1);
  a.manos.dicho('no espera, mejor mañana');
  v.caja.autoFin=true;
  await espera(150);
  assert.deepEqual(turnos,['repasa la semana','no espera, mejor mañana']);
  assert.ok(v.lineas().some(([c,t])=>/hace/.test(c)&&t==='agenda'),'el paso se hizo y se ve');
  assert.equal(a.cerrada,0,'cortarla no cuelga');
});

test('Fluida: su propia voz por los altavoces ni la corta ni se toma por una orden',async()=>{
  const {v,a}=await charlando({turno:CLAUDE('Mañana tienes la llamada con Hidrotec a las diez y la visita de obra.')},oido(),{},c=>{c.autoFin=false});
  a.dice('qué tengo mañana');
  await espera(30);
  a.manos.parcial('la llamada con Hidrotec');
  a.manos.parcial('la llamada con hidrotec a las 10 y la visita de obra');
  a.manos.dicho('La llamada con Hidrotec a las 10 y la visita de obra.');
  assert.equal(v.llamo('calla').length,0);
  await espera();
  assert.equal(v.llamo('turno').length,1);
});

test('Fluida: contestar con sus mismas palabras, cuando ya ha callado, sí es una respuesta',async()=>{
  const {v,a}=await charlando({turno:CLAUDE('¿La pongo a las diez o a las once?','Puesta.')});
  a.dice('pon la llamada');
  await espera(450);
  a.dice('a las once');
  await espera(40);
  assert.deepEqual(v.llamo('turno').map(c=>c[1].texto),['pon la llamada','a las once']);
});

test('Fluida: «calla» la calla y no se le manda a Claude; con ella trabajando, sigue con lo suyo',async()=>{
  let acaba;
  const {v,a}=await charlando({turno:()=>new Promise(r=>{acaba=()=>r([{t:'texto',d:'Listo.'},{t:'voz',n:1},FIN])})});
  a.dice('ordena la carpeta');
  await espera();
  assert.equal(v.ver().etapa,'pensando');
  a.dice('cállate, por favor');
  assert.equal(v.llamo('calla').length,1);
  assert.equal(v.ids.estado.textContent,'callada · sigo con ello');
  acaba();
  await espera(40);
  assert.equal(v.llamo('turno').length,1);
  assert.deepEqual(v.lineas().at(-1),['dice','Listo.'],'lo que dice se lee');
  assert.equal((v.caja.sonidos||[]).length,0,'y no suena');
  a.dice('gracias');
  await espera();
  acaba();
  await espera(40);
  assert.equal(v.caja.sonidos.length,1,'a lo siguiente vuelve a hablar');
});

test('Fluida: la cara, la tecla de llamada y el botón la callan también mientras trabaja; Esc, solo si habla',async()=>{
  for(const gesto of [v=>v.ids.nucleo.onclick(),v=>v.manos().calla(),
      async v=>{v.caja.pulsa=true;await v.relojes.find(([,ms])=>ms===1500)[0]()}]){
    const {v,a}=await charlando({turno:()=>new Promise(()=>{}),pulso:()=>({llamada:true,avisos:[]})});
    a.dice('ordena la carpeta');
    await espera();
    v.tecla('Escape');
    assert.equal(v.llamo('calla').length,0,'Esc vuelve con ella, como siempre');
    await gesto(v);
    assert.equal(v.llamo('calla').length,1);
    assert.equal(a.cerrada,0,'callarla no cuelga');
  }
});

test('Fluida: lo que dices mientras trabaja no se pierde: se lo pasa al acabar, junto',async()=>{
  const acaban=[];
  const {v,a}=await charlando({turno:()=>new Promise(r=>acaban.push(()=>r([{t:'texto',d:'Hecho.'},FIN])))});
  a.dice('abre el correo');
  await espera();
  a.dice('y luego la agenda');
  a.dice('la del lunes');
  await espera(80);
  assert.equal(acaban.length,1);
  acaban[0]();
  await espera(120);
  assert.deepEqual(v.llamo('turno').map(c=>c[1].texto),['abre el correo','y luego la agenda\nla del lunes']);
});

test('Fluida: al colgar dice cuánto ha durado y lo que ha costado el micrófono',async()=>{
  const {v}=await charlando({turno:CLAUDE('Hola.')});
  v.ids.mic.onclick();await espera();
  assert.ok(v.lineas().some(([,t])=>/^conversación de .* · micrófono de ElevenLabs 0,000 \$$/.test(t)),JSON.stringify(v.lineas()));
});

test('Fluida: cuando nadie habla lo pone, y al colgar solo cuenta lo que ElevenLabs ha cobrado',async()=>{
  const {v,a}=await charlando({turno:CLAUDE('Hola.')});
  a.manos.duerme(true);
  assert.equal(v.ids.estado.textContent,'atenta · sin gastar');
  a.manos.duerme(false);
  assert.notEqual(v.ids.estado.textContent,'atenta · sin gastar');
  a.segundos=()=>36;
  v.ids.mic.onclick();await espera();
  assert.ok(v.lineas().some(([,t])=>/micrófono de ElevenLabs 0,002 \$/.test(t)),JSON.stringify(v.lineas()));
});

test('Fluida: lo escrito entra en la conversación, y un aviso o un encargo los dice su voz',async()=>{
  const dichos=[];
  const {v}=await charlando({di:c=>{dichos.push(c.texto);return wav()},
    pulso:()=>({llamada:false,avisos:[{texto:'En 10 minutos: Reunión de obra.',cita:3}],encargos:[{n:1,titulo:'Resumir',como:'hecho',dice:'El resumen está en Documentos.'}]})},
    oido(),{voz:{instalada:false,viva:false,donde:'',porque:''}});
  await v.escribe('abre la agenda');
  await espera(40);
  assert.deepEqual(v.llamo('turno').map(c=>c[1].texto),['abre la agenda']);
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await espera(40);
  assert.deepEqual(dichos,['En 10 minutos: Reunión de obra.','El resumen está en Documentos.'],'con la voz de ElevenLabs aunque este PC no tenga la suya');
  assert.equal(v.ver().etapa,'escuchando');
});

test('Un encargo que se cortó al cerrarse LIV se cuenta al abrirla: qué es, y lo que consta',async()=>{
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:[{n:1,titulo:'Resumir',como:'cortado',corto:'LIV se cerró a mitad de «Resumir».',
    dice:'LIV se cerró a mitad de «Resumir». Iba a hacer «escribir resumen.docx»: puede estar hecho, o a medias.'}]})});
  await v.relojes.find(([,ms])=>ms===1500)[0]();
  await espera(20);
  const dice=v.lineas().map(([,t])=>t);
  assert.ok(dice.includes('encargo · Resumir · se cortó'),JSON.stringify(dice));
  assert.ok(dice.includes('LIV se cerró a mitad de «Resumir».'));
});

test('Fluida: despedirse la despide y cuelga; «cuelga» cierra el micrófono sin molestar a Claude; un ruido no es nada',async()=>{
  const {v,a}=await charlando({turno:CLAUDE('Hasta luego.')});
  a.dice('(música de fondo)');a.dice('...');
  await espera();
  assert.equal(v.llamo('turno').length,0);
  a.dice('eso es todo, gracias');
  await espera(60);
  assert.equal(v.llamo('turno').length,1);
  assert.deepEqual([a.cerrada,v.ver().viva,v.ver().etapa],[1,false,'reposo']);
  v.ids.mic.onclick();
  await espera();
  a.dice('cuelga');
  await espera();
  assert.equal(v.llamo('turno').length,1);
  assert.equal(a.cerrada,2);
});

test('Fluida: colgar a media tarea cierra el micrófono y la tarea se termina',async()=>{
  let acaba;
  const {v,a}=await charlando({turno:()=>new Promise(r=>{acaba=()=>r([{t:'accion',ve:'crear proyecto',ok:true},{t:'texto',d:'Creado.'},FIN])})});
  a.dice('crea el proyecto');
  await espera();
  v.ids.mic.onclick();
  assert.equal(a.cerrada,1);
  assert.equal(v.ver().ocupada,true);
  acaba();
  await espera(40);
  assert.deepEqual(v.lineas().at(-1),['dice','Creado.']);
  assert.equal(v.ver().etapa,'reposo');
  const apunte=v.llamo('fluida_apunta')[0][1];
  assert.deepEqual([apunte.oido,apunte.turnos,apunte.cortes],['scribe_v3_live',1,0]);
});

test('Fluida: dos minutos sin que nadie diga nada cierran el micrófono; trabajando no cuentan',async()=>{
  let acaba;
  const {v,a}=await charlando({turno:()=>new Promise(r=>{acaba=()=>r([FIN])})},oido(),{},c=>{c.LIV_CALLADA=60});
  const vigila=v.relojes.findLast(([,ms])=>ms===1000)[0];
  a.dice('ordena la carpeta');
  await espera(90);
  vigila();
  assert.equal(a.cerrada,0);
  acaba();
  await espera(90);
  vigila();
  assert.equal(a.cerrada,1);
  assert.ok(v.lineas().some(([,t])=>t==='micrófono cerrado por silencio'));
});

test('Fluida: si a la clave le falta el permiso, lo dice y sigue escuchando con el navegador, con Claude igual',async()=>{
  const sin=()=>Object.assign(Error('A tu clave le falta el permiso «Speech to Text». [CLAVE_VOZ_PERMISO]'),{codigo:'CLAVE_VOZ_PERMISO'});
  const frases=['abre la agenda'];
  const {v,a}=await charlando({},oido(sin),{},c=>{
    c.LivOido={...c.LivOido,dictable:true,dicta:async sigue=>{if(frases.length)return frases.shift();while(sigue())await espera(5);return ''}};
  });
  await espera(60);
  assert.equal(a.abiertas,1,'no insiste por su cuenta');
  const [clase,texto]=v.lineas()[0];
  assert.match(clase,/falla/);
  assert.match(texto,/Speech to Text».*navegador.*Esc/);
  assert.doesNotMatch(texto,/CLAVE_VOZ/);
  assert.deepEqual(v.llamo('turno').map(c=>c[1].texto),['abre la agenda']);
  v.ids.mic.onclick();
  await espera(30);
  v.ids.mic.onclick();
  await espera(30);
  assert.equal(a.abiertas,2,'al volver a pulsar se prueba otra vez: puede que ya esté arreglado');
  v.ids.mic.onclick();
});

test('Fluida: sin nada con qué oír, sin micrófono, sin clave o si se corta, se dice y no se queda conectando',async()=>{
  const caso=async(falla,estado={})=>{
    const r=await charlando({voz_voces:()=>({voces:[]})},oido(falla),{oido:{listo:false,porque:'',cual:'',donde:''},...estado});
    await espera(20);
    return r;
  };
  let {v}=await caso(()=>Error('ElevenLabs no contesta.'));
  assert.match(v.ids.aviso.textContent,/ElevenLabs no contesta\. Pulsa el micrófono/);
  assert.deepEqual([v.ver().viva,v.ver().etapa],[false,'reposo']);
  ({v}=await caso(()=>Object.assign(Error('Permission denied'),{name:'NotAllowedError'})));
  assert.match(v.ids.aviso.textContent,/No tengo permiso para usar el micrófono/);
  const sin=await caso(null,{fluida:{clave:false}});
  assert.equal(sin.a.abiertas,0);
  assert.match(sin.v.ids.aviso.textContent,/falta tu clave de ElevenLabs/);
  const {v:w,a}=await charlando();
  a.manos.cae(Error('Se han acabado los créditos de tu plan de ElevenLabs.'));
  assert.match(w.ids.aviso.textContent,/se ha cortado\. Se han acabado los créditos/);
  assert.equal(w.ver().viva,false);
});

test('Fluida: se ofrece con el botón «voz», no en la primera pregunta, y dice quién piensa',async()=>{
  const v=await abre({},{estado:{modo:''}});
  assert.ok(!v.ids.hablado.textContent.includes('Fluida')&&!/ElevenLabs/.test(v.ids.hablado.textContent));
  const {v:w}=await fluida({voz_voces:()=>({voces:[]})});
  w.ids.voz.onclick();
  assert.match(w.ids.ajusteCuerpo.textContent,/Piensa y trabaja Claude, como siempre; ElevenLabs, con tu clave, pone el oído/);
  assert.match(w.ids.pie.textContent,/a Claude, que piensa y trabaja/);
  const filas=w.cara.filter(c=>c[0]==='lecturas').at(-1)[1];
  assert.equal(filas.find(f=>f.t==='cerebro').v,'Opus');
  assert.match(filas.find(f=>f.t==='oído').v,/ElevenLabs · en directo/);
});


// ───── Lo gastado en ElevenLabs ─────────────────────
const consumoDe=caja=>caja.children.find(k=>k.className==='consumo');

// La lectura de ElevenLabs, abajo y a un lado: [lo usado, de cuánto, lo que queda, cuándo se renuevan].
const lecturaVoz=v=>['vozCreditos','vozTope','vozResto','vozVuelve'].map(id=>v.ids[id].textContent);

test('Abajo, a un lado, se ve lo gastado en Claude y en ElevenLabs; sin clave de ElevenLabs ni se pregunta',async()=>{
  const v=await abre({},{estado:{voz_pro:CON_PRO}});
  assert.equal(v.ids.gasto.textContent,'1,50','la cifra sola: el rótulo y «este mes» ya están en la página');
  assert.equal(v.ids.indVoz.hidden,false);
  assert.deepEqual(lecturaVoz(v).slice(0,3),['17.231','de 100.000','quedan 82.769 créditos']);
  assert.match(lecturaVoz(v)[3],/^se renuevan el \d+ [a-zñ]+\.?$/,'el día y el mes en corto: cabe en una línea');
  assert.equal(v.ids.vozBarra.hidden,false);
  assert.equal(v.ids.vozBarra.medidas['--w'],'17.2%','la barra, por donde va lo gastado');
  assert.match(v.ids.indVoz.title,/17\.231 de 100\.000 créditos en este periodo \(17 %\) · se renuevan el \d+ de [a-z]+ · plan creator\./);
  assert.equal(v.ids.indVoz.classList.contains('cae'),false);
  assert.deepEqual(v.llamo('voz_consumo')[0][1],{},'al abrir vale la cuenta guardada: no se fuerza otra petición a ElevenLabs');
  const sin=await abre({},{estado:{voz_pro:SIN_PRO}});
  assert.equal(sin.ids.indVoz.hidden,true);
  assert.equal(sin.llamo('voz_consumo').length,0);
});

test('Cuando quedan pocos créditos de ElevenLabs se nota, y lo que pasa del plan se dice',async()=>{
  const justo=await abre({voz_consumo:()=>({...CONSUMO,usados:93000})},{estado:{voz_pro:CON_PRO}});
  assert.deepEqual([lecturaVoz(justo)[2],justo.ids.vozBarra.medidas['--w'],justo.ids.indVoz.classList.contains('cae')],
                   ['quedan 7.000 créditos','93.0%',true]);
  const v=await abre({voz_consumo:()=>({...CONSUMO,usados:104000,de_mas:1.2})},{estado:{voz_pro:CON_PRO}});
  assert.deepEqual(lecturaVoz(v).slice(0,3),['104.000','de 100.000','créditos agotados · 1,20 USD de más']);
  assert.equal(v.ids.vozBarra.medidas['--w'],'100.0%','la barra no pasa del final');
  assert.equal(v.ids.indVoz.classList.contains('cae'),true);
  assert.match(v.ids.indVoz.title,/y 1,20 USD por encima del plan/);
  // Un plan gratis sin fecha de renovación ni tope conocido no rompe la cuenta: sin tope no hay barra.
  const raro=await abre({voz_consumo:()=>({usados:812,tope:0,vuelve:0,plan:'',de_mas:0,moneda:'usd'})},{estado:{voz_pro:CON_PRO}});
  assert.deepEqual(lecturaVoz(raro),['812','','créditos en este periodo','']);
  assert.equal(raro.ids.vozBarra.hidden,true);
  assert.equal(raro.ids.indVoz.classList.contains('cae'),false);
});

test('Si la clave no deja ver el consumo, se dice por qué en vez de enseñar un cero, y no molesta con un aviso',async()=>{
  const mal=Object.assign(Error('Tu clave de ElevenLabs no tiene permiso para ver el consumo (user_read).'),{codigo:'CLAVE_VOZ_PERMISO'});
  const v=await abre({voz_consumo:()=>{throw mal},voz_voces:()=>({voces:VOCES_PRO})},{estado:{voz_pro:CON_PRO}});
  assert.equal(v.ids.indVoz.hidden,false);
  assert.deepEqual(lecturaVoz(v),['—','','sin dato',''],'una raya, no un cero');
  assert.equal(v.ids.vozBarra.hidden,true);
  assert.match(v.ids.indVoz.title,/user_read/);
  assert.equal(v.ids.aviso.hidden,true,'no ver el consumo no impide nada: no es para un aviso');
  v.ids.voz.onclick();
  await espera();
  assert.match(consumoDe(v.ids.ajusteCuerpo.children[0]).textContent,/^No puedo ver lo que llevas gastado: .*user_read/);
});

test('En la caja de la voz se lee la cuenta entera de ElevenLabs',async()=>{
  const v=await abre({voz_voces:()=>({voces:VOCES_PRO})},{estado:{voz_pro:CON_PRO}});
  v.ids.voz.onclick();
  await espera();
  assert.match(consumoDe(v.ids.ajusteCuerpo.children[0]).textContent,
    /^Llevas gastados 17\.231 de 100\.000 créditos en este periodo \(17 %\) · se renuevan el \d+ de [a-z]+ · plan creator\.$/);
});

test('Después de hablar con la voz profesional, la cuenta de ElevenLabs se pone al día',async()=>{
  let usados=17231;
  const v=await abre({voz_consumo:()=>({...CONSUMO,usados}),
    turno:()=>[{t:'texto',d:'Hecho.'},{t:'voz',n:1},FIN],voz:()=>wav()},{estado:{voz_pro:CON_PRO}});
  assert.equal(v.ids.vozCreditos.textContent,'17.231');
  usados=17237;
  await v.escribe('hazlo');
  await espera();
  assert.deepEqual(lecturaVoz(v).slice(0,3),['17.237','de 100.000','quedan 82.763 créditos']);
  // Sin voz profesional en uso, un turno no gasta en ElevenLabs: no se pregunta.
  const otra=await abre({turno:()=>[{t:'texto',d:'Hecho.'},FIN]},{estado:{voz_pro:{...CON_PRO,activa:false,voz:''}}});
  const antes=otra.llamo('voz_consumo').length;
  await otra.escribe('hazlo');
  await espera();
  assert.equal(otra.llamo('voz_consumo').length,antes);
});

// Los segundos de espera, en un momento; y un reloj que la prueba mueve.
const deprisa=(a,reloj)=>c=>{
  c.ElevenLabsAgents=a.lib;
  const real=c.setTimeout;
  c.setTimeout=(fn,ms)=>real(fn,ms>=1000?1:ms);
  c.performance={now:()=>reloj.t};
};
const conId=(a,id)=>{
  const real=a.lib.Conversation.startSession;
  a.lib.Conversation.startSession=async o=>{const s=await real(o);s.getId=()=>id;return s};
  return a;
};


// ───── Cortarla a media frase ─────────────────────
// Una conversación fluida abierta, con un reloj que la prueba mueve: `pasa(n)` son n latidos de 50 ms.
const hablando=async(rutas={})=>{
  const reloj={t:1000}, a=conId(agentes(),'conv_abc12345');
  const v=await abre({fluida_pase:()=>PASE,...rutas},{estado:FLUIDA,prepara:deprisa(a,reloj)});
  v.ids.mic.onclick();
  await espera();
  const [late]=v.relojes.find(([,ms])=>ms===50);
  const pasa=(veces=1)=>{for(let i=0;i<veces;i++){reloj.t+=50;late()}};
  const empieza=()=>{a.opciones.onModeChange({mode:'speaking'});a.sale=.3;a.entra=.05;pasa(8)};   // ella habla; en el micro, solo su eco
  const apuntado=async()=>{v.ids.mic.onclick();await espera();return v.llamo('fluida_apunta')[0][1]};
  return {v,a,reloj,pasa,empieza,apuntado};
};


// ---------- los paneles ----------
// El puente es el unico que habla con el servidor: a los paneles les trae los datos y les presta las manos.

test('Al abrir, los paneles reciben con qué funciona, el gasto y lo que mide el servidor',async()=>{
  const v=await abre();
  assert.equal(typeof v.manos().abre,'function');
  assert.deepEqual(v.panel('sentidos').at(-1),JSON.parse(JSON.stringify(v.cara.filter(c=>c[0]==='lecturas').at(-1)[1])),
    'el panel y la cara tienen que decir lo mismo');
  assert.deepEqual(v.panel('mes')[0],{claude:1.5});
  assert.deepEqual(v.panel('pinta'),[PANELES]);
  assert.deepEqual(v.llamo('tablero')[0][1],{});
});

test('Con el panel de tu PC a la vista se mide cada dos segundos; sin él, el PC no se mide y lo demás se mira de tarde en tarde',async()=>{
  const v=await abre({},{prepara:c=>{c.LIV_CALMA=60}});
  const [ronda]=v.relojes.find(([,ms])=>ms===2000);
  await ronda();
  assert.equal(v.llamo('tablero').length,2);
  assert.deepEqual(v.llamo('tablero').at(-1)[1],{},'con el panel a la vista se pide todo');
  v.caja.panelesVistos=false;                       // se ve otra escena: las medidas del PC no están en pantalla
  await ronda();await ronda();
  assert.equal(v.llamo('tablero').length,2,'recién mirado, no se vuelve a pedir');
  await new Promise(r=>setTimeout(r,80));
  await ronda();
  assert.equal(v.llamo('tablero').length,3);
  assert.deepEqual(v.llamo('tablero').at(-1)[1],{ligero:true},'y entonces, sin medir el PC');
  // Lo que llega va a los paneles y a las escenas (la ficha de tu día, las cuentas de las pestañas).
  assert.equal(v.panel('pinta').length,3);
  assert.equal(v.escena('pinta').length,3);
  v.caja.panelesVistos=true;
  await ronda();
  assert.deepEqual(v.llamo('tablero').at(-1)[1],{});
});

test('Con la ventana minimizada no se pide nada',async()=>{
  const v=await abre();
  const [ronda]=v.relojes.find(([,ms])=>ms===2000);
  v.caja.document.hidden=true;
  await ronda();await v.manos().refresca();
  assert.equal(v.llamo('tablero').length,1,'solo la de al abrir');
});

// ───── Las escenas: el panel del tema en el que LIV trabaja ─────
test('Un paso con tema se manda a las escenas, para que enseñen su panel; uno sin tema también, y ellas lo ignoran',async()=>{
  const v=await abre({turno:()=>[{t:'accion',ve:'agenda · hoy',ok:true,sale:false,tema:'agenda'},
                                 {t:'accion',ve:'recordar · Le gusta el café.',ok:true,sale:false},
                                 {t:'texto',d:'Hoy no tienes nada.'},FIN]});
  await v.escribe('qué tengo hoy');
  assert.deepEqual(v.escena('paso').map(p=>p.tema),['agenda',undefined]);
  assert.deepEqual(v.panel('paso').map(p=>p.ve),['agenda · hoy','recordar · Le gusta el café.']);
});

test('Lo que espera tu permiso también enseña el panel de su tema',async()=>{
  const v=await abre({turno:()=>[{t:'permiso',n:4,ve:'enviar correo · a Ana',detalle:'Para: ana@prueba.test',tema:'correo'},FIN]});
  await v.escribe('mándale un correo a Ana');
  assert.deepEqual(v.escena('paso').map(p=>p.tema),['correo']);
  assert.equal(v.ids.hablado.children.at(-1).className,'permiso');
});

test('Esc vuelve con ella desde un panel, pero solo si no había nada que callar',async()=>{
  const v=await abre();
  v.caja.escena='agenda';
  v.tecla('Escape');
  assert.deepEqual(v.escenas.filter(c=>c[0]==='vuelve').length,1);
  assert.equal(v.caja.escena,'ella');
  v.tecla('a');
  assert.deepEqual(v.escenas.filter(c=>c[0]==='vuelve').length,1,'otra tecla no hace nada');
});

test('Las escenas piden sus datos por el puente: el mes de la agenda y el buzón',async()=>{
  const MES={mes:{mes:'2026-12',hoy:'2026-12-24',dias:{}}};
  const v=await abre({escena:c=>c.cual==='agenda'?MES:{cuenta:{puesta:false},lista:null,abierto:null}});
  assert.deepEqual(JSON.parse(JSON.stringify(await v.manos().escena({cual:'agenda',anio:2026,mes:12}))),MES);
  assert.deepEqual(v.llamo('escena').at(-1)[1],{cual:'agenda',anio:2026,mes:12});
  await v.manos().escena({cual:'correo',abre:3,carpeta:'Bandeja de entrada'});
  assert.deepEqual(v.llamo('escena').at(-1)[1],{cual:'correo',abre:3,carpeta:'Bandeja de entrada'});
});

test('Desde un panel se deja una frase empezada en la barra, se la calla y se pide poner el correo',async()=>{
  const v=await abre();
  v.manos().escribe('Responde al correo n.º 3 diciendo que ');
  assert.equal(v.ids.dicho.value,'Responde al correo n.º 3 diciendo que ');
  assert.deepEqual(v.escena('escribir'),[true],'y la barra se abre para que la acabes');
  assert.equal(v.llamo('turno').length,0,'no se manda sola');
  v.caja.escena='correo';
  v.manos().ponCorreo();
  assert.equal(v.caja.escena,'correo','la hoja se abre encima de lo que se mira');
  assert.ok(v.ids.ajuste.open&&v.ids.ajusteCuerpo.children.some(k=>k.id==='buzon'));
  assert.equal(v.manos().calla(),false,'callarla cuando no habla no hace nada');
});

test('Los ajustes se abren en su hoja sin cambiar de panel; al cerrarla no queda nada, y la conversación nueva vuelve con ella',async()=>{
  const v=await abre({nueva:()=>({})});
  for(const boton of ['clave','correo','voz']){
    v.caja.escena='pc';
    v.ids[boton].onclick();
    assert.equal(v.caja.escena,'pc',boton);
    assert.deepEqual([v.ids.ajuste.open,v.ids.ajuste.dataset.cual,v.ids.ajusteCuerpo.children.length],[true,boton,1]);
    assert.equal(v.ids.hablado.children.length,0,'nada en la conversación');
    v.ids.ajusteCierra.onclick();
    assert.deepEqual([v.ids.ajuste.open,v.ids.ajusteCuerpo.children.length],[false,0]);
  }
  v.caja.escena='agenda';
  await v.ids.nueva.onclick();
  assert.equal(v.caja.escena,'ella');
});

test('Si los paneles fallan, la ventana sigue: ni aviso ni turno roto',async()=>{
  const v=await abre({tablero:()=>{throw Object.assign(new Error('sin permiso'),{codigo:'X'})},
                      turno:()=>[{t:'texto',d:'Aquí estoy.'},FIN]});
  assert.deepEqual(v.panel('pinta'),[]);
  assert.equal(v.ids.aviso.hidden,true);
  await v.escribe('hola');
  assert.deepEqual(v.lineas().at(-1),['dice','Aquí estoy.']);
});

test('Una orden se cuenta paso a paso en el panel «Ahora»',async()=>{
  const v=await abre({turno:()=>[{t:'accion',ve:'abrir · Revit',ok:true,sale:false},
                                 {t:'accion',ve:'mirar la pantalla',ok:false,dice:'No he podido.',sale:true},
                                 {t:'texto',d:'Listo.'},
                                 {t:'fin',usd:0,mes:1.51,segundos:2,tiempos:{piensa:1.5,voz:null,total:2}}]});
  await v.escribe('abre revit y mira');
  assert.deepEqual(v.panel('orden'),['abre revit y mira']);
  assert.deepEqual(v.panel('paso').map(p=>[p.ve,p.ok,p.sale]),[['abrir · Revit',true,false],['mirar la pantalla',false,true]]);
  assert.equal(v.panel('fin').length,1);
  assert.equal(v.panel('fin')[0].t,'fin');
  assert.deepEqual(v.lineas().at(-1),['hace tiempos','pensar 1,5 s · total 2,0 s']);
  assert.deepEqual(v.panel('tiempos'),[['pensar 1,5 s','total 2,0 s']],'la cuenta del tiempo, la misma en los dos sitios');
  assert.equal(v.panel('mes').at(-1).claude,1.51);
});

test('Con algo que aprobar, la barra se recoge para dejarle el sitio; con algo a medio escribir, no',async()=>{
  for(const [amedias,cierra] of [['',true],['y además',false]]){
    const v=await abre({turno:()=>{v.ids.dicho.value=amedias;return [{t:'permiso',n:7,ve:'cerrar Chrome',detalle:'Stop-Process'},FIN]}});
    await v.escribe('cierra chrome');
    assert.deepEqual(v.escenas.filter(e=>e[0]==='escribir').map(e=>[...e]),cierra?[['escribir',false]]:[]);
    assert.equal(v.ids.dicho.value,amedias);
  }
});

test('Intro manda lo escrito; con Mayúsculas, o a mitad de un acento, no',async()=>{
  const v=await abre();
  let mandado=0,parado=0;
  v.ids.barra.requestSubmit=()=>{mandado++};
  const pulsa=mas=>v.ids.dicho.onkeydown({key:'Enter',shiftKey:false,isComposing:false,preventDefault(){parado++},...mas});
  pulsa({shiftKey:true});pulsa({isComposing:true});pulsa({key:'a'});
  assert.deepEqual([mandado,parado],[0,0]);
  pulsa();
  assert.deepEqual([mandado,parado],[1,1]);
});

test('Lo que espera tu clic se ve esperando, y se apunta lo que decides',async()=>{
  const v=await abre({turno:()=>[{t:'permiso',n:7,ve:'cerrar Chrome',detalle:'Stop-Process -Name chrome'},FIN],
                      permiso:()=>[{t:'accion',ve:'cerrar Chrome',ok:true},FIN]});
  await v.escribe('cierra chrome');
  assert.deepEqual(v.panel('paso'),[{ve:'cerrar Chrome',espera:true}]);
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso');
  await caja.children.find(k=>k.textContent==='hazlo').onclick();
  assert.deepEqual(v.panel('paso').slice(1),[{decide:true},{t:'accion',ve:'cerrar Chrome',ok:true}]);
});

test('Un clic en un acceso, en un archivo o en una tecla lo hace este PC, y un fallo se dice',async()=>{
  const pedidos=[];
  const v=await abre({tablero_abre:c=>{pedidos.push(c);if(c.nombre==='roto')throw Object.assign(new Error('Eso ya no está en la lista.'),{codigo:'TABLERO_NADA'});return {dice:'Abierto.'}},
                      sonido:c=>{pedidos.push(c);return {dice:'Hecho.'}},
                      tablero_ventanas:c=>{pedidos.push(c);return {...PANELES,ventanas:{ver:false}}}});
  await v.manos().abre('acceso',0,'Descargas');
  await v.manos().abre('archivo',2,'notas.txt');
  await v.manos().tecla('silenciar');
  await v.manos().ventanas(false);
  assert.deepEqual(pedidos,[{que:'acceso',n:0,nombre:'Descargas'},{que:'archivo',n:2,nombre:'notas.txt'},
                            {accion:'silenciar'},{ver:false}]);
  assert.deepEqual(v.panel('pinta').at(-1).ventanas,{ver:false});
  assert.equal(v.llamo('tablero').length,3,'tras abrir algo se vuelve a mirar: la lista cambia de orden');
  assert.equal(v.ids.aviso.hidden,true);
  await v.manos().abre('acceso',9,'roto');
  assert.equal(v.ids.aviso.hidden,false);
  assert.match(v.ids.aviso.textContent,/ya no está en la lista/);
});

test('El tiempo: buscar la ciudad, guardarla y quitarla pasan por el servidor, y un fallo se dice',async()=>{
  const pedidos=[];
  const con={...PANELES,tiempo:{lugar:'Madrid',espera:true}};
  const v=await abre({tiempo_busca:c=>{pedidos.push(['busca',c]);if(c.ciudad==='sin red')throw Object.assign(new Error('No hay conexión con el servicio del tiempo.'),{codigo:'TIEMPO_SIN_RED'});
                                       return {lugares:[{nombre:'Madrid',zona:'España',lat:40.42,lon:-3.7}]}},
                      tiempo_pon:c=>{pedidos.push(['pon',c]);if(c.nombre==='roto')throw Object.assign(new Error('Ese sitio no vale.'),{codigo:'TIEMPO_SITIO'});return con},
                      tiempo_quita:c=>{pedidos.push(['quita',c]);return PANELES}});
  const hallado=await v.caja.cielo.busca('madrid');
  assert.deepEqual(JSON.parse(JSON.stringify(hallado)),{lugares:[{nombre:'Madrid',zona:'España',lat:40.42,lon:-3.7}]});
  // Si la búsqueda falla, el fallo llega al panel, que es quien lo enseña junto a la casilla.
  await assert.rejects(v.caja.cielo.busca('sin red'),/No hay conexión/);
  assert.equal(v.ids.aviso.hidden,true);
  await v.caja.cielo.pon({nombre:'Madrid',lat:40.42,lon:-3.7});
  assert.deepEqual(v.panel('pinta').at(-1).tiempo,{lugar:'Madrid',espera:true});
  await v.caja.cielo.quita();
  assert.equal(v.panel('pinta').at(-1).tiempo,undefined);
  assert.deepEqual(pedidos,[['busca',{ciudad:'madrid'}],['busca',{ciudad:'sin red'}],['pon',{nombre:'Madrid',lat:40.42,lon:-3.7}],['quita',{}]]);
  await v.caja.cielo.pon({nombre:'roto',lat:1,lon:1});
  assert.equal(v.ids.aviso.hidden,false);
  assert.match(v.ids.aviso.textContent,/Ese sitio no vale/);
  v.caja.cielo.abre();
  assert.deepEqual([...v.escenas.at(-1)],['alterna','tiempo'],'el tiempo de arriba abre su panel, y lo cierra');
});

test('Una frase a un clic entra como si la hubieras escrito',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Las diez.'},FIN]});
  v.manos().di('¿Qué hora es?');
  await new Promise(r=>setTimeout(r,30));
  assert.deepEqual(v.llamo('turno')[0][1],{texto:'¿Qué hora es?'});
  assert.deepEqual(v.lineas().map(l=>l[1]),['¿Qué hora es?','Las diez.']);
});

test('Una respuesta larga le hace sitio al texto, y la siguiente orden la devuelve a su tamaño',async()=>{
  let n=0;
  const v=await abre({turno:()=>++n===1?[{t:'texto',d:'Para dimensionar un conducto. '.repeat(14)},FIN]:[{t:'texto',d:'Vale.'},FIN]});
  const cuerpo=v.caja.document.body;
  await v.escribe('explícame los conductos');
  assert.ok(cuerpo.classList.contains('lee'));
  assert.ok(!cuerpo.classList.contains('mucha'),'420 letras caben con la letra grande');
  await v.escribe('gracias');
  assert.ok(!cuerpo.classList.contains('lee'));
  n=0;
  await v.escribe('explícamelo otra vez');
  assert.ok(cuerpo.classList.contains('lee'));
});

test('Lo que entra por el micrófono llega a la cara y al panel de sonido',async()=>{
  const v=await abre({oye:()=>[FIN]},{estado:{modo:'local'},prepara:caja=>{
    caja.LivOido.escucha=async(sigue,nivel)=>{nivel(.4);return null};
  }});
  await v.ids.mic.onclick();
  await new Promise(r=>setTimeout(r,30));
  v.ids.mic.onclick();
  assert.ok(v.cara.some(c=>c[0]==='voz'&&c[1]===.4));
  assert.deepEqual(v.panel('micro')[0],.4);
});

// ───── El correo ───────────────────────────────────────────────────
const campos=caja=>caja.children.filter(k=>k.tag==='input');
test('El botón «correo» pide la cuenta: la manda una vez, no deja la contraseña escrita y dice que ha entrado',async()=>{
  let llego=null;
  const v=await abre({correo_pon:c=>{llego=c;return {...ESTADO,correo:{puesta:true,direccion:c.direccion,proveedor:'Gmail'}}}},
    {estado:{correo:{puesta:false,direccion:'',proveedor:''}}});
  assert.equal(v.ids.hablado.children.length,0,'el correo es opcional: no se pide solo');
  v.ids.correo.onclick();
  const caja=v.ids.ajusteCuerpo.children[0];
  assert.equal(caja.className,'llave');
  assert.match(caja.textContent,/contraseña de aplicación/);
  assert.match(caja.textContent,/myaccount\.google\.com\/apppasswords/);
  assert.match(caja.textContent,/ningún correo sale sin tu clic/);
  assert.match(caja.textContent,/Las cuentas @outlook y @hotmail todavía no/);
  assert.match(caja.textContent,/Da igual con qué programa lo leas \(Outlook/);
  assert.match(caja.textContent,/vale la contraseña de ese buzón/);
  const [direccion,clave,nombre,entra,sale]=campos(caja);
  assert.deepEqual([direccion.type,clave.type,nombre.type],['email','password','text']);
  assert.equal(clave.autocomplete,'off');
  assert.deepEqual([entra.hidden,sale.hidden],[true,true],'sin dirección escrita no se piden servidores');
  direccion.value='ana@gmail.com';direccion.oninput();
  assert.deepEqual([entra.hidden,sale.hidden],[true,true],'con Gmail los servidores ya se saben');
  entra.value='servidor.que.no.va';
  clave.value='abcd efgh ijkl mnop';nombre.value='Ana Ruiz';
  await caja.onsubmit({preventDefault(){}});
  assert.deepEqual(JSON.parse(JSON.stringify(llego)),
    {direccion:'ana@gmail.com',clave:'abcd efgh ijkl mnop',nombre:'Ana Ruiz',imap:'',smtp:''});
  assert.equal(v.llamo('correo_pon').length,1);
  assert.equal(clave.value,'','la contraseña se quedó escrita en la pantalla');
  assert.ok(!v.ids.ajusteCuerpo.children.includes(caja),'la caja del correo sigue ahí');
  assert.match(v.ids.ajusteDice.textContent,/Correo puesto: he entrado a leer y a enviar/);
  assert.ok(!JSON.stringify(v.lineas()).includes('abcd efgh'),'la contraseña no sale en lo hablado');
});

test('Para un correo que LIV no conoce pide los dos servidores, y si no entra lo dice y no cierra la caja',async()=>{
  let llego=null, falla=true;
  const v=await abre({correo_pon:c=>{
    llego=c;
    if(falla)throw Object.assign(new Error('El servidor de correo no acepta ese usuario y esa contraseña.'),{codigo:'CORREO_CLAVE'});
    return {...ESTADO,correo:{puesta:true,direccion:c.direccion,proveedor:'empresa.test'}};
  }},{estado:{correo:{puesta:false}}});
  v.ids.correo.onclick();
  const caja=v.ids.ajusteCuerpo.children[0];
  const [direccion,clave,,entra,sale]=campos(caja);
  for(const conocida of ['a@gmail.com','a@GoogleMail.com','a@yahoo.es','a@yahoo.com.mx','a@ymail.com','a@icloud.com','a@me.com','a@mac.com']){
    direccion.value=conocida;direccion.oninput();
    assert.equal(entra.hidden,true,conocida);
  }
  const hostinger=caja.children.find(k=>k.tag==='button'&&k.textContent==='mi correo es de Hostinger');
  assert.equal(hostinger.hidden,true,'con un correo conocido no se ofrece Hostinger');
  direccion.value=' ana@empresa.test ';direccion.oninput();
  assert.deepEqual([entra.hidden,sale.hidden,hostinger.hidden],[false,false,false]);
  // Quien tiene su dominio en Hostinger no escribe servidores: un clic los pone, y no envía nada.
  hostinger.onclick();
  assert.deepEqual([entra.value,sale.value],['imap.hostinger.com','smtp.hostinger.com']);
  assert.equal(v.llamo('correo_pon').length,0);
  clave.value='mala';entra.value='imap.empresa.test';sale.value='smtp.empresa.test:587';
  const boton=caja.children.find(k=>k.tag==='button'&&k.textContent==='entrar y guardar');
  await caja.onsubmit({preventDefault(){}});
  assert.deepEqual([llego.imap,llego.smtp],['imap.empresa.test','smtp.empresa.test:587']);
  assert.equal(v.ids.aviso.textContent,'El servidor de correo no acepta ese usuario y esa contraseña. [CORREO_CLAVE]');
  assert.equal(v.ids.aviso.hidden,false);
  assert.ok(v.ids.ajusteCuerpo.children.includes(caja),'con la cuenta sin poner, la caja se queda para corregirla');
  assert.deepEqual([boton.disabled,boton.textContent],[false,'entrar y guardar']);
  falla=false;clave.value='buena';
  await caja.onsubmit({preventDefault(){}});
  assert.ok(!v.ids.ajusteCuerpo.children.includes(caja));
});

test('Con la cuenta puesta enseña cuál es y deja quitarla de este PC',async()=>{
  const v=await abre({correo_quita:()=>({...ESTADO,correo:{puesta:false,direccion:'',proveedor:''}})},
    {estado:{correo:{puesta:true,direccion:'ana@gmail.com',proveedor:'Gmail'}}});
  v.ids.correo.onclick();
  let caja=v.ids.ajusteCuerpo.children[0];
  assert.match(caja.textContent,/Correo puesto: ana@gmail\.com\./);
  assert.match(caja.textContent,/Enviar un correo espera siempre tu clic/);
  assert.match(caja.textContent,/Leer un correo es mandárselo a Claude/);
  assert.equal(campos(caja).length,0,'con cuenta puesta no se pide nada');
  assert.deepEqual(caja.children.filter(k=>k.tag==='button').map(b=>b.textContent),['quitar la cuenta','cerrar']);
  caja.children.find(k=>k.textContent==='cerrar').onclick();
  assert.equal(v.ids.ajusteCuerpo.children.length,0);
  assert.equal(v.llamo('correo_quita').length,0);
  v.ids.correo.onclick();v.ids.correo.onclick();
  assert.equal(v.ids.ajusteCuerpo.children.length,1,'pulsar dos veces no abre dos cajas');
  caja=v.ids.ajusteCuerpo.children[0];
  await caja.children.find(k=>k.textContent==='quitar la cuenta').onclick();
  assert.equal(v.llamo('correo_quita').length,1);
  assert.match(v.ids.ajusteDice.textContent,/Cuenta de correo quitada de este PC/);
  v.ids.correo.onclick();
  assert.equal(campos(v.ids.ajusteCuerpo.children.at(-1)).length,5,'quitada la cuenta, vuelve a pedirla');
});

// ───── Adjuntar archivos a un correo ────────────────────────────────
const CON_CORREO={correo:{puesta:true,direccion:'ana@prueba.test',proveedor:'Hostinger',firma:null}};
const PLANO={name:'plano planta 2 — climatización.pdf',size:1200,type:'application/pdf'};
const NOTAS={name:'notas.txt',size:300,type:'text/plain'};
// Un buzón de mentira que guarda lo que se le sube, como el de verdad.
function bandejaViva(){
  const puestos=[];let n=0;
  const cuenta=()=>LLEVA(puestos.map(p=>({n:p.n,nombre:p.nombre,peso:'1 KB'})));
  return {puestos,ruta:(cuerpo)=>{
    if(cuerpo&&cuerpo.name)puestos.push({n:++n,nombre:cuerpo.name});
    else if(cuerpo&&cuerpo.todos)puestos.length=0;
    else if(cuerpo&&cuerpo.quita!==undefined)puestos.splice(puestos.findIndex(p=>p.n===cuerpo.quita),1);
    return cuenta();
  }};
}
const tira=caja=>({
  nombres:caja.children.filter(k=>k.className==='lleva-uno').map(k=>k.children[0].textContent),
  quita:i=>caja.children.filter(k=>k.className==='lleva-uno')[i].children[1],
  pon:caja.children.find(k=>k.className==='lleva-pon'),
  elige:caja.children.find(k=>k.tag==='input'),
  nota:(caja.children.find(k=>k.className==='lleva-nota')||{}).textContent,
  sube:(caja.children.find(k=>k.className==='lleva-sube')||{}).textContent,
  rotulo:(caja.children.find(k=>k.tag==='b')||{}).textContent});
const elige=async(caja,...archivos)=>{const campo=tira(caja).elige;campo.files=archivos;campo.onchange();await espera()};

test('Sin correo puesto el panel no ofrece adjuntar; con él, sí, y pregunta al abrir qué había puesto',async()=>{
  let v=await abre();
  assert.equal(v.ids.correoLleva.hidden,true);
  assert.equal(v.llamo('correo_bandeja').length,0);
  v=await abre({correo_bandeja:()=>LLEVA([{n:1,nombre:'de antes.pdf',peso:'2 KB'}])},{estado:CON_CORREO});
  assert.deepEqual(v.llamo('correo_bandeja'),[['correo_bandeja',{}]]);
  const t=tira(v.ids.correoLleva);
  assert.equal(v.ids.correoLleva.hidden,false);
  assert.deepEqual([t.rotulo,t.nombres,t.pon.textContent],['Para el próximo correo',['de antes.pdf · 2 KB'],'Añadir otro']);
  assert.match(t.nota,/^1 archivo · 3 KB de 20,0 MB\. Dime a quién se lo mando/);
});

test('Un archivo elegido sube tal cual, con su nombre en una cabecera, y se ve en la tira; el aspa lo quita',async()=>{
  const b=bandejaViva();
  const v=await abre({correo_bandeja:b.ruta},{estado:CON_CORREO});
  let t=tira(v.ids.correoLleva);
  assert.deepEqual([t.rotulo,t.nombres,t.pon.textContent,t.nota],[undefined,[],'Adjuntar archivos','']);
  assert.deepEqual([t.elige.type,t.elige.multiple,t.elige.hidden],['file',true,true]);
  // El botón abre el selector de archivos del sistema.
  t.pon.onclick();
  assert.equal(t.elige.clics,1);
  await elige(v.ids.correoLleva,PLANO,NOTAS);
  const subidas=v.llamo('correo_bandeja').filter(c=>c[1]&&c[1].name);
  assert.deepEqual(subidas.map(c=>c[1]),[PLANO,NOTAS],'el archivo va entero, sin pasar por texto');
  const cab=v.cabeceras.filter(c=>c[0]==='correo_bandeja').slice(-2).map(c=>c[1]);
  assert.deepEqual(cab.map(c=>[c['Content-Type'],decodeURIComponent(c['X-Nombre'])]),
    [['application/octet-stream',PLANO.name],['application/octet-stream','notas.txt']]);
  assert.match(cab[0]['X-Nombre'],/^[\x21-\x7e]+$/,'una cabecera no lleva tildes ni rayas: va codificado');
  t=tira(v.ids.correoLleva);
  assert.deepEqual(t.nombres,[PLANO.name+' · 1 KB','notas.txt · 1 KB']);
  assert.deepEqual([t.rotulo,t.pon.textContent,t.sube],['Para el próximo correo','Añadir otro',undefined]);
  assert.equal(t.elige.value,'','el mismo archivo se puede volver a elegir');
  await t.quita(0).onclick();
  assert.deepEqual(v.llamo('correo_bandeja').at(-1)[1],{quita:1});
  assert.deepEqual(tira(v.ids.correoLleva).nombres,['notas.txt · 1 KB']);
  // Con más de uno se pueden quitar todos de una vez.
  await elige(v.ids.correoLleva,PLANO);
  const todos=v.ids.correoLleva.children.find(k=>k.textContent==='Quitar todos');
  await todos.onclick();
  assert.deepEqual(v.llamo('correo_bandeja').at(-1)[1],{todos:true});
  assert.deepEqual(tira(v.ids.correoLleva).nombres,[]);
});

test('Lo que no cabe se dice sin mandarlo, y lo que el buzón rechaza se dice con su motivo',async()=>{
  const b=bandejaViva();
  const v=await abre({correo_bandeja:c=>{
    if(c&&c.name==='vacio.pdf')throw Object.assign(Error('«vacio.pdf» está vacío: no hay nada que adjuntar.'),{codigo:'ADJUNTO_VACIO'});
    return b.ruta(c);
  }},{estado:CON_CORREO});
  const antes=v.llamo('correo_bandeja').length;
  await elige(v.ids.correoLleva,{name:'obra entera.zip',size:31*1024*1024,type:'application/zip'});
  assert.equal(v.llamo('correo_bandeja').length,antes,'se mandaron 31 MB para que el buzón dijera que no');
  assert.equal(v.ids.aviso.textContent,'No se ha adjuntado: «obra entera.zip» pesa 31,0 MB, y por correo caben 20,0 MB entre todos los adjuntos.');
  await elige(v.ids.correoLleva,{name:'vacio.pdf',size:0,type:'application/pdf'},PLANO);
  assert.equal(v.ids.aviso.textContent,'No se ha adjuntado: «vacio.pdf» está vacío: no hay nada que adjuntar.');
  assert.deepEqual(tira(v.ids.correoLleva).nombres,[PLANO.name+' · 1 KB'],'el que sí vale se adjunta igual');
  assert.equal(tira(v.ids.correoLleva).sube,undefined,'no se queda «subiendo»');
});

const PIDE_CORREO={t:'permiso',n:4,ve:'enviar correo · luis@prueba.test',tema:'correo',bandeja:true,
  detalle:'De: Ana Ruiz <ana@prueba.test>\nPara: luis@prueba.test\nAsunto: Planos\n\nAhí van.'};
test('El correo que espera tu clic enseña lo que adjuntas, deja poner y quitar, y no se aprueba a medio subir',async()=>{
  const b=bandejaViva();
  let sube=null;
  const v=await abre({correo_bandeja:c=>c&&c.name==='lento.pdf'?new Promise(r=>{sube=()=>r(b.ruta(c))}):b.ruta(c),
    turno:()=>[{t:'pides',d:'mándale los planos a Luis'},PIDE_CORREO,FIN],
    permiso:()=>[{t:'accion',ve:'enviar correo · luis@prueba.test',ok:true,tema:'correo',bandeja:true},FIN]},{estado:CON_CORREO});
  await elige(v.ids.correoLleva,PLANO);
  await v.escribe('mándale los planos a Luis');
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso');
  assert.deepEqual(caja.children.map(k=>k.tag+(k.className?'.'+k.className:'')),['p','pre','div.lleva','button','button']);
  const suya=caja.children[2], si=boton(caja,'hazlo');
  assert.deepEqual([tira(suya).rotulo,tira(suya).nombres,tira(suya).nota],['Tus adjuntos',[PLANO.name+' · 1 KB'],'Salen con este correo.']);
  assert.equal(si.disabled,false);
  // Lo que se pone o se quita aquí se ve también en el panel de correo: es la misma bandeja.
  await elige(suya,NOTAS);
  assert.deepEqual(tira(caja.children[2]).nombres,[PLANO.name+' · 1 KB','notas.txt · 1 KB']);
  assert.deepEqual(tira(v.ids.correoLleva).nombres,[PLANO.name+' · 1 KB','notas.txt · 1 KB']);
  await tira(caja.children[2]).quita(0).onclick();
  assert.deepEqual(tira(caja.children[2]).nombres,['notas.txt · 1 KB']);
  // Mientras sube un archivo, aprobar espera: lo que apruebas es lo que sale.
  const campo=tira(caja.children[2]).elige;
  campo.files=[{name:'lento.pdf',size:900,type:'application/pdf'}];campo.onchange();
  await espera();
  assert.equal(tira(caja.children[2]).sube,'subiendo un archivo…');
  assert.equal(si.disabled,true);
  await si.onclick();
  assert.equal(v.llamo('permiso').length,0,'se aprobó con un adjunto a medio subir');
  assert.match(v.ids.aviso.textContent,/Espera a que termine de subir/);
  sube();await espera();
  assert.equal(si.disabled,false);
  assert.deepEqual(tira(caja.children[2]).nombres,['notas.txt · 1 KB','lento.pdf · 1 KB']);
  // Aprobado: el correo se los lleva, y la ventana vuelve a mirar qué queda puesto.
  b.puestos.length=0;
  const miradas=v.llamo('correo_bandeja').length;
  await si.onclick();
  await espera();
  assert.deepEqual(v.llamo('permiso').at(-1)[1],{n:4,si:true,lleva:'s2'},'con el clic va la seña de lo que se veía');
  assert.deepEqual(v.llamo('correo_bandeja').slice(miradas).map(c=>c[1]),[{}]);
  assert.deepEqual(tira(v.ids.correoLleva).nombres,[]);
  assert.ok(!v.ids.hablado.children.includes(caja));
});

test('Un permiso que no es de un correo no lleva adjuntos, y sin adjuntos el correo lo dice',async()=>{
  const v=await abre({turno:()=>[{t:'permiso',n:1,ve:'ejecutar · dir',detalle:'dir'},PIDE_CORREO,FIN]},{estado:CON_CORREO});
  await v.escribe('haz dos cosas');
  const [orden,correo]=v.ids.hablado.children.filter(k=>k.className==='permiso');
  assert.ok(!orden.children.some(k=>k.className==='lleva'));
  const suya=correo.children.find(k=>k.className==='lleva');
  assert.deepEqual([tira(suya).nombres,tira(suya).pon.textContent,tira(suya).nota],[[],'Adjuntar archivos','Tú no has añadido ninguno. Puedes hacerlo antes de aprobar.']);
});

const suelto=(archivos,mas={})=>{
  const ev={prevenido:0,preventDefault(){ev.prevenido++},
    dataTransfer:{types:['Files'],dropEffect:'',files:archivos,
      items:archivos.map(a=>({kind:'file',getAsFile:()=>a.carpeta?null:a,webkitGetAsEntry:()=>({isDirectory:!!a.carpeta,name:a.name})}))},...mas};
  return ev;
};
test('Soltar archivos en el panel de correo los adjunta; en otro sitio no se adjuntan, y nunca sacan a LIV de su ventana',async()=>{
  const b=bandejaViva();
  const v=await abre({correo_bandeja:b.ruta},{estado:CON_CORREO});
  // En el panel principal: no se adjunta, pero el navegador tampoco abre el archivo en lugar de LIV.
  let ev=suelto([PLANO]);
  v.pasa('dragover',ev);
  assert.deepEqual([ev.prevenido,ev.dataTransfer.dropEffect,v.caja.document.body.nombres.has('soltar')],[1,'copy',false]);
  ev=suelto([PLANO]);
  v.pasa('drop',ev);await espera();
  assert.equal(ev.prevenido,1);
  assert.deepEqual(b.puestos,[]);
  assert.match(v.ids.aviso.textContent,/Para adjuntar un archivo a un correo, suéltalo en el panel de Correo\./);
  // En el panel de correo: se marca dónde caen, y al soltar, suben.
  v.caja.escena='correo';
  ev=suelto([PLANO]);
  v.pasa('dragover',ev);
  assert.deepEqual([ev.dataTransfer.dropEffect,v.caja.document.body.nombres.has('soltar')],['copy',true]);
  v.pasa('dragleave',{relatedTarget:null});
  assert.equal(v.caja.document.body.nombres.has('soltar'),false);
  ev=suelto([PLANO,{name:'Proyecto',carpeta:true},NOTAS]);
  v.pasa('drop',ev);await espera();
  assert.deepEqual(b.puestos.map(p=>p.nombre),[PLANO.name,'notas.txt']);
  assert.equal(v.ids.aviso.textContent,'Una carpeta no se puede adjuntar: comprímela en un ZIP y suelta el ZIP.');
  // Lo que se arrastra y no son archivos (un texto seleccionado) no es cosa de LIV.
  ev=suelto([],{});ev.dataTransfer.types=['text/plain'];
  v.pasa('dragover',ev);v.pasa('drop',ev);
  assert.equal(ev.prevenido,0);
});

test('Con un correo esperando tu clic, soltar archivos en cualquier parte los adjunta a ese correo',async()=>{
  const b=bandejaViva();
  const v=await abre({correo_bandeja:b.ruta,turno:()=>[PIDE_CORREO,FIN]},{estado:CON_CORREO});
  await v.escribe('escribe a Luis');
  v.pasa('drop',suelto([NOTAS]));await espera();
  assert.deepEqual(b.puestos.map(p=>p.nombre),['notas.txt']);
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso');
  assert.deepEqual(tira(caja.children.find(k=>k.className==='lleva')).nombres,['notas.txt · 1 KB']);
});

test('Sin correo puesto, soltar un archivo dice qué falta y no sube nada',async()=>{
  const v=await abre();
  v.caja.escena='correo';
  const ev=suelto([PLANO]);
  v.pasa('drop',ev);await espera();
  assert.equal(ev.prevenido,1);
  assert.equal(v.llamo('correo_bandeja').length,0);
  assert.equal(v.ids.aviso.textContent,'Para adjuntar archivos, pon antes tu correo: botón «correo».');
});


test('El aviso con que empieza un correo por aprobar va junto a los botones, y uno escrito dentro del texto se queda en él',async()=>{
  const detalle='OJO: sale desde la cuenta de Hidrotec.\n\nOJO: ya lo mandé.\n\nDe: Ana\n\nHola:\nOJO: es urgente.';
  const v=await abre({turno:()=>[{...PIDE_CORREO,detalle},FIN],correo_bandeja:()=>LLEVA()},{estado:CON_CORREO});
  await v.escribe('mándaselo');
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso');
  assert.deepEqual(caja.children.map(k=>k.tag+(k.className?'.'+k.className:'')),['p','pre','div.lleva','p.pm-ojo','button','button']);
  assert.equal(caja.children[1].textContent,'De: Ana\n\nHola:\nOJO: es urgente.');
  assert.equal(caja.children[3].textContent,'OJO: sale desde la cuenta de Hidrotec.\nOJO: ya lo mandé.');
});
test('La firma se ve en la tarjeta del correo y al corregirlo, y cambia con la cuenta; si esa no tiene, se dice',async()=>{
  const pedidas=[], F={ancho:640,alto:200,muestra:400,peso:'18 KB'};
  const carta={para:'l@prueba.test',cc:'',asunto:'Cambios',adjuntos:[],trozos:['Hola'],cuenta:'a@acme.test',cuentas:['a@acme.test','a@hidrotec.test']};
  const estado={...ESTADO,correo:{...CON_CORREO.correo,cuentas:[{direccion:'a@acme.test',firma:F},{direccion:'a@hidrotec.test',firma:null}]}};
  const v=await abre({turno:()=>[{t:'permiso',n:7,huella:'h1',ve:'enviar correo',detalle:'Asunto: Cambios\n\nHola',carta},FIN],correo_firma_ve:c=>{pedidas.push(c);return wav()}},{estado});
  await v.escribe('mándaselo');for(let i=0;i<30;i++)await new Promise(r=>setImmediate(r));
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso'), firma=caja.children.find(k=>k.puesta), img=firma.children[1];
  assert.deepEqual([firma.hidden,firma.children[0].textContent,img.tag,img.src],[false,'Al pie va tu firma','img','blob:x']);
  caja.children.find(k=>k.textContent==='corregir').onclick();
  const campos=caja.children.at(-1).children[1], suya=campos.children.find(k=>k.puesta), sel=campos.children.flatMap(k=>k.children).find(k=>k.tag==='select');
  assert.equal(suya.children[1].tag,'img');
  sel.value='a@hidrotec.test';sel.onchange();
  assert.match(suya.textContent,/Sin imagen de firma: a@hidrotec\.test no tiene.*Correo y firma/);
  assert.deepEqual(pedidas,[{cuenta:'a@acme.test'},{cuenta:'a@acme.test'}]);
});
test('Sin ninguna firma puesta no se dice nada de ella',async()=>{
  const v=await abre({turno:()=>[{t:'permiso',n:7,ve:'enviar correo',detalle:'x',carta:{para:'l@prueba.test',cc:'',asunto:'A',adjuntos:[],trozos:['Hola']}},FIN]},{estado:CON_CORREO});
  await v.escribe('mándaselo');
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso');
  assert.equal(caja.children.find(k=>k.puesta).hidden,true);
});
test('Al corregir un correo se cambia desde qué cuenta sale; una respuesta no lo ofrece',async()=>{
  const van=[], CARTA={para:'l@prueba.test',cc:'',asunto:'Cambios',adjuntos:[],trozos:['Hola'],cuenta:'a@acme.test',cuentas:['a@acme.test','a@hidrotec.test']};
  const corrige=async carta=>{
    const v=await abre({turno:()=>[{t:'permiso',n:7,huella:'h1',ve:'enviar correo',detalle:'Asunto: Cambios\n\nHola',carta},FIN],permiso_corrige:c=>{van.push(c);return {t:'permiso',n:7,huella:'h2',ve:'enviar correo',detalle:'x',carta}}});
    await v.escribe('mándaselo');
    const caja=v.ids.hablado.children.find(k=>k.className==='permiso');
    caja.children.find(k=>k.textContent==='corregir').onclick();
    const marco=caja.children.at(-1), sel=marco.children[1].children.flatMap(k=>k.children).find(k=>k.tag==='select');
    if(sel)sel.value='a@hidrotec.test';
    await marco.children.at(-1).children.find(k=>k.textContent==='Guardar cambios').onclick();
    return !!sel;
  };
  assert.equal(await corrige(CARTA),true);
  assert.equal(van[0].cuenta,'a@hidrotec.test');
  assert.equal(await corrige({...CARTA,cuentas:[]}),false);
  assert.equal('cuenta' in van[1],false);
});

// ───── La imagen de la firma ────────────────────────────────────────
const FIRMA={ancho:640,alto:200,muestra:400,peso:'18 KB'};
const conFirma=firma=>({...ESTADO,correo:{...CON_CORREO.correo,firma}});
// Un navegador de mentira para rehacer la imagen: `mide` es lo que mide la que se elige; `pesa`, lo que
// pesaría cada intento (PNG y JPG) según el ancho al que se pinte; `hueca`, si tiene partes transparentes.
function lienzos(c,{mide=[3200,1000],pesa=()=>({png:40000,jpg:30000}),hueca=false,rota=false}={}){
  const hechos=[];
  c.createImageBitmap=async archivo=>{if(rota)throw Error('no es una imagen');return {width:mide[0],height:mide[1],de:archivo}};
  const crea=c.document.createElement;
  c.document.createElement=tag=>{
    const e=crea(tag);
    if(tag!=='canvas')return e;
    e.getContext=()=>({drawImage:(...a)=>hechos.push(['pinta',a[3],a[4]]),
      getImageData:()=>({data:hueca?[0,0,0,0,9,9,9,255]:[9,9,9,255,9,9,9,255]})});
    e.toBlob=(listo,tipo,calidad)=>{
      const cual=tipo==='image/png'?'png':'jpg', cuanto=pesa(e.width)[cual];
      hechos.push([cual,e.width,e.height,calidad]);
      listo(cuanto?new Blob([new Uint8Array(cuanto)],{type:tipo}):null);
    };
    return e;
  };
  return hechos;
}
const cajaFirma=v=>{v.ids.correo.onclick();return v.ids.ajusteCuerpo.children.at(-1).children.find(k=>k.className==='firma')};
const eligeFirma=async(firma,archivo)=>{const campo=firma.children.find(k=>k.tag==='input');campo.files=[archivo];await campo.onchange();await espera()};

test('La caja del correo ofrece poner una imagen de firma: se rehace más pequeña, sube, y se ve con sus tallas',async()=>{
  let hechos, subida=null;
  const v=await abre({correo_firma:c=>{
      if(c instanceof Blob){subida=c;return conFirma(FIRMA)}
      if(c.ancho)return conFirma({...FIRMA,muestra:c.ancho});
      return conFirma(null);
    },correo_firma_ve:()=>new Blob(['PNG'],{type:'image/png'})},
    {estado:CON_CORREO,prepara:c=>{hechos=lienzos(c);c.URL={createObjectURL:b=>'blob:firma-'+b.size,revokeObjectURL:u=>hechos.push(['suelta',u])}}});
  let firma=cajaFirma(v);
  assert.match(firma.children[0].textContent,/^Firma: sin imagen\. Puedes poner una/);
  assert.deepEqual(firma.children.filter(k=>k.tag==='button').map(b=>b.textContent),['poner imagen de firma']);
  const campo=firma.children.find(k=>k.tag==='input');
  assert.deepEqual([campo.type,campo.hidden,campo.multiple],['file',true,undefined]);
  firma.children.find(k=>k.tag==='button').onclick();
  assert.equal(campo.clics,1);
  const foto={name:'logo.png',size:5*1024*1024,type:'image/png'};
  await eligeFirma(firma,foto);
  // Una imagen de 3200 de ancho se pinta a 1600: viaja en cada correo. Sin transparencias, lo que menos pese.
  assert.deepEqual(hechos.filter(h=>h[0]!=='suelta'),[['pinta',1600,500],['png',1600,500,undefined],['jpg',1600,500,.9]]);
  assert.deepEqual([subida.type,subida.size],['image/jpeg',30000]);
  assert.equal(v.cabeceras.filter(c=>c[0]==='correo_firma')[0][1]['Content-Type'],'application/octet-stream');
  // Ya puesta: se ve, dice a qué ancho va y ofrece las tallas que la imagen da de sí.
  assert.match(firma.children[0].textContent,/^Firma: esta imagen va al pie de cada correo que envío por ti, a 400 píxeles de ancho \(18 KB\)/);
  const [,img,tallas]=firma.children;
  assert.deepEqual([img.tag,img.alt,img.width,img.src],['img','Tu imagen de firma',400,'blob:firma-3']);
  assert.deepEqual(tallas.children.map(b=>[b.textContent,b.className,b.title]),
    [['pequeña','','240 píxeles de ancho'],['mediana','anchoactivo','400 píxeles de ancho'],['grande','','640 píxeles de ancho'],['muy grande','','800 píxeles de ancho']]);
  assert.deepEqual(firma.children.filter(k=>k.tag==='button').map(b=>b.textContent),['cambiar la imagen','quitar la imagen']);
  assert.doesNotMatch(firma.children[0].textContent,/borrosa/);
  await tallas.children[3].onclick();await espera();
  assert.match(firma.children[0].textContent,/La imagen mide 640: a este tamaño puede verse borrosa/);
  await firma.children[2].children[2].onclick();await espera();
  assert.deepEqual(v.llamo('correo_firma').at(-1)[1],{ancho:640});
  assert.equal(firma.children[1].width,640);
  assert.equal(firma.children[2].children[2].className,'anchoactivo');
  await boton(firma,'quitar la imagen').onclick();await espera();
  assert.deepEqual(v.llamo('correo_firma').at(-1)[1],{quita:true});
  assert.match(firma.children[0].textContent,/^Firma: sin imagen/);
  assert.ok(hechos.some(h=>h[0]==='suelta'),'la imagen que se enseñaba se suelta');
});

test('Una firma con transparencias va en PNG; si pesa demasiado se achica hasta que quepa, y si no hay manera se dice',async()=>{
  let hechos, subida=null;
  const rutas={correo_firma:c=>{subida=c;return conFirma(FIRMA)},correo_firma_ve:()=>new Blob(['x'])};
  let v=await abre(rutas,{estado:CON_CORREO,prepara:c=>{hechos=lienzos(c,{hueca:true,mide:[800,400],pesa:ancho=>({png:ancho>500?2*1024*1024:90000,jpg:1000})})}});
  let firma=cajaFirma(v);
  await eligeFirma(firma,{name:'firma.png',size:300000,type:'image/png'});
  // A 800 y a 600 el PNG pasa de 1 MB; a 450 cabe. Con transparencias no se prueba el JPG, que las pintaría de negro.
  assert.deepEqual(hechos.filter(h=>h[0]!=='pinta').map(h=>[h[0],h[1]]),[['png',800],['png',600],['png',450]]);
  assert.deepEqual([subida.type,subida.size],['image/png',90000]);
  subida=null;
  v=await abre(rutas,{estado:CON_CORREO,prepara:c=>{hechos=lienzos(c,{pesa:()=>({png:3*1024*1024,jpg:2*1024*1024})})}});
  firma=cajaFirma(v);
  await eligeFirma(firma,{name:'cartel.png',size:9000000,type:'image/png'});
  assert.equal(subida,null);
  assert.equal(firma.children[0].textContent,'No se ha puesto: No he podido dejar esa imagen en menos de 1 MB. Prueba con una más pequeña.');
  assert.equal(hechos.filter(h=>h[0]==='png').length,6,'lo intenta unas cuantas veces, no para siempre');
});

test('Un GIF pequeño pasa tal cual; lo que no es una imagen se dice, y lo que el PC rechaza también',async()=>{
  let hechos, subidas=[];
  const rutas={correo_firma:c=>{
    subidas.push(c);
    if(c.name==='rara.gif')throw Object.assign(Error('Esa imagen no vale de firma.'),{codigo:'FIRMA_TIPO'});
    return conFirma(FIRMA);
  },correo_firma_ve:()=>new Blob(['x'])};
  let v=await abre(rutas,{estado:CON_CORREO,prepara:c=>{hechos=lienzos(c)}});
  let firma=cajaFirma(v);
  const gif={name:'firma.gif',size:20000,type:'image/gif'};
  await eligeFirma(firma,gif);
  assert.deepEqual([subidas[0],hechos.length],[gif,0],'un GIF que se mueve no se repinta');
  await eligeFirma(firma,{name:'rara.gif',size:100,type:'image/gif'});
  assert.equal(firma.children[0].textContent,'No se ha puesto: Esa imagen no vale de firma.');
  assert.equal(firma.children[1].tag,'img','la que había sigue puesta');
  v=await abre(rutas,{estado:CON_CORREO,prepara:c=>{hechos=lienzos(c,{rota:true})}});
  firma=cajaFirma(v);
  subidas=[];
  await eligeFirma(firma,{name:'contrato.pdf',size:5000,type:'application/pdf'});
  assert.deepEqual(subidas,[]);
  assert.equal(firma.children[0].textContent,'No se ha puesto: Eso no es una imagen que pueda usar de firma. Vale un PNG o un JPG.');
});

test('Con una firma ya puesta, la caja la enseña al abrirse; una imagen pequeña no ofrece tallas que la estiren a más del doble',async()=>{
  const v=await abre({correo_firma_ve:()=>new Blob(['12345'])},{estado:{correo:{...CON_CORREO.correo,firma:{ancho:200,alto:80,muestra:200,peso:'4 KB'}}},
    prepara:c=>{c.URL={createObjectURL:b=>'blob:firma-'+b.size,revokeObjectURL(){}}}});
  const firma=cajaFirma(v);
  await espera();
  assert.equal(v.llamo('correo_firma_ve').length,1);
  assert.deepEqual([firma.children[1].src,firma.children[1].width],['blob:firma-5',200]);
  assert.deepEqual(firma.children[2].children.map(b=>[b.textContent,b.title]),[['pequeña','240 píxeles de ancho'],['mediana','400 píxeles de ancho']]);
});

// ───── Varias cuentas ─────
const DOS_CUENTAS=(mas={})=>({...ESTADO,correo:{...CON_CORREO.correo,puesta:true,direccion:'ana@acme.test',varias:true,caben:4,empresas:[{id:'e1',nombre:'Acme',color:1},{id:'e2',nombre:'Hidrotec',color:2}],
  cuentas:[{direccion:'ana@acme.test',empresa:{id:'e1',nombre:'Acme',color:1},firma:FIRMA},{direccion:'ana@hidrotec.test',empresa:null,firma:null}],...mas}});
const cuentasDe=v=>v.ids.ajusteCuerpo.children.at(-1).children.filter(k=>k.className==='bz-cuenta');
test('Con dos cuentas, cada una tiene su empresa, su firma y su «quitar», y nada de una toca a la otra',async()=>{
  const v=await abre({correo_empresa:()=>DOS_CUENTAS(),correo_firma:()=>DOS_CUENTAS(),correo_quita:()=>DOS_CUENTAS(),correo_firma_ve:()=>new Blob(['x']),correo_bandeja:()=>LLEVA()},
    {estado:DOS_CUENTAS(),prepara:c=>{lienzos(c);c.URL={createObjectURL:()=>'blob:1',revokeObjectURL(){}}}});
  v.ids.correo.onclick();await espera();
  const [acme,hidro]=cuentasDe(v);
  assert.match(acme.textContent,/ana@acme\.test/);
  assert.deepEqual(v.llamo('correo_firma_ve').map(c=>c[1]),[{cuenta:'ana@acme.test'}],'solo la que tiene imagen');
  const sel=hidro.children.find(k=>k.className==='bz-de').children.find(k=>k.tag==='select');
  assert.deepEqual([sel.value,sel.children.map(o=>o.textContent)],['',['Sin decir','Acme','Hidrotec']]);
  sel.value='e2';await sel.onchange();
  assert.deepEqual(v.llamo('correo_empresa')[0][1],{cuenta:'ana@hidrotec.test',empresa:'e2'});
  const firma=hidro.children.find(k=>k.className==='firma');
  await eligeFirma(firma,{name:'logo.png',size:1000,type:'image/png'});
  assert.equal(decodeURIComponent(v.cabeceras.find(c=>c[0]==='correo_firma')[1]['X-Cuenta']),'ana@hidrotec.test');
  await hidro.children.find(k=>k.tag==='button'&&k.textContent==='quitar esta cuenta').onclick();
  assert.deepEqual(v.llamo('correo_quita')[0][1],{cuenta:'ana@hidrotec.test'});
});
test('«añadir otra cuenta» la pone como otra, sin tocar la que ya está; llena, no se ofrece',async()=>{
  const una=DOS_CUENTAS();una.correo.cuentas.pop();una.correo.varias=false;
  const v=await abre({correo_pon:()=>DOS_CUENTAS(),correo_firma_ve:()=>new Blob(['x']),correo_bandeja:()=>LLEVA()},{estado:una,prepara:c=>{c.URL={createObjectURL:()=>'blob:1',revokeObjectURL(){}}}});
  v.ids.correo.onclick();await espera();
  const forma=()=>v.ids.ajusteCuerpo.children.at(-1);
  forma().children.find(k=>k.textContent==='añadir otra cuenta').onclick();
  assert.match(forma().textContent,/Pon la otra cuenta\./);
  const [direccion,clave]=forma().children.filter(k=>k.tag==='input');
  direccion.value='ana@hidrotec.test';clave.value='secreta';
  await forma().onsubmit({preventDefault(){}});await espera();
  const fue=v.llamo('correo_pon')[0][1];
  assert.deepEqual([fue.direccion,fue.otra],['ana@hidrotec.test',true]);
  assert.equal(cuentasDe(v).length,2,'y se ven las dos');
  const llena=await abre({correo_firma_ve:()=>new Blob(['x'])},{estado:DOS_CUENTAS({caben:2}),prepara:c=>{c.URL={createObjectURL:()=>'blob:1',revokeObjectURL(){}}}});
  llena.ids.correo.onclick();
  assert.equal(llena.ids.ajusteCuerpo.children.at(-1).children.some(k=>k.textContent==='añadir otra cuenta'),false);
});

// ───── La voz de LIV, puesta de fábrica ─────────────────────────────
const KATE={voz:'kate',nombre:'Kate',puesta:true,fuera:'',recargo:1};
const CON_KATE={...CON_PRO,voz:'kate',nombre:'Kate',casa:KATE};
const VOCES_KATE=[{id:'kate',nombre:'Kate',detalle:'la voz de LIV · mujer · en español'},...VOCES_PRO];
const notaCasa=caja=>caja.children.find(k=>k.className==='casanota');
const cajaDeVoz=async(pro,rutas={})=>{
  const v=await abre({voz_voces:()=>({voces:VOCES_KATE}),...rutas},{estado:{voz_pro:pro,velocidad:1}});
  v.ids.voz.onclick();
  await new Promise(r=>setTimeout(r,10));
  return {v,caja:v.ids.ajusteCuerpo.children[0]};
};
// Lo dicho en la conversación sobre la voz de LIV (la caja de la voz, que también está ahí, no cuenta).
const deLaCasa=v=>v.lineas().filter(l=>l[0]==='hace'&&/voz de LIV/.test(l[1]));

test('La voz de LIV viene puesta y sale la primera de la lista; sin nada que avisar, no avisa de nada',async()=>{
  const {v,caja}=await cajaDeVoz(CON_KATE);
  const lista=dentro(caja,'select').at(-1);
  assert.equal(lista.children[0].textContent,'Kate — la voz de LIV · mujer · en español');
  assert.equal(lista.value,'kate');
  assert.equal(notaCasa(caja).hidden,true);
  assert.equal(notaCasa(caja).textContent,'');
  // La nota de cómo habla sigue justo debajo de sus botones.
  const grupo=caja.children.find(k=>k.className==='tonos');
  assert.equal(caja.children[caja.children.indexOf(grupo)+1].className,'tononota');
  assert.equal(deLaCasa(v).length,0);
});

test('Un estado sin datos de la voz de LIV (un servidor de antes) no rompe la caja de la voz',async()=>{
  const {caja}=await cajaDeVoz({...CON_PRO});
  assert.equal(notaCasa(caja).hidden,true);
});

test('Si la voz de LIV gasta más créditos de lo normal, se dice en su caja',async()=>{
  const {caja}=await cajaDeVoz({...CON_KATE,casa:{...KATE,recargo:2.5}});
  assert.equal(notaCasa(caja).hidden,false);
  assert.match(notaCasa(caja).textContent,/^Esta voz gasta 2,5 veces los créditos normales/);
});

test('Con otra voz elegida, el recargo de la voz de LIV no se menciona',async()=>{
  const {caja}=await cajaDeVoz({...CON_PRO,casa:{...KATE,puesta:false,recargo:2.5}});
  assert.equal(notaCasa(caja).hidden,true);
});

test('Si la cuenta no puede usar la voz de LIV, su caja dice con cuál habla y por qué, sin repetirlo al abrir',async()=>{
  const fuera='Tu plan de ElevenLabs no permite esto.';
  const {v,caja}=await cajaDeVoz({...CON_PRO,casa:{...KATE,puesta:false,fuera}});
  assert.equal(notaCasa(caja).hidden,false);
  assert.equal(notaCasa(caja).textContent,'La voz de LIV (Kate) no se ha podido usar con tu cuenta de ElevenLabs y hablo con Valeria. '
    +'Motivo: Tu plan de ElevenLabs no permite esto. Si la eliges en la lista, la vuelvo a probar.');
  // Ya estaba así al abrir LIV: en la conversación no se dice cada vez.
  assert.equal(deLaCasa(v).length,0);
});

test('La voz de LIV deja de servir durante un turno: se dice una vez, con qué voz sigue y por qué',async()=>{
  let pro=CON_KATE;
  const v=await abre({estado:()=>({...ESTADO,voz_pro:pro}),turno:()=>[{t:'texto',d:'Hola.'},FIN]});
  assert.equal(deLaCasa(v).length,0);
  // Durante el turno, el servidor ha tenido que pasar a la voz de reserva.
  pro={...CON_PRO,casa:{...KATE,puesta:false,fuera:'Esa voz ya no está.'}};
  await v.escribe('hola');
  await espera();
  assert.deepEqual(deLaCasa(v),[['hace','No he podido usar la voz de LIV (Kate) con tu cuenta de ElevenLabs, y hablo con Valeria. '
    +'Motivo: Esa voz ya no está. La puedes volver a elegir en «Voz y oído».']]);
  await v.escribe('otra vez');
  await espera();
  assert.equal(deLaCasa(v).length,1,'lo repitió');
});

test('Mientras la voz de LIV funciona, tras un turno no se dice nada de ella',async()=>{
  const v=await abre({estado:()=>({...ESTADO,voz_pro:CON_KATE}),turno:()=>[{t:'texto',d:'Hola.'},FIN]});
  await v.escribe('hola');
  await espera();
  assert.equal(deLaCasa(v).length,0);
});


// ───── Grabar una reunión ─────
const late=async v=>{const r=v.relojes.find(([fn])=>/late/.test(fn.name||String(fn)));await r[0]();await new Promise(s=>setTimeout(s,10))};
test('Mientras graba una reunión no abre conversación, ni con la tecla, y lo dice',async()=>{
  const v=await abre();
  await v.manos().graba({titulo:'Obra',proyecto:0,pc:false});
  assert.deepEqual(v.pedidas,[['empieza',{titulo:'Obra',proyecto:0,pc:false}]]);
  assert.equal(v.ids.grabando.hidden,false);
  assert.match(v.ids.estado.textContent,/grabando la reunión/);
  await v.ids.mic.onclick();
  assert.equal(v.ver().viva,false);
  assert.match(v.ids.aviso.textContent,/hasta que la termines no escucho/);
});

test('Mientras graba se le puede escribir, y contesta por escrito: su voz no sale en la grabación',async()=>{
  const v=await abre({turno:()=>[{t:'texto',d:'Mañana a las diez.'},{t:'voz',n:1},FIN]});
  await v.manos().graba({});
  await v.escribe('¿A qué hora es la visita?');
  await new Promise(r=>setTimeout(r,30));
  assert.ok(v.lineas().some(([,t])=>/Mañana a las diez/.test(t)));
  assert.deepEqual([v.llamo('di').length,v.llamo('voz_linea').length,v.dichoSistema],[0,0,[]]);
});

test('«Terminar» desde cualquier panel cierra la grabación, y vuelve a estar en espera',async()=>{
  const v=await abre();
  await v.manos().graba({});
  v.caja.grabacion.cambia({id:1,titulo:'x',segundos:3725});
  assert.equal(v.ids.grabandoReloj.textContent,'1:02:05');
  v.ids.grabandoVer.onclick();
  assert.deepEqual(v.escena('pon').at(-1),'reuniones');
  await v.ids.grabandoFin.onclick();
  assert.equal(v.ids.grabando.hidden,true);
  assert.match(v.ids.estado.textContent,/Disponible/);
});

test('Lo que se corta al grabar se avisa, sin códigos',async()=>{
  const v=await abre();
  v.caja.grabacion.fin({id:1,guardada:true,porque:'Se ha desconectado el micrófono. He guardado lo grabado. [X_Y]',faltan:0});
  assert.equal(v.ids.aviso.textContent,'Se ha desconectado el micrófono. He guardado lo grabado.');
  v.caja.grabacion.fin({id:1,guardada:true,porque:'',faltan:2});
  assert.match(v.ids.aviso.textContent,/faltan los últimos segundos/);
});

test('Cada trozo grabado va como sonido, con su reunión y su número',async()=>{
  const v=await abre({reunion_audio:()=>({partes:3,bytes:9})});
  await v.caja.grabacion.trozo(7,2,new Blob(['xx']));
  const [,cabeza]=v.cabeceras.find(c=>c[0]==='reunion_audio');
  assert.deepEqual([cabeza['X-Reunion'],cabeza['X-Parte'],cabeza['Content-Type']],['7','2','application/octet-stream']);
});

test('Pedida por voz, empieza cuando LIV acaba de decirlo; y pedida para cerrar, cierra',async()=>{
  let graba={empieza:true,titulo:'Obra',proyecto:4};
  const v=await abre({pulso:()=>{const g=graba;graba=null;return {llamada:false,avisos:[],graba:g}}});
  await late(v);
  assert.deepEqual(v.pedidas,[],'aún puede estar hablando');
  await new Promise(r=>setTimeout(r,1700));
  assert.deepEqual(v.pedidas,[['empieza',{titulo:'Obra',proyecto:4}]]);
  assert.equal(v.escena('pon').at(-1),'reuniones');
  graba={termina:1};
  await late(v);
  assert.equal(v.pedidas.at(-1)[0],'termina');
});

test('Cuando un acta está lista, se dice y se vuelve a mirar el gasto; grabando otra, se queda en la pantalla',async()=>{
  const nueva=()=>({llamada:false,avisos:[],novedades:[{clase:'reunion',titulo:'Obra',texto:'Ya está el acta de «Obra».'}]});
  const v=await abre({pulso:nueva});
  const antes=v.llamo('estado').length;
  await late(v);
  assert.ok(v.lineas().some(([,t])=>/reunión · Obra/.test(t)));
  assert.ok(v.lineas().some(([,t])=>/Ya está el acta/.test(t)));
  assert.equal(v.llamo('estado').length,antes+1);
  const w=await abre({pulso:nueva});
  await w.manos().graba({});
  await late(w);
  await new Promise(r=>setTimeout(r,20));
  assert.ok(w.lineas().some(([,t])=>/Ya está el acta/.test(t)));
  assert.deepEqual([w.llamo('di').length,w.llamo('voz_linea').length,w.dichoSistema],[0,0,[]]);
});

test('«Preparar correo» deja el Word puesto y el correo empezado: a quién va lo dice la persona',async()=>{
  const puesto=LLEVA([{k:1,nombre:'Acta Obra.docx',pesa:'20 KB'}]);
  const v=await abre({reunion:()=>({bandeja:puesto}),correo_bandeja:()=>puesto});
  await v.manos().actaCorreo(3,'Obra');
  assert.deepEqual(v.llamo('reunion').map(c=>c[1]),[{correo:3}]);
  assert.equal(v.escena('pon').at(-1),'correo');
  assert.equal(v.ids.dicho.value,'Mándale el acta de «Obra» a ');
  assert.equal(v.llamo('turno').length,0,'no se manda nada solo');
});

test('En los paneles no se ve lo hablado: lo contestado queda a un clic, y asiente si ha hecho algo',async()=>{
  const v=await abre({turno:()=>[{t:'accion',ve:'Tarea apuntada',ok:true},{t:'texto',d:'Apuntada.'},FIN]});
  v.caja.escena='agenda';
  await v.escribe('apunta llamar a Juan');
  assert.equal(v.ids.leeDicho.hidden,false);
  await v.ids.leeDicho.onclick();
  assert.equal(v.caja.escena,'charla');
  await v.escribe('apunta otra');
  assert.equal(v.ids.leeDicho.hidden,true,'con la conversación delante sobra');
});

test('En la lista de correos no sale «Adjuntar» hasta que hay algo puesto',async()=>{
  const b=bandejaViva();
  const v=await abre({correo_bandeja:b.ruta},{estado:CON_CORREO});
  assert.equal(v.ids.correoLleva.hidden,true);
  await elige(v.ids.correoLleva,PLANO);
  assert.equal(v.ids.correoLleva.hidden,false);
});

test('Como tinta de luz se la puede poner junto a un panel, y si se le pide un gesto dice por qué no',async()=>{
  const v=await abre({turno:()=>[{...MUEVE,gesto:undefined,encuadre:'tinta'},{...MUEVE,encuadre:undefined},FIN]});
  const pedido=conFigura(v,cual=>cual!=='gesto');
  v.caja.document.body.dataset={vista:'tinta',encuadre:'rostro'};v.caja.escena='agenda';
  await v.escribe('ponte como tinta y baila');
  assert.deepEqual(pedido,['encuadre tinta','gesto gira']);
  assert.equal(v.lineas()[1][0],'hace');assert.match(v.lineas()[2][1],/así no hago gestos/);
  assert.deepEqual(v.escena('pon'),[],'no hace falta quitar el panel');
});

// ───── «Oye LIV» ─────────────────────
test('Si «Oye LIV» está encendida, al abrir la ventana ya escucha su nombre; y si no, se ve dónde encenderla',async()=>{
  const con=async oye=>{
    const puesto=[];
    const v=await abre({},{estado:{oye},prepara:caja=>{caja.LivAtenta={arranca(){},pon:si=>puesto.push(si),despierta:()=>false,finPrueba(){},suelta(){},oyo:()=>[]}}});
    return {puesto,oculto:v.ids.oye.hidden};
  };
  assert.deepEqual(await con({hay:true,puesto:true,listo:true,sensible:'normal'}),{puesto:[true],oculto:false});
  assert.deepEqual(await con({hay:true,puesto:false,listo:false,sensible:'normal'}),{puesto:[false],oculto:false});
  assert.deepEqual(await con({hay:false,puesto:false}),{puesto:[false],oculto:true});
});

// ───── Dos hilos: lo que se charla con ella y lo de trabajo ─────
// Una ventana que cambia de escena de verdad: la de siempre solo dice que está con ella.
function enEscena(){
  const e={donde:'ella',v:null};
  e.pon=caja=>{const antes=caja.LivEscenas;caja.LivEscenas=new Proxy({},{get:(_,k)=>k==='cual'?()=>e.donde:k==='pon'?a=>{e.donde=a;if(e.v)e.v.manos().llega(a);return true}:antes[k]})};
  return e;
}
test('Lo de trabajo no sale en la pantalla de LIV: un modelo listo se avisa ahí y se ve en «Trabajar»',async()=>{
  const e=enEscena(), v=e.v=await abre({},{prepara:caja=>{e.pon(caja);caja.LivMaqueta={tarjeta:()=>new El('section'),visor:()=>new El('div')}}});
  vm.runInContext("ensenaMaqueta({id:'m_1',chat:'',nombre:'Caldera'})",v.caja);
  const hablando=()=>v.caja.document.body.classList.contains('hablando');
  assert.equal(hablando(),false,'su pantalla no cambia');
  assert.match(v.ids.aviso.textContent,/El modelo de «Caldera» está listo\. Ver en «Trabajar»/);
  v.ids.aviso.children.find(k=>k.tag==='button').onclick();
  await new Promise(r=>setTimeout(r,10));
  assert.deepEqual([e.donde,hablando(),v.ids.aviso.hidden,v.ids.hablado.children[0].hilo],['charla',true,true,'trabajo']);
  v.caja.LivEscenas.pon('ella');assert.equal(hablando(),false);
});
test('Un documento que LIV deja sale una vez, detrás de su respuesta; desde otro panel se avisa',async()=>{
  const papel=n=>({t:'papel',papel:{id:'d_1',nombre:n,clase:'Word'}});
  const e=enEscena(), v=e.v=await abre({turno:()=>[{t:'texto',d:'Listo.'},papel('Oferta.docx'),FIN],papel:()=>({})},{prepara:caja=>e.pon(caja)});
  const suyos=()=>v.ids.hablado.children.filter(k=>k.dePapel==='d_1');
  await v.escribe('hazme la oferta');
  assert.deepEqual([suyos().length,suyos()[0].hilo,v.caja.papeles[0][2]],[1,'liv',true]);
  assert.equal(v.ids.hablado.children.at(-1),suyos()[0]);
  await v.escribe('y otra vez');
  assert.equal(suyos().length,1,'el mismo documento no se repite');
  assert.equal(v.ids.hablado.children.at(-1),suyos()[0]);
  e.donde='agenda';await v.escribe('cámbiale el precio');
  assert.match(v.ids.aviso.textContent,/«Oferta\.docx» está listo\. Ver/);
  v.caja.papeles.at(-1)[1].quita();assert.equal(suyos().length,0);
  e.donde='archivos';vm.runInContext("ensenaPapel({id:'d_2',nombre:'Memoria.docx',clase:'Word'},'liv')",v.caja);
  assert.equal(e.donde,'ella','de mirar archivos se vuelve a la conversación, donde se ve');
});
test('Lo que empieza charlando y resulta ser trabajo se va entero a «Trabajar», y lo de antes se queda con ella',async()=>{
  let suelta;
  const e=enEscena(), v=e.v=await abre({turno:()=>new Promise(r=>{suelta=()=>r([{t:'texto',d:'Hecho.'},FIN])})},{prepara:caja=>e.pon(caja)});
  vm.runInContext("di('hola','pides');di('Hola.','dice')",v.caja);
  v.ids.dicho.value='modela una caldera';const va=v.ids.barra.onsubmit({preventDefault(){}});
  for(let i=0;i<20&&!suelta;i++)await new Promise(r=>setImmediate(r));
  v.manos().esTrabajo();v.caja.LivEscenas.pon('charla');
  suelta();await va;
  assert.deepEqual(v.ids.hablado.children.map(k=>[k.textContent,k.hilo]).slice(0,4),[['hola','liv'],['Hola.','liv'],['modela una caldera','trabajo'],['Hecho.','trabajo']]);
});

test('Un cambio en un Word por aprobar: cada color con su muestra, y la página como quedaría',async()=>{
  const pedidas=[];
  const v=await abre({turno:()=>[{t:'permiso',n:7,ve:'cambiar Word',detalle:'x',claro:{que:'cambiar «EP-01.docx»',puntos:['Fondo celeste #00AEFF (antes gris #BFBFBF): tabla 1','«#123» → «#456»'],previa:'v_1',ojo:['Te lo pregunto.']}},FIN]},
    {prepara:c=>{c.LivPrevia={pieza:id=>{pedidas.push(id);return c.document.createElement('figure')}}}});
  v.ids.dicho.value='ponle los colores';await v.ids.barra.onsubmit({preventDefault(){}});
  const todo=v.ids.hablado.children.find(k=>k.className==='permiso').children[0], lista=todo.children.find(k=>k.className==='pm-puntos');
  const muestras=lista.children[0].children.filter(k=>k.className==='pm-color');
  assert.deepEqual(muestras.map(m=>[m.style.background,m.title]),[['#00AEFF','#00AEFF'],['#BFBFBF','#BFBFBF']]);
  assert.equal(lista.children[1].children.filter(k=>k.className==='pm-color').length,0,'lo que no es un color se deja como está');
  assert.deepEqual([pedidas,todo.children.some(k=>k.tag==='figure')],[['v_1'],true]);
});

test('El permiso se lee en palabras: la pregunta, a qué afecta y botones que dicen qué hacen; la orden exacta, plegada',async()=>{
  const v=await abre({turno:()=>[{t:'permiso',n:7,ve:'AutoCAD · borrar objetos',detalle:'{"handles":["1049A"]}',claro:{que:'Borrar 148 objetos',donde:'AutoCAD · Planta.dwg',
    para:'quito los ductos viejos',puntos:['Son: 120 líneas, 28 textos'],vuelta:'Guarda antes: Ctrl+Z puede no deshacerlo. Para volver atrás, cierra el dibujo sin guardar.',si:'Sí, borrar'}},FIN]});
  v.ids.dicho.value='borra los ductos viejos';await v.ids.barra.onsubmit({preventDefault(){}});
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso'), todo=caja.children[0];
  const de=c=>todo.children.find(k=>k.className===c);
  assert.equal(de('pm-que').textContent,'¿Borrar 148 objetos?');
  assert.equal(de('pm-para').textContent,'Para qué: quito los ductos viejos');
  assert.equal(de('pm-puntos').children[0].textContent,'Son: 120 líneas, 28 textos');
  const mas=caja.children.at(-1);
  assert.deepEqual([mas.open,mas.children[1].textContent],[false,'{"handles":["1049A"]}'],'entera, pero sin estorbar');
  assert.deepEqual(caja.children.filter(k=>k.tag==='button').map(k=>k.textContent),['Sí, borrar','No, déjalo como está']);
});

// ───── Seguir donde se estaba ─────────────────────
const TARJETA={t:'permiso',n:7,ve:'cerrar Chrome',detalle:'Stop-Process -Name chrome',huella:'h7',claro:{que:'cerrar Chrome',donde:'En este PC',puntos:['Cierra 1 programa'],si:'Sí, ciérralo'}};
const numera=(turno,eventos)=>eventos.map((e,i)=>({...e,turno,sec:i+1}));
const deClase=(v,clase)=>v.ids.hablado.children.filter(k=>k.className===clase);

test('Recargar con un permiso pendiente: la tarjeta vuelve igual, con lo hablado, y el clic vale',async()=>{
  const eventos=numera('tu_1',[{t:'accion',ve:'abrir el Bloc',ok:true,tema:'pc'},TARJETA,{t:'texto',d:'Lo tienes en pantalla.'},{t:'voz',n:1},FIN]);
  // Antes de recargar.
  const antes=await abre({turno:()=>eventos});
  await antes.escribe('cierra chrome');
  const era=deClase(antes,'permiso')[0].textContent;
  // Y después.
  const decididos=[];
  const v=await abre({sesion:()=>({v:1,turno:{id:'tu_1',dicho:'cierra chrome',hilo:'liv',marcha:false,eventos},permisos:[TARJETA],abiertas:[]}),
    permiso:c=>{decididos.push(c);return [FIN]}});
  const cajas=deClase(v,'permiso');
  assert.equal(cajas.length,1);
  assert.equal(cajas[0].textContent,era,'la tarjeta no es la misma');
  assert.deepEqual(v.lineas().map(l=>l[0]).filter(c=>!/permiso/.test(c)).slice(0,3),['pides','hace','dice']);
  assert.equal(v.llamo('voz').length,0,'volvió a decir en voz alta lo de antes');
  assert.deepEqual([v.escena('paso').length,v.panel('paso').length],[0,0],'movió los paneles por algo que ya pasó');
  assert.equal(v.ver().ocupada,false);
  await cajas[0].children.filter(k=>k.tag==='button')[0].onclick();
  assert.deepEqual(decididos,[{n:7,si:true,huella:'h7'}]);
});

const CHAT={id:'t_0123456789ab',titulo:'Limpia el plano',carpeta:'',programa:'AutoCAD',cuando:'10:20',usd:0,como:''};
test('Al recargar a mitad de un trabajo, sigue viéndose hasta el final, en «Trabajar»',async()=>{
  const eventos=numera('tu_1',[{t:'accion',ve:'mirar el plano',ok:true,trabaja:true},{t:'texto',d:'Voy por '},{t:'texto',d:'la mitad'},{t:'texto',d:' y ya.'},FIN]);
  let vez=0;
  let suelta;const acaba=new Promise(r=>{suelta=r});
  const v=await abre({trabajo_abre:c=>({id:c.id,antes:0,turnos:[],maquetas:[]}),trabajos:()=>({carpetas:[],chats:[CHAT],proyectos:[]}),sesion:async c=>{vez++;if(vez>1)await acaba;return vez===1?{turno:{id:'tu_1',dicho:'limpia el plano',hilo:CHAT.id,marcha:true,eventos:eventos.slice(0,3)},permisos:[],abiertas:[]}
    :{turno:{id:'tu_1',marcha:false,eventos:eventos.filter(e=>e.sec>c.sec)},permisos:[]}}});
  for(let i=0;i<200&&!v.ver().ocupada;i++)await new Promise(r=>setTimeout(r,5));
  assert.deepEqual([v.ver().ocupada,v.ver().etapa],[true,'pensando'],'parece libre y está trabajando');
  suelta();
  for(let i=0;i<500&&v.ver().ocupada;i++)await new Promise(r=>setTimeout(r,20));
  assert.equal(v.ver().ocupada,false);
  assert.deepEqual(deClase(v,'dice').map(k=>k.textContent),['Voy por la mitad y ya.']);
  assert.ok(v.escena('pon').includes('charla'));
  assert.deepEqual({...v.llamo('sesion')[1][1]},{turno:'tu_1',sec:3,hilo:CHAT.id});
});

// ───── Varios a la vez ─────────────────────
const DOS='t_bbbbbbbbbbbb', OTRO={...CHAT,id:DOS,titulo:'Resume el PDF',programa:''};
const respira=(n=12)=>new Promise(r=>setTimeout(r,n));
// Dos chats y ella, cada turno abierto hasta que la prueba lo suelta; y a quién se le ha mandado cada cosa.
async function varios(mas={}){
  const abiertos={}, idos=[], pedidos=[];
  const v=await abre({trabajos:()=>({carpetas:[],chats:[CHAT,OTRO],proyectos:[]}),trabajo_abre:c=>{pedidos.push(c.id);return {id:c.id,antes:0,turnos:[],maquetas:[]}},
    turno:(c,h)=>new Promise(r=>{const de=(h||v_cab()).hilo;idos.push([de,c.texto]);abiertos[de]=eventos=>r(eventos)}),mientras:c=>{idos.push(['mientras '+c.chat,c.texto]);return {cogida:true}},
    para:()=>({parada:true}),...mas});
  function v_cab(){const c=v.cabeceras.filter(x=>x[0]==='turno').at(-1);return {hilo:c&&c[1]['X-Hilo']}}
  const va=async id=>{v.caja.escena=id==='liv'?'ella':'charla';if(id!=='liv')await vm.runInContext('LivTrabajos.abre("'+id+'")',v.caja);v.manos().llega(v.caja.escena)};
  const dichos=id=>[...v.ids.hablado.children,...v.ids.fondo.children].filter(k=>k.hilo===id).map(k=>k.textContent);
  return {v,abiertos,idos,pedidos,va,dichos};
}

test('Dos chats y ella trabajan a la vez, y lo que contesta cada uno queda en el suyo',async()=>{
  const {v,abiertos,idos,va,dichos}=await varios();
  await va(CHAT.id);const uno=v.escribe('limpia');await respira();
  await va(DOS);assert.equal(v.ver().ocupada,false,'el otro chat está libre');
  assert.equal(v.ids.parar.hidden,true);
  const dos=v.escribe('resume');await respira();
  await va('liv');const ella=v.escribe('hola');await respira();
  assert.deepEqual(idos,[[CHAT.id,'limpia'],[DOS,'resume'],['liv','hola']]);
  abiertos[DOS]([{t:'accion',ve:'leer el PDF',ok:true,tema:'archivos'},{t:'texto',d:'Trata de ductos.'},FIN]);await dos;
  assert.match(v.ids.aviso.textContent,/«Resume el PDF» ha acabado/);
  assert.equal(v.escena('paso').length,0,'un chat que no se mira no mueve la ventana');
  assert.equal(v.ver().ocupada,true,'ella sigue pensando');
  abiertos.liv([{t:'texto',d:'Hola.'},FIN]);await ella;
  assert.deepEqual([v.ver().ocupada,v.ver().etapa],[false,'reposo']);
  await va(CHAT.id);
  assert.deepEqual([v.ver().ocupada,v.ver().etapa,v.ids.parar.hidden],[true,'pensando',false],'al volver, se ve que sigue');
  abiertos[CHAT.id]([{t:'texto',d:'Limpio.'},FIN]);await uno;
  assert.deepEqual([dichos(CHAT.id).slice(0,2),dichos('liv').slice(0,2)],[['limpia','Limpio.'],['hola','Hola.']]);
  assert.equal(v.ver().ocupada,false);
});

test('«Parar» y lo que se dice mientras van al chat que se tiene delante, no a los demás',async()=>{
  const {v,abiertos,idos,va}=await varios();
  await va(CHAT.id);const uno=v.escribe('limpia');await respira();
  await va(DOS);const dos=v.escribe('resume');await respira();
  await v.escribe('solo la conclusión');
  assert.deepEqual(idos.at(-1),['mientras '+DOS,'solo la conclusión']);
  v.ids.parar.onclick();await respira();
  assert.deepEqual(v.llamo('para').map(c=>({...c[1]})),[{chat:DOS}]);
  assert.equal(v.ids.parar.disabled,true);
  await va(CHAT.id);assert.equal(v.ids.parar.disabled,false,'este no se está parando');
  abiertos[DOS]([{t:'parado',quita:[]},FIN]);abiertos[CHAT.id]([{t:'texto',d:'Hecho.'},FIN]);await Promise.all([uno,dos]);
});

test('Un trabajo que empieza mientras te has ido a otro chat no te quita lo que miras',async()=>{
  const {v,abiertos,va,dichos}=await varios();
  const nace={id:'t_cccccccccccc',titulo:'Escala el plano',carpeta:'',programa:'',cuando:'',usd:0,como:'marcha'};
  v.caja.escena='charla';v.manos().llega('charla');
  const va1=v.escribe('escala el plano');await respira();
  await va(DOS);
  abiertos.nuevo([{t:'trabajo',trabajo:nace},{t:'texto',d:'Escalado.'},FIN]);await va1;
  assert.equal(vm.runInContext('LivTrabajos.abierto()',v.caja),DOS);
  assert.deepEqual(dichos('nuevo'),[],'nada se queda sin dueño');
  assert.equal(v.ids.hablado.children.some(k=>k.hilo===nace.id),false);
});

test('Lo que ella acaba hablando contigo mientras miras un chat se avisa',async()=>{
  const {v,abiertos,va}=await varios();
  await va('liv');const ella=v.escribe('¿qué tengo mañana?');await respira();
  await va(DOS);
  abiertos.liv([{t:'texto',d:'Una llamada.'},FIN]);await ella;
  assert.match(v.ids.aviso.textContent,/Te he contestado a lo de antes/);
});

test('Al recargar con dos trabajando, se siguen los dos; y el que no se abre trae lo suyo al abrirlo',async()=>{
  const linea=(id,d)=>numera(id,[{t:'texto',d}]);
  const sigue={tu_1:[{t:'texto',d:' Uno.',turno:'tu_1',sec:2},{...FIN,turno:'tu_1',sec:3}],tu_2:[{t:'texto',d:' Dos.',turno:'tu_2',sec:2},{...FIN,turno:'tu_2',sec:3}]};
  let suelta;const puerta=new Promise(r=>{suelta=r});
  const guardado={id:DOS,antes:0,turnos:[{dicho:'lo de ayer',eventos:[{t:'texto',d:'Era esto.'}]}],maquetas:[]};
  const v=await abre({trabajos:()=>({carpetas:[],chats:[CHAT,OTRO],proyectos:[]}),trabajo_abre:c=>c.id===DOS?guardado:{id:c.id,antes:0,turnos:[],maquetas:[]},
    sesion:async c=>{if(!c.turno)return {turno:{id:'tu_1',dicho:'limpia',hilo:CHAT.id,marcha:true,eventos:linea('tu_1','Voy.')},
      turnos:[{id:'tu_2',dicho:'resume',hilo:DOS,marcha:true,eventos:linea('tu_2','Leo.')}],permisos:[],abiertas:[]};
      await puerta;return {turno:{id:c.turno,marcha:false,eventos:sigue[c.turno]},permisos:[]}}});
  await respira(30);
  assert.equal(v.ver().ocupada,true);
  await vm.runInContext('LivTrabajos.abre("'+DOS+'")',v.caja);
  assert.deepEqual(v.ids.hablado.children.filter(k=>k.hilo===DOS).map(k=>k.textContent),['lo de ayer','Era esto.','resume','Leo.']);
  suelta();
  for(let i=0;i<200&&vm.runInContext('turnos.size',v.caja);i++)await respira(5);
  assert.equal(v.ids.hablado.children.filter(k=>k.hilo===DOS)[3].textContent,'Leo. Dos.');
  assert.equal(vm.runInContext('turnos.size',v.caja),0);
});

// ───── Los que reparte LIV ─────────────────────
test('Lo que LIV reparte se sigue solo: sale en su chat, se cuenta en la pestaña y avisa al acabar',async()=>{
  let solas=[], suelta;const puerta=new Promise(r=>{suelta=r}), pestana={dataset:{escena:'charla'}};
  const v=await abre({trabajos:()=>({carpetas:[],chats:[CHAT,OTRO],proyectos:[]}),pulso:()=>({llamada:false,avisos:[],solas}),
    trabajo_abre:c=>({id:c.id,antes:0,turnos:[],maquetas:[]}),
    turno:()=>{solas=[{hilo:CHAT.id,turno:'tu_1',dicho:'limpia el plano'},{hilo:DOS,turno:'tu_2',dicho:'resume'}];return [{t:'accion',ve:'repartir · 2 trabajos',ok:true,reparte:true,breve:true},{t:'texto',d:'Dos en marcha.'},FIN]},
    sesion:async c=>{if(!c.turno)return {turno:null,permisos:[]};
      if(c.turno==='tu_2')await puerta;
      return {turno:{id:c.turno,marcha:false,eventos:numera(c.turno,[{t:'texto',d:'Hecho '+c.turno},FIN])},permisos:[]}}});
  v.caja.document.querySelector=q=>q.includes('charla')?pestana:null;
  await v.escribe('limpia el plano y resume');
  for(let i=0;i<100&&!v.llamo('sesion').some(c=>c[1].turno==='tu_2');i++)await respira(5);
  assert.equal(v.escena('paso').length,1,'repartir no se la lleva a «Trabajar»');
  await respira(20);
  assert.equal(vm.runInContext('turnos.has("'+DOS+'")',v.caja),true);
  assert.equal(pestana.dataset.marcha,1);
  assert.match(v.ids.aviso.textContent,/ha acabado/);
  assert.equal(v.ver().ocupada,false,'ella queda libre');
  // El pulso lo vuelve a decir mientras sigue: no se sigue dos veces.
  const [late]=v.relojes.find(([,ms])=>ms===1500), antes=v.llamo('sesion').length;
  await late();await late();
  assert.equal(v.llamo('sesion').length,antes);
  await vm.runInContext('LivTrabajos.abre("'+DOS+'")',v.caja);
  suelta();await respira(30);
  assert.deepEqual(v.ids.hablado.children.filter(k=>k.hilo===DOS).map(k=>k.textContent).slice(0,2),['resume','Hecho tu_2']);
  assert.equal(pestana.dataset.marcha,undefined);
});

test('Si acaban varios, un aviso los nombra a todos, y delante el que espera tu clic',async()=>{
  const {v,abiertos,va}=await varios();
  await va(CHAT.id);const uno=v.escribe('limpia');await respira();
  await va(DOS);const dos=v.escribe('resume');await respira();
  await va('liv');
  abiertos[DOS]([{t:'texto',d:'Hecho.'},FIN]);await dos;
  assert.match(v.ids.aviso.textContent,/^«Resume el PDF» ha acabado\./);
  abiertos[CHAT.id]([{t:'texto',d:'Hecho.'},FIN]);await uno;
  assert.match(v.ids.aviso.textContent,/^«Resume el PDF» y «Limpia el plano» han acabado\./);
  await va(CHAT.id);const mas=v.escribe('y céntralo');await respira();
  await va(DOS);const otra=v.escribe('y mándalo');await respira();await va('liv');
  abiertos[CHAT.id]([{t:'texto',d:'Hecho.'},FIN]);await mas;
  abiertos[DOS]([{t:'permiso',n:9,ve:'enviar correo',detalle:'x'},FIN]);await otra;
  assert.match(v.ids.aviso.textContent,/^«Resume el PDF» espera tu clic\. «Limpia el plano» ha acabado\./);
});

test('Un chat en cola que se está mirando pasa a trabajar delante de ti',async()=>{
  let solas=[], suelta;const puerta=new Promise(r=>{suelta=r}), nota={t:'nota',d:'En cola: empieza solo'};
  let hay=[{dicho:'resume',eventos:[nota]}];
  const v=await abre({trabajos:()=>({carpetas:[],chats:[{...OTRO,como:'cola'}],proyectos:[]}),pulso:()=>({llamada:false,avisos:[],solas}),
    trabajo_abre:c=>({id:c.id,antes:0,turnos:hay,maquetas:[]}),
    sesion:async c=>{if(!c.turno)return {turno:null,permisos:[]};await puerta;return {turno:{id:'tu_2',marcha:false,eventos:numera('tu_2',[{t:'texto',d:'Hecho.'},FIN])},permisos:[]}}});
  v.caja.escena='charla';await vm.runInContext('LivTrabajos.abre("'+DOS+'")',v.caja);v.manos().llega('charla');
  const visto=()=>v.ids.hablado.children.filter(k=>k.hilo===DOS).map(k=>k.textContent);
  assert.deepEqual(visto(),['resume',nota.d]);
  assert.match(v.ids.trTodo.children[0].children[0].children[1].textContent,/en cola/);
  hay=[];solas=[{hilo:DOS,turno:'tu_2',dicho:'resume'}];
  vm.runInContext('aviso("Otro ha acabado.",true)',v.caja);
  await v.relojes.find(([,ms])=>ms===1500)[0]();await respira(20);
  assert.deepEqual([visto(),v.ver().ocupada,v.ids.parar.hidden],[['resume'],true,false]);
  assert.match(v.ids.aviso.textContent,/Otro ha acabado/,'que empiece solo no borra el aviso');
  suelta();await respira(30);
  assert.deepEqual([visto().slice(0,2),v.ver().ocupada],[['resume','Hecho.'],false]);
});

test('Un trabajo que acaba mientras se abre su chat no se dibuja dos veces',async()=>{
  let suelta, solas=[];const puerta=new Promise(r=>{suelta=r});
  const v=await abre({trabajos:()=>({carpetas:[],chats:[{...OTRO,como:'cola'}],proyectos:[]}),pulso:()=>({llamada:false,avisos:[],solas}),
    // cuando contesta, el turno ya consta acabado en su hoja; pero la ventana aún lo está contando
    trabajo_abre:c=>({id:c.id,antes:0,maquetas:[],turnos:solas.length?[{turno:'tu_1',dicho:'antes',eventos:[{t:'texto',d:'De antes.'}]},{turno:'tu_2',dicho:'resume',eventos:[{t:'texto',d:'Hecho.'}]}]:[]}),
    sesion:async c=>{if(!c.turno)return {turno:null,permisos:[]};await puerta;return {turno:{id:'tu_2',marcha:false,eventos:numera('tu_2',[{t:'texto',d:'Hecho.'},FIN])},permisos:[]}}});
  v.caja.escena='charla';await vm.runInContext('LivTrabajos.abre("'+DOS+'")',v.caja);v.manos().llega('charla');
  solas=[{hilo:DOS,turno:'tu_2',dicho:'resume'}];
  await v.relojes.find(([,ms])=>ms===1500)[0]();await respira(20);
  suelta();await respira(30);
  const visto=v.ids.hablado.children.filter(k=>k.hilo===DOS).map(k=>k.textContent);
  assert.deepEqual([visto.filter(t=>t==='resume').length,visto.filter(t=>t==='Hecho.').length,visto.includes('De antes.')],[1,1,true]);
});

test('Un trabajo que empieza y acaba entre dos latidos deja igual su tarjeta, y no se queda en «trabajando»',async()=>{
  let permisos=[], como='marcha', esperan=[], marchan=[DOS], veces=0;
  const v=await abre({trabajos:()=>{veces++;return {carpetas:[],chats:[{...OTRO,como}],proyectos:[]}},trabajo_abre:c=>({id:c.id,antes:0,turnos:[],maquetas:[]}),
    pulso:()=>({llamada:false,avisos:[],solas:[],marchan,esperan}),sesion:()=>({turno:null,permisos})});
  v.caja.escena='charla';await vm.runInContext('LivTrabajos.abre("'+DOS+'")',v.caja);v.manos().llega('charla');await respira(10);
  const late=v.relojes.find(([,ms])=>ms===1500)[0], tarjetas=()=>v.ids.hablado.children.filter(k=>/^permiso/.test(k.className));
  const antes=veces;await late();await respira(10);
  assert.deepEqual([tarjetas().length,veces-antes],[0,0],'sigue en marcha: no hay nada que pedir');
  marchan=[];como='espera';esperan=[7];permisos=[{t:'permiso',n:7,ve:'limpiar',detalle:'x',hilo:DOS}];
  await late();await respira(10);
  assert.equal(tarjetas().length,1);
  assert.match(v.ids.trTodo.children[0].children[0].children[1].textContent,/espera tu clic/);
  await late();await respira(10);assert.equal(tarjetas().length,1,'no se repite');
  vm.runInContext('LivPermisos.quita(7)',v.caja);await late();await respira(10);
  assert.equal(tarjetas().length,0,'recién contestada no vuelve, aunque el servidor aún la tenga');
});

test('Un chat que se queda esperando tu clic lo dice aunque estés en otro panel, y lleva hasta él',async()=>{
  const v=await abre({trabajos:()=>({carpetas:[],chats:[CHAT],proyectos:[]}),trabajo_abre:c=>({id:c.id,antes:0,turnos:[],maquetas:[]}),
    turno:()=>[{t:'permiso',n:3,ve:'limpiar',detalle:'x'},{t:'texto',d:'Lo tienes para aprobar.'},FIN]});
  v.caja.escena='charla';
  await vm.runInNewContext('LivTrabajos.abre("'+CHAT.id+'")',v.caja);
  const va=v.escribe('limpia');v.caja.escena='agenda';await va;
  assert.match(v.ids.aviso.textContent,/«Limpia el plano» espera tu clic/);
  await v.ids.aviso.children.find(k=>k.tag==='button').onclick();await new Promise(r=>setTimeout(r,10));
  assert.equal(v.caja.escena,'charla');
});

test('Si se corta a mitad, se dice, se pide lo que falta y no se repite nada',async()=>{
  const eventos=numera('tu_1',[{t:'accion',ve:'paso uno',ok:true},{t:'accion',ve:'paso dos',ok:true},FIN]);
  let abierta=false, avisado='';
  const v=await abre({turno:()=>eventos.slice(0,1),
    sesion:c=>{if(!abierta){abierta=true;return {turno:null,permisos:[],abiertas:[]}}
      avisado=v.ids.aviso.textContent;return {turno:{id:'tu_1',marcha:false,eventos},permisos:[]}}});
  await v.escribe('haz dos cosas');
  assert.match(avisado,/Se ha cortado la conexión/);
  assert.deepEqual(v.lineas().filter(l=>/^hace/.test(l[0])).map(l=>l[1]).slice(0,2),['paso uno','paso dos']);
  assert.equal(v.ids.aviso.hidden,true);
});

test('Si LIV se cerró a mitad, no hace como si hubiera acabado',async()=>{
  const v=await abre({turno:()=>numera('tu_1',[{t:'accion',ve:'paso uno',ok:true}]),sesion:()=>({turno:null,permisos:[],abiertas:[]})});
  await v.escribe('haz algo');
  assert.match(v.ids.aviso.textContent,/no sé hasta dónde llegó.*Mira cómo quedó antes/);
  assert.doesNotMatch(v.ids.aviso.textContent,/no llegó|otra vez/);
  assert.equal(v.ver().ocupada,false);
});

test('Un turno que acaba mal sin decir por qué, y un suceso que la ventana no conoce, no se callan',async()=>{
  let v=await abre({turno:()=>[{t:'fin',como:'fallo'}]});
  await v.escribe('hola');
  assert.match(v.ids.aviso.textContent,/por un fallo mío/);
  v=await abre({turno:()=>[{t:'cosa_nueva'},FIN]});
  await v.escribe('hola');
  assert.match(v.ids.aviso.textContent,/Pulsa F5/);
});

test('Si lo que se aprobó ya no es lo que hay, no se hace y la tarjeta de ahora vuelve',async()=>{
  const nueva={...TARJETA,huella:'h8'};
  let abierta=false;
  const v=await abre({turno:()=>[TARJETA,FIN],permiso:()=>{throw Object.assign(Error('Lo que has visto no es lo que hay ahora.'),{codigo:'PERMISO_OTRO'})},
    sesion:()=>{const permisos=abierta?[nueva]:[];abierta=true;return {turno:null,permisos,abiertas:[]}}});
  await v.escribe('cierra chrome');
  await deClase(v,'permiso')[0].children.filter(k=>k.tag==='button')[0].onclick();
  assert.match(v.ids.aviso.textContent,/no es lo que hay ahora/);
  assert.equal(deClase(v,'permiso').length,1);
});

const DUDA={id:'op_1',estado:'incierta',que:'Limpiar el plano',dibujo:'Planta.dwg',cuando:'hoy a las 14:06',puntos:['Borra 3 objetos'],copia:'Planta · antes.dwg',donde:'Documentos, LIV, Copias de planos'};
test('Un cambio que no se sabe cómo quedó: sale al abrir y lo cierra la persona',async()=>{
  const dichos=[];
  const v=await abre({sesion:()=>({turno:null,permisos:[],abiertas:[DUDA]}),
    aclara:c=>{dichos.push(c);if(c.como==='mira')throw Object.assign(Error('Ponlo delante en AutoCAD.'),{codigo:'PLANO_NO_DELANTE'});return {dice:'Se hizo.'}}});
  const caja=deClase(v,'permiso aclara')[0], botones=caja.children.filter(k=>k.tag==='button');
  assert.match(caja.textContent,/¿Cómo quedó este cambio\?.*Planta\.dwg.*No lo repito/s);
  assert.deepEqual(botones.map(b=>b.textContent),['Que lo mire LIV','Sí se hizo','No se hizo','Ya lo he arreglado','Luego']);
  await botones[0].onclick();
  assert.match(caja.textContent,/Ponlo delante en AutoCAD/);
  assert.equal(botones[1].disabled,false);
  await botones[1].onclick();
  assert.deepEqual(dichos.map(d=>d.como),['mira','se_hizo']);
  assert.equal(deClase(v,'permiso aclara').length,0);
});

test('Un cambio sin aclarar se puede dejar para luego: no tapa los paneles y espera en «Trabajar»',async()=>{
  const dichos=[];
  const v=await abre({sesion:()=>({turno:null,permisos:[],abiertas:[DUDA]}),aclara:c=>{dichos.push(c);return {dice:'x'}}});
  const caja=deClase(v,'permiso aclara')[0];
  v.caja.escena='monday';v.manos().llega('monday');
  assert.equal(caja.className,'permiso aclara','sin pedirlo, sigue a la vista');
  caja.children.filter(k=>k.tag==='button').pop().onclick();
  assert.equal(caja.className,'permiso-luego');
  assert.match(v.ids.aviso.textContent+v.ids.hablado.textContent,/Te espera en «Trabajar»/);
  v.caja.escena='charla';v.manos().llega('charla');
  assert.equal(caja.className,'permiso aclara');
  v.caja.escena='correo';v.manos().llega('correo');
  assert.equal(caja.className,'permiso-luego');
  assert.deepEqual(dichos,[],'no se ha aclarado nada');
});

test('Si falta historial, la tarjeta manda mirar los planos y no pregunta cómo quedó',async()=>{
  const dichos=[];let vez=0;
  const falta={id:'revisar',estado:'revisar',que:'',dibujo:'',cuando:'hoy',puntos:['«Planta.dwg»: Limpiar el plano, del hoy'],porque:'danado',copia:''};
  const v=await abre({sesion:()=>({turno:null,permisos:[],abiertas:[falta,{...DUDA,id:'op_2',estado:'ilegible',puntos:[],copia:''}]}),
    aclara:c=>{dichos.push({...c});if(!vez++)throw Object.assign(Error('AutoCAD está abierto y no me contesta.'),{codigo:'PLANO_SIGUE'});return {dice:'Apuntado.'}}});
  const [una,otra]=deClase(v,'permiso aclara'), suyos=c=>c.children.filter(k=>k.tag==='button');
  assert.match(una.textContent,/Mira tus planos.*se ha dañado.*Planta\.dwg.*Puede faltar alguno más.*no cambio nada en ninguno/s);
  assert.match(otra.textContent,/Mira este plano.*Planta\.dwg.*no sé si se hizo/s);
  assert.deepEqual([suyos(una).map(b=>b.textContent),suyos(otra).map(b=>b.textContent)],[['Ya los he mirado'],['Ya lo he mirado']]);
  await suyos(una)[0].onclick();
  assert.match(una.textContent,/no me contesta/);
  assert.deepEqual([suyos(una)[0].disabled,deClase(v,'permiso aclara').length],[false,2],'sin saber si AutoCAD acabó, la tarjeta sigue');
  await suyos(una)[0].onclick();
  assert.deepEqual(dichos.map(d=>[d.id,d.como]),[['revisar','revisado'],['revisar','revisado']]);
  assert.equal(deClase(v,'permiso aclara').length,1);
});

test('Un cambio dudoso en Revit se cuenta con su programa y su modelo, y sin decir que se cortó si contestó que sí',async()=>{
  const m=await abre({sesion:()=>({turno:null,permisos:[],abiertas:[{...DUDA,programa:'Monday',lugar:'tarea',el:'la tarea',ese:'esa tarea',este:'esta tarea',suelta:true,copia:'',dijo_si:false,
    riesgo:'Monday todavía podría hacerlo: quedaría dos veces.'}]})});
  assert.match(deClase(m,'permiso aclara')[0].textContent,/no sé si Monday lo terminó\. No lo repito ni toco esa tarea hasta aclararlo\. Monday todavía podría hacerlo: quedaría dos veces\./);
  const v=await abre({sesion:()=>({turno:null,permisos:[],abiertas:[{...DUDA,programa:'Revit',lugar:'modelo',suelta:true,copia:'',dijo_si:true}]})});
  const dice=deClase(v,'permiso aclara')[0].textContent;
  assert.match(dice,/Revit · Planta\.dwg.*Revit dijo que estaba hecho, pero al leer el modelo no lo veo así.*ni toco ese modelo/s);
  assert.doesNotMatch(dice,/AutoCAD|se cortó/i);
});

const CARTA={...DUDA,id:'op_9',programa:'Tu servidor de correo',correo:true,lugar:'correo',que:'Enviar un correo a 2 personas',dibujo:'Mediciones',puntos:['Con 1 adjunto'],suelta:true,copia:'',dijo_si:false};
test('De un correo que no se sabe si salió se pregunta eso, y no se habla de planos ni de cambios',async()=>{
  const dichos=[],v=await abre({sesion:()=>({turno:null,permisos:[],abiertas:[CARTA]}),aclara:c=>{dichos.push(c);return {dice:'La persona dice que se hizo.'}}});
  const caja=deClase(v,'permiso aclara')[0];
  assert.match(caja.textContent,/¿Salió este correo\?.*«Mediciones».*a 2 personas.*Con 1 adjunto.*no sé si salió.*los demás correos siguen igual/s);
  assert.doesNotMatch(caja.textContent,/plano|cambio|toco/i);
  const b=caja.children.filter(k=>k.tag==='button');
  assert.deepEqual(b.map(x=>x.textContent),['Que lo mire LIV','Sí salió','No salió','Luego']);
  await b[1].onclick();
  assert.deepEqual([dichos,deClase(v,'permiso aclara').length],[[{id:'op_9',como:'se_hizo',chat:''}],0]);
  const n=await abre({sesion:()=>({turno:null,permisos:[],abiertas:[{...CARTA,estado:'esperando'}]})});
  assert.match(deClase(n,'permiso aclara')[0].textContent,/no llegó a salir.*LIV se cerró antes de enviarlo/s);
});

test('Si se corta un correo escrito en la ventana, sale su tarjeta y lo escrito se queda',async()=>{
  for(const [codigo,salen] of [['CORREO_DUDA',1],['CORREO_SIN_ACLARAR',1],['CORREO_CORTADO',0]]){
    let hay=[];
    const v=await abre({sesion:()=>({turno:null,permisos:[],abiertas:hay}),correo_envia:()=>{hay=[CARTA];throw Object.assign(Error('No sé si ha salido.'),{codigo})}});
    await assert.rejects(v.manos().envia({para:'luis@acme.test'}),/No sé si ha salido/);
    await espera();
    assert.equal(deClase(v,'permiso aclara').length,salen,codigo);
  }
});

test('De una orden suelta que no llegó a salir no se ofrece volver a verla: no se guardan sus datos',async()=>{
  const v=await abre({sesion:()=>({turno:null,permisos:[],abiertas:[{...DUDA,estado:'esperando',suelta:true,copia:''}]})});
  const caja=deClase(v,'permiso aclara')[0];
  assert.match(caja.textContent,/no se ha tocado nada en el plano.*pídemelo otra vez/s);
  assert.deepEqual(caja.children.filter(k=>k.tag==='button').map(b=>b.textContent),['Entendido']);
});

test('Lo aprobado que no llegó a salir se puede volver a ver, y no se hace solo',async()=>{
  const pedidos=[];
  const v=await abre({turno:()=>[{t:'operacion',operacion:{...DUDA,estado:'esperando',copia:''}},FIN],otra_vez:c=>{pedidos.push(c);return [TARJETA,FIN]}});
  await v.escribe('hola');
  const caja=deClase(v,'permiso aclara')[0];
  assert.match(caja.textContent,/no llegó a hacerse.*no se ha tocado nada/s);
  await caja.children.filter(k=>k.tag==='button')[0].onclick();
  assert.deepEqual(pedidos.map(p=>({...p})),[{id:'op_1'}]);
  assert.deepEqual([deClase(v,'permiso aclara').length,deClase(v,'permiso').length],[0,1]);
});

// ───── Lo que quedo en cola al cerrarse LIV ─────
const EN_COLA=n=>Array.from({length:n},(_,i)=>({...CHAT,id:'t_00000000000'+i,titulo:'Trabajo '+i,como:'parada'}));
test('Al abrir LIV se pregunta por lo que quedó sin empezar, y nada empieza hasta el clic',async()=>{
  const chats=EN_COLA(5), pedidos=[];
  const v=await abre({trabajos:()=>({carpetas:[],chats,proyectos:[]}),trabajo:c=>{pedidos.push(c);for(const x of chats)x.como='marcha';return {carpetas:[],chats,proyectos:[],id:''}},
    sesion:()=>({turno:null,permisos:[],abiertas:[],quedan:chats.map(c=>({hilo:c.id,titulo:c.titulo}))})});
  assert.match(v.ids.aviso.textContent,/quedaron 5 trabajos sin empezar: «Trabajo 0», «Trabajo 1», «Trabajo 2» y 2 más\./);
  assert.deepEqual(pedidos,[]);
  v.ids.aviso.children.find(k=>k.textContent==='Empezarlos').onclick();await new Promise(r=>setTimeout(r,20));
  assert.deepEqual(JSON.parse(JSON.stringify(pedidos)),[{hace:'empieza',id:''}]);
  assert.equal(v.ids.aviso.hidden,true);
});
test('Escribir en un chat que esperaba quita la línea que decía que no había empezado',async()=>{
  const [uno]=EN_COLA(1);
  const v=await abre({trabajos:()=>({carpetas:[],chats:[uno],proyectos:[]}),
    trabajo_abre:c=>({id:c.id,antes:0,maquetas:[],turnos:[{dicho:'trabajo 0',eventos:[{t:'nota',d:'Estaba en cola y no llegó a empezar.'}]}]}),
    turno:()=>[{t:'texto',d:'Hecho.'},FIN]});
  v.caja.escena='charla';
  await vm.runInNewContext('LivTrabajos.abre("'+uno.id+'")',v.caja);
  assert.ok(v.lineas().some(l=>/no llegó a empezar/.test(l[1])));
  await v.escribe('hazlo');
  assert.deepEqual(v.lineas().map(l=>l[1]),['trabajo 0','hazlo','Hecho.']);
});
test('Lo que se cortó a medias se nombra aparte, y si no hay nada más, no se ofrece empezarlo de golpe',async()=>{
  const [uno]=EN_COLA(1).map(c=>({...c,como:'cortada'}));
  const v=await abre({trabajos:()=>({carpetas:[],chats:[uno],proyectos:[]}),trabajo_abre:c=>({id:c.id,antes:0,turnos:[],maquetas:[]}),
    sesion:()=>({turno:null,permisos:[],abiertas:[],quedan:[],cortados:[{hilo:uno.id,titulo:uno.titulo}]})});
  assert.match(v.ids.aviso.textContent,/No llegó a acabar «Trabajo 0»: mira cómo quedó\./);
  assert.deepEqual(v.ids.aviso.children.filter(k=>k.tag==='button').map(k=>k.textContent),['Ver']);
});
test('Un código de LIV se pregunta en palabras: qué cambia, qué no y lo leído en él; el código queda plegado',async()=>{
  const tarjeta=n=>({t:'permiso',n,ve:'Revit',detalle:'var d = context.Doc;',claro:{que:'Dejar solo los ejes',donde:'Revit · ID-014 Torre Norte',puntos:['En 10 vistas.'],
    no_toca:['Las cotas.'],leido:['Cambia las vistas.','No he visto llamadas conocidas para guardar.'],ojo:['Borra elementos del modelo.'],si:'Sí, hazlo',codigo:true}});
  const v=await abre({turno:()=>[tarjeta(7),{t:'retira',n:7},tarjeta(8),FIN]});
  v.ids.dicho.value='deja solo los ejes';await v.ids.barra.onsubmit({preventDefault(){}});
  assert.equal(v.ids.hablado.children.filter(k=>k.className==='permiso').length,1,'la que reemplaza quita a la vieja');
  const caja=v.ids.hablado.children.find(k=>k.className==='permiso'), todo=caja.children[0];
  assert.deepEqual(todo.children.map(k=>k.className),['pm-que','pm-donde','pm-rotulo','pm-puntos','pm-rotulo','pm-puntos','pm-leido']);
  assert.deepEqual([caja.children[1].className,caja.children[1].textContent,caja.children[2].textContent],['pm-ojo','Borra elementos del modelo.','Sí, hazlo'],'el aviso, pegado al botón');
  assert.equal(todo.children.at(-1).textContent,'He mirado el código: cambia las vistas; no he visto llamadas conocidas para guardar. Lo busco por nombres conocidos: es una pista, no una garantía.');
  const mas=caja.children.at(-1);
  assert.deepEqual([mas.open,mas.children[0].textContent],[false,'Ver el código']);
});

test('«Sesión actual» sabe los pasos del chat, lo que lleva el turno y lo que costó lo último',async()=>{
  let sigue;const llega=new Promise(r=>{sigue=r});
  const v=await abre({trabajos:()=>({carpetas:[],chats:[CHAT],proyectos:[]}),trabajo_abre:c=>({id:c.id,antes:0,turnos:[],maquetas:[]}),
    turno:async()=>{await llega;return [{t:'accion',ve:'AutoCAD · leer las capas',ok:true},{t:'sigue',usd:.03,paso:1},{t:'texto',d:'Hecho.'},{t:'fin',usd:.05,tarea:.06,mes:1,con:'Opus'}]}});
  v.caja.escena='charla';
  await vm.runInContext('LivTrabajos.abre("'+CHAT.id+'")',v.caja);
  const va=v.escribe('mira las capas');await new Promise(r=>setTimeout(r,10));
  const antes=v.caja.repintes;
  assert.deepEqual([v.caja.ahora.chat(),v.caja.ahora.turno(CHAT.id).paso,v.caja.ahora.turno(CHAT.id).usd],[CHAT.id,'',0]);
  sigue();await va;
  assert.ok(v.caja.repintes>antes+2,'se repinta con cada paso y al acabar');
  assert.equal(v.caja.ahora.turno(CHAT.id),null);
  assert.deepEqual(JSON.parse(JSON.stringify(v.caja.ahora.piezas(CHAT.id).filter(k=>k.paso).map(k=>k.paso))),[{ve:'AutoCAD · leer las capas',ok:true}]);
  assert.deepEqual({...v.caja.ahora.ultimo(CHAT.id)},{usd:.06,con:'Opus'});
});

test('Al acabar un cambio en un plano, su antes y su después van debajo, en su chat; y en la tarjeta, antes de aprobar',async()=>{
  const v=await abre({trabajos:()=>({carpetas:[],chats:[CHAT],proyectos:[]}),plano_visto:c=>({visto:c.cual}),
    trabajo_abre:c=>({id:c.id,antes:0,maquetas:[],turnos:[{dicho:'limpia',eventos:[{t:'accion',ve:'AutoCAD · limpiar',ok:true,plano:'pv_viejod'},{t:'fin'}]}]}),
    turno:()=>[{t:'permiso',n:1,ve:'AutoCAD · limpiar',claro:{que:'limpiar el plano',puntos:['Borra 3'],dibujo:'pv_nuevo'}},{t:'accion',ve:'AutoCAD · otra',ok:false,dice:'falló',plano:'pv_nuevod'},{t:'fin'}]});
  v.caja.escena='charla';
  await vm.runInContext('LivTrabajos.abre("'+CHAT.id+'")',v.caja);
  assert.deepEqual([...v.caja.planosVistos],['pv_viejod'],'también al volver a abrir el chat');
  await v.escribe('limpia el plano');
  assert.deepEqual([...v.caja.planosVistos],['pv_viejod','pv_nuevo','pv_nuevod']);
  const figuras=v.ids.hablado.children.filter(k=>k.className==='cv');
  assert.deepEqual(figuras.map(k=>k.hilo),[CHAT.id,CHAT.id]);
  assert.deepEqual({...await v.caja.compara.pide('pv_nuevod')},{visto:'pv_nuevod'});
});

// ───── El PIN de este PC ─────────────────────
const CERRADA=()=>Object.assign(Error('LIV está bloqueada. Pon tu PIN. [PESTILLO]'),{codigo:'PESTILLO'});
test('Al abrir con PIN lo pide antes de nada, sigue dando señales, y al ponerlo arranca entera',async()=>{
  let cerrada=true;
  const v=await abre({estado:()=>{if(cerrada)throw CERRADA();return ESTADO},pulso:()=>cerrada?{echado:true,avisan:2}:{llamada:false,avisos:[]}});
  assert.equal(v.caja.LivPestillo.echado(),true);
  assert.ok(v.llamo('pulso').length>=1,'sin latidos LIV se cerraría');
  assert.deepEqual([...v.caja.avisan],[2]);
  assert.equal(v.llamo('trabajos').length,0,'pidió cosas con el PIN sin poner');
  cerrada=false;
  v.caja.LivPestillo.suelta({});
  await new Promise(r=>setTimeout(r,60));
  assert.ok(v.llamo('trabajos').length>=1,'no arrancó al entrar');
  assert.equal(v.caja.LivPestillo.echado(),false);
});
test('Si se bloquea con la ventana abierta, se calla y no pinta lo que traiga ese latido',async()=>{
  let cerrada=false;
  const v=await abre({pulso:()=>cerrada?{echado:true,avisan:0}:{llamada:false,avisos:[]}});
  const [late]=v.relojes.find(([,ms])=>ms===1500);
  cerrada=true;await late();
  assert.equal(v.caja.LivPestillo.echado(),true);
  cerrada=false;await late();
  assert.equal(v.caja.LivPestillo.echado(),false,'si se puso en otra ventana, esta también se abre');
});

test('En el servidor la ventana dice si alguien la usa o hay un texto a medias: quieta y vacía no lo impide',async()=>{
  const v=await abre({},{estado:{nube:true},prepara:c=>{c.document.body.dataset={};c.LivAvisa={conecta(){},tocados:()=>true}}}), [late]=v.relojes.find(([,ms])=>ms===1500);
  const ultimo=()=>v.llamo('pulso').map(c=>c[1]).at(-1).uso;
  await late();assert.equal(ultimo(),undefined,'abierta y quieta');
  v.areas.push({offsetParent:{},value:'Estimados: adjunto'});
  await late();assert.equal(ultimo(),true,'un correo a medio escribir');
  v.areas[0].offsetParent=null;
  await late();assert.equal(ultimo(),undefined,'escondido no cuenta');
  v.tecla('a');
  await late();assert.equal(ultimo(),true,'acaba de tocar algo');
});

// ───── Hablar con ella desde la tablet ─────────────────────
const enTablet=async(rutas={},a=oido(),estado={})=>{
  const pagina={visibilityState:'visible',oye:[]}, luz={pedidas:0,sueltas:0}, avisos={conecta(){},tocados:()=>true};
  const r=await fluida(rutas,a,{nube:true,...estado},c=>{
    c.document.body.dataset={};c.LivAvisa=avisos;c.LIV_FUERA=30;
    c.matchMedia=q=>({matches:/coarse/.test(q),addEventListener(){}});
    const de=c.document.addEventListener;
    c.document.addEventListener=(t,f,...o)=>{if(t==='visibilitychange')pagina.oye.push(f);return de&&de.call(c.document,t,f,...o)};
    Object.defineProperty(c.document,'visibilityState',{get:()=>pagina.visibilityState,configurable:true});
    c.navigator.wakeLock={request:async()=>{luz.pedidas++;return {release:async()=>{luz.sueltas++}}}};
  });
  const cambia=v=>{pagina.visibilityState=v;for(const f of pagina.oye)f()};
  return {...r,luz,cambia};
};

test('En la tablet la pantalla no se apaga mientras se habla, y al colgar vuelve a poder',async()=>{
  const {v,luz}=await enTablet();
  assert.equal(luz.pedidas,0,'sin hablar no se toca');
  v.ids.mic.onclick();await espera();
  assert.deepEqual([luz.pedidas-luz.sueltas>0,v.ver().viva],[true,true]);
  v.ids.mic.onclick();await espera();
  assert.deepEqual([luz.pedidas-luz.sueltas,v.ver().viva],[0,false]);
});

test('En la tablet, irse de LIV cierra el micrófono; contestar un aviso y volver, no',async()=>{
  const {v,a,cambia}=await enTablet();
  v.ids.mic.onclick();await espera();
  cambia('hidden');await espera(10);cambia('visible');await espera(40);
  assert.deepEqual([a.cerrada,v.ver().viva],[0,true]);
  cambia('hidden');await espera(50);
  assert.deepEqual([a.cerrada,v.ver().viva],[1,false]);
  assert.match(v.ids.aviso.textContent,/Cerré el micrófono porque saliste de LIV/);
  cambia('visible');
  v.ids.mic.onclick();await espera(50);
  assert.equal(v.ver().viva,true,'y se vuelve a abrir con un toque');
});

test('En el PC, tener LIV detrás de otra ventana no cierra el micrófono',async()=>{
  const {v,a}=await charlando({},oido(),{},c=>{c.LIV_FUERA=10;Object.defineProperty(c.document,'visibilityState',{value:'hidden',configurable:true});
    c.navigator.wakeLock={request:async()=>{throw Error('en el PC no se pide')}}});
  await espera(40);
  assert.deepEqual([a.cerrada,v.ver().viva],[0,true]);
});

test('En la tablet, cómo callarla y cómo dar permiso se dicen para una tablet',async()=>{
  const {v,a}=await enTablet({turno:CLAUDE('Tienes tres citas.')});
  v.caja.autoFin=false;
  v.ids.mic.onclick();await espera();
  a.dice('qué tengo hoy');await espera(40);
  assert.equal(v.ids.estado.textContent,'respondiendo · toca su cara y se calla');
  v.ids.nucleo.onclick();
  assert.equal(v.llamo('calla').length,1);
  const sin=await enTablet({},oido(()=>Object.assign(Error('Permission denied'),{name:'NotAllowedError'})));
  sin.v.ids.mic.onclick();await espera(20);
  assert.match(sin.v.ids.aviso.textContent,/Configuración de sitios, Micrófono/);
  assert.doesNotMatch(sin.v.ids.aviso.textContent,/Windows|candado/);
  assert.equal(sin.luz.pedidas,0);
});

test('En la tablet, si el navegador frena el reloj o para la página, el micrófono se cierra igual',async()=>{
  const uno=await enTablet();
  let hora=1e12;uno.v.caja.Date=class extends Date{static now(){return hora}};
  uno.v.caja.LIV_FUERA=1e9;
  uno.v.ids.mic.onclick();await espera();
  const {setTimeout:de}=uno.v.caja;uno.v.caja.setTimeout=(f,ms)=>ms>=30&&ms<1000?0:de(f,ms);      // dormida: no corre
  uno.cambia('hidden');hora+=60000;await espera(5);uno.cambia('visible');await espera(5);
  assert.deepEqual([uno.a.cerrada,uno.v.ver().viva],[1,false]);
});

test('En la tablet aparece «Actualizar», y al ponerla la página espera al servidor en vez de cerrarse',async()=>{
  const v=await abre({pulso:()=>({version_nueva:'1.5.2'})},{estado:{nube:true},prepara:c=>{c.document.body.dataset={};c.LivAvisa={conecta(){},tocados:()=>true}}}), [late]=v.relojes.find(([,ms])=>ms===1500);
  await late();assert.equal(v.ids.hayVersion.hidden,false);
  vm.runInContext('seReinicia()',v.caja);
  const van=v.llamo('pulso').length;await late();
  assert.equal(v.llamo('pulso').length,van+1,'sigue preguntando: cuando vuelva, la lleva a poner el PIN');
});

test('Lo que es solo de la tablet y el celular se cuenta ahí, y no en un ordenador',async()=>{
  for(const [dedos,sale] of [[5,'Me he actualizado a la 1.7.0. Suena la app. Trae algo.'],[0,'Me he actualizado a la 1.7.0. Trae algo.']]){
    const t=await enNube({estado:{movil:'Suena la app.'},dedos});
    assert.ok(t.dice().startsWith(sale),t.dice());
  }
});
// Los avisos de la tablet: tocar uno abre lo suyo, y una versión nueva se dice una vez en cada aparato.
const enNube=async({rutas={},queda={},tocado='',estado={},dedos=5}={})=>{
  let abreUno;const fichas=[];
  const v=await abre(rutas,{estado:{nube:true,version:'1.7.0',trae:'Trae algo.',...estado},prepara:c=>{c.document.body.dataset={};c.navigator.maxTouchPoints=dedos;
    c.LivAvisa={conecta:m=>{c.ofrece=m},tocados:f=>{abreUno=f;if(tocado)f(tocado);return !!tocado}};
    c.LivTareas={edita:x=>fichas.push(x.n)};
    c.localStorage={getItem:k=>k in queda?queda[k]:null,setItem:(k,x)=>{queda[k]=x},removeItem(){}}}});
  return {v,queda,fichas,toca:id=>abreUno(id),dice:()=>v.ids.aviso.hidden?'':v.ids.aviso.textContent};
};
test('En la tablet dice una vez que se ha actualizado, y qué trae; recién dada de alta o al volver atrás, no',async()=>{
  for(const [queda,sale] of [[{},true],[{'liv-version':'1.6.0'},true],[{'liv-version':'1.10.0'},false],[{'liv-version':''},false],[{'liv-version':'1.7.0'},false]]){
    const t=await enNube({queda});
    assert.equal(/Me he actualizado a la 1\.7\.0\. Trae algo\./.test(t.dice()),sale,JSON.stringify(queda));
    assert.equal(t.queda['liv-version'],'1.7.0');
    const otra=await enNube({queda:t.queda});
    assert.equal(otra.dice(),'','ya lo dijo');
  }
  const pc=await abre({},{estado:{version:'1.7.0'}});
  assert.doesNotMatch(String(pc.ids.aviso.textContent),/actualizado/,'en el PC lo dice LIV');
  const t=await enNube();
  t.v.caja.ofrece.aviso('¿Te aviso?',[{texto:'Sí',hace(){}}]);
  assert.match(t.dice(),/actualizado/,'lo que se ofrece no lo tapa');
});
test('Tocar un aviso sin red no lo da por visto; y cuando LIV contesta que no, sí',async()=>{
  let mal=Error('No llego a LIV.');
  const t=await enNube({rutas:{nube:()=>{if(mal)throw mal;return {avisos:{abre:{que:'balance',titulo:'Cómo ha ido',texto:'x'}}}}}});
  assert.equal(await t.toca('bal'),null);assert.match(t.dice(),/Lo abro en cuanto pueda/);
  mal=Object.assign(Error('Eso no.'),{codigo:'RARO'});assert.equal(await t.toca('bal'),true);
  mal=null;assert.equal(await t.toca('bal'),true);assert.doesNotMatch(t.dice(),/Lo abro en cuanto/);
});
test('Tocar un aviso abre su panel, y lo que solo se puede leer se lee',async()=>{
  const CHAT='t_'+'a'.repeat(12);
  const abren={cita:{que:'cita',n:4,dia:'2027-03-12',di:''},bal:{que:'balance',titulo:'Cómo ha ido',texto:'x'},dia:{que:'dia',dia:'2027-03-10',titulo:'Agenda',texto:'En 10 minutos: Visita.'},pc:{que:'ella',titulo:'LIV ha terminado',texto:'«Limpia el plano»: Está en tu PC.'},
    pide:{que:'pc_pedido',titulo:'Tu PC',texto:'Hecho.'},chat:{que:'chat',chat:CHAT},tarea:{que:'tarea',tarea:{n:3,para:'2027-03-11'},di:'Recordatorio: Llamar a Marta.'},mail:{que:'correo',correo:{abre:9,carpeta:'x'},titulo:'Correo nuevo',texto:'y'},reu:{que:'reuniones',titulo:'Obra',texto:'Ya está el acta.'},viejo:null};
  const rutas={nube:c=>({avisos:{abre:abren[c.avisos.abre]}}),trabajo_abre:c=>({id:c.id,antes:0,turnos:[],maquetas:[]})};
  const t=await enNube({rutas,tocado:'pc'});
  await new Promise(r=>setTimeout(r,10));
  assert.match(t.dice(),/LIV ha terminado · «Limpia el plano»/);
  assert.equal(t.queda['liv-version'],undefined,'lo de la versión, la próxima vez');
  assert.equal(await t.toca('dia'),true);
  assert.deepEqual(t.v.escena('paso').at(-1),{ok:true,pedido:true,tema:'agenda',dia:'2027-03-10'});
  await t.toca('mail');assert.deepEqual([t.v.escena('paso').at(-1),t.dice()],[{ok:true,pedido:true,tema:'correo',correo:{abre:9,carpeta:'x'}},'']);
  await t.toca('pide');assert.equal(t.v.escena('pon').at(-1),'charla');
  await t.toca('reu');assert.equal(t.v.escena('pon').at(-1),'reuniones');
  await t.toca('tarea');assert.deepEqual([t.v.caja.citas.at(-1),t.v.escena('paso').at(-1).dia],[['abre',{clase:'tarea',n:3,dia:'2027-03-11'}],'2027-03-11']);
  await t.toca('cita');assert.deepEqual([t.v.caja.citas.at(-1),t.v.escena('paso').at(-1).dia],[['abre',{clase:'cita',n:4,dia:'2027-03-12'}],'2027-03-12']);
  await t.toca('bal');assert.deepEqual(t.v.caja.citas.at(-1),['balance','dia']);
  await new Promise(r=>setTimeout(r,20));
  assert.deepEqual(t.v.dichoSistema,['Recordatorio: Llamar a Marta.'],'se lo dice, aunque solo hable al consultarle');
  assert.equal(t.dice(),'','lo de antes se quita');
  await t.toca('tarea');await new Promise(r=>setTimeout(r,20));
  assert.equal(t.v.dichoSistema.length,1,'una vez');
  await t.toca('chat');assert.deepEqual([t.v.llamo('trabajo_abre').at(-1)[1].id,t.v.escena('pon').at(-1)],[CHAT,'charla']);
  const van=t.v.escenas.length;
  assert.equal(await t.toca('viejo'),true);assert.equal(t.v.escenas.length,van);
  const fuera=await enNube({rutas:{nube:()=>{throw Object.assign(Error('PIN'),{codigo:'SESION_FUERA'})}}});
  assert.equal(await fuera.toca('dia'),false,'sin sesión se intenta otra vez tras el PIN');
});

/* ---------- un correo que llega ---------- */
const LLEGA=(mas={})=>({id:'correo_a_9',clase:'correo',titulo:'Correo para Hidrotec',texto:'Marta Gil: Nave',correo:{abre:9,carpeta:'ana@hidrotec.test: Bandeja de entrada'},...mas});
async function conCorreo(van,mas={}){
  const dichos=[],notas=[];
  const v=await abre({pulso:()=>({llamada:false,avisos:[],encargos:[],novedades:van.shift()||[]}),oido:()=>({vale:true}),di:c=>{dichos.push(c.texto);return wav()}},mas);
  v.caja.LivParte.fuera=(t,m)=>{notas.push([t,m])};
  return {v,dichos,notas,late:v.relojes.find(([,ms])=>ms===1500)[0]};
}
test('Un correo que llega se dice en la ventana y en Windows, sin voz ni conversación, y un clic lo abre',async()=>{
  const {v,dichos,notas,late}=await conCorreo([[LLEGA()]]);
  await late();await espera(20);
  assert.match(v.ids.aviso.textContent,/^Correo para Hidrotec · Marta Gil: Nave/);
  assert.ok(v.ids.aviso.classList.contains('calmado'));
  assert.deepEqual([dichos,v.lineas()],[[],[]]);
  assert.deepEqual([notas.length,notas[0][0],notas[0][1].titulo,notas[0][1].tag],[1,'Marta Gil: Nave','Correo para Hidrotec','liv-correo']);
  assert.equal(v.escena('llega_correo').length,1);
  assert.deepEqual(v.llamo('oido').map(c=>c[1].ids),[['correo_a_9']]);
  const abierto={ok:true,pedido:true,tema:'correo',correo:LLEGA().correo};
  v.ids.aviso.children.find(b=>b.textContent==='Ver').onclick();
  assert.deepEqual([v.escena('paso').at(-1),v.ids.aviso.hidden],[abierto,true]);
  const van=v.escena('paso').length;notas[0][1].abre();
  assert.deepEqual([v.escena('paso').length,v.escena('paso').at(-1)],[van+1,abierto],'y al pulsar la notificación');
});
test('Un correo no tapa un aviso que espera respuesta, y en el servidor la notificación la manda él',async()=>{
  const {v,notas,late}=await conCorreo([[LLEGA()]]);
  v.ids.aviso.hidden=false;v.ids.aviso.textContent='No he podido enviar el correo.';v.ids.aviso.classList.toggle('calmado',false);
  await late();await espera(20);
  assert.equal(v.ids.aviso.textContent,'No he podido enviar el correo.');
  assert.equal(notas.length,1,'pero en Windows sale');
  const van=[[LLEGA()]],t=await enNube({rutas:{pulso:()=>({llamada:false,avisos:[],encargos:[],novedades:van.shift()||[]}),oido:()=>({})}});
  await t.v.relojes.find(([,ms])=>ms===1500)[0]();await espera(20);
  assert.match(t.dice(),/Correo para Hidrotec/);
  assert.equal(t.v.caja.enWindows,undefined);
});
test('En Ajustes se elige si avisa de los correos, y si no se guarda vuelve a como estaba',async()=>{
  const pide=[];let mal=false;
  const v=await abre({correo_avisa:c=>{pide.push(c);if(mal)throw Error('No se puede.');const e=DOS_CUENTAS();e.correo.avisa=c.avisa;return e},correo_firma_ve:()=>new Blob(['x']),correo_bandeja:()=>LLEVA()},
    {estado:DOS_CUENTAS(),prepara:c=>{c.URL={createObjectURL:()=>'blob:1',revokeObjectURL(){}}}});
  v.ids.correo.onclick();await espera();
  const fila=v.ids.ajusteCuerpo.children.at(-1).children.find(k=>k.className==='bz-avisa'),si=fila.children[0];
  assert.deepEqual([fila.textContent.trim(),si.checked],['Avisarme en este PC cuando llegue un correo',true]);
  si.checked=false;await si.onchange();
  assert.deepEqual([pide,si.checked,si.disabled],[[{avisa:false}],false,false]);
  mal=true;si.checked=true;await si.onchange();
  assert.equal(si.checked,false);
});
