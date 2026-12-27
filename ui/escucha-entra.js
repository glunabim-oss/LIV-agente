'use strict';
/* El microfono, a trozos de 100 ms en PCM de 16 bits, para el oido en directo (escucha.js). */
class Entra extends AudioWorkletProcessor{
  constructor(){super();this.trozo=new Int16Array(1600);this.van=0;this.suma=0}
  process(entradas){
    const canal=entradas[0]&&entradas[0][0];
    if(canal)for(const crudo of canal){
      const x=Math.max(-1,Math.min(1,crudo));
      this.suma+=x*x;
      this.trozo[this.van++]=Math.round(x*(x<0?32768:32767));
      if(this.van===this.trozo.length){
        const lleno=this.trozo;
        this.port.postMessage({pcm:lleno.buffer,fuerza:Math.sqrt(this.suma/this.van)},[lleno.buffer]);
        this.trozo=new Int16Array(1600);this.van=0;this.suma=0;
      }
    }
    return true;
  }
}
registerProcessor('liv-entra',Entra);
