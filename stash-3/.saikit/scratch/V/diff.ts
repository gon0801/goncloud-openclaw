// Diff byte a byte: fences "## Expected output" de features/*.md vs blockReason
// reales del oráculo. Prueba dos reglas: igualdad-tras-truncado y
// prefijo-tras-truncado (truncado en el primer placeholder: <…> o "Destino:").
import { readFileSync, readdirSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "..");
const feats = join(root, "docs", "agent-skills", "verify", "features");

// --- extraer cadenas citadas: cada fence bajo un título "## Expected output"
const docs = [];
for (const f of readdirSync(feats).sort()) {
  if (!f.endsWith(".md")) continue;
  const text = readFileSync(join(feats, f), "utf8");
  const lines = text.split("\n");
  let inExpected = false;
  let inFence = false;
  let buf: string[] = [];
  for (const line of lines) {
    if (/^##\s/.test(line)) {
      if (inFence && buf.length) { docs.push([f, buf.join("\n")]); buf = []; }
      inExpected = /^##\s+Expected output/.test(line);
      inFence = false;
      continue;
    }
    if (!inExpected) continue;
    if (!inFence && line.trim() === "```") { inFence = true; buf = []; continue; }
    if (inFence) {
      if (line.trim() === "```") { docs.push([f, buf.join("\n")]); buf = []; inFence = false; }
      else buf.push(line);
    }
  }
}

// --- blockReason reales del oráculo
const raw = readFileSync(join(root, ".saikit", "scratch", "V", "oracle.out"), "utf8");
const reals: Array<[string, string]> = [];
for (const block of raw.split("\u0003")) {
  const m = block.match(/\u0001([^\u0002]+)\u0002\n([\s\S]*)/);
  if (m) reals.push([m[1], m[2].replace(/\n$/, "")]);
}

// --- regla de truncado: primer placeholder <…> o "Destino:"
function truncate(s: string): string {
  const iAngle = s.search(/<[^>\n]{1,60}>/);
  const iDest = s.indexOf("Destino:");
  let i = -1;
  if (iAngle !== -1 && iDest !== -1) i = Math.min(iAngle, iDest);
  else i = iAngle !== -1 ? iAngle : iDest;
  return i === -1 ? s : s.slice(0, i).replace(/[\s]+$/, "");
}

console.log(`docs=${docs.length} reales=${reals.length}\n`);
let eqFail = 0, preFail = 0;
for (const [f, d] of docs) {
  const dt = truncate(d);
  const eq = reals.some(([, r]) => truncate(r) === dt);
  const pre = reals.some(([, r]) => truncate(r).startsWith(dt) && dt.length > 0);
  if (!eq) eqFail++;
  if (!pre) preFail++;
  console.log(`${eq ? "EQ-OK " : "EQ-RED"} ${pre ? "PRE-OK " : "PRE-RED"} ${f}: ${JSON.stringify(dt.slice(0, 70))}...`);
  if (!pre) {
    // primer byte donde difiere contra el mejor candidato
    for (const [label, r] of reals) {
      const rt = truncate(r);
      if (rt.startsWith(dt)) continue;
      let i = 0;
      while (i < Math.min(rt.length, dt.length) && rt[i] === dt[i]) i++;
      if (i > 10) console.log(`        vs ${label}: común=${i} bytes; doc tiene ${JSON.stringify(dt.slice(Math.max(0, i - 15), i + 25))}; real tiene ${JSON.stringify(rt.slice(Math.max(0, i - 15), i + 25))}`);
    }
  }
}
console.log(`\nEQ fail=${eqFail}  PREFIX fail=${preFail}`);
// cuáles reales no son reclamadas por ningún doc (bajo prefijo)
for (const [label, r] of reals) {
  const rt = truncate(r);
  const claimed = docs.some(([, d]) => rt.startsWith(truncate(d)) && truncate(d).length > 0);
  if (!claimed) console.log(`SIN CLAIM: ${label} -> ${JSON.stringify(rt.slice(0, 60))}...`);
}
