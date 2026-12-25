# BRIEF-r2 — Corrección 13.4 (ronda 2): endurecer la restauración y probarla (carril V)

Commit NUEVO `fix(13.4): …`. Tres hallazgos de la ronda de arreglos (codex).

## Hueco 1: el trap se arma DESPUÉS de mover el enlace original
Si el `ln` de reposición falla, el original queda perdido en /tmp. Arma el trap ANTES de tocar el enlace, y que el trap restaure (así cualquier fallo posterior, incluso de arranque, devuelve el estado original).

## Hueco 2: la restauración ignora fallos
`restaurar_enlace` no comprueba el `mv` de vuelta y hay un `|| true` final que puede reportar exit 0 con el enlace perdido. Verifica el retorno de CADA restauración; si no se puede restaurar, exit != 0 con el diagnóstico y la ruta del respaldo (para recuperación manual), nunca silencio.

## Hueco 3: sin prueba automatizada de la preservación
Regla innegociable del repo: el arreglo no existe hasta que la prueba lo atrape. Agrega al propio test (o a un hermano) un caso que: crea un enlace preexistente, corre el flujo, y afirma `test -L` + apunta al mismo destino; con los traps revertidos al `rm -f` anterior (mútalo tú para probar que discrimina), ese caso debe ponerse ROJO. Pega ambas corridas.

## VERIFY
1. Repros de la ronda (ln/mv saboteados vía PATH con wrappers que fallan) → el test termina con el enlace restaurado o exit != 0 con diagnóstico, nunca verde con pérdida.
2. El caso nuevo de preservación muere con los traps revertidos.
3. `test-skill-verify.sh`, `test-drive-merge-guard.sh` y `bash scripts/run-checks.sh` verdes.
4. Pegado en tdd.md («r2»).

## REPORT
Commit `fix(13.4): restauracion blindada y probada`. Contrato: `LISTO <sha>` o `ATORADO <razón>`.
