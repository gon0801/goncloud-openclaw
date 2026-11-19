from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from .domain import SourceReport

API_BASE = "https://api.mercadolibre.com"
PAGE_LIMIT = 50
OFFSET_CAP = 200
TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9._\-]+$")
CARRIER_SUBSTATES = frozenset(
    {
        "picked_up",
        "dropped_off",
        "in_hub",
        "in_packing_list",
        "in_plp",
        "in_transit",
        "in_warehouse",
    }
)


class CredentialUnavailable(Exception):
    pass


class ApiFailure(Exception):
    pass


class ApiNotFound(Exception):
    pass


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _hash(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _identity(native_id: str, visible_id: str) -> dict[str, str]:
    return {
        "native_id_sha256": hashlib.sha256(native_id.encode("utf-8")).hexdigest(),
        "visible_id_sha256": hashlib.sha256(visible_id.encode("utf-8")).hexdigest(),
    }


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def odoo_credentials(runner=None) -> dict[str, str]:
    helper = Path(__file__).with_name("ml_odoo_credential_helper.py").read_text(encoding="utf-8")
    execute = runner if runner is not None else subprocess.run
    try:
        completed = execute(
            [
                "ssh",
                "-o",
                "BatchMode=yes",
                "-o",
                "ConnectTimeout=8",
                "gonserver",
                "python3",
                "-",
            ],
            input=helper,
            capture_output=True,
            text=True,
            timeout=90,
        )
    except (OSError, subprocess.SubprocessError):
        raise CredentialUnavailable("credencial ML no disponible") from None
    if completed.returncode != 0:
        raise CredentialUnavailable("credencial ML no disponible")
    try:
        payload = json.loads(completed.stdout)
    except (TypeError, json.JSONDecodeError) as exc:
        raise CredentialUnavailable("credencial ML no disponible") from exc
    if not isinstance(payload, dict) or set(payload) != {"seller_id", "access_token"}:
        raise CredentialUnavailable("credencial ML no disponible")
    seller = payload["seller_id"]
    token = payload["access_token"]
    if (
        not isinstance(seller, str)
        or not seller.isdigit()
        or not isinstance(token, str)
        or not TOKEN_PATTERN.fullmatch(token)
    ):
        raise CredentialUnavailable("credencial ML no disponible")
    return {"seller_id": seller, "access_token": token}


def _get_json(path: str, token: str, opener: Callable[..., Any]) -> dict[str, Any]:
    request = Request(
        API_BASE + path,
        headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
        method="GET",
    )
    try:
        with opener(request, timeout=45) as response:
            payload = json.loads(response.read())
    except HTTPError as exc:
        code = exc.code
        exc.close()
        if code == 401:
            raise CredentialUnavailable("credencial ML expirada o inválida") from None
        if code == 404:
            raise ApiNotFound from None
        raise ApiFailure("GET ML fallido") from None
    except (URLError, TimeoutError, OSError, json.JSONDecodeError):
        raise ApiFailure("GET ML fallido") from None
    if not isinstance(payload, dict):
        raise ApiFailure("respuesta ML no objetual")
    return payload


def _numeric_id(value: Any) -> str:
    if isinstance(value, bool):
        raise ApiFailure("ID ML inválido")
    text = str(value)
    if not text.isdigit():
        raise ApiFailure("ID ML inválido")
    return text


def _instant(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ApiFailure("fecha ML ausente")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ApiFailure("fecha ML inválida") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ApiFailure("fecha ML sin zona")
    return parsed


def _deadline(shipment: Mapping[str, Any]) -> dict[str, Any] | None:
    handling = shipment.get("estimated_handling_limit")
    if not isinstance(handling, Mapping) or not handling.get("date"):
        return None
    raw = handling["date"]
    parsed = _instant(raw)
    local = parsed.astimezone(ZoneInfo("America/Mexico_City"))
    return {
        "raw": raw,
        "timezone": "America/Mexico_City",
        "local_date": local.date().isoformat(),
        "display": "verified",
        "membership_evidence": None,
    }


def _lines(order: Mapping[str, Any]) -> tuple[list[dict[str, Any]], bool]:
    raw_items = order.get("order_items")
    if not isinstance(raw_items, list) or not raw_items:
        return [], False
    lines = []
    identities = set()
    for raw in raw_items:
        if not isinstance(raw, Mapping) or not isinstance(raw.get("item"), Mapping):
            return [], False
        item = raw["item"]
        identity = item.get("variation_id") or item.get("id")
        if not isinstance(identity, (str, int)) or isinstance(identity, bool) or not str(identity):
            return [], False
        native_line_id = str(identity)
        if native_line_id in identities:
            return [], False
        identities.add(native_line_id)
        sku = item.get("seller_sku") or item.get("seller_custom_field") or native_line_id
        quantity = raw.get("quantity")
        if isinstance(quantity, bool):
            quantity = None
        elif quantity is not None:
            try:
                quantity = int(quantity)
            except (TypeError, ValueError):
                quantity = None
        lines.append({"id": native_line_id, "sku": str(sku), "quantity": quantity})
    return lines, True


def _check(
    source_key: str,
    expected: int | None,
    observed: int,
    complete: bool,
    pages: list[dict[str, Any]],
    source_hash: str,
    reasons: list[str],
) -> dict[str, Any]:
    ok = complete and expected == observed and not reasons
    return {
        "name": "to_pack" if source_key == "ml_pack" else "to_confirm",
        "ok": ok,
        "verified": "GET API oficial ML; sha256:" + source_hash if ok else "",
        "missing": "" if ok else "lectura_api_incompleta",
        "reason": "; ".join(reasons),
        "raw_ref": "sha256:" + source_hash,
        "expected_count": expected,
        "observed_count": observed,
        "pagination": {"complete": complete, "pages": pages},
    }


class MercadoLibreCollector:
    def __init__(
        self,
        credentials: Callable[[], Mapping[str, str]] | None = None,
        opener: Callable[..., Any] | None = None,
        evidence_path: Path | None = None,
    ) -> None:
        self.credentials = credentials if credentials is not None else odoo_credentials
        self.opener = opener if opener is not None else urlopen
        self.evidence_path = evidence_path
        self._checks = []

    def collect(self, source_key: str, cut_at: datetime) -> SourceReport:
        if source_key not in {"ml_pack", "ml_confirm"}:
            raise ValueError("fuente ML desconocida")
        if cut_at.tzinfo is None or cut_at.utcoffset() is None:
            raise ValueError("el corte debe incluir zona")
        try:
            return self._collect(source_key, cut_at)
        except CredentialUnavailable as exc:
            return self._failed(source_key, str(exc), "credencial_ml")
        except (ApiFailure, KeyError, TypeError, ValueError):
            return self._failed(source_key, "lectura API ML incompleta", "lectura_api")

    def _credentials(self) -> tuple[str, str]:
        payload = self.credentials()
        if not isinstance(payload, Mapping):
            raise CredentialUnavailable("credencial ML no disponible")
        seller = payload.get("seller_id")
        token = payload.get("access_token")
        if (
            not isinstance(seller, str)
            or not seller.isdigit()
            or not isinstance(token, str)
            or not TOKEN_PATTERN.fullmatch(token)
        ):
            raise CredentialUnavailable("credencial ML no disponible")
        me = _get_json("/users/me", token, self.opener)
        if str(me.get("id")) != seller:
            raise CredentialUnavailable("credencial ML no coincide con seller")
        return seller, token

    def _search(
        self, seller: str, token: str, cut_at: datetime
    ) -> tuple[dict[str, str], int | None, list[dict[str, Any]], bool, list[str]]:
        entries = {}
        pages = []
        total = None
        complete = True
        defects = []
        window = cut_at - timedelta(days=7)
        offset = 0
        while True:
            query = urlencode(
                {
                    "seller": seller,
                    "order.status": "paid",
                    "sort": "date_desc",
                    "limit": PAGE_LIMIT,
                    "offset": offset,
                    "order.date_created.from": window.isoformat(),
                }
            )
            payload = _get_json("/orders/search?" + query, token, self.opener)
            results = payload.get("results")
            if not isinstance(results, list):
                raise ApiFailure("orders/search sin results")
            paging = payload.get("paging")
            if not isinstance(paging, Mapping):
                raise ApiFailure("orders/search sin paging")
            raw_total = paging.get("total")
            if isinstance(raw_total, bool) or not isinstance(raw_total, int) or raw_total < 0:
                complete = False
            else:
                total = raw_total
            pages.append({"offset": offset, "count": len(results), "sha256": _hash(payload)})
            for item in results:
                if not isinstance(item, Mapping):
                    defects.append("fila de búsqueda inválida")
                    continue
                try:
                    native_id = _numeric_id(item.get("id"))
                    created = _instant(item.get("date_created"))
                except ApiFailure:
                    defects.append("fila de búsqueda inválida")
                    continue
                if window <= created <= cut_at:
                    entries[native_id] = item["date_created"]
                else:
                    defects.append("orden fuera de ventana en respuesta API")
            if not results:
                break
            offset += PAGE_LIMIT
            if total is not None and offset >= total:
                break
            if offset >= OFFSET_CAP:
                if total is None or offset < total:
                    complete = False
                break
        if total is None or total > OFFSET_CAP:
            complete = False
        if total != len(entries):
            complete = False
        if defects:
            complete = False
        return entries, total, pages, complete, defects

    def _collect(self, source_key: str, cut_at: datetime) -> SourceReport:
        seller, token = self._credentials()
        entries, total, pages, complete, reasons = self._search(seller, token, cut_at)
        included = {"ml_pack": [], "ml_confirm": []}
        undetermined = []
        undetermined_evidence = []
        evidence_orders = {"ml_pack": [], "ml_confirm": []}
        excluded = []
        pending = []
        raw_evidence = [*pages]
        for native_id, fallback_created in sorted(entries.items()):
            try:
                order = _get_json("/orders/" + native_id, token, self.opener)
            except ApiNotFound:
                reasons.append("detalle de pedido no recibido")
                pending.append({**_identity(native_id, native_id), "reason": "detalle_no_recibido"})
                continue
            created_raw = order.get("date_created") or fallback_created
            created = _instant(created_raw)
            visible_id = str(order.get("pack_id") or native_id)
            status = str(order.get("status") or "").lower()
            order_hash = _hash(order)
            raw_evidence.append({"order_sha256": order_hash})
            identity = _identity(native_id, visible_id)
            if status != "paid":
                excluded.append(
                    {
                        **identity,
                        "reason": status or "estado_no_pagado",
                        "source_sha256": order_hash,
                    }
                )
                continue
            shipping = order.get("shipping")
            if not isinstance(shipping, Mapping):
                raise ApiFailure("shipping ML inválido")
            shipment = None
            shipment_hash = None
            if shipping.get("id") is not None:
                shipment_id = _numeric_id(shipping["id"])
                try:
                    shipment = _get_json("/shipments/" + shipment_id, token, self.opener)
                    shipment_hash = _hash(shipment)
                    raw_evidence.append({"shipment_sha256": shipment_hash})
                except ApiNotFound:
                    shipment = None
            action = None
            state = ""
            unknown = False
            if shipment is None:
                action = "confirm"
                age = cut_at - created
                state = "sin_senal_48h" if age > timedelta(hours=48) else "sin_senal"
            else:
                ship_status = str(shipment.get("status") or "").lower()
                substatus = str(shipment.get("substatus") or "").lower()
                state = ship_status + ("(" + substatus + ")" if substatus else "")
                if ship_status == "ready_to_ship" and substatus in CARRIER_SUBSTATES:
                    excluded.append(
                        {
                            **identity,
                            "reason": "delivered_to_carrier",
                            "source_sha256": shipment_hash,
                        }
                    )
                    continue
                if ship_status in {"shipped", "delivered", "cancelled", "not_delivered"}:
                    excluded.append(
                        {
                            **identity,
                            "reason": ship_status,
                            "source_sha256": shipment_hash,
                        }
                    )
                    continue
                if ship_status in {"pending", "handling", "ready_to_ship"}:
                    action = "pack"
                else:
                    action = "undetermined"
                    unknown = True
                    reasons.append("estado de envío no reconocido")
                    pending.append({**identity, "reason": "estado_de_envio_no_reconocido"})
            lines, lines_complete = _lines(order)
            if not lines_complete:
                pending.append({**identity, "reason": "lineas_nativas_no_disponibles"})
            raw = {
                "platform": "mercado_libre",
                "account": "mx",
                "id": native_id,
                "visible_id": visible_id,
                "modality": "ml",
                "action": action,
                "state": state,
                "deadline": _deadline(shipment or {}),
                "first_seen_at": created_raw,
                "lines": lines,
                "payment_pending": False,
            }
            evidence = {
                **identity,
                "action": action,
                "state": state,
                "deadline": raw["deadline"],
                "source_sha256": _hash([order_hash, shipment_hash]),
            }
            if unknown:
                evidence["outcome"] = "undetermined"
                evidence["reason"] = "estado_de_envio_no_reconocido"
                undetermined.append(raw)
                undetermined_evidence.append(evidence)
            else:
                included["ml_pack" if action == "pack" else "ml_confirm"].append(raw)
                evidence_orders["ml_pack" if action == "pack" else "ml_confirm"].append(evidence)
        source_hash = _hash(raw_evidence)
        check = _check(source_key, total, len(entries), complete, pages, source_hash, reasons)
        self._checks = [check]
        report = SourceReport.from_dict(
            {
                "key": source_key,
                "checks": [check],
                "orders": included[source_key]
                + (undetermined if source_key == "ml_pack" else []),
                "received_at": _now(),
                "durable": check["ok"],
                "reason": "" if check["ok"] else "lectura API ML incompleta",
            }
        )
        action_counts = Counter()
        action_counts["pack"] = len(included["ml_pack"])
        action_counts["confirm"] = len(included["ml_confirm"])
        action_counts["excluded"] = len(excluded)
        if undetermined:
            action_counts["undetermined"] = len(undetermined)
        self._write_evidence(
            source_key,
            {
                "source_key": source_key,
                "checks": [check],
                "orders": evidence_orders[source_key]
                + (undetermined_evidence if source_key == "ml_pack" else []),
                "undetermined": undetermined_evidence if source_key == "ml_pack" else [],
                "excluded": excluded,
                "pending": pending,
                "action_counts": dict(action_counts),
                "pagination": {
                    "complete": complete,
                    "expected_count": total,
                    "observed_count": len(entries),
                    "pages": pages,
                },
            },
        )
        return report

    def payload(self, report: SourceReport) -> dict[str, Any]:
        payload = report.as_dict()
        if self._checks:
            payload["checks"] = self._checks
        return payload

    def _failed(self, source_key: str, reason: str, missing: str) -> SourceReport:
        check = {
            "name": "to_pack" if source_key == "ml_pack" else "to_confirm",
            "ok": False,
            "verified": "",
            "missing": missing,
            "reason": reason,
            "raw_ref": None,
            "expected_count": None,
            "observed_count": 0,
            "pagination": {"complete": False, "pages": []},
        }
        self._checks = [check]
        self._write_evidence(
            source_key,
            {
                "source_key": source_key,
                "checks": [check],
                "orders": [],
                "excluded": [],
                "pending": [{"reason": reason}],
                "action_counts": {},
                "pagination": {
                    "complete": False,
                    "expected_count": None,
                    "observed_count": 0,
                    "pages": [],
                },
            },
        )
        return SourceReport.from_dict(
            {
                "key": source_key,
                "checks": [check],
                "orders": [],
                "received_at": _now(),
                "durable": False,
                "reason": reason,
            }
        )

    def _write_evidence(self, source_key: str, payload: Mapping[str, Any]) -> None:
        if self.evidence_path is None:
            return
        self.evidence_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.evidence_path.with_suffix(".part")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.evidence_path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source_key", choices=("ml_pack", "ml_confirm"))
    parser.add_argument("--cut-at", required=True)
    parser.add_argument("--evidence-path", type=Path)
    args = parser.parse_args()
    cut_at = datetime.fromisoformat(args.cut_at.replace("Z", "+00:00"))
    collector = MercadoLibreCollector(evidence_path=args.evidence_path)
    report = collector.collect(args.source_key, cut_at)
    print(json.dumps(collector.payload(report), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
