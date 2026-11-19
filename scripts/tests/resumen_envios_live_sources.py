#!/usr/bin/env python3
import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
from pathlib import Path
import subprocess
import threading
import time
import unittest

from scripts.resumen_envios.live_sources import (
    LiveSourceCollector,
    normalize_chats,
    normalize_orders,
)
from scripts.resumen_envios.policy import source_assessment


CUT_AT = datetime.fromisoformat("2026-11-18T18:30:00-07:00")
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "resumen-envios" / "live"


class ScriptedRunner:
    def __init__(self, fixture_name, mutate=None):
        self.data = json.loads((FIXTURES / fixture_name).read_text(encoding="utf-8"))
        if mutate:
            mutate(self.data)

    def __call__(self, argv, capture_output, text, timeout):
        if not capture_output or not text or timeout != 60:
            raise AssertionError("contrato de subprocess.run no respetado")
        response = self.data[argv[0]]
        return subprocess.CompletedProcess(
            args=argv,
            returncode=response["returncode"],
            stdout=json.dumps(response["stdout"]),
            stderr="",
        )


class TrackingRunner(ScriptedRunner):
    def __init__(self):
        super().__init__("sources.json")
        self.active = 0
        self.maximum_active = 0
        self.state_lock = threading.Lock()

    def __call__(self, argv, capture_output, text, timeout):
        with self.state_lock:
            self.active += 1
            self.maximum_active = max(self.maximum_active, self.active)
        try:
            time.sleep(0.02)
            return super().__call__(argv, capture_output, text, timeout)
        finally:
            with self.state_lock:
                self.active -= 1


class LiveSourcesTest(unittest.TestCase):
    def setUp(self):
        self.collector = LiveSourceCollector(runner=ScriptedRunner("sources.json"))

    def assert_failed_report(self, report):
        self.assertFalse(report.durable)
        self.assertEqual("", report.received_at)
        self.assertEqual((), report.orders)
        self.assertTrue(report.checks)
        self.assertTrue(all(not check.ok for check in report.checks))

    def test_easy_requires_generated_guides(self):
        report = self.collector.collect("amazon_mx_easy", CUT_AT)
        self.assertEqual("amazon_mx_easy", report.key)
        self.assertEqual({"unshipped", "pending", "guides"}, {check.name for check in report.checks})
        self.assertTrue(all(check.ok for check in report.checks))

    def test_ml_actions_have_visible_id_and_internal_identity(self):
        pack = self.collector.collect("ml_pack", CUT_AT)
        confirm = self.collector.collect("ml_confirm", CUT_AT)
        self.assertEqual("PANEL-PACK", pack.orders[0].visible_id)
        self.assertNotEqual(pack.orders[0].key.native_id, pack.orders[0].visible_id)
        self.assertEqual("pack", pack.orders[0].action)
        self.assertEqual("confirm", confirm.orders[0].action)

    def test_normalizes_platform_fields_lines_and_customization(self):
        report = self.collector.collect("amazon_mx_easy", CUT_AT)
        order = report.orders[0]
        self.assertEqual("amazon", order.key.platform)
        self.assertEqual("mx", order.key.account)
        self.assertEqual("AMZ-EASY-INTERNAL", order.key.native_id)
        self.assertEqual("amazon_mx_easy", order.source_key)
        self.assertEqual("2026-11-19T10:00:00-07:00", order.deadline.raw_value)
        self.assertEqual("America/Vancouver", order.deadline.platform_timezone)
        self.assertEqual("2026-11-19", order.deadline.platform_local_date)
        line = order.lines[0]
        self.assertEqual("AMZ-EASY-LINE-1", line.key.native_line_id)
        self.assertEqual("FIXTURE-EASY-SKU", line.sku)
        self.assertEqual(2, line.quantity)
        self.assertEqual("Texto ficticio", line.customization.text)
        self.assertEqual({"color": "dorado"}, line.customization.options)
        self.assertEqual("fixture://preview-easy", line.customization.preview)

    def test_remaining_amazon_sources_keep_their_platform_action(self):
        expected = {
            "amazon_mx_self": ({"unshipped", "pending"}, "self", "ship"),
            "amazon_us_self": ({"unshipped", "pending"}, "self", "ship"),
            "amazon_seller_flex": ({"flex_all"}, "flex", "waiting_for_pickup"),
        }
        for source_key, (check_names, modality, action) in expected.items():
            with self.subTest(source_key=source_key):
                report = self.collector.collect(source_key, CUT_AT)
                self.assertEqual(check_names, {check.name for check in report.checks})
                self.assertTrue(all(check.ok for check in report.checks))
                self.assertEqual(modality, report.orders[0].modality)
                self.assertEqual(action, report.orders[0].action)

    def test_missing_deadline_and_quantity_are_defects_not_cut_date_substitutes(self):
        def remove_fields(data):
            order = data["amazon_mx_easy"]["stdout"]["orders"][0]
            order["deadline"] = None
            del order["lines"][0]["quantity"]

        collector = LiveSourceCollector(runner=ScriptedRunner("sources.json", remove_fields))
        report = collector.collect("amazon_mx_easy", CUT_AT)
        checks = {check.name: check for check in report.checks}
        self.assertFalse(checks["deadline:AMZ-EASY-INTERNAL"].ok)
        self.assertFalse(checks["quantity:AMZ-EASY-LINE-1"].ok)
        order = report.orders[0]
        self.assertIsNone(order.deadline)
        self.assertIsNone(order.lines[0].quantity)
        self.assertNotEqual(CUT_AT.isoformat(), order.first_seen_at)

    def test_missing_pagination_and_panel_count_mismatch_are_incomplete(self):
        def break_counts(data):
            easy = data["amazon_mx_easy"]["stdout"]["checks"][0]
            easy["pagination"] = {"complete": True}
            pack = data["ml_pack"]["stdout"]["checks"][0]
            pack["expected_count"] = 2
            pack["observed_count"] = 1

        collector = LiveSourceCollector(runner=ScriptedRunner("sources.json", break_counts))
        easy = collector.collect("amazon_mx_easy", CUT_AT)
        pack = collector.collect("ml_pack", CUT_AT)
        self.assertFalse(next(check for check in easy.checks if check.name == "unshipped").ok)
        self.assertFalse(pack.checks[0].ok)

    def test_missing_required_view_creates_a_failed_check(self):
        def remove_guides(data):
            checks = data["amazon_mx_easy"]["stdout"]["checks"]
            checks[:] = [check for check in checks if check["name"] != "guides"]

        collector = LiveSourceCollector(runner=ScriptedRunner("sources.json", remove_guides))
        report = collector.collect("amazon_mx_easy", CUT_AT)
        guides = next(check for check in report.checks if check.name == "guides")
        self.assertFalse(guides.ok)
        self.assertEqual("vista requerida", guides.missing)

    def test_missing_platform_state_or_action_never_defaults_to_pending(self):
        def remove_platform_fields(data):
            order = data["amazon_mx_self"]["stdout"]["orders"][0]
            del order["state"]
            del order["action"]

        collector = LiveSourceCollector(
            runner=ScriptedRunner("sources.json", remove_platform_fields)
        )
        report = collector.collect("amazon_mx_self", CUT_AT)
        self.assertFalse(report.durable)
        self.assertEqual((), report.orders)
        self.assertTrue(all(not check.ok for check in report.checks))

    def test_missing_platform_timezone_never_defaults_to_vancouver(self):
        def remove_timezone(data):
            order = data["amazon_mx_self"]["stdout"]["orders"][0]
            del order["deadline"]["timezone"]

        collector = LiveSourceCollector(runner=ScriptedRunner("sources.json", remove_timezone))
        report = collector.collect("amazon_mx_self", CUT_AT)
        self.assertFalse(report.durable)
        self.assertEqual((), report.orders)
        self.assertTrue(all(not check.ok for check in report.checks))

    def test_missing_or_empty_first_seen_at_never_uses_epoch(self):
        for mode in ("missing", "empty"):
            with self.subTest(mode=mode):
                def remove_first_seen(data, mode=mode):
                    order = data["amazon_mx_self"]["stdout"]["orders"][0]
                    if mode == "missing":
                        del order["first_seen_at"]
                    else:
                        order["first_seen_at"] = ""

                collector = LiveSourceCollector(
                    runner=ScriptedRunner("sources.json", remove_first_seen)
                )
                report = collector.collect("amazon_mx_self", CUT_AT)
                self.assert_failed_report(report)

    def test_missing_or_empty_received_at_never_uses_current_time(self):
        for mode in ("missing", "empty"):
            with self.subTest(mode=mode):
                def remove_received_at(data, mode=mode):
                    payload = data["amazon_mx_self"]["stdout"]
                    if mode == "missing":
                        del payload["received_at"]
                    else:
                        payload["received_at"] = ""

                collector = LiveSourceCollector(
                    runner=ScriptedRunner("sources.json", remove_received_at)
                )
                report = collector.collect("amazon_mx_self", CUT_AT)
                self.assert_failed_report(report)

    def test_every_view_requires_expected_and_observed_counts(self):
        for field in ("expected_count", "observed_count"):
            with self.subTest(field=field):
                def remove_count(data, field=field):
                    del data["amazon_mx_easy"]["stdout"]["checks"][0][field]

                collector = LiveSourceCollector(
                    runner=ScriptedRunner("sources.json", remove_count)
                )
                report = collector.collect("amazon_mx_easy", CUT_AT)
                check = next(check for check in report.checks if check.name == "unshipped")
                self.assertFalse(check.ok)
                self.assertIn("conteo de panel", check.missing)

    def test_ml_requires_nonempty_visible_id(self):
        for mode in ("missing", "empty"):
            with self.subTest(mode=mode):
                def remove_visible_id(data, mode=mode):
                    order = data["ml_pack"]["stdout"]["orders"][0]
                    if mode == "missing":
                        del order["visible_id"]
                    else:
                        order["visible_id"] = "  "

                collector = LiveSourceCollector(
                    runner=ScriptedRunner("sources.json", remove_visible_id)
                )
                report = collector.collect("ml_pack", CUT_AT)
                self.assert_failed_report(report)

    def test_undecodable_subprocess_output_returns_failed_report(self):
        def undecodable(*args, **kwargs):
            raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid fixture")

        collector = LiveSourceCollector(runner=undecodable)
        report = collector.collect("amazon_mx_self", CUT_AT)
        self.assert_failed_report(report)

    def test_orders_must_be_present_and_be_a_list(self):
        for mode in ("missing", "object"):
            with self.subTest(mode=mode):
                def malformed_orders(data, mode=mode):
                    payload = data["amazon_mx_easy"]["stdout"]
                    if mode == "missing":
                        del payload["orders"]
                    else:
                        payload["orders"] = {}

                collector = LiveSourceCollector(
                    runner=ScriptedRunner("sources.json", malformed_orders)
                )
                report = collector.collect("amazon_mx_easy", CUT_AT)
                self.assert_failed_report(report)

    def test_durable_is_false_unless_explicitly_true(self):
        self.assertTrue(self.collector.collect("amazon_mx_easy", CUT_AT).durable)
        for mode in ("missing", "string"):
            with self.subTest(mode=mode):
                def malformed_durable(data, mode=mode):
                    payload = data["amazon_mx_easy"]["stdout"]
                    if mode == "missing":
                        del payload["durable"]
                    else:
                        payload["durable"] = "true"

                collector = LiveSourceCollector(
                    runner=ScriptedRunner("sources.json", malformed_durable)
                )
                report = collector.collect("amazon_mx_easy", CUT_AT)
                self.assertFalse(report.durable)
                self.assertEqual(1, len(report.orders))
                self.assertTrue(all(check.ok for check in report.checks))

    def test_empty_orders_with_valid_checks_are_complete_empty(self):
        def valid_empty(data):
            payload = data["amazon_mx_easy"]["stdout"]
            payload["orders"] = []
            for check in payload["checks"]:
                check["expected_count"] = 0
                check["observed_count"] = 0

        valid = LiveSourceCollector(
            runner=ScriptedRunner("sources.json", valid_empty)
        ).collect("amazon_mx_easy", CUT_AT)
        self.assertTrue(valid.durable)
        self.assertEqual((), valid.orders)
        self.assertTrue(all(check.ok for check in valid.checks))
        status, _, _ = source_assessment(valid, "principal", CUT_AT)
        self.assertEqual("complete_empty", status)

    def test_empty_orders_preserve_failed_and_verified_checks(self):
        def invalid_empty(data):
            payload = data["amazon_mx_easy"]["stdout"]
            payload["orders"] = []
            payload["checks"][0]["ok"] = False

        invalid = LiveSourceCollector(
            runner=ScriptedRunner("sources.json", invalid_empty)
        ).collect("amazon_mx_easy", CUT_AT)
        self.assertTrue(invalid.durable)
        self.assertEqual("2026-11-18T18:31:00-07:00", invalid.received_at)
        self.assertEqual((), invalid.orders)
        checks = {check.name: check for check in invalid.checks}
        self.assertFalse(checks["unshipped"].ok)
        self.assertTrue(checks["pending"].ok)
        self.assertTrue(checks["guides"].ok)
        status, details, _ = source_assessment(invalid, "principal", CUT_AT)
        self.assertEqual("incomplete", status)
        self.assertEqual(["unshipped"], details["missing"])

    def test_failed_collector_returns_incomplete_report_without_rows(self):
        def fail_collection(data):
            data["amazon_mx_self"]["returncode"] = 7

        collector = LiveSourceCollector(runner=ScriptedRunner("sources.json", fail_collection))
        report = collector.collect("amazon_mx_self", CUT_AT)
        self.assertFalse(report.durable)
        self.assertEqual((), report.orders)
        self.assertEqual({"unshipped", "pending"}, {check.name for check in report.checks})
        self.assertTrue(all(not check.ok for check in report.checks))

    def test_amazon_and_flex_share_one_serialized_browser_owner(self):
        runner = TrackingRunner()
        collectors = [LiveSourceCollector(runner=runner), LiveSourceCollector(runner=runner)]
        with ThreadPoolExecutor(max_workers=2) as executor:
            reports = list(
                executor.map(
                    lambda pair: pair[0].collect(pair[1], CUT_AT),
                    zip(collectors, ("amazon_mx_self", "amazon_seller_flex")),
                )
            )
        self.assertTrue(all(all(check.ok for check in report.checks) for report in reports))
        self.assertEqual(1, runner.maximum_active)

    def test_normalize_orders_preserves_native_identity_and_source(self):
        rows = copy.deepcopy(
            ScriptedRunner("sources.json").data["ml_pack"]["stdout"]["orders"]
        )
        orders = normalize_orders("ml_pack", rows)
        self.assertIsInstance(orders, tuple)
        self.assertEqual("ML-INTERNAL-PACK", orders[0].key.native_id)
        self.assertEqual("PANEL-PACK", orders[0].visible_id)
        self.assertEqual("ml_pack", orders[0].source_key)

    def test_normalize_chats_accepts_only_nonempty_selections_of_one_and_two(self):
        for value, expected in (("1", [1]), (" 2 ", [2]), (" 1, 2,1 ", [1, 2])):
            with self.subTest(value=value):
                self.assertEqual(expected, normalize_chats(value))
        for value in ("", " ", ",,", "0", "3", "1,3", "uno"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    normalize_chats(value)


if __name__ == "__main__":
    unittest.main(verbosity=2)
