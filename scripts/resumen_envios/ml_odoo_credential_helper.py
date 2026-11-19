from __future__ import annotations

import json
import re
import subprocess
import sys

PGPASS_FILE = "/home/claw/.pgpass_claw_ro"
TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9._\-]+$")


def read_pgpass() -> str:
    with open(PGPASS_FILE, encoding="utf-8") as handle:
        for raw in handle:
            line = raw.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            parts = line.split(":", 4)
            if len(parts) == 5 and parts[2] == "EHV":
                return parts[4]
    raise RuntimeError("credencial de lectura ausente")


def psql_ro(sql: str, password: str, runner=None) -> str:
    if not sql.strip().upper().startswith("SELECT "):
        raise ValueError("solo SELECT")
    execute = runner if runner is not None else subprocess.run
    argv = [
        "sudo",
        "-n",
        "docker",
        "exec",
        "-i",
        "odoo-db-1",
        "sh",
        "-c",
        "IFS= read -r PGPASSWORD; export PGPASSWORD; "
        "exec psql -X -h 127.0.0.1 -U claw_ro -d EHV -v ON_ERROR_STOP=1 "
        '-At -c "$1"',
        "sh",
        sql,
    ]
    completed = execute(
        argv,
        input=password + "\n",
        capture_output=True,
        text=True,
        timeout=60,
    )
    if completed.returncode != 0:
        raise RuntimeError("consulta de solo lectura fallida")
    return completed.stdout.strip()


def main() -> int:
    try:
        password = read_pgpass()
        company = psql_ro(
            "SELECT id FROM res_company WHERE mercadolibre_access_token IS NOT NULL "
            "ORDER BY id LIMIT 1",
            password,
        )
        if not company.isdigit():
            raise RuntimeError("compañía inválida")
        seller = psql_ro(
            "SELECT COALESCE(mercadolibre_seller_id::text,'') FROM res_company WHERE id=" + company,
            password,
        )
        token = psql_ro(
            "SELECT mercadolibre_access_token FROM res_company WHERE id=" + company,
            password,
        )
        if not seller.isdigit() or not TOKEN_PATTERN.fullmatch(token):
            raise RuntimeError("credencial ML inválida")
        sys.stdout.write(json.dumps({"seller_id": seller, "access_token": token}))
        return 0
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
