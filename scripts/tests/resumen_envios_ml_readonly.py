#!/usr/bin/env python3
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import scripts.resumen_envios.ml_readonly as ml_readonly
from scripts.resumen_envios import ml_odoo_credential_helper as credential_helper
from scripts.resumen_envios.live_sources import LiveSourceCollector
from scripts.resumen_envios.ml_readonly import (
    API_BASE,
    CredentialUnavailable,
    MercadoLibreCollector,
    odoo_credentials,
)
from scripts.resumen_envios.policy import assess_sources, source_assessment

CUT_AT = __import__("datetime").datetime.fromisoformat("2026-11-19T18:30:00-06:00")
CREATED = "2026-11-19T10:00:00-06:00"
OLD_CREATED = "2020-01-01T00:00:00-06:00"


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class FakeApi:
    def __init__(self, expired=False, unknown=False, older=False, overflow=False):
        self.expired = expired
        self.unknown = unknown
        self.created = OLD_CREATED if older else CREATED
        self.overflow = overflow
        self.calls = []

    def open(self, request, timeout):
        url = request.full_url
        self.calls.append((request.get_method(), url))
        assert timeout == 45
        path = urlsplit(url).path
        if self.expired:
            raise HTTPError(url, 401, "expired", None, None)
        if path == "/users/me":
            return FakeResponse({"id": 1})
        if path == "/orders/search":
            if self.overflow:
                return FakeResponse({
                    "results": [],
                    "paging": {"total": 201, "limit": 50, "offset": 0},
                })
            offset = int(parse_qs(urlsplit(url).query)["offset"][0])
            ids = [1, 2] if offset == 0 else [3, 4]
            return FakeResponse({
                "results": [{"id": value, "date_created": self.created} for value in ids],
                "paging": {"total": 4, "limit": 50, "offset": offset},
            })
        if path == "/orders/1":
            return FakeResponse({
                "id": 1,
                "pack_id": "V1",
                "status": "paid",
                "date_created": self.created,
                "shipping": {"id": 11},
                "order_items": [{
                    "item": {"id": "ITEM1", "seller_sku": "SKU1"},
                    "quantity": 2,
                }],
            })
        if path == "/orders/2":
            return FakeResponse({
                "id": 2,
                "pack_id": "V2",
                "status": "paid",
                "date_created": self.created,
                "shipping": {},
                "order_items": [],
            })
        if path == "/orders/3":
            return FakeResponse({"id": 3, "status": "cancelled", "date_created": self.created})
        if path == "/orders/4":
            return FakeResponse({
                "id": 4,
                "status": "paid",
                "date_created": self.created,
                "shipping": {"id": 44},
                "order_items": [],
            })
        if path == "/shipments/11":
            if self.unknown:
                return FakeResponse({
                    "status": "unmapped_future_state",
                    "substatus": "new_platform_semantics",
                    "estimated_handling_limit": {"date": "2026-11-20T12:00:00-06:00"},
                })
            return FakeResponse({
                "status": "ready_to_ship",
                "substatus": "ready_to_print",
                "estimated_handling_limit": {"date": "2026-11-20T12:00:00-06:00"},
            })
        if path == "/shipments/44":
            return FakeResponse({"status": "shipped", "substatus": ""})
        raise AssertionError("ruta no prevista")


class MercadoLibreCollectorTest(unittest.TestCase):
    def collector(self, api, evidence_path=None):
        return MercadoLibreCollector(
            credentials=lambda: {"seller_id": "1", "access_token": "dummy"},
            opener=api.open,
            evidence_path=evidence_path,
        )

    def test_get_only_identity_actions_lines_counts_and_pagination(self):
        api = FakeApi()
        with patch.object(ml_readonly, "PAGE_LIMIT", 2), tempfile.TemporaryDirectory(
            prefix="resumen-envios-ml-test-"
        ) as directory:
            evidence = Path(directory) / "pack.json"
            collector = self.collector(api, evidence)
            pack = collector.collect("ml_pack", CUT_AT)
            self.assertTrue(pack.durable)
            self.assertEqual(1, len(pack.orders))
            order = pack.orders[0]
            self.assertEqual("1", order.key.native_id)
            self.assertEqual("V1", order.visible_id)
            self.assertEqual("pack", order.action)
            self.assertEqual("ready_to_ship(ready_to_print)", order.state)
            self.assertEqual("2026-11-20", order.deadline.platform_local_date)
            self.assertEqual(CREATED, order.first_seen_at)
            self.assertEqual("ITEM1", order.lines[0].key.native_line_id)
            self.assertEqual("SKU1", order.lines[0].sku)
            self.assertEqual(2, order.lines[0].quantity)
            self.assertEqual(4, pack.checks[0].expected_count)
            self.assertEqual(4, pack.checks[0].observed_count)
            self.assertTrue(pack.checks[0].ok)
            payload = collector.payload(pack)
            def boundary(argv, capture_output, text, timeout):
                return subprocess.CompletedProcess(
                    argv, 0, stdout=json.dumps(payload), stderr=""
                )

            normalized = LiveSourceCollector(runner=boundary).collect("ml_pack", CUT_AT)
            self.assertTrue(normalized.checks[0].ok)
            redacted = json.loads(evidence.read_text(encoding="utf-8"))
            self.assertTrue(redacted["pagination"]["complete"])
            self.assertEqual(2, len(redacted["pagination"]["pages"]))
            self.assertEqual({"pack": 1, "confirm": 1, "excluded": 2}, redacted["action_counts"])
            self.assertNotIn("V1", evidence.read_text(encoding="utf-8"))
            self.assertNotIn("ITEM1", evidence.read_text(encoding="utf-8"))

            confirm_evidence = Path(directory) / "confirm.json"
            confirm = self.collector(api, confirm_evidence).collect("ml_confirm", CUT_AT)
            self.assertEqual(1, len(confirm.orders))
            self.assertEqual("2", confirm.orders[0].key.native_id)
            self.assertEqual("V2", confirm.orders[0].visible_id)
            self.assertEqual("confirm", confirm.orders[0].action)
            self.assertIsNone(confirm.orders[0].deadline)
            excluded = json.loads(confirm_evidence.read_text(encoding="utf-8"))["excluded"]
            self.assertEqual({"cancelled", "shipped"}, {row["reason"] for row in excluded})

        self.assertTrue(api.calls)
        self.assertTrue(all(method == "GET" for method, _ in api.calls))
        self.assertTrue(all(url.startswith(API_BASE) for _, url in api.calls))
        self.assertFalse(any("oauth" in url or "refresh" in url for _, url in api.calls))

    def test_older_paid_order_is_evaluated_instead_of_disappearing_empty(self):
        api = FakeApi(older=True)
        with patch.object(ml_readonly, "PAGE_LIMIT", 2), tempfile.TemporaryDirectory(
            prefix="resumen-envios-ml-test-"
        ) as directory:
            report = self.collector(api, Path(directory) / "older.json").collect("ml_pack", CUT_AT)
        self.assertEqual(1, len(report.orders))
        self.assertEqual(OLD_CREATED, report.orders[0].first_seen_at)
        status, _, _ = source_assessment(report, "principal", CUT_AT)
        self.assertEqual("complete_with_orders", status)
        self.assertTrue(all("order.date_created.from" not in url for _, url in api.calls))

    def test_cap_overflow_remains_incomplete_instead_of_complete_empty(self):
        api = FakeApi(overflow=True)
        with tempfile.TemporaryDirectory(prefix="resumen-envios-ml-test-") as directory:
            report = self.collector(api, Path(directory) / "overflow.json").collect(
                "ml_confirm", CUT_AT
            )
        self.assertFalse(report.durable)
        self.assertEqual((), report.orders)
        self.assertEqual(201, report.checks[0].expected_count)
        self.assertEqual(0, report.checks[0].observed_count)
        self.assertFalse(report.checks[0].ok)
        status, _, _ = source_assessment(report, "principal", CUT_AT)
        self.assertEqual("incomplete", status)

    def test_unknown_shipment_state_is_undetermined_even_with_valid_deadline(self):
        api = FakeApi(unknown=True)
        with patch.object(ml_readonly, "PAGE_LIMIT", 2), tempfile.TemporaryDirectory(
            prefix="resumen-envios-ml-test-"
        ) as directory:
            evidence = Path(directory) / "unknown.json"
            report = self.collector(api, evidence).collect("ml_pack", CUT_AT)
            redacted = evidence.read_text(encoding="utf-8")
            payload = json.loads(redacted)
        self.assertFalse(report.durable)
        self.assertEqual(1, len(report.orders))
        order = report.orders[0]
        self.assertEqual("undetermined", order.action)
        self.assertEqual("2026-11-20", order.deadline.platform_local_date)
        assessment = assess_sources([report], "principal", CUT_AT)
        self.assertEqual((), assessment.eligible)
        decision = next(item for item in assessment.decisions if item.order.key.native_id == "1")
        self.assertEqual("undetermined", decision.outcome)
        self.assertEqual(1, payload["action_counts"]["undetermined"])
        self.assertEqual("estado_de_envio_no_reconocido", payload["undetermined"][0]["reason"])
        self.assertNotIn("V1", redacted)

    def test_expired_credentials_are_incomplete_without_refresh_or_order_reads(self):
        api = FakeApi(expired=True)
        with tempfile.TemporaryDirectory(prefix="resumen-envios-ml-test-") as directory:
            evidence = Path(directory) / "expired.json"
            report = self.collector(api, evidence).collect("ml_pack", CUT_AT)
            redacted = evidence.read_text(encoding="utf-8")
        self.assertFalse(report.durable)
        self.assertEqual((), report.orders)
        self.assertFalse(report.checks[0].ok)
        self.assertIn("credencial", report.reason)
        status, _, _ = source_assessment(report, "principal", CUT_AT)
        self.assertEqual("incomplete", status)
        self.assertEqual([("GET", API_BASE + "/users/me")], api.calls)
        self.assertNotIn("dummy", redacted)

    def test_missing_credentials_stop_before_any_api_call(self):
        api = FakeApi()
        def missing():
            raise CredentialUnavailable("credencial ausente")

        collector = MercadoLibreCollector(credentials=missing, opener=api.open)
        report = collector.collect("ml_confirm", CUT_AT)
        self.assertFalse(report.durable)
        self.assertEqual((), report.orders)
        self.assertFalse(report.checks[0].ok)
        self.assertEqual([], api.calls)


class CredentialHelperTest(unittest.TestCase):
    def test_select_uses_password_only_on_stdin(self):
        calls = []
        def runner(argv, input, capture_output, text, timeout):
            calls.append((argv, input, capture_output, text, timeout))
            return subprocess.CompletedProcess(argv, 0, stdout="1\n", stderr="")

        result = credential_helper.psql_ro("SELECT id FROM res_company", "db-dummy", runner)
        self.assertEqual("1", result)
        argv, stdin, capture, text, timeout = calls[0]
        self.assertTrue(all("db-dummy" not in part for part in argv))
        self.assertEqual("db-dummy\n", stdin)
        self.assertIn("SELECT id FROM res_company", argv)
        self.assertTrue(capture and text)
        self.assertEqual(60, timeout)

    def test_credential_source_is_sent_over_stdin_not_command_arguments(self):
        calls = []
        def runner(argv, input, capture_output, text, timeout):
            calls.append((argv, input))
            return subprocess.CompletedProcess(
                argv,
                0,
                stdout=json.dumps({"seller_id": "1", "access_token": "dummy"}),
                stderr="",
            )

        credentials = odoo_credentials(runner)
        self.assertEqual({"seller_id": "1", "access_token": "dummy"}, credentials)
        argv, source = calls[0]
        self.assertEqual(["python3", "-"], argv[-2:])
        self.assertTrue(all("dummy" not in part for part in argv))
        self.assertIn("def main()", source)

    def test_psql_command_uses_only_authorized_elevated_select(self):
        calls = []
        def runner(argv, input, capture_output, text, timeout):
            calls.append(argv)
            return subprocess.CompletedProcess(argv, 0, stdout="1\n", stderr="")

        credential_helper.psql_ro("SELECT id FROM res_company", "db-dummy", runner)
        self.assertEqual(
            ["sudo", "-n", "docker", "exec", "-i", "odoo-db-1"],
            calls[0][:6],
        )
        self.assertIn("SELECT id FROM res_company", calls[0])

    def test_helper_rejects_non_select_sql(self):
        with self.assertRaises(ValueError):
            credential_helper.psql_ro("UPDATE res_company SET x=1", "db-dummy", None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
