#!/bin/bash
# Lado gonserver de los respaldos, corrido local contra carpetas temporales:
# el receptor scripts/gonserver/recibe-respaldo y el vigía scripts/gonserver/vigila-respaldos.
#
#   1. hermes: guarda el .tar.gz y el .tar sin comprimir, imprime el sha256 de lo guardado.
#   2. Nombre fuera de su familia, con ruta o vacío, familia desconocida y la familia
#      openclaw, que ya no existe (la Mini manda un espejo de rsync): sale 2 sin escribir.
#   3. Datos que no son gzip o llegan truncados: sale 3 y no queda archivo ni temporal.
#      Un .tar cortado a media entrada y uno cortado justo en el borde de un bloque, al
#      que solo le falta la marca de fin, salen 3 los dos.
#   3b. Igual si el cliente ya cortó y escribir el error da SIGPIPE.
#   3c. Los temporales de más de 3 h (subidas muertas) se borran; los recientes se quedan.
#   4. Retención: 2 más nuevos por la fecha del nombre mezclando .tar y .tar.gz.
#   4b. De un mismo día sobrevive el .tar y se poda su .tar.gz, que es el caso del cambio
#       de Hermes: sin desempate `sort -r` se quedaba con el comprimido.
#   5. El nombre viejo claw-backup en claw/ (8) y openbot-backup en openbot/ (2).
#   5b. Fecha del nombre: acepta de hoy-60 a hoy (también cruzando mes y año), con las dos
#       extensiones; fuera de eso sale 2 sin escribir nada.
#   5c. Tope de tamaño: lo que pasa de RECIBE_MAX_BYTES sale 4 sin archivo ni temporal;
#       justo el tope entra; deja de leer en el tope, no escribe el envío entero.
#   6. Vigía: todo al día, con el sello del espejo fresco, no avisa ni imprime nada.
#   7. Vigía: falta, viejo, encogido y sello faltante van en un solo aviso HTML escapado
#      al chat del env.
#   8. Vigía: si Telegram falla sale 2 y el token no aparece en ninguna salida.
#   9. Vigía: si no puede revisar (un respaldo ilegible) lo avisa por Telegram y sale 1.
#  10. Un día más viejo que los dos guardados sale 5 y lo guardado no cambia.
#  11. Vigía: un sello viejo da una línea; el orden de hermes es por la fecha del nombre,
#      no por la del archivo, así que un .tar viejo resubido no tapa al .tar.gz del día.
#  11b. Vigía: con las dos extensiones del mismo día mira el .tar, así que ve el atraso de
#       verdad y no inventa un encogido comparando el comprimido contra el sin comprimir.
#
# Uso: bash scripts/tests/test-respaldo-gonserver.sh
set -u
cd "$(dirname "$0")/../.." || exit 1
REPO="$PWD"
R="$REPO/scripts/gonserver/recibe-respaldo"
V="$REPO/scripts/gonserver/vigila-respaldos"
fail() { printf 'FAIL: %s\n' "$1"; exit 1; }
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
# gonserver corre el receptor con dash (/bin/sh): con bash el EXIT corre aun muerto por señal
# y la prueba 3b pasaría en falso.
SH="$(command -v dash)" || fail "falta dash: sin él la prueba 3b no comprueba nada (instálalo o córrela en gonserver)"

SB="$(mktemp -d)"
MOCK_PID=""
trap '[ -n "$MOCK_PID" ] && kill "$MOCK_PID" 2>/dev/null; rm -rf "$SB"' EXIT
B="$SB/backups"

mkdir -p "$SB/src/x"; printf 'hola\n' > "$SB/src/x/a.txt"
tar -czf "$SB/bueno.tar.gz" -C "$SB/src" x
tar -cf "$SB/bueno.tar" -C "$SB/src" x
head -c 40 "$SB/bueno.tar.gz" > "$SB/truncado.tar.gz"
head -c 40 "$SB/bueno.tar" > "$SB/truncado.tar"
# Cortado en el borde de un bloque, con todas sus entradas completas: `tar -tf` lo da por
# bueno y solo lo delata la marca de fin que falta.
python3 -c 'import sys; d=open(sys.argv[1],"rb").read(); open(sys.argv[2],"wb").write(d[:len(d) - 1024])' \
  "$SB/bueno.tar" "$SB/sin-fin.tar"
tar -tf "$SB/sin-fin.tar" > /dev/null 2>&1 || fail "sin-fin.tar ya falla con tar -tf: la prueba no comprueba la marca de fin"
printf 'esto no es gzip\n' > "$SB/basura"

recibir() { # $1 familia, $2 nombre, $3 archivo -> stdout en $SB/out, stderr en $SB/err
  SSH_ORIGINAL_COMMAND="$2" RECIBE_BASE="${BASE_PRUEBA:-$B}" RECIBE_HOY="${HOY:-20261015}" \
    "$SH" "$R" "$1" < "$3" > "$SB/out" 2> "$SB/err"
}

# 1
recibir hermes hermes-backup-20261015.tar.gz "$SB/bueno.tar.gz" || { cat "$SB/err"; fail "no recibió un respaldo comprimido"; }
[ "$(cat "$SB/out")" = "$(sha "$SB/bueno.tar.gz")" ] || fail "el sha impreso no es el del archivo enviado: $(cat "$SB/out")"
cmp -s "$SB/bueno.tar.gz" "$B/hermes/hermes-backup-20261015.tar.gz" || fail "el respaldo guardado no es el enviado"
recibir hermes hermes-backup-20261015.tar "$SB/bueno.tar" || { cat "$SB/err"; fail "no recibió un .tar sin comprimir"; }
[ "$(cat "$SB/out")" = "$(sha "$SB/bueno.tar")" ] || fail "el sha del .tar no es el del archivo enviado: $(cat "$SB/out")"
cmp -s "$SB/bueno.tar" "$B/hermes/hermes-backup-20261015.tar" || fail "el .tar guardado no es el enviado"

# 2
for caso in "hermes openclaw-backup-20261015.tar.gz" "openbot hermes-backup-20261015.tar" \
            "openclaw openclaw-backup-20261015.tar.gz" "openclaw openclaw-extras-20261015.tar.gz" \
            "hermes ../hermes-backup-20261015.tar.gz" "hermes hermes-backup-2026101.tar.gz" \
            "hermes hermes-backup-20261015.tar.gz.sh" "hermes hermes-backup-20261015.tgz" \
            "hermes " "otra hermes-backup-20261015.tar.gz"; do
  fam="${caso%% *}"; nom="${caso#* }"
  recibir "$fam" "$nom" "$SB/bueno.tar.gz"; rc=$?
  [ "$rc" -eq 2 ] || fail "aceptó '$nom' para la familia '$fam' (rc=$rc)"
  grep -q "nombre invalido" "$SB/err" || fail "rechazo de '$nom' sin causa"
done
[ ! -e "$B/openclaw" ] || fail "un nombre inválido creó la carpeta openclaw/"
[ "$(ls -A "$B/hermes" | wc -l | tr -d ' ')" = 2 ] || fail "un nombre inválido dejó algo en hermes/: $(ls -A "$B/hermes" | tr "\n" " ")"

# 3. En su propia base: con los dos del día 15 ya guardados, el receptor rechazaría el 14
# por viejo (rc=5) antes de leer nada y estas pruebas no comprobarían la integridad.
C="$SB/corruptos"; mkdir -p "$C/hermes"
for malo in basura truncado.tar.gz; do
  BASE_PRUEBA="$C" recibir hermes hermes-backup-20261014.tar.gz "$SB/$malo"; rc=$?
  [ "$rc" -eq 3 ] || fail "aceptó un archivo $malo (rc=$rc)"
  grep -q "corrupto" "$SB/err" || fail "rechazo de $malo sin causa"
  [ -e "$C/hermes/hermes-backup-20261014.tar.gz" ] && fail "quedó el archivo $malo"
  ls -A "$C/hermes" | grep -q '\.tmp' && fail "quedó un temporal tras rechazar $malo"
done
for malo in truncado.tar sin-fin.tar basura; do
  BASE_PRUEBA="$C" recibir hermes hermes-backup-20261014.tar "$SB/$malo"; rc=$?
  [ "$rc" -eq 3 ] || fail "aceptó un .tar $malo (rc=$rc)"
  grep -q "corrupto" "$SB/err" || fail "rechazo del .tar $malo sin causa"
  [ -e "$C/hermes/hermes-backup-20261014.tar" ] && fail "quedó el .tar $malo"
  ls -A "$C/hermes" | grep -q '\.tmp' && fail "quedó un temporal tras rechazar el .tar $malo"
done
[ -s "$SB/out" ] && fail "un rechazo imprimió algo en stdout: $(cat "$SB/out")"

# 3b. El cliente cortó la subida: la conexión ya no tiene quién lea, así que escribir el
# error en stderr da SIGPIPE. Aun así no queda temporal (antes quedaba uno por intento).
python3 - "$SH" "$R" "$SB/truncado.tar.gz" "$C" <<'PY' || fail "sin cliente (SIGPIPE en stderr) quedó un temporal o salió 0"
import os, subprocess, sys
r, w = os.pipe(); os.close(r)
env = dict(os.environ, SSH_ORIGINAL_COMMAND="hermes-backup-20261014.tar.gz", RECIBE_BASE=sys.argv[4], RECIBE_HOY="20261015")
with open(sys.argv[3], "rb") as entrada:
    rc = subprocess.run([sys.argv[1], sys.argv[2], "hermes"], stdin=entrada, stdout=w, stderr=w, env=env).returncode
os.close(w)
quedan = [n for n in os.listdir(os.path.join(sys.argv[4], "hermes")) if ".tmp" in n]
sys.exit(1 if rc == 0 or quedan else 0)
PY

# 3c. Un temporal de una subida que murió sin limpiar (SIGKILL, apagón) se borra en la
# siguiente subida si pasa de 3 h; uno reciente puede ser de otra subida viva y se queda.
: > "$C/hermes/.hermes-backup-20261013.tar.gz.tmp.111"
: > "$C/hermes/.hermes-backup-20261013.tar.gz.tmp.222"
python3 -c 'import os,sys,time; t=time.time()-4*3600; os.utime(sys.argv[1],(t,t))' "$C/hermes/.hermes-backup-20261013.tar.gz.tmp.111"
BASE_PRUEBA="$C" recibir hermes hermes-backup-20261015.tar.gz "$SB/bueno.tar.gz" || fail "no recibió el respaldo en 3c"
[ -e "$C/hermes/.hermes-backup-20261013.tar.gz.tmp.111" ] && fail "no borró un temporal de más de 3 h"
[ -e "$C/hermes/.hermes-backup-20261013.tar.gz.tmp.222" ] || fail "borró un temporal reciente"

# 4. Las dos extensiones son una sola serie: los 8 dígitos del nombre mandan en el orden,
# así que un .tar de hoy no poda al .tar.gz de hoy pero los dos podan a los de ayer.
M="$SB/mezcla"
for d in 01 02 03 04 05 06 07 08; do
  BASE_PRUEBA="$M" recibir hermes "hermes-backup-202610$d.tar.gz" "$SB/bueno.tar.gz" \
    || fail "mezcla: no recibió el .tar.gz del día $d"
  BASE_PRUEBA="$M" recibir hermes "hermes-backup-202610$d.tar" "$SB/bueno.tar" \
    || fail "mezcla: no recibió el .tar del día $d"
done
[ "$(ls "$M/hermes" | tr '\n' ' ')" = "hermes-backup-20261008.tar hermes-backup-20261008.tar.gz " ] \
  || fail "mezcla: no guardó las 2 entradas más nuevas por fecha: $(ls "$M/hermes" | tr "\n" " ")"
BASE_PRUEBA="$M" recibir hermes hermes-backup-20261009.tar "$SB/bueno.tar" \
  || fail "mezcla: no aceptó un día más nuevo que los guardados"
[ "$(ls "$M/hermes" | tr '\n' ' ')" = "hermes-backup-20261008.tar hermes-backup-20261009.tar " ] \
  || fail "mezcla: el día nuevo no podó al más viejo de la serie: $(ls "$M/hermes" | tr "\n" " ")"

# 4b. De un mismo día sobrevive el .tar, no el .tar.gz: es la copia del formato nuevo y la
# que de verdad deduplica restic. Es el caso exacto del cambio de Hermes, con el .tar.gz
# del día anterior todavía en el disco.
#
# Sin desempate `sort -r` se quedaba con el comprimido, porque ".tar" es un prefijo de
# ".tar.gz" y el más largo es el mayor: de los tres nombres de abajo guardaba el .tar del
# 14 y el .tar.gz del 13, y podaba justo el .tar del 13.
T2="$SB/transicion"; mkdir -p "$T2/hermes"
BASE_PRUEBA="$T2" HOY=20261214 recibir hermes hermes-backup-20261213.tar.gz "$SB/bueno.tar.gz" \
  || fail "transición: no recibió el .tar.gz heredado del 13"
BASE_PRUEBA="$T2" HOY=20261214 recibir hermes hermes-backup-20261213.tar "$SB/bueno.tar" \
  || fail "transición: no recibió el .tar del 13"
BASE_PRUEBA="$T2" HOY=20261214 recibir hermes hermes-backup-20261214.tar "$SB/bueno.tar" \
  || fail "transición: no recibió el .tar del 14"
[ "$(ls "$T2/hermes" | tr '\n' ' ')" = "hermes-backup-20261213.tar hermes-backup-20261214.tar " ] \
  || fail "transición: no sobrevivió el .tar de cada día: $(ls "$T2/hermes" | tr "\n" " ")"

# 5
for d in 01 02 03 04 05 06 07 08 09; do
  recibir hermes "claw-backup-202610$d.tar.gz" "$SB/bueno.tar.gz" || fail "hermes: no recibió el nombre viejo del día $d"
  recibir openbot "openbot-backup-202610$d.tar.gz" "$SB/bueno.tar.gz" || fail "openbot: no recibió el día $d"
done
[ "$(cat "$SB/out")" = "$(sha "$SB/bueno.tar.gz")" ] || fail "openbot: el sha impreso no es el del archivo"
[ "$(ls "$B/claw" | wc -l | tr -d ' ')" = 8 ] || fail "claw/ no guardó 8: $(ls "$B/claw" | tr "\n" " ")"
[ -e "$B/claw/claw-backup-20261002.tar.gz" ] || fail "claw/ borró uno de los 8 más nuevos"
[ "$(ls "$B/openbot" | tr '\n' ' ')" = "openbot-backup-20261008.tar.gz openbot-backup-20261009.tar.gz " ] \
  || fail "openbot/ no guardó los 2 más nuevos: $(ls "$B/openbot" | tr "\n" " ")"

# 5b
for caso in "20261015 20261015 si" "20261015 20261016 no" "20261015 20260816 si" "20261015 20260815 no" \
            "20261015 20991231 no" "20270101 20261102 si" "20270101 20261101 no" "20270101 20270101 si" \
            "20270101 20270102 no"; do
  # shellcheck disable=SC2086  # cada caso son tres palabras
  set -- $caso
  for ext in tar.gz tar; do
    rm -rf "$SB/fechas"
    BASE_PRUEBA="$SB/fechas" HOY="$1" recibir hermes "hermes-backup-$2.$ext" "$SB/bueno.$ext"; rc=$?
    if [ "$3" = si ]; then
      [ "$rc" -eq 0 ] || fail "hoy $1: rechazó la fecha $2 en .$ext (rc=$rc): $(cat "$SB/err")"
      [ -f "$SB/fechas/hermes/hermes-backup-$2.$ext" ] || fail "hoy $1: no guardó la fecha $2 en .$ext"
    else
      [ "$rc" -eq 2 ] || fail "hoy $1: aceptó la fecha $2 en .$ext (rc=$rc)"
      grep -q "fecha fuera de rango" "$SB/err" || fail "hoy $1: rechazo de $2 sin causa: $(cat "$SB/err")"
      [ ! -e "$SB/fechas" ] || fail "hoy $1: la fecha $2 dejó algo escrito: $(find "$SB/fechas")"
    fi
  done
done

# 5c
tam=$(wc -c < "$SB/bueno.tar.gz" | tr -d ' ')
rm -rf "$SB/tope"
BASE_PRUEBA="$SB/tope" RECIBE_MAX_BYTES=$((tam - 1)) recibir hermes hermes-backup-20261015.tar.gz "$SB/bueno.tar.gz"; rc=$?
[ "$rc" -eq 4 ] || fail "aceptó un archivo de $tam bytes con tope $((tam - 1)) (rc=$rc)"
grep -q "pasa de $((tam - 1)) bytes" "$SB/err" || fail "rechazo por tamaño sin causa: $(cat "$SB/err")"
[ -z "$(ls -A "$SB/tope/hermes")" ] || fail "el rechazo por tamaño dejó algo: $(ls -A "$SB/tope/hermes")"
BASE_PRUEBA="$SB/tope" RECIBE_MAX_BYTES=$tam recibir hermes hermes-backup-20261015.tar.gz "$SB/bueno.tar.gz" \
  || fail "rechazó un archivo de justo el tope: $(cat "$SB/err")"
cmp -s "$SB/bueno.tar.gz" "$SB/tope/hermes/hermes-backup-20261015.tar.gz" || fail "con justo el tope no guardó el archivo entero"
python3 -c '
import sys
n = 0
try:
    for _ in range(51200):
        sys.stdout.buffer.write(bytes(1024)); n += 1024
    sys.stdout.flush()
except BrokenPipeError:
    pass
open(sys.argv[1], "w").write(str(n))' "$SB/enviados" 2>/dev/null \
  | SSH_ORIGINAL_COMMAND=hermes-backup-20261015.tar.gz RECIBE_BASE="$SB/tope" RECIBE_HOY=20261015 RECIBE_MAX_BYTES=4096 \
    sh "$R" hermes > /dev/null 2> "$SB/err"; rc=$?
[ "$rc" -eq 4 ] || fail "un envío de 50 MB con tope 4096 no salió 4 (rc=$rc)"
[ "$(cat "$SB/enviados")" -lt 1048576 ] || fail "el receptor leyó $(cat "$SB/enviados") bytes con tope 4096: no corta en el tope"
[ "$(ls -A "$SB/tope/hermes")" = hermes-backup-20261015.tar.gz ] || fail "el envío de 50 MB dejó algo: $(ls -A "$SB/tope/hermes")"

# Vigía. Telegram de mentira en 127.0.0.1: registra cada POST y responde ok, o 500 si existe $SB/tg-falla.
cat > "$SB/tg.py" <<'E'
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
sb = sys.argv[1]
class H(BaseHTTPRequestHandler):
    def do_POST(self):
        cuerpo = self.rfile.read(int(self.headers["Content-Length"])).decode()
        with open(f"{sb}/tg.log", "a") as f:
            f.write(json.dumps({"path": self.path, "body": json.loads(cuerpo)}) + "\n")
        falla = os.path.exists(f"{sb}/tg-falla")
        self.send_response(500 if falla else 200)
        self.end_headers()
        self.wfile.write(b'{"ok":false}' if falla else b'{"ok":true,"result":{}}')
    def log_message(self, *a):
        pass
s = HTTPServer(("127.0.0.1", 0), H)
open(f"{sb}/tg.port", "w").write(str(s.server_port))
s.serve_forever()
E
python3 "$SB/tg.py" "$SB" & MOCK_PID=$!
for _ in $(seq 50); do [ -s "$SB/tg.port" ] && break; sleep 0.1; done
[ -s "$SB/tg.port" ] || fail "no arrancó el Telegram de mentira"
TOKEN="123456:TOKEN-SECRETO-de-prueba"
printf '# claves\nTELEGRAM_SALES_BOT_TOKEN=otro\nTELEGRAM_BOT_TOKEN=%s\nTELEGRAM_CHAT_ID="6470689715"\n' "$TOKEN" > "$SB/acc.env"
vigilar() { # $1 carpeta base
  VIGILA_BASE="$1" VIGILA_ENV="$SB/acc.env" VIGILA_API="http://127.0.0.1:$(cat "$SB/tg.port")" \
    python3 "$V" > "$SB/vout" 2> "$SB/verr"
}
envios() { [ -f "$SB/tg.log" ] && wc -l < "$SB/tg.log" | tr -d ' ' || echo 0; }
hace_horas() { python3 -c 'import os,sys,time; t=time.time()-float(sys.argv[1])*3600; os.utime(sys.argv[2],(t,t))' "$1" "$2"; }
poner() { # $1 base, $2 carpeta, $3 nombre, $4 bytes, $5 horas atrás
  mkdir -p "$1/$2"; head -c "$4" /dev/zero > "$1/$2/$3"; hace_horas "$5" "$1/$2/$3"
}

# 6
F="$SB/fresco"
poner "$F" hermes hermes-backup-20261014.tar.gz 1000 25
poner "$F" hermes hermes-backup-20261015.tar 2000 1
poner "$F" openbot openbot-backup-20261015.tar.gz 800 1
poner "$F" openclaw-mini LISTO 50 2
vigilar "$F"; rc=$?
[ "$rc" -eq 0 ] || fail "con todo al día salió $rc: $(cat "$SB/vout" "$SB/verr")"
[ -s "$SB/vout" ] || [ -s "$SB/verr" ] && fail "con todo al día imprimió algo: $(cat "$SB/vout" "$SB/verr")"
[ "$(envios)" = 0 ] || fail "con todo al día mandó un aviso"

# 7
M2="$SB/mal<&>"
poner "$M2" hermes hermes-backup-20261014.tar.gz 1000 25
poner "$M2" hermes hermes-backup-20261015.tar.gz 400 40
vigilar "$M2"; rc=$?
[ "$rc" -eq 1 ] || fail "con problemas no salió 1 (rc=$rc): $(cat "$SB/verr")"
[ "$(envios)" = 1 ] || fail "esperaba un solo aviso, hubo $(envios)"
python3 - "$SB/tg.log" "$TOKEN" "$M2" <<'E' || fail "el aviso no es el esperado: $(cat "$SB/tg.log")"
import html, json, sys
d = json.loads(open(sys.argv[1]).readline())
token, base = sys.argv[2], sys.argv[3]
b = d["body"]
assert d["path"] == f"/bot{token}/sendMessage", d["path"]
assert b["chat_id"] == "6470689715" and b["parse_mode"] == "HTML", b
esperado = "\n".join([
    "<b>Respaldos con problema en gonserver</b>",
    "• hermes-backup: el más reciente (hermes-backup-20261015.tar.gz) tiene 40 h",
    "• hermes-backup: hermes-backup-20261015.tar.gz pesa 400 bytes, menos de la mitad de hermes-backup-20261014.tar.gz (1000 bytes)",
    f"• openbot-backup: no hay ningún respaldo en {html.escape(base, quote=False)}/openbot",
    f"• openclaw-mini: falta el sello openclaw-mini/LISTO en {html.escape(base, quote=False)}",
])
assert b["text"] == esperado, b["text"]
assert "&lt;&amp;&gt;" in b["text"] and "<&>" not in b["text"]
E

# 8
touch "$SB/tg-falla"
vigilar "$M2"; rc=$?
[ "$rc" -eq 2 ] || fail "con Telegram caído no salió 2 (rc=$rc)"
grep -q "no se pudo avisar" "$SB/verr" || fail "con Telegram caído no dijo la causa: $(cat "$SB/verr")"
cat "$SB/vout" "$SB/verr" | grep -qF "$TOKEN" && fail "el token apareció en la salida"
rm -f "$SB/tg-falla"

# 9
X="$SB/roto"
poner "$X" hermes hermes-backup-20261015.tar.gz 900 1
ln -s "$SB/no-existe" "$X/hermes/hermes-backup-20261016.tar.gz"
antes="$(envios)"
vigilar "$X"; rc=$?
[ "$rc" -eq 1 ] || fail "con un respaldo que no se puede leer no salió 1 (rc=$rc): $(cat "$SB/verr")"
[ "$(envios)" -eq $((antes + 1)) ] || fail "un vigía que no pudo revisar no avisó"
grep -q "no pude revisar los respaldos" "$SB/tg.log" || fail "el aviso no dice que no pudo revisar: $(tail -1 "$SB/tg.log")"

# 10
P="$SB/poda-propia"
for d in 14 15; do
  BASE_PRUEBA="$P" recibir hermes "hermes-backup-202610$d.tar.gz" "$SB/bueno.tar.gz" || fail "no recibió el día $d"
done
BASE_PRUEBA="$P" recibir hermes hermes-backup-20261001.tar.gz "$SB/bueno.tar.gz"; rc=$?
[ "$rc" -eq 5 ] || fail "un día más viejo que los que se guardan no se rechazó (rc=$rc, out='$(cat "$SB/out")')"
[ ! -s "$SB/out" ] || fail "un día rechazado imprimió un sha"
[ "$(ls "$P/hermes" | tr '\n' ' ')" = "hermes-backup-20261014.tar.gz hermes-backup-20261015.tar.gz " ] \
  || fail "un día rechazado cambió lo guardado: $(ls -A "$P/hermes" | tr '\n' ' ')"
BASE_PRUEBA="$P" recibir hermes hermes-backup-20261001.tar "$SB/bueno.tar"; rc=$?
[ "$rc" -eq 5 ] || fail "un .tar más viejo que los guardados no se rechazó (rc=$rc)"

# 11
S="$SB/sello-viejo"
# El .tar del día 15 es el respaldo que importa y está viejo; el .tar.gz del 14 se volvió
# a subir hace una hora. Ordenando por la fecha del archivo, el vigía vería como más
# reciente al .tar.gz del 14, no avisaría del atraso y además creería que el respaldo
# encogió a menos de la mitad. Ordenando por el día del nombre, que es lo que hace, sale
# una sola línea y el paso de .tar.gz a .tar no dispara la regla del tamaño.
poner "$S" hermes hermes-backup-20261015.tar 3000 40
poner "$S" hermes hermes-backup-20261014.tar.gz 1000 1
poner "$S" openbot openbot-backup-20261015.tar.gz 800 1
poner "$S" openclaw-mini LISTO 50 40
antes="$(envios)"
vigilar "$S"; rc=$?
[ "$rc" -eq 1 ] || fail "con el sello viejo no salió 1 (rc=$rc): $(cat "$SB/verr")"
[ "$(envios)" -eq $((antes + 1)) ] || fail "el sello viejo no avisó"
[ "$(cat "$SB/vout")" = "hermes-backup: el más reciente (hermes-backup-20261015.tar) tiene 40 h
openclaw-mini: el sello openclaw-mini/LISTO tiene 40 h" ] \
  || fail "el vigía no ordenó hermes por el día del nombre: $(cat "$SB/vout")"

# 11b. Las dos extensiones del MISMO día, que es como amanece gonserver durante el cambio
# de Hermes. El .tar es el respaldo que importa y el .tar.gz es la copia heredada, más
# chica por estar comprimida. El vigía tiene que mirar el .tar.
#
# El caso está armado para que el orden se note: el .tar está viejo y el .tar.gz fresco. Si
# el desempate no estuviera, el vigía tomaría como más reciente al .tar.gz de una hora, se
# callaría el atraso de verdad y además compararía 1000 bytes contra 3000 y avisaría de un
# encogido que no existe.
D2="$SB/mismo-dia"
poner "$D2" hermes hermes-backup-20261015.tar.gz 1000 1
poner "$D2" hermes hermes-backup-20261015.tar 3000 40
poner "$D2" openbot openbot-backup-20261015.tar.gz 800 1
poner "$D2" openclaw-mini LISTO 50 1
antes="$(envios)"
vigilar "$D2"; rc=$?
[ "$rc" -eq 1 ] || fail "con el .tar del día atrasado no salió 1 (rc=$rc): $(cat "$SB/verr")"
[ "$(cat "$SB/vout")" = "hermes-backup: el más reciente (hermes-backup-20261015.tar) tiene 40 h" ] \
  || fail "el vigía no prefirió el .tar del mismo día, o inventó un encogido: $(cat "$SB/vout")"
[ "$(envios)" -eq $((antes + 1)) ] || fail "el .tar atrasado no avisó"

# Lo de arriba comprueba la consecuencia, pero sólo distingue el desempate si el glob
# devuelve primero el .tar.gz, y el orden del glob no está garantizado: en ext4 es un hash
# del nombre, no el de creación. Así que el orden se afirma también de frente, sobre
# por_dia(), que es donde vive la regla. Sin desempate, con cualquiera de los dos órdenes
# de creación, una de estas dos vueltas devuelve el .tar.gz primero y la prueba falla.
for primero in tar.gz tar; do
  otro=tar.gz; [ "$primero" = tar.gz ] && otro=tar
  rm -rf "$SB/orden"; mkdir -p "$SB/orden"
  : > "$SB/orden/hermes-backup-20261015.$primero"
  : > "$SB/orden/hermes-backup-20261015.$otro"
  VIGILA_SCRIPT="$V" python3 - "$SB/orden" <<'PY' || fail "por_dia no puso el .tar del día antes que su .tar.gz"
import os, sys
from importlib.machinery import SourceFileLoader
import importlib.util
cargador = SourceFileLoader("vigila", os.environ["VIGILA_SCRIPT"])
spec = importlib.util.spec_from_loader("vigila", cargador)
modulo = importlib.util.module_from_spec(spec)
cargador.exec_module(modulo)
from pathlib import Path
nombres = [r.name for r in modulo.por_dia(Path(sys.argv[1]), "hermes-backup")]
sys.exit(0 if nombres == ["hermes-backup-20261015.tar", "hermes-backup-20261015.tar.gz"] else 1)
PY
done

echo "ok: receptor con las dos extensiones de hermes, retención por día con el .tar antes que el .tar.gz y sha; vigía callado al día, un aviso sin token y el sello del espejo"
