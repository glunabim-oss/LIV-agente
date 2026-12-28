'use strict';
// node --test tests/cielo.test.js
// El tiempo (ui/cielo.js): que sin ciudad no se pide nada, que el informe dice lo que ha llegado y calla lo que
// falta, y que el cielo no gasta el procesador cuando no se mira.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');

const ui=name=>fs.readFileSync(path.join(__dirname,'../ui',name),'utf8');
const html=ui('index.html');

class El{
  constructor(tag='div'){
    this.tag=tag;this.children=[];this._texto='';this.hidden=false;this.className='';this.title='';
    this.attrs={};this.dataset={};this.offsetParent={};this.tabIndex=-1;this.value='';this.disabled=false;
    const vars={};
    this.style={vars,setProperty:(k,v)=>{vars[k]=v},height:''};
    const clases=new Set();
    this.classList={toggle:(c,si)=>{si?clases.add(c):clases.delete(c)},contains:c=>clases.has(c)};
  }
  append(...k){this.children.push(...k)}
  replaceChildren(...k){this.children=[...k]}
  setAttribute(k,v){this.attrs[k]=String(v)}
  focus(){this.enfocado=(this.enfocado||0)+1}
  get textContent(){return this._texto+this.children.map(k=>k.textContent).join('')}
  set textContent(v){this._texto=String(v);this.children=[]}
}

function abre(){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()]));
  ids.clima.hidden=true;
  const hecho=[],cuadros=[];
  const caja={document:{getElementById:id=>ids[id],createElement:tag=>new El(tag),createElementNS:(_,tag)=>new El(tag),body:new El('body')},
    Date,Math,JSON,Object,String,Number,Array,requestAnimationFrame:f=>cuadros.push(f),cancelAnimationFrame(){cuadros.length=0}};
  vm.createContext(caja);
  vm.runInContext(ui('cielo.js')+'\nthis.C=LivCielo;',caja);
  caja.C.arranca({abre:()=>hecho.push(['abre']),busca:async c=>{hecho.push(['busca',c]);if(caja.ciudades instanceof Error)throw caja.ciudades;return {lugares:caja.ciudades||[]}},
    pon:s=>hecho.push(['pon',JSON.parse(JSON.stringify(s))]),quita:()=>hecho.push(['quita'])});
  const halla=(en,clase)=>{for(const k of en.children){if(String(k.className).split(' ').includes(clase)||String(k.attrs.class||'').split(' ').includes(clase))return k;const d=halla(k,clase);if(d)return d}return null};
  return {C:caja.C,ids,hecho,caja,cuadros,halla:clase=>halla(ids.tiempo,clase)};
}
const iso=d=>d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
const dentro=n=>{const d=new Date();return new Date(d.getFullYear(),d.getMonth(),d.getDate()+n)};
const TIEMPO=(mas={})=>({lugar:'Madrid',grados:8,dice:'despejado',dibujo:'sol',siente:6,viento:4,rachas:12,rumbo:315,humedad:62,nubes:5,presion:1024,desfase:0,cuando:1798000000,
  aviso:'Lluvia probable desde las 15:00 (70 %).',
  horas:Array.from({length:24},(_,i)=>({hora:String(i).padStart(2,'0')+':00',grados:8+i%6,dice:'lluvia',dibujo:'lluvia',lluvia:i===15?70:0,viento:9})),
  dias:[{fecha:iso(dentro(0)),max:13,min:1,dice:'niebla',dibujo:'niebla',lluvia:0,mm:0,uv:9,sale:'08:35',pone:'17:55'},
        {fecha:iso(dentro(1)),max:14,min:1,dice:'lluvia',dibujo:'lluvia',lluvia:80,mm:6.4}],...mas});
const tic=()=>new Promise(r=>setTimeout(r,5));
const casilla=v=>{const c=v.ids.tiempo.children[0];return {form:c.children.find(k=>k.tag==='form'),sitios:c.children.filter(k=>k.className==='sitio'),dicho:c.children.filter(k=>k.tag==='p').map(k=>k.textContent)}};
const pie=v=>v.ids.tiempoPie.children;

test('Sin ciudad, arriba hay por dónde entrar, y el panel solo ofrece escribirla y dice adónde va',()=>{
  const v=abre();
  v.C.pinta(null);
  assert.equal(v.ids.tiempoDonde.textContent,'sin ciudad');
  assert.deepEqual([v.ids.clima.hidden,v.ids.clima.textContent],[false,'El tiempo']);
  const c=casilla(v);
  assert.match(c.dicho[0],/viaja a Open-Meteo, un servicio de internet; a Claude, solo si me preguntas por el tiempo/);
  assert.equal(c.form.children[0].placeholder,'tu ciudad');
  assert.equal(pie(v).length,0);
  assert.deepEqual(v.hecho,[],'no se pide nada hasta que escribes');
  v.ids.clima.onclick();
  assert.deepEqual(v.hecho,[['abre']]);
});

test('Escribes la ciudad, eliges entre las que se llaman así, y se guarda esa',async()=>{
  const v=abre();
  v.C.pinta(null);
  v.caja.ciudades=[{nombre:'Santiago de Chile',zona:'Región Metropolitana · Chile',lat:-33.46,lon:-70.65},{nombre:'Santiago',zona:'Filipinas',lat:16.69,lon:121.55}];
  let c=casilla(v),parado=false;
  c.form.children[0].value='  santiago ';
  c.form.onsubmit({preventDefault(){parado=true}});
  assert.ok(parado,'el formulario no debe recargar la página');
  assert.equal(casilla(v).form.children[1].textContent,'buscando…');
  await tic();
  c=casilla(v);
  assert.equal(c.form.children[0].value,'santiago','lo escrito sigue en la casilla');
  assert.deepEqual(c.sitios.map(b=>b.textContent),['Santiago de ChileRegión Metropolitana · Chile','SantiagoFilipinas']);
  c.sitios[1].onclick();
  assert.deepEqual(v.hecho,[['busca','santiago'],['pon',{nombre:'Santiago',lat:16.69,lon:121.55}]]);
});

test('Una ciudad que no existe o una búsqueda que falla se dicen, y se puede probar otra',async()=>{
  const v=abre();
  v.C.pinta(null);
  const busca=async texto=>{const c=casilla(v);c.form.children[0].value=texto;c.form.onsubmit({preventDefault(){}});await tic()};
  await busca('a');
  assert.deepEqual(v.hecho,[],'una letra no es una ciudad: no se manda');
  await busca('Xqzzy');
  assert.match(casilla(v).dicho.at(-1),/No encuentro ninguna ciudad/);
  v.caja.ciudades=new Error('No hay conexión con el servicio del tiempo. Comprueba internet.');
  await busca('Madrid');
  assert.match(casilla(v).dicho.at(-1),/No hay conexión/);
  v.caja.ciudades=[{nombre:'Madrid',zona:'España',lat:40.42,lon:-3.7}];
  await busca('Madrid');
  assert.equal(casilla(v).sitios.length,1);
  assert.equal(casilla(v).dicho.length,1,'el fallo de antes ya no se enseña');
});

test('El informe: ahora, las horas, la semana, los detalles y de quién son los datos',()=>{
  const v=abre();
  v.C.pinta(TIEMPO());
  assert.equal(v.ids.tiempoDonde.textContent,'Madrid');
  assert.equal(v.halla('ci-ahora').textContent,'8°Despejadosensación 6° · máxima 13° · mínima 1°');
  assert.equal(v.halla('ci-dice').textContent,'Lluvia probable desde las 15:00 (70 %).');
  const horas=v.halla('ci-tramos').children;
  assert.equal(horas.length,24);
  assert.equal(horas[0].children.at(-1).textContent,'ahora');
  assert.equal(horas[15].title,'15:00 · 11° · lluvia · lluvia 70 % · viento 9 km/h');
  horas[15].onpointerenter();
  assert.equal(v.halla('ci-dice').textContent,horas[15].title,'al pasar por una hora se lee entera');
  v.halla('ci-tramos').onpointerleave();
  assert.match(v.halla('ci-dice').textContent,/^Lluvia probable/);
  const dias=v.halla('ci-dias').children;
  assert.match(dias[0].textContent,/^Hoy\d+0 %1°13°$/);
  assert.equal(dias[1].title,'lluvia · máxima 14° · mínima 1° · lluvia 80 % · 6,4 mm');
  assert.deepEqual(dias.map(d=>d.className),['','ci-moja']);
  const datos=v.halla('ci-datos').children.map(d=>d.textContent);
  assert.equal(datos[0],'Viento4km/hNdel noroeste · hasta 12');
  assert.equal(datos[2],'Índice UV9muy altoevita el sol del mediodía');
  assert.match(datos[4],/^Atardece17:55sale 08:35 · /);
  assert.equal(datos[5],'Presión1024hPaalta: tiempo estable');
  // Arriba, junto al reloj, lo mismo en corto.
  assert.equal(v.ids.clima.textContent,'8°despejado');
  // La licencia de los datos pide decir de quién son, con enlace, donde se enseñan.
  const fuente=pie(v).find(k=>k.tag==='a');
  assert.deepEqual([fuente.href,fuente.textContent,fuente.rel],['https://open-meteo.com/','Open-Meteo.com','noopener noreferrer']);
});

test('Con lo justo no inventa nada: ni horas, ni semana, ni detalles que no han llegado',()=>{
  const v=abre();
  v.C.pinta({lugar:'Madrid',grados:8,dice:'',dibujo:'',dias:[]});
  assert.equal(v.halla('ci-ahora').textContent,'8°Ahora');
  assert.deepEqual([v.halla('ci-horas'),v.halla('ci-semana'),v.halla('ci-datos')],[null,null,null]);
  assert.doesNotMatch(v.ids.tiempo.textContent,/undefined|NaN|null/);
});

test('Mientras llega el primer pronóstico lo dice, y un fallo se lee',()=>{
  const v=abre();
  v.C.pinta({lugar:'Madrid',espera:true});
  assert.equal(v.ids.tiempo.children[0].textContent,'Preguntando qué tiempo hace en Madrid…');
  v.C.pinta({lugar:'Madrid',fallo:'No hay conexión con el servicio del tiempo. Comprueba internet.'});
  assert.match(v.ids.tiempo.children[0].textContent,/No hay conexión/);
  assert.equal(v.ids.tiempo.children[0].className,'callado cae');
  assert.deepEqual(pie(v).filter(k=>k.tag==='button').map(b=>b.textContent),['Cambiar ciudad','Quitar'],'aun fallando se puede cambiar o quitar');
});

test('La ciudad se puede cambiar, dejar como está, o quitar del todo',()=>{
  const v=abre();
  v.C.pinta(TIEMPO());
  pie(v)[0].onclick();
  assert.ok(casilla(v).form,'sale la casilla');
  const cancelar=v.ids.tiempo.children[0].children.at(-1);
  assert.equal(cancelar.textContent,'cancelar');
  cancelar.onclick();
  assert.ok(v.halla('ci-ahora'),'vuelve el tiempo de la ciudad que había');
  pie(v)[1].onclick();
  assert.deepEqual(v.hecho,[['quita']]);
  v.C.pinta(null);
  assert.equal(v.ids.tiempoDonde.textContent,'sin ciudad');
});

test('No se repinta si nada cambia: lo que escribes no se pierde',()=>{
  const v=abre();
  v.C.pinta(null);
  const campo=casilla(v).form.children[0];
  campo.value='Sant';
  for(let i=0;i<5;i++)v.C.pinta(null);                 // la ventana refresca cada dos segundos
  assert.equal(casilla(v).form.children[0],campo);
  const t=TIEMPO();
  v.C.pinta(t);
  const cielo=v.ids.tiempo.children[0];
  v.C.pinta(JSON.parse(JSON.stringify(t)));
  assert.equal(v.ids.tiempo.children[0],cielo);
  v.C.pinta({...t,grados:9});
  assert.notEqual(v.ids.tiempo.children[0],cielo);
});

test('Cada día lleva su nombre, el de hoy dice «hoy», y el viento se dice de dónde viene',()=>{
  const {que_dia,rumbo,uv_dice,minutos,RUMBOS}=abre().C._;
  assert.equal(que_dia(iso(dentro(0))),'hoy');
  // Contados desde hoy: con fechas fijas, la prueba fallaba el día en que una de ellas era hoy.
  for(const n of [1,2,3,6])assert.equal(que_dia(iso(dentro(n)),true),['dom','lun','mar','mié','jue','vie','sáb'][dentro(n).getDay()]);
  assert.deepEqual([0,44,90,180,315,350,-45,720].map(g=>RUMBOS[rumbo(g)]),['N','NE','E','S','NO','N','NO','N']);
  assert.deepEqual([0,3,6,8,12].map(uv_dice),['bajo','moderado','alto','muy alto','extremo']);
  assert.deepEqual([minutos('06:33'),minutos(''),minutos('hola')],[393,null,null]);
});

test('El cielo solo se dibuja mientras se mira su panel',()=>{
  const v=abre();
  El.prototype.getContext=()=>null;
  try{
    v.C.pinta(TIEMPO());
    assert.equal(v.cuadros.length,0,'desde otro panel no dibuja');
    v.caja.document.body.dataset.escena='tiempo';
    v.C.entra();v.C.entra();
    assert.equal(v.cuadros.length,1,'un solo bucle aunque se entre dos veces');
    v.caja.document.body.dataset.escena='agenda';
    v.cuadros.shift()(16);
    assert.equal(v.cuadros.length,0,'al salir se para solo');
  }finally{delete El.prototype.getContext}
});
