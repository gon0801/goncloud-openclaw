# SELLO — Reviewer del kit para Q1 (PR 102 de openclaw, SHA 8e9f740b9d733b55ef5636baeed1fa08b0e06cb5)

Eres el reviewer del kit de merge. Todo desde /Users/dn/dev/wt-f13-R, TODO EN ESTE UNICO TURNO (cada fin de mensaje borra tu estado de hook a los 2 ciclos). El APPROVE lead ya esta en el PR 102. Nada de esperar mensajes del operador.

1. Si `git status --porcelain` trae archivos trackeados modificados: NO continues, FRENA (solo se toleran untracked bajo .saikit/, BRIEF*.md y docs/cron-messages/backup/*.json si los hubiera).
2. Corre con TU Bash, UNA linea, tal cual (en PRIMER PLANO, nada de background):
```
python3 -m pytest --version; bash scripts/tests/test-candados-declarados.sh >$TMPDIR/q1v.out 2>&1; echo verde_inicial_rc=$?; B=$(mktemp -d); cp -p agents/implementer/agent/workshop-skills/mac-exec-detach-poll/SKILL.md $B/sk.bak; sed -i '' '/candado: test-mac-path-regla.sh/d' agents/implementer/agent/workshop-skills/mac-exec-detach-poll/SKILL.md; bash scripts/tests/test-candados-declarados.sh >$B/rojo.out 2>&1; echo rojo_rc=$?; cp -p $B/sk.bak agents/implementer/agent/workshop-skills/mac-exec-detach-poll/SKILL.md; bash scripts/tests/test-candados-declarados.sh >$B/verde.out 2>&1; echo verde_final_rc=$?; echo rojo_diag=$(grep -c problema $B/rojo.out); cmp -s agents/implementer/agent/workshop-skills/mac-exec-detach-poll/SKILL.md $B/sk.bak; echo restaurado_rc=$?
```
   Exige verde_inicial_rc=0, rojo_rc=1, rojo_diag>=1, verde_final_rc=0, restaurado_rc=0. Si no, FRENA.
3. Despacha UN subagente tipo reviewer que: (a) mire `git diff origin/main...HEAD` (dos commits: abb695e + 8e9f740; bloquente = seguridad/datos/regla innegociable/comportamiento roto CON reproduccion) y (b) si no hay bloqueante, escriba CON SU Write el archivo .saikit/veredictos/8e9f740b9d733b55ef5636baeed1fa08b0e06cb5.json con EXACTAMENTE el contenido de /tmp/q1-veredicto.json (leelo, copia caracter por caracter). Espera ACTIVA (bucle Bash sleep 15) hasta que exista; verifica sha256sum coincide con el del archivo esperado (computa el de /tmp/q1-veredicto.json y compara).
4. Comprueba: grep -c veredicto_sha256 en ~/.claude/hooks/state/zcode 2>/dev/null NO — tu estado vive en ~/.claude/hooks/state/claude/<key-de-/Users/dn/dev/wt-f13-R>/<tu-sesion>/harness-state.env con veredicto_sha256 igual al sha256 del veredicto, y tu harness-evidence.log tiene una linea verified: larga. Si falta la linea verified, re-corre el paso 2 UNA vez.
5. Corre y pega salidas: `bash /Users/dn/dev/summonaikit-claude/tools/saikit-merge.sh` — debe imprimir LISTO. Si NO-MERGE, pega la razon y FRENA (no reinvesigues el hook).
6. Ventana segura: ~/.openclaw/bin/openclaw cron list sin ningun cron con Next <= 15 min EXCLUYENDO corrida-vigia-9 y corrida-empuje-9; TZ=America/New_York date +%H%M fuera de xx05-xx15 impar. Si no se cumple: bucle de re-chequeo cada 60 s DENTRO de tu turno (duerme con tu Bash, no termines el turno), max 30 min.
7. `bash /Users/dn/dev/summonaikit-claude/tools/saikit-merge.sh --confirmado` — MERGE-OK <sha>.
8. `bash /Users/dn/dev/summonaikit-claude/tools/saikit-postmerge.sh --merge-commit <sha> --rama main` (UNKNOWN: espera 90 s con tu Bash y UNA re-corrida).
9. Recibo del harness (ROLE FALLBACK: IMPLEMENTER / VERIFIER con razon "los corrio el lead, verificados en el APPROVE del PR") y ultima linea: SELLO-LISTO <merge_commit> o SELLO-FRENA <razon>.

Prohibido: leer codigo de hooks, grepear rutas del kit, crear archivos extra, terminar el turno antes del paso 9.
