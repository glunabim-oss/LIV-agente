'use strict';
/* En la tablet y el celular LIV va siempre a pantalla completa: nunca con la banda de la direccion, como una pagina. No hay boton para quitarla.
   La app ya se abre asi (liv.webmanifest). Donde no, porque se instalo antes o la tablet le pone la banda igual, se pone al tocarla; y si se sale
   (deslizando desde el borde, que Android siempre lo deja), vuelve con el toque siguiente. El navegador solo lo concede con un toque.
   La app de Android lo hace ella. En la entrada, abierta en una pestana, no: hace falta la barra del navegador para instalarla. */
(() => {
const modo = x => matchMedia('(display-mode: ' + x + ')').matches;
const falta = () => typeof LivApp === 'undefined' && document.fullscreenEnabled && !document.fullscreenElement && !modo('fullscreen')
  && matchMedia('(pointer: coarse)').matches && (location.pathname !== '/' || modo('standalone'));
// En la ventana y al final: primero hace lo suyo lo que se ha tocado. Elegir un archivo tambien necesita ese toque, y va antes.
addEventListener('click', () => { if(falta()) document.documentElement.requestFullscreen({navigationUI:'hide'}).catch(() => {}); });
})();
