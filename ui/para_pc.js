'use strict';
/* En la LIV del servidor, al empezar en «Trabajar»: lo que se deja pedido para el PC, y por donde va cada cosa.
     LivParaPc.pinta(caja, d, manda)   `d`: lo que dice el servidor ({encendido, pedidos}), o nada si esto es el PC
     LivParaPc.resumen(d)              una linea para la lista de chats, o nada
   El formulario se hace una vez: que llegue una noticia no borra lo que se esta escribiendo. */
const LivParaPc=(()=>{
const crea=(tag,clase,texto)=>{const e=document.createElement(tag);if(clase)e.className=clase;if(texto)e.textContent=texto;return e};
const PROGRAMAS=[['','No importa cuál'],['autocad','AutoCAD'],['sketchup','SketchUp'],['revit','Revit'],['blender','Blender'],['openbim','Modelos IFC']];
let seguro='', reloj=null;
const listas=new Map();                              // por cada caja, lo que cambia de ella

function forma(manda){
  const f=crea('form','pp-forma'), que=crea('textarea'), pie=crea('div','pp-pie'), donde=crea('select'), si=crea('button','tr-si','Pedir a mi PC');
  que.id='ppQue';que.rows=2;que.maxLength=6000;que.placeholder='Qué tiene que hacer: «limpia el plano de la planta 2 y escálalo a metros»';que.setAttribute('aria-label','Qué tiene que hacer tu PC');
  donde.setAttribute('aria-label','Con qué programa');
  donde.append(...PROGRAMAS.map(([v,t])=>{const o=crea('option','',t);o.value=v;return o}));
  si.type='submit';
  pie.append(donde,si);f.append(que,pie);
  f.onsubmit=async e=>{
    e.preventDefault();
    if(!que.value.trim()||si.disabled)return;
    si.disabled=true;
    if(await manda({hace:'pide_pc',que:que.value,programa:donde.value})){que.value='';donde.value=''}
    si.disabled=false;
  };
  return f;
}
function fila(x,manda,otra){
  const li=crea('li',x.como), quien=crea('div');
  quien.append(crea('b','',x.titulo),crea('span','pp-ve',[x.ve,x.programa].filter(Boolean).join(' · ')));
  if(x.dice)quien.append(crea('p','',x.dice));
  li.append(quien);
  li.title=x.que;
  if(x.quita){
    const b=crea('button','tr-liso'+(seguro===x.id?' tr-seguro':''),seguro===x.id?'¿Seguro?':'Quitar');
    b.type='button';b.setAttribute('aria-label','Quitar «'+x.titulo+'»');
    b.onclick=()=>{
      clearTimeout(reloj);
      if(seguro!==x.id&&!x.acabado){seguro=x.id;reloj=setTimeout(()=>{seguro='';otra()},4000);otra();return}
      seguro='';b.disabled=true;
      return manda({hace:'quita_pc',id:x.id});
    };
    li.append(b);
  }
  return li;
}
function pinta(caja,d,manda){
  caja.hidden=!d;
  if(!d)return;
  let v=listas.get(caja);
  if(!v){
    v={como:crea('p','pp-como'),lista:crea('ul','pp-lista')};
    listas.set(caja,v);
    caja.replaceChildren(crea('h4','','Para tu PC'),v.como,forma(manda),v.lista);
  }
  v.como.textContent=d.encendido?'Tu PC está encendido: lo que pidas aquí lo hace ahora. Lo que cambie un plano o un modelo espera tu clic allí.'
    :'Tu PC está apagado o sin LIV abierta: lo que pidas aquí espera, y lo hace al encenderlo. Lo que cambie un plano o un modelo espera tu clic allí.';
  const otra=()=>v.lista.replaceChildren(...d.pedidos.map(x=>fila(x,manda,otra)));
  otra();
}
function resumen(d){
  const van=d?d.pedidos.filter(x=>!x.acabado):[];
  if(!van.length)return '';
  const clic=van.filter(x=>['clic','sinclic','parada','cortada'].includes(x.como)).length;
  return clic?(clic===1?'uno te necesita en el PC':clic+' te necesitan en el PC'):van.length===1?van[0].ve:van.length+' en marcha o esperando';
}
return Object.freeze({pinta,resumen});
})();
