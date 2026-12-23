#!/bin/bash
# Limpieza nocturna de la Mini (scripts/mac/limpieza-mini.sh) sobre carpetas de mentira:
# borra lo viejo, deja lo reciente, lo que un proceso tiene abierto y todo cuando lsof no
# contesta. También los temporales de /tmp, DerivedData, instaladores, versiones de Claude
# Code, los avisos de Godot colgado y disco bajo, y la corrida en seco.
# Uso: bash scripts/tests/test-limpieza-mini.sh
set -uo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
S="$REPO/scripts/mac/limpieza-mini.sh"
SB="$(mktemp -d)"
trap 'rm -rf "$SB"' EXIT
fail() { printf 'FALLA: %s\n' "$*"; exit 1; }

H="$SB/home" C="$SB/clones" T="$SB/temp" X="$SB/tmp"
VIEJO=202601010000
armar() {
  rm -rf "$H" "$C" "$T" "$X" "$SB/avisos" "$SB/openclaw.args" "$SB/osascript.log"
  mkdir -p "$X/svc-venv/bin" "$X/pyshim" "$X/.oculta" "$X/viejo_frames" "$X/tmux-501" "$X/claude-501" "$X/abierto" "$X/vivo/sub" \
    "$H/Library/Developer/Xcode/DerivedData/ProyViejo" "$H/Library/Developer/Xcode/DerivedData/ProyNuevo" \
    "$H/Library/Caches/openbot-updater" "$H/.local/bin" \
    "$H/.local/share/claude/versions/bundles/2.1.9@a/claude.app/Contents/MacOS" "$H/.local/share/claude/versions/bundles/2.1.1@b"
  touch "$X/viejo_frames/a.png" "$X/tmux-501/default" "$X/claude-501/x" "$X/abierto/f" "$X/vivo/sub/nuevo" \
    "$X/viejo.png" "$X/nuevo.png" "$H/Library/Developer/Xcode/DerivedData/ProyViejo/a" \
    "$H/Library/Developer/Xcode/DerivedData/ProyNuevo/a" "$H/Library/Caches/openbot-updater/viejo.zip" \
    "$H/.local/share/claude/versions/2.1.0" "$H/.local/share/claude/versions/bundles/2.1.9@a/claude.app/Contents/MacOS/claude" \
    "$H/.local/share/claude/versions/bundles/2.1.1@b/c"
  ln -s bundles/2.1.9@a/claude.app/Contents/MacOS/claude "$H/.local/share/claude/versions/2.1.9"
  ln -s "$H/.local/share/claude/versions/2.1.9" "$H/.local/bin/claude"
  touch "$X/svc-venv/bin/python" "$X/pyshim/python" "$X/.oculta/x"
  ln -s "$X/viejo.png" "$X/enlace"
  /usr/bin/python3 -c 'import socket,sys; socket.socket(socket.AF_UNIX).bind(sys.argv[1])' "$X/zocalo"
  touch -h -t "$VIEJO" "$X/enlace" "$X/zocalo"
  touch -t "$VIEJO" "$X/pyshim/python" "$X/pyshim" "$X/.oculta/x" "$X/.oculta" "$X/svc-venv/bin/python" "$X/svc-venv/bin" "$X/svc-venv" "$X/viejo_frames/a.png" "$X/viejo_frames" "$X/tmux-501/default" "$X/tmux-501" \
    "$X/claude-501/x" "$X/claude-501" "$X/abierto/f" "$X/abierto" "$X/vivo/sub" "$X/vivo" "$X/viejo.png" \
    "$H/Library/Developer/Xcode/DerivedData/ProyViejo/a" "$H/Library/Developer/Xcode/DerivedData/ProyViejo" \
    "$H/Library/Caches/openbot-updater/viejo.zip" "$H/.local/share/claude/versions/2.1.0" \
    "$H/.local/share/claude/versions/bundles/2.1.9@a/claude.app/Contents/MacOS/claude" \
    "$H/.local/share/claude/versions/bundles/2.1.9@a/claude.app/Contents/MacOS" \
    "$H/.local/share/claude/versions/bundles/2.1.9@a/claude.app/Contents" \
    "$H/.local/share/claude/versions/bundles/2.1.9@a/claude.app" "$H/.local/share/claude/versions/bundles/2.1.9@a" \
    "$H/.local/share/claude/versions/bundles/2.1.1@b/c" "$H/.local/share/claude/versions/bundles/2.1.1@b"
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
printf '#!/bin/sh\nprintf "p1\\nn%s/code_sign_clone.EnUso/x/y\\nn%s/code_sign_clone.Cwd\\nn%s/abierto/f\\n"\n' "$C" "$C" "$X" > "$SB/lsof"
printf '#!/bin/sh\necho "111 01-18:54:32 /x/Godot --headless -s prueba.gd"\necho "222 02:10:00 /x/Godot --headless -s otra.gd"\necho "333 09-07:58:04 /x/node gateway"\necho "444 09-07:58:04 %s/svc-venv/bin/python serve.py"\necho "555 1-00:00:00 node agente.js PATH=%s/pyshim:/usr/bin HOME=/x"\n' "$X" "$X" > "$SB/ps"
printf '#!/bin/sh\nexit 1\n' > "$SB/ps-mudo"; chmod +x "$SB/ps-mudo"
printf '#!/bin/sh\nprintf "%%s\\n" "$1" >> %s/avisos\n' "$SB" > "$SB/aviso"
printf '#!/bin/sh\necho "$*" >> %s/xcrun\n' "$SB" > "$SB/xcrun"
chmod +x "$SB/ps" "$SB/aviso" "$SB/xcrun"
printf '#!/bin/sh\nexit 1\n' > "$SB/lsof-mudo"
chmod +x "$SB/lsof" "$SB/lsof-mudo"
correr() { LM_HOME="$H" LM_CLONES="$C" LM_TEMP="$T" LM_TMP="$X" LM_PS="${PS_FALSO:-$SB/ps}" LM_XCRUN="$SB/xcrun" \
  LM_AVISO_CMD="${LM_AVISO_CMD-$SB/aviso}" LM_LSOF="$1" /bin/bash "$S" >"$SB/log" 2>&1; }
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
nohay "$X/viejo_frames"
nohay "$X/viejo.png"
hay "$X/nuevo.png"
hay "$X/tmux-501"
hay "$X/claude-501"
hay "$X/abierto"
hay "$X/vivo"
hay "$X/svc-venv"
hay "$X/pyshim"
hay "$X/.oculta"
[ -L "$X/enlace" ] || fail "borró el enlace de tmp"
hay "$X/zocalo"
nohay "$H/Library/Developer/Xcode/DerivedData/ProyViejo"
hay "$H/Library/Developer/Xcode/DerivedData/ProyNuevo"
nohay "$H/Library/Caches/openbot-updater/viejo.zip"
nohay "$H/.local/share/claude/versions/2.1.0"
nohay "$H/.local/share/claude/versions/bundles/2.1.1@b"
hay "$H/.local/share/claude/versions/2.1.9"
hay "$H/.local/share/claude/versions/bundles/2.1.9@a/claude.app/Contents/MacOS/claude"
grep -q 'simctl delete unavailable' "$SB/xcrun" || fail "no borró los simuladores no disponibles"
grep -q 'Godot.*111(42h)' "$SB/avisos" || fail "no avisó de la prueba de Godot colgada"
grep -q '222' "$SB/avisos" && fail "avisó de una prueba de Godot de 2 h"

armar
LM_MIN_GB=999999 correr "$SB/lsof" || fail "salió con error: $(cat "$SB/log")"
grep -q 'quedan solo .* GB libres' "$SB/avisos" || fail "no avisó del disco bajo"

# El aviso real va por openclaw con el chat de David; si openclaw se cuelga (aunque ignore
# SIGTERM y tenga un hijo), se corta al tope y cae al aviso local.
printf '#!/bin/sh\nprintf "%%s|" "$@" >> %s/openclaw.args; echo >> %s/openclaw.args\n' "$SB" "$SB" > "$SB/openclaw"
printf '#!/bin/sh\ntrap "" TERM\nsleep 30 &\nwait\nsleep 30\n' > "$SB/openclaw-colgado"
printf '#!/bin/sh\necho "$*" >> %s/osascript.log\n' "$SB" > "$SB/osascript"
chmod +x "$SB/openclaw" "$SB/openclaw-colgado" "$SB/osascript"
armar
LM_MIN_GB=999999 LM_AVISO_CMD= LM_OPENCLAW="$SB/openclaw" LM_OSASCRIPT="$SB/osascript" correr "$SB/lsof" || fail "salió con error: $(cat "$SB/log")"
grep -q '^message|send|--channel|telegram|-t|6470689715|-m|Mac mini: quedan solo' "$SB/openclaw.args" || fail "no mandó el aviso por Telegram: $(cat "$SB/openclaw.args")"
[ -e "$SB/osascript.log" ] && fail "cayó al aviso local con openclaw sano"
armar
inicio=$(date +%s)
LM_MIN_GB=999999 LM_AVISO_CMD= LM_OPENCLAW="$SB/openclaw-colgado" LM_OSASCRIPT="$SB/osascript" LM_TOPE_AVISO=2 correr "$SB/lsof" || fail "salió con error: $(cat "$SB/log")"
[ $(( $(date +%s) - inicio )) -lt 20 ] || fail "openclaw colgado trabó la limpieza"
grep -q 'display notification' "$SB/osascript.log" || fail "con openclaw colgado no cayó al aviso local"

armar
PS_FALSO="$SB/ps-mudo" correr "$SB/lsof" || fail "salió con error sin ps: $(cat "$SB/log")"
hay "$X/viejo_frames"
hay "$H/Library/Developer/Xcode/DerivedData/ProyViejo"
nohay "$C/code_sign_clone.Viejo"

armar
LM_SECO=1 correr "$SB/lsof" || fail "salió con error en seco: $(cat "$SB/log")"
hay "$C/code_sign_clone.Viejo"
hay "$X/viejo_frames"
hay "$H/.openclaw/tmp/sub/viejo"
hay "$H/Library/Developer/Xcode/DerivedData/ProyViejo"
hay "$H/.local/share/claude/versions/2.1.0"
[ -e "$SB/avisos" ] && fail "avisó en seco"
grep -q "borraría: $X/viejo_frames" "$SB/log" || fail "en seco no anotó lo que borraría"
grep -q "borraría: $H/.openclaw/tmp/vacia-vieja" "$SB/log" || fail "en seco no anotó las carpetas vacías"

armar
correr "$SB/lsof-mudo" || fail "salió con error sin lsof: $(cat "$SB/log")"
hay "$C/code_sign_clone.Viejo"
hay "$H/.openclaw/tools/node-v1/lib/openclaw-update-runtime-Viejo"
nohay "$H/.openclaw/tmp/sub/viejo"
hay "$X/viejo_frames"
hay "$H/Library/Developer/Xcode/DerivedData/ProyViejo"

printf 'ok: limpieza-mini\n'
