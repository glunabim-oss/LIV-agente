// Un turno que se pierde de vista: que se dice, y cuando se puede ofrecer repetirlo.
const test=require('node:test'),assert=require('node:assert'),fs=require('fs'),path=require('path'),vm=require('vm');
const FUENTE=fs.readFileSync(path.join(__dirname,'..','ui','sesion.js'),'utf8');
// `dice`: lo que contesta LIV cada vez que se le pregunta. La ventana conoce a la LIV «a».
async function pierde(dice,{visto=false}={}){
  const L=vm.runInNewContext(FUENTE+';LivSesion',{setTimeout,Error});L.casa('a');
  let n=0;const pasado=[], pide=[], s=L.crea({pasa:ev=>pasado.push(ev.t),espera:async()=>{},dame:async(ruta,c)=>{pide.push({...c});const d=dice[Math.min(n++,dice.length-1)];return typeof d==='function'?d():d}});
  s.empieza();
  if(visto)s.recibe({turno:'v1',sec:1,t:'accion',ve:'registrar el pago',ok:true});
  try{await s.sigue();return {dijo:'',veces:n,pasado,pide,s}}catch(e){return {dijo:e.message,veces:n,pasado,pide,s}}
}
const NO_SE=/no sé hasta dónde llegó.*Mira cómo quedó antes/, NO_EMPEZO=/no llegó a empezar\. Pídemelo otra vez/;

test('Un turno que se vio empezar y ya no está nunca se da por no hecho',async()=>{
  for(const [que,liv,turno] of [['LIV se ha reiniciado','b',null],['la misma, y vino otro turno detrás','a',{id:'v2',eventos:[],marcha:true}],['no dice cuál es',undefined,null]]){
    const {dijo}=await pierde([{liv,turno}],{visto:true});
    assert.match(dijo,NO_SE,que);assert.doesNotMatch(dijo,/no llegó|Pídemelo/,que);
  }
});

test('Lo que consta de ese turno en los planos se dice, y del resto que no se sabe',async()=>{
  const {dijo}=await pierde([{liv:'b',turno:null,consta:['Limpiar el plano, en «Planta.dwg»: Hecho y comprobado.']}],{visto:true});
  assert.match(dijo,/Lo que consta en tus planos: Limpiar el plano, en «Planta\.dwg»: Hecho y comprobado\. De lo demás no lo sé/);
});

test('Solo se ofrece repetir si LIV dice que esa petición no se hará nunca',async()=>{
  let r=await pierde([{liv:'a',turno:null,fue:'no'}]);
  assert.match(r.dijo,NO_EMPEZO);assert.equal(r.veces,1);
  r=await pierde([{liv:'b',turno:null,fue:'no'}]);
  assert.match(r.dijo,NO_SE,'otra LIV no sabe lo que hizo la de antes');
  r=await pierde([{liv:'a',turno:{id:'v0',eventos:[],marcha:false}}]);
  assert.match(r.dijo,NO_SE,'no ver el turno no es que no empezara');
});

test('Se pregunta por el nombre de la petición, que es distinto cada vez',async()=>{
  const r=await pierde([{liv:'a',turno:null,fue:'no'}]), uno=r.s.pedido();
  assert.deepEqual(r.pide,[{turno:'',sec:0,pedido:uno}]);
  r.s.empieza();
  assert.ok(uno.length>=12&&r.s.pedido()!==uno);
});

test('Si la ha recibido y aún no ha empezado, se espera; en cuanto dice qué turno es, se sigue',async()=>{
  const r=await pierde([{liv:'a',turno:null,fue:'llega'},{liv:'a',turno:null,fue:'llega'},
    {liv:'a',fue:'v1',turno:{id:'v1',marcha:false,eventos:[{turno:'v1',sec:1,t:'accion'},{turno:'v1',sec:2,t:'fin'}]}}]);
  assert.deepEqual([r.dijo,[...r.pasado],r.veces],['',['accion','fin'],3]);
  const n=await pierde([{liv:'a',turno:null,fue:'llega'}]);
  assert.match(n.dijo,NO_SE,'si no se aclara, no se da por no hecho');
});

test('Si ya acabó y vino otro detrás, se dice lo que consta y no se confunde con el otro',async()=>{
  const r=await pierde([{liv:'a',fue:'v1',turno:{id:'v2',eventos:[],marcha:true},consta:['Limpiar el plano: Hecho.']}]);
  assert.match(r.dijo,/Lo que consta en tus planos: Limpiar el plano/);
});
