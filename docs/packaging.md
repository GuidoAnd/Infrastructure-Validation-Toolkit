# Empaquetado

La distribución se llama `infra-toolkit`. El paquete Python se importa como
`ivt`. El comando instalado `ivt` y `python main.py` llaman a la misma función
`ivt.cli:main`. La versión del wheel, de `--version` y de los informes JSON
proviene de `ivt/__init__.py`.

## Construir el wheel

Desde la raíz del proyecto, con un entorno virtual activo de Python 3.12
o superior, ejecuta los siguientes comandos.

```sh
python -m pip install -r requirements-dev.txt
python -m pip check
python -m build --wheel --no-isolation
```

El archivo se genera en `dist/`. La opción `--no-isolation` reutiliza las
herramientas fijadas en el entorno. El wheel contiene el código de IVT y
declara sus dependencias. Para reproducir también las versiones transitivas
al instalarlo, usa `-c requirements.txt` con `python -m pip install`.

## Mantener las dependencias

`pyproject.toml` fija las dependencias directas. Con `pip-tools` se generan
dos archivos que se guardan en Git junto al cambio que los motiva.

- `requirements.txt` incluye la ejecución y sus dependencias transitivas.
- `requirements-dev.txt` añade pruebas, construcción y herramientas de
  bloqueo. Incluye `colorama` explícitamente para cubrir Windows aunque el
  bloqueo se genere en Linux.

Usa Python 3.13 con las herramientas de desarrollo instaladas. Conserva los
archivos existentes para que el resolvedor reutilice las versiones compatibles.
Regenera ambos archivos desde la raíz del proyecto.

```sh
python -m piptools compile --no-build-isolation --allow-unsafe --strip-extras --no-header --no-annotate -o requirements.txt pyproject.toml
python -m piptools compile --no-build-isolation --allow-unsafe --strip-extras --no-header --no-annotate --extra dev --build-deps-for wheel -o requirements-dev.txt pyproject.toml
git diff --exit-code -- requirements.txt requirements-dev.txt
```

La opción `--allow-unsafe` permite fijar también `pip` y `setuptools`.
Sin cambios de dependencias, la regeneración debe conservar ambos archivos.
Para corregir una vulnerabilidad, incompatibilidad o fallo, cambia la versión
directa en `pyproject.toml` o añade `--upgrade-package nombre==versión` a los
comandos de compilación que incluyan esa dependencia transitiva. Revisa el
diff y comprueba que cada dependencia de ejecución tenga la misma versión
en ambos archivos. Vuelve a instalar las dependencias de desarrollo, ejecuta
`python -m pip check`, corre `python -m pytest -q` y reconstruye el wheel.
