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

Para un entorno de ejecución basta con instalar `requirements.txt`. IVT usa `requests` para HTTP, `psutil` para las métricas locales y `rich` para presentar los resultados en la terminal. Las pruebas usan `pytest`. Ambos archivos fijan las versiones directas y transitivas.

## Ejecución

Adapta los destinos y umbrales de [config.example.json](config.example.json) a tu entorno. El ejemplo incluye ocho comprobaciones. HTTP y TCP apuntan al puerto local 8000, `read` lee una muestra de `README.md` y `write` crea y elimina un archivo temporal en el directorio actual.

Desde la raíz del repositorio, ejecuta las comprobaciones y guarda el informe con un nombre de archivo nuevo.

```sh
python main.py --config config.example.json --output results.json
```

La opción `--config` indica qué configuración usar. Con `--output`, IVT guarda un informe JSON con el identificador de ejecución, el resumen y la lista `results`, sin sobrescribir informes existentes. Omite esta opción para ver los resultados solo en la terminal.

## Documentación

- [Empaquetado](docs/packaging.md) explica cómo regenerar los bloqueos y construir el wheel que incluye el comando `ivt`.
- La guía de [utilidades](docs/utilities.md) explica cómo validar la configuración, comprobar la salud de una aplicación y ajustar los plazos, límites y reintentos. También incluye un ejemplo para pipelines.
- [Configuración](docs/config.md) detalla los campos obligatorios y los valores predeterminados.
- [Resultados](docs/output.md) describe la salida en terminal y el informe JSON.
- [Códigos de salida](docs/exit_codes.md) explica cómo interpretar una ejecución desde un script.
- [Limitaciones de uso](docs/limitations.md) cubre los tiempos de espera HTTP, el consumo de memoria, las métricas en contenedores y la exportación.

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
| v0.1.3 | Verificada | Plazo global y reintentos configurables para HTTP y TCP. |
| v0.1.4 | Verificada | Informes JSON con metadatos, resumen y motivos por comprobación. |
| v0.1.5 | Verificada | Paquete instalable, comando `ivt` y dependencias bloqueadas. |
