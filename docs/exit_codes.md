# Códigos de salida

La CLI devuelve un único código al sistema operativo. Para identificar qué check determinó el resultado, consulta los estados del [informe](output.md).

| Código | Cuándo se devuelve | Ejemplo |
|---|---|---|
| `0` | Todos los checks ejecutados cumplen sus condiciones y el reporte solicitado termina correctamente. | El uso de CPU coincide con el máximo permitido y la ruta existe. |
| `1` | Al menos un check devuelve `FAIL` y los demás devuelven `PASS` o `FAIL`. | El servicio devuelve HTTP 503 cuando se espera 200, o el archivo indicado en `read` está ausente. |
| `2` | Argumentos o configuración inválidos, algún `ERROR`, vencimiento del plazo global o fallo de ejecución o reporte. | Un identificador está duplicado, falla la consulta de memoria o el archivo de salida ya existe. |

La prioridad es `2 > 1 > 0`. Con una configuración válida, IVT continúa tras un fallo individual mientras quede tiempo. Una secuencia `FAIL`, `ERROR`, `PASS` devuelve `2`. La validación de la configuración ocurre antes de ejecutar los checks. Una configuración rechazada termina con `2` y omite la generación del informe.

El resumen refleja los checks. La exportación ocurre después y puede elevar el código a `2` incluso con todos los checks en `PASS`. Si el destino existe, IVT conserva su contenido. Consulta la salida de error y elige una ruta nueva para reintentar.

Cuando vence `--timeout-total`, IVT devuelve `2` y escribe `deadline_exceeded` en stderr. Un timeout de red individual puede terminar en `FAIL` y código `1` si se agotan los intentos y no hay otros errores. Una cancelación externa debe tratarse por separado en CI.

## Consultar el código desde un script

Guarda el código inmediatamente después de ejecutar IVT. El [ejemplo de pipeline](utilities.md) conserva el código y la salida de error aunque falte el informe.

En Bash, captura el estado incluso si el script tiene activo `set -e`.

```bash
code=0
python main.py --config config.example.json || code=$?
echo "$code"
```

En PowerShell, usa la variable de salida del último programa.

```powershell
python main.py --config config.example.json
$code = $LASTEXITCODE
Write-Output $code
```
