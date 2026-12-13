"""Conservative static analysis; NO project code or notebook cells are executed."""
from __future__ import annotations

import ast
import builtins
import hashlib
import json
import os
import re
import sys
from pathlib import Path, PurePosixPath

try:
    import tomllib  # Python 3.11+
except ImportError:  # pragma: no cover - project requires Python 3.11
    tomllib = None

SKIP_DIRS = {
    ".git", ".venv", "venv", "env", "__pycache__", ".mypy_cache",
    ".pytest_cache", ".ipynb_checkpoints", "node_modules", "build", "dist",
    "xray-report", ".tox", ".ruff_cache",
}
DATA_EXTS = {
    ".csv", ".tsv", ".parquet", ".feather", ".xlsx", ".xls", ".json",
    ".jsonl", ".pkl", ".pickle", ".joblib", ".npy", ".npz", ".h5",
    ".hdf5", ".pt", ".pth", ".onnx", ".sqlite", ".db",
}
READ_METHODS = {
    "read_csv", "read_table", "read_parquet", "read_excel", "read_json",
    "read_pickle", "read_feather", "loadtxt", "genfromtxt", "read_sql",
}
WRITE_METHODS = {"to_csv", "to_parquet", "to_excel", "to_json", "to_pickle", "to_feather", "savetxt"}
LOAD_FNS = {"torch.load", "np.load", "numpy.load", "joblib.load", "pickle.load", "json.load"}
SAVE_FNS = {"torch.save", "np.save", "numpy.save", "joblib.dump", "pickle.dump", "json.dump"}
PACKAGE_ALIASES = {
    "sklearn": "scikit-learn", "PIL": "Pillow", "cv2": "opencv-python",
    "yaml": "PyYAML", "bs4": "beautifulsoup4", "dotenv": "python-dotenv",
}


def _node_id(kind: str, key: str) -> str:
    return "n_" + hashlib.sha1(f"{kind}|{key}".encode("utf-8")).hexdigest()[:12]


def _callee_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _callee_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


def _literal_path(node: ast.AST | None) -> str | None:
    """Handle string constants, Path('foo'), and Path('foo') / 'bar'."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Call):
        callee = _callee_name(node.func)
        if callee in {"Path", "pathlib.Path", "PurePath", "os.path.join"} and node.args:
            parts = [_literal_path(arg) for arg in node.args]
            if all(p is not None for p in parts):
                return str(PurePosixPath(*parts))
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        lhs, rhs = _literal_path(node.left), _literal_path(node.right)
        if lhs is not None and rhs is not None:
            return str(PurePosixPath(lhs) / rhs)
    return None


def _arg_path(call: ast.Call) -> str | None:
    if call.args:
        return _literal_path(call.args[0])
    for keyword in call.keywords:
        if keyword.arg in {"filepath_or_buffer", "path", "path_or_buf", "filename", "fname", "file", "io", "filepath"}:
            return _literal_path(keyword.value)
    return None


def _normalise_path(root: Path, source: Path, raw: str) -> tuple[str, bool]:
    """Do not read paths; only resolve static references to in-project paths."""
    p = Path(raw).expanduser()
    if p.is_absolute():
        candidate = p.resolve()
    else:
        # Most notebooks execute from repo root, but scripts may use script-relative paths.
        root_candidate = (root / p).resolve()
        sibling_candidate = (source.parent / p).resolve()
        candidate = root_candidate if root_candidate.exists() or not sibling_candidate.exists() else sibling_candidate
    try:
        rel = candidate.relative_to(root)
    except ValueError:
        return raw, False  # external path: retain as reference, don't follow it
    return rel.as_posix(), candidate.exists()


def _source_fragments(path: Path) -> tuple[list[str], list[str], dict]:
    """Return Python code snippets and markdown headings for source file."""
    if path.suffix == ".py":
        return [path.read_text(encoding="utf-8", errors="replace")], [], {}
    notebook = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    code, headings, narrative = [], [], []
    code_indices = []
    code_count = 0
    for original_index, cell in enumerate(notebook.get("cells", []), start=1):
        source = cell.get("source", "")
        source = "".join(source) if isinstance(source, list) else source
        if cell.get("cell_type") == "markdown":
            headings.extend(re.findall(r"^#{1,4}\s+(.+)$", source, flags=re.MULTILINE))
            prose = " ".join(line.strip() for line in source.splitlines()
                             if line.strip() and not line.lstrip().startswith("#"))
            if prose:
                narrative.append(prose)
        elif cell.get("cell_type") == "code":
            code_count += 1
            # Ignore IPython magics/shell commands, without executing any of them.
            lines = source.splitlines()
            if lines and lines[0].lstrip().startswith("%%"):
                continue
            code.append("\n".join("# " + line if line.lstrip().startswith(("%", "!", "?")) else line for line in lines))
            code_indices.append(original_index)
    return code, headings[:8], {
        "code_cells": code_count, "original_cell_indices": code_indices,
        "markdown_headings": headings[:8],
        "notebook_description": " ".join(narrative)[:320],
    }




def _notebook_code_cells(path: Path) -> list[dict]:
    """Return code cells with their ORIGINAL 1-based notebook cell positions."""
    notebook = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    result = []
    last_heading = ""
    for index, cell in enumerate(notebook.get("cells", []), start=1):
        raw = cell.get("source", "")
        source = "".join(raw) if isinstance(raw, list) else raw
        if cell.get("cell_type") == "markdown":
            match = re.findall(r"^#{1,6}\s+(.+)$", source, flags=re.MULTILINE)
            if match:
                last_heading = match[-1].strip()
        if cell.get("cell_type") != "code":
            continue
        lines = source.splitlines()
        unsupported = bool(lines and lines[0].lstrip().startswith("%%"))
        clean = "" if unsupported else "\n".join(
            "# " + line if line.lstrip().startswith(("%", "!", "?")) else line
            for line in lines
        )
        result.append({"index": index, "code": clean, "heading": last_heading,
                       "execution_count": cell.get("execution_count"),
                       "unsupported_magic": unsupported})
    return result


class _CellSymbols(ast.NodeVisitor):
    """Top-level symbol usage in source order; deliberately excludes function bodies.

    This is not control-flow analysis. Conditional definitions and dynamic namespace
    changes may give false positives or negatives. Definitions in one cell are
    associated with subsequent cells in *file order*, not observed execution order.
    """
    def __init__(self):
        self.defines: set[str] = set()
        self.external_uses: set[str] = set()
        self.imported: set[str] = set()
        self.calls: set[str] = set()

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load):
            if node.id not in self.defines and node.id not in dir(builtins):
                self.external_uses.add(node.id)
        elif isinstance(node.ctx, (ast.Store, ast.Del)):
            self.defines.add(node.id)

    def visit_Assign(self, node: ast.Assign) -> None:
        self.visit(node.value)
        for target in node.targets:
            self.visit(target)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is not None:
            self.visit(node.value)
        self.visit(node.target)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self.visit(ast.copy_location(ast.Name(id=node.target.id, ctx=ast.Load()), node.target)) if isinstance(node.target, ast.Name) else self.visit(node.target)
        self.visit(node.value)
        self.visit(node.target)

    def visit_Import(self, node: ast.Import) -> None:
        for item in node.names:
            name = item.asname or item.name.split(".")[0]
            self.imported.add(name)
            self.defines.add(name)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for item in node.names:
            if item.name != "*":
                name = item.asname or item.name
                self.imported.add(name)
                self.defines.add(name)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        for decorator in node.decorator_list:
            self.visit(decorator)
        for expr in [*node.args.defaults, *(v for v in node.args.kw_defaults if v is not None)]:
            self.visit(expr)
        self.defines.add(node.name)  # body does not run at definition time

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        for decorator in node.decorator_list:
            self.visit(decorator)
        for base in node.bases:
            self.visit(base)
        self.defines.add(node.name)  # ignore internals in this conservative pass

    def visit_Lambda(self, node: ast.Lambda) -> None:
        pass  # a lambda's body is not evaluated when it is created

    def _visit_comprehension(self, node: ast.AST) -> None:
        # Evaluate outer iterables using previously defined symbols, but avoid
        # leaking comprehension-local bindings into other notebook cells.
        before = set(self.defines)
        for generator in node.generators:
            self.visit(generator.iter)
            self.visit(generator.target)
            for condition in generator.ifs:
                self.visit(condition)
        if isinstance(node, ast.DictComp):
            self.visit(node.key)
            self.visit(node.value)
        else:
            self.visit(node.elt)
        self.defines = before

    visit_ListComp = _visit_comprehension
    visit_SetComp = _visit_comprehension
    visit_DictComp = _visit_comprehension
    visit_GeneratorExp = _visit_comprehension

    def visit_Call(self, node: ast.Call) -> None:
        name = _callee_name(node.func)
        if name:
            self.calls.add(name)
        self.generic_visit(node)


def _analyze_notebook_cells(path: Path, root: Path) -> tuple[list[dict], list[str]]:
    """Infer cell-to-cell dependencies using preceding top-level definitions.

    Never executes notebook code. `depends_on` is potential dataflow based on
    saved notebook order, not proof of execution history or variable identity.
    """
    latest_definition: dict[str, int] = {}
    import_names: set[str] = set()
    result: list[dict] = []
    warnings: list[str] = []
    for cell in _notebook_code_cells(path):
        index = cell["index"]
        entry = {"cell": index, "heading": cell["heading"],
                 "execution_count": cell["execution_count"], "defines": [],
                 "uses": [], "calls": [], "depends_on": [],
                 "file_reads": [], "file_writes": [], "warnings": []}
        if cell["unsupported_magic"]:
            entry["warnings"].append("Cell magic not statically parseable")
        elif cell["code"].strip():
            try:
                tree = ast.parse(cell["code"], filename=f"{path.name}:cell{index}")
                symbols = _CellSymbols()
                symbols.visit(tree)
                dependencies: dict[int, set[str]] = {}
                for symbol in symbols.external_uses:
                    if symbol in latest_definition and symbol not in import_names:
                        dependencies.setdefault(latest_definition[symbol], set()).add(symbol)
                entry["depends_on"] = [
                    {"cell": previous, "symbols": sorted(names)}
                    for previous, names in sorted(dependencies.items())
                ]
                entry["defines"] = sorted(symbols.defines)
                entry["uses"] = sorted(symbols.external_uses)
                entry["calls"] = sorted(symbols.calls)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Call):
                        operation, raw = _file_operation(node, {})
                        if operation and raw:
                            normalized, _ = _normalise_path(root, path, raw)
                            entry["file_reads" if operation == "reads" else "file_writes"].append(normalized)
                for key in ("file_reads", "file_writes"):
                    entry[key] = sorted(set(entry[key]))
                for symbol in symbols.defines:
                    latest_definition[symbol] = index
                    if symbol in symbols.imported:
                        import_names.add(symbol)
                    else:
                        import_names.discard(symbol)
            except SyntaxError as exc:
                entry["warnings"].append(f"Syntax not parseable (line {exc.lineno})")
        if entry["warnings"]:
            warnings += [f"Cell {index}: {msg}" for msg in entry["warnings"]]
        result.append(entry)
    return result, warnings


def _resolve_import(root: Path, source: Path, module: str, level: int = 0) -> str | None:
    if not module:
        return None
    bits = module.split(".")
    starts = [source.parent, root, root / "src"]
    if level:
        base = source.parent
        for _ in range(level - 1):
            base = base.parent
        starts = [base]
    for start in starts:
        base = start.joinpath(*bits)
        for candidate in [base.with_suffix(".py"), base / "__init__.py"]:
            if candidate.is_file():
                try:
                    return candidate.resolve().relative_to(root).as_posix()
                except ValueError:
                    continue
    return None


def _file_operation(node: ast.Call, aliases: dict[str, str]) -> tuple[str | None, str | None]:
    """Infer a literal file read/write at a call site; never execute the call."""
    name = _callee_name(node.func)
    leaf = name.split(".")[-1]
    root_alias = name.split(".")[0]
    resolved_name = aliases.get(root_alias, root_alias) + name[len(root_alias):] if name else ""
    path, operation = None, None

    if leaf in READ_METHODS:
        operation, path = "reads", _arg_path(node)
    elif leaf in WRITE_METHODS:
        operation, path = "writes", _arg_path(node)
    elif resolved_name in LOAD_FNS:
        operation, path = "reads", _arg_path(node)
    elif resolved_name in SAVE_FNS:
        operation = "writes"
        index = 0 if resolved_name in {"np.save", "numpy.save"} else 1
        if len(node.args) > index:
            path = _literal_path(node.args[index])
    elif leaf == "open" and (name in {"open", "io.open", "Path.open", "pathlib.Path.open"}
                              or isinstance(node.func, ast.Attribute)):
        is_path_method = isinstance(node.func, ast.Attribute) and name != "open"
        path = _literal_path(node.func.value) if is_path_method else _arg_path(node)
        mode_index = 0 if is_path_method else 1
        mode = _literal_path(node.args[mode_index]) if len(node.args) > mode_index else None
        for keyword in node.keywords:
            if keyword.arg == "mode":
                mode = _literal_path(keyword.value)
        operation = "writes" if mode and any(ch in mode for ch in "wax+") else "reads"
    elif leaf in {"read_text", "read_bytes", "write_text", "write_bytes"} and isinstance(node.func, ast.Attribute):
        operation = "reads" if leaf.startswith("read") else "writes"
        path = _literal_path(node.func.value)

    return operation, path


def _infer_notebook_flow(files: list[dict]) -> list[dict]:
    """Possible notebook links; never represent filename order as observed execution."""
    notebooks = sorted((f for f in files if f["kind"] == "notebook"), key=lambda f: f["path"])
    scripts = {f["path"]: f for f in files if f["kind"] == "python"}
    links: dict[tuple[str, str], dict] = {}
    for first in notebooks:
        for second in notebooks:
            if first is second:
                continue
            pair = (first["path"], second["path"])
            shared = set(first["writes"]) & set(second["reads"])
            if shared:
                artifact = sorted(shared)[0]
                links[pair] = {"source": pair[0], "target": pair[1],
                               "reason": f"writes data read by next notebook: {artifact}",
                               "kind": "shared_artifact", "label": "shared data"}
                continue
            for module in first["local_imports"]:
                if module in scripts and set(scripts[module]["writes"]) & set(second["reads"]):
                    links[pair] = {"source": pair[0], "target": pair[1],
                                   "reason": f"imports {module}, which may produce data read by next notebook",
                                   "kind": "possible_handoff", "label": "possible handoff"}
                    break
    # Named 01_*, 02_* notebooks give a *suggested* reading order, not an execution link.
    by_folder: dict[str, list[tuple[int, str]]] = {}
    for book in notebooks:
        path = Path(book["path"])
        match = re.match(r"^(\d{1,3})[_ .-]", path.name)
        if match:
            by_folder.setdefault(path.parent.as_posix(), []).append((int(match.group(1)), book["path"]))
    for group in by_folder.values():
        group.sort()
        for (_, left), (_, right) in zip(group, group[1:]):
            pair = (left, right)
            if pair not in links:
                links[pair] = {"source": left, "target": right,
                               "reason": "Suggested reading order from numbered filenames only",
                               "kind": "filename_order", "label": "suggested order"}
    return [links[key] for key in sorted(links)]


class Inspector(ast.NodeVisitor):
    def __init__(self, root: Path, source: Path):
        self.root = root
        self.source = source
        self.imports: set[str] = set()
        self.local_imports: set[str] = set()
        self.reads: set[str] = set()
        self.writes: set[str] = set()
        self.references: set[str] = set()
        self.functions: set[str] = set()
        self.function_docs: list[dict] = []
        self.classes: set[str] = set()
        self.scope: list[str] = []
        self.code_block = 1
        self.warnings: set[str] = set()
        self.aliases: dict[str, str] = {}

    def _import(self, module: str, level: int = 0) -> None:
        local = _resolve_import(self.root, self.source, module, level)
        if local:
            source_rel = self.source.relative_to(self.root).as_posix()
            if local != source_rel:
                self.local_imports.add(local)
        elif module:
            self.imports.add(module.split(".")[0])

    def visit_Import(self, node: ast.Import) -> None:
        for item in node.names:
            self.aliases[item.asname or item.name.split(".")[0]] = item.name
            self._import(item.name)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        module = node.module or ""
        for item in node.names:
            candidate = f"{module}.{item.name}" if module else item.name
            local = _resolve_import(self.root, self.source, candidate, node.level)
            if local:
                self.local_imports.add(local)
            else:
                self._import(module or item.name, node.level)
            self.aliases[item.asname or item.name] = candidate

    def _document_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        """Describe only what source/docstrings support; avoid claiming runtime behaviour."""
        self.functions.add(node.name)
        calls = sorted({_callee_name(n.func) for n in ast.walk(node) if isinstance(n, ast.Call)
                        and _callee_name(n.func)})
        reads, writes = set(), set()
        for call in (n for n in ast.walk(node) if isinstance(n, ast.Call)):
            operation, raw = _file_operation(call, self.aliases)
            if operation and raw:
                target, _ = _normalise_path(self.root, self.source, raw)
                (reads if operation == "reads" else writes).add(target)
        documented = ast.get_docstring(node)
        if documented:
            summary = " ".join(documented.strip().split())[:400]
        else:
            human_name = node.name.replace("_", " ")
            summary = f"Likely purpose: {human_name} (inferred from name; not independently verified)."
            steps = []
            leaves = {call.rsplit(".", 1)[-1] for call in calls}
            if reads:
                steps.append("loads input data")
            if leaves & {"dropna", "fillna", "drop_duplicates"}:
                steps.append("cleans or filters records")
            if leaves & {"merge", "join", "groupby", "concat"}:
                steps.append("combines or groups data")
            if leaves & {"fit", "fit_transform"}:
                steps.append("fits a model or transformer")
            if leaves & {"predict", "predict_proba"}:
                steps.append("generates model predictions")
            if writes:
                steps.append("saves output files")
            if steps:
                summary += " Observable operations: " + ", ".join(steps) + "."
            if calls:
                summary += " Key calls: " + ", ".join(c + "()" for c in calls[:6]) + "."
        prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
        args = ast.unparse(node.args)
        returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
        self.function_docs.append({
            "name": ".".join([*self.scope, node.name]),
            "signature": f"{prefix} {node.name}({args}){returns}",
            "summary": summary, "has_docstring": bool(documented),
            "line": node.lineno, "code_block": self.code_block if self.source.suffix == ".ipynb" else None,
            "reads": sorted(reads), "writes": sorted(writes), "calls": calls[:12],
        })

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._document_function(node)
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._document_function(node)
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.classes.add(node.name)
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_Call(self, node: ast.Call) -> None:
        operation, path = _file_operation(node, self.aliases)
        if operation and path:
            ref, exists = _normalise_path(self.root, self.source, path)
            getattr(self, operation).add(ref)
            self.references.add(ref)
            if not exists and operation == "reads":
                self.warnings.add(f"Referenced input not found locally: {ref}")
        elif operation and path is None:
            self.warnings.add(f"Dynamic file path cannot be inferred: {_callee_name(node.func)}()")
        self.generic_visit(node)


def _manifest_dependencies(root: Path) -> list[str]:
    names = set()
    req = root / "requirements.txt"
    if req.is_file():
        for line in req.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith(("#", "-", "git+")):
                continue
            match = re.match(r"^([A-Za-z0-9_.-]+)", line)
            if match:
                names.add(match.group(1))
    pyproject = root / "pyproject.toml"
    if pyproject.is_file() and tomllib:
        try:
            parsed = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            deps = parsed.get("project", {}).get("dependencies", [])
            for items in parsed.get("project", {}).get("optional-dependencies", {}).values():
                deps.extend(items)
            for spec in deps:
                match = re.match(r"^([A-Za-z0-9_.-]+)", spec)
                if match:
                    names.add(match.group(1))
        except (ValueError, OSError):
            pass
    return sorted(names, key=str.lower)


def _collect_files(root: Path, output: Path) -> tuple[list[Path], list[Path]]:
    sources, assets = [], []
    for base, dirs, files in os.walk(root):
        base_path = Path(base)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        # Don't scan an arbitrary output dir inside the target tree.
        dirs[:] = [d for d in dirs if (base_path / d).resolve() != output.resolve()]
        for name in sorted(files):
            file = base_path / name
            if file.is_symlink():
                continue
            if file.suffix.lower() in {".py", ".ipynb"}:
                sources.append(file)
            elif file.suffix.lower() in DATA_EXTS:
                assets.append(file)
    return sorted(sources), sorted(assets)


def scan_project(root: Path, output: Path) -> dict:
    sources, assets = _collect_files(root, output)
    nodes: dict[tuple[str, str], dict] = {}
    edges: set[tuple[str, str, str]] = set()
    details: list[dict] = []
    all_warnings: list[str] = []

    def add_node(kind: str, path: str, exists: bool = True) -> str:
        key = (kind, path)
        if key not in nodes:
            nodes[key] = {"id": _node_id(kind, path), "kind": kind, "label": path, "exists": exists}
        elif exists:
            nodes[key]["exists"] = True
        return nodes[key]["id"]

    for file in assets:
        rel = file.relative_to(root).as_posix()
        add_node("dataset", rel)

    for source in sources:
        rel = source.relative_to(root).as_posix()
        kind = "notebook" if source.suffix == ".ipynb" else "python"
        source_id = add_node(kind, rel)
        inspector = Inspector(root, source)
        try:
            fragments, headings, metadata = _source_fragments(source)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            details.append({"path": rel, "kind": kind, "imports": [], "local_imports": [],
                            "reads": [], "writes": [], "functions": [], "function_docs": [],
                            "classes": [], "headings": [], "metadata": {}, "cells": [],
                            "warnings": [f"Could not parse file: {exc}"]})
            all_warnings.append(f"{rel}: cannot parse source")
            continue
        cell_indices = metadata.get("original_cell_indices", []) if kind == "notebook" else []
        for i, fragment in enumerate(fragments, start=1):
            try:
                cell_index = cell_indices[i - 1] if i - 1 < len(cell_indices) else i
                tree = ast.parse(fragment, filename=f"{rel}:block{cell_index}")
                inspector.code_block = cell_index
                if kind == "python" and i == 1:
                    metadata["module_docstring"] = ast.get_docstring(tree) or ""
                inspector.visit(tree)
            except SyntaxError as exc:
                inspector.warnings.add(f"Code block {i}: syntax not statically parseable (line {exc.lineno})")
        for pkg in sorted(inspector.imports):
            if pkg not in getattr(sys, "stdlib_module_names", set()) and pkg != "__future__":
                package_id = add_node("package", pkg)
                edges.add((source_id, package_id, "imports"))
        for local in sorted(inspector.local_imports):
            target_kind = "notebook" if local.endswith(".ipynb") else "python"
            edges.add((source_id, add_node(target_kind, local), "imports"))
        for target in sorted(inspector.reads | inspector.writes):
            target_abs = root / target
            exists = target_abs.is_file() if not Path(target).is_absolute() else False
            target_kind = "dataset" if Path(target).suffix.lower() in DATA_EXTS else "file"
            file_id = add_node(target_kind, target, exists)
            if target in inspector.reads:
                edges.add((file_id, source_id, "reads"))
            if target in inspector.writes:
                edges.add((source_id, file_id, "writes"))
        cell_records, cell_warnings = _analyze_notebook_cells(source, root) if kind == "notebook" else ([], [])
        detail = {
            "cells": cell_records, "path": rel, "kind": kind, "imports": sorted(inspector.imports),
            "local_imports": sorted(inspector.local_imports), "reads": sorted(inspector.reads),
            "writes": sorted(inspector.writes), "functions": sorted(inspector.functions),
            "function_docs": inspector.function_docs,
            "classes": sorted(inspector.classes), "headings": headings,
            "metadata": metadata, "warnings": sorted(inspector.warnings | set(cell_warnings)),
        }
        details.append(detail)
        all_warnings.extend(f"{rel}: {w}" for w in detail["warnings"])

    manifest = _manifest_dependencies(root)
    third_party = sorted({pkg for d in details for pkg in d["imports"]
                          if pkg not in getattr(sys, "stdlib_module_names", set()) and pkg != "__future__"})
    declared_canonical = {re.sub(r"[-_.]", "", p).lower() for p in manifest}
    undeclared = []
    for pkg in third_party:
        name = PACKAGE_ALIASES.get(pkg, pkg)
        if manifest and re.sub(r"[-_.]", "", name).lower() not in declared_canonical:
            undeclared.append(name)
    return {
        "project": root.name, "root": str(root), "files": details,
        "nodes": sorted(nodes.values(), key=lambda n: (n["kind"], n["label"])),
        "edges": [{"source": a, "target": b, "relation": r} for a,b,r in sorted(edges)],
        "declared_dependencies": manifest, "third_party_imports": third_party,
        "potentially_undeclared": sorted(set(undeclared)),
        "notebook_flow": _infer_notebook_flow(details),
        "warnings": sorted(set(all_warnings)),
    }
