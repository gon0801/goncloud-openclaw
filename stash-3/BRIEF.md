# BRIEF — Carril V · Verify (Fase 13, tareas 13.3 y 13.4, DOS commits, UN PR) — worktree /Users/dn/dev/wt-f13-V, rama fase13/verify

Eres el implementador del carril V de la Fase 13 de goncloud-openclaw, token **glm** (el PR dirá «Implementó: glm»). Naciste DESPUÉS del merge de R (Q1): tu rama parte de origin/main CON las marcas de 13.1 dentro. No hagas push ni abras PR: eso lo hace el lead. Haces 13.3 PRIMERO (commit 1) y 13.4 después (commit 2).

## GOAL (tarea 13.3, commit 1)
| 13.3 | `[lane:gate] [tdd:required]` **La skill `verify`: las cinco frases falsas y un candado que compara comportamiento.** `scripts/tests/test-skill-verify.sh`: (a) por cada cadena citada en un fence `## Expected output` de `features/*.md`, el test registra el plugin contra el host falso de `role.test.ts:24-48` (`logger`, `on`, `registerAgentToolResultMiddleware`, `pluginConfig: {}` al tope y `runContext: { setRunContext, getRunContext, clearRunContext }` anidado bajo `runContext`, **no** bajo `runtime`), dispara el guard y compara contra el `blockReason` real, truncando en el primer placeholder (`<…>` o `Destino:`); declara cuántas cadenas comparó y falla si comparó cero. (b) `SKILL.md` deja de traer conteos: enumera los guards y el test exige que esa lista sea exactamente la de los comentarios `// -- N.` de `index.ts`, y prohíbe un dígito o numeral inglés pegado a "hooks". (c) resuelven solo las rutas **relativas al repo** que la skill cita con backticks; las absolutas de host (`/Users/dn/…`, `C:\Users\ehven\…`, `$HOME/.openclaw/…`) y el symlink `.claude/skills/verify` se excluyen con la razón escrita, porque la batería corre en `ubuntu-latest`. En el mismo PR, las cinco frases corregidas, incluida la tercera cadena de adversary (`index.ts:491`) que el mapa no lista. | Rojo primero pegado en `.saikit/scratch/V/tdd.md`: contra `origin/main` sin tocar, el test falla por las cinco. Verde después. Tres mutantes: cambiar una letra de un `blockReason` en `index.ts` deja rojo; agregar un guard numerado sin ponerlo en la lista deja rojo; poner una ruta `/Users/dn/` en la lista de (c) deja rojo en CI. `bash scripts/run-checks.sh` verde. | 13.1 | cc:TODO |

## GOAL (tarea 13.4, commit 2)
| 13.4 | `[lane:gate] [tdd:required]` **El driver prueba lo que dice, y alguien lo corre.** `drive-merge-guard.ts` gana los cuatro casos de la rama del allowlist (`implementer` pasa, `ingenieria` pasa, `verifier` bloqueado, sin `agentId` bloqueado), que hoy no se ejercen porque manda un solo `agentId: "main"` fijo. Y `scripts/tests/test-drive-merge-guard.sh` lo mete a la batería: crea el symlink con las cuatro líneas de `SKILL.md:130-138`, corre el driver, exige exit 0, y borra el enlace al terminar. Hoy nada lo corre. | Mutante con la sustitución escrita: reemplazar `lib.ts:214` por `const allowlisted = false;` deja el driver **verde hoy** y **rojo después**, en los casos `implementer pasa` e `ingenieria pasa`; la sustitución `= true` ya deja rojo hoy y por eso no sirve como mutante. Salida `DRIVE VERDE: 10 casos` pegada en el PR. El test pasa igual corriendo después de `node --test`, que borra el enlace. | 13.3 | cc:TODO |

## SCOPE (tabla de archivos del carril)
- PUEDE TOCAR: `docs/agent-skills/verify/**`, `scripts/tests/test-skill-verify.sh`, `scripts/tests/test-drive-merge-guard.sh`, `.saikit/scratch/V/**`.
- NO TOCA: `summa-gate/**`, `agents/**`, `Plans.md`, `docs/crons/**`, ni nada más. Si crees necesitar otro archivo, NO lo toques: repórtalo en tu contrato.

## CONTEXT (rutas absolutas)
- Worktree: /Users/dn/dev/wt-f13-V (rama fase13/verify, nacida de origin/main con Q1 dentro).
- Las marcas `<!-- candado: … -->` de 13.1 viven en agents/** y docs/agent-skills/**: tu trabajo se apoya en ellas pero NO las editas (fuera de tu tabla).
- El plugin verify: tablero-runbook (index.ts, role.test.ts) — tu test compara contra su comportamiento REAL registrando el plugin contra el host falso de role.test.ts.
- Runbook: docs/runbooks/autopilot-fase13.md (carriles, cola Q4); loop: docs/runbooks/loop-autopilot.md §3.

## ACCEPTANCE (DoD verbatim)
Las celdas de Verification de las dos filas, literal, en GOAL arriba. Rojo primero pegado en .saikit/scratch/V/tdd.md contra origin/main sin tocar (el test de 13.3 falla por las cinco frases); mutantes de cada fila corridos y pegados.

## VERIFY (comandos exactos)
- Commit 1: `bash scripts/tests/test-skill-verify.sh` (rojo primero por las cinco; verde después; mutantes: letra de un blockReason cambiada → rojo; guard numerado nuevo sin listar → rojo; ruta /Users/dn/ en la lista (c) → rojo).
- Commit 2: `bash scripts/tests/test-drive-merge-guard.sh` + `DRIVE VERDE: 10 casos` pegado en el PR (el driver se corre y su salida va en tdd.md/PR).
- Al final: `bash scripts/run-checks.sh` verde.

## TIMEBOX
6 horas desde ahora (las dos tareas).

## FORBIDDEN
- Archivos fuera de SCOPE; editar las marcas de 13.1; `--no-verify`; amend/rebase/force-push; push; PRs; `BRIEF*.md` no se commitea.

## REPORT (contrato)
Un commit por tarea: `feat(13.3): …` y `feat(13.4): …`. Rojos primeros y mutantes en `.saikit/scratch/V/tdd.md`. Al terminar, `.saikit/scratch/V/contrato.txt` (mkdir -p) con UNA línea: `LISTO <sha del último commit>` o `ATORADO <razón>`.
