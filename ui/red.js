'use strict';
/* LIV como una red de luz: quien no quiere verla como persona la ve asi (Ajustes, «Como se me ve»; lo lleva
   video.js). Es una cupula geodesica con un nucleo dentro, y cada nudo hace de neurona: se enciende y pasa la
   senal a uno de los suyos, que hace lo mismo. Nada esta grabado, asi que no se repite.

   Que esta haciendo y cuanto suena la voz se lo pregunta a LivCara. En espera gira despacio y salta alguna
   chispa; al oir se activa por fuera, de donde le llega; al pensar gira mas y la recorren muchas; al hablar se
   enciende el nucleo con la voz, y cada golpe de voz lanza una onda de luz del centro al borde. Al callar se
   apaga poco a poco. El tamano no cambia nunca: solo cambia la luz.

   Va en un lienzo 2D: no hace falta tarjeta grafica. */
const LivRed = (() => {
const lienzo = document.getElementById('red');
const x = lienzo && typeof lienzo.getContext === 'function' ? lienzo.getContext('2d') : null;
const CALMA = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const TONOS = {                          // de abajo arriba, segun <body data-color>
  azul:    [[96, 104, 255], [0, 98, 250], [0, 184, 255]],
  natural: [[142, 82, 245], [0, 150, 226], [0, 196, 142]],
};
const MAXIMO = 150;                      // senales a la vez
const INCLINA = .22, VUELTA = 2*Math.PI;

/* ---------- la forma ---------- */
// Un icosaedro con cada cara partida en triangulos y llevado a la esfera; dentro, otro pequeno, unido a el.
function geodesica(){
  const f = (1 + Math.sqrt(5))/2, PARTES = 3, DENTRO = .42;
  const V = [[-1,f,0],[1,f,0],[-1,-f,0],[1,-f,0],[0,-1,f],[0,1,f],[0,-1,-f],[0,1,-f],[f,0,-1],[f,0,1],[-f,0,-1],[-f,0,1]];
  const CARAS = [[0,11,5],[0,5,1],[0,1,7],[0,7,10],[0,10,11],[1,5,9],[5,11,4],[11,10,2],[10,7,6],[7,1,8],
    [3,9,4],[3,4,2],[3,2,6],[3,6,8],[3,8,9],[4,9,5],[2,4,11],[6,2,10],[8,6,7],[9,8,1]];
  const nudos = [], lados = [], cual = {}, hay = new Set();
  const nudo = (v, radio, gordo) => {
    const r = Math.hypot(...v)/radio;
    nudos.push({x: v[0]/r, y: v[1]/r, z: v[2]/r, gordo, on: 0, late: Math.random()*VUELTA, junto: []});
    return nudos.length - 1;
  };
  const une = (a, b) => {
    const clave = Math.min(a, b) + '-' + Math.max(a, b);
    if(a === b || hay.has(clave)) return;
    hay.add(clave); lados.push([a, b]); nudos[a].junto.push(b); nudos[b].junto.push(a);
  };
  const lejos = (a, b) => Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z);
  for(const [a, b, c] of CARAS){
    const de = {};
    for(let i = 0; i <= PARTES; i++) for(let j = 0; j <= PARTES - i; j++){
      const v = [0, 1, 2].map(n => V[a][n]*i + V[b][n]*j + V[c][n]*(PARTES - i - j)), r = Math.hypot(...v);
      const clave = v.map(n => Math.round(n/r*500)).join();       // los del borde son tambien de la cara de al lado
      if(cual[clave] === undefined) cual[clave] = nudo(v, 1, .95);
      de[i + ',' + j] = cual[clave];
    }
    for(let i = 0; i <= PARTES; i++) for(let j = 0; j <= PARTES - i; j++) for(const [u, w] of [[1, 0], [0, 1], [1, -1]]){
      const otro = de[(i + u) + ',' + (j + w)];
      if(otro !== undefined) une(de[i + ',' + j], otro);
    }
  }
  const fuera = nudos.length, dentro = V.map(v => nudo(v, DENTRO, 1.5));
  for(const i of dentro){
    let cerca = 0;
    for(let j = 1; j < fuera; j++) if(lejos(nudos[j], nudos[i]) < lejos(nudos[cerca], nudos[i])) cerca = j;
    nudos[cerca].gordo = 1.6;
    une(i, cerca);
    for(const j of dentro) if(j > i && lejos(nudos[i], nudos[j]) < DENTRO*1.1) une(i, j);
  }
  return {nudos, lados, fuera};
}

/* ---------- como se mueve ---------- */
let forma = null, senales = [], puesta = false, antes = 0, quieta = '';
let t = 0, giro = 0, debe = 0, voz = 0, oye = 0, piensa = 0;
let ondas = [], media = 0, ultima = -9;   // las ondas de luz en marcha: por donde van (0 el centro, 1 el borde) y cuanto brillan
const uno = n => Math.floor(Math.random()*n);
function lanza(de, viene, vida){
  const a = forma.nudos[de].junto.filter(j => j !== viene);
  if(a.length && senales.length < MAXIMO) senales.push({de, a: a[uno(a.length)], va: 0, vida});
}
function anda(dt, fase, nivel){
  const {nudos, fuera} = forma, hacia = (v, a, prisa) => v + (a - v)*(1 - Math.exp(-dt*prisa));
  voz = hacia(voz, fase === 'habla' ? nivel : 0, 9);
  oye = hacia(oye, fase === 'oye' ? 1 : 0, 6);
  piensa = hacia(piensa, fase === 'piensa' ? 1 : 0, 5);
  t += dt; giro += dt*(.13 + .44*piensa);
  // Un golpe de voz es sonar mas que hace un momento: asi vale igual para una voz fuerte que para una floja.
  const golpe = voz > .05 && (voz > media*1.12 && t - ultima > .45 || t - ultima > .90);
  media = hacia(media, voz, 4);
  if(golpe){ ondas.push({va: 0, brilla: .75 + .5*voz}); ultima = t; }
  for(const o of ondas) o.va += dt*1.35;
  ondas = ondas.filter(o => o.va < 1.5);
  // Las que se encienden solas: pocas en espera, muchas al pensar, y al oir y al hablar, segun suene.
  for(debe += dt*(1.6 + 16*piensa + oye*(4 + 22*nivel) + 5*voz); debe > 1; debe--){
    const i = voz > .12 ? fuera + uno(nudos.length - fuera) : uno(oye > .5 ? fuera : nudos.length);
    nudos[i].on = 1;
    lanza(i, -1, 4 + Math.round(4*piensa));
  }
  const llegan = [];
  senales = senales.filter(s => {
    s.va += dt*(1.7 + 1.6*piensa + 1.5*voz);
    if(s.va < 1) return true;
    nudos[s.a].on = 1;
    llegan.push(s);
    return false;
  });
  for(const s of llegan) if(s.vida > 0){
    lanza(s.a, s.de, s.vida - 1);
    if(Math.random() < .16 + .12*piensa) lanza(s.a, s.de, s.vida - 2);
  }
  for(const n of nudos) n.on *= Math.exp(-dt*2.6);
}

/* ---------- como se pinta ---------- */
const PASOS = 32, tintas = {};           // de cada color, sus tonos de abajo arriba y el brillo de cada uno
function tinta(cual){
  if(tintas[cual]) return tintas[cual];
  const [a, b, c] = TONOS[cual], entre = (u, v, m) => u.map((n, i) => Math.round(n + (v[i] - n)*m)).join();
  const tonos = Array.from({length: PASOS + 1}, (_, i) => i < PASOS/2 ? entre(a, b, i*2/PASOS) : entre(b, c, i*2/PASOS - 1));
  const brillos = tonos.map(tono => {
    const h = document.createElement('canvas'), g = (h.width = h.height = 64, h.getContext('2d'));
    const d = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    d.addColorStop(0, `rgba(${tono},.62)`); d.addColorStop(.35, `rgba(${tono},.22)`); d.addColorStop(1, `rgba(${tono},0)`);
    g.fillStyle = d; g.fillRect(0, 0, 64, 64);
    return h;
  });
  return tintas[cual] = {tonos, brillos};
}
const paso = m => Math.round(Math.min(1, Math.max(0, m))*PASOS);
function raya(ax, ay, bx, by, color, ancho){
  x.strokeStyle = color; x.lineWidth = ancho;
  x.beginPath(); x.moveTo(ax, ay); x.lineTo(bx, by); x.stroke();
}
function pinta(cual, escala){
  const {nudos, lados} = forma, {tonos, brillos} = tinta(cual), W = lienzo.width, H = lienzo.height;
  const cabe = Math.min(W, H), K = cabe*.40, u = Math.max(cabe/420, .6*escala);       // en pequeno, los trazos no se pierden
  const cg = Math.cos(giro), sg = Math.sin(giro), ci = Math.cos(INCLINA), si = Math.sin(INCLINA);
  const tenue = .8 - .45*Math.min(1, voz*3);                       // al hablar, las senales sueltas se apartan: que se vea la onda
  const late = Math.min(1, voz*1.4);                              // cuanto se enciende el nucleo
  for(const n of nudos){
    const dentro = Math.hypot(n.x, n.y, n.z) < .6, k = 1 + .010*Math.sin(t*.9 + n.late);
    const a = (n.x*cg - n.z*sg)*k, b = (n.x*sg + n.z*cg)*k, y = n.y*k*ci - b*si;
    n.cerca = Math.min(1, Math.max(0, (n.y*k*si + b*ci + 1)/2));
    const f = K/(1.16 - .18*n.cerca);
    n.X = W/2 + a*f; n.Y = H/2 - y*f;
    n.m = .5 + n.y*.42 + .12*Math.sin(t*.4 + n.x*2);
    let luz = late*(dentro ? 1.1 : .12*n.cerca);
    const lejos = Math.hypot(n.X - W/2, n.Y - H/2)/K;
    for(const o of ondas) luz += o.brilla*Math.exp(-(((lejos - o.va)/.10)**2))*(.45 + .55*n.cerca);
    n.luz = Math.min(1, Math.max(n.on*tenue, luz));
  }
  x.clearRect(0, 0, W, H);
  x.lineCap = 'round';
  x.globalAlpha = .28;
  x.drawImage(brillos[PASOS], W/2 - K*1.15, H/2 - K*1.15, K*2.3, K*2.3);
  if(late > .01){
    x.globalAlpha = late;
    x.drawImage(brillos[PASOS*.7 | 0], W/2 - K*.95, H/2 - K*.95, K*1.9, K*1.9);
  }
  x.globalAlpha = 1;
  for(const [i, j] of lados){
    const p = nudos[i], q = nudos[j], z = (p.cerca + q.cerca)/2, on = Math.max((p.luz + q.luz)/2, p.on*tenue, q.on*tenue);
    raya(p.X, p.Y, q.X, q.Y, `rgba(${tonos[paso((p.m + q.m)/2)]},${(.08 + .30*z*z + .45*on).toFixed(3)})`, (.6 + .7*z + .5*on)*u);
  }
  for(const s of senales){
    const p = nudos[s.de], q = nudos[s.a], z = (p.cerca + q.cerca)/2, cola = Math.max(0, s.va - .45), d = (5 + 8*z)*u;
    const ax = p.X + (q.X - p.X)*cola, ay = p.Y + (q.Y - p.Y)*cola, bx = p.X + (q.X - p.X)*s.va, by = p.Y + (q.Y - p.Y)*s.va;
    const g = x.createLinearGradient(ax, ay, bx, by), tono = tonos[paso((p.m + q.m)/2)];
    g.addColorStop(0, `rgba(${tono},0)`); g.addColorStop(1, `rgba(${tono},${(.35 + .6*z).toFixed(3)})`);
    raya(ax, ay, bx, by, g, (1.3 + 1.7*z)*u);
    x.drawImage(brillos[PASOS], bx - d, by - d, 2*d, 2*d);
  }
  for(const n of [...nudos].sort((a, b) => a.cerca - b.cerca)){
    const r = (1 + 2*n.cerca)*n.gordo*(1 + .30*n.luz)*u, h = r*(3.2 + 2.6*n.luz), i = paso(n.m);
    x.globalAlpha = Math.min(1, .22 + .35*n.cerca + .6*n.luz);
    x.drawImage(brillos[i], n.X - h, n.Y - h, 2*h, 2*h);
    x.globalAlpha = 1;
    x.fillStyle = `rgba(${tonos[i]},${(.28 + .70*n.cerca).toFixed(3)})`;
    x.beginPath(); x.arc(n.X, n.Y, r, 0, VUELTA); x.fill();
    if(n.luz > .12 || n.gordo > 1.4){                              // encendido, el centro es blanco
      x.fillStyle = `rgba(255,255,255,${(Math.max(n.luz, .5)*n.cerca*.95).toFixed(3)})`;
      x.beginPath(); x.arc(n.X, n.Y, r*.48, 0, VUELTA); x.fill();
    }
  }
}
function cuadro(ahora){
  if(!puesta) return;
  requestAnimationFrame(cuadro);
  if(document.hidden || ahora - antes < 14) return;               // en una pantalla rapida no hace falta pintar tanto
  const dt = Math.min(.05, (ahora - antes)/1000);
  antes = ahora;
  const escala = Math.min(2, window.devicePixelRatio || 1);
  const ancho = Math.round(lienzo.clientWidth*escala), alto = Math.round(lienzo.clientHeight*escala);
  if(!ancho || !alto) return;
  const fase = LivCara.fase(), color = TONOS[document.body.dataset.color] ? document.body.dataset.color : 'azul';
  // Con «menos movimiento», en espera se queda quieta: solo se vuelve a pintar si cambia de tamano o de color.
  const como = CALMA && fase === 'espera' ? [ancho, alto, color].join() : '';
  if(como && como === quieta) return;
  quieta = como;
  if(lienzo.width !== ancho || lienzo.height !== alto){ lienzo.width = ancho; lienzo.height = alto; }
  if(como){ senales = []; ondas = []; voz = oye = piensa = media = 0; for(const n of forma.nudos) n.on = 0; }
  else anda(CALMA ? dt*.4 : dt, fase, LivCara.fuerza());
  pinta(color, escala);
}

// Un clic en ella la calla, como en el retrato, que es quien lo atiende.
if(lienzo) lienzo.addEventListener('click', () => { const retrato = document.getElementById('nucleo'); if(retrato) retrato.click(); });
if(x) document.body.dataset.red = '';    // la hoja de estilos ensena entonces las opciones de Ajustes, aunque no haya clips

return Object.freeze({
  hay: () => !!x,
  pon(si){
    if(!x || puesta === !!si) return;
    puesta = !!si;
    if(!puesta) return;
    forma = forma || geodesica();
    quieta = ''; antes = performance.now();
    requestAnimationFrame(cuadro);
  },
  // Que si: se enciende entera, de dentro afuera.
  destello(){
    if(!puesta || CALMA) return false;
    for(let i = forma.fuera; i < forma.nudos.length; i++){ forma.nudos[i].on = 1; lanza(i, -1, 3); lanza(i, -1, 3); }
    return true;
  },
  cuantas: () => senales.length,                                  // senales y ondas en marcha: para las pruebas
  ondas: () => ondas.length,
  forma: () => forma,
});
})();
