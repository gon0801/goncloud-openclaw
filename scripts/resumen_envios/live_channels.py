from __future__ import annotations

from html import unescape
import json
import os
import re
import subprocess
from typing import Any, Callable, Dict, Mapping, Optional, Sequence

from .delivery import TransportOutcome
from .live_sources import normalize_chats


Runner = Callable[[Mapping[str, Any]], Any]
RUNNER_ERRORS = (OSError, subprocess.SubprocessError, UnicodeDecodeError, json.JSONDecodeError)


class CommandRunner:
    def __init__(self, commands: Optional[Mapping[str, Sequence[str]]] = None) -> None:
        self.commands = {key: tuple(command) for key, command in (commands or {}).items()}

    def __call__(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        if request.get("operation") == "equivalent":
            key = "sku"
        elif request.get("kind") == "photo":
            key = "photo"
        else:
            key = str(request.get("channel", ""))
        command = self.commands.get(key)
        if not command:
            raise OSError("ejecutor no configurado")
        completed = subprocess.run(
            list(command),
            input=json.dumps(request, ensure_ascii=False),
            capture_output=True,
            text=True,
            timeout=60,
        )
        if completed.returncode != 0:
            raise subprocess.SubprocessError("el helper terminó con estado " + str(completed.returncode))
        try:
            payload = json.loads(completed.stdout)
        except (TypeError, json.JSONDecodeError) as exc:
            raise subprocess.SubprocessError("respuesta de helper inválida") from exc
        if not isinstance(payload, dict):
            raise subprocess.SubprocessError("respuesta de helper no objetual")
        return payload


class LiveTransport:
    def __init__(
        self,
        runner: Optional[Runner] = None,
        commands: Optional[Mapping[str, Sequence[str]]] = None,
        chat_selection: Optional[str] = None,
        recipient_chats: Optional[Mapping[str, int]] = None,
    ) -> None:
        self.runner = runner if runner is not None else CommandRunner(commands)
        self.chat_selection = (
            chat_selection if chat_selection is not None else os.environ.get("TG_SOLO_CHATS", "1,2")
        )
        self.recipient_chats = {"david": 1, "isabel": 2}
        if recipient_chats:
            self.recipient_chats.update(recipient_chats)

    def send(self, unit: Mapping[str, Any], attempt: Mapping[str, Any]) -> TransportOutcome:
        try:
            request = self._send_request(unit, attempt)
        except (KeyError, TypeError, ValueError):
            return TransportOutcome("rejected", error="validacion_previa")
        try:
            payload = self.runner(request)
        except RUNNER_ERRORS:
            return TransportOutcome("unknown", error="respuesta_perdida")
        if request["channel"] == "email":
            return self._gmail_outcome(
                request, payload, allow_absence=False, uncertainty_error="respuesta_perdida"
            )
        return self._telegram_outcome(payload)

    def locate(self, unit: Mapping[str, Any], attempt: Mapping[str, Any]) -> TransportOutcome:
        if unit.get("channel") != "email":
            return TransportOutcome("unknown", error="sin_consulta_fiable")
        try:
            request = self._base_request(unit, attempt, "locate")
            if request["kind"] != "summary":
                raise ValueError("tipo de correo no localizable")
            request.pop("content")
            request.pop("members")
            request["subject"] = self._subject(unit, attempt)
        except (KeyError, TypeError, ValueError):
            return TransportOutcome("unknown", error="sin_consulta_fiable")
        try:
            payload = self.runner(request)
        except RUNNER_ERRORS:
            return TransportOutcome("unknown", error="respuesta_perdida")
        return self._gmail_outcome(
            request, payload, allow_absence=True, uncertainty_error="sin_consulta_fiable"
        )

    def _send_request(
        self, unit: Mapping[str, Any], attempt: Mapping[str, Any]
    ) -> Dict[str, Any]:
        request = self._base_request(unit, attempt, "send")
        if request["channel"] == "email":
            if request["kind"] != "summary":
                raise ValueError("correo solo para resúmenes")
            request["subject"] = self._subject(unit, attempt)
            return request
        if request["channel"] != "telegram":
            raise ValueError("canal desconocido")
        if request["kind"] == "photo":
            line_id, preview = self._photo_details(unit)
            request["line_id"] = line_id
            request["preview"] = preview
            return request
        if request["kind"] not in {"summary", "cut_notice"}:
            raise ValueError("tipo de Telegram desconocido")
        selected = normalize_chats(self.chat_selection)
        chat = self.recipient_chats.get(request["recipient"])
        if chat not in selected:
            raise ValueError("destinatario fuera de la selección")
        request["chat"] = chat
        return request

    def _base_request(
        self, unit: Mapping[str, Any], attempt: Mapping[str, Any], operation: str
    ) -> Dict[str, Any]:
        unit_id = self._required_text(unit, "id")
        attempt_id = self._required_text(attempt, "id")
        if self._required_text(attempt, "unit_id") != unit_id:
            raise ValueError("intento de otra unidad")
        channel = self._required_text(unit, "channel")
        kind = self._required_text(unit, "kind")
        content = unit["content"]
        if not isinstance(content, str) or not content.strip():
            raise ValueError("contenido vacío")
        members = unit["members"]
        if not isinstance(members, list):
            raise ValueError("miembros inválidos")
        ordinal = unit["ordinal"]
        if isinstance(ordinal, bool) or not isinstance(ordinal, int) or ordinal < 1:
            raise ValueError("ordinal inválido")
        return {
            "operation": operation,
            "unit_id": unit_id,
            "attempt_id": attempt_id,
            "worker_id": self._required_text(attempt, "worker_id"),
            "channel": channel,
            "recipient": self._required_text(unit, "recipient"),
            "kind": kind,
            "ordinal": ordinal,
            "content": content,
            "members": members,
        }

    def _photo_details(self, unit: Mapping[str, Any]) -> tuple[str, str]:
        members = unit["members"]
        if len(members) != 1:
            raise ValueError("foto sin una única línea")
        member = members[0]
        line_id = None
        if isinstance(member, Mapping):
            line = member.get("line")
            if isinstance(line, Mapping) and isinstance(line.get("native_line_id"), str):
                line_id = line["native_line_id"].strip()
        elif isinstance(member, str) and member.startswith("photo-"):
            line_id = member.removeprefix("photo-").strip()
        content = unit["content"]
        content_line = re.search(r"<b>Línea:</b>\s*([^\r\n<]+)", content)
        if content_line:
            content_line_id = unescape(content_line.group(1)).strip()
            if line_id and line_id != content_line_id:
                raise ValueError("línea contradictoria")
            line_id = content_line_id
        if not line_id:
            raise ValueError("foto sin línea nativa")
        preview_value = unit.get("preview")
        if preview_value is not None:
            if not isinstance(preview_value, str) or not preview_value.strip():
                raise ValueError("vista previa inválida")
            preview = preview_value.strip()
        else:
            preview_match = re.search(r"<b>Vista previa:</b>\s*([^\r\n]+)", content)
            if preview_match:
                preview = unescape(preview_match.group(1)).strip()
            elif isinstance(member, str) and content.strip():
                preview = content.strip()
            else:
                raise ValueError("foto sin vista previa")
        if not preview:
            raise ValueError("foto sin vista previa")
        return line_id, preview

    def _subject(self, unit: Mapping[str, Any], attempt: Mapping[str, Any]) -> str:
        subject = unit.get("subject")
        if subject is None:
            return "Resumen de envíos " + self._required_text(attempt, "id")
        if not isinstance(subject, str) or not subject.strip():
            raise ValueError("asunto vacío")
        return subject.strip()

    def _telegram_outcome(self, payload: Any) -> TransportOutcome:
        if not isinstance(payload, Mapping) or payload.get("ok") is not True:
            return TransportOutcome("unknown", error="respuesta_perdida")
        message_id = payload.get("message_id")
        result = payload.get("result")
        if message_id is None and isinstance(result, Mapping):
            message_id = result.get("message_id")
        receipt = self._receipt(message_id)
        if receipt is None:
            return TransportOutcome("unknown", error="respuesta_perdida")
        return TransportOutcome("accepted", receipt=receipt)

    def _gmail_outcome(
        self,
        request: Mapping[str, Any],
        payload: Any,
        allow_absence: bool,
        uncertainty_error: str,
    ) -> TransportOutcome:
        if not isinstance(payload, Mapping) or payload.get("ok") is not True:
            return TransportOutcome("unknown", error=uncertainty_error)
        sent = payload.get("sent")
        drafts = payload.get("drafts")
        if not isinstance(sent, list) or not isinstance(drafts, list):
            return TransportOutcome("unknown", error=uncertainty_error)
        if any(not isinstance(row, Mapping) for row in [*sent, *drafts]):
            return TransportOutcome("unknown", error=uncertainty_error)
        subject = request["subject"]
        recipient = request["recipient"]
        if any(row.get("subject") == subject for row in drafts):
            return TransportOutcome("unknown", error=uncertainty_error)
        exact = [
            row
            for row in sent
            if row.get("subject") == subject and row.get("recipient") == recipient
        ]
        if len(exact) == 1:
            receipt = self._receipt(exact[0].get("message_id"))
            if receipt is not None:
                return TransportOutcome("accepted", receipt=receipt)
            return TransportOutcome("unknown", error=uncertainty_error)
        if exact or any(row.get("subject") == subject for row in sent):
            return TransportOutcome("unknown", error=uncertainty_error)
        if allow_absence:
            return TransportOutcome("rejected", error="ausencia_confirmada")
        return TransportOutcome("unknown", error=uncertainty_error)

    @staticmethod
    def _required_text(value: Mapping[str, Any], key: str) -> str:
        text = value[key]
        if not isinstance(text, str) or not text.strip():
            raise ValueError(key + " vacío")
        return text.strip()

    @staticmethod
    def _receipt(value: Any) -> Optional[str]:
        if isinstance(value, bool) or not isinstance(value, (str, int)):
            return None
        receipt = str(value).strip()
        return receipt or None
