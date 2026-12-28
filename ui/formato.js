'use strict';
/* Lo que LIV escribe, con su estructura: titulos, listas, tablas, codigo y negritas.

     LivFormato.pinta(caja, crudo)   deja en `caja` ese texto; sin formato que pintar, tal cual
     LivFormato.pinta(caja, crudo, enlaza)   y con los [[enlaces]] de una nota: enlaza(nombre, dicho) da el boton, o nada
     LivFormato.pinta(caja, crudo, enlaza, foto)   y con las figuras de un informe, `![pie](fig:3)`: foto(3, pie) da lo que se pinta

   Todo entra como texto (textContent): de lo que escribe el modelo no se interpreta HTML, y los enlaces
   se leen pero no se pulsan. Se llama con cada trozo que llega, asi que aguanta un texto a medias. */
const LivFormato=(()=>{
  const LEIDA=160;                                 // de aqui en adelante es para leer: letra de lectura y a la izquierda
  const crea=(tag,texto)=>{const e=document.createElement(tag);if(texto!==undefined)e.textContent=texto;return e};
  const TITULO=/^\s{0,3}#{1,6}\s+(.+?)\s*#*$/, PUNTO=/^(\s*)[-*•]\s+(.*)$/, NUMERO=/^(\s*)(\d{1,3})[.)]\s+(.*)$/;
  const RAYA=/^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;
  // Dentro de un renglon: **negrita**, `codigo` y [texto](enlace), del que queda el texto.
  function dentro(caja,texto){
    const limpio=String(texto).replace(/\[([^\]\n]+)\]\((?:https?:|mailto:)[^)\s]*\)/g,'$1');
    let ultimo=0;
    for(const m of limpio.matchAll(/\*\*(?=\S)([^*\n]+?)\*\*|`([^`\n]+)`|\[\[([^\[\]|#\n]+)(?:#[^\[\]|\n]*)?(?:\|([^\[\]\n]*))?\]\]/g)){
      if(m.index>ultimo)caja.append(suelto(limpio.slice(ultimo,m.index)));
      if(m[3]!==undefined){
        const dicho=m[4]||m[3];
        caja.append((enlaces&&enlaces(m[3].trim(),dicho))||suelto(dicho));
      }else caja.append(m[1]!==undefined?crea('strong',m[1]):crea('code',m[2]));
      ultimo=m.index+m[0].length;
    }
    if(ultimo<limpio.length||!ultimo)caja.append(suelto(limpio.slice(ultimo)));
    return caja;
  }
  let enlaces=null, fotos=null;                    // quien hace los [[enlaces]] y las figuras de lo que se esta pintando
  const FIGURA=/^\s*!\[([^\]\n]*)\]\(fig:(\d+)\)\s*$/;
  const suelto=t=>t.replace(/\*\*/g,'');           // una negrita sin cerrar: aun esta llegando
  const celdas=l=>l.trim().replace(/^\||\|$/g,'').split('|').map(c=>c.trim());
  function trozos(crudo){
    const lineas=String(crudo).replace(/\r/g,'').split('\n'), salen=[];
    let i=0;
    while(i<lineas.length){
      const l=lineas[i];
      if(!l.trim()){i++;continue}
      if(/^\s*```/.test(l)){
        const van=[];
        for(i++;i<lineas.length&&!/^\s*```/.test(lineas[i]);i++)van.push(lineas[i]);
        i++;
        const pre=crea('pre');pre.append(crea('code',van.join('\n')));salen.push(pre);
        continue;
      }
      const t=TITULO.exec(l);
      if(t){
        const h=dentro(crea('h4'),t[1].replace(/\*\*/g,''));
        if(h.dataset)h.dataset.nivel=/#+/.exec(l)[0].length;            // para quien los distinga (un informe)
        salen.push(h);i++;continue;
      }
      const f=fotos&&FIGURA.exec(l);
      if(f){salen.push(fotos(Number(f[2]),f[1]));i++;continue}
      if(/^\s*\|/.test(l)){
        const van=[];
        for(;i<lineas.length&&/^\s*\|/.test(lineas[i]);i++)van.push(lineas[i]);
        salen.push(tabla(van));
        continue;
      }
      if(PUNTO.test(l)||NUMERO.test(l)){
        const van=[];
        // Un renglon con sangria detras de un punto es de ese punto; una linea en blanco entre puntos no corta la lista.
        for(;i<lineas.length;i++){
          const x=lineas[i];
          if(PUNTO.test(x)||NUMERO.test(x)||(/^\s{2,}\S/.test(x)&&van.length))van.push(x);
          else if(!x.trim()&&i+1<lineas.length&&(PUNTO.test(lineas[i+1])||NUMERO.test(lineas[i+1])))continue;
          else break;
        }
        salen.push(lista(van));
        continue;
      }
      const van=[];
      for(;i<lineas.length&&lineas[i].trim()&&!TITULO.test(lineas[i])&&!PUNTO.test(lineas[i])&&!NUMERO.test(lineas[i])
          &&!/^\s*(\||```)/.test(lineas[i])&&!(fotos&&FIGURA.test(lineas[i]));i++)van.push(lineas[i].trim());
      salen.push(dentro(crea('p'),van.join('\n')));
    }
    return salen;
  }
  function lista(lineas){
    const abre=l=>{
      const n=NUMERO.exec(l), caja=crea(n?'ol':'ul');
      if(n&&Number(n[2])>1)caja.start=Number(n[2]);
      return caja;
    };
    const fuera=abre(lineas[0]), base=/^\s*/.exec(lineas[0])[0].length;
    let sub=null, ultimo=null;
    for(const l of lineas){
      const m=PUNTO.exec(l)||NUMERO.exec(l);
      if(!m){if(ultimo){ultimo.append(' ');dentro(ultimo,l.trim())}continue}
      const li=dentro(crea('li'),m[m.length-1]);
      if(m[1].length>=base+2&&fuera.lastLi){
        if(!sub){sub=abre(l);fuera.lastLi.append(sub)}
        sub.append(li);
      }else{fuera.append(li);fuera.lastLi=li;sub=null}
      ultimo=li;
    }
    return fuera;
  }
  function tabla(lineas){
    const con=lineas.length>1&&RAYA.test(lineas[1]), caja=crea('div'), t=crea('table');
    caja.className='tabla';
    const cuerpo=crea('tbody');
    const cuantas=celdas(lineas[0]).length;
    lineas.forEach((l,i)=>{
      if(RAYA.test(l)&&i)return;
      const fila=crea('tr'), van=celdas(l);
      for(let k=0;k<cuantas;k++){
        const c=dentro(crea(con&&!i?'th':'td'),van[k]||'');
        if(/^[-+]?[\d.,]+(\s*[%°a-zA-Z²³/$€]{0,6})?$/.test(van[k]||''))c.className='num';
        fila.append(c);
      }
      if(con&&!i){const cabeza=crea('thead');cabeza.append(fila);t.append(cabeza)}else cuerpo.append(fila);
    });
    t.append(cuerpo);caja.append(t);
    return caja;
  }
  const HAY=/(^|\n)\s*(#{1,6}\s+\S|[-*•]\s+\S|\d{1,3}[.)]\s+\S|\||```)|\*\*|`[^`\n]+`|\]\((https?:|mailto:)|\[\[[^\[\]\n]+\]\]/;
  function pinta(caja,crudo,enlaza,foto){
    enlaces=enlaza||null;fotos=foto||null;
    const texto=String(crudo==null?'':crudo), con=HAY.test(texto)||!!(fotos&&texto.split('\n').some(l=>FIGURA.test(l)));
    if(con)caja.replaceChildren(...trozos(texto));
    else caja.textContent=texto;
    caja.classList.toggle('leida',con||texto.length>LEIDA);
    return caja;
  }
  return Object.freeze({pinta});
})();
