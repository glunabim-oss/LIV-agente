'use strict';
/* El puente entre la pantalla y el agente.

   La cara (cara.js) solo dibuja y el oído (oido.js) solo escucha. Aquí se
   juntan con el servidor: se manda lo que dices, se va leyendo lo que pasa
   línea a línea, y se enseña y se dice según llega.

   Tres reglas:
   · Lo que LIV hace se ve, y lo que sale de tu PC se marca.
   · Un fallo se dice con su motivo. Quedarse muda es peor que fallar.
   · Lo que no se deshace no se hace sin que tú pulses. */
const $=id=>document.getElementById(id);
const llave=location.hash.slice(1)||sessionStorage.getItem('liv-llave')||'';
sessionStorage.setItem('liv-llave',llave);
history.replaceState(null,'',location.pathname);

const PULSO=1500, SILENCIOS=6;
let estado=null, viva=false, cerrada=false, etapa='reposo';
// Su voz: si está sonando, hasta cuándo sonó y lo que ha ido diciendo. Con el micrófono abierto hace falta
// para saber si lo que se oye es ella misma.
let vozFuera=false, vozHasta=-1e9, loDicho='';
const REBOTE=350;                 // lo que tarda en llegar al micrófono lo último que sonó
const ellaSuena=()=>vozFuera||performance.now()-vozHasta<REBOTE;
const recuerdaDicho=t=>{loDicho=(loDicho+t).slice(-2500)};
let callada=false;
let pista=Promise.resolve(), sonando=null, salida=null, avisoReloj=null;

// ───── Hablar con el servidor ─────────────────────
const {pide,dame,lee,alEchar}=LivRed.crea(llave);

// Un turno: lo que va pasando, hasta su `fin`. Si se corta antes, se pide el resto a LIV, que sigue trabajando.
const CORTADO='Se ha cortado la conexión con LIV. Miro por dónde iba…';
async function fluye(t,ruta,cuerpo,audio){
  t.ses.empieza();
  try{await lee(ruta,cuerpo,audio,{'X-Hilo':t.hilo,'X-Pedido':t.ses.pedido(),...(t.carpeta?{'X-Carpeta':t.carpeta}:{})},t.ses.recibe)}
  catch(e){if(e.dicho||cerrada)throw e}
  if(!t.ses.acabado())await reconecta(t);
}
async function reconecta(t){
  aviso(CORTADO,true);
  await t.ses.sigue();
  if($('aviso').textContent===CORTADO)aviso();
}

// Lo que ha fallado, sin el código entre corchetes: para decirlo dentro de otra frase.
const sinCodigo=e=>String((e&&e.message)||e).replace(/\s*\[[A-Z][A-Z0-9_]+\]$/,'');
const correoPuesto=()=>!!(estado&&estado.correo&&estado.correo.puesta);

// ───── Varios a la vez ─────────────────────
// Cada chat hace un turno cada vez; ella y varios chats, a la vez. Lo que lleva cada turno es suyo: `T` es el que está
// contando algo ahora mismo (cada línea se atiende entera antes que otra), y es null fuera de eso.
const CAMBIAN=new Set(['accion','mano','permiso','retira','parado','operacion','sigue','trabajo']);      // lo que mueve «Sesión actual»
const turnos=new Map();                                // de quién -> su turno. '' es ella, desde su pantalla o desde un panel
let T=null;
const deQuien=hilo=>esChat(hilo)||hilo==='nuevo'?hilo:'';
const ocupada=(hilo=hiloDeAqui())=>turnos.has(deQuien(hilo));      // si lo que se tiene delante está con algo
function nuevoTurno(hilo){
  const t={hilo,quien:deQuien(hilo),dicho:'',carpeta:hilo==='nuevo'?LivTrabajos.carpeta():'',parrafo:null,crudo:'',mano:null,mal:false,hizo:false,
    fotos:[],parando:false,entero:true,desde:performance.now(),paso:'',usd:0};
  t.ses=LivSesion.crea({dame:(ruta,cuerpo)=>dame(ruta,{...cuerpo,hilo:t.hilo}),pasa:ev=>{con(t,()=>pasa(ev));if(!repaso&&CAMBIAN.has(ev.t))LivAhora.pinta()}});
  return t;
}
const ultimos=new Map();                               // el último turno que se vio de cada uno
function con(t,hace){const fuera=T;T=t;try{return hace()}finally{T=fuera}}
// Lo que cuenta un turno que no se tiene delante se guarda en su sitio, sin mover nada: ni la ventana, ni a ella.
const lejos=()=>!!T&&T.quien!==deQuien(hiloDeAqui());
// Un turno resulta ser de otro: el chat que acaba de nacer.
function muda(t,hilo){
  const antes=t.quien;
  if(turnos.get(antes)===t)turnos.delete(antes);
  t.hilo=hilo;t.quien=deQuien(hilo);
  turnos.set(t.quien,t);
  if(antes!==t.quien){cola(t.quien).push(...cola(antes).splice(0))}
  cuantosVan();
}
// En la pestaña de «Trabajar», cuántos chats están trabajando ahora: se ve desde cualquier panel.
function cuantosVan(){
  const van=[...turnos.keys()].filter(Boolean).length, donde=typeof document.querySelector==='function'&&document.querySelector('.temas [data-escena="charla"]');
  if(!donde||!donde.dataset)return;
  if(van)donde.dataset.marcha=van;else delete donde.dataset.marcha;
  donde.title=van?(van===1?'Un trabajo en marcha':van+' trabajos en marcha a la vez'):'';
}
// Lo dicho que aún no se le ha pasado a Claude, a cada uno lo suyo.
const colas=new Map();
function cola(quien){if(!colas.has(quien))colas.set(quien,[]);return colas.get(quien)}
function sirve(quien){
  const dichos=cola(quien).splice(0);
  if(!dichos.length)return null;
  const texto=dichos.map(x=>x.texto).join('\n');
  return {texto,va:turno('turno',{texto},false,{hilo:esChat(quien)?quien:dichos[dichos.length-1].hilo})};
}
// Lo que se ve de quien se tiene delante: si trabaja, con el botón de pararlo.
let delante='';
function miraTurno(){
  const quien=deQuien(hiloDeAqui()), t=turnos.get(quien);
  $('parar').hidden=!t;$('parar').disabled=!!(t&&t.parando);
  if(quien===delante)return;
  delante=quien;
  LivTablero.orden(t?t.dicho:'');
  if(etapa==='respondiendo')return;
  if(t)pon('pensando');
  else if(etapa==='pensando'||etapa==='entendiendo')pon(viva&&oreja?'escuchando':'reposo');
}

// ───── Lo que se ve ─────────────────────
const CARA={escuchando:'oye',entendiendo:'piensa',pensando:'piensa',respondiendo:'habla',reposo:'espera'};
function enReposo(){
  if(cerrada)return 'cerrada';
  if(LivGraba.activa())return 'grabando la reunión';
  if(LivAtenta.despierta())return 'di «Oye LIV»';
  return 'LIV · Disponible';
}
// La tecla que la llama va aparte, bajo los botones: así lo que se lee junto a su cara es solo cómo está.
function pintaTecla(){
  const puesta=estado&&estado.tecla&&estado.tecla.puesta;
  $('atajoVoz').hidden=!puesta;
  $('atajoVoz').textContent=puesta?estado.tecla.dicha:'';
}
// Lo que se lee bajo la cara. Mientras habla, cómo callarla; y si ya se le bajó la voz, que te escucha.
function rotulo(nombre){
  if(nombre==='reposo')return enReposo();
  if(nombre==='pensando'&&callada&&ocupada()&&!LivGraba.activa())return 'callada · sigo con ello';
  return nombre==='respondiendo'?(LivVela.deMano()?'respondiendo · toca su cara y se calla':'respondiendo · Esc la calla'):nombre;
}
const LARGA=320, MUCHA=600;
const oyeNivel=v=>{LivCara.voz(v);LivTablero.micro(v)};
// Lo que LIV va diciendo, entero hasta aquí: por si su figura lo acompaña con un gesto (un saludo, un «no lo sé»).
const acompana=texto=>{if(typeof LivCara.dice==='function')LivCara.dice(String(texto||'').slice(0,120))};
// Lo que le has pedido que haga con su cuerpo («date la vuelta», «ponte de cuerpo entero»): primero cuánto se ve de ella
// y luego el gesto, que así se hace donde se va a ver. Junto a un panel está siempre en pequeño y de cara: para verla de
// medio cuerpo o entera hay que volver con ella; por un gesto solo, el panel se queda, salvo que a su lado sea tan chica que
// el gesto no se vería. Si no se ha podido ver, no se ha hecho: devuelve el paso ya como fallado, y así se lee en la
// pantalla y así se le cuenta a quien habla.
const SIN_FIGURA='ahora mismo solo se ve mi retrato, y el retrato no hace eso';
const COMO_TINTA='ahora me ves como tinta de luz, y así no hago gestos: pídeme que vuelva a ser yo';
const EN_CALMA='con los efectos de animación de Windows quitados, eso no lo hago';
const NO_CABE='en una ventana tan pequeña solo se me ve el rostro: agrándala';
function noPuede(){                 // por qué ha dicho que no: su figura, si está, lo dice en <body> (data-video, o data-encuadre)
  const ve=document.body.dataset||{};
  if(ve.vista==='tinta')return COMO_TINTA;
  if(!ve.encuadre&&ve.video===undefined)return SIN_FIGURA;
  return typeof matchMedia==='function'&&matchMedia('(prefers-reduced-motion: reduce)').matches?EN_CALMA:'aún estoy con lo que me has pedido antes';
}
// Lo que la hoja de estilos deja ver de ella ahora mismo: en una ventana pequeña dice «rostro», se elija lo que se elija.
function loQueCabe(){
  const lente=typeof document.querySelector==='function'&&document.querySelector('.lente');
  const dice=lente&&typeof getComputedStyle==='function'?String(getComputedStyle(lente).getPropertyValue('--toma')||'').trim():'';
  return dice;
}
function muevete(ev){
  if(!ev.ok||!(ev.gesto||ev.encuadre||ev.color))return ev;
  const hace=(cual,nombre)=>!nombre||(typeof LivCara[cual]==='function'&&!!LivCara[cual](nombre));
  const no=dice=>({...ev,ok:false,dice});
  const de=document.body.dataset||{}, antes=de.vista||de.encuadre, con_ella=LivEscenas.cual()==='ella';
  if(!hace('encuadre',ev.encuadre)||!hace('color',ev.color))return no(SIN_FIGURA);
  if(ev.encuadre&&ev.encuadre!=='rostro'&&ev.encuadre!=='varia'&&ev.encuadre!=='tinta'){
    if(!con_ella)LivEscenas.pon('ella');
    const cabe=loQueCabe();
    if(cabe&&cabe!==ev.encuadre){                                    // no cabe: ni se hace, ni se queda apuntado para otro día
      if(antes)LivCara.encuadre(antes);
      return no(NO_CABE);
    }
  } else if(ev.gesto&&typeof LivCara.cabe==='function'&&!LivCara.cabe(ev.gesto)){
    if(con_ella)return no(NO_CABE);
    if(typeof LivCara.puede==='function'&&!LivCara.puede(ev.gesto))return no(noPuede());      // el panel que se está mirando no se quita para decir luego que no
    LivEscenas.pon('ella');
  }
  return hace('gesto',ev.gesto)?ev:no(noPuede());
}
const QUIETA='atenta · sin gastar';      // nadie habla: el micrófono solo se mira en este PC
function pon(nombre){
  etapa=nombre;
  LivCara.estado(CARA[nombre]||'espera');
  if(nombre!=='escuchando'&&nombre!=='respondiendo')LivCara.voz(nombre==='reposo'?0:.14);
  $('estado').textContent=nombre==='escuchando'&&charla&&charla.duerme?QUIETA:rotulo(nombre);
  $('estado').classList.toggle('vivo',nombre!=='reposo');
  $('estado').classList.toggle('libre',nombre==='reposo'&&!cerrada&&!LivGraba.activa());
  $('mic').classList.toggle('oyendo',viva);
  document.body.classList.toggle('suena',nombre==='respondiendo');
  document.body.classList.toggle('activa',nombre!=='reposo');
  lecturas();
}
// Lo que LIV escribe para su voz —una risa [chuckles], un tono [warmly]— se oye, no se lee:
// en la pantalla y en lo que se apunta, solo las palabras. Un enlace [así](…) no es una indicación.
const INDICACION=/\[[A-Za-z][A-Za-z ]{0,28}[A-Za-z]\](?!\()[ \t]?/g;
const sinMarcas=t=>String(t==null?'':t).replace(INDICACION,'').replace(/[ \t]{2,}/g,' ').trim();
// Hilos que no se mezclan. «liv»: lo que se charla con ella, en su pantalla. `t_…`: cada chat de «Trabajar», que se
// ve cuando está abierto («nuevo» mientras LIV le pone nombre). «trabajo»: lo pedido desde otras pestañas, los pagos y los
// pedidos. Un permiso que no es de un chat, la clave o un aviso se ven estés donde estés.
const esChat=hilo=>/^t_/.test(hilo||'');
function hiloDeAqui(){
  const donde=LivEscenas.cual(), abierto=LivTrabajos.abierto();
  return donde==='ella'?'liv':donde!=='charla'||abierto==='otras'?'trabajo':abierto||'nuevo';
}
function deHilo(pieza,hilo){pieza.hilo=hilo;if(pieza.dataset)pieza.dataset.hilo=hilo;return pieza}
// Lo de un chat que no es el abierto espera aparte: así no estorba, y sigue vivo.
const sitioDe=hilo=>$(esChat(hilo)&&hilo!==LivTrabajos.abierto()?'fondo':'hablado');
const esPermiso=k=>/^permiso/.test(k.className);
// Se abre un chat (`x`: lo guardado de él), las otras pestañas o la página de empezar: sale lo del anterior y entra lo suyo.
function cambiaChat(id,x){
  const hilo=$('hablado'), fondo=$('fondo');
  LivInforme.fuera();                                  // el suyo, si lo tiene, llega al pedir su lado
  for(const k of [...hilo.children])if(esChat(k.hilo)&&(k.hilo!==id||x)){
    k.remove();
    if(turnos.has(k.hilo)||esPermiso(k))fondo.append(k);
  }
  if(x){
    if(!turnos.has(id))limpiaFondo(id);
    repite(id,x);                                      // y detrás, lo del turno que tenga en marcha
    if(turnos.has(id))turnos.get(id).entero=true;
  }
  for(const k of [...fondo.children])if(k.hilo===id){k.remove();hilo.append(k)}
  miraHilos();
  miraTurno();
  LivAhora.pinta();
  hilo.scrollTop=hilo.scrollHeight;
}
const gastados=new Map();                              // de cada chat, lo que costó lo último y con qué se pensó
function limpiaFondo(id){for(const k of [...$('fondo').children])if(k.hilo===id&&!esPermiso(k))k.remove()}
// Lo guardado de un chat, vuelto a ver: sin voz, sin mover nada y sin tocar el turno que haya en marcha.
function repite(id,x){
  const antes=repaso, cuerpo=document.body.classList, como=['lee','mucha'].map(c=>cuerpo.contains(c));
  repaso=true;
  try{
    if(x.antes){
      const b=document.createElement('button');
      b.type='button';b.className='tr-liso tr-antes';b.textContent='Ver lo anterior ('+x.antes+')';
      b.onclick=()=>LivTrabajos.abre(id,true);
      $('hablado').append(deHilo(b,id));
    }
    const va=turnos.has(id)?turnos.get(id).ses.cual():'';      // ha podido acabar mientras se pedía: ese ya se está contando aquí
    for(const t of (x.turnos||[]).filter(t=>!va||t.turno!==va))con({...nuevoTurno(id)},()=>{
      if(t.dicho)di(t.dicho,'pides');
      for(const ev of t.eventos)pasa(ev);
    });
  }finally{repaso=antes;['lee','mucha'].forEach((c,i)=>cuerpo.toggle(c,como[i]))}
  for(const m of x.maquetas||[])ensenaMaqueta(m,true);
}
const quitados=new Set();                              // los modelos que ya has quitado de delante
// Lo de otras pestañas: se abre en «Trabajar», en su sitio de la lista.
// La tarjeta que se va a ver puede no estar puesta todavía: mientras se va, el sitio cuenta como ocupado. Si no, se cerraba vacío.
let yendo=0;
async function verOtras(){
  yendo++;
  try{LivTrabajos.otras(true);await LivTrabajos.abre('otras');LivEscenas.pon('charla')}finally{yendo--}
}
async function verHilo(hilo){
  if(hilo==='liv')LivEscenas.pon('ella');
  else if(!esChat(hilo))await verOtras();
  else{if(LivTrabajos.abierto()!==hilo)await LivTrabajos.abre(hilo);LivEscenas.pon('charla')}
}
const hayDe=hilo=>[...$('hablado').children].some(k=>k.hilo===hilo);
function miraHilos(){
  const aqui=hiloDeAqui(), todos=[...$('hablado').children];
  document.body.classList.toggle('hablando',todos.some(k=>!k.hilo||k.hilo===aqui));
  LivTrabajos.otras(yendo>0||todos.some(k=>k.hilo==='trabajo'));
}
// Lo del turno que cuenta algo cambia de hilo, desde tu petición.
function pasaA(nuevo){
  const suyas=piezas(T.hilo), desde=suyas.map(k=>/^pides/.test(k.className)).lastIndexOf(true);
  if(repaso)T.hilo=nuevo;else muda(T,nuevo);
  for(const k of suyas.slice(Math.max(0,desde))){
    deHilo(k,nuevo);
    if(k.parentNode!==sitioDe(nuevo)){k.remove();sitioDe(nuevo).append(k)}
  }
  miraHilos();
}
// Lo que hay de un hilo, en orden.
const piezas=hilo=>[...sitioDe(hilo).children].filter(k=>k.hilo===hilo);
const loPedido=hilo=>piezas(hilo).filter(k=>k.className==='pides').pop();
// LIV le ha dado su propio chat a lo que haces: lo que empieza en «Trabajar», o lo que empezó hablando con ella y era trabajo.
function naceChat(chat){
  // Si mientras tanto te has ido a otra cosa, nace aparte y no te quita lo que miras.
  if(lejos()){pasaA(chat.id);LivTrabajos.trae();return}
  for(const k of [...$('hablado').children])if(esChat(k.hilo)){k.remove();if(turnos.has(k.hilo)||esPermiso(k))$('fondo').append(k)}
  LivTrabajos.nace(chat);
  pasaA(chat.id);
  delante=chat.id;
  LivAhora.pinta();
}
// Trabajo que no ha podido tener su chat (el disco no deja guardarlo): se ve en «Trabajar» igual.
function esTrabajo(){
  const t=T||turnos.get('');
  if(!t||t.hilo==='trabajo'||esChat(t.hilo))return;
  con(t,()=>{pasaA('trabajo');if(!lejos())LivTrabajos.abre('otras')});
}
function di(texto,clase='dice'){
  const p=document.createElement(clase==='dice'?'div':'p');
  p.className=clase;
  if(clase==='dice')LivFormato.pinta(p,texto);else p.textContent=texto;
  // En la página de empezar no hay conversación: lo que LIV cuente por su cuenta se avisa y queda con lo de otras pestañas.
  let suyo=T?T.hilo:hiloDeAqui();
  if(suyo==='nuevo'&&!T&&!ocupada()&&clase!=='pides'){suyo='trabajo';if(clase==='dice'&&texto)aviso(texto)}
  const hilo=sitioDe(suyo);
  hilo.append(deHilo(p,suyo));
  if(repaso)return p;
  miraHilos();
  while(hilo.childElementCount>TOPE)hilo.firstElementChild.remove();
  if(lejos())return p;
  hilo.scrollTop=hilo.scrollHeight;
  if(clase==='pides')LivTablero.orden(texto);
  if(clase==='dice')acompana(texto);
  return p;
}
// El antes y el después de un cambio en un plano, debajo de su línea.
function cuelgaPlano(cual){
  const hilo=sitioDe(T.hilo);
  hilo.append(deHilo(LivCompara.pieza(cual),T.hilo));
  if(!repaso&&!lejos())hilo.scrollTop=hilo.scrollHeight;
}
const TOPE=400;                                        // piezas a la vista; lo de antes de un chat sigue guardado
let avisoDe='';              // si el aviso solo decía que hay algo en otra pantalla: al llegar a ella, sobra
function aviso(msg='',fijo=false,botones=[],llano=false){
  avisoDe='';
  clearTimeout(avisoReloj);
  if(LivAjustes.abierta())LivAjustes.dice(msg);                 // con la hoja de ajustes delante, el aviso de detrás no se vería
  $('aviso').hidden=!msg;
  $('aviso').textContent=msg;
  $('aviso').classList.toggle('calmado',llano);     // algo que ha llegado, no algo que va mal
  // Un aviso puede ofrecer algo: entonces lleva sus botones.
  for(const b of msg?botones:[]){
    const boton=document.createElement('button');
    boton.type='button';boton.textContent=b.texto;boton.onclick=b.hace;
    $('aviso').append(' ',boton);
  }
  if(msg&&!fijo)avisoReloj=setTimeout(()=>aviso(),12000);
}
const fallo=e=>aviso((e&&e.message)||String(e),true);
const ensena=filas=>{LivCara.lecturas(filas);LivTablero.sentidos(filas)};
function lecturas(){
  if(!estado)return;
  pintaTecla();
  let nombre=(estado.modelos.find(m=>m.id===estado.modelo)||{}).nombre||estado.modelo;
  // En «Auto» se dice con cuáles: el que conversa y el que se consulta para lo difícil.
  if(estado.modelo==='auto'&&estado.cerebros)nombre='Auto · '+estado.cerebros.charla+' y '+estado.cerebros.fondo;
  ensena([
    {t:'cerebro',v:nombre},
    {t:'oído',v:esFluida()&&!sinEscucha?'ElevenLabs · en directo, se puede interrumpir':estado.modo!=='local'?'en línea':(NOMBRE_OIDO[estado.oido.cual]||'—')+donde(estado.oido.donde)},
    {t:'voz',v:proActiva()?estado.voz_pro.nombre+' · ElevenLabs'
      :vozMiaPuesta()?(estado.voz.viva?'natural, la mía'+donde(estado.voz.donde)
        :estado.voz.porque?(vozDicha()||'en línea')
        // Tras un rato callada suelta la gráfica: vuelve a cargar al hablarle.
        :estado.voz.reposo?'natural, la mía · en reposo':'natural, la mía · cargando')
      :estado.modo!=='local'?(vozDicha()||'en línea'):estado.voz.instalada?'natural'+donde(estado.voz.donde):'de Windows'},
    {t:'internet',v:estado.internet?'sí':'no'},
    ...extras(),
    ...(estado.equipo?[{t:'equipo',v:estado.equipo.texto,cpu:estado.equipo.cpu,grafica:estado.equipo.grafica}]:[]),
  ]);
}
// Lo que se le ha añadido: habilidades y conectores (MCP). Solo si hay.
function extras(){
  const mas=[], con=estado.conectores||[], listos=con.filter(c=>c.estado==='listo');
  if((estado.habilidades||[]).length)mas.push({t:'habilidades',v:String(estado.habilidades.length)});
  // Lo hablado otros días, que guarda en este PC y puede buscar.
  if(estado.diario&&estado.diario.turnos)mas.push({t:'recuerda',v:'lo hablado desde el '+estado.diario.desde});
  if(con.length)mas.push({t:'conectores',v:listos.length+' de '+con.length+' · '
    +listos.reduce((n,c)=>n+c.herramientas,0)+' herramientas'});
  return mas;
}
// Escuchando en línea, pero hablando con la voz de este PC: la persona lo ha
// pedido y la voz está instalada. La gráfica carga solo con la voz.
const esFluida=()=>!!(estado&&estado.modo==='fluida'&&estado.fluida);
const proActiva=()=>!!(estado&&estado.voz_pro&&estado.voz_pro.activa);      // la voz de pago, puesta y elegida
const vozMiaPuesta=()=>!!(estado&&estado.modo==='linea'&&estado.voz_pc&&estado.voz.instalada);
const NOMBRE_OIDO={small:'pequeño',medium:'mediano','large-v3':'grande'};
const donde=d=>d==='cuda'?' · gráfica':d==='cpu'?' · procesador':'';
const seg=s=>s.toFixed(1).replace('.',',')+' s';
function pintaTrabajo(){$('vozTrabajo').value=(estado&&estado.cuando_habla)||'consulta'}
// Cuánto tardó cada parte del turno. «Va lento» sin esto no dice dónde.
// Lo que pone ElevenLabs en su página de precios (elevenlabs.io/pricing/api): cada letra dicha, con los modelos que usa
// LIV, y cada segundo de micrófono abierto con su oído en directo.
const VOZ_USD=0.04/1000, MICRO_USD=0.22/3600;
const dinero=(usd,cifras)=>usd.toFixed(cifras).replace('.',',')+' $';
function tiempos(ev){
  const t=ev.tiempos;
  if(!t)return;
  const partes=[];
  if(t.audio)partes.push('te escuché '+seg(t.audio));
  if(t.oido)partes.push('entenderte '+seg(t.oido));
  if(t.piensa!=null)partes.push('pensar '+seg(t.piensa));
  if(t.escribe!=null)partes.push('escribir '+seg(t.escribe));
  // En línea y sin voz profesional habla la ventana: eso no es un fallo.
  if(t.muda&&(proActiva()||estado.modo==='local'||vozMiaPuesta()))
    partes.push(proActiva()?'voz profesional: falló'
      // Cargar no es fallar: mientras carga, habla la del navegador.
      :vozMiaPuesta()&&!estado.voz.viva&&!estado.voz.porque?'mi voz del PC: aún cargando':'voz natural: falló');
  else if(t.voz!=null)partes.push('voz '+seg(t.voz));
  partes.push('total '+seg(t.total));
  // Lo de Claude, con su nombre: con qué modelo, lo que ha costado, y lo leído y escrito. Tras un permiso, también
  // lo que suma la tarea entera.
  if(ev.usd)partes.push('Claude'+(ev.con?' '+ev.con:'')+' '+dinero(ev.usd,3)+(ev.tokens?' ('+ev.tokens.toLocaleString('es')+' tokens)':''));
  if(t.letras)partes.push('ElevenLabs '+dinero(t.letras*VOZ_USD,3)+' ('+t.letras+' letras)');
  if(ev.usd&&ev.tarea>ev.usd+.0005)partes.push('Claude en la tarea entera '+dinero(ev.tarea,3));
  di(partes.join(' · '),'hace').classList.add('tiempos');
  LivTablero.tiempos(partes);
}
// La voz de LIV (la que trae puesta) no ha servido con esta cuenta y hablo con otra: se dice
// una vez, cuando pasa. Después queda escrito en la caja de la voz.
let casaFuera=null;
function miraCasa(){
  const pro=(estado&&estado.voz_pro)||{}, fuera=(pro.casa&&pro.casa.fuera)||'';
  if(casaFuera!==null&&fuera&&fuera!==casaFuera)
    di('No he podido usar la voz de LIV ('+pro.casa.nombre+') con tu cuenta de ElevenLabs, y hablo con '+pro.nombre
      +'. Motivo: '+fuera+' La puedes volver a elegir en «Voz y oído».','hace');
  casaFuera=fuera;
}
// Lo que hace a LIV lenta o sorda sin que nada falle: se dice, una vez.
let avisado='';
function lentitud(){
  let msg='';
  // La voz profesional no ha hablado: se dice por qué, con las palabras del servicio.
  if(estado.voz_pro&&estado.voz_pro.porque){
    msg='La voz profesional ha fallado y he hablado con la otra. Motivo: '+estado.voz_pro.porque;
    if(msg!==avisado){avisado=msg;aviso(msg,true)}
    return;
  }
  if(estado.modo!=='local'){
    if(instalando()){sigueInstalacion();return}
    // En línea nada corre en este PC, salvo la voz si la persona la ha pedido.
    // Aparte de eso, lo único que puede estar roto es un conector.
    const cae=(estado.conectores||[]).find(c=>c.estado==='fallo');
    if(vozMiaPuesta()&&estado.voz.porque)
      msg='Mi voz de este PC ha fallado y he hablado con la del navegador. Motivo: '+estado.voz.porque;
    else if(vozMiaPuesta()&&estado.voz.viva&&estado.voz.justa)
      msg='La gráfica se ha quedado casi llena con mi voz cargada'+(estado.voz.sitio?' ('+estado.voz.sitio[0]+' MB libres de '+estado.voz.sitio[1]+')':'')
        +': irá a tirones. Cierra lo que la esté usando, o usa la voz del navegador (botón «voz»).';
    else if(vozMiaPuesta()&&estado.voz.viva&&estado.voz.donde==='cpu')
      msg='Mi voz de este PC está funcionando con el procesador y no con la gráfica: cada frase tarda mucho. Usa la del navegador (botón «voz»), o cierra LIV y ejecuta PREPARAR_VOZ.cmd.';
    else if(vozMiaPuesta()&&cargaVoz()&&!esperando){esperaVoz();return}   // ha vuelto a cargar tras el reposo
    else if(cae)msg='El conector «'+cae.nombre+'» no ha arrancado ('+cae.porque+'). El error del programa está en la ventana negra de LIV. El resto funciona.';
    if(msg&&msg!==avisado){avisado=msg;aviso(msg,true)}
    return;
  }
  // La voz natural está instalada y no ha hablado: se dice por qué, con sus palabras.
  // Esto se repite cada vez que pasa: es lo que hay que ver para arreglarlo.
  if(estado.voz.instalada&&estado.voz.porque){
    aviso('La voz natural ha fallado y he hablado con la de Windows. Motivo: '+estado.voz.porque,true);
    return;
  }
  const roto=(estado.conectores||[]).find(c=>c.estado==='fallo');
  // Lo que este PC podría usar y no está usando. Qué puede lo dice el plan del
  // equipo: en un PC sin tarjeta NVIDIA, ir con el procesador no es un fallo.
  const eq=estado.equipo||{plan:{},falta:[]}, puede=eq.plan.donde==='cuda';
  if(instalando()){sigueInstalacion();return}
  // Solo falta la voz natural: son 9 GB, así que se ofrece en vez de bajarla sin preguntar.
  if(!roto&&estado.oido.listo&&eq.falta.length===1&&eq.falta[0]==='la voz natural'){
    if(avisado!=='voz'){
      avisado='voz';
      aviso('Este PC puede con la voz natural, que suena como una persona en vez de como la de Windows. Son unos 9 GB y tarda un buen rato.',true,
        [{texto:'instalarla',hace:ponVoz},{texto:'ahora no',hace:()=>aviso()}]);
    }
    return;
  }
  if(roto)
    msg='El conector «'+roto.nombre+'» no ha arrancado ('+roto.porque+'). El error del programa está en la ventana negra de LIV. El resto funciona.';
  else if(eq.falta.length&&estado.oido.listo)
    msg='Este PC puede con más: '+eq.plan.frase+'. Falta instalar '+lista(eq.falta)+'. Cierra LIV y ejecuta PREPARAR_VOZ.cmd: reconoce el equipo e instala solo eso.';
  else if(estado.voz.instalada&&estado.voz.donde==='cpu')
    msg=puede?'La voz natural está funcionando con el procesador y no con la gráfica: cada frase tarda mucho. Cierra LIV y ejecuta ACTIVAR_VOZ_NATURAL.cmd.'
      :'La voz natural está funcionando con el procesador, porque este PC no tiene una tarjeta NVIDIA: cada frase tarda mucho.';
  else if(estado.oido.listo&&estado.oido.donde==='cpu'&&puede)
    msg='El oído no está usando la gráfica de este PC y tarda en entenderte. Cierra LIV y ejecuta ACTIVAR_GRAFICA.cmd; si sigue igual, actualiza el controlador de NVIDIA.';
  if(msg&&msg!==avisado){avisado=msg;aviso(msg,true)}
}
const lista=cosas=>cosas.length>1?cosas.slice(0,-1).join(', ')+' y '+cosas.at(-1):cosas[0];
function pintaEstado(){
  if(estado.nube)document.body.dataset.nube='';      // en el servidor no hay carpetas ni programas: sus pestañas sobran
  miraCasa();
  pintaTrabajo();
  const lista=$('modelo');
  if(!lista.childElementCount)for(const m of estado.modelos){
    const o=document.createElement('option');
    o.value=m.id;o.textContent=m.nombre;
    lista.append(o);
  }
  lista.value=estado.modelo;
  gasto(estado.gasto.usd);
  $('pie').textContent=esFluida()?'tu voz y lo que digo pasan por ElevenLabs · a Claude, que piensa y trabaja, va el texto y lo marcado con ↗'
    :(estado.modo==='linea'?'tu voz pasa por el servicio de voz del navegador':'tu voz no sale de este PC')
    +(proActiva()?' · lo que digo pasa por ElevenLabs':vozMiaPuesta()?' · lo que digo se genera en este PC':'')
    +' · a Claude va el texto, y lo marcado con ↗';
  LivAjustes.llave();
  if(estado.clave&&!estado.modo)LivVoces.pide();
  // Lo que impide funcionar se dice al abrir, no al primer intento.
  if(!estado.paquete)aviso('Falta el paquete de Claude. Cierra LIV y vuelve a abrirla (su icono, o INICIAR_LIV.cmd) con internet: lo instala solo.',true);
  else if(esFluida()){
    if(!estado.fluida.clave)aviso('Para la conversación fluida falta tu clave de ElevenLabs. Pulsa «voz» y ponla en «voz profesional».',true);
  }
  else if(estado.modo!=='local'){
    if(estado.modo==='linea'&&!LivOido.dictable)
      aviso('Este navegador no trae reconocimiento de voz en línea: puedes escribirme'+(estado.nube?'.':', o elegir «en este PC» con el botón «voz».'),true);
  }
  else if(instalando())sigueInstalacion();
  else if(estado.instalando&&estado.instalando.error)aviso(estado.instalando.error+REINTENTA,true);
  else if(!estado.oido.listo)aviso('Para hablarme falta instalar el oído: de momento puedes escribirme. Cierra LIV y ejecuta PREPARAR_VOZ.cmd: reconoce este PC e instala lo que le va bien.');
  lecturas();
  consumoVoz();
}
// Lo gastado en Claude este mes: la cifra, en su lectura de abajo (y en el panel de tu PC).
const gasto=usd=>{$('gasto').textContent=(usd||0).toFixed(2).replace('.',',');$('gastoBreve').textContent=$('gasto').textContent+' $';LivTablero.mes({claude:usd||0})};

// ───── Lo gastado en ElevenLabs ─────────────────────
// La cuenta la lleva ElevenLabs y va en créditos, no en dinero: de la misma bolsa
// salen la voz profesional y la conversación fluida. Aquí se enseña tal cual la da.
const miles=n=>String(Math.round(n||0)).replace(/\B(?=(\d{3})+(?!\d))/g,'.');
const dura=s=>s<60?s+' s':Math.floor(s/60)+' min'+(s%60?' '+String(s%60).padStart(2,'0')+' s':'');
function consumoDicho(c){
  const partes=[miles(c.usados)+(c.tope?' de '+miles(c.tope):'')+' créditos en este periodo'
    +(c.tope?' ('+Math.round(100*c.usados/c.tope)+' %)':'')];
  if(c.vuelve)partes.push('se renuevan el '+new Date(c.vuelve*1000).toLocaleDateString('es-ES',{day:'numeric',month:'long'}));
  if(c.plan)partes.push('plan '+c.plan);
  if(c.de_mas)partes.push('y '+c.de_mas.toFixed(2).replace('.',',')+' '+(c.moneda||'usd').toUpperCase()+' por encima del plan');
  return partes.join(' · ');
}
let consumoVisto=null, consumoFallo='';
// Su lectura, abajo y a un lado: lo usado, de cuánto, la barra, lo que queda y cuándo se renueva.
// Sin dato (la clave no deja verlo, o no hay red) se dice, y el motivo queda al pasar el ratón.
function pintaConsumo(c){
  const caja=$('indVoz'), barra=$('vozBarra'), lleno=!!c&&c.tope>0&&c.usados>=c.tope;
  const breve=$('vozBreve');
  breve.hidden=!c;
  breve.textContent=!c?'':c.tope?'Voz: '+(lleno?'agotada':'queda '+Math.max(1,Math.round(100*(1-c.usados/c.tope)))+' %'):'Voz: '+miles(c.usados);
  breve.className=c&&c.tope&&c.usados>=c.tope*.9?'falta':'';
  $('vozCreditos').textContent=c?miles(c.usados):'—';
  $('vozTope').textContent=c&&c.tope?'de '+miles(c.tope):'';
  barra.hidden=!(c&&c.tope);
  barra.style.setProperty('--w',(c&&c.tope?Math.min(100,100*c.usados/c.tope):0).toFixed(1)+'%');
  $('vozResto').textContent=!c?'sin dato':!c.tope?'créditos en este periodo'
    :lleno?'créditos agotados'+(c.de_mas?' · '+c.de_mas.toFixed(2).replace('.',',')+' '+(c.moneda||'usd').toUpperCase()+' de más':'')
    :'quedan '+miles(c.tope-c.usados)+' créditos';
  $('vozVuelve').textContent=c&&c.vuelve?'se renuevan el '+new Date(c.vuelve*1000).toLocaleDateString('es-ES',{day:'numeric',month:'short'}):'';
  // Cuando queda poco se nota antes de que se corte a media frase.
  caja.classList.toggle('cae',!!c&&c.tope>0&&c.usados>=c.tope*.9);
  caja.title=c?'Lo que ElevenLabs cuenta que llevas gastado: '+consumoDicho(c)+'. De ahí salen la voz profesional y la conversación fluida.':consumoFallo;
  caja.hidden=false;
}
async function consumoVoz(fresco){
  if(!(estado&&estado.voz_pro&&estado.voz_pro.clave)){$('indVoz').hidden=true;$('vozBreve').hidden=true;consumoVisto=null;consumoFallo='';LivTablero.mes({voz:null});return null}
  try{
    const c=await dame('voz_consumo',fresco?{fresco:true}:{});
    consumoVisto=c;consumoFallo='';
    pintaConsumo(c);
    LivTablero.mes({voz:c});
  }catch(e){
    consumoVisto=null;consumoFallo=(e&&e.message)||String(e);
    pintaConsumo(null);
    LivTablero.mes({voz:null});
  }
  return consumoVisto;
}

// ───── Lo que LIV se instala sola ─────────────────────
// Al abrirse en un PC nuevo instala el oído sin que nadie abra nada. Aquí se ve
// que lo está haciendo, por dónde va, y cuándo acaba: entonces ya se le puede hablar.
const REINTENTA=' Para reintentarlo, cierra LIV y vuelve a abrirla. Mientras, puedes escribirme.';
const instalando=()=>!!(estado&&estado.instalando&&estado.instalando.activa);
let siguiendo=false;
async function sigueInstalacion(cada=2000){
  if(siguiendo)return;
  siguiendo=true;
  while(instalando()){
    const i=estado.instalando;
    aviso('Estoy instalando '+i.que+' para este PC. Tarda unos minutos y no hay que hacer nada: mientras, puedes escribirme.'
      +(i.minutos>=1?' · van '+Math.round(i.minutos)+' min':'')+(i.linea?' · '+i.linea:''),true);
    await new Promise(r=>setTimeout(r,cada));
    try{estado=await dame('estado')}catch(e){break}
  }
  siguiendo=false;
  const i=estado.instalando||{};
  if(i.error)aviso(i.error+REINTENTA,true);
  else{
    aviso();
    if(i.acabo)di('He instalado '+i.acabo+'.'+(estado.oido.listo?' Ya puedes hablarme.':''),'hace');
  }
  avisado='';
  lecturas();
  if(!i.error){lentitud();if(cargaVoz())esperaVoz()}
}
async function ponVoz(){
  try{estado=await dame('instala',{voz:true})}catch(e){fallo(e);return}
  if(instalando())sigueInstalacion();else aviso();
}

// ───── Los ajustes que son un formulario ─────────────────────
// Se abren en su hoja, encima de lo que se esté mirando. Solo cuando LIV los necesita para seguir (la primera
// vez, o porque Claude ha rechazado la clave) salen en la conversación, que es donde se está hablando de ello.
// Quien reconoce «Oye LIV»: en la app de Android, ella; en un navegador que mira al servidor, nadie; en el PC, LIV.
const orejaSuya=()=>LivAtenta.deApp?LivAtenta.deApp.estado():estado.nube?{hay:false,puesto:false}:estado.oye;
const AJUSTES={correo:()=>LivBuzon.pide(),voz:()=>LivVoces.pide(),clave:()=>LivAjustes.llave('Cambiar la clave de Claude.'),
  iniciativa:()=>LivParte.ajustes({pide:datos=>dame('iniciativa',datos),pon:LivAjustes.pon,ensena:d=>{
    LivAjustes.cierra();LivEscenas.pon('ella');
    if(d.ver)cuentaSola({resumen:d.ver,texto:'',callada:true});else di(d.dicho,'dice');
  }}),
  oye:()=>LivAtenta.ajustes({pide:async datos=>estado.oye=LivAtenta.deApp?LivAtenta.deApp.pon(datos):await dame('oye',datos),pon:LivAjustes.pon,estado:orejaSuya()}),
  aprende:()=>LivAprende.ajustes({pide:datos=>dame('aprende',datos),pon:LivAjustes.pon}),
  gasto:()=>LivGasto.ajustes({pide:datos=>dame('topes',datos),pon:LivAjustes.pon}),
  cobros:()=>LivCobro.ajustes({pide:datos=>dame('cobros',datos),pon:LivAjustes.pon}),
  pedidos:()=>LivPedido.ajustes({pide:datos=>dame('pedidos',datos),pon:LivAjustes.pon}),
  pestillo:()=>LivPestillo.ajustes({pide:datos=>dame('pestillo',datos),pon:LivAjustes.pon,ocupada:()=>!!LivGraba.activa()}),
  nube:()=>LivNube.ajustes({pide:async datos=>{const d=await dame('nube',datos);if('enlace' in d)estado.enlace=d.enlace;return d},pon:LivAjustes.pon,fuera:()=>location.replace('/')}),
  programa:()=>LivPrograma.pinta({pide:datos=>dame('programa',datos),pon:LivAjustes.pon,reinicia:seReinicia})};
// El resumen del día o un aviso: una tarjeta en la conversación, que se va cuando la persona la da por vista.
// En otro panel la conversación no se ve: entonces lo dice la tira de abajo, con el paso para verla.
function cuentaSola(x){
  const hilo=$('hablado');
  const manos={ve:va=>{aviso();LivEscenas.paso({ok:true,pedido:true,...va})},ajusta:()=>LivAjustes.abre('iniciativa'),pide:datos=>dame('iniciativa',datos),
    quita:()=>{pieza.remove();aviso();miraHilos()}};
  const pieza=x.resumen?LivParte.resumen(x.resumen,manos):LivParte.ojo(x,manos);
  if(x.resumen)for(const vieja of hilo.querySelectorAll('.pa'))vieja.remove();
  hilo.append(pieza);
  miraHilos();
  hilo.scrollTop=LivEscenas.cual()==='charla'?hilo.scrollHeight:0;      // sola en la pantalla, se empieza a leer por arriba
  if(x.callada)return;
  if(LivEscenas.cual()!=='ella'&&LivEscenas.cual()!=='charla')
    aviso(x.resumen?'Tu resumen de hoy está listo.':x.texto,true,[{texto:'Ver',hace:()=>{aviso();LivEscenas.pon('ella')}}]);
  LivParte.fuera(x.resumen?'Tu resumen de hoy está listo.':x.texto);
  if(!ocupada())anuncia(x.texto);
}
// Lo que se ha pedido cobrar y sigue sin constar pagado. El recordatorio se abre escrito a medias en el correo: lo envía la persona.
const recuerdaPago=async k=>{LivEscenas.escribe(LivCarta.a_medias()?{para:' '}:await dame('porcobrar',{hace:'correo',k}));await LivAdjuntos.mira()};
function cuentaPorCobrar(x){
  const hilo=$('hablado');
  for(const vieja of [...hilo.children])if(vieja.porcobrar)vieja.remove();
  const pieza=LivCuenta.aviso(x,{pide:datos=>dame('porcobrar',datos),correo:recuerdaPago,ajusta:()=>LivAjustes.abre('iniciativa'),
    ve:r=>{aviso();LivEscenas.paso({ok:true,pedido:true,tema:'proyectos',...(r.obra?{proyecto_n:r.obra,hoja:'finanzas'}:{})})},quita:()=>{pieza.remove();aviso();miraHilos()}});
  pieza.porcobrar=true;
  hilo.append(pieza);
  miraHilos();
  alaVista(hilo,pieza);
  if(LivEscenas.cual()!=='ella'&&LivEscenas.cual()!=='charla')aviso(x.texto,true,[{texto:'Ver',hace:()=>{aviso();LivEscenas.pon('ella')}},{texto:'Luego',hace:()=>aviso()}],true);
  LivParte.fuera(x.texto);
}
// Una tarjeta se empieza a leer por su principio, haya lo que haya encima.
const alaVista=(hilo,pieza)=>{hilo.scrollTop=Math.max(0,pieza.offsetTop-hilo.offsetTop-6)};
// Un pago que ha llegado, por correo o en una captura: su tarjeta. Si ya está a la vista, se pone al día en vez de salir otra.
function ensenaCobro(c,texto){
  const hilo=$('hablado'), vieja=[...hilo.children].find(k=>k.cobro===c.id);
  if(vieja)vieja.pon(c);
  else{
    const pieza=LivCobro.tarjeta(c,{pide:datos=>dame('cobros',datos),ve:va=>{aviso();LivEscenas.paso({ok:true,pedido:true,...va})},
      quita:()=>{pieza.remove();aviso();miraHilos()}});
    hilo.append(deHilo(pieza,'trabajo'));
    miraHilos();
    alaVista(hilo,pieza);
  }
  if(!texto)return;
  if(!seVe('trabajo')){aviso(texto,true,[{texto:'Ver en «Trabajar»',hace:()=>{aviso();verOtras()}}]);avisoDe='trabajo'}
  LivParte.fuera(texto);
  if(!ocupada())anuncia(texto);
}
// Desde el panel de correo: preparar el que está abierto, o volver a uno que esperaba.
async function cobroDeCorreo(datos){
  try{const c=await dame('cobros',datos);await verOtras();ensenaCobro(c)}
  catch(e){aviso(sinCodigo(e),true)}
}
// Una respuesta que LIV deja escrita a un correo que ya llegó. Si hay otra a medias, no se le mete: la hoja lo dice.
async function contestaCon(datos){
  if(LivCarta.a_medias()){aviso();LivEscenas.escribe({para:' '});return}
  const x=await dame('pedidos',datos);
  aviso();
  // Si aquel correo ya no está donde estaba, sale como uno nuevo a la misma persona y desde la misma cuenta.
  if(await LivEscenas.responde(x)===false)LivEscenas.escribe({para:x.para,asunto:x.asunto,texto:x.texto,cuenta:x.cuenta,dice:'No encuentro aquel correo en el buzón: esta respuesta sale como uno nuevo. '+(x.dice||'')});
  await LivAdjuntos.mira();
}
// Lo que contestó y nadie le ha respondido. Callado, sin gastar voz, como lo que falta por cobrar.
function cuentaSinContestar(x){
  const hilo=$('hablado');
  for(const vieja of [...hilo.children])if(vieja.sincontestar)vieja.remove();
  const pieza=LivPedido.espera(x,{pide:datos=>dame('pedidos',datos),correo:r=>contestaCon({que:'espera_correo',id:r.k}),ajusta:()=>LivAjustes.abre('iniciativa'),
    ve:r=>{aviso();LivEscenas.paso({ok:true,pedido:true,tema:'correo',correo:{abre:r.n,carpeta:r.carpeta}})},quita:()=>{pieza.remove();aviso();miraHilos()}});
  pieza.sincontestar=true;
  hilo.append(pieza);
  miraHilos();
  alaVista(hilo,pieza);
  if(LivEscenas.cual()!=='ella'&&LivEscenas.cual()!=='charla')aviso(x.texto,true,[{texto:'Ver',hace:()=>{aviso();LivEscenas.pon('ella')}},{texto:'Luego',hace:()=>aviso()}],true);
  LivParte.fuera(x.texto);
}
// Observaciones o una solicitud de presupuesto. Llegan varias al día: el aviso es una línea callada, sin gastar voz,
// y la tarjeta sale cuando se pide.
function ensenaPedido(p){
  const hilo=$('hablado'), vieja=[...hilo.children].find(k=>k.pedido===p.id);
  verOtras();
  if(vieja){vieja.pon(p);alaVista(hilo,vieja);return}
  for(const k of [...hilo.children])if(k.pedido&&k.acabada)k.remove();      // las ya apuntadas no estorban a la siguiente
  const pieza=LivPedido.tarjeta(p,{pide:async datos=>{const d=await dame('pedidos',datos);if(datos.que==='apunta')vigila();return d},
    ve:va=>{aviso();LivEscenas.paso({ok:true,pedido:true,...va})},
    responde:x=>{aviso();LivEscenas.responde(x)},
    // El presupuesto se hace en un chat suyo: se abre uno y se le pide ahí.
    haz:async frase=>{aviso();await LivTrabajos.abre('');LivEscenas.pon('charla');$('dicho').value=frase;await $('barra').onsubmit({preventDefault(){}})},
    // Con el documento ya en la bandeja.
    contesta:id=>contestaCon({que:'respuesta_correo',id}),
    papel:d=>ensenaPapel(d,'trabajo'),
    compara:cual=>LivCompara.pieza(cual),
    quita:()=>{pieza.remove();aviso();miraHilos()}});
  hilo.append(deHilo(pieza,'trabajo'));
  miraHilos();
  alaVista(hilo,pieza);
}
function cuentaPedido(x){
  // Si su tarjeta está a la vista, se pone al día donde está.
  const vieja=x.pedido&&[...$('hablado').children].find(k=>k.pedido===x.pedido.id);
  if(vieja)vieja.pon(x.pedido);
  if(vieja&&seVe('trabajo'))return;
  aviso(x.texto,true,[{texto:'Ver',hace:()=>{aviso();if(x.pedido)ensenaPedido(x.pedido);else LivEscenas.paso({ok:true,pedido:true,tema:'correo'})}},{texto:'Luego',hace:()=>aviso()}],true);
  LivParte.fuera(x.texto);
}
async function pedidoDeCorreo(datos){
  try{ensenaPedido(await dame('pedidos',datos))}
  catch(e){aviso(sinCodigo(e),true)}
}
// Un modelo que LIV ha preparado: su vista previa, en la conversación, para girarlo. Ponerlo en SketchUp es su clic.
const manosDe=id=>({malla:()=>dame('maqueta',{id,hace:'malla'}),imagen:async()=>URL.createObjectURL(await(await pide('maqueta_imagen',{id})).blob()),lee:()=>dame('maqueta',{id,hace:'lee'})});
const laMaqueta=id=>[...$('hablado').children,...$('fondo').children].find(k=>k.deMaqueta===id);
function ensenaMaqueta(m,callado=false){
  const suyo=m.chat||'trabajo';
  if(quitados.has(m.id))return;
  const antes=laMaqueta(m.id);
  if(antes)antes.remove();
  const pieza=LivMaqueta.tarjeta(m,{...manosDe(m.id),pon:otra=>dame('maqueta',{id:m.id,hace:'pon',otra_vez:otra}),esta:()=>dame('maqueta',{id:m.id,hace:'esta'}),
    quita:async()=>{await dame('maqueta',{id:m.id,hace:'cierra'});quitados.add(m.id);pieza.remove();aviso();miraHilos();LivAhora.pinta()},
    cambia:async texto=>{await verHilo(suyo);LivEscenas.escribir(true);$('dicho').value=texto;$('dicho').focus()},
    puesta:()=>LivTaller.mira(true),pintada:()=>LivAhora.pinta()});
  pieza.deMaqueta=m.id;
  // Si su chat no está abierto, saldrá al abrirlo.
  if(sitioDe(suyo)===$('hablado'))$('hablado').append(deHilo(pieza,suyo));
  if(callado)return;
  miraHilos();
  if(!seVe(suyo)){
    aviso('El modelo de «'+m.nombre+'» está listo.',true,[{texto:'Ver en «Trabajar»',hace:()=>{aviso();verHilo(suyo)}}]);
    avisoDe='trabajo';
  }
}
// Un documento que LIV ha dejado: sus páginas en la conversación. El mismo otra vez sale una sola vez, donde se tocó por última vez.
const elPapel=id=>[...$('hablado').children,...$('fondo').children].find(k=>k.dePapel===id);
function ensenaPapel(d,hilo){
  const antes=elPapel(d.id);
  if(antes)antes.remove();
  const pieza=LivPapel.tarjeta(d,{pide:cuerpo=>dame('papel',cuerpo),foto:async(id,pagina)=>URL.createObjectURL(await(await pide('papel_imagen',{id,pagina})).blob()),
    cambia:async texto=>{if(esChat(hilo))await verHilo(hilo);LivEscenas.escribir(true);$('dicho').value=texto;$('dicho').focus()},
    quita:()=>{pieza.remove();miraHilos();LivAhora.pinta()}},!repaso);
  pieza.dePapel=d.id;
  sitioDe(hilo).append(deHilo(pieza,hilo));
  miraHilos();
  if(repaso)return;
  // Si para hacerlo ha mirado tus archivos, la ventana se fue a ese panel: vuelve a donde lo pediste.
  if(hilo==='liv'&&LivEscenas.cual()==='archivos'){LivEscenas.pon('ella');return}
  // Desde otro panel la conversación no se ve: se dice que está, con el paso para verlo.
  if(!['ella','charla'].includes(LivEscenas.cual()))aviso('«'+d.nombre+'» está listo.',true,[{texto:'Ver',hace:()=>{aviso();verHilo(hilo)}}],true);
}
window.addEventListener?.('focus',()=>LivPapel.mira());
// LIV se cierra y se vuelve a abrir en otra ventana: esta ya no sirve. Si el navegador no deja cerrarla, se dice.
function seReinicia(){
  cuelga();calla();
  if(estado?.nube){                                   // la página se queda: en cuanto el servidor vuelva, el latido lleva a poner el PIN
    LivAjustes.cierra();
    aviso('El servidor está poniendo la versión nueva. En uno o dos minutos te pide el PIN.',true);
    return;
  }
  cerrada=true;
  LivAjustes.cierra();
  $('hablado').replaceChildren();
  LivEscenas.pon('ella');
  di('Me estoy reiniciando. En un minuto abro otra ventana; esta ya la puedes cerrar.','dice');
  pon('reposo');
  setTimeout(()=>{try{window.close()}catch(e){}},1500);
}
// ───── La voz de LIV ─────────────────────
function despierta(){
  try{
    if(!salida&&window.AudioContext)salida=LivSonido.contexto(new AudioContext());
    if(salida&&salida.state==='suspended')salida.resume().catch(()=>{});
  }catch(e){salida=null}
}
// Cuánto suena lo que se reproduce, para mover la boca con la voz de verdad.
function nivelDe(sonido){
  try{
    if(!salida||salida.state!=='running')return null;
    const fuente=salida.createMediaElementSource(sonido), oido=salida.createAnalyser();
    oido.fftSize=512;
    fuente.connect(oido);oido.connect(salida.destination);
    const datos=new Float32Array(oido.fftSize);
    return ()=>{
      oido.getFloatTimeDomainData(datos);
      let s=0;
      for(const x of datos)s+=x*x;
      return Math.min(1,Math.sqrt(s/datos.length)*4.5);
    };
  }catch(e){return null}
}
const ritmo=()=>.2+Math.random()*.42;
// A qué ritmo hablo: 1 es la voz tal cual sale. De partida algo más, que al
// natural las voces sintéticas suenan a lectura y no a conversación.
const VELOCIDAD=1.15;
const velocidad=()=>{const v=Number(estado&&estado.velocidad);return v>=.5&&v<=2?v:VELOCIDAD};
// Decir algo en alto con la voz que esté puesta: la profesional o la del PC si
// están, y si no (o si fallan) la del navegador.
async function diEnAlto(texto){
  let audio=null;
  if(proActiva()||((estado.modo==='local'||vozMiaPuesta())&&estado.voz.viva)){
    try{audio=await (await pide('di',{texto})).blob()}catch(e){}
  }
  if(callada)return;
  if(audio)await suena(audio);else await vozSistema(texto);
}
function suena(blob){
  return new Promise(resuelve=>{
    const url=URL.createObjectURL(blob), sonido=LivSonido.suena(new Audio(url));
    // Más deprisa sin subir el tono: sirve igual para la voz del PC y la profesional.
    try{sonido.preservesPitch=true;sonido.defaultPlaybackRate=velocidad();sonido.playbackRate=velocidad()}catch(e){}
    sonando=sonido;vozFuera=true;
    pon('respondiendo');
    const mide=nivelDe(sonido);
    const late=setInterval(()=>LivCara.voz(mide?mide():ritmo()),mide?33:90);
    let hecho=false;
    const fin=()=>{
      if(hecho)return;
      hecho=true;
      clearInterval(late);LivCara.voz(0);
      URL.revokeObjectURL(url);
      if(sonando===sonido){sonando=null;vozFuera=false;vozHasta=performance.now()}
      resuelve();
    };
    sonido.onended=fin;sonido.onerror=fin;
    // Callarla es pausar, y pausar no avisa del final: sin esto el turno se queda colgado.
    sonido.onpause=()=>{if(callada)fin()};
    sonido.play().catch(fin);
  });
}
// Cada frase se pide en cuanto está lista y suena en su orden.
function encola(traeBlob){
  const blob=traeBlob().catch(()=>null);
  pista=pista.then(async()=>{
    if(callada)return;
    const b=await blob;
    if(b&&!callada)await suena(b);
  });
}
// Las voces de Windows llegan un rato después de pedirlas: la primera vez la
// lista viene vacía. Se piden al abrir, y quien las necesita las espera un poco.
// Antes, con la lista vacía, se quedaba callada sin decir nada.
let vocesWin=[];
function traeVoces(){
  if(!window.speechSynthesis)return;
  const hay=speechSynthesis.getVoices();
  if(hay&&hay.length)vocesWin=Array.from(hay);
}
// Las voces llegan un poco después de abrir: cuando llegan, se enseña cuál se usa.
if(window.speechSynthesis){traeVoces();speechSynthesis.onvoiceschanged=()=>{traeVoces();if(estado)lecturas()}}
// Con qué voz habla la ventana, dicho para que se entienda: su nombre, su idioma,
// y si es de las naturales en línea o la de Windows de siempre.
function etiqueta(v){
  const nombre=String(v.name||'voz sin nombre').replace(/^(Microsoft|Google)\s+/i,'').replace(/\s+-\s+.*$/,'').replace(/\s*Online\s*/i,' ').replace(/\s+/g,' ').trim();
  const clase=/natural/i.test(v.name||'')?'natural, en línea':v.localService===false?'en línea':estado&&estado.nube?'de este aparato':'de Windows';
  return nombre+' · '+v.lang+' · '+clase;
}
// Las voces en español de este navegador, la que mejor encaja primero.
const vocesEnEspanol=()=>vocesWin.filter(v=>vale(v)>0).sort((a,b)=>vale(b)-vale(a));
// Con cuál se habla: la que la persona eligió, si este PC la tiene y suena; si
// no, la que mejor encaja; y si no hay ninguna en español, la que haya.
function mejorVoz(){
  const pedida=estado&&estado.voz_navegador;
  const suya=pedida?vocesWin.find(v=>v.name===pedida&&!vocesRotas.has(v.name)):null;
  return suya||vocesEnEspanol()[0]||vocesWin.find(v=>!vocesRotas.has(v.name))||null;
}
function vozDicha(){
  const v=mejorVoz();
  return v&&v.name?etiqueta(v):'';
}
// Cuánto vale una voz para LIV. Las «Natural» de Edge suenan como una persona
// y corren en línea, sin cargar el PC: van primero. Luego, que sea de mujer y de
// un español neutro. La voz de siempre de Windows (Helena, Sabina) es la robótica.
const MUJERES=/dalia|paloma|elvira|salome|ximena|catalina|elena|camila|karla|lorena|marta|sabina|helena|laura|monica|paulina/i;
function vale(v){
  if(!/^es/i.test(v.lang))return 0;
  if(vocesRotas.has(v.name))return -1;
  let n=10;
  if(/natural/i.test(v.name))n+=100;
  if(v.localService===false||/online/i.test(v.name))n+=40;
  if(/^es[-_](MX|US|419|CO)/i.test(v.lang))n+=20;
  if(MUJERES.test(v.name))n+=8;
  return n;
}
const vocesRotas=new Set();
let vocesEsperadas=false;
async function vozDeWindows(){
  // Las voces tardan en aparecer al abrir: se las espera una vez, no en cada frase.
  if(!vocesWin.length&&!vocesEsperadas){
    vocesEsperadas=true;
    for(let n=0;n<15&&!vocesWin.length;n++){await new Promise(r=>setTimeout(r,100));traeVoces()}
  }
  // En español si la hay; si no, la que haya: peor acento, pero muda no.
  return mejorVoz();
}
let sinVocesDicho=false;
async function vozSistema(texto){
  const voz=await vozDeWindows();
  if(!voz){
    if(!sinVocesDicho){sinVocesDicho=true;aviso('Este navegador no tiene ninguna voz instalada, así que no puedo hablar en voz alta. Lo que digo queda escrito en «Trabajar».',true)}
    return;
  }
  if(callada)return;
  const sono=await suenaCon(voz,texto);
  if(sono||callada)return;
  // Esa voz no suena en este PC: se aparta y se prueba con la siguiente, una vez por voz.
  vocesRotas.add(voz.name);
  if(vocesWin.some(v=>!vocesRotas.has(v.name)))return vozSistema(texto);
  if(!sinVocesDicho){sinVocesDicho=true;aviso('Ninguna voz de este PC consigue sonar. Lo que digo queda escrito en «Trabajar».',true)}
}
// Dice un texto con una voz concreta del navegador. Resuelve con si sonó.
function suenaCon(voz,texto){
  return new Promise(resuelve=>{
    let u;
    // Si el navegador no acepta esa voz, no ha sonado: se dice, no se cuelga.
    // «LIV» en mayúsculas, una voz de Windows lo deletrea o lo lee como el número romano: se le da «Liv».
    try{u=new SpeechSynthesisUtterance(texto.replace(/\bLIV\b/g,'Liv').slice(0,3000));u.voice=voz;u.lang=voz.lang;u.rate=velocidad()}
    catch(e){resuelve(false);return}
    vozFuera=true;
    pon('respondiendo');
    const late=setInterval(()=>LivCara.voz(ritmo()),90);
    let hecho=false, empezo=false;
    function fin(bien){
      if(hecho)return;
      hecho=true;
      clearTimeout(arranque);clearTimeout(rescate);clearInterval(late);LivCara.voz(0);
      vozFuera=false;vozHasta=performance.now();
      resuelve(bien);
    }
    // Una voz que no ha empezado a sonar en seis segundos no va a sonar: antes
    // se esperaba hasta minuto y medio por cada frase, con LIV parada.
    const arranque=setTimeout(()=>{if(!empezo){try{speechSynthesis.cancel()}catch(e){}fin(false)}},ARRANCA);
    const rescate=setTimeout(()=>fin(true),Math.min(60000,4000+110*texto.length));
    u.onstart=()=>{empezo=true};
    u.onboundary=()=>{empezo=true};
    u.onend=()=>fin(true);
    u.onerror=e=>fin(e&&(e.error==='interrupted'||e.error==='canceled'));
    try{speechSynthesis.resume()}catch(e){}       // a veces se queda en pausa y no suena
    try{speechSynthesis.speak(u)}catch(e){fin(false)}
  });
}
const ARRANCA=window.LIV_ARRANCA||6000;
function calla(){
  callada=true;
  if(window.speechSynthesis)speechSynthesis.cancel();
  if(sonando){try{sonando.pause()}catch(e){}}
  pide('calla').catch(()=>{});
}

// ───── Lo que va pasando en un turno ─────────────────────
function pasa(ev){
  switch(ev.t){
    case 'oido': T.dicho=ev.d; di(ev.d,'pides'); ensenaMandadas(T.fotos); T.fotos=[]; if(!lejos())pon('pensando'); break;
    case 'nada': break;                                   // no se oyó nada: se sigue escuchando
    case 'texto':
      if(!T.parrafo){T.parrafo=di('','dice');T.crudo=''}
      T.crudo+=ev.d;recuerdaDicho(ev.d);
      LivFormato.pinta(T.parrafo,T.crudo);
      if(lejos())break;
      acompana(T.parrafo.textContent);
      // Una respuesta que no cabe entera bajo ella es para leerla: se hace a un lado y deja sitio.
      // Y si es de verdad larga, la letra baja a tamaño de lectura.
      if(T.parrafo.textContent.length>LARGA||T.parrafo.offsetHeight>$('hablado').clientHeight-48)document.body.classList.add('lee');
      if(T.parrafo.textContent.length>MUCHA)document.body.classList.add('mucha');
      $('hablado').scrollTop=$('hablado').scrollHeight;
      break;
    case 'sigue': T.parrafo=null; if(ev.usd)T.usd=ev.usd; break;
    case 'mano': {                                     // usando tu PC: un solo renglón, que va cambiando
      if(!T.mano)T.mano=di('','hace');
      T.mano.textContent=T.paso=`En tu PC · paso ${ev.paso} · ${ev.d}`;
      T.parrafo=null;
      break;
    }
    case 'accion': {
      T.mano=null;                                     // si estaba usando tu PC, esa tarea ya ha acabado
      if(!repaso&&!lejos())ev=muevete(ev);
      if(ev.ok&&!ev.gesto&&!ev.encuadre)T.hizo=true;
      const linea=di(ev.ve+(ev.ok?'':' · '+(ev.dice||'falló')),'hace');
      linea.paso={ve:ev.ve,ok:!!ev.ok};T.paso=ev.ve;
      if(!ev.ok)linea.classList.add('falla');
      if(ev.sale)linea.classList.add('sale');
      if(ev.plano)cuelgaPlano(ev.plano);
      T.parrafo=null;
      if(repaso){if(ev.trabaja)esTrabajo();break}       // ya pasó: se ve lo que hizo, sin volver a mover la ventana
      if(ev.bandeja)LivAdjuntos.mira();                       // un correo se ha llevado lo que adjuntaste
      if(lejos()){if(ev.trabaja)esTrabajo();break}
      LivTablero.paso(ev);
      if(/^informe ·/.test(ev.ve))LivTaller.trae();    // el borrador, segun se escribe
      if(ev.reparte)late();                            // los chats que acaba de abrir, sin esperar al pulso
      LivEscenas.paso(ev);                             // si el paso es de un tema, se enseña su panel
      break;
    }
    case 'trabajo': if(!repaso)naceChat(ev.trabajo); break;
    case 'mientras': if(repaso)di(ev.d,'pides'); T.parrafo=null; break;       // en vivo ya se escribió al decirlo
    case 'con': if(repaso)conImagenes(ev.d); break;
    case 'permiso': if(!repaso){if(!lejos()){LivTablero.paso({ve:ev.ve,espera:true});LivEscenas.paso(ev);LivInforme.ve('chat')}LivPermisos.pon({...ev,hilo:esChat(T.hilo)?T.hilo:''})} T.parrafo=null; break;
    case 'ensena': if(!repaso)LivPermisos.ensena({...ev.tarjeta,hilo:esChat(T.hilo)?T.hilo:''}); T.parrafo=null; break;      // «muéstramelo»: su tarjeta, otra vez delante
    case 'retira': LivPermisos.quita(ev.n); break;      // hay otra tarjeta en su lugar
    case 'maqueta': if(!laMaqueta(ev.maqueta.id))ensenaMaqueta(ev.maqueta,true);T.maqueta=ev.maqueta.id;T.parrafo=null;break;
    case 'papel': ensenaPapel(ev.papel,T.hilo);T.papel=ev.papel.id;T.parrafo=null;break;
    case 'operacion': if(!repaso)LivPermisos.aclara(ev.operacion); T.parrafo=null; break;
    // Has dicho que pare: lo que esperaba tu permiso de eso ya no vale.
    case 'parado':
      for(const n of ev.quita||[])if(LivPermisos.quita(n)&&!lejos())LivTablero.paso({decide:false});
      di('he parado','hace');T.parrafo=null;break;
    // Lo dijiste cuando ya acababa: se atiende ahora.
    case 'sin_oir': if(!repaso)cola(T.quien).push(...ev.d.map(texto=>({hilo:T.hilo,texto}))); break;
    case 'nota': di(ev.d,'hace').classList.add('falla'); T.parrafo=null; break;
    case 'voz': if(repaso||LivGraba.activa())break; encola(async()=>(await pide('voz',{n:ev.n})).blob()); break;
    case 'muda': if(ev.d&&!repaso)pista=pista.then(()=>callada?null:vozSistema(ev.d)); break;  // esa frase, con la voz de Windows
    case 'fallo':
      T.mal=true;
      if(repaso||lejos())di(ev.d,'hace').classList.add('falla');
      if(repaso)break;
      aviso((lejos()&&esChat(T.hilo)?'«'+LivTrabajos.titulo(T.hilo)+'»: ':'')+ev.d+(ev.codigo?' ['+ev.codigo+']':''),true);
      // Claude no acepta la clave guardada: se pide otra aquí mismo.
      if(ev.codigo==='CLAVE_MALA')LivAjustes.llave('Claude no acepta la clave guardada.');
      break;
    case 'fin':
      if(typeof ev.mes==='number')gasto(ev.mes);
      if(esChat(T.hilo))gastados.set(T.hilo,{usd:ev.tarea||ev.usd||0,con:ev.con||''});
      tiempos(ev);
      if(repaso)break;
      if(ev.como==='fallo'&&!T.mal)aviso('Esto se ha cortado por un fallo mío. Mira qué he llegado a hacer y pídemelo otra vez.',true);
      if(!lejos())LivTablero.fin(ev); if(proActiva())consumoVoz();
      // El modelo es lo que se viene a ver: queda desde su principio, aunque debajo haya medidas que leer.
      if(T.maqueta&&laMaqueta(T.maqueta)&&seVe(T.hilo))alaVista($('hablado'),laMaqueta(T.maqueta));
      else if(T.papel&&elPapel(T.papel)&&T.hilo===hiloDeAqui())alaVista($('hablado'),elPapel(T.papel)); break;
    // Algo que esta ventana no conoce no se calla: lo normal es que LIV se haya actualizado y la ventana no.
    default: aviso('LIV me ha mandado algo que esta ventana no conoce. Pulsa F5 para ponerla al día: no se pierde nada.',true);
  }
}
// Lo que el puente presta a los ajustes: el estado de LIV, que solo se guarda aquí, y cómo se dice y se pinta lo que cambia.
const presta={estado:()=>estado,cambia:e=>{estado=e},dame,pide,di,aviso,fallo,sinCodigo,pintaEstado,miraHilos};
LivAjustes.conecta({...presta,apartados:AJUSTES});
LivBuzon.conecta(presta);
LivAdjuntos.conecta({...presta,hayCorreo:correoPuesto});
LivVoces.conecta({...presta,ocupada,viva:()=>viva,abriendo:()=>abriendo,pon,lecturas,esFluida,velocidad,
  // Al cambiar de modo o de voz, lo que se dijo de la anterior ya no vale.
  olvidaAviso:()=>{avisado=''},otroOido:()=>{sinDictado=false},hablaOtraVez:()=>{callada=false},
  despierta,suena,diEnAlto,suenaCon,vocesWin:()=>vocesWin,vocesEnEspanol,mejorVoz,etiqueta,
  consumoVoz,consumoDicho,consumoFallo:()=>consumoFallo,instalando,sigueInstalacion,ponVoz,esperaVoz});
LivPermisos.conecta({
  metida:async k=>URL.createObjectURL(await(await pide('correo_metida',{k})).blob()),suelta:url=>{try{URL.revokeObjectURL(url)}catch(e){}},
  maqueta:id=>LivMaqueta.visor(manosDe(id),'el modelo'),
  previa:id=>LivPrevia.pieza(id,{mira:d=>dame('previa',d),imagen:async d=>URL.createObjectURL(await(await pide('previa_imagen',d)).blob()),suelta:u=>{try{URL.revokeObjectURL(u)}catch(e){}}}),
  tira:(caja,como)=>LivAdjuntos.tira(caja,como),subiendo:()=>LivAdjuntos.subiendo(),sello:()=>LivAdjuntos.sello(),ocupada:hilo=>ocupada(hilo||''),cerrada:()=>cerrada,aviso:t=>aviso(t),miraHilos:()=>{miraHilos();LivAhora.pinta()},sinCodigo:e=>sinCodigo(e),
  // Lo que siga a un clic es de la conversación que lo pidió, se mire lo que se mire.
  decide:(cuerpo,hilo)=>turno('permiso',cuerpo,false,{hilo:hilo||(LivEscenas.cual()==='ella'?'liv':'trabajo')}),
  otraVez:cuerpo=>turno('otra_vez',cuerpo,false,{hilo:hiloDeAqui()==='nuevo'?'trabajo':hiloDeAqui()}),aclara:cuerpo=>dame('aclara',{...cuerpo,chat:esChat(hiloDeAqui())?hiloDeAqui():''}),
  dice:t=>di(t,'hace'),
  corrige:cuerpo=>dame('permiso_corrige',cuerpo),borrador:cuerpo=>dame('permiso_borrador',cuerpo),
  firma:(caja,cuenta)=>LivBuzon.pie(caja,cuenta),
  // Una imagen nueva para el correo que se corrige: más pequeña si hace falta, y con lo necesario para verla ya en la hoja.
  nueva:async archivo=>{
    const lista=await LivTaller.prepara(archivo);
    const r=await(await pide('permiso_imagen',lista,'application/octet-stream',{'X-Nombre':encodeURIComponent(archivo.name||'')})).json();
    return {...r,url:URL.createObjectURL(lista)};
  },
  releva(vieja,caja,hilo){
    if(hilo)deHilo(caja,hilo);
    vieja.replaceWith(caja);
    miraHilos();LivAhora.pinta();
  },
  cuelga(caja,hilo){
    if(hilo)deHilo(caja,hilo);
    // La barra se recoge, si no hay nada a medio escribir: el sitio es para leer lo que se aprueba.
    if(!$('dicho').value)LivEscenas.escribir(false);
    sitioDe(hilo).append(caja);
    miraHilos();LivAhora.pinta();
    $('hablado').scrollTop=$('hablado').scrollHeight;
  },
});
// Lo que espera un clic, tal como lo tiene LIV. Sirve al abrir, y si un clic no ha llegado a valer.
// `nuevas`: solo las que no se han visto; una recién contestada puede seguir un instante en la lista.
async function traeTarjetas(nuevas){
  try{for(const ev of (await dame('sesion',{turno:''})).permisos||[])if(!nuevas||!LivPermisos.vista(ev.n))LivPermisos.pon(ev)}catch(e){}
}
async function traeDudas(){
  try{for(const o of (await dame('sesion',{})).abiertas||[])LivPermisos.aclara(o)}catch(e){}
}
// Al abrir o al recargar: lo último que se habló vuelve a verse, sin voz ni gestos; las tarjetas que esperaban un clic
// vuelven igual, y si LIV seguía trabajando, se sigue viendo lo que hace.
let repaso=false;
// Los trabajos que LIV ha repartido o que salen de la cola empiezan sin que los pida la ventana: se siguen igual.
let retomado=false;
function sigueSolas(solas){
  if(!retomado||cerrada)return;
  for(const x of solas||[]){
    if(turnos.has(x.hilo)||ultimos.get(x.hilo)===x.turno)continue;
    const t=nuevoTurno(x.hilo), delanteDe=LivTrabajos.abierto()===x.hilo;
    for(const k of piezas(x.hilo))if(!esPermiso(k))k.remove();        // decía que estaba en la cola
    t.dicho=x.dicho;t.entero=false;t.ses.retoma({id:x.turno});
    con(t,()=>di(x.dicho,'pides'));
    turno('',null,false,{sigue:t});
    LivTrabajos.trae();
    if(delanteDe)LivTrabajos.abre(x.hilo);                            // con lo que ya tuviera de antes
  }
}
// Lo que estaba en cola al cerrar LIV no empieza solo: gasta, y puede pedir clics. Se pregunta, y si no, espera en «Trabajar».
// Los que se cortaron a medias pudieron hacer cosas: esos se miran, y se vuelven a hacer de uno en uno desde su chat.
// Y lo que esperaba tu clic no se hizo: su tarjeta no se guarda, se prepara otra vez con lo que haya ahora.
function quedaron(quedan,cortados,esperaban){
  const todos=[...quedan,...cortados,...esperaban];
  if(!todos.length)return;
  const nombra=l=>{
    const son=l.slice(0,3).map(q=>'«'+q.titulo+'»');
    if(l.length>3)son.push((l.length-3)+' más');
    return son.length>1?son.slice(0,-1).join(', ')+' y '+son.at(-1):son[0];
  };
  const uno=quedan.length===1, solo=todos.length===1;
  const dice=[quedan.length&&(uno?'Al cerrar LIV quedó sin empezar '+nombra(quedan)+'.':'Al cerrar LIV quedaron '+quedan.length+' trabajos sin empezar: '+nombra(quedan)+'.'),
    cortados.length&&(cortados.length===1?'No llegó a acabar '+nombra(cortados)+': mira cómo quedó.':'No llegaron a acabar '+nombra(cortados)+': mira cómo quedaron.'),
    esperaban.length&&(esperaban.length===1?'Esperaba tu clic '+nombra(esperaban)+': no se hizo.':'Esperaban tu clic '+nombra(esperaban)+': no se hicieron.')].filter(Boolean).join(' ');
  aviso(dice,true,[...(quedan.length?[{texto:uno?'Empezarlo':'Empezarlos',hace:()=>{aviso();LivTrabajos.empieza()}}]:[]),
     {texto:'Ver',hace:()=>{aviso();if(solo)verHilo(todos[0].hilo);else LivEscenas.pon('charla')}}],true);
  avisoDe='quedan';
}
async function retoma(){
  let d;
  try{d=await dame('sesion',{})}catch(e){retomado=true;return}
  LivSesion.casa(d.liv);
  const t=d.turno, suyo=t&&t.hilo||'liv', siguen=[];
  if(t&&t.eventos){
    if(esChat(suyo))await LivTrabajos.abre(suyo);    // con lo que ya tenía guardado, que incluye este turno si acabó
    else if(suyo==='trabajo'){LivTrabajos.otras(true);await LivTrabajos.abre('otras')}
  }
  for(const x of [...(d.turnos||[]),t])if(x&&x.eventos&&(x.marcha||!esChat(x.hilo))){
    const v=nuevoTurno(x.hilo||'liv');
    v.dicho=x.dicho;v.ses.retoma(x);if(x.lleva)v.desde-=x.lleva*1000;
    v.entero=!esChat(x.hilo)||x===t;                   // de los demás, lo de antes se pide al abrirlos
    repaso=true;
    try{
      if(x.dicho)con(v,()=>di(x.dicho,'pides'));
      for(const ev of x.eventos)v.ses.recibe(ev);
    }finally{repaso=false}
    if(x.marcha&&!v.ses.acabado())siguen.push(v);
  }
  for(const ev of d.permisos||[])LivPermisos.pon(ev);
  for(const o of d.abiertas||[])LivPermisos.aclara(o);
  quedaron(d.quedan||[],d.cortados||[],d.esperaban||[]);
  if(t&&suyo!=='liv'&&(t.marcha||(d.permisos||[]).length))LivEscenas.pon('charla');
  miraHilos();
  for(const v of siguen)turno('',null,false,{sigue:v});
  retomado=true;
}

// Las imágenes que han salido con un mensaje, debajo de él. Hablando, se espera a saber qué se ha dicho.
function ensenaMandadas(fotos){
  if(!fotos.length)return;
  const donde=loPedido(T.hilo);
  if(!donde)return;
  const tira=document.createElement('span');
  tira.className='mandadas';
  for(const f of fotos){const e=document.createElement(f.papel?'span':'img');if(f.papel){e.className='papel';e.textContent=f.nombre}else{e.src=f.url;e.alt=f.nombre}tira.append(e)}
  donde.append(tira);
}
// Un turno que acaba con un panel delante: ella asiente si ha hecho algo, y lo que ha contestado queda a un clic.
let leeHilo='';
// Si lo de ese hilo es lo que se tiene delante.
const seVe=hilo=>LivEscenas.cual()!=='ella'&&hiloDeAqui()===hilo&&LivEscenas.cual()==='charla';
// Las imágenes que fueron con algo dicho otro día: ya no están, pero se sabe cuáles eran.
function conImagenes(nombres){
  const donde=loPedido(T.hilo);
  if(!donde)return;
  const cuales=document.createElement('small');
  cuales.textContent=' · con '+nombres.join(', ');
  donde.append(cuales);
}
// Uno que acaba, o que pide un clic, mientras miras otra cosa. Los chats lo dicen siempre; ella, si no estás con ella.
function acabaAparte(t){
  const suyo=t.hilo, chat=esChat(suyo);
  if(chat)LivTrabajos.trae();
  const pide=chat&&[...$('fondo').children,...$('hablado').children].some(k=>k.hilo===suyo&&esPermiso(k)), dijo=dichoEn(t);
  if(chat&&LivTrabajos.abierto()!==suyo)limpiaFondo(suyo);
  if(t.mal||(chat?seVe(suyo):deQuien(hiloDeAqui())===''||!dijo))return;
  if(chat){cuentaChats(suyo,pide);return}
  aviso('Te he contestado a lo de antes.',true,[{texto:'Ver',hace:()=>{aviso();verHilo(suyo)}}],true);
}
// Si acaban varios, un solo aviso que los nombra a todos; delante, los que esperan tu clic.
let contados=[];
function cuentaChats(id,pide){
  if(avisoDe!=='chats'||$('aviso').hidden)contados=[];
  contados=[...contados.filter(c=>c.id!==id&&!seVe(c.id)&&LivTrabajos.titulo(c.id)),{id,pide}];
  const van=si=>contados.filter(c=>c.pide===si).map(c=>'«'+LivTrabajos.titulo(c.id)+'»');
  const junta=l=>l.length>1?l.slice(0,-1).join(', ')+' y '+l.at(-1):l[0];
  const esperan=van(true), hechos=van(false), primero=(contados.find(c=>c.pide)||contados[0]).id;
  const dice=[esperan.length&&junta(esperan)+(esperan.length>1?' esperan tu clic.':' espera tu clic.'),
    hechos.length&&junta(hechos)+(hechos.length>1?' han acabado.':' ha acabado.')].filter(Boolean).join(' ');
  aviso(dice,true,[{texto:'Ver',hace:()=>{aviso();verHilo(primero)}}],!esperan.length);
  avisoDe='chats';
}
const sinCharla=()=>!['ella','charla'].includes(LivEscenas.cual());
// Lo dicho en un turno: lo que haya detrás de tu última petición.
function dichoEn(t){
  let dijo='';
  for(const k of piezas(t.hilo).reverse()){
    if(/^dice/.test(k.className))dijo=(k.textContent||'').replace(/\s+/g,' ').trim();
    if(dijo||/^pides/.test(k.className))break;
  }
  return dijo;
}
function acabaEnPanel(t){
  const dijo=dichoEn(t);
  leeHilo=t.hilo;
  $('leeDicho').hidden=!(sinCharla()&&dijo);
  $('leeDicho').textContent=dijo.length>70?dijo.slice(0,68).trimEnd()+'… Leer':dijo;
  if(t.hizo&&sinCharla()&&typeof LivCara.gesto==='function')LivCara.gesto('asiente');
}
// Un turno entero: mandar, leer lo que pasa, y esperar a que acabe de hablar. `como.hilo`: de quién es, si no es de lo que
// se tiene delante. Con `como.sigue`, ya estaba en marcha cuando se abrió la ventana: no se manda nada, se sigue mirando.
async function turno(ruta,cuerpo,audio=false,como={}){
  const t=como.sigue||nuevoTurno(como.hilo||hiloDeAqui());
  if(turnos.has(t.quien)||cerrada)return;
  turnos.set(t.quien,t);
  if(cuerpo&&typeof cuerpo.texto==='string')t.dicho=cuerpo.texto;
  // Escribir en un chat que esperaba en la cola lo empieza: fuera la línea que decía que no había empezado.
  if(ruta==='turno'&&esChat(t.hilo)&&LivTrabajos.sale(t.hilo))for(const k of piezas(t.hilo))if(k.classList.contains('falla'))k.remove();
  const cerca=()=>t.quien===deQuien(hiloDeAqui());
  if(cerca()){
    // Grabando una reunión se le puede escribir, pero contesta por escrito: su voz saldría en la grabación.
    callada=LivGraba.activa();recuerdaDicho(' ');
    document.body.classList.remove('lee');document.body.classList.remove('mucha');
    if(!como.sigue)aviso();                            // lo que empieza solo no borra lo que se te estaba diciendo
    pon(audio?'entendiendo':'pensando');
    $('leeDicho').hidden=true;
    LivInforme.turno(true);
    delante=t.quien;
  }
  despierta();
  miraTurno();cuantosVan();LivAhora.pinta();
  let mandadas=[];
  try{
    if(ruta==='turno'){
      // Lo que le mandas va con lo que dices: se espera a que suba y se ve en tu mensaje.
      await LivTaller.listas();
      mandadas=LivTaller.van();
      if(audio)t.fotos=mandadas;else con(t,()=>ensenaMandadas(mandadas));
    }
    if(como.sigue)await t.ses.sigue();else await fluye(t,ruta,cuerpo,audio);
    if(cerca())await pista;
  }catch(e){
    fallo(e);t.mal=true;
    if(ruta==='permiso'&&(e.codigo==='PERMISO_OTRO'||e.codigo==='OCUPADA'||e.codigo==='TRABAJOS_LLENOS'))await traeTarjetas();      // el clic no ha valido: la tarjeta sigue
  }
  finally{
    if(turnos.get(t.quien)===t)turnos.delete(t.quien);
    if(t.ses.cual())ultimos.set(t.quien,t.ses.cual());
    if(cerca()){acabaEnPanel(t);LivInforme.turno(false,dichoEn(t))}
    acabaAparte(t);
    if(cerca()&&(mandadas.length||LivEscenas.cual()==='charla'))LivTaller.trae();
    miraTurno();cuantosVan();LivAhora.pinta();
    if(cerca()){
      if(!viva)pon('reposo');
      else if(oreja)pon('escuchando');
    }
    // Tras un turno ya se sabe con qué corre la voz y el oído: se enseña, y se avisa si va mal.
    dame('estado').then(e=>{estado=e;lecturas();lentitud();miraCasa()}).catch(()=>{});
    // Lo que dijiste mientras y no llegó a oír. Con la conversación abierta lo recoge ella.
    if(cola(t.quien).length&&!cerrada){
      if(charla)atiende();
      else setTimeout(()=>{if(!turnos.has(t.quien))sirve(t.quien)},0);
    }
  }
}
// Que deje lo que está haciendo el que tienes delante. Calla ya; el paso que tenga a medias lo acaba, y no empieza otro.
function para(){
  const t=turnos.get(deQuien(hiloDeAqui()));
  if(!t)return false;
  calla();
  cola(t.quien).length=0;
  t.parando=true;
  $('parar').disabled=true;
  $('estado').textContent='parando…';
  pide('para',{chat:esChat(t.hilo)?t.hilo:''}).catch(fallo);
  return true;
}
// Algo dicho con ella trabajando: si es que pare, para; y si no, le llega en el paso siguiente.
async function mientrasTrabaja(texto){
  const t=turnos.get(deQuien(hiloDeAqui())), mas=()=>cola(t.quien).push({hilo:t.hilo,texto});
  if(LivEscucha.frena(texto)){
    para();
    if(!LivEscucha.soloFrena(texto))mas();
    return;
  }
  if(cola(t.quien).length||LivTaller.puestas()||t.quien==='nuevo'){mas();return}
  try{if((await dame('mientras',{texto,chat:esChat(t.hilo)?t.hilo:''})).cogida)return}catch(e){}
  mas();
  if(!turnos.has(t.quien)&&!charla)sirve(t.quien);
}

// ───── Conversar hablando ─────────────────────
// En línea se oye con el reconocimiento de voz del navegador: no carga el PC.
// Si ese servicio no responde y este PC tiene su propio oído, se sigue con él.
let sinDictado=false;
const enLinea=()=>(estado.modo==='linea'||esFluida())&&LivOido.dictable&&!sinDictado;
const IDIOMA=/^es/i.test(navigator.language||'')?navigator.language:'es-ES';
async function conversaEnLinea(){
  viva=true;
  LivVela.empieza(()=>{cuelga();aviso('Cerré el micrófono porque saliste de LIV. Tócalo para seguir hablando.')});
  let callada_desde=performance.now();
  try{
    while(viva&&enLinea()){
      if(ocupada()){await new Promise(r=>setTimeout(r,120));callada_desde=performance.now();continue}
      pon('escuchando');
      let texto;
      try{
        texto=await LivOido.dicta(()=>viva&&!ocupada(),oyeNivel,
          medio=>{$('dicho').placeholder=medio||'habla, o escribe'},IDIOMA);
      }catch(e){
        $('dicho').placeholder='habla, o escribe';
        if(e.codigo==='DICTADO'&&estado.oido.listo){
          // El servicio en línea no va: se sigue con el oído de este PC, sin colgar.
          sinDictado=true;
          aviso(e.message+' Te escucho con el oído de este PC.',true);
          viva=false;
          return conversa();
        }
        fallo(Error(LivVela.deMano()&&e.permiso?LivVela.sinMicro():e.message+(e.codigo!=='DICTADO'?'':estado.nube?' Puedes escribirme.':' Puedes escribirme, o elegir «en este PC» con el botón «voz».')));
        break;
      }
      $('dicho').placeholder='habla, o escribe';
      if(!viva)break;
      if(!texto){
        // Dos minutos sin oír nada: cuelga sola, para no dejar el micrófono abierto.
        if(!ocupada()&&performance.now()-callada_desde>=SILENCIOS*20000){di('micrófono cerrado por silencio','hace');break}
        continue;
      }
      di(texto,'pides');
      await turno('turno',{texto});
      callada_desde=performance.now();
    }
  }catch(e){fallo(e)}
  viva=false;
  LivVela.acaba();
  LivOido.suelta_dictado();
  pon('reposo');
}
async function conversa(){
  if(viva||cerrada)return;
  if(LivGraba.activa()){aviso('Estoy grabando la reunión: hasta que la termines no escucho órdenes. Puedes escribirme.');return}
  despierta();
  if(!estado.modo){LivVoces.pide();return}
  if(esFluida()&&!sinEscucha)return conversaFluida();
  LivAtenta.suelta();                                // el micrófono, para el oído que toque
  if(enLinea())return conversaEnLinea();
  if(estado.modo!=='local'&&!estado.oido.listo){
    // Ni el servicio en línea ni un oído en este PC: no hay con qué escuchar.
    aviso('El reconocimiento de voz en línea no está disponible en esta ventana. Puedes escribirme'+(estado.nube?'.':', o elegir «en este PC» con el botón «voz».'),true);
    return;
  }
  try{await LivOido.abre()}
  catch(e){fallo(e);return}
  viva=true;
  let vacios=0;
  try{
    while(viva){
      // Mientras contesta no escucha: si no, se oiría a sí misma.
      if(ocupada()){await new Promise(r=>setTimeout(r,120));continue}
      pon('escuchando');
      const clip=await LivOido.escucha(()=>viva&&!ocupada(),oyeNivel);
      if(!viva)break;
      if(!clip){
        // Dos minutos sin oír nada: cuelga sola, para no dejar el micrófono abierto.
        if(!ocupada()&&++vacios>=SILENCIOS){di('micrófono cerrado por silencio','hace');break}
        continue;
      }
      vacios=0;
      await turno('turno',clip,true);
    }
  }catch(e){fallo(e)}
  viva=false;
  LivOido.suelta();
  pon('reposo');
}
// ───── La conversación fluida ─────────────────────
// Quien piensa y quien hace es Claude, con el mismo turno que en los demás modos. ElevenLabs pone el
// oído, en directo (escucha.js), y la voz. El micrófono sigue abierto mientras habla: por eso se la
// puede cortar hablándole. Cortarla calla su voz; para que deje lo que hace, «para» o «aborta».
let oreja=null, abriendo=false, charla=null;
let sinEscucha=false;                 // el oído en directo no va: en esta conversación se oye de la otra manera
const CALLADA=window.LIV_CALLADA||120000;      // sin que nadie diga nada, el micrófono se cierra solo
const nuevaCharla=()=>({empezo:performance.now(),ultima:performance.now(),frase:false,encima:false,
  atiende:false,turnos:0,cortes:0,ecos:0,reloj:null});
const PLACA='habla, o escribe';
function oyeMedio(texto){
  const c=charla;
  if(!c||!texto.trim())return;
  c.ultima=performance.now();
  // Una frase que empieza mientras suena la suya puede ser su propia voz por los altavoces.
  if(!c.frase){c.frase=true;c.encima=ellaSuena()}
  if(ellaSuena()&&LivEscucha.corta(texto,loDicho)){c.cortes++;callaYa()}
  if(!c.encima||LivEscucha.sinEco(texto,loDicho))$('dicho').placeholder=texto;
}
function oyeFrase(crudo){
  const c=charla;
  if(!c)return;
  const encima=c.encima;
  c.frase=c.encima=false;
  $('dicho').placeholder=PLACA;
  let texto=crudo.trim();
  if(!/[\p{L}\p{N}]/u.test(texto.replace(/[([][^)\]]*[)\]]/g,'')))return;      // un ruido: «(música)»
  c.ultima=performance.now();
  if(encima){
    texto=LivEscucha.sinEco(texto,loDicho);
    if(!texto){c.ecos++;return}
  }
  if(!(ocupada()&&LivEscucha.frena(texto))&&LivEscucha.para(texto)&&(encima||ocupada()||ellaSuena())){callaYa();return}
  if(LivEscucha.cuelga(texto)){di(texto,'pides');cuelga();return}
  if(ellaSuena()){c.cortes++;callaYa()}
  pideHablando(texto);
}
// Lo dicho (o escrito) con la conversación abierta. Si está con algo, se lo cuenta sin esperar a que acabe.
async function pideHablando(texto){
  di(texto,'pides');
  const hilo=hiloDeAqui();
  if(ocupada())await mientrasTrabaja(texto);
  else cola(deQuien(hilo)).push({hilo,texto});
  atiende();
}
async function atiende(){
  const c=charla;
  if(!c||c.atiende)return;
  c.atiende=true;
  try{
    while(!cerrada){
      const quedan=[...colas].filter(([,dichos])=>dichos.length).map(([quien])=>quien);
      if(!quedan.length)break;
      const libre=quedan.find(quien=>!turnos.has(quien));
      if(libre===undefined){await new Promise(r=>setTimeout(r,60));continue}
      const {texto,va}=sirve(libre);
      c.turnos++;
      va.then(()=>{
        c.ultima=performance.now();
        if(LivEscucha.adios(texto)&&charla===c&&!cola(libre).length)cuelga();
      });
    }
  }finally{c.atiende=false}
}
async function conversaFluida(){
  if(viva||abriendo||cerrada)return;
  if(!estado.fluida.clave){
    aviso('Para la conversación fluida falta tu clave de ElevenLabs. Ponla en «voz profesional».',true);
    LivVoces.pide();
    return;
  }
  abriendo=true;
  if(!ocupada()){aviso();pon('entendiendo');$('estado').textContent='conectando'}
  try{
    const abierta=await LivEscucha.abre(()=>dame('fluida_pase'),{parcial:oyeMedio,dicho:oyeFrase,antes:()=>LivAtenta.oyo(),
      nivel:v=>{if(etapa==='escuchando')oyeNivel(v);else LivTablero.micro(v)},
      duerme:si=>{if(charla)charla.duerme=si;if(etapa==='escuchando')pon('escuchando')},
      cae:e=>{cuelga();aviso('La conversación se ha cortado. '+e.message+' Pulsa el micrófono para seguir.',true)}});
    if(cerrada||LivGraba.activa()){abierta.cierra();return}
    oreja=abierta;viva=true;charla=nuevaCharla();
    LivVela.empieza(()=>{cuelga();aviso('Cerré el micrófono porque saliste de LIV. Tócalo para seguir hablando.')});
    charla.reloj=setInterval(()=>{
      const c=charla;
      if(ocupada()||ellaSuena()){c.ultima=performance.now();return}
      if(performance.now()-c.ultima>=CALLADA){di('micrófono cerrado por silencio','hace');cuelga()}
    },1000);
    if(!ocupada())pon('escuchando');
  }catch(e){
    if(!ocupada())pon('reposo');
    abriendo=false;
    if(cerrada)return;
    if(e.name==='NotAllowedError'||e.name==='SecurityError'){
      aviso(LivVela.sinMicro(),true);return}
    if(e.name==='NotFoundError'){aviso('No encuentro ningún micrófono en este '+(estado.nube?'aparato.':'PC.'),true);return}
    // Sin el oído de ElevenLabs no se queda sorda: sigue con el del navegador, o con el de este PC.
    if(LivOido.dictable||estado.oido.listo){
      sinEscucha=true;
      di(sinCodigo(e)+' Mientras tanto te escucho con el oído '+(LivOido.dictable&&!sinDictado?'del navegador':'de este PC')
        +(LivVela.deMano()?': para interrumpirme, toca mi cara.':': para interrumpirme, pulsa Esc.'),'hace').classList.add('falla');
      return conversa();
    }
    aviso(sinCodigo(e)+' Pulsa el micrófono para reintentarlo.',true);
    if(/^CLAVE_VOZ/.test(e.codigo||''))LivVoces.pide();
  }finally{abriendo=false}
}
// Callar su voz, en cualquier modo. Lo que esté haciendo sigue, y lo que diga se lee.
function callaYa(){
  if(etapa!=='respondiendo'&&!ocupada()&&!ellaSuena())return false;
  if(callada)return true;
  calla();
  if(ocupada())pon('pensando');
  else pon(oreja?'escuchando':'reposo');
  return true;
}
function cuelga(){
  LivVela.acaba();
  if(oreja){
    const c=charla, suya=oreja, segundos=Math.round((performance.now()-c.empezo)/1000), pagados=Math.round(suya.segundos?suya.segundos():segundos);
    oreja=null;charla=null;viva=false;
    clearInterval(c.reloj);
    suya.cierra();
    $('dicho').placeholder=PLACA;
    di('conversación de '+dura(segundos)+(/^scribe/.test(suya.oido)?' · micrófono de ElevenLabs '+dinero(pagados*MICRO_USD,3)+(pagados<segundos-2?' ('+dura(pagados)+' de voz)':''):''),'hace');
    // A la caja negra, para no adivinar: con qué oído, cuántas veces la cortaste y cuántas se oyó a sí misma.
    dame('fluida_apunta',{oido:suya.oido,segundos,turnos:c.turnos,cortes:c.cortes,ecos:c.ecos,caidas:suya.caidas}).catch(()=>{});
    consumoVoz(true);
  }
  viva=false;
  LivOido.suelta_dictado();
  if(etapa==='respondiendo')calla();
  if(!ocupada())pon('reposo');
  else $('mic').classList.remove('oyendo');
}
$('mic').onclick=()=>{if(viva)cuelga();else{sinEscucha=false;conversa()}};
$('parar').onclick=()=>{para()};
// Tocar la cara mientras habla o trabaja la hace callar.
$('nucleo').onclick=()=>{callaYa()};
// Esc la calla si está hablando; si no, vuelve con ella desde el panel que se esté viendo.
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!LivAjustes.abierta()&&!$('tGrande').open&&!(etapa==='respondiendo'&&callaYa()))LivEscenas.vuelve()});
document.addEventListener('dragover',LivAdjuntos.sobre);
document.addEventListener('dragleave',e=>{if(!e.relatedTarget)document.body.classList.remove('soltar')});
document.addEventListener('drop',LivAdjuntos.suelta);

// ───── Conversar escribiendo ─────────────────────
// La barra crece al escribir. Intro manda, como siempre; con Mayúsculas, salta de línea.
$('dicho').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('barra').requestSubmit()}};
$('barra').onsubmit=async e=>{
  e.preventDefault();
  const q=$('dicho').value.trim()||(LivTaller.puestas()?(LivTaller.papeles()?'Mira este archivo.':'Mira esto.'):'');
  if(!q||cerrada)return;
  if(oreja){
    // Con la conversación fluida abierta, lo escrito entra en ella como si lo hubieras dicho.
    $('dicho').value='';
    if(ellaSuena())callaYa();
    pideHablando(q);
    return;
  }
  if(abriendo){aviso('Espera un momento: estoy abriendo el micrófono.');return}
  $('dicho').value='';
  di(q,'pides');
  if(ocupada())return mientrasTrabaja(q);
  await turno('turno',{texto:q});
};

// ───── Cabecera ─────────────────────
// Cuánto hablo cuando me mandas algo: cada letra que digo con ElevenLabs se paga.
$('vozTrabajo').onchange=async()=>{
  try{estado=await dame('voz_trabajo',{cuando:$('vozTrabajo').value})}catch(e){fallo(e)}
  pintaTrabajo();
};
$('modelo').onchange=async()=>{
  try{estado=await dame('modelo',{modelo:$('modelo').value});pintaEstado();
      di('modelo cambiado · conversación nueva','hace')}
  catch(e){fallo(e);if(estado)$('modelo').value=estado.modelo}
};
$('nueva').onclick=async()=>{
  try{await dame('nueva');for(const k of [...$('hablado').children])if(!esChat(k.hilo))k.remove();miraHilos();
      document.body.classList.remove('lee');document.body.classList.remove('mucha');LivTablero.orden('');
      LivEscenas.pon('ella');LivAjustes.llave()}
  catch(e){fallo(e)}
};
// Los formularios necesitan sitio: se abren con ella, no al lado de un panel.
$('hayVersion').onclick=$('hayDanado').onclick=()=>LivAjustes.abre('programa');
$('indClaude').onclick=()=>{abreSaldo(false);LivAjustes.abre('gasto')};
// Lo gastado va en una línea; el detalle, al pulsarla. Se cierra tocando fuera o con Esc.
function abreSaldo(si){$('saldoTodo').hidden=!si;$('saldoBreve').setAttribute('aria-expanded',String(si))}
$('saldoBreve').onclick=()=>abreSaldo($('saldoTodo').hidden);
document.addEventListener('pointerdown',e=>{if(!$('saldoTodo').hidden&&!$('saldos').contains(e.target))abreSaldo(false)});
$('saldos').onkeydown=e=>{if(e.key==='Escape'&&!$('saldoTodo').hidden){e.stopPropagation();abreSaldo(false);$('saldoBreve').focus()}};
for(const cual of ['clave','correo','voz','oye','iniciativa','programa'])$(cual).onclick=()=>LivAjustes.abre(cual);
for(const b of $('ajusteLados').children)b.onclick=()=>LivAjustes.abre(b.dataset.ajuste);
$('ajusteCierra').onclick=LivAjustes.cierra;
$('ajuste').onclose=()=>{LivAtenta.finPrueba();$('ajusteCuerpo').replaceChildren();LivAjustes.dice('')};
$('sonidoVe').onclick=()=>LivEscenas.pon('pc');
// Fuera de LIV y de «Trabajar» no se ve la conversación: lo que haya contestado se lee con este botón.
$('leeDicho').onclick=()=>verHilo(leeHilo||'trabajo');
$('salir').onclick=async()=>{
  if(cerrada)return;
  cuelga();calla();
  if(LivGraba.activa())await LivGraba.termina();           // lo grabado se guarda antes de cerrar
  try{await dame('salir')}catch(e){}
  cerrada=true;
  $('hablado').replaceChildren();
  di('LIV se ha cerrado. Ya puedes cerrar esta ventana.','dice');
  pon('reposo');
};

// ───── La tecla, los avisos y los encargos que acaban ─────────────────────
// Lo que LIV dice sin que le pregunten. Con la voz natural si está; si no está o
// falla, con la de Windows: un aviso mudo no avisa.
// `recordatorio`: uno de la persona, que se oye siempre. Lo demás, solo si no le has pedido que hable solo al consultarle.
function anuncia(dicho,recordatorio=false){
  if(LivGraba.activa())return;             // en plena reunión se queda en la pantalla
  if(!recordatorio&&estado.cuando_habla==='consulta')return;
  callada=false;
  recuerdaDicho(' '+dicho+' ');
  pista=pista.then(async()=>{
    let audio=null;
    if(proActiva()||estado.voz.instalada){
      try{audio=await (await pide('di',{texto:dicho})).blob()}catch(e){}
    }
    if(callada)return;
    if(audio)await suena(audio);else await vozSistema(dicho);
  }).then(()=>{if(ocupada())return;if(!viva)pon('reposo');else if(oreja)pon('escuchando')});
}
// De un encargo se dice su primera frase, y si no salió bien, cuál era. El resto se lee en Archivos.
const COMO_ACABO={fallo:'falló',cortado:'se cortó'};
const ACABO={hecho:()=>'',medias:t=>'Se ha quedado a medias «'+t+'». ',
             tope:t=>'He parado «'+t+'» por el tope de gasto. ',fallo:t=>'No he podido con «'+t+'». ',cortado:()=>''};
// El permiso de micrófono que ve esta ventana. LIV lo deja concedido antes de abrirla; con el
// pulso se cuenta lo que el navegador dice de verdad, y así se sabe si lo ha respetado.
let micro='';
function miraMicro(){
  try{
    navigator.permissions.query({name:'microphone'}).then(p=>{
      micro=p.state;
      p.onchange=()=>{micro=p.state};
    },()=>{});
  }catch(e){}                                             // un navegador que no lo cuenta: no pasa nada
}
// Un archivo con sus datos está roto: se dice una vez por cada uno, y el botón de arriba se queda hasta que elija.
let danadosVistos=[];
function cuentaDanados(hay){
  $('hayDanado').hidden=!hay.length;
  const nuevos=hay.filter(x=>!danadosVistos.includes(x));danadosVistos=hay;
  if(!hay.length&&avisoDe==='danados')aviso();       // ya está resuelto
  if(!nuevos.length)return;
  aviso('En el disco hay algo dañado: '+nuevos.join(', ')+'. El original está guardado. Elige cómo seguir.',true,
    [{texto:'Ver qué hacer',hace:()=>{aviso();LivAjustes.abre('programa')}}]);
  avisoDe='danados';
}
// Los datos que se comparten con el servidor: solo se dice si llevan un rato sin ponerse en común, y una vez.
let enlaceDicho='';
function cuentaEnlace(enlace){
  if(!estado||enlace===undefined)return;
  estado.enlace=enlace;
  const dice=LivNube.tropiezo(estado);
  if(dice&&dice!==enlaceDicho){aviso(dice,true);avisoDe='enlace'}
  else if(!dice&&avisoDe==='enlace')aviso();
  enlaceDicho=dice;
}
let paraPc=null;                                     // en el servidor: cómo va lo pedido al PC, la última vez que se miró
// Una ventana abierta y quieta no es alguien usándola: el servidor se actualiza con ella delante. Pero ni a quien está escribiendo
// ni a un texto a medias se les quita la página.
let tocada=0;
for(const que of ['pointerdown','keydown','input','wheel','touchmove'])document.addEventListener(que,()=>{tocada=Date.now()},{passive:true,capture:true});
const enUso=()=>Date.now()-tocada<15000||[...document.querySelectorAll('textarea')].some(t=>t.offsetParent&&t.value.trim());
async function late(){
  if(cerrada)return;
  let d;
  const vez=LivPestillo.vez();
  try{d=await dame('pulso',{...(micro?{mic:micro}:{}),...(estado?.nube&&enUso()?{uso:true}:{})})}catch(e){return}   // sin servidor se reintenta solo
  if(vez!==LivPestillo.vez())return;                // preguntado antes de poner el PIN: ya no vale
  if(d.echado){LivPestillo.echa(d.avisan);return}
  LivPestillo.suelta();
  sigueSolas(d.solas);
  // Uno muy corto empieza y acaba entre dos latidos: su tarjeta y cómo quedó se piden aparte. Y lo que el disco no dejaba escribir, ya está.
  if((d.esperan||[]).some(n=>!LivPermisos.vista(n)))await traeTarjetas(true);
  if(d.guardado||d.marchan&&LivTrabajos.marchan().some(c=>!d.marchan.includes(c)&&!turnos.has(c)))LivTrabajos.trae();
  llegan([[d.avisos,cuentaAviso],[d.novedades,cuentaNovedad],[d.encargos,e=>e.chat?acabaEncargo(e):cuentaEncargo(e)]]);
  if(d.para_pc!==undefined&&d.para_pc!==paraPc){if(paraPc!==null)LivTrabajos.trae();paraPc=d.para_pc}
  $('hayVersion').hidden=!d.version_nueva;
  cuentaDanados(d.danados||[]);
  cuentaEnlace(d.enlace);
  LivCita.repasa();
  // LIV ha pedido grabar una reunión, o cerrar la que se graba: el micrófono lo tiene esta ventana.
  if(d.graba){if(d.graba.termina)LivGraba.termina();else grabaPedida(d.graba)}
  if(d.llamada&&!viva){sinEscucha=false;conversa()}
  else if(d.llamada&&oreja)callaYa();                // con la conversación abierta, la tecla de llamada la calla
}

// Lo que LIV dice sin que le pregunten: avisos, lo que ha visto sola y los encargos que han acabado. No lo da por dicho hasta que esta
// ventana lo confirma: si algo se corta por el camino, vuelve a llegar con el mismo número, y entonces solo se confirma.
const oidos=new Set();
function llegan(listas){
  const ids=[];
  for(const [lista,cuenta] of listas)for(const x of lista||[]){
    if(!x.id||!oidos.has(x.id)){
      // Si no se puede pintar como toca, que al menos se lea.
      try{cuenta(x)}catch(e){aviso((x.titulo?'«'+x.titulo+'»: ':'')+(x.corto||x.texto||x.dice),true)}
    }
    if(x.id){oidos.add(x.id);ids.push(x.id)}
  }
  if(ids.length)dame('oido',{ids}).catch(()=>{});     // sin confirmar, LIV lo vuelve a dar
}
function cuentaAviso(a){
  // Una cita o una tarea tiene su tarjeta, que se contesta ahí mismo: no se mete en la conversación. Lo demás, sí.
  const tarjeta=(a.cita||a.tarea)&&LivCita.avisa(a);
  if(!tarjeta){
    di((a.cita?'agenda':a.tarea?'recordatorio':'aviso')+(a.tarde?' · era para '+a.tarde:''),'hace');
    di(a.texto,'dice');
  }
  if(!ocupada())anuncia(a.cita||a.tarea?a.texto:'Aviso. '+a.texto,true);
  if(tarjeta)LivParte.fuera(a.texto);
  if(a.cita||a.tarea)vigila();
}
// Lo que hace sola: un archivo que llega a una carpeta vigilada, o una rutina que no ha podido saltar.
function cuentaNovedad(x){
  if(x.resumen||x.asuntos){cuentaSola(x);return}
  if(x.balance){                                     // cómo ha ido el día, o la semana
    di('tu agenda','hace');di(x.texto,'dice');
    const que=x.balance.tramo==='semana'?'El balance de tu semana está listo.':'El balance de tu día está listo.';
    aviso(que,true,[{texto:'Ver',hace:()=>{aviso();LivCita.balance(x.balance.tramo)}},{texto:'Luego',hace:()=>aviso()}],true);
    LivParte.fuera(que);
    if(!ocupada())anuncia(x.texto);
    return;
  }
  if(x.cobro){ensenaCobro(x.cobro,x.texto);return}
  if(x.porcobrar){cuentaPorCobrar(x);return}
  if(x.sincontestar){cuentaSinContestar(x);return}
  if(x.clase==='pedido'){cuentaPedido(x);return}
  if(x.clase==='aprende'){cuentaAprendido(x);return}
  if(x.clase==='correo'){cuentaCorreo(x);return}
  if(x.clase==='pc'){                                // algo que ha pasado en el PC con lo que se le dejó pedido: no gasta voz
    di('tu PC','hace');di(x.texto,'dice');
    aviso(x.corto||x.texto,true,[{texto:'Vale',hace:()=>aviso()},{texto:'Ver',hace:async()=>{aviso();await LivTrabajos.abre('');LivEscenas.pon('charla')}}],true);
    return;
  }
  di(x.clase==='monday'?'encargo · Monday':x.clase==='liv'?x.titulo:(x.clase==='vigila'?'vigilancia · ':x.clase==='reunion'?'reunión · ':'rutina · ')+x.titulo,'hace');
  if(x.clase==='reunion')cuentaReunion();
  if(x.clase==='monday'&&LivEscenas.cual()==='monday')LivMonday.trae();   // el encargo aparece donde se está mirando
  di(x.texto,'dice');
  if(!ocupada())anuncia(x.texto);
  vigila();
}
// Un correo que acaba de llegar: se lee de un vistazo y un clic lo abre. Ni gasta voz ni se mete en la conversación, y no pisa un aviso
// que esté esperando respuesta. En la tablet y el teléfono, con LIV cerrada, lo manda el servidor.
function cuentaCorreo(x){
  const abre=()=>{aviso();LivEscenas.paso({ok:true,pedido:true,tema:'correo',correo:x.correo})};
  LivEscenas.llega_correo();
  if($('aviso').hidden||$('aviso').classList.contains('calmado'))aviso(x.titulo+' · '+x.texto,false,[{texto:'Ver',hace:abre},{texto:'Vale',hace:()=>aviso()}],true);
  if(!estado?.nube)LivParte.fuera(x.texto,{titulo:x.titulo,tag:'liv-correo',abre});
  vigila();
}
// Se ha entrado tocando un aviso de la tablet o el teléfono: se abre lo suyo. true si ya está; null si no había red: se vuelve a intentar.
async function abreAviso(id,basta){
  let x;
  try{x=(await dame('nube',{avisos:{abre:id}})).avisos.abre}
  catch(e){
    if(e.codigo==='SESION_FUERA')return false;
    if(!e.codigo&&!basta){aviso('No llego a LIV ahora mismo. Lo abro en cuanto pueda.',true);return null}
    fallo(e);return true;
  }
  if(!x)return true;                                 // de hace días: se queda donde estaba
  LivAjustes.cierra();
  aviso();
  // Un recordatorio se dice en voz alta aunque se haya entrado tocándolo. Si además llega por el latido, ya está dicho.
  if(x.di&&!oidos.has(id)){oidos.add(id);anuncia(x.di,true)}
  if(x.que==='chat'){await verHilo(x.chat);return true}
  if(x.que==='tarea'){LivEscenas.paso({ok:true,pedido:true,tema:'agenda',dia:x.tarea.para});await LivCita.abre({clase:'tarea',n:x.tarea.n,dia:x.tarea.para});return true}
  if(x.que==='cita'){LivEscenas.paso({ok:true,pedido:true,tema:'agenda',dia:x.dia});await LivCita.abre({clase:'cita',n:x.n,dia:x.dia});return true}
  if(x.que==='balance'){LivEscenas.pon('agenda');await LivCita.balance('dia');return true}
  if(x.que==='correo'){LivEscenas.paso({ok:true,pedido:true,tema:'correo',correo:x.correo});return true}
  if(x.que==='dia')LivEscenas.paso({ok:true,pedido:true,tema:'agenda',dia:x.dia});
  else if(x.que==='pc_pedido'){await LivTrabajos.abre('');LivEscenas.pon('charla')}
  else LivEscenas.pon(x.que);
  aviso(x.titulo+' · '+x.texto,true,[{texto:'Vale',hace:()=>aviso()}],true);
  return true;
}
// En la tablet y el teléfono LIV se actualiza sola en el servidor: cada uno lo dice una vez, al abrirse. En el PC lo dice LIV.
function estrena(){
  const partes=v=>String(v).split('.').map(Number), antes=(()=>{try{return localStorage.getItem('liv-version')}catch(e){return estado.version}})();
  if(antes===estado.version)return;
  try{localStorage.setItem('liv-version',estado.version)}catch(e){return}
  if(antes==='')return;                              // recién dado de alta
  if(antes!==null){const [a,b]=[partes(antes),partes(estado.version)],i=b.findIndex((n,k)=>n!==a[k]);if(!(b[i]>(a[i]||0)))return}
  aviso('Me he actualizado a la '+estado.version+'. '+[navigator.maxTouchPoints>0?estado.movil:'',estado.trae].filter(Boolean).join(' '),true,[{texto:'Vale',hace:()=>aviso()}],true);
}
// Algo que ha aprendido sola: se enseña con su vuelta atrás, y no se dice en voz alta.
function cuentaAprendido(x){
  if(!x.chat)di(x.texto,'hace');
  aviso(x.texto,true,[{texto:'Vale',hace:()=>aviso()},
    {texto:'Deshacer',hace:async()=>{try{await dame('aprende',{que:'quita',n:x.leccion});aviso('Olvidado.',false,[],true)}catch(e){fallo(e)}}},
    {texto:'Ver',hace:()=>{aviso();LivAjustes.abre('aprende')}}],true);
}
function cuentaEncargo(e){
  const suya=e.origen==='rutina';
  di((suya?'rutina · ':'encargo · ')+e.titulo+(e.como==='hecho'?'':' · '+(COMO_ACABO[e.como]||'a medias')),'hace');
  const corto=e.corto||e.dice;
  di(suya||estado.nube?e.dice:corto,'dice');            // en el servidor no hay «Archivos» donde mirarlo
  if(e.ojo)di(e.ojo,'hace').classList.add('falla');          // lo que pudo quedar a medias se ve siempre; en voz alta, solo lo corto
  if(e.maqueta)ensenaMaqueta(e.maqueta);
  else if(!suya&&!estado.nube&&!e.ojo&&e.dice.length>corto.length+3)di('el detalle está en «Archivos»','hace');
  // Una rutina que sale bien no se anuncia: se dice lo que tenía que decir.
  const dicho=suya?(e.como==='hecho'?e.dice:'No he podido terminar la rutina '+e.titulo+'. '+e.dice)
    :(ACABO[e.como]||ACABO.hecho)(e.titulo)+corto;
  if(!ocupada())anuncia(dicho);
  vigila();
}

// Un modelo encargado desde un chat: lo que cuenta queda en ese chat, y si no lo tienes delante, se avisa.
function acabaEncargo(e){
  const abierto=LivTrabajos.abierto()===e.chat, corto=e.corto||e.dice;
  LivTrabajos.trae();
  if(abierto){
    for(const [texto,clase] of [['encargo · '+e.titulo+(e.como==='hecho'?'':' · '+(COMO_ACABO[e.como]||'a medias')),'hace'],[e.dice,'dice'],...(e.ojo?[[e.ojo,'hace falla']]:[])]){
      const p=document.createElement(clase==='dice'?'div':'p');
      p.className=clase;
      if(clase==='dice')LivFormato.pinta(p,texto);else p.textContent=texto;
      $('hablado').append(deHilo(p,e.chat));
    }
    miraHilos();$('hablado').scrollTop=$('hablado').scrollHeight;
  }
  if(e.maqueta)ensenaMaqueta(e.maqueta);
  else if(!seVe(e.chat))aviso('«'+LivTrabajos.titulo(e.chat)+'»: '+corto+(e.ojo?' '+e.ojo:''),true,[{texto:'Ver',hace:()=>{aviso();verHilo(e.chat)}}],true);
  if(!ocupada())anuncia((ACABO[e.como]||ACABO.hecho)(e.titulo)+corto);
  vigila();
}

// ───── Grabar una reunión ─────────────────────
// Graba esta ventana, que es quien tiene el micrófono. Mientras graba, LIV no escucha ni habla: si no,
// contestaría a lo que se dice en la reunión, y su voz saldría en ella.
async function grabaReunion(o){
  if(cerrada)return null;
  cuelga();
  if(etapa==='respondiendo'||sonando)calla();
  const d=await LivGraba.empieza(o);
  di('grabando · '+(LivGraba.estado()||{}).titulo,'hace');
  pon('reposo');vigila();
  return d;
}
// Pedida por voz o por escrito: se deja que LIV acabe de decirlo, y entonces se empieza.
async function grabaPedida(p){
  for(let n=0;n<40&&(n<6||ocupada()||ellaSuena()||etapa==='respondiendo');n++)await new Promise(r=>setTimeout(r,250));
  LivEscenas.pon('reuniones');
  try{await grabaReunion({titulo:p.titulo,proyecto:p.proyecto})}catch(e){fallo(e)}
}
function pintaGraba(e){
  $('grabando').hidden=!e;
  if(e){
    const s=e.segundos, dos=n=>String(n).padStart(2,'0');
    $('grabandoReloj').textContent=(s>=3600?Math.floor(s/3600)+':'+dos(Math.floor(s/60)%60):Math.floor(s/60))+':'+dos(s%60);
    $('grabandoFin').disabled=!!e.cerrando;
  }
  LivReuniones.graba(e);
  if(!e&&!viva&&!ocupada())pon('reposo');
}
LivGraba.conecta({
  reunion:cuerpo=>dame('reunion',cuerpo),
  trozo:async(n,parte,datos)=>(await pide('reunion_audio',datos,'application/octet-stream',{'X-Reunion':String(n),'X-Parte':String(parte)})).json(),
  cambia:pintaGraba,
  fin:f=>{
    di(f.guardada?'reunión grabada':'reunión sin guardar','hace');
    if(f.porque)aviso(sinCodigo(f.porque),true);
    else if(f.faltan)aviso('LIV no ha contestado a tiempo y faltan los últimos segundos de la reunión.',true);
    vigila();
  },
});
$('grabandoVer').onclick=()=>LivEscenas.pon('reuniones');
$('grabandoFin').onclick=()=>LivGraba.termina();
// Lo que cuesta un acta se gasta aparte, sin turno que lo cuente: se vuelve a mirar.
function cuentaReunion(){
  dame('estado').then(e=>{estado=e;gasto(e.gasto.usd)}).catch(()=>{});
  if(estado&&estado.voz_pro&&estado.voz_pro.clave)consumoVoz(true);
  if(LivEscenas.cual()==='reuniones')LivReuniones.trae();
}
// El Word del acta, puesto para adjuntar, y el correo empezado: a quién va lo dices tú.
async function actaCorreo(n,titulo){
  await dame('reunion',{correo:n});
  await LivAdjuntos.mira();
  LivEscenas.pon('correo');
  MANOS.escribe('Mándale el acta de «'+titulo+'» a ');
}

// Lo que pintan los paneles. Con el de tu PC a la vista se mide cada dos segundos; sin él,
// el PC no se mide y lo demás (tus citas, tus avisos, el tiempo) se mira de tarde en tarde.
// Con la ventana minimizada no se pide nada.
const PANELES=2000, CALMA=window.LIV_CALMA||20000;
let vista=0;
async function vigila(){
  if(cerrada||!llave||document.hidden||LivPestillo.echado())return;
  vista=Date.now();
  let d;
  try{d=await dame('tablero',LivTablero.visible()?{}:{ligero:true})}catch(e){return}
  LivTablero.pinta(d);
  LivEscenas.pinta(d);
}
function ronda(){return LivTablero.visible()||Date.now()-vista>=CALMA?vigila():null}
const logos=new Map();                 // los de sus empresas, ya traídos: empresa y sello -> dirección
const MANOS={
  // El membrete de cada empresa: sus textos, su logo y verlo. Lo que falle se devuelve, para que lo diga su hoja.
  membrete:cuerpo=>dame('membrete',cuerpo),
  firma:(caja,cuenta)=>LivBuzon.pie(caja,cuenta),
  ponLogo:async(empresa,archivo)=>(await pide('membrete',await LivBuzon.paraFirma(archivo),'application/octet-stream',{'X-Empresa':encodeURIComponent(empresa)})).json(),
  formato:cuerpo=>dame('formato',cuerpo),
  ponFormato:async(empresa,archivo)=>(await pide('formato',archivo,'application/octet-stream',{'X-Nombre':encodeURIComponent(archivo.name),'X-Empresa':encodeURIComponent(empresa)})).json(),
  logo:(empresa,sello)=>{
    const cual=empresa+' '+sello;
    if(!logos.has(cual))logos.set(cual,pide('membrete_ve',{empresa}).then(r=>r.blob()).then(b=>URL.createObjectURL(b)).catch(e=>{logos.delete(cual);throw e}));
    return logos.get(cual);
  },
  // Un clic en un acceso o en un archivo: lo abre este PC, de su propia lista.
  abre:async(que,n,nombre)=>{try{await dame('tablero_abre',{que,n,nombre})}catch(e){fallo(e)}vigila()},
  tecla:async accion=>{try{await dame('sonido',{accion})}catch(e){fallo(e)}},
  // Traer una ventana delante: solo si este PC la tiene abierta ahora.
  ventana:async asa=>{try{await dame('procesos',{ve:asa})}catch(e){fallo(e)}},
  ventanas:async ver=>{try{LivTablero.pinta(await dame('tablero_ventanas',{ver}))}catch(e){fallo(e)}},
  // Una frase a un clic entra como si la hubieras escrito.
  di:frase=>{$('dicho').value=frase;$('barra').onsubmit({preventDefault(){}})},
  // Los encargos aparte: parar uno en marcha, o leer lo que sacó uno terminado.
  encargoPara:async n=>{try{LivTablero.pinta(await dame('encargo_para',{n}))}catch(e){fallo(e)}},
  encargoVer:e=>{di('encargo · '+e.titulo,'hace');di(e.dice,'dice')},
  // Quitar una rutina o una vigilancia de carpeta.
  rutinaQuita:async n=>{try{LivTablero.pinta(await dame('rutina_quita',{n}))}catch(e){fallo(e)}},
  // Las tareas: añadir una, marcarla hecha o borrarla con un clic. Se guardan en este PC; no pasa por Claude.
  tarea:async cuerpo=>{try{const d=await dame('tarea',cuerpo);LivTablero.pinta(d);LivEscenas.pinta(d)}catch(e){fallo(e)}},
  // Lo mismo desde la ficha de la tarea: lo que falle se devuelve, para que lo diga junto a lo escrito.
  apunta:async cuerpo=>{const d=await dame('tarea',cuerpo);LivTablero.pinta(d);LivEscenas.pinta(d)},
  // Un clic en una tarea, esté donde esté, la abre en su ficha, que vive en la agenda.
  editaTarea:t=>{LivEscenas.pon('agenda');LivTareas.edita(t)},
  nuevaTarea:o=>{LivEscenas.pon('agenda');LivTareas.nueva(o)},
  agenda:()=>LivEscenas.pon('agenda'),
  // El día marcado en el calendario es el de la tarea que se está escribiendo: no se vuelve a pedir.
  diaElegido:(dia,clic)=>LivTareas.dia(dia,clic),
  // Los contactos: añadir a alguien, cambiar sus datos o borrarlo. Se guardan en este PC; no pasa por Claude.
  // Lo que falle se devuelve, para que la ficha lo diga junto al dato que no vale.
  contacto:cuerpo=>dame('contacto',cuerpo),
  cobro:cobroDeCorreo,
  pide:pedidoDeCorreo,
  // Los proyectos: apuntar uno, cambiarlo, añadirle una tarea, una nota, gente o su carpeta. Se guardan
  // en este PC; no pasa por Claude. Lo que falle se devuelve, para que la ficha lo diga.
  proyecto:cuerpo=>dame('proyecto',cuerpo),
  // El cuaderno: apuntar, escribir en una nota, quitarla o abrirla en este PC. No pasa por Claude.
  cuaderno:cuerpo=>dame('cuaderno',cuerpo),
  // Las boletas de honorarios: tampoco pasan por Claude. Un archivo dice para qué es: el informe, una boleta o el comprobante del F29.
  boletas:cuerpo=>dame('boletas',cuerpo),
  subeBoleta:async(archivo,para,cual)=>(await pide('boletas',archivo,'application/octet-stream',{'X-Nombre':encodeURIComponent(archivo.name),'X-Para':para,'X-Cual':cual||''})).json(),
  // Elegir la carpeta de un proyecto: se anda por las que hay dentro de tu carpeta de usuario.
  carpetas:ruta=>dame('proyecto_carpetas',{ruta}),
  // Un clic en la carpeta de un proyecto o en uno de sus archivos: lo abre este PC.
  proyectoAbre:async(n,rel)=>{const r=await dame('proyecto_abre',{n,rel});di('proyecto · '+r.dice,'hace');vigila();return r},
  // El panel de Monday: recorrerlo, elegir tableros, corregir una nota, o cambiar una tarea con tu mano.
  monday:cuerpo=>dame('monday',cuerpo),
  tabla:cuerpo=>dame('monday_tabla',cuerpo),
  archivo:async(donde,a)=>(await pide('monday_archivo',a,'application/octet-stream',{'X-Tablero':donde.tablero,'X-Tarea':donde.tarea,
    'X-Columna':encodeURIComponent(donde.columna),'X-Nombre':encodeURIComponent(a.name)})).json(),
  guia:async a=>(await pide('monday_guia',a,'application/octet-stream',{'X-Nombre':encodeURIComponent(a.name)})).json(),
  // Las reuniones: grabar, traer un audio, y lo que se hace con su acta. El audio va de la ventana a este PC.
  reunion:cuerpo=>dame('reunion',cuerpo),
  // Los archivos: la lista, uno por dentro y a dónde se lleva. Se dice cuál por la clave que ha dado este PC.
  archivos:cuerpo=>dame('archivos',cuerpo),
  vistaArchivo:async(id,pagina)=>{const r=await pide('archivo_vista',{id,pagina});return {paginas:Number(r.headers.get('X-Paginas'))||1,url:URL.createObjectURL(await r.blob())}},
  miraAdjuntos:()=>LivAdjuntos.mira(),
  oyeReunion:async n=>URL.createObjectURL(await(await pide('reunion_oye',{n})).blob()),
  graba:o=>grabaReunion(o),
  grabaTermina:()=>LivGraba.termina(),
  grabaDescarta:()=>LivGraba.descarta(),
  traeAudio:(archivo,proyecto,avance)=>LivGraba.trae(archivo,proyecto,avance),
  actaCorreo:(n,titulo)=>actaCorreo(n,titulo),
  // Un clic en una cita o en una tarea de la agenda: su ficha, con el trabajo donde se pidió, y completarla o postergarla.
  cita:(n,dia)=>LivCita.abre({clase:'cita',n,dia}),
  veTarea:t=>LivCita.abre({clase:'tarea',n:t.n,dia:t.para}),
  // Lo que pide el panel de un tema: el mes de la agenda o el buzón. Va del PC a la ventana, no al modelo.
  escena:cuerpo=>dame('escena',cuerpo),
  repasaCorreo:cuerpo=>dame('correo_repasa',cuerpo),
  llega:cual=>{LivPermisos.escena(cual);miraHilos();miraTurno();if(cual==='charla'){LivTrabajos.trae();if(LivTrabajos.abierto()==='otras'&&!yendo&&!hayDe('trabajo'))LivTrabajos.abre('')}if(avisoDe==='trabajo'&&cual==='charla')aviso()},
  esTrabajo:()=>esTrabajo(),
  // Dejar una frase empezada en la barra, para que la acabes tú.
  chat:id=>{LivEscenas.pon('charla');LivTrabajos.abre(id)},chatNuevo:async de=>{if(await LivTrabajos.deProyecto(de))LivEscenas.pon('charla')},
  avisa:(texto,botones)=>aviso(texto,false,botones,!!botones),
  escribe:texto=>{LivEscenas.escribir(true);$('dicho').value=texto;$('dicho').focus()},
  calla:()=>callaYa(),
  ajuste:cual=>LivAjustes.abre(cual),
  procesos:cuerpo=>dame('procesos',cuerpo),
  hayVoz:()=>proActiva(),pruebaVoz:()=>LivVoces.prueba(estado.voz_pro.voz),
  ponCorreo:()=>LivAjustes.abre('correo'),
  adjunta:archivos=>LivAdjuntos.pon(archivos),
  // Las imágenes y los adjuntos del correo que se ve. Van del PC a la ventana; no pasan por el modelo.
  imagen:async cuerpo=>URL.createObjectURL(await(await pide('correo_imagen',cuerpo)).blob()),
  // Las que el correo tiene en internet: solo si pides verlas. Y un enlace suyo, en tu navegador, con tu clic.
  remota:async cuerpo=>URL.createObjectURL(await(await pide('correo_remota',cuerpo)).blob()),
  enlace:cuerpo=>dame('correo_enlace',cuerpo),
  borraCorreo:cuerpo=>dame('correo_borra',cuerpo),
  // Un correo que has escrito tú aquí: sale con tu clic, sin pasar por Claude. A LIV solo se le cuenta que lo has enviado.
  envia:async cuerpo=>{
    if(LivAdjuntos.subiendo())throw Error('Espera a que termine de subir lo que adjuntas.');
    let r;
    const sello=LivAdjuntos.sello();       // los adjuntos que se ven al pulsar: si al salir ya son otros, no sale
    try{r=await dame('correo_envia',{...cuerpo,...(sello?{lleva:sello}:{})})}
    catch(e){if(e.codigo==='ADJUNTO_CAMBIADO')LivAdjuntos.mira();if(/^CORREO_(DUDA|SIN_ACLARAR)$/.test(e.codigo||''))traeDudas();throw e}      // su tarjeta, para decir si salió
    LivAdjuntos.mira();
    return r;
  },
  // Antes de enviar: los avisos y los archivos de la carpeta del proyecto. Los adjuntos de un correo que reenvías.
  antes:cuerpo=>dame('correo_antes',cuerpo),
  recuerda:k=>recuerdaPago(k),
  adjuntosDe:async(n,carpeta)=>{const r=await dame('correo_bandeja',{de:n,carpeta});await LivAdjuntos.mira();return r},
  lleva:()=>LivAdjuntos.mira(),
  quitaAdjunto:async nombre=>{const a=LivAdjuntos.puestos().archivos.find(x=>x.nombre===nombre);if(a)await LivAdjuntos.quita(a.n)},
  suelta:url=>{try{URL.revokeObjectURL(url)}catch(e){}},
  adjunto:cuerpo=>dame('correo_adjunto',cuerpo),
  carpeta:()=>dame('correo_carpeta'),
  // Los programas conectados: lo que se pulsa en su panel, y la última imagen que ha devuelto uno.
  conexion:cuerpo=>dame('conexion',cuerpo),
  programaImagen:async n=>URL.createObjectURL(await(await pide('conexion_imagen',{n})).blob()),
  refresca:()=>vigila(),
};
async function arranca(){
  // El tiempo: lo unico de los paneles que sale del PC, y solo cuando escribes tu ciudad.
  LivCielo.arranca({
    abre:()=>LivEscenas.alterna('tiempo'),
    busca:ciudad=>dame('tiempo_busca',{ciudad}),
    pon:async sitio=>{try{LivTablero.pinta(await dame('tiempo_pon',sitio))}catch(e){fallo(e)}},
    quita:async()=>{try{LivTablero.pinta(await dame('tiempo_quita'))}catch(e){fallo(e)}},
  });
  LivTablero.arranca(MANOS);
  LivEscenas.arranca(MANOS);
  LivCita.arranca({pide:datos=>dame('balance',datos),cambia:()=>{LivEscenas.refresca_agenda();vigila()},
    chat:id=>MANOS.chat(id),obra:o=>LivEscenas.abre_entrega(o),edita:t=>MANOS.editaTarea(t),dice:(texto,botones)=>aviso(texto,false,botones,true),
    // La cita, en el programa de calendario de este PC, para guardarla allí.
    calendario:async n=>{try{await dame('agenda_abre',{n});aviso('Abierta en tu programa de calendario: pulsa guardar allí para que quede.',false,[],true)}catch(e){fallo(e)}}});
  LivSonido.arranca({nivel:v=>LivTablero.micro(v),ocupado:()=>!!(viva||abriendo||LivGraba.activa())}).catch(()=>{});
  LivAtenta.arranca({
    pregunta:async(pcm,empieza)=>LivAtenta.deApp?LivAtenta.deApp.pregunta(pcm,empieza):(await pide('oye',pcm,'application/octet-stream',empieza?{'X-Empieza':'1'}:{})).json(),
    libre:()=>!!estado&&!viva&&!abriendo&&!cerrada&&!LivGraba.activa()&&!LivPestillo.echado(),
    llama:async()=>{sinEscucha=false;LivAtenta.tono();try{await conversa()}finally{if(!viva)LivAtenta.suelta()}},
    cambia:(que,e)=>{if(etapa==='reposo')$('estado').textContent=rotulo('reposo');if(e)aviso('«Oye LIV» se ha apagado. '+sinCodigo(e),true)},
  });
  LivInforme.arranca({pide:cuerpo=>dame('informe',cuerpo),prepara:a=>LivTaller.prepara(a),grande:(u,t)=>LivTaller.grande(u,t),
    sube:async(chat,marca,imagen,nombre)=>(await pide('informe',imagen,'application/octet-stream',{'X-Chat':chat,'X-Marca':encodeURIComponent(marca),'X-Nombre':encodeURIComponent(nombre)})).json(),
    foto:async(chat,n)=>URL.createObjectURL(await(await pide('informe_foto',{chat,n})).blob()),logo:MANOS.logo,
    fallo:e=>sinCodigo(e),espera:()=>[...$('hablado').children].some(k=>esPermiso(k)&&esChat(k.hilo))});
  LivPlanos.arranca({pide:cuerpo=>dame('planos',cuerpo),fallo:e=>sinCodigo(e)});
  LivTaller.arranca({
    pide:cuerpo=>dame('taller',esChat(LivTrabajos.abierto())?{...cuerpo,chat:LivTrabajos.abierto()}:cuerpo),
    sube:async(imagen,nombre)=>(await pide('taller_imagen',imagen,'application/octet-stream',{'X-Nombre':encodeURIComponent(nombre)})).json(),
    quita:n=>dame('taller_imagen',{quita:n}),
    // Un Word, un Excel o un PDF: solo en el PC, que es donde se guarda y se lee.
    papeles:()=>!!estado&&!estado.nube,quitaPapel:n=>dame('taller_archivo',{quita:n}),
    subePapel:async archivo=>(await pide('taller_archivo',archivo,'application/octet-stream',{'X-Nombre':encodeURIComponent(archivo.name)})).json(),
    mira:()=>dame('sketchup_mira',{chat:esChat(LivTrabajos.abierto())?LivTrabajos.abierto():''}),
    // Las capturas de un pago, con lo que haya escrito de él: su tarjeta sale donde está ella.
    paga:async()=>{
      await LivTaller.listas();
      const c=await dame('cobros',{que:'prepara',captura:true,dicho:$('dicho').value.trim()});
      $('dicho').value='';await verOtras();ensenaCobro(c);
    },
    foto:MANOS.programaImagen,di:MANOS.di,fallo:e=>aviso(sinCodigo(e),true),
    barra:()=>LivEscenas.escribir(true),abre:()=>LivEscenas.pon('charla'),planos:LivPlanos.pinta,
    chat:()=>esChat(LivTrabajos.abierto())?LivTrabajos.abierto():'',
    informe:(d,suyo)=>{if(suyo===(esChat(LivTrabajos.abierto())?LivTrabajos.abierto():''))LivInforme.pinta(suyo,d)},
    conecta:cual=>{LivEscenas.pon('conexiones');LivConexiones.elige(cual)},
    reconecta:programa=>dame('conexion',{programa,hace:'conecta'}),ahora:LivAhora.trae,
  });
  LivCompara.arranca({pide:cual=>dame('plano_visto',{cual})});
  LivAhora.arranca({
    chat:()=>esChat(LivTrabajos.abierto())?LivTrabajos.abierto():'',piezas,turno:chat=>turnos.get(chat)||null,ultimo:chat=>gastados.get(chat)||null,
    como:chat=>LivTrabajos.como(chat),chatDelante:()=>LivInforme.ve('chat'),
  });
  pon('reposo');
  if(!llave&&location.protocol==='https:'){location.replace('/');return}
  if(!llave){aviso('Abre LIV con su icono, o con INICIAR_LIV.cmd, y usa la ventana que aparece.',true);return}
  LivPestillo.conecta({pide:datos=>dame('pestillo',datos),calla:()=>{cuelga();if(ocupada()||ellaSuena())callaYa()},
    dice:texto=>{if(estado)anuncia(texto,true)},
    abierta:d=>{
      if(d.quitado)aviso('Has entrado con tu código, así que ya no hay PIN. Pon otro en Ajustes, «PIN de entrada».',true);
      if(estado){late();vigila()}
    }});
  alEchar(()=>LivPestillo.echa());
  for(;;){
    try{estado=await dame('estado');break}
    catch(e){
      if(e.codigo!=='PESTILLO'){fallo(e);return}
      // Con el PIN sin poner la ventana sigue dando señales: si no, LIV creería que se ha cerrado.
      const da=setInterval(late,PULSO);
      late();
      await LivPestillo.espera();
      clearInterval(da);
    }
  }
  pintaEstado();
  // Con el estado ya leído, no antes: si no, nunca se entera de que la tienes encendida.
  const suHoja=[...$('ajusteLados').children].find(b=>b.dataset.ajuste==='oye');
  estado.oye=orejaSuya();
  const hayOye=!!(estado.oye&&estado.oye.hay);
  if(hayOye&&estado.nube)document.body.dataset.oreja='';
  $('oye').hidden=!hayOye;if(suHoja)suHoja.hidden=!hayOye;
  LivAtenta.pon(hayOye&&estado.oye.puesto);
  LivAdjuntos.tira($('correoLleva'));
  LivAdjuntos.tira($('rLleva'),{en:'hoja',alPintar:()=>LivAntes.mira()});
  if(correoPuesto())LivAdjuntos.mira();
  pon('reposo');
  await LivTrabajos.arranca({alDia:()=>LivAhora.pinta(),dame,fallo:e=>aviso(sinCodigo(e),true),cambia:cambiaChat,viva:id=>turnos.has(id)&&turnos.get(id).entero,
    empiezan:()=>{if(avisoDe==='quedan')aviso();return late()},
    taller:()=>LivTaller.trae(),programa:cual=>LivTaller.trae({programa:cual}),
    escribe:frase=>{$('trLista').classList.remove('a-la-vista');LivEscenas.escribir(true);if(frase)$('dicho').value=frase;$('dicho').focus()}});
  await retoma();                                  // después de «reposo»: si LIV seguía trabajando, es lo que se tiene que ver
  if(estado.nube){
    if(!LivAvisa.tocados(abreAviso))estrena();
    // Lo que se ofrece no tapa lo que ya se está diciendo: se ofrecerá la próxima vez.
    LivAvisa.conecta({pide:c=>dame('nube',c),aviso:(texto,botones=[])=>{if(!botones.length||$('aviso').hidden)aviso(texto,!!texto,botones,true)}});
  }
  miraMicro();
  setInterval(late,PULSO);
  setInterval(ronda,PANELES);
  vigila();
  esperaVoz();
}
// Al abrir, la voz y el oído tardan unos segundos en cargarse en la gráfica. Si
// hablas antes, esa primera respuesta espera a que acaben: mejor decirlo.
const CARGANDO='Cargando la voz y el oído en la gráfica… Si me hablas ya, la primera respuesta tarda más.';
const CARGANDO_MIA='Cargando mi voz en la gráfica… Mientras tanto hablo con la del navegador.';
const cargandoDice=()=>estado.modo==='local'?CARGANDO:CARGANDO_MIA;
// Solo en el modo «en este PC»: en línea no se carga nada, aunque la voz natural
// esté instalada. Decir «cargando» ahí era mentira, y asustaba para nada.
const cargaVoz=()=>estado&&(estado.modo==='local'||vozMiaPuesta())&&estado.voz.instalada&&!estado.voz.viva&&!estado.voz.porque&&!estado.voz.reposo;
let esperando=0;
async function esperaVoz(cada=2000,veces=90){
  esperando++;
  for(let n=0;n<veces&&cargaVoz();n++){
    if($('aviso').hidden)aviso(cargandoDice(),true);
    await new Promise(r=>setTimeout(r,cada));
    try{estado=await dame('estado')}catch(e){break}
  }
  esperando--;
  if([CARGANDO,CARGANDO_MIA].includes($('aviso').textContent))aviso();
  lecturas();lentitud();
}
arranca();
