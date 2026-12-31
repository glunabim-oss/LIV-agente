// Las caidas que hay en el registro del aparato, por proceso. Solo se aparta la de «uiautomator», la herramienta con que este
// ensayo mira la pantalla: a veces se cae al cerrarse, y no es LIV. Cualquier otra, sea de quien sea, cuenta.
exports.caidas = texto => {
  const de = new Map();
  for(const l of texto.split('\n')){
    const m = /^\S+ \S+\s+(\d+)\s+\d+ E AndroidRuntime: ?(.*)$/.exec(l);
    if(m) de.set(m[1], (de.get(m[1]) || '') + m[2] + '\n');
  }
  const caidos = [...de].filter(([, t]) => /FATAL EXCEPTION/.test(t));
  const ajeno = t => !/Process: /.test(t) && /android\.accessibilityservice\.AccessibilityService\$IAccessibilityServiceClientWrapper/.test(t);
  for(const [pid, t] of caidos) if(ajeno(t)) console.log('     se ha caido uiautomator, la herramienta del ensayo (' + pid + '), no LIV');
  if(!caidos.length && /FATAL EXCEPTION/.test(texto)) return ['sin saber de quien'];
  return caidos.filter(([, t]) => !ajeno(t)).map(([pid]) => pid);
};
