from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError


@dataclass
class FormField:
    index: int
    tag: str
    input_type: str
    name: str
    id: str
    label: str
    placeholder: str
    required: bool
    options: list[str]
    selector: str


def _css_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _build_selector(tag: str, name: str, elem_id: str, index: int) -> str:
    if elem_id:
        return f'[id="{_css_escape(elem_id)}"]'
    if name:
        return f'{tag}[name="{_css_escape(name)}"]'
    return f'{tag}:nth-of-type({index + 1})'


def extract_fields_from_page(page) -> list[dict[str, Any]]:
    """Extrae campos de formulario desde una pagina Playwright ya cargada."""
    fields: list[dict[str, Any]] = []
    handles = page.query_selector_all("input, select, textarea")
    seen = set()
    idx = 0
    for h in handles:
        try:
            tag = (h.evaluate("el => el.tagName.toLowerCase()") or "").strip()
            input_type = (h.get_attribute("type") or ("select" if tag == "select" else ("textarea" if tag == "textarea" else "text"))).lower()
            if input_type in {"hidden", "submit", "button", "image", "reset", "file"}:
                continue
            name = (h.get_attribute("name") or "").strip()
            elem_id = (h.get_attribute("id") or "").strip()
            placeholder = (h.get_attribute("placeholder") or "").strip()
            required = h.get_attribute("required") is not None

            label = ""
            if elem_id:
                label_el = page.query_selector(f'label[for="{_css_escape(elem_id)}"]')
                if label_el:
                    label = (label_el.inner_text() or "").strip()
            if not label:
                try:
                    label = (h.evaluate(
                        """el => {
                            const lab = el.closest('label');
                            if (lab) return (lab.innerText || '').trim();
                            const aria = el.getAttribute('aria-label');
                            if (aria) return aria.trim();
                            const labelled = el.getAttribute('aria-labelledby');
                            if (labelled) {
                                const t = document.getElementById(labelled);
                                if (t) return (t.innerText || '').trim();
                            }
                            const p = el.parentElement;
                            if (!p) return '';
                            const clone = p.cloneNode(true);
                            clone.querySelectorAll('input,select,textarea,button').forEach(n => n.remove());
                            return (clone.innerText || '').trim().slice(0, 120);
                        }"""
                    ) or "").strip()
                except Exception:
                    label = ""
            label = " ".join(label.split())[:200]

            options: list[str] = []
            if tag == "select":
                try:
                    options = h.evaluate(
                        """el => Array.from(el.options || []).map(o => (o.text || '').trim()).filter(Boolean).slice(0, 80)"""
                    ) or []
                except Exception:
                    options = []

            selector = _build_selector(tag, name, elem_id, idx)
            key = (selector, name, elem_id, label, input_type)
            if key in seen:
                continue
            seen.add(key)

            fields.append(asdict(FormField(
                index=idx,
                tag=tag,
                input_type=input_type,
                name=name,
                id=elem_id,
                label=label,
                placeholder=placeholder,
                required=required,
                options=options,
                selector=selector,
            )))
            idx += 1
        except Exception:
            continue
    return fields


def extract_page(url: str, headless: bool = False, timeout_ms: int = 30000) -> dict[str, Any]:
    """Abre la pagina y extrae campos de formulario y contexto util."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(locale="es-AR")
        page = context.new_page()
        page.set_default_timeout(timeout_ms)
        result: dict[str, Any] = {
            "url": url,
            "final_url": url,
            "title": "",
            "fields": [],
            "page_text": "",
            "error": None,
        }
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            page.wait_for_timeout(1500)
            try:
                page.wait_for_load_state("networkidle", timeout=min(timeout_ms, 8000))
            except PlaywrightTimeoutError:
                pass
            result["final_url"] = page.url
            result["title"] = page.title()
            try:
                body_text = page.inner_text("body")
            except Exception:
                body_text = ""
            result["page_text"] = " ".join(body_text.split())[:6000]
            result["fields"] = extract_fields_from_page(page)
        except Exception as e:
            result["error"] = str(e)
        finally:
            context.close()
            browser.close()
        return result
