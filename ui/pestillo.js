'use strict';
/* El PIN de la ventana de LIV en este PC: la pantalla que lo pide y su hoja en Ajustes. Quien decide si esta echado es LIV
   (nucleo/pestillo.py), que no da nada a la ventana hasta que se pone; aqui solo se tapa lo que ya estuviera pintado.
     LivPestillo.conecta(manos)      una vez: {pide(datos), calla(), dice(texto), abierta(d)}
     LivPestillo.echa(avisan)        tapar la ventana y pedirlo. `avisan`: cuantos avisos esperan, si se sabe
     LivPestillo.suelta()            LIV dice que ya no lo esta (se puso en otra ventana)
     LivPestillo.echado(), espera()  la segunda se cumple cuando se abre
     LivPestillo.vez()               sube cada vez que se abre: lo que se pregunto antes ya no vale
     LivPestillo.ajustes({pide, pon, ocupada}) */
const LivPestillo = (() => {
const $ = id => document.getElementById(id);
const crea = (tag, clase, texto) => { const e = document.createElement(tag); if(clase) e.className = clase; if(texto) e.textContent = texto; return e; };
const llano = e => String((e && e.message) || 'No se ha podido hacer.').replace(/\s*\[[A-Z][A-Z0-9_]+\]$/, '');
let m = null, echado = false, veces = 0, avisos = -1, olvido = false, esperan = [];

function mal(texto){ $('pestilloMal').textContent = texto; $('pestilloMal').hidden = !texto; }
function rotula(){
  $('pestilloQue').textContent = olvido ? 'Entra con tu código' : 'Pon tu PIN';
  $('pestilloDice').textContent = olvido ? 'Es el código de recuperación que te di al poner el PIN. Al entrar con él, el PIN se quita y puedes poner otro.' : 'LIV sigue trabajando mientras tanto.';
  $('pestilloRotulo').textContent = olvido ? 'Código de recuperación' : 'PIN';
  $('pestilloOlvido').textContent = olvido ? 'Volver al PIN' : 'No recuerdo el PIN';
  $('pestilloPin').inputMode = olvido ? 'text' : 'numeric';
  $('pestilloPin').type = olvido ? 'text' : 'password';          // un codigo se copia letra a letra: que se vea
  $('pestilloPin').value = '';
  mal('');
}
function conecta(manos){
  m = manos;
  const hoja = $('pestillo');
  hoja.addEventListener('cancel', e => e.preventDefault());
  hoja.addEventListener('close', () => { if(echado) hoja.showModal(); });            // Esc dos veces la cierra: vuelve
  $('pestilloOlvido').onclick = () => { olvido = !olvido; rotula(); $('pestilloPin').focus(); };
  $('pestilloForma').onsubmit = async e => {
    e.preventDefault();
    const pin = $('pestilloPin').value.trim();
    if(!pin || $('pestilloEntra').disabled) return;
    $('pestilloEntra').disabled = true; mal('');
    try{ const d = await m.pide({que:'entra', pin}); $('pestilloEntra').disabled = false; suelta(d); }
    catch(x){ $('pestilloEntra').disabled = false; mal(llano(x)); $('pestilloPin').value = ''; $('pestilloPin').focus(); }
  };
}
function echa(cuantos){
  if(!echado){
    echado = true; olvido = false; avisos = -1;
    rotula();
    $('pestilloHay').hidden = true;
    m.calla();
    if(!$('pestillo').open) $('pestillo').showModal();
    $('pestilloPin').focus();
  }
  if(typeof cuantos !== 'number') return;
  $('pestilloHay').hidden = !cuantos;
  $('pestilloHay').textContent = cuantos === 1 ? 'Hay un aviso esperándote.' : 'Hay ' + cuantos + ' avisos esperándote.';
  if(avisos >= 0 && cuantos > avisos) m.dice('Tienes un aviso. Pon tu PIN para verlo.');   // lo que dice no se cuenta en voz alta
  avisos = cuantos;
}
function suelta(d){
  if(!echado) return;
  echado = false; veces++;
  $('pestilloPin').value = '';
  $('pestillo').close();
  const van = esperan; esperan = [];
  for(const sigue of van) sigue();
  m.abierta(d || {});
}
const espera = () => echado ? new Promise(r => esperan.push(r)) : Promise.resolve();

/* ---------- la hoja de Ajustes ---------- */
const RATOS = [[5, '5 minutos'], [15, '15 minutos'], [30, 'media hora'], [60, 'una hora'], [0, 'nunca: solo al abrir LIV']];
async function ajustes(a){
  const caja = crea('div', 'pr-caja nu-caja');
  let d = null, dice = '', esMal = false, espera = false, abre = '', codigo = '';
  const uno = (texto, que, lleno) => { const b = crea('button', lleno ? 'lleno' : '', texto); b.type = 'button'; b.disabled = espera; b.onclick = que; return b; };
  async function haz(datos, texto){
    if(espera) return false;
    espera = true; dice = ''; esMal = false;
    let bien = true;
    try{ d = await a.pide(datos); dice = texto || ''; if(datos.que) abre = ''; if(d.codigo) codigo = d.codigo; }
    catch(e){ dice = llano(e); esMal = true; bien = false; }
    espera = false; dibuja();
    return bien;
  }
  function forma(campos, boton, manda){
    const f = crea('form', 'nu-forma'), van = {};
    for(const [cual, rotulo] of campos){
      const l = crea('label', '', rotulo), i = crea('input');
      i.type = 'password'; i.inputMode = 'numeric'; i.autocomplete = 'off'; i.maxLength = 12;
      l.append(i); f.append(l); van[cual] = i;
    }
    const b = uno(boton, null, true); b.type = 'submit';
    f.append(b);
    f.onsubmit = e => {
      e.preventDefault();
      if(van.otro && van.otro.value !== van.pin.value){ dice = 'Los dos PIN no son iguales.'; esMal = true; aviso.textContent = dice; aviso.className = 'pr-mal'; return false; }
      return manda(Object.fromEntries(Object.entries(van).map(([k, i]) => [k, i.value.trim()])));
    };
    return f;
  }
  const aviso = crea('p');
  aviso.setAttribute('role', 'status');
  const NUEVO = [['pin', 'PIN nuevo, de 4 a 12 cifras'], ['otro', 'Repítelo']];
  function dibuja(){
    const van = [], s = crea('section');
    aviso.textContent = dice; aviso.className = esMal ? 'pr-mal' : 'callado';
    if(!d){ caja.replaceChildren(aviso); return; }
    if(codigo){
      const c = crea('section', 'nu-codigo');
      c.append(crea('h3', '', 'Apunta este código'), crea('strong', '', codigo),
        crea('p', '', 'Si un día no recuerdas el PIN, entras con él. No te lo vuelvo a enseñar: guárdalo fuera de este PC.'));
      const b = crea('div', 'pr-botones'); b.append(uno('Ya lo he apuntado', () => { codigo = ''; dibuja(); }, true)); c.append(b);
      caja.replaceChildren(c, aviso);
      return;
    }
    s.append(crea('h3', '', 'PIN de entrada'), crea('p', 'callado', 'Te lo pido al abrir LIV y cuando nadie toca este PC durante un rato. Hasta que lo pones no enseño nada, pero sigo con lo que estuviera haciendo.'));
    van.push(s);
    if(!d.puesto) s.append(forma(NUEVO, 'Poner el PIN', x => haz({que:'pon', pin:x.pin}, 'PIN puesto.')));
    else{
      const l = crea('label', 'pa-hora-de', 'Bloquear si nadie toca el PC en'), cual = crea('select'), b = crea('div', 'pr-botones');
      for(const [n, texto] of RATOS){ const o = crea('option', '', texto); o.value = String(n); if(n === d.minutos) o.selected = true; cual.append(o); }
      cual.value = String(d.minutos); cual.onchange = () => haz({que:'minutos', minutos:Number(cual.value)}, 'Guardado.');
      l.append(cual);
      b.append(uno('Bloquear ahora', async () => {
        if(a.ocupada()){ dice = 'Estoy grabando la reunión: termínala antes.'; esMal = true; dibuja(); return; }
        if(await haz({que:'echa'})) echa();
      }, true), uno('Cambiar el PIN', () => { abre = abre === 'cambia' ? '' : 'cambia'; dice = ''; dibuja(); }), uno('Quitarlo', () => { abre = abre === 'quita' ? '' : 'quita'; dice = ''; dibuja(); }));
      s.append(l, b);
      if(abre === 'cambia') s.append(forma([['antes', 'Tu PIN de ahora'], ...NUEVO], 'Cambiarlo', x => haz({que:'pon', antes:x.antes, pin:x.pin}, 'PIN cambiado.')));
      if(abre === 'quita') s.append(forma([['antes', 'Tu PIN de ahora']], 'Quitar el PIN', x => haz({que:'quita', antes:x.antes}, 'PIN quitado.')));
    }
    s.append(crea('p', 'callado', 'Protege la ventana de LIV. Si dejas el PC solo, bloquéalo también con Windows + L: eso protege todo lo demás.'));
    caja.replaceChildren(...van, aviso);
  }
  a.pon(caja);
  await haz({});
}
return {conecta, echa, suelta, espera, ajustes, echado:() => echado, vez:() => veces};
})();
