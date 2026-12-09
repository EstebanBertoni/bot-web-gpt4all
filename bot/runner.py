from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

from config import EXTRA_CONTEXT, HEADLESS, SCREENSHOTS_DIR, TIMEOUT_MS, URL
from bot.form_reader import extract_fields_from_page
from bot.llm import GPT4AllEngine, LLMNotAvailableError


def _now_slug() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _normalize(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _match_field(plan_key: str, fields: list[dict[str, Any]]) -> dict[str, Any] | None:
    k = _normalize(plan_key)
    if not k:
        return None
    # exact matches first
    for f in fields:
        if k in {_normalize(f.get("name", "")), _normalize(f.get("id", "")), _normalize(f.get("label", ""))}:
            return f
    # contains match
    for f in fields:
        hay = " | ".join([
            _normalize(f.get("name", "")),
            _normalize(f.get("id", "")),
            _normalize(f.get("label", "")),
            _normalize(f.get("placeholder", "")),
        ])
        if k and k in hay:
            return f
    return None


def _fill_one(page, field: dict[str, Any], value: str) -> tuple[bool, str]:
    selector = field.get("selector")
    if not selector:
        return False, "sin selector"
    tag = field.get("tag")
    input_type = (field.get("input_type") or "text").lower()
    v = value if value is not None else ""
    v_str = str(v)

    try:
        loc = page.locator(selector).first
        if tag == "select":
            # intentar por label, luego por value
            try:
                loc.select_option(label=v_str)
            except Exception:
                try:
                    loc.select_option(value=v_str)
                except Exception:
                    # ultimo intento: buscar opcion que contenga
                    options = field.get("options") or []
                    match = None
                    nv = _normalize(v_str)
                    for opt in options:
                        if nv and (nv == _normalize(opt) or nv in _normalize(opt) or _normalize(opt) in nv):
                            match = opt
                            break
                    if match:
                        loc.select_option(label=match)
                    else:
                        return False, f"opcion no encontrada: {v_str}"
            return True, "ok"

        if input_type in {"checkbox", "radio"}:
            desired = _normalize(v_str) in {"true", "1", "si", "sí", "yes", "y", "on", "checked"}
            if input_type == "radio" and not desired:
                return True, "omitido (radio false)"
            if desired:
                loc.check()
            else:
                loc.uncheck()
            return True, "ok"

        # texto / textarea / date / number / email etc.
        loc.click(timeout=3000)
        try:
            loc.fill(v_str, timeout=5000)
        except Exception:
            # fallback para componentes raros
            loc.press_sequentially(v_str, delay=20)
        return True, "ok"
    except Exception as e:
        return False, str(e)[:200]


def run_task(task: str, url: str | None = None, headless: bool | None = None, timeout_ms: int | None = None) -> dict[str, Any]:
    """Ejecuta una tarea de llenado de formulario de punta a punta."""
    target_url = (url or URL or "").strip()
    if not target_url:
        return {
            "ok": False,
            "error": "No se especifico URL. Configura URL en config.env o ingresala en la app.",
        }

    use_headless = HEADLESS if headless is None else bool(headless)
    use_timeout = int(timeout_ms or TIMEOUT_MS)

    result: dict[str, Any] = {
        "ok": False,
        "task": task,
        "url": target_url,
        "final_url": target_url,
        "title": "",
        "fields_detected": [],
        "plan": None,
        "filled": [],
        "skipped": [],
        "screenshot": None,
        "notes": "",
        "error": None,
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "finished_at": None,
    }

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=use_headless)
        context = browser.new_context(locale="es-AR")
        page = context.new_page()
        page.set_default_timeout(use_timeout)
        try:
            page.goto(target_url, wait_until="domcontentloaded", timeout=use_timeout)
            page.wait_for_timeout(1500)
            try:
                page.wait_for_load_state("networkidle", timeout=min(use_timeout, 8000))
            except PlaywrightTimeoutError:
                pass

            result["final_url"] = page.url
            result["title"] = page.title()

            try:
                body_text = page.inner_text("body")
            except Exception:
                body_text = ""
            page_text = " ".join(body_text.split())[:6000]

            fields = extract_fields_from_page(page)
            result["fields_detected"] = fields

            if not fields:
                result["notes"] = "No se detectaron campos de formulario en la pagina."
                # igual sacamos screenshot
            # Plan con LLM
            plan = None
            llm_error = None
            try:
                engine = GPT4AllEngine()
                context_text = page_text
                if EXTRA_CONTEXT:
                    context_text = f"DATOS EXTRA CONFIGURADOS: {EXTRA_CONTEXT}\n\n{context_text}"
                plan = engine.plan_form_fill(task=task, form_schema=fields, page_context=context_text)
            except LLMNotAvailableError as e:
                llm_error = str(e)
                # Plan de respaldo: no llenar nada, pero devolver diagnostico
                plan = {"fields": [], "submit": False, "notes": llm_error}
            except Exception as e:
                llm_error = f"Error al consultar el modelo: {e}"
                plan = {"fields": [], "submit": False, "notes": llm_error}

            result["plan"] = plan
            if llm_error:
                result["notes"] = llm_error

            # Aplicar plan
            planned_fields = plan.get("fields", []) if isinstance(plan, dict) else []
            for item in planned_fields:
                if not isinstance(item, dict):
                    continue
                key = str(item.get("key") or item.get("name") or item.get("id") or item.get("label") or "")
                value = item.get("value", "")
                if not key:
                    continue
                field = _match_field(key, fields)
                if not field:
                    result["skipped"].append({"key": key, "value": value, "reason": "no se encontro campo"})
                    continue
                ok, msg = _fill_one(page, field, value)
                entry = {
                    "key": key,
                    "selector": field.get("selector"),
                    "label": field.get("label") or field.get("name") or field.get("id"),
                    "value": value,
                    "ok": ok,
                    "detail": msg,
                }
                (result["filled"] if ok else result["skipped"]).append(entry)

            # Submit opcional
            did_submit = False
            if isinstance(plan, dict) and plan.get("submit"):
                try:
                    # buscar boton de submit
                    btn = page.query_selector('button[type="submit"], input[type="submit"], button:has-text("Enviar"), button:has-text("Submit"), button:has-text("Guardar")')
                    if btn:
                        btn.click(timeout=5000)
                        page.wait_for_timeout(1500)
                        did_submit = True
                except Exception as e:
                    result["skipped"].append({"key": "__submit__", "value": True, "reason": f"no se pudo enviar: {e}"})

            # Screenshot
            shot_name = f"resultado_{_now_slug()}.png"
            shot_path = SCREENSHOTS_DIR / shot_name
            try:
                page.screenshot(path=str(shot_path), full_page=True)
                result["screenshot"] = str(shot_path)
            except Exception:
                result["screenshot"] = None

            # Notas finales
            plan_notes = plan.get("notes", "") if isinstance(plan, dict) else ""
            summary_parts = [
                f"Pagina: {result['title'] or result['final_url']}",
                f"Campos detectados: {len(fields)}",
                f"Campos completados: {len(result['filled'])}",
                f"Campos omitidos: {len(result['skipped'])}",
                f"Submit: {'si' if did_submit else 'no'}",
            ]
            if plan_notes:
                summary_parts.append(f"Notas: {plan_notes}")
            if llm_error and not plan_notes:
                summary_parts.append(f"Aviso: {llm_error}")
            result["notes"] = "\n".join(summary_parts)
            result["ok"] = True if (len(result["filled"]) > 0 or not llm_error) else False
            # Si no hubo modelo pero si hubo deteccion, lo marcamos como ok parcial con aviso
            if llm_error and len(fields) > 0 and len(result["filled"]) == 0:
                result["ok"] = True
                result["notes"] += "\n\nSe detectaron campos pero no se pudo generar el plan automaticamente porque el modelo no esta disponible."

        except Exception as e:
            result["error"] = str(e)
            result["ok"] = False
            try:
                shot_name = f"error_{_now_slug()}.png"
                shot_path = SCREENSHOTS_DIR / shot_name
                page.screenshot(path=str(shot_path), full_page=True)
                result["screenshot"] = str(shot_path)
            except Exception:
                pass
        finally:
            result["finished_at"] = datetime.now().isoformat(timespec="seconds")
            context.close()
            browser.close()

    return result
