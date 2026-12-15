# Configuración de IVT

Pasa a `--config` la ruta de un archivo JSON en UTF-8. IVT valida el archivo completo antes del primer check y ejecuta las entradas en orden. Si encuentra un error, indica el problema en la salida de error. Por ejemplo, `checks[1]` identifica la segunda entrada.

## Ejemplo completo

Puedes copiar [config.example.json](../config.example.json) y conservar solo las comprobaciones que necesites. Los valores del ejemplo son configurables. Los dos primeros checks requieren un servicio autorizado en loopback. El último realiza una escritura temporal.

```json
{
  "checks": [
    {
      "id": "local_http",
      "type": "http",
      "url": "http://127.0.0.1:8000/",
      "expected_status": 200,
      "max_response_ms": 1000,
      "timeout": 5
    },
    {
      "id": "local_tcp",
      "type": "tcp",
      "host": "127.0.0.1",
      "port": 8000,
      "timeout": 5
    },
    {
      "id": "local_memory",
      "type": "memory",
      "max_usage_percent": 90
    },
    {
      "id": "project_disk",
      "type": "disk",
      "path": ".",
      "min_free_percent": 10
    },
    {
      "id": "project_readme",
      "type": "filesystem",
      "path": "README.md",
      "kind": "file"
    },
    {
      "id": "local_cpu",
      "type": "cpu",
      "max_usage_percent": 85,
      "interval_seconds": 1
    },
    {
      "id": "project_read",
      "type": "read",
      "path": "README.md"
    },
    {
      "id": "project_write",
      "type": "write",
      "path": "."
    }
  ]
}
```

## Estructura

| Campo | Valor esperado |
|---|---|
| `checks` | Única clave del objeto raíz. Contiene una lista de uno o más objetos. |
| `id` | Texto único por check que permite reconocerlo en la terminal y en el informe. |
| `type` | Uno de los ocho tipos que se describen abajo. Determina qué otros campos admite la entrada. |

Todos los campos son obligatorios salvo los indicados como opcionales. Usa cadenas imprimibles con al menos un carácter distinto de espacio y números JSON finitos para las métricas. IVT rechaza claves repetidas, campos desconocidos y valores fuera de rango. Los límites indicados son inclusivos salvo cuando se exige un valor positivo.

## Red

| Tipo | Campo | Condición o uso |
|---|---|---|
| `http` | `url` | URL HTTP o HTTPS del destino de la petición GET. IVT verifica TLS en HTTPS y evalúa la respuesta inicial sin seguir redirecciones. |
| `http` | `expected_status` | Entero entre 100 y 599. Debe coincidir con el código recibido. |
| `http` | `max_response_ms` | Máximo de milisegundos hasta completar la lectura de la respuesta. Admite cero. |
| `tcp` | `host` | Nombre de host o dirección IP. Especifica el puerto por separado. |
| `tcp` | `port` | Entero entre 1 y 65535. IVT intenta establecer la conexión y después cierra el socket. |
| Ambos | `timeout` | Opcional. Segundos de espera, mayores que cero. Predeterminado de 5 segundos. |

HTTP necesita cumplir ambas condiciones. El tiempo se mide con un reloj monotónico. El timeout de Requests limita las esperas individuales de red y la operación completa puede durar más. Tanto HTTP como TCP admiten destinos remotos. Cada resultado acredita únicamente la condición comprobada.

## Recursos y rutas locales

Las mediciones corresponden al entorno visible para el proceso, incluido su contenedor cuando corresponda. Las rutas relativas parten del directorio desde el que se ejecuta la CLI.

| Tipo | Campo | Condición o uso |
|---|---|---|
| `cpu`, `memory` | `max_usage_percent` | Máximo permitido entre 0 y 100. CPU mide el uso agregado durante la muestra y memoria toma el porcentaje de RAM en uso al consultar. |
| `cpu` | `interval_seconds` | Opcional. Duración de la muestra entre 0,1 y 60 segundos. El valor predeterminado es 1. En JSON escribe los decimales con punto, por ejemplo `0.25`. |
| `disk` | `path` | Ruta existente que identifica el sistema de archivos cuya capacidad se consulta. |
| `disk` | `min_free_percent` | Porcentaje mínimo de espacio libre, entre 0 y 100. |
| `filesystem` | `path` | Ruta cuya existencia se comprueba. |
| `filesystem` | `kind` | Opcional. `file` exige un archivo regular y `directory` un directorio. Si se omite, basta con que exista la ruta. |
| `read` | `path` | Archivo regular existente. IVT intenta leer hasta 4096 bytes desde el inicio. Un archivo vacío y legible devuelve `PASS`. |
| `write` | `path` | Directorio existente. IVT crea un archivo temporal, escribe tres bytes, sincroniza y elimina el temporal al cerrarlo. |

Puedes configurar cada check por separado. Si usabas `read_write`, sustituye esa entrada por `write` con la ruta del directorio y agrega `read` con otro `id` y la ruta del archivo que quieras leer. Cada check produce su propio estado.

Para limitar la ejecución a consultas de solo lectura, omite `write` y la opción `--output`. Las métricas calculadas se describen en [Resultados](output.md).
