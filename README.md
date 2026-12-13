# ML Project X-Ray v0.5 — local-first starter

A small **zero-API-cost** Python CLI for mapping relationships between Jupyter notebooks, Python files, local datasets/model artifacts, and imported packages. It outputs a Mermaid flow diagram and human-readable documentation.

This is a **static analyzer**: it never executes project code, notebooks, or shell commands. The output is best-effort, not a definitive execution lineage system. **Notebook progression is inferred, not proof that notebook cells ran in a particular order.**

## Requirements

- Python **3.11+**
- No third-party Python runtime libraries
- Optional: [Ollama](https://ollama.com/download) for local prose explanations
- Optional: Graphviz (`dot`) for large, zoomable SVG diagrams

## Run it

From the starter project folder, without installing:

```bash
PYTHONPATH=src python -m ml_xray example_project
```

Or install the CLI locally:

```bash
python -m pip install -e .
ml-xray ./example_project
ml-xray /path/to/your/repository --output /tmp/my-xray-report
```

**Windows PowerShell** (no-install method):

```powershell
$env:PYTHONPATH="src"
python -m ml_xray example_project
```

### Optional: generate natural-language explanations locally

The plain scan above stays deterministic and runs without a model. For richer explanations,
install [Ollama](https://ollama.com/download) **on your own machine**, then pull a model:

```bash
ollama pull qwen2.5-coder:3b
# In a second terminal, if the Ollama service is not already running:
ollama serve
```

Now run:

```bash
PYTHONPATH=src python -m ml_xray example_project --llm --model qwen2.5-coder:3b
```

The tool sends **function snippets, notebook cells, their inferred dependencies, and lower-level summaries** to
`http://127.0.0.1:11434/api/generate` (the local Ollama server). It uses a deterministic AST score to selectively explain only complex or important functions and cells, in this order: **selected functions → selected notebook cells → notebook/file summaries → project summary**. Simple cells receive free static labels and remain in the context for higher-level explanations.
For large projects, local inference can be slow; failed calls leave the static report intact. It does **not** send dataset contents,
notebook execution outputs, or your repository to any hosted API. It does not execute
analysed code. A 3B coding model is a practical starting point (about 1.9 GB download),
but its accuracy is limited; review generated descriptions before publishing them.

### Selective intelligence (v0.5)

By default, only code with a complexity/importance score **>= 5/10** is individually
explained. The lightweight scorer looks for training/prediction calls, loops,
nontrivial joins/aggregations, output artifacts and connections between cells.
Simple filtering, assignments and data loads are represented by short static labels,
which are still included in notebook-level context.

```bash
# Default: focus on complex code and cap explanations at 12 cells per notebook
ml-xray example_project --llm --min-complexity 5 --max-cell-explanations 12

# More thorough but slower: include simple cells too
ml-xray example_project --llm --min-complexity 0

# Faster and more selective
ml-xray example_project --llm --min-complexity 7 --max-cell-explanations 5
```

Scores are transparent, heuristic and **not actual runtime complexity**. The
resulting `cells.md` highlights selected cells and compresses skipped cells to
one-line descriptions. The LLM still summarises each source file and the project.

For a larger model, try `ollama pull qwen2.5-coder:7b` then change `--model`.
Model downloads are not included in this Git repository. Check the specific model's
licence before commercial redistribution or deployment.

**Using WSL:** If you run the CLI inside WSL, either install/start Ollama inside WSL
or make sure `curl http://127.0.0.1:11434/api/tags` works from that WSL terminal.
A model running on Windows isn't necessarily reachable at WSL's loopback address.

### Larger diagrams

The Mermaid diagrams now use top-to-bottom layout, increased spacing and 21px labels.
Some Markdown viewers (including GitHub) still scale large diagrams down to fit the page.
To open a full-size, zoomable diagram, install Graphviz if needed:

```bash
sudo apt-get install graphviz   # Debian/Ubuntu/WSL
```

Re-run the scanner. When `dot` is installed it also outputs `architecture-large.svg`
and `notebooks-large.svg`. Click the links in `architecture.md` to open the large SVGs.
The Mermaid diagrams are preserved for GitHub and for users without Graphviz.

### Sharing this project on GitHub

Publish the **Python source**, README, tests and example project, **not Ollama model weights**.
Your users clone the repository, install Ollama independently, pull their chosen model,
and pass `--llm`. People without Ollama can still use all the static analysis and diagrams.
You may commit generated documentation for public/sample repositories, but inspect the
reports first: code excerpts, names and comments may contain private information.

A GitHub repository alone **does not run the LLM for visitors**. For a hosted web app,
you'd need a server that runs and pays for inference, or a client-side model.

Open these files under `example_project/xray-report/`:

1. `overview.md` — project summary, notebook purposes, inferred data flow, warnings
2. `architecture.md` — **simplified, larger** Mermaid code/data flow plus a notebook progression map; optional zoomable SVG files
3. `cells.md` — **new:** per-cell definitions, uses, variable-based dependency graph and optional Ollama explanations
4. `functions.md` — function signatures, docstrings and bottom-up local-LLM explanations
5. `dependencies.md` — imports, declared requirements, potentially undeclared packages
6. `report.json` — complete machine-readable graph, cells, relationships, and suggested notebook links

## What it detects

- Python imports and local `.py` module links
- External package imports (stdlib imports excluded from the graph)
- Literal file reads/writes by common pandas, NumPy, joblib, pickle, PyTorch and `open` APIs
- Notebook headings and imports (analyses each code cell separately)
- **New:** top-level variables defined and used by each cell, with inferred saved-order cell links
- **New:** hierarchical optional Ollama explanations: function → cell → notebook → project
- Cross-file data lineage when file A writes an artifact that file B reads
- References to files not present in the scanned project
- Function and method signatures, code locations, author docstrings and heuristic source-based explanations
- Notebook purpose clues from markdown headings and narrative prose
- Notebook handoffs through shared artifacts, or possible links through imported producer scripts
- Suggested notebook reading order from numbered filenames (explicitly **not** execution evidence)
- A static graph plus documentation, without sending source or data to a server

## What it cannot know yet

- Dynamic paths (`f"data/{date}.csv"`, globbing, environment variables, paths passed via function arguments)
- The real execution order of notebooks, actual pipeline scheduling, or hidden notebook state
- Precise inter-cell dependencies through mutation (`df.loc[...] = ...`), runtime side effects, dynamic globals or comprehensions
- Reliable control-flow, data lineage through function bodies or true execution results; links are static heuristics
- Runtime behavior, external datasets, side effects hidden in custom functions, or package versions absent from manifests
- Full dependency inference across indirect callers or all possible library aliases
- Whether inferred output files are actually produced or notebooks are reproducible

A warning is **not proof of a bug**. Use an actual execution trace or tests for verification.

## Test

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

## Suggested next improvements

1. Improve parsing of dynamically constructed paths and import aliases.
2. Read notebook metadata and execution order; flag high-confidence reproducibility hazards.
3. Improve source chunking and LLM citation fidelity for very large projects.
4. Add incremental Git updates and an interactive, clickable Mermaid/D3 UI.
5. Build a benchmark using hand-labeled Python/Jupyter projects to measure graph accuracy.

## Security / privacy

The static mode reads source code, notebook JSON and manifest files locally without executing analysed code or reading dataset contents. `--llm` sends code snippets to a **local-only** Ollama service. Model explanations can be incorrect and code may contain sensitive information. Review reports before sharing. No remote Ollama URL is accepted by this starter.

## License

MIT (see `LICENSE`).
# ML-Project-XRay
