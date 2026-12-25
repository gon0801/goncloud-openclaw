# BRIEF-r1 — Corrección 13.4: el test borra un symlink preexistente (carril V)

Commit NUEVO `fix(13.4): …` (sin amend). Hallazgo de la cruzada (codex) verificado por el lead.

## Defecto (reproducción del lead, confirmada)
`scripts/tests/test-drive-merge-guard.sh` instala su propio `node_modules/openclaw` para el drive y al limpiar BORRA lo que hubiera: con un symlink preexistente (`ln -s ~/.openclaw/tools/node-v24.19.0/lib/node_modules/openclaw summa-gate/node_modules/openclaw`), correr el test lo DEJA BORRADO — destruye estado del entorno (en CI el paso de setup instala openclaw justo así).

## Arreglo
- El test debe restaurar el estado inicial: si `summa-gate/node_modules/openclaw` existía (regular o symlink) antes de la corrida, debe existir IGUAL después (respáldalo con mv, restaura con mv/ln al terminar); si no existía, que no quede nada.
- Nada de `rm -rf` sobre algo que no creaste tú en esa corrida.

## VERIFY
1. Repro del lead (symlink creado → test → `test -L` sobrevive) → pegado.
2. Sin preexistente → test verde y no deja nada.
3. `bash scripts/tests/test-drive-merge-guard.sh` verde (DRIVE VERDE: 10 casos); `bash scripts/tests/test-skill-verify.sh` verde; `bash scripts/run-checks.sh` verde.
4. Pegado en `.saikit/scratch/V/tdd.md` (sección «r1»).

## REPORT
Commit `fix(13.4): el test restaura el symlink preexistente`. Reescribe `.saikit/scratch/V/contrato.txt` con UNA línea: `LISTO <sha del head>` o `ATORADO <razón>`.
