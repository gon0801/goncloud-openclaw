# BRIEF-r2 — Corrección 13.1 (ronda 2): el regex de ruta literal sigue corto y falta la prueba de regresión (carril R)

Corrección a tu fix `19d478d`, misma rama, commit NUEVO `fix(13.1): …`. Hallazgos de la ronda 2 (codex) verificados por el lead.

## Hueco 1: el regex admite solo `agents/...` con comillas dobles
Reproducción del lead (confirmada): con DOS tests temporales presentes —
- `grep -qF 'A phase is closed only when a command says so' ./agents/main/agent/workshop-skills/agent-dispatch/SKILL.md || exit 1` (con `./` delante)
- `grep -qF 'A phase is closed only when a command says so' 'agents/main/agent/workshop-skills/agent-dispatch/SKILL.md' || exit 1` (ruta con comillas simples)
— `bash scripts/tests/test-candados-declarados.sh` sale VERDE sin exigir las marcas. El parser no ve `./agents/...` ni `'agents/...'`.
**Arreglo:** la ruta admitida debe aceptar prefijo `./` opcional y comillas simples o dobles (y la forma sin comillas que ya funcione). Los tres estilos deben exigir marca.

## Hueco 2: el arreglo quedó sin prueba de regresión permanente
El repro de la ronda 1 (test temporal) se borró y no quedó ningún caso automatizado: si el parser se rompe de nuevo, nada lo atrapa. Regla innegociable del repo: el arreglo no existe hasta que la prueba lo atrape.
**Arreglo:** dentro del propio `test-candados-declarados.sh`, un caso de auto-prueba que genere UN ancla sintética de cada estilo (literal con `./`, comillas simples, comillas dobles — p. ej. contra un archivo temporal bajo `.saikit/scratch/R/` o alimentando el parser directamente), exija que el parser la detecte, y lo haga SIN dejar archivos temporales commiteables. Ese caso debe ponerse ROJO si se revierte tu arreglo del regex.

## VERIFY (antes de reportar)
1. Tests temporales de los TRES estilos (el de la ronda 1 + `./` + comillas simples) presentes → ROJO exigiendo marcas.
2. Con sus marcas (o borrados los temporales) → VERDE.
3. La auto-prueba de regresión muere si se rompe el regex (mútalo tú, pégalo, restauralo).
4. `bash scripts/run-checks.sh` verde.
5. Pega todo en `.saikit/scratch/R/tdd.md` (sección «r2»).

## REPORT
Commit nuevo `fix(13.1): tres estilos de ruta literal y auto-prueba de regresion`. Reescribe `.saikit/scratch/R/contrato.txt` con UNA línea: `LISTO <sha del head>` o `ATORADO <razón>`.
