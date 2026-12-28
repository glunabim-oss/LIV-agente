'use strict';
// node --test tests/red.test.js
// LIV como una red de luz (ui/red.js), con un lienzo y un reloj fingidos: que la forma esté bien unida, que se note
// en qué anda, y que no gaste cuando no se la ve.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const GUION=new vm.Script(fs.readFileSync(path.join(__dirname,'../ui/red.js'),'utf8'),{filename:'red.js'});

function monta({pincel=true,calma=false}={}){
  const ve={pintados:0,fase:'espera',fuerza:0,clics:0,malos:0}, turnos=[], oyentes={};let ahora=0;
  const num=(...n)=>{for(const v of n)if(typeof v==='number'&&!Number.isFinite(v))ve.malos++};
  const tela=()=>({createRadialGradient:()=>({addColorStop(){}}),createLinearGradient:(...n)=>(num(...n),{addColorStop(){}}),fillRect(){},clearRect(){ve.pintados++},
    beginPath(){},moveTo:num,lineTo:num,stroke(){},arc:num,fill(){},drawImage:(_,...n)=>num(...n)});
  const lienzo={clientWidth:400,clientHeight:400,width:0,height:0,getContext:()=>pincel?tela():null,addEventListener:(t,fn)=>{oyentes[t]=fn}};
  const document={hidden:false,body:{dataset:{color:'azul'}},createElement:()=>({getContext:tela}),getElementById:id=>id==='red'?lienzo:{click(){ve.clics++}}};
  const mundo={document,performance:{now:()=>ahora},matchMedia:()=>({matches:calma}),window:{devicePixelRatio:1},requestAnimationFrame:fn=>turnos.push(fn),
    LivCara:{fase:()=>ve.fase,fuerza:()=>ve.fuerza}};
  vm.createContext(mundo);GUION.runInContext(mundo);
  const R=vm.runInContext('LivRed',mundo);
  const pasa=ms=>{let suma=0,n=0;for(const fin=ahora+ms;ahora<fin;){ahora+=20;for(const fn of turnos.splice(0))fn(ahora);suma+=R.cuantas();n++}return suma/n};
  return {R,ve,pasa,lienzo,document,oyentes,turnos};
}

test('La cúpula está entera: cada nudo unido a los suyos, y desde cualquiera se llega a todos',()=>{
  const {R}=monta();R.pon(true);
  const {nudos,lados,fuera}=R.forma();
  assert.deepEqual([fuera,nudos.length,lados.length],[92,104,312],'270 lados fuera, 30 dentro y 12 radios');
  const vistos=new Set([0]);for(const i of vistos)for(const j of nudos[i].junto)vistos.add(j);
  assert.equal(vistos.size,nudos.length);
  for(const n of nudos.slice(0,fuera))assert.ok(Math.abs(Math.hypot(n.x,n.y,n.z)-1)<1e-9);
});

test('Se nota en qué anda: en espera casi nada, pensando y hablando mucho, y al callar se apaga',()=>{
  const {R,ve,pasa}=monta();R.pon(true);
  const espera=pasa(6000);
  ve.fase='piensa';pasa(1500);const piensa=pasa(4000);
  ve.fase='habla';ve.fuerza=.6;pasa(1500);const habla=pasa(4000);
  ve.fase='espera';ve.fuerza=0;pasa(6000);const calla=pasa(4000);
  assert.ok(piensa>espera*3&&habla>espera*1.5&&calla<habla,[espera,piensa,habla,calla].join());
  assert.equal(ve.malos,0,'nada se pinta en un sitio imposible');
});

test('Al hablar lanza ondas de luz con cada golpe de voz, también si es floja, y no cambia de tamaño en nada de lo que hace',()=>{
  const {R,ve,pasa}=monta();R.pon(true);
  const ancho=()=>{let m=0;for(let i=0;i<60;i++){pasa(20);m=Math.max(m,...R.forma().nudos.map(n=>Math.hypot(n.X-200,n.Y-200)))}return m};
  const van=[ancho()];assert.equal(R.ondas(),0);
  for(const [fase,fuerza] of [['oye',.6],['piensa',0],['habla',.9],['habla',.12]]){
    ve.fase=fase;ve.fuerza=fuerza;pasa(1200);van.push(ancho());
    assert.equal(R.ondas()>0,fase==='habla',fase+' '+fuerza);
  }
  assert.ok(Math.max(...van)/Math.min(...van)<1.02,van.join());
  ve.fase='espera';ve.fuerza=0;pasa(2500);assert.equal(R.ondas(),0,'al callar se apagan');
});

test('No gasta si no se la ve: quitada, con la ventana escondida o sin sitio',()=>{
  const {R,ve,pasa,lienzo,document,turnos}=monta();
  pasa(200);assert.equal(ve.pintados,0);
  R.pon(true);R.pon(true);pasa(200);assert.ok(ve.pintados>5);assert.equal(turnos.length,1,'un solo reloj, aunque se la ponga dos veces');
  let van=ve.pintados;document.hidden=true;pasa(200);assert.equal(ve.pintados,van);
  document.hidden=false;lienzo.clientWidth=0;pasa(200);assert.equal(ve.pintados,van);
  lienzo.clientWidth=400;R.pon(false);pasa(200);assert.deepEqual([ve.pintados,turnos.length],[van,0]);
});

test('Con menos movimiento, en espera está quieta, y se repinta si cambia de color',()=>{
  const {R,ve,pasa,document}=monta({calma:true});R.pon(true);pasa(400);
  assert.deepEqual([ve.pintados,R.destello()],[1,false]);
  document.body.dataset.color='natural';pasa(400);assert.equal(ve.pintados,2);
  ve.fase='habla';ve.fuerza=.5;pasa(400);assert.ok(ve.pintados>5);
});

test('Al decir que sí se enciende, un clic la calla, y sin lienzo no se ofrece',()=>{
  const {R,ve,pasa,oyentes,document}=monta();
  assert.equal(R.destello(),false);R.pon(true);assert.equal(R.destello(),true);assert.ok(R.cuantas()>=20);pasa(100);
  oyentes.click();assert.equal(ve.clics,1);assert.equal(document.body.dataset.red,'');
  const sin=monta({pincel:false});sin.R.pon(true);assert.deepEqual([sin.R.hay(),sin.document.body.dataset.red,sin.turnos.length],[false,undefined,0]);
});
