from __future__ import annotations

import argparse
from datetime import date, datetime
import json
import os
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

from .delivery import FakeTransportHub
from .domain import SOURCE_KEYS, SourceReport, parse_instant
from .history import apply_history
from .live_history import DEFAULT_STATE_DIR, preview_live, run_live
from .service import CutService
from .store import Store


CUT_KINDS = ("principal", "temprano", "ultimo")
LOCAL_TIMEZONE = ZoneInfo("America/Vancouver")


def collector_commands(value: str) -> dict[str, tuple[str, ...]]:
    try:
        payload = json.loads(Path(value).read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or set(payload) != set(SOURCE_KEYS):
            raise ValueError("se requieren exactamente las seis fuentes")
        commands = {}
        for key in SOURCE_KEYS:
            command = payload[key]
            if (
                not isinstance(command, list)
                or not command
                or any(not isinstance(part, str) or not part.strip() for part in command)
            ):
                raise ValueError("comando inválido")
            commands[key] = tuple(command)
        return commands
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError):
        raise argparse.ArgumentTypeError("configuración de recolectores inválida") from None


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description="Ejecución de resúmenes de envíos")
    modes = result.add_subparsers(dest="mode", required=True)
    for mode in ("preview-live", "run-live"):
        mode_parser = modes.add_parser(mode)
        mode_parser.add_argument("kind", choices=CUT_KINDS)
        mode_parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
        mode_parser.add_argument("--collector-config", required=True, type=collector_commands)
        mode_parser.add_argument("--local-date")
        mode_parser.add_argument("--at", dest="scheduled_at")
    return result


def legacy_parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description="Vista previa aislada de resúmenes de envíos")
    result.add_argument("fixture", type=Path)
    result.add_argument("--db", required=True, type=Path)
    result.add_argument("--locks", required=True, type=Path)
    result.add_argument("--at")
    result.add_argument("--resume", action="store_true")
    return result


def _live_cut(args: argparse.Namespace) -> dict:
    scheduled_at = args.scheduled_at or datetime.now(LOCAL_TIMEZONE).isoformat()
    instant = parse_instant(scheduled_at)
    local_date = args.local_date or instant.astimezone(LOCAL_TIMEZONE).date().isoformat()
    date.fromisoformat(local_date)
    return {
        "kind": args.kind,
        "local_date": local_date,
        "scheduled_at": scheduled_at,
    }


def _live_main(argv: list[str]) -> int:
    args = parser().parse_args(argv)
    if args.mode == "preview-live" and os.environ.get("RESUMEN_ENVIOS_LIVE_READONLY") != "1":
        print(
            "RESUMEN_ENVIOS_LIVE_READONLY=1 es obligatorio para preview-live",
            file=sys.stderr,
        )
        return 2
    cut = _live_cut(args)
    operation = preview_live if args.mode == "preview-live" else run_live
    result = operation(cut, args.state_dir, commands=args.collector_config)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def _legacy_main(argv: list[str]) -> int:
    args = legacy_parser().parse_args(argv)
    if os.environ.get("RESUMEN_ENVIOS_DRYRUN") != "1":
        print("RESUMEN_ENVIOS_DRYRUN=1 es obligatorio; no hay transportes reales", file=sys.stderr)
        return 2
    fixture = json.loads(args.fixture.read_text(encoding="utf-8"))
    store = Store(args.db)
    transports = FakeTransportHub()
    apply_history(store, fixture.get("history", {}))
    service = CutService(store, transports, args.locks, set(fixture.get("holidays", [])))
    cut = fixture["cut"]
    cut_id = store.cut_id(cut["kind"], cut["local_date"])
    try:
        if args.resume:
            view = service.resume_cut(cut_id)
        else:
            reports = [SourceReport.from_dict(raw) for raw in fixture["sources"]]
            times = [args.at] if args.at else fixture.get("times", [cut["at"]])
            for scheduled_at in times:
                view = service.advance_cut(cut["kind"], cut["local_date"], scheduled_at, reports)
        print(json.dumps({"view": view, "outbox": transports.outbox}, ensure_ascii=False, indent=2))
        return 0
    finally:
        store.close()


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments and arguments[0] in {"preview-live", "run-live"}:
        return _live_main(arguments)
    return _legacy_main(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
