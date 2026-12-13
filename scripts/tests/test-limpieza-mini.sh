#!/bin/bash
# Limpieza nocturna de la Mini (scripts/mac/limpieza-mini.sh) sobre carpetas de mentira:
# borra lo viejo, deja lo reciente, lo que un proceso tiene abierto y todo cuando lsof no
# contesta.
# Uso: bash scripts/tests/test-limpieza-mini.sh
set -uo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
S="$REPO/scripts/mac/limpieza-mini.sh"
SB="$(mktemp -d)"
trap 'rm -rf "$SB"' EXIT
fail() { printf 'FALLA: %s\n' "$*"; exit 1; }

H="$SB/home" C="$SB/clones" T="$SB/temp"
VIEJO=202601010000
armar() {
  rm -rf "$H" "$C" "$T"
  mkdir -p "$C/code_sign_clone.Viejo/x" "$C/code_sign_clone.EnUso/x" "$C/code_sign_clone.Cwd" "$H/.openclaw/tmp/vacia-vieja" "$C/code_sign_clone.Nuevo/x" \
    "$T/org.chromium.Chromium.scoped_dir.Viejo" "$T/otra-cosa" \
    "$H/.openclaw/tools/node-v1/lib/openclaw-update-runtime-Viejo/tree" \
    "$H/.openclaw/tools/node-v1/lib/node_modules/.openclaw.package-activation-a.superseded-b" \
    "$H/.openclaw/tools/node-v1/lib/node_modules/openclaw" \
    "$H/.openclaw/tmp/sub" "$H/.openclaw/workspace/media/outbound"
  touch "$H/.openclaw/tmp/sub/viejo" "$H/.openclaw/tmp/nuevo" \
    "$H/.openclaw/workspace/media/outbound/viejo.png" "$H/.openclaw/workspace/media/outbound/nuevo.png"
  touch -t "$VIEJO" "$C/code_sign_clone.Viejo" "$C/code_sign_clone.EnUso" "$C/code_sign_clone.Cwd" "$T/otra-cosa" \
    "$H/.openclaw/tmp/vacia-vieja" \
    "$T/org.chromium.Chromium.scoped_dir.Viejo" \
    "$H/.openclaw/tools/node-v1/lib/openclaw-update-runtime-Viejo" \
    "$H/.openclaw/tools/node-v1/lib/node_modules/.openclaw.package-activation-a.superseded-b" \
    "$H/.openclaw/tools/node-v1/lib/node_modules/openclaw" \
    "$H/.openclaw/tmp/sub/viejo" "$H/.openclaw/workspace/media/outbound/viejo.png"
}
printf '#!/bin/sh\nprintf "p1\\nn%s/code_sign_clone.EnUso/x/y\\nn%s/code_sign_clone.Cwd\\n"\n' "$C" "$C" > "$SB/lsof"
printf '#!/bin/sh\nexit 1\n' > "$SB/lsof-mudo"
chmod +x "$SB/lsof" "$SB/lsof-mudo"
correr() { LM_HOME="$H" LM_CLONES="$C" LM_TEMP="$T" LM_LSOF="$1" /bin/bash "$S" >"$SB/log" 2>&1; }
hay() { [ -e "$1" ] || fail "borró lo que no debía: ${1#"$SB"/}"; }
nohay() { [ ! -e "$1" ] || fail "dejó basura: ${1#"$SB"/}"; }

armar
correr "$SB/lsof" || fail "salió con error: $(cat "$SB/log")"
nohay "$C/code_sign_clone.Viejo"
hay "$C/code_sign_clone.EnUso"
hay "$C/code_sign_clone.Nuevo"
nohay "$T/org.chromium.Chromium.scoped_dir.Viejo"
hay "$T/otra-cosa"
nohay "$H/.openclaw/tools/node-v1/lib/openclaw-update-runtime-Viejo"
nohay "$H/.openclaw/tools/node-v1/lib/node_modules/.openclaw.package-activation-a.superseded-b"
hay "$H/.openclaw/tools/node-v1/lib/node_modules/openclaw"
nohay "$H/.openclaw/tmp/sub/viejo"
hay "$H/.openclaw/tmp/nuevo"
nohay "$H/.openclaw/tmp/vacia-vieja"
hay "$C/code_sign_clone.Cwd"
nohay "$H/.openclaw/workspace/media/outbound/viejo.png"
hay "$H/.openclaw/workspace/media/outbound/nuevo.png"
grep -q 'GB libres' "$SB/log" || fail "no anotó el espacio libre"

armar
correr "$SB/lsof-mudo" || fail "salió con error sin lsof: $(cat "$SB/log")"
hay "$C/code_sign_clone.Viejo"
hay "$H/.openclaw/tools/node-v1/lib/openclaw-update-runtime-Viejo"
nohay "$H/.openclaw/tmp/sub/viejo"

printf 'ok: limpieza-mini\n'
