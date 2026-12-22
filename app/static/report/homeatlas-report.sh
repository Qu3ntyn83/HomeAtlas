#!/bin/sh
# HomeAtlas-Melder für Linux: schickt Patchstand, Plattenplatz und fehlgeschlagene Dienste an HomeAtlas.
#
#   Einrichten (als root):  sh homeatlas-report.sh --install http://homeatlas:8099 ha_DEIN_SCHLUESSEL
#   Probelauf ohne Senden:  sh homeatlas-report.sh --dry-run
#   Entfernen:              sh homeatlas-report.sh --uninstall
#
# Der Schlüssel braucht in HomeAtlas nur das Recht „Melden“. Er steht in /etc/homeatlas-report.conf (nur root lesbar).
# Das Skript ändert nichts am System: Es liest, was der Paketmanager bereits weiß. Mit REFRESH=1 in der
# Konfiguration holt es vorher die Paketlisten (apt-get update, dnf makecache …).
# Exitcode 0 = gesendet, 1 = Senden fehlgeschlagen, 2 = Konfiguration fehlt.
VERSION="linux-1.0"
CONF="${HOMEATLAS_CONF:-/etc/homeatlas-report.conf}"
SELF_DST="/usr/local/sbin/homeatlas-report"
LC_ALL=C; export LC_ALL

esc() { printf '%s' "$1" | tr -d '\000-\037' | sed 's/\\/\\\\/g; s/"/\\"/g'; }
have() { command -v "$1" >/dev/null 2>&1; }

install_self() {
  [ "$(id -u)" = 0 ] || { echo "Bitte als root ausführen." >&2; exit 2; }
  [ -n "$1" ] && [ -n "$2" ] || { echo "Aufruf: $0 --install <URL> <Schlüssel> [Stunden]" >&2; exit 2; }
  umask 077
  printf 'URL="%s"\nTOKEN="%s"\nINTERVAL_H=%s\nREFRESH=0\n' "${1%/}" "$2" "${3:-24}" > "$CONF"
  cp "$0" "$SELF_DST" && chmod 755 "$SELF_DST"
  if have systemctl && [ -d /etc/systemd/system ]; then
    printf '[Unit]\nDescription=HomeAtlas-Melder\nAfter=network-online.target\n\n[Service]\nType=oneshot\nExecStart=%s\n' "$SELF_DST" > /etc/systemd/system/homeatlas-report.service
    printf '[Unit]\nDescription=HomeAtlas-Melder\n\n[Timer]\nOnBootSec=5min\nOnUnitActiveSec=%sh\nRandomizedDelaySec=15min\nPersistent=true\n\n[Install]\nWantedBy=timers.target\n' "${3:-24}" > /etc/systemd/system/homeatlas-report.timer
    systemctl daemon-reload && systemctl enable --now homeatlas-report.timer
  else
    if [ "${3:-24}" -ge 24 ]; then WHEN="17 3 * * *"; else WHEN="17 */${3} * * *"; fi
    printf '%s root %s >/dev/null 2>&1\n' "$WHEN" "$SELF_DST" > /etc/cron.d/homeatlas-report
  fi
  echo "Eingerichtet. Erste Meldung:"; exec "$SELF_DST"
}

uninstall_self() {
  [ "$(id -u)" = 0 ] || { echo "Bitte als root ausführen." >&2; exit 2; }
  if have systemctl; then systemctl disable --now homeatlas-report.timer 2>/dev/null; fi
  rm -f /etc/systemd/system/homeatlas-report.service /etc/systemd/system/homeatlas-report.timer /etc/cron.d/homeatlas-report "$CONF" "$SELF_DST"
  have systemctl && systemctl daemon-reload
  echo "Entfernt."; exit 0
}

case "$1" in
  --install) shift; install_self "$@" ;;
  --uninstall) uninstall_self ;;
  --dry-run) DRY=1 ;;
esac

# shellcheck disable=SC1090
[ -r "$CONF" ] && . "$CONF"
URL="${HOMEATLAS_URL:-$URL}"; TOKEN="${HOMEATLAS_TOKEN:-$TOKEN}"; INTERVAL_H="${INTERVAL_H:-24}"
if [ -z "$DRY" ] && { [ -z "$URL" ] || [ -z "$TOKEN" ]; }; then
  echo "Konfiguration fehlt: $CONF mit URL und TOKEN, oder --install aufrufen." >&2; exit 2
fi

# ---- System
HOST="$(hostname 2>/dev/null || cat /etc/hostname)"
OS="$( (. /etc/os-release 2>/dev/null; printf '%s' "${PRETTY_NAME:-$NAME}") )"
[ -r /etc/pve/.version ] || have pveversion && OS="$OS · $(pveversion 2>/dev/null | cut -d/ -f1,2)"
KERNEL="$(uname -r)"
IPS="$( (ip -o -4 addr show scope global 2>/dev/null || true) | awk '$2 !~ /^(docker|veth|br-|virbr|lo|cni|flannel|tailscale|wg|tun|tap|fwbr|fwpr|fwln)/ {split($4,a,"/"); printf "%s\"%s\"", (n++?",":""), a[1]}')"

# ---- Updates
MGR=""; PKGS=""; TOTAL=""; SEC=""; UERR=""; REBOOT=false
if have apt-get; then
  MGR="apt"
  [ "$REFRESH" = 1 ] && apt-get update -qq >/dev/null 2>&1
  OUT="$(apt-get -s -o Debug::NoLocking=true dist-upgrade 2>/dev/null | grep '^Inst ')" || true
  TOTAL="$(printf '%s\n' "$OUT" | grep -c '^Inst ')"
  SEC="$(printf '%s\n' "$OUT" | grep -ci 'security')"
  PKGS="$(printf '%s\n' "$OUT" | awk 'NF {name=$2; from=""; to=""; if ($3 ~ /^\[/) {from=$3; gsub(/[\[\]]/,"",from); to=$4} else to=$3; gsub(/[()]/,"",to);
    sec=(tolower($0) ~ /security/)?"true":"false"; printf "%s{\"name\":\"%s\",\"from\":\"%s\",\"to\":\"%s\",\"security\":%s}", (n++?",":""), name, from, to, sec}')"
  [ -f /var/run/reboot-required ] && REBOOT=true
elif have dnf || have yum; then
  D="$(have dnf && echo dnf || echo yum)"; MGR="$D"
  [ "$REFRESH" = 1 ] && $D -q makecache >/dev/null 2>&1
  OUT="$($D -q check-update 2>/dev/null | awk 'NF==3 && $1 !~ /^(Obsoleting|Last|Security:)/')" || true
  TOTAL="$(printf '%s\n' "$OUT" | grep -c .)"
  SEC="$($D -q updateinfo list --security 2>/dev/null | grep -c .)" || SEC=""
  PKGS="$(printf '%s\n' "$OUT" | awk 'NF {printf "%s{\"name\":\"%s\",\"from\":\"\",\"to\":\"%s\",\"security\":false}", (n++?",":""), $1, $2}')"
  if have needs-restarting; then needs-restarting -r >/dev/null 2>&1 || REBOOT=true; fi
elif have zypper; then
  MGR="zypper"
  [ "$REFRESH" = 1 ] && zypper -q refresh >/dev/null 2>&1
  OUT="$(zypper -q -n list-updates 2>/dev/null | awk -F'|' 'NR>2 && NF>=5 {gsub(/ /,"",$3); gsub(/ /,"",$4); gsub(/ /,"",$5); print $3, $4, $5}')" || true
  TOTAL="$(printf '%s\n' "$OUT" | grep -c .)"
  SEC="$(zypper -q -n list-patches --category security 2>/dev/null | grep -c '|')" || SEC=""
  PKGS="$(printf '%s\n' "$OUT" | awk 'NF {printf "%s{\"name\":\"%s\",\"from\":\"%s\",\"to\":\"%s\",\"security\":false}", (n++?",":""), $1, $2, $3}')"
  [ -f /run/reboot-needed ] && REBOOT=true
elif have apk; then
  MGR="apk"
  [ "$REFRESH" = 1 ] && apk update -q >/dev/null 2>&1
  OUT="$(apk list -u 2>/dev/null | awk '{print $1}')" || true
  TOTAL="$(printf '%s\n' "$OUT" | grep -c .)"
  PKGS="$(printf '%s\n' "$OUT" | awk 'NF {printf "%s{\"name\":\"%s\",\"from\":\"\",\"to\":\"\",\"security\":false}", (n++?",":""), $1}')"
elif have checkupdates; then
  MGR="pacman"
  OUT="$(checkupdates 2>/dev/null)" || true
  TOTAL="$(printf '%s\n' "$OUT" | grep -c .)"
  PKGS="$(printf '%s\n' "$OUT" | awk 'NF {printf "%s{\"name\":\"%s\",\"from\":\"%s\",\"to\":\"%s\",\"security\":false}", (n++?",":""), $1, $2, $4}')"
else
  UERR="kein unterstützter Paketmanager gefunden"
fi

# ---- Platten, Last, Speicher, Dienste
DISKS="$(df -P -k 2>/dev/null | awk 'NR>1 && $1 !~ /^(tmpfs|devtmpfs|overlay|squashfs|udev|none|shm|efivarfs|run)$/ && $1 ~ /^\// && $2>0 && !seen[$1]++ {
  printf "%s{\"mount\":\"%s\",\"used_pct\":%d,\"size_gb\":%d}", (n++?",":""), $6, ($3*100/($3+$4))+0.5, $2/1048576}')"
if have zpool; then
  Z="$(zpool list -H -o name,cap,size 2>/dev/null | awk '{gsub(/%/,"",$2); printf ",{\"mount\":\"zpool %s\",\"used_pct\":%d,\"size_gb\":0}", $1, $2}')"
  DISKS="${DISKS}${Z}"; DISKS="${DISKS#,}"
fi
CPUS="$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 1)"
LOAD="$(awk -v c="$CPUS" '{printf "%d", $1*100/c}' /proc/loadavg 2>/dev/null)"
MEM="$(awk '/^MemTotal:/ {t=$2} /^MemAvailable:/ {a=$2} END {if (t>0) printf "%d", (t-a)*100/t}' /proc/meminfo 2>/dev/null)"
UPH="$(awk '{printf "%d", $1/3600}' /proc/uptime 2>/dev/null)"
UNITS=""
if have systemctl; then
  UNITS="$(systemctl --failed --no-legend --plain 2>/dev/null | awk 'NF {printf "%s\"%s\"", (n++?",":""), $1}')"
fi

JSON="$(printf '{"host":"%s","ips":[%s],"os":"%s","kernel":"%s","agent":"%s","interval_h":%s,"now":%s,"updates":{"manager":"%s","total":%s,"security":%s,"reboot":%s,"error":"%s","packages":[%s]},"disks":[%s],"failed_units":[%s],"load":{"pct":%s},"mem_pct":%s,"uptime_h":%s}' \
  "$(esc "$HOST")" "$IPS" "$(esc "$OS")" "$(esc "$KERNEL")" "$VERSION" "$INTERVAL_H" "$(date +%s)" \
  "$MGR" "${TOTAL:-null}" "${SEC:-null}" "$REBOOT" "$(esc "$UERR")" "$PKGS" "$DISKS" "$UNITS" "${LOAD:-null}" "${MEM:-null}" "${UPH:-null}")"

if [ -n "$DRY" ]; then printf '%s\n' "$JSON"; exit 0; fi

n=0
while [ $n -lt 3 ]; do
  if have curl; then
    RES="$(printf '%s' "$JSON" | curl -fsS -m 30 -X POST -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' --data-binary @- "$URL/api/report" 2>&1)" && { echo "$RES"; exit 0; }
  elif have wget; then
    RES="$(wget -q -T 30 -O - --header="Authorization: Bearer $TOKEN" --header='Content-Type: application/json' --post-data="$JSON" "$URL/api/report" 2>&1)" && { echo "$RES"; exit 0; }
  else
    echo "Weder curl noch wget gefunden." >&2; exit 1
  fi
  n=$((n + 1)); sleep $((n * 20))
done
echo "Senden an $URL fehlgeschlagen: $RES" >&2
exit 1
