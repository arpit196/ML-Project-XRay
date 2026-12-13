"""Generate readable Markdown, Mermaid diagrams, and machine-readable JSON."""
from __future__ import annotations

import html
import json
import shutil
import subprocess
from collections import defaultdict
from pathlib import Path


def _fmt(items: list[str], empty: str = "None inferred") -> str:
    return ", ".join(f"`{item.replace('`', '')}`" for item in items) if items else empty


def _workflow_graph(data: dict) -> tuple[list[dict], list[dict]]:
    """Keep the architecture focused on code and files, not third-party libraries."""
    by_id = {n["id"]: n for n in data["nodes"]}
    edges = [e for e in data["edges"]
             if by_id[e["source"]]["kind"] != "package"
             and by_id[e["target"]]["kind"] != "package"]
    linked_ids = {item for e in edges for item in (e["source"], e["target"])}
    nodes = [n for n in data["nodes"]
             if n["kind"] in {"notebook", "python"} or n["id"] in linked_ids]
    return nodes, edges


def _mermaid(data: dict) -> str:
    """Compact data/code flow, excluding all package imports from the diagram."""
    nodes, edges = _workflow_graph(data)
    lines = [
        '%%{init: {"themeVariables": {"fontSize": "21px"}, '
        '"flowchart": {"nodeSpacing": 70, "rankSpacing": 85, "useMaxWidth": false}}}%%',
        "flowchart TB",
    ]
    for node in nodes:
        caption = html.escape(node["label"], quote=True).replace("\n", " ")
        if not node["exists"]:
            caption += " (not found)"
        lines.append(f'  {node["id"]}["{caption}"]')
    for edge in edges:
        lines.append(f'  {edge["source"]} -->|{edge["relation"]}| {edge["target"]}')
    lines.extend([
        "  classDef notebook fill:#dbeafe,stroke:#2563eb,color:#0f172a",
        "  classDef python fill:#dcfce7,stroke:#16a34a,color:#0f172a",
        "  classDef dataset fill:#fef3c7,stroke:#d97706,color:#0f172a",
        "  classDef file fill:#f3e8ff,stroke:#9333ea,color:#0f172a",
    ])
    for kind in ("notebook", "python", "dataset", "file"):
        ids = [n["id"] for n in nodes if n["kind"] == kind]
        if ids:
            lines.append(f"  class {','.join(ids)} {kind}")
    return "\n".join(lines)




def _cell_mermaid(info: dict) -> str:
    """Cell dataflow based solely on saved source order; NOT execution history."""
    lines = ['%%{init: {"themeVariables": {"fontSize": "21px"}, '
             '"flowchart": {"nodeSpacing": 70, "rankSpacing": 85}}}%%',
             "flowchart TB"]
    for cell in info.get("cells", []):
        number = cell["cell"]
        desc = cell.get("heading", "")
        calls = cell.get("calls", [])
        label = f"Cell {number}"
        if desc:
            label += ": " + desc[:35]
        elif calls:
            label += ": " + calls[0][:35] + "()"
        caption = html.escape(label, quote=True).replace("\n", " ")
        lines.append(f'  c{number}["{caption}"]')
    for cell in info.get("cells", []):
        for dep in cell.get("depends_on", []):
            symbols = ", ".join(dep.get("symbols", [])[:3]).replace('"', "'")
            lines.append(f'  c{dep["cell"]} -->|{html.escape(symbols, quote=True)}| c{cell["cell"]}')
    return "\n".join(lines)


def _render_large_svgs(data: dict, output: Path) -> list[str]:
    """Optionally export large, zoomable diagrams with installed Graphviz `dot`.

    Mermaid remains the source in architecture.md; Graphviz is merely an
    alternate renderer for users whose Markdown viewer scales charts down.
    """
    dot = shutil.which("dot")
    if not dot:
        return []

    def quoted(value: str) -> str:
        return json.dumps(value, ensure_ascii=False)

    colors = {"notebook": "#DBEAFE", "python": "#DCFCE7",
              "dataset": "#FEF3C7", "file": "#F3E8FF"}
    generated = []
    graph_nodes, graph_edges = _workflow_graph(data)
    graphs = [
        ("architecture-large.svg", graph_nodes,
         [(e["source"], e["target"], e["relation"], False) for e in graph_edges]),
        ("notebooks-large.svg",
         [{"id": "n_" + _short_id(f["path"]), "label": f["path"],
           "kind": "notebook"} for f in data["files"] if f["kind"] == "notebook"],
         [("n_" + _short_id(e["source"]), "n_" + _short_id(e["target"]),
           e["label"], e["kind"] == "filename_order") for e in data.get("notebook_flow", [])]),
    ]
    for name, nodes, edges in graphs:
        if not nodes:
            continue
        statements = [
            'digraph XRay {',
            '  graph [rankdir=TB, pad="0.65", ranksep="1.1", nodesep="0.75", bgcolor="transparent"];',
            '  node [shape=box, style="rounded,filled", fontname="Arial", fontsize=20, margin="0.3,0.2", color="#64748B"];',
            '  edge [fontname="Arial", fontsize=15, color="#64748B", arrowsize=0.9];',
        ]
        for n in nodes:
            statements.append(
                f'  {quoted(n["id"])} [label={quoted(n["label"])}, '
                f'fillcolor={quoted(colors.get(n["kind"], "#F8FAFC"))}];'
            )
        for src, dst, label, dashed in edges:
            statements.append(f'  {quoted(src)} -> {quoted(dst)} '
                              f'[label={quoted(label)}, style={"dashed" if dashed else "solid"}];')
        statements.append("}")
        try:
            subprocess.run([dot, "-Tsvg", "-o", str(output / name)],
                           input="\n".join(statements), text=True, capture_output=True,
                           check=True, timeout=30)
            generated.append(name)
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
            # Mermaid output remains available even if optional SVG render fails.
            pass
    return generated


def _notebook_mermaid(data: dict) -> str:
    """Show only notebooks and explicitly qualify the evidence behind arrows."""
    books = [f for f in data["files"] if f["kind"] == "notebook"]
    lines = [
        '%%{init: {"themeVariables": {"fontSize": "21px"}, '
        '"flowchart": {"nodeSpacing": 70, "rankSpacing": 85, "useMaxWidth": false}}}%%',
        "flowchart TB",
    ]
    for book in books:
        label = html.escape(book["path"], quote=True).replace("\n", " ")
        lines.append(f'  n_{_short_id(book["path"])}["{label}"]')
    for edge in data.get("notebook_flow", []):
        lines.append(f'  n_{_short_id(edge["source"])} -->|{edge["label"]}| n_{_short_id(edge["target"])}')
    return "\n".join(lines)


def _short_id(path: str) -> str:
    # Stable Mermaid-safe notebook identifier; no new dependency.
    import hashlib
    return hashlib.sha1(path.encode("utf-8")).hexdigest()[:10]


def _purpose(file: dict) -> str:
    """Prefer author-supplied prose, otherwise expose the static evidence."""
    meta = file.get("metadata", {})
    supplied = meta.get("notebook_description") or meta.get("module_docstring")
    if supplied:
        return " ".join(supplied.strip().split())[:400]
    if file.get("headings"):
        return "; ".join(file["headings"][:3])
    effects = []
    if file["reads"]:
        effects.append("reads " + ", ".join(file["reads"][:3]))
    if file["writes"]:
        effects.append("writes " + ", ".join(file["writes"][:3]))
    if file.get("functions"):
        effects.append("defines " + ", ".join(file["functions"][:4]))
    return "Static clues: " + "; ".join(effects) if effects else "No clear purpose found from static analysis."


def _inferred_process(data: dict) -> list[str]:
    """Infer producer -> artifact -> consumer links, without claiming actual execution order."""
    producers: dict[str, list[str]] = defaultdict(list)
    consumers: dict[str, list[str]] = defaultdict(list)
    for file in data["files"]:
        for output in file["writes"]:
            producers[output].append(file["path"])
        for value in file["reads"]:
            consumers[value].append(file["path"])
    result = []
    for asset in sorted(set(producers) | set(consumers)):
        writers = producers.get(asset, [])
        readers = consumers.get(asset, [])
        if writers and readers:
            for writer in writers:
                for reader in readers:
                    if writer != reader:
                        result.append(f"`{writer}` → `{asset}` → `{reader}`")
        elif writers:
            result.append(f"`{', '.join(writers)}` → `{asset}` (output; no reader statically identified)")
        else:
            result.append(f"`{asset}` → `{', '.join(readers)}` (input; producer not statically identified)")
    return result


def write_report(data: dict, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    source_count = len(data["files"])
    notebooks = sum(d["kind"] == "notebook" for d in data["files"])
    scripts = source_count - notebooks
    assets = sum(n["kind"] == "dataset" for n in data["nodes"])
    process = _inferred_process(data)
    graph_nodes, graph_edges = _workflow_graph(data)
    svg_files = _render_large_svgs(data, output)

    overview = [
        f"# ML Project X-Ray: {data['project']}", "",
        "> **Static analysis only.** No notebook, Python script, or data-processing function was executed. "
        "The descriptions below are inferred from imports and literal file references; they are not proof of run order or reproducibility.", "",
        "## Project structure", "",
        f"- **{notebooks}** notebook(s), **{scripts}** Python script(s)",
        f"- **{assets}** inferred or existing dataset/model artifact(s)",
        f"- **{len(graph_edges)}** code/data relationships shown in the diagram (external packages hidden)", "",
        "## Inferred data and model workflow", "",
    ]
    if data.get("llm_project_summary"):
        overview += ["## AI-generated project explanation (review before sharing)", "",
                     data["llm_project_summary"], ""]
    if process:
        overview.extend(f"- {x}" for x in process)
    else:
        overview.append("No static dataset reads/writes were identified.")
    overview += ["", "## Source file summaries", ""]
    for f in data["files"]:
        overview.extend([
            f"### `{f['path']}`", "",
            f"- **Type:** {f['kind']}",
            f"- **Purpose:** {_purpose(f)}",
            *([f"- **Local LLM explanation (unverified):** {f['llm_summary']}"] if f.get("llm_summary") else []),
            f"- **Notebook headings:** {_fmt(f['headings'])}",
            f"- **Imports:** {_fmt(f['imports'])}",
            f"- **Local module dependencies:** {_fmt(f['local_imports'])}",
            f"- **Reads:** {_fmt(f['reads'])}",
            f"- **Writes:** {_fmt(f['writes'])}",
            f"- **Functions:** {_fmt(f['functions'])} (see [function documentation](functions.md))",
            f"- **Classes:** {_fmt(f['classes'])}",
            f"- **Static analysis warnings:** {_fmt(f['warnings'], 'None')}", "",
        ])
    overview.extend([
        "## Known limitations", "",
        "- Dynamic paths, variables, environment variables, globbing, and function-indirect I/O may be missed.",
        "- Cell-to-cell variable dependencies use saved notebook order, not actual kernel execution order.",
        "- Notebook execution order and hidden kernel state cannot be reliably reconstructed from source alone.",
        "- Import detection is heuristic; some imports may be misclassified as local or third-party.",
        "- 'Not found' can mean a generated output or data located outside the repository, not necessarily a bug.",
        "- An imported package is not proof that it is needed for every execution path.",
        "- No analysed code is executed. Unless --llm is selected, no LLM call occurs; "
        "with --llm, source fragments are sent only to the user's loopback Ollama server.", "",
        "See [architecture.md](architecture.md), [cells.md](cells.md), "
        "[functions.md](functions.md), and [dependencies.md](dependencies.md).", "",
    ])

    diagram = [
        f"# Architecture and workflow: {data['project']}", "",
        "**What this shows:** code and file relationships. Third-party libraries such as pandas, NumPy and "
        "scikit-learn are omitted here but retained in [dependencies.md](dependencies.md).", "",
        "**Arrow conventions:** `data → code` means *reads*, `code → data` means *writes*, "
        "and `code → code` means *imports*. All edges are inferred from source, not observed execution.", "",
        "```mermaid", _mermaid(data), "```", "",
        *(["[Open workflow as large, zoomable SVG](architecture-large.svg)", ""]
          if "architecture-large.svg" in svg_files else []),
        "## Notebook-to-notebook progression", "",
        "The following is a **suggested reading/workflow map**, not a verified run order. "
        "A shared artifact is stronger evidence; importing a producer script is a possible handoff; "
        "numbered filenames alone suggest presentation order only.", "",
    ]
    notebook_files = [f for f in data["files"] if f["kind"] == "notebook"]
    if notebook_files:
        diagram.extend(["```mermaid", _notebook_mermaid(data), "```", ""])
        if "notebooks-large.svg" in svg_files:
            diagram.extend(["[Open notebook progression as large, zoomable SVG](notebooks-large.svg)", ""])
        if data.get("notebook_flow"):
            for item in data["notebook_flow"]:
                diagram.append(f'- `{item["source"]}` → `{item["target"]}`: {item["reason"]} '
                               f'(*{item["kind"].replace("_", " ")}*)')
        else:
            diagram.append("No notebook-to-notebook links could be inferred. Notebook names alone may not indicate order.")
    else:
        diagram.append("No notebooks found.")
    diagram.extend(["", "## Code/data relationships", "",
                    "| From | Relationship | To |", "|---|---|---|"])
    by_id = {node["id"]: node["label"] for node in graph_nodes}
    for edge in graph_edges:
        src = by_id[edge["source"]].replace("|", "\\|")
        dst = by_id[edge["target"]].replace("|", "\\|")
        diagram.append(f"| `{src}` | {edge['relation']} | `{dst}` |")
    if not graph_edges:
        diagram.append("| — | No static code/data links inferred | — |")
    diagram.append("")

    # Notebook-specific explanations and saved-order cell dependency graphs.
    cells_doc = [
        f"# Notebook cells and inferred dataflow: {data['project']}", "",
        "> **Static saved-order analysis, not runtime evidence.** Links indicate where "
        "a later cell uses a variable defined in an earlier cell in the notebook file. "
        "Re-executing cells out of order, conditional branches and dynamic variables "
        "can invalidate these links. Local LLM prose is unverified.", "",
    ]
    for notebook in [f for f in data["files"] if f["kind"] == "notebook"]:
        cells_doc += [f"## `{notebook['path']}`", ""]
        if notebook.get("llm_summary"):
            cells_doc += ["**Notebook-level LLM explanation:** " + notebook["llm_summary"], ""]
        if not notebook.get("cells"):
            cells_doc += ["No code cells found.", ""]
            continue
        cells_doc += ["```mermaid", _cell_mermaid(notebook), "```", ""]
        for cell in notebook["cells"]:
            if cell.get("explanation_status") == "skipped":
                cells_doc += [f"- Cell {cell['cell']}: {cell.get('static_brief', 'Simple operation')} "
                              f"(score {cell.get('complexity_score', 0)}/10; no model call)"]
                continue
            links = [f"cell {d['cell']} via {_fmt(d['symbols'])}" for d in cell["depends_on"]]
            cells_doc += [f"### Cell {cell['cell']}", "",
                          f"- **Nearest section:** {cell['heading'] or 'Unlabelled'}",
                          f"- **Defines:** {_fmt(cell['defines'])}",
                          f"- **Uses (not defined earlier in this cell):** {_fmt(cell['uses'])}",
                          f"- **Likely calls:** {_fmt(cell['calls'])}",
                          f"- **Depends on earlier saved cells:** {', '.join(links) if links else 'None inferred'}",
                          f"- **Literal inputs:** {_fmt(cell['file_reads'])}",
                          f"- **Literal outputs:** {_fmt(cell['file_writes'])}",
                          f"- **Warnings:** {_fmt(cell['warnings'], 'None')}", ""]
            if "complexity_score" in cell:
                cells_doc += [f"- **Importance score:** {cell['complexity_score']}/10; "
                              f"{'; '.join(cell.get('selection_reasons', []))}", ""]
            if cell.get("llm_explanation"):
                cells_doc += ["**Local LLM explanation (unverified):** " + cell["llm_explanation"], ""]
    cells_doc += ["## Interpretation", "",
                  "No code was executed. The LLM does not establish run order, "
                  "function side effects, inferred variable values, or reproducibility.", ""]

    functions_doc = [
        f"# Function and notebook guide: {data['project']}", "",
        "> Static source documentation only. A missing docstring is replaced by an explicitly labeled "
        "name/call-based description, not a claim about runtime behaviour.", "",
        "## Project at a glance", "",
        f"- {notebooks} notebook(s), {scripts} Python script(s).",
        "- **Notebooks:** " + ("; ".join(f"`{f['path']}` — {_purpose(f)}"
                                           for f in data["files"] if f["kind"] == "notebook") or "None."),
        "- **Cross-file workflow:** " + ("; ".join(process[:5]) if process else "No data handoffs inferred."),
        "",
    ]
    for f in data["files"]:
        functions_doc += [f"## `{f['path']}`", "", f"**Overall purpose:** {_purpose(f)}", ""]
        if f.get("llm_summary"):
            functions_doc += ["**Local LLM explanation (unverified):** " + f["llm_summary"], ""]
        if f["kind"] == "notebook":
            functions_doc += [f"**Notebook sections:** {_fmt(f['headings'])}",
                              f"**Code blocks detected:** {f['metadata'].get('code_cells', 0)}",
                              f"See the [cell-by-cell analysis](cells.md).", ""]
        if f["reads"] or f["writes"]:
            functions_doc += [f"**Data inputs:** {_fmt(f['reads'])}",
                              f"**Outputs:** {_fmt(f['writes'])}", ""]
        if not f.get("function_docs"):
            functions_doc += ["No function definitions detected in statically parseable code.", ""]
            continue
        for fn in f["function_docs"]:
            location = (f"code block {fn['code_block']}, line {fn['line']}"
                        if fn["code_block"] is not None else f"line {fn['line']}")
            functions_doc += [f"### `{fn['name']}` ({location})", "",
                              "```python", fn["signature"], "```", "",
                              fn["summary"], "",
                              *(["**Local LLM explanation (unverified):** " + fn["llm_explanation"], ""]
                                if fn.get("llm_explanation") else []),
                              f"- **Reads:** {_fmt(fn['reads'])}",
                              f"- **Writes:** {_fmt(fn['writes'])}",
                              f"- **Calls:** {_fmt(fn['calls'])}", ""]
    if data.get("llm_warnings"):
        functions_doc += ["## Local LLM warnings", ""] + [f"- {w}" for w in data["llm_warnings"]] + [""]
    functions_doc += [
        "## Important limitations", "",
        "- Static function explanations come from docstrings or heuristics based on names and calls. "
        "Optional LLM explanations may also be mistaken, so verify them against source.",
        "- Function and notebook I/O is limited to statically detectable, literal paths.",
        "- Notebook function locations now refer to original 1-based notebook cell indices; "
        "cell dependency edges are inferred from saved source order only.",
        "- Dynamic imports, execution order, hidden kernel state and actual reproducibility are not verified.", "",
    ]

    dep = [
        "# Package and environment dependencies", "",
        "## Third-party imports inferred from source", "",
    ]
    dep += [f"- `{x}`" for x in data["third_party_imports"]] or ["None identified"]
    dep += ["", "## Declared dependencies", ""]
    dep += [f"- `{x}`" for x in data["declared_dependencies"]] or ["No requirements.txt or project dependencies found"]
    dep += ["", "## Potentially undeclared package imports", ""]
    dep += [f"- `{x}`" for x in data["potentially_undeclared"]] or ["None flagged"]
    dep += ["", "These are static hints, not a generated lockfile. Versions cannot be reliably inferred from imports.", ""]
    if data["warnings"]:
        dep += ["## Analysis warnings", ""] + [f"- {w}" for w in data["warnings"]] + [""]
    else:
        dep += ["## Analysis warnings", "", "No warnings reported by basic checks.", ""]

    (output / "overview.md").write_text("\n".join(overview), encoding="utf-8")
    (output / "architecture.md").write_text("\n".join(diagram), encoding="utf-8")
    (output / "functions.md").write_text("\n".join(functions_doc), encoding="utf-8")
    (output / "cells.md").write_text("\n".join(cells_doc), encoding="utf-8")
    (output / "dependencies.md").write_text("\n".join(dep), encoding="utf-8")
    (output / "report.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
