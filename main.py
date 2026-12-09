from __future__ import annotations

import json
import os
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext
from pathlib import Path

from config import URL
from bot.task_manager import TaskManager


class BotApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Bot Web GPT4All - Completado de Formularios")
        self.root.geometry("980x720")
        self.root.minsize(820, 600)

        self.manager = TaskManager()
        self.current_task_id: str | None = None
        self._build_ui()

    def _build_ui(self):
        # Header
        header = tk.Frame(self.root, padx=12, pady=10)
        header.pack(fill="x")
        tk.Label(
            header,
            text="Bot de Formularios Web (GPT4All)",
            font=("Segoe UI", 16, "bold"),
        ).pack(anchor="w")
        tk.Label(
            header,
            text="Ingresa una tarea y la URL del formulario. El bot analizara la pagina, completara los campos y devolvera la solucion.",
            font=("Segoe UI", 9),
            fg="#444444",
            wraplength=920,
            justify="left",
        ).pack(anchor="w", pady=(4, 0))

        # URL
        url_frame = tk.Frame(self.root, padx=12, pady=4)
        url_frame.pack(fill="x")
        tk.Label(url_frame, text="URL del formulario:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.url_var = tk.StringVar(value=URL or "")
        self.url_entry = tk.Entry(url_frame, textvariable=self.url_var, font=("Segoe UI", 10))
        self.url_entry.pack(fill="x", pady=(4, 0))

        # Task
        task_frame = tk.Frame(self.root, padx=12, pady=6)
        task_frame.pack(fill="both", expand=False)
        tk.Label(
            task_frame,
            text="Tarea / instrucciones (incluye los datos que el bot debe usar):",
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w")
        self.task_text = scrolledtext.ScrolledText(task_frame, height=8, font=("Segoe UI", 10), wrap="word")
        self.task_text.pack(fill="x", pady=(4, 0))
        self.task_text.insert(
            "1.0",
            "Completa el formulario con los datos indicados. "
            "Si falta algun dato, usa un valor razonable.\n"
            "Datos: \n- Nombre: \n- Email: \n- Telefono: \n- Observaciones: ",
        )

        # Actions
        actions = tk.Frame(self.root, padx=12, pady=8)
        actions.pack(fill="x")
        self.send_btn = tk.Button(
            actions,
            text="Enviar tarea",
            command=self.on_submit,
            bg="#1f6feb",
            fg="white",
            activebackground="#1a5fcc",
            activeforeground="white",
            font=("Segoe UI", 10, "bold"),
            padx=16,
            pady=6,
            relief="flat",
        )
        self.send_btn.pack(side="left")

        self.open_shot_btn = tk.Button(
            actions,
            text="Abrir captura",
            command=self.open_screenshot,
            font=("Segoe UI", 10),
            padx=12,
            pady=6,
        )
        self.open_shot_btn.pack(side="left", padx=(8, 0))
        self.open_shot_btn.config(state="disabled")

        self.clear_btn = tk.Button(
            actions,
            text="Limpiar resultado",
            command=self.clear_result,
            font=("Segoe UI", 10),
            padx=12,
            pady=6,
        )
        self.clear_btn.pack(side="left", padx=(8, 0))

        self.status_var = tk.StringVar(value="Listo.")
        tk.Label(actions, textvariable=self.status_var, font=("Segoe UI", 9), fg="#333333").pack(side="left", padx=(16, 0))

        # Result
        result_frame = tk.Frame(self.root, padx=12, pady=6)
        result_frame.pack(fill="both", expand=True)
        tk.Label(result_frame, text="Solucion / resultado:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.result_text = scrolledtext.ScrolledText(
            result_frame,
            height=16,
            font=("Consolas", 9),
            wrap="word",
            state="disabled",
        )
        self.result_text.pack(fill="both", expand=True, pady=(4, 0))

        self._last_screenshot: str | None = None

    def set_status(self, text: str):
        self.status_var.set(text)
        self.root.update_idletasks()

    def append_result(self, text: str, replace: bool = False):
        self.result_text.config(state="normal")
        if replace:
            self.result_text.delete("1.0", "end")
        self.result_text.insert("end", text + "\n")
        self.result_text.see("end")
        self.result_text.config(state="disabled")

    def clear_result(self):
        self.result_text.config(state="normal")
        self.result_text.delete("1.0", "end")
        self.result_text.config(state="disabled")
        self._last_screenshot = None
        self.open_shot_btn.config(state="disabled")
        self.set_status("Listo.")

    def on_submit(self):
        url = self.url_var.get().strip()
        task = self.task_text.get("1.0", "end").strip()
        if not url:
            messagebox.showwarning("Falta URL", "Ingresa la URL del formulario.")
            return
        if not task:
            messagebox.showwarning("Falta tarea", "Ingresa la tarea o instrucciones para el bot.")
            return

        self.send_btn.config(state="disabled")
        self.open_shot_btn.config(state="disabled")
        self._last_screenshot = None
        self.append_result(f"=== Nueva tarea ===\nURL: {url}\nTarea: {task}\n\nEjecutando...", replace=True)
        self.set_status("Ejecutando tarea... esto puede tardar unos momentos.")

        task_obj = self.manager.submit(task_text=task, url=url)
        self.current_task_id = task_obj.id
        self._poll_task(task_obj.id)

    def _poll_task(self, task_id: str):
        task = self.manager.get(task_id)
        if not task:
            self.set_status("Error: tarea no encontrada.")
            self.send_btn.config(state="normal")
            return

        if task.status in {"pending", "running"}:
            self.set_status("Ejecutando tarea... analizando pagina y completando formulario.")
            self.root.after(800, lambda: self._poll_task(task_id))
            return

        # Terminada
        self.send_btn.config(state="normal")
        result = task.result or {}
        self._render_result(task.status, result, task.error)
        if task.status == "done":
            self.set_status("Tarea completada.")
        else:
            self.set_status("Tarea finalizada con errores.")

    def _render_result(self, status: str, result: dict, error: str | None):
        lines = []
        lines.append(f"Estado: {status.upper()}")
        if error:
            lines.append(f"Error: {error}")
        if result.get("title"):
            lines.append(f"Titulo pagina: {result.get('title')}")
        if result.get("final_url"):
            lines.append(f"URL final: {result.get('final_url')}")
        lines.append("")

        notes = result.get("notes")
        if notes:
            lines.append("Resumen:")
            lines.append(notes)
            lines.append("")

        filled = result.get("filled") or []
        if filled:
            lines.append("Campos completados:")
            for item in filled:
                label = item.get("label") or item.get("key")
                lines.append(f"  - {label}: {item.get('value')} ({item.get('detail')})")
            lines.append("")

        skipped = result.get("skipped") or []
        if skipped:
            lines.append("Campos omitidos / avisos:")
            for item in skipped:
                label = item.get("label") or item.get("key")
                lines.append(f"  - {label}: {item.get('reason')}")
            lines.append("")

        plan = result.get("plan")
        if plan:
            lines.append("Plan generado (JSON):")
            try:
                lines.append(json.dumps(plan, ensure_ascii=False, indent=2))
            except Exception:
                lines.append(str(plan))
            lines.append("")

        screenshot = result.get("screenshot")
        if screenshot:
            lines.append(f"Captura: {screenshot}")
            self._last_screenshot = screenshot
            self.open_shot_btn.config(state="normal")
        else:
            self._last_screenshot = None
            self.open_shot_btn.config(state="disabled")

        self.append_result("\n".join(lines), replace=True)

    def open_screenshot(self):
        path = self._last_screenshot
        if not path or not Path(path).exists():
            messagebox.showinfo("Captura", "No hay captura disponible.")
            return
        try:
            os.startfile(path)  # Windows
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo abrir la captura: {e}")


def main():
    root = tk.Tk()
    # Icono por defecto de Tk es suficiente
    app = BotApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
