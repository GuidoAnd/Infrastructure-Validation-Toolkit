# Resultados de IVT

## Terminal

IVT muestra cada check en el orden de configuración. La tabla interactiva de Rich incluye el estado, el identificador, el tipo, la duración en milisegundos y el mensaje. En terminales con color, `PASS` aparece en verde, `FAIL` en amarillo y `ERROR` en rojo y negrita. Al redirigir la salida, cada línea de resultado incluye también los detalles disponibles en texto JSON.

El resumen cuenta los tres estados. Por ejemplo, una ejecución con dos condiciones cumplidas y una incumplida muestra lo siguiente.

```text
Summary: PASS=2 FAIL=1 ERROR=0
```

## Informe JSON

Con `--output results.json`, IVT crea un informe UTF-8 y confirma la escritura con `JSON report saved to` y la ruta absoluta. El directorio de destino debe existir. Si el archivo ya existe, IVT lo conserva y devuelve el código 2. En sistemas POSIX, la publicación del informe requiere que el destino admita enlaces físicos. Para consultar solo la terminal, omite `--output`.

El esquema 2.0 conserva la lista `results` en el orden de configuración. Los lectores de v0.1 que acceden a esa lista pueden ignorar los campos nuevos. Para leer un informe anterior, comprueba si existe `schema_version` antes de consultar los metadatos.

| Campo raíz | Significado |
| --- | --- |
| `schema_version` | Versión del formato del informe, independiente de la versión del programa. |
| `ivt_version` | Versión de IVT que generó el informe. |
| `run_id` | UUID v4 que identifica la ejecución. |
| `started_at_utc` | Fecha y hora de inicio en UTC con formato ISO 8601. |
| `duration_ms` | Tiempo monotónico desde el análisis de los argumentos hasta el final de las comprobaciones. Incluye la carga de configuración, el arranque del ejecutor si corresponde y las esperas. Excluye la impresión y la exportación. |
| `environment` | Etiqueta indicada mediante `--environment`, o `null` si se omite. IVT no copia variables del sistema. |
| `summary` | `total` cuenta los resultados. `pass`, `fail` y `error` cuentan sus estados finales, incluidos los ceros. Los reintentos no incrementan el total. |
| `results` | Lista con un resultado por comprobación. |

### Ejemplo de informe

```json
{
  "schema_version": "2.0",
  "ivt_version": "0.1.4",
  "run_id": "840d9633-855e-4fab-a94c-6c567a9c93aa",
  "started_at_utc": "2026-12-28T10:15:30.123456+00:00",
  "duration_ms": 1250.7,
  "environment": "pruebas",
  "summary": {"total": 1, "pass": 1, "fail": 0, "error": 0},
  "results": [
    {
      "id": "local_cpu",
      "type": "cpu",
      "status": "PASS",
      "reason_code": "ok",
      "message": "Local CPU usage is 23.5% over 1 s (maximum 85%).",
      "duration_ms": 1001.24,
      "details": {
        "usage_percent": 23.5,
        "max_usage_percent": 85,
        "interval_seconds": 1
      }
    }
  ]
}
```

### Campos de cada resultado

| Campo | Significado |
|---|---|
| `id` | Identificador único de la entrada de configuración. |
| `type` | Tipo de check que produjo el resultado. |
| `status` | `PASS` si se cumple la condición, `FAIL` si se incumple o `ERROR` si la evaluación falla. |
| `reason_code` | Código estable del motivo. Úsalo junto con `status` y `type` para clasificar el resultado desde un script. |
| `message` | Explicación legible en inglés. Para automatizaciones, consulta `status` y los [códigos de salida](exit_codes.md). |
| `duration_ms` | Duración total del check en milisegundos, incluidas las operaciones auxiliares. La tabla la redondea a tres decimales. |
| `details` | Objeto opcional de mediciones y criterios. Puede faltar o contener datos parciales si la consulta falla. |

## Motivos de los resultados

| `reason_code` | Interpretación |
| --- | --- |
| `ok` | Se cumplen las condiciones del check. |
| `validator_error` | Una excepción inesperada impidió completar el validador. |
| `dns_failed`, `tcp_timeout`, `connection_failed`, `unreachable` | Falló la resolución TCP, venció la espera, falló la conexión o el destino es inalcanzable, respectivamente. |
| `tcp_error` | Error local de resolución, conexión o cierre del socket. |
| `cpu_limit_exceeded`, `memory_limit_exceeded` | El uso de CPU o memoria superó el máximo. |
| `low_disk_space` | El espacio libre es inferior al mínimo. |
| `cpu_error`, `memory_error`, `disk_error`, `zero_capacity` | Falló la consulta del recurso o el sistema de archivos informó capacidad cero. |
| `path_missing`, `path_kind_mismatch`, `filesystem_error` | La ruta falta, tiene otro tipo o no se pudo inspeccionar. |
| `read_failed`, `write_failed`, `incomplete_write` | Falló el acceso solicitado o se escribió solo parte de la muestra. |
| `read_error`, `write_error` | Un error operativo impidió evaluar el acceso. Consulta `details.failed_stage`. |

En fallos HTTP, `reason_code` conserva el valor de `details.reason`. La sección «Interpretar un fallo HTTP» describe cada valor.

## Campos de details

Las capacidades usan GB decimales (1 GB = 1.000.000.000 bytes). Los porcentajes se expresan en la escala de 0 a 100.

| Tipo | Campo | Significado |
|---|---|---|
| `http`, `tcp` | `attempts_used` | Número de intentos realizados, incluido el primero. |
| `http` | `status_code` | Código HTTP recibido, incluso si se corta la lectura. Se omite si no se recibieron las cabeceras. |
| `http` | `expected_status` | Código configurado como condición de éxito. |
| `http` | `response_ms` | Milisegundos hasta recibir la respuesta completa, incluido el cuerpo. Se omite si se interrumpe la descarga. |
| `http` | `max_response_ms` | Límite de respuesta usado para la comparación. |
| `http` | `reason` | Motivo de un fallo o error HTTP. Se omite en `PASS`. |
| `http` | `max_body_bytes` | Límite configurado cuando se interrumpe una descarga por exceso de tamaño. |
| `cpu`, `memory` | `usage_percent` | Uso agregado de CPU durante la muestra o uso actual de RAM. |
| `cpu`, `memory` | `max_usage_percent` | Porcentaje máximo aceptado. |
| `cpu` | `interval_seconds` | Intervalo de muestreo solicitado en segundos. |
| `memory` | `total_gb` | RAM total visible. |
| `memory` | `available_gb` | RAM disponible en el momento de la consulta. |
| `disk` | `total_gb` | Capacidad del sistema de archivos que contiene la ruta consultada. |
| `disk` | `free_percent` | Espacio disponible para el proceso como porcentaje de la capacidad total. |
| `disk` | `min_free_percent` | Porcentaje mínimo exigido. |
| `disk` | `partition` | Dispositivo o volumen asociado al montaje. |
| `disk` | `disk_name` | Nombre del dispositivo visible o del disco padre si Linux permite identificarlo. |
| `disk` | `mountpoint` | Punto de montaje más específico que contiene la ruta. |
| `read` | `path` | Archivo regular consultado. |
| `read` | `bytes_read` | Bytes leídos, de 0 a 4096. El contenido del archivo se mantiene fuera del informe. |
| `read` | `read_ms` | Tiempo de lectura en milisegundos. Los datos pueden estar en caché. |
| `write` | `path` | Directorio configurado para el archivo temporal. |
| `write` | `bytes_written` | Bytes aceptados por la escritura. Una escritura completa abarca tres bytes. |
| `write` | `write_ms` | Tiempo de escritura, vaciado del búfer y sincronización en milisegundos. |
| `read`, `write` | `failed_stage` | Etapa del fallo, cuando corresponde. Para lectura puede ser `open`, `read` o `close`. Para escritura, `create`, `write` o `close`. |

Los metadatos de montaje pueden valer `null` si el sistema no permite obtenerlos. Los tiempos de lectura o escritura quedan en `null` si la operación correspondiente no terminó.

Cada comprobación HTTP o TCP produce un único resultado. `duration_ms` incluye todos los intentos y las esperas intermedias. El estado y los datos HTTP corresponden al último intento. Por ejemplo, si un 503 va seguido de un 200 válido, se informa `PASS`, `attempts_used` vale 2 y `response_ms` mide la respuesta 200. El check `filesystem` omite `details`.

Si se agota el plazo global, puede faltar el archivo. IVT publica únicamente informes completos. Comprueba el [código de salida](exit_codes.md) antes de utilizar el resultado.

## Interpretar un fallo HTTP

El código HTTP pertenece a la respuesta del servicio. El estado de IVT indica si se cumplieron todas las condiciones. Por ejemplo, una respuesta HTTP 200 puede producir `FAIL` si el JSON indica que el servicio está degradado.

| `details.reason` | Interpretación |
| --- | --- |
| `unexpected_status` | El código recibido difiere de `expected_status`. |
| `response_too_slow` | La respuesta completa superó `max_response_ms`. |
| `invalid_json` | El cuerpo no se pudo interpretar como JSON. |
| `missing_json_key` | Falta una clave requerida. |
| `json_mismatch` | El cuerpo no es un objeto o un valor difiere en tipo o contenido. |
| `body_too_large` | El cuerpo descomprimido superó `max_body_bytes`. |
| `request_failed` | Falló la conexión, se agotó una espera o falló la lectura de la respuesta. |
| `request_error` | Un error operativo impidió evaluar la petición. |

Una lectura interrumpida conserva su motivo. En respuestas completas, IVT evalúa primero el código HTTP, luego la latencia y finalmente el contenido. Informa la primera condición incumplida. La terminal usa el nombre estándar del código si está disponible. El informe omite el cuerpo, la URL y los valores de `expected_json`.
