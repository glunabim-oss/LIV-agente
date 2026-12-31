'use strict';
/* La app de Android en un Android de verdad (o emulado): se instala como la baja la persona y se usa por fuera, con adb, y por dentro, con
   las herramientas de la propia ventana. Lo llama ensayo.sh.   node ensayo.js <carpeta> <codigo> */
const {execFileSync} = require('node:child_process'), fs = require('node:fs'), path = require('node:path');
const [,, D, CODIGO] = process.argv, ADB = process.env.ANDROID_HOME + '/platform-tools/adb', LENTO = Number(process.env.LENTO || 1);
const adb = (...a) => execFileSync(ADB, a, {encoding:'utf8', timeout:120000 * LENTO, maxBuffer:1 << 26}).trim();
const sh = x => adb('shell', x);
const pausa = ms => new Promise(r => setTimeout(r, ms));
const t0 = Date.now();
const bien = (...x) => console.log(((Date.now() - t0) / 1000).toFixed(0).padStart(4), 'bien:', ...x);
function exige(si, que, ...mas){ if(!si){ console.log('MAL:', que, ...mas); process.exitCode = 1; throw Error(que); } bien(que); }
const viva = () => { try{ return execFileSync(ADB, ['get-state'], {encoding:'utf8', stdio:['ignore', 'pipe', 'ignore']}).includes('device'); }catch(e){ return false; } };
async function hasta(f, que, s = 30){
  const fin = Date.now() + s * 1000 * LENTO;let u;
  while(Date.now() < fin){ try{ if(u = await f()) return u; }catch(e){ u = e; if(!viva()) throw Error('la tablet se ha apagado esperando: ' + que); } await pausa(400); }
  throw Error('no llega: ' + que + ' (' + (u && u.message || u) + ')');
}
const servidor = () => fs.existsSync(D + '/servidor.jsonl') ? fs.readFileSync(D + '/servidor.jsonl', 'utf8').trim().split('\n').map(x => JSON.parse(x)) : [];
const tarea = () => servidor().filter(x => 'hecha' in x).at(-1);
const registro = () => sh('logcat -d -s LIV:V AndroidRuntime:E');
const { caidas } = require('./caidas.js');

/* Por dentro: la ventana deja mirarse porque la app de ensayo es de las que se dejan. */
let ws = null, n = 0;const espera = new Map(), consola = [];
async function entra(){
  if(ws) try{ ws.close(); }catch(e){}
  const pid = await hasta(() => sh('pidof lab.gela.liv'), 'la app en marcha');
  adb('forward', 'tcp:9333', 'localabstract:webview_devtools_remote_' + pid);
  const pagina = await hasta(async () => (await (await fetch('http://127.0.0.1:9333/json')).json()).find(p => p.type === 'page' && p.url.startsWith('https://')), 'la ventana por dentro', 60);
  ws = new WebSocket(pagina.webSocketDebuggerUrl);
  await new Promise((r, m) => { ws.onopen = r; ws.onerror = m; });
  // Si Android cierra la pagina por dentro, lo que esperaba falla y se vuelve a entrar: nadie se queda esperando.
  ws.onclose = () => { for(const f of espera.values()) f({error:{message:'se ha cerrado la pagina'}}); espera.clear(); };
  ws.onmessage = e => { const d = JSON.parse(e.data); if(d.id){ espera.get(d.id)(d); espera.delete(d.id); } else if(d.method === 'Runtime.exceptionThrown') consola.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text); };
  await cdp('Runtime.enable');
}
const cdp = (method, params = {}) => new Promise((r, m) => { const id = ++n;espera.set(id, d => d.error ? m(Error(d.error.message)) : r(d.result));ws.send(JSON.stringify({id, method, params})); });
async function js(expression){
  if(ws.readyState !== 1) await entra();
  const r = await cdp('Runtime.evaluate', {expression, awaitPromise:true, returnByValue:true, userGesture:true});
  if(r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
}
function foto(nombre){ try{ fs.writeFileSync(path.join(D, nombre + '.png'), execFileSync(ADB, ['exec-out', 'screencap', '-p'], {maxBuffer:1 << 26, timeout:60000 * LENTO})); }catch(e){} }
const pulsa = texto => js(`(()=>{const b=[...document.querySelectorAll('button,a')].find(b=>b.offsetParent&&b.textContent.trim()===${JSON.stringify(texto)});if(!b)return false;b.click();return true})()`);
const abre = mas => sh('am start -W -n lab.gela.liv/.Ventana ' + (mas || ''));

function anota(){
  try{ fs.writeFileSync(D + '/tablet.log', sh('dumpsys activity exit-info lab.gela.liv') + '\n\n' + sh('dumpsys meminfo -s 2>/dev/null | tail -20') + '\n\n' + sh("logcat -d -b main,system,crash,events | grep -E 'gela|chromium|cr_|LIV|DEBUG|libc|lmk|ANR|Reason:|CPU usage|lowmemory|am_kill|am_proc_died|am_low_memory|wm_'")); }catch(x){}
  try{ console.log('     sin responder:', sh("logcat -d -b main,system,crash,events | grep -aE 'ANR in |am_anr' | cut -c1-260 | tail -12 || true") || 'nada'); }catch(e){}
}
let acabado = false;
process.on('exit', c => { if(!c && !acabado){ console.log('MAL: se ha quedado a medias'); process.exitCode = 1; } });
(async () => {
  sh('logcat -G 16M');sh('logcat -b all -c');sh('settings put secure immersive_mode_confirmations confirmed');
  const despierta = () => sh('dumpsys window windows').split(/\n\s*Window #/).some(v => /^\d+ Window\{[^}]*lab\.gela\.liv\//.test(v) && v.includes('KEEP_SCREEN_ON'));
  // La persona la abre desde LIV en el navegador, con el codigo puesto.
  sh(`am start -W -a android.intent.action.VIEW -c android.intent.category.BROWSABLE -d liv://alta --es codigo ${CODIGO}`);
  await entra();
  await hasta(() => js(`document.getElementById('hoja')&&!document.getElementById('hoja').hidden`), 'la entrada', 60);
  foto('1-entrada');
  // Mirarla por dentro ya la mantiene encendida: para saber lo que hace LIV hay que soltarla.
  const suelta = async de => { ws.close();adb('forward', '--remove', 'tcp:9333');await pausa(3000);const si = despierta();console.log('     la pantalla, ' + de + ':', si ? 'encendida' : 'puede apagarse');await entra();return si; };
  await hasta(async () => await js(`document.getElementById('codigo').value`) === CODIGO, 'el codigo', 30);
  exige(true, 'se abre con el codigo puesto');
  // Android la cierra por detras (memoria, un cambio del sistema) y al volver el codigo sigue ahi.
  sh('input keyevent KEYCODE_HOME');await pausa(2500 * LENTO);
  const vive = () => sh('pidof lab.gela.liv || true');
  await hasta(async () => { sh('am kill lab.gela.liv');await pausa(600); return !vive(); }, 'que Android la cierre', 40);
  sh('am start -W -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -n lab.gela.liv/.Ventana');
  await entra();
  await hasta(async () => await js(`document.getElementById('hoja').hidden?'':document.getElementById('codigo').value`) === CODIGO, 'el codigo otra vez', 40);
  exige(true, 'si Android la rehace, el codigo no se pierde');
  exige(await js(`document.getElementById('app').hidden`), 'dentro de la app no se ofrece instalarla');
  // Si la red del emulador se corta al pulsar, la ventana lo dice y borra el PIN: se vuelve a poner, como haria una persona.
  const alta = () => js(`(()=>{const p=document.getElementById('pin'),o=document.getElementById('otro');if(!p||p.value)return;p.value=o.value='482915';document.getElementById('hoja').requestSubmit()})()`);
  await alta();
  let cortes = 0;
  await hasta(async () => {
    if(await js(`location.pathname==='/liv'&&document.readyState==='complete'&&typeof LivAvisa==='object'`)) return true;
    if(cortes < 3 && await js(`/No llego al servidor/.test(document.body.innerText)`)){ cortes++;console.log('     la red del emulador se corto al dar de alta: otra vez');await pausa(3000 * LENTO);await alta(); }
    return false;
  }, 'LIV', 90);
  exige(true, 'entra en LIV');
  console.log('     motor web:', (await js('navigator.userAgent')).match(/Chrome\/\S+/)[0], '· tactil:', await js(`matchMedia('(pointer: coarse)').matches`));
  console.log('     3D:', await js(`document.createElement('canvas').getContext('webgl2')?'encendido':'apagado'`));
  const mide = await js(`({ancho:innerWidth*devicePixelRatio,alto:innerHeight*devicePixelRatio,version:LivApp.version(),puede:LivApp.puede(),alta:document.cookie})`);
  const [ancho, alto] = sh('wm size').match(/(\d+)x(\d+)\s*$/).slice(1).map(Number);
  exige(Math.abs(mide.ancho * mide.alto - ancho * alto) < ancho * alto * .02, 'ocupa la pantalla entera', JSON.stringify(mide), ancho, alto);
  exige(mide.alta === '', 'la galleta del aparato no la ve la pagina');
  // Los avisos: con Google si el aparato puede. Si no llega hasta el (sin internet), con la ficha puesta a mano: el resto es lo mismo.
  await hasta(() => js(`[...document.querySelectorAll('button')].some(b=>b.offsetParent&&b.textContent.trim()==='Sí, avísame')`), 'el ofrecimiento de avisar', 40);
  foto('2-liv');
  // El fondo llega hasta abajo: una franja sin pintar se ve en cuanto se abre. Tres veces, porque puede salir y no salir.
  const colores = () => { const b = execFileSync(ADB, ['exec-out', 'screencap'], {maxBuffer:1 << 26, timeout:60000 * LENTO}), w = b.readUInt32LE(0), h = b.readUInt32LE(4), de = b.length - w * h * 4;
    return [h - 130, h - 92, h - 2].map(y => { const k = de + (y * w + 30) * 4;return [...b.subarray(k, k + 3)]; }); };
  const lisos = c => c.every(x => x.every((v, k) => Math.abs(v - c[0][k]) <= 5));
  for(let k = 0; k < 3; k++){
    if(k){ await js(`document.body.dataset.escena='agenda'`);await pausa(700);await js(`document.body.dataset.escena='ella'`); }
    await pausa(1500);
    await hasta(() => { const c = colores();return lisos(c) && c[0][0] < 235 || Promise.reject(Error(JSON.stringify(c))); }, 'que el fondo llegue hasta abajo', 15);
  }
  exige(true, 'el fondo llega hasta abajo');
  let google = false;
  if(process.env.CON_GOOGLE !== '0'){
    await pulsa('Sí, avísame');
    try{ await hasta(() => sh('cat /data/data/lab.gela.liv/shared_prefs/liv.xml').includes('name="ficha"'), 'la ficha de Google', 45);google = true; }catch(e){}
    console.log('     GOOGLE:', google ? 'da la ficha de este aparato' : 'no contesta aqui', '·', (registro().match(/Google(?: da la ficha|, (?:directo|suelto)): \S+/g) || []).join(' · '));
  }
  if(!google){
    if(process.env.CON_GOOGLE === '0') await pulsa('Sí, avísame');
    const notas = await hasta(() => { const x = sh('cat /data/data/lab.gela.liv/shared_prefs/liv.xml'); return x.includes('name="canal"') && x; }, 'las llaves del aparato');
    const canal = notas.match(/name="canal">([^<]+)/)[1];
    sh(`am broadcast -n lab.gela.liv/.Llega -a com.google.android.c2dm.intent.REGISTRATION --es registration_id 'liv:${canal}:ficha:de-ensayo'`);
  }
  await hasta(() => js(`[...document.querySelectorAll('*')].some(e=>!e.children.length&&/^Puesto\\./.test(e.textContent))`), 'que diga que estan puestos', 40);
  exige(true, 'los avisos quedan puestos');

  // Con LIV cerrada llega un recordatorio: se ensena con sus botones y lo dice con su voz.
  sh('input keyevent KEYCODE_HOME');
  await pausa(1500 * LENTO);
  fs.writeFileSync(D + '/siembra', '');
  const aviso = await hasta(() => fs.existsSync(D + '/aviso-0.bin'), 'el aviso del servidor');
  exige(aviso, 'el servidor manda el aviso');
  adb('push', D + '/aviso-0.bin', '/data/local/tmp/aviso.bin');
  exige(sh('CLASSPATH=/data/local/tmp/manda.dex app_process / Manda /data/local/tmp/aviso.bin').includes('mandado'), 'le llega a la app');
  const avisos = () => sh('dumpsys notification --noredact');
  // Los que se ven ahora: Android guarda tambien los ya quitados, y esos salen con otro nombre.
  const puesto = id => new RegExp('NotificationRecord\\([^\\n]*tag=' + id).test(avisos());
  const visto = await hasta(() => { const x = avisos(); return x.includes('tag=e_tarea') && x; }, 'el aviso en la tablet');
  exige(/Llamar a Marta/.test(visto) && /"Hecha"/.test(visto) && /"En 10 minutos"/.test(visto), 'se ve con sus dos botones');
  await hasta(() => servidor().some(x => x.voz === 'Recordatorio: Llamar a Marta.'), 'que pida la voz de LIV');
  await hasta(() => registro().includes('habla LIV'), 'que lo diga');
  exige(!registro().includes('habla Android'), 'lo dice en voz alta, con la voz de LIV');
  await hasta(() => !/ServiceRecord\{[^}]*lab.gela.liv\/.Voz/.test(sh('dumpsys activity services lab.gela.liv')), 'que se calle al acabar', 60);
  exige(true, 'y al acabar se calla del todo');

  // Los botones, sin abrir LIV.
  const boton = que => sh(`am broadcast -n lab.gela.liv/.Boton -a ${que} -d liv://aviso/${que}/e_tarea --es id e_tarea`);
  boton('luego');
  await hasta(() => servidor().filter(x => 'hecha' in x).length > 1, 'que se aplace');
  await hasta(() => !puesto('e_tarea'), 'que se quite el aviso', 15);
  exige(!tarea().hecha, '«En 10 minutos» la aplaza y quita el aviso');
  // Tocarlo abre lo suyo, y no lo repite.
  abre('--es aviso e_tarea');
  await entra();
  await hasta(() => js(`document.body.dataset.escena==='agenda'`), 'la agenda', 40);
  await hasta(() => js(`document.getElementById('citaHoja').open`), 'la ficha de la tarea', 20);
  // Se da por atendido cuando la ficha ya esta: en un aparato lento, un momento despues de verse la agenda.
  await hasta(() => js(`!sessionStorage.getItem('liv-abre')`), 'que el aviso quede atendido', 20);
  exige(true, 'tocar el aviso abre la tarea en la agenda');
  exige(await js(`[...document.querySelectorAll('#citaDentro button')].some(b=>b.textContent==='Postergar')`), 'y con ella su ficha, para contestarla');
  foto('3-tocado');
  exige(servidor().filter(x => x.voz).length === 1, 'y no lo dice dos veces');
  boton('hecha');
  await hasta(() => tarea().hecha === true, 'que quede hecha');
  exige(true, '«Hecha» la da por hecha');
  await hasta(() => js(`/Completada/.test(document.querySelector('#citaDentro .ct-alto').textContent)`), 'que la ficha abierta se entere', 40);
  await js(`[...document.querySelectorAll('#citaDentro button')].find(b=>b.textContent==='Cerrar').click()`);
  exige(await js(`!document.getElementById('citaHoja').open`), 'la ficha se entera y se cierra');

  // Y con los servicios de Google de verdad, de punta a punta, si este Android los tiene. Depende de ellos: se cuenta, y no decide el examen.
  if(google){
    fs.writeFileSync(D + '/google', '');
    const dicho = await js(`fetch('/api/nube',{method:'POST',headers:{'Content-Type':'application/json','X-Liv':sessionStorage.getItem('liv-llave')||''},body:JSON.stringify({avisos:{prueba:true}})}).then(async r=>r.status+' '+((await r.json()).error||''))`);
    let llega = false;
    try{ await hasta(() => avisos().includes('tag=prueba_'), 'el de prueba', 60);llega = true; }catch(e){}
    console.log('     GOOGLE:', dicho, '·', JSON.stringify(servidor().filter(x => 'google' in x)), llega ? '· el aviso ha llegado a la tablet por Google' : '· NO ha llegado');
    try{ sh('cmd statusbar expand-notifications');await pausa(2500);foto('5-avisos');sh('cmd statusbar collapse'); }catch(e){}
  }

  // «Oye LIV»: con voces de persona, primero a la app y luego por el microfono (aqui, uno de mentira que las dice).
  exige(await js('LivAtenta.deApp.estado().hay&&!LivAtenta.deApp.estado().puesto'), '«Oye LIV» viene apagada');
  const frase = n => fs.readFileSync(path.join(D, n + '.pcm')).toString('base64');
  await js(`window.ensayo={llama:'${frase('llama')}',otra:'${frase('otra')}'};
    ensayo.oye=async cual=>{const b=Uint8Array.from(atob(ensayo[cual]),c=>c.charCodeAt(0));let si=0;const t=performance.now();
      for(let i=0;i<b.length;i+=6400)si+=(await LivAtenta.deApp.pregunta(new Blob([b.slice(i,i+6400)]),i===0)).llama;return {si,tarda:Math.round(performance.now()-t),dura:b.length/32}}`);
  const llama = await js(`ensayo.oye('llama')`), otra = await js(`ensayo.oye('otra')`);
  console.log('     «Oye LIV»:', JSON.stringify({llama, otra}));
  const paso = JSON.parse(sh('CLASSPATH=/data/local/tmp/mide.dex app_process / lab.gela.liv.Mide /data/local/tmp/oye_liv.onnx').trim().split('\n').pop());
  console.log('     la app que se entrega:', JSON.stringify(paso), 'ms; cada paso son 80 ms de sonido');
  exige(paso.paso < 40, 'va de sobra con el sonido');
  exige(llama.si === 1 && otra.si === 0, 'reconoce su nombre, y no se despierta con algo parecido');
  await js(`(()=>{ensayo.tonos=0;ensayo.dichos=[];const era=LivAtenta.deApp.pregunta;LivAtenta.deApp.pregunta=async(p,e)=>{const d=await era(p,e);ensayo.dichos.push([p.size,e,d.llama]);return d};LivAtenta.tono=()=>{ensayo.tonos++};ensayo.pistas=[];
    navigator.mediaDevices.getUserMedia=async()=>{const c=ensayo.c=new AudioContext({sampleRate:16000}),d=c.createMediaStreamDestination();ensayo.d=d;ensayo.pistas.push(d.stream.getTracks()[0]);await c.resume();return d.stream};
    ensayo.dice=cual=>{const b=Uint8Array.from(atob(ensayo[cual]),c=>c.charCodeAt(0)),x=new Int16Array(b.buffer),a=ensayo.c.createBuffer(1,x.length,16000),y=a.getChannelData(0);x.forEach((v,i)=>{y[i]=v/32768});
      const s=ensayo.c.createBufferSource();s.buffer=a;s.connect(ensayo.d);s.start()}})()`);
  await js(`LivAjustes.abre('oye')`);
  await pausa(800);
  exige(await pulsa('Encender'), 'se enciende en Ajustes');
  await hasta(() => js(`LivAtenta.despierta()`), 'que se ponga a escuchar', 30);
  foto('6-oye');
  await js(`LivAjustes.cierra()`);
  await pausa(1500);
  await js(`ensayo.dice('otra')`);
  await pausa(4000);
  const como = () => js(`JSON.stringify({tonos:ensayo.tonos,trozos:ensayo.dichos.length,ultimos:ensayo.dichos.slice(-3),contexto:ensayo.c.state,va:ensayo.c.currentTime,pistas:ensayo.pistas.map(p=>p.readyState),espera:LivAtenta.despierta()})`);
  console.log('     tras lo parecido:', await como());
  exige(await js('ensayo.dichos.length') > 0, 'el sonido del microfono le llega');
  exige(await js('ensayo.tonos') === 0, 'escuchando, algo parecido no la llama');
  // En una maquina cargada el microfono de mentira pierde trozos de la frase: se le dice otra vez, como haria una persona, y se cuenta cuantas.
  let dicho = 0;
  try{
    while(dicho < 3 && await js('ensayo.tonos') === 0){
      dicho++;await js(`ensayo.dice('llama')`);
      try{ await hasta(() => js('ensayo.tonos===1'), 'que oiga su nombre por el microfono', 15); }catch(e){ if(dicho === 3) throw e; }
    }
  }finally{ console.log('     tras su nombre, dicho', dicho, 'veces:', await como()); }
  exige(true, 'dices «Oye LIV» y te atiende');
  await js(`(cuelga(),LivAtenta.pon(true))`);
  await hasta(() => js(`LivAtenta.despierta()`), 'que vuelva a esperar', 40);
  sh('dumpsys battery set ac 1');
  await hasta(() => despierta(), 'la pantalla encendida', 20);
  sh('input keyevent KEYCODE_HOME');
  await hasta(() => js(`ensayo.pistas.every(p=>p.readyState==='ended')`), 'que suelte el microfono', 20);
  exige(true, 'al salir de LIV suelta el microfono');
  abre();
  await entra();
  await hasta(() => js(`LivAtenta.despierta()`), 'que vuelva a escuchar', 30);
  exige(await suelta('enchufada y esperando «Oye LIV»') === true, 'enchufada, la pantalla no se apaga');
  sh('dumpsys battery unplug');
  await pausa(1500);
  exige(await suelta('con la bateria') === false, 'con la bateria se apaga como siempre');
  sh('dumpsys battery reset');
  await js(`(LivAtenta.deApp.pon({puesto:false}),LivAtenta.pon(false))`);

  // Mientras se habla con ella la pantalla no se apaga; al colgar, si puede.
  await js('LivVela.empieza(()=>{})');
  exige(await suelta('hablando con ella') === true, 'mientras se habla con ella la pantalla no se apaga');
  await js('LivVela.acaba()');
  exige(await suelta('al colgar') === false, 'y al colgar puede apagarse');

  // En silencio no habla.
  sh('cmd audio set-ringer-mode SILENT 2>/dev/null; cmd notification set_dnd priority');
  await hasta(() => js('LivApp.callado()'), 'que sepa que esta en silencio', 15);
  exige(true, 'sabe que el aparato esta en silencio');
  sh('cmd notification set_dnd off');sh('cmd audio set-ringer-mode NORMAL 2>/dev/null || true');

  // Con el timbre puesto y solo el volumen de las notificaciones a cero, que va aparte, tiene que sonar igual.
  sh('cmd media_session volume --stream 5 --set 0');await pausa(1500);
  const mudo = await js('LivApp.mudo()');
  console.log('     con el volumen de las notificaciones a cero dice:', mudo || 'nada');
  exige(['volumen', 'vibrar', 'silencio'].includes(mudo), 'sabe que asi no sonaria');
  if(mudo === 'volumen'){
    sh('input keyevent KEYCODE_HOME');await pausa(1500 * LENTO);
    sh('CLASSPATH=/data/local/tmp/manda.dex app_process / Manda /data/local/tmp/aviso.bin');
    await hasta(() => registro().includes('suena por la alarma'), 'que suene por la alarma', 40);
    exige(!/sin tono/.test(registro()), 'suena igual, por el volumen de la alarma');
    await hasta(() => !/ServiceRecord\{[^}]*lab.gela.liv\/.Voz/.test(sh('dumpsys activity services lab.gela.liv')), 'que se calle al acabar', 60);
    abre();await entra();
    await js(`LivApp.suena('volumen')`);await pausa(1500);
    exige(await js('LivApp.mudo()') === '', 'y lo sube cuando se le pide');
  }
  sh('cmd media_session volume --stream 5 --set 5');

  // Del tamano de un telefono: con el teclado puesto queda sitio para lo que se escribe, y «atras» va paso a paso.
  sh('settings put global hide_error_dialogs 1');                  // el cuelgue de otra app del emulador no tapa la nuestra
  sh('settings put secure show_ime_with_hard_keyboard 1');sh('wm size 1080x2340');sh('wm density 440');await pausa(4000 * LENTO);
  abre();await entra();
  // Un telefono ya arranca con sus medidas. Aqui se le cambian en marcha, y a veces la ventana no se entera hasta que algo la mueve.
  let empuja = 0;
  await hasta(async () => {
    if(await js(`Math.abs(innerWidth-1080/2.75)<2&&visualViewport.height>800`)) return true;
    sh('wm size 1080x' + (empuja++ % 2 ? 2340 : 2330));await pausa(2500 * LENTO);
    return false;
  }, 'que la ventana mida lo de un telefono', 60);
  sh('wm size 1080x2340');await pausa(1500 * LENTO);
  await hasta(() => js(`document.body.dataset.celular==='si'`), 'que se ponga para telefono', 40);
  // «Mas» abierto: lo que no hay en el servidor no sale, y los seis de siempre siguen juntos en su fila.
  await js(`document.querySelector('#temasMas').click()`);await pausa(600);foto('6-mas');
  const menu = JSON.parse(await js(`JSON.stringify([...document.querySelectorAll('#temas button')].filter(b=>b.offsetParent).map(b=>[b.dataset.escena||'mas',Math.round(b.getBoundingClientRect().top)]))`));
  const abajo = Math.max(...menu.map(([,y]) => y)), fila = si => menu.filter(([,y]) => (y === abajo) === si).map(([e]) => e).join(' ');
  if(fila(true) !== 'ella charla monday agenda correo mas' || fila(false) !== 'proyectos reuniones contactos') throw Error('el menu del celular esta descolocado: ' + JSON.stringify(menu));
  await js(`document.querySelector('#temasMas').click()`);
  await js(`document.querySelector('#temas [data-escena="agenda"]').click()`);await pausa(1500);foto('7-telefono');
  await js(`document.getElementById('tareaAbre').click()`);await pausa(1200);
  const [x, y] = await js(`(()=>{const r=document.getElementById('tareaNota').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2].map(v=>Math.round(v*devicePixelRatio))})()`);
  const medidas = () => js(`[innerWidth,innerHeight,visualViewport.height,visualViewport.scale,devicePixelRatio,document.activeElement.id].join(' ')`), sin = await medidas();
  sh(`input tap ${x} ${y}`);
  try{ await hasta(() => js(`document.body.dataset.teclado==='si'`), 'el teclado', 30); }finally{ console.log('     medidas sin teclado:', sin, '· con el:', await medidas()); }await pausa(1500);
  foto('8-teclado');
  const cabe = await js(`(()=>{const t=document.getElementById('tAgenda').getBoundingClientRect(),c=document.activeElement.getBoundingClientRect();return {panel:t.height/innerHeight,dentro:c.top>=0&&c.bottom<=innerHeight,alto:innerHeight}})()`);
  console.log('     con el teclado:', JSON.stringify(cabe));
  exige(cabe.panel > .9 && cabe.dentro, 'escribiendo en el telefono, la pantalla es para lo que se escribe');
  const donde = () => js(`[document.body.dataset.teclado||'',document.getElementById('tareaNueva').dataset.abierta||'',document.body.dataset.escena].join('|')`);
  const camino = [];
  for(let i = 0; i < 5 && !camino.at(-1)?.endsWith('||ella'); i++){ sh('input keyevent KEYCODE_BACK');await pausa(1800);camino.push(await donde()); }
  console.log('     atras:', camino.join('  '));
  exige(camino.at(-1) === '||ella' && camino.includes('||agenda'), 'atras cierra lo ultimo, y no LIV');
  sh('wm size reset');sh('wm density reset');await pausa(3000 * LENTO);

  // Cerrada del todo por Android, sigue dada de alta; y sin servidor, lo dice.
  sh('input keyevent KEYCODE_HOME');await pausa(1000 * LENTO);sh('am kill lab.gela.liv');sh('am force-stop lab.gela.liv');
  abre();
  await entra();
  await hasta(() => js(`location.pathname==='/liv'||!document.getElementById('hoja').hidden`), 'volver a entrar', 60);
  exige(await js(`location.pathname==='/liv'||document.getElementById('titulo').textContent==='Hola de nuevo'`), 'al volver a abrirla el aparato sigue dado de alta');
  fs.writeFileSync(D + '/apaga', '');
  await pausa(2000);
  sh('am force-stop lab.gela.liv');abre();
  await hasta(() => { sh('uiautomator dump /data/local/tmp/v.xml'); return sh('cat /data/local/tmp/v.xml').includes('No llego a tu LIV'); }, 'la pantalla de sin conexion', 60);
  foto('4-sin-red');
  exige(true, 'sin servidor lo dice, con un boton para volver a probar');
  fs.writeFileSync(D + '/enciende', '');
  await entra();
  await hasta(() => js(`location.pathname==='/liv'||!document.getElementById('hoja').hidden`), 'que vuelva sola', 60);
  await hasta(() => { sh('uiautomator dump /data/local/tmp/v.xml'); return !sh('cat /data/local/tmp/v.xml').includes('No llego a tu LIV'); }, 'que se quite el aviso', 30);
  exige(true, 'cuando vuelve la conexion entra ella sola, sin tocar nada');
  exige(!caidas(registro()).length, 'no se ha caido ninguna vez');
  exige(!consola.length, 'sin errores en la pagina', consola.join(' | '));
  anota();
  console.log('La app funciona en Android.');
  acabado = true;
  process.exit(0);
})().catch(e => { foto('mal'); anota(); console.log('MAL:', e.message); try{ console.log(registro().split('\n').slice(-25).join('\n')); }catch(x){} if(consola.length) console.log('consola:', consola); process.exit(1); });
