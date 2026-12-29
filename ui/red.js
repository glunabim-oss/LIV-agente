'use strict';
/* Hablar con el servidor de LIV, y nada mas: ni pinta ni decide.
     const {pide, dame, lee, alEchar} = LivRed.crea(llave)
     alEchar(f)                            f() si LIV contesta que esta bloqueada con el PIN
     pide(ruta, cuerpo, audio, mas)        una peticion. `audio` dice que el cuerpo son bytes tal cual: `true` es lo dicho al
                                           microfono; un texto, la clase de lo que va (un archivo, la imagen de la firma). `mas`, cabeceras de mas
     dame(ruta, cuerpo)                    lo mismo, y lo que contesta
     lee(ruta, cuerpo, audio, mas, pasa)   un turno: llega a lineas, y cada una es algo que acaba de pasar */
const LivRed = (() => {
const DE_FUERA = typeof location === 'object' && location.protocol === 'https:';      // LIV en su servidor; en el PC es http y de casa
/** @typedef {{t: string, turno?: string, sec?: number}} Evento */

/** @param {string} llave */
function crea(llave){
  let echado = () => {};
  async function pide(ruta, cuerpo = {}, audio = false, mas = {}){
    let r;
    try{
      r = await fetch('/api/' + ruta, {method:'POST',
        headers:{'X-Liv':llave, 'Content-Type':audio === true ? 'audio/wav' : audio || 'application/json', ...mas},
        body:audio ? cuerpo : JSON.stringify(cuerpo)});
    }catch(e){ throw Error(DE_FUERA ? 'No llego a LIV. Comprueba que hay internet.' : 'LIV no contesta. Si la cerraste, vuelve a abrirla (su icono, o INICIAR_LIV.cmd).'); }
    if(!r.ok){
      let d = {};
      try{ d = await r.json(); }catch(e){}
      if(DE_FUERA && (d.codigo === 'SESION_FUERA' || d.codigo === 'SIN_LLAVE')) location.replace('/');      // a poner el PIN otra vez
      if(d.codigo === 'PESTILLO') echado();          // hace falta el PIN: lo pide su pantalla
      const mal = Error((d.error || 'No se ha podido.') + (d.codigo ? ' [' + d.codigo + ']' : ''));
      mal.codigo = d.codigo || '';
      mal.dicho = true;                            // LIV ha contestado que no: no es que se haya cortado
      throw mal;
    }
    // Un enlace que se ha pulsado con LIV en el servidor: lo abre este navegador, que es donde esta la persona.
    const va = DE_FUERA && r.headers.get('X-Abre');
    if(va && /^https?:/i.test(va)) window.open(va, '_blank', 'noopener');
    return r;
  }
  const dame = async (ruta, cuerpo) => (await pide(ruta, cuerpo)).json();
  /** @param {(ev: Evento) => void} pasa */
  async function lee(ruta, cuerpo, audio, mas, pasa){
    const r = await pide(ruta, cuerpo, audio, mas);
    const lector = r.body.getReader(), letras = new TextDecoder();
    let resto = '';
    for(;;){
      const {done, value} = await lector.read();
      if(done) break;
      resto += letras.decode(value, {stream:true});
      let corte;
      while((corte = resto.indexOf('\n')) >= 0){
        const linea = resto.slice(0, corte).trim();
        resto = resto.slice(corte + 1);
        if(linea) pasa(JSON.parse(linea));
      }
    }
  }
  return {pide, dame, lee, alEchar:f => { echado = f; }};
}
return Object.freeze({crea});
})();
