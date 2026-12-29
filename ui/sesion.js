'use strict';
/* Seguir donde se estaba. El turno vive en el servidor: si la ventana se recarga o se corta la conexion, aqui se sabe
   hasta que linea se habia visto y se pide el resto. Quien dice como acabo un turno es su `fin`; sin el, se corto.
     const s = LivSesion.crea({dame, pasa, espera})
     s.empieza()      va a empezar un turno: le pone nombre a la peticion
     s.pedido()       ese nombre, que viaja con ella
     s.recibe(ev)     una linea: la cuenta y la pasa, una sola vez
     s.acabado()      si ya ha llegado su `fin`
     s.cual()         el id del turno, si se sabe
     s.sigue()        pedir lo que falta hasta el `fin`. Falla si no hay nada que seguir
     LivSesion.casa(x)  que LIV es la que contesta: cada vez que se abre, es otra
   Que un turno ya no este no prueba que no se hiciera. Solo se ofrece repetirlo si LIV dice que esa peticion no se hizo, y
   al decirlo la anula: si venia de camino y llega despues, ya no se hace. */
const LivSesion = (() => {
const CADA = 1200, INTENTOS = 12;                  // si LIV no contesta, unos quince segundos
let deCasa = '';
const casa = x => { if(x) deCasa = x; };

// Lo que se dice cuando no se sabe hasta donde llego: que no se sabe, y lo que si consta.
function sinSaber(consta){
  const hay = (consta || []).filter(Boolean);
  return Error('Se cortó a mitad de eso y no sé hasta dónde llegó. ' + (hay.length ? 'Lo que consta en tus planos: ' + hay.join(' · ') + ' De lo demás no lo sé. ' : '')
    + 'Mira cómo quedó antes de volver a pedírmelo.');
}

const nombre = () => typeof crypto === 'object' && crypto.randomUUID ? crypto.randomUUID()
  : 'p-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);

/** @param {{dame: Function, pasa: Function, espera?: Function}} manos */
function crea(manos){
  let id = '', sec = 0, fin = true, con = '', pedido = '';
  const espera = manos.espera || (ms => new Promise(r => setTimeout(r, ms)));
  function empieza(){ id = ''; sec = 0; fin = false; con = deCasa; pedido = nombre(); }
  function recibe(ev){
    if(ev.turno){
      if(ev.turno !== id){ id = ev.turno; sec = 0; }
      if(ev.sec <= sec) return;                    // ya se habia visto
      sec = ev.sec;
    }
    if(ev.t === 'fin') fin = true;
    manos.pasa(ev);
  }
  async function sigue(){
    for(let mal = 0, nada = 0; !fin;){
      let d;
      try{ d = await manos.dame('sesion', id ? {turno:id, sec} : {turno:'', sec, pedido}); mal = 0; }
      catch(e){
        if(e.dicho || ++mal >= INTENTOS) throw Error('Se cortó la conexión con LIV a mitad de lo que hacía. Vuelve a abrirla (su icono, o INICIAR_LIV.cmd): al abrirse te dirá si quedó algo a medias.');
        await espera(CADA);
        continue;
      }
      const t = d && d.turno, misma = !!(d && d.liv && con && d.liv === con);
      if(!id){
        if(!misma) throw sinSaber();               // no se llego a ver nada, y LIV ya no es la misma: no se sabe
        if(d.fue === 'no') throw Error('Se cortó la conexión con LIV y eso no llegó a empezar. Pídemelo otra vez.');
        if(!d.fue || d.fue === 'llega'){           // la ha recibido y aun no ha empezado
          if(++nada >= INTENTOS) throw sinSaber();
          await espera(CADA);
          continue;
        }
        id = d.fue;
      }
      // Se habia visto empezar y ya no esta: LIV se cerro, o vino otro turno detras. Pudo hacer cosas.
      if(!t || t.id !== id) throw sinSaber(d && d.consta);
      for(const ev of t.eventos) recibe(ev);
      if(!t.marcha) fin = true;
      if(!fin) await espera(CADA);
    }
  }
  /** Lo que ya habia pasado antes de abrir esta ventana: desde ahi se sigue. */
  function retoma(turno){ id = turno.id; sec = 0; fin = false; con = deCasa; }
  return {empieza, recibe, sigue, retoma, acabado:() => fin, cual:() => id, pedido:() => pedido};
}
return Object.freeze({crea, casa});
})();
