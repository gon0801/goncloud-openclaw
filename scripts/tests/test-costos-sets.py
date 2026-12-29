#!/usr/bin/env python3
"""Aviso de costos-sets con Odoo y Telegram de mentira."""

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

GUION = Path(__file__).resolve().parents[1] / "gonserver" / "costos-sets"
FALTA = {"SET-A": ["falta el costo de ARR-X"]}


class Telegram(BaseHTTPRequestHandler):
    recibidos: list[str] = []
    ok = True

    def do_POST(self):  # noqa: N802
        cuerpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.recibidos.append(cuerpo["text"])
        self.send_response(200 if self.ok else 500)
        self.end_headers()
        self.wfile.write(json.dumps({"ok": self.ok}).encode())

    def log_message(self, *_):
        pass


class CostosSets(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.dir = Path(carpeta.name)
        (self.dir / "env").write_text("TELEGRAM_BOT_TOKEN=secreto123\nTELEGRAM_CHAT_ID=1\n")
        servidor = HTTPServer(("127.0.0.1", 0), Telegram)
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.api = f"http://127.0.0.1:{servidor.server_port}"
        Telegram.recibidos, Telegram.ok = [], True

    def corre(self, problemas, *args, codigo_odoo=0):
        odoo = self.dir / "odoo.py"
        odoo.write_text(
            "import sys\nsys.stdin.read()\n"
            f"print('COSTOS_SETS ' + {json.dumps({'llenos': {}, 'problemas': problemas})!r})\n"
            f"sys.exit({codigo_odoo})\n"
        )
        entorno = os.environ | {
            "COSTOS_SETS_ODOO": f"{sys.executable} {odoo}",
            "COSTOS_SETS_ESTADO": str(self.dir / "estado" / "avisado.json"),
            "COSTOS_SETS_ENV": str(self.dir / "env"),
            "COSTOS_SETS_API": self.api,
        }
        r = subprocess.run(
            [sys.executable, str(GUION), *args], env=entorno, capture_output=True, text=True
        )
        self.assertNotIn("secreto123", r.stdout + r.stderr)
        return r.returncode

    def test_avisa_una_vez_y_de_nuevo_si_cambia(self):
        self.assertEqual([self.corre(FALTA), self.corre(FALTA)], [0, 0])
        self.assertEqual(len(Telegram.recibidos), 1)
        self.assertIn("SET-A", Telegram.recibidos[0])
        self.corre({})
        self.assertEqual(len(Telegram.recibidos), 1)
        self.corre(FALTA)
        self.assertEqual(len(Telegram.recibidos), 2)

    def test_si_telegram_falla_sale_1_y_reintenta(self):
        Telegram.ok = False
        self.assertEqual(self.corre(FALTA), 1)
        Telegram.ok = True
        self.assertEqual(self.corre(FALTA), 0)
        self.assertEqual(len(Telegram.recibidos), 2)

    def test_si_odoo_falla_sale_1(self):
        self.assertEqual(self.corre({}, codigo_odoo=1), 1)

    def test_en_seco_no_avisa(self):
        self.assertEqual(self.corre(FALTA, "--seco"), 0)
        self.assertEqual(Telegram.recibidos, [])


if __name__ == "__main__":
    unittest.main()
