'use strict';
/* La vista previa de «Trabajar»: el modelo que LIV ha preparado, para girarlo antes de ponerlo en SketchUp.
     LivMaqueta.tarjeta(m, manos)   la tarjeta en la conversacion: el modelo, sus medidas, como va y sus botones
     LivMaqueta.visor(manos)        solo el modelo, para una tarjeta de permiso
   m = {id, boceto, nombre, medidas, aparte, revisado, vale, pegas, sustituye, usd, como, modelo, nuevo, abiertas, guardada}
   manos = {malla(), imagen(), lee(), pon(otraVez), esta(), quita(), cambia(texto), puesta()}.
   La geometria la da el servidor (nucleo/malla3d.py), la misma que va a SketchUp. Un solo WebGL para todas: dibuja aparte y se
   copia en el lienzo de cada una, encima van las medidas. Solo se dibuja cuando algo cambia. Sin WebGL, el dibujo plano. */
const LivMaqueta = (() => {
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto !== undefined) e.textContent = texto; return e; };
const boton = (clase, texto, hace) => { const b = crea('button', clase, texto); b.type = 'button'; b.onclick = hace; return b; };
const llano = e => String((e && e.message) || 'No se ha podido hacer.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
const dolares = n => Number(n).toFixed(2).replace('.', ',') + ' $';
const cifra = n => String(n).replace('.', ',');

/* ---------- las cuentas ---------- */
const VISTAS = [['3D', .62, .36, .38], ['Frente', 0, 0, .02], ['Lado', Math.PI / 2, 0, .02], ['Arriba', 0, Math.PI / 2, .02]];
const TOPE = Math.PI / 2, AIRE = 28;                    // puntos que se dejan alrededor
const por = (a, b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
// Desde donde se mira: a la derecha, hacia arriba y hacia quien mira. El frente del equipo da a -y y z es el alto.
function ejes(giro, alto){
  const cg = Math.cos(giro), sg = Math.sin(giro), ca = Math.cos(alto), sa = Math.sin(alto);
  return {der:[cg, sg, 0], sube:[-sg*sa, cg*sa, ca], hacia:[sg*ca, -cg*ca, sa]};
}
const esquinas = m => [0, 1, 2, 3, 4, 5, 6, 7].map(i => [0, 1, 2].map(k => (i >> k & 1 ? .5 : -.5) * m[k]));
// Cuanto hay que abarcar para que quepa entero, con aire para las medidas. De cerca, lo que esta delante se ve mas grande.
function mitad(medidas, v, forma, alto){
  const q = esquinas(medidas), aire = 1 - Math.min(.4, 2*AIRE / alto);
  let m = Math.hypot(...medidas) / 2;
  for(let n = 0; n < 4; n++){
    const cam = camara({...v, mira:[0, 0, 0], mitad:m}, medidas, forma), p = q.map(e => cam.en(e));
    m *= Math.max(...p.map(e => Math.abs(2*e[0] - 1)), ...p.map(e => Math.abs(2*e[1] - 1)), .01) / aire;
  }
  return m;
}
// De un punto del modelo al lienzo (0..1), y la matriz de lo mismo para la grafica.
function camara(v, medidas, forma){
  const e = ejes(v.giro, v.alto), radio = Math.hypot(...medidas) / 2 + 1, t = Math.tan(v.fov / 2), lejos = v.mitad / t;
  const cerca = Math.max(lejos - radio*2.2, lejos*.02), fondo = lejos + radio*2.2;
  const a = 1 / (t*forma), b = 1 / t, c = -(fondo + cerca) / (fondo - cerca), d = -2*fondo*cerca / (fondo - cerca);
  const [r, s, h] = [e.der, e.sube, e.hacia], [tr, ts, th] = [-por(r, v.mira), -por(s, v.mira), -por(h, v.mira) - lejos];
  const m = [];
  for(let k = 0; k < 3; k++) m.push(a*r[k], b*s[k], c*h[k], -h[k]);
  m.push(a*tr, b*ts, c*th + d, -th);
  return {...e, lejos, t, forma, matriz:new Float32Array(m),
    en(p){ const w = -(por(h, p) + th); return [(a*(por(r, p) + tr)/w + 1) / 2, (1 - b*(por(s, p) + ts)/w) / 2, w]; }};
}
// Que pieza hay debajo de un punto del lienzo (x, y de -1 a 1): la del triangulo mas cercano.
function pieza(g, cam, v, x, y){
  const o = [0, 1, 2].map(k => v.mira[k] + cam.hacia[k]*cam.lejos), P = g.puntos;
  const d = [0, 1, 2].map(k => cam.der[k]*x*cam.t*cam.forma + cam.sube[k]*y*cam.t - cam.hacia[k]);
  let mejor = Infinity, cual = -1;
  for(const [n, desde, hasta] of g.trozos) for(let i = desde*3; i < hasta*3; i += 9){
    const ax = P[i], ay = P[i+1], az = P[i+2], ux = P[i+3]-ax, uy = P[i+4]-ay, uz = P[i+5]-az, wx = P[i+6]-ax, wy = P[i+7]-ay, wz = P[i+8]-az;
    const px = d[1]*wz - d[2]*wy, py = d[2]*wx - d[0]*wz, pz = d[0]*wy - d[1]*wx, det = ux*px + uy*py + uz*pz;
    if(Math.abs(det) < 1e-9) continue;
    const sx = o[0]-ax, sy = o[1]-ay, sz = o[2]-az, a = (sx*px + sy*py + sz*pz) / det;
    if(a < 0 || a > 1) continue;
    const qx = sy*uz - sz*uy, qy = sz*ux - sx*uz, qz = sx*uy - sy*ux, b = (d[0]*qx + d[1]*qy + d[2]*qz) / det;
    if(b < 0 || a + b > 1) continue;
    const l = (wx*qx + wy*qy + wz*qz) / det;
    if(l > 0 && l < mejor){ mejor = l; cual = n; }
  }
  return cual;
}
function abre(d){
  const crudo = t => Uint8Array.from(atob(t), c => c.charCodeAt(0));
  return {...d, puntos:new Float32Array(crudo(d.puntos).buffer), normales:new Int8Array(crudo(d.normales).buffer), colores:crudo(d.colores),
    rayas:new Float32Array(crudo(d.rayas).buffer), tintas:crudo(d.tintas)};
}

/* ---------- la grafica, una para todas ---------- */
const CARAS = ['attribute vec3 p;attribute vec3 n;attribute vec4 c;uniform mat4 m;uniform vec3 r,s,h;varying vec3 vn;varying vec4 vc;' +
  'void main(){gl_Position=m*vec4(p,1.);vn=vec3(dot(n,r),dot(n,s),dot(n,h));vc=c;}',
  'precision mediump float;varying vec3 vn;varying vec4 vc;uniform float t;' +
  'void main(){vec3 n=normalize(vn);if(n.z<0.)n=-n;vec3 l=normalize(vec3(.35,.55,.9));' +
  'float k=.60+.12*n.y+.34*max(0.,dot(n,l));float b=pow(max(0.,dot(n,normalize(l+vec3(0.,0.,1.)))),42.)*.16;' +
  'vec3 q=mix(min(vec3(1.),vc.rgb*k+b),vec3(.04,.42,.95),t);gl_FragColor=vec4(q*vc.a,vc.a);}'];
const LINEAS = ['attribute vec3 p;attribute vec4 c;uniform mat4 m;varying vec4 vc;void main(){gl_Position=m*vec4(p,1.);vc=c;}',
  'precision mediump float;varying vec4 vc;void main(){gl_FragColor=vec4(vc.rgb*.72,.72);}'];
let obra = null, no = false;
const cargadas = new Map();                          // geometria: sus datos en la grafica
function programa(gl, [arriba, abajo]){
  const p = gl.createProgram();
  for(const [tipo, texto] of [[gl.VERTEX_SHADER, arriba], [gl.FRAGMENT_SHADER, abajo]]){
    const s = gl.createShader(tipo);
    gl.shaderSource(s, texto); gl.compileShader(s); gl.attachShader(p, s);
  }
  gl.linkProgram(p);
  if(!gl.getProgramParameter(p, gl.LINK_STATUS)) throw Error('sin 3D');
  const de = {p};
  for(const n of ['p', 'n', 'c']) de['a_' + n] = gl.getAttribLocation(p, n);
  for(const n of ['m', 'r', 's', 'h', 't']) de['u_' + n] = gl.getUniformLocation(p, n);
  return de;
}
function monta(){
  if(obra || no) return obra;
  try{
    const lienzo = crea('canvas'), gl = lienzo.getContext('webgl', {antialias:true, alpha:true, premultipliedAlpha:true});
    if(!gl) throw Error('sin 3D');
    lienzo.addEventListener('webglcontextlost', e => { e.preventDefault(); obra = null; cargadas.clear(); });
    obra = {lienzo, gl, caras:programa(gl, CARAS), lineas:programa(gl, LINEAS)};
  }catch(e){ no = true; obra = null; }
  return obra;
}
function sube(gl, g){
  if(!cargadas.has(g)){
    const b = {};
    for(const k of ['puntos', 'normales', 'colores', 'rayas', 'tintas']){ b[k] = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b[k]); gl.bufferData(gl.ARRAY_BUFFER, g[k], gl.STATIC_DRAW); }
    cargadas.set(g, b);
    // Como mucho cuatro en la grafica: la que haga falta se vuelve a subir.
    while(cargadas.size > 4){ const [vieja, suyos] = cargadas.entries().next().value; for(const x of Object.values(suyos)) gl.deleteBuffer(x); cargadas.delete(vieja); }
  }
  return cargadas.get(g);
}
function dibuja(g, cam, ancho, alto, elegida){
  const o = monta();
  if(!o) return null;
  const {gl, lienzo} = o;
  if(lienzo.width !== ancho || lienzo.height !== alto){ lienzo.width = ancho; lienzo.height = alto; }
  const b = sube(gl, g), pon = (donde, cual, cuantos, tipo, normal) => {
    gl.bindBuffer(gl.ARRAY_BUFFER, cual); gl.enableVertexAttribArray(donde); gl.vertexAttribPointer(donde, cuantos, tipo, normal, normal && cuantos === 3 ? 4 : 0, 0);
  };
  gl.viewport(0, 0, ancho, alto);
  gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL);
  gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1, 1);
  const c = o.caras;
  gl.useProgram(c.p);
  gl.uniformMatrix4fv(c.u_m, false, cam.matriz);
  gl.uniform3fv(c.u_r, cam.der); gl.uniform3fv(c.u_s, cam.sube); gl.uniform3fv(c.u_h, cam.hacia);
  const caras = () => { pon(c.a_p, b.puntos, 3, gl.FLOAT, false); pon(c.a_n, b.normales, 3, gl.BYTE, true); pon(c.a_c, b.colores, 4, gl.UNSIGNED_BYTE, true); };
  const seis = [c.a_p, c.a_n, c.a_c];
  caras();
  gl.uniform1f(c.u_t, 0); gl.drawArrays(gl.TRIANGLES, 0, g.opacos);
  if(elegida >= 0){ gl.uniform1f(c.u_t, .45); for(const [n, desde, hasta] of g.trozos) if(n === elegida) gl.drawArrays(gl.TRIANGLES, desde, hasta - desde); }
  for(const x of seis) gl.disableVertexAttribArray(x);
  gl.useProgram(o.lineas.p);
  gl.uniformMatrix4fv(o.lineas.u_m, false, cam.matriz);
  pon(o.lineas.a_p, b.rayas, 3, gl.FLOAT, false); pon(o.lineas.a_c, b.tintas, 4, gl.UNSIGNED_BYTE, true);
  gl.drawArrays(gl.LINES, 0, g.rayas.length / 3);
  gl.disableVertexAttribArray(o.lineas.a_p); gl.disableVertexAttribArray(o.lineas.a_c);
  if(g.opacos < g.vertices){                         // lo que se transparenta, al final y sin tapar
    gl.useProgram(c.p); caras(); gl.depthMask(false);
    gl.uniform1f(c.u_t, 0); gl.drawArrays(gl.TRIANGLES, g.opacos, g.vertices - g.opacos);
    gl.depthMask(true); for(const x of seis) gl.disableVertexAttribArray(x);
  }
  return lienzo;
}

/* ---------- las medidas, encima ---------- */
function cotas(g, cam, v){
  const [a, f, h] = g.medidas.map(x => x / 2), lado = cam.hacia, sale = [];
  const abajo = lado[2] < -.05 ? h : -h, delante = lado[1] > 0 ? f : -f, fuera = lado[0] > 0 ? a : -a;
  sale.push([[-a, delante, abajo], [a, delante, abajo], g.medidas[0]], [[fuera, -f, abajo], [fuera, f, abajo], g.medidas[1]]);
  const canto = [[-a, -f], [a, -f], [-a, f], [a, f]].sort((p, q) => cam.en([...p, 0])[0] - cam.en([...q, 0])[0])[0];
  sale.push([[...canto, -h], [...canto, h], g.medidas[2]]);
  return sale;
}
function acota(x, g, cam, v, ancho, alto, tinta, papel, letra){
  const medio = cam.en([0, 0, 0]);
  x.font = '600 13px ' + letra; x.textAlign = 'center'; x.textBaseline = 'middle'; x.lineWidth = 1;
  for(const [p, q, mide] of cotas(g, cam, v)){
    let [x0, y0] = cam.en(p), [x1, y1] = cam.en(q);
    x0 *= ancho; x1 *= ancho; y0 *= alto; y1 *= alto;
    const largo = Math.hypot(x1 - x0, y1 - y0);
    if(largo < 34) continue;                         // de canto no dice nada
    let nx = -(y1 - y0) / largo, ny = (x1 - x0) / largo;
    if(((x0 + x1)/2 - medio[0]*ancho)*nx + ((y0 + y1)/2 - medio[1]*alto)*ny < 0){ nx = -nx; ny = -ny; }
    const s = 16, X0 = x0 + nx*s, Y0 = y0 + ny*s, X1 = x1 + nx*s, Y1 = y1 + ny*s;
    x.strokeStyle = tinta; x.globalAlpha = .55; x.beginPath();
    x.moveTo(X0, Y0); x.lineTo(X1, Y1);
    for(const [cx, cy] of [[X0, Y0], [X1, Y1]]){ x.moveTo(cx - nx*9, cy - ny*9); x.lineTo(cx + nx*5, cy + ny*5); }
    x.stroke(); x.globalAlpha = 1;
    const dice = cifra(mide) + ' mm', w = x.measureText(dice).width / 2 + 5;
    const tx = Math.min(ancho - w, Math.max(w, (X0 + X1)/2 + nx*(Math.abs(nx)*w*.6))), ty = Math.min(alto - 11, Math.max(11, (Y0 + Y1)/2 + ny*8));
    x.lineWidth = 5; x.strokeStyle = papel; x.lineJoin = 'round'; x.strokeText(dice, tx, ty); x.lineWidth = 1;
    x.fillStyle = tinta; x.fillText(dice, tx, ty);
  }
}
// La sombra en el suelo, para que se vea apoyado o colgado de algo.
function sombra(x, g, cam, v, ancho, alto){
  if(v.alto < .06 || v.alto > 1.3) return;
  const [a, f, h] = g.medidas.map(m => m / 2);
  x.save(); x.filter = 'blur(' + Math.round(ancho / 46) + 'px)'; x.globalAlpha = .2; x.fillStyle = '#0a2a5e'; x.beginPath();
  for(const [px, py] of [[-a, -f], [a, -f], [a, f], [-a, f]]){ const q = cam.en([px*1.03, py*1.03, -h]); x.lineTo(q[0]*ancho, q[1]*alto); }
  x.closePath(); x.fill(); x.restore();
}

/* ---------- el visor ---------- */
function visor(manos, grande = false){
  const caja = crea('div', 'mq' + (grande ? ' mq-entera' : '')), marco = crea('div', 'mq-marco'), lienzo = crea('canvas'), que = crea('div', 'mq-pieza'), barra = crea('div', 'mq-barra');
  const v = {giro:VISTAS[0][1], alto:VISTAS[0][2], fov:VISTAS[0][3], mitad:1, mira:[0, 0, 0]};
  let g = null, medidas = true, elegida = -1, suya = 0, pedido = 0, viaje = 0, estilo = null;
  lienzo.tabIndex = 0; lienzo.setAttribute('role', 'img');
  lienzo.setAttribute('aria-label', 'Modelo de ' + manos.nombre + '. Con las flechas se gira; con más y menos se acerca y se aleja.');
  que.hidden = true;
  marco.append(crea('p', 'mq-carga', 'Preparando la vista…'), lienzo, que);
  const forma = () => (lienzo.clientWidth || 1) / (lienzo.clientHeight || 1);

  function pinta(){
    pedido = 0;
    const ancho = lienzo.clientWidth, alto = lienzo.clientHeight;
    if(!g || !ancho || !alto) return;
    const k = Math.min(2, window.devicePixelRatio || 1), W = Math.round(ancho*k), H = Math.round(alto*k), cam = camara(v, g.medidas, ancho/alto);
    const dibujo = dibuja(g, cam, W, H, elegida);
    if(!dibujo){ plano(); return; }
    if(lienzo.width !== W || lienzo.height !== H){ lienzo.width = W; lienzo.height = H; }
    const x = lienzo.getContext('2d');
    if(!estilo){ const c = getComputedStyle(marco); estilo = [c.color, c.getPropertyValue('--tarjeta').trim() || '#fff', c.fontFamily]; }
    x.setTransform(1, 0, 0, 1, 0, 0); x.clearRect(0, 0, W, H);
    x.setTransform(k, 0, 0, k, 0, 0);
    sombra(x, g, cam, v, ancho, alto);
    x.drawImage(dibujo, 0, 0, ancho, alto);
    if(medidas) acota(x, g, cam, v, ancho, alto, ...estilo);
  }
  const otra = () => { if(!pedido) pedido = requestAnimationFrame(pinta); };
  const entera = (como = v) => mitad(g.medidas, como, forma(), lienzo.clientHeight || 1);
  function encaja(){ v.mira = [0, 0, 0]; v.mitad = entera(); }
  function marca(n){ suya = n; for(const [i, b] of botones.entries()) b.setAttribute('aria-pressed', String(i === n)); }
  function ve(n){
    if(!g) return;
    const [, giro, alto, fov] = VISTAS[n], de = {...v, mira:[...v.mira]}, hasta = entera({giro, alto, fov}), yo = ++viaje;
    const vuelta = Math.round((de.giro - giro) / (2*Math.PI)) * 2*Math.PI, empezo = performance.now();     // por el lado corto
    const dura = matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 320;
    marca(n);
    const paso = () => {
      if(yo !== viaje) return;
      const t = dura ? Math.min(1, (performance.now() - empezo) / dura) : 1, e = 1 - (1 - t)**3, va = (a, b) => a + (b - a)*e;
      v.giro = va(de.giro - vuelta, giro); v.alto = va(de.alto, alto); v.fov = va(de.fov, fov); v.mitad = va(de.mitad, hasta); v.mira = de.mira.map(m => va(m, 0));
      if(t < 1) requestAnimationFrame(paso);
      pinta();
    };
    paso();
  }
  function gira(dx, dy){
    viaje++; v.giro -= dx; v.alto = Math.max(-TOPE, Math.min(TOPE, v.alto + dy));
    if(v.fov < .3) v.fov = VISTAS[0][3];             // de una vista plana se sale a la de verdad
    marca(-1); otra();
  }
  function acerca(k, x = 0, y = 0){
    viaje++;
    const antes = v.mitad, tope = entera();
    v.mitad = Math.max(tope*.04, Math.min(tope*1.6, v.mitad*k));
    const e = ejes(v.giro, v.alto), d = antes - v.mitad, f = forma();      // lo que hay bajo el raton se queda debajo
    v.mira = v.mira.map((m, i) => m + e.der[i]*x*f*d + e.sube[i]*y*d);
    if(v.mitad > tope*.98) v.mira = v.mira.map(m => m*.5);
    otra();
  }
  function elige(n){
    elegida = n === elegida ? -1 : n;
    que.hidden = elegida < 0;
    if(elegida >= 0){
      const nombre = g.nombres[elegida];
      que.replaceChildren(crea('span', '', nombre), ...(manos.cambia ? [boton('', 'Cambiarla', () => { if(manos.cierra) manos.cierra(); manos.cambia(', en la pieza «' + nombre + '», '); })] : []));
    }
    otra();
  }
  const sitio = e => { const r = lienzo.getBoundingClientRect(); return [(e.clientX - r.left) / r.width * 2 - 1, 1 - (e.clientY - r.top) / r.height * 2]; };
  const dedos = new Map(); let movido = 0, abiertos = 0;
  lienzo.onpointerdown = e => { if(!g) return; dedos.set(e.pointerId, [e.clientX, e.clientY]); movido = dedos.size > 1 ? 99 : 0; abiertos = 0; try{ lienzo.setPointerCapture(e.pointerId); }catch(x){} };
  lienzo.onpointermove = e => {
    const antes = dedos.get(e.pointerId);
    if(!antes) return;
    const dx = e.clientX - antes[0], dy = e.clientY - antes[1];
    dedos.set(e.pointerId, [e.clientX, e.clientY]);
    if(dedos.size === 2){                            // en la tableta, con dos dedos se acerca
      const [p, q] = [...dedos.values()], hay = Math.hypot(p[0] - q[0], p[1] - q[1]);
      if(abiertos) acerca(abiertos / Math.max(hay, 1));
      abiertos = hay; return;
    }
    movido += Math.abs(dx) + Math.abs(dy);
    if(movido > 4) gira(dx*.0085, dy*.0085);
  };
  lienzo.onpointerup = lienzo.onpointercancel = e => {
    const estaba = dedos.delete(e.pointerId);
    abiertos = 0;
    if(estaba && e.type === 'pointerup' && movido <= 4){ const [x, y] = sitio(e), n = pieza(g, camara(v, g.medidas, forma()), v, x, y); if(n >= 0 || elegida >= 0) elige(n >= 0 ? n : elegida); }
  };
  // La rueda es de la conversacion hasta que se pulsa el modelo.
  lienzo.addEventListener('wheel', e => { if(!g || !(e.ctrlKey || document.activeElement === lienzo)) return; e.preventDefault(); acerca(Math.exp(Math.max(-120, Math.min(120, e.deltaY))*.0016), ...sitio(e)); }, {passive:false});
  lienzo.onkeydown = e => {
    const que = {ArrowLeft:() => gira(-.12, 0), ArrowRight:() => gira(.12, 0), ArrowUp:() => gira(0, .12), ArrowDown:() => gira(0, -.12), '+':() => acerca(.85), '-':() => acerca(1.18)}[e.key];
    if(g && que){ e.preventDefault(); que(); }
  };
  const botones = VISTAS.map(([nombre], n) => boton('', nombre, () => ve(n)));
  const mide = boton('mq-mide', 'Medidas', () => { medidas = !medidas; mide.setAttribute('aria-pressed', String(medidas)); otra(); });
  mide.setAttribute('aria-pressed', 'true');
  const vistas = crea('div', 'mq-vistas'); vistas.setAttribute('role', 'group'); vistas.setAttribute('aria-label', 'Desde dónde se ve'); vistas.append(...botones);
  const cerca = boton('mq-signo', '+', () => { if(g) acerca(.8); }), lejos = boton('mq-signo', '−', () => { if(g) acerca(1.25); });
  cerca.title = 'Acercar'; lejos.title = 'Alejar'; cerca.setAttribute('aria-label', 'Acercar'); lejos.setAttribute('aria-label', 'Alejar');
  barra.append(vistas, mide, lejos, cerca, ...(grande || !manos.grande ? [] : [boton('mq-liso', 'Ver grande', () => manos.grande())]));
  marca(0);

  async function plano(){                            // sin 3D: el dibujo de siempre
    g = null;
    const foto = crea('img');
    foto.alt = 'Dibujo de ' + manos.nombre;
    try{ foto.src = await manos.imagen(); marco.replaceChildren(foto); barra.remove(); }
    catch(e){ marco.replaceChildren(crea('p', 'mq-carga', llano(e))); barra.remove(); }
  }
  caja.lista = (async () => {
    if(!monta()) return plano();
    let d;
    try{ d = await manos.malla(); }catch(e){ return plano(); }
    g = d.puntos instanceof Float32Array ? d : abre(d);
    marco.firstChild.remove();
    encaja(); otra();
  })();
  if(window.ResizeObserver){
    let ancho = 0;
    new ResizeObserver(() => { if(!g || !lienzo.clientWidth) return; if(ancho !== lienzo.clientWidth){ ancho = lienzo.clientWidth; if(suya >= 0 && !viaje) encaja(); } otra(); }).observe(lienzo);
  }
  caja.append(marco, barra);
  return caja;
}
// La geometria se pide una vez y vale para la tarjeta y para verla en grande.
function una(manos, nombre){
  let trae = null;
  const suyas = {nombre, cambia:manos.cambia, imagen:manos.imagen, malla:() => trae || (trae = manos.malla().then(abre).catch(e => { trae = null; throw e; }))};
  suyas.grande = () => {
    const hoja = document.getElementById('mqHoja'), dentro = document.getElementById('mqDentro');
    document.getElementById('mqTitulo').textContent = nombre;
    document.getElementById('mqCierra').onclick = () => hoja.close();
    hoja.onclose = () => dentro.replaceChildren();
    dentro.replaceChildren();
    hoja.showModal();
    dentro.append(visor({...suyas, cierra:() => hoja.close()}, true));
  };
  return suyas;
}
const suelto = (manos, nombre) => visor(una(manos, nombre));

/* ---------- la tarjeta ---------- */
function tarjeta(m, manos){
  const t = crea('section', 'pa pa-boceto'), como = crea('div', 'mq-como'), dice = crea('p', 'callado'), pie = crea('div', 'pa-abajo');
  const cambia = (que = '') => manos.cambia('Al modelo de «' + m.nombre + '» (boceto ' + m.boceto + ')' + (que || ' ') + 'cámbiale ');
  t.ariaLabel = 'Vista previa de ' + m.nombre;
  dice.setAttribute('role', 'status');
  const cabeza = crea('div', 'mq-cabeza');
  cabeza.append(crea('h3', '', m.nombre), crea('p', 'callado', m.medidas.replace(/\./g, ',') + ' mm (ancho, fondo y alto)' + (m.usd >= .005 ? ' · Claude: ' + dolares(m.usd) : '')));
  t.append(cabeza, visor(una({...manos, cambia}, m.nombre)), como, dice, pie);
  const di = (texto, mal) => { dice.className = mal ? 'pr-mal' : 'callado'; dice.textContent = texto; };
  const renglon = (clase, texto) => como.append(crea('p', clase, texto));
  // Lo que se ha comprobado con cuentas: las medidas de la ficha, y lo que se ha visto raro al juntar las piezas.
  function fichas(){
    const c = m.cotas || [], mal = c.filter(x => !x.bien), raro = m.avisos || [];
    if(c.length){
      const d = crea('details', 'mq-cotas'), tabla = crea('div', 'mq-tabla');
      d.open = mal.length > 0;
      d.append(crea('summary', mal.length ? 'pr-mal' : 'pr-bien', mal.length ? (mal.length === 1 ? 'Una medida no cuadra' : mal.length + ' medidas no cuadran') + ' con la ficha'
        : c.length === 1 ? 'La medida de la ficha cuadra' : 'Las ' + c.length + ' medidas de la ficha cuadran'));
      for(const x of [...mal, ...c.filter(x => x.bien)]){
        const f = crea('p', x.bien ? '' : 'pr-mal');
        f.append(crea('span', '', x.que), crea('b', '', cifra(x.hay) + ' mm'), crea('span', 'callado', (x.bien ? '' : 'la ficha dice ' + cifra(x.mm) + ' mm') + (x.de ? (x.bien ? '' : ' · ') + x.de : '')));
        tabla.append(f);
      }
      d.append(tabla); como.append(d);
    }
    if(raro.length){
      const d = crea('details', 'mq-cotas'), ul = crea('ul', 'pa-pegas');
      ul.append(...raro.map(x => crea('li', '', x)));
      d.append(crea('summary', 'callado', raro.length === 1 ? 'Un detalle que mirar' : raro.length + ' detalles que mirar'), ul); como.append(d);
    }
  }
  const cierra = () => boton('', 'Cerrar', async () => { try{ await manos.quita(); }catch(e){ di(llano(e), true); } });

  async function pone(otraVez){
    for(const b of pie.children) b.disabled = true;
    di('Poniéndolo… Si SketchUp está cerrado, lo abro yo: puede tardar un minuto.');
    let mal = '';
    try{ m = await manos.pon(otraVez); }
    catch(e){ mal = llano(e); try{ m = await manos.lee(); }catch(x){} }
    pinta();
    di(mal, true);
    if(!mal && manos.puesta) manos.puesta();
  }
  function espera(){                                 // lo esta poniendo otra ventana, o se ha vuelto a este chat a mitad
    setTimeout(async () => { if(!t.isConnected) return; try{ m = await manos.lee(); }catch(e){ return; } pinta(); }, 2000);
  }
  function pinta(){
    t.maqueta = {nombre:m.nombre, como:m.como};
    como.replaceChildren(); di('');
    if(m.aparte){
      renglon(m.vale ? 'pr-bien' : 'pr-mal', m.vale ? 'Revisado: se parece a las fotos y las medidas cuadran.'
        : !m.revisado ? 'Sin revisar: compáralo tú con las fotos antes de ponerlo.' : 'Quien lo revisa aún le ve pegas:');
      if(m.revisado && !m.vale){ const ul = crea('ul', 'pa-pegas'); ul.append(...m.pegas.map(x => crea('li', '', x))); como.append(ul); }
    }
    fichas();
    if(m.guardada === false) renglon('pr-mal', 'No he podido guardarlo en el disco: si cierras LIV se pierde. Mira si queda sitio.');
    const otra = boton('', 'Cambiarle algo', () => cambia());
    if(m.como === 'puesta'){
      renglon('pr-bien', m.nuevo ? 'Puesto en un modelo nuevo, «' + m.modelo + '», que tienes abierto en SketchUp. Guárdalo con Ctrl+S.'
        : 'Puesto en ' + (m.modelo ? '«' + m.modelo + '»' : 'tu modelo de SketchUp') + '. Con Ctrl+Z, en SketchUp, se deshace.');
      if(m.abiertas) renglon('callado', 'Está entero, pero SketchUp no ha cerrado como sólido: ' + m.abiertas + '. Se ve bien; solo no sirve para medir su volumen.');
      pie.replaceChildren(otra, cierra());
    }else if(m.como === 'duda'){
      renglon('pr-mal', 'No sé si ha llegado a ponerse en SketchUp. Míralo antes: si está y lo repito, saldría dos veces.');
      pie.replaceChildren(boton('lleno', 'Ya está puesto', async () => { try{ m = await manos.esta(); pinta(); }catch(e){ di(llano(e), true); } }),
        boton('', 'No está: ponerlo', () => pone(true)));
    }else if(m.como === 'yendo'){
      di('Poniéndolo en SketchUp…'); pie.replaceChildren(); espera();
    }else{
      renglon('callado', 'Todavía no está en SketchUp.');
      pie.replaceChildren(boton('lleno', m.sustituye ? 'Cambiarlo en SketchUp' : 'Ponerlo en SketchUp', () => pone(false)), otra, cierra());
    }
    if(manos.pintada) manos.pintada();
  }
  pinta();
  return t;
}
return Object.freeze({tarjeta, visor:suelto, cuentas:{ejes, mitad, camara, pieza, abre, cotas}});
})();
