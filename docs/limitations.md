# Limitaciones conocidas de IVT

La prioridad indica el impacto potencial de cada limitación al usar los resultados en una automatización.

## Prioridad media

### Duración de las comprobaciones HTTP

El parámetro `timeout` de Requests se aplica a la conexión y a las esperas entre lecturas. Si el servidor sigue enviando datos antes de agotar cada espera, la petición puede durar más que el timeout configurado. IVT evalúa `max_response_ms` cuando termina de recibir el cuerpo. Superar ese umbral durante la descarga no cancela la petición.

Los checks se ejecutan en orden. Mientras una petición siga activa, los siguientes esperan. Antes de usar IVT como condición de despliegue, define una duración máxima para el paso del pipeline y cómo tratar su cancelación. [Implementación HTTP](../ivt/checks/http_check.py)

### Plazo global y cierre

Con `--timeout-total`, un supervisor usa un reloj monotónico y detiene al ejecutor incluso si recibe datos lentamente. Si vence el plazo durante las comprobaciones, el informe solicitado puede faltar. Si vence después de publicar el archivo, el informe completo puede existir aunque la ejecución devuelva 2. Un cierre forzado puede dejar un archivo temporal.

Como punto de partida para el ejemplo local de ocho checks, prueba con 5 segundos. En Linux con Python 3.13.5, cinco ejecuciones por escenario promediaron 1,35 s sin incidencias, 1,75 s con 400 ms de demora HTTP y 2,39 s con un 503, un segundo de espera y un 200. Se incluyeron una muestra de CPU de un segundo y la exportación JSON. Ajusta el plazo con mediciones de tu entorno y considera cuántos intentos quieres permitir.

El tiempo observado desde fuera incluye el arranque del intérprete y la recogida del ejecutor. La prueba de descarga continua admite hasta 2 segundos adicionales sobre un plazo de 2 segundos. Esta tolerancia de prueba no garantiza un máximo de cierre en cualquier plataforma. En CI, configura un límite externo mayor y deja margen para recoger los registros.

### Memoria necesaria para HTTP

IVT lee por bloques y conserva el cuerpo para analizarlo solo cuando se solicita `expected_json`. Sin `max_body_bytes`, el tamaño admitido es ilimitado. Para respuestas de salud pequeñas se recomienda comenzar con 65 536 bytes. El límite se aplica al cuerpo descomprimido. El consumo total de memoria también incluye los búferes de lectura y los objetos creados al interpretar el JSON. [Implementación HTTP](../ivt/checks/http_check.py)

### Memoria en contenedores

En Docker o Podman, `psutil.virtual_memory()` puede informar de la memoria del host. Un contenedor próximo a su límite de cgroups podría obtener `PASS` si el host aún dispone de suficiente memoria. Contrasta `total_gb`, `available_gb` y `usage_percent` con los límites y las métricas del contenedor antes de usar `max_usage_percent` para tomar decisiones. [Métricas del sistema](../ivt/checks/system_check.py)

### Reproducibilidad de la instalación

IVT fija las versiones de Requests, psutil, Rich y pytest. El instalador resuelve sus dependencias transitivas según el intérprete, la plataforma y los paquetes disponibles en el momento de la instalación. Dos entornos pueden diferir aunque se usen los mismos archivos de requisitos. [Dependencias de ejecución](../requirements.txt) y [desarrollo](../requirements-dev.txt)

## Prioridad baja

### Alcance de los resultados

Una respuesta HTTP aceptada o una conexión TCP establecida acredita la condición configurada para ese destino en ese momento. La aplicación puede tener otras funciones o dependencias con fallos. Las métricas de CPU, RAM, disco y rutas corresponden al entorno donde se ejecuta IVT. La CPU se mide durante el intervalo configurado y pueden quedar picos fuera de la muestra. [Configuración](config.md)

### Identificación del almacenamiento

Los campos `partition`, `disk_name` y `mountpoint` son datos auxiliares. En LVM, RAID, overlayfs o entornos virtualizados pueden identificar un volumen lógico, una capa o un dispositivo virtual. El almacenamiento puede abarcar varios discos físicos. Si falta información de montaje, estos campos pueden valer `null`. [Consulta de disco](../ivt/checks/system_check.py)

### Lectura y escritura

El check `read` lee hasta 4096 bytes desde el inicio de un archivo regular. Un archivo vacío y legible puede devolver `PASS`. El check `write` escribe tres bytes en un archivo temporal, sincroniza y cierra el archivo. Cada check evalúa una operación independiente. El tamaño de estas muestras y la caché del sistema limitan su utilidad para estimar el rendimiento sostenido. [Acceso a archivos](../ivt/checks/filesystem_check.py)

### Interrupción de la exportación JSON

IVT escribe y sincroniza un temporal en el directorio solicitado. Cuando termina, publica el archivo completo mediante un enlace físico en POSIX o un cambio de nombre en Windows. Si el destino ya existe, lo conserva. En POSIX, un sistema de archivos sin soporte para enlaces físicos puede impedir la publicación.

Una terminación abrupta antes de la publicación puede dejar un temporal huérfano y la ruta final libre. Si el proceso termina después de publicar, el informe puede existir aunque falte la confirmación en pantalla. Comprueba el destino antes de reintentar. La persistencia de la entrada del directorio ante un corte de energía depende del sistema de archivos. [Exportación JSON](../ivt/core/reporter.py)

### Codificación de la terminal

Si la terminal no puede representar un carácter, IVT lo muestra mediante una secuencia de escape. El identificador original se conserva al leer el JSON. [Resultados](output.md)

## Compatibilidad comprobada para v0.1

| Sistema | Python | Evidencia |
|---|---|---|
| Linux | 3.12.16 y 3.13.5 | 80 pruebas aprobadas en cada entorno con las versiones directas fijadas. |
| Windows 11 | 3.13.7 | 80 pruebas aprobadas en PowerShell y ocho checks en PASS en una revisión anterior a la publicación de v0.1. |

Queda pendiente verificar la versión publicada de v0.1 en Windows y macOS. Python 3.11 carece del parámetro `delete_on_close` que utiliza la exportación JSON. La versión mínima admitida es Python 3.12.
