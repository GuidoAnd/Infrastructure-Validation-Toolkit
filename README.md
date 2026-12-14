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
python -c "import requests, psutil, pytest"
```

Para un entorno de ejecución basta con instalar `requirements.txt`. IVT usará `requests` para HTTP y `psutil` para las métricas locales. Las pruebas usarán `pytest`.

## Configuración prevista

[config.example.json](config.example.json) contiene un objeto con una lista `checks` no vacía. Cada entrada declara un `id` único y un `type`. La CLI validará toda la configuración antes del primer check. Los objetivos, límites y tiempos del ejemplo se pueden cambiar en el JSON.

| Tipo | Campos específicos | Condición de éxito |
|---|---|---|
| `http` | `url`, `expected_status`, `max_response_ms`, `timeout` opcional | Coinciden el estado HTTP y el esperado, y la respuesta completa tarda como máximo el umbral indicado. |
| `tcp` | `host`, `port`, `timeout` opcional | Se establece la conexión al puerto indicado. |
| `memory` | `max_usage_percent` | El uso de memoria local es igual o inferior al máximo. |
| `disk` | `path`, `min_free_percent` | El sistema de archivos que contiene la ruta tiene al menos ese porcentaje de espacio libre. |
| `filesystem` | `path`, `kind` opcional | La ruta existe. Si se indica `kind`, coincide con `file` o `directory`, según lo solicitado. |

Los puertos válidos van de 1 a 65535 y los porcentajes de 0 a 100. El umbral en milisegundos admite cero. El timeout se expresa en segundos positivos. En HTTP y TCP, omitir `timeout` aplica el valor predeterminado de 5 segundos. HTTP medirá hasta completar la lectura con un reloj monotónico, verificará TLS para HTTPS y desactivará las redirecciones por defecto. El timeout de requests limita esperas de red individuales y la duración total puede superarlo.

Los ejemplos de red apuntan a loopback y presuponen un servicio autorizado en el puerto indicado. La memoria, el disco y las rutas corresponden al entorno del proceso, incluido su contenedor cuando proceda. Un puerto abierto o una respuesta HTTP esperada solo acreditan la condición comprobada.

## Interfaz y resultados previstos

```sh
python main.py --config config.example.json --output results.json
```

La terminal mostrará un resultado por check, en orden. `--output` es opcional y exportará los mismos resultados en JSON. Cada resultado incluirá `id`, `type`, `status`, `message` y `duration_ms`, con `details` opcional. La duración mide la ejecución del check. Un fallo individual permitirá continuar con el siguiente.


| Código | Resultado |
|---|---|
| 0 | Todos los checks devuelven `PASS`. |
| 1 | Alguna condición devuelve `FAIL` y las demás se pudieron evaluar. |
| 2 | Configuración inválida, algún `ERROR` que impidió evaluar un check, o fallo de ejecución o reporte. Si el destino existe, la CLI lo conservará e informará el conflicto. |

El código 2 tiene prioridad sobre el 1. La suite prevista se ejecutará con `python -m pytest -q` y usará mocks, archivos temporales y servicios de loopback.

## Versiones

| Versión | Estado | Descripción |
| --- | --- | --- |
| v0.1 | En desarollo |La CLI prevista para v0.1 mostrará un resultado por comprobación e indicará si se cumple la condición (`PASS`), si se incumple (`FAIL`) o si un error impide evaluarla (`ERROR`). Un script podrá usar el código de salida para decidir si continúa una tarea y consultar el reporte JSON para identificar qué comprobación requiere atención.|
