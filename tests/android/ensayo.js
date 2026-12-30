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
  try{ console.log('     sin responder:', sh("logcat -d -b main,system,crash,events | grep -aE 'ANR in |  *Reason: |am_anr' | cut -c1-260 | tail -12 || true") || 'nada'); }catch(e){}
}
let acabado = false;
process.on('exit', c => { if(!c && !acabado){ console.log('MAL: se ha quedado a medias'); process.exitCode = 1; } });
(async () => {
  sh('logcat -G 16M');sh('logcat -b all -c');sh('settings put secure immersive_mode_confirmations confirmed');
  const linea = () => sh('dumpsys window windows').split(/\n\s*Window #/).filter(v => /^\d+ Window\{[^}]*lab\.gela\.liv\//.test(v)).map(v => v.split('\n').filter(x => /KEEP_SCREEN_ON|fl=/.test(x)).map(x => x.trim()).join(' ')).join(' || ').slice(0, 500);
  const despierta = () => sh('dumpsys window windows').split(/\n\s*Window #/).some(v => /^\d+ Window\{[^}]*lab\.gela\.liv\//.test(v) && v.includes('KEEP_SCREEN_ON'));
  // La persona la abre desde LIV en el navegador, con el codigo puesto.
  sh(`am start -W -a android.intent.action.VIEW -c android.intent.category.BROWSABLE -d liv://alta --es codigo ${CODIGO}`);
  await entra();
  await hasta(() => js(`document.getElementById('hoja')&&!document.getElementById('hoja').hidden`), 'la entrada', 60);
  foto('1-entrada');
  // Mirarla por dentro ya la mantiene encendida: para saber lo que hace LIV hay que soltarla.
  const suelta = async de => { ws.close();adb('forward', '--remove', 'tcp:9333');await pausa(3000);console.log('     la pantalla, ' + de + ', sin mirarla por dentro:', despierta() ? 'encendida' : 'puede apagarse');await entra(); };
  await suelta('en la entrada');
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
  await js(`(()=>{const p=document.getElementById('pin'),o=document.getElementById('otro');p.value=o.value='482915';document.getElementById('hoja').requestSubmit()})()`);
  await hasta(() => js(`location.pathname==='/liv'&&document.readyState==='complete'&&typeof LivAvisa==='object'`), 'LIV', 90);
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
  const medidas = () => js(`(()=>{const p=document.createElement('i');p.style.cssText='position:absolute;visibility:hidden;width:1px';document.body.append(p);const u={};for(const x of ['100vh','100dvh','100svh','100%']){p.style.height=x;u[x]=p.getBoundingClientRect().height}p.remove();
    const r=q=>{const e=document.querySelector(q),b=e&&e.getBoundingClientRect();return b&&[b.top,b.bottom].map(Math.round)};
    return JSON.stringify({dentro:innerHeight,fuera:outerHeight,visual:visualViewport.height,arriba:visualViewport.offsetTop,cliente:document.documentElement.clientHeight,html:r('html'),body:r('body'),escenario:r('.escenario'),temas:r('.temas'),u})})()`);
  console.log('     medidas:', await medidas());
  await suelta('en LIV');
  console.log('     dentro de la web:', sh("dumpsys activity top | grep -A12 'webkit.WebView{' | tail -14 || true").replace(/\s+/g, ' ').slice(0, 900));
  // La franja de abajo: de que color queda el fondo a cada altura, y que pieza la causa.
  const colores = () => { const b = execFileSync(ADB, ['exec-out', 'screencap'], {maxBuffer:1 << 26, timeout:60000 * LENTO}), w = b.readUInt32LE(0), h = b.readUInt32LE(4), de = b.length - w * h * 4;
    return [h - 130, h - 92, h - 2].map(y => { const k = de + (y * w + 30) * 4;return [...b.subarray(k, k + 3)].map(x => x.toString(16).padStart(2, '0')).join(''); }).join(' '); };
  console.log('     fondo, tal cual:', colores(), '·', await js(`document.elementsFromPoint(15,790).map(e=>e.tagName+'#'+e.id+'.'+e.className).join(' ')+' · '+getComputedStyle(document.body).backgroundImage.slice(0,90)+' · '+[...document.body.children].filter(e=>e.getBoundingClientRect().height).map(e=>e.tagName+'.'+e.className+'#'+e.id+':'+Math.round(e.getBoundingClientRect().bottom)).join(' ')`));
  // El dibujo del plano, de varias maneras. Cada una, tres veces: la franja puede salir y no salir.
  const foto2 = await js(`(async()=>{const i=new Image();i.src='/plano.svg';await i.decode();const c=document.createElement('canvas'),k=Math.max(1280*2/i.width,652*2/i.height);c.width=1280*2;c.height=652*2;c.getContext('2d').drawImage(i,(c.width-i.width*k)/2,0,i.width*k,i.height*k);
    const b=await new Promise(r=>c.toBlob(r,'image/webp',.9));window._plano=URL.createObjectURL(b);return window._plano+' '+b.size})()`);
  const P = '.escenario::before';
  for(const [que, regla] of [['tal cual', ''], ['en su capa', P + '{will-change:transform!important}'], ['en su capa, sin mascara', P + '{will-change:transform!important;mask-image:none!important;-webkit-mask-image:none!important}'],
    ['como foto', P + '{background:url(' + foto2.split(' ')[0] + ') center top/cover no-repeat!important}'], ['como foto y sin mascara', P + '{background:url(' + foto2.split(' ')[0] + ') center top/cover no-repeat!important;mask-image:none!important;-webkit-mask-image:none!important}'],
    ['sin transparencia', P + '{opacity:1!important}'], ['sin z-index', P + '{z-index:0!important}'], ['contenido', '.escenario{contain:paint}'], ['sin plano', P + '{display:none!important}']]){
    const sale = [];
    for(let k = 0; k < 3; k++){
      await js(`document.adoptedStyleSheets=[];document.body.dataset.escena='agenda'`);await pausa(700);
      await js(`{const h=new CSSStyleSheet();h.replaceSync(${JSON.stringify(regla)});document.adoptedStyleSheets=[h];document.body.dataset.escena='ella'}`);await pausa(3000);
      sale.push(colores());
    }
    console.log('     plano', que + ':', sale.join(' | '));
  }
  console.log('     la foto del plano:', foto2);
  await js(`document.adoptedStyleSheets=[];0`);
  let google = false;
  if(process.env.CON_GOOGLE !== '0'){
    await pulsa('Sí, avísame');
    try{ await hasta(() => sh('cat /data/data/lab.gela.liv/shared_prefs/liv.xml').includes('name="ficha"'), 'la ficha de Google', 45);google = true; }catch(e){}
    console.log('     GOOGLE:', google ? 'da la ficha de este aparato' : 'no contesta aqui');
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
  exige(await js(`!sessionStorage.getItem('liv-abre')`), 'tocar el aviso abre la tarea en la agenda');
  foto('3-tocado');
  exige(servidor().filter(x => x.voz).length === 1, 'y no lo dice dos veces');
  boton('hecha');
  await hasta(() => tarea().hecha === true, 'que quede hecha');
  exige(true, '«Hecha» la da por hecha');

  // Y con los servicios de Google de verdad, de punta a punta, si este Android los tiene. Depende de ellos: se cuenta, y no decide el examen.
  if(google){
    fs.writeFileSync(D + '/google', '');
    const dicho = await js(`fetch('/api/nube',{method:'POST',headers:{'Content-Type':'application/json','X-Liv':sessionStorage.getItem('liv-llave')||''},body:JSON.stringify({avisos:{prueba:true}})}).then(async r=>r.status+' '+((await r.json()).error||''))`);
    let llega = false;
    try{ await hasta(() => avisos().includes('tag=prueba_'), 'el de prueba', 60);llega = true; }catch(e){}
    console.log('     GOOGLE:', dicho, '·', JSON.stringify(servidor().filter(x => 'google' in x)), llega ? '· el aviso ha llegado a la tablet por Google' : '· NO ha llegado');
    try{ sh('cmd statusbar expand-notifications');await pausa(2500);foto('5-avisos');sh('cmd statusbar collapse'); }catch(e){}
  }

  // Lo que se exige: mientras se habla no se apaga, y al colgar LIV la deja como estaba. Los videos de ella tambien pueden tenerla encendida: se cuenta.
  const quien = async de => console.log('     la pantalla,', de + ':', despierta() ? 'encendida' : 'puede apagarse', '·', sh("dumpsys power | grep -iE 'WAKE_LOCK.*(ON|screen|liv|video)' | head -4 || true").replace(/\s+/g, ' ').slice(0, 300), '·',
    await js(`JSON.stringify([...document.querySelectorAll('video')].filter(v=>!v.paused).map(v=>'anda '+v.style.opacity+' '+Math.round(v.getBoundingClientRect().width)))`), '·', linea());
  await quien('con LIV a la vista y sin hablar');
  await js(`(()=>{const P=HTMLMediaElement.prototype;window._toca=P.play;P.play=()=>Promise.resolve();document.querySelectorAll('video').forEach(v=>v.pause())})()`);
  await pausa(4000);
  await quien('con sus videos parados');
  await js(`document.querySelectorAll('video').forEach(v=>v.remove())`);await pausa(4000);
  await quien('sin videos');
  const antes = despierta();
  await js('LivVela.empieza(()=>{})');
  await hasta(despierta, 'que la pantalla se quede encendida', 10);
  await js('LivVela.acaba()');
  await hasta(() => despierta() === antes, 'que la pantalla quede como estaba', 10);
  exige(true, 'mientras se habla con ella la pantalla no se apaga, y al colgar queda como estaba');
  await js('HTMLMediaElement.prototype.play=window._toca;0');

  // En silencio no habla.
  sh('cmd audio set-ringer-mode SILENT 2>/dev/null; cmd notification set_dnd priority');
  await hasta(() => js('LivApp.callado()'), 'que sepa que esta en silencio', 15);
  exige(true, 'sabe que el aparato esta en silencio');
  sh('cmd notification set_dnd off');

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
  exige(!/FATAL EXCEPTION/.test(registro()), 'no se ha caido ninguna vez');
  exige(!consola.length, 'sin errores en la pagina', consola.join(' | '));
  anota();
  console.log('La app funciona en Android.');
  acabado = true;
  process.exit(0);
})().catch(e => { foto('mal'); anota(); console.log('MAL:', e.message); try{ console.log(registro().split('\n').slice(-25).join('\n')); }catch(x){} if(consola.length) console.log('consola:', consola); process.exit(1); });
