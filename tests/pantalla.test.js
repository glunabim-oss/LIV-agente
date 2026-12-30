'use strict';
const test = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), vm = require('node:vm'), path = require('node:path');
const crudo = fs.readFileSync(path.join(__dirname, '..', 'ui', 'pantalla.js'), 'utf8');

function abre({tactil = true, app = '', deja = true, donde = '/liv'} = {}){
  const oyen = [], pide = [], document = {fullscreenEnabled:true, fullscreenElement:null,
    documentElement:{requestFullscreen:async o => { pide.push(o); if(!deja) throw Error('no'); document.fullscreenElement = {}; }}};
  vm.runInNewContext(crudo, {document, location:{pathname:donde}, addEventListener:(n, f) => { assert.equal(n, 'click'); oyen.push(f); },
    matchMedia:q => ({matches:/coarse/.test(q) ? tactil : q === '(display-mode: ' + app + ')'})});
  return {document, pide, toca:async () => { oyen.forEach(f => f({})); await new Promise(r => setImmediate(r)); }};
}

test('En la tablet se pone sola al tocar, diga la tablet que es una app o no', async () => {
  for(const app of ['', 'standalone', 'minimal-ui']){
    const v = abre({app});
    assert.equal(v.pide.length, 0, 'sin un toque el navegador no lo concede');
    await v.toca(); assert.ok(v.document.fullscreenElement, app);
    await v.toca(); assert.equal(v.pide.length, 1, 'ya lo esta');
  }
});
test('Si se sale, vuelve con el toque siguiente, todas las veces', async () => {
  const v = abre();
  for(let n = 1; n < 4; n++){ v.document.fullscreenElement = null; await v.toca(); assert.equal(v.pide.length, n); assert.ok(v.document.fullscreenElement); }
});
test('Si la app ya se abrio asi, o es un ordenador, no pide nada', async () => {
  for(const o of [{app:'fullscreen'}, {tactil:false}, {tactil:false, app:'standalone'}]){ const v = abre(o); await v.toca(); assert.equal(v.pide.length, 0, JSON.stringify(o)); }
});
test('En la entrada, solo dentro de la app: en una pestaña hace falta la barra para instalarla', async () => {
  const v = abre({donde:'/'}); await v.toca(); assert.equal(v.pide.length, 0);
  const w = abre({donde:'/', app:'standalone'}); await w.toca(); assert.equal(w.pide.length, 1);
});
test('Si el navegador no lo concede no se rompe nada, y se vuelve a pedir', async () => {
  const v = abre({deja:false}); await v.toca(); await v.toca(); assert.equal(v.pide.length, 2);
});
