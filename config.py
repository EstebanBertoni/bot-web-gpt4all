import os
import sys
from pathlib import Path


def _base_dir() -> Path:
    # Soporta ejecucion normal y PyInstaller (--onefile)
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


BASE_DIR = _base_dir()
CONFIG_ENV_PATH = BASE_DIR / "config.env"


def _parse_env_file(path: Path) -> dict:
    data = {}
    if not path.exists():
        return data
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        data[key] = value
    return data


def _to_bool(value: str, default: bool = False) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "y", "si", "sí"}


_env = _parse_env_file(CONFIG_ENV_PATH)

# Modelo GPT4All
GPT_MODEL = os.getenv("GPT_MODEL", _env.get("GPT_MODEL", "modelos/mistral.gguf"))
MODEL_PATH = (BASE_DIR / GPT_MODEL).resolve() if not os.path.isabs(GPT_MODEL) else Path(GPT_MODEL)

# Navegacion
URL = os.getenv("URL", _env.get("URL", ""))
HEADLESS = _to_bool(os.getenv("HEADLESS", _env.get("HEADLESS", "False")))
TIMEOUT_MS = int(os.getenv("TIMEOUT_MS", _env.get("TIMEOUT_MS", "30000")))

# Contexto extra opcional para el bot (puede incluir datos fijos)
EXTRA_CONTEXT = os.getenv("EXTRA_CONTEXT", _env.get("EXTRA_CONTEXT", ""))

# Directorios de salida
SCREENSHOTS_DIR = BASE_DIR / "screenshots"
LOGS_DIR = BASE_DIR / "logs"
SCREENSHOTS_DIR.mkdir(exist_ok=True)
LOGS_DIR.mkdir(exist_ok=True)
