'use strict';
const test = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), vm = require('node:vm'), path = require('node:path');
const crudo = fs.readFileSync(path.join(__dirname, '..', 'ui', 'pantalla.js'), 'utf8');

function abre({tactil = true, app = false, deja = true, guardada = false} = {}){
  const oyen = {}, caja = guardada ? {'liv-entera':'1'} : {};
  const b = {contains:x => x === b, setAttribute(k, v){ b[k] = v; }};
  const document = {fullscreenEnabled:true, fullscreenElement:null, getElementById:id => id === 'entera' ? b : null,
    addEventListener(n, f, o){ (oyen[n] = oyen[n] || []).push({f, una:o && o.once}); },
    exitFullscreen:async () => { document.fullscreenElement = null; suena('fullscreenchange'); },
    documentElement:{requestFullscreen:async () => { if(!deja) throw Error('no'); document.fullscreenElement = {}; suena('fullscreenchange'); }}};
  const suena = (n, e = {}) => { const l = oyen[n] || []; oyen[n] = l.filter(x => !x.una); l.forEach(x => x.f(e)); };
  const localStorage = {getItem:k => caja[k] || null, setItem:(k, v) => { caja[k] = v; }, removeItem:k => { delete caja[k]; }};
  vm.runInNewContext(crudo, {document, localStorage, matchMedia:q => ({matches:/coarse/.test(q) ? tactil : app})});
  return {b, caja, document, suena};
}
const espera = () => new Promise(r => setImmediate(r));

test('El botón sale solo donde hay una barra que quitar', () => {
  assert.equal(abre().b.hidden, false);
  assert.equal(abre({app:true}).b.hidden, true);
  assert.equal(abre({tactil:false}).b.hidden, true);
});
test('Pulsarlo la quita y lo recuerda; pulsarlo otra vez la devuelve y lo olvida', async () => {
  const v = abre();
  await v.b.onclick();
  assert.ok(v.document.fullscreenElement); assert.equal(v.caja['liv-entera'], '1'); assert.equal(v.b.hidden, false);
  await v.b.onclick();
  assert.equal(v.document.fullscreenElement, null); assert.equal(v.caja['liv-entera'], undefined);
});
test('La vez siguiente vuelve con el primer toque, y solo con el primero', async () => {
  const v = abre({guardada:true});
  assert.equal(v.document.fullscreenElement, null);
  v.suena('click', {target:{}}); await espera();
  assert.ok(v.document.fullscreenElement);
  v.document.fullscreenElement = null;
  v.suena('click', {target:{}}); await espera();
  assert.equal(v.document.fullscreenElement, null);
});
test('Si el navegador no lo concede, no se recuerda ni se rompe nada', async () => {
  const v = abre({deja:false});
  await v.b.onclick();
  assert.equal(v.caja['liv-entera'], undefined); assert.equal(v.b.hidden, false);
});
