'use strict';
// node --test tests/video.test.js
// LIV en vídeo (ui/video.js), con vídeos y reloj fingidos. Lo que se vigila es lo que se ve mal sin dar ningún
// error: que hable con la boca cerrada, que siga moviéndola cuando ya ha callado, o que tape el retrato sin clip.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const UI=path.join(__dirname,'../ui');
const GUION=new vm.Script(fs.readFileSync(path.join(UI,'video.js'),'utf8'),{filename:'video.js'});
const posa=async()=>{for(let i=0;i<120;i++)await null};

// `falta`: clips que no llegan. `calma`: quien la usa pide menos movimiento. `rechaza`: LivCara no la acepta.
// `recuerdo`: lo que eligió ver la última vez. `cabe`: si la ventana da para verla de medio cuerpo o entera.
async function monta({falta=[],calma=false,rechaza=false,recuerdo=null,cabe=true,alto=300}={}){
  const ve={pedidos:[],motor:null,videos:[],clics:0}, oyentes={}, espera=[];
  let ahora=0, late=null;
  const video=()=>{
    const de={}, v={style:{},paused:true,ended:false,currentTime:0,offsetWidth:1,setAttribute(){},load(){de.canplaythrough&&de.canplaythrough()},
      addEventListener:(t,fn)=>{de[t]=fn},play(){v.paused=false;v.ended=false;return Promise.resolve()},pause(){v.paused=true},
      acaba(){v.ended=true;v.paused=true;de.ended()}};
    Object.defineProperty(v,'src',{set(u){v.ruta=u}});
    return v;
  };
  const caja={clientHeight:alto,addEventListener:(t,fn)=>{oyentes['caja '+t]=fn},appendChild:v=>ve.videos.push(v)};
  const botones=['rostro','medio','entero'].map(n=>({dataset:{encuadre:n},setAttribute(k,v){this[k]=v},closest(){return this}}));
  botones.push({dataset:{color:'azul'},setAttribute(k,v){this[k]=v},closest(){return this}});
  const tablas={'azul-r':{},'azul-g':{},'azul-b':{}};for(const t of Object.values(tablas))t.setAttribute=(k,v)=>{t[k]=v};
  const selector={querySelectorAll:()=>botones,addEventListener:(t,fn)=>{oyentes['selector '+t]=fn}};
  ve.guardado=recuerdo;ve.color=null;ve.tablas=tablas;ve.cabe=cabe;ve.botones=botones;
  const toma=()=>ve.cabe&&document.body.dataset.encuadre!=='rostro'&&document.body.dataset.encuadre||'';   // lo que diría cara.css
  const document={hidden:false,body:{dataset:{}},createElement:video,addEventListener:(t,fn)=>{oyentes[t]=fn},
    querySelector:()=>({}),
    getElementById:id=>id==='clips'?caja:id==='encuadres'?selector:id==='nucleo'?{click(){ve.clics++}}:tablas[id]||null};
  const mundo={console,Math:Object.assign(Object.create(Math),{random:()=>0}),document,performance:{now:()=>ahora},
    matchMedia:()=>({matches:calma}),getComputedStyle:()=>({getPropertyValue:()=>toma()}),
    localStorage:{getItem:k=>k==='liv-color'?ve.color:ve.guardado,setItem:(k,v)=>{if(k==='liv-color')ve.color=v;else ve.guardado=v}},URL:{createObjectURL:b=>b.ruta},
    setInterval:fn=>{late=fn},setTimeout:(fn,ms)=>espera.push({cuando:ahora+ms,fn}),
    LivCara:{tabla:()=>Uint8Array.from({length:768},(_,i)=>i%3===2?255:0),cuerpo(m){if(rechaza)return false;ve.motor=m;m.estado('espera');m.voz(0);return true}},
    fetch:async ruta=>{ve.pedidos.push(ruta);return {ok:!falta.includes(ruta),blob:async()=>({ruta})}}};
  vm.createContext(mundo);GUION.runInContext(mundo);
  const L=vm.runInContext('LivVideo',mundo);
  await posa();
  // Deja pasar el tiempo como en la ventana: de 40 en 40 ms, con la voz que haya a cada instante.
  const pasa=(ms,voz)=>{for(const fin=ahora+ms;ahora<fin;){ahora+=40;if(voz!==undefined)ve.motor.voz(typeof voz==='function'?voz(ahora):voz);
    for(const e of espera.splice(0)){if(e.cuando<=ahora)e.fn();else espera.push(e)} if(late)late()}};
  const visibles=()=>ve.videos.filter(v=>v.style.opacity==='1').map(v=>v.ruta);
  const andan=()=>ve.videos.filter(v=>!v.paused).map(v=>v.ruta);
  return {ve,L,m:ve.motor,pasa,visibles,andan,document,oyentes};
}

test('Con sus clips ocupa el sitio del retrato y se pone a esperar',async()=>{
  const {L,ve,visibles,document}=await monta();
  assert.equal(L.lista(),true);assert.equal(document.body.dataset.video,'');
  assert.deepEqual([L.que(),visibles()],['espera',['/clip-espera.webm']]);
  assert.deepEqual([...new Set(ve.pedidos)].sort(),[...new Set([...Object.values(L.CLIPS).flatMap(c=>Object.values(c).flat()),...Object.values(L.GESTOS)])].sort());
  assert.equal(ve.videos.length,new Set(ve.pedidos).size,'cada clip se monta una vez, aunque valga para dos cosas');
});

test('Habla mientras suena su voz, y para en cuanto calla aunque el turno siga abierto',async()=>{
  const {L,m,pasa,andan}=await monta();
  m.voz(.14);m.estado('piensa');pasa(400);
  assert.equal(L.que(),'piensa');
  m.estado('habla');pasa(400);
  assert.equal(L.que(),'piensa','el turno es suyo, pero aún no suena: la boca no se mueve, y no pasa por la espera');
  pasa(320,.4);
  assert.equal(L.que(),'habla');
  // Los huecos entre palabras no la paran.
  pasa(3000,t=>t%700<200?0:.4);
  assert.equal(L.que(),'habla');
  // Calla: antes de medio segundo ya no habla, y del clip de hablar no queda nada andando.
  pasa(480,0);
  assert.equal(L.que(),'espera');
  pasa(300,0);
  assert.ok(!andan().some(r=>/habla/.test(r)),andan().join());
  // Y con la frase siguiente, otra vez.
  pasa(300,.4);assert.equal(L.que(),'habla');
  // Si la callan a media palabra, para en el acto.
  pasa(400,.4);m.estado('espera');m.voz(0);pasa(80);
  assert.equal(L.que(),'espera');
});

test('Hablando más de lo que dura el clip, sigue hablando',async()=>{
  const {L,m,pasa,ve}=await monta();
  m.estado('habla');pasa(400,.4);
  for(let i=0;i<4;i++){
    const v=ve.videos.find(x=>!x.paused&&x.style.opacity==='1'&&/habla/.test(x.ruta));
    v.currentTime=5;v.acaba();pasa(400,.4);
    assert.equal(L.que(),'habla');
    assert.ok(ve.videos.some(x=>!x.paused&&x.style.opacity==='1'&&/habla/.test(x.ruta)));
  }
});

test('Al oír y al pensar, su clip; y el que se va queda parado y al principio',async()=>{
  const {L,m,pasa,visibles,andan,ve}=await monta();
  pasa(400);ve.videos[0].currentTime=2;
  m.estado('oye');pasa(400,.5);
  assert.deepEqual([L.que(),visibles(),andan()],['oye',['/clip-oye.webm'],['/clip-oye.webm']],'tu voz no la hace hablar');
  assert.equal(ve.videos[0].currentTime,0);
  m.estado('piensa');pasa(400);
  assert.deepEqual([L.que(),visibles()],['piensa',['/clip-piensa.webm']]);
});

test('En espera se turnan los clips, y uno no se repite seguido',async()=>{
  const {pasa,ve,L}=await monta();
  let antes='';
  for(let i=0;i<6;i++){
    const v=ve.videos.find(x=>!x.paused);
    assert.ok(L.CLIPS.rostro.espera.includes(v.ruta));assert.notEqual(v.ruta,antes);
    antes=v.ruta;v.acaba();pasa(400);
  }
});

test('Un gesto pedido se hace una vez y vuelve a lo que estaba',async()=>{
  const {L,m,pasa,ve}=await monta();
  pasa(400);
  assert.equal(m.puede('voltereta'),false);assert.equal(m.gesto('voltereta'),false);
  for(const g of Object.keys(L.GESTOS)){
    assert.equal(m.puede(g),true);assert.equal(m.gesto(g),true);pasa(400);
    assert.equal(L.que(),g);
    m.estado('habla');pasa(400,.4);
    assert.equal(L.que(),g,'acaba el gesto aunque empiece a hablar');
    ve.videos.find(x=>x.ruta===L.GESTOS[g]).acaba();pasa(200,.4);
    assert.equal(L.que(),'habla');
    m.estado('espera');m.voz(0);pasa(600);
  }
});

test('Lo que no llega no se echa en falta: sin un clip espera, y sin el de espera sigue el retrato',async()=>{
  let v=await monta({falta:['/clip-piensa.webm','/clip-asiente.webm']});
  v.m.estado('piensa');v.pasa(400);
  assert.deepEqual([v.L.lista(),v.L.que(),v.m.gesto('asiente')],[true,'espera',false]);
  v=await monta({falta:['/clip-espera.webm']});
  assert.deepEqual([v.L.lista(),v.document.body.dataset.video,v.ve.pedidos.length],[false,undefined,1]);
  v=await monta({rechaza:true});
  assert.deepEqual([v.L.lista(),v.document.body.dataset.video],[false,undefined]);
});

test('Con menos movimiento, en espera está quieta y no hace gestos, pero habla',async()=>{
  const {L,m,pasa,andan}=await monta({calma:true});
  pasa(400);
  assert.deepEqual([L.que(),andan(),m.gesto('sonrie')],['espera',[],false]);
  m.estado('habla');pasa(400,.4);
  assert.deepEqual([L.que(),andan()],['habla',['/clip-habla.webm']]);
});

test('Con la ventana escondida no gasta, al volver sigue, y un clic en ella la calla',async()=>{
  const {pasa,andan,document,oyentes,ve}=await monta();
  pasa(400);
  document.hidden=true;oyentes.visibilitychange();assert.deepEqual(andan(),[]);
  document.hidden=false;oyentes.visibilitychange();assert.equal(andan().length,1);
  oyentes['caja click']();assert.equal(ve.clics,1);
});

test('En azul o con sus colores: con el botón o pidiéndoselo, sin cambiar de clip, y se recuerda',async()=>{
  const {m,ve,visibles,document,oyentes}=await monta(), boton=ve.botones[3], antes=visibles();
  const como=()=>[document.body.dataset.color,ve.color,boton['aria-pressed']];
  assert.deepEqual(como(),['natural','natural','false']);
  oyentes['selector click']({target:boton});assert.deepEqual(como(),['azul','azul','true']);
  assert.equal(document.body.dataset.encuadre,'rostro');assert.deepEqual(visibles(),antes);
  oyentes['selector click']({target:boton});assert.deepEqual(como(),['natural','natural','false']);
  assert.equal(m.color('azul'),'azul');assert.equal(m.color('verde'),'azul');assert.equal(m.color(),'azul');
  const [r,b]=['azul-r','azul-b'].map(c=>ve.tablas[c].tableValues.split(' '));
  assert.deepEqual([r.length,r[0],b[0],b[51]],[52,'0.000','1.000','1.000'],'los tonos del retrato, de la sombra a la luz');
});

test('De cuerpo entero espera y habla con los suyos, y lo elegido se recuerda',async()=>{
  const {L,m,pasa,visibles,ve,document,oyentes}=await monta();
  assert.equal(document.body.dataset.encuadre,'rostro','con clips de cuerpo, salen los botones');
  oyentes['selector click']({target:ve.botones[2]});pasa(700);
  assert.deepEqual([document.body.dataset.encuadre,ve.guardado,ve.botones.slice(0,3).map(b=>b['aria-pressed']).join()],['entero','entero','false,false,true']);
  assert.deepEqual([L.plano(),L.que(),visibles()],['cuerpo','espera',['/clip-cuerpo-espera.webm']]);
  // Para escuchar y pensar no hay clip de cuerpo entero: espera, sin empezar otra vez.
  const v=ve.videos.find(x=>!x.paused);v.currentTime=2;
  m.estado('oye');pasa(400);m.estado('piensa');pasa(400);
  assert.deepEqual([visibles(),v.currentTime],[['/clip-cuerpo-espera.webm'],2]);
  m.estado('habla');pasa(400,.4);assert.deepEqual(visibles(),['/clip-cuerpo-habla.webm']);
  pasa(800,0);assert.deepEqual(visibles(),['/clip-cuerpo-espera.webm']);
  // De medio cuerpo son los mismos clips, más cerca: no se corta nada.
  assert.equal(m.encuadre('medio'),'medio');pasa(400);assert.deepEqual(visibles(),['/clip-cuerpo-espera.webm']);
  assert.equal(m.encuadre('rostro'),'rostro');pasa(400);assert.equal(L.plano(),'rostro');
  assert.equal(m.encuadre('pies'),'rostro');
});

test('Al abrir vuelve a verse como se eligió; si en la ventana no cabe, el rostro',async()=>{
  const {L,pasa,ve,visibles}=await monta({recuerdo:'entero'});
  pasa(700);
  assert.deepEqual([L.plano(),visibles()],['cuerpo',['/clip-cuerpo-espera.webm']]);
  assert.equal(ve.pedidos[1],'/clip-cuerpo-espera.webm','los suyos se traen primero');
  ve.cabe=false;pasa(600);
  assert.deepEqual([L.plano(),/cuerpo/.test(visibles().join())],['rostro',false]);
  ve.cabe=true;pasa(600);assert.equal(L.plano(),'cuerpo');
});

test('Un gesto de cuerpo se hace también viéndole el rostro, y a medias no lo corta cambiar de vista',async()=>{
  const {L,m,pasa,visibles,ve}=await monta();
  pasa(400);assert.equal(m.cabe('gira'),true);m.gesto('gira');pasa(400);
  assert.deepEqual(visibles(),['/clip-cuerpo-gira.webm']);
  m.encuadre('entero');pasa(600);assert.deepEqual(visibles(),['/clip-cuerpo-gira.webm']);
  ve.videos.find(x=>x.ruta===L.GESTOS.gira).acaba();pasa(400);
  assert.deepEqual(visibles(),['/clip-cuerpo-espera.webm']);
  assert.deepEqual((await monta({alto:80})).m.cabe('gira'),false,'junto a un panel, en pequeño, no se vería');
});

test('Sin los clips de cuerpo entero no se ofrece, y el rostro sigue igual',async()=>{
  const {L,m,document,pasa,visibles}=await monta({falta:['/clip-cuerpo-espera.webm'],recuerdo:'entero'});
  pasa(400);
  assert.deepEqual([document.body.dataset.encuadre,m.encuadre('entero'),L.plano()],[undefined,false,'rostro']);
  assert.ok(!/cuerpo/.test(visibles().join()));
});
