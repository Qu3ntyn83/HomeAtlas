#!/bin/sh
# HomeAtlas-Melder für Linux: schickt Patchstand, Plattenplatz und fehlgeschlagene Dienste an HomeAtlas.
#
#   Einrichten (als root):  sh homeatlas-report.sh --install http://homeatlas:8099 ha_DEIN_SCHLUESSEL [Minuten]
#   Probelauf ohne Senden:  sh homeatlas-report.sh --dry-run
#   Pakete sofort neu prüfen: homeatlas-report --full
#   Entfernen:              sh homeatlas-report.sh --uninstall
#
# Für den Plattenzustand braucht es smartmontools (smartctl); ohne das Paket fehlt nur dieser Teil.
# Prozesse und Logs: WATCH_PROCS="nginx postgres" und WATCH_UNITS="docker.service" in der Konfiguration prüfen, ob etwas läuft.
# In /etc/homeatlas-report.logs steht je Zeile ein Logmuster:  Name|journal|Regex  oder  Name|/var/log/datei.log|Regex
# Gemeldet werden nur Treffer seit der letzten Meldung. Ohne eigene Muster sucht der Melder im Kernel-Log nach
# Speichermangel und Plattenfehlern (abschalten mit LOG_KERNEL=0).
# Auf Docker-Hosts meldet der Melder, welcher Container mit welchem Ziel im Internet spricht (aus der Verbindungstabelle
# des Kernels; mit conntrack oder /proc/net/nf_conntrack). HomeAtlas wertet das nur aus, wenn dort „Verbindungen“
# eingeschaltet ist. Abschalten mit REPORT_CONNS=0 in der Konfiguration.
# Updates per Klick aus HomeAtlas: nur, wenn hier ALLOW_UPDATE=1 (und für den Neustart ALLOW_REBOOT=1) in der
# Konfiguration steht. Der Melder kennt genau diese zwei Aktionen und führt nichts anderes aus.
# Der Schlüssel braucht in HomeAtlas nur das Recht „Melden“. Er steht in /etc/homeatlas-report.conf (nur root lesbar).
# Das Skript ändert nichts am System: Es liest, was der Paketmanager bereits weiß. Mit REFRESH=1 in der
# Konfiguration holt es vorher die Paketlisten (apt-get update, dnf makecache …).
# Gemeldet wird alle INTERVAL_MIN Minuten (Standard 5): Platten, Last, Speicher, Dienste. Die Paketliste ist teurer und
# wird nur alle PKG_H Stunden (Standard 24) neu geprüft; dazwischen schickt der Melder den gemerkten Stand mit.
# Exitcode 0 = gesendet, 1 = Senden fehlgeschlagen, 2 = Konfiguration fehlt.
VERSION="linux-1.5"
LOGCONF="${HOMEATLAS_LOGS:-/etc/homeatlas-report.logs}"
CACHE="${HOMEATLAS_CACHE:-/var/cache/homeatlas-report}"
CONF="${HOMEATLAS_CONF:-/etc/homeatlas-report.conf}"
SELF_DST="/usr/local/sbin/homeatlas-report"
LC_ALL=C; export LC_ALL

esc() { printf '%s' "$1" | tr -d '\000-\037' | sed 's/\\/\\\\/g; s/"/\\"/g'; }
have() { command -v "$1" >/dev/null 2>&1; }

install_self() {
  [ "$(id -u)" = 0 ] || { echo "Bitte als root ausführen." >&2; exit 2; }
  [ -n "$1" ] && [ -n "$2" ] || { echo "Aufruf: $0 --install <URL> <Schlüssel> [Minuten]" >&2; exit 2; }
  MIN="${3:-5}"
  case "$MIN" in ''|*[!0-9]*|0) echo "Minuten muss eine Zahl ab 1 sein." >&2; exit 2 ;; esac
  # Freigaben einer früheren Einrichtung bleiben erhalten
  AU=0; AR=0
  if [ -r "$CONF" ]; then
    grep -q '^ALLOW_UPDATE=1' "$CONF" && AU=1
    grep -q '^ALLOW_REBOOT=1' "$CONF" && AR=1
  fi
  umask 077
  printf 'URL="%s"\nTOKEN="%s"\nINTERVAL_MIN=%s\nPKG_H=24\nREFRESH=0\n# Updates und Neustart per Klick aus HomeAtlas erlauben (1 = ja)\nALLOW_UPDATE=%s\nALLOW_REBOOT=%s\n' "${1%/}" "$2" "$MIN" "$AU" "$AR" > "$CONF"
  cp "$0" "$SELF_DST" && chmod 755 "$SELF_DST"
  if have systemctl && [ -d /etc/systemd/system ]; then
    printf '[Unit]\nDescription=HomeAtlas-Melder\nAfter=network-online.target\n\n[Service]\nType=oneshot\nExecStart=%s\n' "$SELF_DST" > /etc/systemd/system/homeatlas-report.service
    printf '[Unit]\nDescription=HomeAtlas-Melder\n\n[Timer]\nOnBootSec=2min\nOnUnitActiveSec=%smin\nRandomizedDelaySec=%ss\nAccuracySec=15s\n\n[Install]\nWantedBy=timers.target\n' "$MIN" "$([ "$MIN" -ge 60 ] && echo 600 || echo 20)" > /etc/systemd/system/homeatlas-report.timer
    systemctl daemon-reload && systemctl enable --now homeatlas-report.timer
  else
    if [ "$MIN" -ge 1440 ]; then WHEN="17 3 * * *"; elif [ "$MIN" -ge 60 ]; then WHEN="17 */$((MIN / 60)) * * *"; else WHEN="*/$MIN * * * *"; fi
    printf '%s root %s >/dev/null 2>&1\n' "$WHEN" "$SELF_DST" > /etc/cron.d/homeatlas-report
  fi
  echo "Eingerichtet. Erste Meldung:"; exec "$SELF_DST"
}

uninstall_self() {
  [ "$(id -u)" = 0 ] || { echo "Bitte als root ausführen." >&2; exit 2; }
  if have systemctl; then systemctl disable --now homeatlas-report.timer 2>/dev/null; fi
  rm -f /etc/systemd/system/homeatlas-report.service /etc/systemd/system/homeatlas-report.timer /etc/cron.d/homeatlas-report "$CONF" "$SELF_DST"
  rm -rf "$CACHE"
  have systemctl && systemctl daemon-reload
  echo "Entfernt."; exit 0
}

case "$1" in
  --install) shift; install_self "$@" ;;
  --uninstall) uninstall_self ;;
  --dry-run) DRY=1 ;;
  --full) FULL=1 ;;
esac

# shellcheck disable=SC1090
[ -r "$CONF" ] && . "$CONF"
URL="${HOMEATLAS_URL:-$URL}"; TOKEN="${HOMEATLAS_TOKEN:-$TOKEN}"
[ -z "$INTERVAL_MIN" ] && INTERVAL_MIN=$(( ${INTERVAL_H:-24} * 60 ))      # Konfiguration eines älteren Melders: nur Stunden
PKG_H="${PKG_H:-24}"
if [ -z "$DRY" ] && { [ -z "$URL" ] || [ -z "$TOKEN" ]; }; then
  echo "Konfiguration fehlt: $CONF mit URL und TOKEN, oder --install aufrufen." >&2; exit 2
fi

# ---- System
HOST="$(hostname 2>/dev/null || cat /etc/hostname)"
OS="$( (. /etc/os-release 2>/dev/null; printf '%s' "${PRETTY_NAME:-$NAME}") )"
[ -r /etc/pve/.version ] || have pveversion && OS="$OS · $(pveversion 2>/dev/null | cut -d/ -f1,2)"
KERNEL="$(uname -r)"
IPS="$( (ip -o -4 addr show scope global 2>/dev/null || true) | awk '$2 !~ /^(docker|veth|br-|virbr|lo|cni|flannel|tailscale|wg|tun|tap|fwbr|fwpr|fwln)/ {split($4,a,"/"); printf "%s\"%s\"", (n++?",":""), a[1]}')"

# ---- Updates: nur neu prüfen, wenn der gemerkte Stand älter als PKG_H Stunden ist (oder --full, --dry-run)
MGR=""; PKGS=""; TOTAL=""; SEC=""; UERR=""; REBOOT=false; CHECKED=""
NOW="$(date +%s)"
if [ -z "$FULL" ] && [ -z "$DRY" ] && [ -r "$CACHE/updates" ] && [ -r "$CACHE/packages" ]; then
  IFS='|' read -r CHECKED MGR TOTAL SEC REBOOT UERR < "$CACHE/updates" || true
  case "$CHECKED" in ''|*[!0-9]*) CHECKED="" ;; esac
  if [ -n "$CHECKED" ] && [ $((NOW - CHECKED)) -lt $((PKG_H * 3600)) ] && [ "$NOW" -ge "$CHECKED" ]; then
    PKGS="$(cat "$CACHE/packages")"
  else
    CHECKED=""
  fi
fi
if [ -n "$CHECKED" ]; then
  # Der Neustart-Hinweis kostet nichts und soll nicht bis zur nächsten Paketprüfung warten
  # (und nach dem Neustart sofort verschwinden). dnf hat dafür keine Datei, dort gilt der gemerkte Stand.
  case "$MGR" in apt|zypper) REBOOT=false; { [ -f /var/run/reboot-required ] || [ -f /run/reboot-needed ]; } && REBOOT=true ;; esac
elif have apt-get; then
  MGR=""; PKGS=""; TOTAL=""; SEC=""; UERR=""; REBOOT=false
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
if [ -z "$CHECKED" ]; then
  CHECKED="$NOW"
  if [ -z "$DRY" ] && mkdir -p "$CACHE" 2>/dev/null; then
    printf '%s' "$PKGS" > "$CACHE/packages" && printf '%s|%s|%s|%s|%s|%s\n' "$CHECKED" "$MGR" "$TOTAL" "$SEC" "$REBOOT" "$(printf '%s' "$UERR" | tr -d '|\n')" > "$CACHE/updates"
  fi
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

# ---- Hardware-Zustand: SMART, Pools, RAID, Temperatur. smartctl weckt schlafende Platten nicht (-n standby).
jstr() { printf '%s' "$1" | tr -d '\000-\037"\\' | sed 's/^ *//; s/ *$//'; }
SMART=""
if have smartctl && have lsblk && [ "$(id -u)" = 0 ]; then
  for D in $(lsblk -dn -o NAME,TYPE 2>/dev/null | awk '$2=="disk" && $1 !~ /^(loop|zd|ram|zram|sr|fd|nbd)/ {print $1}'); do
    O="$(smartctl -n standby -H -A -i "/dev/$D" 2>/dev/null)"
    [ $(( $? & 2 )) -ne 0 ] && continue                       # schläft oder lässt sich nicht öffnen
    S="$(printf '%s\n' "$O" | awk -v dev="$D" '
      function clean(s) { gsub(/["\\]/, "", s); sub(/^[ \t]+/, "", s); sub(/[ \t]+$/, "", s); return s }
      /^(Device Model|Model Number|Product):/ { m=$0; sub(/^[^:]*:/, "", m); model=clean(m) }
      /^Serial [Nn]umber:/ { m=$0; sub(/^[^:]*:/, "", m); serial=clean(m) }
      /overall-health self-assessment test result:/ { ok=($NF=="PASSED")?"true":"false" }
      /^SMART Health Status:/ { ok=($NF=="OK")?"true":"false" }
      $1==5 && $2 ~ /Reallocated_Sector/ { realloc=$10+0 }
      $1==197 { pending=$10+0 }
      ($1==194 || $1==190) && temp=="" { temp=$10+0 }
      /^Temperature:/ && temp=="" { temp=$2+0 }
      /^Current Drive Temperature:/ && temp=="" { temp=$4+0 }
      /^Percentage Used:/ { w=$3; sub(/%/, "", w); wear=w+0 }
      /^Media and Data Integrity Errors:/ { media=$NF+0 }
      /^Power_On_Hours|^ *9 Power_On_Hours/ { hours=$10+0 }
      /^Power On Hours:/ { h=$4; gsub(/[,.]/, "", h); hours=h+0 }
      END { if (ok=="") ok="null";
        printf "{\"dev\":\"%s\",\"model\":\"%s\",\"serial\":\"%s\",\"ok\":%s,\"temp\":%s,\"realloc\":%s,\"pending\":%s,\"wear\":%s,\"media\":%s,\"hours\":%s}",
          dev, model, serial, ok, (temp==""?"null":temp), (realloc==""?"null":realloc), (pending==""?"null":pending), (wear==""?"null":wear), (media==""?"null":media), (hours==""?"null":hours) }')"
    SMART="${SMART:+$SMART,}$S"
  done
fi
POOLS=""
if have zpool; then
  POOLS="$(zpool list -H -o name,health 2>/dev/null | awk 'NF>=2 {printf "%s{\"name\":\"%s\",\"kind\":\"zfs\",\"state\":\"%s\"}", (n++?",":""), $1, $2}')"
fi
if [ -r /proc/mdstat ]; then
  M="$(awk '/^md[0-9a-z_]* :/ {name=$1; lvl=$4} /\[[U_]+\]/ && name!="" {st=($0 ~ /\[[U]*_[U_]*\]/)?"DEGRADED":"ONLINE"; printf "%s{\"name\":\"%s\",\"kind\":\"%s\",\"state\":\"%s\"}", (n++?",":""), name, lvl, st; name=""}' /proc/mdstat 2>/dev/null)"
  [ -n "$M" ] && POOLS="${POOLS:+$POOLS,}$M"
fi
TEMP=""
for F in /sys/class/hwmon/hwmon*/temp*_input; do
  [ -r "$F" ] || continue
  V="$(cat "$F" 2>/dev/null)"; case "$V" in ''|*[!0-9]*) continue ;; esac
  V=$((V / 1000)); [ "$V" -gt 0 ] && [ "$V" -lt 150 ] && { [ -z "$TEMP" ] || [ "$V" -gt "$TEMP" ]; } && TEMP="$V"
done

# ---- Inventar: was verbaut ist
dmi() { [ -r "/sys/class/dmi/id/$1" ] && jstr "$(cat "/sys/class/dmi/id/$1" 2>/dev/null)"; }
CPU="$(jstr "$(awk -F: '/^model name|^Model|^cpu model/ {print $2; exit}' /proc/cpuinfo 2>/dev/null)")"
RAM_MB="$(awk '/^MemTotal:/ {printf "%d", $2/1024}' /proc/meminfo 2>/dev/null)"
VIRT="$(have systemd-detect-virt && systemd-detect-virt 2>/dev/null)"; [ "$VIRT" = none ] && VIRT=""
HWDISKS=""
if have lsblk; then
  HWDISKS="$(lsblk -dn -b -P -o NAME,SIZE,ROTA,TYPE,MODEL,SERIAL 2>/dev/null | awk '
    function val(k,   r) { if (match($0, k "=\"[^\"]*\"")) { r=substr($0, RSTART+length(k)+2, RLENGTH-length(k)-3); gsub(/\\/, "", r); sub(/[ \t]+$/, "", r); return r } return "" }
    { if (val("TYPE")!="disk" || val("NAME") ~ /^(loop|zd|ram|zram|sr|fd|nbd)/) next;
      printf "%s{\"name\":\"%s\",\"size_gb\":%d,\"rota\":%s,\"model\":\"%s\",\"serial\":\"%s\"}", (n++?",":""), val("NAME"), val("SIZE")/1000000000, (val("ROTA")=="1"?"true":"false"), val("MODEL"), val("SERIAL") }')"
fi
NICS=""
for N in /sys/class/net/*; do
  [ -e "$N/device" ] || continue                              # nur echte Karten, keine Brücken und virtuellen Enden
  SP="$(cat "$N/speed" 2>/dev/null)"; case "$SP" in ''|*[!0-9]*) SP=null ;; esac
  NICS="${NICS:+$NICS,}$(printf '{"name":"%s","mac":"%s","speed":%s}' "$(jstr "${N##*/}")" "$(jstr "$(cat "$N/address" 2>/dev/null)")" "$SP")"
done
HW="$(printf '{"vendor":"%s","model":"%s","serial":"%s","board":"%s","bios":"%s","cpu":"%s","cores":%s,"ram_mb":%s,"virt":"%s","disks":[%s],"nics":[%s]}' \
  "$(dmi sys_vendor)" "$(dmi product_name)" "$(dmi product_serial)" "$(dmi board_name)" "$(dmi bios_version)" "$CPU" "${CPUS:-null}" "${RAM_MB:-null}" "$(jstr "$VIRT")" "$HWDISKS" "$NICS")"
HEALTH="$(printf '{"smart":[%s],"pools":[%s],"temp":%s}' "$SMART" "$POOLS" "${TEMP:-null}")"

# ---- Prozesse und Dienste, die laufen sollen
PROCS=""
for N in $WATCH_PROCS; do
  if have pgrep; then pgrep -x "$N" >/dev/null 2>&1 && OK=true || OK=false; else OK=null; fi
  PROCS="${PROCS:+$PROCS,}$(printf '{"name":"%s","kind":"proc","ok":%s}' "$(jstr "$N")" "$OK")"
done
if have systemctl; then
  for N in $WATCH_UNITS; do
    systemctl is-active --quiet "$N" 2>/dev/null && OK=true || OK=false
    PROCS="${PROCS:+$PROCS,}$(printf '{"name":"%s","kind":"unit","ok":%s}' "$(jstr "$N")" "$OK")"
  done
fi

# ---- Logs: Treffer seit der letzten Meldung. Beim ersten Lauf wird nur der Stand gemerkt, nichts gemeldet.
LOGS=""
logjson() {  # logjson <Name> <Trefferzeilen>
  [ -z "$2" ] && return
  C="$(printf '%s\n' "$2" | grep -c .)"
  L="$(printf '%s\n' "$2" | tail -n 1 | cut -c1-200)"
  LOGS="${LOGS:+$LOGS,}$(printf '{"name":"%s","count":%s,"last":"%s"}' "$(jstr "$1")" "$C" "$(jstr "$L")")"
}
if [ -z "$DRY" ] && mkdir -p "$CACHE" 2>/dev/null; then
  LAST=""; [ -r "$CACHE/last" ] && LAST="$(cat "$CACHE/last")"
  case "$LAST" in ''|*[!0-9]*) LAST="" ;; esac
  if [ -n "$LAST" ] && have journalctl && [ "${LOG_KERNEL:-1}" = 1 ]; then
    K="$(journalctl -k --since "@$LAST" --no-pager -q -o cat 2>/dev/null)"
    logjson "Kernel: Speichermangel" "$(printf '%s\n' "$K" | grep -E 'Out of memory: Killed process|oom-kill:' | tail -n 50)"
    logjson "Kernel: Plattenfehler" "$(printf '%s\n' "$K" | grep -E 'I/O error|EXT4-fs error|BTRFS (error|critical)|XFS .*(Corruption|Internal error)|Medium Error' | tail -n 50)"
  fi
  if [ -r "$LOGCONF" ]; then
    while IFS='|' read -r LN LSRC LRE; do
      case "$LN" in ''|'#'*) continue ;; esac
      [ -n "$LSRC" ] && [ -n "$LRE" ] || continue
      if [ "$LSRC" = journal ]; then
        [ -n "$LAST" ] && have journalctl || continue
        logjson "$LN" "$(journalctl --since "@$LAST" --no-pager -q -o cat 2>/dev/null | grep -E -- "$LRE" | tail -n 50)"
      elif [ -r "$LSRC" ]; then
        OFFF="$CACHE/off.$(printf '%s|%s' "$LN" "$LSRC" | cksum | cut -d' ' -f1)"
        SIZE="$(wc -c < "$LSRC" 2>/dev/null | tr -d ' ')"; case "$SIZE" in ''|*[!0-9]*) continue ;; esac
        OFF=""; [ -r "$OFFF" ] && OFF="$(cat "$OFFF")"
        case "$OFF" in ''|*[!0-9]*) OFF="" ;; esac
        if [ -n "$OFF" ]; then
          [ "$SIZE" -lt "$OFF" ] && OFF=0                    # Datei wurde rotiert: von vorn lesen
          logjson "$LN" "$(tail -c +$((OFF + 1)) "$LSRC" 2>/dev/null | head -c 5000000 | grep -E -- "$LRE" | tail -n 50)"
        fi
        printf '%s' "$SIZE" > "$OFFF"
      fi
    done < "$LOGCONF"
  fi
  printf '%s' "$NOW" > "$CACHE/last"
fi

# Was dieser Rechner auf Zuruf aus HomeAtlas tun darf: nur mit Freigabe in der Konfiguration, nur als root
# ---- Verbindungen der Container ins Internet (nur Docker-Hosts, nur als root; abschalten mit REPORT_CONNS=0)
# Die Firewall sieht nur die Adresse des Hosts. Hier steht, welcher Container hinter einer Verbindung steckt.
CONNS=""
if [ "${REPORT_CONNS:-1}" != 0 ] && have docker && [ "$(id -u)" = 0 ]; then
  CMAP="$(docker ps -q 2>/dev/null | xargs -r docker inspect -f '{{.Name}}{{range .NetworkSettings.Networks}} {{.IPAddress}}{{end}}' 2>/dev/null | sed 's#^/##' | tr -d '"\\')"
  if [ -n "$CMAP" ]; then
    if have conntrack; then CT="$(conntrack -L 2>/dev/null)"; elif [ -r /proc/net/nf_conntrack ]; then CT="$(cat /proc/net/nf_conntrack 2>/dev/null)"; else CT=""; fi
    [ -n "$CT" ] && CONNS="$(printf '%s\n---\n%s\n' "$CMAP" "$CT" | awk '
      !sep { if ($0 == "---") { sep = 1; next } for (i = 2; i <= NF; i++) name[$i] = $1; next }
      { src = ""; dst = ""; dport = ""; proto = ""; b = 0
        for (i = 1; i <= NF; i++) {
          if ($i == "tcp" || $i == "udp") { if (proto == "") proto = $i }
          else if ($i ~ /^src=/) { if (src == "") src = substr($i, 5) }
          else if ($i ~ /^dst=/) { if (dst == "") dst = substr($i, 5) }
          else if ($i ~ /^dport=/) { if (dport == "") dport = substr($i, 7) }
          else if ($i ~ /^bytes=/) b += substr($i, 7)
        }
        if (!(src in name) || proto == "" || dst == "") next
        if (dst ~ /^(10\.|127\.|169\.254\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.|22[4-9]\.|23[0-9]\.|f[cde]|::1)/) next
        k = name[src] " " dst " " dport " " proto
        if (!(k in bytes)) order[++n] = k
        bytes[k] += b }
      END { for (i = 1; i <= n && i <= 300; i++) { split(order[i], p, " ")
              printf "%s{\"c\":\"%s\",\"dst\":\"%s\",\"dport\":%d,\"proto\":\"%s\",\"bytes\":%d}", (i > 1 ? "," : ""), p[1], p[2], p[3], p[4], bytes[order[i]] } }')"
  fi
fi

CAN_U=false; CAN_R=false
if [ "$(id -u)" = 0 ]; then
  [ "$ALLOW_UPDATE" = 1 ] && case "$MGR" in apt|dnf|yum|zypper|apk|pacman) CAN_U=true ;; esac
  [ "$ALLOW_REBOOT" = 1 ] && CAN_R=true
fi

JSON="$(printf '{"host":"%s","ips":[%s],"os":"%s","kernel":"%s","agent":"%s","interval_min":%s,"now":%s,"updates":{"manager":"%s","total":%s,"security":%s,"reboot":%s,"error":"%s","checked":%s,"packages":[%s]},"disks":[%s],"failed_units":[%s],"load":{"pct":%s},"mem_pct":%s,"uptime_h":%s,"health":%s,"hw":%s,"can":{"update":%s,"reboot":%s},"procs":[%s],"logs":[%s],"conns":[%s]}' \
  "$(esc "$HOST")" "$IPS" "$(esc "$OS")" "$(esc "$KERNEL")" "$VERSION" "$INTERVAL_MIN" "$NOW" \
  "$MGR" "${TOTAL:-null}" "${SEC:-null}" "$REBOOT" "$(esc "$UERR")" "$CHECKED" "$PKGS" "$DISKS" "$UNITS" "${LOAD:-null}" "${MEM:-null}" "${UPH:-null}" "$HEALTH" "$HW" "$CAN_U" "$CAN_R" "$PROCS" "$LOGS" "$CONNS")"

if [ -n "$DRY" ]; then printf '%s\n' "$JSON"; exit 0; fi

# Bei kurzem Abstand lohnt langes Wiederholen nicht: die nächste Meldung kommt ohnehin gleich
if [ "$INTERVAL_MIN" -lt 60 ]; then TRIES=2; WAIT=10; else TRIES=3; WAIT=20; fi
post() {  # post <Pfad> <JSON>  → Antwort auf stdout
  if have curl; then
    printf '%s' "$2" | curl -fsS -m 30 -X POST -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' --data-binary @- "$URL$1" 2>&1
  elif have wget; then
    wget -q -T 30 -O - --header="Authorization: Bearer $TOKEN" --header='Content-Type: application/json' --post-data="$2" "$URL$1" 2>&1
  else
    echo "Weder curl noch wget gefunden." >&2; return 127
  fi
}

SENT=""; n=0
while [ $n -lt $TRIES ]; do
  RES="$(post /api/report "$JSON")" && { SENT=1; break; }
  n=$((n + 1)); [ $n -lt $TRIES ] && sleep $((n * WAIT))
done
if [ -z "$SENT" ]; then echo "Senden an $URL fehlgeschlagen: $RES" >&2; exit 1; fi
echo "$RES"

# ---- Auftrag aus HomeAtlas: Updates einspielen oder neu starten. Nur die zwei fest eingebauten Aktionen, nur mit Freigabe.
[ -n "$HOMEATLAS_NOJOB" ] && exit 0
J="$(printf '%s' "$RES" | sed -n 's/.*"job": *{\([^}]*\)}.*/\1/p')"
[ -z "$J" ] && exit 0
jf() { printf '%s' "$J" | tr ',' '\n' | sed -n "s/^ *\"$1\": *\"\{0,1\}\([^\"]*\)\"\{0,1\} *\$/\1/p" | head -n 1; }
J_ID="$(jf id)"; J_ACT="$(jf action)"; J_REBOOT="$(jf reboot)"; J_SECRET="$(jf secret)"
case "$J_ID" in ''|*[!0-9]*) exit 0 ;; esac
case "$J_SECRET" in *[!0-9a-f]*) exit 0 ;; esac
result() {  # result <Code> <Text>
  T="$(printf '%s' "$2" | tail -c 6000 | tr -d '\000-\011\013-\037' | sed 's/\\/\\\\/g; s/"/\\"/g' | awk '{printf "%s\\n", $0}')"
  post /api/report/job "$(printf '{"id":%s,"secret":"%s","rc":%s,"output":"%s"}' "$J_ID" "$J_SECRET" "$1" "$T")" >/dev/null || echo "Ergebnis des Auftrags ließ sich nicht melden." >&2
}
do_update() {
  if have apt-get; then
    DEBIAN_FRONTEND=noninteractive; export DEBIAN_FRONTEND
    apt-get update -q && apt-get -y -q -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold dist-upgrade
  elif have dnf; then dnf -y upgrade
  elif have yum; then yum -y update
  elif have zypper; then zypper -n update
  elif have apk; then apk update && apk upgrade
  elif have pacman; then pacman -Syu --noconfirm
  else echo "kein unterstützter Paketmanager gefunden"; return 3
  fi
}
needs_reboot() {
  if [ -f /var/run/reboot-required ] || [ -f /run/reboot-needed ]; then return 0; fi
  if have needs-restarting; then needs-restarting -r >/dev/null 2>&1 || return 0; fi
  return 1
}
if [ "$(id -u)" != 0 ]; then result 126 "Der Melder läuft nicht als root."; exit 0; fi
case "$J_ACT" in
  update)
    if [ "$ALLOW_UPDATE" != 1 ]; then result 126 "Updates per Klick sind auf diesem Rechner nicht freigegeben (ALLOW_UPDATE=1 in $CONF)."; exit 0; fi
    OUT="$(do_update 2>&1)"; RC=$?
    [ -n "$CACHE" ] && [ -f "$CACHE/updates" ] && : > "$CACHE/updates"          # gemerkten Paketstand verwerfen
    RB=""
    if [ $RC = 0 ] && [ "$J_REBOOT" = true ] && [ "$ALLOW_REBOOT" = 1 ] && needs_reboot; then RB=1; OUT="$OUT
Neustart nötig: der Rechner startet in einer Minute neu."; fi
    result $RC "$OUT"
    HOMEATLAS_NOJOB=1 sh "$0" --full >/dev/null 2>&1          # neuen Stand sofort melden
    [ -n "$RB" ] && { shutdown -r +1 "Neustart nach Updates (HomeAtlas)" >/dev/null 2>&1 || reboot; }
    ;;
  reboot)
    if [ "$ALLOW_REBOOT" != 1 ]; then result 126 "Neustart per Klick ist auf diesem Rechner nicht freigegeben (ALLOW_REBOOT=1 in $CONF)."; exit 0; fi
    result 0 "Der Rechner startet in einer Minute neu."
    shutdown -r +1 "Neustart (HomeAtlas)" >/dev/null 2>&1 || reboot
    ;;
  *) result 2 "Unbekannte Aktion: $J_ACT" ;;
esac
exit 0
