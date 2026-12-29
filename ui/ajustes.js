'use strict';
/* Los ajustes que son un formulario, y la clave de Claude.
   Se abren en su hoja, encima de lo que se este mirando. Solo cuando LIV los necesita para seguir (la primera vez, o porque
   Claude ha rechazado la clave) salen en la conversacion, que es donde se esta hablando de ello.
     LivAjustes.conecta(manos)   una vez, con lo que presta el puente. `apartados`: que se pinta en cada uno
     LivAjustes.abre(cual)       un apartado en la hoja
     LivAjustes.pon(caja)        lo que pinta un apartado: en la hoja si esta abierta, o en la conversacion
     LivAjustes.quita(caja, hecho), dice(texto, clase), cierra(), abierta()
     LivAjustes.llave(motivo)    donde se pega la clave de Claude */
const LivAjustes = (() => {
const $ = id => document.getElementById(id);
let m = null;
function conecta(manos){ m = manos; }

const enHoja=()=>!!$('ajuste').open;
function abreAjuste(cual){
  if(!m.estado())return;
  dichoAjuste('');
  if(!enHoja())$('ajuste').showModal();
  $('ajuste').dataset.cual=cual;
  for(const b of $('ajusteLados').children)b.setAttribute('aria-pressed',String(b.dataset.ajuste===cual));
  $('ajusteCuerpo').replaceChildren();
  m.apartados[cual]();
}
function cierraAjuste(){LivAtenta.finPrueba();$('ajusteCuerpo').replaceChildren();if(enHoja())$('ajuste').close()}
function ponAjuste(caja){
  if(enHoja()){$('ajusteCuerpo').replaceChildren(caja);return}
  $('hablado').append(caja);
  m.miraHilos();
}
// `hecho`: ya se ha guardado; en la hoja se vuelve a ensenar el apartado como ha quedado. Si no, se cierra.
function quitaAjuste(caja,hecho){
  caja.remove();
  if(enHoja()){
    if(!hecho){cierraAjuste();return}
    const cual=$('ajuste').dataset.cual;
    if(cual==='clave')$('ajusteCuerpo').replaceChildren();
    else queueMicrotask(()=>{if(enHoja()&&$('ajuste').dataset.cual===cual&&!$('ajusteCuerpo').childElementCount)m.apartados[cual]()});
    return;
  }
  m.miraHilos();
}
function dichoAjuste(texto,clase){
  if(texto&&!enHoja()){m.di(texto,clase);return}
  $('ajusteDice').textContent=texto;$('ajusteDice').hidden=!texto;
}

// ───── La clave ─────────────────────
// Sale sola cuando no hay clave. Con `motivo` sale aunque haya una: para cambiarla
// con el boton «clave», o porque Claude ha rechazado la que estaba puesta.
function pideLlave(motivo=''){
  const vieja=$('llave');
  if(m.estado().clave&&!motivo){if(vieja)vieja.remove();return}
  if(vieja){if(!motivo)return;vieja.remove()}
  const caja=document.createElement('form');
  caja.className='llave';caja.id='llave';
  const texto=document.createElement('p');
  const fuerte=document.createElement('b');
  fuerte.textContent=motivo||'Falta tu clave de Claude.';
  texto.append(fuerte,' Entra en platform.claude.com, abre «API keys», crea una y pégala aquí. '
    +'Se guarda solo en este PC y no se vuelve a enseñar.');
  const campo=document.createElement('input');
  campo.type='password';campo.placeholder='sk-ant-…';campo.autocomplete='off';
  campo.setAttribute('aria-label','Clave de Claude');
  const boton=document.createElement('button');
  boton.type='submit';boton.textContent='guardar';
  caja.append(texto,campo,boton);
  if(m.estado().clave){
    // Hay una puesta: se puede dejar como esta.
    const deja=document.createElement('button');
    deja.type='button';deja.textContent='cancelar';deja.className='sobra';
    deja.onclick=()=>quitaAjuste(caja);
    caja.append(deja);
  }
  caja.onsubmit=async e=>{
    e.preventDefault();
    boton.disabled=true;
    try{
      // El servidor pregunta a Claude si vale antes de guardarla. Si la rechaza,
      // el fallo sale aqui, la caja sigue abierta y la clave anterior sigue puesta.
      m.cambia(await m.dame('clave',{clave:campo.value}));
      campo.value='';
      quitaAjuste(caja,true);
      m.aviso();
      m.pintaEstado();
      dichoAjuste((m.estado().clave_comprobada?'Clave guardada: Claude la acepta.'
          :'Clave guardada, pero no he podido comprobarla: no hay conexión con Claude.')
        +(m.estado().modo?' Ya puedes '+(m.estado().modo==='linea'||m.estado().oido.listo?'hablarme':'escribirme')+'.':''),'hace');
    }catch(err){m.fallo(err)}
    finally{boton.disabled=false}
  };
  ponAjuste(caja);
}

return { conecta, abre: abreAjuste, cierra: cierraAjuste, pon: ponAjuste, quita: quitaAjuste, dice: dichoAjuste, abierta: enHoja, llave: pideLlave };
})();
