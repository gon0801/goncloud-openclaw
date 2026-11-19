# Activación de resúmenes de envíos: diseño

Estado: diseño aprobado por David. La implementación todavía no ha comenzado. La activación solo ocurrirá después de comprobar las lecturas reales y la conciliación histórica.

## 1. Objetivo y límites

Conectar el prototipo transaccional ya mergeado con las fuentes y canales reales para producir los tres cortes sin perder pedidos ni repetir entregas confirmadas.

Se reutilizan las rutinas existentes detrás de adaptadores estrechos. Reescribir las integraciones desde cero aumentaría el riesgo sin aportar una ventaja necesaria. Reactivar los prompts antiguos se descarta porque no representan parciales, cobertura por destinatario ni reintentos conservadores.

Los seis trabajos antiguos permanecen pausados. No se activa ningún envío durante la implementación ni durante las vistas previas con datos reales.

## 2. Módulos

Se conservan `domain`, `policy`, `planner`, `store`, `delivery` y `service` del prototipo. Se añaden estas fronteras:

- `live_sources.py`: adaptadores de Amazon, Seller Flex y Mercado Libre. Normalizan `SourceReport` y sus checks; no consultan cobertura ni eligen destinatarios.
- `live_sku.py`: equivalencias de SKU en Odoo. Nunca modifica elegibilidad ni completitud de plataforma.
- `live_channels.py`: correo, Telegram y fotos. Recibe una unidad, un canal y un destinatario por llamada; devuelve aceptación, rechazo conocido o incertidumbre.
- `live_history.py`: importación de HTML, marcas, fotos y recibos históricos con confianza explícita. Los originales se abren en solo lectura.
- `cli.py`: modos separados para vista previa real sin transporte y ejecución activa. La ejecución activa no se habilita con un cambio de texto en un prompt.

El libro nuevo y sus bloqueos viven fuera del clon, en `~/.openclaw-state/resumen-envios/`. Los registros antiguos no se truncan ni se reescriben.

## 3. Fuentes y tiempo

Amazon y Seller Flex usan el perfil `claw` con una sola sesión de navegador, también compartida con Gmail. No hay fan-out sobre ese perfil. Easy Ship exige pedidos y guías generadas. Mercado Libre mantiene por empacar y por confirmar como acciones independientes.

La elegibilidad, los plazos, los estados y las acciones salen únicamente de las plataformas. Odoo solo aporta la equivalencia interna del SKU. Los datos ilegibles producen los marcadores permitidos o fuente incompleta; nunca se sustituyen por la fecha de generación.

Los horarios usan `America/Vancouver` y la base IANA del ejecutor. El último repaso queda inicialmente a las 09:00. No se cambia a 11:00 sin medición real de preparación y recolecciones.

## 4. Entregas y conciliación

Cada canal implementa una frontera explícita:

- Gmail: borrador ausente y mensaje en Enviados con asunto y destinatario. El cierre del compose no es recibo.
- Telegram: `ok:true` y `message_id` por chat y parte. Esto prueba aceptación de API, no lectura humana.
- Fotos: una vista previa por línea y destinatario, después del resumen normal. La versión instalada del helper no se sobrescribe.

Una respuesta perdida no permite reintentar a ciegas. El intento queda incierto y primero se concilia. Los estados confirmados no se reabren por atraso, cambio de pago o cambio de formato.

La importación solo cierra cobertura con evidencia exacta de pedido/línea, canal, destinatario y recibo. Lo ambiguo queda pendiente de conciliación. La marca de agua comienza cuando exista cobertura continua en el libro nuevo; los pedidos nuevos posteriores no heredan la ambigüedad histórica.

## 5. Destinatarios

| Contenido | Operación por correo | David | Isabel | Jorge |
| --- | --- | --- | --- | --- |
| Principal con pedidos | Resumen combinado | Resumen | Resumen | No |
| Principal completo sin pedidos | No | Aviso corto | Aviso corto | No |
| Repaso con extras | Solo si contiene Amazon | Extras | Extras | No |
| Repaso completo sin extras ni faltantes | No | No | No | No |
| Revisión incompleta sin pedidos comprobados | No | Aviso Telegram | Aviso Telegram | No |
| Vista previa personalizada | No | Foto | Foto | Foto |

No se muestran montos ni costos. Jorge nunca recibe el resumen general.

## 6. Activación propuesta

Las nuevas invocaciones usan el mismo servicio idempotente y trabajos con identidad distinta de los seis antiguos:

| Invocación | Expresión en `America/Vancouver` |
| --- | --- |
| Principal: revisión | `0 18 * * 0-4` |
| Principal: armado | `15 18 * * 0-4` |
| Principal: entrega | `30 18 * * 0-4` |
| Temprano | `0 5 * * 1-5` |
| Último repaso | `0 9 * * 1-5` |

No se programa un segundo último repaso ni un vigía adicional. La conciliación pertenece al servicio.

La activación se realiza únicamente después de:

1. Comprobar en solo lectura que las seis fuentes producen los datos esperados y que los estados de panel se concilian con los conteos observados.
2. Generar vistas previas de los tres cortes con datos reales y compararlas con las plataformas, sin correo, Telegram, fotos ni cambios en pedidos.
3. Importar el historial y demostrar que ninguna cobertura desconocida se convierte en envío automático.
4. Revisar los resultados y comprobar que el despliegue contiene el SHA aprobado.
5. Ejecutar el primer corte real autorizado, verificar recibos por destinatario y solo entonces habilitar las cinco invocaciones.

No se fuerza un pedido ni un mensaje de prueba para producir una primera entrega: el contenido real del corte determina lo que corresponde enviar.

## 7. Verificación

- La batería existente de 29 ensayos debe permanecer verde.
- Nuevos ensayos de contrato para adaptadores reales usan respuestas anonimizadas y transportes falsos; las lecturas reales se validan por separado.
- Las vistas previas reales se comparan con panel/API y con el comportamiento anterior, sin usar Odoo como autoridad de elegibilidad.
- Se ensayan fuente tardía, fuente ausente, interrupción tras primera entrega, fallo al guardar y entrega incierta antes de activar.
- Después del primer corte real se leen los recibos por canal, destinatario, parte y foto. Los seis trabajos antiguos deben seguir en `enabled=0`.

## 8. Despliegue y retorno

El trabajo se entrega en rama y PR propios y se despliega en `/Users/gon/dev/goncloud-openclaw` mediante fast-forward del SHA mergeado. No hay instalación de dependencias ni reinicio del gateway.

El retorno es pausar los cinco trabajos nuevos, mantener los seis antiguos pausados y conservar el libro nuevo y todos los registros históricos. No se borran confirmaciones ni se reactivan los prompts antiguos.
