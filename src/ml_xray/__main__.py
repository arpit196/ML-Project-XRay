"""CLI entry point: python -m ml_xray PROJECT [--output DIR]."""
import argparse
import sys
from pathlib import Path
from .scanner import scan_project
from .report import write_report
from .llm import enrich_report, LocalLLMError


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="ml-xray",
        description="Document Python/Jupyter projects without executing their code.",
    )
    parser.add_argument("project", type=Path, help="Directory to analyse")
    parser.add_argument("--output", type=Path, help="Report directory (default: PROJECT/xray-report)")
    parser.add_argument("--llm", action="store_true", help="Generate optional prose with local Ollama")
    parser.add_argument("--model", default="qwen2.5-coder:3b", help="Model previously pulled via Ollama")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434",
                        help="Loopback Ollama server URL (never a remote service)")
    parser.add_argument("--min-complexity", type=int, default=5,
                        help="Only explain functions/cells scoring at least this value (0–10; default 5)")
    parser.add_argument("--max-cell-explanations", type=int, default=12,
                        help="Maximum LLM-explained cells per notebook (default 12)")
    args = parser.parse_args()
    if not 0 <= args.min_complexity <= 10 or args.max_cell_explanations < 0:
        parser.error("--min-complexity must be 0–10 and --max-cell-explanations >= 0")
    root = args.project.expanduser().resolve()
    if not root.is_dir():
        parser.error(f"Not a project directory: {root}")
    output = (args.output.expanduser().resolve() if args.output else root / "xray-report")
    data = scan_project(root, output)
    if args.llm:
        try:
            enrich_report(data, root, model=args.model, base_url=args.ollama_url,
                          min_complexity=args.min_complexity,
                          max_cell_explanations=args.max_cell_explanations)
        except LocalLLMError as exc:
            print(f"Local LLM unavailable: {exc}. Keeping static documentation.", file=sys.stderr)
            data["llm_warnings"] = [str(exc)]
    write_report(data, output)
    if data.get("llm_warnings"):
        print("LLM warnings (static report still generated):", file=sys.stderr)
        for msg in data["llm_warnings"]:
            print("  - " + msg, file=sys.stderr)
    print(f"Scanned {len(data['files'])} source files; found {len(data['nodes'])} nodes "
          f"and {len(data['edges'])} relationships.")
    print(f"Documentation: {output / 'overview.md'}")
    print(f"Diagram:       {output / 'architecture.md'}")
    if (output / 'architecture-large.svg').exists():
        print(f"Large SVG:     {output / 'architecture-large.svg'}")
    print(f"Function guide: {output / 'functions.md'}")
    print(f"Cell guide:     {output / 'cells.md'}")
    print(f"Dependencies:  {output / 'dependencies.md'}")
    print(f"JSON graph:    {output / 'report.json'}")


if __name__ == "__main__":
    main()
