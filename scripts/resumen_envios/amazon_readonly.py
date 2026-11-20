from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import re
import subprocess
import time
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .domain import SourceReport

OID = re.compile(r"\b\d{3}-\d{7}-\d{7}\b")
OPENCLAW = "/Users/gon/.openclaw/bin/openclaw"
MONTHS = {
    name: index + 1
    for index, name in enumerate(
        ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    )
}
SOURCE_VIEWS = {
    "amazon_mx_easy": ("MX-EASY-UN", "MX-EASY-PEN", "MX-EASY-SHIPPED"),
    "amazon_mx_self": ("MX-SELF-UN", "MX-SELF-PEN"),
    "amazon_us_self": ("US-SELF-UN", "US-SELF-PEN"),
    "amazon_seller_flex": ("FLEX-ALL",),
}
VIEW_NAMES = {
    "MX-EASY-UN": "unshipped",
    "MX-EASY-PEN": "pending",
    "MX-EASY-SHIPPED": "guides",
    "MX-SELF-UN": "unshipped",
    "MX-SELF-PEN": "pending",
    "US-SELF-UN": "unshipped",
    "US-SELF-PEN": "pending",
    "FLEX-ALL": "flex_all",
}
VIEW_URLS = {
    "MX-EASY-UN": "https://sellercentral.amazon.com.mx/orders-v3/mfn/unshipped/easyship?shipByDate=all",
    "MX-EASY-PEN": "https://sellercentral.amazon.com.mx/orders-v3/mfn/pending/easyship?shipByDate=all",
    "MX-EASY-SHIPPED": "https://sellercentral.amazon.com.mx/orders-v3/mfn/shipped/easyship?shipByDate=all",
    "MX-SELF-UN": "https://sellercentral.amazon.com.mx/orders-v3/mfn/unshipped/selfship?shipByDate=all",
    "MX-SELF-PEN": "https://sellercentral.amazon.com.mx/orders-v3/mfn/pending/selfship?shipByDate=all",
    "US-SELF-UN": "https://sellercentral.amazon.com/orders-v3/mfn/unshipped/selfship?shipByDate=all",
    "US-SELF-PEN": "https://sellercentral.amazon.com/orders-v3/mfn/pending/selfship?shipByDate=all",
    "FLEX-ALL": "https://sellerflex.amazon.com.mx/orders/all",
}


class CaptureTimeout(Exception):
    pass


def page_url(queue: str, page: int) -> str:
    return VIEW_URLS[queue] + ("&" if "?" in VIEW_URLS[queue] else "?") + "page=" + str(page)


def sc_order_url(account: str, oid: str) -> str:
    host = "sellercentral.amazon.com" if account == "us" else "sellercentral.amazon.com.mx"
    return "https://" + host + "/orders-v3/order/" + oid


def flex_order_url(shipment_id: str) -> str:
    return "https://sellerflex.amazon.com.mx/orders/details/" + shipment_id


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _identity(native_id: str, visible_id: str) -> dict[str, str]:
    return {
        "native_id_sha256": hashlib.sha256(native_id.encode("utf-8")).hexdigest(),
        "visible_id_sha256": hashlib.sha256(visible_id.encode("utf-8")).hexdigest(),
    }


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".part")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _oids(text: str) -> list[str]:
    return list(dict.fromkeys(OID.findall(text)))


def _segments(text: str) -> list[tuple[str, str]]:
    hits = []
    seen = set()
    for match in OID.finditer(text):
        if match.group(0) not in seen:
            seen.add(match.group(0))
            hits.append((match.start(), match.group(0)))
    return [
        (oid, text[position : hits[index + 1][0] if index + 1 < len(hits) else len(text)])
        for index, (position, oid) in enumerate(hits)
    ]


def _expected_count(queue: str, text: str) -> int | None:
    match = re.search(r"Showing orders\s+[\d\s\-–]+of\s+(\d+)\s+total orders", text, re.I)
    if match:
        return int(match.group(1))
    match = re.search(r"Manage Orders\s*\((\d+)\)", text, re.I)
    if match:
        return int(match.group(1))
    match = re.search(r"(\d+)\s+orders?Last 30 days", text, re.I)
    if match:
        return int(match.group(1))
    if "No orders were found" in text or "No results" in text or "Sin resultados" in text:
        return 0
    return None


def _empty(text: str) -> bool:
    return any(value in text for value in ("No orders were found", "No results", "Sin resultados"))


class ClawBrowser:
    def __init__(self, state_dir: Path, runner: Callable[..., Any] | None = None) -> None:
        self.state_dir = state_dir
        self.runner = runner if runner is not None else subprocess.run
        self.target = None

    def _run(self, arguments: list[str], timeout: int = 60) -> str:
        completed = self.runner(
            [OPENCLAW, "browser", "--browser-profile", "claw", *arguments],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if completed.returncode != 0:
            operation = arguments[0] if arguments else "unknown"
            raise CaptureTimeout("browser " + operation + " failed")
        return completed.stdout

    def _target_id(self) -> str:
        if self.target is None:
            output = self._run(["tabs"])
            candidates = re.findall(r"\b[0-9a-fA-F]{16,}\b", output)
            if not candidates:
                raise CaptureTimeout("no browser tab")
            self.target = candidates[0]
        return self.target

    def _advance_flex(self, page: int, target: str) -> bool:
        for _ in range(1, page):
            script = """(() => {
                const elements = [...document.querySelectorAll('a,button,[role=button]')];
                const element = elements.find(e => /siguiente|next/i.test(
                    (e.textContent || '') + ' ' + (e.getAttribute('aria-label') || '')
                ));
                if (!element) return JSON.stringify({clicked:false});
                const disabled = element.disabled ||
                    element.getAttribute('aria-disabled') === 'true' ||
                    element.getAttribute('disabled') !== null;
                if (disabled) return JSON.stringify({clicked:false});
                element.click();
                return JSON.stringify({clicked:true});
            })()"""
            output = self._run(["evaluate", "--target-id", target, "--fn", script], timeout=90)
            try:
                payload = json.loads(output)
                if isinstance(payload, str):
                    payload = json.loads(payload)
            except json.JSONDecodeError:
                raise CaptureTimeout("paginación Flex ilegible") from None
            if not isinstance(payload, dict) or not payload.get("clicked"):
                return True
            time.sleep(1)
        return False

    def read(self, url: str, marker: str) -> dict[str, Any]:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        with (self.state_dir / "browser.lock").open("a+") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                target = self._target_id()
                pagination_end = False
                flex_page = re.search(r"sellerflex\.amazon\.com\.mx/orders/all\?page=(\d+)", url)
                if flex_page:
                    self._run(
                        ["navigate", VIEW_URLS["FLEX-ALL"], "--target-id", target],
                        timeout=90,
                    )
                    pagination_end = self._advance_flex(int(flex_page.group(1)), target)
                else:
                    self._run(["navigate", url, "--target-id", target], timeout=90)
                last = {"url": url, "title": "", "txt": ""}
                for _ in range(15):
                    output = self._run(
                        [
                            "evaluate",
                            "--target-id",
                            target,
                            "--fn",
                            "JSON.stringify({url:location.href,title:document.title,txt:document.body.innerText})",
                        ],
                        timeout=90,
                    )
                    try:
                        payload = json.loads(output)
                        if isinstance(payload, str):
                            payload = json.loads(payload)
                        if isinstance(payload, dict):
                            last = payload
                    except json.JSONDecodeError:
                        pass
                    text = str(last.get("txt") or "")
                    if marker.casefold() in text.casefold() and text.strip():
                        last["pagination_end"] = pagination_end
                        return last
                    time.sleep(1)
                last["pagination_end"] = pagination_end
                return last
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


class AmazonCollector:
    def __init__(self, snapshot_dir: Path, browser: Any = None) -> None:
        self.root = Path(snapshot_dir)
        self.browser = browser if browser is not None else ClawBrowser(self.root / "locks")
        self._checks = []
        for name in ("views", "details", "evidence"):
            (self.root / name).mkdir(parents=True, exist_ok=True)

    def _view_path(self, queue: str, page: int) -> Path:
        return self.root / "views" / queue / f"page-{page:03d}.json"

    def _detail_path(self, key: str) -> Path:
        return self.root / "details" / (key + ".json")

    @staticmethod
    def _valid_view(queue: str, text: str) -> bool:
        if queue == "FLEX-ALL":
            return "Número de pedido" in text or "Todos los pedidos" in text
        return ("Manage Orders" in text or "Manage orders" in text) and (
            "results per page" in text.casefold()
            or "No results" in text
            or "Manage Orders (" in text
        )

    @staticmethod
    def _valid_detail(key: str, text: str) -> bool:
        if key.startswith("FLEX-"):
            return "Detalles del pedido" in text and "Número de pedido" in text
        return "Order details" in text and "Order ID" in text

    def _save_view(self, queue: str, page: int, payload: Mapping[str, Any]) -> None:
        text = str(payload.get("txt") or "")
        _write(
            self._view_path(queue, page),
            {
                "txt": text,
                "url": payload.get("url"),
                "title": payload.get("title"),
                "received_at": _now(),
                "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "verified": self._valid_view(queue, text),
                "pagination_end": payload.get("pagination_end") is True,
            },
        )

    def _save_detail(self, key: str, payload: Mapping[str, Any]) -> None:
        text = str(payload.get("txt") or "")
        _write(
            self._detail_path(key),
            {
                "txt": text,
                "url": payload.get("url"),
                "title": payload.get("title"),
                "received_at": _now(),
                "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "verified": self._valid_detail(key, text),
            },
        )

    def _migrate(self, legacy: Path) -> None:
        census_path = next(legacy.glob("census_sc_*_20h.json"))
        census = _read(census_path)
        for queue, payload in census.items():
            if queue in VIEW_NAMES and isinstance(payload, Mapping):
                path = self._view_path(queue, 1)
                if not path.exists():
                    self._save_view(queue, 1, payload)
        details_path = next(legacy.glob("details_*_20h*.json"))
        details = _read(details_path)
        for key, payload in details.items():
            if isinstance(payload, Mapping):
                path = self._detail_path(key)
                if not path.exists():
                    self._save_detail(key, payload)

    def _capture_view(self, queue: str) -> None:
        for page in range(1, 21):
            path = self._view_path(queue, page)
            if (
                path.exists()
                and _read(path).get("verified") is True
                and not (queue == "FLEX-ALL" and page > 1)
            ):
                payload = _read(path)
            else:
                payload = self.browser.read(
                    page_url(queue, page),
                    "Manage Orders" if queue != "FLEX-ALL" else "Número de pedido",
                )
                self._save_view(queue, page, payload)
            text = str(payload.get("txt") or "")
            if not self._valid_view(queue, text):
                return
            if payload.get("pagination_end") is True:
                return
            expected = _expected_count(queue, text)
            previous_ids = set()
            previous_hashes = set()
            for previous in range(1, page):
                previous_payload = _read(self._view_path(queue, previous))
                previous_ids.update(_oids(str(previous_payload.get("txt") or "")))
                previous_hashes.add(previous_payload.get("sha256"))
            current_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if current_hash in previous_hashes:
                return
            observed = len(previous_ids | set(_oids(text)))
            if page > 1 and expected is None and set(_oids(text)) <= previous_ids:
                return
            if expected is not None and observed >= expected:
                return
            if _empty(text):
                return
            if page > 1 and not _oids(text):
                return

    def _view_result(self, queue: str) -> dict[str, Any]:
        pages = []
        observed_ids = set()
        expected = None
        complete = True
        reason = ""
        previous_hash = None
        for page in range(1, 21):
            path = self._view_path(queue, page)
            if not path.exists():
                if page == 1 or expected is None:
                    complete = False
                    reason = "vista o paginación ausente"
                break
            payload = _read(path)
            text = str(payload.get("txt") or "")
            current_hash = payload.get("sha256")
            pages.append({"page": page, "sha256": current_hash})
            if not payload.get("verified"):
                complete = False
                reason = "vista no legible"
                break
            page_expected = _expected_count(queue, text)
            if page_expected is not None and not (page > 1 and _empty(text)):
                expected = page_expected
            page_ids = set(_oids(text))
            if payload.get("pagination_end") is True:
                observed_ids.update(page_ids)
                break
            if page > 1 and expected is None and page_ids <= observed_ids and not _empty(text):
                complete = False
                reason = "paginación sin pedidos nuevos"
                break
            observed_ids.update(page_ids)
            if expected is not None and len(observed_ids) >= expected:
                break
            if _empty(text):
                break
            if previous_hash == current_hash:
                complete = False
                reason = "paginación repetida sin avance"
                break
            previous_hash = current_hash
        else:
            complete = False
            reason = "límite de paginación alcanzado"
        if expected is None and complete:
            expected = len(observed_ids)
        if expected != len(observed_ids):
            complete = False
            reason = reason or "conteo de panel discrepante"
        return {
            "complete": complete,
            "expected_count": expected,
            "observed_count": len(observed_ids),
            "pages": pages,
            "reason": reason,
        }

    def _required_details(self, source_key: str) -> dict[str, str]:
        required = {}
        if source_key == "amazon_seller_flex":
            for page in range(1, 21):
                path = self._view_path("FLEX-ALL", page)
                if not path.exists() or not _read(path).get("verified"):
                    continue
                text = str(_read(path).get("txt") or "")
                for oid, segment in _segments(text):
                    shipment = re.search(r"ID de env[^:]*:\s*(\S+)", segment.replace("\u00a0", " "))
                    if shipment:
                        required["FLEX-" + shipment.group(1)] = flex_order_url(shipment.group(1))
                    required["SCF-" + oid] = sc_order_url("mx", oid)
            return required
        account = "us" if source_key == "amazon_us_self" else "mx"
        prefix = "SC-US-" if account == "us" else "SC-MX-"
        for queue in SOURCE_VIEWS[source_key]:
            for page in range(1, 21):
                path = self._view_path(queue, page)
                if not path.exists() or not _read(path).get("verified"):
                    continue
                for oid in _oids(str(_read(path).get("txt") or "")):
                    required[prefix + oid] = sc_order_url(account, oid)
        return required

    def capture(self, source_keys, resume_from: Path | None = None) -> dict[str, Any]:
        source_keys = tuple(source_keys)
        if any(key not in SOURCE_VIEWS for key in source_keys):
            raise ValueError("fuente Amazon desconocida")
        if resume_from is not None:
            self._migrate(Path(resume_from))
        pending = []
        for source_key in source_keys:
            for queue in SOURCE_VIEWS[source_key]:
                try:
                    self._capture_view(queue)
                except CaptureTimeout as exc:
                    pending.append({"scope": queue, "reason": str(exc)})
                    break
                except (OSError, subprocess.SubprocessError):
                    pending.append({"scope": queue, "reason": "timeout o lectura de navegador"})
                    break
        required = {}
        for source_key in source_keys:
            required.update(self._required_details(source_key))
        missing_details = 0
        detail_failures = 0
        for key, url in sorted(required.items()):
            path = self._detail_path(key)
            if path.exists() and _read(path).get("verified") is True:
                continue
            try:
                marker = "Detalles del pedido" if key.startswith("FLEX-") else "Order details"
                self._save_detail(key, self.browser.read(url, marker))
            except CaptureTimeout as exc:
                missing_details += 1
                detail_failures += 1
                pending.append({"scope": "detalles", "reason": str(exc)})
                if detail_failures >= 3:
                    break
            except (OSError, subprocess.SubprocessError):
                missing_details += 1
                detail_failures += 1
                pending.append(
                    {"scope": "detalles", "reason": "timeout; quedan detalles pendientes"}
                )
                if detail_failures >= 3:
                    break
            else:
                detail_failures = 0
        verified_details = sum(
            path.exists() and _read(path).get("verified") is True
            for key in required
            for path in [self._detail_path(key)]
        )
        missing_details = max(missing_details, len(required) - verified_details)
        view_results = {
            queue: self._view_result(queue) for key in source_keys for queue in SOURCE_VIEWS[key]
        }
        missing_views = sum(not result["complete"] for result in view_results.values())
        pending.extend(
            {"scope": queue, "reason": result["reason"] or "vista incompleta"}
            for queue, result in view_results.items()
            if not result["complete"]
        )
        result = {
            "status": "complete" if not pending and not missing_details else "incomplete",
            "sources": list(source_keys),
            "verified_views": len(view_results) - missing_views,
            "missing_views": missing_views,
            "verified_details": verified_details,
            "missing_details": missing_details,
            "pending": pending,
            "finished_at": _now(),
        }
        _write(self.root / "capture-result.json", result)
        return result

    def _detail(self, key: str) -> tuple[str, str]:
        path = self._detail_path(key)
        if not path.exists():
            return "", ""
        payload = _read(path)
        return str(payload.get("txt") or ""), str(payload.get("sha256") or "")

    @staticmethod
    def _deadline(text: str, account: str) -> dict[str, Any] | None:
        match = re.search(
            r"(?:Amazon's Ship By|Ship by date|Se espera a las)\s*:?[ \t]*([^\n]+)", text
        )
        if not match:
            return None
        raw = match.group(1).strip()
        date_match = re.search(r"([A-Z][a-z]{2})\s+(\d{1,2}),\s+(\d{4})", raw)
        if not date_match:
            date_match = re.search(r"(\d{1,2})\s+([A-Z][a-z]{2})\s+(\d{4})", raw)
            if date_match:
                day, month, year = date_match.groups()
                date_match = type(
                    "Match", (), {"group": lambda self, index: (None, month, day, year)[index]}
                )()
        if not date_match or date_match.group(1) not in MONTHS:
            return {
                "raw": raw,
                "timezone": "America/Mexico_City" if account == "mx" else "America/Vancouver",
                "local_date": None,
                "display": "verify_required",
                "membership_evidence": None,
            }
        local_date = (
            f"{date_match.group(3)}-"
            f"{MONTHS[date_match.group(1)]:02d}-{int(date_match.group(2)):02d}"
        )
        return {
            "raw": raw,
            "timezone": "America/Mexico_City" if account == "mx" else "America/Vancouver",
            "local_date": local_date,
            "display": "verified",
            "membership_evidence": None,
        }

    @staticmethod
    def _lines(sc_text: str, flex_text: str = "") -> list[dict[str, Any]]:
        ids = re.findall(r"Order Item ID:\s*(\d+)", sc_text)
        skus = re.findall(r"SKU:\s*([^\n]+)", sc_text)
        quantities = re.findall(r"Quantity:\s*(\d+)", sc_text) or re.findall(
            r"Quantity\s*\n\s*(\d+)", sc_text
        )
        if flex_text:
            flex_line = re.search(r"\n\s*([A-Z0-9\-]{6,})\tPRIME\t(\d+)", flex_text)
            if flex_line:
                skus = [flex_line.group(1)]
                quantities = [flex_line.group(2)]
            if not skus:
                skus = re.findall(r"SKU:\s*([^\n]+)", flex_text)
            if not quantities:
                quantities = re.findall(r"Quantity:\s*(\d+)", flex_text)
        if not ids or not (len(ids) == len(skus) == len(quantities)):
            return []
        return [
            {"id": native_id, "sku": sku.strip(), "quantity": int(quantity)}
            for native_id, sku, quantity in zip(ids, skus, quantities)
        ]

    def _base_order(
        self,
        oid: str,
        account: str,
        modality: str,
        action: str,
        state: str,
        text: str,
        detail_text: str,
        first_seen: str,
    ) -> dict[str, Any]:
        deadline = self._deadline(detail_text, account) or self._deadline(text, account)
        combined = (detail_text + "\n" + text).lower()
        payment_pending = any(
            marker in combined
            for marker in (
                "payment pending",
                "awaiting payment",
                "pago pendiente",
                "verificación de pago",
                "pendiente de pago",
            )
        )
        return {
            "platform": "amazon",
            "account": account,
            "id": oid,
            "visible_id": oid,
            "modality": modality,
            "action": action,
            "state": state,
            "deadline": deadline,
            "first_seen_at": first_seen,
            "lines": self._lines(detail_text, text),
            "payment_pending": payment_pending,
        }

    def _self_orders(self, source_key: str, first_seen: str):
        account = "us" if source_key == "amazon_us_self" else "mx"
        prefix = "SC-US-" if account == "us" else "SC-MX-"
        orders = []
        evidence = []
        pending = []
        for queue in SOURCE_VIEWS[source_key]:
            for page in range(1, 21):
                path = self._view_path(queue, page)
                if not path.exists() or not _read(path).get("verified"):
                    continue
                text = str(_read(path).get("txt") or "")
                for oid, segment in _segments(text):
                    detail_text, detail_hash = self._detail(prefix + oid)
                    order = self._base_order(
                        oid,
                        account,
                        "self",
                        "ship",
                        VIEW_NAMES[queue],
                        segment,
                        detail_text,
                        first_seen,
                    )
                    if VIEW_NAMES[queue] == "pending":
                        order["payment_pending"] = True
                    orders.append(order)
                    evidence.append(
                        {
                            **_identity(oid, oid),
                            "action": "ship",
                            "state": order["state"],
                            "deadline": order["deadline"],
                            "source_sha256": detail_hash
                            or hashlib.sha256(text.encode()).hexdigest(),
                        }
                    )
                    if not detail_text:
                        pending.append({**_identity(oid, oid), "reason": "detalle_no_verificado"})
        return orders, evidence, pending

    def _easy_orders(self, first_seen: str):
        orders = []
        evidence = []
        excluded = []
        pending = []
        for queue in SOURCE_VIEWS["amazon_mx_easy"]:
            for page in range(1, 21):
                path = self._view_path(queue, page)
                if not path.exists() or not _read(path).get("verified"):
                    continue
                text = str(_read(path).get("txt") or "")
                for oid, segment in _segments(text):
                    detail_text, detail_hash = self._detail("SC-MX-" + oid)
                    lower = detail_text.lower()
                    identity = _identity(oid, oid)
                    if any(
                        value in lower
                        for value in (
                            "delivered to buyer",
                            "delivered",
                            "cancelled",
                            "canceled",
                            "dropped off",
                            "picked up",
                        )
                    ):
                        excluded.append(
                            {
                                **identity,
                                "reason": "delivered"
                                if "delivered" in lower
                                else "cancelled"
                                if "cancel" in lower
                                else "delivered_to_carrier",
                                "source_sha256": detail_hash,
                            }
                        )
                        continue
                    if "waiting for pick up" in lower or "pending pick up" in lower:
                        action = "waiting_for_pickup"
                    elif "pending drop off" in lower:
                        action = "pending_drop_off"
                    else:
                        pending.append({**identity, "reason": "accion_easy_no_reconocida"})
                        continue
                    state = "ready_to_ship" if queue == "MX-EASY-SHIPPED" else VIEW_NAMES[queue]
                    order = self._base_order(
                        oid, "mx", "easy", action, state, segment, detail_text, first_seen
                    )
                    if queue == "MX-EASY-PEN":
                        order["payment_pending"] = True
                    orders.append(order)
                    evidence.append(
                        {
                            **identity,
                            "action": action,
                            "state": state,
                            "deadline": order["deadline"],
                            "source_sha256": detail_hash,
                        }
                    )
        return orders, evidence, excluded, pending

    def _flex_orders(self, first_seen: str):
        orders = []
        evidence = []
        excluded = []
        pending = []
        for page in range(1, 21):
            path = self._view_path("FLEX-ALL", page)
            if not path.exists() or not _read(path).get("verified"):
                continue
            text = str(_read(path).get("txt") or "")
            for oid, segment in _segments(text):
                identity = _identity(oid, oid)
                normalized = re.sub(r"\s+", " ", segment.replace("\u00a0", " "))
                if "Declarado" in normalized:
                    excluded.append(
                        {
                            **identity,
                            "reason": "delivered_to_carrier",
                            "source_sha256": hashlib.sha256(text.encode()).hexdigest(),
                        }
                    )
                    continue
                shipment = re.search(r"ID de env[^:]*:\s*(\S+)", segment.replace("\u00a0", " "))
                flex_text, flex_hash = (
                    self._detail("FLEX-" + shipment.group(1)) if shipment else ("", "")
                )
                scf_text, scf_hash = self._detail("SCF-" + oid)
                if not any(
                    value in normalized
                    for value in (
                        "Empaquetado",
                        "Pendiente",
                        "Listo para recoger",
                        "payment pending",
                        "Pago pendiente",
                    )
                ):
                    excluded.append(
                        {
                            **identity,
                            "reason": "estado_flex_no_elegible",
                            "source_sha256": flex_hash or scf_hash,
                        }
                    )
                    pending.append({**identity, "reason": "estado_flex_no_reconocido"})
                    continue
                order = self._base_order(
                    oid,
                    "mx",
                    "flex",
                    "waiting_for_pickup",
                    "pending",
                    normalized,
                    flex_text or scf_text,
                    first_seen,
                )
                order["lines"] = self._lines(scf_text, flex_text)
                orders.append(order)
                evidence.append(
                    {
                        **identity,
                        "action": "waiting_for_pickup",
                        "state": "pending",
                        "deadline": order["deadline"],
                        "source_sha256": _sha([flex_hash, scf_hash]),
                    }
                )
                if not flex_text or not scf_text:
                    pending.append({**identity, "reason": "detalles_flex_pendientes"})
        return orders, evidence, excluded, pending

    @staticmethod
    def _check(name: str, result: Mapping[str, Any], verified: str) -> dict[str, Any]:
        ok = result["complete"] and result["expected_count"] == result["observed_count"]
        return {
            "name": name,
            "ok": ok,
            "verified": verified if ok else "",
            "missing": "" if ok else "vista_o_paginacion",
            "reason": result["reason"],
            "raw_ref": "sha256:" + _sha(result["pages"]),
            "expected_count": result["expected_count"],
            "observed_count": result["observed_count"],
            "pagination": {"complete": result["complete"], "pages": result["pages"]},
        }

    def collect(self, source_key: str, cut_at: datetime) -> SourceReport:
        if source_key not in SOURCE_VIEWS:
            raise ValueError("fuente Amazon desconocida")
        if cut_at.tzinfo is None or cut_at.utcoffset() is None:
            raise ValueError("corte sin zona")
        first_seen = _now()
        checks = [
            self._check(VIEW_NAMES[queue], self._view_result(queue), "vista de plataforma")
            for queue in SOURCE_VIEWS[source_key]
        ]
        required = self._required_details(source_key)
        verified = sum(
            self._detail_path(key).exists()
            and _read(self._detail_path(key)).get("verified") is True
            for key in required
        )
        detail_result = {
            "complete": verified == len(required),
            "expected_count": len(required),
            "observed_count": verified,
            "pages": [],
            "reason": "" if verified == len(required) else "detalles pendientes",
        }
        checks.append(self._check("details", detail_result, "detalles de plataforma"))
        if source_key == "amazon_seller_flex":
            orders, evidence, excluded, pending = self._flex_orders(first_seen)
        elif source_key == "amazon_mx_easy":
            orders, evidence, excluded, pending = self._easy_orders(first_seen)
        else:
            orders, evidence, pending = self._self_orders(source_key, first_seen)
            excluded = []
        if source_key in {"amazon_mx_easy", "amazon_seller_flex"}:
            expected_ids = set()
            for queue in SOURCE_VIEWS[source_key]:
                for page in range(1, 21):
                    path = self._view_path(queue, page)
                    if path.exists() and _read(path).get("verified") is True:
                        expected_ids.update(_oids(str(_read(path).get("txt") or "")))
            classified = {row["native_id_sha256"] for row in [*evidence, *excluded]}
            unknown = any(
                row["reason"] in {"accion_easy_no_reconocida", "estado_flex_no_reconocido"}
                for row in pending
            )
            action_result = {
                "complete": len(expected_ids) == len(classified) and not unknown,
                "expected_count": len(expected_ids),
                "observed_count": len(classified),
                "pages": [],
                "reason": "acción o estado no reconocido" if unknown else "",
            }
            checks.append(self._check("actions", action_result, "acciones de plataforma"))
        orders = list(
            {
                json.dumps(order, ensure_ascii=False, sort_keys=True): order for order in orders
            }.values()
        )
        durable = all(check["ok"] for check in checks)
        report = SourceReport.from_dict(
            {
                "key": source_key,
                "checks": checks,
                "orders": orders,
                "received_at": first_seen,
                "durable": durable,
                "reason": "" if durable else "captura Amazon incompleta",
            }
        )
        self._checks = checks
        action_counts = {"orders": len(orders), "excluded": len(excluded), "pending": len(pending)}
        _write(
            self.root / "evidence" / (source_key + ".json"),
            {
                "source_key": source_key,
                "checks": checks,
                "orders": evidence,
                "excluded": excluded,
                "pending": pending,
                "action_counts": action_counts,
                "capture": _read(self.root / "capture-result.json")
                if (self.root / "capture-result.json").exists()
                else {},
            },
        )
        return report

    def payload(self, report: SourceReport) -> dict[str, Any]:
        payload = report.as_dict()
        payload["checks"] = self._checks
        return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="mode", required=True)
    capture_parser = subparsers.add_parser("capture")
    capture_parser.add_argument("--snapshot-dir", required=True, type=Path)
    capture_parser.add_argument("--resume-from", type=Path)
    capture_parser.add_argument("--sources", required=True)
    collect_parser = subparsers.add_parser("collect")
    collect_parser.add_argument("source_key", choices=tuple(SOURCE_VIEWS))
    collect_parser.add_argument("--snapshot-dir", required=True, type=Path)
    collect_parser.add_argument("--cut-at", required=True)
    args = parser.parse_args()
    collector = AmazonCollector(args.snapshot_dir)
    if args.mode == "capture":
        result = collector.capture(args.sources.split(","), resume_from=args.resume_from)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["status"] == "complete" else 2
    report = collector.collect(
        args.source_key, datetime.fromisoformat(args.cut_at.replace("Z", "+00:00"))
    )
    print(json.dumps(collector.payload(report), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
