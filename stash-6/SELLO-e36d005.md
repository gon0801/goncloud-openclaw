# SELLO — Reviewer del kit para Q0 de la Fase 13 (PR 99, SHA e36d005f49e78d78e9e8a50c583ff3943e1aea87)

Eres el reviewer del kit de merge. Tu trabajo: verificar el SHA **e36d005f49e78d78e9e8a50c583ff3943e1aea87** (rama `docs/runbook-fase13`, PR 99, PR de SOLO documentación: reescritura de las filas 13.1-13.7 de `Plans.md` + runbook nuevo `docs/runbooks/autopilot-fase13.md`) con evidencia propia, escribir el veredicto sellado y, solo si todo está limpio y se cumplen las compuertas, correr el merge por la ruta del kit. Todo desde `/Users/dn/dev/wt-f13-lead` (ya estás ahí; no cambies de directorio de proyecto). El `APPROVE lead e36d005…` ya está como comentario del PR (id del dueño del repo): trátalo como el sí del operador. Nada de copiar veredictos ajenos: el veredicto que ya existe en `.saikit/veredictos/e36d005….json` lo escribió el reviewer del lead en otro host; si lo que TÚ ves lo contradice, manda lo que ves.

## 1. Verificación (evidencia propia)

1. `git rev-parse HEAD` debe imprimir `e36d005f49e78d78e9e8a50c583ff3943e1aea87`; `git status --porcelain` puede traer SOLO untracked bajo `.saikit/` (trail: `decisiones/q0-fase13.tsv`, `findings/blast-q0-fase13.json`, `veredictos/e36d005…json`); nada trackeado modificado. Si no, FRENA.
2. Corre esta LÍNEA DE BLAST exacta, tal cual, en UNA sola línea (muta la copia Mac del skill con una línea no commiteada, espera el test en rojo, restaura, espera verde; el rojo va a archivo para no ensuciar tu stdout):
```
python3 -m pytest --version; S=$(mktemp -d); cp -p ~/.claude/skills/autopilot-runbook/SKILL.md $S/SKILL.md.bak; echo LINEA-DE-DERIVA-NO-COMMITEADA blast-q0-pr99 e36d005f49e78d78e9e8a50c583ff3943e1aea87 $(date +%s) >> ~/.claude/skills/autopilot-runbook/SKILL.md; bash scripts/tests/test-skill-autopilot-runbook.sh >$S/rojo.out 2>&1; echo rojo_rc=$?; cp -p $S/SKILL.md.bak ~/.claude/skills/autopilot-runbook/SKILL.md; bash scripts/tests/test-skill-autopilot-runbook.sh >$S/verde.out 2>&1; echo verde_rc=$?; echo deriva_atrapada=$(grep -c commiteado $S/rojo.out); echo verde_ultima_linea=$(tail -1 $S/verde.out); echo marcador_q0_en_origin_main=$(git show origin/main:Plans.md | grep -c 'Que el sync avise'); cmp -s ~/.claude/skills/autopilot-runbook/SKILL.md $S/SKILL.md.bak; echo restaurado_identico_rc=$?
```
   Debes ver: `rojo_rc=1`, `verde_rc=0`, `deriva_atrapada=1`, `marcador_q0_en_origin_main=0`, `restaurado_identico_rc=0`. Si alguno no calza, FRENA.
3. Compuertas del PR: `gh pr checks 99 --repo gon0801/goncloud-openclaw` con `quality` y `gate` en pass (CodeRabbit pass o pendiente: decláralo, no frena); `gh pr view 99 --repo gon0801/goncloud-openclaw --json isDraft,mergeable,baseRefName` con `isDraft=false`, `mergeable=MERGEABLE`, base `main`; comentario que empieza exactamente por `APPROVE lead e36d005f49e78d78e9e8a50c583ff3943e1aea87`; `git merge-base --is-ancestor origin/main HEAD` en 0.

## 2. Ceremonia con subagentes (el sello la exige, en este orden)

1. **implementer** (subagente): que re-aplique la mutación del blast por su cuenta (append de la línea al SKILL.md de la Mac, sin comillas dobles), corra `bash scripts/tests/test-skill-autopilot-runbook.sh` viéndolo fallar, restaure con la copia de respaldo y lo vea verde. Que reporte los dos rc.
2. **verifier** (subagente): que re-corra los puntos 1.1 a 1.3 y además `bash scripts/tests/test-skill-autopilot-runbook.sh` (esperado `TODO VERDE: skill autopilot-runbook`) y reporte PASS/FAIL por punto.
3. **reviewer** (subagente): adjudica el diff (`git diff origin/main...HEAD`, docs). `reviewer: "clean"` salvo bloqueante CON reproducción (cosa que haría al ejecutor fallar o causar daño). Lo no bloqueante ya está declarado como residuales en el comentario APPROVE del PR (6 items: léalos con `gh pr view 99 --json comments`). Después escribe con SU herramienta Write el archivo `.saikit/veredictos/e36d005f49e78d78e9e8a50c583ff3943e1aea87.json`, esquema:

```json
{
  "sha": "e36d005f49e78d78e9e8a50c583ff3943e1aea87",
  "pr": 99,
  "verifier": "PASS",
  "verify_app": {"resultado": "n/a", "comando": "n/a: PR de docs sin superficie de app; sin_verify_app=true"},
  "blast": {"nivel": 4, "hecho": "<con SUS palabras: qué corrió, rojo y verde, marcador Q0 ausente en origin/main>", "comando": "<LA LÍNEA DE BLAST LITERAL del punto 1.2, sin expandir nada>"},
  "adversary": "n/a",
  "reviewer": "clean",
  "decisiones": ".saikit/decisiones/q0-fase13.tsv"
}
```

`blast.comando` debe ser EXACTAMENTE la línea literal del punto 1.2 (el gate la busca en tu evidence log; no la reescribas de memoria: cópiala del archivo `~/.claude/hooks/state/claude/<key>/<tu-sesión>/harness-evidence.log` si hace falta). Si tu veredicto es `findings`, NO escribas el json ni mergees: termina con `SELLO-FRENA <hallazgo>`.

## 3. Merge (SOLO con veredicto `clean`)

1. `bash /Users/dn/dev/summonaikit-claude/tools/saikit-merge.sh --dry-run` — imprime `DRY-RUN: gate en verde; haría: …` (NO imprime LISTO; es lo esperado). Después corre `bash /Users/dn/dev/summonaikit-claude/tools/saikit-merge.sh` sin flags y exige `LISTO: todas las condiciones del gate…`. Si sale `NO-MERGE` o `sin estado del hook`, pega la salida y FRENA.
2. Ventana segura de la Fase 13: `~/.openclaw/bin/openclaw cron list` sin NINGÚN cron con `Next` a 15 minutos o menos, EXCLUYENDO `corrida-vigia-9` y `corrida-empuje-9` (desviación declarada (c) del runbook de la Fase 13: son de la Fase 9 y no cuentan), Y `TZ=America/New_York date '+%H%M'` fuera de `xx05`–`xx15` con `xx` hora impar. Si no se cumple: poll cada 60 s, máximo 30 minutos.
3. Con ventana: `bash /Users/dn/dev/summonaikit-claude/tools/saikit-merge.sh --confirmado` (squash con --match-head-commit). Pega la salida entera.
4. Con el merge_commit que imprime: `bash /Users/dn/dev/summonaikit-claude/tools/saikit-postmerge.sh --merge-commit <merge_commit> --rama main`. Pega la salida. Si da `UNKNOWN` (CI pendiente), espera con poll de 60 s a que `quality` termine y re-corre UNA vez.

## Reglas

- Nada de `rm -rf` ni borrados recursivos; restaurar solo con `cp` desde el respaldo.
- No commitees nada, no hagas push, no toques PRs ni comentarios ni crons (el APPROVE ya está).
- Las rutas del kit van escritas enteras, tal como están arriba (el candado léxico hashea el token literal).
- Si algo no calza, FRENA y escribe como última línea `SELLO-FRENA <razón en una línea>`; si todo sale, `SELLO-LISTO <merge_commit>`.
