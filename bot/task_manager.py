from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from bot.runner import run_task


@dataclass
class Task:
    id: str
    task: str
    url: str
    status: str = "pending"  # pending | running | done | error
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    finished_at: str | None = None
    result: dict[str, Any] | None = None
    error: str | None = None


class TaskManager:
    def __init__(self):
        self._tasks: dict[str, Task] = {}
        self._lock = threading.Lock()

    def submit(self, task_text: str, url: str, on_done: Callable[[Task], None] | None = None) -> Task:
        task_id = uuid.uuid4().hex[:10]
        task = Task(id=task_id, task=task_text, url=url)
        with self._lock:
            self._tasks[task_id] = task

        thread = threading.Thread(target=self._run, args=(task_id, task_text, url, on_done), daemon=True)
        thread.start()
        return task

    def _run(self, task_id: str, task_text: str, url: str, on_done: Callable[[Task], None] | None):
        with self._lock:
            task = self._tasks[task_id]
            task.status = "running"
        try:
            result = run_task(task=task_text, url=url)
            with self._lock:
                task = self._tasks[task_id]
                task.result = result
                task.status = "done" if result.get("ok") else "error"
                task.error = result.get("error")
                task.finished_at = datetime.now().isoformat(timespec="seconds")
        except Exception as e:
            with self._lock:
                task = self._tasks[task_id]
                task.status = "error"
                task.error = str(e)
                task.finished_at = datetime.now().isoformat(timespec="seconds")
        finally:
            if on_done:
                try:
                    on_done(self._tasks[task_id])
                except Exception:
                    pass

    def get(self, task_id: str) -> Task | None:
        with self._lock:
            return self._tasks.get(task_id)

    def list(self) -> list[Task]:
        with self._lock:
            return list(self._tasks.values())
