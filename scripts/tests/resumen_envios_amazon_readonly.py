#!/usr/bin/env python3
import json
import tempfile
import unittest
from pathlib import Path

from scripts.resumen_envios.amazon_readonly import (
    AmazonCollector,
    CaptureTimeout,
    flex_order_url,
    page_url,
    sc_order_url,
)
from scripts.resumen_envios.policy import source_assessment

CUT_AT = __import__("datetime").datetime.fromisoformat("2026-11-19T18:30:00-07:00")
O1 = "000-0000000-0000001"
O2 = "000-0000000-0000002"
O3 = "000-0000000-0000003"
EMPTY = (
    "Manage Orders\nResults per page: 100\n"
    "No orders were found that match the given search criteria."
)


def queue(oids, total=None):
    total = len(oids) if total is None else total
    return (
        "Manage Orders\nOrder ID\n"
        + "\n".join(oids)
        + f"\nShowing orders 1 - {len(oids)} of {total} total orders.\nResults per page: 100"
    )


def detail(oid, action="", deadline=True, line=True):
    return "\n".join(
        [
            "Order details",
            f"Order ID: # {oid}",
            action,
            "Amazon's Ship By:\tFri, Nov 20, 2026 CST" if deadline else "",
            "Order contents",
            "Quantity: 1",
            "SKU: SYNTHETIC-SKU" if line else "",
            "Order Item ID: 9001" if line else "",
        ]
    )


class FakeBrowser:
    def __init__(self, pages, failures=()):
        self.pages = pages
        self.failures = set(failures)
        self.calls = []

    def read(self, url, marker):
        self.calls.append((url, marker))
        if url in self.failures:
            raise CaptureTimeout("timeout")
        if url not in self.pages:
            raise AssertionError("URL inesperada")
        value = self.pages[url]
        if isinstance(value, dict):
            return value
        return {"txt": value, "url": url, "title": "fixture"}


class AmazonReadonlyTest(unittest.TestCase):
    def collector(self, root, browser):
        return AmazonCollector(Path(root), browser=browser)

    def test_easy_shipped_pagination_preserves_actions_and_excludes_delivered(self):
        pages = {
            page_url("MX-EASY-UN", 1): EMPTY,
            page_url("MX-EASY-PEN", 1): EMPTY,
            page_url("MX-EASY-SHIPPED", 1): queue([O1, O3], 3),
            page_url("MX-EASY-SHIPPED", 2): queue([O2], 3),
            sc_order_url("mx", O1): detail(O1, "Waiting for Pick Up"),
            sc_order_url("mx", O2): detail(O2, "Pending Drop off"),
            sc_order_url("mx", O3): detail(O3, "Delivered to Buyer"),
        }
        with tempfile.TemporaryDirectory(prefix="resumen-envios-amazon-test-") as directory:
            collector = self.collector(directory, FakeBrowser(pages))
            collector.capture(("amazon_mx_easy",))
            report = collector.collect("amazon_mx_easy", CUT_AT)
            self.assertTrue(report.durable)
            self.assertEqual(2, len(report.orders))
            self.assertEqual(
                {"waiting_for_pickup", "pending_drop_off"},
                {order.action for order in report.orders},
            )
            self.assertTrue(
                all(order.deadline.platform_local_date == "2026-11-20" for order in report.orders)
            )
            checks = {check.name: check for check in report.checks}
            self.assertEqual(3, checks["guides"].expected_count)
            self.assertEqual(3, checks["guides"].observed_count)
            self.assertTrue(checks["guides"].ok)
            status, _, _ = source_assessment(report, "principal", CUT_AT)
            self.assertEqual("complete_with_orders", status)
            evidence = (Path(directory) / "evidence" / "amazon_mx_easy.json").read_text(
                encoding="utf-8"
            )
            self.assertNotIn(O1, evidence)
            self.assertNotIn(O2, evidence)
            self.assertNotIn(O3, evidence)
            self.assertIn("delivered", evidence)

    def test_empty_easy_guides_require_readable_empty_shipped_view(self):
        with tempfile.TemporaryDirectory(prefix="resumen-envios-amazon-test-") as directory:
            root = Path(directory)
            unreadable = {
                page_url("MX-EASY-UN", 1): EMPTY,
                page_url("MX-EASY-PEN", 1): EMPTY,
                page_url("MX-EASY-SHIPPED", 1): "Loading",
            }
            collector = self.collector(root, FakeBrowser(unreadable))
            collector.capture(("amazon_mx_easy",))
            report = collector.collect("amazon_mx_easy", CUT_AT)
            self.assertFalse(report.durable)
            self.assertEqual((), report.orders)
            self.assertFalse(next(check for check in report.checks if check.name == "guides").ok)
            status, _, _ = source_assessment(report, "principal", CUT_AT)
            self.assertEqual("incomplete", status)

            pages = dict(unreadable)
            pages[page_url("MX-EASY-SHIPPED", 1)] = EMPTY
            second = self.collector(root, FakeBrowser(pages))
            second.capture(("amazon_mx_easy",))
            valid = second.collect("amazon_mx_easy", CUT_AT)
            self.assertTrue(valid.durable)
            status, _, _ = source_assessment(valid, "principal", CUT_AT)
            self.assertEqual("complete_empty", status)

    def test_unknown_easy_action_is_pending_not_eligible_or_empty(self):
        pages = {
            page_url("MX-EASY-UN", 1): EMPTY,
            page_url("MX-EASY-PEN", 1): EMPTY,
            page_url("MX-EASY-SHIPPED", 1): queue([O1], 1),
            sc_order_url("mx", O1): detail(O1, "New platform action"),
        }
        with tempfile.TemporaryDirectory(prefix="resumen-envios-amazon-test-") as directory:
            collector = self.collector(directory, FakeBrowser(pages))
            collector.capture(("amazon_mx_easy",))
            report = collector.collect("amazon_mx_easy", CUT_AT)
            self.assertEqual((), report.orders)
            self.assertFalse(report.durable)
            status, _, _ = source_assessment(report, "principal", CUT_AT)
            self.assertEqual("incomplete", status)
            evidence = json.loads(
                (Path(directory) / "evidence" / "amazon_mx_easy.json").read_text(encoding="utf-8")
            )
            self.assertEqual("accion_easy_no_reconocida", evidence["pending"][0]["reason"])

    def test_mx_self_counts_deadlines_lines_and_pending(self):
        pages = {
            page_url("MX-SELF-UN", 1): queue([O1], 1),
            page_url("MX-SELF-PEN", 1): EMPTY,
            sc_order_url("mx", O1): detail(O1),
        }
        with tempfile.TemporaryDirectory(prefix="resumen-envios-amazon-test-") as directory:
            collector = self.collector(directory, FakeBrowser(pages))
            collector.capture(("amazon_mx_self",))
            report = collector.collect("amazon_mx_self", CUT_AT)
            self.assertTrue(report.durable)
            self.assertEqual("ship", report.orders[0].action)
            self.assertEqual("2026-11-20", report.orders[0].deadline.platform_local_date)
            self.assertEqual("9001", report.orders[0].lines[0].key.native_line_id)
            self.assertEqual(1, report.orders[0].lines[0].quantity)
            status, _, _ = source_assessment(report, "principal", CUT_AT)
            self.assertEqual("complete_with_orders", status)

    def test_us_new_layout_counts_and_platform_deadline(self):
        pages = {
            page_url("US-SELF-UN", 1): "Manage Orders\nNo results",
            page_url("US-SELF-PEN", 1): "Manage Orders (1)\n" + O1 + "\nShip by | Delivery date",
            sc_order_url("us", O1): detail(O1),
        }
        with tempfile.TemporaryDirectory(prefix="resumen-envios-amazon-test-") as directory:
            collector = self.collector(directory, FakeBrowser(pages))
            collector.capture(("amazon_us_self",))
            report = collector.collect("amazon_us_self", CUT_AT)
            self.assertTrue(report.durable)
            self.assertEqual("us", report.orders[0].key.account)
            self.assertEqual("America/Vancouver", report.orders[0].deadline.platform_timezone)
            checks = {check.name: check for check in report.checks}
            self.assertEqual(1, checks["pending"].expected_count)

    def test_flex_resume_preserves_verified_pages_then_finishes(self):
        legacy_census = {
            "FLEX-ALL": {"txt": f"Número de pedido\n{O1}\nID de envío: S1\nEmpaquetado\nPendiente"}
        }
        legacy_details = {
            "FLEX-S1": {
                "txt": (
                    f"Detalles del pedido\nNúmero de pedido: {O1}\n"
                    "Se espera a las 20 Nov 2026, 12:00 PM\n"
                    "SKU\nFLEX-SKU\tPRIME\t1"
                )
            }
        }
        with tempfile.TemporaryDirectory(prefix="resumen-envios-amazon-test-") as directory:
            root = Path(directory)
            legacy = root / "legacy"
            legacy.mkdir()
            (legacy / "census_sc_fake_20h.json").write_text(
                json.dumps(legacy_census), encoding="utf-8"
            )
            (legacy / "details_fake_20h.partial.json").write_text(
                json.dumps(legacy_details), encoding="utf-8"
            )
            pages = {
                page_url("FLEX-ALL", 2): "Número de pedido\nTodos los pedidos\nSin resultados",
                sc_order_url("mx", O1): detail(O1),
            }
            first = self.collector(
                root / "state", FakeBrowser(pages, failures={sc_order_url("mx", O1)})
            )
            first.capture(("amazon_seller_flex",), resume_from=legacy)
            result = json.loads(
                (root / "state" / "capture-result.json").read_text(encoding="utf-8")
            )
            self.assertEqual("incomplete", result["status"])
            self.assertEqual(1, result["verified_details"])
            self.assertEqual(1, result["missing_details"])
            incomplete = first.collect("amazon_seller_flex", CUT_AT)
            self.assertFalse(incomplete.durable)

            second = self.collector(root / "state", FakeBrowser(pages))
            second.capture(("amazon_seller_flex",))
            complete = second.collect("amazon_seller_flex", CUT_AT)
            self.assertTrue(complete.durable)
            self.assertEqual("waiting_for_pickup", complete.orders[0].action)
            self.assertEqual("FLEX-SKU", complete.orders[0].lines[0].sku)
            self.assertEqual("9001", complete.orders[0].lines[0].key.native_line_id)
            self.assertEqual("2026-11-20", complete.orders[0].deadline.platform_local_date)

    def test_flex_pagination_end_proves_single_page(self):
        text = f"Número de pedido\n{O1}\nID de envío: S1\nEmpaquetado\nPendiente"
        pages = {
            page_url("FLEX-ALL", 1): text,
            page_url("FLEX-ALL", 2): {"txt": text, "pagination_end": True},
            flex_order_url("S1"): (
                f"Detalles del pedido\nNúmero de pedido: {O1}\n"
                "Se espera a las 20 Nov 2026, 12:00 PM\nSKU\nFLEX-SKU\tPRIME\t1"
            ),
            sc_order_url("mx", O1): detail(O1),
        }
        with tempfile.TemporaryDirectory(prefix="resumen-envios-amazon-test-") as directory:
            collector = self.collector(directory, FakeBrowser(pages))
            collector.capture(("amazon_seller_flex",))
            report = collector.collect("amazon_seller_flex", CUT_AT)
            self.assertTrue(report.durable)
            self.assertEqual(1, len(report.orders))

    def test_missing_self_detail_fields_stay_incomplete_without_substitutes(self):
        pages = {
            page_url("MX-SELF-UN", 1): queue([O1], 1),
            page_url("MX-SELF-PEN", 1): EMPTY,
            sc_order_url("mx", O1): detail(O1, deadline=False, line=False),
        }
        with tempfile.TemporaryDirectory(prefix="resumen-envios-amazon-test-") as directory:
            collector = self.collector(directory, FakeBrowser(pages))
            collector.capture(("amazon_mx_self",))
            report = collector.collect("amazon_mx_self", CUT_AT)
            self.assertEqual((), report.orders[0].lines)
            self.assertIsNone(report.orders[0].deadline)
            status, _, _ = source_assessment(report, "principal", CUT_AT)
            self.assertEqual("incomplete", status)


if __name__ == "__main__":
    unittest.main(verbosity=2)
