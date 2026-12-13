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
set -uo pipefail

LM_HOME="${LM_HOME:-$HOME}"
LM_CLONES="${LM_CLONES:-$(dirname "$(getconf DARWIN_USER_DIR)")/X/com.google.Chrome.code_sign_clone}"
LM_TEMP="${LM_TEMP:-$(getconf DARWIN_USER_TEMP_DIR)}"
LM_LSOF="${LM_LSOF:-/usr/sbin/lsof}"

log() { printf '[%s] limpieza: %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }
libre_gb() { df -k "$LM_HOME" | awk 'NR==2 {printf "%.1f", $4/1048576}'; }

# Lo que tienen abierto los procesos del usuario. Sin esa lista no se borra ningún
# directorio: un Chrome abierto usa su copia y sus temporales.
ABIERTOS="$("$LM_LSOF" -nP -u "$(id -u)" -Fn 2>/dev/null)"

# Borra los directorios de primer nivel de $1 que calcen con $2, lleven más de $3 días
# sin cambios y ningún proceso tenga abiertos.
directorios_viejos() { # $1 carpeta, $2 patrón, $3 días
  local d
  [ -d "$1" ] || return 0
  if [ -z "$ABIERTOS" ]; then
    log "lsof no contestó: no toco $1"
    return 0
  fi
  find "$1" -mindepth 1 -maxdepth 1 -type d -name "$2" -mtime +"$3" | while IFS= read -r d; do
    case "$ABIERTOS"$'\n' in
      *"/$(basename "$d")/"* | *"/$(basename "$d")"$'\n'*) log "en uso, lo dejo: $d"; continue ;;
    esac
    rm -rf "$d"
  done
}

# Borra los archivos de $1 con más de $2 días sin cambios y las carpetas vacías igual de
# viejas. Un archivo abierto se puede borrar sin romper a quien lo usa.
archivos_viejos() { # $1 carpeta, $2 días
  [ -d "$1" ] || return 0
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

log "terminada, quedan $(libre_gb) GB libres"
exit 0
