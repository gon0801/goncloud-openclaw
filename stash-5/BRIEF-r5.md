# BRIEF-r5 — Corrección 13.2 (ronda 4): el módulo de aserciones deja pasar demasiado (carril M)

Corrección sobre tu rama, commit NUEVO `fix(13.2): …`. Tres bloqueantes de la ronda anterior, repros confirmados por el lead, más un no-bloqueante que va en el mismo commit.

## Hueco 1: `assert-d1` acepta una corrida FALLIDA
Repro confirmado: `python3 scripts/tests/vigia_sync_prueba_assert.py assert-d1 <(printf '%s' '{"entries":[{"status":"error","completionStatus":"failed","error":"verifier no pudo leer cron-payload-verify/SKILL.md"}]}')` → sale 0 con ASSERT_OK. Un run que murió no es un aviso.
**Arreglo:** exigir run exitoso (`status` ok / `completionStatus` no failed) Y la línea de contrato del aviso (`VIGIA SYNC SKILLS agentes=verifier` con `n=` y los archivos) antes del ASSERT_OK; cualquier otra cosa → exit 1.

## Hueco 2: `assert-d2` acepta evidencia vacía
Repro confirmado: `assert-d2 <(printf '%s' '{}')` → 0. Sin entradas no hay prueba de que D2 corrió y estuvo callado.
**Arreglo:** exigir al menos una entrada con run exitoso y SIN la línea `VIGIA SYNC SKILLS` (ni `DIFERIDO_D` fuera de la franja); `{}` o run fallido → exit 1.

## Hueco 3: la verificación del rm es fail-open
Si `cron list --json` falla (red, JSON roto, auth), `cron_aun_listado` devuelve no-cero y el script lo toma como «no listado»: cleanup «verificado» sin verificar.
**Arreglo:** distinguir «no está en la lista» de «no pude leer la lista»: un `cron list` que falla → exit 1 con `UNKNOWN` (decláralo: el lead decide a mano), nunca éxito.

## No-bloqueante (mismo commit): franja de silencio
Entre 23:00 y 08:00 CDMX el propio mensaje difiere el aviso (`DIFERIDO_D`), así que D1 fallaría sin que nada esté roto. `VIGIA_SYNC_EJECUTAR=1 --test` debe rehusarse (exit 1) dentro de esa franja con un mensaje que diga que se reintente fuera de ella.

## VERIFY (antes de reportar)
1. Los TRES repros de arriba ahora salen 1 con diagnósticos propios.
2. Los cuatro casos legítimos siguen en 0 (d1-ok con línea de contrato, d2-ok callado, rm ok verificado, rm fallido).
3. `bash scripts/tests/test-crons-dos-copias.sh`, `test-sync-avisa-skills.sh` y `bash scripts/run-checks.sh` verdes.
4. Pegado en `.saikit/scratch/M/tdd.md` (sección «r5»).

## REPORT
Commit nuevo `fix(13.2): aserciones estrictas (run ok, contrato, lista legible) y franja de silencio`. Reescribe `.saikit/scratch/M/contrato.txt` con UNA línea: `LISTO <sha del head>` o `ATORADO <razón>`.
