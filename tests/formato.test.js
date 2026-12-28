'use strict';
// node --test tests/formato.test.js
// Lo que LIV escribe, con su estructura. Se vigila que cada cosa sale como lo que es, que un texto a
// medias no se rompe, y que de lo escrito por el modelo no se crea ninguna etiqueta que no toque.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
class El{
  constructor(tag){this.tag=tag;this.k=[];this.className='';this.c=new Set();
    this.classList={toggle:(n,si)=>{si?this.c.add(n):this.c.delete(n)}}}
  append(...x){this.k.push(...x)}
  replaceChildren(...x){this.k=x}
  set textContent(t){this.k=[t]}
  get textContent(){return this.k.map(x=>typeof x==='string'?x:x.textContent).join('')}
  dice(){const d=this.k.map(x=>typeof x==='string'?x:x.dice()).join('');return this.tag==='raiz'?d:`<${this.tag}${this.start?' '+this.start:''}${this.className?'.'+this.className:''}>${d}</${this.tag}>`}
}
const L=vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../ui/formato.js'),'utf8')+'\n;LivFormato',{document:{createElement:t=>new El(t)}});
const pinta=t=>{const r=new El('raiz');L.pinta(r,t);return r};

test('una frase corriente se queda como está, y larga pasa a letra de lectura',()=>{
  const r=pinta('Apuntada para el martes.');
  assert.equal(r.dice(),'Apuntada para el martes.');
  assert.ok(!r.c.has('leida'));
  assert.ok(pinta('Palabra '.repeat(30)).c.has('leida'));
});
test('títulos, listas con sublistas, numeradas y negritas',()=>{
  const r=pinta('Son dos.\n\n## Ductos\n- **ID-0131**: 300×200\n  - acero\n- ID-0142\n\n3. mide\n4. corta');
  assert.equal(r.dice(),'<p>Son dos.</p><h4>Ductos</h4><ul><li><strong>ID-0131</strong>: 300×200<ul><li>acero</li></ul></li><li>ID-0142</li></ul><ol 3><li>mide</li><li>corta</li></ol>'.replace('</li></ul><ol 3>','</li><li>mide</li><li>corta</li></ul>').replace('<li>mide</li><li>corta</li></ol>',''));
  assert.ok(r.c.has('leida'));
  assert.equal(pinta('Pasos:\n3. mide\n4. corta').dice(),'<p>Pasos:</p><ol 3><li>mide</li><li>corta</li></ol>');
});
test('una tabla, con sus números a la derecha y las celdas que falten vacías',()=>{
  assert.equal(pinta('| Tramo | Caudal |\n|---|---:|\n| A | 1.395 m³ |\n| B |').dice(),
    '<div.tabla><table><thead><tr><th>Tramo</th><th>Caudal</th></tr></thead><tbody><tr><td>A</td><td.num>1.395 m³</td></tr><tr><td>B</td><td></td></tr></tbody></table></div>');
});
test('código, y enlaces que se leen sin poder pulsarse',()=>{
  assert.equal(pinta('Usa `LINE`:\n```\n- no es lista\n```').dice(),'<p>Usa <code>LINE</code>:</p><pre><code>- no es lista</code></pre>');
  assert.equal(pinta('Mira [la ficha](https://acme.test/x).').dice(),'<p>Mira la ficha.</p>');
});
test('el HTML que venga escrito es texto',()=>{
  const r=pinta('- <img src=x onerror=alert(1)>\n- **<b>hola</b>**');
  const etiquetas=e=>e.k.flatMap(x=>typeof x==='string'?[]:[x.tag,...etiquetas(x)]);
  assert.deepEqual([...new Set(etiquetas(r))].sort(),['li','strong','ul']);
  assert.match(r.textContent,/<img src=x onerror=alert\(1\)>/);
});
test('a medio llegar no enseña los signos ni pierde texto',()=>{
  const todo='Hay **dos** choques:\n- uno en `P2`\n| a | b |\n|--|--|\n| 1 | 2 |';
  for(let n=1;n<=todo.length;n++){const t=pinta(todo.slice(0,n)).textContent;assert.ok(!t.includes('**'),todo.slice(0,n))}
});
test('un guion o un número que no abren lista no la abren',()=>{
  for(const t of ['-5 grados esta noche','2027 empieza en lunes','Son 3. Nada más'])assert.equal(pinta(t).dice(),t);
});
test('una figura solo se pinta para quien sabe traerla, en su renglón y sin cortar el párrafo de otro',()=>{
  const texto='Uno.\n![Fachada](fig:3)\nDos ![x](fig:4).', vistas=[];
  const r=new El('raiz');L.pinta(r,texto,null,(n,pie)=>{vistas.push([n,pie]);const f=new El('figure');f.textContent=pie;return f});
  assert.equal(r.dice(),'<p>Uno.</p><figure>Fachada</figure><p>Dos ![x](fig:4).</p>');
  assert.deepEqual(vistas,[[3,'Fachada']]);
  assert.equal(pinta(texto).dice(),texto,'en un chat se queda como está');
});
