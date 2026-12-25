# BRIEF-r3 — Corrección 13.2 (ronda 2): ventana del log, --test con D1/D2, y el «?» perdido (carril M)

Corrección sobre tu rama `fase13/vigia`, commit NUEVO `fix(13.2): …`. Hallazgos de la ronda de revisión del commit 13.2 verificados por el lead. (El hallazgo «n_call sin uso» de esa ronda YA quedó arreglado por tu r1 — no lo toques.)

## Hueco 1 (bloqueante): el mensaje manda leer `tail -80` pero buscar en TODO el log
`(PASO 1)` dice «tail -80» y `(PASO 3b)` dice «Buscar en TODO el log». Con una línea `SKILLS` seguida de 80 líneas, el tail la pierde (repro del lead: `{ echo "<linea SKILLS>"; seq 80; } | tail -80 | grep -c " SKILLS "` → 0): un cambio pendiente jamás se avisaría.
**Arreglo:** en `docs/cron-messages/verif-sync-repos.v2.txt` Y `docs/crons/verif-sync-repos.md`, hacer consistente la ventana: `(PASO 1)` debe leer suficiente cola para que la comparación del marcador D de `(PASO 3b)` siempre cubra desde la última línea SKILLS ya avisada (p. ej. `tail -400`, o el log entero si pesa poco — elige y decláralo en el PR). La regla de `(PASO 3b)` (posteriores al marcador D, si no hay marcador todas) no cambia.

## Hueco 2 (bloqueante): `APLICAR_VIGIA_SYNC.sh --test` no crea D1/D2
La compuerta de Q2 del runbook exige que tu `--test` cree dos jobs one-shot distintos (`vigia-sync-prueba-D1` con el log de prueba que trae la línea SKILLS de `verifier`, y `vigia-sync-prueba-D2` sin ella), los corra (`cron run --wait --wait-timeout 10m`), deje evidencia `.runs.json` en `.saikit/scratch/M/` y los borre (`cron rm` de cada uno). Hoy `--test` solo fabrica el post.json. (Mira el §4 de `APLICAR_VERIF_20H.sh`, el modelo.)
**Arreglo:** implementa ese modo (con `LOG=` apuntando a `C:\Users\ehven\.openclaw-state\vigia-sync-prueba\sync-repos.log` y `--tools exec` en las copias). El modo seco de validación local puede quedar como sub-paso, pero el `--test` completo debe poder correrse en Q2 tal cual la compuerta lo escribe. No lo EJECUTES contra el gateway ahora: eso corre en la compuerta de Q2; tú entrega el script probado en seco (sintaxis + recorrido declarado) y declara que falta la corrida real.

## Hueco 3 (no bloqueante, va en el mismo commit): el «?» perdido del mensaje C
El v1 decía «Lo reviso ahora? Responde SI y lo veo.» y el v2 perdió el signo: restáuralo (comparación contra el `.pre.json` del v1 si lo necesitas).

## VERIFY (antes de reportar)
1. Repro del hueco 1 (línea SKILLS + 80/400 líneas) ya no se pierde con la ventana nueva — pégalo.
2. `bash scripts/tests/test-crons-dos-copias.sh` verde (el apareo md↔txt sigue calzando con los textos nuevos).
3. `bash scripts/tests/test-sync-avisa-skills.sh` verde; `bash scripts/run-checks.sh` verde.
4. `bash docs/cron-messages/APLICAR_VIGIA_SYNC.sh --test` (modo seco) sale 0 y muestra el recorrido D1/D2 que ejecutará.
5. Todo pegado en `.saikit/scratch/M/tdd.md` (sección «r3»).

## REPORT
Commit nuevo `fix(13.2): ventana del log consistente, --test con D1/D2 y el ? de C`. Reescribe `.saikit/scratch/M/contrato.txt` con UNA línea: `LISTO <sha del head>` o `ATORADO <razón>`.
