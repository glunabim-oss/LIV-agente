'use strict';
// node --test tests/cuerpo.test.js
// LIV de cuerpo entero, montada de verdad (ui/cuerpo.js con ui/three.js, ui/gestos.js y el modelo que hay en
// ui/), salvo la tarjeta gráfica: quien pinta es fingido, y apunta qué se le pide. Lo que se vigila es lo que
// no da ningún error y se ve mal: un material sin su imagen, el pelo con el dibujo que no toca, un modelo a
// medio cargar que tapa el retrato, o que al devolver la gráfica el contexto vuelva sin sus imágenes.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const {arco}=require('./esqueleto.js');

const UI=path.join(__dirname,'../ui');
const lee=n=>fs.readFileSync(path.join(UI,n));
const GUIONES=['three.js','gestos.js','cuerpo.js'].map(n=>new vm.Script(lee(n).toString('utf8'),{filename:n}));
const CARA=new vm.Script(lee('cara.js').toString('utf8'),{filename:'cara.js'});
const ASPECTO=JSON.parse(lee('liv-aspecto.json').toString('utf8'));
const VISTAS=['/liv-pelo-frente.jpg','/liv-pelo-lado.jpg','/liv-pelo-espalda.jpg'];
const espera=ms=>new Promise(si=>setTimeout(si,ms));

// La ventana con ella dentro. `aspecto`: lo que dice liv-aspecto.json. `falta`: rutas que no llegan.
// `sin_webgl2`: el equipo no puede. `oculta`: la ventana está escondida mientras se monta. `toma`: el encuadre que dice la
// hoja de estilos. `sitio`: dónde cae el lienzo en una ventana de 1280 de ancho. `lente`: quien lo recorta, {w, h, radios}: lo
// redondas que son sus esquinas, tal y como las calcula la ventana. `con_cara`: con ui/cara.js de verdad, y no una fingida.
// `calma`: quien la usa pide menos movimiento.
async function monta({aspecto=ASPECTO,falta=[],sin_webgl2=false,oculta=false,toma='rostro',sitio={left:0,top:0,width:400,height:500},lente=null,con_cara=false,calma=false,falta_algo=[],cuelga=[],plazo=0}={}){
  const ve={pedidas:[],subidas:[],cerradas:0,abiertas:0,cuadros:[],cara:[],relojes:0,escena:null,camara:null,guardado:{},toma};
  const oyentes={}, soltadas=new WeakSet();
  let contexto_perdido=false;
  // De la gráfica solo se le pregunta si ha acabado: la primera vez dice que no, como hace de verdad.
  const gl={SYNC_GPU_COMMANDS_COMPLETE:1,SYNC_STATUS:2,UNSIGNALED:3,flush(){},getExtension:()=>null,isContextLost:()=>contexto_perdido,
    fenceSync:()=>({veces:0}),getSyncParameter:s=>s.veces++?4:3,deleteSync(){}};
  const lienzo={clientWidth:400,clientHeight:500,style:{},closest:()=>({}),addEventListener(t,fn){oyentes[t]=fn},
    getContext:t=>t==='webgl2'&&!sin_webgl2?gl:null,getBoundingClientRect:()=>sitio};
  if(lente){
    const {w,h,radios:[a,b=a,c='30px',d=c]}=lente;
    sitio={left:sitio.left,top:sitio.top,width:w,height:h};
    Object.assign(lienzo,{clientWidth:w,clientHeight:h,parentElement:{clientWidth:w,clientHeight:h,offsetWidth:w,offsetHeight:h,clientLeft:0,clientTop:0,parentElement:null,
      getBoundingClientRect:()=>sitio,estilo:{overflowX:'hidden',borderTopLeftRadius:a,borderTopRightRadius:b,borderBottomRightRadius:c,borderBottomLeftRadius:d}}});
  }
  const dataset={}, nada=()=>new Proxy(function(){},{get:(_,k)=>k===Symbol.toPrimitive?()=>0:nada(),apply:()=>nada(),set:()=>true});
  const papel=()=>({width:720,height:880,addEventListener(){},getBoundingClientRect:()=>sitio,getContext:t=>t==='2d'?nada():null});       // los lienzos del retrato
  const caja={console,Math,TextDecoder,URL,AbortController,performance,clearTimeout,devicePixelRatio:1,innerWidth:1280,
    getComputedStyle:quien=>({...(quien&&quien.estilo),getPropertyValue:n=>n==='--toma'?ve.toma:''}),
    setTimeout:(fn,ms)=>{ve.relojes++;const r=setTimeout(fn,plazo&&ms>1000&&ms<10000?plazo:ms);if(ms>1000)r.unref();return r},
    document:{hidden:oculta,body:{dataset},documentElement:{},createElement:papel,getElementById:id=>id==='figura'?lienzo:id==='nucleo'&&con_cara?papel():null},
    matchMedia:()=>({matches:calma}),addEventListener(){},innerHeight:800,Image:class{},
    requestAnimationFrame:()=>1,cancelAnimationFrame(){},
    localStorage:{getItem:()=>null,setItem(n,v){ve.guardado[n]=v}},
    LivCara:{cuerpo(motor){ve.cara.push(motor?'ocupa':'deja');return true}},
    fetch:async ruta=>{
      ve.pedidas.push(ruta);
      if(falta.includes(ruta)||falta_algo.includes(ruta))return {ok:false,status:404};
      if(cuelga.includes(ruta))return new Promise(()=>{});
      const d=ruta==='/liv-aspecto.json'?Buffer.from(JSON.stringify(aspecto)):lee(ruta.slice(1));
      return {ok:true,json:async()=>JSON.parse(d.toString('utf8')),blob:async()=>({ruta}),
              // nacido en la VM: three mira si es un ArrayBuffer, y uno de fuera no lo es del suyo
              arrayBuffer:async()=>{const b=vm.runInContext(`new ArrayBuffer(${d.length})`,caja);new Uint8Array(b).set(d);return b}};
    },
    createImageBitmap:async({ruta},como)=>{
      ve.abiertas++;
      return {ruta,como,width:8,height:8,close(){soltadas.add(this);ve.cerradas++}};
    }};
  caja.self=caja;
  vm.createContext(caja);
  GUIONES[0].runInContext(caja);
  const T=caja.LivTres.THREE;
  T.WebGLRenderer=class{
    constructor(){this.vivo=true}
    setClearColor(){} setSize(w,h){ve.medida=[w,h]} compile(){} dispose(){this.vivo=false} forceContextLoss(){}
    getContext(){return gl}
    initTexture(t){assert.ok(!soltadas.has(t.image),'se sube una imagen que ya se había soltado');ve.subidas.push(t.image.ruta);t.subida=t.image}
    render(escena,camara){                      // lo que hace three justo antes de pintar cada malla
      escena.updateMatrixWorld(true);camara.updateMatrixWorld(true);
      ve.escena=escena;ve.camara=camara;
      escena.traverse(o=>{if(o.isMesh&&o.visible&&o.onBeforeRender)o.onBeforeRender(this,escena,camara)});
      ve.cuadros.push({visible:lienzo.style.visibility!=='hidden',ocupada:!!dataset.encuadre});
    }
  };
  if(con_cara){delete caja.LivCara;CARA.runInContext(caja)}
  GUIONES[1].runInContext(caja);GUIONES[2].runInContext(caja);
  const cuerpo=vm.runInContext('LivCuerpo',caja);
  for(let i=0;i<400&&!cuerpo.lista()&&!falta.length&&!sin_webgl2;i++)await espera(5);
  if(falta.length||sin_webgl2)await espera(150);
  const mallas={};
  if(ve.escena)ve.escena.traverse(o=>{if(o.isMesh&&o.visible){const n=o.material.name;(mallas[n]=mallas[n]||[]).push(o)}});
  return {cuerpo,ve,mallas,T,caja,dataset,oyentes,gestos:vm.runInContext('LivGestos',caja),cara:vm.runInContext('LivCara',caja),pierde(si){contexto_perdido=si}};
}
const rutas=o=>Object.fromEntries(Object.entries(o).map(([k,u])=>[k,u.value&&u.value.isTexture?u.value.subida&&u.value.subida.ruta:u.value]));

test('se monta entera: cada material con su imagen, y la ventana no se entera hasta el final',async()=>{
  const {cuerpo,ve,mallas,dataset}=await monta();
  assert.equal(cuerpo.lista(),true);
  assert.equal(dataset.encuadre,'rostro');
  assert.deepEqual(ve.cara,['ocupa']);
  assert.deepEqual(Object.keys(mallas).sort(),['botas','cara','chaqueta','cuello','dientes','lengua','ojos','pantalon','pelo','piel']);
  for(const [n,[malla]] of Object.entries(mallas))
    assert.equal(rutas(malla.material.uniforms).mapa,n==='pelo'?VISTAS[0]:`/liv-${n}.jpg`,n);
  // Cada imagen se sube una vez, y su copia suelta se tira: son muchas y grandes.
  assert.equal(new Set(ve.subidas).size,ve.subidas.length);
  assert.equal(ve.cerradas,ve.abiertas);
  // El primer cuadro, el que más cuesta, se pinta con el lienzo escondido y antes de quitar el retrato.
  assert.deepEqual(ve.cuadros[0],{visible:false,ocupada:false});
});

test('las imágenes llegan con sus colores tal cual',async()=>{
  const {mallas,T}=await monta();
  assert.equal(Object.keys(mallas).length,10);
  for(const [n,[malla]] of Object.entries(mallas))for(const [k,u] of Object.entries(malla.material.uniforms)){
    if(!u.value||!u.value.isTexture)continue;
    assert.equal(u.value.colorSpace,T.NoColorSpace,`${n}: ${k}`);
    assert.equal(u.value.flipY,false,`${n}: ${k}`);
    assert.deepEqual({...u.value.subida.como},{imageOrientation:'none',premultiplyAlpha:'none',colorSpaceConversion:'none'},`${n}: ${k}`);
  }
});

test('el cuello es tela, como la chaqueta: su color tal cual y por las dos caras',async()=>{
  const {mallas,T}=await monta();
  const [cuello]=mallas.cuello, [chaqueta]=mallas.chaqueta, sin_mapa=u=>{const {mapa,...o}=rutas(u);return JSON.parse(JSON.stringify(o))};
  assert.equal(cuello.material.side,T.DoubleSide);
  assert.deepEqual(sin_mapa(cuello.material.uniforms),sin_mapa(chaqueta.material.uniforms));
  assert.deepEqual([...cuello.material.uniforms.luz.value.toArray()],[1,1,1]);
  // Y la cara no: su luz sale de hacia dónde mira cada punto, así que necesita las normales del modelo.
  assert.notDeepEqual([...mallas.cara[0].material.uniforms.luz.value.toArray()],[1,1,1]);
  for(const n of ['cara','ojos'])assert.ok(mallas[n][0].geometry.attributes.normal,n);
});

test('el pelo va por vistas porque lo dice liv-aspecto.json, y si no lo dice, con una sola imagen',async()=>{
  const con=await monta(), pelo=con.mallas.pelo[0].material;
  assert.ok(pelo.defines.PELO);
  const u=rutas(pelo.uniforms);
  assert.deepEqual([u.mapa,u.mapa_lado,u.mapa_espalda],VISTAS);
  assert.equal(u.cortes,'/liv-pelo.png');

  for(const otro of [undefined,{vistas:['frente','lado']},{vistas:'frente'}]){
    const sin=await monta({aspecto:Object.assign({},ASPECTO,{pelo:otro})}), m=sin.mallas.pelo;
    assert.equal(sin.cuerpo.lista(),true);
    assert.equal(m.length,1,'sin vistas no hay segunda pasada');
    assert.ok(!(m[0].material.defines||{}).PELO);
    assert.equal(rutas(m[0].material.uniforms).mapa,'/liv-pelo.png');
    for(const v of VISTAS)assert.ok(!sin.ve.pedidas.includes(v),v+' no hace falta y no se pide');
  }
});

test('desde cada sitio manda el dibujo de ese sitio, y al girar la cabeza también',async()=>{
  const {cuerpo,mallas,ve,T}=await monta(), u=mallas.pelo[0].material.uniforms, _=cuerpo._;
  _.a_mano();
  let hueso=null;
  ve.escena.traverse(o=>{if(o.isBone&&/^(mixamorig:?)?Head$/.test(o.name))hueso=o});
  const cabeza=hueso.getWorldPosition(new T.Vector3());
  // `quieta`: no se mueve nada, solo la cámara. El ángulo, alrededor de ella: 0 de frente, 90 por su derecha.
  const desde=g=>{
    const a=g*Math.PI/180;
    _.camara([cabeza.x-3*Math.sin(a),cabeza.y,cabeza.z+3*Math.cos(a)],[cabeza.x,cabeza.y,cabeza.z]);
    _.cuadro(0,true);
    const p=[...u.pesos.value];
    assert.ok(Math.abs(p[0]+p[1]+p[2]+p[3]-1)<1e-9,`a ${g} grados los pesos no suman 1`);
    return p;
  };
  // La cabeza en espera no está justo de frente (se mueve): de ahí el margen.
  [0,90,180,270].forEach((g,i)=>assert.ok(desde(g)[i]>.95,`a ${g} grados manda otro dibujo: ${desde(g)}`));
  const medio=desde(45);
  assert.ok(medio[0]>.3&&medio[1]>.3&&medio[2]<.01&&medio[3]<.01,`a 45 grados van a medias: ${medio}`);
  // Y sin saltos: grado a grado no cambia de golpe.
  let antes=desde(0);
  for(let g=1;g<=360;g++){const p=desde(g);p.forEach((x,i)=>assert.ok(Math.abs(x-antes[i])<.06,`salto a ${g} grados`));antes=p}
  // Lo que cuenta es desde dónde se mira la cabeza: con la cámara quieta, si la gira ella, da lo mismo.
  desde(0);
  const q=hueso.quaternion.clone(), giro=new T.Quaternion(), padre=new T.Quaternion();
  hueso.parent.getWorldQuaternion(padre);
  giro.set(0,Math.sin(-Math.PI/8),0,Math.cos(-Math.PI/8));       // 45 grados hacia su derecha, en el mundo
  hueso.quaternion.copy(padre.clone().invert().multiply(giro).multiply(padre)).multiply(q);
  _.cuadro(0,true);
  const [f,d,e,i]=u.pesos.value;
  assert.ok(f>.3&&i>.3&&d<.01&&e<.01,`mira hacia su derecha y se le ve la izquierda: ${[f,d,e,i]}`);
});

test('las otras pasadas del pelo son el mismo pelo: la segunda solo lo deja opaco, y la tercera pone pelo en sombra donde se veía el fondo',async()=>{
  const {mallas,T}=await monta(), [uno,otro,fondo]=mallas.pelo;
  assert.equal(mallas.pelo.length,3);
  assert.ok(otro.renderOrder>uno.renderOrder&&fondo.renderOrder>otro.renderOrder);
  assert.equal(uno.material.uniforms.tapa.value,0);
  assert.equal(otro.material.uniforms.tapa.value,1);
  assert.equal(fondo.material.uniforms.tapa.value,2);
  for(const malla of [otro,fondo]){
    assert.equal(malla.geometry,uno.geometry);
    assert.equal(malla.skeleton,uno.skeleton);
    for(const [k,u] of Object.entries(uno.material.uniforms))if(k!=='tapa')assert.equal(malla.material.uniforms[k],u,`${k} es otro: no caería en el mismo sitio`);
    assert.equal(malla.material.fragmentShader,uno.material.fragmentShader);
    assert.equal(malla.material.vertexShader,uno.material.vertexShader);
    assert.equal(malla.material.depthWrite,false);
  }
  // La segunda no toca el color, y solo cae donde ya había pelo.
  assert.deepEqual([otro.material.blending,otro.material.blendSrc,otro.material.blendDst],[T.CustomBlending,T.ZeroFactor,T.OneFactor]);
  assert.equal(otro.material.depthFunc,T.EqualDepth);
  // La tercera, detrás de lo pintado: lo que ya tapa el fondo no lo toca, y cuanto más se ve el fondo, más pone.
  assert.deepEqual([fondo.material.blending,fondo.material.blendSrc,fondo.material.blendDst],[T.CustomBlending,T.OneMinusDstAlphaFactor,T.OneFactor]);
  assert.equal(fondo.material.alphaToCoverage,false);
});

test('las láminas sueltas del pelo no se pintan: al girar la cabeza se despegan de la melena',async()=>{
  const {mallas}=await monta(), fs_=mallas.pelo[0].material.fragmentShader;
  // La pieza va en la opacidad de la imagen de los cortes: las láminas, hasta .54; el mechón y la melena, de .78 en adelante.
  const corta=/if\(q\.a < (\.\d+)\) discard;/.exec(fs_);
  assert.ok(corta,'el sombreador las descarta');
  assert.ok(+corta[1]>.54&&+corta[1]<.78,corta[1]);
});

test('dentro de la boca hay sombra: los dientes de delante, a la luz, y cuanto más adentro, más oscuro',async()=>{
  const {mallas}=await monta(), [dientes]=mallas.dientes, [lengua]=mallas.lengua;
  for(const malla of [dientes,lengua]){
    assert.ok(malla.material.defines.BOCA,malla.material.name);
    assert.ok(/vHondo/.test(malla.material.fragmentShader));
  }
  for(const n of Object.keys(mallas))if(n!=='dientes'&&n!=='lengua')assert.ok(!(mallas[n][0].material.defines||{}).BOCA,`${n} no es de dentro de la boca`);
  const de=m=>[...m.geometry.attributes.hondo.array], media=l=>l.reduce((a,b)=>a+b,0)/l.length;
  for(const m of [dientes,lengua]){
    assert.equal(de(m).length,m.geometry.attributes.position.count);
    assert.ok(de(m).every(v=>v>=0&&v<=1));
  }
  assert.ok(Math.min(...de(dientes))<.02,'los dientes de delante, sin sombra');
  assert.ok(Math.max(...de(dientes))>.9,'las muelas, a oscuras');
  assert.ok(media(de(lengua))>.6,`la lengua, casi toda en sombra (${media(de(lengua)).toFixed(2)})`);
  assert.ok(Math.min(...de(lengua))>.1,'y ni la punta llega a la luz de los dientes');
});

// Lo que abre la boca, medido en la malla de su cara con las formas del cuadro puestas: el hueco entre los labios por el centro, lo ancho
// que queda de comisura a comisura, y a qué altura cae el labio de arriba, en milímetros.
function mide_la_boca(T,mallas){
  const [cara]=mallas.cara, p=cara.geometry.attributes.position, v=new T.Vector3(), centro=[], todos=[];
  const jaw=cara.geometry.morphAttributes.position[cara.morphTargetDictionary.jawOpen], estira=cara.geometry.morphAttributes.position[cara.morphTargetDictionary.mouthStretchLeft];
  for(let i=0;i<p.count;i++){const x=p.getX(i),y=p.getY(i),z=p.getZ(i);if(y>1.43&&y<1.5&&z>.09){if(Math.abs(x)<.006)centro.push(i);if(Math.abs(x)<.05)todos.push(i)}}
  // las comisuras: donde más tira de la cara la boca al estirarse hacia un lado
  let I=-1,D=-1,mas=0;for(const i of todos){const e=Math.hypot(estira.getX(i),estira.getY(i),estira.getZ(i));if(e>mas){mas=e;I=i}}
  let cerca=Infinity;for(const i of todos){const d=Math.hypot(p.getX(i)+p.getX(I),p.getY(i)-p.getY(I),p.getZ(i)-p.getZ(I));if(d<cerca){cerca=d;D=i}}
  const pon=(i,pesos)=>{v.fromBufferAttribute(p,i);pesos.forEach((w,k)=>{if(w){const m=cara.geometry.morphAttributes.position[k];v.x+=m.getX(i)*w;v.y+=m.getY(i)*w;v.z+=m.getZ(i)*w}});return v};
  // el borde de cada labio: con la mandíbula abajo del todo, los puntos que quedan a un lado y a otro del hueco
  const abierta=cara.morphTargetInfluences.map((_,k)=>k===cara.morphTargetDictionary.jawOpen?1:0);
  const ys=centro.map(i=>{pon(i,abierta);return [v.y,v.z,i]}).filter(q=>q[1]>.1).sort((a,b)=>a[0]-b[0]);
  let corte=1;for(let i=1;i<ys.length;i++)if(ys[i][0]-ys[i-1][0]>ys[corte][0]-ys[corte-1][0])corte=i;
  const alto=ys.filter((q,k)=>k>=corte&&q[0]<ys[corte][0]+.002).map(q=>q[2]), bajo=ys.filter((q,k)=>k<corte&&q[0]>ys[corte-1][0]-.002).map(q=>q[2]);
  return ()=>{
    const w=cara.morphTargetInfluences, arriba=Math.min(...alto.map(i=>pon(i,w).y)), abajo=Math.max(...bajo.map(i=>pon(i,w).y));
    return {hueco:(arriba-abajo)*1000,arriba,ancho:Math.abs(pon(I,w).x-pon(D,w).x)*1000};
  };
}
test('Al hablar la boca se abre lo que se abre al hablar: con tope, redondeándose y estirándose, con los dientes de arriba a la vista, y cierra al callar',async()=>{
  const medidas=JSON.parse(fs.readFileSync(path.join(__dirname,'datos/voz-medidas.json'),'utf8')).archivo;
  for(const gana of [1,2.4]){
    const {cuerpo,T,mallas}=await monta({toma:'rostro'}), _=cuerpo._, boca=mide_la_boca(T,mallas);
    _.a_mano();_.semilla(7);
    for(let i=0;i<30;i++)_.cuadro(1/30);
    const cerrada=boca(), dura=Math.min(medidas.serie.length*medidas.cada,9), abre=[];
    _.motor.estado('habla');
    for(let t=0;t<dura;t+=1/30){_.motor.voz(Math.min(1,(medidas.serie[Math.floor(t/medidas.cada)]||0)*gana));_.cuadro(1/30);abre.push(boca())}
    const de=abre.map(b=>b.hueco).sort((a,b)=>a-b), p=k=>de[Math.floor(de.length*k)], anchos=abre.map(b=>b.ancho);
    assert.ok(cerrada.hueco<.2,`callada, cerrada (${cerrada.hueco.toFixed(1)} mm)`);
    assert.ok(p(.999)<10,`con la voz por ${gana}: se abre ${p(.999).toFixed(1)} mm`);
    assert.ok(p(.9)>2.5,`con la voz por ${gana}: y se ve que habla (${p(.9).toFixed(1)} mm)`);
    assert.ok(Math.max(...anchos)-Math.min(...anchos)>4,`los labios se estiran y se redondean: de ${Math.min(...anchos).toFixed(1)} a ${Math.max(...anchos).toFixed(1)} mm de ancho`);
    // Los dientes de arriba, los que no baja la mandíbula: su borde asoma por debajo del labio en lo que más se abre.
    const [d]=mallas.dientes, q=d.geometry.attributes.position, baja=d.geometry.morphAttributes.position[d.morphTargetDictionary.jawOpen];
    let borde=Infinity;for(let i=0;i<q.count;i++)if(Math.abs(q.getX(i))<.012&&q.getZ(i)>.095&&Math.abs(baja.getY(i))<1e-4)borde=Math.min(borde,q.getY(i));
    const asoma=abre.filter(b=>b.hueco-cerrada.hueco>3).map(b=>(b.arriba-borde)*1000);
    assert.ok(asoma.length&&asoma.reduce((a,b)=>a+b,0)/asoma.length>2,`se le ven los dientes de arriba (${(asoma.reduce((a,b)=>a+b,0)/asoma.length).toFixed(1)} mm)`);
    // Una pausa, sin dejar de estar hablando: la cierra.
    _.motor.voz(0);for(let i=0;i<12;i++)_.cuadro(1/30);
    assert.ok(boca().hueco-cerrada.hueco<1,`en una pausa cierra (${(boca().hueco-cerrada.hueco).toFixed(1)} mm)`);
  }
});

test('de medio cuerpo se le ven las manos enteras cuando le cuelgan: el borde no las corta por la muñeca',async()=>{
  for(const sitio of [undefined,{left:60,top:0,width:440,height:552}]){
    const {ve,T,cuerpo}=await monta({toma:'medio',...(sitio?{sitio}:{})});
    cuerpo._.a_mano();cuerpo._.cuadro(0,true);
    assert.equal(cuerpo._.medidas().toma,'medio');
    const abajo=[], donde=new T.Vector3();
    let ojos=0;
    ve.escena.traverse(o=>{
      if(o.isBone&&/Hand(Thumb|Index|Middle|Ring|Pinky)\d$/.test(o.name))abajo.push(o.getWorldPosition(donde).project(ve.camara).y);
      if(o.isBone&&/LeftEye$/.test(o.name))ojos=o.getWorldPosition(donde).project(ve.camara).y;
    });
    // En la ventana, de -1 (el borde de abajo) a 1: la última falange, con sitio para la yema; y la cara, arriba.
    assert.ok(abajo.length>=20);
    assert.ok(Math.min(...abajo)>-.92&&Math.min(...abajo)<-.7,`la falange más baja, a ${Math.min(...abajo).toFixed(2)}`);
    assert.ok(ojos>.5&&ojos<.8,`los ojos, a ${ojos.toFixed(2)}`);
  }
});

test('cada color, cada mezcla y cada número que cuerpo.js le pide a three.js existe',async()=>{
  // Uno que no viaje en ui/three.js no da error: vale undefined, y el pelo saldría con otra mezcla.
  const {T}=await monta();
  const pide=new Set([...lee('cuerpo.js').toString('utf8').matchAll(/\bT\.([A-Z]\w+)/g)].map(m=>m[1]));
  assert.ok(pide.size>=15,[...pide].join());
  for(const n of pide)assert.notEqual(T[n],undefined,`three.js no trae ${n}`);
});

test('si algo del modelo no llega, o el equipo no puede, sigue el retrato',async()=>{
  for(const como of [{falta:['/liv-cuello.jpg']},{falta:['/liv-pelo-lado.jpg']},{falta:['/liv.glb']},{falta:['/liv-aspecto.json']},{sin_webgl2:true}]){
    const {cuerpo,ve,dataset}=await monta(como);
    assert.equal(cuerpo.lista(),false,JSON.stringify(como));
    assert.equal(dataset.encuadre,undefined);
    assert.ok(!ve.cara.includes('ocupa'),JSON.stringify(como));
  }
});

test('sin la postura de la hoja se monta igual: solo dice cómo descansan los dedos',async()=>{
  const {cuerpo,ve}=await monta({falta:['/liv-postura-hoja.json']});
  for(let i=0;i<200&&!cuerpo.lista();i++)await espera(5);
  assert.equal(cuerpo.lista(),true);
  assert.deepEqual(ve.cara,['ocupa']);
});

test('si la gráfica retira el contexto vuelve el retrato, y si lo devuelve vuelve ella con todas sus imágenes',async()=>{
  const {cuerpo,ve,oyentes,dataset,pierde}=await monta();
  const suyas=ve.subidas.slice().sort();
  let dicho=false;
  pierde(true);oyentes.webglcontextlost({preventDefault(){dicho=true}});
  assert.ok(dicho,'sin decirlo, la gráfica no lo devuelve nunca');
  assert.equal(cuerpo.lista(),false);
  assert.equal(dataset.encuadre,undefined);
  ve.subidas.length=0;
  pierde(false);oyentes.webglcontextrestored();
  for(let i=0;i<200&&!cuerpo.lista();i++)await espera(5);
  assert.equal(cuerpo.lista(),true);
  assert.deepEqual(ve.subidas.slice().sort(),suyas);
  assert.deepEqual(ve.cara,['ocupa','deja','ocupa']);
});

test('si la gráfica lo retira otra vez a medio volver, se queda el retrato; y cuando lo devuelve, vuelve ella entera',async()=>{
  // En qué momento de la vuelta lo retira: nada más empezar, con unas imágenes subidas, o con casi todas.
  for(const subidas of [0,3,9]){
    const {cuerpo,ve,oyentes,dataset,pierde}=await monta(), suyas=ve.subidas.slice().sort(), evento={preventDefault(){}};
    pierde(true);oyentes.webglcontextlost(evento);
    ve.subidas.length=0;ve.cara.length=0;
    pierde(false);oyentes.webglcontextrestored();
    for(let i=0;i<4000&&ve.subidas.length<subidas;i++)await new Promise(si=>setImmediate(si));
    assert.equal(cuerpo.lista(),false,'aún no ha vuelto');
    pierde(true);oyentes.webglcontextlost(evento);
    const van=ve.subidas.length;
    await espera(200);
    assert.equal(cuerpo.lista(),false,`retirado con ${subidas} imágenes subidas: sin contexto no se pinta`);
    assert.equal(dataset.encuadre,undefined,'y el retrato sigue a la vista');
    assert.deepEqual(ve.cara,[]);
    assert.ok(ve.subidas.length<=van+1,'a un contexto perdido no se le sube nada más');
    ve.subidas.length=0;
    pierde(false);oyentes.webglcontextrestored();
    for(let i=0;i<400&&!cuerpo.lista();i++)await espera(5);
    assert.equal(cuerpo.lista(),true,'no se ha rendido');
    assert.deepEqual(ve.subidas.slice().sort(),suyas,'se le suben otra vez todas, una vez cada una');
    assert.deepEqual(ve.cara,['ocupa']);
    assert.equal(ve.cerradas,ve.abiertas,'y ninguna copia se queda suelta');
  }
});

test('si va y viene deprisa, vale solo la última vuelta',async()=>{
  const {cuerpo,ve,oyentes,pierde}=await monta(), suyas=ve.subidas.slice().sort(), evento={preventDefault(){}};
  ve.cara.length=0;
  for(let i=0;i<3;i++){pierde(true);oyentes.webglcontextlost(evento);pierde(false);if(i===2)ve.subidas.length=0;oyentes.webglcontextrestored()}
  for(let i=0;i<400&&!cuerpo.lista();i++)await espera(5);
  await espera(100);
  assert.equal(cuerpo.lista(),true);
  assert.deepEqual(ve.subidas.slice().sort(),suyas);
  assert.deepEqual(ve.cara,['deja','ocupa']);
  assert.equal(ve.cerradas,ve.abiertas);
});

// Lo que hace mientras dice algo. `guion`: lo que le llega y cuándo, como lo da la ventana: [[segundo, 'fase', valor], ...].
async function dice(guion,{segundos=6,...como}={}){
  const {cuerpo}=await monta(como), _=cuerpo._, quedan=guion.slice(), hizo=[];
  _.a_mano();_.semilla(7);
  let antes='';
  for(let t=0;t<segundos;t+=1/30){
    while(quedan.length&&quedan[0][0]<=t+1e-9){const [,que,valor]=quedan.shift();_.motor[que==='fase'?'estado':'dice'](valor)}
    _.cuadro(1/30);
    const ahora=_.animador().haciendo();
    if(ahora&&ahora!==antes)hizo.push(ahora);
    antes=ahora;
  }
  return hizo;
}

test('el gesto de lo que contesta, por deprisa que conteste y llegue como llegue el texto',async()=>{
  const habla=(...trozos)=>[[0,'fase','espera'],[.1,'fase','habla'],...trozos];
  // Hablándole por voz: al dejar de oír asiente, y enseguida contesta.
  for(const piensa of [.2,.8,1.5,2.2,2.6])
    assert.deepEqual(await dice([[0,'fase','oye'],[3,'fase','piensa'],[3+piensa-.05,'texto',''],[3+piensa,'texto','¡Hola! Cuéntame.'],[3+piensa,'fase','habla']],{segundos:8}),['asiente','saluda'],`con ${piensa} s pensando`);
  // A trozos: no decide con el primero, ni hace dos.
  assert.deepEqual(await dice(habla([.2,'texto',''],[.25,'texto','Ho'],[.4,'texto','Hola'],[.5,'texto','Hola, Al'],[.6,'texto','Hola, Alberto. Hecho.'])),['saluda']);
  assert.deepEqual(await dice(habla([.2,'texto',''],[.25,'texto','No'],[.35,'texto','No lo he'],[.45,'texto','No lo he encontrado.'])),['encoge'],'ni "no" cuando va a decir otra cosa');
  assert.deepEqual(await dice(habla([.2,'texto',''],[.25,'texto','Ho'],[.35,'texto','Hola'])),['saluda'],'sin punto, cuando deja de crecer');
  // Enteras y seguidas, aunque digan lo mismo: cada una es otra frase.
  assert.deepEqual(await dice(habla([.2,'texto','Hecho.'],[4.2,'texto','Hecho.'],[8.2,'texto','Hecho.']),{segundos:12}),['pulgar','pulgar','pulgar']);
  // La que llega mientras acaba otro gesto espera un momento; la que ya no viene a cuento, no se hace.
  assert.deepEqual(await dice(habla([.2,'texto','Hola.'],[3.3,'texto','Hecho.']),{segundos:8}),['saluda','pulgar']);
  assert.deepEqual(await dice(habla([.2,'texto','Hola.'],[.6,'texto','Hecho.']),{segundos:8}),['saluda']);
  // Y las que no piden nada, nada.
  assert.deepEqual(await dice(habla([.2,'texto','Si quieres, te lo leo.'])),[]);
});

test('lo que enseña lo señala hacia donde cae en la ventana; con ella en medio, no señala a nada',async()=>{
  const guion=[[.1,'fase','habla'],[.2,'texto','Aquí tienes la foto.']], en=left=>({sitio:{left,top:0,width:440,height:552}});
  assert.deepEqual(await dice(guion,en(100)),['senala_izquierda'],'ella a la izquierda de la ventana: lo demás queda a su izquierda');
  assert.deepEqual(await dice(guion,en(760)),['senala_derecha']);
  assert.deepEqual(await dice(guion,en(420)),[]);
});

test('con la ventana oculta no se espera a la gráfica: allí los relojes van a uno por segundo',async()=>{
  const con=await monta({oculta:true}), sin=await monta();
  assert.equal(con.cuerpo.lista(),true);
  assert.ok(sin.ve.relojes>=sin.ve.subidas.length,'a la vista, sí: una espera por imagen al menos');
  assert.equal(con.ve.relojes,2,'oculta, solo los de lo más que se espera al modelo y a las capturas');
});

test('Si las capturas no llegan, o no contestan nunca, sale igual y se mueve con lo calculado',async()=>{
  for(const [caso,opciones] of [['no están',{falta_algo:['/movimientos.json']}],['no contestan',{cuelga:['/movimientos.bin']}]]){
    const t=Date.now(), {cuerpo}=await monta({...opciones,plazo:300}), _=cuerpo._;
    assert.equal(cuerpo.lista(),true,caso);
    assert.ok(Date.now()-t<4000,`${caso}: tarda ${Date.now()-t} ms`);
    assert.equal(_.animador().clip(),null,caso);
    _.a_mano();
    assert.deepEqual(pasa(cuerpo,5,{actos:[[.2,pide('saluda')]]}),['saluda'],caso);
  }
});

test('los huesos que el taller exige al traer un modelo son los que hacen falta para moverla',async()=>{
  const {gestos}=await monta();
  const py=fs.readFileSync(path.join(__dirname,'../taller/trae_modelo.py'),'utf8');
  const suyos=[.../^HUESOS = \(([^)]*)\)/m.exec(py)[1].matchAll(/"(\w+)"/g)].map(m=>m[1]);
  assert.deepEqual(suyos.sort(),[...gestos.HACEN_FALTA].sort());
});

// ----- lo que la persona le pide que haga -----
// La pasa a mano, `segundos` a 30 cuadros por segundo. `actos`: [[segundo, motor=>...], ...]; `mira(t, i)` ve cada cuadro.
function pasa(cuerpo,segundos,{actos=[],mira=null,hz=30}={}){
  const _=cuerpo._, quedan=actos.slice(), hizo=[];
  let antes='';
  for(let i=0,t=0;t<segundos-1e-9;i++,t+=1/hz){
    while(quedan.length&&quedan[0][0]<=t+1e-9)quedan.shift()[1](_.motor);
    _.cuadro(1/hz);
    const ahora=_.animador().haciendo();
    if(ahora&&ahora!==antes)hizo.push(ahora);
    antes=ahora;
    if(mira)mira(t+1/hz,i);
  }
  return hizo;
}
const pide=nombre=>motor=>assert.equal(motor.gesto(nombre),true,nombre);
// La piel (o la ropa) que mueven unos huesos: sus puntos, donde los deja cada postura, y hacia dónde mira cada uno.
function trozo(T,mallas,huesos){
  const partes=mallas.map(malla=>{
    const g=malla.geometry.attributes, idx=malla.geometry.index, suyo=[], mapa=new Map(), puntos=[], caras=[];
    for(let i=0;i<g.position.count;i++){
      let peso=-1, hueso=0;
      for(let k=0;k<4;k++){const w=g.skinWeight.getComponent(i,k);if(w>peso){peso=w;hueso=g.skinIndex.getComponent(i,k)}}
      suyo[i]=huesos.test(malla.skeleton.bones[hueso].name.replace(/^mixamorig:?/,''));
    }
    for(let f=0;f<idx.count;f+=3){
      const t=[idx.getX(f),idx.getX(f+1),idx.getX(f+2)];
      if(t.every(i=>suyo[i]))for(const i of t){if(!mapa.has(i)){mapa.set(i,puntos.length);puntos.push(i)}caras.push(mapa.get(i))}
    }
    return {malla,puntos,caras,p:new Float64Array(puntos.length*3),n:new Float64Array(puntos.length*3)};
  }).filter(t=>t.puntos.length), v=new T.Vector3();
  assert.ok(partes.length,`el modelo tiene piel en ${huesos}`);
  return {partes,pon(){
    for(const {malla,puntos,caras,p,n} of partes){
      puntos.forEach((i,k)=>malla.getVertexPosition(i,v).applyMatrix4(malla.matrixWorld).toArray(p,k*3));
      n.fill(0);
      for(let f=0;f<caras.length;f+=3){
        const [a,b,c]=[caras[f]*3,caras[f+1]*3,caras[f+2]*3], u=[0,1,2].map(i=>p[b+i]-p[a+i]), w=[0,1,2].map(i=>p[c+i]-p[a+i]);
        const x=[u[1]*w[2]-u[2]*w[1],u[2]*w[0]-u[0]*w[2],u[0]*w[1]-u[1]*w[0]];
        for(const q of [a,b,c])for(let i=0;i<3;i++)n[q+i]+=x[i];
      }
    }
    return this;
  },*[Symbol.iterator](){for(const {p} of partes)for(let k=0;k<p.length;k+=3)yield [p[k],p[k+1],p[k+2]]}};
}
// Cuánto se mete A en B, en milímetros: de cada punto de A, el más cercano de B, y a qué lado de su superficie cae.
function mete(A,B){
  const G=.02, rejilla=new Map(), donde=(x,y,z)=>(Math.floor(x/G)+512)*1048576+(Math.floor(y/G)+512)*1024+Math.floor(z/G)+512;
  B.partes.forEach(({p},parte)=>{for(let k=0;k<p.length;k+=3){const c=donde(p[k],p[k+1],p[k+2]);if(!rejilla.has(c))rejilla.set(c,[]);rejilla.get(c).push([parte,k])}});
  let peor=0;
  for(const [x,y,z] of A){
    let cerca=G*G*2.25, quien=null;
    for(let i=-1;i<=1;i++)for(let j=-1;j<=1;j++)for(let l=-1;l<=1;l++)for(const q of rejilla.get(donde(x+i*G,y+j*G,z+l*G))||[]){
      const p=B.partes[q[0]].p, d=(p[q[1]]-x)**2+(p[q[1]+1]-y)**2+(p[q[1]+2]-z)**2;
      if(d<cerca){cerca=d;quien=q}
    }
    if(!quien)continue;
    const {p,n}=B.partes[quien[0]], k=quien[1], largo=Math.hypot(n[k],n[k+1],n[k+2])||1;
    const fuera=((x-p[k])*n[k]+(y-p[k+1])*n[k+1]+(z-p[k+2])*n[k+2])/largo;
    if(-fuera>.5*Math.sqrt(cerca))peor=Math.max(peor,-fuera*1000);
  }
  return peor;
}

test('LivCara.gesto y LivCara.encuadre: lo que se le pide llega a su figura, y dicen si lo va a hacer',async()=>{
  const {cuerpo,cara,ve,dataset,gestos,oyentes,pierde}=await monta({con_cara:true,lente:{w:400,h:400,radios:['50%']}});
  assert.equal(cuerpo.lista(),true);
  cuerpo._.a_mano();
  for(const no of ['vuela','',undefined,null,7,'constructor','Saluda'])assert.equal(cara.gesto(no),false,String(no));
  assert.equal(cara.gesto('saluda'),true);
  assert.deepEqual(pasa(cuerpo,5),['saluda'],'y lo hace');
  for(const g of gestos.GESTOS){assert.equal(cara.gesto(g),true,g);assert.deepEqual(pasa(cuerpo,11),[g])}      // (bailar, como lo hizo la persona de la captura, dura más de ocho segundos)
  // El encuadre, como con los botones: se queda elegido y se recuerda.
  for(const nombre of ['entero','rostro','medio']){
    assert.equal(cara.encuadre(nombre),nombre);
    assert.equal(cuerpo.encuadre(),nombre);
    assert.equal(dataset.encuadre,nombre);
    assert.deepEqual(Object.values(ve.guardado),[nombre]);
  }
  assert.equal(cara.encuadre('busto'),'medio','uno que no existe no cambia nada');
  // Si la figura se va, sigue el retrato, que no hace gestos; y si vuelve, no se pone a hacer lo que se le pidió antes.
  assert.equal(cara.gesto('gira'),true);
  pierde(true);oyentes.webglcontextlost({preventDefault(){}});
  assert.equal(cara.gesto('saluda'),false);
  assert.equal(cara.encuadre('entero'),false);
  assert.equal(cuerpo.encuadre(),'medio');
  pierde(false);oyentes.webglcontextrestored();
  for(let i=0;i<400&&!cuerpo.lista();i++)await espera(5);
  assert.equal(cuerpo.lista(),true);
  assert.deepEqual(pasa(cuerpo,2),[]);
  // Donde no puede estar (sin WebGL2), lo mismo.
  const sin=await monta({con_cara:true,sin_webgl2:true});
  assert.equal(sin.cara.gesto('saluda'),false);
  assert.equal(sin.cara.encuadre('medio'),false);
});

test('Al saludar, la mano entera, con sus dedos, queda dentro de la ventana en arco: la forma la dice la hoja de estilos',async()=>{
  // Las dos ventanas de ui/cara.css (el arco es media lente, menos el borde), en grande, en pequeño, aplastada y estrecha.
  for(const [toma,w,h,radios] of [['medio',392,492,['196px','196px','30px','30px']],['entero',272,492,['136px','136px','30px','30px']],['medio',216,272,['108px','108px','30px','30px']],
                                  ['medio',392,300,['196px','196px','30px','30px']],['medio',216,392,['50% 27.55%','50% 27.55%','30px','30px']],['entero',160,392,['80px','80px','30px','30px']]]){
    const {cuerpo,ve,T,mallas}=await monta({toma,lente:{w,h,radios}}), caso=`${toma}, ${w}x${h}`;
    cuerpo._.a_mano();cuerpo._.semilla(7);
    const mano=trozo(T,mallas.piel,/^RightHand/), v=new T.Vector3(), media=arco(w,h,w/2);
    let hueco=Infinity, sube=-Infinity, hombro=0;
    ve.escena.traverse(o=>{if(o.isBone&&/RightArm$/.test(o.name))hombro=o.getWorldPosition(v).y});
    const hizo=pasa(cuerpo,3.6,{actos:[[.1,m=>{m.estado('habla');m.dice('¡Hola!')}]],mira(t,i){
      if(i%4)return;
      for(const p of mano.pon()){
        v.set(...p).project(ve.camara);
        const x=v.x*w/2, y=(1-v.y)/2*h;
        hueco=Math.min(hueco,media(y)-Math.abs(x),y);sube=Math.max(sube,p[1]-hombro);
      }
    }});
    assert.deepEqual(hizo,['saluda'],caso);
    assert.ok(sube>.1,`${caso}: la mano sube junto a la cara (${sube.toFixed(2)})`);
    assert.ok(hueco>.012*h,`${caso}: entre la mano y el borde quedan ${hueco.toFixed(1)} puntos`);
  }
});

test('Lo que de cerca no se vería lo hace donde se vea: se aparta la cámara, y al acabar vuelve sin tocar lo elegido',async()=>{
  // [lo que tiene puesto, el alto de la lente, el gesto, hasta dónde se aparta]
  for(const [toma,h,gesto,hasta] of [['rostro',400,'saluda','medio'],['rostro',400,'gira','entero'],['rostro',400,'niega','rostro'],['medio',400,'gira','entero'],['medio',400,'aplaude','medio'],
                                     ['entero',400,'saluda','entero'],['rostro',150,'saluda','medio'],['rostro',150,'gira','medio'],['rostro',90,'saluda','rostro'],['rostro',90,'gira','rostro']]){
    const {cuerpo,ve,dataset,T}=await monta({toma,lente:{w:toma==='rostro'?h:h*.8,h,radios:['50%']}}), _=cuerpo._, caso=`${gesto}, en ${toma} (${h} puntos)`;
    _.a_mano();_.semilla(7);
    ve.guardado={};
    const alto0=_.medidas().vista.alto, v=new T.Vector3(), tomas=[];
    let antes=alto0, tiron=0, desde=0, empieza=0, mano=null, sube=0;
    ve.escena.traverse(o=>{if(o.isBone&&/RightHand$/.test(o.name))mano=o});
    const y0=mano.getWorldPosition(v).y;
    const hizo=pasa(cuerpo,8,{actos:[[.2,pide(gesto)]],mira(t){
      const m=_.medidas();
      if(tomas.at(-1)!==m.toma)tomas.push(m.toma);
      tiron=Math.max(tiron,Math.abs(Math.log(m.vista.alto/antes)));antes=m.vista.alto;
      if(!empieza&&_.animador().haciendo()){empieza=t;desde=m.vista.alto}
      if(gesto==='saluda')sube=Math.max(sube,mano.getWorldPosition(v).y-y0);
      assert.equal(dataset.encuadre,'rostro');assert.equal(cuerpo.encuadre(),'rostro');        // lo elegido (aquí, el de serie) no cambia ni un momento
    }});
    assert.deepEqual(hizo,[gesto],caso);
    assert.deepEqual(tomas,hasta===toma?[toma]:[toma,hasta,toma],caso);
    assert.ok(Math.abs(_.medidas().vista.alto/alto0-1)<1e-9,`${caso}: vuelve a donde estaba`);
    assert.ok(tiron<.14,`${caso}: la cámara va, no salta (${tiron.toFixed(3)})`);
    if(hasta!==toma)assert.ok(desde>alto0*(hasta==='entero'?1.35:1.6),`${caso}: no empieza hasta que se la ve (${(desde/alto0).toFixed(2)})`);
    else assert.ok(empieza<.3,`${caso}: enseguida`);
    if(gesto==='saluda')assert.equal(sube>.3,hasta!=='rostro',`${caso}: la mano ${hasta==='rostro'?'no asoma a medias':'se levanta'} (${sube.toFixed(2)})`);
    assert.deepEqual(ve.guardado,{},`${caso}: ni se recuerda otra cosa`);
  }
});

test('Lo que elige la persona mientras tanto manda, y una lente que cambia de sitio también',async()=>{
  const {cuerpo,ve,dataset}=await monta({lente:{w:400,h:400,radios:['50%']}}), _=cuerpo._;
  _.a_mano();
  pasa(cuerpo,1.5,{actos:[[0,pide('gira')]]});
  assert.equal(_.medidas().toma,'entero');
  _.motor.encuadre('medio');ve.toma='medio';           // pulsa el botón: la hoja de estilos cambia con él
  assert.equal(dataset.encuadre,'medio');
  _.encuadra('medio');                                 // (lo que hace el bucle de la ventana al leerla)
  pasa(cuerpo,6);
  assert.equal(_.medidas().toma,'medio');
  assert.equal(cuerpo.encuadre(),'medio');
  // Y si al acabar la hoja de estilos ya dice otra cosa (se ha abierto un panel), vuelve a lo que diga entonces.
  pasa(cuerpo,2,{actos:[[0,pide('baila')]]});
  assert.equal(_.medidas().toma,'entero');
  ve.toma='rostro';
  pasa(cuerpo,11);
  assert.equal(_.medidas().toma,'rostro');
});

test('Lo que se le pide lo hace de uno en uno y por orden, una vez, y mientras no hace otro por lo que dice',async()=>{
  const {cuerpo}=await monta({toma:'entero',lente:{w:224,h:400,radios:['112px']}}), _=cuerpo._;
  _.a_mano();
  const hizo=pasa(cuerpo,22,{actos:[
    [0,m=>{m.estado('habla');m.voz(.4)}],[.1,m=>m.dice('Lo siento.')],
    [.8,pide('saluda')],[.9,pide('saluda')],                                     // dos veces seguidas es una
    [1,pide('reverencia')],[1.1,pide('aplaude')],[1.2,pide('niega')],[1.3,m=>{assert.equal(m.puede('pulgar'),false);assert.equal(m.gesto('pulgar'),false,'con tres a la espera ya no le caben más')}],
    [2,m=>m.dice('Hecho.')],[5,m=>m.dice('Hola.')],[9,m=>m.dice('Gracias.')]]});
  assert.deepEqual(hizo,['encoge','saluda','reverencia','aplaude','niega']);
  // Un rato después, vuelve a acompañar lo que dice; y lo mismo, pedido otra vez, se hace otra vez.
  assert.deepEqual(pasa(cuerpo,18,{actos:[[4,m=>m.dice('Hecho.')],[9,pide('aplaude')]]}),['pulgar','aplaude']);
});

test('Con menos movimiento: la vuelta y el baile dan false, y lo demás se hace sin que viaje la cámara',async()=>{
  const {cuerpo,cara,dataset}=await monta({con_cara:true,calma:true,lente:{w:400,h:400,radios:['50%']}}), _=cuerpo._;
  _.a_mano();
  for(const g of ['gira','baila'])assert.deepEqual([cara.puede(g),cara.gesto(g)],[false,false],g);
  assert.equal(cara.puede('saluda'),true,'y se sabe sin pedírselo');
  assert.equal(cara.gesto('saluda'),true);
  const vistos=new Set();
  assert.deepEqual(pasa(cuerpo,5,{mira(){vistos.add(_.medidas().vista.alto.toFixed(4))}}),['saluda']);
  assert.equal(vistos.size,2,'de un encuadre a otro, de una vez');
  assert.equal(_.medidas().toma,'rostro');
  assert.equal(dataset.encuadre,'rostro');
  assert.equal(cara.encuadre('entero'),'entero','y el encuadre se cambia igual');
});

test('Al dar la vuelta entera, el pelo pasa por todos sus dibujos sin saltos ni parpadeos',async()=>{
  const {cuerpo,mallas}=await monta({toma:'medio',lente:{w:320,h:400,radios:['160px']}}), _=cuerpo._, pesos=mallas.pelo[0].material.uniforms.pesos.value;
  _.a_mano();_.semilla(7);
  const serie=[];
  pasa(cuerpo,6,{hz:60,actos:[[.2,pide('gira')]],mira(){serie.push([...pesos])}});
  let salto=0;
  serie.forEach((p,i)=>{assert.ok(Math.abs(p[0]+p[1]+p[2]+p[3]-1)<1e-9);if(i)salto=Math.max(salto,...p.map((x,k)=>Math.abs(x-serie[i-1][k])))});
  assert.ok(salto<.14,`de un cuadro a otro, un dibujo cambia como mucho ${(salto*100).toFixed(0)} centésimas`);
  // Cada dibujo entra una vez y sale una vez: de frente, su derecha, la espalda, su izquierda y de frente otra vez.
  const manda=serie.map(p=>p.indexOf(Math.max(...p))).filter((k,i,l)=>k!==l[i-1]);
  assert.equal(manda.length,5,`mandan, por orden: ${manda}`);
  assert.deepEqual([manda[0],manda[2],manda[4]],[0,2,0]);
  assert.deepEqual([manda[1],manda[3]].sort(),[1,3]);
  for(const k of manda)assert.ok(Math.max(...serie.map(p=>p[k]))>.95,`el dibujo ${k} llega a verse entero`);
});

test('Que la cámara se acerque o se aleje no le tira de los brazos',async()=>{
  for(const [de,a] of [['medio','rostro'],['rostro','medio'],['entero','rostro'],['entero','medio']])for(const fase of ['espera','habla']){
    const {cuerpo,ve,T}=await monta({toma:de,lente:{w:380,h:380,radios:['190px','190px','190px']}}), _=cuerpo._, huesos={}, donde=new T.Vector3(), caso=`de ${de} a ${a}, en ${fase}`;
    _.a_mano();_.semilla(5);
    ve.escena.traverse(o=>{if(o.isBone)huesos[o.name.replace(/^mixamorig:?/,'')]=o});
    let antes=null, va=null, peor={dv:0}, corre=0;
    pasa(cuerpo,5,{hz:60,actos:[[0,m=>m.estado(fase)],[2.5,()=>_.encuadra(a)]],mira(t){
      _.motor.voz(fase==='habla'?(Math.sin(t*18)+1)*.35:0);
      const P=['LeftHand','RightHand','LeftForeArm','RightForeArm'].map(n=>huesos[n].getWorldPosition(donde).toArray()), V=antes&&P.map((p,k)=>p.map((x,q)=>(x-antes[k][q])*60));
      if(va&&t>2.5)V.forEach((v,k)=>{corre=Math.max(corre,Math.hypot(...v));const dv=Math.hypot(...v.map((x,q)=>x-va[k][q]));if(dv>peor.dv)peor={dv,t}});
      antes=P;va=V;
    }});
    assert.ok(peor.dv<.6,`${caso}: cambian ${peor.dv.toFixed(2)} m/s en un cuadro, a los ${((peor.t||0)-2.5).toFixed(2)} s`);
    assert.ok(corre<(fase==='habla'?1.8:.6),`${caso}: van a ${corre.toFixed(1)} m/s`);
  }
});

test('Hablando un minuto no se repite, y de medio cuerpo salen todos sus gestos: los amplios, más pegados a ella',async()=>{
  const {cuerpo}=await monta({toma:'medio',lente:{w:480,h:600,radios:['240px','240px','34px']}}), _=cuerpo._, todos=new Set();
  _.a_mano();
  const TEXTOS=['Tienes tres correos nuevos, y uno es del banco.','He mirado tu agenda de hoy: por la mañana hay una reunión y por la tarde queda libre, así que podrías terminar el informe.','¿Quieres que lo mande ya?'];
  for(const semilla of [14,27,40,53]){
    const a=_.semilla(semilla), dichas=[];
    let antes=null, s=semilla, hasta=0, nivel=0;
    const azar=()=>(s=(s*1103515245+12345)%2147483648)/2147483648;
    pasa(cuerpo,60,{mira(t,i){
      if(i%210===0)a.lee(TEXTOS[(i/210+semilla)%3]);
      if(t>hasta){hasta=t+.12+azar()*.12;nivel=azar()<.1?0:.35+azar()*.5}
      _.motor.estado('habla');_.motor.voz(nivel);
      const c=a.clip();if(c.papel==='frase'&&c.nombre!==antes)dichas.push(c.nombre.replace(/-i$/,''));antes=c.papel==='frase'?c.nombre:null;
    }});
    const veces=Math.max(...dichas.map(c=>dichas.filter(d=>d===c).length));
    assert.ok(dichas.length>=9&&new Set(dichas).size>=dichas.length*.75&&veces<3,`semilla ${semilla}: ${dichas.join(' ')}`);
    dichas.forEach(c=>todos.add(c));
  }
  assert.ok(todos.size>=16,`en cuatro minutos, ${todos.size} gestos distintos`);
});

test('Las manos son de la misma piel que la cara, también en alto: llevan su luz, y el cuello la de la cara',async()=>{
  const {mallas}=await monta(), [piel]=mallas.piel, mano=piel.geometry.attributes.mano, u=piel.material.uniforms;
  assert.ok(piel.material.defines.MANOS);
  const de=/Hand/, es=[0,0];
  for(let i=0;i<mano.count;i++){
    let peso=-1, hueso=0;for(let k=0;k<4;k++){const w=piel.geometry.attributes.skinWeight.getComponent(i,k);if(w>peso){peso=w;hueso=piel.geometry.attributes.skinIndex.getComponent(i,k)}}
    const suya=de.test(piel.skeleton.bones[hueso].name);es[+suya]++;
    assert.ok(suya?mano.getX(i)>.3:mano.getX(i)<.6,`el punto ${i}, de ${piel.skeleton.bones[hueso].name}: ${mano.getX(i)}`);
  }
  assert.ok(es[0]>100&&es[1]>1000);
  // La media de lo que recibe un punto, mire a donde mire (de frente a de lado): en la mano, más pareja que en la cara.
  const luz=v=>{let l=0;for(let i=0;i<50;i++)l+=v.x+(1-v.x)*Math.pow(Math.cos((i+.5)/50*Math.PI/2),v.y);return l/50*(1+v.z)/2};
  assert.ok(luz(u.luz_manos.value)>luz(u.luz.value)*1.12,`${luz(u.luz_manos.value).toFixed(2)} y ${luz(u.luz.value).toFixed(2)}`);
});

test('En los gestos nuevos nada se mete donde no debe: ni las manos una en otra o en la ropa, ni los pies en el suelo o uno en otro',async()=>{
  const {cuerpo,ve,T,mallas}=await monta({toma:'entero',lente:{w:224,h:400,radios:['112px']}}), _=cuerpo._;
  _.a_mano();_.semilla(7);
  const ropa=[...mallas.chaqueta,...mallas.pantalon], trozos={
    manoI:trozo(T,mallas.piel,/^LeftHand/),manoD:trozo(T,mallas.piel,/^RightHand/),mangaI:trozo(T,ropa,/^Left(ForeArm|Hand)/),mangaD:trozo(T,ropa,/^Right(ForeArm|Hand)/),
    tronco:trozo(T,ropa,/^(Hips|Spine|Neck|(Left|Right)(UpLeg|Leg|Foot))/),botaI:trozo(T,mallas.botas,/^Left/),botaD:trozo(T,mallas.botas,/^Right/)};
  const suelo=Math.min(...[...trozos.botaI.pon(),...trozos.botaD.pon()].map(p=>p[1]));
  const DEDOS=[['manoI','manoD'],['manoD','manoI'],['manoI','tronco'],['manoD','tronco'],['manoI','mangaD'],['manoD','mangaI'],['mangaI','tronco'],['mangaD','tronco']], PIES=[['botaI','botaD'],['botaD','botaI']];
  // Lo que se admite, en milímetros. Las mangas cuelgan pegadas a la chaqueta, como en cualquiera, y detrás de ella no se ve lo que se
  // apoyan; una mano se apoya en la otra al aplaudir, y en la cadera al bailar. Lo que no puede es atravesar nada.
  const MANGA={aplaude:16,baila:30,reverencia:18,gira:17}, MANO={aplaude:4,baila:3,reverencia:2,gira:2};
  const cuanto=(a,b,gesto)=>a.startsWith('bota')?2:a.startsWith('manga')?MANGA[gesto]:gesto==='baila'&&b==='tronco'?11:MANO[gesto];
  for(const [gesto,pares] of [['aplaude',DEDOS],['baila',[...DEDOS,...PIES]],['reverencia',DEDOS],['gira',[...DEDOS,...PIES]]]){
    let peor={mm:0,pasa:-Infinity}, bajo=Infinity, juntas=Infinity;
    const usa=[...new Set(pares.flat())];
    pasa(cuerpo,10,{hz:60,actos:[[.1,pide(gesto)]],mira(t,i){
      if(!_.animador().haciendo()||i%(gesto==='aplaude'?2:5))return;
      ve.escena.updateMatrixWorld(true);
      for(const n of usa)trozos[n].pon();
      for(const [a,b] of pares){const mm=mete(trozos[a],trozos[b]), de_mas=mm-cuanto(a,b,gesto);if(de_mas>peor.pasa)peor={mm,a,b,t,pasa:de_mas}}
      if(pares.length>DEDOS.length)for(const p of [...trozos.botaI,...trozos.botaD])bajo=Math.min(bajo,p[1]);
      if(gesto==='aplaude'){const x=c=>{let v=c==='manoI'?Infinity:-Infinity;for(const p of trozos[c])v=c==='manoI'?Math.min(v,p[0]):Math.max(v,p[0]);return v};juntas=Math.min(juntas,x('manoI')-x('manoD'))}
    }});
    assert.ok(peor.pasa<=0,`${gesto}: ${peor.a} se mete ${peor.mm.toFixed(1)} mm en ${peor.b} (a los ${(peor.t||0).toFixed(2)} s)`);
    if(bajo<Infinity)assert.ok(bajo>suelo-.006,`${gesto}: las suelas no atraviesan el suelo (${((suelo-bajo)*1000).toFixed(1)} mm)`);
    if(gesto==='aplaude')assert.ok(juntas<.012,`y al aplaudir las palmas llegan a tocarse (${(juntas*1000).toFixed(0)} mm)`);
  }
});
