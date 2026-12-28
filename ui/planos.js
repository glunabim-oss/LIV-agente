'use strict';
/* Lo que LIV ha cambiado en los planos de la persona: en «Trabajar», a la derecha, los ultimos planos; y al pulsar uno,
   la hoja con cada cambio, como quedo y la copia de antes.

     LivPlanos.arranca({pide,fallo})   una vez
     LivPlanos.pinta(breve)            los del lado: {filas,total}
     LivPlanos.abre(clave)             la hoja, en ese plano; sin clave, en el ultimo */
const LivPlanos=(()=>{
const $=id=>document.getElementById(id);
const crea=(tag,clase,texto)=>{const e=document.createElement(tag);if(clase)e.className=clase;if(texto!==undefined)e.textContent=texto;return e};
const cuantos=n=>n===1?'1 cambio':n+' cambios';
const cuenta=p=>p.duda?'Hay que mirarlo':p.hechos?cuantos(p.hechos):'Sin cambios';
let manos=null, todos=[], pedido=0;

function pinta(breve){
  const {filas=[],total=0}=breve||{};
  $('plLado').hidden=!total;
  $('plFilas').replaceChildren(...filas.map(p=>{
    const b=crea('button',p.duda?'ojo':'');
    b.type='button';b.title=p.carpeta||p.nombre;
    b.append(crea('span','que',p.nombre),crea('span','pl-obra',p.obra),crea('em',undefined,cuenta(p)+' · '+p.ultimo));
    b.onclick=()=>abre(p.clave);
    return b;
  }));
  // Con todos a la vista solo hace falta en la ventana estrecha, donde la lista no cabe.
  $('plTodos').className='tr-liso'+(total>filas.length?'':' pl-solo');
  $('plTodos').textContent='Planos cambiados: '+total;
}
const dice=(texto,mal)=>{$('plDice').className=mal?'pl-dice mal':'pl-dice';$('plDice').textContent=texto};
async function haz(boton,cuerpo){
  boton.disabled=true;dice('');
  try{dice((await manos.pide(cuerpo)).dice)}catch(e){dice(manos.fallo(e),true)}
  finally{boton.disabled=false}
}
function cambio(c){
  const li=crea('li'), sube=crea('div','pl-que');
  sube.append(crea('b',undefined,c.que),crea('time',undefined,c.cuando));
  li.append(sube);
  if(c.puntos.length){const ul=crea('ul');ul.append(...c.puntos.map(p=>crea('li',undefined,p)));li.append(ul)}
  li.append(crea('p','pl-quedo '+c.color,c.dice));
  if(c.vista){
    const b=crea('button','tr-liso','Ver el antes y el después');
    b.type='button';b.onclick=()=>b.replaceWith(LivCompara.pieza(c.vista));
    li.append(b);
  }
  if(c.copia==='si'){
    const b=crea('button','tr-liso','Abrir el plano de antes');
    b.type='button';b.onclick=()=>haz(b,{abre:c.id});
    li.append(b);
    if(c.misma)li.append(crea('small',undefined,'Es la misma copia que la del cambio anterior: no se había guardado entre los dos.'));
  }else if(c.copia==='ya_no')li.append(crea('small',undefined,'La copia de antes ya no está.'));
  if(c.sin_carpeta)li.append(crea('small',undefined,'De este solo tengo el nombre del plano, no su carpeta.'));
  return li;
}
function elige(clave){
  const p=todos.find(x=>x.clave===clave)||todos[0];
  $('plPlanos').replaceChildren(...todos.map(x=>{
    const b=crea('button');
    b.type='button';b.title=x.carpeta||x.nombre;b.setAttribute('aria-pressed',String(x===p));
    b.append(crea('span',undefined,x.nombre),crea('small',undefined,x.obra),crea('small',undefined,cuenta(x)));
    b.onclick=()=>elige(x.clave);
    return b;
  }));
  dice('');
  $('plNombre').textContent=p?p.nombre:'Todavía no he cambiado ningún plano';
  $('plCarpeta').textContent=p?p.carpeta:'';
  $('plCambios').replaceChildren(...(p?p.cambios.map(cambio):[]));
  $('plCambios').scrollTop=0;
}
async function abre(clave){
  const este=++pedido;
  todos=[];elige();
  $('plNombre').textContent='Mirando el historial…';
  $('plPie').textContent='';
  if(!$('plHoja').open)$('plHoja').showModal();
  try{
    const d=await manos.pide({});
    if(este!==pedido)return;
    todos=d.planos;elige(clave);
    $('plPie').textContent='Cada copia es el archivo como estaba guardado antes del cambio. Guardo las '+d.guarda+' últimas de cada plano.';
  }catch(e){if(este===pedido){$('plNombre').textContent='No puedo leer el historial';dice(manos.fallo(e),true)}}
}
function arranca(m){
  manos=m;
  $('plTodos').onclick=()=>abre();
  $('plCierra').onclick=()=>$('plHoja').close();
  $('plAbreCarpeta').onclick=()=>haz($('plAbreCarpeta'),{carpeta:true});
}
return Object.freeze({arranca,pinta,abre});
})();
