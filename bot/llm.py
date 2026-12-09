from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from config import MODEL_PATH


class LLMNotAvailableError(RuntimeError):
    pass


class GPT4AllEngine:
    """Wrapper simple sobre GPT4All para generar respuestas locales."""

    def __init__(self, model_path: Path = MODEL_PATH):
        self.model_path = Path(model_path)
        self._model = None

    def _ensure_model(self):
        if self._model is not None:
            return self._model
        if not self.model_path.exists():
            raise LLMNotAvailableError(
                f"No se encontro el modelo GPT4All en: {self.model_path}. "
                "Descarga un modelo .gguf y configura GPT_MODEL en config.env."
            )
        try:
            from gpt4all import GPT4All  # type: ignore
        except Exception as e:
            raise LLMNotAvailableError(
                "No se pudo importar gpt4all. Instala dependencias con: pip install gpt4all"
            ) from e

        # GPT4All acepta nombre de archivo y carpeta
        self._model = GPT4All(
            model_name=self.model_path.name,
            model_path=str(self.model_path.parent),
            allow_download=False,
        )
        return self._model

    def generate(self, prompt: str, max_tokens: int = 1024, temp: float = 0.2) -> str:
        model = self._ensure_model()
        with model.chat_session():
            return model.generate(prompt, max_tokens=max_tokens, temp=temp).strip()

    def plan_form_fill(self, task: str, form_schema: list[dict[str, Any]], page_context: str = "") -> dict[str, Any]:
        """Pide al LLM un plan de llenado en JSON.

        Retorna un dict con:
          - "fields": { selector_or_name: value, ... }
          - "actions": lista opcional de acciones (click/submit/select)
          - "notes": notas
        """
        schema_text = json.dumps(form_schema, ensure_ascii=False, indent=2)
        prompt = f"""
Eres un asistente que completa formularios web.
Recibiras una TAREA del usuario, el ESQUEMA de campos detectados en la pagina y un CONTEXTO de la pagina.
Debes responder UNICAMENTE con un JSON valido (sin markdown, sin explicaciones fuera del JSON).

Formato de respuesta:
{{
  "fields": [
    {{"key": "<name|id|label>", "value": "<valor a escribir o seleccionar>", "type": "<text|select|checkbox|radio|textarea|date|number|email|password>"}}
  ],
  "submit": true,
  "notes": "breve nota de lo que hiciste"
}}

Reglas:
- Usa solo campos que existan en el esquema.
- Si falta un dato, infiere un valor razonable y seguro o deja el campo fuera.
- Para checkbox/radio usa value "true" o "false".
- Para select usa el texto visible de la opcion.
- No inventes URLs ni credenciales.

TAREA DEL USUARIO:
{task}

CONTEXTO DE LA PAGINA:
{page_context[:4000]}

ESQUEMA DE CAMPOS:
{schema_text}
""".strip()
        raw = self.generate(prompt, max_tokens=1200, temp=0.1)
        return self._parse_json_response(raw)

    @staticmethod
    def _parse_json_response(text: str) -> dict[str, Any]:
        # Intentar parsear directo
        try:
            return json.loads(text)
        except Exception:
            pass
        # Buscar bloque JSON
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except Exception:
                pass
        return {"fields": [], "submit": False, "notes": f"No se pudo parsear JSON. Respuesta: {text[:500]}"}
