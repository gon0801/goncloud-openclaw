# Activación de resúmenes de envíos Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Conectar el prototipo transaccional con fuentes y canales reales, validar sin envíos y activar los tres cortes con recibos por destinatario.

**Architecture:** Adaptadores estrechos alrededor de las rutinas existentes alimentan `SourceReport`; el núcleo ya mergeado conserva elegibilidad, cobertura, planes, intentos y cierre. Canales reales implementan la misma interfaz `send`/`locate` que los transportes falsos, mientras la vista previa en vivo usa un transporte prohibido que no puede enviar.

**Tech Stack:** Python de biblioteca estándar, SQLite, `openclaw` CLI, navegador `--browser-profile claw`, API existente de Mercado Libre, helpers instalados de Gmail/Telegram/fotos.

**Spec:** `docs/superpowers/specs/2026-11-19-resumen-envios-activacion-design.md`

## Global Constraints

- No instalar dependencias: usar Python estándar y las rutinas ya instaladas.
- Las plataformas son la única autoridad de elegibilidad, plazos, estados y acciones. Odoo solo aporta equivalencia SKU.
- No leer ni publicar credenciales, tokens, chat IDs ni datos personales en el PR o en la salida de pruebas.
- Los seis trabajos antiguos permanecen en `enabled=0`. No reactivar sus prompts.
- No hay envíos reales durante implementación ni vistas previas. La ejecución activa solo ocurre después de validar fuentes, historial, vistas previas y despliegue.
- Un solo último repaso, inicialmente a las 09:00 de `America/Vancouver`. No cambiarlo a 11:00 sin medición real.
- Correo a operación según reglas, resúmenes a David e Isabel y fotos a David, Isabel y Jorge. Revisión incompleta a David e Isabel, sin correo.
- Libro y bloqueos fuera del clon en `~/.openclaw-state/resumen-envios/`. No truncar `envios-del-dia`, `faseC_marcas`, `personalizadas-sent.json` ni `openclaw.sqlite`.
- El retorno es pausar los cinco trabajos nuevos, mantener los seis antiguos pausados y conservar todos los registros.

---

## File Structure

- `scripts/resumen_envios/live_sources.py`: recolección y normalización de fuentes reales.
- `scripts/resumen_envios/live_sku.py`: equivalencias SKU, sin influir en elegibilidad.
- `scripts/resumen_envios/live_channels.py`: transporte real por destinatario y conciliación.
- `scripts/resumen_envios/live_history.py`: clasificación e importación de evidencia histórica.
- `scripts/resumen_envios/cli.py`: modos `preview-live` y `run-live`.
- `scripts/tests/resumen_envios_live_sources.py`: contratos de fuentes con respuestas ficticias.
- `scripts/tests/resumen_envios_live_channels.py`: contratos de canales con ejecutores guionizados.
- `scripts/tests/resumen_envios_live_history.py`: contratos de historia y vista previa sin transporte.
- `scripts/tests/test-resumen-envios-live.sh`: entrypoint de esas pruebas.
- `docs/evidence/resumen-envios-activacion-preview.json`: salida real redactada y comparaciones.

### Task 1: Fuentes reales normalizadas

**Files:**
- Create: `scripts/resumen_envios/live_sources.py`
- Create: `scripts/tests/resumen_envios_live_sources.py`
- Create: `scripts/tests/fixtures/resumen-envios/live/sources.json`

**Interfaces:**
- Consumes: `SourceReport.from_dict`, `CheckResult`, `OrderObservation` y los seis `SOURCE_KEYS` de `domain.py`.
- Produces: `LiveSourceCollector.collect(source_key: str, cut_at: datetime) -> SourceReport`, `normalize_orders(source_key: str, rows: list[dict]) -> tuple[OrderObservation, ...]`, `normalize_chats(value: str) -> list[int]`.

- [ ] **Step 1: Write the failing tests**

```python
CUT_AT = datetime.fromisoformat("2026-11-18T18:30:00-07:00")

def test_easy_requires_generated_guides():
    collector = LiveSourceCollector(runner=ScriptedRunner("sources.json"))
    report = collector.collect("amazon_mx_easy", CUT_AT)
    assert report.key == "amazon_mx_easy"
    assert {check.name for check in report.checks} == {"unshipped", "pending", "guides"}

def test_ml_actions_have_visible_id_and_internal_identity():
    pack = collector.collect("ml_pack", CUT_AT)
    confirm = collector.collect("ml_confirm", CUT_AT)
    assert pack.orders[0].visible_id == "PANEL-PACK"
    assert pack.orders[0].key.native_id != pack.orders[0].visible_id
    assert confirm.orders[0].action == "confirm"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest scripts.tests.resumen_envios_live_sources -v`
Expected: FAIL with `ModuleNotFoundError: scripts.resumen_envios.live_sources`.

- [ ] **Step 3: Implement the source boundary**

Implement `LiveSourceCollector` with `subprocess.run(argv, capture_output=True, text=True, timeout=60)` around the existing read-only collectors. Use one serialized browser owner for Amazon/Flex. Map raw rows to `OrderObservation` with native IDs, visible IDs, platform deadline/timezone, per-line IDs, SKU, quantity and customization. Missing deadline, quantity, pagination, panel count or required view produces checks with `ok=False`; never substitutes the cut date.

`normalize_chats` rejects empty selections and anything outside `{1,2}` while accepting optional whitespace:

```python
def normalize_chats(value):
    selected = sorted({int(part.strip()) for part in value.split(",") if part.strip()})
    if not selected or any(chat not in {1, 2} for chat in selected):
        raise ValueError("TG_SOLO_CHATS debe contener 1, 2 o 1,2")
    return selected
```

- [ ] **Step 4: Run source tests and the existing suite**

Run: `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest scripts.tests.resumen_envios_live_sources -v && bash scripts/tests/test-resumen-envios.sh`
Expected: new source tests PASS and the existing 29 tests plus three previews PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/resumen_envios/live_sources.py scripts/tests/resumen_envios_live_sources.py scripts/tests/fixtures/resumen-envios/live/sources.json
git commit -m "feat(resumen-envios): adaptar fuentes reales"
```

### Task 2: Canales reales y equivalencia SKU

**Files:**
- Create: `scripts/resumen_envios/live_channels.py`
- Create: `scripts/resumen_envios/live_sku.py`
- Create: `scripts/tests/resumen_envios_live_channels.py`
- Create: `scripts/tests/test-resumen-envios-live.sh`

**Interfaces:**
- Consumes: `TransportOutcome` and the unit/attempt dictionaries used by `DeliveryRunner`.
- Produces: `LiveTransport.send(unit, attempt) -> TransportOutcome`, `LiveTransport.locate(unit, attempt) -> TransportOutcome`, `SkuLookup.equivalent(platform: str, sku: str) -> str | None`.

- [ ] **Step 1: Write the failing tests**

```python
TELEGRAM_UNIT = {"id": "unit-1", "channel": "telegram", "recipient": "isabel", "kind": "summary", "ordinal": 1, "content": "B", "members": ["B"]}
ATTEMPT = {"id": "attempt-1", "unit_id": "unit-1", "worker_id": "worker-1"}
PHOTO_UNIT = {"id": "unit-photo", "channel": "telegram", "recipient": "jorge", "kind": "photo", "ordinal": 1, "content": "preview-L2", "members": ["photo-L2"]}
PHOTO_ATTEMPT = {"id": "attempt-photo", "unit_id": "unit-photo", "worker_id": "worker-1"}

def test_telegram_requires_recipient_and_message_id():
    runner = ScriptedRunner("channels.json")
    transport = LiveTransport(runner=runner)
    outcome = transport.send(TELEGRAM_UNIT, ATTEMPT)
    assert outcome.outcome == "accepted"
    assert outcome.receipt == "message-1"
    assert runner.calls[0]["recipient"] == "isabel"

def test_uncertain_result_is_not_acceptance():
    runner = ScriptedRunner("lost-response.json")
    outcome = LiveTransport(runner=runner).send(TELEGRAM_UNIT, ATTEMPT)
    assert outcome.outcome == "unknown"

def test_photo_uses_line_not_only_order():
    outcome = transport.send(PHOTO_UNIT, PHOTO_ATTEMPT)
    assert runner.calls[-1]["line_id"] == "L2"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest scripts.tests.resumen_envios_live_channels -v`
Expected: FAIL with `ModuleNotFoundError: scripts.resumen_envios.live_channels`.

- [ ] **Step 3: Implement channels and SKU lookup**

Implement `LiveTransport` with one recipient per call and no fallback to broadcasting. Telegram uses normalized chat selection from Task 1 and accepts only `ok:true` with `message_id`. Gmail verifies no matching draft plus exact subject/recipient in Sent. Photos pass native line ID and preview to the installed helper. Network exceptions and lost results return `TransportOutcome("unknown", error="respuesta_perdida")`; explicit pre-send validation failures return `rejected`.

`SkuLookup.equivalent` runs read-only queries only for mapping and returns `None` when no mapping is confirmed. It never calls `decide_order` or changes `SourceReport`.

`locate` distinguishes exact receipt, authoritative absence and unknown. Telegram without reliable lookup remains unknown; Gmail uses Sent/drafts evidence.

- [ ] **Step 4: Run channel and existing tests**

Run: `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest scripts.tests.resumen_envios_live_channels -v && bash scripts/tests/test-resumen-envios.sh`
Expected: channel tests PASS; existing suite remains green.

- [ ] **Step 5: Commit**

```bash
git add scripts/resumen_envios/live_channels.py scripts/resumen_envios/live_sku.py scripts/tests/resumen_envios_live_channels.py scripts/tests/test-resumen-envios-live.sh
git commit -m "feat(resumen-envios): adaptar canales reales"
```

### Task 3: Historial y modos de ejecución

**Files:**
- Create: `scripts/resumen_envios/live_history.py`
- Create: `scripts/tests/resumen_envios_live_history.py`
- Modify: `scripts/resumen_envios/cli.py`

**Interfaces:**
- Consumes: `Store.import_notice`, `Store.watermark`, `CutService.advance_cut`, `LiveSourceCollector`, `LiveTransport`. `cut` contains `kind`, `local_date` and `scheduled_at`.
- Produces: `classify_history_entry(raw: dict) -> HistoricalAssertion` with fields `confidence`, `subject`, `channel`, `recipient` and `receipt`; `preview_live(cut, state_dir) -> dict`; `run_live(cut, state_dir) -> dict`. Test helper `preview_service_with_forbidden_transport()` returns that service with a temporary `state_dir`.

- [ ] **Step 1: Write the failing tests**

```python
def test_history_without_exact_dimensions_stays_ambiguous():
    assertion = classify_history_entry({"id": "A", "channel": "telegram"})
    assert assertion.confidence == "AMBIGUOUS"

def test_live_preview_cannot_send():
    service = preview_service_with_forbidden_transport()
    result = preview_live(CUT, service.state_dir)
    assert result["outbox"] == []
    assert result["view"]["units"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest scripts.tests.resumen_envios_live_history -v`
Expected: FAIL with `ModuleNotFoundError: scripts.resumen_envios.live_history`.

- [ ] **Step 3: Implement history and explicit live modes**

`classify_history_entry` returns `CONFIRMED_EXACT` only when native subject, channel, recipient and provider receipt are all present and line identity is unambiguous. Every other shape returns `AMBIGUOUS`, `CONTRADICTORY` or `UNREADABLE` without opening delivery.

`preview_live` collects real reports, calls `advance_cut(cut.kind, cut.local_date, cut.scheduled_at, reports, deliver=False)` and serializes the view with `outbox: []`. Its transport is `ForbiddenTransport`, whose `send` raises `AssertionError` if called.

`run_live` composes `LiveTransport` and `CutService`, then performs recovery, planning, delivery and close using state under `~/.openclaw-state/resumen-envios/`. Set the watermark only after the first live preview has continuous evidence in the new ledger.

- [ ] **Step 4: Run history and full dry-run tests**

Run: `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest scripts.tests.resumen_envios_live_history -v && bash scripts/tests/test-resumen-envios.sh && bash scripts/tests/test-resumen-envios-live.sh`
Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/resumen_envios/live_history.py scripts/tests/resumen_envios_live_history.py scripts/resumen_envios/cli.py
git commit -m "feat(resumen-envios): separar vista previa y ejecución activa"
```

### Task 4: Validación real sin envíos

**Files:**
- Create: `docs/evidence/resumen-envios-activacion-preview.json`
- Modify: `docs/evidence/resumen-envios-verificacion.json`

**Interfaces:**
- Consumes: `preview_live`, `LiveSourceCollector`, `LiveTransport` only to define it, never to invoke it.

- [ ] **Step 1: Verify legacy jobs and capture live previews**

Run on the Mac mini, without email, Telegram, photos or order writes:

```bash
cd /Users/gon/dev/goncloud-openclaw
RESUMEN_ENVIOS_LIVE_READONLY=1 python3 -m scripts.resumen_envios.cli preview-live principal --state-dir /Users/gon/.openclaw-state/resumen-envios/previews/principal
RESUMEN_ENVIOS_LIVE_READONLY=1 python3 -m scripts.resumen_envios.cli preview-live temprano --state-dir /Users/gon/.openclaw-state/resumen-envios/previews/temprano
RESUMEN_ENVIOS_LIVE_READONLY=1 python3 -m scripts.resumen_envios.cli preview-live ultimo --state-dir /Users/gon/.openclaw-state/resumen-envios/previews/ultimo
```

Expected: all six sources have explicit status. Every visible panel count is reconciled or marked incomplete. Partial output says `Resumen parcial`; incomplete output never says `sin pedidos`.

- [ ] **Step 2: Compare against platform truth**

For each included order, record native ID hash, visible ID, deadline, action and source evidence. For each excluded sample (cancelled, shipped, delivered-to-carrier), record the exclusion reason. Do not copy client names, full order IDs, tokens or chat IDs into evidence.

Expected: no eligible order is missing without an explicit pending reason; no excluded order is rendered; Easy Ship action and ML visible/internal IDs match platform data.

- [ ] **Step 3: Reproduce operational failures without sending**

Run the live-preview fault cases for a source arriving after 18:30, a summary over three parts, interruption after the first delivery and storage failure. Real messages remain disabled.

Expected: late source does not change sealed output; no confirmed delivery repeats; no incomplete cut closes complete; storage failure leaves pending reconciliation.

- [ ] **Step 4: Save redacted evidence and commit**

Write `resumen-envios-activacion-preview.json` with cut statuses, counts, checks, hashes and pending items only. Append commands/results to `resumen-envios-verificacion.json`.

```bash
git add docs/evidence/resumen-envios-activacion-preview.json docs/evidence/resumen-envios-verificacion.json
git commit -m "test(resumen-envios): validar vistas previas reales"
```

### Task 5: Merge, despliegue, primera entrega y activación

**Files:**
- No new product files. Uses merged code and live configuration only.

**Interfaces:**
- Consumes: `run_live`, approved preview evidence and merged PR head.

- [ ] **Step 1: Verify PR and deploy the merge**

Run focused and standard tests, adjudicate automatic review findings by reproducing them, merge the PR and update the source checkout:

```bash
MERGE_SHA=$(gh pr view --head resumen-envios/activacion --json mergeCommit --jq .mergeCommit.oid)
export MERGE_SHA
ssh gon@100.73.187.5 'set -e; src=/Users/gon/dev/goncloud-openclaw; sha='"$MERGE_SHA"'; [ "$(git -C "$src" rev-parse --abbrev-ref HEAD)" = main ]; [ -z "$(git -C "$src" status --porcelain)" ]; git -C "$src" fetch origin main; [ "$(git -C "$src" rev-parse origin/main)" = "$sha" ]; git -C "$src" merge --ff-only "$sha"; [ "$(git -C "$src" rev-parse HEAD)" = "$sha" ]'
```

Expected: `SHA_PRESENTE=$sha` and the 29+new tests pass on that checkout.

- [ ] **Step 2: Execute the first real cut and verify receipts**

Run the cut appropriate to current Vancouver time using `run-live`. Do not force an order or a test message. Verify actual Gmail Sent rows and Telegram `message_id` values for every expected recipient/part/photo, plus pending or uncertain items. If no delivery is required, verify intentional silence instead.

Expected: no duplicate confirmed delivery, Jorge receives no general summary, no content includes amounts, and all six legacy jobs remain `enabled=0`.

- [ ] **Step 3: Schedule exactly five invocations**

Create five distinct recurring jobs with `command-cwd=/Users/gon/dev/goncloud-openclaw`, no fallback delivery and `run-live`:

```text
resumen-envios-principal-a: 0 18 * * 0-4 America/Vancouver
resumen-envios-principal-b: 15 18 * * 0-4 America/Vancouver
resumen-envios-principal-c: 30 18 * * 0-4 America/Vancouver
resumen-envios-temprano: 0 5 * * 1-5 America/Vancouver
resumen-envios-ultimo: 0 9 * * 1-5 America/Vancouver
```

Verify `resumen-envios-ultimo` appears exactly once and the six legacy jobs are still disabled. Do not schedule 11:00 or an additional watcher.

- [ ] **Step 4: Verify operation and clean up**

After the first scheduled invocation, read receipts by channel/recipient/part/photo and check ledger close. Then delete the feature branch/worktree and temporary preview directories created for this task, leaving `/Users/gon/dev/goncloud-openclaw` clean and all records intact.

Expected: correct delivery or documented pending reconciliation; no duplicate sends; no temporary jobs/processes left; no changes to `Plans.md` or `workspace-implementer/AGENTS.md`.
