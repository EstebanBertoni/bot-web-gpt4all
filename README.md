# Bot Web GPT4All

Aplicacion de escritorio (ejecutable) para completar formularios web de forma asistida con un modelo local **GPT4All**.

La app permite:
- Enviar una tarea (instrucciones + datos) y una URL.
- Analizar la pagina y detectar campos de formulario automaticamente.
- Generar un plan de llenado con GPT4All.
- Completar los campos en el navegador.
- Devolver una solucion con resumen, detalle de campos y captura de pantalla.

## Requisitos

- Windows (probado) / compatible con Python 3.10+
- Python 3.10+
- Un modelo local GPT4All en formato `.gguf`

## Instalacion

```bash
pip install -r requirements.txt
python -m playwright install chromium
```

## Configuracion

Edita `config.env`:

```env
GPT_MODEL=modelos/mistral.gguf
URL=https://ejemplo.com/formulario
HEADLESS=False
TIMEOUT_MS=30000
EXTRA_CONTEXT=
```

- `GPT_MODEL`: ruta al modelo `.gguf` (relativa a la carpeta del proyecto o absoluta).
- `URL`: URL por defecto que aparece en la app.
- `HEADLESS`: `True` para ejecutar sin mostrar navegador.
- `EXTRA_CONTEXT`: datos fijos opcionales que el bot usara como contexto.

Coloca el modelo en la carpeta indicada, por ejemplo:

```
bot-web-gpt4all/
  modelos/
    mistral.gguf
```

## Uso (aplicacion)

```bash
python main.py
```

1. Escribe o confirma la **URL** del formulario.
2. Escribe la **tarea** con los datos/instrucciones.
3. Pulsa **Enviar tarea**.
4. Espera a que el bot procese la pagina; la solucion aparecera en el panel de resultado.

La app guarda capturas en `screenshots/`.

## Generar ejecutable (.exe)

En Windows:

```bat
build_exe.bat
```

O manualmente:

```bash
pip install -r requirements.txt
python -m playwright install chromium
python -m PyInstaller --noconfirm --onefile --windowed --name BotWebGPT4All main.py
```

El ejecutable queda en `dist/BotWebGPT4All.exe`.

> Nota: el modelo `.gguf` no se empaqueta dentro del exe; debe estar disponible en la ruta configurada.

## Estructura

```
bot-web-gpt4all/
  main.py              # App de escritorio (Tkinter)
  config.py            # Carga de configuracion
  config.env           # Configuracion local
  bot/
    llm.py             # Integracion con GPT4All
    form_reader.py     # Deteccion de campos del formulario
    runner.py          # Ejecucion end-to-end de la tarea
    task_manager.py    # Ejecucion asincrona de tareas
  requirements.txt
  build_exe.bat
```

## Como funciona

1. **Lectura de pagina**: Playwright abre la URL y extrae campos (input/select/textarea), etiquetas, placeholders y opciones.
2. **Planificacion**: se envia al modelo GPT4All la tarea + el esquema de campos + contexto de la pagina, y responde con un JSON de llenado.
3. **Ejecucion**: el bot completa los campos y (opcionalmente) envia el formulario.
4. **Solucion**: se devuelve un resumen con lo completado, lo omitido y una captura.

## Notas

- Si el modelo no esta disponible, la app igualmente detecta los campos y reporta el diagnostico.
- Revisa la captura y el resultado antes de usar en formularios sensibles.
- Para sitios con login/CAPTCHA/2FA puede requerirse intervencion manual.
