#!/bin/bash
# Verifica docs/patches/modelos-cadenas-2026-09-16.json5 contra la lista
# acordada (primaries, fallbacks ya colapsados, thinking por modelo).
# Discrimina con un fixture al que le falta un agente. Parseo via json5sutil.
set -u
cd "$(dirname "$0")/../.." || exit 1
fail() { printf 'FAIL: %s\n' "$1"; exit 1; }

PATCH=docs/patches/modelos-cadenas-2026-09-16.json5
UTIL=scripts/tests/json5sutil.py
[ -f "$PATCH" ] || fail "falta $PATCH"
[ -f "$UTIL" ] || fail "falta $UTIL"

python3 - "$PATCH" "$UTIL" <<'PY' || exit 1
import json, os, sys, tempfile
sys.path.insert(0, "scripts/tests")
import json5sutil

esperado = {
    "main": ("opencode-go-resp/muse-spark-1.3-contributor",
             ["anthropic/claude-sonnet-5", "meta/muse-spark-1.3", "xai/grok-4.6", "zai/glm-5.3", "openai/gpt-5.6-sol"]),
    "operaciones": ("opencode-go/deepseek-v4.1-flash",
                    ["anthropic/claude-sonnet-5", "meta/muse-spark-1.3", "zai/glm-5.3", "kimi/k3", "xai/grok-4.6", "openai/gpt-5.6-terra"]),
    "ingenieria": ("opencode-go-resp/muse-spark-1.3-contributor",
                   ["openai/gpt-5.6-sol", "kimi/k3", "zai/glm-5.3", "meta/muse-spark-1.3", "anthropic/claude-opus-5", "xai/grok-4.6"]),
    "implementer": ("opencode-go-resp/muse-spark-1.3-contributor",
                    ["meta/muse-spark-1.3", "zai/glm-5.3", "xai/grok-4.6", "anthropic/claude-opus-5"]),
    "reviewer": ("opencode-go/deepseek-v4.1-flash",
                 ["anthropic/claude-fable-5-1", "kimi/k3", "openai/gpt-6-astra", "meta/muse-spark-1.3", "xai/grok-4.6"]),
    "adversary": ("opencode-go/deepseek-v4.1-flash",
                  ["xai/grok-4.6", "kimi/k3", "zai/glm-5.3", "meta/muse-spark-1.3", "anthropic/claude-opus-5", "deepseek/deepseek-flash"]),
    "verifier": ("opencode-go/deepseek-v4.1-flash",
                 ["openai/gpt-6-astra", "meta/muse-spark-1.3", "kimi/k3", "zai/glm-5.3", "anthropic/claude-fable-5-1", "deepseek/deepseek-flash"]),
    "scout": ("opencode-go/deepseek-v4.1-flash",
              ["zai/glm-5.3", "meta/muse-spark-1.3", "kimi/k3", "xai/grok-4.6", "anthropic/claude-sonnet-5", "openai/gpt-5.6-sol"]),
}
thinking = {
    "meta/muse-spark-1.3": "max",
    "anthropic/claude-opus-5": "xhigh",
    "anthropic/claude-sonnet-5": "xhigh",
    "openai/gpt-5.6-sol": "xhigh",
    "openai/gpt-5.6-terra": "xhigh",
}

def revisar(path):
    d = json5sutil.cargar(path)
    viol = []
    try:
        entries = d["agents"]["entries"]
        models = d["agents"]["defaults"]["models"]
        meta_ids = [m.get("id") for m in ((d.get("models") or {}).get("providers") or {}).get("meta", {}).get("models") or []]
    except (KeyError, TypeError):
        return ["sin agents.entries o agents.defaults.models"]
    if "muse-spark-1.3" not in meta_ids:
        viol.append(f"models.providers.meta.models ids {meta_ids} sin muse-spark-1.3")
    if set(entries) != set(esperado):
        viol.append(f"agentes {sorted(entries)} != {sorted(esperado)}")
    for aid, (prim, fb) in esperado.items():
        m = (entries.get(aid) or {}).get("model") or {}
        if m.get("primary") != prim:
            viol.append(f"{aid}: primary {m.get('primary')!r} != {prim!r}")
        if list(m.get("fallbacks") or []) != fb:
            viol.append(f"{aid}: fallbacks {m.get('fallbacks')!r} != {fb!r}")
        if "opencode/" in prim or any(str(x).startswith("opencode/") for x in (m.get("fallbacks") or [])):
            viol.append(f"{aid}: queda ZEN opencode/")
    for mid, level in thinking.items():
        got = ((models.get(mid) or {}).get("params") or {}).get("thinking")
        if got != level:
            viol.append(f"thinking {mid}: {got!r} != {level!r}")
    return viol

viol = revisar(sys.argv[1])
if viol:
    print("FAIL patch:")
    print("\n".join(viol))
    sys.exit(1)

# Discriminante: sin scout el checker debe fallar (si no, el test es ciego).
bad = json5sutil.cargar(sys.argv[1])
del bad["agents"]["entries"]["scout"]
fd, tmp = tempfile.mkstemp(suffix=".json")
os.close(fd)
try:
    with open(tmp, "w") as f:
        json.dump(bad, f)
    # json estricto tambien lo carga json5sutil
    bad_viol = revisar(tmp)
finally:
    os.unlink(tmp)
if not bad_viol:
    print("FAIL: fixture sin scout no discrimina")
    sys.exit(1)
print("OK modelos-cadenas-2026-09-16")
PY
