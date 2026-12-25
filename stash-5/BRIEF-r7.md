# BRIEF-r7 — Compuerta de Q2: el aplicador REAL contra el gateway (carril M)

Esta no es una corrección de código: es la ejecución de la compuerta de merge de Q2, que el runbook asigna al implementador. Todo desde /Users/dn/dev/wt-f13-M. Preaprobado por la tabla del runbook: edit SOLO del vigía `2d763be5`, one-shots SOLO D1/D2 con `--tools exec` y su `cron rm`, escritura SOLO del log de prueba.

## Cuando correrlo
Ventanas cerradas del modelo (APLICAR_VERIF_20H.sh:7): 12:55-13:35Z, 16:55-17:25Z, 01:55-02:25Z. Ahora mismo estamos a punto de entrar en la de 01:55Z: ESPERA con un sleep hasta que `date -u +%H:%M` sea ≥ 02:26Z, y recién entonces empieza. El flujo completo debe quedar fuera de las tres franjas.

## El flujo (en orden, pegando salidas a .saikit/scratch/M/tdd.md sección «Q2»)
1. `bash docs/cron-messages/APLICAR_VIGIA_SYNC.sh` (sin --test): add-or-update del vigía `2d763be5` con el mensaje v2. El script respalda `.pre.json` y lee de vuelta `.post.json` en `docs/cron-messages/backup/2d763be5-*`. Verifica: `payload.message` del `.post.json` IDÉNTICO byte a byte a `docs/cron-messages/verif-sync-repos.v2.txt`, y `agentId`, `schedule`, `toolsAllow`, `enabled` INTACTOS respecto al `.pre.json` (el bookkeeping —configRevision, nextRunAtMs, sellos— cambia con cualquier edit y NO se compara). Si algo difiere: NO commitees, reporta ATORADO.
2. `VIGIA_SYNC_EJECUTAR=1 bash docs/cron-messages/APLICAR_VIGIA_SYNC.sh --test`: arma el log de prueba en el gateway (`C:\Users\ehven\.openclaw-state\vigia-sync-prueba\sync-repos.log` = cola real + la línea SKILLS del `43097da`), crea D1, la corre (`cron run --wait --wait-timeout 10m`), aserta (`assert-d1`: nombra verifier + sus archivos), reescribe el log SIN la línea, crea D2, corre, aserta (`assert-d2`: callado en D), `cron rm` de cada una verificado con `cron list`. Evidencia `.runs.json` en `.saikit/scratch/M/`. Un run que un agente tarde: el tope es el que trae el script.
3. Re-lectura fresca: `~/.openclaw/bin/openclaw cron get 2d763be5-6390-4ccf-a3a4-621c91c41e94 --json` → el `payload.message` sigue idéntico al `.post.json`.
4. Commitea los `.pre.json`/`.post.json` nuevos (y nada más: los .runs.json se quedan en scratch sin commitear). Mensaje: `chore(13.2): respaldo pre/post del vigia v2 aplicado`.
5. Contrato: `.saikit/scratch/M/contrato.txt` con UNA línea: `LISTO <sha del head>` o `ATORADO <razón en una línea>`.

## Si algo se rompe a mitad
- Un one-shot que sobrevivió a su `cron rm`: bórralo tú (`cron rm <id>`) y decláralo en el contrato.
- Si el gateway no responde: reintenta cada 30 min escribiendo el intento en tdd.md; a los 60 min reporta ATORADO.
- Reversa lista (no la corras salvo divergencia): `cron edit` con el `.pre.json`.
