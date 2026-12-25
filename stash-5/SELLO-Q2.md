# SELLO — Reviewer del kit para Q2 (PR 101, SHA 53f2250ad58ff892aa1c18418d14c8a7eb4f66b6)

Eres el reviewer del kit de merge. Todo desde /Users/dn/dev/wt-f13-M, TODO EN ESTE UNICO TURNO. El APPROVE lead ya esta en el PR 101 y la compuerta del gateway ya corrio (D1/D2 verificadas por el lead).

1. Si `git status --porcelain` trae trackeados modificados: FRENA (tolera untracked .saikit/, BRIEF*.md, docs/cron-messages/backup/*.json sueltos).
2. Corre con TU Bash, UNA linea, en PRIMER PLANO:
```
python3 -m pytest --version; bash scripts/tests/test-crons-dos-copias.sh >$TMPDIR/q2a.out 2>&1; echo v1_rc=$?; bash scripts/tests/test-sync-avisa-skills.sh >$TMPDIR/q2b.out 2>&1; echo v2_rc=$?; B=$(mktemp -d); cp -p docs/cron-messages/verif-digest-20h.v1.txt $B/txt.bak; sed -i '' 's/PROPOSITO/PROPOSITO-X/' docs/cron-messages/verif-digest-20h.v1.txt; bash scripts/tests/test-crons-dos-copias.sh >$B/r.out 2>&1; echo rojo_rc=$?; cp -p $B/txt.bak docs/cron-messages/verif-digest-20h.v1.txt; bash scripts/tests/test-crons-dos-copias.sh >$B/g.out 2>&1; echo verde_rc=$?; cmp -s docs/cron-messages/verif-digest-20h.v1.txt $B/txt.bak; echo restaurado_rc=$?
```
   Exige v1_rc=0, v2_rc=0, rojo_rc=1, verde_rc=0, restaurado_rc=0.
3. Despacha UN subagente reviewer: mira `git diff origin/main...HEAD` (bloqueante = seguridad/datos/regla innegociable/comportamiento roto CON reproduccion); sin bloqueante, escribe CON SU Write `.saikit/veredictos/53f2250ad58ff892aa1c18418d14c8a7eb4f66b6.json` con EXACTAMENTE /tmp/q2-veredicto.json (copia caracter por caracter). Espera activa (sleep 15 en bucle) hasta que exista; compara sha256sum con el de /tmp/q2-veredicto.json.
4. Comprueba en tu estado (~/.claude/hooks/state/claude/<key-de-/Users/dn/dev/wt-f13-M>/<tu-sesion>/): veredicto_sha256 presente y una linea verified: larga; si falta, re-corre el paso 2 UNA vez.
5. `bash /Users/dn/dev/summonaikit-claude/tools/saikit-merge.sh` — debe imprimir LISTO; NO-MERGE: pega y FRENA.
6. Ventana: openclaw cron list sin Next<=15min (excluye corrida-vigia-9 y corrida-empuje-9) y hora NY fuera de xx05-xx15 impar; espera DENTRO del turno (sleep en Bash) si hace falta, max 30 min.
7. `bash /Users/dn/dev/summonaikit-claude/tools/saikit-merge.sh --confirmado` — MERGE-OK <sha>.
8. `bash /Users/dn/dev/summonaikit-claude/tools/saikit-postmerge.sh --merge-commit <sha> --rama main` (UNKNOWN: espera 90 s y UNA re-corrida).
9. Recibo (ROLE FALLBACK: IMPLEMENTER / VERIFIER, razon: corrio el lead y el implementador, verificado en el APPROVE) y ultima linea SELLO-LISTO <merge_commit> o SELLO-FRENA <razon>.

Prohibido: leer hooks, grepear rutas del kit, crear archivos extra, terminar el turno antes del 9.
