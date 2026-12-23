"""Tests for the Pydantic task schema and YAML loader."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from expiry.tasks import TaskSpec, get_task, load_task, load_tasks_dir


def test_load_task_valid_yaml(tmp_path: Path) -> None:
    yaml_file = tmp_path / "sample.yaml"
    yaml_file.write_text(
        """
id: sample_task
title: Sample Task
prompt: Return x + 1
entrypoint: inc
reference_solution: |
  def inc(x):
      return x + 1
naive_solution: |
  def inc(x):
      return x
tz_invariant: true
cases:
  - name: basic
    args: [1]
    frozen_time: "2028-02-29T12:00:00+00:00"
    tz: UTC
    expected_type: int
invariants:
  - non_negative
  - name: greater_than
    params:
      value: 0
""".strip(),
        encoding="utf-8",
    )

    task = load_task(yaml_file)
    assert isinstance(task, TaskSpec)
    assert task.id == "sample_task"
    assert task.tz_invariant is True
    assert len(task.cases) == 1
    assert task.cases[0].expected_type == "int"
    assert task.invariants[0].name == "non_negative"
    assert task.invariants[1].params == {"value": 0}


def test_load_task_rejects_empty_cases(tmp_path: Path) -> None:
    yaml_file = tmp_path / "bad.yaml"
    yaml_file.write_text(
        """
id: bad_task
title: Bad Task
prompt: Nope
entrypoint: f
reference_solution: "def f(): return 1"
naive_solution: "def f(): return 0"
cases: []
""".strip(),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        load_task(yaml_file)


def test_load_tasks_dir_rejects_duplicate_ids(tmp_path: Path) -> None:
    content = """
id: dup
title: Dup
prompt: Dup
entrypoint: f
reference_solution: "def f(): return 1"
naive_solution: "def f(): return 0"
cases:
  - args: []
""".strip()
    (tmp_path / "a.yaml").write_text(content, encoding="utf-8")
    (tmp_path / "b.yaml").write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match="Duplicate task id"):
        load_tasks_dir(tmp_path)


def test_get_task_not_found(tmp_path: Path) -> None:
    with pytest.raises(KeyError, match="missing"):
        get_task("missing", tmp_path)
