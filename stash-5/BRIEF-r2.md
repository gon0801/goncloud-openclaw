# BRIEF-r2 — Corrección 13.5: el test de dos copias tiene dos huecos (carril M)

Corrección al commit `f4ee957` (13.5), misma rama `fase13/vigia`, commit NUEVO `fix(13.5): …`. Hallazgos de la cruzada (codex) verificados por el lead con reproducción.

## Hueco 1 (bloqueante): los mutantes no ejercen el chequeo real
`scripts/tests/test-crons-dos-copias.sh`: la sección de mutantes (la que imprime «ok (3): mutante de una palabra deja rojo») duplica la lógica de comparación en vez de correr el camino real del chequeo (1). Reproducción del lead: en una copia dentro de `scripts/tests/`, reemplazar la comparación `[ "$got" = "$want" ] || fail "(1) …"` (las dos líneas) por `:` — el test TERMINA EN VERDE y hasta imprime «ok (3)». O sea: si alguien rompe el chequeo (1) mismo, ningún mutante lo nota — la prueba no discrimina su propia regresión.
**Arreglo:** que los mutantes corran el CHEQUEO REAL (refactor: el chequeo (1) como función, y los mutantes la invocan sobre fixtures mutados), de modo que con la comparación anulada el test salga ROJO (el mutante que debía morir no muere ⇒ rojo).

## Hueco 2 (bloqueante): el «id vivo» acepta cualquier uuid del documento
La línea `grep -qE '<regex uuid>' "$md"` acepta CUALQUIER uuid presente en el `.md`. Reproducción del lead: borrar la línea `Id vivo: …` completa de `docs/crons/verif-digest-20h.md` — el test sigue VERDE (encuentra el uuid del job dentro del cuerpo del mensaje) e imprime «(fence=txt, id vivo, …)». La DoD exige que el `.md` «gana su id vivo»: la LÍNEA es el contrato.
**Arreglo:** exigir la línea con su prefacio literal (p. ej. `grep -qE '^Id vivo: `?[0-9a-f]{8}-…' "$md"`): sin la línea `Id vivo:` el test debe salir ROJO. (Sigue sin comparar contra el gateway: eso no cambia.)

## VERIFY (antes de reportar)
1. Repro 1 del lead: copia del test con la comparación (1) anulada → esa corrida debe dar ROJO (fallar), no verde.
2. Repro 2: borrar `Id vivo:` del `.md` (temporal) → ROJO nombrando el id vivo; restaurado → verde.
3. Mutantes originales de la DoD siguen muriendo: palabra cambiada en el `.txt` → rojo; `.txt` nuevo sin `.md` → rojo.
4. `bash scripts/tests/test-sync-avisa-skills.sh` sigue verde; `bash scripts/run-checks.sh` verde.
5. Pega las corridas en `.saikit/scratch/M/tdd.md` (sección «r2»).

## REPORT
Commit nuevo `fix(13.5): el chequeo (1) es el que mutan y el id vivo exige su linea`. Al terminar, reescribe `.saikit/scratch/M/contrato.txt` con UNA línea: `LISTO <sha del head>` o `ATORADO <razón>`.
