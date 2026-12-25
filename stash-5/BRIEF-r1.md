# BRIEF-r1 — Corrección 13.2: el mutante «quitar el llamado» no muere (carril M)

Corrección para el MISMO carril (worktree /Users/dn/dev/wt-f13-M, rama fase13/vigia). Un commit NUEVO `fix(13.2): …` — jamás amend/rebase. El defecto lo encontró la auditoría del lead con reproducción exacta.

## Defecto (con reproducción)
La DoD de 13.2 exige: «Mutantes: quitar el llamado desde el flujo de `sync-repos.ps1` deja rojo». Hoy NO muere:
- Borrar la línea `$skillsSnap = Get-OpenclawSkillsCambiadasStaged -RepoRoot $r` (o reemplazarla por `$skillsSnap = $null`) deja `bash scripts/tests/test-sync-avisa-skills.sh` en VERDE (rc=0), incluso imprimiendo «ok (6): el llamado está en el flujo (quitarlo deja rojo en 2/0)».
- Causa: en el chequeo (2) del test, `n_call` se calcula pero nunca se usa; las comparaciones usan `n_g`/`n_try`/`n_commit`, y `n_try` ancla en la línea del catch (`SKILLS error:`), que sobrevive a quitar el llamado.
- Reproduce tú mismo antes de arreglar (cp de respaldo, muta, corre, restaura): ese rojo ausente es tu punto de partida.

## Arreglo pedido
- Que el chequeo (2) exija la PRESENCIA del llamado en el flujo: una línea que matchee `Get-OpenclawSkillsCambiadasStaged -RepoRoot` estrictamente entre la guardia de tamaño y el commit (usa el `n_call` que ya calculas, u otra forma equivalente pero con dientes). Con el llamado borrado o anulado, el test debe salir ROJO nombrando esa causa.
- No relajes nada más: los otros chequeos (0)-(6) siguen igual de exigentes.

## VERIFY (antes de reportar)
1. Mutante A: borrar la línea del llamado entera → ROJO con diagnóstico propio (no el de «no encuentro try»).
2. Mutante B: reemplazar el llamado por `$skillsSnap = $null` → ROJO.
3. Restituido → TODO VERDE.
4. `bash scripts/tests/test-crons-dos-copias.sh` sigue verde y `bash scripts/run-checks.sh` verde.
5. Pega las tres corridas en `.saikit/scratch/M/tdd.md` (sección nueva «r1»).

## REPORT
Commit nuevo `fix(13.2): el chequeo (2) exige el llamado en el flujo`. Cuando termines, reescribe `.saikit/scratch/M/contrato.txt` con UNA línea: `LISTO <sha del nuevo head>` o `ATORADO <razón>`.
