'use strict';
/* Como se mueve LIV de cuerpo entero. Aqui no se pinta nada: de lo que pasa (en que esta, cuanto
   suena su voz, donde anda el raton) sale, cuadro a cuadro, el giro de cada hueso y el peso de cada
   forma de la cara. Lo pinta ui/cuerpo.js sobre el modelo (ui/liv.glb).

     const M = LivGestos.movimientos(json, bin)          las capturas (ui/movimientos.*), leidas y comprobadas
     const a = LivGestos.crea(reposo, {azar, calma, postura, suelo, movimientos: M})
     a.paso(dt, {fase, voz, mira, encuadre, ancho, centro, pedido})    un cuadro: devuelve {giros, cadera, formas, boca, cara}
     a.gesto(nombre)                                   un gesto suelto: uno de LivGestos.GESTOS
     a.pide(nombre)                                    el mismo, pero pedido por la persona: manda sobre el que hubiera
     a.dice(texto, lado)                               lo que va a decir: si pide un gesto, lo hace
     a.lee(texto)                                      lo que va diciendo: segun lo larga y lo fuerte que sea la frase, asi lo acompanan las manos
     a.clip()                                          la captura que suena ahora: {nombre, t, papel}; sin capturas, null
     LivGestos.pista(texto, lado)                      que gesto pide una frase (o '')

   `reposo` son los huesos del modelo en su postura de partida: de cada uno, {nombre, local, mundo, sitio,
   pos}: su giro respecto de su padre y en el mundo, donde esta en el mundo y, si se sabe, su posicion
   respecto de su padre. `postura` es la de la hoja de diseno (ui/liv-postura-hoja.json), por si trae los
   dedos; `suelo`, la altura a la que pisa (si no se dice, la del hueso mas bajo). De cada cuadro salen
   `giros` (de cada hueso, su giro respecto de su padre), `cadera` (lo que hay que sumarle a la posicion de
   la cadera, en sus mismas unidades), `formas` (el peso de cada forma de la cara) y `cara` (lo que se ha ido la
   cabeza de donde estaba en la postura de partida, en el mundo: la camara la acompana).

   `lado` dice hacia donde cae lo que ensena la ventana: 1, a la izquierda de ella; -1, a su derecha; 0, a ningun
   lado (y entonces no lo senala).

   Ella mira hacia +Z, con +Y arriba y +X a su izquierda; los giros van en radianes. Las medidas de las
   posturas van en metros de una figura con un brazo de 46,5 cm: se llevan a la talla del modelo, que puede
   venir en metros, en centimetros o con el armazon a escala (todo se mide del propio esqueleto). Los brazos
   se piden como se dirian: donde va la muneca, hacia donde apunta la mano y hacia donde mira la palma, en
   [fuera, arriba, delante] desde el hombro de ese lado; el codo y los giros de cada hueso salen solos. Asi
   un gesto nuevo es una funcion corta en GESTOS, y sirve para cualquier modelo con los huesos de Mixamo.

   Las capas, de abajo arriba. Con capturas (`da_vida`), el cuerpo entero es el de una persona: en espera, tramos
   de reposo que se van encadenando; al oir, de escuchar, con las manos quietas; al pensar, de pensar; al hablar,
   frases gestuales que empiezan con la voz, se eligen por lo fuerte y lo largo de lo que dice, se enlazan y se recogen
   cuando calla. Cada una vale con una mano y con la otra (`refleja`), la que acaba de hacer tarda en volver, y si es mas
   ancha que lo que se ve, la hace mas pegada a ella. De uno a otro se pasa con inercia: cada hueso sigue con la
   velocidad que llevaba y la diferencia se apaga sola. Sobre eso, los pies clavados donde pisan; la cabeza, vuelta hacia quien la mira (de la captura le queda lo que va y
   viene); las manos, fuera del cuerpo y dentro de lo que se ve; el gesto que se le pida; la mirada (los ojos llegan
   antes, la cabeza los sigue con su peso) y la cara (parpadeo, expresion, labios).
   Sin capturas (no han llegado, o no son de este esqueleto) la postura, los brazos y el baile se calculan
   (`postura_calculada`), con las mismas capas encima: se mueve menos, pero no le falta nada.

   En que esta (`fase`) lo dice la ventana; a que atiende (`animo`) puede ser otra cosa: si se le pide algo
   mientras piensa, deja de pensar, te mira, lo hace, y sigue contigo un momento antes de volver a lo suyo.

   Los gestos se hacen donde se vean. `encuadre` dice cuanto se ve de ella (de 0, el rostro, a 1, entera) y
   `ancho`, cuanto se ve a cada lado de ella, en las medidas del mundo: una funcion ancho(y, z) que lo dice a
   cada altura y a cada distancia (la ventana es un arco: arriba se ve menos), o un numero, si es igual a todas.
   Si lo que se ve va a cambiar (la camara va de camino), se da lo que se vera al llegar.
   La mano que saluda o senala no sale del cuadro (la que cuelga, si: ahi no hace nada, y meterla seria encoger el
   brazo), y si se la ve tan de cerca que no cabria, el gesto se queda en la cara y la cabeza (y al pensar no se lleva la mano a la barbilla: asomaria cortada por el borde).

   Lo que la persona pide (`pide`) manda sobre lo que hubiera por lo que va diciendo: aquello se apaga mientras
   esto empieza, y al acabar pasa un rato antes de que una frase le pida otro. Con "menos movimiento" (`calma`)
   lo pedido se hace corto y suave, salvo lo que es puro movimiento (la vuelta y el baile), que no se hace.

   Es una asistente, no un dibujo animado: los gestos son contenidos, al hablar las manos no suben del pecho, la
   boca se abre lo que se abre al hablar, y casi siempre te mira a ti. */
const LivGestos = (() => {

/* ---------- cuentas ---------- */
const suma = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const resta = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const por = (a, k) => [a[0]*k, a[1]*k, a[2]*k];
const punto = (a, b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
const cruz = (a, b) => [a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0]];
const largo = a => Math.hypot(a[0], a[1], a[2]);
const uno = a => { const l = largo(a); return l > 1e-9 ? [a[0]/l, a[1]/l, a[2]/l] : [0, 1, 0]; };
const tope = (v, a, b) => Math.max(a, Math.min(b, v));
const blando = k => { k = tope(k, 0, 1); return k*k*(3 - 2*k); };
const entre = (a, b, v) => blando((v - a)/(b - a));
const mezcla = (a, b, k) => a + (b - a)*k;
// `m` ({x, v}) va hacia `a` como un muelle sin rebote: tanto mas deprisa cuanto mayor `y`. Sale igual a cualquier numero de cuadros por segundo.
function persigue(m, a, y, dt){
  if(!(dt > 0)) return;
  const e = Math.exp(-y*dt), d = m.x - a, j = m.v + d*y;
  m.x = a + e*(d + j*dt); m.v = e*(m.v - j*y*dt);
}
// los giros, como cuaterniones [x, y, z, w]
const Q0 = [0, 0, 0, 1];
const q_por = (a, b) => [
  a[3]*b[0] + a[0]*b[3] + a[1]*b[2] - a[2]*b[1],
  a[3]*b[1] - a[0]*b[2] + a[1]*b[3] + a[2]*b[0],
  a[3]*b[2] + a[0]*b[1] - a[1]*b[0] + a[2]*b[3],
  a[3]*b[3] - a[0]*b[0] - a[1]*b[1] - a[2]*b[2]];
const q_inv = q => [-q[0], -q[1], -q[2], q[3]];
const q_uno = q => { const l = Math.hypot(q[0], q[1], q[2], q[3]) || 1; return [q[0]/l, q[1]/l, q[2]/l, q[3]/l]; };
const q_eje = (eje, ang) => { const s = Math.sin(ang/2); return [eje[0]*s, eje[1]*s, eje[2]*s, Math.cos(ang/2)]; };
function q_gira(q, v){                                 // el vector v, girado
  const [x, y, z, w] = q;
  const tx = 2*(y*v[2] - z*v[1]), ty = 2*(z*v[0] - x*v[2]), tz = 2*(x*v[1] - y*v[0]);
  return [v[0] + w*tx + y*tz - z*ty, v[1] + w*ty + z*tx - x*tz, v[2] + w*tz + x*ty - y*tx];
}
function q_entre(a, b, k){                             // de un giro a otro, por el camino corto
  if(k <= 0) return a;
  if(k >= 1) return b;
  let c = a[0]*b[0] + a[1]*b[1] + a[2]*b[2] + a[3]*b[3], s = 1;
  if(c < 0){ c = -c; s = -1; }
  let ka = 1 - k, kb = k;
  if(c < .9995){ const o = Math.acos(c), so = Math.sin(o); ka = Math.sin((1 - k)*o)/so; kb = Math.sin(k*o)/so; }
  return q_uno([a[0]*ka + b[0]*kb*s, a[1]*ka + b[1]*kb*s, a[2]*ka + b[2]*kb*s, a[3]*ka + b[3]*kb*s]);
}
function q_de_a(u, v){                                 // el giro mas corto que lleva u a v
  const c = punto(u, v);
  if(c < -.99999){ const e = uno(Math.abs(u[0]) < .9 ? cruz(u, [1, 0, 0]) : cruz(u, [0, 1, 0])); return [e[0], e[1], e[2], 0]; }
  const e = cruz(u, v);
  return q_uno([e[0], e[1], e[2], 1 + c]);
}
function q_bases(a0, b0, a1, b1){                      // el giro que lleva el par (a0, b0) al par (a1, b1)
  const base = (a, b) => {
    const e1 = uno(a); let e3 = cruz(e1, b);
    if(largo(e3) < 1e-5) e3 = cruz(e1, Math.abs(e1[1]) < .9 ? [0, 1, 0] : [1, 0, 0]);
    e3 = uno(e3);
    return [e1, cruz(e3, e1), e3];
  };
  const m0 = base(a0, b0), m1 = base(a1, b1), r = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
  for(let i = 0; i < 3; i++) for(let j = 0; j < 3; j++) for(let k = 0; k < 3; k++) r[i][j] += m1[k][i]*m0[k][j];
  const tr = r[0][0] + r[1][1] + r[2][2];
  let q;
  if(tr > 0){ const s = Math.sqrt(tr + 1)*2; q = [(r[2][1] - r[1][2])/s, (r[0][2] - r[2][0])/s, (r[1][0] - r[0][1])/s, s/4]; }
  else if(r[0][0] > r[1][1] && r[0][0] > r[2][2]){ const s = Math.sqrt(1 + r[0][0] - r[1][1] - r[2][2])*2; q = [s/4, (r[0][1] + r[1][0])/s, (r[0][2] + r[2][0])/s, (r[2][1] - r[1][2])/s]; }
  else if(r[1][1] > r[2][2]){ const s = Math.sqrt(1 + r[1][1] - r[0][0] - r[2][2])*2; q = [(r[0][1] + r[1][0])/s, s/4, (r[1][2] + r[2][1])/s, (r[0][2] - r[2][0])/s]; }
  else { const s = Math.sqrt(1 + r[2][2] - r[0][0] - r[1][1])*2; q = [(r[0][2] + r[2][0])/s, (r[1][2] + r[2][1])/s, s/4, (r[1][0] - r[0][1])/s]; }
  return q_uno(q);
}
const EJE_X = [1, 0, 0], EJE_Y = [0, 1, 0], EJE_Z = [0, 0, 1];
// cabeceo (hacia delante), giro (hacia su izquierda) y ladeo: primero se ladea, luego cabecea, luego gira
const q_gesto = (cabeceo, giro, ladeo) => q_por(q_eje(EJE_Y, giro), q_por(q_eje(EJE_X, cabeceo), q_eje(EJE_Z, ladeo)));

/* Las mismas cuentas sobre listas de numeros, con los giros y los puntos uno detras de otro: `o`, `i` y `j` dicen desde donde.
   Escriben en `s` (que puede ser la de entrada) y no crean nada: son las de cada cuadro. */
function l_por(s, o, a, i, b, j){                      // a·b
  const ax = a[i], ay = a[i + 1], az = a[i + 2], aw = a[i + 3], bx = b[j], by = b[j + 1], bz = b[j + 2], bw = b[j + 3];
  s[o] = aw*bx + ax*bw + ay*bz - az*by; s[o + 1] = aw*by - ax*bz + ay*bw + az*bx;
  s[o + 2] = aw*bz + ax*by - ay*bx + az*bw; s[o + 3] = aw*bw - ax*bx - ay*by - az*bz;
}
function l_desde(s, o, a, i, b, j){                    // a al reves, por b: como esta b visto desde a
  const ax = -a[i], ay = -a[i + 1], az = -a[i + 2], aw = a[i + 3], bx = b[j], by = b[j + 1], bz = b[j + 2], bw = b[j + 3];
  s[o] = aw*bx + ax*bw + ay*bz - az*by; s[o + 1] = aw*by - ax*bz + ay*bw + az*bx;
  s[o + 2] = aw*bz + ax*by - ay*bx + az*bw; s[o + 3] = aw*bw - ax*bx - ay*by - az*bz;
}
function l_quita(s, o, a, i, b, j){                    // a por b al reves: lo que hay de b a a
  const ax = a[i], ay = a[i + 1], az = a[i + 2], aw = a[i + 3], bx = -b[j], by = -b[j + 1], bz = -b[j + 2], bw = b[j + 3];
  s[o] = aw*bx + ax*bw + ay*bz - az*by; s[o + 1] = aw*by - ax*bz + ay*bw + az*bx;
  s[o + 2] = aw*bz + ax*by - ay*bx + az*bw; s[o + 3] = aw*bw - ax*bx - ay*by - az*bz;
}
function l_gira(s, o, a, i, x, y, z){                  // el punto (x, y, z), girado
  const qx = a[i], qy = a[i + 1], qz = a[i + 2], w = a[i + 3], tx = 2*(qy*z - qz*y), ty = 2*(qz*x - qx*z), tz = 2*(qx*y - qy*x);
  s[o] = x + w*tx + qy*tz - qz*ty; s[o + 1] = y + w*ty + qz*tx - qx*tz; s[o + 2] = z + w*tz + qx*ty - qy*tx;
}
function l_giro_de(s, o, x, y, z){                     // el giro de un vector de giro: su eje, y de largo sus radianes
  const a = Math.sqrt(x*x + y*y + z*z), k = a > 1e-7 ? Math.sin(a/2)/a : .5;
  s[o] = x*k; s[o + 1] = y*k; s[o + 2] = z*k; s[o + 3] = Math.cos(a/2);
}
function l_vector_de(s, o, a, i){                      // y al reves, por el camino corto
  const g = a[i + 3] < 0 ? -1 : 1, x = a[i]*g, y = a[i + 1]*g, z = a[i + 2]*g, n = Math.sqrt(x*x + y*y + z*z);
  const k = n > 1e-7 ? 2*Math.atan2(n, a[i + 3]*g)/n : 2;
  s[o] = x*k; s[o + 1] = y*k; s[o + 2] = z*k;
}
function l_entre(s, o, a, i, b, j, k){                 // de un giro a otro, por el camino corto
  let c = a[i]*b[j] + a[i + 1]*b[j + 1] + a[i + 2]*b[j + 2] + a[i + 3]*b[j + 3], ka = 1 - k, kb = k;
  const g = c < 0 ? -1 : 1; c *= g;
  if(c < .9995){ const w = Math.acos(c), sw = Math.sin(w); ka = Math.sin(ka*w)/sw; kb = Math.sin(kb*w)/sw; }
  kb *= g;
  const x = a[i]*ka + b[j]*kb, y = a[i + 1]*ka + b[j + 1]*kb, z = a[i + 2]*ka + b[j + 2]*kb, w = a[i + 3]*ka + b[j + 3]*kb, l = Math.sqrt(x*x + y*y + z*z + w*w) || 1;
  s[o] = x/l; s[o + 1] = y/l; s[o + 2] = z/l; s[o + 3] = w/l;
}
function l_de_a(s, o, ux, uy, uz, vx, vy, vz){         // el giro mas corto que lleva u a v (no hace falta que midan 1)
  const l = Math.sqrt((ux*ux + uy*uy + uz*uz)*(vx*vx + vy*vy + vz*vz)) || 1;
  const x = uy*vz - uz*vy, y = uz*vx - ux*vz, z = ux*vy - uy*vx, w = Math.max(1e-6, l + ux*vx + uy*vy + uz*vz), n = Math.sqrt(x*x + y*y + z*z + w*w);
  s[o] = x/n; s[o + 1] = y/n; s[o + 2] = z/n; s[o + 3] = w/n;
}
function l_gesto(s, o, cabeceo, giro, ladeo){          // lo mismo que q_gesto
  const cx = Math.cos(cabeceo/2), sx = Math.sin(cabeceo/2), cy = Math.cos(giro/2), sy = Math.sin(giro/2), cz = Math.cos(ladeo/2), sz = Math.sin(ladeo/2);
  s[o] = cy*sx*cz + sy*cx*sz; s[o + 1] = sy*cx*cz - cy*sx*sz; s[o + 2] = cy*cx*sz - sy*sx*cz; s[o + 3] = cy*cx*cz + sy*sx*sz;
}

/* ---------- las capturas ----------
   Los movimientos de personas de verdad (ui/movimientos.json y .bin; de donde salen, en ui/movimientos.LICENCIA.txt),
   ya llevados a este esqueleto. El .json dice que clips hay (nombre, clase, segundos, si es un bucle, el tramo quieto que se puede
   alargar) y donde empieza cada uno en el .bin: enteros de 16 bits con, por hueso, su giro medio, una escala y unas claves
   repartidas por igual (vectores de giro alrededor de ese medio); y al final, lo mismo para lo que se desplaza la cadera. Entre
   clave y clave se pasa con una curva suave. Todos salen de la misma postura de pie y vuelven a ella. */
function movimientos(json, crudo){
  const vista = ArrayBuffer.isView(crudo) ? new Uint8Array(crudo.buffer, crudo.byteOffset, crudo.byteLength) : new Uint8Array(crudo);
  const datos = new Int16Array(vista.slice(0, vista.byteLength & ~1).buffer), huesos = json.huesos, N = huesos.length, clips = {}, MEDIO = 1/32767;
  for(const c of json.clips){
    const pistas = [];
    let k = c.desde;
    if(!(c.segundos > 0) || c.claves.length !== N + 1) throw new Error('capturas que no se entienden: ' + c.nombre);
    for(let i = 0; i <= N; i++){
      const ancho = i < N ? 4 : 3, n = c.claves[i], medio = [0, 0, 0, 1];
      if(k + ancho + 1 + n*3 > datos.length) throw new Error('capturas cortadas: ' + c.nombre);
      for(let q = 0; q < ancho; q++) medio[q] = datos[k + q]*MEDIO*(i < N ? 1 : 2);
      if(i < N){ const l = Math.hypot(...medio) || 1; for(let q = 0; q < 4; q++) medio[q] /= l; }
      pistas.push({medio, n, escala: datos[k + ancho]*MEDIO*Math.PI*MEDIO, desde: k + ancho + 1});
      k += ancho + 1 + n*3;
    }
    clips[c.nombre] = {nombre: c.nombre, clase: c.clase, segundos: c.segundos, bucle: !!c.bucle, sosten: c.sosten || null, pistas};
  }
  const v = [0, 0, 0], g = [0, 0, 0, 1];
  function curva(p, u, bucle){                         // por donde va una pista en u, de 0 a 1
    const n = p.n, x = u*(n - 1), i = Math.min(n - 2, Math.floor(x)), f = x - i, a = i > 0 ? i - 1 : bucle ? n - 2 : 0, d = i + 2 < n ? i + 2 : bucle ? 1 : n - 1;
    for(let q = 0; q < 3; q++){
      const o = p.desde + q, A = datos[o + a*3], B = datos[o + i*3], C = datos[o + i*3 + 3], D = datos[o + d*3];
      v[q] = (B + .5*f*(C - A + f*(2*A - 5*B + 4*C - D + f*(3*(B - C) + D - A))))*p.escala;
    }
  }
  /* La postura del clip en el segundo t: el giro de cada hueso (respecto de su padre) en Q, en el sitio que diga `orden`, y lo que
     se suma a la posicion de la cadera, en C. */
  function pon(clip, t, Q, C, orden){
    let u = t/clip.segundos;
    u = clip.bucle ? u - Math.floor(u) : u < 0 ? 0 : u > 1 ? 1 : u;
    for(let i = 0; i < N; i++){
      const p = clip.pistas[i], o = (orden ? orden[i] : i)*4;
      if(p.n < 2){ for(let q = 0; q < 4; q++) Q[o + q] = p.medio[q]; continue; }
      curva(p, u, clip.bucle);
      l_giro_de(g, 0, v[0], v[1], v[2]); l_por(Q, o, p.medio, 0, g, 0);
    }
    const p = clip.pistas[N];
    if(p.n < 2) v[0] = v[1] = v[2] = 0; else curva(p, u, clip.bucle);
    for(let q = 0; q < 3; q++) C[q] = p.medio[q] + v[q];
  }
  const de = {};
  for(const n in clips) (de[clips[n].clase] = de[clips[n].clase] || []).push(clips[n]);
  return {huesos, clips, de, pon};
}

/* ---------- lo que pide una frase ---------- */
// Las tildes cuentan: el si de una condicion (si quieres...) no es el de decir que si, ni el no se de otra cosa (no se lo he
// dicho) es el de no saber. Sin su tilde valen solo si ahi acaba la frase o hay una pausa; donde la tilde no decide, da igual.
const FIN = '(?![\\p{L}\\p{N}])', CORTA = '\\s*(?:[,.;:!?\u2026)\u00bb"]|$)';      // que acabe la palabra; y que ahi haya una pausa
const empieza_por = (...frases) => new RegExp('^[^\\p{L}\\p{N}]*(?:' + frases.join('|') + ')', 'u');
const PISTAS = [
  ['saluda', empieza_por('hola' + FIN, 'buenos d[ií]as', 'buenas tardes', 'buenas noches', 'buenas' + CORTA, 'bienvenid[oa]', 'adi[oó]s',
                         'hasta (?:luego|pronto|ma[nñ]ana|la vista)', 'nos vemos', 'que descanses')],
  ['reverencia', empieza_por('gracias', 'muchas gracias', 'de nada' + FIN, 'no hay de qu[eé]', 'un placer', 'encantada', 'a ti' + FIN)],
  ['encoge', empieza_por('no lo s[eé]' + FIN, 'no sé' + FIN, 'no se' + CORTA, 'no se puede', 'no estoy segura', 'no puedo', 'no he podido', 'no lo encuentro',
                         'no lo he encontrado', 'no encuentro', 'no he encontrado', 'lo siento', 'perdona', 'vaya' + FIN, 'me temo')],
  ['pulgar', empieza_por('hecho' + FIN, 'listo' + FIN, 'ya está' + FIN, 'ya esta' + CORTA, 'perfecto', 'estupendo', 'genial', 'conseguido')],
  ['asiente', empieza_por('sí' + FIN, 'si' + CORTA, 'claro' + FIN, 'por supuesto', 'de acuerdo', 'entendido', 'vale' + FIN, 'exacto', 'eso es' + FIN, 'ahora mismo',
                          'enseguida', 'voy' + FIN)],
  ['niega', empieza_por('no' + FIN, 'qu[eé] va' + FIN, 'para nada', 'en absoluto', 'todav[ií]a no' + FIN, 'a[uú]n no' + FIN)],
  ['senala', empieza_por('mira' + FIN, 'aqu[ií] (?:l[oa]s? )?(?:tienes|est[aá]n?|va)' + FIN, 'ah[ií] (?:l[oa]s? )?(?:tienes|est[aá]n?|va)' + FIN,
                         'te l[oa]s? (?:enseño|muestro|pongo|dejo)' + FIN)],
];
function pista(texto, lado = 0){
  const t = String(texto || '').slice(0, 80).normalize('NFC').toLowerCase();
  for(const [nombre, patron] of PISTAS) if(patron.test(t)) return nombre !== 'senala' ? nombre : lado > 0 ? 'senala_izquierda' : lado < 0 ? 'senala_derecha' : '';
  return '';
}

/* ---------- las posturas de los brazos ----------
   En [fuera, arriba, delante], desde el hombro de ese lado (o desde `desde`: 'barbilla', 'cabeza', 'pecho'...).
   muneca: donde va; codo: hacia donde tira el codo; mano: hacia donde apunta; palma: hacia donde mira;
   dedos, indice y pulgar: cuanto se cierran, de 0 (la mano abierta del modelo) a 1 (el puno); hombro: cuanto
   sube, de 0 a 1; por: la postura por la que pasa de camino, si por el camino corto quedaria mal. */
const REPOSO = {muneca: [.096, -.438, .040], codo: [.35, -.2, -1], mano: [.05, -.98, .15], palma: [-1, 0, -.1], dedos: .15, pulgar: .45};
// Las dos manos bajas, delante del vientre: cada una se mece por su cuenta, y entre las yemas de una y otra quedan siempre unos centimetros.
const HABLA_BAJO = {muneca: [-.018, -.292, .225], codo: [.7, -1, -.6], mano: [-.23, -.02, .97], palma: [-.8, .58, -.15], dedos: .14, pulgar: .3};
const HABLA_ALTO = {muneca: [.03, -.215, .275], codo: [.75, -1, -.45], mano: [-.2, .14, .97], palma: [-.6, .8, 0], dedos: .08, pulgar: .22};
// Pensando: los nudillos de la derecha junto a la barbilla, y el otro brazo cruzado por delante, con la mano bajo ese codo.
const PIENSA = {desde: 'barbilla', muneca: [.036, -.070, .098], codo: [.35, -1, .3], mano: [-.26, .6, -.75], palma: [.1, -.3, -.95], dedos: .7, indice: .55, pulgar: .3};
const PIENSA_APOYO = {muneca: [-.185, -.18, .25], codo: [.8, -1, .5], mano: [-.97, .1, .05], palma: [0, .25, -.97], dedos: .3, pulgar: .3};

// Al saludar, la mano sube (y baja) por delante del hombro, como si doblara el codo: no a un lado, en arco.
const SALUDA_POR = {muneca: [-.02, -.18, .30], codo: [.35, -1, -.3], mano: [-.1, .75, .65], palma: [-.75, .1, .6], dedos: .1};
// La mano derecha sobre el pecho, en la reverencia que se le pide: la palma hacia ella, sin tocarla.
const AL_PECHO = {muneca: [-.03, -.135, .202], codo: [.9, -1, .1], mano: [-.93, .30, .12], palma: [0, .05, -1], dedos: .14, pulgar: .3};

/* ---------- los gestos sueltos ----------
   Cada uno dice cuanto dura y, para un momento k (de 0 a 1; t, en segundos), que pide: los brazos D e I
   (una postura, como arriba) y cuanto mandan sobre lo que hubiera (peso), lo que suma a la cabeza y al
   torso [cabeceo, giro, ladeo], y las formas de la cara. `c.cerca` dice si se la ve de cerca (1) o entera (0),
   y `c.fuera`, cuanto puede separarse la muneca del hombro, hacia fuera, sin que una mano levantada salga del
   cuadro. Cada gesto le quita ademas lo suyo: lo que inclina la mano hacia fuera, y lo que se la ve mas grande
   por adelantarla hacia la camara. `c.saluda` es el sitio de la mano que saluda, ya medido; `c.pedido` (1 o 0), si
   se lo ha pedido la persona: entonces se hace mas grande que el que acompana a una frase; y `c.calma`, si quiere
   menos movimiento: entonces dura lo que diga `calma`, va y vuelve mas despacio y se mueve menos.
   Los que mueven el cuerpo entero dan ademas `cuerpo`, lo que hacen la cadera y los pies (se cuenta en `planta`), y
   `frente`, cuanto sigue pendiente de quien la mira (de espaldas, nada), y los ojos [de lado, de arriba abajo].
   `se_ve` dice desde que encuadre se ve el gesto: si no se dice, de medio cuerpo. */
const sube_baja = (k, entra, sale) => entre(0, entra, k)*(1 - entre(1 - sale, 1, k));
const va_viene = (k, entra, sale, c) => c.calma ? sube_baja(k, Math.max(entra, .36), Math.max(sale, .4)) : sube_baja(k, entra, sale);
// Al llegar no se clava: se pasa un poco y se asienta. `t`, en segundos; `llega`, cuando llega. Y antes de subir, coge impulso hacia abajo.
const rebote = (t, llega) => t < llega ? 0 : Math.exp(-(t - llega)*5.5)*Math.sin((t - llega)*12);
const impulso = (t, dura) => t > dura ? 0 : Math.sin(Math.PI*t/dura)*Math.sin(Math.PI*t/dura);
const AGITA = .36, AGITA_MUNECA = .024;             // al saludar: lo que se ladea la mano a cada lado (la tangente) y lo que va la muneca
const GESTOS = {
  // Saluda con la mano derecha: la sube junto a la cara y la mueve de lado a lado.
  saluda: {dura: 2.7, calma: 2.3, hace(k, t, c){
    const p = va_viene(k, .2, .24, c), {x, y} = c.saluda;
    const va = c.calma ? .5*Math.sin(k*Math.PI*2)*p : Math.sin(t*13.2)*entre(.12, .3, k)*(1 - entre(.72, .9, k));
    // con poco sitio a los lados, la mano mas cerca de la cara y el codo mas pegado
    return {peso: p, D: {muneca: [x + va*AGITA_MUNECA, y, .17 + .03*c.cerca], codo: [mezcla(.3, .75, entre(.04, .215, x)), -1, .1],
                         mano: [va*AGITA + .05, 1, .08], palma: [0, .05, 1], dedos: .06, por: SALUDA_POR},
            cabeza: [0, 0, -.09*p], formas: {mouthSmileLeft: .5*p, mouthSmileRight: .5*p, cheekSquintLeft: .3*p, cheekSquintRight: .3*p,
                                            browOuterUpLeft: .3*p, browOuterUpRight: .3*p, browInnerUp: .2*p}};
  }},
  // Asiente: dos cabezadas, la segunda mas corta (con menos movimiento, una).
  asiente: {se_ve: 'rostro', dura: .95, calma: 1.1, hace(k, t, c){
    if(c.calma) return {cabeza: [(1 - Math.cos(k*Math.PI*2))/2*.12, 0, 0]};
    return {cabeza: [(1 - Math.cos(k*Math.PI*4))/2*(k < .5 ? .16 : .09)*(c.pedido ? 1.35 : 1), 0, 0]};
  }},
  // Niega: la cabeza a un lado y a otro.
  niega: {se_ve: 'rostro', dura: 1.25, calma: 1.5, hace(k, t, c){
    const p = va_viene(k, .15, .3, c);
    return {cabeza: [.02*p, Math.sin(k*Math.PI*(c.calma ? 2 : 3))*(c.calma ? .15 : .21 + .06*c.pedido)*p, 0],
            formas: {browDownLeft: .2*p, browDownRight: .2*p, mouthPressLeft: .3*p, mouthPressRight: .3*p}};
  }},
  // Se encoge de hombros: los sube, abre las manos hacia arriba y ladea la cabeza.
  encoge: {dura: 1.9, calma: 2, hace(k, t, c){
    const p = va_viene(k, .22, .3, c), brazo = {muneca: [tope(c.fuera - .08, .04, .135), -.262, .2], codo: [.55, -1, -.35], mano: [.5, .12, .86], palma: [.1, 1, .12], dedos: .12, hombro: c.calma ? .6 : 1};
    return {peso: p, D: brazo, I: brazo, cabeza: [.03*p, 0, .11*p], torso: [-.02*p, 0, 0],
            formas: {browInnerUp: .55*p, browOuterUpLeft: .3*p, browOuterUpRight: .3*p, mouthShrugLower: .45*p, mouthFrownLeft: .18*p, mouthFrownRight: .18*p}};
  }},
  // El pulgar hacia arriba, con la derecha.
  pulgar: {dura: 2.1, calma: 2.1, hace(k, t, c){
    const p = va_viene(k, .2, .27, c), re = c.calma ? 0 : rebote(t, .34), toma = c.calma ? 0 : impulso(t, .3), golpe = c.calma ? 0 : impulso(tope(t - .62, 0, 9), .36);
    // sube en arco, por fuera; llega, se asienta y lo remarca una vez, con un golpecito de cabeza
    return {peso: p, D: {muneca: [.05 + .035*(1 - p), mezcla(-.115, -.02, c.cerca) + re*.022 - golpe*.012, .3 + Math.sin(k*Math.PI)*.02 + golpe*.022], codo: [.75, -1, -.1], mano: [-.05 - re*.05, .22 + re*.12, .97], palma: [-1, re*.1, 0],
                         dedos: 1, pulgar: -.2, hombro: .10*p},
            cabeza: [.05*p - toma*.03 + golpe*.075, 0, -.06*p], torso: [toma*.02 + golpe*.012, -.03*p, -.012*p],
            formas: {mouthSmileLeft: .45*p, mouthSmileRight: .4*p, cheekSquintLeft: .25*p, cheekSquintRight: .22*p, browInnerUp: .12*p + golpe*.2, browOuterUpLeft: golpe*.18, browOuterUpRight: golpe*.22}};
  }},
  // Senala a un lado con la mano de ese lado, sin estirar el brazo: el codo junto al cuerpo; la cabeza acompana.
  senala_izquierda: {dura: 2.2, calma: 2.3, hace(k, t, c){ return senala(k, 'I', 1, c); }},
  senala_derecha: {dura: 2.2, calma: 2.3, hace(k, t, c){ return senala(k, 'D', -1, c); }},
  // Una reverencia corta: inclina el torso y la cabeza. Pedida, la hace entera: se inclina mas, con la mano derecha al pecho.
  reverencia: {dura: 1.7, dura_pedida: 3, calma: 2.4, hace(k, t, c){
    const p = va_viene(k, .3, .35, c), ojos = {eyeBlinkLeft: .5*p, eyeBlinkRight: .5*p, mouthSmileLeft: .3*p, mouthSmileRight: .3*p};
    if(!c.pedido) return {torso: [.2*p, 0, 0], cabeza: [.14*p, 0, 0], formas: ojos};
    // la mano sale antes que el cuerpo, coge aire y baja; la barbilla va despues, y se le sigue viendo la cara: no ensena la coronilla
    const mano = va_viene(k, .22, .28, c), q = p*(c.calma ? .7 : 1), toma = c.calma ? 0 : impulso(t, .55), luego = entre(.12, .42, k)*(1 - entre(.6, .92, k))*(c.calma ? .7 : 1);
    return {peso: mano, D: AL_PECHO, torso: [.20*q - toma*.035, .03*q, 0], cabeza: [.10*luego - toma*.05, -.04*q, .03*q], formas: ojos,
            cuerpo: {manda: p, cadera: [0, -.004*q, -.036*q], inclina: [.13*q, 0, 0]}};
  }},
  // Una vuelta entera sobre si misma, para que se la vea por todos los lados. Es puro movimiento: con calma, no.
  gira: {se_ve: 'entero', dura: 4.4, hace: (k, t) => vuelta(t)},
  // Aplaude: unas palmadas delante del pecho.
  aplaude: {dura: 2.9, calma: 2.4, hace(k, t, c){
    const p = va_viene(k, .17, .2, c), {abre, golpe} = palmada(t, c), alto = golpe*.006;
    const mano = lado => ({muneca: [-c.hombros + abre + lado.x, lado.y + alto, lado.z], codo: [.85, -1, -.25], mano: lado.mano, palma: lado.palma, dedos: PALMAS.dedos, pulgar: PALMAS.pulgar, hombro: .06});
    return {peso: p, D: mano(PALMAS.D), I: mano(PALMAS.I), cabeza: [.05*p + golpe*.012*p, 0, -.05*p], torso: [.015*p, 0, 0],
            formas: {mouthSmileLeft: .55*p, mouthSmileRight: .55*p, cheekSquintLeft: .35*p, cheekSquintRight: .35*p, browInnerUp: .2*p, browOuterUpLeft: .2*p, browOuterUpRight: .2*p}};
  }},
  // Un baile corto y contenido: el peso de un pie a otro, con las rodillas, y los brazos a su aire delante de la cintura.
  baila: {se_ve: 'entero', dura: 5.4, hace: (k, t) => baile(t)},
};
/* Los que hizo una persona: con sus capturas, estos gestos se hacen como los hizo ella (el clip entero, de los pies a la cabeza) y
   de lo de arriba queda la cara. `compas`: lo deprisa que se toca; `mira`: cuanto se respeta por donde lleva la cabeza (lo demas,
   hacia quien la mira); `pies`: que los mueve; `solo_pedido`: a media frase no, que ahi basta con la cabeza; `baja_i`: lo que baja la
   mano izquierda mientras esta en alto, para que las palmas se encuentren. Sin capturas, o si es de manos y no caben en lo que se
   ve, se hacen como dice su funcion. */
const CAPTURAS = {
  saluda: {clip: 'saludar', compas: .95, mira: .5},
  encoge: {clip: 'hombros', compas: 1.15, mira: .6},
  aplaude: {clip: 'aplaudir', baja_i: .016, mira: .4},
  senala_izquierda: {clip: 'senalar-izquierda', compas: 1.2, mira: .8, presenta: true},
  senala_derecha: {clip: 'senalar-derecha', compas: 1.2, mira: .8, presenta: true},
  baila: {clip: 'bailar', compas: 1.1, mira: .5, pies: true, de: 1.6, a: 10.8},      // acaba con un pie en el aire, sobre su sitio: ahi lo posa, y no resbala
  asiente: {clip: 'asentir-2', mira: 1, solo_pedido: true},
  niega: {clip: 'negar-2', mira: 1, solo_pedido: true},
};
function senala(k, lado, signo, c){
  /* El antebrazo sube y se abre hacia ese lado, con el codo junto al cuerpo: si fuera hacia delante se veria de punta, y la
     mano pareceria salir del codo. Con poco sitio a los lados, la mano va mas alta y apunta menos de lado: no se dobla de mas. */
  const p = va_viene(k, .22, .28, c), x = tope(c.fuera - .10, 0, .2), abre = entre(0, .2, x);
  return {peso: p, [lado]: {muneca: [x, mezcla(-.11, -.15, abre), .17], codo: [.12, -1, -.35], mano: [mezcla(.66, .84, abre), mezcla(.34, .16, abre), mezcla(.67, .5, abre)], palma: [.1, -.75, .65],
                            dedos: .9, indice: 0, pulgar: .55},
          cabeza: [0, signo*.3*p, 0], torso: [0, signo*.08*p, 0]};
}

/* Donde pone la mano al saludar: tan arriba y tan a un lado como quepa entera. `sitio(y, z)` es lo que se ve hacia fuera desde
   el hombro a esa altura y a esa distancia, y `yemas`, donde le caen las puntas de los dedos con la mano abierta: [hacia
   fuera, hacia arriba] desde la muneca. Con la mano echada del todo hacia fuera, ninguna ha de pasar del borde: para eso
   primero la baja (la ventana es un arco: arriba se ve menos) y, si aun asi no, la acerca a la cara: en una ventana muy
   estrecha saluda por delante del hombro. */
const SALUDO = {bajo: -.09, alto: .19, cerca: -.05, lejos: .19, margen: .034};
function donde_saluda(sitio, yemas, z){
  const a = Math.atan(AGITA + .05), s = Math.sin(a), co = Math.cos(a);
  const holgura = y => Math.min(...yemas.map(([fuera, arriba]) => sitio(y + arriba*co - fuera*s, z + .015) - arriba*s - fuera*co)) - AGITA_MUNECA - SALUDO.margen;
  const hay = holgura(SALUDO.bajo), x = tope(Math.min(hay, hay*.72), SALUDO.cerca, .15);
  let y = SALUDO.bajo, techo = SALUDO.alto;
  if(holgura(techo) >= x) y = techo;
  else for(let i = 0; i < 12; i++){ const m = (y + techo)/2; if(holgura(m) >= x) y = m; else techo = m; }
  return {x: tope(holgura(y), x, SALUDO.lejos), y, cabe: entre(SALUDO.cerca - .04, SALUDO.cerca, hay)};
}

/* Las palmadas. La derecha cae sobre la izquierda, algo cruzada: palma con palma, sin meterse una en otra. `abre` es lo que se
   separa cada palma del centro. */
const PALMAS = {dedos: .02, pulgar: .15, D: {x: .027, y: -.175, z: .262, mano: [.15, .80, .60], palma: [-1, 0, 0]}, I: {x: .027, y: -.155, z: .250, mano: [.15, .42, .90], palma: [-1, 0, 0]}};
const PALMADA = .32;                                // segundos de una palmada a la siguiente
function palmada(t, c){
  const cada = c.calma ? PALMADA*1.5 : PALMADA, u = (t/cada) % 1;
  const junta = Math.pow((1 + Math.cos(u*Math.PI*2))/2, 1.6);       // 1, juntas; se quedan menos de lo que tardan en abrirse
  return {abre: (c.calma ? .045 : .07)*(1 - junta), golpe: junta};
}

/* ---------- la vuelta ----------
   Gira hacia su izquierda, en segundos. La cadera arranca y frena con su peso y no se para entre medias; cada pie esta
   plantado o en el aire, y plantado no se mueve: da pasos cortos, primero uno y luego el otro, y pisa por delante de donde
   va la cadera, que lo alcanza y lo deja atras. La cabeza sale la ultima (se queda mirando a quien la mira) y llega la
   primera; el pecho, a medias; y los brazos, que cuelgan, se quedan atras al arrancar y siguen un poco al parar. */
const VUELTA = {sale: .30, frena: 3.05, arranque: .8, paso: .37, desde: .14, pasos: 10, abre: .90, cabeza_sale: .72, cabeza_frena: 2.62, cabeza_arranque: .62};
// Lo andado, de 0 a 1, por algo que arranca en `a`, empieza a frenar en `b` y tarda `r` en cada cosa; y lo deprisa que va, de 0 a 1.
const tramo_de = (x, r) => { const u = tope(x/r, 0, 1); return r*(u*u*u - u*u*u*u/2) + Math.max(0, x - r); };
const andado = (t, a, b, r) => (tramo_de(t - a, r) - tramo_de(t - b, r))/(b - a);
const marcha = (t, a, b, r) => entre(a, a + r, t) - entre(b, b + r, t);
const giro_de_la_cadera = t => Math.PI*2*andado(t, VUELTA.sale, VUELTA.frena, VUELTA.arranque);
const giro_de_la_cabeza = t => Math.PI*2*andado(t, VUELTA.cabeza_sale, VUELTA.cabeza_frena, VUELTA.cabeza_arranque);
const AIRE = .34;                                   // lo que dura un pie en el aire
// Donde pisa cada paso: hacia donde mira el pie (a mitad de lo que va a estar plantado, la cadera pasa por ahi) y lo que se separan.
const PISADAS = Array.from({length: VUELTA.pasos}, (_, i) => {
  const sale = VUELTA.desde + i*VUELTA.paso, llega = sale + AIRE, ultima = i >= VUELTA.pasos - 2;
  return {pie: i % 2 ? 'D' : 'I', sale, llega, giro: ultima ? Math.PI*2 : giro_de_la_cadera((llega + sale + VUELTA.paso*2)/2), abre: ultima ? 1 : VUELTA.abre};
});
function pie_en(pie, t){
  let antes = {giro: 0, abre: 1};
  for(const p of PISADAS){
    if(p.pie !== pie) continue;
    if(t < p.llega){
      const u = tope((t - p.sale)/AIRE, 0, 1), k = blando(u);
      const talon = .42*entre(-.13, .05, t - p.sale)*(1 - entre(.25, .8, u)) - .10*sube_baja(tope((u - .55)/.45, 0, 1), .6, .4);
      return {giro: mezcla(antes.giro, p.giro, k), abre: mezcla(antes.abre, p.abre, k), alza: .036*Math.sin(Math.PI*u)*Math.sin(Math.PI*u), talon};
    }
    antes = p;
  }
  return {giro: antes.giro, abre: antes.abre, alza: 0, talon: 0};
}
function vuelta(t){
  const V = VUELTA, dura = GESTOS.gira.dura, giro = giro_de_la_cadera(t), aparta = giro_de_la_cabeza(t) - giro;      // cuanto se adelanta la cabeza a la cadera
  const anda = entre(0, .32, t)*(1 - entre(3.5, 4, t)), compas = Math.PI*(t + .05 - V.desde)/V.paso;
  const p = entre(0, .3, t)*(1 - entre(dura - .45, dura, t)), va = x => marcha(x, V.sale, V.frena, V.arranque);
  const atras = va(t - .06) - va(t - .42), vuelo = va(t - .18);     // lo que se quedan atras los brazos, y lo que se abren
  const cuelga = s => ({muneca: [.102 + .034*vuelo, -.432 + .012*vuelo, .045 + s*.075*atras + .012*vuelo], codo: [.35 + .2*vuelo, -.2, -1], mano: [.05 + .1*vuelo, -.98, .15 + s*.12*atras], palma: [-1, 0, -.1],
                        dedos: REPOSO.dedos, pulgar: REPOSO.pulgar});
  const mira = giro + aparta, de_cara = Math.cos(mira), frente = entre(.35, .95, de_cara), rumbo = Math.atan2(Math.sin(mira), de_cara);
  const pestanea = sube_baja(tope((t - V.cabeza_sale - .02)/.34, 0, 1), .35, .5), risa = p*(.25 + .35*entre(2.6, 3.4, t));
  return {peso: entre(0, .6, t)*(1 - entre(dura - .45, dura, t)), D: cuelga(-1), I: cuelga(1), frente, ojos: [-tope(rumbo/.62, -1, 1)*entre(-.1, .6, de_cara), 0],
          torso: [.02*anda, aparta*.38, .03*Math.sin(compas)*anda], cabeza: [0, aparta*.62, -.02*Math.sin(compas)*anda],
          cuerpo: {manda: entre(0, .12, t)*(1 - entre(dura - .3, dura, t)), giro, cadera: [-.026*Math.sin(compas)*anda, (-.024 + .008*Math.sin(compas)*Math.sin(compas))*anda, 0],
                   inclina: [0, 0, .022*Math.sin(compas)*anda], pies: {I: pie_en('I', t), D: pie_en('D', t)}},
          formas: {eyeBlinkLeft: pestanea, eyeBlinkRight: pestanea, mouthSmileLeft: risa, mouthSmileRight: risa, cheekSquintLeft: risa*.5, cheekSquintRight: risa*.5}};
}

/* ---------- el baile ----------
   Un paso a cada lado, a compas: el peso se va a un pie, el otro se despega, toca con la punta junto a el y vuelve a su sitio
   a recoger el peso. La cadera va delante, y las rodillas ceden en cada golpe; el pecho y la cabeza llegan un poco despues, a la
   contra. Los brazos, sueltos, se turnan: sube el del lado que descarga mientras el otro cae hacia la cadera. */
const COMPAS = 1.1, ENTRA_BAILE = .6, SALE_BAILE = .75;        // segundos: de un lado al otro y vuelta (dos golpes); lo que tarda en entrar y en salir
const BAILA_ARRIBA = {muneca: [-.005, -.115, .235], codo: [.75, -1, -.35], mano: [-.32, .74, .58], palma: [-.92, -.05, -.3]};
const BAILA_ABAJO = {muneca: [.125, -.345, .095], codo: [.55, -.6, -1], mano: [-.02, -.42, .9], palma: [-1, -.1, 0]};
function baile(t){
  const dura = GESTOS.baila.dura, p = entre(0, ENTRA_BAILE, t)*(1 - entre(dura - SALE_BAILE, dura, t)), f = Math.PI*2*(t - .08)/COMPAS;
  const va = d => { const x = Math.sin(f - d); return x*(1.25 - .25*x*x); };      // de lado a lado, quedandose un poco en cada uno
  const lado = va(0), golpe = (1 + Math.cos(2*f - .5))/2, crece = .72 + .28*entre(.6, 2.4, t);
  const brazo = s => {
    const k = .5 - .5*va(.35)*s*crece, e = {dedos: mezcla(.38, .5, k), pulgar: .3, hombro: .22*k*k};
    for(const n of ['muneca', 'codo', 'mano', 'palma']) e[n] = BAILA_ABAJO[n].map((x, i) => mezcla(x, BAILA_ARRIBA[n][i], k));
    return e;
  };
  const pie = s => {                                   // u: por donde va el medio compas en que ese pie esta sin peso
    const u = Math.sin(f)*s < 0 ? ((f/Math.PI) % 1 + 1) % 1 : 0, dentro = entre(.04, .36, u)*(1 - entre(.62, .94, u))*p;
    return {giro: 0, abre: 1 - .42*dentro, alza: .030*p*(sube_baja(tope(u/.4, 0, 1), .5, .5) + sube_baja(tope((u - .58)/.4, 0, 1), .5, .5)), talon: .40*dentro};
  };
  return {peso: p, D: brazo(-1), I: brazo(1), torso: [.03*p, .13*va(.35)*p, -.075*va(.3)*p], cabeza: [.045*golpe*p, -.07*va(.5)*p, -.06*va(.8)*p],
          cuerpo: {manda: entre(0, .12, t)*(1 - entre(dura - .3, dura, t)), giro: -.09*va(.15)*p, cadera: [.058*lado*p, (-.022 - .016*golpe)*p, 0], inclina: [0, 0, .055*lado*p], pies: {I: pie(1), D: pie(-1)}},
          formas: {mouthSmileLeft: .5*p, mouthSmileRight: .5*p, cheekSquintLeft: .3*p, cheekSquintRight: .3*p, browInnerUp: .12*p*golpe}};
}

// El tronco, con la chaqueta y el pantalon: a cada altura desde la cadera, medio ancho, medio fondo y cuanto se adelanta su centro.
const TRONCO = [[-.32, .152, .098, .026], [-.09, .180, .110, .022], [0, .172, .119, .025], [.10, .146, .110, .037], [.18, .122, .098, .043], [.30, .134, .111, .047], [.42, .146, .092, .023]];
const DEDOS = ['Thumb', 'Index', 'Middle', 'Ring', 'Pinky'];
const HACEN_FALTA = ['Hips', 'Spine', 'Spine1', 'Spine2', 'Neck', 'Head'].concat(
  ...['Left', 'Right'].map(l => ['Shoulder', 'Arm', 'ForeArm', 'Hand', 'HandMiddle1', 'HandIndex1', 'HandPinky1'].map(h => l + h)));
const GIRO = .50, CABECEO = .24, LADEO = .13;       // radianes de la cabeza con el gesto al maximo
const DURA_PARPADO = .34, SUELO = .07;
const MANO = .09;                                   // lo que ocupa una mano levantada, de la muneca hacia fuera
const SUBE_ACENTO = .11;                            // segundos que tarda en llegar el golpe de mano de una silaba fuerte
const LLEGA = {piensa: 2, sube: 3.4, baja: 2.6, suelta: 5};      // lo deprisa que se va a una postura de brazos (la mano a la barbilla, sin prisa) y se vuelve; `suelta`: la de pensar, si le piden algo
const DESCANSA = 1.5, DESCANSA_PEDIDO = 6;          // segundos, desde que acaba un gesto (o uno pedido), en los que lo que dice no le pide otro
const APAGA = .5;                                   // lo que tarda en irse el gesto al que otro le quita el sitio
const SE_OYE = .035, AGUANTA = 1.1;                 // desde que nivel suena su voz, y los segundos que aguanta las manos en alto cuando calla: entre frases no las baja
const TE_OYO = 1;                                   // segundos oyendo para que, al acabar, asienta: menos es una pausa suya mientras habla, no algo que le hayas dicho
const SIGUE_CONTIGO = 1.5;                          // y los que, acabado lo que se le ha pedido, sigue pendiente de quien se lo pidio antes de volver a pensar
const DESCANSAN = 1.2;                              // y los que, una vez que las baja, las deja abajo aunque la voz vuelva
const PORTE = 3.6;                                  // lo deprisa que el torso va a la postura de cada fase (echarse hacia delante al oir, girarse al pensar)
const CODO = .66, MUNECA = 1.05;                    // lo que mas cierra el codo (el angulo que queda entre brazo y antebrazo) y lo que mas dobla la muneca
const ABANICO = .04, JUNTOS = .75;                  // con la mano suelta, cada dedo algo mas cerrado que el anterior, y casi juntos
/* Las vocales y las consonantes de una frase cualquiera en espanol: lo que salen y lo que hace la boca con ellas en su
   punto mas abierto. Al hablar no se abre la boca como para ensenarla: entre los labios caben, como mucho, unos nueve
   milimetros (lo miran las pruebas), y lo que dice que habla es que se estiran, se redondean y ensenan los dientes de arriba. */
const ASOMAN = v => ({mouthUpperUpLeft: v, mouthUpperUpRight: v});
const VOCALES = [['aa', .30, {viseme_aa: .52, jawOpen: .07, ...ASOMAN(.34)}], ['E', .29, {viseme_E: .60, viseme_aa: .15, jawOpen: .03, ...ASOMAN(.24)}],
                 ['O', .20, {viseme_O: .74, mouthFunnel: .16, jawOpen: .05, ...ASOMAN(.16)}], ['I', .13, {viseme_I: .78, jawOpen: .02, ...ASOMAN(.22)}],
                 ['U', .08, {viseme_U: .84, mouthPucker: .24, jawOpen: .03}]];
const CONSONANTES = [['', .24, {}], ['DD', .17, {viseme_DD: .58, ...ASOMAN(.08)}], ['SS', .13, {viseme_SS: .62, ...ASOMAN(.14)}], ['nn', .13, {viseme_nn: .52}],
                     ['RR', .09, {viseme_RR: .60}], ['PP', .11, {viseme_PP: .92}], ['kk', .08, {viseme_kk: .42}], ['FF', .02, {viseme_FF: .85}],
                     ['TH', .02, {viseme_TH: .60}], ['CH', .01, {viseme_CH: .62}]];
const REDONDAS = /^[OU]$/, JUNTA = /^(PP|FF)$/;       // las vocales que se ponen en los labios antes de sonar, y las consonantes que los juntan
const ENTRE_SILABAS = .30;                          // lo que sigue abierta entre una silaba y la siguiente: solo se cierra del todo en las que juntan los labios, y al callar
const LABIOS = [...new Set([...VOCALES, ...CONSONANTES].flatMap(x => Object.keys(x[2])))];
// Todas las formas de la cara que pueden salir de aqui: el modelo ha de traerlas (lo miran las pruebas).
const FORMAS = LABIOS.concat(['eyeBlinkLeft', 'eyeBlinkRight', 'eyeSquintLeft', 'eyeSquintRight',
  'eyeLookInLeft', 'eyeLookOutLeft', 'eyeLookUpLeft', 'eyeLookDownLeft', 'eyeLookInRight', 'eyeLookOutRight', 'eyeLookUpRight', 'eyeLookDownRight',
  'browInnerUp', 'browOuterUpLeft', 'browOuterUpRight', 'browDownLeft', 'browDownRight', 'cheekSquintLeft', 'cheekSquintRight',
  'mouthSmileLeft', 'mouthSmileRight', 'mouthPressLeft', 'mouthPressRight', 'mouthFrownLeft', 'mouthFrownRight', 'mouthShrugLower', 'mouthLeft', 'mouthDimpleLeft', 'mouthDimpleRight']);
/* La cara de cada momento, y encima lo que no para: cejas, comisuras y parpados que se mueven un poco cada uno por su
   lado, sin ir nunca a la par. `VIVE`: cuanto se mueve cada cosa, y si tambien mientras habla. */
const CARAS = {
  oye: {browInnerUp: .20, browOuterUpLeft: .08, browOuterUpRight: .13, mouthSmileLeft: .25, mouthSmileRight: .20, cheekSquintLeft: .08, cheekSquintRight: .06},
  piensa: {browDownLeft: .28, browOuterUpRight: .34, mouthPressLeft: .22, mouthPressRight: .16, mouthLeft: .14, eyeSquintLeft: .12, eyeSquintRight: .10},
  habla: {mouthSmileLeft: .13, mouthSmileRight: .10, browInnerUp: .05},
  espera: {mouthSmileLeft: .16, mouthSmileRight: .12},
  atiende: {mouthSmileLeft: .26, mouthSmileRight: .22, browInnerUp: .14, browOuterUpLeft: .06, browOuterUpRight: .08},
};
const VIVE = [[['browInnerUp'], .15, 1], [['browOuterUpLeft'], .12, 1], [['browOuterUpRight'], .12, 1], [['browDownLeft', 'browDownRight'], .11, 1],
              [['mouthSmileLeft'], .11, 1], [['mouthSmileRight'], .11, 1], [['mouthDimpleLeft'], .16, 0], [['mouthDimpleRight'], .16, 0],
              [['mouthPressLeft', 'mouthPressRight'], .14, 0], [['cheekSquintLeft', 'cheekSquintRight'], .10, 1], [['eyeSquintLeft', 'eyeSquintRight'], .12, 1], [['mouthLeft'], .07, 0]];
const DE_LA_CARA = [...new Set([...Object.values(CARAS).flatMap(Object.keys), ...VIVE.flatMap(v => v[0])])];

function crea(reposo, opciones = {}){
  const azar = opciones.azar || Math.random, calma = !!opciones.calma, hoja = opciones.postura || null;
  const H = {};
  for(const h of reposo || []) H[h.nombre] = h;
  if(HACEN_FALTA.some(n => !H[n])) return null;       // no es un esqueleto de los que sabe mover
  const elige = lista => { let r = azar(); for(const x of lista){ r -= x[1]; if(r <= 0) return x; } return lista[0]; };
  // Un giro dicho en los ejes de ella, puesto en un hueso que cuelga de su padre: lo arrastra lo de arriba.
  const sobre = (n, D) => q_por(H[n].local, q_por(q_inv(H[n].mundo), q_por(D, H[n].mundo)));

  /* ---------- los brazos, medidos en reposo ---------- */
  const brazos = {};
  for(const [clave, L, s] of [['I', 'Left', 1], ['D', 'Right', -1]]){
    const sitio = n => H[L + n].sitio;
    const pC = sitio('Shoulder'), pA = sitio('Arm'), pF = sitio('ForeArm'), pH = sitio('Hand');
    const u0 = uno(resta(pF, pA)), f0 = uno(resta(pH, pF)), h0 = uno(resta(sitio('HandMiddle1'), pH));
    const n0 = por(uno(cruz(resta(sitio('HandIndex1'), pH), resta(sitio('HandPinky1'), pH))), -s);     // hacia donde mira la palma
    const dedos = [], en_la_palma = v => resta(v, por(n0, punto(v, n0)));
    const corazon = H[L + 'HandMiddle2'] ? uno(en_la_palma(resta(sitio('HandMiddle2'), sitio('HandMiddle1')))) : null;
    for(const d of DEDOS){
      const hacia_el_menique = uno(resta(sitio('HandPinky1'), H[L + 'Hand' + d + '1'] ? sitio('Hand' + d + '1') : pH));
      let antes = null;
      for(let j = 1; j <= 3; j++){
        const n = L + 'Hand' + d + j, sig = H[L + 'Hand' + d + (j + 1)];
        if(!H[n]) continue;
        const dir = sig ? uno(resta(sig.sitio, H[n].sitio)) : antes || h0;
        antes = dir;
        // la mano del modelo viene con los dedos abiertos en abanico: cuanto habria que girar este para ponerlo junto al corazon
        let junta = 0;
        if(j === 1 && corazon && d !== 'Thumb' && d !== 'Middle'){ const suyo = uno(en_la_palma(dir)); junta = Math.atan2(punto(cruz(suyo, corazon), n0), punto(suyo, corazon)); }
        dedos.push({n, dedo: d, j, eje: uno(cruz(dir, d === 'Thumb' ? hacia_el_menique : n0)), junta: q_eje(n0, junta), padre: j > 1 ? L + 'Hand' + d + (j - 1) : L + 'Hand',
                    tope: d === 'Thumb' ? [.42, .6, .9][j - 1] : [1.4, 1.75, 1.2][j - 1], mas: Math.max(0, DEDOS.indexOf(d) - 1)*ABANICO});
      }
    }
    // Las puntas de los dedos con la mano abierta, desde la muneca: [hacia el lado del menique, a lo largo de la mano]. La yema no tiene hueso.
    let ancha = resta(sitio('HandPinky1'), sitio('HandIndex1')); ancha = uno(resta(ancha, por(h0, punto(ancha, h0))));
    const puntas = [];
    for(const d of DEDOS){
      const n = [3, 2, 1].map(j => 'Hand' + d + j).filter(n => H[L + n]);
      if(!n.length) continue;
      const v = resta(suma(sitio(n[0]), n[1] ? resta(sitio(n[0]), sitio(n[1])) : [0, 0, 0]), pH);
      puntas.push([punto(v, ancha), punto(v, h0)]);
    }
    brazos[clave] = {L, s, pC, pA, pF, pH, u0, f0, h0, n0, a0: uno(cruz(u0, f0)), l1: largo(resta(pF, pA)), l2: largo(resta(pH, pF)), dedos, puntas};
  }

  /* ---------- las piernas, medidas en reposo (si el modelo las trae) ---------- */
  const piernas = {};
  for(const [clave, L, s] of [['I', 'Left', 1], ['D', 'Right', -1]]){
    if(['UpLeg', 'Leg', 'Foot', 'ToeBase'].some(n => !H[L + n])) continue;
    const [pU, pL, pF, pT] = ['UpLeg', 'Leg', 'Foot', 'ToeBase'].map(n => H[L + n].sitio), recta = uno(resta(pF, pU));
    let rodilla = resta(pL, pU); rodilla = resta(rodilla, por(recta, punto(rodilla, recta)));       // hacia donde saca la rodilla: casi nada, y hacia delante
    piernas[clave] = {L, s, pU, pF, pT, u0: uno(resta(pL, pU)), f0: uno(resta(pF, pL)), l1: largo(resta(pL, pU)), l2: largo(resta(pF, pL)),
                      rodilla: rodilla[2] > .2*largo(rodilla) && largo(rodilla) > 1e-6 ? uno(rodilla) : EJE_Z};
  }

  /* Las medidas del esqueleto. `talla`: cuanto mide ella frente a la figura con la que se midieron las posturas.
     `suyas`: cuantas unidades de las de sus huesos (las de `pos`: en ellas se mueve la cadera) caben en una del
     mundo; no es 1 cuando el armazon viene a escala (los huesos en centimetros y la figura en metros). */
  const talla = (brazos.I.l1 + brazos.I.l2)/.4651;
  const hombros = largo(resta(brazos.I.pA, brazos.D.pA))/2/talla;     // del centro a cada hombro, en las medidas de las posturas
  const tramo = largo(resta(H.Spine.sitio, H.Hips.sitio));
  const suyas = H.Spine.pos && tramo > 1e-9 && largo(H.Spine.pos) > 1e-9 ? largo(H.Spine.pos)/tramo : 1;
  const lleva_cadera = q_por(H.Hips.mundo, q_inv(H.Hips.local));      // como esta girado lo que lleva la cadera
  // Donde apoya: en el suelo, entre los dos pies. El peso va de un pie a otro girando sobre ese punto.
  const suelo = Number.isFinite(opciones.suelo) ? +opciones.suelo : Math.min(...reposo.map(h => h.sitio[1]));
  const pies = ['LeftFoot', 'RightFoot'].filter(n => H[n]).map(n => H[n].sitio), HUESOS_PIERNAS = Object.values(piernas).flatMap(P => ['UpLeg', 'Leg', 'Foot', 'ToeBase'].map(n => P.L + n));
  const apoyo = pies.length === 2 ? [(pies[0][0] + pies[1][0])/2, suelo, (pies[0][2] + pies[1][2])/2] : [H.Hips.sitio[0], suelo, H.Hips.sitio[2]];
  // La barbilla no tiene hueso: se mide desde los ojos (o, si no los hay, desde la base de la cabeza).
  const ojos = H.LeftEye && H.RightEye ? por(suma(H.LeftEye.sitio, H.RightEye.sitio), .5) : null;
  const barbilla = ojos ? suma(ojos, por([0, -.105, .016], talla)) : suma(H.Head.sitio, por([0, -.067, .094], talla));
  const anclas = {cabeza: H.Head.sitio, pecho: H.Spine2.sitio, cadera: H.Hips.sitio, barbilla};

  /* Los dedos. Cada falange se cierra sobre su eje: 0 es la mano abierta del modelo y 1 el puno; y, al cerrarse,
     los dedos se juntan. En reposo van como en la hoja de diseno, si su postura trae los dedos (de cada hueso,
     lo que gira en el mundo desde la postura de partida); si no los trae (van con la mano, sin giro propio),
     con una curva suave: la mano suelta, los dedos casi juntos y algo mas cerrados hacia el menique. */
  let de_la_hoja = false;
  for(const B of Object.values(brazos)) for(const d of B.dedos){
    const suyo = hoja && hoja[d.n], del_padre = hoja && hoja[d.padre];
    d.hoja = suyo && del_padre ? q_uno(q_por(q_inv(del_padre), suyo)) : null;
    if(d.hoja && Math.abs(d.hoja[3]) < Math.cos(.0175)) de_la_hoja = true;       // alguno gira por su cuenta mas de dos grados
  }
  for(const B of Object.values(brazos)) for(const d of B.dedos){
    // lo cerrado que va en reposo, y como queda entonces y en el puno
    d.c0 = d.dedo === 'Thumb' ? (REPOSO.pulgar === undefined ? REPOSO.dedos*.5 : REPOSO.pulgar) : REPOSO.dedos + (d.dedo === 'Index' ? 0 : d.mas);
    d.reposo = de_la_hoja ? d.hoja || Q0 : q_por(q_entre(Q0, d.junta, JUNTOS), q_eje(d.eje, d.c0*d.tope));
    d.puno = q_por(d.junta, q_eje(d.eje, d.tope));
  }
  function falange(d, cierra){
    if(cierra <= 0) return q_eje(d.eje, cierra*d.tope);                         // mas abierta que la mano del modelo
    if(cierra <= d.c0) return q_entre(Q0, d.reposo, cierra/d.c0);
    return q_entre(d.reposo, d.puno, (cierra - d.c0)/(1 - d.c0));
  }

  /* Una postura de brazo, resuelta: los giros del hombro, el brazo, el antebrazo y la mano. */
  function resuelve(B, e){
    const s = B.s, lado = v => [v[0]*s, v[1], v[2]];
    // lo mas cerca del hombro que llega la muneca: el codo no cierra mas de lo que cierra un codo
    const corto = Math.sqrt(B.l1*B.l1 + B.l2*B.l2 - 2*B.l1*B.l2*Math.cos(CODO));
    let u, f, Dc = Q0, sube = 0;
    for(let vuelta = 0; vuelta < 2; vuelta++){
      const S = vuelta ? suma(B.pC, q_gira(Dc, resta(B.pA, B.pC))) : B.pA;
      if(e.muneca){
        const ancla = e.desde && anclas[e.desde] || B.pA, T = suma(ancla, por(lado(e.muneca), talla));
        const st = resta(T, S), d = tope(largo(st), corto, (B.l1 + B.l2)*.9985), dir = uno(st);
        const a = (B.l1*B.l1 - B.l2*B.l2 + d*d)/(2*d), alto = Math.sqrt(Math.max(0, B.l1*B.l1 - a*a));
        let polo = lado(e.codo || [.3, -1, -.4]);
        polo = resta(polo, por(dir, punto(polo, dir)));
        if(largo(polo) < 1e-4) polo = cruz(dir, EJE_X);
        const E = suma(suma(S, por(dir, a)), por(uno(polo), alto));
        u = uno(resta(E, S)); f = uno(resta(suma(S, por(dir, d)), E));
      } else { u = uno(lado(e.brazo)); f = uno(lado(e.antebrazo)); }
      // El hombro acompana: sube al levantar el brazo, y cuando se encoge.
      sube = tope((u[1] + .25)*.42, 0, .4) + (e.hombro || 0)*.24;
      Dc = q_eje(EJE_Z, s*sube);
    }
    // El brazo: su eje del codo es el que dobla hacia donde va el antebrazo.
    const sin_doblar = q_gira(q_de_a(B.u0, u), B.a0);
    const eje = uno(suma(cruz(u, f), por(sin_doblar, .06)));
    const Du = q_bases(B.u0, B.a0, u, eje);
    // El antebrazo: dobla el codo y gira, a medias, hacia donde tiene que mirar la palma.
    let Df = q_por(q_de_a(q_gira(Du, B.f0), f), Du);
    let h = uno(e.mano ? lado(e.mano) : q_gira(Df, B.h0));
    // La muneca dobla hasta donde dobla: si se le pide mas, la mano se queda en su tope.
    if(punto(h, f) < Math.cos(MUNECA)){ const fuera = uno(resta(h, por(f, punto(h, f)))); h = suma(por(f, Math.cos(MUNECA)), por(fuera, Math.sin(MUNECA))); }
    const palma = e.palma ? lado(e.palma) : q_gira(Df, B.n0);
    const plano = v => uno(resta(v, por(f, punto(v, f))));
    const de = plano(q_gira(Df, B.n0)), a_ = plano(palma);
    const torsion = Math.atan2(punto(cruz(de, a_), f), punto(de, a_));
    Df = q_por(q_eje(f, torsion*.6), Df);
    const Dm = q_bases(B.h0, B.n0, h, palma);
    const W = n => H[B.L + n].mundo;
    const Wc = q_por(Dc, W('Shoulder')), Wa = q_por(Du, W('Arm')), Wf = q_por(Df, W('ForeArm')), Wm = q_por(Dm, W('Hand'));
    return {Shoulder: sobre(B.L + 'Shoulder', Dc), Arm: q_por(q_inv(Wc), Wa), ForeArm: q_por(q_inv(Wa), Wf), Hand: q_por(q_inv(Wf), Wm),
            dedos: e.dedos === undefined ? REPOSO.dedos : e.dedos, indice: e.indice === undefined ? null : e.indice, pulgar: e.pulgar === undefined ? null : e.pulgar};
  }
  function mezcla_brazo(a, b, k){
    if(k <= .0005) return a;
    const r = {dedos: mezcla(a.dedos, b.dedos, k),
               indice: mezcla(a.indice === null ? a.dedos : a.indice, b.indice === null ? b.dedos : b.indice, k),
               pulgar: mezcla(a.pulgar === null ? a.dedos*.5 : a.pulgar, b.pulgar === null ? b.dedos*.5 : b.pulgar, k)};
    for(const n of ['Shoulder', 'Arm', 'ForeArm', 'Hand']) r[n] = q_entre(a[n], b[n], k);
    return r;
  }
  // De como esta el brazo a la postura de un gesto. Por el camino corto la mano sale a un lado en arco (y, de medio
  // cuerpo, se sale de lo que se ve): si la postura dice por donde pasar (`por`), el camino se curva hacia alli.
  function lleva_brazo(B, b, e, k){
    const llega = resuelve(B, e);
    if(!e.por) return mezcla_brazo(b, llega, k);
    const paso = resuelve(B, e.por), {dedos, indice, pulgar} = mezcla_brazo(b, llega, k);        // los dedos no dan ese rodeo: se abren a su paso
    return Object.assign({}, mezcla_brazo(mezcla_brazo(b, paso, k), mezcla_brazo(paso, llega, k), k), {dedos, indice, pulgar});
  }
  const mueve = (e, dm) => Object.assign({}, e, {muneca: suma(e.muneca, dm)});

  /* La cadera y los pies de un gesto que mueve el cuerpo entero (`cuerpo`). `giro`: hacia donde mira la cadera; `cadera`: lo que
     se va de su sitio, en los ejes de ella y en las medidas de las posturas; `inclina`: [cabeceo, giro, ladeo]; `pies`: de cada
     uno, hacia donde mira (giro), cuanto de lo que se separan en reposo guardan (abre: 1, todo), lo que se alza y lo que levanta el talon
     sobre la punta (radianes); y `manda`, de 0 a 1, cuanto cuenta todo ello frente a como estaria sin el gesto. Los pies van
     donde se les dice, plantados en el mundo, y las rodillas doblan lo que haga falta. */
  function planta(P, pie, cadera_en, Dc, giro){
    const eje_x = v => q_gira(q_eje(EJE_Y, pie.giro), v), separa = (P.pF[0] - apoyo[0])*(pie.abre - 1);
    const punta = suma(suma(apoyo, eje_x(suma(resta(P.pT, apoyo), [separa, 0, 0]))), [0, pie.alza*talla, 0]);
    const Dp = q_por(q_eje(EJE_Y, pie.giro), q_eje(EJE_X, pie.talon)), tobillo = suma(punta, q_gira(Dp, resta(P.pF, P.pT)));
    const ingle = suma(cadera_en, q_gira(Dc, resta(P.pU, H.Hips.sitio))), st = resta(tobillo, ingle);
    const d = Math.min(largo(st), (P.l1 + P.l2)*.9995), dir = uno(st), a = (P.l1*P.l1 - P.l2*P.l2 + d*d)/(2*d), alto = Math.sqrt(Math.max(0, P.l1*P.l1 - a*a));
    // la rodilla mira entre donde mira la cadera y donde mira el pie; la espinilla, mas hacia el pie
    const hacia_alli = k => q_eje(EJE_Y, mezcla(giro, pie.giro, k)), Q1 = hacia_alli(.5), Q2 = hacia_alli(.8);
    let saca = q_gira(Q1, P.rodilla); saca = uno(resta(saca, por(dir, punto(saca, dir))));
    const rodilla = suma(suma(ingle, por(dir, a)), por(saca, alto)), u = uno(resta(rodilla, ingle)), f = uno(resta(suma(ingle, por(dir, d)), rodilla));
    const W = n => H[P.L + n].mundo;
    const Wu = q_por(q_bases(P.u0, EJE_Z, u, q_gira(Q1, EJE_Z)), W('UpLeg')), Wl = q_por(q_bases(P.f0, EJE_Z, f, q_gira(Q2, EJE_Z)), W('Leg')), Wp = q_por(Dp, W('Foot'));
    // en el aire, la punta va con el pie; apoyada, plana en el suelo
    const Wt = q_por(q_eje(EJE_Y, pie.giro), q_por(q_eje(EJE_X, Math.min(pie.talon, 0)), W('ToeBase')));
    return {UpLeg: q_por(q_inv(q_por(Dc, H.Hips.mundo)), Wu), Leg: q_por(q_inv(Wu), Wl), Foot: q_por(q_inv(Wl), Wp), ToeBase: q_por(q_inv(Wp), Wt)};
  }
  const QUIETO = {giro: 0, abre: 1, alza: 0, talon: 0};

  /* ---------- lo que cambia de un cuadro a otro ---------- */
  let t = 0, ritmo = 1, fase = 'espera', fase_antes = 'espera', fuerza = 0, suave = 0, desde_fase = 0, sono = -9;
  let animo = 'espera', desde_animo = 0, contigo_hasta = -9;
  const hacia = f => 1 - Math.pow(1 - f, ritmo);
  const cabeza = {giro: 0, cabeceo: 0, ladeo: 0, ojos: 0, ojos_y: 0, vg: 0, vc: 0, vl: 0};
  const porte = {cabeceo: 0, giro: 0, vc: 0, vg: 0};  // como lleva el torso
  let atiende = {giro: 0, cabeceo: 0}, atiende_hasta = 0, aparte = false, clavada = null, mira_antes = 0, tic = {x: 0, y: 0, hasta: 0};
  let cabezada = -1, cabezada_prox = 3;
  let prox_parpado = 2.5, cierre = -1;
  let boca = 0, techo = .3, media = 0, cerrada = true, silaba = {desde: 0, hasta: 0, abre: 0, vocal: VOCALES[0], consonante: CONSONANTES[0], luego: CONSONANTES[0]};
  let acento = 0, marca = {desde: -9, base: 0}, charla = {modo: 0, hasta: 0}, pesos = {bajoD: 0, bajoI: 0, altoD: 0, altoI: 0, piensa: 0};
  const caben = {x: 1, v: 0}; let nuevo = true;
  let actual = null, saliente = null, saludo = null, descansa_hasta = -9, entiende = -9, respira = 1, ceja = 1;
  const expresion = {}; for(const n of DE_LA_CARA) expresion[n] = 0;
  const labios = {}, quiere_labios = {}, vivo = VIVE.map(() => ({v: 0, va: 0, hasta: 0, brio: 2}));
  for(const n of LABIOS) labios[n] = quiere_labios[n] = 0;
  let separa = 0;                                     // lo que separa los labios: `boca`, sin cerrarse entre silaba y silaba
  const formas = {}, giros = {}, cadera = [0, 0, 0], salida = {giros, cadera, formas, boca: 0, cara: [0, 0, 0]};

  function curva_parpado(k){                           // cierra deprisa, se queda un instante y abre mas despacio
    if(k <= 0 || k >= 1) return 0;
    if(k < .3) return blando(k/.3);
    if(k < .4) return 1;
    return 1 - blando((k - .4)/.6);
  }
  function parpadeo(){
    if(cierre < 0 && t > prox_parpado){ cierre = t; prox_parpado = t + (azar() < .06 ? .9 : 3.2 + azar()*4.6); }
    if(cierre < 0) return 0;
    const k = (t - cierre)/DURA_PARPADO;
    if(k >= 1){ cierre = -1; return 0; }
    return curva_parpado(k);
  }

  /* La boca. Cuanto abre lo dice el compas de silabas de ui/cara.js (el nivel de la voz dice cuando se
     mueve; como, no: no baja entre silabas). Aqui cada silaba lleva ademas su vocal y su consonante. */
  function apertura(dt){
    if(fase !== 'habla'){ cerrada = true; return 0; }
    techo = Math.max(SUELO, fuerza, techo*(1 - dt*.25));
    media += (fuerza - media)*Math.min(1, dt/.2);
    if(fuerza < techo*.14 || fuerza < media*.5){ cerrada = true; return 0; }
    if(cerrada || t >= silaba.hasta){
      const calla = !cerrada && azar() < .1;
      silaba = {desde: t, hasta: t + (calla ? .12 + azar()*.10 : .17 + azar()*.10), abre: calla ? 0 : .6 + azar()*.4,
                vocal: elige(VOCALES), consonante: silaba.luego, luego: elige(CONSONANTES)};
      if(silaba.abre > .86 && fuerza > media*1.05) { marca = {desde: t, base: acento}; ceja = azar() < .28 ? .25 : .7 + azar()*.5; }      // una silaba fuerte: la marca con las manos y las cejas
      cerrada = false;
    }
    const k = (t - silaba.desde)/(silaba.hasta - silaba.desde);
    return k > .74 ? 0 : Math.min(1, (.65 + .35*fuerza/techo)*silaba.abre*Math.sin(Math.PI*k/.74)*1.3);
  }

  /* La cabeza y la mirada: lo mismo que hace el retrato (ui/cara.js), con el cuello de verdad. */
  function mueve_cabeza(dt, mira){
    let giro, cabeceo, ladeo, brio = 5;
    if(animo === 'atiende'){
      giro = cabeceo = ladeo = 0;
    } else if(fase === 'oye'){
      giro = 0; cabeceo = .28; ladeo = .55;
      if(!calma && cabezada < 0 && t > cabezada_prox){ cabezada = 0; cabezada_prox = t + 2.2 + azar()*2.5; }
    } else if(fase === 'piensa'){
      giro = -.42; cabeceo = -.38; ladeo = -.3; brio = 3.8;
    } else if(fase === 'habla' && calma){
      giro = 0; cabeceo = .05; ladeo = 0;
    } else if(fase === 'habla'){
      giro = Math.sin(t*.83)*.26 + Math.sin(t*1.9)*.09;
      cabeceo = .05 + (suave - .3)*.5 + Math.sin(t*1.31)*.08 - acento*.12; ladeo = Math.sin(t*.57)*.35; brio = 7;
    } else {
      // En espera esta contigo; de vez en cuando mira un momento a un lado, y vuelve.
      if(t > atiende_hasta){
        aparte = !calma && !aparte && azar() < .3;
        atiende = calma ? {giro: 0, cabeceo: 0} : aparte ? {giro: (azar() < .5 ? -1 : 1)*(.3 + azar()*.3), cabeceo: (azar() - .5)*.3}
                : {giro: (azar() - .5)*.16, cabeceo: (azar() - .5)*.14};
        atiende_hasta = t + (aparte ? 1.2 + azar()*1.6 : 3 + azar()*4);
      }
      const contigo = aparte && actual && actual.pedido;                // lo que se le pide lo hace mirando a quien lo pide
      giro = contigo ? 0 : atiende.giro; cabeceo = contigo ? 0 : atiende.cabeceo; ladeo = 0; brio = 4.2;
    }
    giro += mira.x*.5; cabeceo += mira.y*.3;
    if(!calma){ giro += Math.sin(t*.37)*.035 + Math.sin(t*.91 + 1)*.02; cabeceo += Math.sin(t*.29 + 2)*.04; ladeo += Math.sin(t*.23 + 4)*.10; }
    if(Math.abs(giro - mira_antes) > .45 && cierre < 0) cierre = t;      // un cambio grande de mirada: parpadea
    mira_antes = giro;
    let empuje = 0;
    if(cabezada >= 0){ cabezada += dt; const k = cabezada/.7; if(k >= 1 || fase !== 'oye') cabezada = -1; else { empuje += Math.sin(k*Math.PI)*.28; brio = 8; } }
    const mira_giro = tope(giro, -1.15, 1.15), mira_cab = tope(cabeceo, -1.1, 1.1);
    const a_giro = mira_giro*.86, a_cab = mira_cab*.86 + empuje, a_lad = ladeo - cabeza.giro*.22;
    if(clavada){ Object.assign(cabeza, clavada, {vg: 0, vc: 0, vl: 0}); return; }
    cabeza.vg += ((a_giro - cabeza.giro)*brio*brio - cabeza.vg*2*brio)*dt; cabeza.giro += cabeza.vg*dt;
    cabeza.vc += ((a_cab - cabeza.cabeceo)*brio*brio - cabeza.vc*2*brio)*dt; cabeza.cabeceo += cabeza.vc*dt;
    cabeza.vl += ((a_lad - cabeza.ladeo)*16 - cabeza.vl*8)*dt; cabeza.ladeo += cabeza.vl*dt;
    if(t > tic.hasta) tic = calma || azar() < .5 ? {x: 0, y: 0, hasta: t + .8 + azar()*2}
                                                  : {x: (azar() - .5)*.4, y: (azar() - .5)*.3, hasta: t + .25 + azar()*.6};
    let ox, oy;
    if(animo === 'oye' || animo === 'habla' || animo === 'atiende'){
      // Te mira a ti: lo que la cabeza se aparta, lo deshacen los ojos.
      ox = -cabeza.giro*GIRO/.5 + mira.x*.25 + tic.x*.4; oy = -(cabeza.cabeceo - empuje)*CABECEO/.42 + mira.y*.2 + tic.y*.4;
    } else {
      ox = (mira_giro - cabeza.giro)*1.7 + tic.x + (animo === 'piensa' ? -.3 : 0);
      oy = (mira_cab - (cabeza.cabeceo - empuje))*1.4 + tic.y + (animo === 'piensa' ? -.55 : 0);
    }
    cabeza.ojos += (tope(ox, -1, 1) - cabeza.ojos)*hacia(.42); cabeza.ojos_y += (tope(oy, -1, 1) - cabeza.ojos_y)*hacia(.42);
  }

  /* ---------- la postura viva: las capturas de una persona, por debajo de todo ----------
     Suena siempre un clip, y solo uno (`base`). Al pasar a otro no se funden: el nuevo manda desde ese mismo cuadro, y lo que
     habia de diferencia (cuanto y a que velocidad se movia cada hueso) se apaga por su cuenta, como lo que pesa y frena. Por eso
     se puede cambiar cuando sea, a mitad de un gesto y otra vez a mitad del cambio, sin un salto. Encima se pone lo que no viene
     en las capturas: los pies clavados en su sitio, la cabeza vuelta hacia quien la mira, y los gestos calculados. */
  function da_vida(M){
    const CADENA = [['Hips', ''], ['Spine', 'Hips'], ['Spine1', 'Spine'], ['Spine2', 'Spine1'], ['Neck', 'Spine2'], ['Head', 'Neck']];
    for(const L of ['Left', 'Right']) for(const [h, de] of [['UpLeg', 'Hips'], ['Leg', 'UpLeg'], ['Foot', 'Leg'], ['ToeBase', 'Foot'], ['Shoulder', 'Spine2'], ['Arm', 'Shoulder'], ['ForeArm', 'Arm'], ['Hand', 'ForeArm']])
      CADENA.push([L + h, de === 'Hips' || de === 'Spine2' ? de : L + de]);
    if(CADENA.some(([n]) => !H[n] || !M.huesos.includes(n)) || M.huesos.some(n => !H[n]) || ['reposo', 'escuchar', 'pensar', 'hablar'].some(c => !M.de[c])) return null;
    const K = CADENA.length, NOMBRES = CADENA.map(c => c[0]).concat(M.huesos.filter(n => !CADENA.some(c => c[0] === n))), N = NOMBRES.length;
    const J = {}; NOMBRES.forEach((n, i) => { J[n] = i; });
    const orden = M.huesos.map(n => J[n]), padre = CADENA.map(c => c[1] ? J[c[1]] : -1);
    // de donde cuelga cada hueso, visto desde su padre; y como esta girado en el mundo en la postura del modelo
    const cuelga = new Float64Array(K*3), M0 = new Float64Array(K*4);
    for(let k = 0; k < K; k++){
      const h = H[NOMBRES[k]], p = padre[k] < 0 ? null : H[NOMBRES[padre[k]]];
      M0.set(h.mundo, k*4);
      if(!p) continue;
      const suyo = q_por(q_inv(p.mundo), h.mundo), d = suyo[0]*h.local[0] + suyo[1]*h.local[1] + suyo[2]*h.local[2] + suyo[3]*h.local[3];
      if(Math.abs(d) < .99999) return null;            // hay algun hueso por medio: los giros de las capturas no valdrian
      cuelga.set(q_gira(q_inv(p.mundo), resta(h.sitio, p.sitio)), k*3);
    }
    const [HIPS, SPINE, SPINE1, SPINE2, NECK, HEAD] = [0, 1, 2, 3, 4, 5];
    const LADOS = ['Left', 'Right'].map((L, i) => ({L, clave: i ? 'D' : 'I', s: i ? -1 : 1, B: brazos[i ? 'D' : 'I'], hombro: J[L + 'Shoulder'], brazo: J[L + 'Arm'], codo: J[L + 'ForeArm'], mano: J[L + 'Hand'],
      ingle: J[L + 'UpLeg'], rodilla: J[L + 'Leg'], pie: J[L + 'Foot'], punta: J[L + 'ToeBase'], alza: 0,
      dentro_x: {x: 0, v: 0}, dentro_y: {x: 0, v: 0}, pide_x: 0, pide_y: 0, iban: new Float64Array(8), fuera_x: {x: 0, v: 0}, fuera_z: {x: 0, v: 0}, recoge: {x: 1, v: 0}, cuanto: 1,
      suelto: {va: false, de: null, en: 0, sitio: [0, 1, 2].map(() => ({x: 0, v: 0})), giro: [0, 1, 2].map(() => ({x: 0, v: 0})), ahora: [0, 0, 0], ahora_giro: [0, 0, 0, 1]}}));
    // las puntas de los dedos (con la mano a medio abrir), vistas desde la mano
    for(const l of LADOS) l.yemas = ['Thumb', 'Index', 'Middle', 'Pinky'].map(d => H[l.L + 'Hand' + d + '3'] || H[l.L + 'Hand' + d + '1']).filter(Boolean)
      .map(h => q_gira(q_inv(H[l.L + 'Hand'].mundo), por(resta(h.sitio, H[l.L + 'Hand'].sitio), 1.12)));

    const Q = new Float64Array(N*4), Q2 = new Float64Array(N*4), S = new Float64Array(N*4), V = new Float64Array(N*3), X = new Float64Array(N*3), U = new Float64Array(N*3);
    const C = [0, 0, 0], C2 = [0, 0, 0], CS = [0, 0, 0], CV = [0, 0, 0], CX = [0, 0, 0], CU = [0, 0, 0];
    const Wq = new Float64Array(K*4), Wp = new Float64Array(K*3), a4 = new Float64Array(4), b4 = new Float64Array(4), c4 = new Float64Array(4), a3 = [0, 0, 0], b3 = [0, 0, 0];
    const raiz = Float64Array.from(lleva_cadera), giros_ = NOMBRES.map(n => giros[n] = [0, 0, 0, 1]);
    // lo que tarda en apagarse la mitad de una diferencia: el tronco pesa mas que una mano
    const PESA = NOMBRES.map(n => /Hand./.test(n) ? .16 : /Hand|ForeArm|Arm|Shoulder/.test(n) ? .21 : /Neck|Head/.test(n) ? .24 : .32), cae = PESA.map(m => 1.386294/m), CAE_C = 1.386294/.34;

    /* De los giros respecto del padre (en L) al mundo: Wq, como esta girado cada hueso, y Wp, donde esta. */
    function arma(L, c, desde, hasta){
      for(let k = desde; k < hasta; k++){
        if(k === 0){
          l_por(Wq, 0, raiz, 0, L, 0);
          l_gira(a3, 0, raiz, 0, c[0], c[1], c[2]);
          for(let q = 0; q < 3; q++) Wp[q] = H.Hips.sitio[q] + a3[q]/suyas;
          continue;
        }
        const p = padre[k];
        l_por(Wq, k*4, Wq, p*4, L, k*4);
        l_gira(a3, 0, Wq, p*4, cuelga[k*3], cuelga[k*3 + 1], cuelga[k*3 + 2]);
        for(let q = 0; q < 3; q++) Wp[k*3 + q] = Wp[p*3 + q] + a3[q];
      }
    }
    const toma = (clip, t_, Q_, C_) => { M.pon(clip, t_, Q_, C_, orden); if(clip.reflejo) refleja(Q_, C_); };

    /* Una captura vista en un espejo: lo que hizo con la derecha, con la izquierda. Con las frases vale (nadie habla siempre con la
       misma mano) y son el doble. Los brazos y los dedos cambian de lado tal cual; el tronco no, que carga el peso en una pierna: de
       el se refleja lo que se mueve desde la postura de pie, y las piernas se quedan en ella (los pies van clavados). Y la cadera, si en la
       captura se echa hacia el otro pie, en el espejo se echaria mas alla del que ya la sostiene, y se caeria: ahi se queda corta. */
    toma(M.de.reposo[0], 0, Q, C); arma(Q, C, 0, K);
    const Q0_ = Float64Array.from(Q), W0 = Float64Array.from(Wq), C0 = C.slice(), Rq = new Float64Array(K*4), Rl = new Float64Array(N*4);
    const DEL_BRAZO = NOMBRES.slice(0, K).map(n => /Shoulder|Arm|Hand/.test(n)), LO_DE_ANTES = NOMBRES.slice(0, K).map((n, k) => k <= HEAD ? W0 : M0);
    const W_CADERA = Wp[0] - (Wp[LADOS[0].pie*3] + Wp[LADOS[1].pie*3])/2, SOSTIENE = .03*talla*suyas;      // hacia que pie carga el peso, de pie; y lo que aun se puede echar hacia el
    const del_otro = NOMBRES.map(n => J[/^Left/.test(n) ? n.replace('Left', 'Right') : n.replace('Right', 'Left')]), espejo = q => [q[0], -q[1], -q[2], q[3]];
    // de cada falange, lo que hay que ponerle delante y detras a su giro reflejado para que sea el de la falange del otro lado
    const falanges = [];
    for(let i = K; i < N; i++){
      const de_quien = n => { const j = +n.slice(-1); return H[j > 1 ? n.slice(0, -1) + (j - 1) : n.replace(/Hand.*/, 'Hand')].mundo; }, n = NOMBRES[i], m = NOMBRES[del_otro[i]];
      if(m === undefined || !/Hand\D+\d$/.test(n)) continue;
      falanges.push([i, del_otro[i], q_por(q_inv(de_quien(m)), espejo(de_quien(n))), q_por(espejo(q_inv(H[n].mundo)), H[m].mundo)]);
    }
    function refleja(Q_, C_){
      Rl.set(Q0_);
      l_gira(a3, 0, raiz, 0, C_[0] - C0[0], C_[1] - C0[1], C_[2] - C0[2]);
      const carga = Math.sign(W_CADERA)*-a3[0], corta_ = carga > 1e-9 ? SOSTIENE*Math.tanh(carga/SOSTIENE)/carga : 1;
      c4[0] = -raiz[0]; c4[1] = -raiz[1]; c4[2] = -raiz[2]; c4[3] = raiz[3]; l_gira(C_, 0, c4, 0, -a3[0]*corta_, a3[1], a3[2]);
      for(let q = 0; q < 3; q++) C_[q] += C0[q];
      for(let k = 0; k < K; k++){
        l_por(Rq, k*4, k ? Rq : raiz, k ? padre[k]*4 : 0, Q_, k*4);
        if(k > HEAD && !DEL_BRAZO[k]) continue;
        const otro = del_otro[k], de = LO_DE_ANTES[k];
        l_quita(a4, 0, Rq, k*4, de, k*4); a4[1] = -a4[1]; a4[2] = -a4[2];
        if(!k){ b4[0] = b4[1] = b4[2] = 0; b4[3] = 1; l_entre(a4, 0, b4, 0, a4, 0, corta_); }
        l_por(Rl, otro*4, a4, 0, de, otro*4);
      }
      for(let i = K; i < N; i++) for(let q = i*4; q < i*4 + 4; q++) Rl[q] = Q_[q];
      for(let k = 0; k < K; k++) if(k <= HEAD || DEL_BRAZO[k]) l_desde(Q_, k*4, k ? Rl : raiz, k ? padre[k]*4 : 0, Rl, k*4); else for(let q = k*4; q < k*4 + 4; q++) Q_[q] = Q0_[q];
      for(const [i, otro, antes_, luego] of falanges){ a4[0] = Rl[i*4]; a4[1] = -Rl[i*4 + 1]; a4[2] = -Rl[i*4 + 2]; a4[3] = Rl[i*4 + 3]; l_por(b4, 0, antes_, 0, a4, 0); l_por(Q_, otro*4, b4, 0, luego, 0); }
    }
    /* Lo que se sabe de cada clip que sube las manos, medido una vez: cuando empiezan a subir (`sale`), cuando ya estan arriba
       (`arriba`), cuando empiezan a volver (`recoge`) y cuando han vuelto (`fin`); lo vivo que es (`brio`) y por donde pasan las yemas
       (`huella`), para saber si caben en lo que se ve. */
    toma(M.de.reposo[0], 0, Q, C); arma(Q, C, 0, K);
    const RESTO = LADOS.map(l => [0, 1, 2].map(q => Wp[l.mano*3 + q] - Wp[q]));      // donde cuelgan las manos, desde la cadera
    const PISA = LADOS.map(l => ({pie: Array.from(Wp.subarray(l.pie*3, l.pie*3 + 3)), punta: Array.from(Wp.subarray(l.punta*3, l.punta*3 + 3)), giro: Array.from(Wq.subarray(l.pie*4, l.pie*4 + 4)), giro_punta: Array.from(Wq.subarray(l.punta*4, l.punta*4 + 4))}));
    const centro = [(PISA[0].pie[0] + PISA[1].pie[0])/2, suelo, (PISA[0].pie[2] + PISA[1].pie[2])/2];      // entre los dos pies, en el suelo
    l_gira(a3, 0, Wq, 0, 0, 0, 1); const giro_cadera = Math.atan2(a3[0], a3[2]), PECHO_EN = [Wp[SPINE2*3] - Wp[0], Wp[SPINE2*3 + 2] - Wp[2]];
    for(const l of LADOS){ l.pierna = [[l.ingle, l.rodilla], [l.rodilla, l.pie]]; l.pierna_mide = (Math.hypot(...cuelga.subarray(l.rodilla*3, l.rodilla*3 + 3)) + Math.hypot(...cuelga.subarray(l.pie*3, l.pie*3 + 3)))*.9994; }
    for(const l of LADOS) l.muslo0 = [l.ingle, l.rodilla].flatMap(h => [Wp[h*3] - Wp[0], Wp[h*3 + 2] - Wp[2]]);      // por donde le cae el muslo, parada
    const alzada = i => { const l = LADOS[i], o = l.mano*3; return Math.hypot(Wp[o] - Wp[0] - RESTO[i][0], Wp[o + 1] - Wp[1] - RESTO[i][1], Wp[o + 2] - Wp[2] - RESTO[i][2])/talla; };
    const PASO_HUELLA = 1/12, marcas = {};
    function marca(c){
      const cuantos = Math.max(2, Math.round(c.segundos/PASO_HUELLA)), d = new Float32Array(cuantos + 1), huella = new Float32Array((cuantos + 1)*8), donde = [];
      let anda = 0, techo_ = 0; const antes = [0, 0, 0, 0, 0, 0];
      for(let i = 0; i <= cuantos; i++){
        toma(c, Math.min(c.segundos*.9999, i*c.segundos/cuantos), Q, C); arma(Q, C, 0, K);
        d[i] = Math.max(alzada(0), alzada(1)); techo_ = Math.max(techo_, d[i]);
        LADOS.forEach((l, j) => {
          const o = l.mano*3;
          if(i) anda += Math.hypot(Wp[o] - antes[j*3], Wp[o + 1] - antes[j*3 + 1], Wp[o + 2] - antes[j*3 + 2])/talla;
          for(let q = 0; q < 3; q++){ antes[j*3 + q] = Wp[o + q]; donde.push((Wp[o + q] - Wp[q])/talla); }
          let lejos = -9;
          for(const y of l.yemas){                     // de sus yemas, la que mas se aparta; y la mas alta
            l_gira(a3, 0, Wq, l.mano*4, y[0], y[1], y[2]);
            const x = (Wp[o] + a3[0])*l.s, h = i*8 + j*4;
            if(x > lejos){ lejos = x; huella[h] = x; huella[h + 1] = Wp[o + 1] + a3[1]; huella[h + 2] = Wp[o + 2] + a3[2]; }
            huella[h + 3] = Math.max(huella[h + 3], Wp[o + 1] + a3[1]);
          }
        });
      }
      const s = i => i*c.segundos/cuantos, m = {huella, cuantos, segundos: c.segundos, techo: techo_, brio: anda/c.segundos, sale: 0, arriba: 0, recoge: c.segundos, fin: c.segundos, postura: [0, 0, 0, 0, 0, 0]};
      if(techo_ > .08){
        const nada = Math.max(.035, techo_*.1);
        let i = 0; while(i < cuantos && d[i] < nada) i++; m.sale = Math.max(0, s(i) - .22);
        while(i < cuantos && d[i] < techo_*.45) i++; m.arriba = s(i);
        let j = cuantos; while(j > 0 && d[j] < nada) j--; m.fin = Math.min(c.segundos, s(j) + .06);
        while(j > 1 && (d[j] < techo_*.38 || d[j - 1] > d[j] + .002)) j--; m.recoge = Math.max(m.arriba, s(j));
        if(c.sosten) m.recoge = Math.max(m.recoge, c.sosten[1]);
        if(c.bucle){ m.sale = 0; m.fin = c.segundos; }
      } else if(!c.bucle){ m.recoge = c.segundos*.75; m.fin = c.segundos - .1; }
      let cuantas = 0;                                 // la postura que se le ve: donde tiene las manos, de media, mientras gesticula
      for(let i = 0; i <= cuantos; i++) if(s(i) >= m.arriba && s(i) <= m.recoge){ cuantas++; for(let q = 0; q < 6; q++) m.postura[q] += donde[i*6 + q]; }
      m.postura = m.postura.map(x => x/(cuantas || 1));
      return marcas[c.nombre] = m;
    }
    for(const n in M.clips) marca(M.clips[n]);
    /* Las frases con las manos: las de hablar, cada una con una mano y con la otra. Y los tramos de escuchar en los que las manos no paran:
       a quien escucha no le van (parece que quiere hablar ella), pero son de los buenos cuando es ella la que habla. */
    const INQUIETAS = .2, FRASES = M.de.hablar.concat(M.de.escuchar.filter(c => marcas[c.nombre].techo > INQUIETAS).map(c => Object.assign({}, c, {nombre: c.nombre + '-hablando', bucle: false})))
      .flatMap(c => [c, Object.assign({}, c, {nombre: c.nombre + '-i', reflejo: true})].map(x => Object.assign(x, {gesto: c.nombre})));
    for(const c of FRASES) if(!marcas[c.nombre]) marca(c);
    // lo viva que es cada una entre las suyas, de 0 (la mas sosegada) a 1
    FRASES.slice().sort((a, b) => marcas[a.nombre].brio - marcas[b.nombre].brio).forEach((c, i, todas) => { marcas[c.nombre].viva = i/(todas.length - 1); });

    /* Los pies de una captura que los mueve, donde los puso ella: salen del clip tal cual, y no del cuerpo que aun viene de otra postura
       (con lo que le quede por apagar se hundirian en el suelo). Un pie que cambia de sitio arrastrando la punta, aqui da un paso: `pasos`
       dice cuando, y se levanta lo justo. */
    const Pq = new Float64Array(5*4), Pp = new Float64Array(5*3), PASO = .02, pasos = {};
    function pies_de(Q_, C_, i){                       // la cadera, y por la pierna abajo: ingle, rodilla, pie y punta
      const l = LADOS[i], baja = [HIPS, l.ingle, l.rodilla, l.pie, l.punta];
      l_por(Pq, 0, raiz, 0, Q_, 0); l_gira(a3, 0, raiz, 0, C_[0], C_[1], C_[2]);
      for(let q = 0; q < 3; q++) Pp[q] = H.Hips.sitio[q] + a3[q]/suyas;
      for(let k = 1; k < 5; k++){
        const h = baja[k]; l_por(Pq, k*4, Pq, k*4 - 4, Q_, h*4); l_gira(a3, 0, Pq, k*4 - 4, cuelga[h*3], cuelga[h*3 + 1], cuelga[h*3 + 2]);
        for(let q = 0; q < 3; q++) Pp[k*3 + q] = Pp[k*3 - 3 + q] + a3[q];
      }
    }
    for(const n in CAPTURAS) if(CAPTURAS[n].pies && M.clips[CAPTURAS[n].clip]){
      const c = M.clips[CAPTURAS[n].clip], cada = 1/30, suyos = pasos[c.nombre] = [];
      for(let i = 0; i < 2; i++){
        let de = -1, x = 0, z = 0, x0 = 0, z0 = 0;
        for(let s = 0; s <= c.segundos; s += cada){
          toma(c, s, Q, C); pies_de(Q, C, i);
          const va = s > 0 ? Math.hypot(Pp[12] - x, Pp[14] - z)/talla/cada : 0;
          if(va > .05 && de < 0){ de = s - cada; x0 = x; z0 = z; }
          if(va <= .05 && de >= 0){ if(Math.hypot(Pp[12] - x0, Pp[14] - z0) > .012*talla) suyos.push({i, de: de - .06, a: s + .04}); de = -1; }
          x = Pp[12]; z = Pp[14];
        }
      }
    }
    const alza_del_paso = (clip, s, i) => { for(const p of pasos[clip] || []) if(p.i === i && s > p.de && s < p.a) return PASO*talla*Math.pow(Math.sin(Math.PI*(s - p.de)/(p.a - p.de)), 2); return 0; };

    // Si la captura salta a otro sitio (al recoger, o al venir de otra), el pie que iba suelto no salta con ella: sigue desde donde estaba.
    function sigue_el_pie(l, dt){
      const f = l.suelto, salta = f.va && (f.de !== base || Math.abs(base.en - f.en) > .1 + 2*dt);
      if(!f.va) for(const m of f.sitio.concat(f.giro)) m.x = m.v = 0;
      if(salta){
        for(let q = 0; q < 3; q++){ f.sitio[q].x = f.ahora[q] - Pp[9 + q]; f.sitio[q].v = 0; }
        l_quita(a4, 0, f.ahora_giro, 0, Pq, 12); l_vector_de(a3, 0, a4, 0);
        for(let q = 0; q < 3; q++){ f.giro[q].x = a3[q]; f.giro[q].v = 0; }
      } else for(let q = 0; q < 3; q++){ persigue(f.sitio[q], 0, 12, dt); persigue(f.giro[q], 0, 12, dt); }
      f.va = true; f.de = base; f.en = base.en;
      for(let q = 0; q < 3; q++) Pp[9 + q] += f.sitio[q].x;
      l_giro_de(a4, 0, f.giro[0].x, f.giro[1].x, f.giro[2].x); l_por(Pq, 12, a4, 0, Pq, 12); l_por(Pq, 16, a4, 0, Pq, 16);
      for(let q = 0; q < 3; q++) f.ahora[q] = Pp[9 + q]; for(let q = 0; q < 4; q++) f.ahora_giro[q] = Pq[12 + q];
    }

    /* --- lo que suena --- */
    let base = null, papel = 'lazo', compas = 1, ultimos = [], descanso = -9, seguidas = 0, sosten_t = 0, cansa = 0, pensado = '', hecho_por = null, frase_hasta = 0, ajustado = -9, ajustado_a = null;
    const dichas = [];                                 // los gestos con los que ha ido acompanando lo que dice, el ultimo al final
    let lee = {largo: 0, fuerte: 0}, cabe_ = 1, cabran_ = 1, ancho_ = null, centro_x = 0, estrecha = 0, veia = 0, clavados = 1, cansada_hasta = -9;
    let lento_g = 0, lento_c = .06, lento_l = 0, manos_arriba = 0;
    const ojo = {x: 0, y: 0}, cara_en = [0, 0, 0], mirar = {giro: 0, cabeceo: 0, sigue: 1, hasta: -9};

    // Pasa a sonar otro clip, desde el segundo `desde`: lo que habia de diferencia con lo que se veia, y su velocidad, quedan para apagarse.
    function suena(clip, papel_, desde = 0, a_compas = 1){
      if(base){
        const D = .01;                                 // un instante despues: por donde iria lo de antes y por donde va lo nuevo
        toma(clip, desde, Q, C); toma(clip, desde + D*a_compas, Q2, C2);
        for(let i = 0; i < N; i++){
          const o = i*3;
          l_quita(a4, 0, S, i*4, Q, i*4); l_vector_de(X, o, a4, 0);
          l_giro_de(b4, 0, V[o]*D, V[o + 1]*D, V[o + 2]*D); l_por(b4, 0, b4, 0, S, i*4); l_quita(a4, 0, b4, 0, Q2, i*4); l_vector_de(a3, 0, a4, 0);
          for(let q = 0; q < 3; q++) U[o + q] = (a3[q] - X[o + q])/D;
        }
        for(let q = 0; q < 3; q++){ CX[q] = CS[q] - C[q]; CU[q] = CV[q] - (C2[q] - C[q])/D; }
      }
      base = {clip, t: desde, en: desde, m: marcas[clip.nombre], desde: t}; papel = papel_; compas = a_compas;
      ultimos.push(clip.nombre); if(ultimos.length > 4) ultimos.shift();
      sosten_t = 0;
    }
    const sortea = (lista, peso) => {
      let suma_ = 0; for(const c of lista) suma_ += c.vale = Math.max(1e-6, peso(c));
      let r = azar()*suma_; for(const c of lista){ r -= c.vale; if(r <= 0) return c; }
      return lista[lista.length - 1];
    };
    const visto = n => { const i = ultimos.lastIndexOf(n); return i < 0 ? 0 : ultimos.length - i; };       // 1, el ultimo que ha sonado; 0, hace tiempo
    /* Un tramo de fondo: de pie, sin hacer nada en particular, y con las manos quietas. Nunca el mismo dos veces seguidas, ni siempre desde
       el principio. A quien escucha le valen tambien los de estar de pie, si son de los que no mueven las manos: con los suyos solos, que son
       pocos, se le veria la vuelta. */
    const INQUIETO = {'reposo-4': .4}, FONDOS = {reposo: M.de.reposo, escuchar: M.de.escuchar.concat(M.de.reposo)};
    function fondo(clase, sereno){
      const c = sortea(FONDOS[clase], x => (visto(x.nombre) === 1 ? 0 : visto(x.nombre) ? .3 : 1)*(INQUIETO[x.nombre] || 1)*(x.clase === clase ? 1 : .5)*(marcas[x.nombre].techo > (sereno || clase === 'escuchar' ? .12 : INQUIETAS) ? 0 : 1));
      suena(c, 'lazo', base && c.bucle ? azar()*c.segundos*.6 : 0, .94 + azar()*.12);
      base.para = clase;
    }
    /* Lo que hay que recoger un gesto para que quepa en lo que se ve, desde su segundo `desde` y hasta `hasta`: por que hay que multiplicar lo que cada mano
       se va hacia fuera del hombro (1, cabe tal cual). Es el mismo gesto, mas pegado a ella: asi no se queda sin los amplios de medio cuerpo.
       Por encima del hombro no se cuenta: ahi la ventana es un arco, y eso lo resuelve `mete_en_cuadro`. */
    const RECOGE = [1, 1], RECOGE_MIN = .3;
    function cuanto_recoge(n, desde, hasta = 1e9){
      RECOGE[0] = RECOGE[1] = 1;
      if(!ancho_ || cabran_ < .5) return 1;
      const m = marcas[n], x0 = (H.LeftArm.sitio[0] - H.RightArm.sitio[0])/2;
      for(let i = 0; i <= m.cuantos; i++) if(i*m.segundos/m.cuantos >= desde && i*m.segundos/m.cuantos <= hasta) for(let j = 0; j < 2; j++){
        const h = i*8 + j*4, x = m.huella[h], y = m.huella[h + 1];
        if(x <= x0 || y > alto_hombro) continue;
        const a = ancho_(y, m.huella[h + 2]) - margen;
        if(a > 0 && x > a) RECOGE[j] = Math.min(RECOGE[j], tope((a - x0)/(x - x0), RECOGE_MIN, 1));
      }
      return Math.min(RECOGE[0], RECOGE[1]);
    }
    // Y si, viendosele solo el rostro, asomarian por abajo unas manos cortadas.
    function asoma(n){
      if(!ancho_ || cabran_ >= .5) return false;
      const m = marcas[n];
      for(let h = 0; h < m.huella.length; h += 4) if(ancho_(m.huella[h + 3], m.huella[h + 2]) > m.huella[h]) return true;
      return false;
    }
    /* La frase que acompana a lo que dice: por lo fuerte que lo dice y por lo que le queda por decir. Lo que mas delata a un muneco es
       que repita: ninguna vuelve hasta pasadas unas cuantas (la misma con la otra mano tambien es la misma), tarda en volver a valer como
       las demas, y se busca que la postura no sea la de las dos ultimas. `seguida`: viene de otra, y entra con las manos ya arriba. */
    const NO_VUELVE = 5, OLVIDA = 14, PARECIDA = .15;
    const cuanto_hace = gesto => { for(let i = 1; i <= dichas.length; i++) if(dichas[dichas.length - i].gesto === gesto) return i; return OLVIDA; };
    const lejos_de = (n, m) => { let d = 0; for(let q = 0; q < 6; q++) d += Math.pow(marcas[n].postura[q] - marcas[m].postura[q], 2); return Math.sqrt(d); };
    function frase(seguida){
      const quiere = tope(.45 + lee.fuerte*.4 + tope(techo - .5, -.2, .3)*.6 + (azar() - .5)*.4, 0, 1), queda = lee.largo ? tope(lee.largo/14 - (t - lee.desde), 1.5, 9) : 5;
      const c = sortea(FRASES, x => {
        const m = marcas[x.nombre], hace = cuanto_hace(x.gesto);
        if(hace <= NO_VUELVE) return 0;
        let vale = Math.pow(tope((hace - NO_VUELVE)/(OLVIDA - NO_VUELVE), 0, 1), 1.5)*Math.exp(-Math.pow((m.viva - quiere)/.45, 2))*Math.exp(-Math.abs(Math.log(Math.min(m.fin - m.sale, 8)/queda))*.5);
        for(let i = 1; i <= 2 && i <= dichas.length; i++) vale *= 1 - (i === 1 ? .9 : .5)*Math.exp(-Math.pow(lejos_de(x.nombre, dichas[dichas.length - i].nombre)/PARECIDA, 2));
        return vale*Math.exp(-Math.pow((1 - cuanto_recoge(x.nombre, m.sale))/.6, 2))*(asoma(x.nombre) ? .1 : 1);
      });
      const m = marcas[c.nombre], larga = m.recoge - m.arriba > 8, entra = larga ? m.arriba + azar()*(m.recoge - m.arriba - 6) : seguida ? Math.max(m.sale, m.arriba - .3) : m.sale;
      dichas.push(c); if(dichas.length > OLVIDA) dichas.shift();
      seguidas = seguida ? seguidas + 1 : 0;
      frase_hasta = larga ? entra + 4 + azar()*2 : m.recoge;             // de un tramo largo, un trozo
      suena(c, 'frase', entra, .95 + azar()*.12);
    }
    // Recoge las manos como las recogio la persona a la que se capturo: salta al final de ese mismo clip, y de ahi a lo que toque.
    function recoge(){
      if(manos_arriba < .06 && papel !== 'frase'){ papel = 'lazo'; if(!base.clip.bucle) fondo(clase_de_fondo()); return; }
      if(base.en < base.m.recoge - .02 && base.m.techo > .08) suena(base.clip, 'recoge', base.m.recoge, 1.05); else papel = 'recoge';
      ultimos.pop();
    }
    const clase_de_fondo = () => animo === 'oye' || animo === 'atiende' ? 'escuchar' : animo === 'habla' ? azar() < .5 ? 'escuchar' : 'reposo' : 'reposo';

    /* Lo que toca en cada momento. Las manos suben al empezar a hablar, aguantan en las pausas cortas (el clip casi se para) y
       se recogen cuando calla; a la barbilla solo se las lleva si lo que piensa le lleva un rato, y no todo el tiempo. */
    function elige_clip(dt){
      const hecho = base.t >= (base.clip.bucle ? base.clip.segundos : base.m.fin), manda = actual && actual.capta;
      if(manda){                                       // cada gesto, el suyo: tambien si le quita el sitio a otro que aun sonaba
        if(hecho_por !== actual){ hecho_por = actual; suena(M.clips[manda.clip], 'gesto', manda.de, manda.compas); }
        return;
      }
      if(papel === 'gesto'){ recoge(); return; }
      const suena_ = animo === 'habla' && t - sono < AGUANTA || animo === 'oye' && fase_antes_habla && t - sono < AGUANTA;
      const quieta = calma || g_mueve;                  // con calma, o en mitad de un gesto que mueve el cuerpo entero: ni frases ni la mano a la barbilla
      if(papel === 'frase'){
        if(!suena_ || quieta || actual && actual.pedido){ recoge(); return; }
        compas += ((t - sono > .22 ? .3 : 1) - compas)*(1 - Math.exp(-dt*7));                    // en una pausa las manos esperan donde estan
        if(base.t >= frase_hasta){
          if(seguidas < 3 && azar() < .74) frase(true); else { recoge(); compas = 1; descanso = t + 1.2 + azar()*2.2; }
        }
        return;
      }
      if(papel === 'pensar'){
        if(animo !== 'piensa' || cabe_ < .5 || quieta){ recoge(); return; }
        if(sosten_t > cansa){ cansada_hasta = t + 5 + azar()*4; recoge(); }
        return;
      }
      const puede_pensar = animo === 'piensa' && t - desde_animo > 1.3 && cabe_ > .5 && !quieta && t > cansada_hasta;
      const puede_hablar = animo === 'habla' && suave >= SE_OYE && t - sono < .1 && t > descanso && !quieta && !(actual && actual.pedido);
      if(papel === 'recoge' && !hecho && !(manos_arriba < .12 && (puede_pensar || puede_hablar))) return;
      if(puede_hablar){ frase(false); return; }
      if(puede_pensar){
        const c = sortea(M.de.pensar, x => x.nombre === pensado ? 0 : x.nombre === 'pensar-1' ? 1.6 : 1);
        pensado = c.nombre; cansa = 7 + azar()*6; suena(c, 'pensar', marcas[c.nombre].sale); return;
      }
      if(papel === 'recoge'){ fondo(clase_de_fondo(), g_mueve); return; }
      if(hecho){ fondo(clase_de_fondo(), g_mueve); return; }
      // al cambiar de lo que hace, cambia tambien de postura; pero no a cada momento
      const clase = base.para || base.clip.clase, otra = animo === 'oye' || animo === 'atiende' ? 'escuchar' : animo === 'espera' ? 'reposo' : clase;
      if((clase !== otra && t - base.desde > 1.2 && t - desde_animo > .25 && !g_mueve) || g_mueve && base.m.techo > .12){ if(manos_arriba > .1) recoge(); else fondo(g_mueve ? 'reposo' : otra, g_mueve); }
    }

    /* Un paso del clip que suena: su postura, mas lo que quede por apagar de la de antes. */
    function avanza_base(dt){
      if(!base) fondo('reposo');
      base.t += dt*compas;
      let tt = base.t;
      const sos = base.clip.sosten;
      if(papel === 'pensar' && sos && base.t > sos[0]){  // el tramo quieto se alarga yendo y viniendo por el, sin pararse en seco en las puntas
        sosten_t += dt; base.t = Math.min(base.t, sos[1]);
        const l = sos[1] - sos[0], x = sosten_t/l, i = Math.floor(x), f = x - i;
        tt = sos[0] + l*(i === 0 ? f + f*f - f*f*f : i % 2 ? 1 - f*f*(3 - 2*f) : f*f*(3 - 2*f));
      }
      base.en = tt; toma(base.clip, tt, Q, C);
      const lleva = dt > 1e-6 ? 1/dt : 0;
      for(let i = 0; i < N; i++){
        const o = i*3, y = cae[i], e = Math.exp(-y*dt);
        for(let q = o; q < o + 3; q++){ const j = U[q] + X[q]*y; X[q] = e*(X[q] + j*dt); U[q] = e*(U[q] - j*y*dt); }
        l_giro_de(a4, 0, X[o], X[o + 1], X[o + 2]); l_por(b4, 0, a4, 0, Q, i*4);
        if(lleva){
          l_quita(a4, 0, b4, 0, S, i*4); l_vector_de(a3, 0, a4, 0);
          for(let q = 0; q < 3; q++) V[o + q] = nacida ? a3[q]*lleva : 0;
        }
        for(let q = 0; q < 4; q++) S[i*4 + q] = b4[q];
      }
      const e = Math.exp(-CAE_C*dt);
      for(let q = 0; q < 3; q++){
        const j = CU[q] + CX[q]*CAE_C; CX[q] = e*(CX[q] + j*dt); CU[q] = e*(CU[q] - j*CAE_C*dt);
        const v = C[q] + CX[q]; if(lleva) CV[q] = nacida ? (v - CS[q])*lleva : 0; CS[q] = v;
      }
      nacida = true;
    }
    let nacida = false, fase_antes_habla = false, g_mueve = false;

    /* Lleva la punta de una pareja de huesos (la muneca, el tobillo) a donde se le diga: el codo, o la rodilla, dobla lo que haga
       falta y sigue apuntando hacia donde apuntaba; o hacia [hx, 0, hz] (la rodilla, que no dobla para atras ni hacia un lado), cuanto diga `k`.
       Los huesos van por el camino mas corto: no se retuercen sobre si mismos. */
    function lleva_a(a, b, c, x, y, z, hx = 0, hz = 0, k = 0){
      const A = a*3, B = b*3, D = c*3, ux = Wp[B] - Wp[A], uy = Wp[B + 1] - Wp[A + 1], uz = Wp[B + 2] - Wp[A + 2], fx = Wp[D] - Wp[B], fy = Wp[D + 1] - Wp[B + 1], fz = Wp[D + 2] - Wp[B + 2];
      const l1 = Math.sqrt(ux*ux + uy*uy + uz*uz), l2 = Math.sqrt(fx*fx + fy*fy + fz*fz);
      let dx = x - Wp[A], dy = y - Wp[A + 1], dz = z - Wp[A + 2]; const lejos = Math.sqrt(dx*dx + dy*dy + dz*dz) || 1e-9, d = Math.min(lejos, (l1 + l2)*.9997);
      dx /= lejos; dy /= lejos; dz /= lejos;
      const h = (l1*l1 - l2*l2 + d*d)/(2*d), alto = Math.sqrt(Math.max(0, l1*l1 - h*h)), va = ux*dx + uy*dy + uz*dz;
      let px = ux - dx*va, py = uy - dy*va, pz = uz - dz*va;
      if(k > 0){ const vh = hx*dx + hz*dz, m = .3*l1*k, r = 1 - k; px = px*r + (hx - dx*vh)*m; py = py*r - dy*vh*m; pz = pz*r + (hz - dz*vh)*m; }
      const lp = Math.sqrt(px*px + py*py + pz*pz) || 1e-9;
      px = dx*h + px/lp*alto; py = dy*h + py/lp*alto; pz = dz*h + pz/lp*alto;
      l_de_a(a4, 0, ux, uy, uz, px, py, pz);
      l_gira(a3, 0, a4, 0, fx, fy, fz);
      l_de_a(b4, 0, a3[0], a3[1], a3[2], dx*d - px, dy*d - py, dz*d - pz);
      l_por(Wq, a*4, a4, 0, Wq, a*4); l_por(c4, 0, a4, 0, Wq, b*4); l_por(Wq, b*4, b4, 0, c4, 0);
      Wp[B] = Wp[A] + px; Wp[B + 1] = Wp[A + 1] + py; Wp[B + 2] = Wp[A + 2] + pz;
      Wp[D] = Wp[A] + dx*d; Wp[D + 1] = Wp[A + 1] + dy*d; Wp[D + 2] = Wp[A + 2] + dz*d;
    }
    // El brazo entero, girado desde el hombro para que la mano apunte a otro sitio: el codo se queda doblado como estaba (llevada con el
    // codo, a un brazo que cuelga casi estirado se le abriria de golpe).
    function aparta_brazo(l, x, y, z){
      const A = l.brazo*3, B = l.codo*3, D = l.mano*3;
      l_de_a(a4, 0, Wp[D] - Wp[A], Wp[D + 1] - Wp[A + 1], Wp[D + 2] - Wp[A + 2], x - Wp[A], y - Wp[A + 1], z - Wp[A + 2]);
      for(const h of [B, D]){ l_gira(a3, 0, a4, 0, Wp[h] - Wp[A], Wp[h + 1] - Wp[A + 1], Wp[h + 2] - Wp[A + 2]); for(let q = 0; q < 3; q++) Wp[h + q] = Wp[A + q] + a3[q]; }
      for(let q = 0; q < 4; q++) b4[q] = a4[q];
      l_por(Wq, l.brazo*4, b4, 0, Wq, l.brazo*4); l_por(Wq, l.codo*4, b4, 0, Wq, l.codo*4);
    }
    const suma_giro = (k, cabeceo, giro, ladeo) => { l_gesto(a4, 0, cabeceo, giro, ladeo); l_por(Wq, k*4, a4, 0, Wq, k*4); };      // en los ejes de ella

    // El gesto, mas pegado a ella: la mano se acerca al hombro tanto mas cuanto mas se iba hacia fuera, y la postura no se rompe en el borde.
    function recoge_el_gesto(l, dt){
      persigue(l.recoge, l.cuanto, 6, dt);
      if(l.recoge.x > .998) return;
      const o = l.mano*3; let px = -9;
      for(const y of l.yemas){ l_gira(a3, 0, Wq, l.mano*4, y[0], y[1], y[2]); px = Math.max(px, (Wp[o] + a3[0])*l.s); }
      const d = px - (H.LeftArm.sitio[0] - H.RightArm.sitio[0])/2;
      if(d > 0) lleva_a(l.brazo, l.codo, l.mano, Wp[o] - l.s*(1 - l.recoge.x)*d*d/(d + .03*talla), Wp[o + 1], Wp[o + 2]);
    }

    /* La mano que se sale de lo que se ve, hacia dentro. Si es por arriba, donde la ventana en arco se estrecha, lo primero es
       bajarla lo justo para que quepa; lo que aun falte, hacia el centro. Cuanto falta sale de donde esta la mano, sin escalones:
       asi puede ir pegada a ella y llegar a tiempo aunque suba deprisa. */
    const alto_hombro = (H.LeftArm.sitio[1] + H.RightArm.sitio[1])/2, margen = .042*talla;
    function mete_en_cuadro(l, dt){
      let sx = 0, sy = 0, anda = 0;
      const o = l.mano*3, levantada = entre(.05, .16, l.alza)*cabe_;       // la que cuelga, cuelga: si no se ve entera es que se la mira de cerca, no que se haya ido
      for(let i = 0; i < l.yemas.length; i++){         // lo que ha andado esta mano desde el cuadro de antes, por donde mas
        const y = l.yemas[i], k = i*2; l_gira(a3, 0, Wq, l.mano*4, y[0], y[1], y[2]);
        const x = Wp[o] + a3[0], alto = Wp[o + 1] + a3[1];
        anda = Math.max(anda, Math.abs(x - l.iban[k]) + Math.abs(alto - l.iban[k + 1])); l.iban[k] = x; l.iban[k + 1] = alto;
      }
      if(ancho_ && levantada > .01){
        for(const y of l.yemas){
          l_gira(a3, 0, Wq, l.mano*4, y[0], y[1], y[2]);
          const px = (Wp[o] + a3[0] - centro_x)*l.s + margen, py = Wp[o + 1] + a3[1] + margen*.6, pz = Wp[o + 2] + a3[2];
          let hay = ancho_(py, pz), baja = 0;
          if(px > hay && py > alto_hombro){
            const pasa = Math.min(px, ancho_(alto_hombro, pz)*.8);          // bajando mas no se ganaria sitio
            if(pasa > hay){
              let a = 0, b = py - alto_hombro;
              for(let i = 0; i < 9; i++){ const k = (a + b)/2; if(ancho_(py - k, pz) < pasa) a = k; else b = k; }
              baja = b; hay = ancho_(py - baja, pz);
            }
          }
          sx = Math.max(sx, px - hay); sy = Math.max(sy, baja);
        }
        // Si es la mano la que se sale, tan deprisa como vaya ella.
        const deja = anda*1.5 + (.5 + 4*estrecha)*talla*dt;
        sx = Math.min(sx*levantada, .24*talla, Math.max(l.pide_x, 0) + deja); sy = Math.min(sy*levantada, .36*talla, Math.max(l.pide_y, 0) + deja);
      }
      l.pide_x = sx; l.pide_y = sy;
      // Hacia dentro, ya; a la vuelta, con calma. Y si es lo que se ve lo que se ha estrechado (la ventana cambia de forma, o la camara se acerca), a paso de mano.
      const ya = 85*Math.pow(.13, estrecha), vuelta = 28*Math.pow(.35, estrecha);
      persigue(l.dentro_x, sx, sx > l.dentro_x.x ? ya : vuelta, dt); persigue(l.dentro_y, sy, sy > l.dentro_y.x ? ya : vuelta, dt);
      if(l.dentro_x.x > 1e-4 || l.dentro_y.x > 1e-4) lleva_a(l.brazo, l.codo, l.mano, Wp[o] - l.s*l.dentro_x.x, Wp[o + 1] - l.dentro_y.x, Wp[o + 2]);
    }

    /* La mano que se mete en el cuerpo, hacia fuera. En cada clip van por donde fue la persona, pero de uno a otro, y con los gestos
       calculados, el camino corto pasa por dentro de la cadera. El tronco, vestido, es a cada altura un ovalo algo cuadrado. */
    const BULTO = [['Hand', .013], ['HandMiddle1', .017], ['HandIndex1', .015], ['HandPinky1', .014]], PUNTAS = ['Index', 'Middle', 'Ring', 'Pinky'];
    for(const l of LADOS){
      const m = H[l.L + 'Hand'], desde_la_mano = v => q_gira(q_inv(m.mundo), resta(v, m.sitio));
      l.bulto = BULTO.filter(([n]) => H[l.L + n]).map(([n, r]) => [...desde_la_mano(H[l.L + n].sitio), r*talla]);
      // las puntas van aparte: los dedos doblan, y hay que seguirlos hueso a hueso
      l.puntas = PUNTAS.map(d => [1, 2, 3].map(j => l.L + 'Hand' + d + j)).filter(f => f.every(n => H[n] && J[n] !== undefined)).map(f => ({
        k: f.map(n => J[n]), va: f.map((n, j) => q_gira(q_inv(H[j ? f[j - 1] : l.L + 'Hand'].mundo), resta(H[n].sitio, H[j ? f[j - 1] : l.L + 'Hand'].sitio))),
        yema: por(q_gira(q_inv(H[f[2]].mundo), resta(H[f[2]].sitio, H[f[1]].sitio)), .9)}));
    }
    const BULTOS = 8, ANTES = .009*talla, bx_ = new Float64Array(BULTOS*4);
    function donde_la_mano(l){                         // los puntos de la mano que cuentan, desde la muneca: [x, y, z, lo que abulta]
      let n = 0;
      for(const b of l.bulto){ l_gira(a3, 0, Wq, l.mano*4, b[0], b[1], b[2]); bx_[n++] = a3[0]; bx_[n++] = a3[1]; bx_[n++] = a3[2]; bx_[n++] = b[3]; }
      for(const f of l.puntas){
        let x = 0, y = 0, z = 0;
        for(let q = 0; q < 4; q++) a4[q] = Wq[l.mano*4 + q];
        for(let j = 0; j < 3; j++){ l_gira(a3, 0, a4, 0, f.va[j][0], f.va[j][1], f.va[j][2]); x += a3[0]; y += a3[1]; z += a3[2]; l_por(a4, 0, a4, 0, S, f.k[j]*4); }
        l_gira(a3, 0, a4, 0, f.yema[0], f.yema[1], f.yema[2]);
        bx_[n++] = x + a3[0]; bx_[n++] = y + a3[1]; bx_[n++] = z + a3[2]; bx_[n++] = .011*talla;
      }
      return n;
    }
    const corta = [0, 0, 0];                           // el tronco a la altura y: medio ancho, medio fondo y cuanto se adelanta su centro
    function corta_tronco(y){
      let i = 1; while(i < TRONCO.length - 1 && y > TRONCO[i][0]) i++;
      const a = TRONCO[i - 1], b = TRONCO[i], k = tope((y - a[0])/(b[0] - a[0]), 0, 1);
      for(let q = 0; q < 3; q++) corta[q] = mezcla(a[q + 1], b[q + 1], k)*talla;
    }
    function saca_del_cuerpo(l, dt){
      const o = l.mano*3, bajo = Wp[1] + TRONCO[0][0]*talla, alto = Wp[1] + TRONCO[TRONCO.length - 1][0]*talla;
      if(Wp[o + 1] < bajo - .1*talla || Wp[o + 1] > alto) return;
      // en los ejes de la cadera; mas arriba, el tronco se va hacia donde se vaya el pecho
      l_gira(a3, 0, Wq, 0, 0, 0, 1); const g = Math.atan2(a3[0], a3[2]) - giro_cadera, co = Math.cos(g), se = Math.sin(g), alto_pecho = Wp[SPINE2*3 + 1] - Wp[1];
      let mas = 0, nx = 0, nz = 0;
      const n = donde_la_mano(l);
      for(let vuelta = 0; vuelta < 2; vuelta++) for(let p = 0; p < n; p += 4){
        const r = bx_[p + 3], y = Wp[o + 1] + bx_[p + 1]; if(y < bajo || y > alto) continue;
        corta_tronco((y - Wp[1])/talla);
        const k = tope((y - Wp[1])/alto_pecho, 0, 1); let cx = Wp[0] + (Wp[SPINE2*3] - Wp[0] - PECHO_EN[0])*k, cz = Wp[2] + (Wp[SPINE2*3 + 2] - Wp[2] - PECHO_EN[1])*k;
        if(y < Wp[1]){                                 // y por debajo de la cadera, el muslo de ese lado, que al dar un paso se va hacia fuera y hacia delante
          const A = l.ingle*3, R = l.rodilla*3, m = l.muslo0, u = tope((Wp[A + 1] - y)/(Wp[A + 1] - Wp[R + 1] || 1), 0, 1), w = tope((Wp[1] - y)/(.12*talla), 0, 1);
          cx += w*tope(Wp[A] + (Wp[R] - Wp[A])*u - Wp[0] - m[0] - (m[2] - m[0])*u, -.04*talla, .04*talla); cz += w*tope(Wp[A + 2] + (Wp[R + 2] - Wp[A + 2])*u - Wp[2] - m[1] - (m[3] - m[1])*u, -.05*talla, .05*talla);
        }
        const dx = Wp[o] + bx_[p] - cx, dz = Wp[o + 2] + bx_[p + 2] - cz, a = corta[0] + r + ANTES, b = corta[1] + r + ANTES;
        if(!vuelta){                                   // hacia donde sale: recto hacia fuera desde donde esta la muneca, la misma para toda la mano
          if(nx || nz) continue;
          const mx = Wp[o] - cx, mz = Wp[o + 2] - cz, lx = mx*co - mz*se, lz = mx*se + mz*co - corta[2], ux = lx/(a*a), uz = lz/(b*b), u = Math.sqrt(ux*ux + uz*uz) || 1;
          nx = ux/u; nz = uz/u; continue;
        }
        let lx = dx*co - dz*se, lz = dx*se + dz*co - corta[2], sale = 0;
        for(let i = 0; i < 3; i++){
          const X_ = Math.abs(lx + nx*sale)/a, Z_ = Math.abs(lz + nz*sale)/b, e = Math.pow(Math.pow(X_, 2.4) + Math.pow(Z_, 2.4), 1/2.4);
          if(e >= 1) break;
          sale += (1 - e)*(Math.abs(nx)*a + Math.abs(nz)*b);
        }
        mas = Math.max(mas, sale);
      }
      mas = Math.min(mas < 2*ANTES ? mas*mas/(4*ANTES) : mas - ANTES, .1*talla);      // empieza a apartarse un poco antes de tocar, y de a poco
      const sx = (nx*co + nz*se)*mas, sz = (nz*co - nx*se)*mas;
      const y = mas*mas > l.fuera_x.x*l.fuera_x.x + l.fuera_z.x*l.fuera_z.x ? 85 : 26;      // al entrar, a tiempo; al soltarla, con calma
      persigue(l.fuera_x, sx, y, dt); persigue(l.fuera_z, sz, y, dt);
      if(Math.abs(l.fuera_x.x) + Math.abs(l.fuera_z.x) > 1e-4*talla) aparta_brazo(l, Wp[o] + l.fuera_x.x, Wp[o + 1], Wp[o + 2] + l.fuera_z.x);
    }

    // Un gesto calculado, sobre el brazo vivo: sale de donde este y vuelve a donde vaya a estar.
    const local = (n, L) => Array.from(L.subarray(J[n]*4, J[n]*4 + 4));
    function gesto_del_brazo(l, e, k){
      const B = l.B, b = {dedos: REPOSO.dedos, indice: null, pulgar: null};
      for(const n of ['Shoulder', 'Arm', 'ForeArm', 'Hand']) b[n] = local(B.L + n, S);
      const r = lleva_brazo(B, b, e, k);
      for(const n of ['Shoulder', 'Arm', 'ForeArm', 'Hand']) S.set(r[n], J[B.L + n]*4);
      const dedos = e.dedos === undefined ? REPOSO.dedos : e.dedos, indice = e.indice === undefined ? dedos : e.indice, pulgar = e.pulgar === undefined ? dedos*.5 : e.pulgar, abanico = 1 - entre(.45, .75, dedos);
      for(const d of B.dedos) if(J[d.n] !== undefined) S.set(q_entre(local(d.n, S), sobre(d.n, falange(d, d.dedo === 'Thumb' ? pulgar : d.dedo === 'Index' ? indice : dedos + d.mas*abanico)), k), J[d.n]*4);
    }

    /* Un cuadro entero. `suman_t` y `suman_c`, lo que los gestos calculados le suman al torso y a la cabeza; `cu`, lo que hacen con la cadera y los pies. */
    function paso_vivo(dt, e){
      const {g, ido, queda, suman_t, suman_c, pendiente, mira, aire} = e, cu = e.cu;
      cabe_ = e.cabe; cabran_ = e.cabran; ancho_ = e.ancho; centro_x = e.centro; g_mueve = !!cu;
      const ve_ = ancho_ ? ancho_(alto_hombro, 0) : veia;                  // lo que se ve a la altura del hombro: si cambia, cambia la ventana
      estrecha = Math.abs(ve_ - veia) > .004*talla && veia ? 1 : estrecha*Math.exp(-dt*2.5); veia = ve_;
      if(animo === 'habla') fase_antes_habla = true; else if(animo !== 'oye') fase_antes_habla = false;
      if(!base) avanza_base(0);
      elige_clip(dt);
      if(t - ajustado > .25 || ajustado_a !== base){   // lo que se ve puede cambiar a media frase
        ajustado = t; ajustado_a = base;
        if(papel !== 'lazo') cuanto_recoge(base.clip.nombre, base.en, papel === 'frase' ? undefined : base.en + 1.2); else RECOGE[0] = RECOGE[1] = 1;
        LADOS[0].cuanto = RECOGE[0]; LADOS[1].cuanto = RECOGE[1];
      }
      avanza_base(dt);
      if(calma){                                       // con menos movimiento, la postura de una persona de pie, y apenas nada mas
        toma(M.de.reposo[0], 0, Q2, C2);
        for(let i = 0; i < N; i++) l_entre(S, i*4, Q2, i*4, S, i*4, .22);
        for(let q = 0; q < 3; q++) CS[q] = C2[q] + (CS[q] - C2[q])*.22;
      }
      const guarda = (ido && ido.peso*queda > .001 && (ido.D || ido.I)) || (g && g.peso > .001 && (g.D || g.I));
      if(guarda){                                      // lo que se pone encima no cuenta para el paso siguiente: se guarda lo de debajo
        Q2.set(S);
        for(const l of LADOS){
          if(ido && ido[l.clave] && ido.peso*queda > .001) gesto_del_brazo(l, ido[l.clave], ido.peso*queda);
          if(g && g[l.clave] && g.peso > .001) gesto_del_brazo(l, g[l.clave], g.peso);
        }
      }
      /* el tronco: la cadera, con lo que le mande el gesto; y la espalda, que respira */
      arma(S, CS, 0, 1);
      const manda = cu ? cu.manda : 0, cad = cu && cu.cadera, inc = cu && cu.inclina, giro_c = cu && cu.giro || 0;
      if(inc) suma_giro(HIPS, inc[0]*manda, inc[1]*manda, inc[2]*manda);
      if(cad) for(let q = 0; q < 3; q++) Wp[q] += cad[q]*talla*manda;
      /* y si con los pies en su sitio una pierna no llegara, la cadera baja lo que falte: si no, el pie se despegaria del suelo */
      if(clavados === 1 && manda < 1){
        let falta = 0;
        for(let i = 0; i < 2; i++){
          const l = LADOS[i], P = PISA[i].pie; l_gira(a3, 0, Wq, 0, cuelga[l.ingle*3], cuelga[l.ingle*3 + 1], cuelga[l.ingle*3 + 2]);
          const lado = Math.hypot(Wp[0] + a3[0] - P[0], Wp[2] + a3[2] - P[2]);
          falta = Math.max(falta, Wp[1] + a3[1] - P[1] - Math.sqrt(Math.max(0, l.pierna_mide*l.pierna_mide - lado*lado)));
        }
        Wp[1] -= falta*(1 - manda);
      }
      for(let k = SPINE; k <= SPINE2; k++){
        arma(S, CS, k, k + 1);
        const r = k === SPINE ? .3 : .35;
        suma_giro(k, suman_t[0]*r - (k === SPINE ? 0 : aire*.010), suman_t[1]*r, suman_t[2]*r);
      }
      arma(S, CS, NECK, HEAD + 1);
      /* la cabeza: de la captura se queda lo que va y viene (los cabeceos, el acento), y se le quita lo que la aparta de quien la mira */
      l_quita(a4, 0, Wq, HEAD*4, M0, HEAD*4);
      l_gira(a3, 0, a4, 0, 0, 0, 1); const cg = Math.atan2(a3[0], a3[2]), cc = -Math.asin(tope(a3[1], -1, 1));
      l_gesto(b4, 0, cc, cg, 0); l_desde(c4, 0, b4, 0, a4, 0); const cl = 2*Math.atan2(c4[2], c4[3]);
      const lento = 1 - Math.exp(-dt/1.1), fiel = papel === 'gesto' && actual && actual.capta ? actual.capta.mira : 0;
      lento_g += (cg - lento_g)*lento; lento_c += (cc - lento_c)*lento; lento_l += (cl - lento_l)*lento;
      fiel_ += (fiel - fiel_)*(1 - Math.exp(-dt*5));
      const suyo = clavada ? 0 : 1, doma = x => .30*Math.tanh(x/.30);      // nunca se vuelve mas de unos 17 grados por su cuenta
      const deja_g = mezcla(doma((cg - lento_g)*.9 + lento_g*.22), cg, fiel_), deja_c = mezcla((cc - lento_c)*.9 + lento_c*.35, cc, fiel_*.7), deja_l = mezcla((cl - lento_l)*.95 + lento_l*.6, cl, fiel_);
      const fg = deja_g*suyo + cabeza.giro*GIRO*pendiente + suman_c[1], fc = deja_c*suyo + cabeza.cabeceo*CABECEO*pendiente + suman_c[0] + aire*.005, fl = deja_l*suyo + cabeza.ladeo*LADEO*pendiente + suman_c[2];
      l_gesto(b4, 0, fc, fg, fl);
      l_quita(c4, 0, b4, 0, a4, 0);                    // lo que hay que corregir: el cuello pone algo menos de la mitad
      a4[0] = a4[1] = a4[2] = 0; a4[3] = 1; l_entre(a4, 0, a4, 0, c4, 0, .45);
      l_por(Wq, NECK*4, a4, 0, Wq, NECK*4); arma(S, CS, HEAD, HEAD + 1);
      l_por(Wq, HEAD*4, b4, 0, M0, HEAD*4);
      /* las piernas: los pies, donde estan (o donde diga el gesto), y las rodillas, lo que haga falta */
      const libres = papel === 'gesto' && actual && actual.capta && actual.capta.pies ? 0 : 1;
      if(clavados !== libres) clavados = Math.abs(libres - clavados) < .002 ? libres : clavados + (libres - clavados)*(1 - Math.exp(-dt*6));
      for(let i = 0; i < 2; i++){
        const l = LADOS[i], P = PISA[i];
        arma(S, CS, l.ingle, l.punta + 1);
        const pie = cu && cu.pies ? cu.pies[l.clave] : QUIETO, gp = (pie.giro - giro_c);
        l_gesto(c4, 0, pie.talon*manda, 0, 0); l_gesto(a4, 0, 0, gp*manda, 0); l_por(c4, 0, a4, 0, c4, 0);        // como gira el pie: sobre su punta, y con el cuerpo
        const sep = (P.pie[0] - centro[0])*(pie.abre - 1)*manda;
        l_gira(a3, 0, a4, 0, P.punta[0] - centro[0] + sep, 0, P.punta[2] - centro[2]);
        l_gira(b3, 0, c4, 0, P.pie[0] - P.punta[0], P.pie[1] - P.punta[1], P.pie[2] - P.punta[2]);
        const x = centro[0] + a3[0] + b3[0], y = P.punta[1] + pie.alza*talla*manda + b3[1], z = centro[2] + a3[2] + b3[2], o = l.pie*3, w = Math.max(clavados, manda); let hacia = 0;
        const gx = c4[0], gy = c4[1], gz = c4[2], gw = c4[3], tx = a4[0], ty = a4[1], tz = a4[2], tw = a4[3];
        if(manda > 0){                                 // la rodilla, entre donde mira la cadera y donde mira el pie: la pierna se vuelve a medias con el
          const giro = gp*manda*.5; l_gesto(a4, 0, 0, giro, 0); l_por(Wq, l.ingle*4, a4, 0, Wq, l.ingle*4); l_por(Wq, l.rodilla*4, a4, 0, Wq, l.rodilla*4);
          for(const [de, h] of l.pierna){ l_gira(a3, 0, Wq, de*4, cuelga[h*3], cuelga[h*3 + 1], cuelga[h*3 + 2]); for(let q = 0; q < 3; q++) Wp[h*3 + q] = Wp[de*3 + q] + a3[q]; }
          l_gira(a3, 0, Wq, 0, 0, 0, 1); hacia = Math.atan2(a3[0], a3[2]) - giro_cadera + giro + l.s*.10;
        }
        let ax = x, ay = y, az = z;
        if(w >= 1) l.suelto.va = false; else {                                     // sueltos, donde los tenga la captura
          pies_de(Q, C, i); Pp[10] += alza_del_paso(base.clip.nombre, base.en, i);
          sigue_el_pie(l, dt);
          ax = mezcla(Pp[9], x, w); ay = mezcla(Pp[10], y, w); az = mezcla(Pp[11], z, w);
        }
        lleva_a(l.ingle, l.rodilla, l.pie, ax, ay, az, Math.sin(hacia), Math.cos(hacia), manda);
        c4[0] = gx; c4[1] = gy; c4[2] = gz; c4[3] = gw; l_por(b4, 0, c4, 0, P.giro, 0); l_entre(Wq, l.pie*4, w < 1 ? Pq : Wq, w < 1 ? 12 : l.pie*4, b4, 0, w);
        if(pie.talon < 0){ l_por(b4, 0, c4, 0, P.giro_punta, 0); } else { c4[0] = tx; c4[1] = ty; c4[2] = tz; c4[3] = tw; l_por(b4, 0, c4, 0, P.giro_punta, 0); }
        l_entre(Wq, l.punta*4, w < 1 ? Pq : Wq, w < 1 ? 16 : l.punta*4, b4, 0, w);
      }
      /* los brazos */
      manos_arriba = 0;
      for(let i = 0; i < 2; i++){
        const l = LADOS[i];
        arma(S, CS, l.hombro, l.hombro + 1); suma_giro(l.hombro, 0, 0, l.s*(aire*.010 + .004)); arma(S, CS, l.brazo, l.mano + 1);
        l.alza = alzada(i); manos_arriba = Math.max(manos_arriba, l.alza);
        if(!i){                                        // al aplaudir, la de abajo un poco mas baja: el puno de la otra manga es mas ancho que la muneca de la captura
          const q = papel === 'gesto' && actual && actual.capta ? actual.capta.baja_i : 0; baja_i += (q - baja_i)*(1 - Math.exp(-dt*7));
          const baja = baja_i*entre(.12, .30, l.alza)*talla;                // (solo en alto: a un brazo que ya cuelga, bajarle la mano le estiraria el codo de golpe)
          if(baja > 1e-4*talla) lleva_a(l.brazo, l.codo, l.mano, Wp[l.mano*3] + baja*.3, Wp[l.mano*3 + 1] - baja, Wp[l.mano*3 + 2]);
        }
        recoge_el_gesto(l, dt); saca_del_cuerpo(l, dt); mete_en_cuadro(l, dt);
      }
      /* y de vuelta: el giro de cada hueso respecto de su padre. La vuelta entera se la lleva la cadera, con todo lo de encima. */
      for(let k = 1; k < K; k++){ l_desde(a4, 0, Wq, padre[k]*4, Wq, k*4); const s = giros_[k]; s[0] = a4[0]; s[1] = a4[1]; s[2] = a4[2]; s[3] = a4[3]; }
      for(let i = K; i < N; i++){ const s = giros_[i], o = i*4; s[0] = S[o]; s[1] = S[o + 1]; s[2] = S[o + 2]; s[3] = S[o + 3]; }
      let px = Wp[0], py = Wp[1], pz = Wp[2];
      if(giro_c){
        l_gesto(c4, 0, 0, giro_c, 0); l_gira(a3, 0, c4, 0, px - centro[0], 0, pz - centro[2]); px = centro[0] + a3[0]; pz = centro[2] + a3[2];
        l_por(b4, 0, c4, 0, Wq, 0); l_desde(a4, 0, raiz, 0, b4, 0);
      } else l_desde(a4, 0, raiz, 0, Wq, 0);
      for(let q = 0; q < 4; q++) giros_[0][q] = a4[q];
      px -= H.Hips.sitio[0]; py -= H.Hips.sitio[1]; pz -= H.Hips.sitio[2];
      c4[0] = -raiz[0]; c4[1] = -raiz[1]; c4[2] = -raiz[2]; c4[3] = raiz[3];
      l_gira(cadera, 0, c4, 0, px*suyas, py*suyas, pz*suyas);
      for(let q = 0; q < 3; q++) cara_en[q] = Wp[HEAD*3 + q] - H.Head.sitio[q];
      if(guarda) S.set(Q2);
      /* los ojos: miran a un sitio del mundo, gire como gire la cabeza. Lo que no alcanzan se lo pide la cabeza. */
      vista_en.giro = fg; vista_en.cabeceo = fc; vista_en.ladeo = fl;
      const salta = 1 - Math.pow(.5, ritmo), bx = mirar.giro*GIRO + mira.x*.10 + fiel_*(e.presenta ? cg*1.1 : 0), by = mirar.cabeceo*CABECEO*1.3 + mira.y*.06;
      ojo.x += (bx + tic.x*.07 - ojo.x)*salta; ojo.y += (by + tic.y*.06 - ojo.y)*salta;
      ojos_en.x = tope(ojo.x*pendiente - fg, -.44, .44)/.515; ojos_en.y = tope(ojo.y*pendiente - fc, -.20, .30); ojos_en.y /= ojos_en.y > 0 ? .37 : .246;
      return cara_en;
    }
    let fiel_ = 0, baja_i = 0;
    const vista_en = {giro: 0, cabeceo: 0, ladeo: 0}, ojos_en = {x: 0, y: 0};

    /* A donde atiende. Casi siempre, a quien tiene delante. Al hablar aparta un momento los ojos, como quien busca la palabra; al
       pensar los lleva a un sitio y a otro, y de vez en cuando te mira. Los ojos saltan; la cabeza los sigue, y no del todo. */
    function mueve_mirada(dt, mira){
      let ladeo = 0, brio = 4.6, empuje = 0;
      if(animo !== mirar.animo){ mirar.animo = animo; mirar.hasta = animo === 'piensa' ? t : t + 1.6 + azar()*2; mirar.giro = mirar.cabeceo = 0; mirar.sigue = 1; }
      if(t > mirar.hasta){
        const de_lado = () => azar() < .5 ? -1 : 1, estaba = mirar.giro || mirar.cabeceo;
        if(calma){ mirar.giro = animo === 'piensa' ? -.3 : 0; mirar.cabeceo = animo === 'piensa' ? -.2 : 0; mirar.sigue = .8; mirar.hasta = t + 4; }
        else if(animo === 'piensa'){
          const r = azar();
          if(r < .2 && estaba){ mirar.giro = mirar.cabeceo = 0; mirar.sigue = .5; mirar.hasta = t + .7 + azar()*.8; }
          else { const s = estaba && azar() < .35 ? -Math.sign(mirar.giro) || 1 : mirar.giro ? Math.sign(mirar.giro) : -1, sube = azar() < .72; mirar.giro = s*(.38 + azar()*.26); mirar.cabeceo = sube ? -.45 - azar()*.3 : .3 + azar()*.35; mirar.sigue = .75; mirar.hasta = t + 1.3 + azar()*2.4; }
        }
        else if(animo === 'habla'){
          if(!estaba && azar() < .55){ mirar.giro = de_lado()*(.2 + azar()*.32); mirar.cabeceo = azar() < .5 ? -.2 - azar()*.3 : .15 + azar()*.35; mirar.sigue = .3; mirar.hasta = t + .35 + azar()*.6; }
          else { mirar.giro = mirar.cabeceo = 0; mirar.sigue = 1; mirar.hasta = t + 2.2 + azar()*4.2; }
        }
        else if(animo === 'espera'){
          if(!estaba && azar() < .42 && !(actual && actual.pedido)){ mirar.giro = de_lado()*(.35 + azar()*.5); mirar.cabeceo = (azar() - .4)*.6; mirar.sigue = .45 + azar()*.35; mirar.hasta = t + .9 + azar()*1.7; }
          else { mirar.giro = (azar() - .5)*.08; mirar.cabeceo = 0; mirar.sigue = 1; mirar.hasta = t + 2.6 + azar()*4.6; }
        }
        else { mirar.giro = mirar.cabeceo = 0; mirar.sigue = 1; mirar.hasta = t + 1; }
      }
      if(actual && actual.pedido && animo !== 'piensa'){ mirar.giro = mirar.cabeceo = 0; mirar.sigue = 1; mirar.hasta = Math.max(mirar.hasta, t + .5); }     // lo que se le pide lo hace mirando a quien lo pide
      let giro = mirar.giro*mirar.sigue, cabeceo = mirar.cabeceo*mirar.sigue;
      if(animo === 'oye' && !calma){
        cabeceo += .10; ladeo = .30 + Math.sin(t*.31)*.22; giro += Math.sin(t*.23 + 1)*.05;
        if(cabezada < 0 && t > cabezada_prox){ cabezada = 0; cabezada_prox = t + 2.4 + azar()*3.4; fuerte_cab = .55 + azar()*.6; }
      } else if(animo === 'habla' && !calma) cabeceo -= acento*.16 - .04;
      giro += mira.x*.4; cabeceo += mira.y*.25;
      if(Math.abs(mirar.giro - mira_antes) > .3 && cierre < 0 && azar() < .7) cierre = t;         // al llevar los ojos a otro sitio, parpadea
      mira_antes = mirar.giro;
      if(cabezada >= 0){ cabezada += dt; const k = cabezada/.72; if(k >= 1) cabezada = -1; else empuje = Math.sin(k*Math.PI)*Math.sin(k*Math.PI)*.34*fuerte_cab - .05*Math.sin(tope(k*4, 0, 1)*Math.PI); }
      if(clavada){ Object.assign(cabeza, clavada, {vg: 0, vc: 0, vl: 0}); return; }
      cabeza.vg += ((tope(giro, -1.15, 1.15) - cabeza.giro)*brio*brio - cabeza.vg*2*brio)*dt; cabeza.giro += cabeza.vg*dt;
      cabeza.vc += ((tope(cabeceo, -1.1, 1.1) + empuje - cabeza.cabeceo)*brio*brio*(empuje ? 5 : 1) - cabeza.vc*2*brio*(empuje ? 2.2 : 1))*dt; cabeza.cabeceo += cabeza.vc*dt;
      cabeza.vl += ((ladeo - cabeza.giro*.2 - cabeza.ladeo)*10 - cabeza.vl*6.3)*dt; cabeza.ladeo += cabeza.vl*dt;
      // los saltitos de los ojos por la cara de quien tienen delante
      if(t > tic.hasta) tic = calma || azar() < .4 ? {x: 0, y: 0, hasta: t + .5 + azar()*1.4} : {x: (azar() - .5)*.8, y: (azar() - .5)*.7, hasta: t + .22 + azar()*.7};
    }
    let fuerte_cab = 1;

    return {
      atiende(giro, cabeceo, segundos){ mirar.animo = animo; mirar.giro = giro; mirar.cabeceo = cabeceo; mirar.sigue = .85; mirar.hasta = t + segundos; },
      paso: paso_vivo, mirada: mueve_mirada, ojos: ojos_en, vista: vista_en,
      lee(texto){ lee = {largo: texto.length, fuerte: tope((/[!\u00a1]/.test(texto) ? .6 : 0) + (/[?\u00bf]/.test(texto) ? .25 : 0) + (/(?:muy|much[oa]s?|nunca|siempre|important|cuidado|perfect|genial|urgente)/i.test(texto) ? .3 : 0), 0, 1), desde: lee.desde !== undefined && texto.length > lee.largo && lee.largo ? lee.desde : t}; },
      // Si un gesto se puede hacer como lo hizo la persona a la que se capturo: por donde entra, por donde sale y lo que dura.
      capta(nombre, pedido){
        const c = CAPTURAS[nombre], clip = c && M.clips[c.clip];
        if(!clip || calma || c.solo_pedido && !pedido) return null;
        const m = marcas[c.clip], a = c.a === undefined ? m.fin : c.a, ya = papel === 'gesto' && base.clip === clip && base.t > m.arriba;
        if(m.techo > .08 && cabran_ < .5) return null;                     // las manos no caben en lo que se ve; los de la cabeza se ven siempre
        const de = ya && !c.pies ? Math.max(0, m.arriba - .15) : c.de === undefined ? m.sale : c.de;
        return {clip: c.clip, de, compas: c.compas || 1, dura: (a - de)/(c.compas || 1), mira: c.mira || 0, baja_i: c.baja_i || 0, pies: !!c.pies, presenta: !!c.presenta};
      },
      /* Cuanto tiene cada mano delante, como lo cuentan las posturas calculadas: a la cintura, o mas arriba. */
      cuenta(p){
        for(const l of LADOS){ const alto = entre(.26, .40, l.alza); p['alto' + l.clave] = papel === 'pensar' ? 0 : alto; p['bajo' + l.clave] = papel === 'pensar' ? 0 : entre(.05, .2, l.alza)*(1 - alto); }
        p.piensa = papel === 'pensar' ? entre(.1, .35, manos_arriba) : 0;
      },
      suena: () => ({nombre: base ? base.clip.nombre : '', t: base ? base.en : 0, papel}),
      marcas, medidas: {PISA, centro},
    };
  }
  const vida = opciones.movimientos ? da_vida(opciones.movimientos) : null;

  const haciendo_que_si = () => t - entiende < GESTOS.asiente.dura;     // el asentir de cuando acaba de oirte
  function empieza(nombre, pedido){
    const G = GESTOS[nombre];
    const capta = vida && vida.capta(nombre, pedido);                    // si hay captura de una persona haciendolo, lo hace como ella
    actual = {nombre, t0: t, dura: capta ? capta.dura : calma && G.calma || pedido && G.dura_pedida || G.dura, pedido: pedido ? 1 : 0, capta};
    return true;
  }
  const sabe = nombre => typeof nombre === 'string' && Object.prototype.hasOwnProperty.call(GESTOS, nombre);
  const gesto = nombre => sabe(nombre) && !actual && empieza(nombre, false);
  /* Lo que pide la persona manda sobre lo que hubiera por lo que va diciendo: aquello se apaga mientras esto empieza. Si ya
     estaba empezando a hacer ese mismo, sigue con el. A otro que tambien se le haya pedido no le quita el sitio: es false, y
     se le vuelve a pedir cuando acabe (la cola la lleva ui/cuerpo.js). */
  const puede = nombre => sabe(nombre) && !(calma && !GESTOS[nombre].calma);
  function pide(nombre){
    if(!puede(nombre) || actual && actual.pedido) return false;
    if(actual && actual.nombre === nombre && !GESTOS[nombre].dura_pedida && t - actual.t0 < actual.dura*.3){ actual.pedido = 1; return true; }
    if(actual) saliente = Object.assign({}, actual, {desde: t, lleva: t - actual.t0});       // `lleva`: por donde iba
    return empieza(nombre, true);
  }
  // Lo que pide en este momento un gesto que esta en marcha. `cabe`, cuanto caben en lo que se ve las manos en alto.
  function momento(que, c){
    const va = (que.lleva === undefined ? t - que.t0 : que.lleva)*(que.capta ? GESTOS[que.nombre].dura/que.dura : 1);
    if(que.capta){                                     // el cuerpo ya lo mueve la captura: de aqui, la cara
      const d = GESTOS[que.nombre].dura; que.cara = GESTOS[que.nombre].hace(tope(va/d, 0, 1), va, Object.assign({}, c, {pedido: que.pedido})).formas;
      return {formas: que.cara};
    }
    const g = GESTOS[que.nombre].hace(tope(va/que.dura, 0, 1), va, Object.assign({}, c, {pedido: que.pedido}));
    // tan de cerca que la mano no cabria en lo que se ve: los brazos no hacen el gesto (asomaria a medias por el borde)
    if(g.peso) g.peso *= que.nombre === 'saluda' ? c.saluda.cabe : que.nombre === 'gira' ? 1 : c.cabe;
    return g;
  }

  function paso(dt, entrada = {}){
    dt = tope(+dt || 0, 0, .1);
    ritmo = dt/.016; t += dt;
    fase = entrada.fase || 'espera';
    fuerza = tope(+entrada.voz || 0, 0, 1);
    const mira = entrada.mira || {x: 0, y: 0}, cerca = 1 - tope(entrada.encuadre === undefined ? 0 : +entrada.encuadre, 0, 1);
    // cuanto puede separarse la muneca del hombro sin que la mano salga de lo que se ve (si no se dice cuanto se ve, de sobra)
    const se_ve = typeof entrada.ancho === 'function' ? entrada.ancho : Number.isFinite(entrada.ancho) ? () => entrada.ancho : null;
    const fuera = se_ve ? se_ve(brazos.D.pA[1], barbilla[2])/talla - hombros - MANO : 1;
    const cabran = entre(0, .05, fuera);                                // de 0 a 1: si las manos en alto caben en lo que se ve
    // y lo que cuentan, poco a poco: la ventana puede cambiar de forma en un cuadro, y un brazo no
    if(nuevo){ nuevo = false; caben.x = cabran; } else persigue(caben, cabran, 7, dt);
    const cabe = tope(caben.x, 0, 1);
    suave += (fuerza - suave)*hacia(.16);
    // El acento de una silaba fuerte: sube en una decima de segundo (un golpe de mano no es un salto) y se va apagando.
    const hace = t - marca.desde;
    acento = hace < SUBE_ACENTO ? marca.base + (1 - marca.base)*blando(hace/SUBE_ACENTO) : Math.exp(-(hace - SUBE_ACENTO)*6);
    if(fase !== fase_antes){
      // Te ha entendido: asiente. Es cosa de la cabeza y va por su lado: no le quita el sitio al gesto que pida lo que conteste.
      if(fase_antes === 'oye' && fase !== 'espera' && !calma && t - desde_fase > TE_OYO) entiende = t;
      desde_fase = t; fase_antes = fase;
    }
    /* A que esta ella. Casi siempre, a lo que la ventana; pero desde que se le pide algo hasta que llega su voz, la ventana sigue
       pensando, y lo que se le pide lo hace para quien se lo ha pedido: deja de pensar, suelta los brazos y le mira. */
    if(entrada.pedido || actual && actual.pedido) contigo_hasta = t + SIGUE_CONTIGO;
    const esta_a = fase === 'piensa' && t < contigo_hasta ? 'atiende' : fase;
    if(esta_a !== animo){ animo = esta_a; desde_animo = t; }
    if(fase === 'habla' && suave >= SE_OYE) sono = t;                   // (oyendo, lo que suena es la voz de quien le habla)
    if(vida) vida.mirada(dt, mira); else mueve_cabeza(dt, mira);

    /* --- el gesto suelto --- */
    if(actual && t - actual.t0 >= actual.dura){ descansa_hasta = t + (actual.pedido ? DESCANSA_PEDIDO : DESCANSA); actual = null; }
    if(saliente && t - saliente.desde >= APAGA) saliente = null;
    if((actual && actual.nombre) === 'saluda' || (saliente && saliente.nombre) === 'saluda'){
      // hacia fuera desde el hombro, lo que se ve a esa altura y a esa distancia, en las medidas de las posturas (con un numero, a ojo: lo adelantado se ve mas grande)
      const hombro = brazos.D.pA, desde_el_hombro = !se_ve ? () => 1 : typeof entrada.ancho === 'function'
        ? (y, z) => se_ve(hombro[1] + y*talla, hombro[2] + z*talla)/talla - hombros : (y, z) => entrada.ancho/talla - hombros - .16*z;
      const quiere = donde_saluda(desde_el_hombro, brazos.D.puntas.map(p => [p[0]/talla, p[1]/talla]), .17 + .03*cerca);
      // si la ventana cambia de forma o la camara viaja mientras saluda, la mano va hacia su nuevo sitio: no salta
      if(!saludo) saludo = quiere; else for(const n in quiere) saludo[n] += (quiere[n] - saludo[n])*hacia(.08);
    } else saludo = null;
    const c_gesto = {cerca, fuera, cabe, saluda: saludo, hombros, calma: calma ? 1 : 0};
    const queda = saliente ? 1 - blando((t - saliente.desde)/APAGA) : 0;     // lo que queda del gesto al que otro le ha quitado el sitio
    if(saliente) saliente.lleva += dt*queda;                            // se va parando donde estaba: si siguiera, se iria por dos lados a la vez
    const g = actual ? momento(actual, c_gesto) : null, ido = saliente ? momento(saliente, c_gesto) : null;
    // lo que suman a la cabeza y al torso: lo del uno y lo que quede del otro
    const suman = que => [0, 1, 2].map(i => (g && g[que] ? g[que][i] : 0) + (ido && ido[que] ? ido[que][i]*queda : 0));

    const asiente = haciendo_que_si() ? GESTOS.asiente.hace((t - entiende)/GESTOS.asiente.dura, 0, {}).cabeza : null;

    respira += ((fase === 'habla' ? 1.5 : 1) - respira)*hacia(.02);
    const aire = Math.sin(t*1.55)*respira;                              // de -1 (sin aire) a 1 (lleno)
    const pendiente = g && g.frente !== undefined ? g.frente : 1;       // de espaldas no se tuerce hacia quien la mira
    if(vida) postura_viva(dt, entrada, se_ve, cabe, cabran, mira, aire, pendiente, g, ido, queda, suman, asiente);
    else postura_calculada(dt, cabe, aire, pendiente, g, ido, queda, suman, asiente);
    cara_(dt, pendiente, g, ido, queda);
    return salida;
  }

  /* La postura, si hay capturas: ellas mueven el cuerpo, y los gestos calculados suman lo suyo. */
  const SUMAN_T = [0, 0, 0], SUMAN_C = [0, 0, 0], ENCARGO = {suman_t: SUMAN_T, suman_c: SUMAN_C};
  function postura_viva(dt, entrada, se_ve, cabe, cabran, mira, aire, pendiente, g, ido, queda, suman, asiente){
    // al oir se echa un poco hacia delante; y cada silaba fuerte la acompana, apenas, el pecho
    const quiere_cab = fase === 'oye' ? .03 : 0;
    porte.vc += ((quiere_cab - porte.cabeceo)*PORTE*PORTE - porte.vc*2*PORTE)*dt; porte.cabeceo += porte.vc*dt;
    for(let i = 0; i < 3; i++){
      SUMAN_T[i] = (g && g.torso ? g.torso[i] : 0) + (ido && ido.torso ? ido.torso[i]*queda : 0);
      SUMAN_C[i] = (g && g.cabeza ? g.cabeza[i] : 0) + (ido && ido.cabeza ? ido.cabeza[i]*queda : 0) + (asiente ? asiente[i] : 0);
    }
    SUMAN_T[0] += porte.cabeceo + (animo === 'habla' && !calma ? acento*.012 : 0);
    ENCARGO.g = g; ENCARGO.ido = ido; ENCARGO.queda = queda; ENCARGO.cabe = cabe; ENCARGO.cabran = cabran; ENCARGO.ancho = se_ve; ENCARGO.centro = +entrada.centro || 0;
    ENCARGO.pendiente = pendiente; ENCARGO.mira = mira; ENCARGO.aire = aire; ENCARGO.cu = g && g.cuerpo && g.cuerpo.manda > 0 ? g.cuerpo : null;
    ENCARGO.presenta = !!(actual && actual.capta && actual.capta.presenta);
    const en = vida.paso(dt, ENCARGO);
    salida.cara[0] = en[0]; salida.cara[1] = en[1]; salida.cara[2] = en[2];
    vida.cuenta(pesos);
  }

  function postura_calculada(dt, cabe, aire, pendiente, g, ido, queda, suman, asiente){
    /* --- la postura: el peso de un pie a otro, y la respiracion --- */
    const vaiven = calma ? 0 : .010*Math.sin(t*.52) + .004*Math.sin(t*1.13 + 1.3), balanceo = calma ? 0 : .005*Math.sin(t*.41 + .7);
    // Al oir se echa un poco hacia delante, al pensar se gira y al hablar el torso acompana a la cabeza: de lo uno a lo otro va, no salta.
    const quiere_cab = fase === 'oye' ? .045 : 0, quiere_giro = fase === 'habla' ? cabeza.giro*GIRO*.18 : animo === 'piensa' ? -.05 : 0;
    porte.vc += ((quiere_cab - porte.cabeceo)*PORTE*PORTE - porte.vc*2*PORTE)*dt; porte.cabeceo += porte.vc*dt;
    porte.vg += ((quiere_giro - porte.giro)*PORTE*PORTE - porte.vg*2*PORTE)*dt; porte.giro += porte.vg*dt;
    const torso = [porte.cabeceo + balanceo*-.8, porte.giro, -vaiven*.8], del_gesto = suman('torso');
    for(let i = 0; i < 3; i++) torso[i] += del_gesto[i];
    // La cadera gira sobre el apoyo y, con ella, todo lo de arriba. Lo que se desplaza va en los ejes y en las unidades de quien la lleva.
    // Con un gesto que mueve el cuerpo entero, el vaiven se para: los pies estan donde diga el.
    const cu = g && g.cuerpo && g.cuerpo.manda > 0 ? g.cuerpo : null, libre = cu ? 1 - cu.manda : 1, ph = H.Hips.sitio;
    const Dv = q_gesto(balanceo*libre, 0, vaiven*libre), giro_c = cu && cu.giro || 0, Dg = q_eje(EJE_Y, giro_c), inclina = cu && cu.inclina || [0, 0, 0];
    const Dr = q_por(Dg, q_por(Dv, q_gesto(...inclina)));
    const esta = suma(apoyo, q_gira(Dg, suma(q_gira(Dv, resta(ph, apoyo)), por(cu && cu.cadera || [0, 0, 0], talla))));
    const va = q_gira(q_inv(lleva_cadera), resta(esta, ph));
    cadera[0] = va[0]*suyas; cadera[1] = va[1]*suyas; cadera[2] = va[2]*suyas;
    giros.Hips = q_por(q_inv(lleva_cadera), q_por(Dr, H.Hips.mundo));
    for(const n of HUESOS_PIERNAS) giros[n] = H[n].local;
    for(const pie of ['LeftFoot', 'RightFoot']) if(H[pie]) giros[pie] = sobre(pie, q_inv(Dv));      // los pies, planos en el suelo
    if(cu) for(const clave in piernas){
      const P = piernas[clave], pisa = planta(P, cu.pies ? cu.pies[clave] : QUIETO, esta, Dr, giro_c);
      for(const n in pisa) giros[P.L + n] = q_entre(giros[P.L + n], pisa[n], cu.manda);
    }
    const reparto = {Spine: .3, Spine1: .35, Spine2: .35};
    for(const n in reparto){
      const k = reparto[n], pecho = n === 'Spine' ? 0 : -aire*.012;
      giros[n] = sobre(n, q_gesto(torso[0]*k + pecho, torso[1]*k, torso[2]*k));
    }

    /* --- la cabeza sobre el cuello --- */
    const gc = suman('cabeza').map((x, i) => x + (asiente ? asiente[i] : 0));
    const cab = [cabeza.cabeceo*CABECEO*pendiente + gc[0] + aire*.006, cabeza.giro*GIRO*pendiente + gc[1], cabeza.ladeo*LADEO*pendiente + gc[2]];
    const Dn = q_gesto(cab[0]*.4, cab[1]*.4, cab[2]*.4), Dh = q_gesto(cab[0]*.6, cab[1]*.6, cab[2]*.6);
    giros.Neck = sobre('Neck', Dn);
    giros.Head = sobre('Head', Dh);
    // la barbilla, alli donde la deja la cabeza: la mano que piensa va con ella
    anclas.barbilla = suma(suma(H.Neck.sitio, q_gira(Dn, resta(H.Head.sitio, H.Neck.sitio))), q_gira(q_por(Dn, Dh), resta(barbilla, H.Head.sitio)));

    /* --- los brazos: el reposo, lo que hace al hablar o al pensar, y encima el gesto --- */
    // En la conversacion fluida una pausa suya algo larga pasa por oir: mientras aguanta, las manos siguen donde estaban.
    const calla = calma || (fase !== 'habla' && fase !== 'oye') || t - sono > AGUANTA;
    if(calla){
      if(charla.modo) charla = {modo: 0, hasta: t + DESCANSAN};          // ya las baja: si la voz vuelve enseguida, acaban de bajar
      else if(fase !== 'habla') charla.hasta = Math.max(charla.hasta, t + .4);
    } else if(fase === 'habla' && t > charla.hasta && suave >= SE_OYE){
      const r = azar(); charla = {modo: r < .34 ? 0 : r < .66 ? 1 : r < .86 ? 2 : 3, hasta: t + 1.6 + azar()*2.6};
    }
    const quiere = {bajoD: !calla && charla.modo === 1 ? 1 : 0, bajoI: !calla && (charla.modo === 1 || charla.modo === 2) ? 1 : 0,
                    altoD: !calla && charla.modo === 2 ? 1 : 0, altoI: !calla && charla.modo === 3 ? 1 : 0,
                    piensa: animo === 'piensa' && t - desde_animo > 1.6 && !calma ? cabe : 0};
    if(charla.modo === 3 && !calla) quiere.bajoD = .6;
    for(const n in pesos){
      pesos[n] += (quiere[n] - pesos[n])*(1 - Math.exp(-dt*(n === 'piensa' ? animo === 'atiende' ? LLEGA.suelta : LLEGA.piensa : quiere[n] > pesos[n] ? LLEGA.sube : LLEGA.baja)));
      if(!quiere[n] && pesos[n] < .001) pesos[n] = 0;                    // de lo que ya no hace no queda ni rastro
    }
    for(const clave of ['D', 'I']){
      const B = brazos[clave], fase_b = clave === 'D' ? 0 : 1.7;
      // nunca del todo quietos: los brazos cuelgan y se mecen un poco con la respiracion
      const mece = calma ? [0, 0, 0] : [Math.sin(t*.45 + fase_b)*.004 - aire*.002, aire*.003, Math.sin(t*.33 + fase_b*2)*.006];
      let b = resuelve(B, Object.assign({}, mueve(REPOSO, mece), {hombro: aire*.07}));
      const deriva = [Math.sin(t*1.1 + fase_b)*.012, Math.sin(t*1.7 + fase_b*1.3)*.012 - acento*.022, Math.sin(t*.9 + fase_b*.7)*.012 + acento*.018];
      if(pesos['bajo' + clave] > .001) b = mezcla_brazo(b, resuelve(B, Object.assign(mueve(HABLA_BAJO, deriva), {dedos: HABLA_BAJO.dedos - acento*.06})), blando(pesos['bajo' + clave]));
      if(pesos['alto' + clave] > .001) b = mezcla_brazo(b, resuelve(B, Object.assign(mueve(HABLA_ALTO, deriva), {dedos: HABLA_ALTO.dedos - acento*.05})), blando(pesos['alto' + clave]));
      if(pesos.piensa > .001) b = mezcla_brazo(b, resuelve(B, clave === 'D' ? PIENSA : PIENSA_APOYO), blando(pesos.piensa));
      if(ido && ido[clave] && ido.peso*queda > .001) b = lleva_brazo(B, b, ido[clave], ido.peso*queda);
      if(g && g[clave] && g.peso > .001) b = lleva_brazo(B, b, g[clave], g.peso);
      for(const n of ['Shoulder', 'Arm', 'ForeArm', 'Hand']) giros[B.L + n] = b[n];
      const indice = b.indice === null ? b.dedos : b.indice, pulgar = b.pulgar === null ? b.dedos*.5 : b.pulgar;
      const abanico = 1 - entre(.45, .75, b.dedos);                     // en el puno, todos los dedos a una
      for(const d of B.dedos) giros[d.n] = sobre(d.n, falange(d, d.dedo === 'Thumb' ? pulgar : d.dedo === 'Index' ? indice : b.dedos + d.mas*abanico));
    }

    const lejos = resta(suma(esta, q_gira(Dr, resta(H.Head.sitio, ph))), H.Head.sitio);
    for(let i = 0; i < 3; i++) salida.cara[i] = lejos[i];
  }

  function cara_(dt, pendiente, g, ido, queda){
    for(const n in formas) formas[n] = 0;
    const pon = (n, v) => { formas[n] = (formas[n] || 0) + v; };
    // la expresion de cada momento, a la que se llega poco a poco
    const de_ahora = CARAS[animo] || CARAS.espera, llega_cara = hacia(.07);
    for(const n of DE_LA_CARA){
      expresion[n] += ((de_ahora[n] || 0) - expresion[n])*llega_cara;
      if(expresion[n] > .001) pon(n, expresion[n]);
    }
    if(!calma) for(let i = 0; i < VIVE.length; i++){    // y lo que no para nunca, cada cosa a su aire
      const [suyas, cuanto, hablando] = VIVE[i], m = vivo[i];
      if(t > m.hasta){ m.va = azar() < .42 ? 0 : azar(); m.brio = 1.6 + azar()*4; m.hasta = t + .7 + azar()*3.2; }
      m.v += ((hablando || fase !== 'habla' ? m.va : 0) - m.v)*(1 - Math.exp(-dt*m.brio));
      if(m.v > .004) for(const n of suyas) pon(n, m.v*cuanto);
    }
    // las palabras fuertes, con las cejas: no todas, ni siempre igual
    const alza = acento*ceja*(calma ? .4 : 1);
    pon('browInnerUp', alza*.30 + (fase === 'habla' ? suave*.14 : 0)); pon('browOuterUpLeft', alza*.17); pon('browOuterUpRight', alza*.21);
    // los ojos: en reposo, el parpado algo caido; miran con las formas de la mirada, y el parpado los sigue
    const c = parpadeo(), abajo = Math.max(0, vida ? vida.ojos.y : cabeza.ojos_y), caido = .11 + abajo*.16;
    pon('eyeBlinkLeft', caido + (1 - caido)*c); pon('eyeBlinkRight', caido + (1 - caido)*c);
    pon('eyeSquintLeft', .16*(1 - c)); pon('eyeSquintRight', .16*(1 - c));
    const de_ojos = g && g.ojos || [0, 0], ox = vida ? tope(vida.ojos.x + de_ojos[0]*.72, -1, 1) : tope(cabeza.ojos*pendiente + de_ojos[0], -1, 1)*.72;
    const oy = vida ? tope(vida.ojos.y + de_ojos[1]*.62, -1, 1) : tope(cabeza.ojos_y*pendiente + de_ojos[1], -1, 1)*.62;
    if(ox > 0){ pon('eyeLookOutLeft', ox); pon('eyeLookInRight', ox); } else { pon('eyeLookInLeft', -ox); pon('eyeLookOutRight', -ox); }
    if(oy > 0){ pon('eyeLookDownLeft', oy); pon('eyeLookDownRight', oy); } else { pon('eyeLookUpLeft', -oy); pon('eyeLookUpRight', -oy); }
    /* Los labios. La silaba dice que formas quiere (su consonante al entrar, luego su vocal) y cada forma va
       hacia lo suyo sin saltos: al cambiar de vocal, una se va mientras llega la otra. Al callar no queda nada. */
    const pide = apertura(dt);
    boca += (pide - boca)*hacia(pide > boca ? .5 : .38);
    if(pide === 0 && boca < .004) boca = 0;
    const k = cerrada ? 1 : (t - silaba.desde)/(silaba.hasta - silaba.desde);
    separa = cerrada || !silaba.abre ? boca : Math.max(boca, k > .5 && JUNTA.test(silaba.luego[0]) ? 0 : ENTRE_SILABAS*silaba.abre);
    for(const n of LABIOS) quiere_labios[n] = 0;
    if(separa > 0){
      const al_entrar = silaba.consonante[0] ? 1 - entre(.04, .34, k) : 0, cede = JUNTA.test(silaba.consonante[0]) ? 1 : REDONDAS.test(silaba.vocal[0]) ? .45 : .75;
      const vocal = silaba.vocal[2], consonante = silaba.consonante[2];
      for(const n in vocal) quiere_labios[n] += separa*vocal[n]*(1 - al_entrar*cede);
      if(al_entrar) for(const n in consonante) quiere_labios[n] += Math.min(1, separa*1.6 + .25)*al_entrar*consonante[n];
    }
    const llega = 1 - Math.exp(-dt/.042);
    for(const n of LABIOS){
      const v = labios[n] + (quiere_labios[n] - labios[n])*llega;
      labios[n] = v < .003 && !quiere_labios[n] ? 0 : v;
      if(labios[n]) pon(n, labios[n]);
    }
    if(g && g.formas) for(const n in g.formas) pon(n, g.formas[n]);
    if(ido && ido.formas) for(const n in ido.formas) pon(n, ido.formas[n]*queda);
    for(const n in formas) formas[n] = tope(formas[n], 0, 1);
    salida.boca = boca;
  }

  return {
    paso, gesto, pide, puede,
    dice(texto, lado){                                 // lo que va a decir: si la frase pide un gesto y no acaba de hacer otro
      const nombre = pista(texto, lado);
      if(nombre === 'asiente' && !actual && haciendo_que_si()) return nombre;        // ya esta diciendo que si
      return nombre && !calma && t > descansa_hasta && gesto(nombre) ? nombre : '';
    },
    pedido: () => !!(actual && actual.pedido),          // si lo que hace se lo ha pedido la persona
    haciendo: () => actual ? actual.nombre : haciendo_que_si() ? 'asiente' : '',
    clava(p){ clavada = p || null; },
    atiende(giro, cabeceo, segundos){ atiende = {giro, cabeceo}; atiende_hasta = t + segundos; aparte = false; if(vida) vida.atiende(giro, cabeceo, segundos); },
    lee(texto){ if(vida) vida.lee(String(texto || '')); },               // lo que va diciendo, para que las manos lo acompanen con mas o menos fuerza
    // Hacia donde tiene la cabeza, sume quien sume: 1, vuelta del todo a su izquierda. Con capturas, tal y como se la ve.
    cabeza: () => vida && !clavada ? {giro: vida.vista.giro/GIRO, cabeceo: vida.vista.cabeceo/CABECEO, ladeo: vida.vista.ladeo/LADEO, ojos: vida.ojos.x, grados: vida.vista.giro*57.3}
      : {giro: cabeza.giro, cabeceo: cabeza.cabeceo, ladeo: cabeza.ladeo, ojos: cabeza.ojos, grados: cabeza.giro*GIRO*57.3},
    boca: () => boca,
    brazos: () => Object.assign({}, pesos),
    clip: () => vida ? vida.suena() : null,            // la captura que suena, y por donde va (sin capturas, nada)
    medidas: () => ({talla, suyas, dedos_de_la_hoja: de_la_hoja, vida: !!vida}),
  };
}

return Object.freeze({
  crea, pista, movimientos, GESTOS: Object.freeze(Object.keys(GESTOS)),
  // Desde que encuadre se ve bien un gesto: 'rostro', 'medio' o 'entero'.
  se_ve: nombre => (GESTOS[nombre] || {}).se_ve || 'medio',
  HACEN_FALTA: Object.freeze(HACEN_FALTA.slice()), FORMAS: Object.freeze(FORMAS.slice()),
  // Para las pruebas, y para afinar las posturas mirandolas: las tablas de verdad, que aqui si se pueden tocar.
  _: {GESTOS, POSTURAS: {REPOSO, HABLA_BAJO, HABLA_ALTO, PIENSA, PIENSA_APOYO, SALUDA_POR, AL_PECHO}, PALMAS, SALUDO, VUELTA, PISADAS, CAPTURAS},
});
})();
