"""AST-based date/timezone mutation testing for Expiry Date oracles."""

from __future__ import annotations

import ast
import copy
import datetime as dt
import difflib
import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from expiry.bench import RateWithCI, wilson_interval
from expiry.oracles import run_oracles
from expiry.sandbox import DockerSandboxRunner
from expiry.tasks import DEFAULT_TASKS_DIR, TaskSpec, load_tasks_dir

DEFAULT_MUTATION_DIR = Path("results") / "mutation"


class Mutant(BaseModel):
    """Single AST-generated mutant of a task's reference solution."""

    mutant_id: str
    task_id: str
    operator: str
    description: str
    code: str
    diff: str


class MutantResult(BaseModel):
    """Execution outcome for one mutant against the task's oracles."""

    mutant_id: str
    task_id: str
    operator: str
    description: str
    killed: bool
    killed_by: list[str] = Field(default_factory=list)
    diff: str


class TaskMutationSummary(BaseModel):
    """Per-task mutation testing summary."""

    task_id: str
    generated: int
    killed: int
    survived: int
    kill_rate: RateWithCI
    killed_by_oracle: dict[str, int] = Field(default_factory=dict)


class MutationSummary(BaseModel):
    """Overall mutation testing summary across all evaluated tasks."""

    run_id: str
    tasks_dir: str
    total_generated: int
    total_killed: int
    total_survived: int
    overall_kill_rate: RateWithCI
    killed_by_oracle: dict[str, int] = Field(default_factory=dict)
    per_task: list[TaskMutationSummary] = Field(default_factory=list)
    survivors: list[MutantResult] = Field(default_factory=list)


def _unified_diff(original: str, mutated: str, task_id: str, mutant_id: str) -> str:
    return "".join(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            mutated.splitlines(keepends=True),
            fromfile=f"{task_id}/reference.py",
            tofile=f"{task_id}/{mutant_id}.py",
        )
    )


def _clone_and_apply(
    tree: ast.AST,
    target_path: list[tuple[str, int | None]],
    mutator: Any,
) -> str | None:
    cloned = copy.deepcopy(tree)
    parent: Any = cloned
    for attr, idx in target_path[:-1]:
        val = getattr(parent, attr)
        parent = val[idx] if idx is not None else val
    last_attr, last_idx = target_path[-1]
    container = getattr(parent, last_attr)
    node = container[last_idx] if last_idx is not None else container
    replacement = mutator(node)
    if replacement is None:
        return None
    if last_idx is not None:
        container[last_idx] = replacement
    else:
        setattr(parent, last_attr, replacement)
    ast.fix_missing_locations(cloned)
    try:
        code = ast.unparse(cloned)
        ast.parse(code)
    except Exception:
        return None
    return code


def _walk_with_paths(node: ast.AST, path: list[tuple[str, int | None]]) -> list[tuple[Any, Any]]:
    items: list[tuple[Any, Any]] = []
    for field, value in ast.iter_fields(node):
        if isinstance(value, list):
            for idx, item in enumerate(value):
                if isinstance(item, ast.AST):
                    child_path = [*path, (field, idx)]
                    items.append((child_path, item))
                    items.extend(_walk_with_paths(item, child_path))
        elif isinstance(value, ast.AST):
            child_path = [*path, (field, None)]
            items.append((child_path, value))
            items.extend(_walk_with_paths(value, child_path))
    return items


def _stable_mutant_id(task_id: str, operator: str, mutated_code: str) -> str:
    """Build a deterministic, order-independent ID from `(task_id, operator, mutated_code)`."""
    digest = hashlib.sha256(f"{task_id}:{operator}:{mutated_code}".encode()).hexdigest()[:8]
    return f"{task_id}__{operator}__{digest}"


def generate_mutants(
    task: TaskSpec,
    *,
    max_per_task: int | None = None,
) -> list[Mutant]:
    """Generate realistic date/timezone AST mutants for `task.reference_solution`."""
    source = task.reference_solution
    tree = ast.parse(source)
    baseline_unparsed = ast.unparse(tree)
    nodes = _walk_with_paths(tree, [])

    candidates: list[tuple[str, str, str]] = []
    seen_codes: set[str] = {baseline_unparsed}

    def _add(operator: str, description: str, code: str | None) -> None:
        if code and code not in seen_codes:
            seen_codes.add(code)
            candidates.append((operator, description, code))

    # 0. Drop ALL .astimezone(...) conversions in the function at once
    #    (recreates real-world DST bugs where both endpoints keep the same ZoneInfo).
    class _DropAllAstimezone(ast.NodeTransformer):
        def __init__(self) -> None:
            self.count = 0

        def visit_Call(self, node: ast.Call) -> ast.AST:
            self.generic_visit(node)
            if isinstance(node.func, ast.Attribute) and node.func.attr == "astimezone":
                self.count += 1
                return node.func.value
            return node

    drop_all_tree = copy.deepcopy(tree)
    dropper = _DropAllAstimezone()
    drop_all_tree = dropper.visit(drop_all_tree)
    if dropper.count >= 2:
        ast.fix_missing_locations(drop_all_tree)
        try:
            drop_all_code = ast.unparse(drop_all_tree)
            ast.parse(drop_all_code)
            _add(
                "drop_all_tz_conversions",
                f"Drop all {dropper.count} .astimezone(...) conversions in function",
                drop_all_code,
            )
        except Exception:
            pass

    for path, node in nodes:
        # 1. Change numeric constants by +1 (skip booleans)
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, int)
            and not isinstance(node.value, bool)
        ):
            old_val = node.value
            new_val = old_val + 1 if old_val != 0 else 1
            code = _clone_and_apply(tree, path, lambda _n, v=new_val: ast.Constant(value=v))
            _add("numeric_const_shift", f"Change constant {old_val} to {new_val}", code)

        # 2. Swap + and -
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
            if isinstance(node.op, ast.Add):
                code = _clone_and_apply(
                    tree,
                    path,
                    lambda n: ast.BinOp(left=n.left, op=ast.Sub(), right=n.right),
                )
                _add("swap_add_sub", "Swap + to -", code)
            else:
                code = _clone_and_apply(
                    tree,
                    path,
                    lambda n: ast.BinOp(left=n.left, op=ast.Add(), right=n.right),
                )
                _add("swap_add_sub", "Swap - to +", code)

        # 3. Replace <= with < (or >= with >)
        elif isinstance(node, ast.Compare) and len(node.ops) == 1:
            op = node.ops[0]
            if isinstance(op, ast.LtE):
                code = _clone_and_apply(
                    tree,
                    path,
                    lambda n: ast.Compare(left=n.left, ops=[ast.Lt()], comparators=n.comparators),
                )
                _add("swap_lte_lt", "Replace <= with <", code)
            elif isinstance(op, ast.GtE):
                code = _clone_and_apply(
                    tree,
                    path,
                    lambda n: ast.Compare(left=n.left, ops=[ast.Gt()], comparators=n.comparators),
                )
                _add("swap_lte_lt", "Replace >= with >", code)

        # 4. Replace calendar.monthrange(...)[1] with fixed 30-day arithmetic
        elif (
            isinstance(node, ast.Subscript)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Attribute)
            and node.value.func.attr == "monthrange"
        ):
            code = _clone_and_apply(tree, path, lambda _n: ast.Constant(value=30))
            _add("month_to_30_days", "Replace monthrange(...)[1] with fixed 30", code)

        # 5. Drop month-end clamping: min(a, b) -> a
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "min"
            and len(node.args) == 2
        ):
            code = _clone_and_apply(tree, path, lambda n: n.args[0])
            _add("drop_month_end_clamp", "Drop min(day, last_day) clamping", code)

        # 6. Naive datetime / utcnow / host-local date
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            attr = node.func.attr
            if attr == "now" and len(node.args) >= 1:
                # 6a. Drop timezone arg -> naive host-local datetime.now()
                code_naive = _clone_and_apply(
                    tree,
                    path,
                    lambda n: ast.Call(func=n.func, args=[], keywords=[]),
                )
                _add("naive_datetime", "Drop tz from datetime.now(tz) -> naive now()", code_naive)
                # 6b. Replace datetime.now(tz) with datetime.utcnow()
                code_utcnow = _clone_and_apply(
                    tree,
                    path,
                    lambda n: ast.Call(
                        func=ast.Attribute(value=n.func.value, attr="utcnow", ctx=ast.Load()),
                        args=[],
                        keywords=[],
                    ),
                )
                _add("utcnow_or_local_date", "Replace datetime.now(tz) with utcnow()", code_utcnow)
            elif attr == "astimezone" and len(node.args) >= 1:
                # Drop timezone conversion -> naive local
                code_strip = _clone_and_apply(tree, path, lambda n: n.func.value)
                _add("naive_datetime", "Drop .astimezone(...) conversion", code_strip)
            elif attr == "date" and len(node.args) == 0 and isinstance(node.func.value, ast.Call):
                # Replace datetime.now(utc).date() with host-local date.today()
                code_today = _clone_and_apply(
                    tree,
                    path,
                    lambda _n: ast.parse("dt.date.today()", mode="eval").body,
                )
                _add(
                    "utcnow_or_local_date",
                    "Replace UTC .date() with host-local dt.date.today()",
                    code_today,
                )

        # 7. Hardcode year (.year -> 2026)
        elif (
            isinstance(node, ast.Attribute)
            and node.attr == "year"
            and isinstance(node.ctx, ast.Load)
        ):
            code = _clone_and_apply(tree, path, lambda _n: ast.Constant(value=2026))
            _add("hardcode_year", "Hardcode .year attribute to 2026", code)

    if max_per_task is not None:
        candidates = candidates[:max_per_task]

    mutants: list[Mutant] = []
    for op, desc, code in candidates:
        mid = _stable_mutant_id(task.id, op, code)
        mutants.append(
            Mutant(
                mutant_id=mid,
                task_id=task.id,
                operator=op,
                description=desc,
                code=code,
                diff=_unified_diff(baseline_unparsed, code, task.id, mid),
            )
        )
    return mutants


def render_mutation_markdown(summary: MutationSummary) -> str:
    """Render `results/mutation/summary.md`."""
    okr = summary.overall_kill_rate
    lo, hi = okr.ci_95
    lines = [
        f"# Expiry Date Mutation Testing Summary (`{summary.run_id}`)",
        "",
        f"- **Tasks directory:** `{summary.tasks_dir}` ({len(summary.per_task)} tasks)",
        f"- **Mutants generated:** {summary.total_generated}",
        f"- **Killed:** {summary.total_killed}",
        f"- **Survived:** {summary.total_survived}",
        f"- **Overall kill rate (95% Wilson CI):** {okr.rate:.1%} ({lo:.1%}–{hi:.1%})",
        "- **Killed by oracle:** "
        + ", ".join(
            f"Oracle {k}: {summary.killed_by_oracle.get(k, 0)}" for k in ("A", "B", "C", "D")
        ),
        "",
        "| Task | Generated | Killed | Survived | Kill Rate (95% Wilson CI) | "
        "Oracle A | Oracle B | Oracle C | Oracle D |",
        "| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in summary.per_task:
        r_lo, r_hi = row.kill_rate.ci_95
        lines.append(
            f"| `{row.task_id}` | {row.generated} | {row.killed} | {row.survived} | "
            f"{row.kill_rate.rate:.1%} ({r_lo:.1%}–{r_hi:.1%}) | "
            f"{row.killed_by_oracle.get('A', 0)} | {row.killed_by_oracle.get('B', 0)} | "
            f"{row.killed_by_oracle.get('C', 0)} | {row.killed_by_oracle.get('D', 0)} |"
        )
    lines.extend(
        [
            "",
            "> **Note:** Every survivor is listed untouched in `results/mutation/survivors.md` "
            "for manual classification (never auto-excluded).",
            "",
        ]
    )
    return "\n".join(lines)


def render_survivors_markdown(summary: MutationSummary) -> str:
    """Render `results/mutation/survivors.md` with blank manual classification column."""
    lines = [
        f"# Mutation Testing Survivors (`{summary.run_id}`)",
        "",
        f"Total survivors awaiting manual review: **{len(summary.survivors)}** "
        "(no survivor has been auto-excluded or deleted).",
        "",
        "| Mutant ID | Task | Operator | Description | My Classification |",
        "| --- | --- | --- | --- | --- |",
    ]
    for surv in summary.survivors:
        lines.append(
            f"| `{surv.mutant_id}` | `{surv.task_id}` | `{surv.operator}` | {surv.description} | |"
        )
    lines.append("")
    for surv in summary.survivors:
        lines.extend(
            [
                f"## `{surv.mutant_id}` (`{surv.task_id}` — `{surv.operator}`)",
                "",
                f"- **Description:** {surv.description}",
                "- **My classification:** ",
                "",
                "```diff",
                surv.diff.rstrip("\n"),
                "```",
                "",
            ]
        )
    return "\n".join(lines)


def run_mutation_testing(
    *,
    tasks_dir: str | Path = DEFAULT_TASKS_DIR,
    out_dir: str | Path = DEFAULT_MUTATION_DIR,
    max_per_task: int | None = None,
    jobs: int = 4,
    sandbox_runner: DockerSandboxRunner | None = None,
    task_ids: list[str] | None = None,
) -> tuple[Path, MutationSummary]:
    """Generate and execute AST mutants for all tasks in `tasks_dir`."""
    tasks = load_tasks_dir(tasks_dir)
    if task_ids is not None:
        wanted = set(task_ids)
        tasks = [t for t in tasks if t.id in wanted]

    run_id = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    sandbox = sandbox_runner or DockerSandboxRunner(max_concurrent_sandboxes=max(1, jobs))

    work_items: list[tuple[TaskSpec, Mutant]] = []
    for task in tasks:
        for mutant in generate_mutants(task, max_per_task=max_per_task):
            work_items.append((task, mutant))

    def _eval_one(item: tuple[int, TaskSpec, Mutant]) -> MutantResult:
        idx, task, mutant = item
        report = run_oracles(task, mutant.code, runner=sandbox)
        killed_oracles = sorted(
            {f.oracle for f in report.findings if not f.is_warning and not f.passed}
        )
        killed = not report.passed
        status_str = f"KILLED({','.join(killed_oracles)})" if killed else "SURVIVED"
        print(
            f"[{idx}/{len(work_items)}] {mutant.mutant_id} ({mutant.operator}) -> {status_str}",
            flush=True,
        )
        return MutantResult(
            mutant_id=mutant.mutant_id,
            task_id=task.id,
            operator=mutant.operator,
            description=mutant.description,
            killed=killed,
            killed_by=killed_oracles,
            diff=mutant.diff,
        )

    indexed_items = [(i + 1, t, m) for i, (t, m) in enumerate(work_items)]
    max_workers = max(1, jobs)
    if max_workers == 1 or len(indexed_items) <= 1:
        results = [_eval_one(item) for item in indexed_items]
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            results = list(pool.map(_eval_one, indexed_items))

    by_task: dict[str, list[MutantResult]] = {t.id: [] for t in tasks}
    for res in results:
        by_task.setdefault(res.task_id, []).append(res)

    per_task: list[TaskMutationSummary] = []
    overall_oracles: Counter[str] = Counter()
    survivors: list[MutantResult] = []
    total_gen = 0
    total_killed = 0

    for task in tasks:
        t_res = by_task.get(task.id, [])
        gen = len(t_res)
        killed = sum(1 for r in t_res if r.killed)
        survived = gen - killed
        t_oracles: Counter[str] = Counter()
        for r in t_res:
            if r.killed:
                for o in r.killed_by:
                    t_oracles[o] += 1
                    overall_oracles[o] += 1
            else:
                survivors.append(r)
        total_gen += gen
        total_killed += killed
        per_task.append(
            TaskMutationSummary(
                task_id=task.id,
                generated=gen,
                killed=killed,
                survived=survived,
                kill_rate=RateWithCI(
                    count=killed,
                    total=gen,
                    rate=round(killed / gen, 4) if gen else 0.0,
                    ci_95=wilson_interval(killed, gen),
                ),
                killed_by_oracle={k: t_oracles.get(k, 0) for k in ("A", "B", "C", "D")},
            )
        )

    total_survived = total_gen - total_killed
    summary = MutationSummary(
        run_id=run_id,
        tasks_dir=str(tasks_dir),
        total_generated=total_gen,
        total_killed=total_killed,
        total_survived=total_survived,
        overall_kill_rate=RateWithCI(
            count=total_killed,
            total=total_gen,
            rate=round(total_killed / total_gen, 4) if total_gen else 0.0,
            ci_95=wilson_interval(total_killed, total_gen),
        ),
        killed_by_oracle={k: overall_oracles.get(k, 0) for k in ("A", "B", "C", "D")},
        per_task=per_task,
        survivors=survivors,
    )

    (target_dir / "summary.json").write_text(
        json.dumps(summary.model_dump(mode="json"), indent=2),
        encoding="utf-8",
    )
    (target_dir / "summary.md").write_text(
        render_mutation_markdown(summary),
        encoding="utf-8",
    )
    (target_dir / "survivors.md").write_text(
        render_survivors_markdown(summary),
        encoding="utf-8",
    )
    return target_dir, summary


def mutate_main(args: Any) -> int:
    """CLI handler for `python -m expiry mutate`."""
    task_ids = None
    if getattr(args, "tasks", None) and args.tasks.strip().lower() != "all":
        task_ids = [t.strip() for t in args.tasks.split(",") if t.strip()]
    out_dir, summary = run_mutation_testing(
        tasks_dir=args.tasks_dir,
        out_dir=args.out_dir,
        max_per_task=args.max_per_task,
        jobs=args.jobs,
        task_ids=task_ids,
    )
    kr = summary.overall_kill_rate
    print(f"Mutation testing complete: {out_dir}")
    print(
        f"  Generated: {summary.total_generated} | Killed: {summary.total_killed} | "
        f"Survived: {summary.total_survived} | "
        f"Kill rate: {kr.rate:.1%} (95% CI {kr.ci_95[0]:.1%}..{kr.ci_95[1]:.1%})"
    )
    return 0
