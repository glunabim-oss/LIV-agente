'use strict';
/* Seguir donde se estaba. El turno vive en el servidor: si la ventana se recarga o se corta la conexion, aqui se sabe
   hasta que linea se habia visto y se pide el resto. Quien dice como acabo un turno es su `fin`; sin el, se corto.
     const s = LivSesion.crea({dame, pasa, espera})
     s.empieza()      va a empezar un turno
     s.recibe(ev)     una linea: la cuenta y la pasa, una sola vez
     s.acabado()      si ya ha llegado su `fin`
     s.cual()         el id del turno, si se sabe
     s.sigue()        pedir lo que falta hasta el `fin`. Falla si no hay nada que seguir */
const LivSesion = (() => {
const CADA = 1200, INTENTOS = 12;                  // si LIV no contesta, unos quince segundos

/** `antes`: el turno que se vio justo antes de este: si es lo que contesta LIV, este no llego a empezar.
    @param {{dame: Function, pasa: Function, espera?: Function, antes?: string}} manos */
function crea(manos){
  let id = '', sec = 0, fin = true, antes = manos.antes || '';
  const espera = manos.espera || (ms => new Promise(r => setTimeout(r, ms)));
  function empieza(){ antes = id || antes; id = ''; sec = 0; fin = false; }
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
    for(let mal = 0; !fin;){
      let d;
      try{ d = await manos.dame('sesion', {turno:id, sec}); mal = 0; }
      catch(e){
        if(e.dicho || ++mal >= INTENTOS) throw Error('Se cortó la conexión con LIV a mitad de lo que hacía. Vuelve a abrir INICIAR_LIV.cmd: al abrirse te dirá si quedó algo a medias.');
        await espera(CADA);
        continue;
      }
      const t = d && d.turno;
      // Otro turno, o ninguno: aquel no llego a empezar, o LIV se ha cerrado y vuelto a abrir.
      if(!t || (id ? t.id !== id : t.id === antes)) throw Error('Se cortó la conexión con LIV y eso no llegó a hacerse. Pídemelo otra vez.');
      for(const ev of t.eventos) recibe(ev);
      if(!t.marcha) fin = true;
      if(!fin) await espera(CADA);
    }
  }
  /** Lo que ya habia pasado antes de abrir esta ventana: desde ahi se sigue. */
  function retoma(turno){ id = turno.id; sec = 0; fin = false; }
  return {empieza, recibe, sigue, retoma, acabado:() => fin, cual:() => id};
}
return Object.freeze({crea});
})();
