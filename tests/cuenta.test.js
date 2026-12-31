'use strict';
// node --test tests/cuenta.test.js
// La cuenta de un proyecto (ui/cuenta.js): en la tarjeta de un estado de pago y en la ficha del proyecto.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
function nodo(tag){
  const e={tag,className:'',hijos:[],_t:'',style:{},append(...x){e.hijos.push(...x.map(h=>typeof h==='string'?{textContent:h,hijos:[]}:h))},replaceChildren(...x){e.hijos=[];e._t='';e.append(...x)},setAttribute(){}};
  Object.defineProperty(e,'textContent',{get:()=>e._t+e.hijos.map(h=>h.textContent).join(' '),set:v=>{e._t=v;e.hijos=[]}});
  return e;
}
const relojes=[], L=vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../ui/cuenta.js'),'utf8')+'\n;LivCuenta',{document:{createElement:nodo},setTimeout:f=>relojes.push(f)});
const todos=(e,f)=>[...(f(e)?[e]:[]),...e.hijos.flatMap(h=>todos(h,f))], texto=l=>l.map(e=>e.textContent).join(' ');
const boton=(l,t)=>l.flatMap(e=>todos(e,x=>x.tag==='button'&&x.textContent===t))[0];
const C={id:'a',n:2,este:'$1.200.000',pct:'40 %',total:'$3.000.000',acumulado:'$2.100.000',lleva:'70 %',saldo:'$900.000',barra:[30,40],mal:[]};

test('La tarjeta dice qué cobro es, por dónde va y qué queda, con su barra a medida',()=>{
  const l=L.tarjeta(C,{});
  assert.match(texto(l),/N\.º 2 · \$1\.200\.000 40 %.*Pedido \$2\.100\.000 \(70 %\) de \$3\.000\.000 · quedan \$900\.000/s);
  assert.deepEqual([...l].flatMap(e=>todos(e,x=>/^hn-(antes|este)$/.test(x.className))).map(x=>x.style.width),['30%','40%']);
  assert.doesNotMatch(texto(l),/no dice lo mismo/);
  assert.equal(L.tarjeta(null,{}).length,0);
});
test('Si el documento no dice la cuenta, se ve; y quitarlo pide dos clics',()=>{
  let fuera=0;
  const l=L.tarjeta({...C,mal:['El saldo dice $1 y es $2.']},{quita:()=>fuera++});
  assert.match(texto(l),/El documento no dice lo mismo que la cuenta: El saldo dice \$1 y es \$2\./);
  boton(l,'No lo cobro').onclick();assert.equal(fuera,0);
  relojes.pop()();assert.ok(boton(l,'No lo cobro'),'si no se confirma, vuelve a como estaba');
  boton(l,'No lo cobro').onclick();boton(l,'¿Quitarlo de la cuenta?').onclick();assert.equal(fuera,1);
});
test('En el proyecto se ve cuáles constan pagados, y se dice con un clic',()=>{
  const hecho=[], m=Object.fromEntries(['pagado','falta','recuerda'].map(n=>[n,id=>hecho.push(n+' '+id)]));
  const base={concepto:'',pct:'',monto:'$1',fecha:'',archivo:''}, c={total:'$3',acumulado:'$2',lleva:'70 %',saldo:'$1',pagado:'$1',barra:[30,40],
    pagos:[{...base,id:'c',n:3,avisa:true,hace:20,pagado:''},{...base,id:'b',n:2,avisa:true,hace:'',pagado:'Pagado, según Monday',mio:true},{...base,id:'a',n:1,avisa:false,hace:'',pagado:''}]};
  const l=L.ficha(c,m);
  assert.match(texto(l),/Pagado \$1 Queda por pedir.*N\.º 3 · \$1.*No me consta pagado, y van 20 días.*N\.º 2 · \$1.*Pagado, según Monday/s);
  assert.equal((texto(l).match(/No me consta/g)||[]).length,1,'de uno hecho antes de LIV no se dice que falte');
  boton(l,'Ya me lo pagaron').onclick();boton(l,'Todavía no').onclick();boton(l,'Recordárselo').onclick();
  assert.deepEqual(hecho,['pagado c','falta b','recuerda c']);
});
test('El aviso: cada uno con lo que se puede hacer, y al darlo por pagado se queda dicho',async()=>{
  const hecho=[], malo='<img src=x>', x={mas:2,porcobrar:[{k:'1:a',n:2,proyecto:malo,cuanto:'$1.200.000',concepto:'Entrega',dias:20,mandado:true,a:'Ana Ruiz',monday:'En Monday está «Pendiente».',obra:4},
    {k:'1:b',n:1,proyecto:'Loteo',cuanto:'$5',concepto:'',dias:1,mandado:false,a:'',monday:'',obra:0}]};
  let cae=false;
  const l=[L.aviso(x,{pide:async d=>{if(cae)throw Error('CUENTA_NADA: Ese ya no está.');hecho.push(d.hace+' '+d.k);return {dice:'Apuntado.'}},correo:async k=>hecho.push('correo '+k),ve:r=>hecho.push('ve '+r.obra),quita:()=>hecho.push('quita'),ajusta(){}})];
  assert.match(texto(l),/<img src=x>.*N\.º 2 · Entrega · se lo mandaste a Ana Ruiz hace 20 días.*Pendiente.*lo hiciste hace 1 día.*y 2 más/s);
  boton(l,'Escribirle un recordatorio').onclick();boton(l,'Ver proyecto').onclick();boton(l,'Ver documento').onclick();
  cae=true;await boton(l,'Ya me lo pagaron').onclick();assert.match(texto(l),/ Ese ya no está\./);assert.doesNotMatch(texto(l),/CUENTA_NADA/);
  cae=false;await boton(l,'Ya me lo pagaron').onclick();
  assert.deepEqual(hecho,['correo 1:a','ve 4','abre 1:a','pagado 1:a']);assert.match(texto(l),/Apuntado\./);
  await boton(l,'Ya me lo pagaron').onclick();boton(l,'Visto').onclick();assert.equal(hecho.at(-1),'quita');
});
test('En el proyecto salen todos; cada uno se abre y solo se quita el último',()=>{
  const hecho=[], c={total:'$3.000.000',acumulado:'$2.100.000',lleva:'70 %',saldo:'$900.000',barra:[70,0],
    pagos:[{id:'b',n:2,concepto:'<img src=x>',pct:'40 %',monto:'$1.200.000',fecha:'hoy',archivo:'EP-02.docx'},{id:'a',n:1,concepto:'',pct:'30 %',monto:'$900.000',fecha:'',archivo:''}]};
  const l=L.ficha(c,{abre:id=>hecho.push(['abre',id]),quita:id=>hecho.push(['quita',id])});
  assert.match(texto(l),/Honorarios \$3\.000\.000.*Queda por pedir \$900\.000.*N\.º 2.*<img src=x>.*N\.º 1/s);
  assert.equal([...l].flatMap(e=>todos(e,x=>x.tag==='button'&&/^(Abrir|Quitar)$/.test(x.textContent))).length,2);
  boton(l,'Abrir').onclick();boton(l,'Quitar').onclick();boton(l,'¿Seguro?').onclick();
  assert.deepEqual(hecho,[['abre','b'],['quita','b']]);
  assert.match(texto(L.ficha({...c,pagos:[]},{})),/Ninguno todavía/);
  assert.equal(L.ficha(null,{}).length,0);
});
