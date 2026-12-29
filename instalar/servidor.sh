#!/usr/bin/env bash
# Pone LIV en un servidor Ubuntu recien contratado. Se ejecuta una vez, en el servidor:
#     sudo bash servidor.sh                    usa la direccion que ya trae el servidor
#     sudo bash servidor.sh liv.midominio.com  usa una tuya, que ya apunte a este servidor
# Se puede volver a ejecutar: conserva los datos, las claves y los aparatos.
#
# Que deja puesto: LIV con su propio usuario, que no puede tocar el resto del servidor; Caddy, que pone el HTTPS; un cortafuegos
# con solo la web y la consola abiertas; y las actualizaciones de seguridad del sistema, solas.
set -euo pipefail
umask 022

PROGRAMA=/opt/liv; PYTHON=/opt/liv-python; DATOS=/var/lib/liv; AJUSTES=/etc/liv
REPO="glunabim-oss/LIV-agente"
di(){ printf '\n\033[1m%s\033[0m\n' "$*"; }
para(){ printf '\n\033[31mNo sigo:\033[0m %s\n\n' "$*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || para "hace falta ser administrador. Prueba con: sudo bash servidor.sh"
. /etc/os-release
[ "${ID:-}" = ubuntu ] && [ "${VERSION_ID%%.*}" -ge 24 ] || para "esto es para Ubuntu 24.04 o mas nuevo, y aqui hay ${PRETTY_NAME:-otra cosa}."

# ---- Por donde se entra
mias(){ ip -o addr show scope global | awk '{sub(/\/.*/, "", $4); print $4}'; }
# Se pregunta fuera: el propio servidor tiene apuntado su nombre en /etc/hosts, y ahi diria siempre que si.
numeros_de(){ python3 - "$1" <<'PY'
import json, sys, urllib.request
for clase in ("A", "AAAA"):
    for donde in ("https://cloudflare-dns.com/dns-query", "https://dns.google/resolve"):
        try:
            p = urllib.request.Request(f"{donde}?name={sys.argv[1]}&type={clase}", headers={"Accept": "application/dns-json", "User-Agent": "LIV"})
            print(*(x["data"] for x in json.load(urllib.request.urlopen(p, timeout=10)).get("Answer", []) if x["type"] in (1, 28)), sep="\n")
            break
        except OSError:
            pass
PY
}
apunta_aqui(){ local d; for d in $(numeros_de "$1"); do mias | grep -qxF "$d" && return 0; done; return 1; }
DIRECCION="${1:-}"
[ -n "$DIRECCION" ] || { [ -f "$AJUSTES/entorno" ] && DIRECCION="$(sed -n 's/^LIV_DIRECCION=https:\/\///p' "$AJUSTES/entorno")"; } || true
[ -n "$DIRECCION" ] || DIRECCION="$(hostname -f 2>/dev/null || hostname)"
DIRECCION="$(printf '%s' "$DIRECCION" | tr 'A-Z' 'a-z' | sed -E 's#^https?://##; s#/.*$##')"
[[ "$DIRECCION" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$ ]] && [[ ! "$DIRECCION" =~ ^[0-9.]+$ ]] \
  || para "no se por que direccion entrar («$DIRECCION» no vale). Ponla tu, por ejemplo: sudo bash servidor.sh liv.midominio.com"
[ "${LIV_SIN_COMPROBAR:-}" = 1 ] || apunta_aqui "$DIRECCION" \
  || para "la direccion «$DIRECCION» no lleva a este servidor (sus numeros son: $(mias | tr '\n' ' ')). Si es tuya, crea en tu dominio un registro A que apunte ahi, espera unos minutos y vuelve a ejecutarme."

# ---- Que no haya ya otra web
if [ -f /etc/caddy/Caddyfile ] && ! grep -q 'LIV: lo escribe instalar/servidor.sh' /etc/caddy/Caddyfile && dpkg -s caddy >/dev/null 2>&1 \
   && [ -n "$(sed '/^[[:space:]]*#/d; /^[[:space:]]*$/d' /etc/caddy/Caddyfile)" ]; then
  para "aqui ya hay una web puesta con Caddy, y no quiero pisarla. LIV necesita un servidor para ella."
fi
for otra in nginx apache2; do
  if systemctl is-active --quiet "$otra" 2>/dev/null; then para "aqui ya hay una web en marcha ($otra). LIV necesita un servidor para ella."; fi
done

di "1 de 5 · Lo que hace falta del sistema"
trap 'printf "\n\033[31mSe ha cortado aqui.\033[0m Vuelve a ejecutarme: sigo donde estaba y no se pierde nada. Si se repite, manda una foto de esta pantalla.\n\n" >&2' ERR
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q --no-upgrade --no-install-recommends ca-certificates curl python3 python3-venv tzdata unzip ufw unattended-upgrades iproute2
[ -f /etc/caddy/Caddyfile ] || { mkdir -p /etc/caddy; printf '# LIV: lo escribe instalar/servidor.sh\n' > /etc/caddy/Caddyfile; }
apt-get install -y -q --no-upgrade --no-install-recommends -o Dpkg::Options::=--force-confold caddy

di "2 de 5 · LIV"
id liv >/dev/null 2>&1 || useradd --system --home-dir "$DATOS" --shell /usr/sbin/nologin liv
install -d -m 700 -o liv -g liv "$DATOS"
install -d -m 755 -o liv -g liv "$PROGRAMA" "$PYTHON"
install -d -m 755 "$AJUSTES"
if [ ! -f "$PROGRAMA/liv_nube.py" ]; then
  # La ultima version que ha pasado todas sus comprobaciones, no la ultima a secas.
  TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
  if [ -n "${LIV_ZIP:-}" ]; then cp "$LIV_ZIP" "$TMP/liv.zip"; else
    SHA="$(python3 - "$REPO" <<'PY'
import json, sys, urllib.request
api = f"https://api.github.com/repos/{sys.argv[1]}/"
def pide(que):
    with urllib.request.urlopen(urllib.request.Request(api + que, headers={"User-Agent": "LIV", "Accept": "application/vnd.github+json"}), timeout=30) as r:
        return json.load(r)
for c in pide("commits?sha=main&per_page=6"):
    p = pide(f"commits/{c['sha']}/check-runs?per_page=50")["check_runs"]
    if len(p) >= 3 and all(x["conclusion"] == "success" for x in p):
        print(c["sha"]); break
PY
)"
    [ -n "$SHA" ] || para "ahora mismo no encuentro una version de LIV comprobada. Prueba otra vez en media hora."
    curl -fsSL --retry 3 -o "$TMP/liv.zip" "https://codeload.github.com/$REPO/zip/$SHA"
  fi
  unzip -q "$TMP/liv.zip" -d "$TMP/dentro"
  cp -a "$TMP"/dentro/*/. "$PROGRAMA/"
  [ -f "$PROGRAMA/liv_nube.py" ] || para "lo que ha llegado no es LIV, o es una version sin servidor."
  chown -R liv:liv "$PROGRAMA"
fi
[ -x "$PYTHON/bin/python" ] || runuser -u liv -- python3 -m venv "$PYTHON"
runuser -u liv -- env HOME="$DATOS" "$PYTHON/bin/pip" install -q --disable-pip-version-check -r "$PROGRAMA/instalar/requisitos-servidor.txt"

di "3 de 5 · Sus llaves y sus permisos"
if [ ! -s "$AJUSTES/llave" ]; then
  # Con esta llave se cierran las claves de Claude, Monday y el correo. Esta fuera de los datos: una copia de los datos no las abre.
  ( umask 077; "$PYTHON/bin/python" -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())' > "$AJUSTES/llave" )
fi
chown root:liv "$AJUSTES/llave"; chmod 440 "$AJUSTES/llave"
cat > "$AJUSTES/entorno" <<EOF
LIV_SERVIDOR=1
LIV_INICIADOR=1
LIV_DIRECCION=https://$DIRECCION
LIV_LLAVE=$AJUSTES/llave
LIV_PYTHON=$PYTHON/bin/python
LOCALAPPDATA=$DATOS
HOME=$DATOS
PYTHONUNBUFFERED=1
EOF
cat > /etc/systemd/system/liv.service <<EOF
[Unit]
Description=LIV
After=network-online.target
Wants=network-online.target

[Service]
User=liv
Group=liv
EnvironmentFile=$AJUSTES/entorno
WorkingDirectory=$PROGRAMA
ExecStart=/bin/bash $PROGRAMA/instalar/arranca_servidor.sh
Restart=always
RestartSec=3
TimeoutStopSec=40
NoNewPrivileges=true
ProtectSystem=strict
ReadWritePaths=$PROGRAMA $PYTHON $DATOS
ProtectHome=true
PrivateTmp=true
PrivateDevices=true
ProtectKernelTunables=true
ProtectControlGroups=true
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX AF_NETLINK
CapabilityBoundingSet=

[Install]
WantedBy=multi-user.target
EOF
cat > /usr/local/bin/liv <<EOF
#!/usr/bin/env bash
# Lo que se puede hacer con LIV desde la consola del servidor.
[ "\$(id -u)" = 0 ] || exec sudo "\$0" "\$@"
en_liv(){ ( set -a; . $AJUSTES/entorno; cd $PROGRAMA && exec runuser -u liv -- "\$LIV_PYTHON" -E -s -B $PROGRAMA/liv_nube.py "\$@" ); }
case "\${1:-}" in
  codigo) en_liv codigo "\${2:-ventana}" ;;
  aparatos) en_liv aparatos ;;
  estado) systemctl --no-pager --lines=0 status liv caddy ;;
  registro) journalctl -u liv -n 80 --no-pager ;;
  reinicia) systemctl restart liv && echo "Hecho." ;;
  *) echo "sudo liv codigo       un codigo para la tablet"
     echo "sudo liv codigo pc    un codigo para un PC"
     echo "sudo liv aparatos     quien puede entrar"
     echo "sudo liv estado | registro | reinicia" ;;
esac
EOF
chmod 755 /usr/local/bin/liv

di "4 de 5 · La entrada desde internet"
cat > /etc/caddy/Caddyfile <<EOF
# LIV: lo escribe instalar/servidor.sh
$DIRECCION {
	header Strict-Transport-Security "max-age=31536000"
	request_body {
		max_size 40MB
	}
	reverse_proxy 127.0.0.1:47831 {
		flush_interval -1
	}
}
EOF
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null 2>&1 || para "Caddy no acepta su configuracion. Mandame esta pantalla."
for p in $( { sshd -T 2>/dev/null || true; } | awk '$1=="port"{print $2}') 22; do ufw allow "$p/tcp" >/dev/null; done
ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null
cat > /etc/apt/apt.conf.d/52liv <<'EOF'
// LIV: el servidor se pone al dia solo, y si hace falta reiniciar lo hace de madrugada.
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "09:30";
EOF

di "5 de 5 · En marcha"
# Si Caddy se cae, o al arrancar encuentra el puerto todavia ocupado, vuelve a intentarlo solo: sin el no se entra.
mkdir -p /etc/systemd/system/caddy.service.d
printf '[Unit]\nStartLimitIntervalSec=0\n[Service]\nRestart=on-failure\nRestartSec=2\n' > /etc/systemd/system/caddy.service.d/liv.conf
systemctl daemon-reload
systemctl enable -q liv caddy
systemctl restart liv
# Si otro programa tiene cogida la entrada (80 y 443), Caddy no puede arrancar: se espera un poco, y si no la suelta se dice cual es.
otros(){ ss -ltnpH '( sport = :80 or sport = :443 )' 2>/dev/null | grep -v '"caddy"' || true; }
for _ in $(seq 30); do [ -z "$(otros)" ] && break; sleep 2; done
[ -z "$(otros)" ] || para "otro programa ocupa la entrada web de este servidor ($(otros | grep -oE '"[^"]+"' | sort -u | tr -d '"' | tr '\n' ' ')). LIV necesita un servidor para ella."
# No se recarga en marcha: si la configuracion nueva no entra, systemd se queda esperando.
systemctl restart caddy || for _ in $(seq 30); do sleep 2; systemctl is-active -q caddy && break; done
[ "${LIV_SIN_COMPROBAR:-}" = 1 ] && exit 0
for _ in $(seq 60); do
  curl -fsS -m 5 -o /dev/null "https://$DIRECCION/" 2>/dev/null && BIEN=1 && break
  sleep 2
done
[ "${BIEN:-}" = 1 ] || para "LIV esta puesta, pero https://$DIRECCION no contesta todavia. Si en el panel de tu proveedor hay un cortafuegos, abre los puertos 80 y 443, y vuelve a ejecutarme."
di "Listo. LIV esta en https://$DIRECCION"
echo "Ahora enlaza LIV: se hace desde el programa, en tu PC. La tablet se anade despues, desde ese mismo sitio."
/usr/local/bin/liv codigo pc
