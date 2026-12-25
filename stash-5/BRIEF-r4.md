# BRIEF-r4 — Corrección 13.2 (ronda 3): el bloque D1/D2 del aplicador tiene que hacer su trabajo (carril M)

Corrección sobre tu rama, commit NUEVO `fix(13.2): …`. Tres hallazgos de la ronda de los arreglos, verificados por el lead leyendo `APLICAR_VIGIA_SYNC.sh` (100-155). Sigue SIN ejecutarse contra el gateway: entrega el script corregido y probado en seco.

## Hueco 1: D1 y D2 leen el mismo fixture
`ejecutar_pruebas_d1_d2` solo IMPRIME «NOTA Q2: antes de D2, reescribir el mismo archivo SIN la línea SKILLS» — el script nunca escribe `$LOG_PRUEBA`. Corrido tal cual en Q2, D2 ve la misma línea SKILLS que D1 y la prueba no prueba nada.
**Arreglo:** el script ESCRIBE él mismo el log de prueba en el gateway (la ruta exacta `C:\Users\ehven\.openclaw-state\vigia-sync-prueba\sync-repos.log`, por exec del CLI — es la única ruta que la preaprobación permite): antes de D1, la cola + `$SKILLS_LINE`; antes de D2, la misma cola SIN esa línea. Las NOTAs pueden quedar como documentación, pero la escritura la hace el script.

## Hueco 2: sin aserciones de resultado
Después de `cron run`/`cron runs` solo imprime status/summary y sigue: aunque D1 no nombre a `verifier` ni sus archivos, o D2 avise algo, el script sale 0.
**Arreglo:** exigir el resultado de la DoD y fallar si no calza: D1 debe terminar con el aviso que nombra a `verifier` y sus archivos (y solo con exec no puede mandar Telegram — verifícalo del summary/run); D2 debe terminar SIN nada que avisar por D. Cualquier otra cosa → exit != 0 con el diagnóstico pegado.

## Hueco 3: `cron rm` fallado tratado como éxito
`$OC cron rm "$TID" >/dev/null 2>&1 && echo OK || echo "FALLO: borrar a mano"` — el script termina 0 aunque el job quede vivo.
**Arreglo:** un `cron rm` fallado debe dejar exit != 0 (e imprimir el id para el borrado manual del lead, como la fila de atores manda), y verificar con `cron list` que no quedó listado antes de declarar el cleanup.

## VERIFY (en seco, sin gateway)
1. `bash scripts/tests/test-crons-dos-copias.sh` y `test-sync-avisa-skills.sh` verdes.
2. Un test nuevo (o extensión) que ejercite la LÓGICA nueva en seco — p. ej. extrayendo la función de aserción y corriéndola contra los DOS fixtures (runs.json con aviso de verifier → PASS; runs.json vacío para D1 → FAIL; runs.json con aviso en D2 → FAIL; rm fallido simulado → FAIL). Rojo primero si invierte alguna aserción.
3. `bash scripts/run-checks.sh` verde.
4. Pegado en `.saikit/scratch/M/tdd.md` (sección «r4»).

## REPORT
Commit nuevo `fix(13.2): D1/D2 escriben su fixture, aserciones de resultado y rm verificado`. Reescribe `.saikit/scratch/M/contrato.txt` con UNA línea: `LISTO <sha del head>` o `ATORADO <razón>`.
