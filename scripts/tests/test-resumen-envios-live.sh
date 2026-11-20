#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest \
  scripts.tests.resumen_envios_live_sources \
  scripts.tests.resumen_envios_live_channels \
  scripts.tests.resumen_envios_ml_readonly \
  scripts.tests.resumen_envios_amazon_readonly -v
