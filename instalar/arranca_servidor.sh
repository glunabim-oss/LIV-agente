#!/usr/bin/env bash
# Lo que hace el servicio «liv» cada vez que arranca (instalar/servidor.sh): poner la version nueva si hay una lista, abrir LIV, y
# si la recien puesta no arranca, dejar la de antes. Es lo que en Windows hace INICIAR_LIV.cmd.
set -u
AQUI="$(cd "$(dirname "$0")/.." && pwd)"
"$LIV_PYTHON" -E -s -B "$AQUI/instalar/cambia.py" pon
# Si la version nueva pide otros paquetes, se ponen una vez.
PIDE="$AQUI/instalar/requisitos-servidor.txt"; YA="$LOCALAPPDATA/paquetes-puestos.txt"
if ! cmp -s "$PIDE" "$YA"; then
  "${LIV_PYTHON%/*}/pip" install -q --disable-pip-version-check -r "$PIDE" && cp "$PIDE" "$YA"
fi
"$LIV_PYTHON" -E -s -B "$AQUI/liv_nube.py" &
LIV=$!
trap 'kill -TERM $LIV 2>/dev/null' TERM INT
wait $LIV; COMO=$?
if [ $COMO -gt 128 ]; then wait $LIV; COMO=$?; fi          # la senal corta la espera, no a LIV: se la deja acabar
case $COMO in
  0|75|143|130) exit 0 ;;
esac
"$LIV_PYTHON" -E -s -B "$AQUI/instalar/cambia.py" vuelve
exit $COMO
