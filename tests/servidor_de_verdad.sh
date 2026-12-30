#!/usr/bin/env bash
# El servidor recien instalado, visto desde fuera: por HTTPS y con lo que tendria la persona. Lo pasa el CI de Linux despues de
# instalar/servidor.sh, que alli se ejecuta entero, con su usuario, su servicio y su Caddy.
set -euo pipefail
D="${1:?la direccion}"; T="$(mktemp -d)"; chmod 700 "$T"
pide(){ curl -sS -k --max-time 20 -b "$T/g" -c "$T/g" -H "Origin: https://$D" -H "X-Liv: ${K:-}" -H 'Content-Type: application/json' -o "$T/r" -w '%{http_code}' "$@"; }
dato(){ python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get(sys.argv[2], ""))' "$T/r" "$1"; }
espera(){ [ "$1" = "$2" ] || { echo "MAL: $3: $1 en vez de $2"; cat "$T/r" 2>/dev/null; echo; exit 1; }; echo "bien: $3"; }
for _ in $(seq 40); do [ "$(pide "https://$D/" || true)" = 200 ] && break; sleep 1; done
espera "$(pide "https://$D/")" 200 "la entrada contesta por HTTPS"
espera "$(pide -X POST -d '{}' "https://$D/api/estado")" 401 "sin entrar no hay nada"
espera "$(pide "https://$D/LIV.apk")" 200 "da su app de Android"
python3 -c 'import sys,zipfile; d=zipfile.ZipFile(sys.argv[1]).read("assets/servidor.txt").decode(); assert d == "https://"+sys.argv[2], d' "$T/r" "$D"
espera "$(sudo stat -c '%U %a' /var/lib/liv/GELA/LIV/agente/app-firma.json | cut -d' ' -f1)" "liv" "y se queda con la firma"
C="$(liv codigo | grep -oE '\b[A-Z2-9]{5}-[A-Z2-9]{5}\b')"
espera "$(pide -X POST -d "{\"codigo\":\"$C\",\"pin\":\"482915\",\"nombre\":\"Tablet\",\"zona\":\"America/Santiago\"}" "https://$D/entra/alta")" 200 "la tablet se da de alta con el codigo de la consola"
K="$(dato clave)"
espera "$(pide -X POST -d '{}' "https://$D/api/estado")" 200 "y entra"
espera "$(dato nube)" True "y sabe que esta en el servidor"
espera "$(pide -X POST -d '{"pon":"Desde la tablet"}' "https://$D/api/tarea")" 200 "apunta una tarea"
espera "$(pide -X POST -d '{"clave":"sk-ant-no-es-de-nadie"}' "https://$D/gemela/claves")" 403 "la puerta del PC no la abre una tablet"
# Lo que queda en el disco.
A=/var/lib/liv/GELA/LIV/agente
espera "$(sudo stat -c '%U %a' /var/lib/liv)" "liv 700" "los datos solo los lee LIV"
espera "$(sudo stat -c '%U:%G %a' /etc/liv/llave)" "root:liv 440" "la llave no la puede cambiar nadie mas"
sudo grep -q 482915 -r $A && { echo "MAL: el PIN esta escrito"; exit 1; }
! ss -ltnH | awk '{print $4}' | grep -E ':47831$' | grep -vq '^127\.0\.0\.1:' || { echo "MAL: LIV escucha fuera"; exit 1; }
echo "bien: LIV solo escucha dentro"
if systemctl is-active -q liv; then
  ANTES=$SECONDS; sudo liv reinicia > /dev/null; TARDA=$((SECONDS - ANTES))
  [ $TARDA -lt 15 ] || { echo "MAL: ha tardado $TARDA segundos en reiniciarse"; exit 1; }
  sudo journalctl -u liv --no-pager | grep -q "timed out. Killing" && { echo "MAL: no se apaga sola y hay que matarla"; exit 1; }
  echo "bien: se apaga y vuelve en $TARDA segundos"
  for _ in $(seq 40); do [ "$(pide -X POST -d '{}' "https://$D/entra/estado" || true)" = 200 ] && break; sleep 1; done
  espera "$(dato aparato)" Tablet "tras reiniciar, la tablet sigue dada de alta"
  espera "$(pide -X POST -d '{}' "https://$D/api/estado")" 401 "pero vuelve a pedir el PIN"
  espera "$(pide -X POST -d '{"pin":"482915"}' "https://$D/entra/pin")" 200 "y con el, entra"
  K="$(dato clave)"; pide -X POST -d '{}' "https://$D/api/tablero" > /dev/null
  grep -q "Desde la tablet" "$T/r" || { echo "MAL: la tarea se ha perdido"; exit 1; }
  echo "bien: y sus datos siguen ahi"
fi
rm -rf "$T"
echo "El servidor funciona de verdad."
