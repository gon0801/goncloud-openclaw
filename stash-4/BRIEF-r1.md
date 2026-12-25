# BRIEF-r1 — Corrección 13.1: el parser no ve anclas con ruta literal (carril R)

Corrección a tu commit `abb695e`, misma rama `fase13/marcas`, commit NUEVO `fix(13.1): …` (sin amend). Hallazgo de la cruzada (codex) verificado por el lead.

## Defecto (reproducción del lead, confirmada)
`scripts/tests/test-candados-declarados.sh` no reconoce como ancla un test que afirma una frase con la ruta del archivo INLINE. Repro exacto:
1. Crea `scripts/tests/test-tmp-repro-r1.sh` con el contenido:
   `#!/usr/bin/env bash`
   `grep -qF 'A phase is closed only when a command says so' agents/main/agent/workshop-skills/agent-dispatch/SKILL.md || exit 1`
2. Corre `bash scripts/tests/test-candados-declarados.sh` → sale 0 con «TODO VERDE (100 frases, 57 marcas)»: el test nuevo NO aparece, la frase anclada NO exige su marca. La ida tiene un punto ciego y la DoD dice que la lista sale de recorrer TODOS los tests.

## Arreglo pedido
- Que la extracción de anclas reconozca TAMBIÉN la forma `grep [-qF…]* '<frase>' <ruta-al-archivo>` (frase primero, ruta literal después, en la misma línea), ademas de las formas que ya reconoces. Con el test temporal presente, la frase debe exigir su marca (sale ROJO pidiéndola); con su marca puesta, VERDE; borrado el test temporal, VERDE como hoy.
- No relajes nada más: la vuelta sigue igual.

## VERIFY (antes de reportar)
1. Repro del lead arriba → ROJO exigiendo la marca de la frase nueva.
2. Con la marca agregada junto a la frase → esa parte verde.
3. Sin el test temporal → TODO VERDE (100 frases o las que cuenten, 57 marcas o las que correspondan).
4. `bash scripts/run-checks.sh` verde (la excepción flaky conocida de test-tmux-activity-watch, fila 9.13, se declara si aparece).
5. Pega las corridas en `.saikit/scratch/R/tdd.md` (sección «r1»).

## REPORT
Commit nuevo `fix(13.1): el parser ve anclas con ruta literal`. Al terminar, reescribe `.saikit/scratch/R/contrato.txt` (mkdir -p si hace falta) con UNA línea: `LISTO <sha del head>` o `ATORADO <razón>`.
