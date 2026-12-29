'use strict';
// node --test tests/maqueta.test.js
// La vista previa de un modelo (ui/maqueta.js): qué se enseña, que nada se pone sin el clic, y las cuentas del 3D.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const espera=(ms=5)=>new Promise(r=>setTimeout(r,ms));
function nodo(tag){
  const e={tag,className:'',hijos:[],attrs:{},_t:'',isConnected:true,append(...x){e.hijos.push(...x)},replaceChildren(...x){e.hijos=[...x]},setAttribute(k,v){e.attrs[k]=v},
    addEventListener(){},getContext:()=>null,remove(){e.fuera=true},focus(){},showModal(){e.abierto=true},close(){e.abierto=false}};
  Object.defineProperty(e,'textContent',{get:()=>e._t+e.hijos.map(h=>h.textContent).join(' '),set:v=>{e._t=v}});
  Object.defineProperty(e,'children',{get:()=>e.hijos});
  Object.defineProperty(e,'firstChild',{get:()=>e.hijos[0]});
  return e;
}
const M=vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../ui/maqueta.js'),'utf8')+'\n;LivMaqueta',
  {document:{createElement:nodo,getElementById:()=>nodo('div')},window:{},setTimeout,Math,atob,Uint8Array,Int8Array,Float32Array,requestAnimationFrame:f=>setTimeout(f,0),performance});
const todos=(e,tag)=>[...(e.tag===tag?[e]:[]),...e.hijos.flatMap(h=>todos(h,tag))];
const boton=(e,t)=>todos(e,'button').find(b=>b.textContent===t);
const BIEN={id:'m_1',chat:'t_1',boceto:'b12',nombre:'Caldera mural',medidas:'450 × 345 × 763.5',aparte:true,revisado:true,vale:true,pegas:[],usd:1.234,como:'quieta',guardada:true,modelo:'',abiertas:''};
const manos=(mas={})=>{const m={hecho:[],malla:async()=>({}),imagen:async()=>'blob:x',lee:async()=>BIEN,pon:async o=>{m.hecho.push(['pon',o]);return {...BIEN,como:'puesta',modelo:'Sala'}},
  esta:async()=>{m.hecho.push(['esta']);return {...BIEN,como:'puesta'}},quita:async()=>m.hecho.push(['quita']),cambia:t=>m.hecho.push(['cambia',t]),puesta:()=>m.hecho.push(['puesta']),...mas};return m};

test('Un modelo preparado: su dibujo, sus medidas, lo que costó, y nada se pone sin pulsar',async()=>{
  const m=manos(), t=M.tarjeta(BIEN,m);
  await espera();
  assert.equal(todos(t,'img')[0].src,'blob:x','sin 3D se ve el dibujo plano');
  assert.match(t.textContent,/Caldera mural.*450 × 345 × 763,5 mm.*Claude: 1,23 \$.*Revisado: se parece.*Todavía no está en SketchUp/s);
  assert.deepEqual([m.hecho,t.maqueta.como],[[],'quieta']);
  await boton(t,'Ponerlo en SketchUp').onclick();
  assert.deepEqual(m.hecho,[['pon',false],['puesta']]);
  assert.match(t.textContent,/Puesto en «Sala»/);
  assert.deepEqual([boton(t,'Ponerlo en SketchUp'),t.maqueta.como],[undefined,'puesta'],'dos clics lo pondrían dos veces');
});
test('Puesto en un modelo nuevo, o con piezas sin cerrar, se dice',()=>{
  assert.match(M.tarjeta({...BIEN,como:'puesta',nuevo:true,modelo:'Caldera'},manos()).textContent,/modelo nuevo, «Caldera».*Ctrl\+S/);
  assert.match(M.tarjeta({...BIEN,como:'puesta',modelo:'Sala',abiertas:'chapa de fondo'},manos()).textContent,/Está entero.*no ha cerrado como sólido: chapa de fondo\./);
});
test('Si no se puede poner se dice por qué, y se puede volver a probar',async()=>{
  const t=M.tarjeta(BIEN,manos({pon:async()=>{throw Error('Abre un modelo en SketchUp. [PROGRAMA_CERRADO]')}}));
  await boton(t,'Ponerlo en SketchUp').onclick();
  assert.match(t.textContent,/Abre un modelo en SketchUp\.(?! \[)/);
  assert.ok(!boton(t,'Ponerlo en SketchUp').disabled);
});
test('Si no se sabe si llegó a ponerse, no se ofrece ponerlo sin más: primero hay que mirarlo',async()=>{
  const m=manos({pon:async()=>{throw Error('SketchUp no contesta.')},lee:async()=>({...BIEN,como:'duda'})}), t=M.tarjeta(BIEN,m);
  await boton(t,'Ponerlo en SketchUp').onclick();
  assert.match(t.textContent,/No sé si ha llegado a ponerse/);
  assert.deepEqual([boton(t,'Ponerlo en SketchUp'),boton(t,'Cerrar')],[undefined,undefined]);
  await boton(t,'Ya está puesto').onclick();
  assert.deepEqual([m.hecho,t.maqueta.como],[[['esta']],'puesta']);
  const otra=manos(), u=M.tarjeta({...BIEN,como:'duda'},otra);
  await boton(u,'No está: ponerlo').onclick();
  assert.deepEqual(otra.hecho[0],['pon',true]);
});
test('Con pegas o sin revisar no se dice que está bien, y lo que dibuja en el chat no lleva revisión',()=>{
  const pegas=M.tarjeta({...BIEN,vale:false,pegas:['El frontal es plano','<b>Falta</b> el mando']},manos());
  assert.match(pegas.textContent,/aún le ve pegas/);
  assert.deepEqual(todos(pegas,'li').map(l=>l.textContent),['El frontal es plano','<b>Falta</b> el mando']);
  assert.match(M.tarjeta({...BIEN,vale:false,revisado:false},manos()).textContent,/Sin revisar/);
  assert.doesNotMatch(M.tarjeta({...BIEN,aparte:false,vale:false,revisado:false},manos()).textContent,/revisa/i);
  assert.match(M.tarjeta({...BIEN,guardada:false},manos()).textContent,/si cierras LIV se pierde/);
});
test('Cambiarle algo deja la frase empezada con el número del boceto',()=>{
  const m=manos();
  boton(M.tarjeta(BIEN,m),'Cambiarle algo').onclick();
  assert.match(m.hecho[0][1],/«Caldera mural» \(boceto b12\) cámbiale $/);
});

test('Las medidas de la ficha se ven con su resultado; las que no cuadran, abiertas y las primeras',()=>{
  const c=(que,mm,hay,bien,de='')=>({que,mm,hay,bien,de});
  const bien=M.tarjeta({...BIEN,cotas:[c('Ancho',450,450,true,'manual, p. 12'),c('Alto',763,763.5,true)],avisos:[]},manos());
  assert.match(bien.textContent,/Las 2 medidas de la ficha cuadran/);assert.match(bien.textContent,/Ancho 450 mm manual, p\. 12/);
  assert.equal(todos(bien,'details')[0].open,false);
  const mal=M.tarjeta({...BIEN,cotas:[c('Ancho',450,450,true),c('Fondo',345,365,false,'p. 12')]},manos()), d=todos(mal,'details')[0];
  assert.equal(d.open,true);assert.match(d.textContent,/Una medida no cuadra con la ficha.*Fondo 365 mm la ficha dice 345 mm · p\. 12.*Ancho/s);
  assert.equal(todos(M.tarjeta(BIEN,manos()),'details').length,0,'una de antes no las lleva');
});
test('Lo raro al juntar las piezas se dice sin adornos, como texto',()=>{
  const t=M.tarjeta({...BIEN,avisos:['«<b>logo</b>» no toca el resto.']},manos());
  assert.match(t.textContent,/Un detalle que mirar/);assert.deepEqual(todos(t,'li').map(l=>l.textContent),['«<b>logo</b>» no toca el resto.']);
});

// ───── Las cuentas ─────
const {ejes,mitad,camara,pieza,abre,cotas}=M.cuentas;
const cerca=(a,b,x=1e-6)=>Math.abs(a-b)<x;
test('De frente se ve el ancho a lo ancho y el alto a lo alto, con el frente hacia quien mira',()=>{
  const e=ejes(0,0);
  assert.deepEqual([e.der,e.sube,e.hacia].map(v=>[...v].map(n=>Math.round(n)+0)),[[1,0,0],[0,0,1],[0,-1,0]]);
  const lado=ejes(Math.PI/2,0);assert.ok(cerca(lado.hacia[0],1)&&cerca(lado.der[1],1));
  const arriba=ejes(0,Math.PI/2);assert.ok(cerca(arriba.hacia[2],1)&&cerca(arriba.sube[1],1),'desde arriba, el fondo queda hacia arriba');
});
test('El modelo cabe entero desde cualquier lado, por ancho o por alto que sea',()=>{
  for(const m of [[450,404,1018],[4000,80,200],[20,20,3000]])for(const [giro,alto,fov] of [[.62,.36,.38],[0,0,.02],[Math.PI/2,0,.02],[0,Math.PI/2,.02],[-2.4,-.7,.38]]){
    const v={giro,alto,fov,mira:[0,0,0]};v.mitad=mitad(m,v,1.9,260);
    const cam=camara(v,m,1.9);
    for(const x of [-.5,.5])for(const y of [-.5,.5])for(const z of [-.5,.5]){const p=cam.en([x*m[0],y*m[1],z*m[2]]);assert.ok(p[0]>.02&&p[0]<.98&&p[1]>.02&&p[1]<.98,JSON.stringify([m,giro,[...p]]))}
  }
});
test('La matriz de la gráfica y la cuenta de las medidas llevan al mismo sitio',()=>{
  const m=[450,404,1018],v={giro:.7,alto:.3,fov:.38,mira:[20,-5,60]};v.mitad=mitad(m,v,1.6,300);
  const c=camara(v,m,1.6),p=[120,-202,310],g=[0,1,2,3].map(f=>c.matriz[f]*p[0]+c.matriz[4+f]*p[1]+c.matriz[8+f]*p[2]+c.matriz[12+f]),q=c.en(p);
  assert.ok(cerca((g[0]/g[3]+1)/2,q[0],1e-4)&&cerca((1-g[1]/g[3])/2,q[1],1e-4));
  assert.ok(Math.abs(g[2]/g[3])<1,'y no lo corta por delante ni por detrás');
});
test('Al pulsar se acierta con la pieza de delante, no con la que tapa',()=>{
  const plano=(y,n)=>[-50,y,-50,50,y,-50,0,y,50], g={puntos:new Float32Array([...plano(100),...plano(-100)]),trozos:[[0,0,3],[1,3,6]],medidas:[100,200,100]};
  const v={giro:0,alto:0,fov:.38,mira:[0,0,0]};v.mitad=mitad(g.medidas,v,1,300);
  assert.equal(pieza(g,camara(v,g.medidas,1),v,0,0),1,'el frente da a -y');
  const w={...v,giro:Math.PI};assert.equal(pieza(g,camara(w,g.medidas,1),w,0,0),0,'por detrás, la otra');
  assert.equal(pieza(g,camara(v,g.medidas,1),v,.95,.95),-1);
});
test('Las tres medidas se acotan por donde se ven, y cada una dice la suya',()=>{
  const g={medidas:[450,404,1018]},v={giro:.62,alto:.36,fov:.38,mira:[0,0,0],mitad:900},c=cotas(g,camara(v,g.medidas,1.8),v);
  assert.deepEqual([...c].map(x=>x[2]),[450,404,1018]);
  for(const [p,q,mide] of c)assert.ok(cerca(Math.hypot(...p.map((a,i)=>a-q[i])),mide));
  assert.equal(c[0][0][1],-202,'el ancho, delante');
});
test('La geometría viaja compacta y llega igual',()=>{
  const de=a=>Buffer.from(a.buffer).toString('base64'), g=abre({nombres:['a'],puntos:de(new Float32Array([1.5,-2,3])),normales:de(new Int8Array([0,127,-127,0])),colores:de(new Uint8Array([1,2,3,255])),rayas:de(new Float32Array([])),tintas:de(new Uint8Array([]))});
  assert.deepEqual([[...g.puntos],[...g.normales],[...g.colores]],[[1.5,-2,3],[0,127,-127,0],[1,2,3,255]]);
});
