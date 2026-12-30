#!/usr/bin/env bash
# La app de Android entera, contra una LIV de servidor de verdad, en el Android que haya conectado (con permisos de administrador: un emulador).
#   ANDROID_HOME=... CADDY=caddy bash tests/android/ensayo.sh <carpeta nueva>
set -euo pipefail
R="$(cd "$(dirname "$0")/../.." && pwd)"; mkdir -p "$1"; D="$(cd "$1" && pwd)"; ADB="$ANDROID_HOME/platform-tools/adb"; CADDY="${CADDY:-caddy}"; PY="${PYTHON:-python3}"
export XDG_DATA_HOME="$D/caddy" HOME="$D/casa" LOCALAPPDATA="$D/casa"; mkdir -p "$HOME"
printf '{\n  auto_https disable_redirects\n  skip_install_trust\n  admin off\n  default_sni 10.0.2.2\n}\nhttps://10.0.2.2:8443 {\n  tls internal\n  reverse_proxy 127.0.0.1:47851\n}\n' > "$D/Caddyfile"
"$CADDY" run --config "$D/Caddyfile" --adapter caddyfile > "$D/caddy.log" 2>&1 & C=$!
N=; trap 'kill $C $N $(cat "$D/otra.pid" 2>/dev/null) 2>/dev/null || true' EXIT
for _ in $(seq 60); do [ -s "$D/caddy/caddy/pki/authorities/local/root.crt" ] && break; sleep .5; done
bash "$R/android/construye.sh" "$D/ensayo.apk" "$D/caddy/caddy/pki/authorities/local/root.crt" > "$D/construye.log" 2>&1 || { cat "$D/construye.log"; exit 1; }
mkdir -p "$D/manda"
javac -nowarn --release 11 -classpath "$ANDROID_HOME/platforms/android-34/android.jar" -d "$D/manda" "$R/tests/android/Manda.java" 2>/dev/null
mkdir -p "$D/mide"
javac -nowarn --release 11 -encoding UTF-8 -d "$D/mide" "$R/tests/android/Mide.java" "$R/android/java/lab/gela/liv/Oreja.java" 2>/dev/null
"$ANDROID_HOME/build-tools/35.0.0/d8" --min-api 26 --lib "$ANDROID_HOME/platforms/android-34/android.jar" --output "$D/manda" "$D"/manda/*.class 2>/dev/null
"$ANDROID_HOME/build-tools/35.0.0/d8" --release --min-api 26 --lib "$ANDROID_HOME/platforms/android-34/android.jar" --output "$D/mide" "$D"/mide/lab/gela/liv/*.class 2>/dev/null
# Dos frases con voz de persona: su nombre, y algo que se le parece.
"$PY" -I - "$R/tests/oye_voces.npz" "$D" <<'PY'
import sys, numpy as np
z = np.load(sys.argv[1]); son = np.split(z["a"], np.cumsum(z["n"])[:-1])
for sale, dice in (("llama", "1Oye Liv, apunta una cosa."), ("otra", "0Oye, la viga.")):
    np.concatenate([son[list(z["dice"]).index(dice)], np.zeros(16000, np.int16)]).astype("<i2").tofile(f"{sys.argv[2]}/{sale}.pcm")
PY
"$PY" -c "from cryptography.fernet import Fernet; open('$D/llave','wb').write(Fernet.generate_key())"
export LIV_DIRECCION=https://10.0.2.2:8443 LIV_PUERTO=47851 LIV_LLAVE="$D/llave"
(cd "$R"; exec "$PY" -E -s -B tests/android/servidor.py "$D" "$D/ensayo.apk") > "$D/servidor.log" 2>&1 & N=$!
for _ in $(seq 60); do curl -s -m 2 -o "$D/LIV.apk" http://127.0.0.1:47851/LIV.apk && break; sleep .5; done
"$ANDROID_HOME/build-tools/35.0.0/apksigner" verify --min-sdk-version 26 "$D/LIV.apk" && echo "bien: Android acepta la firma del servidor"
CODIGO="$(cd "$R"; "$PY" -E -s -B liv_nube.py codigo | grep -oE '\b[A-Z2-9]{5}-[A-Z2-9]{5}\b')"
# Recien encendida va y viene: se insiste hasta que obedece y sabe instalar.
for _ in $(seq 40); do
  [ "$("$ADB" shell id -u 2>/dev/null | tr -d '\r')" = 0 ] && "$ADB" shell pm path android 2>/dev/null | grep -q package: && break
  "$ADB" root > /dev/null 2>&1 || true; sleep 2
done
[ "$("$ADB" shell id -u | tr -d '\r')" = 0 ] || { echo "MAL: la tablet no da permisos de administrador"; exit 1; }
"$ADB" uninstall lab.gela.liv > /dev/null 2>&1 || true
"$ADB" install "$D/LIV.apk" | tail -1
"$ADB" push "$D/manda/classes.dex" /data/local/tmp/manda.dex > /dev/null
"$ADB" push "$D/mide/classes.dex" /data/local/tmp/mide.dex > /dev/null
"$ADB" push "$R/nucleo/modelos/oye_liv.onnx" /data/local/tmp/oye_liv.onnx > /dev/null
# Un emulador sin tarjeta grafica se apaga entero con el cuerpo de LIV en 3D y con sus videos: aqui van sin acelerar. Es lo unico que este ensayo no mira.
"$ADB" shell "echo '_ --disable-3d-apis --disable-accelerated-video-decode' > /data/local/tmp/webview-command-line; chmod 644 /data/local/tmp/webview-command-line"
"$ADB" shell pm grant lab.gela.liv android.permission.POST_NOTIFICATIONS || true
(until [ -e "$D/apaga" ]; do sleep .5; done; kill $C
 until [ -e "$D/enciende" ]; do sleep .5; done; "$CADDY" run --config "$D/Caddyfile" --adapter caddyfile > "$D/caddy-2.log" 2>&1 & echo $! > "$D/otra.pid") &
node "$R/tests/android/ensayo.js" "$D" "$CODIGO"
