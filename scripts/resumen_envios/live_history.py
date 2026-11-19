from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Any, Iterable, List, Mapping, Optional

from .domain import NoticeKey, SOURCE_KEYS, notice_from_dict, parse_instant
from .live_channels import LiveTransport
from .live_sources import LiveSourceCollector
from .service import CutService
from .store import Store, dumps


DEFAULT_STATE_DIR = Path.home() / ".openclaw-state" / "resumen-envios"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
WATERMARK_RECIPIENTS = (
    ("email", "operation"),
    ("telegram", "david"),
    ("telegram", "isabel"),
    ("telegram", "jorge"),
)


@dataclass(frozen=True)
class HistoricalAssertion:
    confidence: str
    subject: Optional[NoticeKey]
    channel: Optional[str]
    recipient: Optional[str]
    receipt: Optional[str]


class ForbiddenTransport:
    def send(self, unit: Mapping[str, Any], attempt: Mapping[str, Any]) -> None:
        raise AssertionError("la vista previa no puede enviar")

    def locate(self, unit: Mapping[str, Any], attempt: Mapping[str, Any]) -> None:
        raise AssertionError("la vista previa no puede consultar transportes")


class _Contradiction(Exception):
    pass


def _text(value: Any, allow_int: bool = False) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("booleano no es texto")
    if allow_int and isinstance(value, int):
        return str(value)
    if not isinstance(value, str):
        raise ValueError("texto inválido")
    return value.strip() or None


def _dimension(raw: Mapping[str, Any], subject: Mapping[str, Any], key: str) -> Optional[str]:
    outer = _text(raw.get(key))
    inner = _text(subject.get(key))
    if outer and inner and outer != inner:
        raise _Contradiction(key)
    return outer or inner


def _safe_text(value: Any) -> Optional[str]:
    try:
        return _text(value)
    except ValueError:
        return None


def _order_level_subject(raw: Mapping[str, Any]) -> Optional[NoticeKey]:
    subject_raw = raw.get("subject")
    if not isinstance(subject_raw, Mapping):
        return None
    order_raw = subject_raw.get("order")
    if not isinstance(order_raw, Mapping):
        return None
    try:
        platform = _text(order_raw.get("platform"))
        native_id = _text(order_raw.get("native_id"))
        if not platform or not native_id:
            return None
        return notice_from_dict(
            {
                "kind": "order",
                "order": {
                    "platform": platform,
                    "account": _text(order_raw.get("account")),
                    "native_id": native_id,
                },
                "line": None,
                "channel": _safe_text(raw.get("channel"))
                or _safe_text(subject_raw.get("channel"))
                or "",
                "recipient": _safe_text(raw.get("recipient"))
                or _safe_text(subject_raw.get("recipient"))
                or "",
            }
        )
    except (KeyError, TypeError, ValueError):
        return None


def classify_history_entry(raw: dict) -> HistoricalAssertion:
    if not isinstance(raw, Mapping):
        return HistoricalAssertion("UNREADABLE", None, None, None, None)
    try:
        subject_raw = raw.get("subject")
        if subject_raw is None:
            return HistoricalAssertion(
                "AMBIGUOUS",
                None,
                _text(raw.get("channel")),
                _text(raw.get("recipient")),
                _text(raw.get("receipt"), allow_int=True),
            )
        if not isinstance(subject_raw, Mapping):
            raise ValueError("sujeto no objetual")
        channel = _dimension(raw, subject_raw, "channel")
        recipient = _dimension(raw, subject_raw, "recipient")
        receipt = _text(raw.get("receipt"), allow_int=True)
        order_raw = subject_raw.get("order")
        if order_raw is None:
            return HistoricalAssertion("AMBIGUOUS", None, channel, recipient, receipt)
        if not isinstance(order_raw, Mapping):
            raise ValueError("pedido no objetual")
        platform = _text(order_raw.get("platform"))
        native_id = _text(order_raw.get("native_id"))
        account = _text(order_raw.get("account"))
        kind = _text(subject_raw.get("kind", "order"))
        line_raw = subject_raw.get("line")
        line_id = None
        ambiguous_line = False
        if isinstance(line_raw, Mapping):
            raw_line_id = line_raw.get("native_line_id")
            if isinstance(raw_line_id, (list, tuple, set, dict)):
                ambiguous_line = True
            else:
                line_id = _text(raw_line_id)
                ambiguous_line = line_id is None
        elif line_raw is not None:
            ambiguous_line = True
        if not kind:
            return HistoricalAssertion(
                "AMBIGUOUS", _order_level_subject(raw), channel, recipient, receipt
            )
        if (
            not platform
            or not native_id
            or not channel
            or not recipient
            or ambiguous_line
            or (kind == "photo" and line_id is None)
        ):
            return HistoricalAssertion(
                "AMBIGUOUS", _order_level_subject(raw), channel, recipient, receipt
            )
        subject = notice_from_dict(
            {
                "kind": kind,
                "order": {
                    "platform": platform,
                    "account": account,
                    "native_id": native_id,
                },
                "line": {"native_line_id": line_id} if line_raw is not None else None,
                "channel": channel,
                "recipient": recipient,
            }
        )
        if receipt is None:
            return HistoricalAssertion("AMBIGUOUS", subject, channel, recipient, None)
        return HistoricalAssertion("CONFIRMED_EXACT", subject, channel, recipient, receipt)
    except _Contradiction:
        return HistoricalAssertion(
            "CONTRADICTORY",
            _order_level_subject(raw),
            _safe_text(raw.get("channel")),
            _safe_text(raw.get("recipient")),
            None,
        )
    except (KeyError, TypeError, ValueError):
        return HistoricalAssertion(
            "UNREADABLE",
            _order_level_subject(raw),
            _safe_text(raw.get("channel")),
            _safe_text(raw.get("recipient")),
            None,
        )


def import_history(store: Store, entries: Iterable[dict]) -> List[HistoricalAssertion]:
    assertions = []
    for raw in entries:
        assertion = classify_history_entry(raw)
        assertions.append(assertion)
        if assertion.subject is None:
            continue
        source_hash = hashlib.sha256(
            dumps(
                [assertion.subject.as_dict(), assertion.confidence, assertion.receipt]
            ).encode("utf-8")
        ).hexdigest()
        if assertion.confidence == "CONFIRMED_EXACT":
            store.import_notice(assertion.subject, "satisfied", assertion.confidence, source_hash)
            continue
        store.import_order_assertion(
            assertion.subject.order,
            assertion.confidence,
            assertion.confidence,
            source_hash,
        )
        if (
            assertion.confidence == "AMBIGUOUS"
            and assertion.subject.channel
            and assertion.subject.recipient
        ):
            store.import_notice(assertion.subject, "unknown", assertion.confidence, source_hash)
    return assertions


def _state_dir(value: Any) -> Path:
    path = Path(value) if value is not None else DEFAULT_STATE_DIR
    path = path.expanduser()
    if not path.is_absolute():
        raise ValueError("state_dir debe ser absoluto y estar fuera del clon")
    path = path.resolve()
    if path == REPOSITORY_ROOT or REPOSITORY_ROOT in path.parents:
        raise ValueError("state_dir debe estar fuera del clon")
    return path


def _open_service(state_dir: Path, transport: Any) -> CutService:
    service = CutService(
        Store(state_dir / "ledger.sqlite"),
        transport,
        state_dir / "locks",
    )
    service.state_dir = state_dir
    return service


def _cut_value(cut: Any, key: str) -> str:
    value = cut.get(key) if isinstance(cut, Mapping) else getattr(cut, key)
    text = _text(value)
    if text is None:
        raise ValueError("corte sin " + key)
    return text


def _collect_reports(
    cut: Any, commands: Mapping[str, Sequence[str]] | None = None
) -> list[Any]:
    scheduled_at = parse_instant(_cut_value(cut, "scheduled_at"))
    collector = LiveSourceCollector(commands=commands)
    return [collector.collect(source_key, scheduled_at) for source_key in SOURCE_KEYS]


def _has_continuous_evidence(view: Mapping[str, Any]) -> bool:
    if view["cut"].get("sealed_revision") is None:
        return False
    if view["assessment"].get("complete") is not True:
        return False
    statuses = {
        source["source_key"]: source["status"]
        for source in view["sources"]
    }
    return all(
        statuses.get(source_key) in {"complete_with_orders", "complete_empty"}
        for source_key in SOURCE_KEYS
    )


def preview_live(
    cut: Any,
    state_dir: Any,
    commands: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, Any]:
    cut_kind = _cut_value(cut, "kind")
    local_date = _cut_value(cut, "local_date")
    scheduled_at = _cut_value(cut, "scheduled_at")
    service = _open_service(_state_dir(state_dir), ForbiddenTransport())
    try:
        reports = _collect_reports(cut, commands)
        view = service.advance_cut(
            cut_kind,
            local_date,
            scheduled_at,
            reports,
            deliver=False,
        )
        if _has_continuous_evidence(view):
            for channel, recipient in WATERMARK_RECIPIENTS:
                service.store.watermark(channel, recipient, scheduled_at)
        elif view["cut"].get("sealed_revision") is not None:
            for channel, recipient in WATERMARK_RECIPIENTS:
                service.store.coverage_gap(channel, recipient, scheduled_at)
        return {"view": view, "outbox": []}
    finally:
        service.store.close()


def run_live(
    cut: Any,
    state_dir: Any,
    commands: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, Any]:
    cut_kind = _cut_value(cut, "kind")
    local_date = _cut_value(cut, "local_date")
    scheduled_at = _cut_value(cut, "scheduled_at")
    service = _open_service(_state_dir(state_dir), LiveTransport())
    try:
        cut_id = service.store.ensure_cut(cut_kind, local_date)
        service.recover_and_deliver(cut_id)
        reports = _collect_reports(cut, commands)
        service.advance_cut(
            cut_kind,
            local_date,
            scheduled_at,
            reports,
            deliver=True,
        )
        service.store.close_cut(cut_id)
        return {"view": service.view(cut_id)}
    finally:
        service.store.close()
