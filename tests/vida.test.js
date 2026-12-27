'use strict';
// node --test tests/vida.test.js
// Que LIV no esté tiesa. Por debajo de todo lo que hace van capturas de una persona (ui/movimientos.*), y aquí se
// mira lo que eso ha de dar, con el esqueleto del modelo de verdad: que en espera no se quede como una estatua ni haga
// siempre lo mismo, que pase de una cosa a otra sin tirones, que los pies no patinen, que al hablar las manos vayan
// con la voz, que lo que se le pide lo haga mirándote; y que sin las capturas siga funcionando.
// Lo que necesita la malla (lo que se mete una mano en la ropa, lo que abre la boca) está en cuerpo.test.js.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const E=require('./esqueleto.js');

const UI=path.join(__dirname,'../ui');
const G=vm.runInNewContext(fs.readFileSync(path.join(UI,'gestos.js'),'utf8')+';LivGestos',{Math,console});
const {reposo}=E.lee(path.join(UI,'liv.glb'));
const H=Object.fromEntries(reposo.map(h=>[h.nombre,h]));
const JSON_=fs.existsSync(path.join(UI,'movimientos.json'))?JSON.parse(fs.readFileSync(path.join(UI,'movimientos.json'),'utf8')):null;
const BIN=JSON_?fs.readFileSync(path.join(UI,'movimientos.bin')):null;
const M=G.movimientos?G.movimientos(JSON_,BIN):null;
const azar=semilla=>{let s=semilla>>>0||1;return()=>{s=(s*1103515245+12345)%2147483648;return s/2147483648}};
const crea=(semilla=7,opciones={})=>G.crea(reposo,{azar:azar(semilla),movimientos:M,...opciones});
const TALLA=crea(1).medidas().talla;
// Una voz creíble: sílabas, y de vez en cuando una pausa corta.
const voz=semilla=>{const a=azar(semilla);let hasta=0,v=0,calla=false;return t=>{if(t>hasta){calla=!calla&&a()<.12;hasta=t+(calla?.25+a()*.5:.14+a()*.1);v=calla?0:.35+a()*.5}return v}};
const QUE=['Hips','Spine2','Head','LeftHand','RightHand','LeftForeArm','RightForeArm'];

// Pasa `segundos`; `guion`, [[t, fase]...]; `actos`, [[t, a=>...]]. Devuelve de cada cuadro dónde está cada hueso, y qué captura suena.
function corre(a,segundos,{guion=[],actos=[],hz=60,entrada={},voces=voz(5),mira=null}={}){
  const g=guion.slice(), q=actos.slice(), serie=[];
  let fase='espera';
  for(let i=0,t=0;t<segundos-1e-9;i++,t+=1/hz){
    while(g.length&&g[0][0]<=t+1e-9)fase=g.shift()[1];
    while(q.length&&q[0][0]<=t+1e-9)q.shift()[1](a);
    const s=a.paso(1/hz,{encuadre:1,...entrada,fase,voz:fase==='habla'?voces(t):0}), P=E.coloca(reposo,s), clip=a.clip?a.clip():null;
    serie.push({t:t+1/hz,fase,sitio:P.sitio,mundo:P.mundo,clip:clip&&clip.nombre,papel:clip&&clip.papel,haciendo:a.haciendo()});
    if(mira)mira(s,t+1/hz,i,P);
  }
  return serie;
}
const abarca=(serie,hueso,eje)=>{const v=serie.map(s=>s.sitio[hueso][eje]);return (Math.max(...v)-Math.min(...v))/TALLA*100};      // cm
const sin_seguidos=l=>l.filter((x,i)=>x!==l[i-1]);
const CICLO=[[.5,'habla'],[9,'oye'],[13,'piensa'],[19,'habla'],[27,'espera'],[33,'oye'],[35,'habla'],[36.2,'espera'],[37,'piensa'],[38.1,'habla'],[44,'oye']];

test('En espera está viva: carga el peso de una pierna a otra, el tronco la acompaña, y nunca se queda como una estatua',()=>{
  for(const semilla of [3,8,21]){
    const serie=corre(crea(semilla),45,{hz:30}).slice(30), caso=`semilla ${semilla}`;
    assert.ok(abarca(serie,'Hips',0)>2.5,`${caso}: la cadera va de un lado a otro ${abarca(serie,'Hips',0).toFixed(1)} cm`);
    assert.ok(abarca(serie,'Spine2',0)>1.8,`${caso}: y el pecho ${abarca(serie,'Spine2',0).toFixed(1)} cm`);
    // En dos segundos cualesquiera se le mueve algo que se ve: la cabeza, el pecho o una mano, medio centímetro.
    let quieta=Infinity, cuando=0;
    for(let i=0;i+60<serie.length;i+=10){
      const r=serie.slice(i,i+60), mas=Math.max(...['Head','Spine2','LeftHand','RightHand'].map(n=>Math.max(abarca(r,n,0),abarca(r,n,2))));
      if(mas<quieta){quieta=mas;cuando=r[0].t}
    }
    assert.ok(quieta>.3,`${caso}: hacia el segundo ${cuando.toFixed(0)} se mueve solo ${quieta.toFixed(2)} cm en dos segundos`);
    // Y no es simétrica, como un muñeco: ni la cadera a plomo ni los dos brazos iguales.
    const centro=(H.LeftArm.sitio[0]+H.RightArm.sitio[0])/2;
    const espejo=serie.map(s=>{const i=s.sitio.LeftHand, d=s.sitio.RightHand;return Math.hypot(i[0]-centro+(d[0]-centro),i[1]-d[1],i[2]-d[2])/TALLA*100});
    assert.ok(espejo.reduce((a,b)=>a+b,0)/espejo.length>1.5,`${caso}: los dos brazos no cuelgan igual`);
  }
});

test('Nada se repite igual: ni un tramo de reposo detrás de sí mismo, ni la misma frase con las manos dos veces seguidas',()=>{
  for(const semilla of [2,14]){
    const quieta=sin_seguidos(corre(crea(semilla),200,{hz:20}).map(s=>s.clip)), habla=[];
    let antes='';
    corre(crea(semilla),90,{hz:30,guion:[[.5,'habla']],voces:voz(semilla),mira:()=>0}).forEach(s=>{if(s.papel==='frase'&&s.clip!==antes)habla.push(s.clip);antes=s.papel==='frase'?s.clip:antes});
    assert.ok(new Set(quieta).size>=4,`semilla ${semilla}: en espera, ${[...new Set(quieta)]}`);
    assert.ok(quieta.length>=7,'y va cambiando');
    assert.ok(habla.length>=9,`semilla ${semilla}: en minuto y medio hablando, ${habla.length} frases`);
    // (la misma, hecha con la otra mano, sigue siendo la misma: "-i")
    const gestos=habla.map(c=>c.replace(/-i$/,''));
    assert.ok(new Set(gestos).size>=9,`semilla ${semilla}: y de ${new Set(gestos).size} clases`);
    gestos.forEach((c,i)=>assert.ok(!gestos.slice(Math.max(0,i-5),i).includes(c),`semilla ${semilla}: ${c}, otra vez enseguida`));
  }
  // Y dos veces lo mismo no es dos veces igual: otra semilla, otra manera de estar.
  const [a,b]=[4,5].map(s=>corre(crea(s),20,{hz:20}));
  assert.ok(Math.max(...a.map((s,i)=>E.largo(E.resta(s.sitio.Head,b[i].sitio.Head))))>.01*TALLA);
});

test('De una cosa a otra, sin tirones, a 30 y a 60 cuadros por segundo: nada cambia de velocidad de golpe',()=>{
  for(const hz of [30,60])for(const [caso,guion,actos] of [
    ['su ciclo',CICLO,[]],
    ['con gestos pedidos a mitad de lo que sea',CICLO,[[3.3,a=>a.pide('saluda')],[14.6,a=>a.pide('aplaude')],[22,a=>a.pide('senala_izquierda')],[29,a=>a.pide('pulgar')],[38.4,a=>a.pide('encoge')]]],
  ])for(const semilla of [7,12]){
    let antes=null, va=null, peor={dv:0};
    corre(crea(semilla),48,{hz,guion,actos,mira(s,t,i,P){
      const ahora=antes&&Object.fromEntries(QUE.map(n=>[n,E.resta(P.sitio[n],antes[n]).map(x=>x*hz/TALLA)]));
      if(va)for(const n of QUE){const dv=E.largo(E.resta(ahora[n],va[n]));if(dv>peor.dv)peor={dv,n,t}}
      antes=P.sitio;va=ahora;
    }});
    // (a la mitad de cuadros, el doble de tiempo para cambiar)
    assert.ok(peor.dv<(hz===60?1.35:2.3),`${caso}, a ${hz} Hz, semilla ${semilla}: ${peor.n} cambia ${peor.dv.toFixed(2)} m/s en un cuadro, a los ${(peor.t||0).toFixed(2)} s`);
  }
});

test('Al acabar de aplaudir, los brazos bajan sin que el codo dé un tirón',()=>{
  for(const semilla of [3,9]){
    let antes=null, va=null, peor={dv:0};
    corre(crea(semilla),9,{actos:[[1,a=>a.pide('aplaude')]],mira(s,t,i,P){
      const ahora=antes&&E.resta(P.sitio.LeftForeArm,antes).map(x=>x*60/TALLA);
      if(va&&t>5){const dv=E.largo(E.resta(ahora,va));if(dv>peor.dv)peor={dv,t}}
      antes=P.sitio.LeftForeArm;va=ahora;
    }});
    assert.ok(peor.dv<.35,`semilla ${semilla}: el codo izquierdo cambia ${peor.dv.toFixed(2)} m/s en un cuadro, a los ${(peor.t||0).toFixed(2)} s`);
  }
});

test('Lo que se le pide lo hace con su captura: aunque la pille haciendo otra cosa, y también cuando solo se le ve el rostro',()=>{
  const con_captura=Object.keys(G._.CAPTURAS).filter(g=>G.GESTOS.includes(g));
  assert.ok(con_captura.length>=8,`tienen captura: ${con_captura}`);
  const suya=(serie,g)=>serie.some(s=>s.haciendo===g&&s.papel==='gesto'&&s.clip===G._.CAPTURAS[g].clip);
  for(const g of con_captura)for(const [caso,antes] of [['de pie',[]],['mientras hace otro',[[.4,a=>a.gesto(g==='saluda'?'encoge':'saluda')]]]]){
    const serie=corre(crea(6),9,{actos:[...antes,[1.3,a=>assert.equal(a.pide(g),true)]]});
    assert.ok(suya(serie,g),`${g}, ${caso}: lo hace con ${[...new Set(serie.filter(s=>s.haciendo===g).map(s=>s.clip))]}`);
  }
  // Y las manos hacen lo suyo: aplaudir detrás de un saludo es aplaudir, y no quedarse como estaba.
  const serie=corre(crea(6),9,{actos:[[.4,a=>a.gesto('saluda')],[1.3,a=>a.pide('aplaude')]]}).filter(s=>s.haciendo==='aplaude');
  const juntas=Math.min(...serie.map(s=>E.largo(E.resta(s.sitio.LeftHand,s.sitio.RightHand))))/TALLA;
  assert.ok(juntas<.12,`las muñecas llegan a ${(juntas*100).toFixed(0)} cm una de otra`);
  // Asentir y negar son de la cabeza: con las manos fuera de lo que se ve, también se hacen como los hizo la persona.
  for(const g of ['asiente','niega'])assert.ok(suya(corre(crea(6),5,{entrada:{encuadre:0,ancho:()=>.12*TALLA},actos:[[1,a=>a.pide(g)]]}),g),`${g}, viéndosele solo el rostro`);
});

test('Mientras habla la persona, atiende: las manos no cuentan nada',()=>{
  const sitio=(s,L)=>E.resta(s.sitio[L+'Hand'],s.sitio.Hips);
  for(const semilla of [1,4,12,20]){
    // Viene de hablar ella, que es cuando podrían quedársele las manos en marcha.
    const serie=corre(crea(semilla),40,{hz:30,guion:[[.5,'habla'],[8,'oye']],voces:voz(semilla)}).filter(s=>s.t>11);
    const alta=Math.max(...serie.map(s=>Math.max(...['Left','Right'].map(L=>(s.sitio[L+'Hand'][1]-H.Hips.sitio[1])/TALLA))));
    assert.ok(alta<.02,`semilla ${semilla}: oyendo, una mano sube ${(alta*100).toFixed(0)} cm sobre la cadera`);
    let anda=0;serie.forEach((s,i)=>{if(i)anda+=Math.max(...['Left','Right'].map(L=>E.largo(E.resta(sitio(s,L),sitio(serie[i-1],L)))))/TALLA});
    assert.ok(anda/(serie.length/30)<.09,`semilla ${semilla}: y se mueven a ${(anda/(serie.length/30)).toFixed(3)} m/s de media`);
  }
});

test('Hablando usa las dos manos, y no siempre la misma',()=>{
  let solo_d=0, solo_i=0, dos=0, n=0;
  for(const semilla of [2,5,11,17])for(const s of corre(crea(semilla),60,{hz:20,guion:[[.5,'habla']],voces:voz(semilla)})){
    const [i,d]=['Left','Right'].map(L=>(s.sitio[L+'Hand'][1]-H.Hips.sitio[1])/TALLA>.03);
    n++;if(i&&d)dos++;else if(i)solo_i++;else if(d)solo_d++;
  }
  const caso=`solo la derecha ${(solo_d/n*100).toFixed(0)} %, solo la izquierda ${(solo_i/n*100).toFixed(0)} %, las dos ${(dos/n*100).toFixed(0)} %`;
  assert.ok(dos/n>.25&&solo_d/n<.35&&solo_i/n<.35&&Math.min(solo_d,solo_i)/n>.05,caso);
});

test('Al bailar, el pie que cambia de sitio se levanta: ni se arrastra ni se hunde',()=>{
  const serie=corre(crea(5),11,{actos:[[1,a=>a.pide('baila')]]}), plantado=Math.min(H.LeftToeBase.sitio[1],H.RightToeBase.sitio[1]);
  for(const L of ['Left','Right']){
    const p=serie.map(s=>s.sitio[L+'ToeBase']), de=serie[0].sitio[L+'ToeBase'];
    assert.ok(Math.min(...p.map(x=>x[1]))>plantado-.003*TALLA,`${L}: la punta baja ${((plantado-Math.min(...p.map(x=>x[1])))/TALLA*1000).toFixed(1)} mm del suelo`);
    let arrastra=0;                                       // lo que anda a ras de suelo y deprisa, que es lo que se ve como un resbalón
    p.forEach((x,i)=>{const v=i&&Math.hypot(x[0]-p[i-1][0],x[2]-p[i-1][2])/TALLA*60;if(v>.08&&Math.max(x[1],p[i-1][1])<de[1]+.003*TALLA)arrastra+=v/60*1000});
    assert.ok(arrastra<8,`${L}: se arrastra ${arrastra.toFixed(0)} mm por el suelo`);
  }
});

test('Los pies no patinan ni se hunden: clavados donde pisan mientras el resto del cuerpo se mueve',()=>{
  const serie=corre(crea(9),48,{guion:CICLO,actos:[[6,a=>a.pide('saluda')],[20,a=>a.pide('reverencia')],[30,a=>a.pide('encoge')]]}).slice(2);
  for(const n of ['LeftFoot','RightFoot','LeftToeBase','RightToeBase'])for(const eje of [0,1,2])
    assert.ok(abarca(serie,n,eje)<.06,`${n} se va ${(abarca(serie,n,eje)*10).toFixed(2)} mm en el eje ${eje}`);
  assert.ok(abarca(serie,'Hips',0)>3,'y la cadera sí se mueve');
});

test('Las rodillas doblan hacia delante y sin latigazos, también al dar la vuelta y al inclinarse',()=>{
  for(const gesto of ['gira','reverencia','baila'])for(const semilla of [3,7]){
    let antes=null;
    corre(crea(semilla),11,{actos:[[1,a=>a.pide(gesto)]],mira(s,t,i,P){
      const cadera=E.rumbo(H.Hips.mundo,P.mundo.Hips);
      for(const L of ['Left','Right']){
        const ingle=P.sitio[L+'UpLeg'], recta=E.uno(E.resta(P.sitio[L+'Foot'],ingle)), muslo=E.resta(P.sitio[L+'Leg'],ingle), d=E.punto(muslo,recta), saca=muslo.map((x,q)=>x-recta[q]*d);
        if(E.largo(saca)>.02*TALLA){                     // (con la pierna recta no hay hacia dónde)
          const lado=((Math.atan2(saca[0],saca[2])*180/Math.PI-cadera)%360+540)%360-180;
          assert.ok(Math.abs(lado)<55,`${gesto}, a los ${(t-1).toFixed(2)} s: la rodilla ${L} apunta a ${lado.toFixed(0)} grados de la cadera`);
        }
        assert.ok(E.entre(H[L+'UpLeg'].local,s.giros[L+'UpLeg'])<60,`${gesto}, a los ${(t-1).toFixed(2)} s: el muslo ${L} no se retuerce`);
        if(antes){const v=E.largo(E.resta(P.sitio[L+'Leg'],antes[L+'Leg']))*60/TALLA;assert.ok(v<2.2,`${gesto}, a los ${(t-1).toFixed(2)} s: la rodilla ${L} va a ${v.toFixed(1)} m/s`)}
      }
      antes=P.sitio;
    }});
  }
});

test('Al hablar, las manos empiezan con la voz, no se quedan arriba ni se caen de golpe al callar',()=>{
  const reposa=s=>Math.max(...['Left','Right'].map(L=>(s.sitio[L+'Hand'][1]-H.Hips.sitio[1])/TALLA));
  for(const semilla of [3,6,15]){
    const serie=corre(crea(semilla),24,{guion:[[2,'habla'],[12,'espera']],voces:voz(semilla)}), caso=`semilla ${semilla}`;
    const empieza=serie.find(s=>s.papel==='frase');
    assert.ok(empieza&&empieza.t<2.9,`${caso}: la primera frase con las manos, a los ${empieza?(empieza.t-2).toFixed(2):'nunca'} s de empezar a hablar`);
    assert.ok(Math.max(...serie.filter(s=>s.t>2.3&&s.t<12).map(reposa))>.02,`${caso}: levanta las manos por encima de la cadera`);
    const luego=serie.filter(s=>s.t>16);
    assert.ok(Math.max(...luego.map(reposa))<.0,`${caso}: cuatro segundos después de callar, las manos abajo (${Math.max(...luego.map(reposa)).toFixed(2)})`);
    // lo más deprisa que bajan: como quien baja los brazos, no como si se los soltaran
    let cae=0;serie.forEach((s,i)=>{if(i&&s.t>12)for(const L of ['Left','Right'])cae=Math.max(cae,(serie[i-1].sitio[L+'Hand'][1]-s.sitio[L+'Hand'][1])*60/TALLA)});
    assert.ok(cae<1.7,`${caso}: bajan a ${cae.toFixed(2)} m/s`);
  }
  // Callada (una pausa larga, sin sonido), no gesticula sola.
  const muda=corre(crea(4),14,{guion:[[1,'habla']],voces:()=>0});
  assert.ok(muda.every(s=>s.papel!=='frase'),'sin voz no hay frase');
});

test('Casi siempre te mira: la cabeza no se le va con la captura, y los ojos ponen lo que falta',()=>{
  let lejos=0, n=0;
  // Hacia dónde miran los ojos, contando los dos: el giro de la cabeza y lo que mira cada ojo (de lado, 29,5 grados a tope).
  corre(crea(11),60,{hz:30,guion:[[.5,'habla'],[20,'oye'],[34,'espera']],mira(s,t,i,P){
    const cabeza=E.rumbo(H.Head.mundo,P.mundo.Head), f=s.formas, ojos=((f.eyeLookOutLeft||0)+(f.eyeLookInRight||0)-(f.eyeLookInLeft||0)-(f.eyeLookOutRight||0))/2*29.5;
    assert.ok(Math.abs(cabeza)<30,`a los ${t.toFixed(1)} s la cabeza se vuelve ${cabeza.toFixed(0)} grados`);
    n++;if(Math.abs(cabeza+ojos)>9)lejos++;
  }});
  assert.ok(lejos/n<.3,`mira a otro lado el ${(lejos/n*100).toFixed(0)} % del rato`);
});

test('Si se le pide algo mientras piensa, lo hace mirándote y con el otro brazo suelto; y sigue contigo un momento',()=>{
  for(const [caso,opciones] of [['con capturas',{}],['con lo calculado',{movimientos:null}],['con menos movimiento',{calma:true}]])for(const semilla of [3,7]){
    const dice=`${caso}, semilla ${semilla}`, visto=[];
    let empieza=0, acaba=0;
    corre(crea(semilla,opciones),16,{guion:[[.5,'piensa']],actos:[[6,a=>assert.equal(a.pide('saluda'),true)]],entrada:{encuadre:.6},mira(s,t,i,P){
      const f=s.formas, ojos=((f.eyeLookOutLeft||0)+(f.eyeLookInRight||0)-(f.eyeLookInLeft||0)-(f.eyeLookOutRight||0))/2*29.5;
      visto.push({t,lado:E.rumbo(H.Head.mundo,P.mundo.Head)+ojos,izq:(P.sitio.LeftHand[1]-H.Hips.sitio[1])/TALLA,der:(P.sitio.RightHand[1]-H.RightArm.sitio[1])/TALLA});
    }}).forEach(s=>{if(s.haciendo==='saluda'){empieza=empieza||s.t;acaba=s.t}});
    assert.ok(empieza&&acaba>empieza+1.5,`${dice}: lo hace`);
    const en=(a,b)=>visto.filter(v=>v.t>empieza+(acaba-empieza)*a&&v.t<empieza+(acaba-empieza)*b);
    assert.ok(Math.max(...en(.2,.9).map(v=>v.der))>-.12,`${dice}: la mano sube (${Math.max(...en(.2,.9).map(v=>v.der)).toFixed(2)})`);
    for(const v of en(.45,.95))assert.ok(Math.abs(v.lado)<9,`${dice}: a los ${(v.t-empieza).toFixed(2)} s de empezar mira a ${v.lado.toFixed(0)} grados de ti`);
    assert.ok(Math.max(...en(.5,.9).map(v=>v.izq))<.10,`${dice}: el otro brazo, suelto (la mano, ${Math.max(...en(.5,.9).map(v=>v.izq)).toFixed(2)} m sobre la cadera)`);
    for(const v of visto.filter(v=>v.t>acaba&&v.t<acaba+.8))assert.ok(Math.abs(v.lado)<10,`${dice}: y al acabar sigue contigo`);
  }
});

test('Con menos movimiento, respira y poco más',()=>{
  const calma=corre(crea(6,{calma:true}),30,{hz:30,guion:[[8,'habla'],[16,'piensa'],[22,'espera']]}).slice(30), viva=corre(crea(6),30,{hz:30,guion:[[8,'habla'],[16,'piensa'],[22,'espera']]}).slice(30);
  for(const n of ['LeftHand','RightHand','Hips'])assert.ok(abarca(calma,n,0)<3.2&&abarca(calma,n,0)<abarca(viva,n,0)*.6,`${n} va ${abarca(calma,n,0).toFixed(1)} cm (y sin pedirlo, ${abarca(viva,n,0).toFixed(1)})`);
  assert.ok(abarca(calma,'Spine2',1)>.02,'pero no es una foto');
});

test('Sin las capturas sigue funcionando; y si llegan cortadas o cambiadas, se nota al leerlas y no a mitad de un gesto',()=>{
  for(const opciones of [{movimientos:null},{movimientos:undefined}]){
    const a=crea(5,opciones), serie=corre(a,48,{guion:CICLO,actos:[[3,a=>assert.equal(a.pide('saluda'),true)],[12,a=>assert.equal(a.pide('baila'),true)]]});
    assert.equal(a.clip(),null);
    assert.ok(serie.some(s=>s.haciendo==='saluda')&&serie.some(s=>s.haciendo==='baila'));
    assert.ok(serie.every(s=>QUE.every(n=>s.sitio[n].every(Number.isFinite))));
  }
  const malas=[[JSON_,BIN.subarray(0,BIN.length-2)],[JSON_,BIN.subarray(0,1000)],[JSON_,Buffer.alloc(0)],[null,BIN],[{},BIN],[{...JSON_,clips:JSON_.clips.map(c=>({...c,desde:c.desde+BIN.length}))},BIN]];
  malas.forEach(([json,bin],i)=>assert.throws(()=>G.movimientos(json,bin),`las cortadas, la ${i}`));
  // Con un esqueleto al que le falta algún hueso de los dedos, también.
  const manca=reposo.filter(h=>!/HandRing|HandPinky3/.test(h.nombre));
  const a=G.crea(manca,{azar:azar(3),movimientos:M});
  for(let i=0;i<200;i++){const s=a.paso(1/60,{fase:i<100?'habla':'espera',voz:.4});assert.ok(Object.values(s.giros).every(q=>q.every(Number.isFinite)))}
});

test('No se deja basura en cada cuadro, y un parón largo (la ventana, escondida) no la descoloca',()=>{
  const a=crea(3);
  let s=a.paso(1/60,{fase:'habla',voz:.5});
  const giros=s.giros, suyos=Object.fromEntries(Object.entries(giros)), formas=s.formas;
  for(let i=0;i<900;i++)s=a.paso(1/60,{fase:i<500?'habla':'piensa',voz:.4});
  assert.equal(s.giros,giros);assert.equal(s.formas,formas);
  for(const n in suyos)assert.equal(s.giros[n],suyos[n],`${n}: el mismo de siempre, con otros números`);
  // Tras un minuto escondida (o un reloj loco), un cuadro más: sin saltos y sin números rotos.
  const antes=E.coloca(reposo,JSON.parse(JSON.stringify(s))).sitio;
  for(const dt of [60,NaN,-3,1/60]){
    s=a.paso(dt,{fase:'piensa',voz:0});
    const P=E.coloca(reposo,s).sitio;
    for(const n of QUE)assert.ok(P[n].every(Number.isFinite)&&E.largo(E.resta(P[n],antes[n]))<.25*TALLA,`${n}, tras un paso de ${dt}`);
  }
});

test('Las capturas son las de este esqueleto, y su licencia viaja con ellas',()=>{
  assert.ok(M.huesos.length>40);
  for(const n of M.huesos)assert.ok(H[n],`el modelo no tiene ${n}`);
  for(const clase of ['reposo','escuchar','hablar','pensar'])assert.ok(JSON_.clips.filter(c=>c.clase===clase).length>=2,`hay de ${clase}`);
  for(const c of Object.values(G._.CAPTURAS))assert.ok(M.clips[c.clip],`falta la captura ${c.clip}`);
  const licencia=fs.readFileSync(path.join(UI,'movimientos.LICENCIA.txt'),'utf8');
  assert.match(licencia,/Copyright \(c\) 2020 Microsoft/);
  assert.match(licencia,/Permission is hereby granted, free of charge/);
  assert.match(licencia,/THE SOFTWARE IS PROVIDED "AS IS"/);
});
