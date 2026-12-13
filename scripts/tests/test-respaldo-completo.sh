#!/bin/bash
# Respaldo completo de la Mini (scripts/mac/respaldo-completo.sh), sin red, de dos formas
# que se complementan:
#
#   - Con el openrsync DE VERDAD (/usr/bin/rsync, el mismo de la Mini) contra una carpeta
#     local, a través de un ssh de mentira que corre el `rsync --server` que le llega. Es
#     la única manera de comprobar que los filtros, --delete, --delete-excluded y la forma
#     del espejo hacen lo que se espera, en vez de comprobar las banderas que uno pasó.
#     De paso mira lo que openrsync le manda al servidor, que es lo que rrsync acepta o
#     rechaza en gonserver.
#   - Con un rsync de mentira para los caminos de falla, que no se pueden provocar con el
#     de verdad: reintentos, tope por intento y el tope de borrados.
#
#   1. Corrida buena sobre un destino vacío: home/ por raíz, bases/ con los snapshots,
#      RESPALDO.txt y LISTO; lo excluido no está y lo incluido sí; ssh va con la llave,
#      IdentitiesOnly, BatchMode y StrictHostKeyChecking=yes; lo que openrsync le manda al
#      servidor no trae -g, -o ni --relative y solo usa opciones que rrsync permite.
#   2. La nota: versiones, raíz opcional ausente, base copiada tal cual y el listado de
#      ~/.local/bin con nombres y tamaños, nunca el contenido de un secreto.
#   3. Segunda corrida: la basura que ya estaba en el receptor y un archivo que antes se
#      copiaba y ahora está excluido se van; la base que no cambió no se vuelve a copiar.
#   4. Una base que cambió se vuelve a copiar y una cuyo origen desapareció se poda, del
#      árbol local y del espejo.
#   5. Una transferencia que falla se reintenta alternando servidores y a la tercera va.
#   6. Sin más intentos: sale 1, avisa una vez por `openclaw message send` con la causa, y
#      no escribe LISTO.
#   7. Pasarse del tope de borrados para la corrida nombrando el tope y la variable.
#   8. Lock vivo: sale 3 sin aviso; lock huérfano: se recupera.
#   9. Una transferencia muda no retiene la corrida: cada intento tiene tope.
#  10. El plist, con la plantilla llena, es válido: 03:30, PATH con node, apunta al script.
#  11. Falta una raíz requerida: sale 1 y avisa una vez nombrándola, pero igual espeja las
#      demás. Una fila mal escrita en respaldo-excluye.txt detiene la corrida antes de subir.
#  12. SIGTERM a media transferencia: sale en el acto por la limpieza, la mata, no deja
#      temporal ni lock, y avisa la causa.
#  13. SIGKILL a media transferencia deja el temporal; la corrida siguiente lo borra.
#
# Corre el script con /bin/bash: en macOS es el 3.2 de la Mini.
# Uso: bash scripts/tests/test-respaldo-completo.sh
set -u
cd "$(dirname "$0")/../.." || exit 1
REPO="$PWD"
S="$REPO/scripts/mac/respaldo-completo.sh"
P="$REPO/scripts/mac/ai.goncloud.respaldo-completo.plist"
fail() { printf 'FAIL: %s\n' "$1"; exit 1; }

RSYNC_REAL="${RSYNC_REAL:-/usr/bin/rsync}"
"$RSYNC_REAL" --version 2>&1 | grep -q openrsync \
  || fail "$RSYNC_REAL no es el openrsync de la Mini: la prueba de filtros no comprobaría lo que corre en producción"
SQLITE3="${SQLITE3:-/usr/bin/sqlite3}"
[ -x "$SQLITE3" ] || fail "falta $SQLITE3"

SB="$(mktemp -d)"
# El caso 14 deja una carpeta sin permiso de escritura, y rsync la copia tal cual al
# destino con -p, así que sin devolverle el permiso el rm -rf no puede entrar.
trap 'chmod -R u+rwX "$SB" 2>/dev/null; rm -rf "$SB"' EXIT
F=20261015
H="$SB/home"; L="$SB/local"; D="$SB/servidor"

# HOME de juguete con la forma real del árbol de la Mini: una raíz de cada tipo, algo
# dentro de cada ruta excluida, una base viva con su WAL y un *.db que no es una base.
armar_home() {
  rm -rf "$H"
  mkdir -p "$H/Library/LaunchAgents" "$H/goncloud-autoupdate" "$H/.claude/cache" "$H/.ssh" \
           "$H/.local/bin" "$H/bin"
  for f in ai.openclaw.gateway.plist ai.goncloud.respaldo-completo.plist cc.goncloud.forja-1.plist; do
    printf '<plist/>\n' > "$H/Library/LaunchAgents/$f"
  done
  printf 'auto\n' > "$H/goncloud-autoupdate/actualizar.sh"
  printf '{}\n' > "$H/.claude/settings.json"; printf 'cacheado\n' > "$H/.claude/cache/x"
  printf '{}\n' > "$H/.claude.json"
  printf 'LLAVE-PRIVADA-SECRETA\n' > "$H/.ssh/claw_mini_espejo"
  printf 'export X=1\n' > "$H/.zshrc"
  printf 'script\n' > "$H/bin/respaldo-completo.sh"
  printf 'binario-grande\n' > "$H/.local/bin/muse-bin"; printf 'otro\n' > "$H/.local/bin/agy"

  local O="$H/.openclaw"
  mkdir -p "$O/state" "$O/agents/main/agent" "$O/credentials" "$O/sub/tools" \
           "$O/tools/node" "$O/git-install" "$O/npm" "$O/tmp" "$O/backups" \
           "$O/workspace/tmp" "$O/workspace/media" "$O/media/tool-file-transfer" \
           "$O/media/browser" "$O/browser/claw/user-data/Default/Cache" \
           "$O/browser/claw/user-data/Default/Code Cache" \
           "$O/browser/claw/user-data/Default/Service Worker/CacheStorage" \
           "$O/browser/claw/user-data/Default/Local Storage" \
           "$O/browser/claw/user-data/GPUPersistentCache/GPUCache/abc" \
           "$O/browser/openclaw/user-data/Default/GPUCache"
  printf '{"v":1}\n' > "$O/openclaw.json"
  printf 'TOKEN-SECRETO\n' > "$O/credentials/token.txt"
  printf 'node\n' > "$O/tools/node/bin"; printf 'release\n' > "$O/git-install/openclaw.tgz"
  printf 'cache\n' > "$O/npm/paquete"; printf 'temporal\n' > "$O/tmp/t"
  printf 'nativo\n' > "$O/backups/openclaw-backup.tar.gz"
  printf 'temporal\n' > "$O/workspace/tmp/t"
  printf 'RENDER-3D\n' > "$O/workspace/media/render.png"
  printf 'paso\n' > "$O/media/tool-file-transfer/a"; printf 'captura\n' > "$O/media/browser/b"
  printf 'cache\n' > "$O/browser/claw/user-data/Default/Cache/data_0"
  printf 'cache\n' > "$O/browser/claw/user-data/Default/Code Cache/js"
  printf 'cache\n' > "$O/browser/claw/user-data/Default/Service Worker/CacheStorage/sw"
  printf 'sesion\n' > "$O/browser/claw/user-data/Default/Local Storage/leveldb"
  : > "$O/browser/claw/user-data/GPUPersistentCache/GPUCache/abc/cache.db"
  printf 'cache\n' > "$O/browser/openclaw/user-data/Default/GPUCache/data_0"
  # /tools/ está anclado al inicio de la transferencia: sub/tools no se excluye, ni para
  # el espejo ni para la pasada de snapshots.
  printf 'legitimo\n' > "$O/sub/tools/legitimo.txt"
  "$SQLITE3" "$O/sub/tools/dato.sqlite" 'create table u(y);' > /dev/null
  "$SQLITE3" "$O/state/otra.sqlite" 'create table v(z);' > /dev/null
  "$SQLITE3" "$O/state/openclaw.sqlite" \
    'pragma journal_mode=wal; create table t(x); insert into t values (1);' > /dev/null
  : > "$O/state/openclaw.sqlite-wal"
  printf 'esto no es una base\n' > "$O/agents/main/agent/notas.db"
  # Las bases nacen en el pasado: así el snapshot de la primera corrida es claramente más
  # nuevo y la segunda lo puede saltar sin depender de la precisión del reloj.
  touch -t 202610140000 "$O/state/openclaw.sqlite" "$O/state/openclaw.sqlite-wal" \
    "$O/state/otra.sqlite" "$O/agents/main/agent/notas.db" "$O/sub/tools/dato.sqlite"
}
armar_home

# openclaw de mentira: --version para la nota, message send anota el aviso.
cat > "$SB/openclaw" <<EOS
#!/bin/sh
printf '%s\n' "\$*" >> "$SB/oc-llamadas"
case "\$1 \$2" in
  "--version ") echo "OpenClaw 2026.9.7 (f8316c9)" ;;
  "message send")
    m=""; prev=""; for a in "\$@"; do [ "\$prev" = -m ] && m="\$a"; prev="\$a"; done
    printf '%s\n' "\$m" >> "$SB/avisos" ;;
esac
EOS
chmod +x "$SB/openclaw"
mkdir -p "$SB/bin"; printf '#!/bin/sh\necho v24.19.0\n' > "$SB/bin/node"; chmod +x "$SB/bin/node"

# ssh de mentira: anota lo que le pasa rsync, quita las opciones de ssh y el usuario@host, y
# corre el resto, que es el `rsync --server` del otro lado. Anota también ese lado, que es
# lo que en gonserver pasa por rrsync.
cat > "$SB/ssh" <<EOS
#!/bin/sh
printf '%s\n' "\$*" >> "$SB/ssh-llamadas"
while [ \$# -gt 0 ]; do
  case "\$1" in
    -i|-o) shift 2 ;;
    *@*) shift; break ;;
    *) shift ;;
  esac
done
printf '%s\n' "\$*" >> "$SB/servidor-llamadas"
exec "\$@"
EOS
chmod +x "$SB/ssh"

# rsync de mentira para los caminos de falla. FAKE_RSYNC_FALLAS = cuántas llamadas fallan
# primero; FAKE_RSYNC = mudo | max-delete.
cat > "$SB/rsync-falso" <<EOS
#!/bin/sh
n=\$(cat "$SB/rsync-n" 2>/dev/null || echo 0); n=\$((n + 1)); echo \$n > "$SB/rsync-n"
printf '%s\n' "\$*" >> "$SB/rsync-llamadas"
if [ "\$n" -le "\${FAKE_RSYNC_FALLAS:-0}" ]; then
  echo "rsync: connect to host failed: Network is unreachable" >&2; exit 255
fi
case "\${FAKE_RSYNC:-}" in
  mudo) echo \$\$ > "$SB/rsync-pid"; exec sleep 30 ;;
  max-delete) case "\$*" in
      *--max-delete=*) echo "Deletions stopped due to --max-delete limit (7 skipped)"; exit 25 ;;
    esac ;;
esac
printf 'Number of files transferred: 3\nTotal sent: 100 B\nsent 100 bytes  received 20 bytes\n'
EOS
chmod +x "$SB/rsync-falso"

correr() { # variables extra como argumentos de env
  rm -f "$SB/rsync-n"
  env HOME="$H" PATH="$SB/bin:$PATH" RC_DIR="$L" RC_LOG="$SB/log" RC_FECHA="$F" \
    OPENCLAW_BIN="$SB/openclaw" RC_SSH="$SB/ssh" RC_RSYNC="$RSYNC_REAL" RC_SQLITE3="$SQLITE3" \
    RC_DESTINO="$D" RC_ESPERA=0 RC_LIMPIEZA=/usr/bin/true RC_LLAVE="$H/.ssh/claw_mini_espejo" "$@" /bin/bash "$S"
}
lanzar() { # como correr, en segundo plano; deja el pid del script en PID
  rm -f "$SB/rsync-n" "$SB/rsync-pid"
  env HOME="$H" PATH="$SB/bin:$PATH" RC_DIR="$L" RC_LOG="$SB/log" RC_FECHA="$F" \
    OPENCLAW_BIN="$SB/openclaw" RC_SSH="$SB/ssh" RC_RSYNC="$SB/rsync-falso" RC_SQLITE3="$SQLITE3" \
    RC_DESTINO="$D" RC_ESPERA=0 RC_LIMPIEZA=/usr/bin/true RC_LLAVE="$H/.ssh/claw_mini_espejo" "$@" /bin/bash "$S" &
  PID=$!
  for _ in $(seq 100); do [ -s "$SB/rsync-pid" ] && return 0; sleep 0.1; done
  fail "la corrida no llegó a la primera transferencia"
}
avisos() { [ -f "$SB/avisos" ] && wc -l < "$SB/avisos" | tr -d ' ' || echo 0; }
hay() { [ -e "$D/$1" ] || fail "falta $1 en el espejo${2:+ ($2)}"; }
no_hay() { [ -e "$D/$1" ] && fail "el espejo trae $1${2:+ ($2)}"; return 0; }

# 1. Destino vacío: nada de home/ ni bases/ existe todavía.
correr; rc=$?
[ "$rc" -eq 0 ] || { cat "$SB/log"; fail "la corrida buena salió $rc"; }
[ "$(avisos)" = 0 ] || fail "una corrida buena avisó: $(cat "$SB/avisos")"
grep -q "terminado sin fallas" "$SB/log" || fail "el log no cierra la corrida buena"
for r in home/.openclaw/openclaw.json home/.openclaw/credentials/token.txt \
         "home/.openclaw/browser/claw/user-data/Default/Local Storage/leveldb" \
         home/.openclaw/sub/tools/legitimo.txt \
         home/.ssh/claw_mini_espejo home/.zshrc home/.claude.json home/.claude/settings.json \
         home/bin/respaldo-completo.sh home/goncloud-autoupdate/actualizar.sh \
         home/Library/LaunchAgents/ai.openclaw.gateway.plist \
         home/Library/LaunchAgents/cc.goncloud.forja-1.plist \
         bases/.openclaw/state/openclaw.sqlite bases/.openclaw/state/otra.sqlite \
         bases/.openclaw/agents/main/agent/notas.db \
         bases/.openclaw/sub/tools/dato.sqlite RESPALDO.txt LISTO; do
  hay "$r"
done
for r in home/.openclaw/tools home/.openclaw/git-install home/.openclaw/npm \
         home/.openclaw/tmp home/.openclaw/backups home/.openclaw/workspace/tmp \
         home/.openclaw/workspace/media home/.openclaw/media/tool-file-transfer \
         home/.openclaw/media/browser \
         home/.openclaw/browser/claw/user-data/Default/Cache \
         "home/.openclaw/browser/claw/user-data/Default/Code Cache" \
         "home/.openclaw/browser/claw/user-data/Default/Service Worker/CacheStorage" \
         home/.openclaw/browser/claw/user-data/GPUPersistentCache \
         home/.openclaw/browser/openclaw/user-data/Default/GPUCache \
         home/.openclaw/state/openclaw.sqlite home/.openclaw/state/openclaw.sqlite-wal \
         home/.openclaw/state/otra.sqlite \
         home/.openclaw/agents/main/agent/notas.db home/.claude/cache \
         home/.local home/Library/Preferences; do
  no_hay "$r" "tendría que estar excluido o no ser una raíz"
done
# El snapshot es una base de verdad, no una copia del archivo abierto.
[ "$("$SQLITE3" "$D/bases/.openclaw/state/openclaw.sqlite" 'pragma integrity_check')" = ok ] \
  || fail "el snapshot de openclaw.sqlite no pasa integrity_check"
# El *.db que no es una base viaja tal cual, byte por byte.
cmp -s "$H/.openclaw/agents/main/agent/notas.db" "$D/bases/.openclaw/agents/main/agent/notas.db" \
  || fail "el *.db que no es una base no se copió tal cual"
[ "$(head -1 "$SB/ssh-llamadas" | cut -d' ' -f1-14)" = "-i $H/.ssh/claw_mini_espejo -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=20 -o ServerAliveInterval=15 -o ServerAliveCountMax=4" ] \
  || fail "ssh no se llamó como se espera: $(head -1 "$SB/ssh-llamadas")"
# Lo que openrsync le manda al otro lado es lo que rrsync tiene que aceptar en gonserver.
# Con -a mandaría -g -o, que clawbackup no puede poner, y con -R el --relative largo, que
# rrsync rechaza. La lista blanca sale de long_opts de support/rrsync (rsync 3.2.8).
grep -qE '(^| )(-g|-o|--owner|--group|--relative)( |$)' "$SB/servidor-llamadas" \
  && fail "openrsync le mandó dueño, grupo o --relative al servidor: $(grep -nE '(^| )(-g|-o|--owner|--group|--relative)( |$)' "$SB/servidor-llamadas" | head -1)"
tr ' ' '\n' < "$SB/servidor-llamadas" | grep '^--' | sort -u > "$SB/largas"
while IFS= read -r opcion; do
  case "${opcion%%=*}" in
    --server|--sender|--delete|--delete-before|--delete-after|--delete-during|--delete-excluded|--max-delete|--dirs|--timeout|--stats|--no-motd) ;;
    *) fail "openrsync le manda $opcion al servidor y no está en la lista que rrsync permite" ;;
  esac
done < "$SB/largas"
grep -q -- '--delete-excluded' "$SB/largas" || fail "ninguna transferencia pidió --delete-excluded"
ls -A "$L" | grep -q '^\.' && fail "quedó el lock o un temporal: $(ls -A "$L" | tr '\n' ' ')"

# 2
N="$D/RESPALDO.txt"
grep -qx "openclaw: OpenClaw 2026.9.7 (f8316c9)" "$N" || fail "la nota no trae la versión de OpenClaw: $(cat "$N")"
grep -qx "node: v24.19.0 ($SB/bin/node)" "$N" || fail "la nota no trae la versión de node"
grep -qx "Raíces requeridas que faltaban: ninguna" "$N" || fail "la nota inventó raíces requeridas faltantes"
grep -qx "Raíces opcionales ausentes: ~/.openclaw-state" "$N" || fail "la nota no dice qué opcional faltó: $(cat "$N")"
grep -qx "Bases copiadas tal cual, sin snapshot: .openclaw/agents/main/agent/notas.db" "$N" \
  || fail "la nota no dice qué base se copió tal cual: $(cat "$N")"
grep -q 'muse-bin' "$N" || fail "la nota no lista ~/.local/bin"
grep -qE 'TOKEN-SECRETO|LLAVE-PRIVADA-SECRETA|binario-grande' "$N" \
  && fail "la nota trae el contenido de un archivo, no solo nombres y tamaños"
grep -qE '^  total: [1-9][0-9]* bytes$' "$D/LISTO" || fail "LISTO no suma los bytes enviados: $(cat "$D/LISTO")"
grep -q "snapshots nuevos" "$D/LISTO" || fail "LISTO no cuenta los snapshots: $(cat "$D/LISTO")"
grep -q "bases: 3 snapshots nuevos, 0 sin cambios" "$SB/log" \
  || fail "la primera corrida no hizo los snapshots: $(grep bases: "$SB/log")"

# 3
printf 'basura\n' > "$D/home/.openclaw/basura-previa.txt"
mkdir -p "$D/home/.openclaw/tools"; printf 'viejo\n' > "$D/home/.openclaw/tools/antes-copiado"
printf 'basura\n' > "$D/bases/sobra.sqlite"
: > "$SB/ssh-llamadas"
correr || { cat "$SB/log"; fail "la segunda corrida falló"; }
no_hay home/.openclaw/basura-previa.txt "basura que ya estaba en el receptor"
no_hay home/.openclaw/tools "un archivo que antes se copiaba y ahora está excluido"
no_hay bases/sobra.sqlite "basura dentro de bases/"
grep -q "bases: 0 snapshots nuevos, 3 sin cambios" "$SB/log" \
  || fail "la segunda corrida volvió a copiar bases que no cambiaron: $(grep bases: "$SB/log" | tail -1)"
[ "$(avisos)" = 0 ] || fail "la segunda corrida avisó"

# 4
"$SQLITE3" "$H/.openclaw/state/openclaw.sqlite" 'insert into t values (2);' > /dev/null
rm -f "$H/.openclaw/sub/tools/dato.sqlite"
correr || { cat "$SB/log"; fail "la corrida con una base cambiada falló"; }
grep -q "bases: 1 snapshots nuevos, 1 sin cambios" "$SB/log" \
  || fail "no rehizo solo la base que cambió: $(grep bases: "$SB/log" | tail -1)"
[ -e "$L/bases/.openclaw/sub/tools/dato.sqlite" ] && fail "no podó el snapshot local de una base que ya no existe"
no_hay bases/.openclaw/sub/tools/dato.sqlite "snapshot de una base que ya no existe"
grep -q "snapshot podado, su base ya no existe: .openclaw/sub/tools/dato.sqlite" "$SB/log" \
  || fail "el log no dice qué snapshot podó"
[ "$("$SQLITE3" "$D/bases/.openclaw/state/openclaw.sqlite" 'select count(*) from t')" = 2 ] \
  || fail "el snapshot nuevo no trae el cambio de la base"

# 5
: > "$SB/rsync-llamadas"
correr RC_RSYNC="$SB/rsync-falso" FAKE_RSYNC_FALLAS=2 || { cat "$SB/log"; fail "no reintentó la transferencia"; }
[ "$(awk '{ print $NF }' "$SB/rsync-llamadas" | head -3 | sed "s|:.*||" | tr '\n' ' ')" = "clawbackup@10.13.13.1 clawbackup@100.127.167.103 clawbackup@10.13.13.1 " ] \
  || fail "los intentos no alternaron servidores: $(awk '{ print $NF }' "$SB/rsync-llamadas" | head -3 | tr '\n' ' ')"
grep -q "home/: intento 2 a 100.127.167.103 falló (rsync: connect to host failed" "$SB/log" \
  || fail "el log no nombra el intento que falló"
[ "$(avisos)" = 0 ] || fail "un reintento que terminó bien avisó"

# 6
rm -rf "$D"; rm -f "$SB/avisos"
correr RC_RSYNC="$SB/rsync-falso" FAKE_RSYNC_FALLAS=99; rc=$?
[ "$rc" -eq 1 ] || fail "sin espejar nada no salió 1 (rc=$rc)"
[ "$(avisos)" = 1 ] || fail "esperaba exactamente un aviso, hubo $(avisos)"
grep -q "El respaldo completo de la Mac mini a gonserver falló: home/ no se espejó tras 3 intento(s): rsync: connect to host failed" "$SB/avisos" \
  || fail "el aviso no trae la causa: $(cat "$SB/avisos")"
grep -q -- "message send --channel telegram -t 6470689715 -m El respaldo completo" "$SB/oc-llamadas" \
  || fail "el aviso no salió por Telegram al chat de David"
[ -e "$D/LISTO" ] && fail "una corrida fallida escribió el sello"
[ -e "$L/.lock" ] && fail "el lock quedó tomado tras fallar"
rm -f "$SB/avisos"

# 7. Con el log en blanco: la corrida 6 dejó líneas de "intento" de todas las raíces.
rm -rf "$D"; : > "$SB/log"
correr RC_RSYNC="$SB/rsync-falso" FAKE_RSYNC=max-delete; rc=$?
[ "$rc" -eq 1 ] || fail "pasarse del tope de borrados no hizo fallar la corrida (rc=$rc)"
grep -q "FALLA: home/.openclaw/ pasó el tope de 20000 borrados: revisa el origen y, si el cambio es a propósito, sube RC_MAX_BORRADOS" "$SB/log" \
  || fail "el log no nombra el tope ni la variable: $(grep FALLA "$SB/log")"
[ "$(grep -c 'home/.openclaw/: intento' "$SB/log")" = 0 ] || fail "reintentó un tope de borrados"
[ -e "$D/LISTO" ] && fail "una corrida con tope de borrados escribió el sello"
rm -f "$SB/avisos"

# 8
yo="$$ $(ps -o lstart= -p $$ | tr -s ' ')"
mkdir -p "$L/.lock"; printf '%s' "$yo" > "$L/.lock/dueno"
correr; rc=$?
[ "$rc" -eq 3 ] || fail "con el lock de un proceso vivo no salió 3 (rc=$rc)"
[ "$(cat "$L/.lock/dueno")" = "$yo" ] || fail "se robó el lock de un proceso vivo"
[ "$(avisos)" = 0 ] || fail "el lock de otra corrida avisó"
echo "999999 Thu 1 Jan 00:00:00 1970" > "$L/.lock/dueno"
correr || { cat "$SB/log"; fail "un lock huérfano detuvo el respaldo"; }
grep -q "lock huérfano" "$SB/log" || fail "no reportó el lock huérfano"

# 9
t0=$(date +%s)
correr RC_RSYNC="$SB/rsync-falso" FAKE_RSYNC=mudo RC_TOPE=1 RC_INTENTOS=2; rc=$?
[ "$rc" -eq 1 ] || fail "una transferencia muda no salió 1 (rc=$rc)"
[ $(( $(date +%s) - t0 )) -lt 30 ] || fail "una transferencia muda retuvo la corrida más de 30 s"
grep -q "home/ no se espejó tras 2 intento(s): rsync salió .* sin decir nada (tope de 1s)" "$SB/log" \
  || fail "el log no dice que la transferencia quedó muda: $(grep 'no se espejó' "$SB/log" | tail -1)"
rm -f "$SB/avisos"

# 11
rm -rf "$D" "$L"; rm -f "$SB/avisos"
mkdir -p "$SB/aparte"
mv "$H/.zshrc" "$H/goncloud-autoupdate" "$SB/aparte/"
correr; rc=$?
mv "$SB/aparte/.zshrc" "$SB/aparte/goncloud-autoupdate" "$H/"
[ "$rc" -eq 1 ] || fail "faltar una raíz requerida no hizo fallar la corrida (rc=$rc)"
[ "$(avisos)" = 1 ] || fail "faltar una raíz requerida no avisó exactamente una vez: $(avisos)"
[ "$(cat "$SB/avisos")" = "El respaldo completo de la Mac mini a gonserver falló: faltan raíces requeridas: ~/.zshrc, ~/goncloud-autoupdate. Revisa $SB/log." ] \
  || fail "el aviso no nombra las raíces que faltan: $(cat "$SB/avisos")"
hay home/.openclaw/openclaw.json "con una raíz requerida ausente las demás igual se espejan"
no_hay LISTO "una corrida con una raíz requerida ausente no sella"
grep -qx "Raíces requeridas que faltaban: ~/.zshrc, ~/goncloud-autoupdate" "$D/RESPALDO.txt" \
  || fail "la nota no dice qué requerido faltó: $(cat "$D/RESPALDO.txt")"
rm -f "$SB/avisos"
# 11c. Sin ningún ai.openclaw.*.plist la corrida falla, aunque la carpeta Library/
# LaunchAgents exista: la raíz es la carpeta entera, así que su sola presencia ya no
# prueba que esté el plist que levanta el gateway en una Mac nueva.
rm -rf "$D" "$L"; rm -f "$SB/avisos"
mv "$H/Library/LaunchAgents/ai.openclaw.gateway.plist" "$SB/aparte/"
correr; rc=$?
mv "$SB/aparte/ai.openclaw.gateway.plist" "$H/Library/LaunchAgents/"
[ "$rc" -eq 1 ] || fail "sin el plist del gateway la corrida no falló (rc=$rc)"
grep -q "no hay ningún ~/Library/LaunchAgents/ai.openclaw.\*.plist" "$SB/log" \
  || fail "el log no nombra el plist del gateway que falta: $(grep FALLA "$SB/log" | tail -1)"
[ "$(avisos)" = 1 ] || fail "sin el plist del gateway no avisó exactamente una vez: $(avisos)"
no_hay LISTO "una corrida sin el plist del gateway no sella"
hay home/Library/LaunchAgents/ai.goncloud.respaldo-completo.plist \
  "sin el plist del gateway los demás plists igual se espejan"
rm -f "$SB/avisos"
# Una fila mal escrita no se ignora: la corrida no sube nada.
rm -rf "$D" "$L"
sed 's|^\.claude     /cache/|.claude /cache/|' "$REPO/scripts/mac/respaldo-excluye.txt" > "$SB/excluye-mal.txt"
correr RC_EXCLUYE="$SB/excluye-mal.txt"; rc=$?
[ "$rc" -eq 1 ] || fail "una fila sin separar no detuvo la corrida (rc=$rc)"
grep -q "respaldo-excluye.txt tiene filas inválidas" "$SB/log" || fail "el log no dice qué fila está mal"
[ -e "$D" ] && fail "con la lista de exclusión rota igual subió algo"
rm -f "$SB/avisos"

# La limpieza nocturna corre al empezar y, si falla, el respaldo sigue y sella igual.
rm -rf "$D" "$L"
correr RC_LIMPIEZA=/usr/bin/false || { cat "$SB/log"; fail "una limpieza fallida tumbó el respaldo"; }
grep -q "la limpieza falló; sigo con el respaldo" "$SB/log" || fail "el log no anota la limpieza fallida"
hay LISTO "con la limpieza fallida igual sella"
correr RC_LIMPIEZA="$SB/no-existe" || fail "sin la limpieza instalada el respaldo falló"
grep -q "no está instalada la limpieza" "$SB/log" || fail "el log no avisa que falta la limpieza"
rm -f "$SB/avisos"

# 12
rm -rf "$D" "$L"; rm -f "$SB/avisos"
lanzar FAKE_RSYNC=mudo RC_TOPE=60
ls -d "$L"/.tmp.* > /dev/null 2>&1 || fail "no había temporal a media transferencia"
t0=$(date +%s); kill -TERM "$PID"; wait "$PID"; rc=$?
[ "$rc" -eq 1 ] || fail "SIGTERM a media transferencia no salió 1 (rc=$rc)"
[ $(( $(date +%s) - t0 )) -lt 10 ] || fail "SIGTERM esperó a que terminara la transferencia"
kill -0 "$(cat "$SB/rsync-pid")" 2>/dev/null && { kill "$(cat "$SB/rsync-pid")"; fail "SIGTERM dejó viva la transferencia"; }
ls -A "$L" | grep -q '^\.' && fail "SIGTERM dejó: $(ls -A "$L" | grep '^\.' | tr '\n' ' ')"
[ "$(avisos)" = 1 ] || fail "SIGTERM no avisó exactamente una vez: $(avisos)"
grep -q "falló: corrida interrumpida por SIGTERM\. Revisa" "$SB/avisos" || fail "el aviso no dice que fue SIGTERM: $(cat "$SB/avisos")"

# 13
rm -f "$SB/avisos"
lanzar FAKE_RSYNC=mudo RC_TOPE=60
kill -KILL "$PID"; wait "$PID" 2>/dev/null; kill "$(cat "$SB/rsync-pid")" 2>/dev/null
set -- "$L"/.tmp.*
[ -d "$1" ] || fail "SIGKILL no dejó temporal"
correr || { cat "$SB/log"; fail "la corrida tras un SIGKILL falló"; }
ls -A "$L" | grep -q '^\.' && fail "la corrida tras un SIGKILL dejó: $(ls -A "$L" | grep '^\.' | tr '\n' ' ')"
grep -q "temporal de una corrida anterior borrado: $(basename "$1")" "$SB/log" || fail "el log no dice qué temporal viejo borró"

# 10
sed -e "s|__HOME__|/Users/gon|g" -e "s|__NODE_BIN__|/Users/gon/.openclaw/tools/node-v24.19.0/bin|g" "$P" > "$SB/p.plist"
grep -q '__' "$SB/p.plist" && fail "la plantilla tiene un marcador que la instalación no llena"
python3 - "$SB/p.plist" <<'E' || fail "plist inválido o con otro horario, PATH o script"
import plistlib, sys
d = plistlib.load(open(sys.argv[1], "rb"))
assert d["Label"] == "ai.goncloud.respaldo-completo"
assert d["ProgramArguments"] == ["/bin/bash", "/Users/gon/bin/respaldo-completo.sh"], d["ProgramArguments"]
assert d["StartCalendarInterval"] == {"Hour": 3, "Minute": 30}
assert d["EnvironmentVariables"]["PATH"].split(":")[0] == "/Users/gon/.openclaw/tools/node-v24.19.0/bin"
assert d["StandardOutPath"] == "/Users/gon/Library/Logs/goncloud/respaldo-completo.log"
assert not d.get("KeepAlive") and not d.get("RunAtLoad")
E

# 14. Un snapshot que no se puede guardar es una falla, no un silencio. Si el mv al árbol
# de bases/ falla (disco lleno es el caso real), se queda el snapshot de ayer; sin esto la
# corrida sellaba LISTO igual, el vigía lo veía fresco y nadie se enteraba de que las bases
# llevaban días sin actualizarse. Se provoca dejando sin permiso de escritura la carpeta
# donde va el snapshot.
rm -rf "$D"; rm -f "$SB/avisos"
armar_home
correr || { cat "$SB/log"; fail "la corrida previa al caso 14 falló"; }
carpeta_base="$L/bases/.openclaw/state"
[ -f "$carpeta_base/openclaw.sqlite" ] || fail "no había snapshot de state/openclaw.sqlite para el caso 14"
# El sello de la corrida buena se quita para que lo que se mire después sea si la corrida
# fallida escribió uno nuevo, no el que dejó esta.
rm -f "$D/LISTO"
# La base cambia para que el snapshot se tenga que rehacer, y su carpeta queda de solo
# lectura para que el mv no pueda entrar.
"$SQLITE3" "$H/.openclaw/state/openclaw.sqlite" "INSERT INTO t VALUES ('caso14');" 2>/dev/null \
  || fail "no se pudo tocar la base del caso 14"
chmod 500 "$carpeta_base"
correr; rc=$?
chmod 700 "$carpeta_base"
[ "$rc" -eq 1 ] || fail "un snapshot que no se pudo guardar no hizo fallar la corrida (rc=$rc)"
grep -q "FALLA: no se pudo guardar el snapshot de" "$SB/log" \
  || fail "el log no dice que el snapshot no se pudo guardar: $(tail -5 "$SB/log")"
[ "$(avisos)" = 1 ] || fail "un snapshot que no se pudo guardar no avisó exactamente una vez: $(avisos)"
[ -e "$D/LISTO" ] && fail "con un snapshot sin guardar igual se escribió el sello"
rm -f "$SB/avisos"

echo "ok: espejo con filtros reales, snapshots idempotentes de las bases, poda, sello solo al terminar bien y aviso solo al fallar"
