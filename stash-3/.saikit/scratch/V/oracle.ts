// Oráculo de 13.3: registra el plugin REAL contra el host falso (forma exacta
// de fakeBaseApi en summa-gate/role.test.ts:24-48) y dispara cada guard para
// recolectar los blockReason reales. Imprime cada cadena entre delimitadores
// \x01/\x02 para diff byte a byte contra los fences de features/*.md.
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const HOME_SANDBOX = process.env.ORACLE_HOME_SANDBOX;

const mod = await import("../../../summa-gate/index.ts");

// --- host falso: copia de fakeBaseApi (role.test.ts:24-48) -------------------
// logger, on, registerAgentToolResultMiddleware, pluginConfig: {} AL TOPE y
// runContext { setRunContext, getRunContext, clearRunContext } anidado bajo
// `runContext`, NO bajo `runtime`.
type Reg = { event: string; handler: Function; opts?: { matcher?: string[] } };
const regs: Reg[] = [];
const noop = () => {};
const store = new Map<string, unknown>();
const api = {
  logger: { info: noop, warn: noop, error: noop, debug: noop },
  on(event, handler, opts) { regs.push({ event, handler, opts }); },
  registerAgentToolResultMiddleware: noop,
  runContext: {
    setRunContext: ({ runId, namespace, value }) => { store.set(`${runId}:${namespace}`, value); return true; },
    getRunContext: ({ runId, namespace }) => store.get(`${runId}:${namespace}`),
    clearRunContext: ({ runId, namespace }) => { if (namespace) store.delete(`${runId}:${namespace}`); },
  },
  pluginConfig: {},
};
mod.default.register(api);

// --- helpers -----------------------------------------------------------------
const out = [];
function fire(label, event, ctx) {
  const hook = regs.find(
    (r) => r.event === "before_tool_call" &&
      (!r.opts?.matcher || r.opts.matcher.includes(event.toolName)),
  );
  const r = hook.handler(event, ctx);
  if (r && r.block) out.push([label, r.blockReason]);
  else out.push([label, `(SIN BLOQUEO: ${JSON.stringify(r)})`]);
}
function fireFirst(label, event, ctx) {
  // dispara el PRIMER hook before_tool_call sin matcher (confinamiento adversary)
  const hook = regs.find((r) => r.event === "before_tool_call" && !r.opts?.matcher);
  const r = hook.handler(event, ctx);
  if (r && r.block) out.push([label, r.blockReason]);
  else out.push([label, `(SIN BLOQUEO: ${JSON.stringify(r)})`]);
}

// --- batería de eventos, un caso por guard -----------------------------------
const adversario = { agentId: "adversary", sessionKey: "agent:adversary:verify" };
const main = { agentId: "main", sessionKey: "agent:main:verify" };

// merge-guard: subcomando CLI (main)
fire("merge-cli", { toolName: "exec", params: { command: "gh pr merge 12 -R o/r --squash" } }, main);
// merge-guard: mutación GraphQL (main, fuera de allowlist)
fire("merge-graphql", { toolName: "exec", params: { command: "gh api graphql -f query='mutation { mergePullRequest(input:{pullRequestId:1}) { clientMutationId } }'" } }, main);
// merge-guard: ruta REST (main)
fire("merge-rest", { toolName: "exec", params: { command: "gh api repos/o/r/pulls/1/merge -X PUT" } }, main);
// merge-guard: push a protegida (main)
fire("merge-push", { toolName: "exec", params: { command: "git push origin main" } }, main);

// confinamiento adversary: escritura fuera de zona
fireFirst("adv-write", { toolName: "write", params: { file_path: "/tmp/fuera-de-zona.txt" } }, adversario);
// confinamiento adversary: redirección absoluta fuera de zona
fireFirst("adv-redirect", { toolName: "exec", params: { command: "printf x > /tmp/fuera.txt" } }, adversario);
// confinamiento adversary: cd + destino relativo (index.ts:491)
fireFirst("adv-cd-relativo", { toolName: "exec", params: { command: "cd /tmp && printf x > fuera.txt" } }, adversario);

// canal entre agentes: sessions_send de main a otro agente
{
  const hook = regs.find((r) => r.event === "before_tool_call" && r.opts?.matcher?.includes("sessions_send"));
  const r = hook.handler({ toolName: "sessions_send", params: { agentId: "ingenieria", message: "retoma el PR" } }, main);
  out.push(["canal", r && r.block ? r.blockReason : `(SIN BLOQUEO: ${JSON.stringify(r)})`]);
}

// cierre con evidencia: armar sesión con sentinel y cerrar sin recibo
{
  const sk = `agent:verify:oracle-${Date.now()}`;
  const build = regs.find((r) => r.event === "before_prompt_build");
  build.handler({ prompt: "hacé la tarea -saikit" }, { sessionKey: sk });
  const fin = regs.find((r) => r.event === "before_agent_finalize");
  const r = fin.handler({ lastAssistantMessage: "listo, terminé" }, { sessionKey: sk });
  out.push(["cierre", r && r.action === "revise" ? r.reason : `(SIN REVISE: ${JSON.stringify(r)})`]);
}

// --- volcado con delimitadores -----------------------------------------------
for (const [label, reason] of out) {
  process.stdout.write(`\x01${label}\x02\n`);
  process.stdout.write(`${reason}\n`);
  process.stdout.write(`\x03\n`);
}
process.stdout.write(`\x04${out.length}\n`);
