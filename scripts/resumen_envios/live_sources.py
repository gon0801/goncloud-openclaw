from __future__ import annotations

from datetime import datetime
import json
import subprocess
import threading
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from .domain import CheckResult, OrderObservation, SOURCE_KEYS, SourceReport


REQUIRED_VIEWS = {
    "amazon_mx_easy": ("unshipped", "pending", "guides"),
    "amazon_mx_self": ("unshipped", "pending"),
    "amazon_us_self": ("unshipped", "pending"),
    "amazon_seller_flex": ("flex_all",),
    "ml_pack": ("to_pack",),
    "ml_confirm": ("to_confirm",),
}

DEFAULT_COLLECTOR_COMMANDS = {key: (key,) for key in SOURCE_KEYS}
_BROWSER_OWNER = threading.Lock()


def normalize_chats(value: str) -> list[int]:
    selected = sorted({int(part.strip()) for part in value.split(",") if part.strip()})
    if not selected or any(chat not in {1, 2} for chat in selected):
        raise ValueError("TG_SOLO_CHATS debe contener 1, 2 o 1,2")
    return selected


def normalize_orders(source_key: str, rows: list[dict]) -> tuple[OrderObservation, ...]:
    if source_key not in SOURCE_KEYS:
        raise ValueError("fuente desconocida: " + source_key)
    orders = []
    for row in rows:
        try:
            if any(
                field not in row or not isinstance(row[field], str) or not row[field].strip()
                for field in ("state", "action", "first_seen_at")
            ):
                raise ValueError("fila sin estado, acción o primera observación")
            if source_key.startswith("ml_") and (
                "visible_id" not in row
                or not isinstance(row["visible_id"], str)
                or not row["visible_id"].strip()
            ):
                raise ValueError("fila ML sin ID visible")
            deadline = row.get("deadline")
            if deadline is not None and (
                not isinstance(deadline, dict)
                or not isinstance(deadline.get("timezone"), str)
                or not deadline["timezone"].strip()
            ):
                raise ValueError("plazo sin zona de plataforma")
            orders.append(OrderObservation.from_dict(row, source_key))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("fila de pedido inválida") from exc
    return tuple(orders)


class LiveSourceCollector:
    def __init__(
        self,
        runner: Optional[Callable[..., subprocess.CompletedProcess]] = None,
        commands: Optional[Mapping[str, Sequence[str]]] = None,
    ) -> None:
        self.runner = runner if runner is not None else subprocess.run
        configured = commands or {}
        self.commands = {
            key: tuple(configured.get(key, DEFAULT_COLLECTOR_COMMANDS[key]))
            for key in SOURCE_KEYS
        }

    def collect(self, source_key: str, cut_at: datetime) -> SourceReport:
        if source_key not in SOURCE_KEYS:
            raise ValueError("fuente desconocida: " + source_key)
        if cut_at.tzinfo is None or cut_at.utcoffset() is None:
            raise ValueError("el corte debe incluir zona horaria")
        argv = [*self.commands[source_key], "--cut-at", cut_at.isoformat()]
        try:
            if source_key.startswith("amazon_"):
                with _BROWSER_OWNER:
                    completed = self._run(argv)
            else:
                completed = self._run(argv)
        except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
            return self._failed_report(source_key, "el recolector no completó la lectura")
        if completed.returncode != 0:
            return self._failed_report(
                source_key, "el recolector terminó con estado " + str(completed.returncode)
            )
        try:
            payload = json.loads(completed.stdout)
            if not isinstance(payload, dict):
                raise ValueError("respuesta no objetual")
            return self._build_report(source_key, payload)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            return self._failed_report(source_key, "respuesta del recolector inválida")

    def _run(self, argv: List[str]) -> subprocess.CompletedProcess:
        return self.runner(argv, capture_output=True, text=True, timeout=60)

    def _build_report(self, source_key: str, payload: Mapping[str, Any]) -> SourceReport:
        received_at = payload.get("received_at")
        if not isinstance(received_at, str) or not received_at.strip():
            raise ValueError("respuesta sin fecha de recepción")
        if "orders" not in payload or not isinstance(payload["orders"], list):
            raise ValueError("respuesta sin lista de pedidos")
        orders = normalize_orders(source_key, payload["orders"])
        checks = self._normalize_checks(source_key, payload.get("checks", []))
        checks.extend(self._order_defects(orders))
        if not orders and any(not check["ok"] for check in checks):
            raise ValueError("fuente vacía con checks inválidos")
        return SourceReport.from_dict(
            {
                "key": source_key,
                "checks": checks,
                "orders": [order.as_dict() for order in orders],
                "received_at": received_at,
                "durable": payload.get("durable") is True,
                "reason": payload.get("reason", ""),
            }
        )

    def _normalize_checks(
        self, source_key: str, raw_checks: Sequence[Mapping[str, Any]]
    ) -> List[Dict[str, Any]]:
        checks = []
        present = set()
        for raw in raw_checks:
            check = CheckResult.from_dict(raw)
            present.add(check.name)
            reasons = [check.reason] if check.reason else []
            missing = [check.missing] if check.missing else []
            pagination = raw.get("pagination")
            if (
                not isinstance(pagination, dict)
                or pagination.get("complete") is not True
                or not isinstance(pagination.get("pages"), list)
            ):
                reasons.append("paginación incompleta")
                missing.append("paginación")
            expected = raw.get("expected_count")
            observed = raw.get("observed_count")
            counts_missing = expected is None or observed is None
            counts_differ = not counts_missing and expected != observed
            if counts_missing or counts_differ:
                reasons.append("conteo de panel incompleto o discrepante")
                missing.append("conteo de panel")
            normalized = check.as_dict()
            if reasons:
                normalized["ok"] = False
                normalized["reason"] = "; ".join(reasons)
                normalized["missing"] = "; ".join(missing)
            checks.append(normalized)
        for name in REQUIRED_VIEWS[source_key]:
            if name not in present:
                checks.append(
                    CheckResult(
                        name=name,
                        ok=False,
                        verified="",
                        missing="vista requerida",
                        reason="la vista requerida no fue recibida",
                    ).as_dict()
                )
        return checks

    def _order_defects(
        self, orders: Tuple[OrderObservation, ...]
    ) -> List[Dict[str, Any]]:
        defects = []
        for order in orders:
            if order.deadline is None:
                defects.append(
                    CheckResult(
                        name="deadline:" + order.key.native_id,
                        ok=False,
                        verified="",
                        missing="plazo de plataforma",
                        reason="la plataforma no proporcionó un plazo",
                    ).as_dict()
                )
            for line in order.lines:
                if line.quantity is None:
                    defects.append(
                        CheckResult(
                            name="quantity:" + line.key.native_line_id,
                            ok=False,
                            verified="",
                            missing="cantidad de plataforma",
                            reason="la plataforma no proporcionó la cantidad",
                        ).as_dict()
                    )
        return defects

    def _failed_report(self, source_key: str, reason: str) -> SourceReport:
        return SourceReport.from_dict(
            {
                "key": source_key,
                "checks": [
                    CheckResult(
                        name=name,
                        ok=False,
                        verified="",
                        missing="vista requerida",
                        reason=reason,
                    ).as_dict()
                    for name in REQUIRED_VIEWS[source_key]
                ],
                "orders": [],
                "received_at": "",
                "durable": False,
                "reason": reason,
            }
        )
