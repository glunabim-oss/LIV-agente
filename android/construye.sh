#!/usr/bin/env bash
# La app de Android, sin firmar: solo con las herramientas de Google y Java, sin ninguna libreria de nadie. Cada servidor le pone
# su direccion y su firma al entregarla (nucleo/app_android.py).
#   bash android/construye.sh <salida.apk> [<ca.pem>]      con un certificado, la de los ensayos: se fia de el y se deja mirar por dentro
set -euo pipefail
A="$(cd "$(dirname "$0")" && pwd)"; SALE="$(realpath -m "$1")"; CA="${2:-}"
: "${ANDROID_HOME:?falta ANDROID_HOME, la carpeta de las herramientas de Android}"
H="$ANDROID_HOME/build-tools/35.0.0"; P="$ANDROID_HOME/platforms/android-34/android.jar"
VERSION="$(sed -n 's/.*static final int VERSION = \([0-9]*\);.*/\1/p' "$A/java/lab/gela/liv/Ventana.java")"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/java" "$T/clases" "$T/dex" "$T/mas"; MAS=()
if [ -n "$CA" ]; then
  mkdir -p "$T/ensayo/raw" "$T/ensayo/xml"; cp "$CA" "$T/ensayo/raw/ca_ensayo.pem"
  printf '%s' '<network-security-config><base-config cleartextTrafficPermitted="false"><trust-anchors><certificates src="@raw/ca_ensayo"/><certificates src="system"/></trust-anchors></base-config></network-security-config>' > "$T/ensayo/xml/red.xml"
  "$H/aapt2" compile --dir "$T/ensayo" -o "$T/mas.zip"; MAS=(-R "$T/mas.zip" --auto-add-overlay --debug-mode)
fi
"$H/aapt2" compile --dir "$A/res" -o "$T/res.zip"
"$H/aapt2" link -o "$T/base.apk" -I "$P" --manifest "$A/AndroidManifest.xml" --java "$T/java" --min-sdk-version 26 --target-sdk-version 34 \
  --version-code "$VERSION" --version-name "$VERSION" "$T/res.zip" "${MAS[@]}"
javac -nowarn -Xlint:-options --release 11 -encoding UTF-8 -classpath "$P" -d "$T/clases" $(find "$A/java" "$T/java" -name '*.java' | LC_ALL=C sort)
"$H/d8" --release --min-api 26 --lib "$P" --output "$T/dex" $(find "$T/clases" -name '*.class' | LC_ALL=C sort)
# Las fechas, siempre las mismas: la misma app da el mismo archivo, y se puede comprobar que el que se reparte sale de aqui.
python3 -I - "$T/base.apk" "$T/dex/classes.dex" "$T/junto.apk" <<'PY'
import sys, zipfile
de, dex, a = sys.argv[1:]
with zipfile.ZipFile(de) as z, zipfile.ZipFile(a, "w") as s:
    son = {n: z.read(n) for n in z.namelist()} | {"classes.dex": open(dex, "rb").read()}
    for n in sorted(son):
        i = zipfile.ZipInfo(n, (2026, 1, 1, 0, 0, 0))
        i.external_attr, i.create_system = 0o644 << 16, 3
        i.compress_type = zipfile.ZIP_STORED if n == "resources.arsc" or n.endswith(".ogg") else zipfile.ZIP_DEFLATED
        s.writestr(i, son[n], compresslevel=9)
PY
mkdir -p "$(dirname "$SALE")"
"$H/zipalign" -f -p 4 "$T/junto.apk" "$SALE"
