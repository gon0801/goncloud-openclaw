# Respaldo completo y reinstalación de la Mac mini del gateway

Este runbook cubre el respaldo diario de la Mac mini donde corre el gateway de OpenClaw (usuario `gon`, Tailscale `100.73.187.5`, WireGuard `10.13.13.6`) y cómo levantar todo en una Mac nueva a partir de ese respaldo. El respaldo de la PC de Hermes es otro procedimiento; ver [Hermes](#hermes) al final.

## Qué se respalda, dónde y cada cuánto

`scripts/mac/respaldo-completo.sh` corre en la Mini todos los días a las 03:30 (LaunchAgent `ai.goncloud.respaldo-completo`) y mantiene un espejo en `/mnt/data/backups/openclaw-mini/` de gonserver. No manda un archivo del día: manda solo lo que cambió.

Hasta el 2026-12-13 subía entero cada noche un tarball de 9.6 GB, que además le hacía agregar unos 11 GB diarios a restic. De los 20 GB y 783 689 archivos de `~/.openclaw`, lo que vale la pena respaldar son 5.50 GB y 172 849 archivos, y de esos cambian 119 archivos y 0.34 GB al día.

| Entrada del espejo | Qué trae |
|---|---|
| `home/<ruta relativa a $HOME>/` | Una rsync por raíz de `respaldo-raices.txt`, con `--delete`. Requeridas: `.openclaw`, `.ssh`, `.zshrc`, `bin` (los scripts instalados de este respaldo), `goncloud-autoupdate`, `Library/LaunchAgents`. Opcionales: `.claude`, `.claude.json`, `.openclaw-state` |
| `bases/<ruta relativa a $HOME>/` | Las bases de datos vivas, copiadas con `sqlite3 .backup` para que ninguna llegue partida. Unas 311 en el conjunto incluido; las grandes son `.openclaw/state/openclaw.sqlite` (94 MB) y `.openclaw/agents/main/agent/openclaw-agent.sqlite` (153 MB) |
| `RESPALDO.txt` | La nota para quien restaura: versiones de OpenClaw y node, qué raíz faltaba, qué base se copió tal cual y el listado de `~/.local/bin` con nombres y tamaños |
| `LISTO` | El sello de corrida completa. Se escribe al final y solo si todo salió bien, así que su fecha dice cuándo terminó bien la última corrida |

Restaurar es copiar `home/` sobre `$HOME` y después `bases/` sobre `$HOME`, que deja cada snapshot justo en el lugar de su base viva.

Qué se copia y qué se deja fuera son dos archivos de datos al lado del script, no condicionales dentro de él:

- `scripts/mac/respaldo-raices.txt`, las raíces, con la marca `req` u `opt`. Si falta una `req`, la corrida falla y avisa, pero igual espeja todo lo demás; si falta una `opt`, solo queda anotada en `RESPALDO.txt`.
- `scripts/mac/respaldo-excluye.txt`, los patrones que se dejan fuera, con la raíz a la que pertenecen y su categoría (`reinstala`, `cache`, `temporal`, `renders`, `base`). La categoría `base` es la única fuente de verdad de "esto es una base de datos viva": esos patrones salen del empujón a `home/` **y** mandan la pasada de snapshots a `bases/`.

A propósito **no** está en el espejo, y hay que rehacerlo en una Mac nueva:

- Los renders 3D de `~/.openclaw/workspace/media` (4.0 GB). David no los quiere respaldados.
- Lo que se reinstala: `~/.openclaw/tools` (4.3 GB de node y los CLI globales de npm), `~/.openclaw/git-install` (671 MB de releases), `~/.openclaw/npm` (1.2 GB de caché) y `~/.openclaw/backups` (los respaldos nativos de openclaw, redundantes con este). Que estén excluidos del respaldo no quiere decir que se puedan borrar de la Mini: están en uso.
- `~/.local/bin` (956 MB de binarios que se vuelven a bajar: muse-bin, agy, gog, uv, himalaya). `RESPALDO.txt` guarda su listado para saber qué reinstalar.
- Las cachés de los perfiles de Chrome (`Cache`, `Code Cache`, `GPUCache`, `GPUPersistentCache`, `Service Worker/CacheStorage`, `optimization_guide_model_store` y las demás). El perfil sí se respalda, sus cachés no.
- Los temporales: `~/.openclaw/tmp`, `workspace/tmp`, `media/tool-file-transfer`, `media/browser`, `media/playback-transcode`.
- El llavero de macOS. Ahí viven el inicio de sesión del CLI `claude` y la llave con la que Chrome cifra las cookies, así que las sesiones del perfil `claw` del navegador (Seller Central .com y .com.mx, Flex, Gmail) no sobreviven a una Mac nueva.
- Los `node_modules` de los plugins y los enlaces de skills generados. OpenClaw los avisa al restaurar.
- Las credenciales de canales con estado de ratchet (WhatsApp) pueden pedir volver a vincular.

Un hueco conocido del espejo: si alguien saca una raíz de `respaldo-raices.txt`, su copia vieja se queda bajo `home/` hasta que alguien la borre a mano, porque `--delete` solo poda dentro de las raíces que se siguen mandando. Lo mismo con un archivo suelto, como `.claude.json`, que se manda sin `--delete` por ir al mismo destino que todas las raíces.

Cada transferencia tiene 3 intentos de hasta 60 minutos (`RC_TOPE`), alternando WireGuard (`10.13.13.1`) y Tailscale (`100.127.167.103`). Si en una sola transferencia hay que borrar más de 20 000 archivos (`RC_MAX_BORRADOS`), rsync se detiene con salida 25 y la corrida falla: es el seguro contra un `~/.openclaw` vacío o derrumbado, y cambió el viejo "pesa menos de la mitad que el anterior", que no quiere decir nada en un espejo. Ojo con lo que el tope sí deja hacer: rsync borra **hasta** el tope y recién ahí se detiene, así que esa carpeta del espejo queda a medio podar, no intacta. No se reintenta (reintentar no arregla un origen derrumbado) y la corrida no sella `LISTO`, así que el vigía avisa al día siguiente. Lo que quedó a medias se vuelve a armar solo en la siguiente corrida buena, y mientras tanto las copias de restic conservan el espejo entero de antes. Si algo falla, el script avisa por Telegram a David (`openclaw message send`). Si todo sale bien, no avisa. El detalle queda en `~/Library/Logs/goncloud/respaldo-completo.log`. Si la corrida recibe SIGTERM (bootout de launchd o apagado de la Mac), borra su temporal y avisa. Si muere sin limpiar, la corrida siguiente borra los `~/respaldo-completo/.tmp.*` que queden.

`~/respaldo-completo/bases/` se queda entre corridas a propósito: es el árbol de snapshots, y compararlo con las bases vivas es lo que permite saltarse las que no cambiaron. Una noche normal toca un par de bases.

En gonserver, `vigila-respaldos` revisa todos los días a las 09:00:

- Que el sello `openclaw-mini/LISTO` tenga menos de 36 h. Si falta o está viejo, la última corrida de la Mini no terminó bien.
- Que `hermes-backup` tenga un archivo de menos de 36 h, y `openbot-backup` de menos de 72 h, porque la MacBook puede pasar una noche dormida. De esos dos revisa también que el más reciente no pese menos de la mitad del anterior. El orden es por la fecha del nombre, no por la del archivo, igual que la poda del receptor.

Si no, avisa por Telegram con el bot de Orbit. Las 09:00 son de la zona horaria de gonserver (`timedatectl | grep 'Time zone'`), no de la Mini.

Nadie vigila al vigía. Si hay un problema y el archivo de claves falta o Telegram rechaza el envío, el aviso no sale. El vigía sale con 2 y el error solo queda en `/var/log/vigila-respaldos.log`. Para revisarlo, como root en gonserver:

```sh
tail -20 /var/log/vigila-respaldos.log              # vacío si todo estuvo al día; "ERROR: no se pudo avisar" si el aviso falló
journalctl --since today | grep vigila-respaldos     # que cron lo haya lanzado a las 09:00
/usr/local/bin/vigila-respaldos; echo "salida $?"    # 0 al día, 1 había problemas y avisó, 2 había problemas y no pudo avisar
```

La corrida a mano manda el aviso de Telegram si encuentra problemas.

## Instalar el receptor en gonserver

Se hace una vez, como root en gonserver, desde una copia de este repo. La cuenta `clawbackup` (home `/var/lib/clawbackup`) ya existe.

**El orden de los pasos importa y por eso están en este orden**, para que la Mini nunca se quede sin respaldo que funcione. Este `recibe-respaldo` ya no tiene la familia `openclaw`, así que en cuanto se instala, el camino viejo de la Mini (el tarball) deja de ser aceptado; y el `vigila-respaldos` nuevo busca el sello `openclaw-mini/LISTO`, que todavía no existe. Si los dos se instalaran antes de que el espejo funcione y esa noche corriera el respaldo, la Mini no respaldaría por ninguno de los dos caminos. Por eso los pasos 1 a 4 **sólo agregan** (carpetas, llave, `known_hosts`, una sonda) y la instalación de los dos scripts es el paso 5, después de una corrida del espejo que termine `sin fallas`.

Así se hizo el 2026-12-13, y los tarballs viejos de `/mnt/data/backups/openclaw` se quedaron donde estaban hasta comprobar dos corridas buenas del espejo.

1. Crea las carpetas. Esto no toca nada de lo que ya funciona:

   ```sh
   ssh gonserver 'install -d -o clawbackup -g clawbackup -m 700 \
     /mnt/data/backups/openclaw-mini /mnt/data/backups/hermes /mnt/data/backups/openbot'
   ```

2. En `/var/lib/clawbackup/.ssh/authorized_keys` deja estas tres líneas. La primera es la llave propia del espejo de la Mini (`~/.ssh/claw_mini_espejo.pub`), y su `command=` no es el receptor sino `rrsync` restringido a la carpeta del espejo. Esa llave se genera en la Mini, así que haz antes el primer bloque de «Instalar el respaldo en la Mini», que es sólo el `ssh-keygen`, y trae aquí su `.pub`. Deja una copia del archivo antes de editarlo. La segunda es la de Hermes. La tercera es la de la MacBook (`~/.ssh/openbot_goncloud.pub`):

   ```text
   restrict,from="100.73.187.5,10.13.13.6",command="/usr/bin/rrsync /mnt/data/backups/openclaw-mini" ssh-ed25519 <clave de claw_mini_espejo.pub> claw-espejo@OPENCLAW-goncloud
   restrict,command="/usr/local/bin/recibe-respaldo hermes" ssh-ed25519 <clave existente> claw-backup@Gon
   restrict,from="<IP WireGuard de la MacBook>,<IP Tailscale de la MacBook>",command="/usr/local/bin/recibe-respaldo openbot" ssh-ed25519 <clave de openbot_goncloud.pub> openbot@MacBook
   ```

   Sustituye las dos IP de la tercera línea por las de la MacBook, como están las de la Mini en la primera. Sin `from=` la llave sirve desde cualquier host. La llave vieja `claw_goncloud` con `command="/usr/local/bin/recibe-respaldo openclaw"` ya no sirve para nada: la familia `openclaw` salió del receptor. Quítala cuando el espejo haya corrido bien.

   La familia `hermes` acepta `hermes-backup-AAAAMMDD.tar` y `.tar.gz`, y sigue aceptando el nombre viejo `claw-backup-AAAAMMDD.tar.gz` en `/mnt/data/backups/claw/` (guarda 8). Hermes pasó al `.tar` sin comprimir para que restic deduplique los archivos que no cambian; las dos extensiones son una sola serie y se guardan las 2 más nuevas por la fecha del nombre. Deja `/usr/local/bin/recibe-claw-backup` hasta que nada lo use.

   Al actualizar rsync en gonserver, comprueba que su `rrsync` siga aceptando `--dirs`: openrsync se lo manda en cada transferencia, y de las versiones publicadas solo 3.2.8 lo trae en su tabla `long_opts` (3.2.7, 3.3.0 y 3.4.1 no). Sin él, cada empujón muere con `invalid rsync-command syntax or options`. Se revisa con `grep "'dirs'" /usr/bin/rrsync`.

3. Deja en `~/.ssh/known_hosts` de la Mini la llave de gonserver para sus dos direcciones, `10.13.13.1` y `100.127.167.103`. El script usa `StrictHostKeyChecking=yes`, así que con una dirección que no está en `known_hosts` la transferencia falla. Primero lee la huella verdadera en gonserver, desde la MacBook:

   ```sh
   ssh gonserver 'ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub'
   ```

   En la Mini, pide la llave que contesta `10.13.13.1` y mira su huella:

   ```sh
   ssh-keyscan -t ed25519 10.13.13.1 2>/dev/null > /tmp/gonserver-wg.pub
   ssh-keygen -lf /tmp/gonserver-wg.pub
   ```

   Si las dos huellas `SHA256:...` no son iguales, no la agregues: otra máquina contesta en esa dirección y hay que averiguar cuál. Si son iguales, agrégala y revisa las dos direcciones:

   ```sh
   cat /tmp/gonserver-wg.pub >> ~/.ssh/known_hosts
   ssh-keygen -lF 10.13.13.1
   ssh-keygen -lF 100.127.167.103
   ```

   Cada una tiene que mostrar al menos una huella. Si una muestra una línea `ED25519`, su huella tiene que ser la de gonserver.

4. Comprueba la llave del espejo desde la Mini. Los destinos van relativos al directorio al que `rrsync` está restringido, nunca absolutos: a una ruta que empieza con `/`, `rrsync` le antepone el suyo, así que una ruta absoluta acabaría duplicada dentro del espejo.

   ```sh
   cd "$(mktemp -d)" && echo prueba > p
   /usr/bin/rsync -rlptDz --no-motd --stats \
     -e "ssh -i $HOME/.ssh/claw_mini_espejo -o IdentitiesOnly=yes -o BatchMode=yes" \
     p clawbackup@10.13.13.1:prueba-espejo.txt
   ```

   Tiene que salir 0. Después bórrala desde la MacBook:

   ```sh
   ssh gonserver 'rm -f /mnt/data/backups/openclaw-mini/prueba-espejo.txt'
   ```

5. **Sólo después de que el espejo haya corrido bien.** Haz «Instalar el respaldo en la Mini» y no sigas hasta que una corrida a mano termine `sin fallas` y el sello `openclaw-mini/LISTO` exista. Recién entonces instala los dos scripts, programa el vigía y retira la llave vieja, que es lo que apaga el camino del tarball:

   ```sh
   scp scripts/gonserver/recibe-respaldo scripts/gonserver/vigila-respaldos gonserver:/tmp/
   ssh gonserver 'install -m 755 -o root -g root /tmp/recibe-respaldo /tmp/vigila-respaldos /usr/local/bin/ &&
     rm -f /tmp/recibe-respaldo /tmp/vigila-respaldos'
   ssh gonserver "printf '0 9 * * * root /usr/local/bin/vigila-respaldos >> /var/log/vigila-respaldos.log 2>&1\n' > /etc/cron.d/vigila-respaldos"
   ssh gonserver '/usr/local/bin/vigila-respaldos; echo "vigia rc=$?"'
   ```

   Lo que hay que mirar es que **no diga nada de `openclaw-mini`**: con el sello fresco, del espejo no hay nada que avisar. Si todo lo demás también está al día sale 0 y calla, pero el vigía mira además Hermes y OpenBot, así que un respaldo atrasado de ésos lo hace salir 1 e imprimir su línea, y eso no tiene que ver con esta instalación: se atiende aparte. Lee el token y el chat del bot de `/mnt/data/appdata/orbit/secrets/accounting.env` y nunca los imprime.

   Al final saca de `/var/lib/clawbackup/.ssh/authorized_keys` la línea de la Mini con `command="/usr/local/bin/recibe-respaldo openclaw"`: la familia `openclaw` salió del receptor, así que esa llave ya no puede hacer nada. Deja una copia del archivo antes de editarlo y comprueba que las líneas de Hermes y de la MacBook quedan idénticas.

## Instalar el respaldo en la Mini

Antes haz los pasos 3 y 4 de la sección anterior. Sin la llave de `10.13.13.1` en `known_hosts`, la primera corrida falla. El primer bloque de aquí abajo (el `ssh-keygen`) es el que hay que hacer antes del paso 2.

La llave del espejo es propia de esta tarea y se crea en la Mini, como `gon`. Su pública es la que va en `authorized_keys` de gonserver con el `command=` de `rrsync` del paso 2:

```sh
ssh-keygen -t ed25519 -N '' -C "claw-espejo@$(hostname -s)" -f ~/.ssh/claw_mini_espejo
cat ~/.ssh/claw_mini_espejo.pub
```

Después, desde una copia de este repo. Se instalan el script, su librería y los dos archivos de datos, sin los que el respaldo no arranca, más la limpieza nocturna (sin ella el respaldo corre igual y lo anota en su log):

```sh
NODE_BIN="$(dirname "$(ls -d ~/.openclaw/tools/node-v*/bin/node | tail -1)")"
mkdir -p ~/bin ~/Library/Logs/goncloud
cp scripts/mac/respaldo-completo.sh scripts/mac/respaldo-comun.sh scripts/mac/limpieza-mini.sh \
   scripts/mac/respaldo-raices.txt scripts/mac/respaldo-excluye.txt ~/bin/
sed -e "s|__HOME__|$HOME|g" -e "s|__NODE_BIN__|$NODE_BIN|g" \
  scripts/mac/ai.goncloud.respaldo-completo.plist > ~/Library/LaunchAgents/ai.goncloud.respaldo-completo.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/ai.goncloud.respaldo-completo.plist
launchctl kickstart gui/$(id -u)/ai.goncloud.respaldo-completo
```

La primera corrida mueve 6 a 7 GB y tarda lo que tarde el enlace: a los 5 a 8 MB/s medidos contra Helsinki (177 ms), entre 15 y 25 minutos la transferencia más grande, que es `~/.openclaw`. Las corridas siguientes mueven unos 0.4 GB y terminan en minutos. Mientras corre, otro `kickstart` sale 3 por el lock; no lo relances. Termina bien cuando la última línea del log dice `terminado sin fallas` y el sello del servidor es de hoy:

```sh
tail -5 ~/Library/Logs/goncloud/respaldo-completo.log
ssh gonserver 'ls -l /mnt/data/backups/openclaw-mini/ && cat /mnt/data/backups/openclaw-mini/LISTO'
```

## Reinstalar en una Mac nueva

Antes de empezar:

- Crea el usuario `gon` en la Mac nueva. La configuración de OpenClaw, los LaunchAgents y las llaves de las automatizaciones (`cron_jobs.store_key`) guardan rutas `/Users/gon/...`. Con otro usuario hay que reescribir esas rutas, como en la mudanza del 2026-10-09 desde Windows.
- Conecta la Mac a Tailscale y a WireGuard. Si sus IPs no son `100.73.187.5` y `10.13.13.6`, cambia el `from=` de las llaves de la Mini en gonserver, tanto en `~claw` como en `~clawbackup`. Si no lo cambias, el respaldo de la Mac nueva no podrá subir.
- Si la Mini vieja sigue encendida, detén su gateway (`launchctl bootout gui/501/ai.openclaw.gateway`). Dos gateways con el mismo bot de Telegram se pelean los mensajes.

### 1. Traer el espejo

Desde la MacBook, que entra a gonserver como root con `ssh gonserver`. Primero mira que el sello sea reciente: si está viejo, el espejo quedó a medias y lo que traigas puede ser de varias noches distintas.

```sh
ssh gonserver 'cat /mnt/data/backups/openclaw-mini/LISTO; ls -l /mnt/data/backups/openclaw-mini/'
```

Tráete el espejo entero a `~/restauracion/` en la Mac nueva. `-a` conserva permisos y fechas, que es lo que hace que `~/.ssh` siga sirviendo:

```sh
mkdir -p ~/restauracion
rsync -a --info=progress2 gonserver:/mnt/data/backups/openclaw-mini/ ~/restauracion/espejo/
cat ~/restauracion/espejo/RESPALDO.txt
```

### 2. Instalar OpenClaw en la versión del espejo

`RESPALDO.txt` dice con qué versión de OpenClaw y de node se hizo. En una Mac nueva hay que instalarlas antes de nada: sin node no corre ni `openclaw`. Sustituye `<versión de openclaw>` y `<versión de node sin la v>` por las de la nota. No uses `--onboard`, porque crearía un estado nuevo encima del que vas a restaurar:

```sh
curl -fsSL --proto '=https' --tlsv1.2 https://openclaw.ai/install-cli.sh \
  | bash -s -- --prefix "$HOME/.openclaw" --version <versión de openclaw> --node-version <versión de node sin la v>
~/.openclaw/bin/openclaw --version
```

Comprueba que el instalador no dejó un gateway cargado. Este comando tiene que fallar con `Could not find service`:

```sh
launchctl print gui/$(id -u)/ai.openclaw.gateway
```

Si en cambio imprime el servicio, descárgalo con `launchctl bootout gui/$(id -u)/ai.openclaw.gateway` y vuelve a correr el `launchctl print`.

### 3. Copiar `home/` y después `bases/`

En este orden. `home/` trae el árbol sin las bases de datos, y `bases/` pone cada snapshot en el lugar de su base viva. Se excluyen `bin/` y `tools/` de `~/.openclaw` para conservar el OpenClaw y el node que acabas de instalar:

```sh
cd ~/restauracion/espejo
rsync -a --exclude '/.openclaw/bin/' --exclude '/.openclaw/tools/' home/ "$HOME"/
rsync -a bases/ "$HOME"/
chmod 700 ~/.ssh
sqlite3 ~/.openclaw/state/openclaw.sqlite 'pragma integrity_check'
```

El `integrity_check` tiene que imprimir `ok`. Si `RESPALDO.txt` nombra alguna base en "Bases copiadas tal cual", esa no salió de `sqlite3 .backup` sino de una copia cruda, así que revísala con su propio `integrity_check`.

El enlace `~/.openclaw/respaldos` apunta a `~/openclaw-respaldos-viejos`, y el espejo guarda el enlace pero no sigue su destino. En la Mac nueva queda colgando; crea la carpeta con `mkdir ~/openclaw-respaldos-viejos` si algún instalador la necesita.

### 4. Reinstalar lo que no está en el espejo

`RESPALDO.txt` termina con el listado de `~/.local/bin`, con nombres y tamaños. Son binarios que se vuelven a bajar, así que vuelve a instalar los que necesites (muse-bin, agy, gog, uv, himalaya). Lo mismo con las cachés de los perfiles de Chrome y los renders de `~/.openclaw/workspace/media`: no están y no hacen falta para arrancar.

### 5. Cargar los LaunchAgents

Antes de cargar el gateway, comprueba que el node de su plist existe en esta Mac:

```sh
plutil -p ~/Library/LaunchAgents/ai.openclaw.gateway.plist | grep -m1 node
```

Si la ruta no existe, regenera el plist con `~/.openclaw/bin/openclaw gateway install --force`. Después carga todos:

```sh
mkdir -p ~/Library/Logs/openclaw ~/Library/Logs/goncloud
for p in ~/Library/LaunchAgents/ai.openclaw.*.plist ~/Library/LaunchAgents/ai.goncloud.*.plist \
         ~/Library/LaunchAgents/cc.goncloud.*.plist; do
  launchctl bootstrap gui/$(id -u) "$p"
done
```

Esto también reactiva este respaldo diario (`ai.goncloud.respaldo-completo`).

### 6. Rehacer los inicios de sesión

- **CLI `claude`.** Su sesión vive en el llavero. Corre `claude` y luego `/login`.
- **Proveedores de modelos.** `~/.openclaw/bin/openclaw models status --probe` dice cuáles fallan. Vuelve a entrar con `~/.openclaw/bin/openclaw models auth login --provider <proveedor>`.
- **Navegador de claw.** Abre el perfil `claw` y vuelve a iniciar sesión en Seller Central .com y .com.mx, Flex y Gmail.
- **WhatsApp**, si está configurado y dejó de recibir. Vuelve a vincularlo.
- **Plugins.** Si falta algún `node_modules`, corre `~/.openclaw/bin/openclaw plugins update <id>` por cada uno.

### 7. Comprobar

Cada comprobación tiene su resultado esperado:

```sh
~/.openclaw/bin/openclaw gateway status     # el gateway corre y responde
~/.openclaw/bin/openclaw models status      # sin proveedores en error
~/.openclaw/bin/openclaw agent --agent main --timeout 180 --message "Responde solo: listo"   # contesta "listo"
~/.openclaw/bin/openclaw cron list --all    # las automatizaciones de la Mini (43 al 2026-10-15)
```

Manda un mensaje a claw por Telegram y espera su respuesta. Por último, corre el respaldo una vez con `launchctl kickstart gui/$(id -u)/ai.goncloud.respaldo-completo` y revisa que el log termine en `terminado sin fallas`.

## OpenBot

OpenBot corre solo en la MacBook de David. Su estado vive en `~/Library/Application Support/OpenBot` (unos 1.9 GB, de los que `provider-runtimes` es 1.7 GB regenerable). `scripts/mac/respaldo-openbot.sh` corre a las 03:45 con el LaunchAgent `ai.goncloud.respaldo-openbot` y sube `openbot-backup-AAAAMMDD.tar.gz` a `/mnt/data/backups/openbot/` (los 2 más nuevos). El archivo pesa unos 150 a 200 MB; si pasa de 1 GB, la corrida falla y avisa porque entró algo regenerable. Si la MacBook está dormida, launchd lo corre al despertar. Una falla avisa con una notificación local de macOS; el aviso remoto lo da `vigila-respaldos` a las 72 h.

### Instalar el respaldo en la MacBook

Primero deja la llave pública de la MacBook en `~clawbackup` con la línea `command="/usr/local/bin/recibe-respaldo openbot"` y `restrict` que está en [Instalar el receptor en gonserver](#instalar-el-receptor-en-gonserver), y la llave del servidor en `~/.ssh/known_hosts` para `10.13.13.1` y `100.127.167.103`. La llave privada vive en `~/.ssh/openbot_goncloud` (se cambia con `OB_LLAVE`).

Como David, desde una copia de este repo:

```sh
mkdir -p ~/bin ~/Library/Logs/goncloud
cp scripts/mac/respaldo-openbot.sh scripts/mac/respaldo-comun.sh ~/bin/
sed -e "s|__HOME__|$HOME|g" \
  scripts/mac/ai.goncloud.respaldo-openbot.plist > ~/Library/LaunchAgents/ai.goncloud.respaldo-openbot.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/ai.goncloud.respaldo-openbot.plist
launchctl kickstart gui/$(id -u)/ai.goncloud.respaldo-openbot
```

Termina bien cuando el log cierra en `terminado sin fallas` y gonserver tiene el archivo del día:

```sh
tail -5 ~/Library/Logs/goncloud/respaldo-openbot.log
ssh gonserver 'ls -l /mnt/data/backups/openbot/'
```

### Restaurar OpenBot en otra Mac

1. Cierra OpenBot. Luego trae el archivo más nuevo y comprueba su sha256:

   ```sh
   ssh gonserver 'ls -l /mnt/data/backups/openbot/'
   F=AAAAMMDD
   ssh gonserver "cd /mnt/data/backups/openbot && sha256sum openbot-backup-$F.tar.gz"
   mkdir -p ~/restauracion && cd ~/restauracion
   scp "gonserver:/mnt/data/backups/openbot/openbot-backup-$F.tar.gz" .
   shasum -a 256 "openbot-backup-$F.tar.gz"
   ```

2. Desempaca sobre el estado de OpenBot. Si ya hay una instalación, muévela antes a un lado:

   ```sh
   [ -e "$HOME/Library/Application Support/OpenBot" ] && \
     mv "$HOME/Library/Application Support/OpenBot" "$HOME/Library/Application Support/OpenBot.antes"
   mkdir -p "$HOME/Library/Application Support/OpenBot"
   tar -xzf ~/restauracion/openbot-backup-$F.tar.gz -C "$HOME/Library/Application Support/OpenBot"
   sqlite3 "$HOME/Library/Application Support/OpenBot/openbot.db" 'pragma integrity_check'
   ```

   El `integrity_check` tiene que imprimir `ok`.

3. Abre OpenBot y, desde la app, reinstala los runtimes de proveedores (`provider-runtimes` no está en el archivo porque se regenera). Vuelve a iniciar sesión en los proveedores que lo pidan.

## Hermes

La PC de Hermes sube `hermes-backup-AAAAMMDD.tar` al mismo receptor, con la familia `hermes`. Cambió del `.tar.gz` al `.tar` sin comprimir para que restic pueda deduplicar los archivos que no cambian de una noche a otra; las dos extensiones conviven durante el cambio y el receptor las trata como una sola serie, guardando las 2 más nuevas por la fecha del nombre. Un `.tar` no trae CRC, así que el receptor lo valida con `tar -tf` y además exige la marca de fin de archivo, dos bloques de 512 bytes en cero, que cualquier corte se lleva. Cómo se respalda y cómo se reinstala Hermes está en el README de goncloud-hermes, sección [Respaldo y reinstalacion](https://github.com/gon0801/goncloud-hermes#respaldo-y-reinstalacion).
