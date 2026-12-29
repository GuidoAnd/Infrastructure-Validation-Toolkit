# Utilidades

Ejecuta los comandos desde la raíz del repositorio con el [entorno virtual activo](../README.md).

## Validar la configuración

```sh
python main.py --config config.example.json --validate-only
```

IVT revisa todo el JSON sin abrir conexiones, medir recursos, comprobar las rutas de destino ni crear informes. Una URL bien formada puede superar la validación aunque el servicio esté apagado.

- Si la configuración es válida, imprime `Configuration valid.` y devuelve `0`.
- Si encuentra un error, lo indica en `stderr` y devuelve `2`. Combinar `--validate-only` con `--output` también devuelve `2`.

## Comprobar la salud de una aplicación

El [ejemplo de salud](../examples/application-health.json) consulta `http://127.0.0.1:8000/api/health`. Adapta la URL y los umbrales a un servicio autorizado. El tipo `http` admite tanto HTTP como HTTPS.

```sh
python main.py --config examples/application-health.json
```

El ejemplo exige HTTP 200 y `"status": "healthy"` en el primer nivel del JSON. La respuesta debe completarse en un máximo de 2000 ms y ocupar hasta 65 536 bytes descomprimidos.

| Respuesta dentro de los límites | Resultado | Motivo en `details.reason` |
| --- | --- | --- |
| HTTP 200 con `{"status":"healthy"}` | `PASS` | Se omite |
| HTTP 200 con `{"status":"degraded"}` | `FAIL` | `json_mismatch` |
| HTTP 200 con `{}` | `FAIL` | `missing_json_key` |
| HTTP 503 | `FAIL` | `unexpected_status` |

La terminal muestra el código recibido y el esperado. Para guardar ambos junto con el motivo del fallo, agrega `--output health.json` y elige una ruta libre. Consulta los [campos del informe](output.md).

## Plazo global y límites

```sh
python main.py --config config.example.json --timeout-total 5
```

Los cinco segundos son orientativos. Sin `--timeout-total`, IVT ejecuta las comprobaciones sin plazo global.

| Opción | Alcance |
| --- | --- |
| `--timeout-total` en la CLI | Segundos para toda la ejecución, incluidos la validación, los checks, los reintentos, las esperas y la salida. |
| `timeout` en HTTP o TCP | Segundos de espera por operación de red. El valor predeterminado es 5. |
| `max_response_ms` en HTTP | Tiempo máximo aceptable de una respuesta completa, en milisegundos. Se evalúa al terminar la lectura. |
| `max_body_bytes` en HTTP | Tamaño máximo del cuerpo descomprimido, en bytes. Al superarlo, IVT corta la lectura y devuelve `FAIL` con motivo `body_too_large`. |

Un servidor puede enviar datos lentamente sin agotar cada espera de lectura. Si vence el plazo global, IVT detiene la ejecución, escribe `deadline_exceeded` en `stderr` y devuelve `2`. Puede faltar el informe. En CI, configura un límite externo mayor para permitir el arranque y el cierre del proceso. Consulta las [limitaciones de uso](limitations.md).

## Reintentos HTTP y TCP

Por defecto, IVT realiza un intento. Para dar tiempo a que arranque un servicio, agrega `"attempts": 3` y `"retry_delay_seconds": 1` a su entrada en el JSON. Esto permite hasta tres intentos en total, con un segundo entre ellos. Todos comparten el plazo global.

IVT reintenta fallos transitorios de conexión, esperas de red agotadas y respuestas HTTP 502, 503 o 504 distintas del estado esperado. Un HTTP 200 con contenido inesperado finaliza el check sin reintentos. El informe registra `attempts_used` y un único resultado por comprobación. Consulta las [reglas de configuración](config.md) y los [códigos de salida](exit_codes.md).

## Identificar el entorno de ejecución

Usa `--environment` para distinguir informes del mismo servicio en distintos entornos. Elige una etiqueta de texto imprimible, como `pruebas` o `integracion`. La etiqueta se guarda en el informe. Evita incluir credenciales en ella, en los identificadores o en las rutas registradas.

```sh
python main.py --config examples/application-health.json --environment pruebas --output health-pruebas.json
```

La etiqueta es opcional. Si la omites, el campo `environment` vale `null`. Cada ejecución genera un `run_id` propio. Consulta el [esquema del informe](output.md).

## Conservar resultados en un pipeline

El [ejemplo de pipeline](../examples/run_pipeline.py) ejecuta la CLI desde la raíz del repositorio. Adapta el archivo de configuración y usa un directorio de artefactos de tu entorno de CI.

```sh
python examples/run_pipeline.py --config config.example.json --artifacts artifacts --environment pruebas --timeout-total 5
```

El ejemplo crea un directorio único por ejecución dentro de `artifacts/`. Captura el código del proceso antes de guardar `exit-code.txt`. Conserva `stderr.log` y, cuando IVT puede publicarlo, `report.json`. Configura el pipeline para archivar el directorio incluso cuando falle la tarea.

Continúa solo con código `0` e informe presente. Con `1`, consulta los resultados con estado `FAIL` y su `reason_code`. Con `2`, revisa primero `stderr.log`. Si el proceso hijo termina con un código inesperado, el ejemplo guarda ese valor y devuelve `2`. Registra las cancelaciones externas desde el sistema de CI, ya que este puede interrumpir también el script antes de guardar los archivos.
