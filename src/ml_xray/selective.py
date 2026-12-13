"""Cheap, deterministic selection of code worth spending local LLM tokens on.

These are heuristics, not a measure of runtime complexity or correctness.
Notebook dependencies are inferred from saved file order only.
"""
from __future__ import annotations

import ast
from collections import Counter


HIGH_VALUE_CALLS = {
    "fit", "fit_transform", "partial_fit", "predict", "predict_proba",
    "backward", "optimizer.step", "step", "train", "train_model", "evaluate",
    "evaluate_model", "cross_val_score", "gridsearchcv", "randomizedsearchcv",
    "compile", "model.fit", "model.predict", "loss.backward",
}
DATA_TRANSFORM_CALLS = {
    "groupby", "agg", "aggregate", "merge", "join", "pivot", "pivot_table",
    "melt", "rolling", "resample", "apply", "map_partitions",
}


def _call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        part = _call_name(node.value)
        return f"{part}.{node.attr}" if part else node.attr
    return ""


def score_code(code: str, *, depends_on: list[dict] | None = None,
               downstream: int = 0, file_reads: list[str] | None = None,
               file_writes: list[str] | None = None) -> tuple[int, list[str]]:
    """Return a 0–10 heuristic score and human-readable reasons.

    A single `.dropna()` or boolean filter stays low scoring. A training call,
    branching loop, multi-step aggregation or important cell handoff scores high.
    """
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return 0, ["Cannot statically parse source"]

    points = 0
    reasons: list[str] = []
    kinds = Counter(type(n).__name__ for n in ast.walk(tree))
    controls = (kinds["For"] + kinds["AsyncFor"] + kinds["While"])
    if controls:
        points += min(4, 3 * controls)
        reasons.append("Contains iteration or training loop")
    conditions = kinds["If"] + kinds["IfExp"] + kinds["Try"] * 2 + kinds["Match"] * 2
    if conditions:
        points += min(3, conditions)
        reasons.append("Contains branching or error handling")
    if kinds["FunctionDef"] + kinds["AsyncFunctionDef"]:
        points += 1
        reasons.append("Defines reusable logic")
    if kinds["ClassDef"]:
        points += 2
        reasons.append("Defines a class or model component")

    names = [name for n in ast.walk(tree) if isinstance(n, ast.Call)
             if (name := _call_name(n.func))]
    leaves = [x.rsplit(".", 1)[-1].lower() for x in names]
    high_value = sum(leaf in HIGH_VALUE_CALLS or full.lower() in HIGH_VALUE_CALLS
                     for full, leaf in zip(names, leaves))
    if high_value:
        points += min(6, 5 + high_value - 1)
        reasons.append("Trains, predicts, evaluates, or updates a model")
    transforms = sum(leaf in DATA_TRANSFORM_CALLS for leaf in leaves)
    if transforms:
        points += min(5, 2 * transforms)
        reasons.append("Performs complex data transformations")
    if kinds["ListComp"] + kinds["DictComp"] + kinds["GeneratorExp"] >= 2:
        points += 1
        reasons.append("Contains multiple comprehensions")
    if depends_on and len(depends_on) >= 2:
        points += 2
        reasons.append("Combines variables from multiple earlier cells")
    if downstream >= 2:
        points += 1
        reasons.append("Supplies multiple later cells")
    if file_writes:
        points += 2
        reasons.append("Produces a dataset or model artifact")
    elif file_reads:
        points += 1
        reasons.append("Loads an external dataset or artifact")
    if len(code.splitlines()) >= 25:
        points += 1
        reasons.append("Contains substantial source code")
    return min(points, 10), reasons


def brief_cell(cell: dict, code: str = "") -> str:
    """Cheap contextual breadcrumb for cells not sent to an LLM."""
    if cell.get("file_writes"):
        return "Writes " + ", ".join(cell["file_writes"][:2])
    if cell.get("file_reads"):
        return "Loads " + ", ".join(cell["file_reads"][:2])
    calls = [c.rsplit(".", 1)[-1] for c in cell.get("calls", [])]
    if any(c in {"dropna", "drop_duplicates", "fillna", "query", "rename"} for c in calls):
        return "Cleans or filters data"
    try:
        tree = ast.parse(code)
        if any(isinstance(n, ast.Subscript) for n in ast.walk(tree)):
            if any(isinstance(n, ast.Compare) for n in ast.walk(tree)):
                return "Filters data using a condition"
            return "Selects or indexes data"
    except (SyntaxError, ValueError):
        pass
    if cell.get("defines"):
        return "Defines " + ", ".join(cell["defines"][:4])
    if calls:
        return "Calls " + ", ".join(calls[:3])
    return "No obvious transformation inferred"


def select_cells(cells: list[dict], code_by_cell: dict[int, str], *,
                 threshold: int = 5, max_cells: int = 12) -> set[int]:
    """Annotate every cell and select up to max_cells by score, ties by source order."""
    outgoing: Counter[int] = Counter()
    for cell in cells:
        for edge in cell.get("depends_on", []):
            outgoing[edge["cell"]] += 1

    candidates: list[tuple[int, int]] = []
    for cell in cells:
        number = cell["cell"]
        code = code_by_cell.get(number, "")
        score, reasons = score_code(
            code, depends_on=cell.get("depends_on", []),
            downstream=outgoing[number],
            file_reads=cell.get("file_reads", []),
            file_writes=cell.get("file_writes", []),
        )
        cell.update(complexity_score=score, selection_reasons=reasons,
                    static_brief=brief_cell(cell, code), explanation_status="skipped")
        if code.strip() and score >= threshold:
            candidates.append((score, number))
    chosen = {number for _, number in sorted(candidates, key=lambda x: (-x[0], x[1]))[:max_cells]}
    for cell in cells:
        if cell["cell"] in chosen:
            cell["explanation_status"] = "selected"
    return chosen
