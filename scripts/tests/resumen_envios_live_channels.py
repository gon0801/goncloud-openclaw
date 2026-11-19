#!/usr/bin/env python3
import copy
import json
import subprocess
import sys
import unittest

from scripts.resumen_envios.live_channels import LiveTransport
from scripts.resumen_envios.live_sku import SkuLookup


TELEGRAM_UNIT = {
    "id": "unit-1",
    "channel": "telegram",
    "recipient": "isabel",
    "kind": "summary",
    "ordinal": 1,
    "content": "B",
    "members": ["B"],
}
ATTEMPT = {"id": "attempt-1", "unit_id": "unit-1", "worker_id": "worker-1"}
PHOTO_UNIT = {
    "id": "unit-photo",
    "channel": "telegram",
    "recipient": "jorge",
    "kind": "photo",
    "ordinal": 1,
    "content": "preview-L2",
    "members": ["photo-L2"],
}
PHOTO_ATTEMPT = {"id": "attempt-photo", "unit_id": "unit-photo", "worker_id": "worker-1"}
EMAIL_UNIT = {
    "id": "unit-email",
    "channel": "email",
    "recipient": "operation",
    "kind": "summary",
    "ordinal": 1,
    "content": "<p>B</p>",
    "members": ["B"],
    "subject": "Resumen ficticio",
}
EMAIL_ATTEMPT = {"id": "attempt-email", "unit_id": "unit-email", "worker_id": "worker-1"}

GMAIL_EVIDENCE = {
    "ok": True,
    "sent": [
        {
            "message_id": "gmail-1",
            "subject": "Resumen ficticio",
            "recipient": "operation",
        }
    ],
    "drafts": [],
}
SCENARIOS = {
    "channels.json": {
        "send:telegram": {"ok": True, "message_id": "message-1"},
        "send:photo": {"ok": True, "message_id": "photo-1"},
        "send:email": GMAIL_EVIDENCE,
        "locate:email": GMAIL_EVIDENCE,
        "equivalent": {"ok": True, "confirmed": True, "equivalent": "INTERNAL-1"},
    },
    "lost-response.json": {},
}


class ScriptedRunner:
    def __init__(self, fixture_name):
        self.fixture_name = fixture_name
        self.calls = []
        self.responses = copy.deepcopy(SCENARIOS[fixture_name])

    def __call__(self, request):
        self.calls.append(copy.deepcopy(request))
        if self.fixture_name == "lost-response.json":
            raise subprocess.TimeoutExpired("scripted-helper", 60)
        if request["operation"] == "equivalent":
            key = "equivalent"
        elif request["operation"] == "send" and request["kind"] == "photo":
            key = "send:photo"
        else:
            key = request["operation"] + ":" + request["channel"]
        return copy.deepcopy(self.responses[key])


class LiveChannelsTest(unittest.TestCase):
    def test_telegram_requires_recipient_and_message_id(self):
        runner = ScriptedRunner("channels.json")
        transport = LiveTransport(runner=runner)
        outcome = transport.send(TELEGRAM_UNIT, ATTEMPT)
        self.assertEqual("accepted", outcome.outcome)
        self.assertEqual("message-1", outcome.receipt)
        self.assertEqual(1, len(runner.calls))
        self.assertEqual("isabel", runner.calls[0]["recipient"])
        self.assertEqual(2, runner.calls[0]["chat"])
        self.assertNotIn("recipients", runner.calls[0])
        self.assertNotIn("chats", runner.calls[0])

    def test_telegram_rejects_missing_recipient_before_helper(self):
        runner = ScriptedRunner("channels.json")
        unit = dict(TELEGRAM_UNIT, recipient="")
        outcome = LiveTransport(runner=runner).send(unit, ATTEMPT)
        self.assertEqual("rejected", outcome.outcome)
        self.assertEqual("validacion_previa", outcome.error)
        self.assertEqual([], runner.calls)

    def test_telegram_ok_without_message_id_is_not_acceptance(self):
        runner = ScriptedRunner("channels.json")
        del runner.responses["send:telegram"]["message_id"]
        outcome = LiveTransport(runner=runner).send(TELEGRAM_UNIT, ATTEMPT)
        self.assertEqual("unknown", outcome.outcome)
        self.assertEqual("respuesta_perdida", outcome.error)

    def test_uncertain_result_is_not_acceptance(self):
        runner = ScriptedRunner("lost-response.json")
        outcome = LiveTransport(runner=runner).send(TELEGRAM_UNIT, ATTEMPT)
        self.assertEqual("unknown", outcome.outcome)
        self.assertEqual("respuesta_perdida", outcome.error)

    def test_telegram_chat_selection_is_normalized_and_restrictive(self):
        for selection in ("1", "1,3", ""):
            with self.subTest(selection=selection):
                runner = ScriptedRunner("channels.json")
                transport = LiveTransport(runner=runner, chat_selection=selection)
                outcome = transport.send(TELEGRAM_UNIT, ATTEMPT)
                self.assertEqual("rejected", outcome.outcome)
                self.assertEqual([], runner.calls)

    def test_photo_uses_line_not_only_order(self):
        runner = ScriptedRunner("channels.json")
        transport = LiveTransport(runner=runner)
        outcome = transport.send(PHOTO_UNIT, PHOTO_ATTEMPT)
        self.assertEqual("accepted", outcome.outcome)
        self.assertEqual("L2", runner.calls[-1]["line_id"])
        self.assertEqual("preview-L2", runner.calls[-1]["preview"])
        self.assertEqual("jorge", runner.calls[-1]["recipient"])
        self.assertEqual(1, len(runner.calls))

    def test_photo_uses_native_line_and_preview_from_delivery_unit(self):
        runner = ScriptedRunner("channels.json")
        unit = dict(
            PHOTO_UNIT,
            content="<b>Línea:</b> native-L9\n<b>Vista previa:</b> fixture://preview-L9",
            members=[{"line": {"native_line_id": "native-L9"}}],
        )
        outcome = LiveTransport(runner=runner).send(unit, PHOTO_ATTEMPT)
        self.assertEqual("accepted", outcome.outcome)
        self.assertEqual("native-L9", runner.calls[0]["line_id"])
        self.assertEqual("fixture://preview-L9", runner.calls[0]["preview"])

    def test_photo_rejects_ambiguous_members_before_helper(self):
        runner = ScriptedRunner("channels.json")
        unit = dict(PHOTO_UNIT, members=["photo-L2", "photo-L3"])
        outcome = LiveTransport(runner=runner).send(unit, PHOTO_ATTEMPT)
        self.assertEqual("rejected", outcome.outcome)
        self.assertEqual([], runner.calls)

    def test_gmail_requires_exact_sent_evidence_and_absent_draft(self):
        runner = ScriptedRunner("channels.json")
        outcome = LiveTransport(runner=runner).send(EMAIL_UNIT, EMAIL_ATTEMPT)
        self.assertEqual("accepted", outcome.outcome)
        self.assertEqual("gmail-1", outcome.receipt)
        self.assertEqual("operation", runner.calls[0]["recipient"])
        self.assertEqual("Resumen ficticio", runner.calls[0]["subject"])
        self.assertEqual(1, len(runner.calls))

    def test_gmail_matching_draft_makes_send_uncertain(self):
        runner = ScriptedRunner("channels.json")
        runner.responses["send:email"]["drafts"] = [
            {"subject": "Resumen ficticio", "recipient": "operation"}
        ]
        outcome = LiveTransport(runner=runner).send(EMAIL_UNIT, EMAIL_ATTEMPT)
        self.assertEqual("unknown", outcome.outcome)

    def test_gmail_wrong_sent_recipient_is_not_acceptance(self):
        runner = ScriptedRunner("channels.json")
        runner.responses["send:email"]["sent"][0]["recipient"] = "other"
        outcome = LiveTransport(runner=runner).send(EMAIL_UNIT, EMAIL_ATTEMPT)
        self.assertEqual("unknown", outcome.outcome)

    def test_gmail_sent_without_message_id_is_not_acceptance(self):
        runner = ScriptedRunner("channels.json")
        del runner.responses["send:email"]["sent"][0]["message_id"]
        outcome = LiveTransport(runner=runner).send(EMAIL_UNIT, EMAIL_ATTEMPT)
        self.assertEqual("unknown", outcome.outcome)

    def test_gmail_locate_accepts_only_exact_receipt(self):
        runner = ScriptedRunner("channels.json")
        outcome = LiveTransport(runner=runner).locate(EMAIL_UNIT, EMAIL_ATTEMPT)
        self.assertEqual("accepted", outcome.outcome)
        self.assertEqual("gmail-1", outcome.receipt)
        self.assertEqual("locate", runner.calls[0]["operation"])
        self.assertNotIn("content", runner.calls[0])

    def test_gmail_locate_authoritative_absence_is_rejected(self):
        runner = ScriptedRunner("channels.json")
        runner.responses["locate:email"] = {"ok": True, "sent": [], "drafts": []}
        outcome = LiveTransport(runner=runner).locate(EMAIL_UNIT, EMAIL_ATTEMPT)
        self.assertEqual("rejected", outcome.outcome)
        self.assertEqual("ausencia_confirmada", outcome.error)

    def test_gmail_locate_with_draft_remains_unknown(self):
        runner = ScriptedRunner("channels.json")
        runner.responses["locate:email"] = {
            "ok": True,
            "sent": [],
            "drafts": [{"subject": "Resumen ficticio", "recipient": "operation"}],
        }
        outcome = LiveTransport(runner=runner).locate(EMAIL_UNIT, EMAIL_ATTEMPT)
        self.assertEqual("unknown", outcome.outcome)
        self.assertEqual("sin_consulta_fiable", outcome.error)

    def test_telegram_without_reliable_lookup_remains_unknown(self):
        runner = ScriptedRunner("channels.json")
        outcome = LiveTransport(runner=runner).locate(TELEGRAM_UNIT, ATTEMPT)
        self.assertEqual("unknown", outcome.outcome)
        self.assertEqual("sin_consulta_fiable", outcome.error)
        self.assertEqual([], runner.calls)

    def test_json_subprocess_boundary_uses_stdin_without_real_delivery(self):
        helper = (
            "import json,sys; "
            "request=json.load(sys.stdin); "
            "assert request['recipient']=='isabel' and request['chat']==2; "
            "print(json.dumps({'ok':True,'message_id':'message-subprocess'}))"
        )
        transport = LiveTransport(
            commands={"telegram": (sys.executable, "-c", helper)}
        )
        outcome = transport.send(TELEGRAM_UNIT, ATTEMPT)
        self.assertEqual("accepted", outcome.outcome)
        self.assertEqual("message-subprocess", outcome.receipt)


class SkuLookupTest(unittest.TestCase):
    def test_equivalent_returns_only_confirmed_read_only_mapping(self):
        runner = ScriptedRunner("channels.json")
        equivalent = SkuLookup(runner=runner).equivalent("amazon", "EXTERNAL-1")
        self.assertEqual("INTERNAL-1", equivalent)
        self.assertEqual(
            {
                "operation": "equivalent",
                "read_only": True,
                "platform": "amazon",
                "sku": "EXTERNAL-1",
            },
            runner.calls[0],
        )

    def test_equivalent_returns_none_without_one_confirmed_mapping(self):
        responses = (
            {"ok": True, "confirmed": False, "equivalent": "INTERNAL-1"},
            {"ok": True, "confirmed": True, "equivalent": None},
            {"ok": True, "confirmed": True, "equivalent": ["A", "B"]},
            {"ok": False, "confirmed": False, "equivalent": None},
            {"ok": True, "equivalent": "INTERNAL-1"},
        )
        for response in responses:
            with self.subTest(response=response):
                runner = ScriptedRunner("channels.json")
                runner.responses["equivalent"] = response
                self.assertIsNone(SkuLookup(runner=runner).equivalent("amazon", "EXTERNAL-1"))

    def test_equivalent_returns_none_on_lost_response(self):
        runner = ScriptedRunner("lost-response.json")
        self.assertIsNone(SkuLookup(runner=runner).equivalent("amazon", "EXTERNAL-1"))

    def test_equivalent_blank_identity_does_not_query(self):
        runner = ScriptedRunner("channels.json")
        self.assertIsNone(SkuLookup(runner=runner).equivalent("amazon", " "))
        self.assertEqual([], runner.calls)


if __name__ == "__main__":
    unittest.main(verbosity=2)
