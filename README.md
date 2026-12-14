# Infrastructure Validation Toolkit

IVT es una herramienta de línea de comandos en Python para comprobar servicios e infraestructura según criterios definidos en un archivo JSON. Para un servicio HTTP, comprueba si la respuesta tiene el código de estado esperado y llega completa dentro del tiempo indicado. Para TCP, verifica si se puede establecer una conexión con el host y el puerto configurados. En el entorno donde se ejecuta, evalúa el uso de memoria, el espacio libre en disco y la existencia de archivos o directorios.


## Preparar el entorno

Desde la raíz del repositorio, con Python 3.13 o superior, crea y activa un entorno virtual. En Linux o macOS:

```sh
python3 -m venv .venv
. .venv/bin/activate
```

En Windows con PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Con el entorno activo, instala las dependencias de desarrollo y comprueba las importaciones:

```sh
python -m pip install -r requirements-dev.txt
python -c "import requests, psutil, rich, pytest"
```

Para un entorno de ejecución basta con instalar `requirements.txt`. IVT usa `requests` para HTTP, `psutil` para las métricas locales y `rich` para presentar los resultados en la terminal. Las pruebas usan `pytest`.

## Configuración

[config.example.json](config.example.json) contiene un objeto con una lista `checks` no vacía. Cada entrada declara un `id` único y un `type`. La CLI valida toda la configuración antes del primer check. Los objetivos, límites y tiempos del ejemplo se pueden cambiar en el JSON.

| Tipo | Campos específicos | Condición de éxito |
|---|---|---|
| `http` | `url`, `expected_status`, `max_response_ms`, `timeout` opcional | Coinciden el estado HTTP y el esperado, y la respuesta completa tarda como máximo el umbral indicado. |
| `tcp` | `host`, `port`, `timeout` opcional | Se establece la conexión al puerto indicado. |
| `memory` | `max_usage_percent` | El uso de memoria local es igual o inferior al máximo. |
| `disk` | `path`, `min_free_percent` | El sistema de archivos que contiene la ruta tiene al menos ese porcentaje de espacio libre. |
| `filesystem` | `path`, `kind` opcional | La ruta existe. Si se indica `kind`, coincide con `file` o `directory`, según lo solicitado. |

Al ejecutar los checks de memoria y disco, IVT añade automáticamente estos campos a `details` en el JSON de resultados:

| Tipo | Campos generados |
|---|---|
| `memory` | `total_gb` indica la RAM total y `available_gb` la RAM disponible en el momento del check. |
| `disk` | `total_gb` indica la capacidad del sistema de archivos que contiene `path`. `partition` identifica el dispositivo o volumen, `disk_name` indica el nombre del disco y `mountpoint` su punto de montaje. |

Las capacidades se expresan en GB decimales (1 GB = 1.000.000.000 bytes).

Los puertos válidos van de 1 a 65535 y los porcentajes de 0 a 100. El umbral en milisegundos admite cero. El timeout se expresa en segundos positivos. En HTTP y TCP, omitir `timeout` aplica el valor predeterminado de 5 segundos. HTTP mide hasta completar la lectura con un reloj monotónico, verifica TLS para HTTPS y desactiva las redirecciones por defecto. El timeout de requests limita esperas de red individuales y la duración total puede superarlo.

Los ejemplos de red apuntan a loopback y presuponen un servicio autorizado en el puerto indicado. La memoria, el disco y las rutas corresponden al entorno del proceso, incluido su contenedor cuando proceda. Un puerto abierto o una respuesta HTTP esperada solo acreditan la condición comprobada.

## Ejecución y resultados

```sh
python main.py --config config.example.json --output results.json
```

En una terminal interactiva, IVT muestra una tabla en el orden del archivo de configuración. Cada fila incluye el estado, el identificador, el tipo, la duración en milisegundos y el mensaje del check. El estado también se distingue por color: verde para `PASS`, amarillo para `FAIL` y rojo para `ERROR`. Al redirigir la salida a un archivo o a una tubería, IVT escribe una línea de texto por check.

Al terminar, la CLI cuenta los tres estados. Por ejemplo, una ejecución con dos comprobaciones satisfactorias y una condición incumplida muestra:

```text
Summary: PASS=2 FAIL=1 ERROR=0
```

La opción `--output` crea un archivo JSON con la lista `results`. Cada resultado contiene `id`, `type`, `status`, `message` y `duration_ms`, además de `details` cuando corresponde. En un check de disco, `details.total_gb` indica la capacidad total del sistema de archivos que contiene la ruta comprobada. Los campos `partition`, `disk_name` y `mountpoint` de `details` identifican el dispositivo o volumen, el nombre del disco y el punto de montaje, respectivamente. Cada uno puede valer `null` si el sistema no facilita ese dato. En un check de memoria, `details.total_gb` indica la RAM total y `details.available_gb` la RAM disponible en el momento de la comprobación. Las capacidades se expresan en GB decimales (1 GB = 1.000.000.000 bytes). Tras guardar el archivo, la CLI imprime `JSON report saved to` seguido de la ruta absoluta. Para consultar solo los resultados en terminal, omite `--output`.

| Código | Resultado |
|---|---|
| 0 | Todos los checks devuelven `PASS`. |
| 1 | Alguna condición devuelve `FAIL` y las demás se pudieron evaluar. |
| 2 | Configuración inválida, algún `ERROR` que impidió evaluar un check, o fallo de ejecución o reporte. Si el destino existe, la CLI lo conserva e informa el conflicto. |

El código 2 tiene prioridad sobre el 1. Un check posterior puede devolver `PASS` aunque uno anterior haya devuelto `FAIL` o `ERROR`.

## Pruebas

Con el entorno virtual activo, ejecuta la suite completa desde la raíz del repositorio:

```sh
python -m pytest -vvv
```

La opción `-vvv` aumenta el nivel de detalle de la salida de pytest. Para ejecutar un grupo por separado, usa `python -m pytest tests/unit -vvv` o `python -m pytest tests/integration -vvv`. Las pruebas de integración lanzan la CLI como subproceso, escriben en directorios temporales y comprueban HTTP y TCP en loopback con puertos asignados por el sistema.

## Versiones

| Versión | Estado | Descripción |
| --- | --- | --- |
| v0.1 | En desarrollo | CLI con comprobaciones configurables, tabla de resultados, resumen por estado y exportación JSON. |
