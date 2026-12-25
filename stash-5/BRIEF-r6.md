# BRIEF-r6 — Corrección 13.2 (ronda 5): dos angostos finales del bloque de prueba (carril M)

Commit NUEVO `fix(13.2): …`. Dos bloqueantes confirmados por el lead + un no-bloqueante.

## Hueco 1: la prueba de la franja de silencio no discrimina el guard
`test-aplicar-vigia-sync-prueba.sh` solo hace `grep -q 'en_franja_silencio_cdmx' docs/cron-messages/APLICAR_VIGIA_SYNC.sh` — con el guard anulado en el aplicador (`if false; then`) la prueba sigue TODO VERDE.
**Arreglo:** prueba conductual: corre el aplicador con `VIGIA_SYNC_EJECUTAR=1` simulado dentro de la franja (mockea la hora o la función de forma hermética en una copia bajo scratch) y exige exit != 0 con el mensaje de franja; fuera de la franja (mock de hora diurna) el mismo camino no dispara el bloqueo. El grep puede quedarse como ancla adicional, no como prueba.

## Hueco 2: `_RE_CONTRATO_D1` con DOTALL acepta el contrato partido entre líneas
Repro confirmado: summary `"VIGIA SYNC SKILLS agentes=verifier\ntexto n=1 skill.md"` pasa `assert-d1` con exit 0, aunque la línea contractual completa no existe.
**Arreglo:** el contrato D1 debe ser UNA línea: quita DOTALL para esa parte (o compara por líneas: existe una línea que matchea `VIGIA SYNC SKILLS agentes=<agente> n=<n>` y en la MISMA línea (o las citadas) los archivos). El fixture partido debe dar exit 1.

## No-bloqueante (mismo commit): `jobs=d.get("jobs") or d`
`{"jobs":[]}` (lista vacía válida) cae al dict raíz y devuelve `unknown`: el cleanup aborta en falso al borrar el último job. Distingue «clave jobs presente (aunque vacía)» de «no trae jobs».

## VERIFY
1. Repro del hueco 2 (fixture partido) → exit 1.
2. Guard anulado en una copia → la prueba de franja sale ROJA; copia intacta → VERDE.
3. `{"jobs":[]}` → «no listado» limpio, no unknown.
4. Los seis casos de aserciones de r5 siguen como están (3 repros en 1, 3 legítimos en 0).
5. `bash scripts/tests/test-crons-dos-copias.sh`, `test-sync-avisa-skills.sh`, `test-aplicar-vigia-sync-prueba.sh`, `bash scripts/run-checks.sh` verdes. Pegado en tdd.md («r6»).

## REPORT
Commit nuevo `fix(13.2): franja conductual, contrato en una linea y jobs vacios`. Reescribe `.saikit/scratch/M/contrato.txt` con UNA línea: `LISTO <sha del head>` o `ATORADO <razón>`.
