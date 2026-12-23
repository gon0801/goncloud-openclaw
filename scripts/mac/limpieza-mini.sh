#!/bin/bash
# Limpieza nocturna de la Mac mini: borra lo que se acumula solo y ya nadie usa, para que
# el disco nunca junte basura. La llama respaldo-completo.sh al empezar, así la basura
# tampoco viaja al espejo, y nunca hace fallar el respaldo.
#
# La primera limpieza, a mano el 2026-12-13, liberó 10.6 GB. Lo más grande eran 130 copias
# de Chrome (code_sign_clone): Chrome hace una al abrirse y no la borra si lo cierran a la
# fuerza, como hace el navegador de OpenClaw. El resto eran restos de actualizaciones de
# OpenClaw, temporales viejos e imágenes ya enviadas por Telegram.
#
# Nada de lo que borra se respalda (respaldo-excluye.txt) y todo se vuelve a crear solo si
# hace falta. Una copia o un resto que algún proceso tiene abierto no se toca. En los
# temporales sí se borran las carpetas vacías viejas aunque alguien las tenga abiertas:
# OpenClaw las vuelve a crear cuando las necesita.
#
# El 2026-12-22 el disco amaneció con 3.8 GB libres por basura que esta limpieza no
# miraba: temporales de agentes en /tmp (renders, cuadros de video, copias de Refugio),
# DerivedData de Xcode, instaladores de actualizaciones ya aplicadas y versiones viejas de
# Claude Code. Ahora también las borra, y avisa por Telegram de pruebas de Godot sin
# pantalla colgadas y de disco bajo. LM_SECO=1 solo anota lo que borraría.
set -uo pipefail

LM_HOME="${LM_HOME:-$HOME}"
LM_CLONES="${LM_CLONES:-$(dirname "$(getconf DARWIN_USER_DIR)")/X/com.google.Chrome.code_sign_clone}"
LM_TEMP="${LM_TEMP:-$(getconf DARWIN_USER_TEMP_DIR)}"
LM_LSOF="${LM_LSOF:-/usr/sbin/lsof}"
LM_TMP="${LM_TMP:-/private/tmp}"
LM_XCRUN="${LM_XCRUN:-/usr/bin/xcrun}"
LM_PS="${LM_PS:-/bin/ps}"
LM_SECO="${LM_SECO:-}"                 # no vacío: solo anota lo que borraría
LM_MIN_GB="${LM_MIN_GB:-20}"           # avisa si quedan menos GB libres
LM_GODOT_HORAS="${LM_GODOT_HORAS:-6}"  # avisa de Godot sin pantalla que lleve más
LM_TELEGRAM="${LM_TELEGRAM:-6470689715}"
LM_OPENCLAW="${LM_OPENCLAW:-$HOME/.openclaw/bin/openclaw}"
LM_OSASCRIPT="${LM_OSASCRIPT:-/usr/bin/osascript}"
LM_TOPE_AVISO="${LM_TOPE_AVISO:-120}"  # segundos para que OpenClaw mande el aviso

log() { printf '[%s] limpieza: %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }
libre_gb() { df -k "$LM_HOME" | awk 'NR==2 {printf "%.1f", $4/1048576}'; }
borrar() { if [ -n "$LM_SECO" ]; then log "borraría: $*"; else rm -rf "$@"; fi; }

# Telegram por OpenClaw y, si no contesta, aviso local. Nunca hace fallar la limpieza.
avisar() {
  log "aviso: $1"
  [ -n "$LM_SECO" ] && return 0
  if [ -n "${LM_AVISO_CMD:-}" ]; then "$LM_AVISO_CMD" "$1"; return 0; fi
  con_tope_aviso "$LM_OPENCLAW" message send --channel telegram -t "$LM_TELEGRAM" -m "Mac mini: $1" --json ||
    "$LM_OSASCRIPT" -e "display notification \"$1\" with title \"Limpieza Mac mini\"" >/dev/null 2>&1 || true
}

# Un gateway colgado no puede trabar la limpieza: pasado el tope, SIGALRM corta el
# proceso (el mismo tope de respaldo-comun.sh, que no deja temporizadores huérfanos ni
# depende de que el programa atienda SIGTERM) y se cae al aviso local.
con_tope_aviso() {
  /usr/bin/perl -e 'alarm shift; exec @ARGV or exit 127' "$LM_TOPE_AVISO" "$@" >/dev/null 2>&1
}

# Lo que tienen abierto los procesos del usuario. Sin esa lista no se borra ningún
# directorio: un Chrome abierto usa su copia y sus temporales.
ABIERTOS="$("$LM_LSOF" -nP -u "$(id -u)" -Fn 2>/dev/null)"
# Las líneas de comando de todos los procesos, con su entorno (-E). Un servicio que corre
# desde un venv o una carpeta de /tmp no tiene por qué tener abierto nada adentro (el
# python del venv es un enlace al del sistema y los .py se leen y se cierran), pero su
# ruta sale en el comando o, si llegó por PATH o VIRTUAL_ENV, en el entorno. macOS no
# muestra el entorno de los binarios del sistema, que no corren desde /tmp.
COMANDOS="$("$LM_PS" -E -axww -o command= 2>/dev/null)"

# Borra los directorios de primer nivel de $1 que calcen con $2, lleven más de $3 días
# sin cambios y ningún proceso tenga abiertos.
directorios_viejos() { # $1 carpeta, $2 patrón, $3 días
  local d
  [ -d "$1" ] || return 0
  if [ -z "$ABIERTOS" ]; then
    log "lsof no contestó: no toco $1"
    return 0
  fi
  find "$1" -mindepth 1 -maxdepth 1 -type d -name "$2" -mtime +"$3" -print0 | while IFS= read -r -d '' d; do
    case "$ABIERTOS"$'\n' in
      *"/$(basename "$d")/"* | *"/$(basename "$d")"$'\n'*) log "en uso, lo dejo: $d"; continue ;;
    esac
    borrar "$d"
  done
}

# Borra las entradas de primer nivel de $1 (archivos o carpetas) que calcen con $2, en las
# que nada haya cambiado en $3 días en todo su árbol, que ningún proceso tenga abiertas y
# que no estén en la lista $4 de nombres protegidos (patrones de case separados por |).
# Mira el árbol entero, no solo la carpeta de arriba: un agente que escribe en una
# subcarpeta no cambia la fecha de la de arriba.
entradas_quietas() { # $1 carpeta, $2 patrón, $3 días, $4 protegidos
  local d n
  [ -d "$1" ] || return 0
  if [ -z "$ABIERTOS" ] || [ -z "$COMANDOS" ]; then
    log "lsof o ps no contestaron: no toco $1"
    return 0
  fi
  find "$1" -mindepth 1 -maxdepth 1 -name "$2" -user "$(id -un)" ! -type s ! -type l -print0 | while IFS= read -r -d '' d; do
    n="$(basename "$d")"
    if [ -n "${4:-}" ] && eval "case \"\$n\" in $4) true ;; *) false ;; esac"; then continue; fi
    [ -n "$(find "$d" -mtime -"$3" -print -quit 2>/dev/null)" ] && continue
    case "$ABIERTOS"$'\n' in
      *"/$n/"* | *"/$n"$'\n'*) log "en uso, lo dejo: $d"; continue ;;
    esac
    case "$COMANDOS"$'\n' in
      *"/$n/"* | *"/$n "* | *"/$n:"* | *"/$n"$'\n'*) log "lo usa un proceso, lo dejo: $d"; continue ;;
    esac
    borrar "$d"
  done
}

# Borra los archivos de $1 con más de $2 días sin cambios y las carpetas vacías igual de
# viejas. Un archivo abierto se puede borrar sin romper a quien lo usa.
archivos_viejos() { # $1 carpeta, $2 días
  [ -d "$1" ] || return 0
  if [ -n "$LM_SECO" ]; then
    find "$1" -mindepth 1 -type f -mtime +"$2" | while IFS= read -r f; do log "borraría: $f"; done
    find "$1" -mindepth 1 -type d -empty -mtime +"$2" 2>/dev/null | while IFS= read -r f; do log "borraría: $f"; done
    return 0
  fi
  find "$1" -mindepth 1 -type f -mtime +"$2" -delete
  find "$1" -mindepth 1 -type d -empty -mtime +"$2" -delete 2>/dev/null
}

directorios_viejos "$LM_CLONES" 'code_sign_clone.*' 0
directorios_viejos "$LM_TEMP" 'org.chromium.Chromium.scoped_dir.*' 1
for lib in "$LM_HOME"/.openclaw/tools/node-*/lib; do
  directorios_viejos "$lib" 'openclaw-update-runtime-*' 1
  directorios_viejos "$lib/node_modules" '.openclaw.package-activation-*.superseded-*' 1
done
directorios_viejos "$LM_HOME/.npm/_npx" '*' 30

for carpeta in .openclaw/tmp .openclaw/workspace/tmp .openclaw/media/tool-file-transfer \
    .openclaw/media/browser .openclaw/media/playback-transcode; do
  archivos_viejos "$LM_HOME/$carpeta" 7
done
archivos_viejos "$LM_HOME/.openclaw/workspace/media/outbound" 14

# Temporales que dejan los agentes en /tmp: renders, cuadros de video, copias de prueba.
# Se protegen los sockets y candados de tmux, AO, Claude y el sistema.
entradas_quietas "$LM_TMP" '*' 3 'tmux-*|claude-*|com.apple*|ao-*|cc-socks*|*-lock-*|powerlog|FTABHarvest|node-compile-cache|.*'

# Xcode y simuladores: DerivedData se vuelve a generar al compilar.
entradas_quietas "$LM_HOME/Library/Developer/Xcode/DerivedData" '*' 7
if [ -x "$LM_XCRUN" ]; then
  if [ -n "$LM_SECO" ]; then log "borraría: simuladores no disponibles"
  else "$LM_XCRUN" simctl delete unavailable >/dev/null 2>&1 || log "simctl no pudo borrar los no disponibles"
  fi
fi

# Instaladores de actualizaciones que ya se aplicaron.
for cache in dev.agent-orchestrator.desktop.ShipIt app.openbot.desktop.ShipIt agent-orchestrator-updater openbot-updater; do
  entradas_quietas "$LM_HOME/Library/Caches/$cache" '*' 7
done

# Versiones viejas de Claude Code: se queda la que apunta ~/.local/bin/claude.
versiones="$LM_HOME/.local/share/claude/versions"
if [ -d "$versiones" ] && actual="$(readlink "$LM_HOME/.local/bin/claude")" && [ -n "$actual" ]; then
  actual="$(basename "$actual")"
  bundle="$(readlink "$versiones/$actual" 2>/dev/null | sed -n 's#^bundles/\([^/]*\)/.*#\1#p')"
  entradas_quietas "$versiones" '*' 7 "bundles|$actual"
  [ -n "$bundle" ] && entradas_quietas "$versiones/bundles" '*' 7 "$bundle"
fi

# Pruebas de Godot sin pantalla que se quedaron colgadas: se avisa, no se matan.
colgadas="$("$LM_PS" -axo pid=,etime=,command= | awk -v tope="$LM_GODOT_HORAS" '
  /Godot/ && /--headless/ && !/awk/ {
    n = split($2, t, /[-:]/); s = 0
    if ($2 ~ /-/) s = t[1]*86400 + t[2]*3600 + t[3]*60 + t[4]
    else if (n == 3) s = t[1]*3600 + t[2]*60 + t[3]
    else s = t[1]*60 + t[2]
    if (s > tope*3600) printf "%s(%dh) ", $1, s/3600
  }')"
[ -n "$colgadas" ] && avisar "hay pruebas de Godot sin pantalla corriendo hace más de ${LM_GODOT_HORAS} h, probablemente colgadas: $colgadas"

libre="$(libre_gb)"
if awk -v l="$libre" -v m="$LM_MIN_GB" 'BEGIN { exit !(l < m) }'; then
  avisar "quedan solo $libre GB libres en el disco (aviso bajo $LM_MIN_GB GB)."
fi
log "terminada, quedan $libre GB libres"
exit 0
