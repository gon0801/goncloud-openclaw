#!/bin/bash
# Respaldo diario de la Mac mini del gateway hacia gonserver, como espejo incremental con
# rsync, para poder reinstalar en otra Mac (docs/runbooks/reinstalar-desde-respaldo.md).
#
# Hasta el 2026-12-13 subía entero cada noche un tarball de 9.6 GB, que además le hacía
# agregar ~11 GB diarios a restic. De los 20 GB y 783 689 archivos de ~/.openclaw, lo que
# vale la pena respaldar son 5.50 GB y 172 849 archivos, y de esos cambian 119 archivos y
# 0.34 GB al día. Así que ahora se manda solo lo que cambió.
#
# En gonserver, bajo /mnt/data/backups/openclaw-mini/:
#
#   home/<ruta relativa a $HOME>/   una rsync por raíz de respaldo-raices.txt, con --delete
#   bases/<ruta relativa a $HOME>/  snapshots consistentes de las bases de datos vivas
#   RESPALDO.txt                    la nota para quien restaura
#   LISTO                           el sello de corrida completa, se escribe al final
#
# Restaurar es copiar home/ sobre $HOME y después bases/ sobre $HOME, que deja cada
# snapshot justo en el lugar de su base viva.
#
# Qué se copia y qué se deja fuera son dos archivos de datos al lado de este, no
# condicionales aquí: respaldo-raices.txt y respaldo-excluye.txt.
#
# Sube como clawbackup@gonserver con una llave propia de la Mini cuyo command= forzado es
# `rrsync /mnt/data/backups/openclaw-mini`. Cada transferencia tiene 3 intentos con tope de
# tiempo, alternando WireGuard y Tailscale. Una corrida que falla avisa por Telegram; una
# que sale bien, no: de eso se encarga el vigía del servidor mirando el sello.
#
# Corre con el bash 3.2 de macOS y con el openrsync de /usr/bin/rsync (protocolo 29, sin
# rsync de Homebrew). Todo lo de afuera se cambia por entorno para probarlo sin red
# (scripts/tests/test-respaldo-completo.sh).
set -uo pipefail
umask 077

RC_DIR="${RC_DIR:-$HOME/respaldo-completo}"
RC_LOG="${RC_LOG:-$HOME/Library/Logs/goncloud/respaldo-completo.log}"
OPENCLAW_BIN="${OPENCLAW_BIN:-$HOME/.openclaw/bin/openclaw}"   # para avisar y para la versión de la nota
RC_SERVIDORES="${RC_SERVIDORES:-10.13.13.1 100.127.167.103}"   # WireGuard, luego Tailscale
RC_USUARIO="${RC_USUARIO:-clawbackup}"
RC_LLAVE="${RC_LLAVE:-$HOME/.ssh/claw_mini_espejo}"
RC_SSH="${RC_SSH:-ssh}"
RC_RSYNC="${RC_RSYNC:-/usr/bin/rsync}"
RC_SQLITE3="${RC_SQLITE3:-/usr/bin/sqlite3}"
RC_INTENTOS="${RC_INTENTOS:-3}"
RC_ESPERA="${RC_ESPERA:-60}"              # segundos entre intentos de una transferencia
RC_TOPE="${RC_TOPE:-3600}"                # segundos por intento
# La transferencia más grande es ~/.openclaw: 4.7 GB la primera noche (5.50 GB del
# conjunto incluido menos los 0.79 GB de bases vivas, que van en bases/). A los 5-8 MB/s
# medidos contra Helsinki (177 ms) son 10 a 16 min, y la primera corrida entera mueve 6-7
# GB entre todas las raíces. Las noches siguientes son ~0.4 GB y terminan en minutos. Una
# hora por intento deja margen para una noche lenta sin quemar un intento. Sin --partial:
# openrsync escribe a un temporal y renombra, así que un intento cortado no deja un
# archivo a medias en el espejo, y el siguiente intento solo manda lo que falta.
RC_TOPE_BASE="${RC_TOPE_BASE:-900}"       # segundos por `sqlite3 .backup` (la base más grande son 153 MB)
RC_MAX_BORRADOS="${RC_MAX_BORRADOS:-20000}"
# El seguro que reemplaza al "pesa menos de la mitad que el anterior" del vigía, que no
# quiere decir nada en un espejo. El conjunto incluido son 172 849 archivos y cambian 119
# al día, así que 20 000 queda muy por encima de cualquier noche normal y muy por debajo
# de un árbol de origen que se derrumbó. Lo caza ANTES de que llegue al servidor, que es
# mejor que enterarse después.
RC_TELEGRAM="${RC_TELEGRAM:-6470689715}"
RC_FECHA="${RC_FECHA:-$(date +%Y%m%d)}"
RC_RAICES="${RC_RAICES:-$(dirname "$0")/respaldo-raices.txt}"
RC_EXCLUYE="${RC_EXCLUYE:-$(dirname "$0")/respaldo-excluye.txt}"
# Prefijo de los destinos. Vacío en producción: rrsync antepone su directorio restringido
# a toda ruta que reciba (support/rrsync: `if is_root_relative_arg: arg = args.dir + arg`),
# así que una ruta absoluta se duplicaría y el espejo acabaría en
# /mnt/data/backups/openclaw-mini/mnt/data/backups/openclaw-mini/. Los destinos van
# relativos a /mnt/data/backups/openclaw-mini, el directorio al que la llave está
# restringida. Las pruebas lo apuntan a una carpeta local para correr el rsync de verdad.
RC_DESTINO="${RC_DESTINO:-}"

mkdir -p "$(dirname "$RC_LOG")" "$RC_DIR"
exec >>"$RC_LOG" 2>&1

log() { printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }
FALLAS=""
falla() { FALLAS="${FALLAS:+$FALLAS; }$*"; log "FALLA: $*"; }
# Lock, señales, limpieza y tope por intento: lo mismo que el respaldo de OpenBot, en
# scripts/mac/respaldo-comun.sh.
LIB="$(dirname "$0")/respaldo-comun.sh"
[ -r "$LIB" ] || { printf 'falta %s\n' "$LIB"; exit 1; }
. "$LIB"

avisar() {
  local texto="El respaldo completo de la Mac mini a gonserver falló: $1. Revisa $RC_LOG."
  if [ -n "${RC_AVISO_CMD:-}" ]; then
    "$RC_AVISO_CMD" "$texto" && log "aviso enviado" && return 0
  elif con_tope 120 "$OPENCLAW_BIN" message send --channel telegram -t "$RC_TELEGRAM" \
      -m "$texto" --json >/dev/null 2>&1; then
    log "aviso enviado por Telegram"; return 0
  elif /usr/bin/osascript -e 'display notification "El respaldo completo falló. Ver ~/Library/Logs/goncloud/respaldo-completo.log" with title "Respaldo completo"' >/dev/null 2>&1; then
    log "aviso local (Telegram no contestó)"; return 0
  fi
  log "no se pudo avisar"
}
trap al_salir EXIT
trampas_de_senal

tomar_lock || exit $?
limpiar_temporales
TMP="$(mktemp -d "$RC_DIR/.tmp.XXXXXX")"
INICIO="$(date +%s)"
log "inicio $RC_FECHA"

# 0. La basura que se acumula sola (limpieza-mini.sh), antes de copiar nada. Nunca frena el respaldo.
RC_LIMPIEZA="${RC_LIMPIEZA:-$(dirname "$0")/limpieza-mini.sh}"
if [ -x "$RC_LIMPIEZA" ]; then
  con_tope "${RC_TOPE_LIMPIEZA:-600}" "$RC_LIMPIEZA" || log "la limpieza falló; sigo con el respaldo"
else
  log "no está instalada la limpieza ($RC_LIMPIEZA); sigo con el respaldo"
fi

for archivo in "$RC_RAICES" "$RC_EXCLUYE"; do
  [ -r "$archivo" ] || { falla "falta $archivo"; log "terminado con fallas"; exit 1; }
done

# Raíces como "marca ruta", sin comentarios ni líneas en blanco.
raices() { sed -e 's/[ 	]*#.*//' -e '/^[ 	]*$/d' "$RC_RAICES"; }
RUTAS_DECLARADAS="$(raices | awk '{ printf " %s", $2 } END { print " " }')"

# Filas de respaldo-excluye.txt que aplican a una raíz, como "categoría<TAB>patrón". Las
# columnas se separan con dos espacios o más, así que un patrón puede traer un espacio
# ("Code Cache") sin partirse en dos campos.
filas_excluye() { # $1 raíz
  awk -F'[ 	][ 	]+' -v raiz="$1" '
    { sub(/[ 	]*#.*/, "") }
    NF == 0 { next }
    $1 == raiz || $1 == "*" { printf "%s\t%s\n", $3, $2 }
  ' "$RC_EXCLUYE"
}

# Una fila mal escrita no se puede ignorar en silencio: un patrón que se cae de la lista
# sube los 4 GB de renders, y uno que se cae de la categoría base manda una base de datos
# partida al espejo. Así que la corrida no arranca si alguna fila no cuadra.
revisar_excluye() {
  awk -F'[ 	][ 	]+' -v rutas="$RUTAS_DECLARADAS" '
    { linea = $0; sub(/[ 	]*#.*/, "") }
    NF == 0 { next }
    {
      if (NF != 3) {
        print "la línea " NR " no trae raíz, patrón y categoría separados por dos espacios o más: " linea; malas++; next
      }
      if ($1 != "*" && index(rutas, " " $1 " ") == 0) {
        print "la línea " NR " habla de la raíz " $1 ", que no está en respaldo-raices.txt"; malas++; next
      }
      if ($3 !~ /^(reinstala|cache|temporal|renders|base)$/) {
        print "la línea " NR " tiene la categoría desconocida \"" $3 "\""; malas++; next
      }
      if ($3 != "base" && $2 !~ /^\/.*\/$/) {
        print "la línea " NR " es de la categoría " $3 " y su patrón \"" $2 "\" no es una ruta anclada (/algo/), así que la pasada de snapshots no lo podría podar"; malas++
      }
    }
    END { exit (malas > 0) }
  ' "$RC_EXCLUYE"
}
if ! revisar_excluye > "$TMP/excluye.err"; then
  falla "respaldo-excluye.txt tiene filas inválidas: $(tr '\n' '; ' < "$TMP/excluye.err" | cut -c1-300)"
  log "terminado con fallas"; exit 1
fi

# Un archivo de filtros por raíz, que es lo que recibe --exclude-from.
filtros_de() { # $1 raíz, $2 archivo de salida
  filas_excluye "$1" | cut -f2- > "$2"
  [ -s "$2" ] || return 1   # toda raíz hereda al menos los patrones base de la fila *
}

# Las bases vivas de una raíz, sin las que viven dentro de algo excluido: una base bajo
# tools/ no va al espejo, así que tampoco tiene por qué costar un snapshot. Los -wal, -shm
# y -journal quedan fuera del recorrido porque `sqlite3 .backup` escribe una copia
# completa que no los necesita; siguen en la lista de exclusión para que un WAL viejo no
# llegue nunca al espejo.
bases_de() { # $1 raíz
  local raizdir="$HOME/$1" categoria patron relativa
  local -a poda nombres
  poda=(-false); nombres=(-false)
  while IFS="$(printf '\t')" read -r categoria patron; do
    case "$categoria:$patron" in
      base:*-wal|base:*-shm|base:*-journal) ;;
      base:*) nombres=("${nombres[@]}" -o -name "$patron") ;;
      *) relativa="${patron#/}"; relativa="${relativa%/}"
         poda=("${poda[@]}" -o -path "$raizdir/$relativa") ;;
    esac
  done < <(filas_excluye "$1")
  find "$raizdir" \( "${poda[@]}" \) -prune -o -type f \( "${nombres[@]}" \) -print
}

# Una transferencia con reintentos, alternando WireGuard y Tailscale por número de intento,
# igual que subir() en respaldo-comun.sh. Deja en ENVIADOS y ARCHIVOS lo que mandó.
ENVIADOS=0; ARCHIVOS=0
transferir() { # $1 origen, $2 subruta destino, luego banderas extra de rsync
  local origen="$1" sub="$2"; shift 2
  local intento=1 host rc causa
  ENVIADOS=0; ARCHIVOS=0
  while :; do
    host="$(echo "$RC_SERVIDORES" | awk -v i="$intento" '{ print $((i - 1) % NF + 1) }')"
    # -rlptDz y no -a: con -a openrsync manda -g -o, y el receptor corre como el usuario
    # clawbackup, que no puede poner dueño ni grupo. Tampoco -R: openrsync manda el
    # --relative largo y rrsync lo rechaza.
    # --timeout es el tope de silencio, no el de la transferencia: con el enlace muerto el
    # intento se da por perdido a los 10 min y se va al otro servidor en vez de quemar la
    # hora entera de con_tope. Mientras algo se mueve no cuenta.
    con_tope "$RC_TOPE" "$RC_RSYNC" -rlptDz --no-motd --stats --timeout=600 "$@" \
      -e "$RC_SSH -i $RC_LLAVE -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=20 -o ServerAliveInterval=15 -o ServerAliveCountMax=4" \
      "$origen" "$RC_USUARIO@$host:${RC_DESTINO:+$RC_DESTINO/}$sub" \
      > "$TMP/rsync.out" 2> "$TMP/rsync.err"
    rc=$?
    if [ "$rc" -eq 0 ]; then
      ENVIADOS="$(sed -n 's/^sent \([0-9][0-9]*\) bytes.*/\1/p' "$TMP/rsync.out" | tail -1)"
      ARCHIVOS="$(sed -n 's/^Number of files transferred: \([0-9][0-9]*\).*/\1/p' "$TMP/rsync.out" | tail -1)"
      case "$ENVIADOS" in ''|*[!0-9]*) ENVIADOS=0 ;; esac
      case "$ARCHIVOS" in ''|*[!0-9]*) ARCHIVOS=0 ;; esac
      log "$sub: espejado en $host ($ARCHIVOS archivos, $ENVIADOS bytes)"
      return 0
    elif [ "$rc" -eq 25 ]; then
      # Más borrados que el tope: el árbol de origen se derrumbó o la lista de exclusión
      # cambió de golpe. Reintentarlo no arregla nada, así que se para aquí.
      falla "$sub pasó el tope de $RC_MAX_BORRADOS borrados: revisa el origen y, si el cambio es a propósito, sube RC_MAX_BORRADOS"
      return 1
    fi
    causa="$(tr '\n' ' ' < "$TMP/rsync.err" | sed 's/ *$//' | cut -c1-160)"
    [ -n "$causa" ] || causa="rsync salió $rc sin decir nada (tope de ${RC_TOPE}s)"
    if [ "$intento" -ge "$RC_INTENTOS" ]; then
      falla "$sub no se espejó tras $intento intento(s): $causa"; return 1
    fi
    log "$sub: intento $intento a $host falló ($causa); otro en ${RC_ESPERA}s"
    intento=$((intento + 1)); sleep "$RC_ESPERA"
  done
}

RESUMEN=""
TOTAL_BYTES=0
anotar() { # $1 subruta
  RESUMEN="$RESUMEN
  $1: $ARCHIVOS archivos, $ENVIADOS bytes"
  TOTAL_BYTES=$((TOTAL_BYTES + ENVIADOS))
}

espejar() { # $1 origen, $2 subruta destino, $3 archivo de filtros
  transferir "$1" "$2" --delete --delete-excluded --max-delete="$RC_MAX_BORRADOS" \
    --exclude-from="$3" && anotar "$2"
}
copiar() { # $1 origen, $2 subruta destino: sin --delete, el destino no es un espejo
  transferir "$1" "$2" && anotar "$2"
}

# 1. El esqueleto: los archivos sueltos de respaldo-raices.txt y los directorios padre de
# las raíces anidadas, en un árbol que se manda a home/ sin --delete.
#
# No es un rodeo. Del otro lado contesta el rsync 3.2.8 de gonserver, que del destino solo
# crea el último nivel: la primera noche, con el espejo vacío, home/Library/LaunchAgents/
# moriría porque home/ y home/Library/ todavía no existen. Mandar un árbol los crea como
# entradas de la transferencia, que es lo que sí hace cualquier rsync, y deja el camino
# listo para las demás raíces. (El openrsync de la Mini sí crea la cadena entera cuando
# habla consigo mismo, que es como corre la prueba, así que esto no se puede comprobar sin
# el servidor; por eso va escrito aquí.)
#
# Sin --delete porque su destino es home/ entero: con --delete se llevaría todas las
# raíces de un plumazo. A cambio, un archivo suelto que se saque de respaldo-raices.txt
# deja su copia vieja en el espejo, igual que una raíz que se saca (está en el runbook).
FALTAN_REQ=""
AUSENTES_OPT=""
RAICES_DIR="$TMP/raices-dir"     # una ruta por línea, para que una con espacios no se parta
preparar_esqueleto() {
  local marca ruta origen suelto="$TMP/suelto"
  mkdir -p "$suelto"; : > "$RAICES_DIR"
  while read -r marca ruta; do
    origen="$HOME/$ruta"
    if [ ! -e "$origen" ] && [ ! -L "$origen" ]; then
      if [ "$marca" = req ]; then FALTAN_REQ="${FALTAN_REQ:+$FALTAN_REQ, }~/$ruta"
      else AUSENTES_OPT="${AUSENTES_OPT:+$AUSENTES_OPT, }~/$ruta"; fi
      continue
    fi
    if [ -d "$origen" ] && [ ! -L "$origen" ]; then
      printf '%s\n' "$ruta" >> "$RAICES_DIR"
      case "$ruta" in */*) mkdir -p "$suelto/$(dirname "$ruta")" ;; esac
    else
      # -P para que un enlace viaje como enlace, igual que lo manda el -l de rsync.
      mkdir -p "$suelto/$(dirname "$ruta")"
      cp -Pp "$origen" "$suelto/$ruta" || falla "no se pudo copiar ~/$ruta al esqueleto"
    fi
  done < <(raices)
  [ -z "$FALTAN_REQ" ] || falla "faltan raíces requeridas: $FALTAN_REQ"
  [ -z "$AUSENTES_OPT" ] || log "raíces opcionales ausentes: $AUSENTES_OPT"
}
preparar_esqueleto
# La raíz Library/LaunchAgents es la carpeta entera, así que existe aunque el plist del
# gateway no esté. Antes la raíz era el patrón ai.openclaw.*.plist y un patrón sin
# coincidencias hacía fallar la corrida; sin esta comprobación esa red se habría perdido
# en silencio, y ese plist es justo lo que hace que una Mac nueva vuelva a levantar
# OpenClaw sola.
set -- "$HOME"/Library/LaunchAgents/ai.openclaw.*.plist
[ -e "$1" ] || falla "no hay ningún ~/Library/LaunchAgents/ai.openclaw.*.plist: sin él una Mac nueva no levanta el gateway"
copiar "$TMP/suelto/" home/

# 2. Una rsync por raíz que sea un directorio, con sus propios filtros.
while IFS= read -r ruta; do
  if filtros_de "$ruta" "$TMP/filtros"; then
    espejar "$HOME/$ruta/" "home/$ruta/" "$TMP/filtros"
  else
    falla "no salió ningún filtro para ~/$ruta: sin ellos la transferencia subiría lo excluido"
  fi
done < "$RAICES_DIR"

# 3. Las bases vivas, a bases/. El snapshot se rehace solo si la base o su WAL son más
# nuevos que el que ya está guardado, así que una noche normal toca un par de bases de las
# ~311 del conjunto incluido. El árbol se queda entre corridas a propósito: es lo que
# permite saltarse las que no cambiaron.
SNAPSHOTS=0; SALTADAS=0; COPIADAS=""
snapshots() {
  local raiz src rel dst wal n=0
  while IFS= read -r raiz; do
    while IFS= read -r src; do
      [ -n "$src" ] || continue
      rel="${src#"$HOME"/}"; dst="$RC_DIR/bases/$rel"; wal="$src-wal"
      if [ -f "$dst" ] && [ "$dst" -nt "$src" ] && { [ ! -e "$wal" ] || [ "$dst" -nt "$wal" ]; }; then
        SALTADAS=$((SALTADAS + 1)); continue
      fi
      mkdir -p "$(dirname "$dst")"
      n=$((n + 1))
      # El temporal vive en $TMP, bajo $RC_DIR igual que bases/, así que el mv es un
      # renombre dentro del mismo sistema de archivos: o está el snapshot viejo o el nuevo.
      if con_tope "$RC_TOPE_BASE" "$RC_SQLITE3" "$src" ".backup '$TMP/base.$n'" \
          > "$TMP/sqlite.out" 2> "$TMP/sqlite.err"; then
        # Si el mv falla (disco lleno es el caso real) se queda el snapshot de ayer. Eso
        # tiene que contar como falla: si no, la corrida sellaría LISTO igual, el vigía lo
        # vería fresco y nadie se enteraría de que las bases llevan días sin actualizarse.
        if mv -f "$TMP/base.$n" "$dst"; then
          SNAPSHOTS=$((SNAPSHOTS + 1))
        else
          rm -f "$TMP/base.$n"; falla "no se pudo guardar el snapshot de $rel"
        fi
      else
        # No es una base, está corrupta o alguien la tiene tomada. Perder el archivo sería
        # peor, y una copia cruda es justo lo que hacía el tarball viejo, así que nunca es
        # peor que antes. Queda anotado en RESPALDO.txt.
        #
        # cp -p le deja la fecha del original, así que rsync no la vuelve a mandar aunque
        # la copia se rehaga cada noche: lo que se repite es un cp local, no la subida. A
        # cambio, una base copiada tal cual nunca cuenta como "sin cambios".
        rm -f "$TMP/base.$n"
        log "base copiada tal cual, $rel: $(tr '\n' ' ' < "$TMP/sqlite.err" | cut -c1-120)"
        if cp -p "$src" "$TMP/base.$n" && mv -f "$TMP/base.$n" "$dst"; then
          COPIADAS="${COPIADAS:+$COPIADAS, }$rel"
        else
          rm -f "$TMP/base.$n"; falla "no se pudo respaldar la base $rel"
        fi
      fi
    done < <(bases_de "$raiz")
  done < "$RAICES_DIR"
}
# Un snapshot cuya base ya no existe se va, para que el espejo no acumule basura.
podar_bases() {
  local staged rel
  [ -d "$RC_DIR/bases" ] || return 0
  while IFS= read -r staged; do
    [ -n "$staged" ] || continue
    rel="${staged#"$RC_DIR"/bases/}"
    [ -e "$HOME/$rel" ] || { rm -f "$staged"; log "snapshot podado, su base ya no existe: $rel"; }
  done < <(find "$RC_DIR/bases" -type f)
  find "$RC_DIR/bases" -mindepth 1 -type d -empty -delete 2>/dev/null
}
snapshots
podar_bases
mkdir -p "$RC_DIR/bases"
# Sin filtros: los snapshots se llaman igual que sus bases, así que los patrones de la
# categoría base los excluirían a todos y bases/ llegaría vacío al servidor.
transferir "$RC_DIR/bases/" bases/ --delete --max-delete="$RC_MAX_BORRADOS" && anotar bases/
log "bases: $SNAPSHOTS snapshots nuevos, $SALTADAS sin cambios, copiadas tal cual: ${COPIADAS:-ninguna}"

# 4. La nota de quien restaura. Nunca el contenido de nada: el espejo lleva .ssh y tokens,
# así que de ~/.local/bin van nombres y tamaños, no lo que tienen dentro.
nota() {
  local destino="$TMP/RESPALDO.txt" locbin="$HOME/.local/bin"
  {
    printf 'Espejo de %s, %s. Rutas relativas a $HOME.\n' "$(hostname)" "$RC_FECHA"
    printf 'openclaw: %s\n' "$(con_tope 60 "$OPENCLAW_BIN" --version 2>/dev/null | head -1)"
    printf 'node: %s (%s)\n' "$(con_tope 60 node --version 2>/dev/null)" "$(command -v node)"
    printf '\nSe restaura copiando home/ sobre $HOME y después bases/ sobre $HOME, que deja\n'
    printf 'cada snapshot en el lugar de su base viva. El paso a paso, en\n'
    printf 'docs/runbooks/reinstalar-desde-respaldo.md.\n'
    printf '\nRaíces requeridas que faltaban: %s\n' "${FALTAN_REQ:-ninguna}"
    printf 'Raíces opcionales ausentes: %s\n' "${AUSENTES_OPT:-ninguna}"
    printf 'Bases copiadas tal cual, sin snapshot: %s\n' "${COPIADAS:-ninguna}"
    printf '\n~/.local/bin no se respalda: son binarios que se vuelven a bajar. Lo que tenía,\n'
    printf 'para saber qué reinstalar:\n'
    if [ -d "$locbin" ]; then
      find "$locbin" -maxdepth 1 ! -type d -exec du -h {} + 2>/dev/null \
        | sed "s|$locbin/|  |" | sort -k2
    else
      printf '  no existe\n'
    fi
  } > "$destino"
  copiar "$destino" RESPALDO.txt
}
nota

# 5. El sello, al final y solo si todo salió bien. Un sello viejo es justo lo que caza el
# vigía de gonserver, que solo mira su fecha; el contenido es para una persona.
if [ -n "$FALLAS" ]; then
  log "terminado con fallas"
  exit 1
fi
{
  printf 'Corrida completa de %s, %s, %s s.\n' "$(hostname)" "$RC_FECHA" "$(( $(date +%s) - INICIO ))"
  printf 'Enviado:%s\n' "$RESUMEN"
  printf '  total: %s bytes\n' "$TOTAL_BYTES"
  printf 'Bases: %s snapshots nuevos, %s sin cambios, copiadas tal cual: %s\n' \
    "$SNAPSHOTS" "$SALTADAS" "${COPIADAS:-ninguna}"
} > "$TMP/LISTO"
copiar "$TMP/LISTO" LISTO
[ -z "$FALLAS" ] || { log "terminado con fallas"; exit 1; }
log "terminado sin fallas"
