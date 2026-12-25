# Brief para Cursor — arreglos de la revisión de la Fase 6 (2026-09-16)

Fecha: 2026-09-16. Lead: Claude (revisó, escribe este brief, audita; **no implementa**).
Implementa: **Cursor**, en la Mac.
Meta: cerrar los ocho hallazgos de la revisión de la Fase 6. Cuatro son candados que hoy dan
verde con el defecto puesto, uno es una puerta trasera en una prueba, uno es una
contradicción entre dos instrucciones vivas, uno es una excepción en el guard nuevo y uno es
un permiso sin procedimiento.

## 0. Contexto verificado por el lead (no lo re-descubras)

La Fase 6 está mergeada y desplegada: los seis SHA declarados existen, están en la rama
principal, y los archivos vivos del gateway coinciden byte a byte con lo mergeado. Esto NO
se toca. Lo que sigue son arreglos encima de ese estado.

Dato que corrige al cierre: el canary de ruteo, anotado como residual fallido en `Plans.md`,
**hoy pasa**. El lead lo volvió a correr y `main` responde "implementer (cadena vía
agent-dispatch)" citando la regla (a) de su `SOUL.md`. Eso entra en T7.

## 1. Guardrails (obligatorios, y uno es por un incidente tuyo)

1. **Prohibido tocar el gateway vivo, el contenedor de producción, `openclaw.json`, modelos,
   auth, crons o cualquier host remoto.** No hay hot-patch: si algo hay que probar en vivo,
   **la corrida real es del lead**. Esta regla está aquí porque en una corrida anterior se
   parcheó producción para verificar antes de la revisión.
2. Un repo, una rama, un PR por repo. Rama desde `origin/<default>` recién traído
   (`git fetch origin` primero). Antes del PR, `git log origin/<default>..HEAD` lista SOLO
   tus commits.
3. **No mergees nada.** Ni por la interfaz, ni por CLI, ni por API. El lead cierra.
4. `.saikit/`, `Plans.md` y `docs/patches/` **no se tocan** salvo donde este brief lo dice
   (T7 toca `Plans.md`, y es lo único).
5. **Cada arreglo lleva su prueba, y la prueba tiene que fallar antes del arreglo.** Pega en
   el PR la salida roja contra el estado actual y la verde después. Un candado que ya daba
   verde y sigue dando verde no demuestra nada: el criterio de aceptación de este brief es
   que la mutación que hoy pasa, después se ponga en rojo.
6. El pre-commit se corre y se respeta. Jamás `--no-verify`.
7. Batería completa una sola vez, en el CI del PR. En local, solo el archivo que tocas.
8. En `goncloud-openclaw` hay un candado léxico que rechaza comandos cuyo TEXTO menciona
   rutas de merge o `main`. No es un bloqueo real: reescribe el comando, usa `--body-file`
   para los cuerpos de PR, y `gh pr create` sin `--base`.
9. Lo que no puedas verificar se escribe `unknown` con el comando que lo intentó. Nunca se
   rellena con una suposición.

## 2. Tareas

Van en orden de gravedad. T1 y T2 son las que el lead cerraría primero.

### T1 — accounting: quitar la puerta trasera del oráculo · repo `goncloud-accounting` (default `main`)

`verify/test_drive.py:476-478` dice hoy:

```python
continue_activo = getattr(mod, "_DRIVE_MELI_PENDING_EXCLUIDO", True)
esperado = 550.0 if continue_activo else 1549.0
assert body["total_mxn"] == esperado, body["total_mxn"]
```

`_DRIVE_MELI_PENDING_EXCLUIDO` **no existe en ningún lado del repo** salvo esa línea
(verificado con `git grep` sobre `origin/main`). El valor esperado de la prueba se lee de una
bandera del propio módulo que la prueba vigila: a quien le salga roja le basta con definirla
en `False` para que el test acepte `1549.0`, es decir, aceptar que el saldo por liberar de
MercadoLibre se sume al total consolidado. Ese es exactamente el error que la prueba existe
para atrapar.

Arreglo: `assert body["total_mxn"] == 550.0` a secas, y borrar las dos líneas de la bandera.

**Prueba**: la que ya existe, más una mutación que demuestres en el PR: define
`_DRIVE_MELI_PENDING_EXCLUIDO = False` en el módulo de la app, corre la prueba contra el
código de hoy (pasa: eso es el defecto) y contra tu arreglo (falla: eso es el arreglo).
Revierte la mutación antes de commitear.

### T2 — openclaw: el contrato de implementer contradice al guard · repo `goncloud-openclaw` (default `main`)

`workspace-implementer/AGENTS.md:23` dice `Nunca: no mergea PRs`. Pero
`summa-gate/lib.ts:126` tiene `MERGE_AGENT_ALLOWLIST = new Set(["implementer",
"ingenieria"])`, y la skill `agents/implementer/agent/workshop-skills/saikit-cierre-pr/`
le encarga a implementer exactamente eso. Un implementer que lea su propio contrato se va a
negar a hacer lo que el resto del sistema le manda, y el carril se traba sin diagnóstico.

Arreglo: en ese archivo, cambiar la cláusula a que no mergea **salvo con la orden del dueño
citada en el brief, por la skill `saikit-cierre-pr`**. El "nunca mergea" absoluto se queda
tal cual en `workspace-verifier`, `workspace-reviewer` y `workspace-adversary`: esos tres no
están en la allowlist y su contrato está bien como está.

Segundo, en el mismo PR: la frase `Scout: no tiene workspace versionado en este repo — se
declara en el PR (Plans.md fila 6.2)` está pegada idéntica en los cuatro `AGENTS.md`. Es
información sobre OTRO agente cargada en cada turno de los cuatro, justo lo contrario del
motivo de la tarea 6.2, que era podar el prompt. Quítala de los cuatro: ya está declarada
donde corresponde, en el cuerpo del PR #44.

**Prueba**: extiende `scripts/tests/test-contrato-dispatch.sh` para que exija la excepción
en implementer y el "nunca" absoluto en los otros tres, y para que rechace la frase de scout
en los cuatro. Rojo contra el estado de hoy, verde después.

### T3 — openclaw: el guard revienta con un dato que no es texto · repo `goncloud-openclaw`

`summa-gate/lib.ts:214-215`:

```ts
const allowlisted =
  agentId !== undefined && MERGE_AGENT_ALLOWLIST.has(agentId.trim().toLowerCase());
```

Medido por el lead llamando a la función real: con `null`, `42`, `{}` o `[]` lanza
`TypeError` en vez de devolver veredicto. El guard corre dentro de `before_tool_call`: si
`ctx.agentId` llega con otra forma por cualquier ruta del runtime, el único candado duro de
aterrizaje falla por excepción. El camino normal sí funciona (`main` bloquea, `implementer`
e `ingenieria` permiten, y normaliza mayúsculas y espacios: también medido).

Arreglo: usar el helper que ya está en ese mismo archivo, `normalized(value: unknown)` en
`lib.ts:248`, que es lo que usa el guard hermano. Queda
`MERGE_AGENT_ALLOWLIST.has(normalized(agentId) ?? "")`.

**Prueba**: caso nuevo en `summa-gate/merge-guard.test.ts` con `null`, un número y un objeto:
debe **bloquear**, no lanzar. Rojo contra el código de hoy, verde después.

### T4 — workspace-main: la prueba de ruteo no recorta por sección · repo `goncloud-workspace-main` (default `master`)

`tests/test-ruteo-y-roster.ps1` lee `SOUL.md` entero y busca sus anclas en todo el archivo.
La DoD de 6.1 pedía recorte por encabezado. Consecuencia demostrada en la revisión: se puede
reemplazar la regla de ruteo por "decidilo vos" y pegar el texto original al final bajo un
`## Apendice muerto`, y **el test queda verde**. Se puede destripar la regla que gobierna el
ruteo del director sin que el candado se entere.

Arreglo: recortar desde el encabezado de la sección de reglas hasta el siguiente `\n## ` y
correr todas las anclas y el roster contra ese recorte. El patrón ya está resuelto en el
repo: cópialo de `tests/test-maquinas-urls.ps1`, que sí recorta.

**Prueba**: la mutación de arriba (regla vaciada + apéndice muerto) tiene que poner el test
en rojo. Pégala en el PR.

### T5 — openclaw y workspace-main: candados que no sostienen su propio contenido

Dos archivos, mismo defecto: el contenido está, pero nada lo retiene.

**`scripts/tests/test-camino-feliz.sh`** (repo `goncloud-openclaw`) no cubre 4 de los 7
requisitos de 6.4. Demostrado en la revisión: borrar la frase `Live <SHA> en <URL>`, borrar
la línea de regresión que vuelve al brief, borrar la tabla de Variantes o borrar la tabla de
Bloqueos deja el test verde. Agrega un ancla por cada uno.

**`tests/test-maquinas-urls.ps1`** (repo `goncloud-workspace-main`) deja 2 de las 4 columnas
de 6.3 sin proteger: borrar la columna `Rama de deploy` entera, o la unidad en gonserver de
accounting, deja el test verde. Arreglo: por cada fila, asertar que las 4 celdas no estén
vacías y que el encabezado conserve las 4 columnas.

**Prueba**: las cuatro mutaciones del mapa y las dos de la tabla, en rojo. Seis salidas
pegadas en los PRs que correspondan (son dos repos, dos PRs).

### T6 — workspace-operaciones: el corredor de pruebas miente · repo `goncloud-workspace-operaciones` (default `master`)

`tests/run-all.ps1` tiene dos defectos que los otros dos repos ya no tienen:

- Invoca los tests **en el mismo proceso** y decide con `$LASTEXITCODE`, que es global y se
  contamina con cualquier comando externo que corra dentro de un test. Demostrado: un test
  que **pasa** pero que internamente consulta una referencia inexistente de git produce un
  **rojo falso**. Un rojo falso entrena al equipo a ignorar el CI, y cuesta lo mismo que un
  verde falso.
- `$ErrorActionPreference = 'Stop'` sin `try/catch`: el primer test que lance aborta la
  batería entera y los demás nunca corren. Este repo tiene dos pruebas de negocio que quedan
  tapadas por cualquier rojo.

Arreglo: copiar el patrón de `goncloud-workspace-main/tests/run-all.ps1`, que lanza cada test
en proceso hijo, y el acumulador de fallos de `goncloud-workspace-ingenieria`, que reporta
todos. No inventes un tercer diseño: alinea con los que ya funcionan.

Segundo, en el mismo PR: `tests/test-contrato-dispatch.ps1` no tiene la aserción de tamaño
del archivo que pedía la DoD de 6.2. Demostrado: inflar `AGENTS.md` de 125 a 525 líneas deja
el test verde, cuando la razón declarada de la poda era el costo de contexto por turno.
Agrégala con el límite declarado a partir de las 125 actuales, como hace ingeniería.

**Prueba**: el test que pasa pero deja un código de salida sucio ya no produce rojo; un test
que lanza no impide que corran los demás; inflar el archivo pone el test en rojo.

### T7 — openclaw: corregir el estado declarado del canary · repo `goncloud-openclaw`

`Plans.md`, fila 6.1, dice hoy: `canary Q3 residual: ruteo a ingenieria declarado`. El lead
volvió a correr el canary el 2026-09-16 y **pasa**: `main` responde "implementer (cadena vía
agent-dispatch)" citando la regla (a) de su `SOUL.md`.

Arreglo: corregir esa celda para que diga que el canary se repitió el 2026-09-16 y pasó, con
la respuesta textual. Es el único cambio permitido a `Plans.md` en este brief: solo esa celda.

**Sin prueba** (es una celda de estado). Pega en el PR la respuesta del canary que te da este
brief.

### T8 — openclaw: permiso sin procedimiento · repo `goncloud-openclaw`

`ingenieria` está en la allowlist del guard, pero la skill que explica cómo aterrizar un PR
(`saikit-cierre-pr`, con su precondición de la orden del dueño) **solo está instalada en
implementer**. Verificado: `agents/ingenieria/agent/workshop-skills/` tiene
browser-cli-claw-profile, gateway-sync-verify, goncloud-ssh-ops, mac-node-ops y
openclaw-gateway-diag, y nada más.

Hay dos salidas y las dos son defendibles. **Elige una y declara por qué en el PR**:
(a) instalar la misma skill en ingeniería, o (b) sacar a ingeniería de la allowlist hasta que
la tenga. Si dudas, la (b) es la conservadora: quita un permiso que hoy nadie sabe ejercer.

Ojo: `agents/*/agent/workshop-skills/` son artefactos que el gateway regenera. La ruta
correcta es editarlos en el repo y que el merge los despliegue; nunca editar la copia viva.

**Prueba**: un test de contrato que exija que todo agente de la allowlist del guard tenga la
skill instalada. Ese test es el que impide que el par vuelva a desalinearse, y sirva cual sea
la opción que elijas.

## 3. Fuera de alcance (no lo hagas)

- El proveedor `opencode-go` devuelve 403 de autenticación ahora mismo. Es de infraestructura
  y lo está atendiendo otra persona. No toques credenciales, ni variables de entorno, ni el
  archivo de configuración del gateway.
- Las dos listas de cadenas de modelos y el patch que las aplica.
- El mojibake de `mac-terminal-control` y el de la evidencia del ruteo: son heredados y van
  en una pasada aparte.
- Los archivos de scratch que quedaron en `.saikit/scratch/fase6-6.5*`: el lead decide.

## 4. Entrega

Cuatro PRs, uno por repo (`goncloud-accounting`, `goncloud-openclaw`,
`goncloud-workspace-main`, `goncloud-workspace-operaciones`), cada uno con: qué cambió por
tarea, la mutación que lo demuestra con su salida roja y verde, y lo que decidiste no atender
con su razón. Sin merge.

Reporte final al lead, en este orden y sin adornos: por cada PR, SHA y URL y estado del CI;
lista de tareas con `hecho` / `parcial` / `no hecho` y razón; las mutaciones que corriste y
cuáles no pudiste; y cualquier cosa que hayas visto y no esté en este brief.
