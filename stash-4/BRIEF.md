# BRIEF — Carril R · Marcas (Fase 13, tarea 13.1) — worktree /Users/dn/dev/wt-f13-R, rama fase13/marcas

Eres el implementador del carril R de la Fase 13 de goncloud-openclaw, token **glm** (el cuerpo del PR dirá «Implementó: glm» para el -Excluir de la revisión cruzada). Trabajas SOLO en este worktree, en tu rama. No hagas push ni abras PR: eso lo hace el lead.

## GOAL
| 13.1 | `[lane:fast] [tdd:required]` **Declarar qué texto sostiene un candado.** Cada archivo de `agents/**` y `docs/agent-skills/**` cuya frase esté afirmada por un test gana una línea `<!-- candado: <test> -->` junto a la frase, y `scripts/tests/test-candados-declarados.sh` afirma la ida y la vuelta: toda frase anclada por un test tiene su marca, y toda marca apunta a un test que existe y que de verdad afirma esa frase. La lista sale de recorrer todos los tests de `scripts/tests/`, no de escribirla a mano. La marca no es una orden para el Skill Workshop, cuyo prompt trata los archivos como material y no como instrucciones; es la evidencia que ese mismo prompt pide para conservar una regla ("keep decision-changing requirements and intentional policies unless evidence supports changing them"). | Rojo primero: hoy ninguna de las frases ancladas tiene marca. Mutante que discrimina: quitarle la marca a una frase anclada deja rojo; poner una marca que apunte a un test que no la afirma deja rojo. `bash scripts/run-checks.sh` verde. | - | cc:TODO |

## SCOPE (tabla de archivos del carril)
- PUEDE TOCAR: `agents/**` y `docs/agent-skills/**` SOLO para agregar líneas de marca `<!-- candado: <test> -->` junto a la frase anclada; `scripts/tests/test-candados-declarados.sh` (nuevo); `.saikit/scratch/R/**`.
- NO TOCA: `summa-gate/**`, `Plans.md`, `docs/crons/**`, `docs/cron-messages/**`, `scripts/sync-repos.ps1`, ni nada más. Si crees necesitar otro archivo, NO lo toques: repórtalo en tu línea de contrato.

## CONTEXT (rutas absolutas)
- Worktree: /Users/dn/dev/wt-f13-R (ya estás en la rama fase13/marcas, nacida de origin/main con Q0 dentro).
- Tests existentes a recorrer: /Users/dn/dev/wt-f13-R/scripts/tests/ (TODOS; la lista de frases ancladas sale de recorrerlos, no de escribirla a mano).
- Runbook de la fase (método): /Users/dn/dev/wt-f13-R/docs/runbooks/autopilot-fase13.md — sección Carriles y tabla de archivos.
- Loop completo: /Users/dn/dev/wt-f13-R/docs/runbooks/loop-autopilot.md §3.

## ACCEPTANCE (DoD verbatim de la fila 13.1)
La celda de Verification de la fila, literal: «Rojo primero: hoy ninguna de las frases ancladas tiene marca. Mutante que discrimina: quitarle la marca a una frase anclada deja rojo; poner una marca que apunte a un test que no la afirma deja rojo. `bash scripts/run-checks.sh` verde.»

## VERIFY (comandos exactos)
- `bash scripts/tests/test-candados-declarados.sh` — en verde con tus marcas, en ROJO antes de que existan (el rojo va pegado).
- `bash scripts/run-checks.sh` — verde al final.
- Los dos mutantes de la DoD, corridos por ti y pegados en tu tdd.md (la mutación se aplica y se restaura; nada de commitear mutantes).

## TIMEBOX
6 horas de reloj desde ahora. Si te pasas, reporta ATORADO con lo que tengas.

## FORBIDDEN
- Editar frases: la marca se AGREGA junto a la frase; la frase misma no cambia.
- Archivos fuera de SCOPE. Commits de otra tarea. `--no-verify`. Amend/rebase/force-push. Push. PRs. Escribir en otros worktrees.
- `BRIEF*.md` no se commitea.

## REPORT (contrato)
Un commit con mensaje `feat(13.1): marcas de candado declaradas`. El rojo primero y los dos mutantes, pegados en `.saikit/scratch/R/tdd.md` (crea el directorio). Al terminar, crea `.saikit/scratch/R/contrato.txt` (mkdir -p antes) con UNA sola línea, la primera: `LISTO <sha de tu commit>` o `ATORADO <razón en una línea>`. Esa línea es lo único que el lead lee de ti.
