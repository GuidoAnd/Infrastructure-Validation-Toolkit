# Infrastructure Validation Toolkit

IVT es una herramienta de línea de comandos en Python para comprobar servicios e infraestructura según criterios definidos en un archivo JSON. Para un servicio HTTP, comprueba si la respuesta tiene el código de estado esperado y llega completa dentro del tiempo indicado. Opcionalmente, verifica campos JSON y limita el tamaño de la respuesta. Para TCP, verifica si se puede establecer una conexión con el host y el puerto configurados. En el entorno donde se ejecuta, evalúa el uso de CPU y memoria, el espacio libre en disco y la existencia de archivos o directorios. También puede verificar la lectura de un archivo existente y la escritura de un archivo temporal por separado.

## Preparar el entorno

IVT requiere **Python 3.12 o superior**. Se recomienda **Python 3.13**.

Desde la raíz del repositorio, crea y activa un entorno virtual. En Linux o macOS:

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

Para un entorno de ejecución basta con instalar `requirements.txt`. IVT usa `requests` para HTTP, `psutil` para las métricas locales y `rich` para presentar los resultados en la terminal. Las pruebas usan `pytest`. Ambos archivos fijan las versiones de las dependencias directas.

## Ejecución

Para validar la configuración completa antes de ejecutar las comprobaciones, usa el siguiente comando.

```sh
python main.py --config config.example.json --validate-only
```

Si la configuración es válida, la CLI imprime `Configuration valid.` y devuelve 0. Si hay errores, los comunica por stderr y devuelve 2. Este modo admite destinos inaccesibles porque solo revisa la configuración. No abre conexiones, mide recursos, inspecciona rutas de destino ni genera informes. Combinarlo con `--output` devuelve 2.

Para ejecutar las comprobaciones y guardar el informe, usa una ruta de salida nueva.

```sh
python main.py --config config.example.json --output results.json
```

La opción `--config` indica la ruta del JSON. El [ejemplo completo](config.example.json) incluye ocho checks. Adapta los objetivos y umbrales a tu entorno. HTTP y TCP apuntan a un servicio local en el puerto 8000. El check `read` lee una muestra de `README.md` y `write` crea y elimina un archivo temporal en el directorio actual. Para exportar el informe, elige un nombre de archivo nuevo.
La opción `--output` crea un archivo JSON con la lista `results`.

### Comprobar la salud de una aplicación

El [ejemplo de salud](examples/application-health.json) exige HTTP 200, el campo `"status": "healthy"` y un máximo de 65 536 bytes descomprimidos. Adapta la URL y los umbrales antes de ejecutarlo contra un servicio autorizado.

```sh
python main.py --config examples/application-health.json
```

La terminal muestra el código recibido y el esperado. Un `HTTP 503 Service Unavailable (expected 200)` indica que falló el estado HTTP. Un `HTTP 200 OK (expected 200)` con `"status": "degraded"` falla por contenido. En ambos casos IVT devuelve 1 si es la única comprobación. El [informe JSON](docs/output.md) distingue los motivos.

## Limitaciones de uso

El `timeout` HTTP limita las esperas de conexión y lectura. Un servidor que entrega datos lentamente puede mantener ocupado al proceso durante más tiempo. Si usas IVT en un pipeline, establece también un límite de duración para la tarea. Con `expected_json`, IVT almacena la respuesta para analizarla. Configura `max_body_bytes` para acotar su tamaño.

En Docker o Podman, el uso y la disponibilidad de RAM pueden reflejar la memoria del host. Antes de elegir un umbral, comprueba si las cifras corresponden al límite de memoria del contenedor.

Consulta las [limitaciones conocidas](docs/limitations.md) para interpretar las métricas, la compatibilidad y los errores de exportación.

## Documentación

- [Configuración](docs/config.md) explica los campos obligatorios, los límites y los valores predeterminados.
- [Resultados](docs/output.md) describe la terminal y los campos del informe JSON.
- [Códigos de salida](docs/exit_codes.md) explica cómo interpretar una ejecución desde un script.

## Pruebas

Con el entorno virtual activo, ejecuta la suite completa desde la raíz del repositorio:

```sh
python -m pytest -vvv
```

La opción `-vvv` aumenta el nivel de detalle de la salida de pytest. Para ejecutar un grupo por separado, usa `python -m pytest tests/unit -vvv` o `python -m pytest tests/integration -vvv`. Las pruebas de integración lanzan la CLI como subproceso, escriben en directorios temporales y comprueban HTTP y TCP en loopback con puertos asignados por el sistema.

## Versiones

| Versión | Estado | Descripción |
| --- | --- | --- |
| v0.1 | Publicada | CLI con comprobaciones configurables, tabla de resultados, resumen por estado y exportación JSON. |
| v0.1.1 | Verificada | Validación de la configuración con `--validate-only`. |
| v0.1.2 | Verificada | Código HTTP recibido y esperado, comparación de campos JSON y límite de tamaño de respuesta. |
