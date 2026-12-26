'use strict';
// node --test tests/tareas.test.js
// La ficha de una tarea (ui/tareas.js) contra una página fingida: que lo que se elige es lo que se manda,
// que el recordatorio va ya como día y hora exactos, y que un fallo no borra lo escrito.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const ui=name=>fs.readFileSync(path.join(__dirname,'../ui',name),'utf8');
const html=ui('index.html');
const plano=x=>JSON.parse(JSON.stringify(x));

class El{
  constructor(tag='div'){this.tag=tag;this.children=[];this.textContent='';this.hidden=false;this.dataset={};this.attrs={};this.value='';this.disabled=false}
  append(...k){this.children.push(...k)}
  replaceChildren(...k){this.children=[...k]}
  setAttribute(k,v){this.attrs[k]=String(v)}
  focus(){}
}
// Un reloj parado el sábado 26 de diciembre de 2026 a las 10:00.
class Reloj extends Date{constructor(...a){a.length?super(...a):super(2026,11,26,10,0)}}
function abre(falla){
  const ids=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,new El()])), hecho=[];
  for(const [,nivel] of html.matchAll(/data-nivel="([^"]*)"/g)){const b=new El('button');b.dataset.nivel=nivel;ids.tareaNivel.append(b)}
  const caja={document:{getElementById:id=>ids[id],createElement:t=>new El(t)},Date:Reloj,Number,String,Object,JSON,Array,Error};
  vm.createContext(caja);
  vm.runInContext(ui('tareas.js')+'\nthis.F=LivTareas;',caja);
  caja.F.arranca({apunta:async d=>{if(falla)throw Error(falla);hecho.push(plano(d))}});
  const pon=(id,valor)=>{ids[id].value=valor;if(ids[id].onchange)ids[id].onchange()};
  return {F:caja.F,ids,hecho,pon,envia:()=>ids.tareaNueva.onsubmit({preventDefault(){}}),
          avisos:()=>ids.tareaAviso.children.map(o=>o.textContent),nivel:n=>ids.tareaNivel.children.find(b=>b.dataset.nivel===n)};
}

test('Con solo el texto se añade como siempre; vacía no hace nada',async()=>{
  const v=abre();
  v.ids.tareaTexto.value='   ';await v.envia();
  assert.deepEqual(v.hecho,[]);
  v.ids.tareaTexto.value='  Llamar al proveedor ';await v.envia();
  assert.deepEqual(v.hecho,[{pon:'Llamar al proveedor'}]);
  assert.equal(v.ids.tareaTexto.value,'');
});

test('Día, hora, recordatorio, prioridad, proyecto, repetición y nota van en la tarea',async()=>{
  const v=abre();
  v.F.obras(['Nave Hidrotec']);
  v.ids.tareaTexto.value='Llamar';
  v.pon('tareaDia','2026-12-28');v.pon('tareaHora','10:00');
  assert.equal(v.ids.tareaAviso.value,'0','con hora, avisa a su hora si no se dice otra cosa');
  v.pon('tareaAviso','30');
  v.nivel('alta').onclick();
  v.pon('tareaRepite','semanal');v.ids.tareaObra.value='Nave Hidrotec';v.ids.tareaNota.value='12 unidades';
  await v.envia();
  assert.deepEqual(v.hecho,[{pon:'Llamar',para:'2026-12-28',hora:'10:00',aviso:'2026-12-28T09:30',prioridad:'alta',repite:'semanal',proyecto:'Nave Hidrotec',nota:'12 unidades'}]);
});

test('Los recordatorios que se ofrecen son los que aún pueden sonar',()=>{
  const v=abre();
  assert.deepEqual(v.avisos(),['Sin recordatorio','Otro día u hora…']);
  v.pon('tareaDia','2026-12-28');
  assert.deepEqual(v.avisos(),['Sin recordatorio','Ese día a las 9:00','El día antes a las 9:00','Otro día u hora…']);
  v.pon('tareaDia','2026-12-26');v.pon('tareaHora','10:20');                // hoy, dentro de veinte minutos
  assert.deepEqual(v.avisos(),['Sin recordatorio','A su hora','10 minutos antes','Otro día u hora…']);
});

test('Decir la hora sin el día es hablar de hoy, o de mañana si ya pasó',()=>{
  const v=abre();
  v.pon('tareaHora','18:00');
  assert.equal(v.ids.tareaDia.value,'2026-12-26');
  const w=abre();
  w.pon('tareaHora','08:00');
  assert.equal(w.ids.tareaDia.value,'2026-12-27');
});

test('Un recordatorio aparte lleva su día y su hora; sin el día se dice y no se manda',async()=>{
  const v=abre();
  v.ids.tareaTexto.value='Llamar';v.pon('tareaAviso','otro');
  assert.deepEqual([v.ids.tareaOtro.hidden,v.ids.tareaAvisoDia.value,v.ids.tareaAvisoHora.value],[false,'2026-12-26','09:00']);
  v.ids.tareaAvisoDia.value='';await v.envia();
  assert.deepEqual([v.hecho.length,v.ids.tareaDice.textContent],[0,'Falta el día del recordatorio.']);
  v.ids.tareaAvisoDia.value='2026-12-30';v.ids.tareaAvisoHora.value='16:15';await v.envia();
  assert.deepEqual(v.hecho,[{pon:'Llamar',aviso:'2026-12-30T16:15'}]);
});

test('Quitar el recordatorio a una tarea con hora se dice, para que no avise sola',async()=>{
  const v=abre();
  v.ids.tareaTexto.value='Llamar';v.pon('tareaDia','2026-12-28');v.pon('tareaHora','10:00');v.pon('tareaAviso','');
  await v.envia();
  assert.equal(v.hecho[0].aviso,'no');
});

test('Una tarea de la lista se abre con lo suyo, se guarda entera y se puede borrar',async()=>{
  const v=abre(), t={n:7,texto:'Revisar',para:'2026-12-28',hora:'10:00',aviso:'2026-12-28T09:00',prioridad:'alta',repite:'',proyecto:'Torre Norte',nota:'con Luis'};
  v.F.edita(t);
  assert.deepEqual([v.F.lleva(),v.ids.tareaTexto.value,v.ids.tareaAviso.value,v.ids.tareaObra.value,v.ids.tareaPon.textContent,v.ids.tareaBorra.hidden,v.ids.tareaMas.hidden],
                   [7,'Revisar','60','Torre Norte','Guardar',false,false]);
  v.pon('tareaHora','12:00');await v.envia();
  assert.deepEqual(v.hecho,[{n:7,texto:'Revisar',para:'2026-12-28',hora:'12:00',aviso:'2026-12-28T11:00',prioridad:'alta',repite:'',proyecto:'Torre Norte',nota:'con Luis'}]);
  assert.equal(v.F.lleva(),0,'la ficha queda en blanco para la siguiente');
  v.F.edita(t);await v.ids.tareaBorra.onclick();
  assert.deepEqual(v.hecho.at(-1),{n:7,quita:true});
});

test('Si no se guarda se dice en llano y lo escrito se queda',async()=>{
  const v=abre('Ese recordatorio ya ha pasado. [TAREA_AVISO]');
  v.ids.tareaTexto.value='Llamar';await v.envia();
  assert.deepEqual([v.ids.tareaDice.textContent,v.ids.tareaTexto.value,v.ids.tareaPon.disabled],['Ese recordatorio ya ha pasado.','Llamar',false]);
});
