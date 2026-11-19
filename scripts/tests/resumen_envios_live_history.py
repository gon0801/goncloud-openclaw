#!/usr/bin/env python3
import copy
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.resumen_envios import cli
import scripts.resumen_envios.live_history as live_history
from scripts.resumen_envios.domain import NoticeKey, OrderKey, SOURCE_KEYS
from scripts.resumen_envios.live_channels import LiveTransport
from scripts.resumen_envios.live_history import (
    ForbiddenTransport,
    classify_history_entry,
    import_history,
    preview_live,
    run_live,
)
from scripts.resumen_envios.live_sources import LiveSourceCollector
from scripts.resumen_envios.service import CutService
from scripts.resumen_envios.store import Store
from scripts.tests.resumen_envios_live_sources import ScriptedRunner


CUT = {
    "kind": "principal",
    "local_date": "2026-11-18",
    "scheduled_at": "2026-11-18T18:30:00-07:00",
}
LATER_CUT = {
    "kind": "principal",
    "local_date": "2026-11-19",
    "scheduled_at": "2026-11-19T18:30:00-07:00",
}
EXACT_HISTORY = {
    "subject": {
        "kind": "order",
        "order": {"platform": "amazon", "account": "mx", "native_id": "A"},
        "line": None,
    },
    "channel": "email",
    "recipient": "operation",
    "receipt": "provider-receipt-A",
}


def seed_continuous_coverage(store):
    for channel, recipient in live_history.WATERMARK_RECIPIENTS:
        store.watermark(channel, recipient, "2026-11-18T18:00:00-07:00")


def preview_service_with_forbidden_transport():
    temporary_directory = tempfile.TemporaryDirectory(prefix="resumen-envios-live-preview-")
    state_dir = Path(temporary_directory.name)
    service = CutService(
        Store(state_dir / "ledger.sqlite"),
        ForbiddenTransport(),
        state_dir / "locks",
    )
    seed_continuous_coverage(service.store)
    service.state_dir = state_dir
    service.temporary_directory = temporary_directory
    return service


class AcceptingRunner:
    def __init__(self):
        self.calls = []

    def __call__(self, request):
        self.calls.append(copy.deepcopy(request))
        if request["channel"] == "email":
            return {
                "ok": True,
                "sent": [
                    {
                        "message_id": "email-" + request["attempt_id"],
                        "subject": request["subject"],
                        "recipient": request["recipient"],
                    }
                ],
                "drafts": [],
            }
        return {"ok": True, "message_id": "telegram-" + request["attempt_id"]}


class HistoryTest(unittest.TestCase):
    def test_history_without_exact_dimensions_stays_ambiguous(self):
        assertion = classify_history_entry({"id": "A", "channel": "telegram"})
        self.assertEqual("AMBIGUOUS", assertion.confidence)
        self.assertIsNone(assertion.subject)
        self.assertEqual("telegram", assertion.channel)

    def test_history_with_native_subject_and_receipt_is_exact(self):
        assertion = classify_history_entry(EXACT_HISTORY)
        self.assertEqual("CONFIRMED_EXACT", assertion.confidence)
        self.assertEqual("A", assertion.subject.order.native_id)
        self.assertEqual("email", assertion.channel)
        self.assertEqual("operation", assertion.recipient)
        self.assertEqual("provider-receipt-A", assertion.receipt)

    def test_photo_history_requires_one_native_line(self):
        exact = copy.deepcopy(EXACT_HISTORY)
        exact["subject"].update(
            kind="photo",
            line={"native_line_id": "LINE-A"},
            channel="telegram",
            recipient="jorge",
        )
        exact.update(channel="telegram", recipient="jorge")
        self.assertEqual("CONFIRMED_EXACT", classify_history_entry(exact).confidence)

        ambiguous = copy.deepcopy(exact)
        ambiguous["subject"]["line"] = None
        self.assertEqual("AMBIGUOUS", classify_history_entry(ambiguous).confidence)

        ambiguous["subject"]["line"] = {"native_line_id": ["LINE-A", "LINE-B"]}
        self.assertEqual("AMBIGUOUS", classify_history_entry(ambiguous).confidence)

    def test_conflicting_dimensions_are_contradictory(self):
        raw = copy.deepcopy(EXACT_HISTORY)
        raw["subject"]["channel"] = "telegram"
        self.assertEqual("CONTRADICTORY", classify_history_entry(raw).confidence)

    def test_malformed_native_subject_is_unreadable(self):
        raw = copy.deepcopy(EXACT_HISTORY)
        raw["subject"] = []
        self.assertEqual("UNREADABLE", classify_history_entry(raw).confidence)
        self.assertEqual("UNREADABLE", classify_history_entry(None).confidence)

    def test_history_import_closes_only_exact_coverage_without_delivery(self):
        ambiguous = copy.deepcopy(EXACT_HISTORY)
        ambiguous["subject"]["order"]["native_id"] = "B"
        del ambiguous["receipt"]
        with tempfile.TemporaryDirectory(prefix="resumen-envios-history-") as directory:
            store = Store(Path(directory) / "ledger.sqlite")
            try:
                assertions = import_history(store, [EXACT_HISTORY, ambiguous])
                exact_notice = assertions[0].subject
                ambiguous_notice = assertions[1].subject
                self.assertEqual("CONFIRMED", store.coverage(exact_notice, CUT["scheduled_at"]))
                self.assertEqual("UNKNOWN", store.coverage(ambiguous_notice, CUT["scheduled_at"]))
                self.assertEqual([], store.pending_units())
            finally:
                store.close()


class LiveModesTest(unittest.TestCase):
    def collector(self, mutate=None):
        return LiveSourceCollector(runner=ScriptedRunner("sources.json", mutate))

    def test_live_preview_cannot_send(self):
        service = preview_service_with_forbidden_transport()
        self.addCleanup(service.temporary_directory.cleanup)
        with (
            patch.object(live_history, "_open_service", return_value=service),
            patch.object(live_history, "LiveSourceCollector", return_value=self.collector()),
        ):
            result = preview_live(CUT, service.state_dir)
        self.assertEqual([], result["outbox"])
        self.assertTrue(result["view"]["units"])
        self.assertTrue(all(unit["state"] == "planned" for unit in result["view"]["units"]))

    def test_live_preview_forwards_explicit_collector_commands(self):
        service = preview_service_with_forbidden_transport()
        self.addCleanup(service.temporary_directory.cleanup)
        commands = {key: ("readonly-collector", key) for key in SOURCE_KEYS}
        with (
            patch.object(live_history, "_open_service", return_value=service),
            patch.object(
                live_history, "LiveSourceCollector", return_value=self.collector()
            ) as collector,
        ):
            preview_live(CUT, service.state_dir, commands=commands)
        collector.assert_called_once_with(commands=commands)

    def test_watermark_requires_continuous_complete_preview(self):
        future_notice = NoticeKey.for_order(
            OrderKey(platform="amazon", account="mx", native_id="NEW"),
            "email",
            "operation",
        )
        with tempfile.TemporaryDirectory(prefix="resumen-envios-watermark-") as directory:
            state_dir = Path(directory)
            with patch.object(live_history, "LiveSourceCollector", return_value=self.collector()):
                preview_live(CUT, state_dir)
            store = Store(state_dir / "ledger.sqlite")
            try:
                self.assertEqual(
                    "NOT_OPENED_VERIFIED",
                    store.coverage(future_notice, "2026-11-18T18:31:00-07:00"),
                )
                self.assertEqual(
                    "UNKNOWN", store.coverage(future_notice, "2026-11-18T18:29:00-07:00")
                )
            finally:
                store.close()

    def test_incomplete_preview_does_not_set_watermark(self):
        def fail_easy(data):
            data["amazon_mx_easy"]["returncode"] = 9

        notice = NoticeKey.for_order(
            OrderKey(platform="amazon", account="mx", native_id="NEW"),
            "email",
            "operation",
        )
        with tempfile.TemporaryDirectory(prefix="resumen-envios-incomplete-") as directory:
            state_dir = Path(directory)
            with patch.object(
                live_history,
                "LiveSourceCollector",
                return_value=self.collector(fail_easy),
            ):
                result = preview_live(CUT, state_dir)
            self.assertFalse(result["view"]["assessment"]["complete"])
            store = Store(state_dir / "ledger.sqlite")
            try:
                self.assertEqual("UNKNOWN", store.coverage(notice, "2026-11-18T18:31:00-07:00"))
            finally:
                store.close()

    def test_run_live_recovers_plans_delivers_and_closes_with_live_transport(self):
        runner = AcceptingRunner()
        transport = LiveTransport(runner=runner)
        with tempfile.TemporaryDirectory(prefix="resumen-envios-run-") as directory:
            store = Store(Path(directory) / "ledger.sqlite")
            seed_continuous_coverage(store)
            store.close()
            with (
                patch.object(live_history, "LiveSourceCollector", return_value=self.collector()),
                patch.object(live_history, "LiveTransport", return_value=transport),
            ):
                result = run_live(CUT, Path(directory))
        self.assertEqual("complete", result["view"]["cut"]["state"])
        self.assertTrue(result["view"]["units"])
        self.assertTrue(all(unit["state"] == "confirmed" for unit in result["view"]["units"]))
        self.assertTrue(runner.calls)
        self.assertTrue(all(call["operation"] == "send" for call in runner.calls))
        self.assertTrue(all("recipients" not in call for call in runner.calls))
        self.assertEqual(
            sorted(SOURCE_KEYS),
            sorted(source["source_key"] for source in result["view"]["sources"]),
        )


class CoverageRegressionTest(unittest.TestCase):
    def collector(self, mutate=None):
        return LiveSourceCollector(runner=ScriptedRunner("sources.json", mutate))

    def preview(self, cut, state_dir, mutate=None):
        with patch.object(
            live_history,
            "LiveSourceCollector",
            return_value=self.collector(mutate),
        ):
            return preview_live(cut, state_dir)

    def notice(self, channel="email", recipient="operation", native_id="NEW"):
        return NoticeKey.for_order(
            OrderKey(platform="amazon", account="mx", native_id=native_id),
            channel,
            recipient,
        )

    @staticmethod
    def fail_easy(data):
        data["amazon_mx_easy"]["returncode"] = 9

    def test_complete_then_incomplete_records_gap_without_revoking_satisfied(self):
        with tempfile.TemporaryDirectory(prefix="resumen-envios-gap-") as directory:
            state_dir = Path(directory)
            store = Store(state_dir / "ledger.sqlite")
            import_history(store, [EXACT_HISTORY])
            store.close()
            self.preview(CUT, state_dir)
            self.preview(LATER_CUT, state_dir, self.fail_easy)
            store = Store(state_dir / "ledger.sqlite")
            try:
                for first_seen_at in (
                    "2026-11-19T18:29:00-07:00",
                    "2026-11-19T18:30:00-07:00",
                ):
                    with self.subTest(first_seen_at=first_seen_at):
                        self.assertEqual(
                            "UNKNOWN",
                            store.coverage(self.notice(), first_seen_at),
                        )
                self.assertEqual(
                    "NOT_OPENED_VERIFIED",
                    store.coverage(self.notice(), "2026-11-19T18:31:00-07:00"),
                )
                satisfied = NoticeKey.for_order(
                    OrderKey(platform="amazon", account="mx", native_id="A"),
                    "email",
                    "operation",
                )
                self.assertEqual(
                    "CONFIRMED",
                    store.coverage(satisfied, LATER_CUT["scheduled_at"]),
                )
            finally:
                store.close()

    def test_out_of_order_complete_previews_never_move_watermark_backwards(self):
        with tempfile.TemporaryDirectory(prefix="resumen-envios-order-preview-") as directory:
            state_dir = Path(directory)
            self.preview(LATER_CUT, state_dir)
            self.preview(CUT, state_dir)
            store = Store(state_dir / "ledger.sqlite")
            try:
                self.assertEqual(
                    "UNKNOWN",
                    store.coverage(self.notice(), "2026-11-19T18:00:00-07:00"),
                )
                self.assertEqual(
                    "NOT_OPENED_VERIFIED",
                    store.coverage(self.notice(), "2026-11-19T18:31:00-07:00"),
                )
            finally:
                store.close()

    def test_ambiguity_without_channel_blocks_every_watermarked_recipient(self):
        raw = copy.deepcopy(EXACT_HISTORY)
        del raw["channel"]
        with tempfile.TemporaryDirectory(prefix="resumen-envios-no-channel-") as directory:
            store = Store(Path(directory) / "ledger.sqlite")
            try:
                import_history(store, [raw])
                store.watermark("email", "operation", "2026-11-18T18:00:00-07:00")
                store.watermark("telegram", "david", "2026-11-18T18:00:00-07:00")
                for channel, recipient in (("email", "operation"), ("telegram", "david")):
                    with self.subTest(channel=channel, recipient=recipient):
                        self.assertEqual(
                            "UNKNOWN",
                            store.coverage(
                                self.notice(channel, recipient, native_id="A"),
                                "2026-11-18T18:31:00-07:00",
                            ),
                        )
            finally:
                store.close()

    def test_contradictory_evidence_blocks_watermark_for_same_native_order(self):
        raw = copy.deepcopy(EXACT_HISTORY)
        raw["subject"].update(channel="telegram", recipient="david")
        with tempfile.TemporaryDirectory(prefix="resumen-envios-contradictory-") as directory:
            store = Store(Path(directory) / "ledger.sqlite")
            try:
                import_history(store, [raw])
                store.watermark("email", "operation", "2026-11-18T18:00:00-07:00")
                store.watermark("telegram", "david", "2026-11-18T18:00:00-07:00")
                for channel, recipient in (("email", "operation"), ("telegram", "david")):
                    with self.subTest(channel=channel, recipient=recipient):
                        self.assertEqual(
                            "UNKNOWN",
                            store.coverage(
                                self.notice(channel, recipient, native_id="A"),
                                "2026-11-18T18:31:00-07:00",
                            ),
                        )
            finally:
                store.close()

    def test_exact_and_ambiguous_imports_converge_in_both_orders(self):
        ambiguous = copy.deepcopy(EXACT_HISTORY)
        del ambiguous["receipt"]
        for exact_first in (False, True):
            with self.subTest(exact_first=exact_first):
                with tempfile.TemporaryDirectory(prefix="resumen-envios-import-order-") as directory:
                    store = Store(Path(directory) / "ledger.sqlite")
                    try:
                        entries = [EXACT_HISTORY, ambiguous]
                        if not exact_first:
                            entries.reverse()
                        import_history(store, entries)
                        satisfied = NoticeKey.for_order(
                            OrderKey(platform="amazon", account="mx", native_id="A"),
                            "email",
                            "operation",
                        )
                        self.assertEqual(
                            "CONFIRMED",
                            store.coverage(satisfied, CUT["scheduled_at"]),
                        )
                    finally:
                        store.close()

    def test_open_and_satisfied_upgrades_do_not_depend_on_import_order(self):
        scenarios = (
            (("unknown", "open"), "OPEN_KNOWN"),
            (("open", "unknown"), "OPEN_KNOWN"),
            (("unknown", "satisfied"), "CONFIRMED"),
            (("satisfied", "unknown"), "CONFIRMED"),
            (("open", "satisfied"), "CONFIRMED"),
            (("satisfied", "open"), "CONFIRMED"),
        )
        for states, expected in scenarios:
            with self.subTest(states=states):
                with tempfile.TemporaryDirectory(prefix="resumen-envios-state-order-") as directory:
                    store = Store(Path(directory) / "ledger.sqlite")
                    try:
                        notice = NoticeKey.for_order(
                            OrderKey(platform="amazon", account="mx", native_id="A"),
                            "email",
                            "operation",
                        )
                        for state in states:
                            store.import_notice(notice, state, "regresión", state)
                        self.assertEqual(expected, store.coverage(notice, CUT["scheduled_at"]))
                    finally:
                        store.close()


class LiveCliTest(unittest.TestCase):
    def arguments(self, mode, state_dir, include_config=True):
        arguments = [
            mode,
            "principal",
            "--state-dir",
            str(state_dir),
            "--local-date",
            CUT["local_date"],
            "--at",
            CUT["scheduled_at"],
        ]
        if include_config:
            config = Path(state_dir) / "collectors.json"
            config.write_text(
                json.dumps({key: ["readonly-collector", key] for key in SOURCE_KEYS}),
                encoding="utf-8",
            )
            arguments.extend(["--collector-config", str(config)])
        return arguments

    def test_preview_live_cli_requires_explicit_readonly_opt_in(self):
        with tempfile.TemporaryDirectory(prefix="resumen-envios-cli-") as directory:
            with (
                patch.dict(os.environ, {"RESUMEN_ENVIOS_LIVE_READONLY": "0"}),
                patch.object(cli, "preview_live") as preview,
                redirect_stderr(io.StringIO()),
            ):
                status = cli.main(self.arguments("preview-live", directory))
        self.assertEqual(2, status)
        preview.assert_not_called()

    def test_preview_live_cli_passes_explicit_cut_and_state(self):
        with tempfile.TemporaryDirectory(prefix="resumen-envios-cli-") as directory:
            output = io.StringIO()
            with (
                patch.dict(os.environ, {"RESUMEN_ENVIOS_LIVE_READONLY": "1"}),
                patch.object(cli, "preview_live", return_value={"view": {}, "outbox": []}) as preview,
                redirect_stdout(output),
            ):
                status = cli.main(self.arguments("preview-live", directory))
        self.assertEqual(0, status)
        self.assertEqual({"view": {}, "outbox": []}, json.loads(output.getvalue()))
        called_cut, called_state = preview.call_args.args
        self.assertEqual(CUT, called_cut)
        self.assertEqual(Path(directory), called_state)
        self.assertEqual(
            {key: ("readonly-collector", key) for key in SOURCE_KEYS},
            preview.call_args.kwargs["commands"],
        )

    def test_live_cli_requires_explicit_collector_config(self):
        with tempfile.TemporaryDirectory(prefix="resumen-envios-cli-") as directory:
            with (
                patch.dict(os.environ, {"RESUMEN_ENVIOS_LIVE_READONLY": "1"}),
                patch.object(
                    cli, "preview_live", return_value={"view": {}, "outbox": []}
                ) as preview,
                redirect_stderr(io.StringIO()),
                redirect_stdout(io.StringIO()),
            ):
                with self.assertRaises(SystemExit) as stopped:
                    cli.main(self.arguments("preview-live", directory, include_config=False))
        self.assertEqual(2, stopped.exception.code)
        preview.assert_not_called()

    def test_run_live_cli_is_an_explicit_separate_mode(self):
        with tempfile.TemporaryDirectory(prefix="resumen-envios-cli-") as directory:
            output = io.StringIO()
            with (
                patch.object(cli, "run_live", return_value={"view": {"cut": {"state": "complete"}}}) as run,
                redirect_stdout(output),
            ):
                status = cli.main(self.arguments("run-live", directory))
        self.assertEqual(0, status)
        self.assertEqual(CUT, run.call_args.args[0])
        self.assertEqual(Path(directory), run.call_args.args[1])
        self.assertEqual("complete", json.loads(output.getvalue())["view"]["cut"]["state"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
