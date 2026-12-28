'use strict';
/* LIV como tinta de luz: quien no quiere verla como persona la ve asi (Ajustes, «Como se me ve»; lo lleva
   video.js). Es una nube de tinta en agua, en los tonos de LIV, que se pliega sobre si misma. La calcula entera
   la tarjeta grafica, punto por punto: no hay nada grabado, y no se repite.

   Que esta haciendo y cuanto suena la voz se lo pregunta a LivCara. Callada es tenue y casi no se mueve; al oir
   baja un poco, hacia el microfono; al pensar se arremolina. Al hablar toma todo su color, se le enciende el centro
   y la voz la agita y le saca ondas de luz del centro al borde; al callar se apaga y se calma. No cambia de tamano.

   Se pinta con menos puntos de los que tiene la pantalla, que en algo tan suave no se nota, y si aun asi el PC va
   justo, con menos todavia. Sin WebGL no se ofrece. */
const LivTinta = (() => {
const lienzo = document.getElementById('tinta');
const CALMA = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const TONOS = {                          // segun <body data-color>
  azul:    [.43, .34, 1,    0, .36, .98,   0, .76, 1],
  natural: [.56, .32, .96,  0, .59, .89,   0, .77, .56],
};
const VUELTA = 2*Math.PI, LADO = 460, DETALLES = [1, .8, .62, .48, .36];      // LADO: puntos del lado corto, como mucho

const VERTICES = 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}';
const PUNTOS = `precision highp float;
uniform vec2 medida;
uniform vec3 tonos[3];
uniform vec4 corre, corre2;              // por donde va cada capa de la tinta
uniform vec4 fases;                      // dos olas de la voz, el vaiven y el remolino
uniform float voz, oye, piensa, brillo, animo;   // animo: de 0, callada, a 1, hablando
mat2 gira(float a){ float c=cos(a), s=sin(a); return mat2(c,s,-s,c); }
float azar(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
float ruido(vec2 p){
  vec2 i=floor(p), f=fract(p); f=f*f*f*(f*(f*6.-15.)+10.);
  return mix(mix(azar(i),azar(i+vec2(1,0)),f.x),mix(azar(i+vec2(0,1)),azar(i+vec2(1,1)),f.x),f.y);
}
float nube(vec2 p){
  float a=.5, s=0.; mat2 g=gira(.6);
  for(int i=0;i<4;i++){ s+=a*ruido(p); p=g*p*2.03+1.7; a*=.5; }
  return s/.94;
}
vec3 tono(float m){ m=clamp(m,0.,1.); return m<.5?mix(tonos[0],tonos[1],m*2.):mix(tonos[1],tonos[2],m*2.-1.); }
void main(){
  vec2 q=(gl_FragCoord.xy-.5*medida)/min(medida.y,medida.x/1.28)*2.75, p=q;
  vec2 orilla=1.-smoothstep(.80,1.,abs(gl_FragCoord.xy/medida*2.-1.));        // nunca se corta en el borde del lienzo
  p.x*=.92; p.y+=oye*.14;
  float cerca=exp(-dot(p,p)*.5);
  p+=voz*.26*vec2(sin(p.y*4.2-fases.x),cos(p.x*4.6+fases.y))*cerca;
  p=gira(fases.z+.7*piensa*exp(-dot(p,p)*1.6)*fases.w)*p;
  vec2 a=vec2(nube(p*1.35+corre.xy),nube(p*1.35+vec2(5.2,0.)+corre.zw));
  vec2 b=vec2(nube(p*1.5+2.6*a+vec2(1.7,9.2)+corre2.xy),nube(p*1.5+2.6*a+vec2(8.3,2.8)+corre2.zw));
  vec2 c=p*1.25+2.9*b; float f=nube(c);
  vec2 w=p+(a-.5)*1.15+(b-.5)*.75;
  float masa=1.-smoothstep(.12,1.02,length(w*vec2(.80,1.18)));
  float hay=masa*smoothstep(.10,.86,f*.75+masa*.55-.10)*orilla.x*orilla.y;
  if(hay<.004){ gl_FragColor=vec4(0.); return; }
  float pliegue=smoothstep(.38,.72,f)*.6+.4*b.x;
  float luz=clamp(.5+(nube(c+vec2(0.,.06))-f-(nube(c+vec2(.06,0.))-f)*.6)*7.,0.,1.);
  vec3 k=tono(.50+(b.x-.5)*2.+(a.y-.5)*1.1+q.x*.18);
  float lejos=length(w*vec2(.80,1.18)), onda=pow(.5+.5*sin(lejos*13.-fases.x),7.)*smoothstep(1.,.35,lejos);  // salen del centro con la voz
  k=mix(k*.80,mix(k,vec3(.88,.97,1.),.72),luz*pliegue*1.15);
  // El fondo es claro: encenderse es tomar color, no aclararse. Lo blanco, solo en la cresta de cada onda y en el centro.
  float viva=animo*animo, centro=exp(-dot(w,w)*5.);
  k=mix(mix(k,vec3(.74,.86,1.),.26),k,animo);
  k=mix(k,k*mix(tonos[0],tonos[1],.55)*1.25,viva*(.34+.30*voz)*(1.-.75*onda));
  k=mix(k,tonos[1],viva*centro*.45);
  k=mix(k,vec3(.72,.96,1.),clamp(voz*1.25,0.,1.)*onda*.80);
  k=mix(k,vec3(.90,.99,1.),min(.95,voz*1.1+brillo)*exp(-dot(w,w)*26.));
  float opaco=clamp(hay*1.25,0.,1.)*mix(.74,1.,animo);
  gl_FragColor=vec4(clamp(k,0.,1.)*opaco,opaco);
}`;

/* ---------- la tarjeta grafica ---------- */
let gl = null, sitio = {};
function prepara(){
  if(!lienzo || typeof lienzo.getContext !== 'function') return false;
  gl = lienzo.getContext('webgl', {alpha: true, premultipliedAlpha: true, antialias: false, depth: false, powerPreference: 'low-power'});
  if(!gl) return false;
  const programa = gl.createProgram();
  for(const [clase, texto] of [[gl.VERTEX_SHADER, VERTICES], [gl.FRAGMENT_SHADER, PUNTOS]]){
    const parte = gl.createShader(clase);
    gl.shaderSource(parte, texto); gl.compileShader(parte); gl.attachShader(programa, parte);
  }
  gl.bindAttribLocation(programa, 0, 'a');
  gl.linkProgram(programa);
  if(!gl.getProgramParameter(programa, gl.LINK_STATUS)){ gl = null; return false; }             // una grafica que no puede con ella
  gl.useProgram(programa);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  sitio = {};
  for(const nombre of ['medida', 'tonos', 'corre', 'corre2', 'fases', 'voz', 'oye', 'piensa', 'brillo', 'animo']) sitio[nombre] = gl.getUniformLocation(programa, nombre);
  return true;
}
const puede = prepara();

/* ---------- como se mueve ---------- */
let puesta = false, antes = 0, quieta = '', detalle = 0, lentos = 0, medidos = 0;
let t = 3, ola = 0, remolino = 0, va = 0, voz = 0, oye = 0, piensa = 0, brillo = 0, animo = 0;
function anda(dt, fase, nivel){
  const hacia = (v, a, prisa) => v + (a - v)*(1 - Math.exp(-dt*prisa));
  const suena = fase === 'habla' ? Math.min(1, nivel*1.25) : 0;
  voz = hacia(voz, suena, suena > voz ? 16 : 4);
  oye = hacia(oye, fase === 'oye' ? 1 : 0, 3);
  piensa = hacia(piensa, fase === 'piensa' ? 1 : 0, 3);
  brillo *= Math.exp(-dt*1.6);
  // Hablando se aviva de golpe y no se apaga entre palabra y palabra: solo al callar.
  animo = hacia(animo, {habla: 1, piensa: .6, oye: .4}[fase] || 0, fase === 'habla' ? 7 : 2.2);
  t += dt; ola += dt*(.35 + 6.5*voz); remolino += dt*2.6*piensa;
  va += dt*(.065 + .30*piensa + .05*oye + .22*animo*voz);
}
// Cada capa corre por un circulo grande, y cada uno mide distinto: asi no se repite, y las cuentas de la grafica no
// pierden finura por muchas horas que lleve encendida.
const corre = (prisa, radio, desde) => { const a = desde + va*prisa/radio; return [radio*Math.cos(a), radio*Math.sin(a)]; };
function pinta(color){
  gl.viewport(0, 0, lienzo.width, lienzo.height);
  gl.uniform2f(sitio.medida, lienzo.width, lienzo.height);
  gl.uniform3fv(sitio.tonos, TONOS[color]);
  gl.uniform4f(sitio.corre, ...corre(2, 9, 0), ...corre(1.7, 7, 3));
  gl.uniform4f(sitio.corre2, ...corre(1.41, 8, 5.5), ...corre(1.13, 6, 2.4));
  gl.uniform4f(sitio.fases, ola*1.5 % VUELTA, ola*1.3 % VUELTA, .35*Math.sin(t*.2), Math.sin(remolino*.7));
  for(const [nombre, v] of [['voz', voz], ['oye', oye], ['piensa', piensa], ['brillo', brillo], ['animo', animo]]) gl.uniform1f(sitio[nombre], v);
  gl.drawArrays(gl.TRIANGLES, 0, 3);
}
// Si de cada 40 cuadros mas de la mitad llegan tarde, el PC va justo: se pinta con menos puntos. No vuelve a subir.
function mide(ms){
  if(ms > 400) return;                                                         // venia de estar parada
  medidos++; if(ms > 27) lentos++;
  if(medidos < 40) return;
  if(lentos > 20 && detalle < DETALLES.length - 1) detalle++;
  medidos = lentos = 0;
}
function cuadro(ahora){
  if(!puesta) return;
  requestAnimationFrame(cuadro);
  if(!gl || document.hidden || ahora - antes < 14) return;                     // en una pantalla rapida no hace falta pintar tanto
  const ms = ahora - antes, dt = Math.min(.05, ms/1000), ancho = lienzo.clientWidth, alto = lienzo.clientHeight;
  antes = ahora;
  if(!ancho || !alto) return;
  const escala = Math.min(window.devicePixelRatio || 1, LADO/Math.min(ancho, alto))*DETALLES[detalle];
  const w = Math.max(1, Math.round(ancho*escala)), h = Math.max(1, Math.round(alto*escala));
  const fase = LivCara.fase(), color = TONOS[document.body.dataset.color] ? document.body.dataset.color : 'azul';
  // Con «menos movimiento», en espera se queda quieta: solo se vuelve a pintar si cambia de tamano o de color.
  const como = CALMA && fase === 'espera' ? [w, h, color].join() : '';
  if(como && como === quieta) return;
  quieta = como;
  if(lienzo.width !== w || lienzo.height !== h){ lienzo.width = w; lienzo.height = h; }
  if(como) voz = oye = piensa = brillo = animo = 0;
  else { mide(ms); anda(CALMA ? dt*.4 : dt, fase, LivCara.fuerza()); }
  pinta(color);
}

if(puede){
  // Un clic en ella la calla, como en el retrato, que es quien lo atiende.
  lienzo.addEventListener('click', () => { const retrato = document.getElementById('nucleo'); if(retrato) retrato.click(); });
  // Windows puede quitarle la grafica (al suspender, o al actualizar el controlador): se la vuelve a pedir.
  lienzo.addEventListener('webglcontextlost', ev => { ev.preventDefault(); gl = null; });
  lienzo.addEventListener('webglcontextrestored', () => { prepara(); quieta = ''; });
  document.body.dataset.tinta = '';      // la hoja de estilos ensena entonces las opciones de Ajustes, aunque no haya clips
}

return Object.freeze({
  hay: () => puede,
  pon(si){
    if(!puede || puesta === !!si) return;
    puesta = !!si;
    if(!puesta) return;
    quieta = ''; antes = performance.now(); medidos = lentos = 0;
    requestAnimationFrame(cuadro);
  },
  // Que si: se le enciende el centro.
  destello(){
    if(!puesta || CALMA) return false;
    brillo = .9;
    return true;
  },
  detalle: () => DETALLES[detalle],                                            // para las pruebas
});
})();
