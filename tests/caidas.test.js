const test=require('node:test'),assert=require('node:assert/strict');
const {caidas}=require('./android/caidas.js');
const de=(pid,...l)=>l.map(x=>`12-31 13:54:55.233  ${pid}  6071 E AndroidRuntime: ${x}`).join('\n')+'\n';
const HERRAMIENTA=de(6054,'FATAL EXCEPTION: UiAutomation','PID: 6054','java.lang.RuntimeException: Bad file descriptor',
  '\tat android.accessibilityservice.AccessibilityService$IAccessibilityServiceClientWrapper.lambda$onAccessibilityEvent$2(AccessibilityService.java:2993)');
const LIV=de(5972,'FATAL EXCEPTION: main','Process: lab.gela.liv, PID: 5972','java.lang.IllegalStateException: x','\tat lab.gela.liv.Principal.abre(Principal.java:10)');

test('El ensayo de la app: si se cae LIV se dice, y si se cae la herramienta que mira la pantalla no se le echa la culpa',()=>{
  assert.deepEqual(caidas('12-31 13:54:56.762  5972  5972 W LIV     : no llego\n'),[]);
  assert.deepEqual(caidas(LIV),['5972']);
  assert.deepEqual(caidas(HERRAMIENTA),[]);
  assert.deepEqual(caidas(HERRAMIENTA+LIV),['5972']);
  assert.deepEqual(caidas(de(5972,'FATAL EXCEPTION: main','Process: lab.gela.liv, PID: 5972','\tat android.accessibilityservice.AccessibilityService$IAccessibilityServiceClientWrapper.x(A.java:1)')),['5972'],'aunque pase por lo mismo');
  assert.deepEqual(caidas(de(77,'FATAL EXCEPTION: main','java.lang.Error')),['77'],'una que no se sabe de quien es cuenta');
  assert.equal(caidas('FATAL EXCEPTION en otro formato').length,1);
});
