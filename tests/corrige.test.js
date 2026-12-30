'use strict';
// node --test tests/corrige.test.js
// Mover y quitar una imagen dentro del texto de un correo: cambia de sitio un renglon cada vez, y no se pierde ni una letra.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const L=vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../ui/corrige.js'),'utf8')+'\n;LivCorrige',{document:{}});
const plano=x=>JSON.parse(JSON.stringify(x));

test('sube y baja un renglón cada vez, y vuelve a donde estaba',()=>{
  const p=['Hola:\n\n1. Uno.\n2. Dos.','A','Adiós.'];
  assert.equal(L.sube(p,1),1);
  assert.deepEqual(plano(p),['Hola:\n\n1. Uno.','A','2. Dos.\nAdiós.']);
  L.sube(p,1);
  assert.deepEqual(plano(p),['Hola:','A','1. Uno.\n\n2. Dos.\nAdiós.']);
  L.baja(p,1);L.baja(p,1);
  assert.deepEqual([p[0].replace(/\n+/g,'|'),p[1],p[2]],['Hola:|1. Uno.|2. Dos.','A','Adiós.']);
});
test('sin texto en medio, dos imágenes se cambian el sitio; en un extremo no pasa nada',()=>{
  const p=['','A','','B',''];
  assert.equal(L.sube(p,3),1);
  assert.deepEqual(plano(p),['','B','','A','']);
  assert.equal(L.sube(p,1),1);
  assert.equal(L.baja(p,3),3);
  assert.equal(L.baja(p,1),3);
  assert.deepEqual(plano(p),['','A','','B','']);
});
test('una nueva cae detrás del renglón del cursor; la siguiente, detrás de ella',()=>{
  const p=['Hola:\n\n1. Uno.\n2. Dos.'];
  assert.equal(L.pon(p,0,8,'A'),2);
  assert.deepEqual(plano(p),['Hola:\n\n1. Uno.','A','2. Dos.']);
  assert.equal(L.pon(p,2,-1,'B'),4);
  assert.deepEqual(plano(p),['Hola:\n\n1. Uno.','A','','B','2. Dos.']);
  L.pon(p,4,Infinity,'C');
  assert.deepEqual(plano(p).slice(4),['2. Dos.','C','']);
});
test('quitar una junta el texto de los dos lados',()=>{
  const p=['Uno.','A','Dos.','B',''];
  L.quita(p,1);
  assert.deepEqual(plano(p),['Uno.\n\nDos.','B','']);
  L.quita(p,1);
  assert.deepEqual(plano(p),['Uno.\n\nDos.']);
});
