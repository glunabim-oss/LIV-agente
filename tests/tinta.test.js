'use strict';
// node --test tests/tinta.test.js
// LIV como tinta de luz (ui/tinta.js), con una tarjeta gráfica y un reloj fingidos: que se note en qué anda, que se
// calme al callar, que baje el detalle si el PC va justo, y que no gaste cuando no se la ve.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const GUION=new vm.Script(fs.readFileSync(path.join(__dirname,'../ui/tinta.js'),'utf8'),{filename:'tinta.js'});

function monta({grafica=true,enlaza=true,calma=false}={}){
  const ve={pintados:0,fase:'espera',fuerza:0,clics:0,malos:0,u:{},contextos:0,puntos:''}, turnos=[], oyentes={};let ahora=0;
  const pon=(n,...v)=>{for(const x of v.flat())if(!Number.isFinite(x))ve.malos++;ve.u[n]=v.length>1?v:v[0]};
  const gl=()=>new Proxy({getProgramParameter:()=>enlaza,getUniformLocation:(_,n)=>n,createShader:c=>c,shaderSource:(c,s)=>{if(c==='FRAGMENT_SHADER')ve.puntos=s},
    uniform1f:pon,uniform2f:pon,uniform4f:pon,uniform3fv:pon,drawArrays(){ve.pintados++}},{get:(o,k)=>k in o?o[k]:/^[A-Z_0-9]+$/.test(k)?k:()=>({})});
  const lienzo={clientWidth:640,clientHeight:488,width:0,height:0,getContext:tipo=>{assert.equal(tipo,'webgl');ve.contextos++;return grafica?gl():null},addEventListener:(t,fn)=>{oyentes[t]=fn}};
  const document={hidden:false,body:{dataset:{color:'azul'}},getElementById:id=>id==='tinta'?lienzo:{click(){ve.clics++}}};
  const mundo={document,performance:{now:()=>ahora},matchMedia:()=>({matches:calma}),window:{devicePixelRatio:1},requestAnimationFrame:fn=>turnos.push(fn),
    LivCara:{fase:()=>ve.fase,fuerza:()=>ve.fuerza}};
  vm.createContext(mundo);GUION.runInContext(mundo);
  const L=vm.runInContext('LivTinta',mundo);
  const pasa=(ms,cada=20)=>{for(const fin=ahora+ms;ahora<fin;){ahora+=cada;for(const fn of turnos.splice(0))fn(ahora)}};
  return {L,ve,pasa,lienzo,document,oyentes,turnos};
}
const corre=v=>[...v.u.corre,...v.u.corre2];
const lejos=(a,b)=>Math.hypot(...a.map((n,i)=>n-b[i]));

test('Se nota en qué anda, y al callar se calma en un par de segundos',()=>{
  const {L,ve,pasa}=monta();L.pon(true);
  const estado=()=>['voz','oye','piensa'].map(n=>+ve.u[n].toFixed(1));
  const mueve=()=>{pasa(1500);const antes=corre(ve);pasa(500);return lejos(corre(ve),antes)};
  const espera=mueve();assert.deepEqual(estado(),[0,0,0]);
  ve.fase='oye';ve.fuerza=.7;mueve();assert.deepEqual(estado(),[0,1,0],'la voz de la persona no la agita');
  ve.fase='piensa';ve.fuerza=0;const piensa=mueve();assert.deepEqual(estado(),[0,0,1]);
  ve.fase='habla';ve.fuerza=.6;const habla=mueve();assert.ok(ve.u.voz>.7,String(ve.u.voz));
  ve.fase='espera';ve.fuerza=0;pasa(2000);assert.ok(ve.u.voz<.01&&ve.u.piensa<.01);
  assert.ok(piensa>espera*3&&habla>espera*3,[espera,piensa,habla].join());
  assert.equal(ve.malos,0);
});

test('Se distingue de un vistazo si habla o no: al hablar toma todo su color enseguida, lo mantiene entre palabra y palabra, y al callar lo pierde',()=>{
  const {L,ve,pasa}=monta();L.pon(true);pasa(1000);assert.equal(ve.u.animo,0);
  ve.fase='habla';ve.fuerza=.6;pasa(400);assert.ok(ve.u.animo>.9,String(ve.u.animo));
  ve.fuerza=0;pasa(700);assert.ok(ve.u.animo>.95&&ve.u.voz<.1,'una pausa no es callarse');
  ve.fase='espera';pasa(1500);assert.ok(ve.u.animo<.05,String(ve.u.animo));
  for(const fase of ['oye','piensa']){ve.fase=fase;pasa(3000);assert.ok(ve.u.animo>.3&&ve.u.animo<.7,fase+' '+ve.u.animo)}
});

test('La voz la agita, pero no la agranda: el tamaño de la mancha no depende de ella',()=>{
  const {ve}=monta();
  const masa=ve.puntos.split('\n').filter(l=>/float (masa|hay)=/.test(l)).join('');
  assert.ok(masa.includes('masa=')&&masa.includes('hay=')&&!masa.includes('voz'),masa);
});

test('Encendida todo el día no se aleja de su sitio, que es donde las cuentas de la gráfica son finas',()=>{
  const {L,ve,pasa}=monta();L.pon(true);ve.fase='habla';ve.fuerza=1;
  for(let i=0;i<40;i++){pasa(60000,50);assert.ok(corre(ve).every(n=>Math.abs(n)<=9.001)&&ve.u.fases.every(n=>Math.abs(n)<6.3),String(ve.u.fases))}
});

test('Si el PC va justo pinta con menos puntos, sin pasarse; si va bien, no toca nada',()=>{
  const {L,pasa,lienzo}=monta();L.pon(true);
  pasa(4000,16);assert.equal(L.detalle(),1);assert.deepEqual([lienzo.width,lienzo.height],[603,460],'nunca más puntos de los que hacen falta');
  pasa(3000,45);assert.ok(L.detalle()<1&&lienzo.height<460);
  pasa(30000,45);assert.equal(L.detalle(),.36);assert.ok(lienzo.height>150);
});

test('No gasta si no se la ve: quitada, con la ventana escondida o sin sitio',()=>{
  const {L,ve,pasa,lienzo,document,turnos}=monta();
  pasa(200);assert.equal(ve.pintados,0);
  L.pon(true);L.pon(true);pasa(200);assert.ok(ve.pintados>5);assert.equal(turnos.length,1,'un solo reloj, aunque se la ponga dos veces');
  let van=ve.pintados;document.hidden=true;pasa(200);assert.equal(ve.pintados,van);
  document.hidden=false;lienzo.clientWidth=0;pasa(200);assert.equal(ve.pintados,van);
  lienzo.clientWidth=640;L.pon(false);pasa(200);assert.deepEqual([ve.pintados,turnos.length],[van,0]);
});

test('Con menos movimiento, en espera está quieta, y se repinta si cambia de color',()=>{
  const {L,ve,pasa,document}=monta({calma:true});L.pon(true);pasa(400);
  assert.deepEqual([ve.pintados,L.destello()],[1,false]);const azul=[...ve.u.tonos];
  document.body.dataset.color='natural';pasa(400);assert.equal(ve.pintados,2);assert.notDeepEqual([...ve.u.tonos],azul);
  ve.fase='habla';ve.fuerza=.5;pasa(400);assert.ok(ve.pintados>5);
});

test('Al decir que sí se le enciende el centro, y un clic la calla',()=>{
  const {L,ve,pasa,oyentes,document}=monta();
  assert.equal(L.destello(),false);L.pon(true);assert.equal(L.destello(),true);
  pasa(100);assert.ok(ve.u.brillo>.7);pasa(4000);assert.ok(ve.u.brillo<.01);
  oyentes.click();assert.equal(ve.clics,1);assert.equal(document.body.dataset.tinta,'');
});

test('Si Windows le quita la gráfica espera, y sigue cuando se la devuelven; sin gráfica no se ofrece',()=>{
  const {L,ve,pasa,oyentes}=monta();L.pon(true);pasa(100);
  let parado=false;oyentes.webglcontextlost({preventDefault(){parado=true}});
  let van=ve.pintados;pasa(200);assert.deepEqual([parado,ve.pintados],[true,van]);
  oyentes.webglcontextrestored();pasa(200);assert.ok(ve.pintados>van);assert.equal(ve.contextos,2);
  for(const falla of [{grafica:false},{enlaza:false}]){
    const sin=monta(falla);sin.L.pon(true);
    assert.deepEqual([sin.L.hay(),sin.document.body.dataset.tinta,sin.turnos.length],[false,undefined,0]);
  }
});
