"""YAML loader for Expiry Date task definitions."""

from __future__ import annotations

from pathlib import Path

import yaml

from expiry.tasks.schema import TaskSpec

DEFAULT_TASKS_DIR = Path("tasks")
EXTENDED_TASKS_DIR = Path("tasks_extended")


def load_task(path: str | Path) -> TaskSpec:
    """Load and validate a single task YAML file."""
    task_path = Path(path)
    raw = yaml.safe_load(task_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Task file {task_path} must contain a YAML mapping")
    return TaskSpec.model_validate(raw)


def load_tasks_dir(directory: str | Path = DEFAULT_TASKS_DIR) -> list[TaskSpec]:
    """Load all `.yaml`/`.yml` task files from a directory, sorted by filename."""
    tasks_dir = Path(directory)
    if not tasks_dir.is_dir():
        raise FileNotFoundError(f"Tasks directory not found: {tasks_dir}")

    paths = sorted(
        p for p in tasks_dir.iterdir() if p.is_file() and p.suffix.lower() in {".yaml", ".yml"}
    )
    tasks: list[TaskSpec] = []
    seen_ids: set[str] = set()
    for path in paths:
        task = load_task(path)
        if task.id in seen_ids:
            raise ValueError(f"Duplicate task id {task.id!r} in {path}")
        seen_ids.add(task.id)
        tasks.append(task)
    return tasks


def get_task(task_id: str, directory: str | Path = DEFAULT_TASKS_DIR) -> TaskSpec:
    """Look up a single task by id from a tasks directory."""
    for task in load_tasks_dir(directory):
        if task.id == task_id:
            return task
    raise KeyError(f"Task {task_id!r} not found in {directory}")
